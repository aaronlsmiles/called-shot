# Third reading of the protocol before the freeze (30 Nov 2026, Fable)

An independent read by `claude-fable-5-2`, a different model from the second reading's. I read `protocol.md` first and in full, then the code it describes, then the second reading's notes. `protocol.md` was sha256 `2bed4f07…db665` before this pass and is `96ca1260…` after it. Only that file was edited: the wrappers, `settings.json`, the code and the tests are untouched (sha256 `4f87dac7…` for `settings.json`; `e70743dc…`, `622fed31…`, `cf857592…` for the three wrappers), so no smoke test needs running again because of this pass. Section numbers are unchanged. The identifier check printed nothing for `protocol/` before and after. No vendor was called.

This file sits in `protocol/`, so it is inside the protocol hash, and `protocol.md` now cites it (§7.2, the Q3 bullet).

## 1. Changes to `protocol.md`

Old → new, then why. In file order.

1. **Lead.** "before any human has rated them" → "before any rater in those studies has rated them". Two people rated A13's 110 clips in A9, so the old headline was false for A13.
2. **Status.** "with the wrapper, the settings and the code, at the gate before any paid call" → "with the wrappers, the settings and the code, before any paid call of the full run (§4, point 2)". There are three wrappers, and "the gate" is an internal word.
3. **§1.** "two repeated clips per study" → "A13 has two parts, burst and push, rated in one sitting … two in A11 and two in each part of A13"; "Their consistency" → "The models' consistency". A13 has four repeats, and "study" was being used for two different things.
4. **§2.** "No persona" → "No persona beyond the wrapper's opening words ("You are one rater in a study", §3)". The wrapper does give a role.
5. **§2, why medium.** "Google's own default, and the setting xAI runs at" → "and Google's own default, and it gives all four vendors the same setting name". xAI runs at medium because this protocol sets it, so the old reason was circular.
6. **§2.** "in the smoke test the two cost the same, because neither drew reasoning" → "on Anthropic and OpenAI the two cost the same in the smoke test, because neither drew reasoning tokens". Only those two ran at both settings, and xAI did draw reasoning.
7. **§2, the cap's reason.** "3,000 is the largest round cap that fits each key's limit and the stop" → "3,000 is a round cap chosen to fit each key's limit and the stop … It is more than 40 times the longest reply Anthropic's and OpenAI's smoke tests returned (69 tokens)". "Largest" is not true of the run as coded: pass 2 goes one vendor at a time, and on the adapters' own estimates 4,000 fits as well (§4 below). The choice of 3,000 is unchanged.
8. **§2.** "(an arm is a named set of settings)" added. The word was not defined.
9. **§3, the page.** Added "and, on A11's clip page, the closing note on how its two questions differ". That file is sent and was not in the list.
10. **§3, the wrapper.** "the only text not from the page" → "With the image labels below, it is the only text not from the page". The labels are not from the page either.
11. **§3, the frames.** Added: seven A11 clips, all from one engine, have 124 frames, so theirs are frames 0, 8, 16, 25 … 123 and the last label reads t = 5.12 s. `images.json` shows it; the old text said 0 to 120 of 121 and 5.00 s for every clip.
12. **§3, size.** "500 × 286" → "500 wide (275 to 286 tall, by the clip's aspect)"; "(768 × 422 to 768 × 432)" → "(768 × 422 to 768 × 439 for A11 …; 768 × 422 for all of A13's after its crop)"; added "A13's ten portrait clips go at 422 × 768". These are the sizes `images.json` lists.
13. **§3, A11's clips.** "served to raters as re-encodes of the public clips" → "served … as the public clips' own video stream, not re-encoded …. The frames here are decoded from that same stream". A11's registration (its design, point 6) serves the stream without re-encoding and checks it against the public clip. The old sentence contradicted the registration.
14. **§3, names.** "a request that contains any clip code, cell or drawing name" → "a request whose text contains any clip code, clip id or drawing name"; added that each batch request carries a 12-character hash id (bookkeeping, not shown to the model), the batch label "called-shot-batch" and the signature "called-shot/0". The check reads text only, and the id and labels are sent, so the claim now says exactly what leaves the machine.
15. **§4.2, the freeze.** Now names what is hashed (every file in `protocol`, `images.json` and the review notes included, and the code in `called_shot`) and what `MANIFEST.sha256` and `FROZEN.sha256` each hold. The old list left out files the hash covers and used the two file names as if they were one.
16. **§4.4.** "1,368 calls" → "1,368 calls, before any retry".
17. **§4.5.** "a whole number from 1 to 5" → "a JSON integer from 1 to 5 (`4.0`, `"4"` and `true` are not)". That is what the code accepts.
18. **§4.5.** "A reply with no valid score is sent once more" → "An item with no valid reply (its reply was invalid, cut off or refused, or none came because the vendor's batch failed or expired) is sent once more". The code retries on a failed batch too, and the old words did not say whether an outage earns a further send. It does not.
19. **§4.5, the pause.** "over 5% of its 171 items (9 or more)" → "9 or more (over 5% of its 171 items; an item cut off on both sends counts twice)". The count is of replies, not items.
20. **§4.6.** Added: the stop is applied as $68.75, at a fixed 1.25 dollars to the pound. A pound stop on dollar prices needs its rate, and the second reading's notes used another (1.34).
21. **§4.6.** Added: the key limits are in `settings.json`, and one changed during the run is recorded with the seal. The run accepts an override, which decides whether a pass can be sent.
22. **§4.6.** Added: xAI's input is the estimate of point 3; the price of submissions still running counts against the stop. Both are what the code does.
23. **§4.6.** "pass 1's real cost, doubled, fits under the stop" → "twice pass 1's real cost, plus the smoke tests' spend, fits under the stop". The code adds the smoke spend.
24. **§4.6.** Added: a vendor whose pass 2 is not sent keeps its pass-1 answers as its scores, its agreement with itself is undefined, and `SEAL.md` says so. The money rule can stop a pass 2, and the text did not say what is then scored.
25. **§5, opening.** "the scoring script runs once" → "runs once on that study (one run covers both studies if both are public by then)". "Once" could be read as once in all, which the two-bundle design rules out. See §3 below: the code cannot yet do this.
26. **§7, who counts.** "both attention items of either study" → "of either part, burst or push". Same double use of "study" as change 3.
27. **§7.** "(the "pooled panel" below)" added to the panel score's heading. The term was used before it was defined.
28. **§7.1.** Added: the script allows a billionth (1e-9) at each boundary. That is in the code and can decide a boundary case.
29. **§7.1.** "the reading is Wrong" → "the reading is Wrong, unless Undefined or Not scoreable holds first". The order was open to either reading; this is the code's.
30. **§7.1.** Added: if ρ_HH cannot be computed, no reading is given and the kill rule cannot fire. The case had no rule; this is what the code does.
31. **§7.2.1.** "a single answer, as the paper runs it" → "a single answer", with a sentence that the paper also reports majority-vote ensembles, and "the count is printed". The paper does put ensembles through the test, so "as the paper runs it" claimed too much.
32. **§7.2.1.** "the best possible answer for an item is the other raters' mean (the paper's Theorem 1)" → "an answer equal to the mean of the raters' scores for an item wins or ties against every rater (the paper's Theorem 1)"; "which the paper's threshold was not set for" → "a different question from the main reading's". The theorem's optimum is the mean of all the raters; the second clause could not be supported from the paper.
33. **§7.2.1, power.** "a single-answer pass is evidence that a model beats a crowd rater by more than ε" → "shows what the test is built to show, that the model is not worse than a crowd rater by as much as ε, and at these sizes it is likely only when the model's error is clearly smaller than a rater's". The test's alternative is "not worse by ε"; the old sentence reversed it.
34. **§7.2.1, Q3.** Added: the Wilcoxon branch is the easier test to pass (about 7% for a single answer as good as one rater at 21 items, against 1% at 40; about 35% for four pooled models each worse than a rater), so a Q3 pass is weak evidence, and Q3 plays no part in the verdict or the kill rule. Simulation in §5 below.
35. **§7.2.5.** Defined a row (the five engines' clips of one drawing in one part; 22 rows), named the figure (the within-row correlation A13 registers, the panel against the people's means, ranked inside rows), and added the case the code has and the text lacked: if StillDrawn's code stops on the data, the reading is printed unchanged with "within drawings not read" and the reason. The owner's rule is unchanged.
36. **§7.3.** "No vendor is dropped … after the seal; a "best single vendor" is reported and labelled" → "… after the seal, except by the 10% rule that follows. The script names no best vendor; a "best single vendor" named in any write-up is labelled as picked after the fact". The script picks none, and the 10% rule does drop vendors.
37. **§7.4.** "If either study is not scoreable or not published" → "If either study reads Undefined or Not scoreable, has no reading (§7.1), or is not published". The code also cannot fire on Undefined or on no reading. The owner's rule is unchanged.
38. **§8, compression.** "Raters watch H.264 copies of the same clips (for A13, one encode further removed)" → A11's raters watch the same stream the frames are decoded from; only A13's raters watch a further encode. Follows change 13.
39. **§8, the operator.** Added that the reviews were by Claude models, one of them the panel member's own model, and that the reviews read the text, the code and the smoke test's replies, never a study clip or frame.
40. **§8, sampling.** "Three of the four APIs refuse a temperature and offer no seed" → "No temperature is sent to any vendor (Anthropic's and OpenAI's APIs refuse one), and only Google is given a seed". §2's table says two refuse; nothing on file says xAI does.

