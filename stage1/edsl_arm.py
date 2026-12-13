"""The EDSL arm: the library's own prompt, its own question type and its own six agents, run one call at a time
under a name-lookup guard, so the study can say whether the library's defaults do as well as the built wrapper.

    stage1/.venv-edsl/bin/python -m stage1.edsl_arm <command> --release <public release> [options]

Commands
  prompts      Free. Build the job, save its exact prompt texts (stage1/edsl/prompts.json) without a model call and
               run each through the refusal list.
  check-model  Free. The model name is accepted, a request built by the library carries no temperature, the answer
               cap and the 17 images in order. No network, no key.
  probe        Two paid calls on the two smoke clips. Records their cost and whether the images arrived, and decides
               between six agents and three. Needs both hash pairs, every earlier step complete or skipped, a key.
  run          The arm: every agent on every clip, one call at a time, under the money rule. Needs the probe.
               A call whose answer is invalid keeps its cost and its reply and is sent once more; after that it is
               missing.
  resolve      Settle the cost of a call that raised, from the vendor's usage page, so the arm can go on.

Exit codes: 0 done, 1 error, 2 refused, 4 the arm could not be run as specified (recorded), 5 stopped by money.

The process refuses to start if EXPECTED_PARROT_API_KEY is set or a .env file sits in the working directory or any
parent: the library loads that file over exported variables. HOME and the library's database are moved under
stage1/.venv-edsl/home before it is imported, and its price-list fetch is switched off.

Output is counts, tokens and dollars only. No reply, score or note is printed here.
"""
import argparse
import contextlib
import dataclasses
import importlib
import io
import json
import os
import re
import sys
import types
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path

from called_shot import harness, prompts, vendors
from called_shot import items as study_items
from called_shot import run as stage0
from called_shot.run import RunRefusal, VendorLedger
from stage1 import a6, arms, ledgerlock
from stage1.netguard import NetworkGuard
from stage1.run1 import Stage1

REPO = Path(__file__).resolve().parent.parent
HOME_DIR = "stage1/.venv-edsl/home"
STATE_FILE = "stage1/edsl/state.json"
PROBE_FILE = "stage1/edsl/probe.json"
PROMPTS_FILE = "stage1/edsl/prompts.json"
RESOLVED_FILE = "stage1/edsl/resolved.json"
PIN_FILE = "stage1/edsl-pin.txt"
FROZEN_FILE = "stage1/FROZEN.sha256"
LOGS_DIR = "stage1/replies/E/logs"
ERRORS_FILE = "stage1/replies/E/errors.txt"
REPLIES_DIR = "stage1/replies/E/anthropic"
PROBE_REPLIES_DIR = "stage1/smoke/replies/E/anthropic"
STEP = "E"
VENDOR = "anthropic"
ALLOWED_HOSTS = (f"api.{VENDOR}.com",)
QUESTION_NAME = "q2"
TRAIT_KEY = "viewer"
IMAGE_KEYS = tuple(f"image_{n:02d}" for n in range(1, 18))
LABEL_KEYS = tuple(f"label_{n:02d}" for n in range(1, 18))
PROBE_AGENTS = ("illustrator", "casual_viewer")
# A text-only request is about a thousand tokens; every image is hundreds more.
MIN_INPUT_TOKENS = 150 * len(IMAGE_KEYS)
RUN_KEYWORDS = {
    "disable_remote_inference": True, "disable_remote_cache": True, "offload_execution": False,
    "use_api_proxy": False, "max_concurrency": 1, "stop_on_exception": False, "progress_bar": False,
    "verbose": False, "print_exceptions": False,
}
SETTINGS_FILE = "stage1/settings-stage1.json"
_ANSWER = re.compile(r"^\W*([1-5])(?!\w)")


