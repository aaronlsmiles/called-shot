"""The scoring driver: reads the held replies and the published human ratings of both studies and writes every figure
of protocol section 7, once. It runs at opening, after the human ratings are public, and not before.

    python3 -m called_shot.run_score --opened --release <StillDrawn public release> --held <held folder> --out <new folder>

Held replies: <held>/<vendor>/pass<1|2>/raw/<item code>-<attempt>.json, the files harness.run writes. The first
valid attempt of an item is its reply. Human ratings: the release's own rating files (analysis/human_check2/ratings,
analysis/adherence_a13/ratings). The maths is score.py's and score_stilldrawn.py's; this file only reads, selects and arranges."""
import argparse
import hashlib
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np

from called_shot import items as study_items
from called_shot import score, score_stilldrawn

VENDORS = ("anthropic", "openai", "google", "xai")
PASSES = (1, 2)
MAX_ATTEMPT = 3
SEED = 20261130
N_BOOT = 10000
EPSILON = 0.1
EXPECTED_ITEMS = {"a11_clips": 40, "a11_drawings": 21, "a13_clips": 110}
# The second showings of A11's two attention clips sit in the clip mapping under these codes; they are not items.
_A11_REPEATS = {"c61", "c62"}
_STUDIES = ("burst", "push")

LABEL_SEVERAL = "mean of several answers; favoured by construction"
LABEL_BESIDE = "reading, beside the verdict; not a verdict"
KILL_RULE = "Wrong on both studies, and on both no kept vendor's single answer (pass 1) passes the alternative annotator test"
LABEL_POOLED_ONLY = "on pooled clips, not within drawings"
LABEL_A13 = "sealed before the twelve Prolific raters; two earlier raters' scores were public"
TITLES = {"a11_clips": "A11 clips: 40 clips, Q1 and Q2 from the same reply", "a11_drawings": "A11 drawings: 21 drawings, Q3",
          "a13_clips": "A13 clips: 110 clips, burst and push together"}
QUESTIONS = {
    "q1": "Q1: is the clip still hand-drawn ink?", "q2": "Q2: is it the same image throughout?",
    "q3": "Q3: does the drawing look hand-drawn?", "answer": "Did the clip do the motion it was asked for?"}


class NotOpened(Exception):
    """The scoring script runs once, at opening; it was started without saying so."""


class ScoringStop(Exception):
    """The published ratings or the registered sets are not what the scoring rule assumes; the fault is handled in the open."""


class NotPublished(ScoringStop):
    """A study's ratings are not in the release yet; its sets are reported as not published and the other study is
    scored alone (protocol section 5: each study is opened alone)."""


class AttentionRule(NamedTuple):
    points: int             # a repeat answer this far or further from the first answer fails the check
    excluded_when: str      # "all": the rater is excluded when every attention clip fails; "any": when one does


ATTENTION_RULE = AttentionRule(points=2, excluded_when="all")


@dataclass(frozen=True)
class Item:
    code: str               # the rating page's own opaque code
    cell: str               # the public cell id, or the drawing's name
    variant: str
    key: str                # the harness's item code: names the held files
    study: str | None = None


def _json(path: Path):
    return json.loads(Path(path).read_text())


def _item(variant: str, code: str, cell: str, study: str | None = None) -> Item:
    entry = study_items.Entry("", variant, code, cell, None, Path(), None, None, None, None)
    return Item(code, cell, variant, study_items.item_code(entry), study)


def load_items(release_root) -> dict[str, list[Item]]:
    """The three scored sets from the release's own maps, in the order the harness's study plan builds them."""
    root = Path(release_root)
    a11 = _json(root / "analysis/human_check2/mapping.json")
    clips = [_item("a11_clip", code, cell) for code, cell in a11["opaque_to_cell"].items() if code not in _A11_REPEATS]
    base = _json(root / "analysis/human_check2/baseline_mapping.json")["panel_opaque_to_name"]
    drawings = [_item("a11_drawing", code, name) for code, name in base.items()]
    a13 = _json(root / "analysis/adherence_a13/mapping.json")["studies"]
    a13_clips = [_item(f"a13_{study}", code, cell, study)
                 for study in _STUDIES for code, cell in a13[study]["code_to_cell"].items()]
    out = {"a11_clips": clips, "a11_drawings": drawings, "a13_clips": a13_clips}
    for name, want in EXPECTED_ITEMS.items():
        if len(out[name]) != want:
            raise ScoringStop(f"the release maps {len(out[name])} items for {name}; the registered set has {want}")
    return out


