# Stage 1 protocol: asking models about clips that people have already rated

This is the text of record for Stage 1 of the Called Shot forecast's project. It is hashed, with the texts, settings, image list and code it names, in `stage1/MANIFEST.sha256`, and the hash of that list is in `stage1/FROZEN.sha256`. The runner sends nothing on an A6 clip unless that hash and the forecast's own frozen hash both still match. Its sections keep the numbers they had in the plan they were written in (3 to 7), with two short sections added at the end (8 and 9).

**Words used here.** *The forecast* is the sealed four-vendor forecast of StillDrawn's amendments A11 and A13 (its protocol is `protocol/protocol.md`). *A6* is StillDrawn's first rating study: six raters, 20 clips, 14 still drawings, public since the benchmark's release; it is this stage's ground. *Q1* ("register") asks whether a clip still looks like hand-drawn ink; *Q2* ("sameness") whether it is the same image throughout; both 1 to 5. *ρ_HH* is half the people against the other half (Spearman between the halves' clip means, averaged over every split); *ρ_PH* is a model panel against half the people, the same way. *An arm* is one way of asking. *The operator* runs the human studies and this stage.

**The ground.** A6's 20 clips, each rated on Q1 and Q2 by all six raters (`AARON`, `R2` to `R6`; the first is the operator, who rated Q1 on an earlier wording of its bottom label and guidance note). People against people, three against three: ρ_HH 0.79 on Q2 and 0.68 on Q1. Every headline figure is also printed for the five recruited raters alone. A6's clip page is A11's, word for word (checked by `stage1/a6.py` against the recruited raters' page), so V sends A6's clips through the forecast's frozen A11 clip page and wrapper.

## 3. What Stage 1 is, in one table

Every arm rates **the same 20 clips**, from the same 17 images the forecast's rule gives (the drawing, then 16 frames at 768 px), and answers **Q1 and Q2** unless the row says otherwise.

| Arm | What is sent | Models | Runs | Calls | $ likely |
|---|---|---|---|---|---|
| **V** vendor panel | The forecast's frozen page, wrapper and settings, unsealed | All four flagships | 2 passes each | 160 | 5.1 |
| **R** plain repeats | The same text as V | `claude-fable-5-2` | 6 runs (V's two, plus 4) | 80 new | 2.9 |
| **P** personas | V's text with one persona sentence added (§4.2) | `claude-fable-5-2` | 6 personas, 1 run each | 120 | 4.4 |
| **C** cold prompt | The two questions and nothing else (§4.4) | `claude-fable-5-2` | 2 passes | 40 | 1.5 |
| **E** EDSL | EDSL's own prompt and scale, six EDSL agents, **Q2 only** | `claude-fable-5-2` | 6 agents, 1 run | 120 | 9 [E] |
| **R2, P2** the pair again | As R and P | `gpt-6.2-astra` | 6 + 6 (V's two, plus 4, plus 6) | 200 | 6.3 |
| **A** Ask Rally | Its own audience and prompt, **Q2 first** | Unknown | Sample of 15 | 20 to 40 messages | 20 flat |
| **W** taste as weights | Nothing: arithmetic on R's answers | | | 0 | 0 |
| **M** one more rater | Nothing: every agent set beside the six people | | | 0 | 0 |
| Smoke | The new wrappers on two clips outside every study | Fable, GPT | once | about 28 | 0.9 |

R2 and P2 run only if the Ask Rally month is not bought; A runs only if its free probe passes (§4.6). The two do not both fit under the £40 stop (§8).

**Why `claude-fable-5-2` carries the single-model arms.** The operator's other blind rater agents are Claude models, so this is the model whose calibration the operator already relies on. It is called through the API with no project context, apart from the agent that runs this stage; the agent that runs this stage and one panel member are both Claude models, and the write-up says so.

## 4. The arms in full

### 4.1 V: the vendor panel on A6

- **Sent:** for each of A6's 20 clips, exactly what the forecast sent for an A11 clip: `protocol/wrappers/a11_clip.txt`, the page files in `protocol/instrument/a11_clip/`, image labels, the drawing and 16 frames cut by the frozen `frames.py` rule (768 px on the long edge; a portrait clip at 500 px wide, as the page shows it). Frozen arm `medium_3000_g5000`, batch route, two passes, Google's seeds as frozen. No request names a clip, a drawing, an engine or a study; A6's codes and cell ids join the refusal list.
- **Measures:** how the forecast's method does on a set where the people's answers already exist. It is a rehearsal, not the forecast, and is labelled so wherever it appears.
- **Figures, all from the frozen `called_shot/score.py`, unchanged:** ρ_HH, ρ_PH and the reading words of the forecast's protocol §7.1 on Q2, with Q1 beside it; the alternative annotator test (printed and labelled "20 items: almost no power", the forecast's protocol §7.2); the panel against the benchmark's metric; each vendor alone, every pair of vendors, each vendor against itself across its two passes, the effective panel size, and the clips where vendors span two points or more (the forecast's protocol §7.3).
- **Kill rule:** none on scores. The vendor arm's kill test is the sealed forecast (its protocol §7.4), and a reading on 20 clips cannot end it or save it. Operational only: a vendor with no valid answer for more than two of the 20 clips leaves the panel; fewer than three vendors reads "Undefined".

