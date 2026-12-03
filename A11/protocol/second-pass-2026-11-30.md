# Second reading of the protocol before the freeze (30 Nov 2026)

Read as a methods referee (psychometrics, inter-rater agreement, model-as-judge evaluation), independently of the session that wrote the text. Read in full: `protocol.md` (sha256 `609ee76a…57a3` before this pass, `f2069cf1…918b` after), the three wrappers, `settings.json`, `called_shot/score.py` (sha256 `8060011f…f62f`, the file the cross-check ran on), `called_shot/score_stilldrawn.py`, the harness's validity, retry and money code, `alttest-crosscheck.md`, `docs/vendor-api-notes.md`, both smoke reports and every raw reply under `smoke/2026-11-30-*/held/`, the protocol draft (§1 to §4) and the approved design (§5, §6), and the third design read's Notes 5 to 8. No paid call was made. The test suite passes after the edit (265 tests), and the identifier check prints nothing for `protocol/`.

## 1. Changes to `protocol.md`

Each is old → new, then why. Nothing in the questionnaire or the wrappers was touched.

1. **§2, the claim about the model.** "so that a failure cannot be put down to a weaker model" → "so that a failure is not the result of choosing a weaker model. It may still be the result of the settings below or of the frames (§8)." Why: the old sentence claims more than flagship choice can give; the settings and the 16 stills are both live explanations of a failure.
2. **§2, reasoning and cap rows.** "[open: low or medium]" and "[open: 2,500 at low]" → "[open: medium recommended; low the alternative]" and "[open: 3,000 recommended]" on each of the three vendors with one cap. Why: see point 3 below.
3. **§2, temperature row, xAI.** "not sent; the returned settings logged" → "not sent". OpenAI's cell gains "the reply reports 1.0". Why: xAI's replies return no settings at all, and the harness's `settings` field is empty in every smoke record, so the old claim was false.
4. **§2, images row.** Google: "so a 768-px frame is not shrunk" → "the highest offered; Google's pages disagree on what it costs per image, and do not say whether a lower setting would shrink a 768-px frame". xAI: "as sent" → "no size setting offered". Anthropic: "as sent" → "as sent (under the size past which it resizes)". Why: the Google claim is unconfirmed (vendor notes, point 2: 1,120 against 256 tokens), and nothing documents what xAI does to an image.
5. **§2, new paragraph "What a reply confirms".** Says that OpenAI echoes its effort, temperature and top-p; Anthropic and xAI echo none; xAI's batch route answered in Chat Completions form to a Responses-form request. Why: a reviewer will ask how the registered settings are known to have been applied. For two vendors they are known only as sent.
6. **§2, the settings arm.** New line: the values sent are those in `settings.json` in an arm named at the freeze, which must match the table **[open]**. Why: `settings.json` today carries two arms (`draft`: low, 2,500; `medium`: medium, 16,000), neither of which is the recommended setting, and the text did not say which one the run uses.
7. **§2, defaults.** Added: Anthropic's and xAI's default effort is high, and is not used. Why: pre-empts "you ran it below its default" by saying so first.
8. **§4.1, the smoke test.** It now runs "at the settings frozen in §2", for all four vendors, and passes only if "every vendor returns every reply"; a change to a vendor's settings re-runs it for that vendor; "the freeze waits until it has passed for all four". Why: Google has returned nothing (HTTP 402, credits depleted), so by the text's own rule the smoke test has not passed; and the Anthropic and OpenAI runs so far were at caps (2,500 and 16,000) other than the one recommended.
9. **§4.5, validity.** "not one JSON object with every score a whole number from 1 to 5" → a full definition that matches `harness._parse`: one surrounding code fence marked `json` is stripped; the scores asked for must be whole numbers 1 to 5 (a JSON `5.0` or `true` fails); a missing note does not invalidate; other keys are ignored; a cut-off or refused reply is invalid whatever its text. Why: "one JSON object and nothing else" read literally would reject the fenced replies the code accepts.
10. **§4.5, the cut-off pause.** Defined the rate (every cut-off reply in pass 1, first sends and retries together, as the run log counts them, over the vendor's 171 items: 9 or more pauses); said the re-send under a raised cap is a third attempt, the only one allowed; said a raised cap applies to that vendor's whole pass 2 and must fit the money rule at the new cap; said pass 2 has no pause. Why: "cut-off rate" had no denominator, "re-send" contradicted "never twice", and nothing said whether pass 2 ran at the old cap (which would repeat the cut-offs) or how a raised cap is priced.
11. **§4.6, money.** "Nothing is sent past a fixed stop" → names the stop (£55, the whole run) and says how the harness enforces it: each submission priced as if every reply ran to its cap, xAI's price an estimate with a 4,000-token reasoning allowance, not a bound. Why: "a fixed stop" with no figure and no mechanism is an unstated limit, and the cap's money role (it bounds what can be sent at all) is the main constraint on point 3.
12. **§6, no-tuning.** Added: the reasoning setting and cap were chosen from the smoke test's token counts, cut-offs and costs, never its scores. Why: the setting is chosen after a smoke run that produced scores; the rule has to say what was looked at.
13. **§7, who counts.** "first showings only" → "each one's first rating of each item; the repeated attention-check showings are left out", and the script stops if the published ratings break StillDrawn's completeness rule. Why: "first showings" could be read as "first session" or "first rater"; `score._ratings_matrix` raises on a missing rating, and the text did not say so.
14. **§7, scored sets.** New paragraph: every figure runs on one of three sets (A11's 40 clips, A11's 21 drawings, A13's 110 clips). Why: the 10% drop rule said "a study's items" while the code applies it to the array it is given. Read one way A11 is 61 items, read the other way it is two sets. The code's way (per set) is now the text.
15. **§7, the panel score.** Added "kept" vendors; defined a missed item (neither pass valid); added a rule for an item no kept vendor answered (left out of every figure for that set, the people's included, and listed). Why: matches `pool_panel`; the last case had no rule, and `readings()` raises on it (see §4 below).
16. **§7.1, reading order and boundaries.** Added: Undefined, Not scoreable, Right, Partly right, Wrong, first that holds; boundaries belong to the band above; Right does not need ρ_PH ≥ 0.40; a panel constant over a set's items reads Wrong. Why: the order matches `verdict()` and `_reading()`. "Right" below the 0.40 floor is legal under the approved rule and would otherwise look like an error to a reader. The constant panel had no rule (see §4 below, where the code needs a line).
17. **§7.1, the intervals.** Added "percentile", the rule for undefined bootstrap draws (left out and counted), and that the bootstrap holds raters fixed, so the interval leaves out rater-sampling uncertainty; "under one standard error" → "under one standard error of a single correlation". Why: matches `readings()`. Holding raters fixed understates uncertainty, and that should be said before the data. The standard error of the difference ρ_PH − ρ_HH is not the standard error of one correlation.
18. **§7.2.1, the alternative annotator test.** The main per-vendor reading is now a single answer (pass 1); the vendor's mean over passes and both pooled figures are printed beside it, labelled "mean of several answers; favoured by construction"; the pass-1 pooled panel's own drop rule is stated; a power paragraph gives simulated pass rates before any data; Q3's Wilcoxon branch is named as a different null with no reference implementation; "paired t-test" → "one-sample t-test on the per-item differences of the two win indicators" (the same test, named as the code runs it); ε keeps its [open] mark with "keep 0.1 recommended". Why: points 1 and 2 below. All four readings are already computed by `score.report()` (`per_vendor_pass1`, `per_vendor`, `pooled`, `pooled_pass1`), so this is a change of which figure leads, not of code.
19. **§7.2.2 and §7.2.3.** Added: an item with no panel score drops out of StillDrawn's own test and is listed; the rivals are Spearman correlations on the items all three cover, the metric's sign as registered, "better" a higher point estimate; A9's raters each and their mean. Why: matches `a11_h3`, `a13_h4` and `rivals()`.
20. **§7.3.** Named every statistic as the code computes it: Spearman for vendor pairs and for self-agreement, Pearson for r̄, kept vendors only, the common items each uses, the span rule's handling of a missed item, "people's mean standard deviation"; the per-vendor ρ_PH is set against ρ_HH on the same items; "exactly 10% stays in". Why: each was unspecified and each matches `report()`.
21. **§7.4, the kill rule.** "fails the alternative annotator test on both" now says which reading: **[open: recommended, no vendor's single-answer reading passes; the alternative is that the pooled panel's reading on its own score fails]**, and a sentence says the test's half of the rule is then met unless some model clearly beats a crowd rater. Why: the old text could be read as any of four figures. See point 1. The approved design names the pooled panel, so the choice is left [open] for the gate rather than made here.
22. **§8, limits.** Added: one reasoning setting (and the smoke evidence that it changed nothing on four easy items); the caps differ in kind, and cut-offs are unlikely to fall at random; xAI's measured reasoning (61 to 708 tokens) against the 4,000 allowance; settings known only as sent for two vendors; the alt-test's power at these sizes. Why: each is a predictable reviewer's objection, cheaper to state now than to answer later.

## 2. Positions on the six points

### Point 1. Averaging and the alternative annotator test

**Printing a pass-1-only ω beside the mean is not enough; the main reading should be single answers, per vendor.** Two reasons.

First, the test asks whether one model's answer can replace one person's. Its comparison is one-to-one: the model's alignment with the other raters against one rater's. Under −RMSE the best possible answer is the other raters' mean (Theorem 1), so any mean of answers is pulled toward the target while the person it is compared with is not. In the verdict this is balanced: ρ_PH sets the panel against half the people and ρ_HH sets half against half. The alternative annotator test has no such balance.

Second, the simulation (code in §5 below) shows that "pass 1 alone" does not remove the effect for the pooled panel, because most of the gain comes from averaging across vendors, not across passes. With each vendor's error matching one rater's (sd about 0.9, a shared part 0.5 and an own part 0.7, plus pass noise 0.25), twelve raters, ε = 0.1, 1,000 runs:

| Model score | 40 items | 110 items |
|---|---|---|
| One vendor, one answer | 0.013 | 0.077 |
| One vendor, mean of 2 passes | 0.024 | 0.153 |
| Pooled, pass 1 (mean of 4) | 0.469 | 0.987 |
| Pooled, all passes (mean of 8) | 0.493 | 0.992 |

The same simulation with vendors worse than one rater (error sd about 1.23): single answers pass 0.000 at both sizes; the pooled panel passes 0.047 at 40 and 0.234 at 110 on its own score (0.035 and 0.214 on pass 1). So the pooled figures can pass for models that are each worse than a crowd rater. They are kept and printed, labelled as what they are: four models together against one person.

For the per-vendor mean over two passes the inflation is small, because a model's two passes agree closely. In the smoke test Anthropic and OpenAI gave the same scores on all four items across two separate runs. Leading with pass 1 costs almost nothing in precision and matches the paper.

The model results above are the same order of thing the paper warns about. They rest on an assumed error model, and are reported in the text as such.

### Point 2. Power at 40 items, ε = 0.1

**Keep ε = 0.1. Change how the reading is reported, not the value.** ε is the paper's cost-benefit allowance, set by who the raters are (0.1 for crowd workers), not by how many items there are. Raising it because 40 items are few would be choosing the allowance to suit the sample, and it would make the inflated pooled figures worse still: at ε = 0.2, pooled models each worse than a rater pass 0.82 of the time at 110 items, against 0.23 at ε = 0.1. The value was set before the data and stays.

What changes is the reading, now in the text before any data:

- A single-answer model only as good as one rater passes about 1% of the time at 40 items and about 8% at 110. At ε = 0.1 the test needs a model that beats a crowd rater by a margin. A pass is evidence. A fail, above all on A11, is not evidence that the model is worse.
- The verdict (§7.1) remains the reading that carries the claim. The test is beside it, as the approved design says.
- The kill rule's alt-test half is then nearly always met unless a model clearly beats raters, which is now said in §7.4. That is a fair rule: the kill rests on Wrong on both studies, with a single-answer pass as the only thing that can stop it.

### Point 3. Reasoning low against medium, under one combined cap

**Recommendation: medium on Anthropic, OpenAI and Google, with a combined cap of 3,000 tokens each; xAI unchanged (medium, answer cap 500).** One setting name across all four vendors, and the plan's own first principle ("the middle reasoning setting where there is a dial"). The plan's fallback to low was there only to stop reasoning crowding out the answer under one cap, and the smoke evidence says that risk is small at these items.

(a) **Cut-off risk.** At both low and medium, Anthropic and OpenAI reported zero thinking or reasoning tokens on all four items, and output was 31 to 65 tokens. A cap of 3,000 is about 45 times the longest reply seen. The four smoke items were easy (two near-static clips, a slow drift, a clean drawing), so harder items may draw reasoning that easy ones did not. The guard is the cut-off pause in §4.5: retried once, and a pause before pass 2 if 9 or more of a vendor's 171 items are cut off. What medium adds is a tail. Low would shrink it, but would hand a reviewer the "you throttled it" objection for nothing measurable.

(b) **Cost.** The expected cost is the same at low and medium, because neither setting produced reasoning: the smoke runs cost $0.1225 and $0.1226 on Anthropic, $0.1076 and $0.1077 on OpenAI. What the setting changes is the cap, and the cap sets what can be sent. The harness prices a whole pass at its cap before sending anything. From the smoke test's per-item input counts (Google's at 1,120 tokens per image, the dearer documented figure), the ceiling for one pass and what a vendor's pass 2 needs (the smoke spend, plus pass 1's real cost, plus pass 2's ceiling) are:

| Cap | Anthropic pass ceiling / pass 2 needs (limit $30) | OpenAI (limit $25) | Google | Pass 2, all four vendors at once, against the £55 stop (about $73.7) |
|---|---|---|---|---|
| 2,500 | $14.2 / $20.4 | $13.6 / $19.0 | $10.8 / $18.5 | $66.2 |
| 3,000 | $15.9 / $22.1 | $15.3 / $20.7 | $11.7 / $19.3 | $70.5 |
| 4,000 | $19.4 / $25.5 | $18.7 / $24.1 | $13.4 / $21.0 | $79.1 (fits only if the vendors' pass 2 go one at a time) |
| 16,000 (the medium arm as tested) | $60.4 / $66.5 | $59.8 / $65.1 | $33.9 / $41.5 | does not fit |

The 16,000 cap of the tested medium arm cannot send a single pass under either key limit, so "medium" was never a realistic choice at that cap. 3,000 is the largest round cap that fits every constraint with every vendor's pass 2 sent at once, with about $3 to spare on the stop and $4 on the OpenAI key. The likely spend for the whole run is about $43 (£32), the same at any cap or setting. The figures use an exchange rate of 1.34 dollars to the pound; at 1.27 the stop is about $70 and a parallel pass 2 at 3,000 would be refused, so send pass 2 vendor by vendor. The harness would then refuse a submission rather than overspend, so nothing breaks.

(c) **"A better model, or the same model thinking harder, would have passed."** The panel is already each vendor's flagship. For thinking harder, medium is the defensible middle: it is Google's default, it is the setting xAI already runs at, and it is a step below Anthropic's and xAI's default (high), which the text now says. The smoke evidence blunts the objection further: on these items the setting made no difference to tokens or scores on either vendor that reports them. The objection cannot be closed without running high, which the money and the cap rule out. §8 now says so.

**What would change my mind.**

- Google's smoke run at medium showing reasoning (`thoughtsTokenCount`) above about 1,000 tokens on any item, or any cut-off. Then Google goes to low, or its cap rises (its output is half Anthropic's price, so 4,000 to 5,000 fits), decided from those counts before the freeze.
- The re-run at the frozen cap (§4.1) showing reasoning tokens above about 1,000 on Anthropic or OpenAI. Then low at 2,500 becomes the safer choice, and is equally defensible given the evidence.
- The free token counts pricing the input well above the smoke test's per-item figures, so that 3,000 no longer fits under the OpenAI key. Then 2,500.
- The owner preferring robustness to cut-offs over the "thinking harder" defence. Then low at 2,500 (the tested `draft` arm), with §8's "one reasoning setting" limit kept as written.

### Point 4. xAI's uncapped reasoning

**Keep medium and the 500-token answer cap; keep the 4,000-token reasoning allowance in the pre-send price; put a hard limit on the xAI account itself.** The smoke test measured 61, 120, 229 and 708 reasoning tokens a call at medium. 4,000 is about 5.6 times the most seen, so the pre-send estimate is generous, but it is not a bound, and the harness's money guarantee does not hold for xAI. The only true bound is one xAI enforces. I recommend a spending limit or prepaid balance on the xAI key of about $15. Two passes at the allowance price to about $12, and the likely cost is about $5. The pass-2 rule (pass 1's real cost doubled) remains the second guard. Low effort would cut the tail but break the single setting name across vendors, for a vendor whose reasoning is cheap ($4.80 per million batch output).

Two things the text now says that a reviewer would otherwise find. First, xAI's reasoning can never cut its answer off while the others' can, so missingness differs in kind across vendors. Second, the batch route answered in Chat Completions form to a Responses-form request, and its reply echoes no settings. Whether `max_output_tokens` and `reasoning.effort` were applied can't be read from the reply. The usage block separates `completion_tokens` (28 to 39) from `reasoning_tokens`, which is consistent with the answer cap holding, but not proof. The settings comment in `settings.json` ("a guess until the smoke test measures it") is stale and should cite the measurement.

### Point 5. Google's `media_resolution`

**Keep high.** Three reasons. It matches OpenAI's `detail: "high"`, so neither model is handed a smaller picture than the other. A11's questions are about ink line quality, where a downsampled frame is the first explanation a reviewer would reach for. And it is affordable: even at the dearer documented figure (1,120 tokens an image, about 19,000 per clip) Google's pass costs about $6.6 in input, and the cap table above already includes that. A lower setting chosen to save about $3 a pass would buy a weaker defence for very little.

What Google's smoke run must settle before the freeze: that `MEDIA_RESOLUTION_HIGH` and `thinkingLevel: MEDIUM` are accepted as spelled (a 400 otherwise); the real `promptTokenCount` per image, which decides between 1,120 and 256; the `thoughtsTokenCount` at medium (point 3); and whether the batch result fields the adapter reads are the right ones (vendor notes, point 3). If the count comes back higher than 1,120 an image, re-price before the freeze. That is a money question, not a reason to drop resolution.

### Point 6. Other things a hostile reviewer would attack

Fixed in the text (entries 9 to 21 above): the validity rule against the fence; the cut-off rate's denominator; "never twice" against the re-send; which cap pass 2 runs at; the missing-item and drop rules per set; the item with no panel score; the constant panel; the reading order and boundaries; "Right" below the floor; the bootstrap's fixed raters; which alt-test figure the kill rule uses; and the statistics in §7.3.

Left for the owner (outside my edit rights or needing a decision):

- **There is no scoring driver yet.** `score.py` and `score_stilldrawn.py` are libraries. Nothing yet loads the published ratings, applies "first showings only", builds the three scored sets, subsets the item with no panel score, calls `report()`, `readings()` and `verdict()`, and writes the results. "The scoring script runs once" assumes a script. It should be written and tested on made-up data in the published ratings' format before the seal, and hashed in the bundle, so that no plumbing choice is made after the data are public.
- **The Gemini video extra.** The approved design runs the same 150 clips as video through Google at 8 frames a second, sealed with the rest and labelled exploratory. The protocol does not mention it, while `SEAL.md` will say "This is the only forecast made of these studies; any other would be listed here." Either add a short paragraph registering it (input, settings, that it never enters the pooled panel, what is reported), or state that it is not run.
- **`alttest-crosscheck.md` carries the project's card number three times** (lines 202, 204, 205), and the identifier check flags them. The protocol cites the file by name, so if it goes into the public bundle those lines need rewording.
- **"Who had not rated before"** (§1) and "two repeated clips per study" are taken from the design and not checked here against the registration.
- **"How many of the five scale points each vendor used"** is printed during the sealed run. It is a coarse look at the answers' spread, approved in the design for catching a degenerate panel. It stays, but it is the one place the counts touch scores.
- **The interval statements** ("0.21 to 0.71"; "about 0.34 to 0.63") are Fisher-z intervals for a single correlation, as the design says. The printed intervals will be bootstrap ones, which can differ.

## 3. Proposed wrapper text

None. The wrappers read cleanly. The smoke replies follow the format on every vendor (one JSON object, notes within 25 words, notes describing the images correctly: "shattered tube", "spiral staircase", "headphones"). The one weakness I considered is that the format forces a score, so a model that could not see the images would still answer. It is not worth a re-run: the notes are sealed with the scores and will show it at opening, and the smoke notes show all three vendors that answered could see.

## 4. Code and settings changes the text now assumes

These are outside my edit rights. Each is a line or two. The text describes the rule; the code should match it before the freeze hashes both.

1. **Constant panel.** `score.verdict()` raises `ValueError` when ρ_PH is NaN. The text says such a panel reads Wrong. Suggested: in `verdict()`, return "Wrong" when `rho_ph` is NaN and `rho_hh` is defined, after the Undefined and Not scoreable checks. (In `report()`, the per-vendor reading already returns "undefined"; leave it, as the per-vendor reading carries no verdict.)
2. **Item with no panel score.** `rho_ph()` and `readings()` raise on a NaN panel item. The text says the item is left out of every figure for that set and listed. That belongs in the driver (subset the ratings and the panel together), or in `readings()` itself.
3. **`settings.json`.** Add the frozen arm. If the recommendation is taken: Anthropic and OpenAI `effort: "medium"`, `cap: 3000`; Google `thinking_level: "MEDIUM"`, `cap: 3000`, `media_resolution: "high"`, the two seeds; xAI as now. Then name the arm in §2. Update the xAI note to cite the measured reasoning (61 to 708 tokens at medium).

## 5. The simulation behind points 1 and 2

Run from the repository root with `python3`. It uses `called_shot.score.alt_test` unchanged. The design is made-up data, chosen before any study data exist.

```python
import numpy as np
from called_shot.score import alt_test

def sim(n, sc, su, sp=0.25, eps=0.1, reps=1000, seed=20261130, m=12, sh=0.9):
    """n items, m raters scoring round(truth + N(0, sh)) on 1..5; four vendors, two passes each, scoring
    round(truth + c + u_v + e), with c shared by all vendors (sd sc), u_v each vendor's own (sd su), and e
    pass noise (sd sp). Returns the share of runs in which each kind of model score passes."""
    rng = np.random.default_rng(seed)
    out = {"single": 0, "vendor_mean2": 0, "pool_pass1": 0, "pool_all": 0}
    for _ in range(reps):
        truth = rng.normal(3, 0.8, n)
        H = np.clip(np.round(truth + rng.normal(0, sh, (m, n))), 1, 5)
        c = rng.normal(0, sc, n)
        u = rng.normal(0, su, (4, n))
        A = np.clip(np.round(truth + c + u + rng.normal(0, sp, (2, 4, n))), 1, 5)   # (pass, vendor, item)
        out["single"] += alt_test(A[0, 0], H, eps).passes
        out["vendor_mean2"] += alt_test(A[:, 0].mean(0), H, eps).passes
        out["pool_pass1"] += alt_test(A[0].mean(0), H, eps).passes
        out["pool_all"] += alt_test(A.mean((0, 1)), H, eps).passes
    return {k: v / reps for k, v in out.items()}

for label, sc, su in (("as good as a rater", 0.5, 0.7), ("worse than a rater", 0.8, 0.9)):
    for n in (40, 110):
        for eps in (0.1, 0.2):
            print(label, n, eps, sim(n, sc, su, eps=eps))
```

Output (30 Nov 2026):

| Vendors | Items | ε | One answer | Mean of 2 passes | Pooled, pass 1 | Pooled, all |
|---|---|---|---|---|---|---|
| As good as a rater | 40 | 0.1 | 0.013 | 0.024 | 0.469 | 0.493 |
| As good as a rater | 40 | 0.2 | 0.109 | 0.149 | 0.799 | 0.805 |
| As good as a rater | 110 | 0.1 | 0.077 | 0.153 | 0.987 | 0.992 |
| As good as a rater | 110 | 0.2 | 0.599 | 0.728 | 1.000 | 1.000 |
| Worse than a rater | 40 | 0.1 | 0.000 | 0.000 | 0.035 | 0.047 |
| Worse than a rater | 40 | 0.2 | 0.004 | 0.004 | 0.209 | 0.225 |
| Worse than a rater | 110 | 0.1 | 0.000 | 0.000 | 0.214 | 0.234 |
| Worse than a rater | 110 | 0.2 | 0.008 | 0.019 | 0.786 | 0.820 |

With fully independent vendors and passes (no shared error) the inflation is larger: a mean of eight answers each as good as a rater passes in every run at 40 items, and one of eight answers each worse than a rater passes 97% of the time. The shared-error case above is the more realistic, and the one the text quotes.

## 6. What I would block the freeze on

1. **Google's smoke run.** By §4.1 the smoke test passes only when every vendor has returned every reply. Google has returned none (credits depleted). Until it has run, its spelling of `thinkingLevel` and `mediaResolution`, its image cost, its reasoning at medium and its batch result fields are all unconfirmed, and point 3's recommendation for Google rests on no evidence.
2. **A smoke run at the frozen settings.** If medium at 3,000 is chosen, Anthropic and OpenAI have not run at that cap; about 25p re-runs them alongside Google's. This is cheap, and it makes the text's own rule true.
3. **The three [open] choices that change what is scored:** the settings arm (§2), the kill rule's alt-test reading (§7.4) and ε (§7.2, recommended to stay 0.1). Each must be decided and its mark removed. A frozen text with [open] marks is not frozen.
4. **The constant-panel line in `verdict()`** (§4, item 1), or the text's rule reverted. The text and the code must agree before both are hashed.

Not blocks, but due before the seal: the scoring driver, and the Gemini video extra registered or ruled out (§2, point 6).

*Code names in this note were updated on 30 Nov 2026 after the package was renamed from its working name to `called_shot` (and `score_stilldrawn.py`); nothing else in the note changed.*
