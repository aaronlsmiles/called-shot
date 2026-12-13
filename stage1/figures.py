"""The Stage 1 figures: pure functions of arrays, bootstrapped over clips.

Shapes: an arm's runs are (answers, clips); people are (raters, clips); a panel vector is (clips,).
Every bootstrap draws rng.integers(0, n_clips, (10_000, n_clips)) once per call from default_rng(seed), so the two
arms of a comparison are resampled with the same clips. A draw in which a statistic is undefined (a constant
vector ranks nothing) is left out of the interval and counted in n_undefined."""
import numpy as np
from scipy.optimize import linear_sum_assignment

from called_shot import score
from stage1 import a6

N_DRAWS = 10_000
CARRIES_TASTE = "Weights carry taste"
ADDS_NOTHING = "After leniency, the model adds nothing about one person"
CARRIES_CLIP_INFORMATION = "The model carries clip information"
SHARED_SLOPE_ENOUGH = "Personal weights add nothing over one shared slope"
CALIBRATED_TAIL = 0.025
_TIE = 1e-12                       # a statistic within this of the observed counts as at least as large
_BEATS = 1e-9                      # a fit beats another only by more than float noise on a 1..5 scale


def _draws(seed: int, n_clips: int) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, n_clips, (N_DRAWS, n_clips))


def _interval(values: np.ndarray) -> tuple[tuple[float, float], int]:
    """95% percentile interval over the defined values, and how many were undefined."""
    ok = values[~np.isnan(values)]
    n_undefined = int(len(values) - len(ok))
    if not len(ok):
        return (float("nan"), float("nan")), n_undefined
    lo, hi = np.percentile(ok, [2.5, 97.5])
    return (float(lo), float(hi)), n_undefined


def _runs(a, name: str = "answers") -> np.ndarray:
    a = np.asarray(a, float)
    if a.ndim != 2:
        raise ValueError(f"{name} must be (answers, clips)")
    return a


def _per_clip_sd(a: np.ndarray) -> np.ndarray:
    # Equal answers must give an exact 0: float rounding in the mean would otherwise leave a 1e-16 that ranks as spread.
    return np.where(np.ptp(a, axis=0) == 0, 0.0, a.std(axis=0, ddof=1))


def _all_identical(a: np.ndarray) -> float:
    return float((np.ptp(a, axis=0) == 0).mean())


def spread_gap(a, b, seed: int) -> dict:
    """Figure 1. Mean over clips of the SD of the answers (ddof 1) for A and B, their difference A - B with a paired
    bootstrap interval, and the share of clips on which every answer is the same."""
    a, b = _runs(a), _runs(b)
    if a.shape[1] != b.shape[1]:
        raise ValueError("both arms must cover the same clips")
    sd_a, sd_b = _per_clip_sd(a), _per_clip_sd(b)
    draws = _draws(seed, a.shape[1])
    interval, n_undefined = _interval(sd_a[draws].mean(1) - sd_b[draws].mean(1))
    return {
        "spread_a": float(sd_a.mean()), "spread_b": float(sd_b.mean()),
        "difference": float(sd_a.mean() - sd_b.mean()), "interval": interval, "n_undefined": n_undefined,
        "all_identical_share_a": _all_identical(a), "all_identical_share_b": _all_identical(b),
        "n_clips": a.shape[1], "n_draws": N_DRAWS,
    }


def offsets(agents) -> dict:
    """Figure 2. SD (ddof 1) of the answers' means over clips: how far apart the runs sit as wholes."""
    agents = _runs(agents)
    means = agents.mean(axis=1)
    return {"sd": float(means.std(ddof=1)), "run_means": [float(m) for m in means],
            "n_clips": agents.shape[1], "n_draws": 0}


def spread_follows(agents, people, seed: int) -> dict:
    """Figure 3. Spearman, over clips, between the answers' per-clip SD and the people's, with a bootstrap interval."""
    agents, people = _runs(agents), _runs(people, "people")
    if agents.shape[1] != people.shape[1]:
        raise ValueError("agents and people must cover the same clips")
    sd_a, sd_p = _per_clip_sd(agents), _per_clip_sd(people)
    draws = _draws(seed, agents.shape[1])
    boot = (score._unit_ranks(sd_a[draws]) * score._unit_ranks(sd_p[draws])).sum(-1)
    interval, n_undefined = _interval(boot)
    return {"rho": score.spearman(sd_a, sd_p), "interval": interval, "n_undefined": n_undefined,
            "n_clips": agents.shape[1], "n_draws": N_DRAWS}


def _boot_rho_ph(panel: np.ndarray, sums: tuple[np.ndarray, np.ndarray], draws: np.ndarray) -> np.ndarray:
    return score._correlations(panel, sums[0], sums[1], draws)[1]