### 4.2 R and P: asking again, against asking as six kinds of viewer

- **R sends** V's text again, four more times, to `claude-fable-5-2`. With V's two passes that makes six plain runs.
- **P sends** V's text with one sentence added straight after the wrapper's first sentence ("You are one rater in a study of short animated clips made from still ink drawings."). Nothing else changes. One run per persona. The six sentences, fixed here:

| Persona | The added sentence |
|---|---|
| `illustrator` | You are an illustrator who draws in pen and ink. |
| `animator` | You are an animator who works frame by frame. |
| `editor` | You are a video editor who checks footage for continuity. |
| `comics_reader` | You read a lot of comics and manga and have never drawn them. |
| `casual_viewer` | You have no training in art or film and watch a lot of short online video. |
| `art_teacher` | You are an art teacher who marks students' drawings. |

  Kinds of viewer by what they know and look at. None says strict or lenient: a persona told to be harsh would add spread by instruction, and leniency is arm W's question.
- **Measures:** this stage's core question. Does a persona add any spread that asking again does not, and is the spread the useful kind?
- **Figures** (Q2 and Q1 each; "six answers" means the six runs of R or the six personas of P for one clip):
  1. **Spread.** The standard deviation (sample, n − 1) of the six answers per clip, averaged over clips, for P and for R; their difference with a paired bootstrap interval over clips. Beside it: the share of clips where all six answers are identical, and the six people's own spread (0.97 on Q2, 1.24 on Q1).
  2. **Offsets.** The standard deviation of the six run means (a persona's or a run's average score over the 20 clips). A persona that is simply more lenient shows here.
  3. **Does the spread follow the people?** Rank correlation, over clips, between the six answers' spread and the six people's spread; for P and for R. A printed reading only: on a 1-to-5 scale every rater's spread shrinks at the ends of the scale, so any noisy set of answers follows the people's spread somewhat; it rises with any added variation and cannot save the route.
  4. **Agreement with people.** ρ_PH of the mean of P's six answers and of R's six; their difference with a paired bootstrap interval. Six answers are pooled on each side, so neither is favoured by averaging.
  5. **Do six agents behave like six people?** The agents' own split-half agreement (three against three, as ρ_HH) for P and for R, beside the people's ρ_HH.
  6. **Do personas stand for different people?** The 6 × 6 table of correlations between each persona and each person, and the mean correlation under the best one-to-one matching (Hungarian assignment). A correlation that is undefined (an agent or a person that gives every clip the same score) counts as 0 in the matching, the same for both arms, and the count of such entries is printed. **The test, calibrated against shuffled people:** P's mean matched correlation is set against a null in which each person is rebuilt as the people's per-clip mean plus that person's own residuals (their score less the per-clip mean) shuffled across clips, independently for each person; 2,000 shuffles from seed 20261203, the matching redone against each; p = (1 + shuffles at or above the observed value) / (1 + 2,000), one-sided. The null keeps the people's mean, so personas that are merely closer to the crowd cannot pass it; only personas whose answers follow particular people's own departures from the crowd can. The same test is printed for R's six runs and read for P only. Printed beside it, as a reading only: R's mean matched correlation and the P − R difference, with a bootstrap interval over clips, the matching redone in each draw. That difference rises with any added variation (the best of six varied pairings beats six identical ones whatever the variation is), so it cannot save the route.
- **Reading words, fixed now:**

