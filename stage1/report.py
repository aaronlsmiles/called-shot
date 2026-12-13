"""The second stage's one analysis: every arm's replies read once, each arm's figures and reading in the fixed words.

    python3 -m stage1.report --release <public release> [--replies DIR] [--out DIR] [--a13 FILE]

Refuses unless the protocol and this stage both match their frozen hashes, and refuses when findings.json exists:
the analysis runs once (--once is kept as a no-op alias).

Reads stage1/replies/<arm>/<vendor>/<run>/raw/<item code>-<attempt>.json (the harness's own layout) and writes
stage1/out/findings.json and stage1/out/findings.md. Nothing but "wrote <path>" and a count reaches the terminal.

Where the replies sit
  V   <vendor>/run-1, run-2             the vendor panel's two passes
  R   anthropic/run-3 .. run-6          R's runs 1 and 2 are V's anthropic passes 1 and 2; they are joined here
  R2  openai/run-3 .. run-6             R2's runs 1 and 2 are V's openai passes 1 and 2
  P, P2  <vendor>/<persona>             one run per persona
  C   anthropic/run-1, run-2            the cold prompt
  E   anthropic/<persona>/raw/<code>-1.json, one JSON object: text, q2 (1 to 5 or null), input_tokens,
      output_tokens, usd. The library asks the second question only, so E has no first-question figure.
  A   <product>/<agent>/raw/<code>-1.json, the same object as E's; "q1" may be added when that question was
      asked. An optional A/delivery.json {"delivery": "one_sheet"} labels a clip that went in as one sheet.
Item code to clip is recomputed from the ground set's entries, never read from a stored map.

Rules this file applies
  - A reply with no valid score after its retry is missing; the first valid attempt of an item is its reply.
  - R and P need six complete answers per clip (their spread needs all six), so a clip any run lacks leaves the arm's
    figures. Single-answer arms (a vendor's passes, C, E, A) take a clip's mean over the answers it has and miss a
    clip only when it has none. An arm missing more than two clips reads "failed"; one with no replies reads
    "not run". Neither is ever a zero.
  - The clips the second sealed study shares are used only inside figures over all 20. The outputs hold no per-clip
    row for any clip, and a guard refuses to write one that names them.
"""
import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from called_shot import items as study_items
from called_shot import run as stage0
from called_shot import score
from called_shot.score_stilldrawn import A11_DIRECTION
from stage1 import a6, arms, hashing
from stage1 import figures as f

REPO = Path(__file__).resolve().parent.parent
SEED = 20261203
QUESTIONS = ("q2", "q1")                      # Q2 is the verdict question; Q1 is printed beside it
VENDORS = stage0.VENDORS
ARM_ORDER = ("V", "R and P", "R2 and P2", "C", "E", "A", "W", "M")
MAX_MISSING = 2
NOT_RUN, FAILED, NOT_ASKED, OK = "not run", "failed", "not asked", "ok"
NOT_SHOWN = "Not shown"
# The band rule's six-rater floor belongs to the forecast's panel; the five-rater block reads the same bands.
BAND_RATERS = 6

SIZING_LINE = ("On 20 clips, two arms must differ by about 0.35 to 0.45 in correlation with the people before this "
               "set can tell them apart; smaller gaps go unseen more often than not.")
SCOPE = "on 20 clips rated by six people, one benchmark of silent five-second ink clips"
EVERY_BAND = ("Every band is a reading, not a test: with this many readings on 20 clips, some intervals will "
              "exclude 0 by chance.")

ADDS_SPREAD = "Personas add spread"
NO_MORE_SPREAD = "No more spread than asking again"
AGREE_BETTER, AGREE_WORSE = "Personas agree with people better", "Personas agree with people worse"
NO_DIFFERENCE = "No difference this set can show"
DIFFERENT_PEOPLE = "Personas stand for different people"
FOLLOWS_PEOPLE = "Persona spread follows the people's"
PAIRS_CLOSER = "Personas pair with people more closely than asking again"
CANNOT_SAVE_LABEL = "rises with any added variation; cannot save the route"
PAGE_HELPS, PAGE_HURTS, PAGE_NO_DIFF = "the page helps", "the page hurts", "no difference this set can show"
LIBRARY_BETTER, LIBRARY_WORSE = "better", "worse"
LIBRARY_NO_DIFF = "no difference this set can show"
ALT_TEST_LABEL = "20 items: almost no power"
PUBLISHED_ALPHA = {"q1": 0.2088, "q2": 0.4777}

_RAW_ATTEMPTS = (1, 2, 3)
_FLAT = {"E", "A"}


# ---------------------------------------------------------------- reading the replies
def _whole(v) -> bool:
    return type(v) is int and 1 <= v <= 5


