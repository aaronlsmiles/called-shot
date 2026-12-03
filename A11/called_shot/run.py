"""Stage 0b, the paid run: one entry point, hashed with the protocol it carries out.

    python3 -m called_shot.run <command> --arm <arm> --release <public release> [options]

Commands
  images   Write protocol/images.json from the public release: every image sent, by sha256, with the ffmpeg
           build that cut it. Cuts the frames into frames/ (not committed). Free.
  count    Free token counts for one pass of all 171 items at the arm, from each vendor's own counting
           endpoint where one exists (Anthropic, OpenAI, Google); xAI's tokenizer takes text only, so its
           figure is the adapter's estimate and is labelled so. Writes run/counts.json and prints counts and
           ceilings. No generating call, no batch.
  pass1    Send every vendor's pass 1 (vendors run side by side), then the one retry the protocol allows.
  pass2    Send pass 2, one vendor at a time, once the cut-off pause (below) is clear and pass 1's real cost,
           doubled, fits. A vendor's pause decision is given here: --raise-cap vendor=cap or
           --accept-gaps vendor.
  status   Counts and dollars from the ledger, nothing else.

pass1 and pass2 refuse unless the protocol hash equals the one in FROZEN.sha256, and unless run/counts.json
was written at that hash and arm. Re-running the same command resumes: it collects from the batch ids on disk
and never sends an item that already has a batch. Exit codes: 0 done, 1 error, 2 refused, 3 a batch was still
running at the wait limit (re-run to collect), 4 paused for a cut-off decision, 5 stopped by the money rule.

Files
  held/<vendor>/pass<n>/raw/<item code>-<attempt>.json   every reply, whole (the layout run_score reads)
  run/run.json        the arm and protocol hash the run began at; later commands must match
  run/counts.json     the token counts and the priced ceiling per vendor
  run/batches.json    every batch id, written the moment it is submitted, before any polling
  run/spend.json      real cost of each batch by vendor, pass and attempt, with the smoke spend
  run/summary.json    the harness's counts and costs per vendor and pass
  run/decisions.json  cut-off decisions and any key-limit override, for SEAL.md

Money. One stop of stage0_stop_gbp pounds, at the fixed gbp_usd_for_stop rate, covers every vendor and both
passes, smoke spend included (smoke/spend.json). Each vendor also stays within key_limit_usd, the total put on
its key, smoke spend included; null refuses to run that vendor. A submission is priced as if every reply ran to
its cap, from the vendor's own input count, and is sent only if that price plus real spend plus the price of
batches still in flight fits both limits. Pass 2 needs smoke spend plus twice pass 1's real cost to fit the stop,
and per vendor that vendor's key limit.

Output is counts and costs only. No score, note, mean or average is printed, opened or counted here.
"""
import argparse
import concurrent.futures as cf
import hashlib
import io
import json
import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from called_shot import harness, prompts, vendors
from called_shot import items as study_items

REPO = Path(__file__).resolve().parent.parent
VENDORS = ("anthropic", "openai", "google", "xai")
VARIANTS = ("a11_clip", "a11_drawing", "a13_burst", "a13_push")
WRAPPER = {"a11_clip": "a11_clip", "a11_drawing": "a11_drawing", "a13_burst": "a13_clip", "a13_push": "a13_clip"}
EXPECTED_ITEMS = 171
# The pause's threshold: over 5% of 171 items.
CUT_OFF_PAUSE = 9
_EPS = 1e-9
PRINTED_KEYS = frozenset({
    "vendor", "pass", "sent", "valid", "refused", "retried", "cut_off", "missing", "tokens_in", "tokens_out",
    "spent_usd", "scale_points_used", "stopped_for_money", "stopped_because", "method", "input_tokens",
    "ceiling_usd", "pass_ceiling_usd_all_vendors", "stop_usd", "key_limit_usd", "spent_usd_total", "smoke_usd",
    "batches_recorded", "batches_collected", "cut_off_pass1", "pause", "decision", "raised_cap", "attempt",
    "unfinished_batches", "refused_because", "error", "items", "images", "bytes", "written", "ffmpeg",
    "pass_usd", "message",
})


class RunRefusal(Exception):
    """The run will not start or go on; nothing was sent for this reason."""


class ImagesMismatch(RunRefusal):
    """The images on disk are not the ones protocol/images.json lists."""


# ---------------------------------------------------------------------------------------------- the hash

