"""The paid run of the second stage: one entry point, hashed with the texts and settings it carries out.

    python3 -m stage1.run1 <command> [step] [--release <public release>] [options]

Commands
  images   Cut the 20 clips' frames into frames/stage1/ and write stage1/images.json (every image sent, by sha256)
           and stage1/a13-twelve.json (the clips that are also in the second sealed study). Free.
  smoke    Two clips that are in no study, every text, one batch per vendor and text. Needs only the first stage's
           hash pair. Writes stage1/smoke/report.md, which carries the reply text; nothing of it is printed.
  send     Send one step. Refuses unless both hash pairs match, every earlier step is complete or skipped, the money
           rule allows it and every image is the one images.json lists. Re-running resumes from the recorded batch
           ids and never sends an item that already has a batch.
  status   Counts and dollars from the ledger, nothing else.
  skip     Record that a skippable step will not run, with the reason; with --vendor, that one vendor's cell of
           V1 or V2 will not run (the panel may run on three vendors).
  record-external  Record money spent outside this runner (the Ask Rally month) so it counts against the stop.

smoke, send, skip and record-external hold the ledger's lock (stage1/ledgerlock.py) for their whole life and are
refused while another holds it; status and images do not take it.

Exit codes: 0 done, 1 error, 2 refused, 3 a batch was still running at the wait limit (re-run to collect), 5 stopped
by the money rule.

Money. The ledger is the first stage's RunState over stage1/. One stop of stop_gbp pounds at gbp_usd_for_stop covers
every vendor and every step of this stage (its smoke test included); each key also stays within its key limit, the
first stage's spend on that key counted. A submission is priced as if every reply ran to its cap.

Output is counts, tokens and dollars only. No reply, score, note or statistic of scores is printed here.
"""
import argparse
import concurrent.futures as cf
import io
import json
import sys
import threading
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path

from called_shot import harness, vendors
from called_shot import items as study_items
from called_shot import run as stage0
from called_shot.run import Limits, RunRefusal, RunState, VendorLedger
from stage1 import a6, arms, hashing, ledgerlock

REPO = Path(__file__).resolve().parent.parent
SETTINGS_FILE = "stage1/settings-stage1.json"
PRINTED_KEYS = frozenset({
    "vendor", "run", "step", "name", "state", "pass", "sent", "valid", "refused", "retried", "cut_off", "missing",
    "tokens_in", "tokens_out", "spent_usd", "stopped_for_money", "stopped_because",
    "spent_usd_total", "stop_usd", "key_limit_usd", "stage0_spent_usd", "batches_recorded", "batches_collected",
    "unfinished_batches", "refused_because", "error", "items", "images", "bytes", "written", "ffmpeg", "message",
    "cells", "text_id", "skipped", "external_usd_total",
})
_EPS = 1e-9
_ATTEMPTS = (1, 2, 3)
VENDOR_SKIPPABLE = ("V1", "V2")          # the steps that run per vendor and may drop one
LOCKED = ("smoke", "send", "skip", "record-external")     # every command that can spend or record


def _run_dir_name(run) -> str:
    return f"run-{run}" if isinstance(run, int) else str(run)


class Cell:
    """One (vendor, run) of a step: what to send, under which ledger key, and where its replies go."""

    def __init__(self, vendor, arm, persona, run, held):
        self.vendor, self.arm, self.persona, self.run, self.held = vendor, arm, persona, run, Path(held)
        self.pass_no = run if isinstance(run, int) else 1      # only Google's seed reads it
        self.key = f"{arm}-{persona or run}"