class Replies:
    """The reply folders of one stage. Only an attempt's validity and its scores are read, never its text."""

    def __init__(self, root, codes):
        self.root, self.codes, self._cache = Path(root), list(codes), {}

    def _raw(self, ref) -> Path:
        arm, vendor, run = ref
        return self.root / arm / vendor / run / "raw"

    def has(self, *ref) -> bool:
        raw = self._raw(ref)
        return raw.is_dir() and any(raw.glob("*.json"))

    def any_run(self, arm, vendor) -> bool:
        base = self.root / arm / vendor
        return base.is_dir() and any(self.has(arm, vendor, p.name) for p in base.iterdir() if p.is_dir())

    def vendors(self, arm) -> list[str]:
        base = self.root / arm
        return sorted(p.name for p in base.iterdir() if p.is_dir() and self.any_run(arm, p.name)) if base.is_dir() else []

    def agents(self, arm) -> list[tuple[str, str, str]]:
        """Every (arm, vendor, agent) folder that holds replies, for the arms whose agents are not a fixed list."""
        found = []
        for vendor in self.vendors(arm):
            for p in sorted((self.root / arm / vendor).iterdir()):
                if p.is_dir() and self.has(arm, vendor, p.name):
                    found.append((arm, vendor, p.name))
        return found

    @staticmethod
    def _scores(rec, flat: bool):
        if not flat:
            s = rec.get("scores") if rec.get("valid") else None
            if isinstance(s, dict) and _whole(s.get("q1")) and _whole(s.get("q2")):
                return {k: s[k] for k in QUESTIONS}   # the harness keeps a model's optional "note" beside the scores
            return None
        if not _whole(rec.get("q2")):
            return None
        return {k: rec[k] for k in QUESTIONS if _whole(rec.get(k))}

    def read(self, ref) -> dict[str, np.ndarray]:
        if ref not in self._cache:
            out = {q: np.full(len(self.codes), np.nan) for q in QUESTIONS}
            raw = self._raw(ref)
            for i, code in enumerate(self.codes):
                for attempt in _RAW_ATTEMPTS:
                    path = raw / f"{code}-{attempt}.json"
                    if not path.is_file():
                        continue
                    try:
                        rec = json.loads(path.read_text(encoding="utf-8"))
                    except ValueError:
                        continue
                    got = self._scores(rec, ref[0] in _FLAT) if isinstance(rec, dict) else None
                    if got is not None:
                        for q, v in got.items():
                            out[q][i] = v
                        break
            self._cache[ref] = out
        return self._cache[ref]

    def answers(self, ref, question) -> np.ndarray:
        return self.read(ref)[question]

    def stack(self, refs, question) -> np.ndarray:
        """(runs, clips); a run with no folder is a row of NaN."""
        return np.vstack([self.answers(r, question) for r in refs])

    def n_valid(self, refs) -> int:
        return int(sum((~np.isnan(self.answers(r, "q2"))).sum() for r in refs))


def _mean_valid(stack: np.ndarray) -> np.ndarray:
    ok = ~np.isnan(stack)
    count = ok.sum(0)
    return np.where(count > 0, np.where(ok, stack, 0.0).sum(0) / np.maximum(count, 1), np.nan)


def _mean_complete(stack: np.ndarray) -> np.ndarray:
    """The mean of every run on a clip, NaN where any run lacks an answer."""
    return np.where(np.isnan(stack).any(0), np.nan, stack.mean(0))


def _above(iv) -> bool:
    return not math.isnan(iv[0]) and iv[0] > 0


def _below(iv) -> bool:
    return not math.isnan(iv[1]) and iv[1] < 0


def _plain(obj):
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return _plain(obj.tolist())
    if isinstance(obj, np.generic):
        return _plain(obj.item())
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


# ---------------------------------------------------------------- context
@dataclass
class Ctx:
    people: dict                  # question -> (raters, clips)
    raters: tuple
    rep: Replies
    alpha: object
    metric: np.ndarray | None
    edsl: dict | None = None
    rally: dict | None = None
    vendor_skips: dict | None = None        # vendor -> reason, from the per-vendor skips of V's steps

    def blocks(self):
        keep = [i for i, r in enumerate(self.raters) if r != "AARON"]
        yield "six_raters", self.people
        yield "five_recruited_raters", {q: m[keep] for q, m in self.people.items()}


def _per_question(ctx: Ctx, fn, asked=QUESTIONS) -> dict:
    return {block: {q: (fn(people[q], q) if q in asked else NOT_ASKED) for q in QUESTIONS}
            for block, people in ctx.blocks()}


def _arm(reading, blocks, **extra) -> dict:
    return {"state": OK, "reading": reading, **extra, **blocks}


def _headline(blocks) -> str:
    return blocks["six_raters"]["q2"]["reading"]


def _not_run(detail="no replies") -> dict:
    return {"state": NOT_RUN, "reading": NOT_RUN, "detail": detail}


def _failed(detail) -> dict:
    return {"state": FAILED, "reading": FAILED, "detail": detail}


# ---------------------------------------------------------------- V
def _v_refs(vendor):
    return [("V", vendor, "run-1"), ("V", vendor, "run-2")]