| Reading | Rule |
|---|---|
| "Personas add spread" | The interval of figure 1's difference lies wholly above 0 |
| "No more spread than asking again" | It does not |
| "Personas agree with people better" / "worse" | The interval of figure 4's difference lies wholly above / below 0 |
| "No difference this set can show" | It includes 0. Printed with the sizing line of §6 |
| "Personas stand for different people" | Figure 6's calibrated test for P gives p < 0.025 (the same 2.5% tail as the intervals'); otherwise "Not shown" |
| "Persona spread follows the people's" | Figure 3's correlation for P has its bootstrap interval (over clips) wholly above 0. Printed with "rises with any added variation; cannot save the route" |
| "Personas pair with people more closely than asking again" | The interval of figure 6's P − R difference lies wholly above 0. Printed with the same label |

- **Kill rule.** **The persona route ends in this project unless, on Q2, at least one of these holds:** personas agree with people better (figure 4's interval wholly above 0); personas stand for different people (figure 6's calibrated test, p < 0.025). Figure 3 and figure 6's P − R difference are printed beside them, labelled "rises with any added variation; cannot save the route". **Why these two and not the others**, simulated on the real A6 Q2 ratings before any call (40 runs a row, 1,000 bootstrap draws and 300 shuffles to keep it quick; R is six identical rounded answers of a decent model, the people's clip means plus noise of sd 0.5; P adds the row's change to each persona):

| Personas in the simulation | Figure 4 saves | Figure 6's P − R difference would save | Figure 6 calibrated saves |
|---|---|---|---|
| add only noise (sd 0.3 / 0.5) | 0% / 0% | 62% / 32% | 0% / 0% |
| sit closer to the crowd, no individuals (noise sd 0.3 / 0.6) | 62% / 20% | 100% / 80% | 0% / 0% |
| each track one person, ×0.2 / ×0.3 / ×0.5 of that person's departure | 0% / 2% / 2% | 70% / 88% / 100% | 0% / 35% / 100% |

  Figure 4 alone would miss personas that really stand for different people; the calibrated test catches them, and passed pure noise or a crowd-like set in none of these runs. **Added spread on its own does not save the route**: six different prompts will differ more than six identical ones whenever the model reads the sentence at all, so figure 1 says whether a persona changes the answers, not whether the change is worth having. Q1 is read beside Q2 and cannot save or end the route alone. If the route ends, no persona arm is added at the forecast's opening, and the write-up says plainly that on this set a persona changed the answers without bringing them closer to people. If R2 and P2 ran, the rule is read on each model; a split is reported as a split.