def rho_gap(a, b, people, seed: int) -> dict:
    """Figure 4. rho_PH of two panel vectors against the people, and their difference A - B with a paired interval."""
    a, b, people = np.asarray(a, float), np.asarray(b, float), _runs(people, "people")
    sums = score._half_sums(people)
    draws = _draws(seed, people.shape[1])
    interval, n_undefined = _interval(_boot_rho_ph(a, sums, draws) - _boot_rho_ph(b, sums, draws))
    rho_a, rho_b = score.rho_ph(a, people), score.rho_ph(b, people)
    return {"rho_a": rho_a, "rho_b": rho_b, "difference": rho_a - rho_b, "interval": interval,
            "n_undefined": n_undefined, "n_clips": people.shape[1], "n_draws": N_DRAWS}


def split_half(agents) -> float:
    """Figure 5. Three answers against three, averaged over every split: how much the agents agree among themselves."""
    return score.rho_hh(_runs(agents))


def _table(agents: np.ndarray, people: np.ndarray) -> np.ndarray:
    return np.array([[score.spearman(x, p) for p in people] for x in agents])


def _best_matching(table: np.ndarray) -> tuple[list[int], float]:
    """Best one-to-one matching; an undefined entry counts as 0, since a flat vector ranks nothing."""
    rows, cols = linear_sum_assignment(np.nan_to_num(table), maximize=True)
    return [int(c) for c in cols], float(np.nan_to_num(table)[rows, cols].mean())


def matched(agents, people) -> dict:
    """Figure 6. Agent k by person j Spearman table (None where undefined, counted in n_undefined_entries) and the
    one-to-one matching with the largest summed rho; an undefined entry counts as 0 in the matching."""
    agents, people = _runs(agents), _runs(people, "people")
    table = _table(agents, people)
    assignment, mean = _best_matching(table)
    return {"table": [[None if np.isnan(v) else float(v) for v in row] for row in table],
            "assignment": assignment, "mean_matched_rho": mean, "n_undefined_entries": int(np.isnan(table).sum())}


def _boot_matched(agents: np.ndarray, people: np.ndarray, draws: np.ndarray) -> np.ndarray:
    za = score._unit_ranks(agents[:, draws])                         # (agents, draws, clips)
    zp = score._unit_ranks(people[:, draws])
    tables = np.einsum("kdc,jdc->dkj", za, zp)
    out = np.full(len(draws), np.nan)
    for d, t in enumerate(tables):
        if not np.isnan(t).all():
            out[d] = _best_matching(t)[1]
    return out


def matched_gap(a, b, people, seed: int) -> dict:
    """Figure 6, two agent sets: the gap in mean matched rho, the matching redone in each bootstrap draw. Undefined
    table entries count as 0; a draw is left out only if one arm's whole table is undefined."""
    a, b, people = _runs(a), _runs(b), _runs(people, "people")
    draws = _draws(seed, people.shape[1])
    interval, n_undefined = _interval(_boot_matched(a, people, draws) - _boot_matched(b, people, draws))
    ma, mb = matched(a, people), matched(b, people)
    return {"matched_a": ma["mean_matched_rho"], "matched_b": mb["mean_matched_rho"],
            "difference": ma["mean_matched_rho"] - mb["mean_matched_rho"], "interval": interval,
            "n_undefined": n_undefined, "undefined_entries_a": ma["n_undefined_entries"],
            "undefined_entries_b": mb["n_undefined_entries"], "n_clips": people.shape[1], "n_draws": N_DRAWS}


def matched_null_test(agents, people, seed: int, n_shuffles: int = 2000) -> dict:
    """Figure 6, calibrated. The mean matched rho of the agents against the people, and the share of rebuilt people
    that match the same agents as well. A rebuilt person is the per-clip mean of the people plus that person's own
    residuals shuffled across clips: it keeps the crowd and every person's spread and loses who rated what, so only
    agents that follow individuals beat it. p = (1 + shuffles at least as high) / (1 + n_shuffles)."""
    agents, people = _runs(agents), _runs(people, "people")
    if agents.shape[1] != people.shape[1]:
        raise ValueError("agents and people must cover the same clips")
    observed = matched(agents, people)
    mean = people.mean(0)
    resid = np.broadcast_to(people - mean, (n_shuffles, *people.shape)).copy()
    shuffled = np.random.default_rng(seed).permuted(resid, axis=-1)
    # Rounded so values meant to be equal still tie when ranked.
    rebuilt = np.round(mean + shuffled, 9)
    tables = np.einsum("kc,sjc->skj", score._unit_ranks(agents), score._unit_ranks(rebuilt))
    null = np.array([_best_matching(t)[1] for t in tables])
    stat = observed["mean_matched_rho"]
    return {"mean_matched_rho": stat, "p": float((1 + (null >= stat - _TIE).sum()) / (1 + n_shuffles)),
            "n_shuffles": int(n_shuffles), "seed": int(seed), "null_mean": float(null.mean()),
            "null_p97_5": float(np.percentile(null, 97.5)), "n_clips": int(agents.shape[1]),
            "n_undefined_entries": observed["n_undefined_entries"]}