def _v_figures(arrays: dict, people: np.ndarray, metric) -> dict:
    pooled = score.pool_panel(arrays)
    n_vendors = len(pooled.kept)
    out = {"label": "a rehearsal on the ground set, not the forecast", "kept": list(pooled.kept),
           "dropped": list(pooled.dropped), "n_vendors": n_vendors}
    if not np.isfinite(pooled.scores).any():
        return {**out, "reading": "Undefined", "note": "no kept vendor has a score for any clip"}
    rd = score.readings(pooled.scores, people, n_boot=f.N_DRAWS, seed=SEED)
    out["n_clips_dropped"] = len(rd.pop("dropped_items"))
    if people.shape[0] < BAND_RATERS:
        out["note_bands"] = "the band rule's six-rater minimum is not applied in this block; the bands are the same"
    out["readings"] = rd
    try:
        word = score.verdict(rd["rho_ph"], rd["rho_hh"], BAND_RATERS, n_vendors, rd["panel_constant"])
    except ValueError:
        word = "undefined (a correlation is undefined)"
    out["reading"] = "Undefined" if word.startswith("undefined") else word
    rep = score.report(arrays, people)
    dis = rep["disagreement"]
    dis["n_clips"] = dis.pop("n")
    dis.pop("clips")
    rep["n_unanswered_clips"] = len(rep.pop("unanswered_items"))
    rep["alt_test_label"] = ALT_TEST_LABEL
    out["report"] = rep
    if metric is not None:
        ok = np.isfinite(pooled.scores)
        out["metric"] = {"name": "edge decay, the metric the second study registered", "direction": A11_DIRECTION,
                         "rho_oriented": A11_DIRECTION * score.spearman(pooled.scores[ok], metric[ok]),
                         "n_clips": int(ok.sum())}
    return out


def arm_v(ctx: Ctx) -> dict:
    """Every vendor in the frozen list is listed with its state: one with no replies reads "not run" (with its
    recorded skip reason, if any), one missing more than two clips reads "failed" and leaves the panel."""
    status, ran = {}, []
    for v in VENDORS:
        if ctx.rep.any_run("V", v):
            miss = int(np.isnan(_mean_valid(ctx.rep.stack(_v_refs(v), "q2"))).sum())
            status[v] = {"state": FAILED if miss > MAX_MISSING else OK, "reason": None, "clips_missing": miss}
            ran.append(v)
        else:
            status[v] = {"state": NOT_RUN, "reason": (ctx.vendor_skips or {}).get(v), "clips_missing": None}
    if not ran:
        return {**_not_run("no replies for any vendor"), "vendor_status": status}

    def fig(people, q):
        return _v_figures({v: ctx.rep.stack(_v_refs(v), q) for v in ran}, people, ctx.metric)

    blocks = _per_question(ctx, fig)
    return _arm(_headline(blocks), blocks, vendors=ran, vendor_status=status)


# ---------------------------------------------------------------- R and P, R2 and P2
def _r_refs(r_arm, vendor):
    return _v_refs(vendor) + [(r_arm, vendor, f"run-{k}") for k in (3, 4, 5, 6)]


def _p_refs(p_arm, vendor):
    return [(p_arm, vendor, p) for p in arms.PERSONAS]


def _rp_figures(P, R, people, question) -> dict:
    sg = f.spread_gap(P, R, SEED)
    sg["people_spread"] = float(f._per_clip_sd(people).mean())
    sg["reading"] = ADDS_SPREAD if _above(sg["interval"]) else NO_MORE_SPREAD
    fp, fr = f.spread_follows(P, people, SEED), f.spread_follows(R, people, SEED)
    follows = {"P": fp, "R": fr, "reading": FOLLOWS_PEOPLE if _above(fp["interval"]) else NOT_SHOWN,
               "label": CANNOT_SAVE_LABEL}
    ag = f.rho_gap(P.mean(0), R.mean(0), people, SEED)
    ag["reading"] = AGREE_BETTER if _above(ag["interval"]) else AGREE_WORSE if _below(ag["interval"]) else NO_DIFFERENCE
    mg = f.matched_gap(P, R, people, SEED)
    mg["reading"] = PAIRS_CLOSER if _above(mg["interval"]) else NOT_SHOWN if _below(mg["interval"]) else NO_DIFFERENCE
    mg["label"] = CANNOT_SAVE_LABEL
    cp, cr = f.matched_null_test(P, people, SEED), f.matched_null_test(R, people, SEED)
    calibrated = {"P": cp, "R": cr, "reading": DIFFERENT_PEOPLE if cp["p"] < f.CALIBRATED_TAIL else NOT_SHOWN,
                  "note": "read for P only; R printed beside it"}
    out = {
        "n_clips": int(people.shape[1]), "reading": sg["reading"], "spread": sg,
        "offsets": {"P": f.offsets(P), "R": f.offsets(R)},
        "spread_follows": follows, "agreement": ag,
        "split_half": {"P": f.split_half(P), "R": f.split_half(R), "people": score.rho_hh(people)},
        "different_people": {"P": f.matched(P, people), "R": f.matched(R, people), "calibrated": calibrated,
                             "gap": mg},
    }
    if question == "q2":
        holds = [name for name, ok in (("agree_better", ag["reading"] == AGREE_BETTER),
                                       ("different_people", calibrated["reading"] == DIFFERENT_PEOPLE)) if ok]
        out["kill_rule"] = {"holds": holds, "persona_route_ends": not holds,
                            "note": "Q1 is read beside Q2 and cannot save or end the route alone; added spread on "
                                    "its own does not save it. Figure 3 and the P - R matched gap rise with any "
                                    "added variation and cannot save the route."}
    return out