# ---------------------------------------------------------------- the held replies
def _whole(v) -> bool:
    return type(v) is int and 1 <= v <= 5


def _first_valid(raw: Path, key: str, fields: tuple[str, ...]) -> dict | None:
    for attempt in range(1, MAX_ATTEMPT + 1):
        f = raw / f"{key}-{attempt}.json"
        if not f.is_file():
            continue
        rec = _json(f)
        scores = rec.get("scores") if rec.get("valid") else None
        if isinstance(scores, dict) and all(_whole(scores.get(k)) for k in fields):
            return {k: scores[k] for k in fields}
    return None


_FIELDS = {"a11_clip": ("q1", "q2"), "a11_drawing": ("q3",), "a13_burst": ("answer",), "a13_push": ("answer",)}


def read_replies(held_root, vendors, all_items: list[Item]):
    """{vendor: {pass: {item key: scores or None}}}, and how many valid replies were found per vendor and pass."""
    held = Path(held_root)
    if not held.is_dir():
        raise FileNotFoundError(f"no held folder at {held}")
    if not any((held / v).is_dir() for v in vendors):
        raise FileNotFoundError(f"{held} holds no folder for any of {', '.join(vendors)}")
    replies, found = {}, {}
    for v in vendors:
        replies[v], found[v] = {}, {}
        for p in PASSES:
            raw = held / v / f"pass{p}" / "raw"
            got = {it.key: _first_valid(raw, it.key, _FIELDS[it.variant]) for it in all_items}
            replies[v][p] = got
            found[v][f"pass{p}"] = sum(g is not None for g in got.values())
    return replies, found


def _arrays(replies, vendors, its: list[Item], field: str) -> dict[str, np.ndarray]:
    out = {}
    for v in vendors:
        arr = np.full((len(PASSES), len(its)), np.nan)
        for pi, p in enumerate(PASSES):
            for ii, it in enumerate(its):
                got = replies[v][p][it.key]
                if got is not None:
                    arr[pi, ii] = got[field]
        out[v] = arr
    return out


# ---------------------------------------------------------------- the human ratings
@dataclass
class Cohort:
    included: list[str]
    excluded_incomplete: list[str]
    excluded_attention: list[str]
    matrices: dict[str, np.ndarray]         # question -> (included raters, items)
    files: dict[str, str]                   # rating file -> sha256


