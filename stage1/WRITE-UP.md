# Stage 1: asking models about clips that people have already rated

*The public write-up of Stage 1, 13 December 2026. It is written from the report's own outputs, which were written once by `report.py` under Stage 1 hash `66a9fcc343ec9db0b98175f2a6824212c89942e9d96b60b3287c1fb1434db3c2` (the sha256 of [`MANIFEST.sha256`](MANIFEST.sha256)). The forecast's own protocol hash, `d6cf7ae9e5d2…`, is unchanged. The text of record is [`protocol-stage1.md`](protocol-stage1.md). No reply was opened by a person or an agent, and this file holds no score or note for any single clip. The essay is [`../THESIS.md`](../THESIS.md).*

Stage 1 is **a rehearsal on other clips, not the forecast.** The sealed forecast in `A11/` and `A13/` is scored only by its own frozen script, at its opening. Nothing here is its result or a prediction of it.

**Every reading below is on 20 clips rated by six people, one benchmark of silent five-second ink clips.** The 20 clips and six raters are amendment A6 of the StillDrawn pre-registration, whose ratings are public. Every band is a reading, not a test: with 12 to 18 readings on 20 clips, some intervals will exclude 0 by chance (§5.4 of the protocol). Intervals are percentile bootstraps over clips, 10,000 draws, seed 20261203, the raters held fixed. No draw was undefined in any interval quoted here.

**The sizing line, which goes with every comparison:** "On 20 clips, two arms must differ by about 0.35 to 0.45 in correlation with the people before this set can tell them apart; smaller gaps go unseen more often than not." Stage 1 is a coarse sort.

Q2 ("Apart from the movement itself, is this the same original image throughout?") is the verdict question. Q1 ("Does this clip still look like a hand-drawn black-and-white ink picture, all the way through?") is printed beside it. Where the six-rater and the five-recruited-rater readings differ, both are given; the five-rater block is a sensitivity reading, never the headline (§5.2).

Two products are named here, now that their terms have been read for publication: **Ask Rally**, an off-the-shelf persona panel product (arm A), which never ran; and **EDSL**, Expected Parrot's open-source persona library (arm E; MIT licence; version 1.0.9, pinned by hash in [`edsl-pin.txt`](edsl-pin.txt)), run locally on the study's own vendor keys with the library's remote inference and remote cache turned off.

---

## 0. The analysis script was fixed once after the replies were in (read this first)

The first attempt to run the analysis, on 13 December, stopped with `KeyError: 'note'` before it wrote anything or computed any figure. The harness keeps a model's optional note beside its scores, and the frozen `report.py` passed that note on as if it were a third question. The fix is one line, so that only the two question scores are read, as the forecast's own frozen scorer already does. A test was added. The stage was frozen a third time and read by an independent expert reviewer before the run (ACCEPT WITH CHANGES; this section is the change the reviewer asked for).

So two sentences of the frozen text are no longer true of the script:

> §5(7): "The analysis runs once, after the last arm is collected, by a script tested on made-up data and hashed before the first call on an A6 clip."

> §9: "**Frozen twice, both times before any call on an A6 clip.**"

The route followed is §9's own rule: "a change means a new freeze and a new read, and is reported." The fix runs only after both scores have validated, and it returns exactly those two scores, so every input the old script read without crashing gives the same output. No text, setting, image, figure, threshold or reading word changed. The analysis has completed once. The same note sits beside the protocol in [`README.md`](README.md).

---

## 1. Failures and arms not run, first

1. **A (Ask Rally) could not be run as a rating panel.** Its app was down for maintenance (HTTP 503) on every check from 3 to 12 December 2026, past the 9 December deadline set before any message to it, so the free probe could not be sent and no month was bought. It was still down on 13 December. Under the protocol's either-or (§4.6), R2 and P2 ran instead. $0 spent.
2. **The persona route ends on both models (not shown at this size).** On Q2, neither save condition of §4.2's kill rule holds for Claude Fable 5.2 (R and P) or for GPT-6.2 Astra (R2 and P2). The two models agree, so there is no split. On this set, a persona sentence did not bring the answers closer to people. That is not the same as "personas carry nothing": the kill rule cannot see personas that follow a person by less than about a third of that person's departure from the crowd (§5 below). Under §4.2, no persona arm is added at the forecast's opening.
3. **The people's page shows no gain over a bare ask (C).** This is reported first among C's results, as §4.4 requires. The figures are in §2.
4. **No arm failed for missing clips.** Every collected arm has all 20 clips. **P2's 5 retries were billing refusals, not the model's.** The art teacher's first batch ran out of prepaid credit partway (429 `credit_balance_exhausted`). All 5 were valid on their one retry after credit was added. By the report's rule, an item's first valid attempt is its reply. Every other step had no refusal, retry, cut-off or missing reply.