def arm_rp(ctx: Ctx, r_arm="R", p_arm="P", vendor="anthropic", name="R and P") -> dict:
    if not (ctx.rep.any_run(r_arm, vendor) and ctx.rep.any_run(p_arm, vendor)):
        side = [a for a in (r_arm, p_arm) if not ctx.rep.any_run(a, vendor)]
        return _not_run(f"no replies for {' or '.join(side)}")
    r_refs, p_refs = _r_refs(r_arm, vendor), _p_refs(p_arm, vendor)
    n_r, n_p = ctx.rep.stack(r_refs, "q2"), ctx.rep.stack(p_refs, "q2")
    miss_r, miss_p = int(np.isnan(n_r).any(0).sum()), int(np.isnan(n_p).any(0).sum())
    if miss_r > MAX_MISSING or miss_p > MAX_MISSING:
        return _failed(f"clips missing a complete set of answers: {r_arm} {miss_r}, {p_arm} {miss_p} of "
                       f"{n_r.shape[1]}; more than {MAX_MISSING}")

    def fig(people, q):
        R, P = ctx.rep.stack(r_refs, q), ctx.rep.stack(p_refs, q)
        ok = ~np.isnan(R).any(0) & ~np.isnan(P).any(0)
        return _rp_figures(P[:, ok], R[:, ok], people[:, ok], q)

    blocks = _per_question(ctx, fig)
    counts = {"valid_replies_r": ctx.rep.n_valid(r_refs), "valid_replies_p": ctx.rep.n_valid(p_refs),
              "clips_missing_r": miss_r, "clips_missing_p": miss_p}
    return _arm(_headline(blocks), blocks, name=name, counts=counts)


def arm_rp2(ctx: Ctx) -> dict:
    return arm_rp(ctx, "R2", "P2", "openai", "R2 and P2")


# ---------------------------------------------------------------- C
def _gap_reading(gap: dict, above: str, below: str, neither: str) -> str:
    return above if _above(gap["interval"]) else below if _below(gap["interval"]) else neither


def arm_c(ctx: Ctx) -> dict:
    if not ctx.rep.any_run("C", "anthropic"):
        return _not_run("no replies for C")
    if not ctx.rep.any_run("V", "anthropic"):
        return _not_run("no replies for V's anthropic passes")
    v_refs, c_refs = _v_refs("anthropic"), [("C", "anthropic", f"run-{k}") for k in (1, 2)]
    miss_v = int(np.isnan(_mean_valid(ctx.rep.stack(v_refs, "q2"))).sum())
    miss_c = int(np.isnan(_mean_valid(ctx.rep.stack(c_refs, "q2"))).sum())
    if miss_v > MAX_MISSING or miss_c > MAX_MISSING:
        return _failed(f"clips with no valid answer: V's anthropic passes {miss_v}, C {miss_c}; more than {MAX_MISSING}")

    def fig(people, q):
        a, b = _mean_valid(ctx.rep.stack(v_refs, q)), _mean_valid(ctx.rep.stack(c_refs, q))
        ok = ~np.isnan(a) & ~np.isnan(b)
        gap = f.rho_gap(a[ok], b[ok], people[:, ok], SEED)
        gap["reading"] = _gap_reading(gap, PAGE_HELPS, PAGE_HURTS, PAGE_NO_DIFF)
        gap["rho_page"], gap["rho_cold"] = gap.pop("rho_a"), gap.pop("rho_b")
        return gap

    blocks = _per_question(ctx, fig)
    note = None if blocks["six_raters"]["q2"]["reading"] == PAGE_HELPS else (
        "The page shows no gain on this set; that is reported first among this arm's results.")
    return _arm(_headline(blocks), blocks, counts={"clips_missing_v": miss_v, "clips_missing_c": miss_c},
                **({"note": note} if note else {}))


# ---------------------------------------------------------------- E and A
def _panel_mean(ctx: Ctx, arm: str, q: str):
    """(mean over the answers each clip has, number of agents) for arm A, whose agents are folders."""
    refs = ctx.rep.agents(arm)
    return (_mean_valid(ctx.rep.stack(refs, q)) if refs else None), len(refs)


def _e_panel(ctx: Ctx, q: str):
    """EDSL's agents: (mean, kept, failed). An agent missing more than two clips on Q2 is failed and left out; the
    mean is over the same kept agents on every clip, so a clip any of them lacks has no mean. None if E has no
    replies at all."""
    names = [p for p in arms.PERSONAS if ctx.rep.has("E", "anthropic", p)]
    if not names:
        return None
    ok = [p for p in names if int(np.isnan(ctx.rep.answers(("E", "anthropic", p), "q2")).sum()) <= MAX_MISSING]
    failed = [p for p in names if p not in ok]
    mean = _mean_complete(ctx.rep.stack([("E", "anthropic", p) for p in ok], q)) if ok else None
    return mean, ok, failed


def _reference_means(ctx: Ctx, q: str) -> dict:
    """P's six-persona mean and R's six-run mean on one question, each only where it is complete and ran."""
    out = {}
    for label, arm, refs in (("P", "P", _p_refs("P", "anthropic")), ("R", "R", _r_refs("R", "anthropic"))):
        if ctx.rep.any_run(arm, "anthropic"):
            st = ctx.rep.stack(refs, "q2")
            if int(np.isnan(st).any(0).sum()) <= MAX_MISSING:
                out[label] = _mean_complete(ctx.rep.stack(refs, q))
    return out


def _vs_references(ctx, mean, people, q, words) -> dict:
    out = {}
    for label, other in _reference_means(ctx, q).items():
        ok = ~np.isnan(mean) & ~np.isnan(other)
        gap = f.rho_gap(mean[ok], other[ok], people[:, ok], SEED)
        gap["reading"] = _gap_reading(gap, *words) if words else None
        out[f"vs_{label}"] = gap
    return out