class Stage1:
    def __init__(self, settings, release=None, root=REPO, make=vendors.make, out=None, poll_seconds=60.0,
                 max_wait_seconds=50 * 3600.0, sleep=None, phash0=None, phash1=None, items_for=None):
        self.settings, self.release, self.root = settings, (Path(release) if release else None), Path(root)
        self.make, self.out = make, out or sys.stdout
        self.poll_seconds, self.max_wait_seconds, self.sleep = poll_seconds, max_wait_seconds, sleep
        self.phash0, self.phash1, self.items_for = phash0, phash1, items_for
        self.dir = self.root / "stage1"
        self.s1 = self._load_settings()
        self.print_lock = threading.Lock()
        self._built: dict = {}
        self._entries = self._banned = None
        s1 = self.s1
        frozen_arm = settings.get("frozen_arm")
        if s1["frozen_arm"] != frozen_arm:
            raise RunRefusal(f"the protocol freezes the arm {frozen_arm!r}; this stage sends {s1['frozen_arm']!r}")
        for v in stage0.VENDORS:
            if s1["frozen_arm"] not in settings[v]["arms"]:
                raise RunRefusal(f"{v} has no arm called {s1['frozen_arm']!r} in the protocol's settings")
        gbp, rate = float(s1["stop_gbp"]), float(s1["gbp_usd_for_stop"])
        if gbp <= 0 or rate <= 0:
            raise RunRefusal("stop_gbp and gbp_usd_for_stop must be positive")
        limits = Limits(gbp * rate, dict(s1["key_limit_usd"]))
        # Money spent outside the runner (the Ask Rally month) counts against the total stop and against no key.
        self.state = RunState(self.dir, limits, self._external_total(), dict(s1["stage0_spent_usd_by_key"]))

    def _external_total(self) -> float:
        f = self.dir / "decisions.json"
        recorded = json.loads(f.read_text(encoding="utf-8")).get("external_spend", []) if f.is_file() else []
        return float(sum(r["usd"] for r in recorded))

    def _load_settings(self) -> dict:
        f = self.root / SETTINGS_FILE
        if not f.is_file():
            raise RunRefusal(f"{SETTINGS_FILE} is missing")
        return json.loads(f.read_text(encoding="utf-8"))

    # printing ---------------------------------------------------------------------------------------------

    def emit(self, **kv):
        with self.print_lock:
            for k, v in kv.items():
                if k not in PRINTED_KEYS:
                    raise ValueError(f"{k!r} is not a key this run may print")
                print(f"{k}: {v}", file=self.out)

    def _emit_log(self, log: str):
        """The harness's counts-and-costs lines, passed through emit so they meet the same key list."""
        for line in log.splitlines():
            k, _, v = line.partition(": ")
            if k and k != "scale_points_used":      # the count of distinct scores a model used is a statistic of scores
                self.emit(**{k: v})

    # the hash pairs ---------------------------------------------------------------------------------------

    def _check_stage0(self) -> tuple[str, str]:
        phash0 = self.phash0 or stage0.protocol_hash(self.root)
        frozen0 = stage0.read_frozen(self.root / "FROZEN.sha256")
        if frozen0 != phash0:
            raise RunRefusal("the protocol hash is not the frozen one; nothing was sent")
        return phash0, frozen0

    def _check_stage1(self) -> None:
        try:
            frozen1 = stage0.read_frozen(self.dir / "FROZEN.sha256")
        except RunRefusal:
            raise RunRefusal("stage 1 has no frozen hash yet; nothing was sent") from None
        if frozen1 != (self.phash1 or hashing.stage1_hash(self.root)):
            raise RunRefusal("the stage 1 hash is not the frozen one; nothing was sent")

    # steps, runs and what counts as done ------------------------------------------------------------------

    def _cells(self, step: str) -> list[Cell]:
        """The step's (vendor, run) cells, leaving out any vendor recorded as skipped for this step."""
        spec = self.s1["runs"][step]
        base = self.dir / "replies"
        personas = spec.get("personas") == "all"
        cells = []
        for vendor in spec["vendors"]:
            if vendor in self._vendor_skips(step):
                continue
            for run in (list(arms.PERSONAS) if personas else spec["runs"]):
                cells.append(Cell(vendor, spec["arm"], run if personas else None, run,
                                  base / spec["arm"] / vendor / _run_dir_name(run)))
        return cells

    def _images_doc(self) -> dict | None:
        f = self.dir / "images.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None

    def _cell_complete(self, cell: Cell, codes: list[str]) -> bool:
        """Every item has a valid reply or has had its retry. Only the valid flag and the attempt number are read."""
        for code in codes:
            recs = []
            for attempt in _ATTEMPTS:
                f = cell.held / "raw" / f"{code}-{attempt}.json"
                if f.is_file():
                    r = json.loads(f.read_text(encoding="utf-8"))
                    recs.append((bool(r["valid"]), int(r["attempt"])))
            if not (any(v for v, _ in recs) or any(a >= 2 for _, a in recs)):
                return False
        return True

    def _external_done(self, step: str) -> bool:
        f = self.root / self.s1["external_steps"][step]
        if not f.is_file():
            return False
        return json.loads(f.read_text(encoding="utf-8")).get("status") in ("done", "not_run")

    def _skipped(self) -> set:
        """Steps recorded as skipped whole; a skip of one vendor in a step is not one of them."""
        return {r["step"] for r in self.state.decisions().get("skipped", []) if "vendor" not in r}

    def _vendor_skips(self, step: str) -> dict:
        return {r["vendor"]: r["reason"] for r in self.state.decisions().get("skipped", [])
                if r["step"] == step and "vendor" in r}

    def step_state(self, step: str) -> str:
        if step in self.s1.get("external_steps", {}):
            done = self._external_done(step)
        else:
            doc = self._images_doc()
            codes = [r["item_code"] for r in doc["items"]] if doc else []
            done = bool(codes) and all(self._cell_complete(c, codes) for c in self._cells(step))
        if done:
            return "complete"
        return "skipped" if step in self._skipped() else "open"

    def _check_order(self, step: str) -> None:
        for earlier in self.s1["steps"]:
            if earlier == step:
                return
            if self.step_state(earlier) == "open":
                raise RunRefusal(f"{self.s1['step_names'][earlier]} is not complete or skipped yet; "
                                 f"it comes before {self.s1['step_names'][step]}")

    # items ------------------------------------------------------------------------------------------------

    def _items(self, arm: str, persona: str | None):
        key = (arm, persona)
        if key not in self._built:
            if self.items_for is not None:
                built = self.items_for(arm, persona)
            else:
                if self.release is None:
                    raise RunRefusal("--release is required to build the items")
                if self._entries is None:
                    self._entries, self._banned = a6.entries(self.release), a6.banned_terms(self.release)
                built = arms.items(arm, self._entries, self.root / "frames" / "stage1", persona, self._banned)
            self._built[key] = built
        return self._built[key]

    # one run, many runs -----------------------------------------------------------------------------------

    def _adapter(self, cell: Cell):
        arm = dict(self.settings[cell.vendor]["arms"][self.s1["frozen_arm"]])
        return self.make(cell.vendor, arm, pass_no=cell.pass_no, settings=self.settings)

    def _one(self, cell: Cell, its, phash0: str, frozen0: str, ledger_key: str):
        buf = io.StringIO()
        adapter = self._adapter(cell)
        ledger = VendorLedger(self.state, cell.vendor, ledger_key, adapter.cap)
        try:
            s = harness.run_batch(its, adapter, protocol_sha256=phash0, frozen_sha256=frozen0, held_dir=cell.held,
                                  ledger=ledger, out=buf, poll_seconds=self.poll_seconds,
                                  max_wait_seconds=self.max_wait_seconds, sleep=self.sleep, pass_no=ledger_key)
            self.state.save_summary(cell.vendor, ledger_key, s)
            return cell, s, buf.getvalue(), None
        except harness.BatchTimeout as e:
            self.state.save_summary(cell.vendor, ledger_key, e.summary)
            return cell, e.summary, buf.getvalue(), e
        except Exception as e:  # one run's failure is reported and must not stop the others
            return cell, None, buf.getvalue(), e

    def _report(self, cell, s, log, err) -> int:
        self._emit_log(log)
        if isinstance(err, harness.BatchTimeout):
            self.emit(vendor=cell.vendor, run=cell.key, unfinished_batches=len(err.batch_ids),
                      message="batches still running; re-run the same command to collect")
            return 3
        if err is not None:
            self.emit(vendor=cell.vendor, run=cell.key, error=f"{type(err).__name__}: {err}")
            return 2 if isinstance(err, (RunRefusal, harness.Refusal)) else 1
        if s.stopped_for_money:
            self.emit(vendor=cell.vendor, run=cell.key, stopped_because=self.state.refusal or "the money rule")
            return 5
        return 0

    def _totals(self):
        self.emit(spent_usd_total=f"{self.state.spent_total():.4f}", stop_usd=f"{self.state.limits.stop_usd:.2f}")

    def _run_all(self, jobs, phash0, frozen0) -> int:
        """jobs: [(cell, items, ledger key)], all side by side."""
        code = 0
        with cf.ThreadPoolExecutor(max(1, len(jobs))) as ex:
            futs = [ex.submit(self._one, cell, its, phash0, frozen0, key) for cell, its, key in jobs]
            for f in cf.as_completed(futs):
                code = max(code, self._report(*f.result()))
        self._totals()
        return code

    # send -------------------------------------------------------------------------------------------------

    def send(self, step: str) -> int:
        phash0, frozen0 = self._check_stage0()
        self._check_stage1()
        if step in self.s1.get("external_steps", {}):
            raise RunRefusal(f"{self.s1['step_names'][step]} is not sent by this command")
        if step not in self.s1["runs"]:
            raise RunRefusal(f"unknown step {step!r}")
        if step in self._skipped():
            raise RunRefusal(f"{self.s1['step_names'][step]} was recorded as skipped")
        self._check_order(step)
        doc = self._images_doc()
        if doc is None:
            raise RunRefusal("stage1/images.json is missing; run the images command first")
        cells = self._cells(step)
        for v in {c.vendor for c in cells}:
            if self.state.limits.key_usd.get(v) is None:
                raise RunRefusal(f"{v} has no key limit in {SETTINGS_FILE}")
        jobs = []
        for cell in cells:
            its = self._items(cell.arm, cell.persona)
            stage0.verify_images(its, doc)
            jobs.append((cell, its, cell.key))
        return self._run_all(jobs, phash0, frozen0)

    # smoke ------------------------------------------------------------------------------------------------

    def _study_cells(self) -> set:
        plan = study_items.study_plan(self.release)
        cells = {e.cell for entries in plan.values() for e in entries}
        return cells | set(a6.load(self.release).cells)

    def _smoke_texts(self, vendor: str) -> list[str]:
        want = self.s1["smoke"]["texts"][vendor]
        if want == "all":
            return list(arms.TEXTS)
        if want == "personas":
            return [t for t in arms.TEXTS if t.startswith("P:")]
        return list(want)

    def smoke(self) -> int:
        phash0, frozen0 = self._check_stage0()
        if self.release is None:
            raise RunRefusal("--release is required")
        cells = list(self.s1["smoke"]["cells"])
        clash = sorted(set(cells) & self._study_cells())
        if clash:
            raise RunRefusal("a smoke clip is a clip of a study; nothing was sent")
        entries = [study_items._a11_clip_entry(self.release, "smoke", f"S{n}", cell, "a11_clip")
                   for n, cell in enumerate(cells, start=1)]
        base = self.dir / "smoke" / "replies"
        built, jobs = {}, []
        for vendor in self.s1["smoke"]["texts"]:
            for text_id in self._smoke_texts(vendor):
                if text_id not in built:
                    arm, persona = arms.text_for(text_id)
                    built[text_id] = self._smoke_items(arm, persona, entries)
                folder = text_id.replace(":", "-")
                cell = Cell(vendor, "smoke", None, folder, base / folder / vendor)
                cell.key = f"smoke-{folder}"
                jobs.append((cell, built[text_id], cell.key))
        code = self._run_all(jobs, phash0, frozen0)
        self._write_smoke_report(jobs, entries)
        self.emit(written="stage1/smoke/report.md", items=len(entries))
        return code

    def _smoke_items(self, arm, persona, entries):
        if self.items_for is not None:
            return self.items_for(arm, persona)
        if self._banned is None:
            self._banned = a6.banned_terms(self.release)
        return arms.items(arm, entries, self.root / "frames" / "stage1" / "smoke", persona, self._banned)

    def _write_smoke_report(self, jobs, entries):
        """The one file outside replies/ that holds reply text: the smoke clips are in no study, and the controller
        reads their replies in full."""
        cell_of = {study_items.item_code(e): e.cell for e in entries}
        lines = ["# Smoke report", "",
                 "The two clips here are in no study. This file holds their full replies and is read by hand.", ""]
        for cell, its, key in jobs:
            lines += [f"## {key} / {cell.vendor}", ""]
            for code in [i.code for i in its]:
                for attempt in _ATTEMPTS:
                    f = cell.held / "raw" / f"{code}-{attempt}.json"
                    if not f.is_file():
                        continue
                    r = json.loads(f.read_text(encoding="utf-8"))
                    status = ("refused" if r["refused"] else "truncated" if r["truncated"]
                              else "valid" if r["valid"] else "invalid")
                    lines += [f"### {cell_of.get(code, code)}, attempt {attempt}: {status}", "",
                              f"input tokens {r['input_tokens']}, output tokens {r['output_tokens']}, "
                              f"model {r['model']}", "", "```", r["text"] or "", "```", ""]
        out = self.dir / "smoke" / "report.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines), encoding="utf-8")

    # images -----------------------------------------------------------------------------------------------

    def images(self) -> int:
        if self.release is None:
            raise RunRefusal("--release is required")
        if (self.dir / "FROZEN.sha256").exists():
            raise RunRefusal("stage 1 is frozen; its images are not rewritten")
        entries = a6.entries(self.release)
        rows = study_items.manifest(entries, self.root / "frames" / "stage1")
        doc = stage0.group_manifest(entries, rows, self.release)
        (self.dir / "images.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        twelve = a6.a13_twelve(self.release)
        note = "The clips of the 20 that are also in the second sealed study's public map, by cell id."
        (self.dir / "a13-twelve.json").write_text(
            json.dumps({"note": note, "cells": twelve}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        t = doc["totals"]
        self.emit(items=t["items"], images=t["images"], bytes=t["bytes"], ffmpeg=doc["ffmpeg"],
                  cells=len(twelve), written="stage1/images.json")
        return 0

    # status and skip --------------------------------------------------------------------------------------

    def status(self) -> int:
        s = self.state
        for step in self.s1["steps"]:
            recorded = collected = 0
            if step in self.s1["runs"]:
                for c in self._cells(step):
                    recorded += sum(1 for b in s._batches if b["vendor"] == c.vendor and b["pass"] == c.key)
                    collected += sum(1 for e in s._spend.values() if e["vendor"] == c.vendor and e["pass"] == c.key)
            self.emit(step=step, name=self.s1["step_names"][step], state=self.step_state(step),
                      batches_recorded=recorded, batches_collected=collected)
        for v in stage0.VENDORS:
            self.emit(vendor=v, spent_usd=f"{s.spent_vendor(v):.4f}",
                      stage0_spent_usd=f"{s.smoke_by_vendor.get(v, 0.0):.4f}", key_limit_usd=s.limits.key_usd.get(v))
        self._totals()
        return 0

    def skip(self, step: str, reason: str, vendor: str | None = None) -> int:
        name = self.s1["step_names"].get(step, step)
        if vendor is None:
            if step not in self.s1["skippable"]:
                raise RunRefusal(f"{name} cannot be skipped")
        else:
            if step not in VENDOR_SKIPPABLE:
                raise RunRefusal(f"{name} cannot be skipped for one vendor")
            if vendor not in stage0.VENDORS:
                raise RunRefusal(f"unknown vendor {vendor!r}")
        if not (reason or "").strip():
            raise RunRefusal("skip needs a reason")
        d = self.state.decisions()
        recorded = d.setdefault("skipped", [])
        if all((r["step"], r.get("vendor")) != (step, vendor) for r in recorded):
            row = {"step": step, **({"vendor": vendor} if vendor else {}), "reason": reason.strip(),
                   "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            recorded.append(row)
            self.state.save_decisions(d)
        self.emit(step=step, state="skipped", **({"vendor": vendor} if vendor else {}))
        return 0

    def record_external(self, usd: float, reason: str) -> int:
        """Money spent outside this runner (the Ask Rally month): counted against the total stop, never a key."""
        if not usd > 0:
            raise RunRefusal("record-external needs a positive amount")
        if not (reason or "").strip():
            raise RunRefusal("record-external needs a reason")
        d = self.state.decisions()
        d.setdefault("external_spend", []).append(
            {"usd": float(usd), "reason": reason.strip(), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        self.state.save_decisions(d)
        self.state.smoke_total = self._external_total()
        self.emit(external_usd_total=f"{self.state.smoke_total:.4f}")
        self._totals()
        return 0


# ---------------------------------------------------------------------------------------------- the command line

def build_parser():
    ap = argparse.ArgumentParser(prog="stage1.run1", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("images", "smoke", "send", "status", "skip", "record-external"):
        p = sub.add_parser(name)
        p.add_argument("--release", type=Path, help="the public release checkout (images, smoke, send)")
        p.add_argument("--poll-seconds", type=float, default=60.0)
        p.add_argument("--max-wait-hours", type=float, default=50.0)
        if name in ("send", "skip"):
            p.add_argument("step")
        if name in ("skip", "record-external"):
            p.add_argument("--reason", required=True)
        if name == "skip":
            p.add_argument("--vendor", help="skip one vendor's cell of V1 or V2 only")
        if name == "record-external":
            p.add_argument("--usd", required=True, type=float)
    return ap


def main(argv=None, *, make=vendors.make, out=None, sleep=None, root=REPO, settings=None, phash0=None,
         phash1=None, items_for=None) -> int:
    a = build_parser().parse_args(argv)
    out = out or sys.stdout
    try:
        with (ledgerlock.hold(Path(root) / "stage1") if a.command in LOCKED else nullcontext()):
            stage = Stage1(settings or vendors.load_settings(), a.release, root, make=make, out=out,
                           poll_seconds=a.poll_seconds, max_wait_seconds=a.max_wait_hours * 3600, sleep=sleep,
                           phash0=phash0, phash1=phash1, items_for=items_for)
            if a.command == "send":
                return stage.send(a.step)
            if a.command == "skip":
                return stage.skip(a.step, a.reason, a.vendor)
            if a.command == "record-external":
                return stage.record_external(a.usd, a.reason)
            return getattr(stage, a.command)()
    except (RunRefusal, harness.Refusal, ledgerlock.LedgerBusy) as e:
        print(f"refused_because: {e}", file=out)
        return 2


if __name__ == "__main__":
    sys.exit(main())
