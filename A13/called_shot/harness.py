"""Sends items to one vendor under the frozen protocol, logs counts and costs only, and holds replies back."""
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path


class Refusal(Exception):
    """The harness will not send: wrong protocol hash."""


class BatchTimeout(Exception):
    """A batch was still running at max_wait_seconds. It is left uncollected and not retried: a second paid
    batch could duplicate one the vendor is still going to finish. The ids let a person collect it by hand."""

    def __init__(self, batch_ids: list[str], summary: "Summary"):
        super().__init__(f"batches still running after the wait limit: {', '.join(batch_ids)}")
        self.batch_ids, self.summary = batch_ids, summary


@dataclass(frozen=True)
class Item:
    code: str                       # opaque; never sent to a vendor
    text: str
    image_paths: tuple[str, ...]
    fields: tuple[str, ...]         # the JSON keys a valid reply must carry, e.g. ("q2",)
    labels: tuple[str, ...] = ()    # one text label per image, sent just before that image


@dataclass
class Summary:
    vendor: str
    sent: int = 0
    valid: int = 0
    refused: int = 0
    retried: int = 0
    cut_off: int = 0
    missing: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    spent_usd: float = 0.0
    scale_points_used: int = 0
    stopped_for_money: bool = False


_FENCE = re.compile(r"\A```json[ \t]*\r?\n(.*?)\r?\n?```\Z", re.S)
# Float sums of per-call prices can land a hair over a limit they equal exactly.
_EPS = 1e-9


def _parse(text: str, fields: tuple[str, ...]) -> tuple[dict | None, bool]:
    body = text.strip()
    fenced = False
    m = _FENCE.match(body)
    if m:
        body, fenced = m.group(1).strip(), True
    try:
        obj = json.loads(body)
    except (ValueError, RecursionError):
        return None, fenced
    if not isinstance(obj, dict):
        return None, fenced
    out = {}
    for f in fields:
        v = obj.get(f)
        if type(v) is not int or not 1 <= v <= 5:
            return None, fenced
        out[f] = v
    if isinstance(obj.get("note"), str):
        out["note"] = obj["note"]
    return out, fenced


def validate_reply(text: str, fields: tuple[str, ...]) -> dict | None:
    """The parsed reply when it is one JSON object carrying every field as a whole number 1 to 5, else None.
    A "note" string is kept when present; its absence does not invalidate the scores."""
    return _parse(text, fields)[0]


def _check_start(items, protocol_sha256, frozen_sha256):
    if not frozen_sha256 or protocol_sha256 != frozen_sha256:
        raise Refusal("the protocol hash is not the frozen one; nothing was sent")
    codes = [i.code for i in items]
    if len(set(codes)) != len(codes):
        raise ValueError("item codes must be unique")
    if any("/" in c or "\\" in c or c.startswith(".") for c in codes):
        raise ValueError("an item code must be usable as a file name")


def _attempt_path(held_dir: Path, code: str, attempt: int) -> Path:
    return Path(held_dir) / "raw" / f"{code}-{attempt}.json"


def _ensure_free(held_dir: Path, items, attempt: int):
    """Checked before any money is spent: a paid reply must never overwrite an earlier one."""
    (Path(held_dir) / "raw").mkdir(parents=True, exist_ok=True)
    for it in items:
        if _attempt_path(held_dir, it.code, attempt).exists():
            raise FileExistsError(_attempt_path(held_dir, it.code, attempt))


def _tally(summary: Summary, scales: set, vendor, item: Item, reply) -> tuple[dict | None, bool]:
    """Add one reply's counts and cost to the summary; return its parsed scores (None unless valid) and whether
    it was fenced."""
    parsed, fenced = (None, False)
    if reply is not None:
        summary.tokens_in += reply.input_tokens
        summary.tokens_out += reply.output_tokens
        summary.spent_usd += vendor.usd(reply)
        summary.cut_off += bool(reply.truncated)
        summary.refused += bool(reply.refused)
        parsed, fenced = _parse(reply.text, item.fields)
        if reply.truncated or reply.refused:
            parsed = None
    if parsed is not None:
        scales.update(parsed[f] for f in item.fields)
    return parsed, fenced


