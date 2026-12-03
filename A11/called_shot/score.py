"""Applies the registered scoring rule: panel pooling, the two correlations, the verdict and the alternative annotator test."""
from dataclasses import dataclass
from itertools import combinations

import numpy as np
from scipy import stats

# Float noise must not decide a boundary: 0.80 - 0.10 is 0.7000000000000001, yet 0.70 sits exactly on the line.
_TOL = 1e-9
_MARGIN = 0.10
_FLOOR = 0.40
_MIN_RATERS = 6
_MIN_VENDORS = 3
_MAX_MISSING_SHARE = 0.10
_T_TEST_MIN_ITEMS = 30
# Two alignment scores this close are the same score; a model mean such as 3.0000000000000004 must not lose a tie.
_TIE_TOL = 1e-12
_SPAN = 2.0
# Bootstrap draws are scored in blocks of about this many half-mean values, to bound memory.
_BLOCK_VALUES = 4_000_000


@dataclass
class PanelResult:
    scores: np.ndarray          # one score per clip: mean over kept vendors of each vendor's mean over valid passes
    kept: list[str]
    dropped: list[str]          # vendors missing more than 10% of the study's clips


@dataclass
class AltTestResult:
    omega: float                # share of raters the model beat after Benjamini-Yekutieli
    passes: bool                # omega >= 0.5
    p_values: np.ndarray        # one per rater
    rejected: np.ndarray        # bool per rater
    rho_f: np.ndarray           # model's advantage probability per rater
    rho_h: np.ndarray           # the rater's own
    rho: float                  # mean of rho_f
    test: str = "t"             # "t" from 30 items per rater, "wilcoxon" below


def _ratings_matrix(ratings) -> np.ndarray:
    r = np.asarray(ratings, float)
    if r.ndim != 2:
        raise ValueError("ratings must be (raters, clips)")
    if np.isnan(r).any():
        raise ValueError("every rater must answer every clip")
    return r