class CallFailed(Exception):
    """A call returned no usage. kind is the exception's type name; the message is kept in a file, never printed."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(detail or kind)
        self.kind, self.detail = kind, detail


class MoneyStop(Exception):
    """The money rule refused the next call."""


class SpendUnknown(Exception):
    """A call was sent and its cost is not recorded."""

    def __init__(self, message: str, kind: str | None = None):
        super().__init__(message)
        self.kind = kind


class CheckFailed(RunRefusal):
    """A free check of the arm failed: the arm cannot be run as specified."""


# ---------------------------------------------------------------------------------------------- the environment

def prepare_environment(root: Path = REPO, environ=None) -> None:
    """Set before the library is imported: it reads these at import."""
    environ = os.environ if environ is None else environ
    home = Path(root) / HOME_DIR
    home.mkdir(parents=True, exist_ok=True)
    logs = Path(root) / LOGS_DIR
    logs.mkdir(parents=True, exist_ok=True)
    environ["EDSL_FETCH_TOKEN_PRICES"] = "False"
    environ["HOME"] = str(home)
    environ["EDSL_DATABASE_PATH"] = str(home / "edsl.db")
    # One attempt, and a timeout long enough for 17 images: the library otherwise resends a call that timed out
    # and records only the last try's tokens.
    environ["EDSL_MAX_ATTEMPTS"] = "1"
    environ["EDSL_API_TIMEOUT"] = "600"
    # Anything the library writes that can hold answer text stays beside the replies, which git ignores.
    environ["EDSL_LOG_DIR"] = str(logs)
    environ["EDSL_SQLLIST_DB_PATH"] = f"sqlite:///{logs / 'sql_list_data.db'}"


def check_environment(environ=None, cwd: Path | None = None) -> None:
    """Refuse when the library would be given a remote key or would read a .env over the exported variables."""
    environ = os.environ if environ is None else environ
    if "EXPECTED_PARROT_API_KEY" in environ:
        raise RunRefusal("EXPECTED_PARROT_API_KEY is set; the library would upload errors with it")
    here = Path(cwd) if cwd is not None else Path.cwd()
    for d in (here, *here.parents):
        if (d / ".env").exists():
            raise RunRefusal(f"a .env file exists in {d}; the library would load it over exported variables")


def load_edsl(root: Path = REPO):
    prepare_environment(root)
    return importlib.import_module("edsl")


def check_run_keywords(allowed: set, keywords) -> None:
    """The library drops a misspelt run keyword without a word, so every one is checked against its signature."""
    unknown = sorted(set(keywords) - set(allowed))
    if unknown:
        raise RunRefusal(f"the library has no run keyword {unknown}; it would be dropped silently")


def library_run_keywords() -> set:
    from edsl.jobs.data_structures import RunEnvironment, RunParameters
    return set(RunParameters.__dataclass_fields__) | set(RunEnvironment.__dataclass_fields__)


# The library's job service retries a failed task by its own table of policies whenever stop_on_exception is off,
# and falls back to three tries for a type that is not in the table.
RESEND_KINDS = ("network_timeout", "rate_limit", "server_error", "parse_error", "render_error", "validation_error",
                "content_policy", "invalid_request", "unknown")


def stop_resends() -> None:
    """One attempt for every kind of failure, so a call is never silently sent again. Changes the library's
    in-memory table, not its files."""
    from edsl.runner import models
    for kind in RESEND_KINDS:
        models.DEFAULT_RETRY_POLICIES[kind] = models.RetryPolicy(max_attempts=1, base_delay_seconds=0.0,
                                                                 retryable=False)


def pinned_version(root: Path = REPO) -> str:
    first = (Path(root) / PIN_FILE).read_text().splitlines()[0].split()
    if len(first) != 2 or first[0] != "edsl":
        raise RunRefusal(f"{PIN_FILE} does not start with the pinned version")
    return first[1]


# ---------------------------------------------------------------------------------------------- the question

def trait_value(sentence: str) -> str:
    """The persona sentence as a trait: without a leading "You are"."""
    sentence = sentence.strip()
    return sentence[len("You are "):] if sentence.startswith("You are ") else sentence


def persona_traits() -> dict:
    return {p: trait_value((arms.WRAPPERS / f"persona_{p}.txt").read_text()) for p in arms.PERSONAS}


def question_parts(root: Path = REPO) -> tuple[str, list[str], dict]:
    """(the question line, the two guidance notes, option labels by code) from the page's own question file."""
    text = (Path(root) / "protocol" / "instrument" / arms.VARIANT / "03_question_2.txt").read_text()
    blocks = [b.strip() for b in text.strip().split("\n\n")]
    if len(blocks) != 4:
        raise ValueError("the question file does not have its four blocks")
    line = blocks[0].splitlines()[0]
    question = re.sub(r"^\d\.\s+", "", line)
    labels = {}
    for entry in blocks[1].splitlines():
        m = re.match(r"^([1-5])\. (.+)$", entry.strip())
        if not m:
            raise ValueError(f"an option line is not numbered: {entry!r}")
        labels[int(m.group(1))] = m.group(2)
    if sorted(labels) != [1, 2, 3, 4, 5]:
        raise ValueError("the question file does not carry five labelled options")
    return question, blocks[2:], labels


def question_template(root: Path = REPO) -> str:
    question, notes, _ = question_parts(root)
    lines = "\n".join("{{ scenario.%s }} {{ scenario.%s }}" % (label, image)
                      for label, image in zip(LABEL_KEYS, IMAGE_KEYS))
    return "\n\n".join([lines, question, *notes])


def parse_q2(text: str, library_answer) -> int | None:
    """The answer, only where the reply itself opens with it. The library's own parser also maps prose onto the
    nearest option label, which would turn a reply that never gave a number into a score."""
    m = _ANSWER.match(text or "")
    if not m:
        return None
    n = int(m.group(1))
    return n if library_answer == n else None


# ---------------------------------------------------------------------------------------------- the money

def estimate_input_tokens(system: str, user: str, image_paths, image_tokens) -> int:
    tokens = vendors._text_tokens(system) + vendors._text_tokens(user)
    return tokens + sum(image_tokens(*vendors._png_size(p)) for p in image_paths)


def usd_for(tokens_in: int, tokens_out: int, price: dict) -> float:
    return (tokens_in * price["in"] + tokens_out * price["out"]) / 1e6