def protocol_hash(root: Path = REPO) -> str:
    """The protocol hash as tools/protocol_hash.py computes it, here so the hashed code does not lean on an
    unhashed tool to know its own hash."""
    root = Path(root)
    if not (root / "protocol").is_dir():
        raise FileNotFoundError(root / "protocol")
    paths = [p for p in (root / "protocol").rglob("*")
             if p.is_file() and p.name != ".DS_Store" and "__pycache__" not in p.parts]
    paths += (root / "called_shot").glob("*.py")
    rels = sorted({p.relative_to(root).as_posix() for p in paths} - {"protocol/MANIFEST.sha256"})
    text = "".join(f"{hashlib.sha256((root / r).read_bytes()).hexdigest()}  {r}\n" for r in rels)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_frozen(path: Path) -> str:
    path = Path(path)
    if not path.is_file():
        raise RunRefusal(f"no frozen hash at {path.name}; nothing was sent")
    words = path.read_text().split()
    frozen = words[0].lower() if words else ""
    if len(frozen) != 64 or any(c not in "0123456789abcdef" for c in frozen):
        raise RunRefusal(f"{path.name} does not start with a sha256; nothing was sent")
    return frozen


# ---------------------------------------------------------------------------------------------- money

@dataclass(frozen=True)
class Limits:
    stop_usd: float
    key_usd: dict      # vendor -> dollars, or None when the operator has not entered one


def limits_from(settings: dict, override: dict | None = None) -> Limits:
    try:
        gbp, rate = float(settings["stage0_stop_gbp"]), float(settings["gbp_usd_for_stop"])
    except (KeyError, TypeError, ValueError):
        raise RunRefusal("settings.json needs stage0_stop_gbp and gbp_usd_for_stop") from None
    if gbp <= 0 or rate <= 0:
        raise RunRefusal("stage0_stop_gbp and gbp_usd_for_stop must be positive")
    keys = {v: settings[v].get("key_limit_usd") for v in VENDORS if v in settings}
    keys.update(override or {})
    return Limits(gbp * rate, keys)


def smoke_spend(smoke_dir: Path, settings: dict) -> tuple[float, dict]:
    """(total dollars from smoke/spend.json, dollars by vendor re-priced from the smoke replies on disk).
    The ledger is the total's source; the replies say whose key paid."""
    smoke_dir = Path(smoke_dir)
    f = smoke_dir / "spend.json"
    total = float(json.loads(f.read_text())["usd"]) if f.is_file() else 0.0
    by_vendor = {v: 0.0 for v in VENDORS}
    for raw in smoke_dir.glob("*/held/*/raw/*.json"):
        v = raw.parent.parent.name
        if v not in by_vendor:
            continue
        r = json.loads(raw.read_text())
        p = settings[v]["price_usd_per_mtok"]["batch"]
        by_vendor[v] += ((r.get("input_tokens") or 0) * p["in"] + (r.get("output_tokens") or 0) * p["out"]) / 1e6
    return total, by_vendor