def spearman(x, y) -> float:
    """Spearman rank correlation, ties given their average rank."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    if x.ndim != 1 or x.shape != y.shape:
        raise ValueError("spearman needs two vectors of the same length")
    rx, ry = stats.rankdata(x) - (len(x) + 1) / 2, stats.rankdata(y) - (len(y) + 1) / 2
    den = np.sqrt((rx * rx).sum() * (ry * ry).sum())
    return float((rx * ry).sum() / den) if den > 0 else float("nan")


def half_splits(m: int) -> list[tuple[tuple[int, ...], tuple[int, ...]]]:
    """Every distinct way to split m raters into two equal halves (unordered): C(m, m/2) / 2 of them.
    For odd m the halves hold m // 2 and m - m // 2 raters, smaller first: C(m, m // 2) of them."""
    if m < 2:
        raise ValueError("a split needs at least two raters")
    everyone = range(m)
    if m % 2:
        small = list(combinations(everyone, m // 2))
        return [(a, tuple(i for i in everyone if i not in a)) for a in small]
    # Fixing rater 0 in the first half names each unordered split once.
    first = [a for a in combinations(everyone, m // 2) if a[0] == 0]
    return [(a, tuple(i for i in everyone if i not in a)) for a in first]


def _half_sums(ratings: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(splits, clips) sums of each half's ratings. Sums, not means: the sums of integer ratings are exact, so two
    clips with the same half mean stay tied, which a product with 1/6 would not guarantee."""
    m = ratings.shape[0]
    splits = half_splits(m)
    ind_a = np.zeros((len(splits), m))
    ind_b = np.zeros((len(splits), m))
    for s, (a, b) in enumerate(splits):
        ind_a[s, list(a)] = 1.0
        ind_b[s, list(b)] = 1.0
    return ind_a @ ratings, ind_b @ ratings


def _unit_ranks(values: np.ndarray) -> np.ndarray:
    """Average ranks along the last axis, centred and scaled to unit length, so a dot product is Spearman's rho.
    A constant vector has no rank correlation: it comes back as NaN."""
    r = stats.rankdata(values, axis=-1)
    r = r - (r.shape[-1] + 1) / 2
    norm = np.sqrt((r * r).sum(-1, keepdims=True))
    with np.errstate(invalid="ignore", divide="ignore"):
        return r / np.where(norm > 0, norm, np.nan)


def _correlations(panel: np.ndarray | None, sums_a: np.ndarray, sums_b: np.ndarray,
                  draws: np.ndarray) -> tuple[np.ndarray, np.ndarray | None]:
    """rho_HH and rho_PH for each bootstrap draw (a row of clip indices). Both are means over every half-split;
    rho_PH averages the panel's correlation with each half. Returns arrays of shape (draws,)."""
    n_splits, n_clips = sums_a.shape
    block = max(1, _BLOCK_VALUES // (n_splits * n_clips))
    hh = np.empty(len(draws))
    ph = np.empty(len(draws)) if panel is not None else None
    for start in range(0, len(draws), block):
        idx = draws[start:start + block]
        za = _unit_ranks(sums_a[:, idx])                      # (splits, draws, clips)
        zb = _unit_ranks(sums_b[:, idx])
        hh[start:start + len(idx)] = (za * zb).sum(-1).mean(0)
        if panel is not None:
            zp = _unit_ranks(panel[idx])                      # (draws, clips)
            ph[start:start + len(idx)] = (((za + zb) * zp).sum(-1) / 2).mean(0)
    return hh, ph


def rho_hh(ratings: np.ndarray) -> float:
    """Mean over all half-splits of the Spearman correlation between the two halves' clip means. ratings: (raters, clips)."""
    r = _ratings_matrix(ratings)
    a, b = _half_sums(r)
    hh, _ = _correlations(None, a, b, np.arange(r.shape[1])[None, :])
    return float(hh[0])


def rho_ph(panel: np.ndarray, ratings: np.ndarray) -> float:
    """Mean over all half-splits of the panel's Spearman correlation with each half's clip means, both halves averaged."""
    r = _ratings_matrix(ratings)
    p = np.asarray(panel, float)
    if p.shape != (r.shape[1],) or np.isnan(p).any():
        raise ValueError("the panel needs one defined score per clip")
    a, b = _half_sums(r)
    _, ph = _correlations(p, a, b, np.arange(r.shape[1])[None, :])
    return float(ph[0])


def _interval(draws: np.ndarray) -> tuple[float, float]:
    if np.isnan(draws).all():
        return float("nan"), float("nan")
    lo, hi = np.nanpercentile(draws, [2.5, 97.5])
    return float(lo), float(hi)


def readings(panel: np.ndarray, ratings: np.ndarray, n_boot: int = 10000, seed: int = 20261130) -> dict:
    """The three figures behind the verdict with 95% percentile intervals: rho_ph, rho_hh and their difference.
    The bootstrap resamples clips: draws = default_rng(seed).integers(0, n_clips, (n_boot, n_clips)), every draw
    re-scored over all half-splits. A draw in which a correlation is undefined is left out of the interval and counted.
    A clip with no panel score (NaN) is left out of the panel and of the people before anything is computed, and
    listed in "dropped_items" by its position; n_clips counts the clips that remain."""
    r = _ratings_matrix(ratings)
    p = np.asarray(panel, float)
    if p.shape != (r.shape[1],):
        raise ValueError("the panel needs one score per clip")
    dropped = np.flatnonzero(np.isnan(p))
    if len(dropped) == len(p):
        raise ValueError("no clip has a panel score")
    r, p = np.delete(r, dropped, axis=1), np.delete(p, dropped)
    n_clips = r.shape[1]
    a, b = _half_sums(r)
    hh0, ph0 = _correlations(p, a, b, np.arange(n_clips)[None, :])
    draws = np.random.default_rng(seed).integers(0, n_clips, (n_boot, n_clips))
    hh, ph = _correlations(p, a, b, draws)
    diff = ph - hh
    return {
        "rho_ph": float(ph0[0]), "rho_hh": float(hh0[0]), "diff": float(ph0[0] - hh0[0]),
        "rho_ph_ci": _interval(ph), "rho_hh_ci": _interval(hh), "diff_ci": _interval(diff),
        "n_boot": n_boot, "seed": seed, "boot_undefined": int(np.isnan(diff).sum()),
        "n_raters": r.shape[0], "n_clips": n_clips, "n_splits": len(a),
        "dropped_items": dropped.tolist(),
        # A constant panel ranks nothing, so its rho_PH is undefined; the scoring rule reads that as Wrong.
        "panel_constant": bool(np.unique(p).size == 1),
    }


def _vendor_means(passes: np.ndarray) -> np.ndarray:
    """Each clip's mean over the passes that gave a valid score; NaN where none did."""
    ok = ~np.isnan(passes)
    count = ok.sum(0)
    total = np.where(ok, passes, 0.0).sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(count > 0, total / np.where(count > 0, count, 1), np.nan)


def pool_panel(vendors: dict[str, np.ndarray]) -> PanelResult:
    """vendors: name -> (passes, clips) array, NaN where a call gave no valid score."""
    arrays = {k: np.asarray(v, float) for k, v in vendors.items()}
    if any(a.ndim != 2 for a in arrays.values()):
        raise ValueError("each vendor needs a (passes, clips) array")
    if len({a.shape[1] for a in arrays.values()}) > 1:
        raise ValueError("every vendor must cover the same clips")
    kept, dropped, means = [], [], []
    for name, arr in arrays.items():
        vm = _vendor_means(arr)
        # Integer arithmetic: 11 missing of 110 is exactly 10%, which stays in.
        if np.isnan(vm).sum() * 10 > len(vm):
            dropped.append(name)
        else:
            kept.append(name)
            means.append(vm)
    n_clips = next(iter(arrays.values())).shape[1] if arrays else 0
    if not means:
        return PanelResult(np.full(n_clips, np.nan), kept, dropped)
    stack = np.vstack(means)
    answered = (~np.isnan(stack)).sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        scores = np.where(answered > 0, np.nansum(stack, 0) / np.where(answered > 0, answered, 1), np.nan)
    return PanelResult(scores, kept, dropped)


def _reading(rho_ph_: float, rho_hh_: float, n_raters: int) -> str:
    if n_raters < _MIN_RATERS or rho_hh_ < _FLOOR - _TOL:
        return "Not scoreable"
    if rho_ph_ - rho_hh_ >= -_MARGIN - _TOL:
        return "Right"
    if rho_ph_ >= _FLOOR - _TOL:
        return "Partly right"
    return "Wrong"


def verdict(rho_ph: float, rho_hh: float, n_raters: int, n_vendors: int, panel_constant: bool = False) -> str:
    """"Right", "Partly right", "Wrong", "Not scoreable", or "undefined (fewer than three vendors)".
    An undefined rho_PH is read as Wrong only when panel_constant says the panel does not vary across the set's
    items, and only after the Undefined and Not scoreable checks; any other undefined correlation raises."""
    if np.isnan(rho_hh) or (np.isnan(rho_ph) and not panel_constant):
        raise ValueError("a verdict needs both correlations defined")
    if n_vendors < _MIN_VENDORS:
        return "undefined (fewer than three vendors)"
    if np.isnan(rho_ph):
        return "Not scoreable" if n_raters < _MIN_RATERS or rho_hh < _FLOOR - _TOL else "Wrong"
    return _reading(rho_ph, rho_hh, n_raters)


def effective_size(k: int, rbar: float) -> float:
    """k vendors whose errors correlate at rbar on average are worth this many independent ones."""
    denom = 1 + (k - 1) * rbar
    return float(k / denom) if denom > 0 else float("nan")


def benjamini_yekutieli(p_values, q: float) -> np.ndarray:
    """Boolean per p-value: rejected under the Benjamini-Yekutieli step-up procedure at false discovery rate q."""
    p = np.asarray(p_values, float)
    m = len(p)
    if m == 0:
        return np.zeros(0, bool)
    order = np.argsort(p, kind="stable")
    harmonic = (1.0 / np.arange(1, m + 1)).sum()
    limits = (np.arange(1, m + 1) / m) * q / harmonic
    hits = np.flatnonzero(p[order] <= limits)
    rejected = np.zeros(m, bool)
    if len(hits):
        rejected[order[:hits[-1] + 1]] = True
    return rejected


def _one_sided_p(d: np.ndarray, epsilon: float) -> tuple[float, str]:
    """H0: the mean of d is at least epsilon; H1: it is smaller (the model is not worse by as much as epsilon)."""
    n = len(d)
    if n < _T_TEST_MIN_ITEMS:
        shifted = d - epsilon
        if not shifted.any():
            return 1.0, "wilcoxon"
        return float(stats.wilcoxon(shifted, alternative="less").pvalue), "wilcoxon"
    mean, sd = d.mean(), d.std(ddof=1)
    if sd == 0:
        # Every difference is the same number, so the t statistic is plus or minus infinity, or 0 / 0 on the boundary.
        return (0.0 if mean < epsilon else 1.0), "t"
    t = (mean - epsilon) / (sd / np.sqrt(n))
    return float(stats.t.cdf(t, n - 1)), "t"


def alt_test(f: np.ndarray, ratings: np.ndarray, epsilon: float = 0.1, q: float = 0.05) -> AltTestResult:
    """The alternative annotator test (negative RMSE alignment, one-sided t per rater, Benjamini-Yekutieli).
    f: (clips,) model scores; ratings: (raters, clips), every rater answering every clip."""
    r = _ratings_matrix(ratings)
    f = np.asarray(f, float)
    m, n = r.shape
    if m < 2:
        raise ValueError("the test needs at least two raters")
    if f.shape != (n,) or np.isnan(f).any():
        raise ValueError("the model needs one defined score per clip")
    p_values, rho_f, rho_h, tests = np.empty(m), np.empty(m), np.empty(m), []
    for j in range(m):
        others = np.delete(r, j, axis=0)
        s_model = -np.sqrt(((f - others) ** 2).mean(0))
        s_rater = -np.sqrt(((r[j] - others) ** 2).mean(0))
        w_model = (s_model >= s_rater - _TIE_TOL).astype(float)    # a tie counts for both sides
        w_rater = (s_model <= s_rater + _TIE_TOL).astype(float)
        rho_f[j], rho_h[j] = w_model.mean(), w_rater.mean()
        p, test = _one_sided_p(w_rater - w_model, epsilon)
        p_values[j] = p
        tests.append(test)
    rejected = benjamini_yekutieli(p_values, q)
    omega = float(rejected.sum() / m)
    return AltTestResult(omega=omega, passes=bool(2 * rejected.sum() >= m), p_values=p_values, rejected=rejected,
                         rho_f=rho_f, rho_h=rho_h, rho=float(rho_f.mean()), test=tests[0])


def _alt_block(f: np.ndarray, ratings: np.ndarray, epsilon: float, q: float, label: str | None = None) -> dict:
    """The alt-test on the clips where f is defined, as plain Python values."""
    ok = ~np.isnan(f)
    out = {"n_items": int(ok.sum())}
    if label:
        out["label"] = label
    if ok.sum() < 2:
        return {**out, "available": False}
    r = alt_test(f[ok], ratings[:, ok], epsilon, q)
    return {**out, "available": True, "epsilon": epsilon, "q": q, "omega": r.omega, "passes": r.passes, "rho": r.rho,
            "test": r.test, "p_values": r.p_values.tolist(), "rejected": r.rejected.tolist(),
            "rho_f": r.rho_f.tolist(), "rho_h": r.rho_h.tolist()}


def _complete_pearson(columns: list[np.ndarray]) -> float:
    """Mean pairwise Pearson correlation over the clips every column has."""
    stack = np.vstack(columns)
    ok = ~np.isnan(stack).any(0)
    if len(columns) < 2 or ok.sum() < 3:
        return float("nan")
    corr = np.corrcoef(stack[:, ok])
    return float(corr[np.triu_indices(len(columns), 1)].mean())


def report(vendors: dict[str, np.ndarray], ratings: np.ndarray, epsilon: float = 0.1, q: float = 0.05) -> dict:
    """The items the scoring rule prints beside the verdict when vendors disagree. vendors: name -> (passes, clips)
    array, NaN where a call gave no valid score; ratings: (raters, clips). Plain Python values throughout."""
    r = _ratings_matrix(ratings)
    arrays = {k: np.asarray(v, float) for k, v in vendors.items()}
    pooled = pool_panel(arrays)
    means = {k: _vendor_means(a) for k, a in arrays.items()}
    names = list(arrays)
    human_mean = r.mean(0)
    n_raters = r.shape[0]

    per_vendor = {}
    for k in names:
        ok = ~np.isnan(means[k])
        if ok.sum() >= 3:
            ph, hh = rho_ph(means[k][ok], r[:, ok]), rho_hh(r[:, ok])
            reading = "undefined" if np.isnan(ph) or np.isnan(hh) else _reading(ph, hh, n_raters)
        else:
            ph, hh, reading = float("nan"), float("nan"), "undefined"
        per_vendor[k] = {"rho_ph": ph, "rho_hh": hh, "reading": reading, "label": "per vendor, no verdict",
                         "n_clips": int(ok.sum()), "kept": k in pooled.kept}

    pairs = {}
    for a, b in combinations(names, 2):
        ok = ~np.isnan(means[a]) & ~np.isnan(means[b])
        pairs[f"{a}|{b}"] = spearman(means[a][ok], means[b][ok]) if ok.sum() >= 3 else float("nan")

    self_agreement = {}
    for k in names:
        p = arrays[k]
        ok = ~np.isnan(p[0]) & ~np.isnan(p[1]) if p.shape[0] >= 2 else np.zeros(p.shape[1], bool)
        self_agreement[k] = spearman(p[0][ok], p[1][ok]) if ok.sum() >= 3 else float("nan")

    kept = pooled.kept
    rbar = _complete_pearson([means[k] - human_mean for k in kept]) if kept else float("nan")
    eff = effective_size(len(kept), rbar) if len(kept) >= 2 else float(len(kept))

    sd_people = r.std(0, ddof=1)
    if kept:
        stack = np.vstack([means[k] for k in kept])
        spread = stack.max(0) - stack.min(0)                # NaN where any kept vendor has no score for the clip
    else:
        spread = np.full(r.shape[1], np.nan)
    wide = np.nan_to_num(spread, nan=-1.0) >= _SPAN - _TOL
    unanswered = np.isnan(pooled.scores)                    # no kept vendor answered: out of every figure, the people's too
    disagreement = {
        "span_threshold": _SPAN, "n": int(wide.sum()), "clips": np.flatnonzero(wide).tolist(),
        "people_sd_on_those": float(sd_people[wide].mean()) if wide.any() else float("nan"),
        "people_sd_rest": float(sd_people[~wide & ~unanswered].mean()) if (~wide & ~unanswered).any() else float("nan"),
    }

    single = "single answer, as the paper runs it"
    several = "mean of several answers; favoured by construction"
    first_pass = {k: a[:1] for k, a in arrays.items()}
    alt = {
        "per_vendor": {k: _alt_block(means[k], r, epsilon, q, several) for k in names},
        "pooled": _alt_block(pooled.scores, r, epsilon, q, several),
        "per_vendor_pass1": {k: _alt_block(_vendor_means(first_pass[k]), r, epsilon, q, single) for k in names},
        # Pass 1 pooled is still four vendors averaged, so it carries the averaging advantage (protocol §7.2.1).
        "pooled_pass1": _alt_block(pool_panel(first_pass).scores, r, epsilon, q, several),
    }
    return {"kept": list(pooled.kept), "dropped": list(pooled.dropped), "per_vendor": per_vendor,
            "vendor_pairs": pairs, "self_agreement": self_agreement, "mean_error_correlation": rbar,
            "effective_size": eff, "disagreement": disagreement, "alt_test": alt,
            "unanswered_items": np.flatnonzero(unanswered).tolist()}