@dataclasses.dataclass
class CallResult:
    text: str
    q2: object            # the library's own parsed answer; read through parse_q2
    input_tokens: int
    output_tokens: int


# ---------------------------------------------------------------------------------------------- the library

class EdslKit:
    """What the arm needs of the library: the texts of a call, and a call. Everything else is built from these."""

    def __init__(self, edsl, model_name: str, max_tokens: int, root: Path = REPO):
        self.edsl, self.model_name, self.max_tokens, self.root = edsl, model_name, int(max_tokens), Path(root)
        _, _, self.labels = question_parts(self.root)
        self.template = question_template(self.root)
        self.traits = persona_traits()
        self.run_keywords = dict(RUN_KEYWORDS)
        check_run_keywords(library_run_keywords(), {*self.run_keywords, "cache"})
        stop_resends()

    @property
    def version(self) -> str:
        return self.edsl.__version__

    def model(self):
        return self.edsl.Model(self.model_name, service_name="anthropic", max_tokens=self.max_tokens)

    def question(self):
        return self.edsl.QuestionLinearScale(
            question_name=QUESTION_NAME, question_text=self.template, question_options=[1, 2, 3, 4, 5],
            option_labels=dict(self.labels))

    def agent(self, persona: str):
        return self.edsl.Agent(traits={TRAIT_KEY: self.traits[persona]})

    def scenario(self, item):
        """One clip: the labels every other arm sends, as text fields, and the images as files, both by position."""
        if len(item.image_paths) != len(IMAGE_KEYS) or len(item.labels) != len(LABEL_KEYS):
            raise ValueError(f"a scenario takes {len(IMAGE_KEYS)} images and labels")
        fields = {k: str(v) for k, v in zip(LABEL_KEYS, item.labels)}
        fields.update({k: self.edsl.FileStore(str(p)) for k, p in zip(IMAGE_KEYS, item.image_paths)})
        return self.edsl.Scenario(fields)

    def job(self, scenarios, personas):
        return (self.question().by(list(scenarios)).by([self.agent(p) for p in personas]).by(self.model()))

    @staticmethod
    def _columns(dataset) -> dict:
        return {k: v for column in dataset.data for k, v in column.items()}

    def interview_texts(self, scenarios, personas) -> list[dict]:
        """The prompt texts of every interview, without a model call."""
        cols = self._columns(self.job(scenarios, personas).prompts())
        return [{"scenario": cols["scenario_index"][i], "agent": personas[cols["agent_index"][i]],
                 "system_prompt": cols["system_prompt"][i], "user_prompt": cols["user_prompt"][i]}
                for i in range(len(cols["user_prompt"]))]

    def texts(self, item, persona: str) -> tuple[str, str]:
        (row,) = self.interview_texts([self.scenario(item)], [persona])
        return row["system_prompt"], row["user_prompt"]

    def call(self, item, persona: str) -> CallResult:
        job = self.job([self.scenario(item)], [persona])
        sink = io.StringIO()
        try:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                results = job.run(cache=self.edsl.Cache(), **self.run_keywords)
        except Exception as e:
            raise CallFailed(type(e).__name__, str(e)) from e
        if results is None or len(results) != 1:
            raise CallFailed("NoResult", "the library returned no single result")
        r = results[0]
        raw = r["raw_model_response"] or {}
        tin, tout = raw.get(f"{QUESTION_NAME}_input_tokens"), raw.get(f"{QUESTION_NAME}_output_tokens")
        if not isinstance(tin, int) or not isinstance(tout, int):
            kind, detail = self._first_exception(results)
            raise CallFailed(kind, detail)
        text = (r["generated_tokens"] or {}).get(f"{QUESTION_NAME}_generated_tokens")
        return CallResult(text or "", (r["answer"] or {}).get(QUESTION_NAME), tin, tout)

    @staticmethod
    def _first_exception(results) -> tuple[str, str]:
        try:
            for by_question in results.task_history.exceptions:
                for entries in by_question.values():
                    for entry in entries:
                        return type(entry.exception).__name__, str(entry.exception)
        except Exception:
            pass
        return "NoUsage", "the result carries no token counts"


# ---------------------------------------------------------------------------------------------- the arm