- **How R's runs are sent:** the four extra runs go as four separate batches, one per run, so each is a fresh call as each of V's passes was; Fable takes no seed and no temperature (the forecast's protocol §2), so the spread between runs is the model's own.

### 4.3 R2 and P2: the same pair on a second model

`gpt-6.2-astra`, the other vendor whose API fixes sampling at its own default, so the two models' repeat runs vary for the same reason. Same texts, same six sentences, same figures and readings. Sent last, and only if the money rule (§8) still fits and the Ask Rally month was not bought.

### 4.4 C: the cold prompt

- **Sent** to `claude-fable-5-2`, two passes, with the same 17 images and labels. The whole text:

  > Image 1 is a still drawing. Images 2 to 17 are 16 frames, in time order, from a five-second video made from it. Answer two questions, each with a whole number from 1 to 5, where 5 means yes, completely and 1 means no, not at all. q1: Does this clip still look like a hand-drawn black-and-white ink picture, all the way through? q2: Apart from the movement itself, is this the same original image throughout? Reply with one JSON object and nothing else: {"q1": <1-5>, "q2": <1-5>}.

  The two questions are the page's own first lines. The five labelled points, the guidance notes, the watch note, the closing note and "you are one rater in a study" are left out.
- **Measures:** what the people's page adds over a bare ask.
- **Figure:** ρ_PH of Fable's two-pass mean in V less ρ_PH of the cold two-pass mean, with a paired bootstrap interval. Readings: "the page helps", "the page hurts", "no difference this set can show".
- **Kill rule:** none. If the page shows no gain, that is reported first among this arm's results.

### 4.5 E: EDSL, off the shelf

- **What "off the shelf" means here:** EDSL writes the prompt. The arm uses its `linear_scale` question (options 1 to 5, the page's five Q2 labels as option labels, Q2's question line and its two guidance notes as the question text, the 17 images as named files in one `Scenario` in order), six `Agent`s whose one trait is the persona sentence of §4.2 without "You are", the model named as EDSL names it, and EDSL's default parameters. Nothing of this project's wrapper is passed in.
- **Why Q2 only:** EDSL makes one model call per question at the standard price, about four times a batch call that carries both questions. Q2 is the verdict question.
- **Checks first, in this order, each recorded** (the first three are free; the fourth is two paid calls on the smoke clips): (1) the pinned source is read for anything that leaves the machine; (2) the job is built and `job.prompts()` is saved without a call, so the exact text is on record; (3) the model id is accepted; (4) two calls on the two smoke clips, under a network guard that logs every host name resolved and refuses any that is not the vendor's API.
- **If a check fails** (the model id is refused, 17 images cannot be attached in order, a host other than the vendor's is contacted and cannot be turned off): **the arm is reported as "could not be run as specified", with the reason, and nothing more is paid.** No substitute stimulus (a contact sheet, fewer frames) is tried: a changed stimulus would not be comparable with P.
- **Guards, as the runner's:** `edsl_arm.py` refuses to send unless `stage1/FROZEN.sha256` and Stage 0's `FROZEN.sha256` both match; it reads the project's own Anthropic key through `op run`, so its spend counts against that key's limit; it writes each call's real cost to `stage1/spend.json` as the call returns, and refuses a call that, priced at its cap, would pass the stop or the key limit; it runs every saved prompt text from `job.prompts()` through the refusal list (`called_shot.prompts.request_text` with A6's terms), and names the 17 image files by position only (`image_01` to `image_17`), so no file name or scenario key carries a clip code. It sets the answer cap to 3,000 tokens where EDSL lets it, and prices each call at that cap; if EDSL gives no cap, it prices each call at three times the dearer of the two probe calls.
- **As read in its source before install** (EDSL 1.0.9, pinned by hash in `stage1/edsl-pin.txt`): it leaves `temperature` unset for this model's name; it sends one text block then one image block per file, in the order the files are cited; it names each file to the model by its scenario key, hence the neutral keys; it fetches a price list and can upload error reports to its maker, so the arm runs with `EDSL_FETCH_TOKEN_PRICES=False`, with no Expected Parrot key in its environment, and refuses otherwise; its own cost figures are not used: each call is priced from its returned token counts at the vendor's standard price. Its saved prompt texts are in `stage1/edsl/prompts.json`, hashed with this text. **As built:** each image is preceded by the same label every other arm sends with it ("Image 1: the original image", then "Frame k of 16, t = … s"), carried as neutral scenario fields, so E sees the same images and labels as P and only the wording around them is the library's; EDSL's own linear-scale wording, option lines and agent instruction are kept as it writes them. An answer counts only where the reply itself opens with the digit the library parsed; the library's fallback that maps prose onto the nearest option label is not used, since it can turn a reply that gives no number into a score, and every raw reply is kept. The library sends no reasoning-effort setting, where V and P send the forecast's frozen one: that is the library as a buyer gets it, and the reading says so. Its calls go one at a time at the standard price (not batch). The library's own resends are turned off (one attempt per call, a 600-second timeout), so a reply that fails validation is kept with its cost, counted as not valid, and sent once more, as in the forecast's protocol; after that it is missing. The vendor SDK's own retries on connection errors cannot be reached without editing the library, so a call that fails with no usage stops the arm until its cost is read from the vendor's usage page and recorded. Before each call the texts built are checked against the saved ones and the library's version against the pin; the library's logs are kept with the replies, and since they hold reply text for every clip, nobody reads them until A13's ratings are public (§7).
- **If EDSL sends a temperature by default and Anthropic refuses it** (Anthropic's API refuses one, the forecast's protocol §2), and EDSL offers no way to leave it unset, the arm reads "could not be run as specified". No setting is forced in by editing EDSL.
- **Money check:** the two probe calls price the run. If 120 calls would cost more than **$12**, the arm runs with three agents (`illustrator`, `editor`, `casual_viewer`) and says so.
- **Figure:** ρ_PH (Q2) of the mean of EDSL's six agents less that of P's six personas (the same model, the same six kinds), and less R's six; paired bootstrap intervals. Reading: "the library's defaults do as well as the built wrapper", "worse", "better", or "no difference this set can show". As built: "better" or "worse" when the interval lies wholly above or below 0, otherwise "no difference this set can show" (§5 allows "no difference" in that form only), so "do as well as" is never printed on its own.
- **Kill rule:** none beyond the checks.

### 4.6 A: Ask Rally, conditional

- **The free probe** (£0; needs a free account). Up to five messages on the two smoke clips. Four checks: (1) a message accepts an image at all; (2) a clip can be delivered in one message, as 17 images or, if only one image is allowed, as one sheet of the drawing and the 16 frames in a grid; (3) each persona's own 1-to-5 answer comes back, not only a summary; (4) its answers can be fetched or exported (an export, a download or an API) without a person reading them on screen, since its run covers the twelve clips of §7. A browser agent that writes the answers to files and reports only counts counts as not reading them.
- **Rule, fixed now.** All four pass: the $20 month is bought, and R2 and P2 are dropped. Any fails, or the free trial cannot test images: no month is bought, Ask Rally is reported as "could not be run as a rating panel" with the reason, and R2 and P2 run. (The operator fixed this rule before any call on an A6 clip.)
- **If run:** its ready-made GenPop audience, a sample of 15, Q2's question line and scale as a poll, the 20 clips at 10 messages a day (two days; Q1 after it, two more days, if the month allows). Its answers go unread into `stage1/replies/A/`, by the route check (4) found. Its personas are demographic and its models unnamed; that is the product as a buyer gets it, and the write-up says so. This project's "never demographics" rule governs the personas this project writes, not a product's own.
- **Figure:** ρ_PH (Q2) of the mean of its 15 answers, beside P, R and E. Labelled "unknown models", and "one sheet, not 17 images" if that is how the clip went in.
- **Kill rule:** the probe.
- **Clearance:** its terms are read again at `publish-clearance`. If naming it in a comparison is in doubt, the page says "an off-the-shelf persona panel product".

### 4.7 W: taste as weights (no calls)

- **The idea**: ask once, without a persona, and apply each person's taste afterwards as arithmetic.
- **Method.** For person *j* and clip *i*, predict *j*'s score from the plain answer *x* (R's six-run mean) as *a_j + b_j·x*, the two numbers fitted on the other 19 clips, the prediction clipped to 1 to 5. Mean absolute error per person, each clip left out in turn. Set beside four other predictions made the same way: (a) the raw plain answer, unweighted; (b) **leniency alone**, the person's own mean on the other 19 clips, with no model at all; (c) the mean of the other five people, fitted the same way, as the ceiling; (d) **leniency plus one shared slope**, *a_j + b·x* with one *b* for every person, fitted on the other 19 clips over all the people (with *x* common to all, that slope is the people's mean against *x*), each person keeping their own *a_j*.
- **Readings, fixed now:** "Weights carry taste" if the weighted answer beats (d) for at least five of the six people (four of the five in the five-rater block); "Personal weights add nothing over one shared slope" if it does not. Beating leniency alone shows only that the plain answer tracks the clips, which any model that tracks them does; beating one shared slope needs the people to differ in how their scores follow it. So the comparison with leniency alone is printed beside it as a reading of the model, not of taste: "The model carries clip information" if the weighted answer beats (b) for at least five of the six (four of five), "After leniency, the model adds nothing about one person" if it does not. Both questions; Q1 is where the people's leniency is large (28% of A6's Q1 rating variance is plain leniency, against 5% on Q2). Since the plain answer is the same for everyone, "Weights carry taste" is a reading of the people (each uses the scale with their own steepness against it), not of anything the model knows about one person, and the write-up says so. Simulated on A6 before any call, with a plain answer that is the people's clip means plus noise (sd 0.5, 200 runs), it read in 3% of runs on Q2 and 41% on Q1 (22% and 70% in the five-rater block), where the old comparison with leniency alone read in 87 to 100%.
- **Against personas:** the same prediction from P's six-persona mean, weighted the same way; and §4.2's figure 6.