def arm_e(ctx: Ctx) -> dict:
    """The library's defaults against the built wrapper. The sub-plan allows "no difference" only as "no difference
    this set can show", so "do as well as the built wrapper" is never printed: an interval wholly above 0 reads
    "better", wholly below "worse", anything else "no difference this set can show"."""
    panel = _e_panel(ctx, "q2")
    if panel is None:
        return _not_run("no replies for E")
    mean2, kept, failed = panel
    if not kept:
        return _failed(f"every agent is missing more than {MAX_MISSING} clips: {', '.join(failed)}")
    miss = int(np.isnan(mean2).sum())
    if miss > MAX_MISSING:
        return _failed(f"clips without a complete set of the kept agents' answers: {miss}; more than {MAX_MISSING}")

    def fig(people, q):
        mean = _e_panel(ctx, q)[0]
        ok = ~np.isnan(mean)
        out = {"n_agents": len(kept), "n_clips": int(ok.sum()), "rho_ph": score.rho_ph(mean[ok], people[:, ok])}
        out.update(_vs_references(ctx, mean, people, q, (LIBRARY_BETTER, LIBRARY_WORSE, LIBRARY_NO_DIFF)))
        first = out.get("vs_P") or out.get("vs_R")
        out["reading"] = first["reading"] if first else "no reference arm to compare with"
        return out

    blocks = _per_question(ctx, fig, asked=("q2",))
    extra = {}
    if (ctx.edsl or {}).get("agents") == 3:
        extra["agents_note"] = "three agents (illustrator, editor, casual_viewer), by the money line"
    return _arm(_headline(blocks), blocks, counts={"agents": len(kept), "clips_missing": miss},
                agents_kept=kept, agents_failed=failed, **extra,
                note="Compared with P's six personas (headline) and R's six runs; the reading is of the library's "
                     "defaults against the built wrapper.")


def arm_a(ctx: Ctx) -> dict:
    agents = ctx.rep.agents("A")
    if not agents:
        return _not_run("no replies for A")
    mean2, _ = _panel_mean(ctx, "A", "q2")
    miss = int(np.isnan(mean2).sum())
    if miss > MAX_MISSING:
        return _failed(f"clips with no valid answer: {miss}; more than {MAX_MISSING}")
    labels = ["unknown models"]
    delivery = ctx.rep.root / "A" / "delivery.json"
    if delivery.is_file() and json.loads(delivery.read_text(encoding="utf-8")).get("delivery") == "one_sheet":
        labels.append("one sheet, not 17 images")

    def fig(people, q):
        mean, _ = _panel_mean(ctx, "A", q)
        ok = ~np.isnan(mean)
        if not ok.any():
            return NOT_ASKED
        out = {"n_agents": len(agents), "n_clips": int(ok.sum()), "rho_ph": score.rho_ph(mean[ok], people[:, ok])}
        out.update(_vs_references(ctx, mean, people, q, None))
        e = (_e_panel(ctx, "q2") or (None,))[0] if q == "q2" else None
        if e is not None:
            both = ok & ~np.isnan(e)
            out["vs_E"] = f.rho_gap(mean[both], e[both], people[:, both], SEED)
        out["reading"] = "figures only; no reading words are fixed for this arm"
        return out

    blocks = _per_question(ctx, fig)
    return _arm(_headline(blocks), blocks, labels=labels, counts={"agents": len(agents), "clips_missing": miss})


# ---------------------------------------------------------------- W
def arm_w(ctx: Ctx) -> dict:
    if not ctx.rep.any_run("R", "anthropic"):
        return _not_run("no replies for R")
    r_refs = _r_refs("R", "anthropic")
    miss = int(np.isnan(ctx.rep.stack(r_refs, "q2")).any(0).sum())
    if miss > MAX_MISSING:
        return _failed(f"clips missing a complete set of R's answers: {miss}; more than {MAX_MISSING}")
    p_refs = _p_refs("P", "anthropic")
    p_ran = ctx.rep.any_run("P", "anthropic") and int(np.isnan(ctx.rep.stack(p_refs, "q2")).any(0).sum()) <= MAX_MISSING

    def fig(people, q):
        x = _mean_complete(ctx.rep.stack(r_refs, q))
        ok = ~np.isnan(x)
        out = f.taste_weights(x[ok], people[:, ok])
        if p_ran:
            xp = _mean_complete(ctx.rep.stack(p_refs, q))
            okp = ~np.isnan(xp)
            out["from_personas"] = f.taste_weights(xp[okp], people[:, okp])
        return out

    blocks = _per_question(ctx, fig)
    return _arm(_headline(blocks), blocks, counts={"clips_missing_r": miss})