def _scale(v):
    """The whole number 1 to 5 a rating holds, else None; True and 4.5 are not ratings."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) or not 1 <= v <= 5:
        return None
    return int(v)


def _slot(path: Path) -> tuple[int, str]:
    m = re.search(r"(\d+)", path.stem)
    return (int(m.group(1)) if m else 0, path.name)


def _rating_files(folder: Path):
    files = sorted(folder.glob("ratings-*.json"), key=_slot)
    if not files:
        raise NotPublished(f"no rating files in {folder}")
    return files


def _first_by_clip(entries) -> dict:
    out = {}
    for r in entries or []:
        out.setdefault(r.get("clip"), r)
    return out


def _attention_fails(first: dict, repeat: dict, fields, rule: AttentionRule) -> bool:
    return any(abs(first[f] - repeat[f]) >= rule.points for f in fields)


def _excluded_by_attention(fails: list[bool], rule: AttentionRule) -> bool:
    return bool(fails) and (all(fails) if rule.excluded_when == "all" else any(fails))


def a11_cohort(release_root, items: dict[str, list[Item]], rule: AttentionRule = ATTENTION_RULE) -> Cohort:
    here = Path(release_root) / "analysis" / "human_check2"
    _rating_files(here / "ratings")
    attention = _json(here / "mapping.json")["attention_clips"]
    clips, drawings = items["a11_clips"], items["a11_drawings"]
    kept, incomplete, inattentive, rows, files = [], [], [], [], {}
    for path in _rating_files(here / "ratings"):
        files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        doc = _json(path)
        if doc.get("instrument") != "A11":
            raise ScoringStop(f"{path.name}: instrument {doc.get('instrument')!r} is not A11")
        rid = str(doc.get("rater") or path.stem)
        first = _first_by_clip(doc.get("ratings"))
        got = {c.code: (_scale(first.get(c.code, {}).get("register")), _scale(first.get(c.code, {}).get("sameness")))
               for c in clips}
        repeats = _first_by_clip(doc.get("attention"))
        rep = {a: (_scale(repeats.get(a, {}).get("register")), _scale(repeats.get(a, {}).get("sameness")))
               for a in attention}
        if any(None in v for v in got.values()) or any(None in v for v in rep.values()):
            incomplete.append(rid)
            continue
        fails = [_attention_fails(dict(zip(("q1", "q2"), got[a])), dict(zip(("q1", "q2"), rep[a])), ("q1", "q2"), rule)
                 for a in attention]
        if _excluded_by_attention(fails, rule):
            inattentive.append(rid)
            continue
        base = _first_by_clip([{"clip": b.get("panel"), "v": b.get("hand_drawn")} for b in doc.get("baseline") or []])
        q3 = [_scale(base.get(d.code, {}).get("v")) for d in drawings]
        if None in q3:
            raise ScoringStop(f"{rid} is included but has no rating from 1 to 5 for every drawing (Q3)")
        kept.append(rid)
        rows.append(([got[c.code][0] for c in clips], [got[c.code][1] for c in clips], q3))
    mats = {q: np.array([r[i] for r in rows], float).reshape(len(rows), -1) for i, q in enumerate(("q1", "q2", "q3"))}
    return Cohort(kept, incomplete, inattentive, mats, files)


def a13_cohort(release_root, items: dict[str, list[Item]], rule: AttentionRule = ATTENTION_RULE) -> Cohort:
    here = Path(release_root) / "analysis" / "adherence_a13"
    _rating_files(here / "ratings")
    mapping = _json(here / "mapping.json")
    kept, incomplete, inattentive, rows, files = [], [], [], [], {}
    for path in _rating_files(here / "ratings"):
        files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        doc = _json(path)
        if doc.get("instrument") != "A13":
            raise ScoringStop(f"{path.name}: instrument {doc.get('instrument')!r} is not A13")
        rid = str(doc.get("rater") or path.stem)
        scores, complete, fails = {}, True, {}     # scores keyed by (study, code); fails by study
        for study in _STUDIES:
            part = (doc.get("studies") or {}).get(study) or {}
            first = _first_by_clip(part.get("ratings"))
            repeats = _first_by_clip(part.get("attention"))
            for it in (i for i in items["a13_clips"] if i.study == study):
                s = _scale(first.get(it.code, {}).get("score"))
                complete &= s is not None
                scores[study, it.code] = s
            for a in mapping["attention_clips"][study]:
                again = _scale(repeats.get(a, {}).get("score"))
                complete &= again is not None and scores.get((study, a)) is not None
                if complete:
                    fails.setdefault(study, []).append(_attention_fails({"s": scores[study, a]}, {"s": again}, ("s",), rule))
        if not complete:
            incomplete.append(rid)
            continue
        # A13's rule is per study: failing both items of either study excludes the rater from both.
        if any(_excluded_by_attention(f, rule) for f in fails.values()):
            inattentive.append(rid)
            continue
        kept.append(rid)
        rows.append([scores[it.study, it.code] for it in items["a13_clips"]])
    return Cohort(kept, incomplete, inattentive, {"answer": np.array(rows, float).reshape(len(rows), -1)}, files)


# ---------------------------------------------------------------- the figures
def _ref(it: Item) -> dict:
    return {"code": it.code, "cell": it.cell}


def _attempt(fn):
    """A figure that cannot be computed is reported as unavailable, with the reason, and the run goes on."""
    try:
        return fn()
    except (Exception, SystemExit) as e:
        return {"unavailable": f"{type(e).__name__}: {e}"}


def _order_only(n_raters: int, n_vendors: int) -> str:
    """The reading when no correlation could be computed: Undefined, then Not scoreable, decided before any figure is read."""
    return score.verdict(float("nan"), 0.0, n_raters, n_vendors, panel_constant=True)


def _reading_block(pooled: score.PanelResult, people: np.ndarray, label: str, n_boot: int, seed: int) -> dict:
    n_raters, n_vendors = people.shape[0], len(pooled.kept)
    out = {"label": label, "n_vendors": n_vendors, "n_raters": n_raters}
    if not pooled.kept or n_raters < 2:
        return {**out, "reading": _order_only(n_raters, n_vendors), "figures": None}
    f = score.readings(pooled.scores, people, n_boot=n_boot, seed=seed)
    try:
        reading = score.verdict(f["rho_ph"], f["rho_hh"], n_raters, n_vendors, panel_constant=f["panel_constant"])
        return {**out, "reading": reading, "figures": f}
    except ValueError as e:
        return {**out, "reading": None, "figures": f, "unread": str(e)}


def _alt_section(rep: dict, arrays: dict) -> dict:
    alt = rep["alt_test"]
    first = {k: a[:1] for k, a in arrays.items()}
    pooled_p1 = {k: v for k, v in alt["pooled_pass1"].items() if k != "label"}
    return {
        "main_single_answer": alt["per_vendor_pass1"],
        "beside_mean_of_several_answers": {
            "label": LABEL_SEVERAL, "per_vendor_mean_of_passes": alt["per_vendor"], "pooled_panel": alt["pooled"],
            "pooled_panel_pass1": {**pooled_p1, "kept": score.pool_panel(first).kept}},
    }


def _disagreement_section(rep: dict, pooled: score.PanelResult, its: list[Item]) -> dict:
    keep = ("per_vendor", "vendor_pairs", "self_agreement", "mean_error_correlation", "effective_size", "disagreement")
    return {"kept": pooled.kept, "dropped": pooled.dropped, **{k: rep[k] for k in keep},
            "unanswered_items": [_ref(its[i]) for i in rep["unanswered_items"]]}


def _question(qkey: str, arrays: dict, people: np.ndarray, its: list[Item], is_verdict: bool, n_boot: int, seed: int,
              epsilon: float):
    """One question's block (panel, verdict or reading, alternative annotator test) and its section 7.3 block."""
    pooled = score.pool_panel(arrays)
    unanswered = [_ref(its[i]) for i in np.flatnonzero(np.isnan(pooled.scores))]
    block = {"question": QUESTIONS[qkey],
             "panel": {"kept": pooled.kept, "dropped": pooled.dropped, "n_items": len(its), "unanswered_items": unanswered,
                       "scores": {it.code: s for it, s in zip(its, pooled.scores.tolist())}}}
    reading = _reading_block(pooled, people, "verdict" if is_verdict else LABEL_BESIDE, n_boot, seed)
    block["verdict" if is_verdict else "reading_beside_the_verdict"] = reading
    if people.shape[0] < 2:
        block["alternative_annotator_test"] = {"unavailable": "fewer than two included raters"}
        return block, {"unavailable": "fewer than two included raters"}, pooled
    rep = score.report(arrays, people, epsilon)
    block["alternative_annotator_test"] = _alt_section(rep, arrays)
    return block, _disagreement_section(rep, pooled, its), pooled