class EdslArm:
    def __init__(self, stage: Stage1, kit, *, banned: tuple = (), environ=None, guard_factory=NetworkGuard):
        self.stage, self.kit, self.banned = stage, kit, tuple(banned)
        self.environ = os.environ if environ is None else environ
        self.guard_factory = guard_factory
        self.root = stage.root
        self.e = stage.s1["edsl"]
        self.max_tokens = int(self.e["max_tokens"])
        self.price = self._standard_price()
        self._image_tokens = vendors.make(
            VENDOR, dict(stage.settings[VENDOR]["arms"][stage.s1["frozen_arm"]]), settings=stage.settings
        ).image_tokens

    def _standard_price(self) -> dict:
        standard = self.stage.settings[VENDOR]["price_usd_per_mtok"]["standard"]
        if dict(self.e["price_usd_per_mtok"]) != dict(standard):
            raise RunRefusal("the arm's price differs from the protocol's standard price")
        return dict(standard)

    # files ------------------------------------------------------------------------------------------------

    def _path(self, name: str) -> Path:
        return self.root / name

    def _read(self, name: str):
        f = self._path(name)
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None

    def _write(self, name: str, doc) -> None:
        f = self._path(name)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def _state_document(self, status: str, reason: str, agents: list, probe_usd: list) -> None:
        self._write(STATE_FILE, {
            "status": status, "reason": reason, "agents": len(agents), "agent_names": list(agents),
            "probe_usd": probe_usd, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})

    # guards -----------------------------------------------------------------------------------------------

    def _before_sending(self) -> None:
        if not self.environ.get("ANTHROPIC_API_KEY"):
            raise RunRefusal("ANTHROPIC_API_KEY is not set; start this under op run with the study's key file")
        self.stage._check_stage0()
        self.stage._check_stage1()
        self.stage._check_order(STEP)
        state = self.stage.state
        if any(r["step"] == STEP for r in state.decisions().get("skipped", [])):
            raise RunRefusal("E is recorded as skipped; nothing was sent")
        if any(b["pass"].startswith(("R2-", "P2-")) for b in state._batches):
            raise RunRefusal("a later step (R2 or P2) has recorded batches; E comes before them")

    def _refuse_banned(self, *texts: str) -> None:
        for text in texts:
            try:
                prompts.request_text(text, [], self.banned)
            except ValueError as e:
                raise RunRefusal(f"a prompt text holds a refusal term ({e}); nothing was sent") from None

    def _frozen(self) -> dict:
        doc = self._read(PROMPTS_FILE)
        if doc is None:
            raise RunRefusal(f"{PROMPTS_FILE} is missing; run the prompts command first")
        return doc

    def _expected_user(self, item) -> str:
        """The saved text of a study clip; for any other clip (a smoke clip) the saved text's shape with that
        clip's own labels."""
        frozen = self._frozen()["user_prompts_by_clip"]
        codes = self._study_codes()
        if item.code in codes:
            return frozen[codes.index(item.code)]
        tail = frozen[0].split("\n", len(IMAGE_KEYS))[len(IMAGE_KEYS)]
        head = "\n".join(f"{label} <see file {key}>" for label, key in zip(item.labels, IMAGE_KEYS))
        return f"{head}\n{tail}"

    def _refuse_unfrozen(self, item, persona: str, system: str, user: str) -> None:
        frozen = self._frozen()
        pinned = pinned_version(self.root)
        if self.kit.version != pinned or frozen.get("edsl_version") != pinned:
            raise RunRefusal("the library's version is not the pinned one; nothing was sent")
        if system != frozen["system_prompts"][persona]:
            raise RunRefusal("the system text differs from the saved one; nothing was sent")
        if user != self._expected_user(item):
            raise RunRefusal("the user text differs from the saved one; nothing was sent")

    def _estimate_usd(self, system: str, user: str, image_paths) -> float:
        tokens = estimate_input_tokens(system, user, image_paths, self._image_tokens)
        return usd_for(tokens, self.max_tokens, self.price)

    # one call ---------------------------------------------------------------------------------------------

    @staticmethod
    def _call_id(pass_key: str, code: str, attempt: int) -> str:
        return f"edsl-{pass_key}-{code}-{attempt}"

    def _call_state(self, pass_key: str, code: str, attempt: int) -> str:
        """done: its cost is recorded. unknown: it was sent and no cost was recorded. new."""
        bid = self._call_id(pass_key, code, attempt)
        if f"{VENDOR}|{pass_key}|{attempt}|{bid}" in self.stage.state._spend:
            return "done"
        if any(b == bid for b, _ in self.stage.state.batches_for(VENDOR, pass_key, attempt)):
            return "unknown"
        return "new"

    @staticmethod
    def _reply_file(folder: Path, code: str, attempt: int) -> Path:
        return folder / "raw" / f"{code}-{attempt}.json"

    def _write_reply(self, folder: Path, code: str, attempt: int, reply: dict) -> None:
        f = self._reply_file(folder, code, attempt)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(reply, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def _log_error(self, pass_key: str, attempt: int, code: str, kind: str, detail: str) -> None:
        f = self._path(ERRORS_FILE)
        f.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(f, "a", encoding="utf-8") as fh:
            fh.write(f"{stamp}\t{pass_key}\t{attempt}\t{code}\t{kind}\t{detail!r}\n")

    def _send(self, item, persona: str, pass_key: str, folder: Path, attempt: int = 1) -> dict:
        """Check, price, send, record the cost, then write the reply. Raises RunRefusal, MoneyStop, SpendUnknown."""
        paths = list(item.image_paths)
        system, user = self.kit.texts(item, persona)
        self._refuse_banned(system, user, *item.labels)
        self._refuse_unfrozen(item, persona, system, user)
        estimate = self._estimate_usd(system, user, paths)
        ledger = VendorLedger(self.stage.state, VENDOR, pass_key, self.max_tokens)
        if not ledger.reserve(estimate):
            raise MoneyStop(self.stage.state.refusal or "the money rule")
        bid = self._call_id(pass_key, item.code, attempt)
        ledger.submitted(attempt, bid, [item.code])
        try:
            result = self.kit.call(item, persona)
        except CallFailed as e:
            self._log_error(pass_key, attempt, item.code, e.kind, e.detail)
            raise SpendUnknown(f"a call of {pass_key} raised {e.kind} and returned no usage; its cost is unknown; "
                               f"read the vendor's usage page and settle it with resolve", e.kind) from None
        usd = usd_for(result.input_tokens, result.output_tokens, self.price)
        ledger.collected(attempt, bid, usd, result.input_tokens, result.output_tokens, estimate)
        reply = {"text": result.text, "q2": parse_q2(result.text, result.q2),
                 "input_tokens": result.input_tokens, "output_tokens": result.output_tokens, "usd": round(usd, 6)}
        self._write_reply(folder, item.code, attempt, reply)
        return reply

    def _attempt(self, item, persona: str, pass_key: str, folder: Path, attempt: int, c: dict):
        """The reply of one attempt: the recorded one when its cost is already in the ledger, else a new call."""
        state = self._call_state(pass_key, item.code, attempt)
        if state == "unknown":
            raise SpendUnknown(f"a call of {pass_key} was sent and its cost is not recorded; read the vendor's usage "
                               f"page and settle it with resolve")
        if state == "done":
            f = self._reply_file(folder, item.code, attempt)
            if not f.is_file():
                raise SpendUnknown(f"a call of {pass_key} has a recorded cost and no reply file")
            return json.loads(f.read_text(encoding="utf-8")), False
        r = self._send(item, persona, pass_key, folder, attempt)
        c["sent"] += 1
        c["tokens_in"] += r["input_tokens"]
        c["tokens_out"] += r["output_tokens"]
        c["usd"] += r["usd"]
        return r, True

    def _send_series(self, jobs, pass_key_for, folder_for, counts: dict) -> dict:
        """jobs: [(persona, item)] in order. An answer that is not valid is sent once more; after that it is
        missing. Calls already recorded are not sent again; one recorded without a cost stops everything. counts,
        filled as calls return, is per pass key."""
        for persona, item in jobs:
            key = pass_key_for(persona)
            c = counts.setdefault(key, {"sent": 0, "valid": 0, "missing": 0, "retried": 0, "tokens_in": 0,
                                        "tokens_out": 0, "usd": 0.0})
            touched, reply = False, None
            for attempt in (1, 2):
                reply, sent = self._attempt(item, persona, key, folder_for(persona), attempt, c)
                touched |= sent
                if reply["q2"] is not None:
                    break
                if attempt == 1 and sent:
                    c["retried"] += 1
            if touched:
                c["valid" if reply["q2"] is not None else "missing"] += 1
        return counts

    def _emit_counts(self, counts: dict) -> None:
        for key, c in counts.items():
            self.stage.emit(run=key, sent=c["sent"], valid=c["valid"], missing=c["missing"], retried=c["retried"],
                            tokens_in=c["tokens_in"], tokens_out=c["tokens_out"], spent_usd=f"{c['usd']:.4f}")

    def _guarded(self, folder: Path, work):
        """Run work under the lookup guard; the host log is saved beside the replies, even when work raises."""
        guard = self.guard_factory(ALLOWED_HOSTS)
        try:
            with guard:
                return work()
        finally:
            guard.save(folder / "hosts.json")

    def _handle(self, error: Exception) -> int:
        """Print what is safe to print: a refusal's own words, or the type name of anything else."""
        if isinstance(error, MoneyStop):
            self.stage.emit(stopped_because=str(error))
            return 5
        if isinstance(error, (RunRefusal, ledgerlock.LedgerBusy)):
            self.stage.emit(refused_because=str(error))
            return 2
        if isinstance(error, SpendUnknown):
            self.stage.emit(error=f"SpendUnknown: {error}")
            return 1
        self.stage.emit(error=type(error).__name__)
        return 1

    # items ------------------------------------------------------------------------------------------------

    def _study_items(self):
        its = self.stage._items("V", None)
        doc = self.stage._images_doc()
        if doc is None:
            raise RunRefusal("stage1/images.json is missing; run the images command first")
        stage0.verify_images(its, doc)
        return its

    def _probe_items(self):
        if self.stage.items_for is not None:
            return self.stage.items_for("V", None)[:2]
        release = self.stage.release
        if release is None:
            raise RunRefusal("--release is required")
        cells = list(self.stage.s1["smoke"]["cells"])
        if set(cells) & self.stage._study_cells():
            raise RunRefusal("a smoke clip is a clip of a study; nothing was sent")
        entries = [study_items._a11_clip_entry(release, "smoke", f"S{n}", cell, "a11_clip")
                   for n, cell in enumerate(cells, start=1)]
        return self.stage._smoke_items("V", None, entries)[:2]

    # commands ---------------------------------------------------------------------------------------------

    def _fail_check(self, reason: str):
        """A free check failed: the arm is recorded as not run, with the reason the report quotes."""
        if (self._read(STATE_FILE) or {}).get("status") != "done":
            self._state_document("not_run", reason, [], [])
        raise CheckFailed(reason)

    def prompts(self) -> int:
        """Free check 2."""
        if self._path(FROZEN_FILE).exists():
            raise RunRefusal("stage 1 is frozen; the saved prompt texts are not rewritten")
        its = self._study_items()
        guard = self.guard_factory(())
        personas = list(arms.PERSONAS)
        try:
            with guard:
                scenarios = [self.kit.scenario(it) for it in its]
                rows = self.kit.interview_texts(scenarios, personas)
        except Exception as e:
            self._fail_check(f"the library could not build the job without a model call ({type(e).__name__})")
        try:
            self._refuse_banned(*{t for r in rows for t in (r["system_prompt"], r["user_prompt"])})
        except RunRefusal as e:
            self._fail_check(str(e))
        by_clip: dict = {}
        for r in rows:
            by_clip.setdefault(r["scenario"], set()).add(r["user_prompt"])
        if any(len(v) != 1 for v in by_clip.values()):
            raise ValueError("a clip's user text differs between agents")
        users = [next(iter(by_clip[k])) for k in sorted(by_clip)]
        systems = {p: sorted({r["system_prompt"] for r in rows if r["agent"] == p}) for p in personas}
        if any(len(v) != 1 for v in systems.values()):
            raise ValueError("an agent's system prompt differs between clips")
        doc = {
            "edsl_version": self.kit.version,
            "model": {"name": self.kit.model_name, "service": "anthropic", "max_tokens": self.kit.max_tokens,
                      "temperature_sent": not self._temperature_omitted()},
            "question": {"name": QUESTION_NAME, "type": "linear_scale", "options": [1, 2, 3, 4, 5],
                         "option_labels": {str(k): v for k, v in self.kit.labels.items()},
                         "include_comment": True, "template": self.kit.template},
            "scenario_keys": [*LABEL_KEYS, *IMAGE_KEYS],
            "images_per_interview": len(IMAGE_KEYS),
            "agents": {p: {TRAIT_KEY: self.kit.traits[p]} for p in personas},
            "interviews": len(rows),
            "clips": len(its),
            "user_prompts_by_clip": users,
            "system_prompts": {p: v[0] for p, v in systems.items()},
            "refusal_terms_checked": len(self.banned),
        }
        self._write(PROMPTS_FILE, doc)
        self.stage.emit(items=len(its), sent=0, written=PROMPTS_FILE,
                        message=f"{len(rows)} interviews, {len(users)} clip texts, "
                                f"hosts resolved {len(guard.hosts)}")
        return 0

    def _temperature_omitted(self) -> bool:
        from edsl.inference_services.services.anthropic_service import AnthropicService
        return bool(AnthropicService._temperature_unsupported(self.kit.model_name))

    def check_model(self, fake_client=None) -> int:
        """Free check 3. The library builds the model; a request is built by its own code against a stand-in client,
        so the name, the cap, the missing temperature and the order of the images are read off a real request."""
        from edsl.inference_services.services import anthropic_service as svc
        before = svc.AsyncAnthropic
        sent = []

        class Message:
            def model_dump(self):
                return {"id": "x", "type": "message", "role": "assistant", "model": self.model_name,
                        "content": [{"type": "text", "text": "3"}], "stop_reason": "end_turn",
                        "usage": {"input_tokens": 1, "output_tokens": 1}}

            model_name = self.kit.model_name

        class Messages:
            async def create(self_, **kwargs):
                sent.append(kwargs)
                return Message()

        class Client:
            def __init__(self_, api_key=None, **_):
                self_.messages = Messages()

        guard = self.guard_factory(())
        key_was = os.environ.get("ANTHROPIC_API_KEY")
        os.environ["ANTHROPIC_API_KEY"] = "not-a-key"
        svc.AsyncAnthropic = fake_client or Client
        failure = None
        try:
            with guard:
                self.kit.call(self._stand_in_item(), PROBE_AGENTS[0])
        except CallFailed as e:
            failure = f"the library could not build a request for the model ({e.kind})"
        finally:
            svc.AsyncAnthropic = before
            if key_was is None:
                os.environ.pop("ANTHROPIC_API_KEY", None)
            else:
                os.environ["ANTHROPIC_API_KEY"] = key_was
        if failure:
            self._fail_check(failure)
        (request,) = sent
        content = request["messages"][0]["content"]
        problems = []
        if request.get("model") != self.kit.model_name:
            problems.append("the model name changed")
        if request.get("max_tokens") != self.kit.max_tokens:
            problems.append("the answer cap is not the one asked for")
        if "temperature" in request:
            problems.append("a temperature is sent")
        if [b["type"] for b in content] != ["text"] + ["image"] * len(IMAGE_KEYS):
            problems.append("the images are not one text block then 17 images")
        order = [b["source"]["data"] for b in content if b["type"] == "image"]
        if order != self._stand_in_data():
            problems.append("the images are not in text order")
        if guard.hosts:
            problems.append("a host name was looked up")
        if problems:
            self._fail_check("; ".join(problems))
        self.stage.emit(message=f"model accepted; cap {request['max_tokens']}; no temperature; "
                                f"{len(IMAGE_KEYS)} images in order; hosts resolved {len(guard.hosts)}")
        return 0

    def _stand_in_item(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        paths = []
        for n in range(len(IMAGE_KEYS)):
            p = Path(self._tmp.name) / f"{n}.png"
            p.write_bytes(_tiny_png(10 + 10 * n))
            paths.append(str(p))
        self._stand_in_paths = paths
        labels = ("Image 1: the original image",
                  *(f"Image {k}: Frame {k - 1} of 16, t = 0.00 s" for k in range(2, 18)))
        return types.SimpleNamespace(image_paths=paths, labels=labels)

    def _stand_in_data(self):
        import base64
        return [base64.b64encode(Path(p).read_bytes()).decode() for p in self._stand_in_paths]

    def probe(self) -> int:
        try:
            self._before_sending()
            if self._read(STATE_FILE) is not None:
                raise RunRefusal("the arm already has a recorded state")
            if self._read(PROBE_FILE) is not None:
                raise RunRefusal("the probe is already recorded; sending it again would be paid twice")
            clips = len(self._study_codes())
            pairs = list(zip(PROBE_AGENTS, self._probe_items()))
            if len(pairs) != 2:
                raise RunRefusal("the probe needs two smoke clips")
            key = "E-probe"
            folder = self._path(PROBE_REPLIES_DIR)
            calls = []

            def work():
                for n, (persona, item) in enumerate(pairs):
                    r, _ = self._attempt(item, persona, key, folder, 1, {"sent": 0, "tokens_in": 0, "tokens_out": 0,
                                                                          "usd": 0.0})
                    if r["input_tokens"] == 0:
                        raise RunRefusal("a probe call was settled by hand and has no usage; the probe cannot be read")
                    calls.append({"agent": persona, "input_tokens": r["input_tokens"],
                                  "output_tokens": r["output_tokens"], "usd": r["usd"]})
                    if n == 0 and r["input_tokens"] < MIN_INPUT_TOKENS:
                        return False
                return True

            arrived = self._guarded(folder, work)
        except (RunRefusal, MoneyStop, SpendUnknown) as e:
            return self._handle(e)
        usd = [c["usd"] for c in calls]
        for c in calls:
            self.stage.emit(run=key, tokens_in=c["input_tokens"], tokens_out=c["output_tokens"],
                            spent_usd=f"{c['usd']:.4f}")
        if not arrived:
            reason = (f"the first call reported {calls[0]['input_tokens']} input tokens, fewer than the "
                      f"{MIN_INPUT_TOKENS} that {len(IMAGE_KEYS)} images need, so the images did not arrive")
            self._write(PROBE_FILE, {"calls": calls, "images_arrived": False, "reason": reason})
            self._state_document("not_run", reason, [], usd)
            self.stage.emit(message=reason)
            self.stage._totals()
            return 4
        mean = sum(usd) / len(usd)
        per_run = mean * len(arms.PERSONAS) * clips
        decision = "three" if per_run > float(self.e["cap_usd_for_run"]) else "six"
        self._write(PROBE_FILE, {
            "calls": calls, "images_arrived": True, "min_input_tokens": MIN_INPUT_TOKENS,
            "mean_usd_per_call": round(mean, 6), "projected_usd_six_agents": round(per_run, 4),
            "cap_usd_for_run": float(self.e["cap_usd_for_run"]), "decision": decision})
        self.stage.emit(message=f"probe recorded; six agents would cost {per_run:.2f} dollars; "
                                f"decision: {decision} agents")
        self.stage._totals()
        return 0

    def resolve(self, usd: float, reason: str) -> int:
        """Put the vendor-reported cost of the one call that raised into the ledger, so the arm can go on. The call
        gets a reply file with no text and no answer; a call settled this way is missing, or resent where the
        attempt allows."""
        try:
            if not (0 <= usd < float("inf")):
                raise RunRefusal("--usd must be a finite number of dollars, zero or more")
            if not (reason or "").strip():
                raise RunRefusal("resolve needs a reason")
            state = self.stage.state
            waiting = [b for b in state._batches if b["vendor"] == VENDOR and b["pass"].startswith("E-")
                       and f"{VENDOR}|{b['pass']}|{b['attempt']}|{b['batch_id']}" not in state._spend]
            if not waiting:
                raise RunRefusal("no call is waiting to be settled")
            if len(waiting) > 1:
                raise RunRefusal(f"{len(waiting)} calls are waiting; settle them one at a time by hand")
            (b,) = waiting
            pass_key, attempt, code = b["pass"], b["attempt"], b["codes"][0]
            VendorLedger(state, VENDOR, pass_key, self.max_tokens).collected(attempt, b["batch_id"], usd, 0, 0, 0.0)
            folder = (self._path(PROBE_REPLIES_DIR) if pass_key == "E-probe"
                      else self._path(REPLIES_DIR) / pass_key[len("E-"):])
            if not self._reply_file(folder, code, attempt).exists():
                self._write_reply(folder, code, attempt, {"text": "", "q2": None, "input_tokens": 0,
                                                          "output_tokens": 0, "usd": round(usd, 6)})
            log = self._read(RESOLVED_FILE) or []
            log.append({"pass": pass_key, "attempt": attempt, "batch_id": b["batch_id"], "usd": usd,
                        "reason": reason.strip(), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            self._write(RESOLVED_FILE, log)
        except (RunRefusal, SpendUnknown) as e:
            return self._handle(e)
        self.stage.emit(run=pass_key, spent_usd=f"{usd:.4f}", message="settled by hand; the arm can go on")
        self.stage._totals()
        return 0

    def _study_codes(self):
        doc = self.stage._images_doc()
        if doc is None:
            raise RunRefusal("stage1/images.json is missing; run the images command first")
        return [r["item_code"] for r in doc["items"]]

    def _chosen_agents(self, flag: str | None, probe: dict) -> list[str]:
        needed = probe["decision"]
        if flag == "six" and needed == "three":
            raise RunRefusal("the probe priced six agents above the cap; only three can be run")
        names = list(arms.PERSONAS) if (flag or needed) == "six" else list(self.e["agents_if_over_cap"])
        return names

    def run(self, agents_flag: str | None = None) -> int:
        counts: dict = {}
        try:
            self._before_sending()
            if (self._read(STATE_FILE) or {}).get("status") in ("done", "not_run"):
                raise RunRefusal("the arm already has a recorded state")
            probe = self._read(PROBE_FILE)
            if probe is None:
                raise RunRefusal("the probe is not recorded yet; nothing was sent")
            if not probe.get("images_arrived"):
                raise RunRefusal("the probe did not show the images arriving; nothing was sent")
            agents = self._chosen_agents(agents_flag, probe)
            its = self._study_items()
            jobs = [(p, it) for p in agents for it in its]
            folder = self._path(REPLIES_DIR)
            self._guarded(folder, lambda: self._send_series(jobs, lambda p: f"E-{p}", lambda p: folder / p, counts))
        except (RunRefusal, MoneyStop, SpendUnknown) as e:
            self._emit_counts(counts)
            return self._handle(e)
        self._emit_counts(counts)
        self._state_document("done", "all agents on all clips", agents, [c["usd"] for c in probe["calls"]])
        self.stage.emit(message=f"{len(agents)} agents on {len(its)} clips", written=STATE_FILE)
        self.stage._totals()
        return 0


# ---------------------------------------------------------------------------------------------- stand-in image

def _tiny_png(level: int) -> bytes:
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + bytes([level, level, level] * 4) for _ in range(4))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


# ---------------------------------------------------------------------------------------------- the command line

LOCKED = ("probe", "run", "resolve")


def build_parser():
    ap = argparse.ArgumentParser(prog="stage1.edsl_arm", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("prompts", "check-model", "probe", "run", "resolve"):
        p = sub.add_parser(name)
        if name != "resolve":
            p.add_argument("--release", type=Path, help="the public release checkout")
        if name == "run":
            p.add_argument("--agents", choices=("six", "three"), help="record the choice; the probe's price decides")
        if name == "resolve":
            p.add_argument("--usd", required=True, type=float, help="the call's cost from the vendor's usage page")
            p.add_argument("--reason", required=True)
    return ap


def main(argv=None, *, out=None, root=REPO, settings=None, phash0=None, phash1=None, items_for=None, kit=None,
         environ=None, guard_factory=NetworkGuard, cwd=None) -> int:
    a = build_parser().parse_args(argv)
    out = out or sys.stdout
    release = getattr(a, "release", None)
    try:
        check_environment(environ, cwd)
        # The lock comes before the ledger is read: the state is loaded once and rewritten whole.
        with (ledgerlock.hold(Path(root) / "stage1") if a.command in LOCKED else nullcontext()):
            stage = Stage1(settings or vendors.load_settings(), release, root, out=out, phash0=phash0,
                           phash1=phash1, items_for=items_for)
            needs_items = a.command not in ("check-model", "resolve")
            if needs_items and release is None and items_for is None:
                raise RunRefusal("--release is required")
            if kit is None and a.command != "resolve":
                edsl = load_edsl(root)
                kit = EdslKit(edsl, stage.s1["edsl"]["model"], stage.s1["edsl"]["max_tokens"], root)
            banned = a6.banned_terms(release) if needs_items and release is not None else ()
            arm = EdslArm(stage, kit, banned=banned, environ=environ, guard_factory=guard_factory)
            if a.command == "run":
                return arm.run(a.agents)
            if a.command == "resolve":
                return arm.resolve(a.usd, a.reason)
            return getattr(arm, a.command.replace("-", "_"))()
    except CheckFailed as e:
        print(f"message: could not be run as specified: {e}", file=out)
        return 4
    except (RunRefusal, harness.Refusal, ledgerlock.LedgerBusy) as e:
        print(f"refused_because: {e}", file=out)
        return 2


if __name__ == "__main__":
    sys.exit(main())