---

## 2. The readings, in their fixed words

| Arm | What it asks | Reading on Q2, six raters | Five recruited raters | Q1, six raters |
|---|---|---|---|---|
| **V**, a rehearsal on other clips (not the forecast) | The four-vendor panel, the forecast's frozen page | **Right** ("stands in for half a panel") | Right | Right (five raters: Partly right) |
| **R and P** (Claude Fable 5.2) | Asking again (6 runs) against six kinds of viewer | **No more spread than asking again**; agreement: **No difference this set can show**; **Personas stand for different people: Not shown**; kill rule: **persona route ends** | Same spread reading | No more spread than asking again |
| **R2 and P2** (GPT-6.2 Astra) | The same pair on a second model | **No more spread than asking again**; agreement: **No difference this set can show**; **Not shown**; kill rule: **persona route ends** | Same spread reading | No more spread than asking again |
| **C** | The cold prompt against the people's page | **no difference this set can show** | no difference this set can show | no difference this set can show |
| **E** | EDSL's own prompt, six agents, Q2 only | **no difference this set can show** (against P, and against R) | no difference this set can show | not asked |
| **A** | Ask Rally, an off-the-shelf persona panel product | **could not be run as a rating panel** (§1) | | |
| **W** | Taste as weights on R's plain answer | **Personal weights add nothing over one shared slope**; "The model carries clip information" | **Weights carry taste** | Personal weights add nothing over one shared slope (five raters: Weights carry taste) |
| **M** | Each agent as one more rater | Figures only; no reading words are fixed for this arm. Kept out of public text until a larger test can repeat them (§2, M) | | |

### V: the vendor panel, a rehearsal on other clips

This is not the forecast's result and not a prediction of it. The sealed forecast is scored only by its own frozen script at the opening.