def _published(path, default: Path | None):
    if path is not None:
        return _json(path)          # a path that was named must exist
    return _json(default) if default is not None and default.is_file() else None


def _set(label: str, its: list[Item], replies, vendors, cohort: Cohort, questions: list[str], verdict_q: str | None,
         n_boot: int, seed: int, epsilon: float):
    fields = {"q1": "q1", "q2": "q2", "q3": "q3", "answer": "answer"}
    blocks, disagreements, pooled = {}, {}, {}
    for q in questions:
        arrays = _arrays(replies, vendors, its, fields[q])
        blocks[q], disagreements[q], pooled[q] = _question(q, arrays, cohort.matrices[q], its, q == verdict_q, n_boot, seed,
                                                           epsilon)
    head = {"label": label, "items": [_ref(i) for i in its],
            "raters": {"included": cohort.included, "excluded_incomplete": cohort.excluded_incomplete,
                       "excluded_attention": cohort.excluded_attention},
            "verdict_question": verdict_q, "questions": blocks}
    return head, disagreements, pooled.get(verdict_q)


def _by(its: list[Item], values) -> dict:
    return {it.cell: float(v) for it, v in zip(its, values)}


def _alive(scores: np.ndarray) -> bool:
    return bool((~np.isnan(scores)).any())