def _record(summary: Summary, scales: set, vendor, item: Item, attempt: int, reply, held_dir: Path,
            batch_id: str | None = None) -> bool:
    """Write the attempt's file, add its counts and cost, and say whether it carries a valid score."""
    parsed, fenced = _tally(summary, scales, vendor, item, reply)
    record = {
        "code": item.code, "attempt": attempt, "batch_id": batch_id, "answered": reply is not None,
        "model": reply.model if reply else None,
        "input_tokens": reply.input_tokens if reply else None,
        "output_tokens": reply.output_tokens if reply else None,
        "truncated": reply.truncated if reply else None,
        "refused": reply.refused if reply else None,
        "fenced": fenced, "valid": parsed is not None, "scores": parsed,
        "text": reply.text if reply else None, "raw": reply.raw if reply else None,
        "settings": getattr(vendor, "settings", None),
    }
    with open(_attempt_path(held_dir, item.code, attempt), "x", encoding="utf-8") as fh:
        json.dump(record, fh, indent=1, ensure_ascii=False, default=str)
    return parsed is not None


def _replay(summary: Summary, scales: set, vendor, item: Item, attempt: int, held_dir: Path) -> bool:
    """Count an attempt already held on disk, as a resumed run meets it; the file is not touched."""
    from called_shot.vendors import Reply
    rec = json.loads(_attempt_path(held_dir, item.code, attempt).read_text(encoding="utf-8"))
    reply = None
    if rec["answered"]:
        reply = Reply(rec["text"] or "", rec["input_tokens"], rec["output_tokens"], rec["model"] or "",
                      truncated=bool(rec["truncated"]), refused=bool(rec["refused"]), raw=rec["raw"] or "")
    return _tally(summary, scales, vendor, item, reply)[0] is not None


def _log(summary: Summary, out, pass_no):
    """Counts and costs only, as `key: value` lines; never a reply, a score, a note or a statistic of scores."""
    out = out or sys.stdout
    lines = [("vendor", summary.vendor)]
    if pass_no is not None:
        lines.append(("pass", pass_no))
    lines += [(k, getattr(summary, k)) for k in ("sent", "valid", "refused", "retried", "cut_off", "missing",
                                                 "tokens_in", "tokens_out")]
    lines += [("spent_usd", f"{summary.spent_usd:.4f}"), ("scale_points_used", summary.scale_points_used)]
    if summary.stopped_for_money:
        lines.append(("stopped_for_money", "yes"))
    for k, v in lines:
        print(f"{k}: {v}", file=out)


def run(items: list[Item], vendor, *, protocol_sha256: str, frozen_sha256: str, stop_usd: float,
        held_dir: Path, out=None, pass_no: int | None = None) -> Summary:
    """Raise Refusal unless the two hashes match; stop before a send that could pass stop_usd; retry a reply
    with no valid score once; write every reply under held_dir/raw; print counts and costs to out (default
    stdout), never a reply."""
    _check_start(items, protocol_sha256, frozen_sha256)
    summary, scales = Summary(vendor.name), set()
    for item in items:
        got = tried = False
        for attempt in (1, 2):
            if summary.spent_usd + vendor.estimate_usd(item) > stop_usd + _EPS:
                summary.stopped_for_money = True
                break
            _ensure_free(held_dir, [item], attempt)
            vendor.attempt = attempt
            reply = vendor.send(item)
            tried = True
            summary.sent += 1
            summary.retried += attempt == 2
            if _record(summary, scales, vendor, item, attempt, reply, held_dir):
                got = True
                break
        summary.valid += got
        summary.missing += tried and not got
        if summary.stopped_for_money:
            break
    summary.scale_points_used = len(scales)
    _log(summary, out, pass_no)
    return summary