# ---------------------------------------------------------------- M
def _agents_for(ctx: Ctx, q: str) -> list[tuple[str, str, np.ndarray]]:
    """(label, kind, one score per clip) for every agent set the stage ran, in the order the sub-plan lists them."""
    single, several = "a single answer", "a mean of several answers"
    rep, out = ctx.rep, []
    for vendor in rep.vendors("V"):
        out.append((f"V {vendor} pass 1", single, rep.answers(("V", vendor, "run-1"), q)))
    if rep.any_run("R", "anthropic"):
        for ref in _r_refs("R", "anthropic")[1:]:
            out.append((f"R run {ref[2][4:]}", single, rep.answers(ref, q)))
    if rep.any_run("P", "anthropic"):
        for ref in _p_refs("P", "anthropic"):
            out.append((f"P {ref[2]}", single, rep.answers(ref, q)))
    if rep.has("C", "anthropic", "run-1"):
        out.append(("C pass 1", single, rep.answers(("C", "anthropic", "run-1"), q)))
    if q == "q2":
        for p in arms.PERSONAS:
            if rep.has("E", "anthropic", p):
                out.append((f"E {p}", single, rep.answers(("E", "anthropic", p), q)))
    vendors = {v: rep.stack(_v_refs(v), q) for v in rep.vendors("V")}
    if vendors:
        out.append(("V pooled panel", several, score.pool_panel(vendors).scores))
    for label, arm, refs in (("P six-persona mean", "P", _p_refs("P", "anthropic")),
                             ("R six-run mean", "R", _r_refs("R", "anthropic"))):
        if rep.any_run(arm, "anthropic"):
            out.append((label, several, _mean_complete(rep.stack(refs, q))))
    if q == "q2":
        mean = (_e_panel(ctx, "q2") or (None,))[0]
        if mean is not None:
            out.append(("E agents' mean", several, mean))
    return out


def arm_m(ctx: Ctx) -> dict:
    if not _agents_for(ctx, "q2"):
        return _not_run("no agent set has replies")

    def fig(people, q):
        entered, skipped = [], 0
        rater_rhos = None
        for label, kind, vec in _agents_for(ctx, q):
            if np.isnan(vec).any():
                skipped += 1
                continue
            land = f.where_you_land(vec, people, alpha=ctx.alpha, metric=ctx.metric)
            rater_rhos = land.pop("rater_rhos")
            entered.append({"agent": label, "kind": kind, **land})
        out = {"n_clips": int(people.shape[1]), "agents": entered, "n_not_entered_incomplete": skipped,
               "people_rho_with_the_other_five": rater_rhos,
               "reading": "figures only; no reading words are fixed for this arm"}
        if ctx.metric is not None:
            out["metric"] = {"name": "edge decay, the metric the second study registered",
                             "direction": A11_DIRECTION}
        if entered and people.shape[0] == 6:
            alpha = entered[0]["alpha_panel"]
            out["alpha_check"] = {"alpha": alpha, "published": PUBLISHED_ALPHA[q],
                                  "matches": abs(alpha - PUBLISHED_ALPHA[q]) < 5e-5}
        return out

    blocks = _per_question(ctx, fig)
    return _arm(blocks["six_raters"]["q2"]["reading"], blocks)


ARM_FUNCTIONS = (("V", arm_v), ("R and P", arm_rp), ("R2 and P2", arm_rp2), ("C", arm_c), ("E", arm_e),
                 ("A", arm_a), ("W", arm_w), ("M", arm_m))


# ---------------------------------------------------------------- assembling and writing
def _stamp(node):
    """Every comparison carries the sizing line."""
    if isinstance(node, dict):
        if ("interval" in node or "diff_ci" in node) and "sizing_line" not in node:
            node["sizing_line"] = SIZING_LINE
        for v in node.values():
            _stamp(v)
    elif isinstance(node, list):
        for v in node:
            _stamp(v)


def _guard(text: str, cells, codes) -> None:
    """Nothing that names one of the shared clips may be written."""
    for needle in (*cells, *codes):
        if needle and needle in text:
            raise ValueError("an output would name one of the shared clips; nothing was written")


def _no_clip_lists(node) -> None:
    if isinstance(node, list):
        if len(node) > 12 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in node):
            raise ValueError("an output would hold a per-clip list; nothing was written")
        for v in node:
            _no_clip_lists(v)
    elif isinstance(node, dict):
        for v in node.values():
            _no_clip_lists(v)


def _read_json(path) -> dict | None:
    """A state file the arms leave behind, or None when there is none (or it is not an object)."""
    if path is None or not Path(path).is_file():
        return None
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError:
        return None
    return doc if isinstance(doc, dict) else None


def _skipped(decisions: dict | None) -> dict[str, str]:
    return {r["step"]: r.get("reason") or "" for r in (decisions or {}).get("skipped", [])
            if "step" in r and "vendor" not in r}


def _vendor_skips(decisions: dict | None) -> dict[str, str]:
    reasons: dict[str, list[str]] = {}
    for r in (decisions or {}).get("skipped", []):
        if r.get("step") in ("V1", "V2") and r.get("vendor") and r.get("reason"):
            reasons.setdefault(r["vendor"], [])
            if r["reason"] not in reasons[r["vendor"]]:
                reasons[r["vendor"]].append(r["reason"])
    return {v: "; ".join(rs) for v, rs in reasons.items()}


def _reason_on_record(name: str, ctx: Ctx, skipped: dict[str, str]) -> str | None:
    """The reading an arm that did not run carries, when a reason is on record; None keeps the bare "not run"."""
    if name == "E":
        if (ctx.edsl or {}).get("status") == "not_run":
            return f"could not be run as specified: {ctx.edsl.get('reason') or 'no reason recorded'}"
        if skipped.get("E"):
            return f"could not be run as specified: {skipped['E']}"
        return None
    if name == "A" and (ctx.rally or {}).get("status") == "not_run":
        return f"could not be run as a rating panel: {ctx.rally.get('reason') or 'no reason recorded'}"
    steps = {"R2 and P2": ("R2", "P2")}.get(name, ())
    reasons = list(dict.fromkeys(skipped[s] for s in steps if s in skipped))
    return f"not run: {'; '.join(r for r in reasons if r)}" if any(reasons) else None