def _kill_rule(a11_q2: dict, a13_q: dict) -> dict:
    """Section 7.4: the pooled panel reads Wrong on both studies and, on both, no kept vendor's single answer
    (pass 1) passes the alternative annotator test. A vendor that left the pooled panel (7.3) answered a set of
    items it chose by missing the rest, so its single answer cannot stop the rule. The pooled panel's own test
    is printed elsewhere and plays no part here."""
    unpublished = [k for k, b in (("A11", a11_q2), ("A13", a13_q)) if b is None]
    if unpublished:
        return {"rule": KILL_RULE, "readings": {}, "cannot_fire_because": [f"{k}: not published" for k in unpublished],
                "wrong_on_both": None, "kept_vendors_whose_single_answer_passes": {}, "no_kept_single_answer_passes": {},
                "fires": False}
    studies = {"A11": a11_q2, "A13": a13_q}
    reads = {k: b["verdict"]["reading"] for k, b in studies.items()}

    def kept_passing(b):
        kept = set(b["panel"]["kept"])
        singles = b["alternative_annotator_test"].get("main_single_answer", {})
        return sorted(v for v, res in singles.items() if v in kept and res.get("passes", False))

    passing = {k: kept_passing(b) for k, b in studies.items()}
    wrong = {k: r == "Wrong" for k, r in reads.items()}
    no_kept_single = {k: not p for k, p in passing.items()}
    why = [f"{k}: the pooled panel reads {r}" for k, r in reads.items() if r != "Wrong" and (
        r is None or r.startswith("Not scoreable") or r.startswith("undefined"))]
    return {
        "rule": KILL_RULE,
        "readings": reads, "cannot_fire_because": why,
        "wrong_on_both": all(wrong.values()), "kept_vendors_whose_single_answer_passes": passing,
        "no_kept_single_answer_passes": no_kept_single,
        "fires": all(wrong.values()) and all(no_kept_single.values()),
    }


def _within_drawings(reading, within: dict) -> dict | None:
    """Pre-committed before the freeze: an A13 Right or Partly right whose within-row correlation (7.2 point 5)
    is at or below 0, or undefined, is reported with the words below, because its rank order then comes from
    differences between drawings rather than between the clips of one drawing."""
    if reading not in ("Right", "Partly right"):
        return None
    if "unavailable" in within:
        return {"reported_as": None, "because": "the within-row figure is unavailable: " + str(within["unavailable"])}
    r = within.get("rho_within_rows")
    if r is None or not math.isfinite(r) or r <= 0:
        return {"reported_as": f"{reading}, {LABEL_POOLED_ONLY}", "rho_within_rows": r}
    return {"reported_as": reading, "rho_within_rows": r}


def _clean(x):
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, np.ndarray):
        return _clean(x.tolist())
    if isinstance(x, np.generic):
        return _clean(x.item())
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    return x


def _cohort_or_none(load, root, its, attention):
    try:
        return load(root, its, attention)
    except NotPublished:
        return None