## 2. Code, settings and wrapper changes proposed, not made

Wrappers: none. `settings.json`: none. Ranked:

1. **Before the freeze. The scoring script cannot score one study alone.** `run_score.run` loads both studies' ratings and stops ("no rating files") when either folder is empty. Checked on made-up data: with A13's ratings removed the script raises and writes nothing for A11. §5 ("each can be opened alone", the 30 Jun 2027 rule) and §7.4 ("not published … the report says so") all need a one-study run. Change: treat a study with no `ratings-*.json` as not published; skip its sets and mark them so; have `_kill_rule` list it under `cannot_fire_because`. Add two tests: one study alone gives the same figures for that study as the two-study run, and the kill rule reports that it cannot fire.
2. **Before the freeze. `scores.md` prints the wrong figure as "Within rows".** `markdown()` prints `v['rho']`, the pooled correlation, under that title; the within-row figure is `v['rho_within_rows']`. On made-up data the line read 0.943 where the within-row figure was 0.884. The JSON and the "not within drawings" rule use the right figure; only the summary line is wrong. Change: print `rho_within_rows` there (and the pooled figure beside it, named).
3. **Before the freeze, small. A13's published result has no default path.** `_published(published_a13, None)`: unless `--published-a13` is passed, §7.2 point 2 prints "no published reading to compare" for A13. StillDrawn's code writes it to `analysis/out/a13_adherence.json` under the key `A13-H4`, which the script already reads. Change: default to that path, as A11's defaults to `human_check2_results.json`.
4. **Before the freeze, optional. Check the included raters against StillDrawn's own lists.** §7 says "the raters StillDrawn's own rules include". The script re-implements the two rules; I compared them with the release's code and they agree. Nothing checks agreement at opening. Change: when the published result file is present, stop if its excluded lists (`excluded_incomplete` and `excluded_attention` for A11; `incomplete` and `excluded_attention` for A13) differ from the script's.
5. **Can wait.** A kept vendor's pass-1 answer can cover fewer items than its mean does, because pass 2 can fill a pass-1 gap. Below 30 items its single-answer test becomes the Wilcoxon test, the easier one (§5). On the verdict questions that needs 11 or more of 40 items with no valid pass-1 reply, which the cut-off pause would normally catch first. The count is printed (change 31). No rule change proposed.