- **Q2, six raters: Right.** ρ_PH 0.841 [0.663, 0.923] against ρ_HH 0.794 [0.596, 0.889]. ρ_PH − ρ_HH = +0.047 [−0.071, 0.158]. All four vendors kept, no clip unanswered. Sizing line applies.
- **Q2, five recruited raters: Right** (the forecast's six-rater floor waived in this block): ρ_PH 0.789 against ρ_HH 0.751, difference +0.038 [−0.100, 0.173].
- **Q1, six raters: Right**: ρ_PH 0.579 [0.230, 0.782] against ρ_HH 0.675 [0.460, 0.795], difference −0.096 [−0.382, 0.115]. **Five raters: Partly right**: ρ_PH 0.474 against ρ_HH 0.704, difference −0.230 [−0.598, 0.050]. On Q1 the panel sits just inside the Right band with six raters and below it with five.
- **Each vendor alone on Q2** (per vendor, no verdict): Anthropic 0.856 (Right), OpenAI 0.789 (Right), Google 0.724 (Right), xAI 0.682 (Partly right). On Q1: Anthropic 0.687 (Right), OpenAI 0.526 (Partly right), xAI 0.455 (Partly right), Google 0.245 (Wrong).
- **Vendors against each other (Q2):** pairwise 0.687 to 0.911. Each against itself across its two passes: OpenAI 1.000, Anthropic 0.971, Google 0.939, xAI 0.790. Mean error correlation 0.378; **effective panel size 1.87 of 4** (1.38 on Q1). Vendors span two points or more on 4 clips (Q2; the people's own sd on those clips 1.13, against 0.93 on the rest) and on 6 clips on Q1.
- **The alternative annotator test (20 items: almost no power).** As the test is usually run (each vendor's single pass-1 answer), on Q2: Anthropic passes (ω 0.67), xAI passes (ω 1.00), OpenAI fails (ω 0.33), Google fails (ω 0.00). The pooled panel passes (ω 1.00), but a mean of several answers is favoured by construction. On Q1, only Google's single answer passes (ω 0.67).
- **Against the benchmark's metric** (edge decay, which the second StillDrawn study registered; sign oriented): 0.805 on Q2 and 0.604 on Q1.

### R and P: asking again, against asking as six kinds of viewer (Claude Fable 5.2)

120 of 120 valid replies on each side; no clip missing. The six persona sentences are in [`wrappers/`](wrappers/).

1. **Spread (figure 1). No more spread than asking again.** On Q2, the mean per-clip sd of six answers is 0.067 for P and 0.067 for R, a difference of 0.000 [0.000, 0.000]. **On 17 of the 20 clips (85%), all six answers are identical, in both arms.** The six people's own spread is 0.966. On Q1: P 0.136, R 0.107, difference +0.029 [−0.067, 0.126]; 70% (P) and 75% (R) identical; the people's spread is 1.24.
2. **Offsets (figure 2).** The sd of the six run means is 0.032 (P) and 0.055 (R) on Q2, and 0.061 and 0.026 on Q1. No persona is a lenient or harsh rater in disguise.
3. **Does the spread follow the people's? (figure 3)** On Q2: "Persona spread follows the people's", P 0.389 [0.101, 0.647], with R just the same at 0.394 [0.101, 0.662]. Printed with its label: **rises with any added variation; cannot save the route.** On Q1: Not shown (P 0.274 [−0.295, 0.748]).
4. **Agreement with people (figure 4). No difference this set can show.** On Q2, ρ_PH is 0.856 for P's six-answer mean and 0.856 for R's, difference 0.000 [0.000, 0.000]. **The two means rank the 20 clips identically.** On Q1: P 0.697, R 0.732, difference −0.035 [−0.130, 0.016]. Sizing line applies.
5. **Do six agents behave like six people? (figure 5)** Split-half agreement on Q2 is 0.987 for P and 0.990 for R, against the people's 0.794 (Q1: 0.966, 0.943 and 0.675). The six agents agree with each other far more than six people do.
6. **Do personas stand for different people? (figure 6) Not shown.** On Q2, P's mean matched correlation is 0.735; the calibrated null has mean 0.726 and a 97.5th percentile of 0.792; p = 0.422 (2,000 shuffles, seed 20261203). R, printed beside it: 0.726, p = 0.499. No undefined entries. Printed beside it, the P − R matched gap: +0.009 [−0.001, 0.024]. In the reading key's words that is "No difference this set can show", with its label: **rises with any added variation; cannot save the route.**

**Kill rule on Q2:** neither save condition holds (figure 4's interval is not wholly above 0, and figure 6's calibrated p is not below 0.025). **Persona route ends.** Q1 is read beside Q2 and cannot save or end the route alone.

In words: persona answers matched repeat answers in spread and in how they ranked the clips. The two arms' replies are separate data (their offsets and figure 6 differ), and the persona sentence reached the model on every call (§5).

### R2 and P2: the same pair on GPT-6.2 Astra

120 of 120 valid on each side; no clip missing (P2's 5 retries were billing refusals, §1).

1. **Spread: No more spread than asking again.** On Q2: P2 0.094, R2 0.077, difference +0.017 [−0.015, 0.063]; 80% (P2) and 85% (R2) of clips have all six answers identical. On Q1: P2 0.146, R2 0.118, difference +0.027 [0.000, 0.074]. That interval touches 0, so it is not wholly above it, and the reading is still "No more spread than asking again".
2. **Offsets:** 0.058 (P2) and 0.026 (R2) on Q2; 0.027 and 0.045 on Q1.
3. **Figure 3: Not shown** on Q2 (P2 0.233 [−0.154, 0.566]; R2 0.067) and on Q1 (P2 0.106). Rises with any added variation; cannot save the route.
4. **Agreement: No difference this set can show.** On Q2: P2 0.819, R2 0.835, difference −0.015 [−0.065, 0.000]. On Q1: P2 0.530, R2 0.513, difference +0.017 [−0.013, 0.081].
5. **Split-half:** 0.987 (P2) and 0.985 (R2) against the people's 0.794 on Q2.
6. **Figure 6: Not shown.** P2's matched correlation is 0.698, null mean 0.699, p = 0.528; R2 0.690, p = 0.629. The P − R gap is +0.008 [−0.018, 0.030], "No difference this set can show" (rises with any added variation; cannot save the route).

**Kill rule on Q2: persona route ends.** Both models read the same way.

### C: the cold prompt

**The page shows no gain on this set.** On Q2, ρ_PH is 0.856 for Fable's two-pass mean through the people's page and 0.857 for the cold prompt, difference −0.0002 [−0.140, 0.163]: "no difference this set can show". On Q1: page 0.687, cold 0.669, difference +0.018 [−0.147, 0.207]. In the five-rater block: Q2 −0.028 [−0.196, 0.125], Q1 +0.028 [−0.179, 0.266]. No clip missing. Sizing line applies. The cold prompt is [`wrappers/cold.txt`](wrappers/cold.txt).

### E: EDSL, off the shelf (Q2 only)

Six agents, as the probe's pricing allowed ($8.98 forecast for 120 calls, under the $12 line). 120 of 120, no clip missing, no agent failed. ρ_PH on Q2 for the six agents' mean is 0.848, against 0.856 for P's six personas (difference −0.009 [−0.077, 0.050]) and the same against R's six runs: **no difference this set can show.** Under §4.5's rule, "do as well as" is never printed on its own. The library sends no reasoning-effort setting where P sends the forecast's frozen one; that is the library as a buyer gets it.

### W: taste as weights (no calls)

On Q2, six raters: the weighted plain answer beats one shared slope for **4 of the 6** people (5 needed), so **"Personal weights add nothing over one shared slope"**. It beats leniency alone for 6 of 6, so "The model carries clip information". Five recruited raters: 4 of 5 beat the shared slope (4 needed), so **"Weights carry taste"**. Q1 reads the same way: 4 of 6 (add nothing) and 4 of 5 (carry taste). Weighting P's six-persona mean instead gives the same counts with six raters.

**"Weights carry taste" is a reading of the people, not of the model** (§4.7). The plain answer is the same for everyone, so the reading says that the people use the scale with their own steepness against it, not that the model knows anything about one person. With a plain answer that knew nothing about any one person, simulated on A6 before any call, this reading fired in 22% (Q2) and 70% (Q1) of runs in the five-rater block. It was kept as frozen.

Mean absolute error over the six people (each clip left out in turn), Q2: weighted 0.80, raw plain answer 0.76, leniency alone 1.37, the other five people 0.87, one shared slope 0.82. Q1: weighted 0.87, raw 1.39, leniency alone 1.05, the other five 0.82, shared slope 0.89.

### M: one more rater

M enters each agent as one more rater beside the six people. The frozen text fixes no reading words for it, and its figures are easy to read as a claim that a model can replace a rater, which §5 forbids. They also carry the training-data limit at full strength, since A6's ratings are public. So M's figures stay out of public text until a larger test can repeat them on clips whose ratings were not public when the models were asked. As a check on the code only: the six people's Krippendorff α comes out at StillDrawn's published values, 0.478 (Q2) and 0.209 (Q1).

---

## 3. The reading key

Figure 6's P − R gap has three outcomes, all printed with "rises with any added variation; cannot save the route":

- "Personas pair with people more closely than asking again": the interval lies wholly above 0.
- "Not shown": it lies wholly below 0.
- "No difference this set can show": it includes 0. This is the reading on both models.

Other fixed words, from the frozen text: a figure-4 win for P would have been called **a persona ensemble's**, not the personas' (§5). It did not occur. "Weights carry taste" is a reading of the people, not of the model (§4.7).

---

## 4. What may be claimed (§5, nothing wider)

- Each arm's reading in the fixed words, with its interval and its count of clips, always with "on 20 clips rated by six people, one benchmark of silent five-second ink clips".
- "No difference" only as "no difference this set can show", with the sizing line.
- V's reading is never called the forecast's result, and nothing here is called a prediction of it.
- No arm is called a replacement for raters. Failures lead.
- A figure-4 win for P is called a persona ensemble's (not applicable: there was none).
- The claim that nobody has done this is not made.
- The two products are named only after their terms have been read for publication.

---

## 5. Limits

**§7's limits, as frozen:** "20 clips and six raters; the author is one of the six and rated on an earlier Q1 wording; the people watched video and the models see 16 stills; A6's ratings have been public for months and may be in a model's training data; the single-model arms are one Claude model (and one OpenAI model if R2 and P2 run); Ask Rally's models are unknown; one reasoning setting per vendor. One earlier contact with A6: the forecast's own smoke test sent one A6 clip, `cu-tone-3_idle_h3` (not one of the twelve), under A13's motion page, and one A6 still, `est-line-1`, under the drawing question, and both replies were read in full; no setting here or there was chosen from them."

**§7's twelve clips, with §4.6(4) beside it.** Twelve of the 20 clips are also in A13, the second sealed study. §7: "until A13's ratings are public: nobody, the operator and every agent included, reads a Stage 1 reply (score or note) on those twelve". §4.6(4): "A browser agent that writes the answers to files and reports only counts counts as not reading them." The exception was never used, because Ask Rally never ran. No Stage 1 reply has been read by anyone. The twelve appear only inside figures computed over all 20, and the list of which twelve they are is held back until A13's opening (listed by hash in [`README.md`](README.md)).

**Added by this write-up:**

- **The kill rule's reach.** The calibrated test misses personas that follow a person by less than about a third of that person's departure from the crowd. In the frozen simulation it caught 0% at ×0.2, 35% at ×0.3 and 100% at ×0.5. So "persona route ends" reads **"not shown at this size"**, never "personas carry nothing".
- **Two chances to save.** The route had two chances to be saved, figure 4's interval and figure 6's calibrated test, each at a 2.5% tail. That is up to 5% under no effect. Neither fired.
- **The model barely varies.** Fable gave all six identical answers on 85% of clips whether asked again or as a persona, and GPT-6.2 Astra on 80 to 85%. A persona sentence has little room to move answers that do not move. This was the plan's first listed risk ("Fable gives the same answer every time it is asked"); figure 1 reads it directly.
- **One reasoning setting.** V, R, P and C send the forecast's frozen `medium` setting; EDSL sends none.
- **The analysis script was fixed after collection** (§0).
- **The agent that ran this stage and wrote this file is a Claude model, and so is one panel member.**
- **The persona sentence reached the model on every call.** Checked from what was sent, not from any reply. In the spend ledger, every persona batch carries more input tokens per clip than the plain repeats: Fable 9,332 to 9,338 against 9,319, and GPT-6.2 Astra 8,139 to 8,146 against 8,129. Each persona's count differs by the length of its sentence. So persona answers matching repeat answers in spread and ranking (to floating precision on Fable's Q2) is the model's behaviour, not a delivery fault.
- **The notes models wrote are not read or summarised here.** This file says only that the harness stores them.

---

## 6. Money

Stage 1 cost **$31.89 of its $50 stop** by the spend ledger: smoke $0.99, V1 $2.79, V2 $2.70, R $3.09, P $4.64, C $1.37, E probe $0.15, E $9.47, R2 $2.67, P2 $4.02; A $0. With the forecast's $40.42, the project stands at **$72.31**, about £57.85. The analysis cost nothing.

**Against the vendors' own usage pages** (read 13 December): Anthropic shows exactly the ledger's $32.45; Google about 6.5% more than the ledger (it bills in pounds at its own rate); xAI about 10% less; OpenAI about 10% more, read before P2's re-send. The ledger sits within about 10% of every vendor's own figure, in both directions. No stop or key limit was at risk.

---

## 7. Provenance

- **The two calibration simulations** behind §4.2's table were run again on 13 December, after the analysis. Every cell of the table reproduces exactly: 0/0, 62/32 and 0/0 for noise; 62/20, 100/80 and 0/0 for crowd-like personas; 0/2/2, 70/88/100 and 0/35/100 for personas tracking one person.
- The sizing table's script is [`sizing.py`](sizing.py), and its saved output matches §6 of the protocol.
- Independent expert reads: the first freeze (HOLD), the re-freeze (accept all recommendations) and the third freeze (ACCEPT WITH CHANGES).