def _route_words(entry: dict) -> str | None:
    if entry.get("state") != OK:
        return None
    rule = entry["six_raters"]["q2"].get("kill_rule")
    return None if rule is None else "persona route ends" if rule["persona_route_ends"] else "persona route holds"


def persona_route(arms_out: dict) -> dict:
    """The kill rule on Q2 for each model, and whether the two models that ran disagree."""
    first, second = _route_words(arms_out.get("R and P") or {}), _route_words(arms_out.get("R2 and P2") or {})
    return {"R and P": first, "R2 and P2": second, "split": first is not None and second is not None and first != second}


def build_findings(ground: a6.Ground, codes, replies_dir, *, alpha, metric=None, edsl_state=None,
                   askrally_state=None, decisions=None) -> dict:
    rep = Replies(replies_dir, codes)
    ctx = Ctx({"q1": np.asarray(ground.q1, float), "q2": np.asarray(ground.q2, float)}, tuple(ground.raters), rep,
              alpha, None if metric is None else np.asarray(metric, float), _read_json(edsl_state),
              _read_json(askrally_state))
    doc = _read_json(decisions)
    skipped = _skipped(doc)
    ctx.vendor_skips = _vendor_skips(doc)
    arms_out = {}
    for name, fn in ARM_FUNCTIONS:
        reason = _reason_on_record(name, ctx, skipped)
        state = (ctx.edsl if name == "E" else ctx.rally if name == "A" else None) or {}
        explicit = state.get("status") == "not_run"
        entry = _not_run(reason.split(": ", 1)[1]) if explicit else fn(ctx)
        if reason and entry["state"] == NOT_RUN:
            entry["reading"], entry["detail"] = reason, reason.split(": ", 1)[1]
        arms_out[name] = {"name": name, **entry}
    for entry in arms_out.values():
        _stamp(entry)
    readings, route = [], persona_route(arms_out)
    for name in ARM_ORDER:
        entry = arms_out[name]
        five = entry.get("five_recruited_raters", {}).get("q2")
        readings.append({"arm": name, "reading": entry["reading"],
                         "reading_five_recruited_raters": five.get("reading") if isinstance(five, dict) else None,
                         "kill_rule": route.get(name)})
    return _plain({
        "scope": SCOPE, "every_band": EVERY_BAND, "sizing_line": SIZING_LINE,
        "verdict_question": "q2", "raters": list(ground.raters), "n_clips": len(codes),
        "bootstrap": {"draws": f.N_DRAWS, "seed": SEED, "raters_held_fixed": True},
        "readings": readings, "persona_route": route, "arms": arms_out,
    })


def _has_comparison(v) -> bool:
    if isinstance(v, dict):
        return "interval" in v or "diff_ci" in v or any(_has_comparison(x) for x in v.values())
    return isinstance(v, list) and any(_has_comparison(x) for x in v)


def _short(v):
    if isinstance(v, float):
        return round(v, 3)
    if isinstance(v, dict):
        return {k: _short(x) for k, x in v.items() if k != "sizing_line"}
    if isinstance(v, list):
        return [_short(x) for x in v]
    return v


def _line(v) -> str:
    return json.dumps(_short(v), ensure_ascii=False)


def render_md(findings: dict) -> str:
    out = ["# Stage 1 findings", "", f"All readings are {findings['scope']}. {findings['every_band']}", "",
           "Each comparison is followed by the sizing line.", "",
           "Q2 is the verdict question; Q1 is printed beside it. Intervals are percentile bootstraps over clips, "
           f"{findings['bootstrap']['draws']:,} draws, seed {findings['bootstrap']['seed']}, the raters held fixed. "
           "Each headline figure is repeated for the five recruited raters.", "",
           "## Readings, in order", "",
           "| Arm | Reading (six raters, Q2) | Five recruited raters | Kill rule (Q2) |", "|---|---|---|---|"]
    route = findings.get("persona_route") or {}
    for r in findings["readings"]:
        rule = r.get("kill_rule") or ""
        if rule and route.get("split"):
            rule += " (split between the two models)"
        out.append(f"| {r['arm']} | {r['reading']} | {r['reading_five_recruited_raters'] or ''} | {rule} |")
    if route.get("split"):
        out += ["", f"Persona route: split. R and P: {route['R and P']}. R2 and P2: {route['R2 and P2']}."]
    for name in ARM_ORDER:
        arm = findings["arms"][name]
        out += ["", f"## {name}", "", f"State: {arm['state']}. Reading: **{arm['reading']}**."]
        if arm.get("detail"):
            out.append(f"Detail: {arm['detail']}")
        for key in ("note", "labels", "counts", "vendors"):
            if arm.get(key):
                out.append(f"{key.capitalize()}: {_line(arm[key])}")
        if arm["state"] != OK:
            continue
        for block, title in (("six_raters", "Six raters"), ("five_recruited_raters", "Five recruited raters")):
            q2, q1 = arm[block]["q2"], arm[block]["q1"]
            out += ["", f"### {title}", ""]
            if isinstance(q2, dict):
                for key in q2:
                    out.append(f"- **{key}** Q2: {_line(q2[key])}")
                    out.append(f"  Q1: {_line(q1[key]) if isinstance(q1, dict) and key in q1 else 'not asked'}")
                    if _has_comparison(q2[key]) or (isinstance(q1, dict) and _has_comparison(q1.get(key))):
                        out.append(f"  Sizing line: {SIZING_LINE}")
            else:
                out.append(f"- Q2: {_line(q2)}")
                out.append(f"  Q1: {_line(q1)}")
    return "\n".join(out) + "\n"


