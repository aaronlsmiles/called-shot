# Cross-check of `called_shot/score.py` against the authors' alternative annotator test

Run 30 Nov 2026. Question: does `score.alt_test` give what the authors' own code gives, on the same inputs? The protocol follows the paper (draft §2, point 3); this is the check that the script, written from the paper, agrees with the code the authors published. The authors' code is never imported by `called_shot/`; it was run in a throwaway environment.

**Result in one line.** On every input with 30 or more items per rater (eight cases, 60 per-rater tests) the two agree on every decision and every advantage probability, and on every p-value to 1e-14 relative. No disagreement of method was found. One difference of scope is below the 30-item line, where the authors' code has no test at all (section 5).

## 1. What was run

| | |
|---|---|
| Repository | https://github.com/nitaytech/AltTest |
| Commit (HEAD of the default branch on 30 Nov 2026) | `18428b1f4f34ac61c4978bc180263b90111e7337` (3 Aug 2025, "updated faq + simulation") |
| Our side | `called_shot/score.py`, sha256 `8060011f49a9dfb967f1be617beaa955382121263f241ccbe67e647e4c79f62f` (the file at the time of this run) |
| Environment | Python 3.12.10, numpy 2.4.4 and scipy 1.17.1 (the repo's pins), in a venv made for the purpose. Nothing else was installed: the authors' alt-test needs only numpy and scipy (its README says "the only requirement is ... scipy"). The notebook's simulation section also imports scikit-learn, pandas, matplotlib, seaborn and tqdm; it was not run, so none was installed. |
| Settings | epsilon 0.1, q 0.05, alignment score `neg_rmse` (the paper's choice for 1 to 5 scales) |

**The clone's files, and what each does.** `git ls-files` lists 1,127 files. The three that hold text or code were read in full before anything ran:

- `README.md`: the quick start (input format: a dictionary per annotator, a dictionary for the model), the simulation parameters, the dataset layout and an FAQ. Statements that matter here: at least 30 instances per annotator for the t-test; fewer than 30 calls for "a non-parametric test, such as the Wilcoxon signed-rank test" (not implemented in the code); epsilon 0.1 for crowd workers; a rank-based variant exists only as advice.
- `alt_test_example.ipynb`: the implementation (code cell 2: `by_procedure`, `accuracy`, `neg_rmse`, `ttest`, `alt_test`), a loop that runs it on the paper's datasets (cell 4), and the simulation of Appendix C (cells 6 to 8: data generation, bootstrap, plotting). Only cell 2 is the test.
- `data/preprocess_outputs.py`: parsers that turn raw LLM replies into annotations for the paper's datasets (it calls `eval` on model output, so it was read and not run). Not part of the test.

The other 1,124 files are data and were listed, not read: 28 JSON files (human annotations, LLM annotations and prompts for the ten datasets), 1,093 images for the Kilogram and lesion datasets, and three figures.

**How the authors' code was run.** The driver (kept outside the clone, with a different path) reads `alt_test_example.ipynb` as JSON, takes the source of code cells 1 and 2 verbatim (sha256 of the two cells: imports `a1958683...aa0a`, functions `3dcc64c1...ed04c`), and `exec`s them in a fresh namespace. Their `alt_test` is then called as published: `alt_test(llm_annotations, humans_annotations, "neg_rmse", epsilon=0.1, q_fdr=0.05)`, with the human annotations as `{annotator: {instance: score}}` and the model as `{instance: score}`.

The authors' function returns only the winning rate and the mean advantage probability. To see the per-rater numbers, three of the namespace's functions were wrapped so as to record their arguments and results and pass them on untouched: `ttest` (records each rater's difference vector and p-value), `by_procedure` (records which raters it rejects) and `neg_rmse` (records each alignment score). The per-rater advantage probabilities are then computed from the recorded scores with the authors' own `>=` comparison. Two assertions guard this: the difference vector rebuilt from the recorded scores equals the one the authors passed to `ttest`, and the mean of the per-rater advantage probabilities equals the number the authors return. Both held in every case.

## 2. The inputs

| Case | Raters x items | How made |
|---|---|---|
| hand_1 | 3 x 30 | The first hand-worked example in `tests/test_score.py` (`ALT`; the model fails, omega 1/3) |
| hand_2 | 3 x 30 | The second (six (3,3,3) clips split into two with f = 4 and four with f = 3; the model passes, omega 2/3) |
| random_12x40 | 12 x 40 | seed 101 |
| random_12x110 | 12 x 110 | seed 102 |
| random_3x30 | 3 x 30 | seed 103 |
| extra_12x40_integer_f | 12 x 40 | seed 104, model scores rounded to whole numbers, so that ties are common |
| extra_12x110_integer_f | 12 x 110 | seed 105, same |
| extra_3x30_f_equals_every_rater | 3 x 30 | every score is 3.0 (the difference vector is constant) |
| extra_3x20_below_30_items | 3 x 20 | seed 106 (below the t-test's 30-item line) |

The five required cases are the first five; the last four were added to reach what the first five do not: ties with many raters, a constant difference vector, and fewer than 30 items. The random cases come from this generator (numpy `default_rng(seed)`, in this order):

```python
truth = rng.normal(3, 0.8, n)
H = np.clip(np.round(truth + rng.normal(0, 0.9, (m, n))), 1, 5)     # whole-number ratings, 1 to 5
f = np.clip(truth + rng.normal(0, 0.4, n), 1, 5)                    # model scores, continuous (rounded for the integer_f cases)
```

## 3. Both outputs, side by side

p is the one-sided p-value per rater, before the correction. rho_f is the model's advantage probability, rho_h the rater's own. "Rejected" is the decision after Benjamini-Yekutieli. Values are shown to six significant figures; the comparison itself was on the full floats (section 4).


**hand_1 (3 raters x 30, fails)**: omega authors 0.3333 / ours 0.3333; rho authors 0.800000 / ours 0.800000

| rater | p authors | p ours | rho_f authors | rho_f ours | rho_h authors | rho_h ours | rejected authors | rejected ours |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.045347 | 0.045347 | 0.8 | 0.8 | 0.666667 | 0.666667 | no | no |
| 2 | 0.905681 | 0.905681 | 0.8 | 0.8 | 1 | 1 | no | no |
| 3 | 0.0010826 | 0.0010826 | 0.8 | 0.8 | 0.4 | 0.4 | yes | yes |

**hand_2 (3 raters x 30, passes)**: omega authors 0.6667 / ours 0.6667; rho authors 0.933333 / ours 0.933333

| rater | p authors | p ours | rho_f authors | rho_f ours | rho_h authors | rho_h ours | rejected authors | rejected ours |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.000884937 | 0.000884937 | 0.933333 | 0.933333 | 0.666667 | 0.666667 | yes | yes |
| 2 | 0.238759 | 0.238759 | 0.933333 | 0.933333 | 1 | 1 | no | no |
| 3 | 3.02105e-06 | 3.02105e-06 | 0.933333 | 0.933333 | 0.4 | 0.4 | yes | yes |

**random_12x40 (seed 101)**: omega authors 0.7500 / ours 0.7500; rho authors 0.700000 / ours 0.700000

| rater | p authors | p ours | rho_f authors | rho_f ours | rho_h authors | rho_h ours | rejected authors | rejected ours |
|---|---|---|---|---|---|---|---|---|
| 1 | 5.0947e-05 | 5.0947e-05 | 0.75 | 0.75 | 0.25 | 0.25 | yes | yes |
| 2 | 0.00350623 | 0.00350623 | 0.675 | 0.675 | 0.35 | 0.35 | yes | yes |
| 3 | 5.0947e-05 | 5.0947e-05 | 0.75 | 0.75 | 0.25 | 0.25 | yes | yes |
| 4 | 0.00234328 | 0.00234328 | 0.675 | 0.675 | 0.325 | 0.325 | yes | yes |
| 5 | 2.82564e-06 | 2.82564e-06 | 0.8 | 0.8 | 0.225 | 0.225 | yes | yes |
| 6 | 0.0206167 | 0.0206167 | 0.625 | 0.625 | 0.4 | 0.4 | no | no |
| 7 | 0.000353225 | 0.000353225 | 0.725 | 0.725 | 0.3 | 0.3 | yes | yes |
| 8 | 1.77888e-05 | 1.77888e-05 | 0.775 | 0.775 | 0.25 | 0.25 | yes | yes |
| 9 | 0.0316126 | 0.0316126 | 0.6 | 0.6 | 0.4 | 0.4 | no | no |
| 10 | 0.0148281 | 0.0148281 | 0.625 | 0.625 | 0.375 | 0.375 | no | no |
| 11 | 5.0947e-05 | 5.0947e-05 | 0.75 | 0.75 | 0.25 | 0.25 | yes | yes |
| 12 | 0.00900862 | 0.00900862 | 0.65 | 0.65 | 0.375 | 0.375 | yes | yes |

**random_12x110 (seed 102)**: omega authors 1.0000 / ours 1.0000; rho authors 0.736364 / ours 0.736364

| rater | p authors | p ours | rho_f authors | rho_f ours | rho_h authors | rho_h ours | rejected authors | rejected ours |
|---|---|---|---|---|---|---|---|---|
| 1 | 2.03416e-09 | 2.03416e-09 | 0.727273 | 0.727273 | 0.281818 | 0.281818 | yes | yes |
| 2 | 3.30494e-09 | 3.30494e-09 | 0.727273 | 0.727273 | 0.290909 | 0.290909 | yes | yes |
| 3 | 7.16183e-07 | 7.16183e-07 | 0.681818 | 0.681818 | 0.327273 | 0.327273 | yes | yes |
| 4 | 1.93222e-12 | 1.93222e-12 | 0.772727 | 0.772727 | 0.245455 | 0.245455 | yes | yes |
| 5 | 1.00337e-11 | 1.00337e-11 | 0.763636 | 0.763636 | 0.254545 | 0.254545 | yes | yes |
| 6 | 2.48478e-07 | 2.48478e-07 | 0.690909 | 0.690909 | 0.318182 | 0.318182 | yes | yes |
| 7 | 1.06773e-06 | 1.06773e-06 | 0.681818 | 0.681818 | 0.336364 | 0.336364 | yes | yes |
| 8 | 3.13407e-10 | 3.13407e-10 | 0.736364 | 0.736364 | 0.263636 | 0.263636 | yes | yes |
| 9 | 7.16183e-07 | 7.16183e-07 | 0.681818 | 0.681818 | 0.327273 | 0.327273 | yes | yes |
| 10 | 4.93379e-16 | 4.93379e-16 | 0.809091 | 0.809091 | 0.2 | 0.2 | yes | yes |
| 11 | 3.97049e-15 | 3.97049e-15 | 0.8 | 0.8 | 0.209091 | 0.209091 | yes | yes |
| 12 | 1.00337e-11 | 1.00337e-11 | 0.763636 | 0.763636 | 0.254545 | 0.254545 | yes | yes |

**random_3x30 (seed 103)**: omega authors 1.0000 / ours 1.0000; rho authors 0.744444 / ours 0.744444

| rater | p authors | p ours | rho_f authors | rho_f ours | rho_h authors | rho_h ours | rejected authors | rejected ours |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.000328242 | 0.000328242 | 0.766667 | 0.766667 | 0.266667 | 0.266667 | yes | yes |
| 2 | 0.0210491 | 0.0210491 | 0.666667 | 0.666667 | 0.4 | 0.4 | yes | yes |
| 3 | 0.000105623 | 0.000105623 | 0.8 | 0.8 | 0.266667 | 0.266667 | yes | yes |

**extra_12x40_integer_f (seed 104)**: omega authors 0.9167 / ours 0.9167; rho authors 0.808333 / ours 0.808333

| rater | p authors | p ours | rho_f authors | rho_f ours | rho_h authors | rho_h ours | rejected authors | rejected ours |
|---|---|---|---|---|---|---|---|---|
| 1 | 0.0230102 | 0.0230102 | 0.725 | 0.725 | 0.55 | 0.55 | no | no |
| 2 | 0.00346008 | 0.00346008 | 0.8 | 0.8 | 0.55 | 0.55 | yes | yes |
| 3 | 0.00463832 | 0.00463832 | 0.775 | 0.775 | 0.525 | 0.525 | yes | yes |
| 4 | 0.00435452 | 0.00435452 | 0.85 | 0.85 | 0.65 | 0.65 | yes | yes |
| 5 | 0.0053909 | 0.0053909 | 0.8 | 0.8 | 0.575 | 0.575 | yes | yes |
| 6 | 9.44012e-06 | 9.44012e-06 | 0.875 | 0.875 | 0.425 | 0.425 | yes | yes |
| 7 | 0.00598742 | 0.00598742 | 0.75 | 0.75 | 0.5 | 0.5 | yes | yes |
| 8 | 0.00165035 | 0.00165035 | 0.85 | 0.85 | 0.6 | 0.6 | yes | yes |
| 9 | 0.000201965 | 0.000201965 | 0.85 | 0.85 | 0.5 | 0.5 | yes | yes |
| 10 | 0.00707706 | 0.00707706 | 0.775 | 0.775 | 0.55 | 0.55 | yes | yes |
| 11 | 0.00165035 | 0.00165035 | 0.85 | 0.85 | 0.6 | 0.6 | yes | yes |
| 12 | 0.000846515 | 0.000846515 | 0.8 | 0.8 | 0.475 | 0.475 | yes | yes |

**extra_12x110_integer_f (seed 105)**: omega authors 1.0000 / ours 1.0000; rho authors 0.884091 / ours 0.884091

| rater | p authors | p ours | rho_f authors | rho_f ours | rho_h authors | rho_h ours | rejected authors | rejected ours |
|---|---|---|---|---|---|---|---|---|
| 1 | 8.66003e-13 | 8.66003e-13 | 0.890909 | 0.890909 | 0.472727 | 0.472727 | yes | yes |
| 2 | 2.07419e-08 | 2.07419e-08 | 0.854545 | 0.854545 | 0.554545 | 0.554545 | yes | yes |
| 3 | 4.22566e-09 | 4.22566e-09 | 0.872727 | 0.872727 | 0.563636 | 0.563636 | yes | yes |
| 4 | 1.95786e-10 | 1.95786e-10 | 0.9 | 0.9 | 0.572727 | 0.572727 | yes | yes |
| 5 | 1.08114e-10 | 1.08114e-10 | 0.9 | 0.9 | 0.563636 | 0.563636 | yes | yes |
| 6 | 1.64983e-12 | 1.64983e-12 | 0.890909 | 0.890909 | 0.481818 | 0.481818 | yes | yes |
| 7 | 1.46304e-11 | 1.46304e-11 | 0.909091 | 0.909091 | 0.554545 | 0.554545 | yes | yes |
| 8 | 2.18443e-09 | 2.18443e-09 | 0.890909 | 0.890909 | 0.590909 | 0.590909 | yes | yes |
| 9 | 4.06704e-09 | 4.06704e-09 | 0.881818 | 0.881818 | 0.581818 | 0.581818 | yes | yes |
| 10 | 2.44471e-09 | 2.44471e-09 | 0.872727 | 0.872727 | 0.554545 | 0.554545 | yes | yes |
| 11 | 1.33947e-09 | 1.33947e-09 | 0.881818 | 0.881818 | 0.563636 | 0.563636 | yes | yes |
| 12 | 1.4426e-09 | 1.4426e-09 | 0.863636 | 0.863636 | 0.527273 | 0.527273 | yes | yes |

**extra_3x30_f_equals_every_rater**: omega authors 1.0000 / ours 1.0000; rho authors 1.000000 / ours 1.000000

| rater | p authors | p ours | rho_f authors | rho_f ours | rho_h authors | rho_h ours | rejected authors | rejected ours |
|---|---|---|---|---|---|---|---|---|
| 1 | 0 | 0 | 1 | 1 | 1 | 1 | yes | yes |
| 2 | 0 | 0 | 1 | 1 | 1 | 1 | yes | yes |
| 3 | 0 | 0 | 1 | 1 | 1 | 1 | yes | yes |

**extra_3x20_below_30_items (seed 106)**: the authors' code stops.

```
Skipping annotator h0 with only 20 instances < 30.
Skipping annotator h1 with only 20 instances < 30.
Skipping annotator h2 with only 20 instances < 30.
ZeroDivisionError: division by zero      (winning_rate = len(rejected_indices) / len(humans), with no annotator left)
```

`score.alt_test` on the same input uses the Wilcoxon signed-rank test (`test == "wilcoxon"`): p = 0.0667, 0.00387, 0.000521; rejected = no, yes, yes; omega 2/3; rho 0.5833. There is no authors' output to set it beside.

## 4. What agrees, and how closely

- **Decisions and omega:** identical in all eight comparable cases (which raters are rejected, omega, pass or fail).
- **rho_f and rho_h per rater:** identical to the last digit in every case (largest absolute difference 0).
- **p-values:** the largest absolute differences are 1.5e-23, 7.6e-19, 3.5e-18 and 9.6e-25 in the four cases where they are not exactly zero; the largest relative difference is 9.3e-15. The cause is arithmetic, not method: the authors call `scipy.stats.ttest_1samp(d, epsilon, alternative="less")`; `score.py` computes t = (mean(d) - epsilon) / (s / sqrt(n)) with s from `ddof=1` and takes `scipy.stats.t.cdf(t, n - 1)`. Same statistic, same distribution, a different order of operations.
- **Tie tolerance:** `score.py` treats two alignment scores within 1e-12 as equal; the authors compare exactly. With the tolerance set to 0 the script's output was bit-identical to its output with it in every case, including the integer-valued model scores where ties are common. It is there for model means such as 3.0000000000000004; it changed nothing here.
- **Constant difference vector:** with every score 3.0 the difference vector is all zeros; scipy returns p = 0.0 for each rater and so does `score.py` (it handles a zero standard deviation itself). Checked directly as well: for 30 values all equal to +1, 0 and -1, scipy gives p = 1.0, 0.0, 0.0 and `score._one_sided_p` gives the same.

Largest differences per case (absolute / relative):

```
hand_1 (3 raters x 30, fails): max abs dp 0.00e+00, max rel dp 0.00e+00
hand_2 (3 raters x 30, passes): max abs dp 0.00e+00, max rel dp 0.00e+00
random_12x40 (seed 101): max abs dp 0.00e+00, max rel dp 0.00e+00
random_12x110 (seed 102): max abs dp 1.53e-23, max rel dp 9.34e-15
random_3x30 (seed 103): max abs dp 7.59e-19, max rel dp 2.31e-15
extra_12x40_integer_f (seed 104): max abs dp 3.47e-18, max rel dp 7.97e-16
extra_12x110_integer_f (seed 105): max abs dp 9.56e-25, max rel dp 8.85e-15
extra_3x30_f_equals_every_rater: max abs dp 0.00e+00, max rel dp 0.00e+00
```

## 5. Disagreements, and every point where the code and the paper or the protocol differ

**Disagreements of method: none.** Each point the brief named was checked against the authors' code:

| Point | Paper and protocol | Authors' code | Same? |
|---|---|---|---|
| Alignment score | -RMSE against the other raters, divisor the number of other raters on the item | `-sqrt(mean((pred - ann)^2))` over the other annotators | yes |
| Ties | counted for both sides (W^f and W^h both 1) | `llm_score >= human_score` and `human_score >= llm_score` | yes |
| Direction of the test | H0: rho_f <= rho_h - epsilon; reject when mean(d) is small, d = W^h - W^f | `ttest_1samp(d, epsilon, alternative="less")`, d = excluded indicator - model indicator | yes |
| Spread | s with divisor n - 1 | scipy's `ddof=1` | yes |
| Multiple tests | Benjamini-Yekutieli over the raters' p-values | the same step-up rule, threshold (i/m) * q / H_m, H_m = 1 + 1/2 + ... + 1/m | yes |
| Verdict | omega >= 0.5 | the caller compares winning_rate >= 0.5 | yes |
| Average advantage probability | mean over raters of rho_f | `np.mean(advantage_probs)` | yes |

**Differences of scope. These do not touch the regime this forecast runs in (40 and 110 items per rater), but you should know them.**

1. **Fewer than 30 items per rater (the one for you to decide, if it ever matters).** The paper and the authors' README say to use the Wilcoxon signed-rank test below 30 items. The authors' code does not implement it: it skips any rater with fewer than 30 items and, if none is left, stops with a division by zero. `score.alt_test` follows the paper: from 30 items the t-test, below it `scipy.stats.wilcoxon(d - epsilon, alternative="less")` (scipy's default method, which with so many tied differences is the normal approximation with a tie correction). That path has no reference output from the authors, so it is checked only against scipy itself. It is used here only if a clip subset falls below 30 (for example a vendor that answered few clips, in `report`); the two studies have 40 and 110. The Wilcoxon test is a test on the median of d - epsilon, not on its mean, so it is not the same null as the t-test's; the paper does not say more than "use a non-parametric test".
2. **Incomplete data.** The authors' code accepts raters who skipped items: it drops instances with fewer than two annotators or without a model answer, and works per rater on the instances they did answer. `score.alt_test` requires every rater to answer every clip and raises an error if a rating is missing (the inclusion rule guarantees completeness; failing loudly is safer than silently re-defining who the other raters are on each item).
3. **Outputs.** The authors return the winning rate and the mean advantage probability only. `score.alt_test` also returns each rater's p-value, rho_f, rho_h and the rejection flags, and which test was used.
4. **Defaults.** The authors default to epsilon 0.2; `score.alt_test` defaults to 0.1 (the paper's value for crowd workers, protocol draft §2). The driver passes 0.1 to both.
5. **Float tolerance on ties** (1e-12), described in section 4. The authors compare exactly. No effect on any case here.
6. **Equal p-values in the correction.** The authors sort with `np.argsort` (not stable); `score.py` uses a stable sort. When tied p-values straddle the cut the step-up rule rejects the whole group either way (the last of a tie group has the largest threshold, so if one member passes, all do), so the rejected set is the same. Case random_12x40 has three equal p-values and the sets agree.

**What this check does not cover.** It cannot check the Wilcoxon branch (no reference), the bootstrap, the half-split correlations, the pooling or the verdict (the authors' code has none of these), or the paper's own text, which was read for the protocol draft and not reopened here.

## 6. Reproducing it

The driver lives in the session's scratch folder (`.../scratchpad/alttest/driver/compare.py`, sha256 `782796fa...d984e`), apart from the clone (`.../alttest/src`) and the venv (`.../alttest/venv`), because the clone is untrusted input:

```
<scratch>/alttest/venv/bin/python -I -B <scratch>/alttest/driver/compare.py \
    --src <scratch>/alttest/src --repo <repo>/<repo> --out <scratch>/alttest/out/results.json
```

`-I` keeps the working directory and the script's directory off the import path; the clone is only ever read as text. The raw output is `results.json` beside the driver (not committed: it is a scratch product, and the cases are regenerated from their seeds).

**Still valid after later changes (30 Nov 2026).** `score.py` changed after this cross-check (the constant-panel and unanswered-item rules, and the labels in `report`), and the package was renamed. The functions the cross-check exercised, `alt_test`, `half_splits`, `rho_hh`, `rho_ph` and `spearman`, are byte-identical to the versions it ran on.
