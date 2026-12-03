"""StillDrawn's own registered tests (A11-H3, A13-H4) re-run with the panel's clip scores where the raters' means go,
and the cheap rivals set beside them.

The benchmark's code is imported from the release at run time and never copied: the release is the registered
instrument, so a patched copy would be a different test."""
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

from called_shot.score import spearman

STUDIES = ("burst", "push")
A11_METRIC = "edge_abs_slope"
# The sign each study registered for its metric against the people's scores; oriented so that +1 means "tracks".
A11_DIRECTION = -1      # more edge decay, less "same image"
A13_DIRECTION = 1       # more line drift, more of the asked motion

# Modules the release's scripts import by bare name; a copy loaded from another release must not be reused.
_SIBLINGS = {"a9_adherence": "analysis/a9_adherence.py", "rank_stats": "analysis/rank_stats.py",
             "registration": "harness/registration.py"}
_loaded: dict[Path, object] = {}


def _load(code_root, rel: str):
    """The release's script at code_root/rel, imported by file path. Writes nothing into the release: no bytecode,
    and the sys.path entries its scripts add are removed again."""
    root = Path(code_root).resolve()
    path = root / rel
    if path in _loaded:
        return _loaded[path]
    if not path.is_file():
        raise FileNotFoundError(f"the benchmark's code is not at {path}")
    for name, sibling in _SIBLINGS.items():
        mod = sys.modules.get(name)
        if mod is not None and Path(getattr(mod, "__file__", "") or "").resolve() != root / sibling:
            del sys.modules[name]
    keep_path, keep_flag = list(sys.path), sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(f"_stilldrawn_{path.stem}_{len(_loaded)}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = keep_path
        sys.dont_write_bytecode = keep_flag
    _loaded[path] = mod
    return mod


def _a11(code_root):
    return _load(code_root, "analysis/human_check2/collect.py")


def _a13(code_root):
    return _load(code_root, "analysis/a13_adherence.py")


def _json(path: Path):
    return json.loads(Path(path).read_text())


def _defined(v) -> bool:
    return v is not None and math.isfinite(float(v))


def _to_cells(scores: dict, code_to_cell: dict, where: str) -> dict:
    """Scores keyed by the page's clip codes or by public cell ids, re-keyed by cell id."""
    known = set(code_to_cell.values())
    out = {}
    for key, value in scores.items():
        cell = code_to_cell.get(key, key)
        if cell not in known:
            raise ValueError(f"{where}: {key!r} is neither a clip code nor a cell of this study")
        if cell in out:
            raise ValueError(f"{where}: {cell!r} is scored twice (once by its code, once by its cell id)")
        out[cell] = value
    return out


def _published_reading(published, key: str):
    if published is None or isinstance(published, str):
        return published
    return published["reading"] if "reading" in published else published[key]["reading"]


def _conclusion(panel_reading: str, published_reading):
    if published_reading is None:
        return None
    return "same conclusion" if panel_reading == published_reading else "different conclusion"


# ---------------------------------------------------------------- A11-H3
def _a11_inputs(release_root):
    root = Path(release_root)
    o2c = _json(root / "analysis" / "human_check2" / "mapping.json")["opaque_to_cell"]
    rows = {r["cell_id"]: r for r in _json(root / "analysis" / "out" / "results_table.json")}
    return o2c, rows


def a11_cell_means(panel_means: dict, release_root) -> dict:
    """The panel's A11 scores keyed by public cell id."""
    o2c, _ = _a11_inputs(release_root)
    return _to_cells(panel_means, o2c, "A11")


def metric_a11(release_root) -> dict:
    """Edge decay (edge |slope|) per A11 cell, from the release's results table."""
    o2c, rows = _a11_inputs(release_root)
    return {c: float(rows[c][A11_METRIC]) for c in o2c.values() if rows[c][A11_METRIC] is not None}


def a11_h3(panel_means: dict, release_root, published=None, *, code_root=None, seed=None, b=None) -> dict:
    """A11-H3 by the release's own `h3`, with the panel's "same image" scores in place of the people's clip means.
    panel_means: clip code (or public cell id) -> score; a clip with no defined score drops out, as a clip with
    no metric does in the benchmark, and is listed. published: the published h3 result (its dict, the whole
    results file, or just its reading). code_root: where the code is imported from, release_root unless a test
    keeps made-up data elsewhere."""
    collect = _a11(code_root or release_root)
    o2c, rows = _a11_inputs(release_root)
    by_cell = _to_cells(panel_means, o2c, "A11")
    x, y, dropped = [], [], []
    # The same pairs, in the same order, as collect.run builds them: the bootstrap's draws index into this order.
    for code in sorted(o2c):
        edge, score = rows[o2c[code]][A11_METRIC], by_cell.get(o2c[code])
        if edge is None or not _defined(score):
            dropped.append(code)
        else:
            x.append(edge)
            y.append(float(score))
    res = collect.h3(x, y, collect.SEED if seed is None else seed, collect.B if b is None else b)
    pub = _published_reading(published, "h3")
    return {**res, "dropped_clips": dropped, "published_reading": pub, "conclusion": _conclusion(res["reading"], pub)}


# ---------------------------------------------------------------- A13-H4
def a13_cell_means(panel_means_by_study: dict, release_root, *, code_root=None) -> dict:
    """The panel's A13 scores keyed by public cell id, from {study: {clip code or cell id: score}}."""
    a13 = _a13(code_root or release_root)
    m = a13.load_mapping(Path(release_root) / "analysis" / "adherence_a13")
    out = {}
    for study, scores in panel_means_by_study.items():
        if study not in STUDIES:
            raise ValueError(f"A13: study {study!r} is not one of {STUDIES}")
        out.update(_to_cells(scores, m["studies"][study]["code_to_cell"], f"A13 {study}"))
    return out


def _a13_cells(release_root, code_root):
    a13 = _a13(code_root or release_root)
    return a13, a13.a9.load_cells(release_root)


def metric_a13(release_root, *, code_root=None) -> dict:
    """Line drift per A13 cell (the 110 primary clips), from the release's results table."""
    _, cells = _a13_cells(release_root, code_root)
    return {c: v["drift"] for c, v in cells.items()}


def rows_a13(release_root, *, code_root=None) -> dict:
    """Each A13 cell's row (a drawing and a motion class), by the release's own `row_of`."""
    a13, cells = _a13_cells(release_root, code_root)
    return {c: a13.row_of(v) for c, v in cells.items()}


def a13_h4(panel_means_by_study: dict, release_root, published=None, *, code_root=None, seed=None, b=None) -> dict:
    """A13-H4 by the release's own `h4`, with the panel's adherence scores in place of the raters' clip means.
    Clips with no defined panel score are left out of `cell_ids`, which h4 takes as an argument, and listed."""
    a13, cells = _a13_cells(release_root, code_root)
    by_cell = a13_cell_means(panel_means_by_study, release_root, code_root=code_root)
    unknown = sorted(set(by_cell) - set(cells))
    if unknown:
        raise ValueError(f"A13: not primary cells: {unknown[:3]}")
    ids = [c for c in sorted(cells) if _defined(by_cell.get(c))]
    if not ids:
        raise ValueError("A13: the panel has no defined score for any clip")
    res = a13.h4(cells, ids, np.array([float(by_cell[c]) for c in ids]),
                 a13.SEED if seed is None else seed, a13.B if b is None else b)
    pub = _published_reading(published, "A13-H4")
    return {**res, "dropped_clips": sorted(set(cells) - set(ids)), "published_reading": pub,
            "conclusion": _conclusion(res["reading"], pub)}


def within_rows(panel: dict, human: dict, rows: dict, release_root, *, code_root=None, seed=None, b=None) -> dict:
    """A13's within-row statistic (the one it reports beside H4): the Spearman rho of ranks taken inside each row,
    with its p from permuting the scores inside rows, by the release's own `within_strata`, the panel in the
    metric's place and the people's clip means as the other side. All three dicts are keyed by cell id.
    Cells are taken in sorted order, as h4 takes them, so the metric in place of the panel reproduces h4's own."""
    a13 = _a13(code_root or release_root)
    ids = [c for c in sorted(human) if c in panel and c in rows and _defined(panel[c]) and _defined(human[c])]
    if not ids:
        raise ValueError("within_rows: no clip has a panel score, a human mean and a row")
    w = a13.rs.within_strata([float(panel[c]) for c in ids], [float(human[c]) for c in ids], [rows[c] for c in ids],
                             a13.SEED if seed is None else seed, a13.B if b is None else b)
    return {"n_clips": len(ids), "n_rows": w["strata"], "rho": w["rho"], "p_one_sided": w["p_pooled_within_strata_perm"],
            "permutations": w["permutations"], "seed": a13.SEED if seed is None else seed,
            "rho_within_rows": w["rho_within"], "p_within_rows": w["p_within"]}


# ---------------------------------------------------------------- the rivals
def a9_rater_scores(release_root, *, code_root=None) -> dict:
    """A9's two raters' scores by cell id, read and checked by the release's own loader. A rater with no files
    is left out."""
    a13, cells = _a13_cells(release_root, code_root)
    a9 = a13.a9
    adh = Path(release_root) / "analysis" / "adherence"
    config = a9.load_config(adh)
    out = {}
    for rater in a9.RATERS:
        got = a9.load_ratings(adh, rater, cells, config)
        if got is not None:
            out[rater] = got[0]
    return out


def rivals(panel: dict, human_means: dict, metric: dict, a9_means: dict | None = None, *,
           metric_direction: int = 1) -> dict:
    """Spearman of the panel and of the registered metric with the people's clip means, on the same clips.
    a9_means: {rater: {clip: score}}; with two raters or more, their per-clip mean as well.
    metric_direction: the sign the study registered for the metric (A11_DIRECTION, A13_DIRECTION). The metric's
    figure is also given with that sign applied, so a panel and a metric that both track read as positive."""
    series = [panel, human_means, metric, *(a9_means or {}).values()]
    keys = sorted(set.intersection(*(set(s) for s in series)))
    keys = [k for k in keys if all(_defined(s[k]) for s in series)]
    if len(keys) < 3:
        raise ValueError("rivals: fewer than three clips are scored by the panel, the metric and the people")
    h = [float(human_means[k]) for k in keys]
    p_rho = spearman([float(panel[k]) for k in keys], h)
    m_rho = spearman([float(metric[k]) for k in keys], h)
    oriented = metric_direction * m_rho
    out = {"n": len(keys), "panel": p_rho, "metric": m_rho, "metric_direction": metric_direction,
           "metric_oriented": oriented,
           "panel_closer_than_metric": None if math.isnan(p_rho) or math.isnan(oriented) else bool(p_rho > oriented)}
    if a9_means:
        out["a9"] = {r: spearman([float(s[k]) for k in keys], h) for r, s in a9_means.items()}
        if len(a9_means) >= 2:
            out["a9"]["mean_of_raters"] = spearman(
                [float(np.mean([s[k] for s in a9_means.values()])) for k in keys], h)
    return out