def run(release_root, held_root, *, opened: bool = False, vendors=VENDORS, code_root=None, published_a11=None,
        published_a13=None, n_boot: int = N_BOOT, h_b: int | None = None, seed: int = SEED, epsilon: float = EPSILON,
        attention: AttentionRule = ATTENTION_RULE) -> dict:
    """Every figure of section 7 for both studies as plain, JSON-safe values (undefined figures are None).
    Raises NotOpened unless opened is True, and ScoringStop when the ratings break the rule the text names.
    h_b is the resample count of StillDrawn's own tests: None takes the release's registered value."""
    if not opened:
        raise NotOpened("the scoring script runs once, at opening; pass --opened when the human ratings are public")
    root = Path(release_root)
    code = Path(code_root) if code_root else root
    for rel in ("analysis/a13_adherence.py", "analysis/human_check2/collect.py"):
        if not (code / rel).is_file():
            raise FileNotFoundError(f"the benchmark's code is not at {code / rel}")
    vendors = tuple(vendors)
    its = load_items(root)
    replies, found = read_replies(held_root, vendors, [i for v in its.values() for i in v])
    a11, a13 = _cohort_or_none(a11_cohort, root, its, attention), _cohort_or_none(a13_cohort, root, its, attention)
    if a11 is None and a13 is None:
        raise ScoringStop("neither study's ratings are in the release; there is nothing to score")
    unpublished = {"not_published": "this study's ratings are not in the release yet; it is opened alone when they are"}

    a11_pub = _published(published_a11, root / "analysis/human_check2/human_check2_results.json")
    a13_pub = _published(published_a13, root / "analysis/out/a13_adherence.json")

    sets = {}
    if a11 is None:
        sets["a11_clips"], sets["a11_drawings"] = dict(unpublished), dict(unpublished)
    else:
        # ---- A11, 40 clips: Q2 carries the verdict, Q1 beside it
        head, dis_a11, pooled_q2 = _set(TITLES["a11_clips"], its["a11_clips"], replies,
                                        vendors, a11, ["q2", "q1"], "q2", n_boot, seed, epsilon)
        clips = its["a11_clips"]
        people_q2 = a11.matrices["q2"].mean(0) if a11.included else np.full(len(clips), np.nan)
        if _alive(pooled_q2.scores) and a11.included:
            by_code = {c.code: s for c, s in zip(clips, pooled_q2.scores.tolist())}
            head["stilldrawn_own_test"] = {"registered_test": "A11-H3", **_attempt(
                lambda: score_stilldrawn.a11_h3(by_code, root, a11_pub, code_root=code, b=h_b))}
            head["rivals"] = _attempt(lambda: score_stilldrawn.rivals(
                _by(clips, pooled_q2.scores), _by(clips, people_q2), score_stilldrawn.metric_a11(root),
                metric_direction=score_stilldrawn.A11_DIRECTION))
        else:
            head["stilldrawn_own_test"] = {"registered_test": "A11-H3", "unavailable": "the panel or the people have no score for any clip"}
            head["rivals"] = {"unavailable": "the panel or the people have no score for any clip"}
        head["when_the_models_disagree"] = dis_a11
        sets["a11_clips"] = head

        # ---- A11, 21 drawings: Q3, a reading beside the verdict
        head, dis, _ = _set(TITLES["a11_drawings"], its["a11_drawings"], replies, vendors, a11, ["q3"], None,
                            n_boot, seed, epsilon)
        head["when_the_models_disagree"] = dis
        sets["a11_drawings"] = head
    if a13 is None:
        sets["a13_clips"] = dict(unpublished)
    else:
        # ---- A13, 110 clips: burst and push together
        head, dis_a13, pooled_a = _set(LABEL_A13, its["a13_clips"], replies, vendors, a13, ["answer"], "answer", n_boot,
                                       seed, epsilon)
        cl13 = its["a13_clips"]
        people_a = a13.matrices["answer"].mean(0) if a13.included else np.full(len(cl13), np.nan)
        if _alive(pooled_a.scores) and a13.included:
            panel_cells, people_cells = _by(cl13, pooled_a.scores), _by(cl13, people_a)
            by_study = {s: {c.code: v for c, v in zip(cl13, pooled_a.scores.tolist()) if c.study == s} for s in _STUDIES}
            head["stilldrawn_own_test"] = {"registered_test": "A13-H4", **_attempt(
                lambda: score_stilldrawn.a13_h4(by_study, root, a13_pub, code_root=code, b=h_b))}

            def rivals13():
                a9 = score_stilldrawn.a9_rater_scores(root, code_root=code)
                out = score_stilldrawn.rivals(panel_cells, people_cells, score_stilldrawn.metric_a13(root, code_root=code), a9,
                                       metric_direction=score_stilldrawn.A13_DIRECTION)
                return {**out, "a9_raters_found": sorted(a9)}
            head["rivals"] = _attempt(rivals13)
            head["within_rows"] = _attempt(lambda: score_stilldrawn.within_rows(
                panel_cells, people_cells, score_stilldrawn.rows_a13(root, code_root=code), root, code_root=code, b=h_b))
            verdict_a13 = head["questions"]["answer"]["verdict"]
            verdict_a13["within_drawings"] = _within_drawings(verdict_a13["reading"], head["within_rows"])
        else:
            for k in ("stilldrawn_own_test", "rivals", "within_rows"):
                head[k] = {"unavailable": "the panel or the people have no score for any clip"}
        head["when_the_models_disagree"] = dis_a13
        sets["a13_clips"] = head

    result = {
        "inputs": {"rating_files": {"a11": a11.files if a11 else None, "a13": a13.files if a13 else None},
                   "valid_replies_found": found,
                   "vendors": list(vendors)},
        "settings": {"n_boot": n_boot, "seed": seed, "epsilon": epsilon, "h_resamples": "the release's registered value" if h_b is None else h_b,
                     "registered_values": n_boot == N_BOOT and seed == SEED and epsilon == EPSILON and h_b is None},
        "rules_applied": {
            "who_counts": "first rating of each item; a file that rates every item of its study is complete; attention repeats are not scored",
            "attention": {"points": attention.points, "rater_excluded_when": attention.excluded_when},
            "scored_sets": EXPECTED_ITEMS},
        "sets": sets,
        "kill_rule": _kill_rule(sets["a11_clips"]["questions"]["q2"] if a11 else None,
                                sets["a13_clips"]["questions"]["answer"] if a13 else None),
    }
    return _clean(result)