def _fit_predict(x_train: np.ndarray, y_train: np.ndarray, x_new: float) -> float:
    """a + b * x by least squares; a constant regressor has no slope, so it predicts the mean of y."""
    xm = x_train.mean()
    var = ((x_train - xm) ** 2).sum()
    if var < 1e-12:
        return float(y_train.mean())
    b = ((x_train - xm) * (y_train - y_train.mean())).sum() / var
    return float(y_train.mean() + b * (x_new - xm))


def taste_weights(x, people) -> dict:
    """Figure W. For each person, leave each clip out in turn and predict their score on it from the plain answer x as
    a + b * x fitted on the other clips (clipped to 1..5). Beside it: x itself, the person's own mean, the other
    people's mean fitted the same way, and leniency plus one slope shared by everyone (the least-squares slope of the
    people's mean on x, each person keeping their own intercept). Mean absolute error over clips for each."""
    x, people = np.asarray(x, float), _runs(people, "people")
    n, n_clips = people.shape
    crowd = people.mean(0)
    shared = np.empty((n, n_clips))
    for i in range(n_clips):
        keep = np.arange(n_clips) != i
        xm, var = x[keep].mean(), ((x[keep] - x[keep].mean()) ** 2).sum()
        b = 0.0 if var < 1e-12 else ((x[keep] - xm) * (crowd[keep] - crowd[keep].mean())).sum() / var
        shared[:, i] = people[:, keep].mean(1) - b * xm + b * x[i]
    per_rater = []
    for j in range(n):
        y = people[j]
        others = np.delete(people, j, axis=0).mean(0)
        err = {k: np.empty(n_clips) for k in ("mae_weighted", "mae_raw", "mae_leniency_only", "mae_other_people",
                                              "mae_shared_slope")}
        for i in range(n_clips):
            keep = np.arange(n_clips) != i
            err["mae_weighted"][i] = abs(np.clip(_fit_predict(x[keep], y[keep], x[i]), 1, 5) - y[i])
            err["mae_raw"][i] = abs(np.clip(x[i], 1, 5) - y[i])
            err["mae_leniency_only"][i] = abs(y[keep].mean() - y[i])
            err["mae_other_people"][i] = abs(np.clip(_fit_predict(others[keep], y[keep], others[i]), 1, 5) - y[i])
            err["mae_shared_slope"][i] = abs(np.clip(shared[j, i], 1, 5) - y[i])
        per_rater.append({k: float(v.mean()) for k, v in err.items()})
    needed = n - 1
    n_len = sum(r["mae_weighted"] < r["mae_leniency_only"] - _BEATS for r in per_rater)
    n_shared = sum(r["mae_weighted"] < r["mae_shared_slope"] - _BEATS for r in per_rater)
    return {"per_rater": per_rater, "n_better_than_leniency": int(n_len), "n_better_than_shared_slope": int(n_shared),
            "needed": needed,
            "reading": CARRIES_TASTE if n_shared >= needed else SHARED_SLOPE_ENOUGH,
            "reading_clip_information": CARRIES_CLIP_INFORMATION if n_len >= needed else ADDS_NOTHING,
            "n_clips": n_clips, "n_draws": 0}


def _mean_or_none(values: list[float]) -> float | None:
    values = [v for v in values if not np.isnan(v)]
    return float(np.mean(values)) if values else None


def _none_if_nan(v: float) -> float | None:
    return None if np.isnan(v) else float(v)


def where_you_land(agent, people, alpha=a6.alpha_ordinal, metric=None) -> dict:
    """Figure M: the public 'where you land' for a complete panel, with the agent as one more rater."""
    agent, people = np.asarray(agent, float), _runs(people, "people")
    n = people.shape[0]
    loo = [np.delete(people, k, axis=0).mean(0) for k in range(n)]
    rho_you = _mean_or_none([score.spearman(agent, m) for m in loo])
    rater_rhos = [_none_if_nan(score.spearman(people[k], loo[k])) for k in range(n)]
    mean = people.mean(0)
    out = {
        "rho_you": rho_you, "rater_rhos": rater_rhos,
        "ranks_above": 0 if rho_you is None else sum(r is not None and rho_you > r for r in rater_rhos),
        "of": n, "mae": float(np.abs(agent - mean).mean()), "signed_bias": float((agent - mean).mean()),
        "alpha_panel": alpha(people), "alpha_with_agent": alpha(np.vstack([people, agent])),
    }
    if metric is not None:
        metric = np.asarray(metric, float)
        out["metric_rho"] = _none_if_nan(score.spearman(agent, metric))
        out["metric_rho_raters"] = [_none_if_nan(score.spearman(p, metric)) for p in people]
    return out