def _atomic_write(path: Path, obj) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class RunState:
    """The run's files and its money rule, shared by the vendors' threads."""

    def __init__(self, run_dir: Path, limits: Limits, smoke_total: float, smoke_by_vendor: dict):
        self.dir = Path(run_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.limits, self.smoke_total, self.smoke_by_vendor = limits, smoke_total, smoke_by_vendor
        self.lock = threading.RLock()
        self.reserved = {v: 0.0 for v in VENDORS}
        self.refusal = ""
        self._batches = self._read("batches.json", {"batches": []})["batches"]
        self._spend = {self._key(e): e for e in self._read("spend.json", {"entries": []})["entries"]}
        self._summary = self._read("summary.json", {})

    def _read(self, name, default):
        f = self.dir / name
        return json.loads(f.read_text()) if f.is_file() else default

    @staticmethod
    def _key(e):
        return f"{e['vendor']}|{e['pass']}|{e['attempt']}|{e['batch_id']}"

    # batches ----------------------------------------------------------------------------------------------

    def batches_for(self, vendor, pass_no, attempt):
        with self.lock:
            return [(b["batch_id"], list(b["codes"])) for b in self._batches
                    if (b["vendor"], b["pass"], b["attempt"]) == (vendor, pass_no, attempt)]

    def add_batch(self, vendor, pass_no, attempt, batch_id, codes, cap):
        with self.lock:
            if any(b["vendor"] == vendor and b["batch_id"] == batch_id for b in self._batches):
                return
            self._batches.append({"vendor": vendor, "pass": pass_no, "attempt": attempt, "batch_id": batch_id,
                                  "cap": cap, "codes": list(codes)})
            _atomic_write(self.dir / "batches.json", {"batches": self._batches})

    # spend ------------------------------------------------------------------------------------------------

    def spent_vendor(self, vendor, pass_no=None) -> float:
        with self.lock:
            return sum(e["usd"] for e in self._spend.values()
                       if e["vendor"] == vendor and pass_no in (None, e["pass"]))

    def spent_real(self, pass_no=None) -> float:
        with self.lock:
            return sum(e["usd"] for e in self._spend.values() if pass_no in (None, e["pass"]))

    def spent_total(self) -> float:
        return self.smoke_total + self.spent_real()

    def spent_on_key(self, vendor) -> float:
        return self.smoke_by_vendor.get(vendor, 0.0) + self.spent_vendor(vendor)

    def reserve(self, vendor, usd, force=False) -> bool:
        """Hold the price of work about to be (or already) in flight; refuse when it would pass the stop or the
        vendor's key limit. force records work already sent, which cannot be taken back."""
        with self.lock:
            if not force:
                limit = self.limits.key_usd.get(vendor)
                if limit is None:
                    self.refusal = f"{vendor} has no key limit"
                    return False
                if self.spent_total() + sum(self.reserved.values()) + usd > self.limits.stop_usd + _EPS:
                    self.refusal = "the total stop"
                    return False
                if self.spent_on_key(vendor) + self.reserved[vendor] + usd > limit + _EPS:
                    self.refusal = f"{vendor}'s key limit"
                    return False
            self.reserved[vendor] += usd
            return True

    def collected(self, vendor, pass_no, attempt, batch_id, usd, tokens_in, tokens_out, released):
        with self.lock:
            self.reserved[vendor] = max(0.0, self.reserved[vendor] - released)
            e = {"vendor": vendor, "pass": pass_no, "attempt": attempt, "batch_id": batch_id,
                 "usd": round(usd, 6), "tokens_in": tokens_in, "tokens_out": tokens_out}
            self._spend[self._key(e)] = e
            by = {}
            for x in self._spend.values():
                v = by.setdefault(x["vendor"], {})
                v[f"pass{x['pass']}"] = round(v.get(f"pass{x['pass']}", 0.0) + x["usd"], 6)
            _atomic_write(self.dir / "spend.json", {
                "smoke_usd": round(self.smoke_total, 6), "spent_usd_total": round(self.spent_total(), 6),
                "by_vendor": by, "entries": list(self._spend.values())})

    def save_summary(self, vendor, pass_no, summary: harness.Summary, attempt=None):
        with self.lock:
            name = f"{vendor}|pass{pass_no}" + (f"|attempt{attempt}" if attempt else "")
            self._summary[name] = {k: getattr(summary, k) for k in (
                "sent", "valid", "refused", "retried", "cut_off", "missing", "tokens_in", "tokens_out",
                "stopped_for_money")} | {"spent_usd": round(summary.spent_usd, 6)}
            _atomic_write(self.dir / "summary.json", self._summary)

    # decisions --------------------------------------------------------------------------------------------

    def decisions(self) -> dict:
        return self._read("decisions.json", {"raise_cap": {}, "accept_gaps": {}, "key_limit_override": {}})

    def save_decisions(self, d: dict):
        with self.lock:
            _atomic_write(self.dir / "decisions.json", d)


class VendorLedger:
    """RunState seen from one vendor and pass: the object the harness's ledger hooks call."""

    def __init__(self, state: RunState, vendor: str, pass_no: int, cap: int):
        self.state, self.vendor, self.pass_no, self.cap = state, vendor, pass_no, cap

    def batches(self, attempt):
        return self.state.batches_for(self.vendor, self.pass_no, attempt)

    def submitted(self, attempt, batch_id, codes):
        self.state.add_batch(self.vendor, self.pass_no, attempt, batch_id, codes, self.cap)

    def reserve(self, usd, force=False):
        return self.state.reserve(self.vendor, usd, force)

    def collected(self, attempt, batch_id, usd, tokens_in, tokens_out, released):
        self.state.collected(self.vendor, self.pass_no, attempt, batch_id, usd, tokens_in, tokens_out, released)


# ---------------------------------------------------------------------------------------------- the images

def group_manifest(entries, rows, release: Path) -> dict:
    """images.json's content from items.manifest's rows: per item its study code, variant, opaque item code and
    each image's sha256, pixel size, byte size and source path relative to the release."""
    release = Path(release)
    by_code = {}
    for r in rows:
        by_code.setdefault(r["code"], []).append(r)
    out = []
    for e in entries:
        code = study_items.item_code(e)
        imgs = []
        for r in by_code[code]:
            src = e.panel if r["index"] == -1 else e.clip
            imgs.append({"index": r["index"], "sha256": r["sha256"], "size": list(r["size"]),
                         "bytes": Path(r["path"]).stat().st_size, "source": Path(src).relative_to(release).as_posix()})
        out.append({"code": e.study_code, "variant": e.variant, "item_code": code, "images": imgs})
    ffmpeg = {r["ffmpeg"] for r in rows}
    if len(ffmpeg) != 1:
        raise ValueError("the frames were cut by more than one ffmpeg build")
    n_images = sum(len(i["images"]) for i in out)
    return {"ffmpeg": ffmpeg.pop(), "items": out,
            "totals": {"items": len(out), "images": n_images,
                       "bytes": sum(i["bytes"] for it in out for i in it["images"])}}


def verify_images(built, doc: dict) -> None:
    """Refuse unless every image about to be sent hashes to what images.json lists, in the same order."""
    want = {r["item_code"]: [i["sha256"] for i in r["images"]] for r in doc["items"]}
    if set(want) != {i.code for i in built}:
        raise ImagesMismatch("the items to send are not the items protocol/images.json lists")
    for it in built:
        got = [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in it.image_paths]
        if got != want[it.code]:
            raise ImagesMismatch(f"an image of item {it.code} differs from protocol/images.json; nothing was sent")


def plan_entries(release: Path) -> list:
    plan = study_items.study_plan(release)
    return [e for v in VARIANTS for e in plan[v]]


def build_prompts(root: Path) -> dict:
    inst = Path(root) / "protocol" / "instrument"
    return {v: prompts.build_prompt(sorted((inst / v).glob("*.txt")),
                                    (Path(root) / "protocol" / "wrappers" / f"{WRAPPER[v]}.txt").read_text())
            for v in VARIANTS}


def load_items(release: Path, root: Path = REPO, work_dir: Path | None = None, check_images: bool = True):
    """The 171 items as they would be sent, cut into frames/ and checked against protocol/images.json."""
    root = Path(root)
    entries = plan_entries(release)
    if len(entries) != EXPECTED_ITEMS:
        raise RunRefusal(f"the release lists {len(entries)} items, not {EXPECTED_ITEMS}")
    built = study_items.build(entries, work_dir or root / "frames", build_prompts(root), prompts.banned_terms(release))
    if check_images:
        f = root / "protocol" / "images.json"
        if not f.is_file():
            raise RunRefusal("protocol/images.json is missing; run the images command first")
        verify_images(built, json.loads(f.read_text()))
    return built


def write_images(release: Path, out: Path, root: Path = REPO, work_dir: Path | None = None) -> dict:
    entries = plan_entries(release)
    rows = study_items.manifest(entries, work_dir or Path(root) / "frames")
    doc = group_manifest(entries, rows, release)
    Path(out).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return doc


# ---------------------------------------------------------------------------------------------- the counts

def _retriable(message: str) -> bool:
    return " HTTP 429" in message or " HTTP 5" in message or message.startswith("network error")


def _post_count(adapter, url, payload, field, sleep) -> int:
    for n in range(6):
        try:
            return int(json.loads(adapter._json("POST", url, payload))[field])
        except vendors.VendorError as e:
            if n == 5 or not _retriable(str(e)):
                raise
            sleep(2 ** n)
    raise AssertionError("unreachable")


def count_anthropic(a, item, sleep=time.sleep) -> int:
    body = a.build_body(item)
    return _post_count(a, f"{a.base}/v1/messages/count_tokens",
                       {"model": a.model, "messages": body["messages"]}, "input_tokens", sleep)


def count_openai(a, item, sleep=time.sleep) -> int:
    body = a.build_body(item)
    return _post_count(a, f"{a.base}/v1/responses/input_tokens",
                       {"model": a.model, "input": body["input"]}, "input_tokens", sleep)


def count_google(a, item, sleep=time.sleep) -> int:
    body = a.build_body(item)
    request = {"model": f"models/{a.model}", "contents": body["contents"],
               "generationConfig": {"mediaResolution": body["generationConfig"]["mediaResolution"]}}
    return _post_count(a, f"{a.base}/v1beta/models/{a.model}:countTokens", {"generateContentRequest": request},
                       "totalTokens", sleep)


# xAI's tokenizer endpoint takes text only, so it cannot count an image: its figure stays an estimate.
COUNTERS = {"anthropic": count_anthropic, "openai": count_openai, "google": count_google, "xai": None}
COUNT_ENDPOINT = {"anthropic": "POST /v1/messages/count_tokens", "openai": "POST /v1/responses/input_tokens",
                  "google": "POST /v1beta/models/{model}:countTokens", "xai": None}


def item_ceiling_usd(adapter, item, counted: int | None) -> float:
    """What sending the item costs if every reply ran to its cap, from the vendor's own count when there is one."""
    if counted is None:
        return adapter.estimate_usd(item)
    return (counted * adapter.price["in"] + adapter._output_ceiling() * adapter.price["out"]) / 1e6


class Priced:
    """A vendor adapter whose pre-send price uses the vendor's own input count; everything else passes through."""

    def __init__(self, adapter, counted: dict | None):
        self._adapter, self._counted = adapter, counted

    def estimate_usd(self, item):
        return item_ceiling_usd(self._adapter, item, (self._counted or {}).get(item.code))

    def __getattr__(self, name):
        return getattr(self._adapter, name)

    def __setattr__(self, name, value):
        # The harness sets the attempt on whatever it is handed; it must reach the adapter that builds the request.
        if name in ("_adapter", "_counted"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._adapter, name, value)


def count_vendor(adapter, items, counter, sleep=time.sleep) -> dict:
    out = {"model": adapter.model, "route": adapter.route, "price_usd_per_mtok": dict(adapter.price),
           "output_ceiling_tokens_per_item": adapter._output_ceiling()}
    if counter is None:
        out |= {"method": "estimate", "source": "the adapter's estimate: 4 characters a token and its image formula",
                "per_item": None, "input_tokens": None,
                "ceiling_usd": sum(adapter.estimate_usd(i) for i in items)}
        return out
    per_item = {}
    for it in items:
        n = counter(adapter, it, sleep)
        if n <= 0:
            raise RunRefusal(f"{adapter.name} counted {n} input tokens for an item")
        per_item[it.code] = n
    out |= {"method": "count", "source": COUNT_ENDPOINT[adapter.name], "per_item": per_item,
            "input_tokens": sum(per_item.values()),
            "ceiling_usd": sum(item_ceiling_usd(adapter, it, per_item[it.code]) for it in items)}
    return out


# ---------------------------------------------------------------------------------------------- the stage

def _raw(held: Path, vendor: str, pass_no: int, code: str, attempt: int):
    f = Path(held) / vendor / f"pass{pass_no}" / "raw" / f"{code}-{attempt}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


def cut_off_count(held, vendor, items, pass_no=1) -> int:
    """Cut-off replies over the vendor's items, first sends and retries together (a third attempt is the
    decision's own and is not counted)."""
    n = 0
    for it in items:
        for attempt in (1, 2):
            r = _raw(held, vendor, pass_no, it.code, attempt)
            n += bool(r and r["truncated"])
    return n


def still_cut_off(held, vendor, items, pass_no=1) -> list:
    """Items with no valid reply in attempts 1 and 2 whose last reply was cut off."""
    out = []
    for it in items:
        recs = [r for r in (_raw(held, vendor, pass_no, it.code, a) for a in (1, 2)) if r]
        if recs and not any(r["valid"] for r in recs) and recs[-1]["truncated"]:
            out.append(it)
    return out


def pass_finished(held, vendor, items, pass_no) -> bool:
    """Every item has a valid reply or has had its retry."""
    for it in items:
        recs = [r for r in (_raw(held, vendor, pass_no, it.code, a) for a in (1, 2, 3)) if r]
        if not (any(r["valid"] for r in recs) or any(r["attempt"] >= 2 for r in recs)):
            return False
    return True


class Stage:
    def __init__(self, *, settings, arm, items, held, run_dir, smoke_dir, out=None, make=vendors.make,
                 root=REPO, key_override=None, poll_seconds=60.0, max_wait_seconds=50 * 3600.0, sleep=None,
                 phash=None):
        self.settings, self.arm, self.items = settings, arm, items
        self.held, self.root = Path(held), Path(root)
        self.out, self.make = out or sys.stdout, make
        self.poll_seconds, self.max_wait_seconds, self.sleep = poll_seconds, max_wait_seconds, sleep
        self.phash = phash or protocol_hash(self.root)
        self.key_override = dict(key_override or {})
        self.run_dir = Path(run_dir)
        total, by_vendor = smoke_spend(smoke_dir, settings)
        self.state = RunState(run_dir, limits_from(settings, self.key_override), total, by_vendor)
        self.counts: dict = {}
        self.print_lock = threading.Lock()
        frozen_arm = settings.get("frozen_arm")
        if frozen_arm is not None and arm != frozen_arm:
            raise RunRefusal(f"settings.json freezes the arm {frozen_arm!r}; the run sends no other")
        for v in VENDORS:
            if arm not in settings[v]["arms"]:
                raise RunRefusal(f"{v} has no arm called {arm!r} in settings.json")

    # small helpers ----------------------------------------------------------------------------------------

    def emit(self, **kv):
        with self.print_lock:
            for k, v in kv.items():
                print(f"{k}: {v}", file=self.out)

    def adapter(self, vendor, pass_no, cap=None):
        arm = dict(self.settings[vendor]["arms"][self.arm])
        if cap:
            arm["cap"] = cap
        return self.make(vendor, arm, pass_no=pass_no, settings=self.settings)

    def priced(self, vendor, pass_no, cap=None):
        return Priced(self.adapter(vendor, pass_no, cap), self.counts.get(vendor, {}).get("per_item"))

    def _names(self, names):
        names = list(names or VENDORS)
        bad = [n for n in names if n not in VENDORS]
        if bad:
            raise RunRefusal(f"unknown vendor {bad[0]!r}")
        return names

    def _identity(self, frozen):
        f = self.run_dir / "run.json"
        now = {"arm": self.arm, "protocol_sha256": self.phash, "frozen_sha256": frozen}
        if f.is_file():
            if json.loads(f.read_text()) != now:
                raise RunRefusal("this run began at another arm or hash; start a new run folder to change it")
        else:
            _atomic_write(f, now)

    def _check_money_keys(self, names):
        for v in names:
            if self.state.limits.key_usd.get(v) is None:
                raise RunRefusal(f"{v} has no key limit: enter its prepaid balance as key_limit_usd in "
                                 f"protocol/settings.json (or pass --key-limit {v}=<dollars>) before it runs")

    def _begin(self, names, frozen_file):
        frozen = read_frozen(frozen_file)
        if frozen != self.phash:
            raise RunRefusal("the protocol hash is not the frozen one; nothing was sent")
        self._check_money_keys(names)
        counts_file = self.run_dir / "counts.json"
        if not counts_file.is_file():
            raise RunRefusal("no token counts yet: run the count command first")
        doc = json.loads(counts_file.read_text())
        if doc["protocol_sha256"] != self.phash or doc["arm"] != self.arm:
            raise RunRefusal("run/counts.json was written at another hash or arm; run the count command again")
        if doc["item_codes"] != sorted(i.code for i in self.items):
            raise RunRefusal("run/counts.json lists other items; run the count command again")
        self.counts = doc["vendors"]
        self._identity(frozen)
        if self.key_override:
            d = self.state.decisions()
            d["key_limit_override"] = {**d.get("key_limit_override", {}), **self.key_override}
            self.state.save_decisions(d)
        return frozen

    # count ------------------------------------------------------------------------------------------------

    def count(self, names=None, counters=None) -> dict:
        names = self._names(names)
        counters = COUNTERS if counters is None else counters
        sleep = self.sleep or time.sleep
        with cf.ThreadPoolExecutor(len(names)) as ex:
            futs = {v: ex.submit(count_vendor, self.adapter(v, 1), self.items, counters.get(v), sleep) for v in names}
            got = {v: f.result() for v, f in futs.items()}
        doc = {"protocol_sha256": self.phash, "arm": self.arm, "items": len(self.items),
               "item_codes": sorted(i.code for i in self.items), "stop_usd": self.state.limits.stop_usd,
               "vendors": got,
               "pass_ceiling_usd_all_vendors": round(sum(g["ceiling_usd"] for g in got.values()), 4)}
        self.run_dir.mkdir(parents=True, exist_ok=True)
        _atomic_write(self.run_dir / "counts.json", doc)
        self.counts = got
        for v, g in got.items():
            self.emit(vendor=v, method=g["method"], items=len(self.items),
                      input_tokens=g["input_tokens"] if g["input_tokens"] is not None else "n/a",
                      ceiling_usd=f"{g['ceiling_usd']:.4f}", key_limit_usd=self.state.limits.key_usd.get(v))
        self.emit(pass_ceiling_usd_all_vendors=f"{doc['pass_ceiling_usd_all_vendors']:.4f}",
                  stop_usd=f"{self.state.limits.stop_usd:.2f}", smoke_usd=f"{self.state.smoke_total:.4f}")
        return doc

    # one vendor, one pass -----------------------------------------------------------------------------------

    def _kw(self, frozen, buf):
        return dict(protocol_sha256=self.phash, frozen_sha256=frozen, out=buf, poll_seconds=self.poll_seconds,
                    max_wait_seconds=self.max_wait_seconds, sleep=self.sleep)

    def _one_pass(self, vendor, pass_no, frozen, cap=None):
        buf = io.StringIO()
        v = self.priced(vendor, pass_no, cap)
        ledger = VendorLedger(self.state, vendor, pass_no, v.cap)
        try:
            s = harness.run_batch(self.items, v, held_dir=self.held / vendor / f"pass{pass_no}", ledger=ledger,
                                  pass_no=pass_no, **self._kw(frozen, buf))
            self.state.save_summary(vendor, pass_no, s)
            return vendor, s, buf.getvalue(), None
        except harness.BatchTimeout as e:
            self.state.save_summary(vendor, pass_no, e.summary)
            return vendor, e.summary, buf.getvalue(), e
        except Exception as e:  # one vendor's failure is reported and must not stop the others
            return vendor, None, buf.getvalue(), e

    def _report(self, vendor, s, log, err) -> int:
        if log.strip():
            with self.print_lock:
                print(log.strip(), file=self.out)
        if isinstance(err, harness.BatchTimeout):
            self.emit(vendor=vendor, unfinished_batches=len(err.batch_ids),
                      message="batches still running; re-run the same command to collect")
            return 3
        if err is not None:
            self.emit(vendor=vendor, error=f"{type(err).__name__}: {err}")
            return 2 if isinstance(err, (RunRefusal, harness.Refusal)) else 1
        if s.stopped_for_money:
            self.emit(vendor=vendor, stopped_because=self.state.refusal or "the money rule")
            return 5
        return 0

    # pass 1 -----------------------------------------------------------------------------------------------

    def pass1(self, names=None, frozen_file=None) -> int:
        names = self._names(names)
        frozen = self._begin(names, frozen_file or self.root / "FROZEN.sha256")
        code = 0
        with cf.ThreadPoolExecutor(len(names)) as ex:
            futs = [ex.submit(self._one_pass, v, 1, frozen) for v in names]
            for f in cf.as_completed(futs):
                code = max(code, self._report(*f.result()))
        self._totals()
        paused = self._paused(names)
        if paused:
            self.emit(pause="pass 2 waits for a cut-off decision: " + ", ".join(f"{v} ({n})" for v, n in paused.items()))
        return code

    # pass 2 -----------------------------------------------------------------------------------------------

    def _paused(self, names, d=None) -> dict:
        d = d or self.state.decisions()
        out = {}
        for v in names:
            if not pass_finished(self.held, v, self.items, 1):
                continue
            n = cut_off_count(self.held, v, self.items)
            if n >= CUT_OFF_PAUSE and v not in d["raise_cap"] and v not in d["accept_gaps"]:
                out[v] = n
        return out

    def _totals(self):
        s = self.state
        self.emit(spent_usd_total=f"{s.spent_total():.4f}", smoke_usd=f"{s.smoke_total:.4f}",
                  stop_usd=f"{s.limits.stop_usd:.2f}")

    def pass2(self, names=None, frozen_file=None, raise_cap=None, accept_gaps=()) -> int:
        names = self._names(names)
        raise_cap, accept_gaps = dict(raise_cap or {}), list(accept_gaps)
        frozen = self._begin(names, frozen_file or self.root / "FROZEN.sha256")
        for v in names:
            if not pass_finished(self.held, v, self.items, 1):
                raise RunRefusal(f"{v}'s pass 1 is not finished; re-run pass1 first")
        d = self.state.decisions()
        self._take_decisions(d, names, raise_cap, accept_gaps)
        self.state.save_decisions(d)
        paused = self._paused(names, d)
        if paused:
            self.emit(cut_off_pass1=", ".join(f"{v}={n}" for v, n in paused.items()))
            self.emit(pause="pass 2 is paused: each vendor listed needs --raise-cap <vendor>=<cap> or "
                            "--accept-gaps <vendor>; nothing was sent")
            return 4
        code = 0
        for v, info in d["raise_cap"].items():
            if v in names:
                code = max(code, self._third_attempt(v, info["cap"], frozen))
        if code:
            return code
        self._check_pass2_fits(names)
        for v in names:
            cap = d["raise_cap"].get(v, {}).get("cap")
            r = self._report(*self._one_pass(v, 2, frozen, cap))
            code = max(code, r)
            if r:
                break
        self._totals()
        return code

    def _take_decisions(self, d, names, raise_cap, accept_gaps):
        for v, cap in raise_cap.items():
            if v not in names:
                raise RunRefusal(f"--raise-cap {v}: {v} is not among the vendors of this command")
            n = cut_off_count(self.held, v, self.items)
            base = self.settings[v]["arms"][self.arm]["cap"]
            if n < CUT_OFF_PAUSE:
                raise RunRefusal(f"{v} had {n} cut-off replies in pass 1, under {CUT_OFF_PAUSE}; there is no pause to decide")
            if cap <= base:
                raise RunRefusal(f"--raise-cap {v}={cap} is not above its cap of {base}")
            old = d["raise_cap"].get(v)
            if old and old["cap"] != cap:
                raise RunRefusal(f"{v} was already given a raised cap of {old['cap']}; the decision is made once")
            if v in d["accept_gaps"]:
                raise RunRefusal(f"{v}'s gaps were already accepted; the decision is made once")
            d["raise_cap"][v] = {"cap": cap, "from_cap": base, "cut_off_pass1": n}
        for v in accept_gaps:
            if v not in names:
                raise RunRefusal(f"--accept-gaps {v}: {v} is not among the vendors of this command")
            n = cut_off_count(self.held, v, self.items)
            if n < CUT_OFF_PAUSE:
                raise RunRefusal(f"{v} had {n} cut-off replies in pass 1, under {CUT_OFF_PAUSE}; there is no pause to decide")
            if v in d["raise_cap"]:
                raise RunRefusal(f"{v} was already given a raised cap; the decision is made once")
            d["accept_gaps"][v] = {"cut_off_pass1": n}

    def _third_attempt(self, vendor, cap, frozen) -> int:
        todo = still_cut_off(self.held, vendor, self.items)
        if not todo:
            return 0
        buf = io.StringIO()
        v = self.priced(vendor, 1, cap)
        ledger = VendorLedger(self.state, vendor, 1, cap)
        self.emit(vendor=vendor, attempt=3, raised_cap=cap, items=len(todo))
        try:
            s = harness.run_attempt(todo, v, 3, held_dir=self.held / vendor / "pass1", ledger=ledger, pass_no=1,
                                    **self._kw(frozen, buf))
            self.state.save_summary(vendor, 1, s, attempt=3)
            return self._report(vendor, s, buf.getvalue(), None)
        except Exception as e:
            return self._report(vendor, getattr(e, "summary", None), buf.getvalue(), e)

    def _check_pass2_fits(self, names):
        s = self.state
        need = s.smoke_total + 2 * s.spent_real(1)
        if need > s.limits.stop_usd + _EPS:
            raise RunRefusal(f"pass 2 does not fit: smoke spend plus twice pass 1's real cost is ${need:.2f}, "
                             f"over the stop of ${s.limits.stop_usd:.2f}")
        for v in names:
            need = s.smoke_by_vendor.get(v, 0.0) + 2 * s.spent_vendor(v, 1)
            limit = s.limits.key_usd[v]
            if need > limit + _EPS:
                raise RunRefusal(f"pass 2 does not fit {v}'s key: ${need:.2f} against a limit of ${limit:.2f}")

    # status -----------------------------------------------------------------------------------------------

    def status(self):
        s = self.state
        for v in VENDORS:
            rec = [b for b in s._batches if b["vendor"] == v]
            done = [e for e in s._spend.values() if e["vendor"] == v]
            self.emit(vendor=v, batches_recorded=len(rec), batches_collected=len(done),
                      pass_usd=json.dumps({f"pass{p}": round(s.spent_vendor(v, p), 4) for p in (1, 2)}),
                      key_limit_usd=s.limits.key_usd.get(v))
        self._totals()


# ---------------------------------------------------------------------------------------------- the command line

def _pairs(values, what):
    out = {}
    for text in values or []:
        name, _, n = text.partition("=")
        try:
            out[name] = float(n) if what == "key" else int(n)
        except ValueError:
            raise RunRefusal(f"expected {what} as vendor=number, got {text!r}") from None
    return out


def build_parser():
    ap = argparse.ArgumentParser(prog="called_shot.run", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("images", "count", "pass1", "pass2", "status"):
        p = sub.add_parser(name)
        p.add_argument("--release", type=Path, help="the public release checkout (images, count, pass1, pass2)")
        p.add_argument("--arm", help="the settings arm named in the protocol (count, pass1, pass2, status)")
        p.add_argument("--held", type=Path, default=REPO / "held")
        p.add_argument("--run-dir", type=Path, default=REPO / "run")
        p.add_argument("--smoke-dir", type=Path, default=REPO / "smoke")
        p.add_argument("--frames", type=Path, default=REPO / "frames")
        p.add_argument("--vendors", help="comma-separated subset")
        p.add_argument("--frozen-file", type=Path, default=REPO / "FROZEN.sha256")
        p.add_argument("--poll-seconds", type=float, default=60.0)
        p.add_argument("--max-wait-hours", type=float, default=50.0)
        p.add_argument("--key-limit", action="append", metavar="VENDOR=USD",
                       help="the total put on a key, smoke spend included; overrides settings.json and is "
                            "recorded in decisions.json")
        if name == "images":
            p.add_argument("--out", type=Path, default=REPO / "protocol" / "images.json")
        if name == "pass2":
            p.add_argument("--raise-cap", action="append", metavar="VENDOR=CAP")
            p.add_argument("--accept-gaps", action="append", metavar="VENDOR")
    return ap


def main(argv=None, *, make=vendors.make, counters=None, loader=None, out=None, sleep=None) -> int:
    a = build_parser().parse_args(argv)
    out = out or sys.stdout
    try:
        if a.command == "images":
            if not a.release:
                raise RunRefusal("--release is required")
            doc = write_images(a.release, a.out, work_dir=a.frames)
            t = doc["totals"]
            print(f"items: {t['items']}\nimages: {t['images']}\nbytes: {t['bytes']}\nffmpeg: {doc['ffmpeg']}\n"
                  f"written: {a.out.name}", file=out)
            return 0
        if not a.arm:
            raise RunRefusal("--arm is required")
        settings = vendors.load_settings()
        names = a.vendors.split(",") if a.vendors else None
        items = []
        if a.command in ("count", "pass1", "pass2"):
            if not a.release:
                raise RunRefusal("--release is required")
            items = (loader or load_items)(a.release, REPO, a.frames)
        stage = Stage(settings=settings, arm=a.arm, items=items, held=a.held, run_dir=a.run_dir,
                      smoke_dir=a.smoke_dir, out=out, make=make, key_override=_pairs(a.key_limit, "key"),
                      poll_seconds=a.poll_seconds, max_wait_seconds=a.max_wait_hours * 3600, sleep=sleep)
        if a.command == "count":
            stage.count(names, counters)
            return 0
        if a.command == "status":
            stage.status()
            return 0
        if a.command == "pass1":
            return stage.pass1(names, a.frozen_file)
        return stage.pass2(names, a.frozen_file, _pairs(a.raise_cap, "cap"), a.accept_gaps or [])
    except (RunRefusal, harness.Refusal) as e:
        print(f"refused_because: {e}", file=out)
        return 2


if __name__ == "__main__":
    sys.exit(main())