def _chunks(items: list[Item], vendor) -> list[list[Item]]:
    chunks, cur, size = [], [], 0
    for it in items:
        n = vendor.request_bytes(it)
        if n > vendor.max_batch_bytes:
            raise ValueError(f"item {it.code} alone is over the batch size limit")
        if cur and size + n > vendor.max_batch_bytes:
            chunks.append(cur)
            cur, size = [], 0
        cur.append(it)
        size += n
    return chunks + ([cur] if cur else [])


def _batch_round(items, attempt, vendor, summary, scales, held_dir, poll_seconds, max_wait_seconds, sleep,
                 on_timeout) -> list[Item]:
    """Submit items in chunks, wait for each, record every answer; return the items with no valid score."""
    _ensure_free(held_dir, items, attempt)
    vendor.attempt = attempt
    submitted = []
    for chunk in _chunks(items, vendor):
        submitted.append((vendor.submit(chunk), chunk))
        summary.sent += len(chunk)
    waited, bad = 0.0, []
    for n, (bid, chunk) in enumerate(submitted):
        status = vendor.status(bid)
        while status not in ("done", "failed"):
            if waited >= max_wait_seconds:
                on_timeout([b for b, _ in submitted[n:]])
            sleep(poll_seconds)
            waited += poll_seconds
            status = vendor.status(bid)
        replies = vendor.collect(bid) if status == "done" else {}
        for item in chunk:
            if not _record(summary, scales, vendor, item, attempt, replies.get(item.code), held_dir, bid):
                bad.append(item)
    return bad


def run_batch(items: list[Item], vendor, *, protocol_sha256: str, frozen_sha256: str,
              stop_usd: float | None = None, held_dir: Path, out=None, poll_seconds: float = 60.0,
              max_wait_seconds: float = 26 * 3600, sleep=None, pass_no: int | None = None,
              ledger=None) -> Summary:
    """run()'s guarantees over a vendor's batch route: refuse on a hash mismatch; price the whole submission
    first and send nothing past stop_usd; split into submissions under vendor.max_batch_bytes; poll; write every
    reply whole under held_dir/raw; send cut-off or invalid items once more as one further batch; print counts
    and costs only.

    With a ledger (see _ledger_round) the money rule belongs to the ledger, stop_usd is unused, every batch id is
    recorded the moment it is submitted, and a re-run resumes from the recorded ids instead of sending again."""
    _check_start(items, protocol_sha256, frozen_sha256)
    if ledger is None and stop_usd is None:
        raise ValueError("stop_usd is required without a ledger")
    sleep = sleep or time.sleep
    summary, scales = Summary(vendor.name), set()

    def timed_out(ids):
        summary.scale_points_used = len(scales)
        _log(summary, out, pass_no)
        raise BatchTimeout(ids, summary)

    def priced(batch):
        if summary.spent_usd + sum(vendor.estimate_usd(i) for i in batch) > stop_usd + _EPS:
            summary.stopped_for_money = True
            return False
        return True

    args = (vendor, summary, scales, held_dir, poll_seconds, max_wait_seconds, sleep, timed_out)
    if ledger is not None:
        _ledgered(items, summary, args, ledger, rounds=(1, 2))
    elif items and priced(items):
        bad = _batch_round(items, 1, *args)
        if bad and priced(bad):
            summary.retried += len(bad)
            bad = _batch_round(bad, 2, *args)
        summary.missing = len(bad)
        summary.valid = len(items) - len(bad)
    summary.scale_points_used = len(scales)
    _log(summary, out, pass_no)
    return summary


def _ledgered(items, summary, args, ledger, rounds):
    """Run the given attempt numbers in turn, each over the items the one before left without a valid score."""
    bad, blocked = list(items), False
    for attempt in rounds:
        if not bad or blocked:
            break
        bad, blocked = _ledger_round(bad, attempt, *args, ledger)
    summary.stopped_for_money = blocked
    summary.missing = len(bad)
    summary.valid = len(items) - len(bad)