def count_unavailable(x) -> list[str]:
    """Paths of every figure that could not be computed."""
    out = []

    def walk(v, path):
        if isinstance(v, dict):
            if "unavailable" in v:
                out.append("/".join(path) + ": " + str(v["unavailable"]))
            for k, w in v.items():
                walk(w, path + [str(k)])
        elif isinstance(v, list):
            for n, w in enumerate(v):
                walk(w, path + [str(n)])
    walk(x, [])
    return out


# ---------------------------------------------------------------- the summary
def _f(x, nd=3):
    return "undefined" if x is None else f"{x:.{nd}f}"


def _ci(ci):
    return "undefined" if not ci or ci[0] is None else f"{_f(ci[0], 2)} to {_f(ci[1], 2)}"


def _reading_lines(title: str, blk: dict) -> list[str]:
    f = blk["figures"]
    wd = blk.get("within_drawings") or {}
    shown = wd.get("reported_as") or blk["reading"]
    head = f"- {title}: **{shown}** ({blk['n_vendors']} vendors kept, {blk['n_raters']} raters)"
    if wd.get("because"):
        head += f"; within drawings not read ({wd['because']})"
    if f is None:
        return [head]
    return [head, f"  - rho_PH {_f(f['rho_ph'])} ({_ci(f['rho_ph_ci'])}), rho_HH {_f(f['rho_hh'])} ({_ci(f['rho_hh_ci'])}), "
                  f"difference {_f(f['diff'])} ({_ci(f['diff_ci'])}); {f['n_clips']} items, "
                  f"{len(f['dropped_items'])} left out for want of a panel score, {f['boot_undefined']} undefined bootstrap draws"]