## 3. What should block the freeze

1. **Item 1 of §2 above.** As the code stands, the frozen script cannot produce a report the frozen text promises whenever the two studies are published apart, and not at the 30 Jun 2027 fallback either. It is a small change with two tests, and the code is inside the hash, so it has to come first.
2. **Google's smoke test had not reported when this pass ended** (its log was empty and the run was still going). §4.1 already holds the freeze until it passes. Its outcome then has to be written into §2, which this pass could not do. Suggested words, after the rule's paragraph: "**Outcome.** Google's smoke test ran on [date] at medium and 3,000. No reply was cut off and the most reasoning on any item was [N] tokens, so the rule did not apply and the table stands." (or the change the rule requires, with the table edited). State N, since the rule says "about 1,000". Also say in "What a reply confirms" what Google's reply states, and add Google to §8's "Settings known only as sent" if it states none.

Items 2 and 3 of §2 are not blocks alone, but they are a few lines each and cannot be changed after the hash.

## 4. What was checked, and what could not be

Checked against the code, line by line: validity and the fence (`harness._parse`); retries and the third attempt; the cut-off count and its threshold; the money rule, the pass-2 rule and the fixed exchange rate; the request bodies (no temperature, no tools, effort, caps, Google's seeds, `detail` and `mediaResolution`); what the protocol hash covers; the half-splits, ρ_HH, ρ_PH, the reading order and boundaries, the bootstrap; pooling and the 10% rule; every statistic of §7.3; the alternative annotator test's direction, ties, correction and threshold; the kill rule; the "not within drawings" rule; the rater rules against A11's and A13's registration and against the release's own `complete` and attention functions; the rating-file layout the script reads against the layout the release's loaders read.

Checked by running, on made-up data only: the test suite (380 pass, before and after); the second reading's simulation (its figures reproduce: 0.013 and 0.077; 0.493 and 0.992; 0.234); the same simulation at 21 items (§5); one study alone; the "Within rows" line; the constant-panel and undefined-ρ_HH paths.

Checked against sources: every size, frame index and label in `images.json`, and each clip's frame count and rate in the public release; A11's and A13's design and analysis sections of the registration; the paper (title, authors, DOI, ε for crowd workers, 100 to 150 items at ε = 0.1, Theorem 1, the Wilcoxon advice below 30 items, ω ≥ 0.5, Benjamini–Yekutieli at 0.05, the ensembles in its results).

**The cap, for change 7.** From the adapters' own estimates over the 171 items (not the vendors' counters, which have not run yet), with a likely 60 output tokens a reply:

| Cap | Pass 1, all four at their ceilings | Anthropic: pass 1 real + pass 2 ceiling (limit $30) | OpenAI (limit $25) | Google (limit $25) |
|---|---|---|---|---|
| 3,000 | $47.0 | $20.6 | $19.7 | $17.2 |
| 4,000 | $55.5 | $24.0 | $23.1 | $18.9 |
| 5,000 | $64.1 | $27.4 | $26.5, over | $20.6 |

The stop is $68.75. 4,000 fits every limit when pass 2 goes vendor by vendor, as the run sends it.

Could not check: Google's settings, token counts and reply shape (no smoke result yet); that each model is its vendor's most capable on 30 Nov 2026; the vendors' temperature and seed behaviour beyond what the vendor notes record; the sizes "measured on the rating pages" (I checked only that the code's sizes follow from a 500-pixel width); xAI's cut-off signal on a real cut-off reply; the published rating files themselves, which do not exist yet. No code yet splits the held replies into the two per-study bundles or writes `SEAL.md`; that step is outside the hash and I did not review it. The held replies were not opened.

## 5. The simulation behind changes 33 and 34

The second reading's `sim` (its §5), unchanged, run at 21 items, ε = 0.1, 1,000 runs, seed 20261130:

| Vendors | Items | One answer | Mean of 2 passes | Pooled, pass 1 | Pooled, all |
|---|---|---|---|---|---|
| As good as a rater | 21 (Wilcoxon) | 0.073 | 0.119 | 0.737 | 0.835 |
| As good as a rater | 40 (t-test) | 0.013 | 0.024 | 0.469 | 0.493 |
| Worse than a rater | 21 (Wilcoxon) | 0.009 | 0.014 | 0.292 | 0.354 |
| Worse than a rater | 40 (t-test) | 0.000 | 0.000 | 0.035 | 0.047 |

```python
for label, sc, su in (("as good as a rater", 0.5, 0.7), ("worse than a rater", 0.8, 0.9)):
    print(label, sim(21, sc, su, eps=0.1))
```

A single answer whose error is smaller than a rater's (raters' noise sd 0.9, the model's error independent with the sd shown; 500 runs, seed 20261130, the same raters as `sim`):

| Model's error sd | 40 items | 110 items |
|---|---|---|
| 0.9 (a rater's) | 0.014 | 0.062 |
| 0.7 | 0.154 | 0.722 |
| 0.5 | 0.678 | 1.000 |
| 0.3 | 0.984 | 1.000 |

```python
def single(n, sd_model, eps=0.1, reps=500, seed=20261130, m=12, sh=0.9):
    rng = np.random.default_rng(seed); k = 0
    for _ in range(reps):
        truth = rng.normal(3, 0.8, n)
        H = np.clip(np.round(truth + rng.normal(0, sh, (m, n))), 1, 5)
        f = np.clip(np.round(truth + rng.normal(0, sd_model, n)), 1, 5)
        k += alt_test(f, H, eps).passes
    return k / reps
```

## Papers

- Calderon, N., Reichart, R. and Dror, R. (2025). The Alternative Annotator Test for LLM-as-a-Judge: How to Statistically Justify Replacing Human Annotators with LLMs. Proceedings of the 63rd Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers), pages 16051–16081. doi:10.18653/v1/2025.acl-long.782 (preprint arXiv:2501.10970). Read for this pass: the method section, the results on the number of items, Theorem 1 and the FAQ.