def _ledger_round(items, attempt, vendor, summary, scales, held_dir, poll_seconds, max_wait_seconds, sleep,
                  on_timeout, ledger) -> tuple[list[Item], bool]:
    """One attempt over items, resumable. `ledger` carries:
      batches(attempt) -> [(batch_id, [codes])]  batches already submitted for this attempt;
      submitted(attempt, batch_id, codes)        called straight after a submit, before any polling;
      reserve(usd, force=False) -> bool          check the money rule and hold the price of work in flight;
      collected(attempt, batch_id, usd, tokens_in, tokens_out, released)  a batch's real cost, once recorded.
    Items covered by a recorded batch are collected from it and never sent again; an attempt file already on
    disk is counted, not rewritten. Returns the items with no valid score (unsent ones included) and whether
    the money rule stopped a send."""
    held = Path(held_dir)
    vendor.attempt = attempt
    by_code = {i.code: i for i in items}
    submitted, covered, held_back = [], set(), {}
    for bid, codes in ledger.batches(attempt):
        chunk = [by_code[c] for c in codes if c in by_code]
        if chunk:
            submitted.append((bid, chunk))
            covered.update(i.code for i in chunk)
    for bid, chunk in submitted:
        if not all(_attempt_path(held, i.code, attempt).exists() for i in chunk):
            held_back[bid] = sum(vendor.estimate_usd(i) for i in chunk)
            ledger.reserve(held_back[bid], force=True)
    fresh = [i for i in items if i.code not in covered]
    unsent = []
    if fresh:
        _ensure_free(held, fresh, attempt)
        prices = {i.code: vendor.estimate_usd(i) for i in fresh}
        if ledger.reserve(sum(prices.values())):
            for chunk in _chunks(fresh, vendor):
                bid = vendor.submit(chunk)
                ledger.submitted(attempt, bid, [i.code for i in chunk])
                held_back[bid] = sum(prices[i.code] for i in chunk)
                submitted.append((bid, chunk))
        else:
            unsent = fresh
    summary.sent += sum(len(c) for _, c in submitted)
    if attempt > 1:
        summary.retried += sum(len(c) for _, c in submitted)
    waited, bad = 0.0, list(unsent)
    for n, (bid, chunk) in enumerate(submitted):
        before = (summary.spent_usd, summary.tokens_in, summary.tokens_out)
        replies = {}
        if not all(_attempt_path(held, i.code, attempt).exists() for i in chunk):
            status = vendor.status(bid)
            while status not in ("done", "failed"):
                if waited >= max_wait_seconds:
                    on_timeout([b for b, _ in submitted[n:]])
                sleep(poll_seconds)
                waited += poll_seconds
                status = vendor.status(bid)
            replies = vendor.collect(bid) if status == "done" else {}
        for item in chunk:
            if _attempt_path(held, item.code, attempt).exists():
                ok = _replay(summary, scales, vendor, item, attempt, held)
            else:
                ok = _record(summary, scales, vendor, item, attempt, replies.get(item.code), held, bid)
            if not ok:
                bad.append(item)
        ledger.collected(attempt, bid, summary.spent_usd - before[0], summary.tokens_in - before[1],
                         summary.tokens_out - before[2], held_back.get(bid, 0.0))
    return bad, bool(unsent)


def run_attempt(items: list[Item], vendor, attempt: int, *, protocol_sha256: str, frozen_sha256: str,
                held_dir: Path, ledger, out=None, poll_seconds: float = 60.0, max_wait_seconds: float = 26 * 3600,
                sleep=None, pass_no: int | None = None) -> Summary:
    """One further attempt (the protocol's single third attempt, at a raised cap) over items already tried
    twice. The same guarantees as run_batch: hash check, money rule through the ledger, batch ids recorded at
    submit, resumable, counts and costs only."""
    _check_start(items, protocol_sha256, frozen_sha256)
    sleep = sleep or time.sleep
    summary, scales = Summary(vendor.name), set()

    def timed_out(ids):
        summary.scale_points_used = len(scales)
        _log(summary, out, pass_no)
        raise BatchTimeout(ids, summary)

    args = (vendor, summary, scales, held_dir, poll_seconds, max_wait_seconds, sleep, timed_out)
    _ledgered(items, summary, args, ledger, rounds=(attempt,))
    summary.scale_points_used = len(scales)
    _log(summary, out, pass_no)
    return summary