def markdown(res: dict) -> str:
    s = res["settings"]
    L = ["# Called Shot: scores", "",
         "Written by `called_shot/run_score.py`. Every figure is score.py's or score_stilldrawn.py's. `undefined` is a figure the data do not define.", ""]
    if not s["registered_values"]:
        L += [f"**Not the registered settings:** bootstrap {s['n_boot']}, seed {s['seed']}, epsilon {s['epsilon']}, "
              f"StillDrawn resamples {s['h_resamples']}.", ""]
    for name, st in res["sets"].items():
        if "not_published" in st:
            L += [f"## {TITLES[name]}", "", f"Not published: {st['not_published']}.", ""]
            continue
        r = st["raters"]
        L += [f"## {TITLES[name]}", ""] + ([f"*{st['label']}*", ""] if name == "a13_clips" else []) + [
              f"Raters included {len(r['included'])}; left out as incomplete {', '.join(r['excluded_incomplete']) or 'none'}; "
              f"by the attention rule {', '.join(r['excluded_attention']) or 'none'}.", ""]
        for q, blk in st["questions"].items():
            panel = blk["panel"]
            L.append(f"### {blk['question']}")
            L.append(f"Panel kept {', '.join(panel['kept']) or 'none'}; dropped {', '.join(panel['dropped']) or 'none'}; "
                     f"items no kept vendor answered: {len(panel['unanswered_items'])}"
                     + (f" ({', '.join(i['code'] for i in panel['unanswered_items'])})" if panel["unanswered_items"] else "") + ".")
            key = "verdict" if "verdict" in blk else "reading_beside_the_verdict"
            L += _reading_lines("Verdict" if key == "verdict" else "Reading beside the verdict", blk[key])
            alt = blk["alternative_annotator_test"]
            if "main_single_answer" in alt:
                L.append("- Alternative annotator test, single answers (pass 1): " + "; ".join(
                    f"{v} {'passes' if b.get('passes') else 'fails'} (omega {_f(b.get('omega'), 2)})" if b.get("available")
                    else f"{v} unavailable" for v, b in alt["main_single_answer"].items()))
                pp = alt["beside_mean_of_several_answers"]["pooled_panel"]
                L.append(f"- Beside it, {LABEL_SEVERAL}: pooled panel {'passes' if pp.get('passes') else 'fails'} "
                         f"(omega {_f(pp.get('omega'), 2)})")
            L.append("")
        for k, title in (("stilldrawn_own_test", "StillDrawn's own test on the panel"), ("rivals", "Against the cheap rivals"),
                         ("within_rows", "Within rows")):
            if k in st:
                v = st[k]
                if "unavailable" in v:
                    L.append(f"- {title}: unavailable ({v['unavailable']})")
                elif k == "stilldrawn_own_test":
                    L.append(f"- {title} ({v['registered_test']}): panel reading {v.get('reading')}; published {v.get('published_reading')}; "
                             f"{v.get('conclusion') or 'no published reading to compare'}")
                elif k == "rivals":
                    L.append(f"- {title}: panel {_f(v['panel'])}, metric as registered {_f(v['metric_oriented'])}, on {v['n']} items; "
                             f"panel closer: {v['panel_closer_than_metric']}")
                else:
                    L.append(f"- {title}: rho within rows {_f(v['rho_within_rows'])}, pooled rho {_f(v['rho'])}, "
                             f"over {v['n_clips']} clips in {v['n_rows']} rows")
        L.append("")
    k = res["kill_rule"]
    L += ["## Kill rule (7.4)", "", f"Readings: {k['readings']}. " + (("Cannot fire: " + "; ".join(k["cannot_fire_because"]) + ".")
                                                                     if k["cannot_fire_because"] else ""),
          f"- Wrong on both: {k['wrong_on_both']}; kept vendors whose single answer passes: "
          f"{k['kept_vendors_whose_single_answer_passes']}",
          f"- **Fires: {k['fires']}**", ""]
    bad = count_unavailable(res)
    if bad:
        L += ["## Figures that could not be computed", ""] + [f"- {b}" for b in bad] + [""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--opened", action="store_true", help="the human ratings are public and the held files are opened")
    ap.add_argument("--release", required=True, help="the StillDrawn public release (its data)")
    ap.add_argument("--held", required=True, help="folder of <vendor>/pass<n>/raw/ held replies")
    ap.add_argument("--out", required=True, help="new folder for scores.json and scores.md")
    ap.add_argument("--vendors", default=",".join(VENDORS))
    ap.add_argument("--code-root", help="where the benchmark's code is imported from; the release unless a test keeps made-up data elsewhere")
    ap.add_argument("--published-a11", help="StillDrawn's published A11 result (default: the release's human_check2_results.json)")
    ap.add_argument("--published-a13", help="StillDrawn's published A13 result")
    ap.add_argument("--n-boot", type=int, default=N_BOOT, help="registered: 10000")
    ap.add_argument("--h-b", type=int, default=None, help="StillDrawn's own resample count; default the release's registered value")
    args = ap.parse_args(argv)
    if not args.opened:
        ap.error("refusing to run without --opened: this script runs once, when the human ratings are public")
    out = Path(args.out)
    targets = [out / "scores.json", out / "scores.md"]
    if any(t.exists() for t in targets):
        raise FileExistsError(f"{[str(t) for t in targets if t.exists()]} already exist; the scoring runs once")
    res = run(args.release, args.held, opened=True, vendors=tuple(args.vendors.split(",")), code_root=args.code_root,
              published_a11=args.published_a11, published_a13=args.published_a13, n_boot=args.n_boot, h_b=args.h_b)
    out.mkdir(parents=True, exist_ok=True)
    with open(targets[0], "x", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False, allow_nan=False)
    with open(targets[1], "x", encoding="utf-8") as fh:
        fh.write(markdown(res))
    print(f"wrote {targets[0]} and {targets[1]}")
    bad = count_unavailable(res)
    if bad:
        print(f"{len(bad)} figure(s) could not be computed; see scores.md", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