def write_report(ground: a6.Ground, codes, replies_dir, out_dir, a13_path, *, alpha, metric=None, edsl_state=None,
                 askrally_state=None, decisions=None) -> dict:
    """Build both outputs, check them against the shared-clips list, then write them. Returns the findings."""
    findings = build_findings(ground, codes, replies_dir, alpha=alpha, metric=metric, edsl_state=edsl_state,
                              askrally_state=askrally_state, decisions=decisions)
    shared = set(json.loads(Path(a13_path).read_text(encoding="utf-8"))["cells"])
    cells = [c for c in ground.cells if c in shared]
    shared_codes = [code for code, c in zip(codes, ground.cells) if c in shared]
    shared_clips = [k for k, c in zip(ground.clips, ground.cells) if c in shared]
    text_json = json.dumps(findings, indent=1, ensure_ascii=False)
    text_md = render_md(findings)
    for text in (text_json, text_md):
        _guard(text, cells, shared_codes)
        _guard_clips(text, shared_clips)
    _no_clip_lists(findings)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "findings.json").write_text(text_json + "\n", encoding="utf-8")
    (out / "findings.md").write_text(text_md, encoding="utf-8")
    return findings


def _guard_clips(text: str, clip_codes) -> None:
    """The study's own opaque clip codes (c01 and the like) as whole words."""
    for code in clip_codes:
        if re.search(rf"(?<![A-Za-z0-9_]){re.escape(code)}(?![A-Za-z0-9_])", text):
            raise ValueError("an output would name one of the shared clips; nothing was written")


def _load_metric(release: Path, cells) -> np.ndarray | None:
    from called_shot.score_stilldrawn import A11_METRIC
    rows = {r["cell_id"]: r for r in json.loads((Path(release) / "analysis/out/results_table.json").read_text())}
    vals = [rows.get(c, {}).get(A11_METRIC) for c in cells]
    return None if any(v is None for v in vals) else np.array(vals, float)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--release", required=True, type=Path, help="the public release")
    ap.add_argument("--once", action="store_true", help="kept as an alias: the analysis always runs once")
    ap.add_argument("--replies", type=Path, default=REPO / "stage1" / "replies")
    ap.add_argument("--out", type=Path, default=REPO / "stage1" / "out")
    ap.add_argument("--a13", type=Path, default=REPO / "stage1" / "a13-twelve.json")
    ap.add_argument("--edsl-state", type=Path, default=REPO / "stage1" / "edsl" / "state.json")
    ap.add_argument("--askrally-state", type=Path, default=REPO / "stage1" / "askrally" / "state.json")
    ap.add_argument("--decisions", type=Path, default=REPO / "stage1" / "decisions.json")
    return ap


def _check_frozen(root: Path, phash0, phash1) -> None:
    """The analysis runs only on the frozen protocol and the frozen stage; anything else is refused."""
    root = Path(root)
    if stage0.read_frozen(root / "FROZEN.sha256") != (phash0 or stage0.protocol_hash(root)):
        raise stage0.RunRefusal("the protocol hash is not the frozen one; nothing was written")
    try:
        frozen1 = stage0.read_frozen(root / "stage1" / "FROZEN.sha256")
    except stage0.RunRefusal:
        raise stage0.RunRefusal("stage 1 has no frozen hash yet; nothing was written") from None
    if frozen1 != (phash1 or hashing.stage1_hash(root)):
        raise stage0.RunRefusal("the stage 1 hash is not the frozen one; nothing was written")


def main(argv=None, *, root=REPO, phash0=None, phash1=None) -> int:
    args = build_parser().parse_args(argv)
    target = args.out / "findings.json"
    if target.exists():                      # the analysis runs once; --once only says so aloud
        print(f"refused: {target} exists; the analysis runs once")
        return 2
    try:
        _check_frozen(root, phash0, phash1)
    except stage0.RunRefusal as e:
        print(f"refused: {e}")
        return 2
    ground = a6.load(args.release)
    codes = [study_items.item_code(e) for e in a6.entries(args.release)]
    alpha = a6._collect(args.release).krippendorff_alpha_ordinal
    write_report(ground, codes, args.replies, args.out, args.a13, alpha=alpha,
                 metric=_load_metric(args.release, ground.cells), edsl_state=args.edsl_state,
                 askrally_state=args.askrally_state, decisions=args.decisions)
    n = sum(1 for _ in args.replies.glob("*/*/*/raw/*.json")) if args.replies.is_dir() else 0
    print(f"wrote {args.out / 'findings.json'}")
    print(f"wrote {args.out / 'findings.md'}")
    print(f"reply files read: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
