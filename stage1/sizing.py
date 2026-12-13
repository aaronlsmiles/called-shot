"""What gap between two arms can the 20 clips show? Sized on the people's real ratings of the second question with
made-up arms: the people's clip means plus noise, the two arms' errors half shared. No model answer is involved.

Matches the sub-plan's table: 200 runs per row, a paired bootstrap of 300 draws per run (not the 10,000 the
figures use), 300 draws for each arm's expected rho_PH, seed 20261203. The draws are vectorised through the scoring
rule's own half-split code, so the random stream differs from the plan-time script and each share agrees with the
table's to within sampling noise, not digit for digit.

    python3 -m stage1.sizing --release <path to the public release> [--runs 200]"""
import argparse
from pathlib import Path

import numpy as np

from called_shot import score
from stage1 import a6

SEED = 20261203
BOOTS = 300
REPS = 300
SHARE = 0.5                      # how much of each arm's error is common to both arms
ROWS = [(0.5, 0.5), (0.5, 0.9), (0.5, 1.2), (0.5, 1.6), (0.5, 2.2), (0.9, 1.6), (0.9, 2.2), (0.9, 3.0)]


def sizing_rows(people: np.ndarray, runs: int = 200, seed: int = SEED) -> list[dict]:
    """One dict per row: noise levels, each arm's expected rho_PH, the mean gap, and the share of runs whose paired
    interval of the gap excludes 0. people: (raters, clips)."""
    rng = np.random.default_rng(seed)
    n = people.shape[1]
    sums = score._half_sums(people)
    mean_h = people.mean(0)
    sd_h = mean_h.std(ddof=1)

    def arm(noise: float, shared: np.ndarray) -> np.ndarray:
        e = np.sqrt(SHARE) * shared + np.sqrt(1 - SHARE) * rng.normal(0, 1, n)
        return mean_h + noise * sd_h * e

    expected = {}
    for noise in sorted({x for row in ROWS for x in row}):
        expected[noise] = float(np.mean([score.rho_ph(arm(noise, rng.normal(0, 1, n)), people) for _ in range(REPS)]))

    out = []
    for na, nb in ROWS:
        hits, gaps = 0, []
        for _ in range(runs):
            shared = rng.normal(0, 1, n)
            a, b = arm(na, shared), arm(nb, shared)
            gaps.append(score.rho_ph(a, people) - score.rho_ph(b, people))
            draws = rng.integers(0, n, (BOOTS, n))
            diff = score._correlations(a, *sums, draws)[1] - score._correlations(b, *sums, draws)[1]
            lo, hi = np.percentile(diff[~np.isnan(diff)], [2.5, 97.5])
            hits += bool(lo > 0 or hi < 0)
        out.append({"noise_a": na, "noise_b": nb, "rho_a": expected[na], "rho_b": expected[nb],
                    "mean_gap": float(np.mean(gaps)), "share": hits / runs})
    return out


def format_rows(rows: list[dict]) -> str:
    lines = ["| True rho_PH of arm A | of arm B | Gap | Runs in which the interval excludes 0 |", "|---|---|---|---|"]
    lines += [f"| {r['rho_a']:.2f} | {r['rho_b']:.2f} | {r['rho_a'] - r['rho_b']:.2f} | {r['share']:.0%} |" for r in rows]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--release", required=True, type=Path)
    ap.add_argument("--runs", type=int, default=200)
    args = ap.parse_args(argv)
    print(format_rows(sizing_rows(a6.load(args.release).q2, runs=args.runs)))


if __name__ == "__main__":
    main()