### 4.8 M: one more rater (no calls)

Each agent is entered beside the six people with the figures the benchmark's public "where you land" page gives a visitor (`blindpanel`, design note of 28 Oct): its mean correlation with the panel when each person in turn is left out, set against each person's own correlation with the other five ("ranks above *n* of 6 raters"); mean absolute error and signed bias against the panel mean; the panel's Krippendorff α and how it moves with the agent added as a seventh rater; its correlation with the benchmark's metric. Agents entered: each vendor's pass-1 answer; each of R's six runs; each of P's six personas; the cold prompt's first pass; each EDSL agent; and, labelled "a mean of several answers", V's pooled panel and each six-answer mean. The check on the code: the six people's α must come out at StillDrawn's published 0.2088 (Q1) and 0.4777 (Q2).

## 5. Criteria, fixed before any call

1. **The verdict question is Q2**, as in A11. Q1 is printed beside every figure.
2. **Raters:** all six, as StillDrawn's own analysis has them. Every headline figure is printed again for the five recruited raters; with five, halves are two against three. In that block V's bands are applied with the forecast's six-rater floor waived, and the block says so; it is a sensitivity reading, never the headline. An item's answer is its first valid attempt, as in the forecast.
3. **Bands and intervals:** the forecast's protocol §7.1's words and order, unchanged, for V. Every other reading is in §4. Intervals are percentile bootstraps over clips, 10,000 draws, seed 20261203, the raters held fixed; a draw where a correlation is undefined is left out and counted.
4. **Every band is a reading, not a test.** No p-value decides anything, except figure 6's calibrated test in §4.2's kill rule, fixed there with its one-sided 2.5% tail. With 12 to 18 readings on 20 clips, some intervals will exclude 0 by chance; the write-up says so and leads with the sizing line (§6).
5. **Nothing is tuned.** Every text in §4 is fixed here and hashed at the freeze (§9), after the smoke test and before the first paid call on an A6 clip. No prompt, persona, setting or threshold changes after any model has answered an A6 clip. The smoke test's two clips are in no study, and its replies are read for validity, cut-offs and whether the images were seen, never to choose a text.
6. **A run that fails is not re-rolled.** A reply with no valid score is sent once more (the forecast's protocol §4.5); after that it is missing. An arm missing more than two of the 20 clips is reported as failed.
7. **The analysis runs once**, after the last arm is collected, by a script tested on made-up data and hashed before the first call on an A6 clip. Until then the runner prints counts and costs only, as Stage 0's did.

**What Gate K may then claim** (Gate K is the operator's decision on what is said in public, after an expert read):

- Each arm's reading in the fixed words, with its interval and its count of clips, always with "on 20 clips rated by six people, one benchmark of silent five-second ink clips".
- "No difference" only as "no difference this set can show", with the sizing line.
- V's reading is never called the forecast's result, and nothing here is called a prediction of it.
- No arm is called a replacement for raters. Failures lead.
- A figure-4 win for P is called a persona ensemble's, not the personas': P averages six different prompts where R averages six near-identical runs, so the gain may be what any six varied prompts would give.
- The claim that nobody has done this is not made.
- Ask Rally and EDSL are named only after clearance has read their terms.

## 6. What 20 clips can show

Sized today on the real A6 Q2 ratings, with made-up "arms" (the people's clip means plus noise, the two arms' errors half shared), 200 runs per row, a paired bootstrap interval of the gap in ρ_PH:

| True ρ_PH of arm A | of arm B | Gap | Runs in which the interval excludes 0 |
|---|---|---|---|
| 0.84 | 0.84 | 0.00 | 3% |
| 0.84 | 0.70 | 0.15 | 35% |
| 0.84 | 0.59 | 0.26 | 68% |
| 0.84 | 0.48 | 0.35 | 84% |
| 0.84 | 0.38 | 0.46 | 91% |
| 0.70 | 0.48 | 0.21 | 28% |
| 0.70 | 0.38 | 0.33 | 52% |
| 0.70 | 0.29 | 0.40 | 64% |

**The sizing line, printed with every comparison:** "On 20 clips, two arms must differ by about 0.35 to 0.45 in correlation with the people before this set can tell them apart; smaller gaps go unseen more often than not." So Stage 1 is a coarse sort. It can show a persona arm or a bare prompt that is far worse or far better, and it can measure spread directly (figure 1 does not depend on the people at all). It cannot rank arms that are close. The script behind this table is `stage1/sizing.py` (seed 20261203); at 200 runs its shares fall within ten points of the table's.

**What would firm it up later, not asked now:** when A11's ratings are public, its 40 clips have twelve raters on this same page. V needs no new call there: the sealed forecast is V's answers on those 40. Running R and P alone on them would cost about $15 (£12) at today's prices; every arm but V (R, P, C, E) about $36 (£28), or $48 (£39) with the second model. That is a separate ask at the opening (Stage 2). Like for like, every arm but V costs about $1.20 (£1) a clip, whichever set it runs on.

## 7. Kept apart, and limits stated now

- **The sealed answers.** No Stage 1 code or agent reads `held/`, `seal-held/` or `run/`, or decrypts a backup. Stage 1 writes to `stage1/replies/` only. `protocol/` and `called_shot/` are not edited: `tools/protocol_hash.py` must still equal `FROZEN.sha256` after every task (a test).
- **The stills** stay unasked until A11's ratings are public: eight of A6's 14 stills are among the 21 drawings in the sealed A11 forecast, under the same question.
- **A13's twelve clips.** Twelve A6 clips will also be rated in A13, on a different question. Stage 1's answers and notes on them are about ink and sameness, not motion, and Stage 1 never touches the sealed A13 answers. Even so, a model's note on one of those clips is a model's view of a clip whose forecast is sealed unread, so until A13's ratings are public: nobody, the operator and every agent included, reads a Stage 1 reply (score or note) on those twelve; the runner prints counts only; the report uses them only inside figures computed over all 20 clips and shows no per-clip score or note for them. The other eight clips' replies may be read. The twelve are listed by cell id in `stage1/a13-twelve.json`.
- **StillDrawn's repos, the rating app, the store and Prolific** are not touched. The public release is read, never written.
- **The no-forecast line holds.** The public seal says "This is the only forecast made of these studies". Stage 1 sends no A11 clip, no A11 drawing, and no A13 clip under A13's question.
- **Limits, written before any data:** 20 clips and six raters; the author is one of the six and rated on an earlier Q1 wording; the people watched video and the models see 16 stills; A6's ratings have been public for months and may be in a model's training data; the single-model arms are one Claude model (and one OpenAI model if R2 and P2 run); Ask Rally's models are unknown; one reasoning setting per vendor. One earlier contact with A6: the forecast's own smoke test sent one A6 clip, `cu-tone-3_idle_h3` (not one of the twelve), under A13's motion page, and one A6 still, `est-line-1`, under the drawing question, and both replies were read in full; no setting here or there was chosen from them.

## 8. Money and the order of sends

- **The stop:** £40 for the whole stage, smoke test included, applied as **$50** at a fixed 1.25 dollars to the pound. Ask Rally's $20 month, if bought, counts against it from the moment it is bought. The forecast's own spend is not counted against this stop.
- **Key limits:** each vendor key also stays within its limit (`stage1/settings-stage1.json`), counting the forecast's spend on that key.
- **The money rule** (the forecast's protocol §4.6, with this stage's stop): every send is priced first as if each reply ran to its cap, and is not sent if that price, plus what is already spent, plus the price of sends still in flight, would pass the stop or the vendor's key limit. Real costs are recorded after each batch in `stage1/spend.json`.
- **Order:** smoke; V pass 1; V pass 2; R; P; C; E's probe; E; R2; P2. The runner refuses a step until every earlier one is complete, or recorded as skipped with its reason (only E, R2 and P2 can be skipped: E when it could not be run as specified, R2 and P2 when Ask Rally's month is bought). So a short budget cuts from the end.
- **Cut order if money runs short:** P2, R2, E's agents from six to three, C's second pass. **Never cut:** V with three vendors, R and P on one model.
- **E's line:** if its two probe calls price its 120 calls above $12, it runs with three agents (`illustrator`, `editor`, `casual_viewer`) and says so.

## 9. The freeze

After the smoke test and before the first paid call on an A6 clip, this text, the eight wrapper files, `stage1/settings-stage1.json`, `stage1/images.json`, `stage1/a13-twelve.json`, the EDSL pin and saved prompts, and every `stage1/*.py` are listed with their sha256 in `stage1/MANIFEST.sha256`; the sha256 of that list goes into `stage1/FROZEN.sha256`. An expert reads the frozen pack against the plan, from the files, before any A6 call. Nothing listed changes afterwards; a change means a new freeze and a new read, and is reported.

**Frozen twice, both times before any call on an A6 clip.** The first freeze's read (3 Dec 2026) found that two of §4.2's three save conditions rise with any added variation, that Ask Rally's web route would put its answers on the twelve clips in front of a person, and that §4.7's reading claimed taste for what any clip-tracking model gives. The operator ruled the fixes now in §4.2, §4.6 and §4.7; with one-line corrections in §4.5, §5 and §7 and a fix to a test that had written into the reply folder, they were made and the stage frozen again. No text, setting or image sent to a model changed.
