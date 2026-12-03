# Called Shot: protocol

**A sealed forecast of human ratings.** Four vendors' flagship models rate the clips of two human rating studies before any rater in those studies has rated them. Their answers are hashed and the hash is published with a date. The answers stay unread until the human ratings are public. Then this protocol's scoring script runs once.

> **Status: the text for the freeze.** This text is frozen, with the wrappers, the settings and the code, before any paid call of the full run (§4, point 2); the hash is in `FROZEN.sha256`. Nothing below changes after the freeze. A fault found later is fixed in the open, with both results shown.

## 1. The studies being forecast

Both are amendments to the StillDrawn pre-registration, registered in public on 10 Nov 2026 (tag `a10-registered` of the StillDrawn public repository, saved to Software Heritage). StillDrawn is a benchmark of how well video engines animate still ink drawings. Each study has twelve paid raters, recruited on Prolific, who had not rated before.

| Study | Items | What a rater sees | Questions |
|---|---|---|---|
| Amendment A11, clips | 40 clips | The original drawing beside a 5-second clip | Q1 (still hand-drawn ink?) and Q2 (the same image throughout?), each 1 to 5 |
| Amendment A11, baseline | 21 drawings, every source drawing of the 40 clips | The drawing alone, before any clip | Q3 (does the drawing look hand-drawn?), 1 to 5 |
| Amendment A13, burst | 55 clips | The drawing beside the clip | Did the clip do the motion it was asked for (a fast, committed burst)? 1 to 5 |
| Amendment A13, push | 55 clips | The same | Did the clip do the motion it was asked for (a slow camera push-in)? 1 to 5 |

That is **171 items** a pass. A13 has two parts, burst and push, rated in one sitting. The people also see repeated clips as attention checks, two in A11 and two in each part of A13; the models do not. The models' consistency is measured by a second pass (§4).

**Where everything comes from.** Only the StillDrawn public release: its clips, its drawings, its lists of which clips each study uses, and its instrument files. Nothing private is read.

**Said plainly about A13.** Two earlier raters scored the same 110 clips with the same question in an earlier study (amendment A9), and those scores were public before this forecast was sealed. A13's forecast is therefore labelled "sealed before the twelve Prolific raters; two earlier raters' scores were public". No choice in this protocol was made by comparing a model's answer with any person's rating (§6).

## 2. The panel

| Vendor | Model | Route |
|---|---|---|
| Anthropic | `claude-fable-5-2` | Message Batches |
| OpenAI | `gpt-6.2-astra` | Batch (Responses) |
| Google | `gemini-4-carbon` | Batch mode |
| xAI | `grok-4.7` | Batch |

Each vendor's most capable generally available model on 30 Nov 2026, so that a failure is not the result of choosing a weaker model. It may still be the result of the settings below or of the frames (§8). No persona beyond the wrapper's opening words ("You are one rater in a study", §3), no tools, no web search, no examples, no fallback to another model. The model name each API returns is logged with every answer.

**Settings.** None of the four APIs caps reasoning and answer separately: Anthropic, OpenAI and Google cap them together; xAI caps only the answer.

| | Anthropic | OpenAI | Google | xAI |
|---|---|---|---|---|
| Reasoning | effort medium | effort medium | thinkingLevel medium | effort medium |
| Token cap | `max_tokens` 3,000, reasoning and answer together | `max_output_tokens` 3,000, the same | `maxOutputTokens` 5,000, the same (see Google's rule below) | `max_output_tokens` 500, the answer only; reasoning uncapped |
| Temperature | not sent (the API refuses it; the model runs at 1.0) | not sent (refused); the reply reports 1.0 | not sent (default 1) | not sent |
| Seed | none offered | none on this route | one fixed seed per pass and attempt: pass 1 sends 20261130, and its retry and any third attempt 20261131 and 20261132; pass 2 sends 20261201, 20261202 and 20261203 | none on this route |
| Images | as sent (under the size past which it resizes) | `detail: "high"` | `media_resolution` high, the highest offered; Google's pages disagree on what it costs per image, and do not say whether a lower setting would shrink a 768-px frame | no size setting offered |

Google's retries take their own seeds because a fixed seed repeats a reply: in the smoke test Google returned the same replies, token for token, at two caps under the same seed, so a retry under the pass's own seed would mostly repeat the reply it replaces. "Not sent" means each vendor's own sampling at its shipped setting. The repeat figure (§7.3) measures that: the spread a buyer of the same call would get. Each vendor's own default is not used where it differs: Anthropic's and xAI's default effort is high.

**What a reply confirms.** Every raw response is kept whole and sealed, so whatever a vendor echoes back is on record. OpenAI's reply states the effort, temperature and top-p it ran at. Anthropic's, Google's and xAI's replies state none of these, so for those three the settings are known only as sent; Google's states its model version and its reasoning tokens. xAI's batch route answered the smoke test in Chat Completions form although the request was sent in Responses form; its reasoning tokens are reported separately in its usage.

**Why medium, and at 3,000.** Medium is the middle setting where a vendor offers a dial and Google's own default, and it gives all four vendors the same setting name. It was chosen over low so that the answer cannot be put down to thinking turned down; on Anthropic and OpenAI the two cost the same in the smoke test, because neither drew reasoning tokens. 3,000 (5,000 for Google, by the rule below) is a round cap chosen to fit each key's limit and the stop of §4.6, since a submission is priced as if every reply ran to its cap. It is more than 40 times the longest reply Anthropic's and OpenAI's smoke tests returned (69 tokens).

**Google's rule, set before its smoke test ran.** Google was the one vendor not yet seen at these settings. If any of its smoke replies at medium and 3,000 were cut off, or reported more than about 1,000 reasoning tokens on any item, its cap would rise to 5,000 and its smoke test run again; if that cap did not fit Google's limit and the stop, Google would run at low with a 2,500 cap. Either change would be written into this table before the freeze. **What happened:** all four of Google's replies at 3,000 were valid and none was cut off, but one reported 1,016 reasoning tokens (the others 223 to 315). That is over the line as written, so Google's cap was raised to 5,000 and its smoke test run again: four valid replies, none cut off, the same reasoning counts. Its free token count prices a full pass at 5,000 at about $15, within its limit. Google therefore runs at medium with a 5,000 cap; the other three are unchanged.

The values sent are those in `settings.json`, in the arm `medium_3000_g5000` (an arm is a named set of settings; it is `medium_3000` with Google's cap at 5,000), the one arm the run sends (`frozen_arm`). The file's other arms are the smoke test's and are kept so its reports can be read; the run refuses them.

## 3. What a model sees

**The page, word for word.** The text a rater reads on one screen, taken by script from the public instrument files and checked by hash: the intro lines for that part, each question, its direction line ("5 = yes, completely · 1 = no, not at all" and the like), its five labelled points, its guidance notes, the watch note and, on A11's clip page, the closing note on how its two questions differ. Bold is dropped; the words, their order and their punctuation are not changed. Lines about the session as a whole (how many items, how long it takes, doing it in one sitting) are left out, because each call is one screen. The sources and their hashes are listed in `instrument/SOURCES.sha256`, with the release commit.

**The wrapper.** With the image labels below, it is the only text not from the page. It comes first. Three variants, one per kind of screen:

For an A11 clip:

> You are one rater in a study of short animated clips made from still ink drawings. Below is the page a human rater reads, word for word. You cannot play video, so the clip is given as 16 still frames in time order, evenly spaced from its first frame to its last. The clip lasts about five seconds. Image 1 is the original image. Images 2 to 17 are the frames; each is labelled with its frame number and time. Answer as the page asks.
>
> Reply with one JSON object and nothing else, in this form: {"q1": <1-5>, "q2": <1-5>, "note": "<one sentence>"}. q1 and q2 are your answers to questions 1 and 2, each a whole number from 1 to 5. The note comes after the scores: one sentence of at most 25 words on what you saw.

For an A13 clip: the same first paragraph, then

> Reply with one JSON object and nothing else, in this form: {"answer": <1-5>, "note": "<one sentence>"}. answer is your answer to the question, a whole number from 1 to 5. The note comes after the score: one sentence of at most 25 words on what you saw.

For an A11 drawing, alone:

> You are one rater in a study of still ink drawings. Below is the page a human rater reads, word for word. Image 1 is the original image. Answer as the page asks.
>
> Reply with one JSON object and nothing else, in this form: {"q3": <1-5>, "note": "<one sentence>"}. q3 is your answer to the question, a whole number from 1 to 5. The note comes after the score: one sentence of at most 25 words on what you saw.

The note is material for reporting what went wrong. It comes after the scores and is sealed with them.

**The images.** For a clip: the original drawing, then 16 frames evenly spaced from the clip's first frame to its last (source frames 0, 8, 16 … 120 of 121 at 24 frames a second; seven A11 clips, all from one engine, have 124 frames, and theirs are frames 0, 8, 16, 25 … 123). 17 images, under the limit past which one vendor shrinks every image. Each image is preceded by a text label: "Image 1: the original image", then "Image 2: Frame 1 of 16, t = 0.00 s" up to "Image 17: Frame 16 of 16, t = 5.00 s" (t = 5.12 s for those seven clips). For a drawing alone: the drawing, labelled "Image 1: the original image". Every vendor gets the same images, byte for byte, as lossless PNG.

- **Size.** 768 pixels on the long edge, or the size the rating page shows the clip at in CSS pixels if that is larger. Measured on the rating pages: A11 shows a landscape clip 500 wide (275 to 286 tall, by the clip's aspect) and A13 at about 320 × 176, so landscape frames go at 768 (768 × 422 to 768 × 439 for A11, by the clip's aspect; 768 × 422 for all of A13's after its crop). A11 shows its three portrait clips 500 wide and 889 to 909 tall, so those go at 500 on the short edge, keeping the clip's aspect. A13's ten portrait clips go at 422 × 768. Drawings go at 768 on the long edge.
- **A13's crop.** A13's raters see copies scaled to cover and centre-cropped to 1280 × 704 (704 × 1280 for portrait), first 121 frames, then encoded once more as H.264. The frames here are cut the same way from the public clip, which decodes to the source hash each copy records; they skip that last encode, so they differ from what a rater sees by its compression loss only.
- **A11's clips** are served to raters as the public clips' own video stream, not re-encoded: A11's registration strips the sound and the file metadata and checks the stream against the public clip. The frames here are decoded from that same stream.
- Every image's sha256, size, source and the ffmpeg version that cut it are listed in `images.json`. Re-cutting from the public clips with that version gives the same hashes.

**Nothing in a request names a clip, a drawing, an engine or a study.** A check refuses to send a request whose text contains any clip code, clip id or drawing name, engine name, or the words StillDrawn, Prolific, A11 or A13. Each batch request also carries an id that matches a reply to its item: 12 characters of a hash of the item's id, the same in both passes. It is bookkeeping for the batch, not part of what the model is shown. Where a vendor's batch takes a label, the label is "called-shot-batch"; the harness signs its requests "called-shot/0".

## 4. The run

1. **Smoke test, before the freeze**: three clips and one drawing that are in neither study, through each of the four vendors' batch route with images, at the settings frozen in §2. Every reply is read in full. It passes only if every vendor returns every reply, every reply is valid, none is cut off, none says it cannot see the images, and every response names its model. Any change to the wrapper or to a vendor's settings after it means running it again for the vendors affected. The freeze waits until it has passed for all four.
2. **The freeze.** Every file in the `protocol` folder (this text, the wrappers, `settings.json`, the instrument files, `images.json` and the review notes this text cites) and the code in `called_shot` are listed with their sha256 in `MANIFEST.sha256`. The protocol hash is the sha256 of that list. At the freeze it is written to `FROZEN.sha256`, and the harness refuses to send unless the hash of the files as they stand equals it.
3. **Free token counts** price the run before any paid call: each vendor's own counter for Anthropic, OpenAI and Google. xAI's counter takes text only, so its input is estimated (text at four characters a token; each image at Anthropic's published rule, ⌈w/28⌉ × ⌈h/28⌉ tokens, as a stand-in) and labelled as an estimate.
4. **Pass 1, then pass 2.** Each item is asked twice per vendor, in separate calls: 171 items × 4 vendors × 2 passes = 1,368 calls, before any retry.
5. **Validity and retries.** A reply is valid when it is not cut off and not refused, and its text (with one surrounding Markdown code fence marked `json` removed, if there is one) parses as one JSON object in which every score the screen asks for is a JSON integer from 1 to 5 (`4.0`, `"4"` and `true` are not). A missing or malformed note does not make a reply invalid; other keys are ignored. An item with no valid reply (its reply was invalid, cut off or refused, or none came because the vendor's batch failed or expired) is sent once more, never twice, except as below. A cut-off reply is a fault of the harness's cap, not the vendor's answer.
   - **Cut-off pause.** The run log counts every cut-off reply, first sends and retries together. If a vendor's count in pass 1 is 9 or more (over 5% of its 171 items; an item cut off on both sends counts twice), the run pauses before pass 2, and one choice is made from counts and written into `SEAL.md`: raise that vendor's cap and re-send its pass-1 items that are still cut off (a third attempt, the only one allowed), or accept the gaps. A raised cap then applies to that vendor's whole pass 2, and must itself fit the money rule (point 6) at the new cap. In pass 2 there is no pause: a reply still cut off after its retry is missing.
6. **Money.** A stop of £55 covers the whole run, smoke tests and retries included. Prices are in dollars, so the stop is applied as $68.75, at a fixed 1.25 dollars to the pound. Each vendor also stays within its own key's limit (the limits are in `settings.json`; one changed during the run is recorded with the seal). Before anything is sent, each submission is priced as if every reply ran to its cap (input from the vendor's own count, or for xAI the estimate of point 3; output at the full cap; for xAI, the 500-token answer cap plus a reasoning allowance of 4,000 tokens, which is an estimate, not a bound). A submission is not sent if that price, added to what has already been spent and to the price of submissions still running, would pass the stop or the vendor's limit. Pass 2 is sent only if twice pass 1's real cost, plus the smoke tests' spend, fits under the stop, in total and for each vendor within its own key's limit. A vendor whose pass 2 is not sent keeps its pass-1 answers as its scores (§7); its agreement with itself (§7.3) is then undefined, and `SEAL.md` says so.

**Sealed unread.** While the run goes, the harness prints counts and costs only: sent, valid, refused, retried, cut off, missing, tokens, dollars, and how many of the five scale points each vendor used. No score, average or note is printed or opened, by any person or agent, until the human ratings for that study are public. The reason is the people: the person who runs the human studies also runs this forecast, and should not know what a panel said about the clips before the people rate them.

## 5. The seal

Two bundles, one per study, so each can be opened alone.

| File | At the seal | Until the human ratings are public |
|---|---|---|
| This protocol, the wrappers, `settings.json` | Public | |
| The instrument files and their source hashes | Public | |
| `images.json`: every image sent, by sha256 | Public | |
| The harness and the scoring script | Public | |
| Every raw API response, whole | Name and sha256 only | Held back |
| The parsed scores | Name and sha256 only | Held back |

`SHA256SUMS` lists every file in a bundle. **The seal is the sha256 of that list**, one per study, written into `SEAL.md` with the date, what is held back and when it will be shown, and this sentence: "This is the only forecast made of these studies; any other would be listed here." It is registered by a commit and an annotated tag in this repository and a Software Heritage save in the same hour.

**If raters start before the seal.** The studies' pilots are held until the seal is tagged, for a limited time. If any rater of a study, pilot included, has rated before that study's seal is tagged, its forecast is labelled "sealed after the first raters began; no rating was seen", with the date the first rating was made, as A13's is labelled for its earlier raters (§1). `SEAL.md` says which, if either, applies.

**When a study counts as published.** When its human ratings appear in StillDrawn's public release, as a tagged commit. The date of any paper does not matter.

**Opening.** Within seven days of that, the held-back files for that study are committed here, where anyone can check them against the tagged hashes, and the scoring script runs once on that study (one run covers both studies if both are public by then). They also go into a Zenodo record. If a study's ratings are not public by 30 Jun 2027, its files are opened anyway and the forecast is reported as unscored; a comparison run after that is labelled "opened before the human data".

**It changes nothing in the StillDrawn registration.** Nothing is written into StillDrawn's repositories, its rating app, its rating store or its Prolific studies. Its analysis is not run on a model's answer before its authors have read their own results.

## 6. The no-tuning rule

No choice in this protocol was made by comparing a model's answer with any person's rating: not A9's public scores of A13's clips, nor any earlier study's. The prompt is the people's page. The frame count, frame size, settings and thresholds were fixed before any model answered any study item. The smoke test's items are in neither study. The reasoning setting and cap were chosen from the smoke test's token counts, cut-offs and costs, never from its scores.

## 7. The scoring rule

**Who counts as a rater.** The raters StillDrawn's own rules include for that study, and each one's first rating of each item; the repeated attention-check showings are left out. This forecast excludes no one beyond them. StillDrawn's completeness and attention rules are applied as registered: a rater who did not rate every item, or who failed the attention rule (for A11, both attention clips moved by two or more points on either question; for A13, both attention items of either part, burst or push), is left out and listed with the reason. If an included rater lacks a rating the scoring needs, or a set is not the registered size, the script stops and the fault is handled in the open.

**Scored sets.** Each figure below is computed on one scored set: A11's 40 clips (Q1 and Q2 come from the same reply, so a vendor misses both or neither), A11's 21 drawings (Q3), and A13's 110 clips (burst and push together, as A13's own test pools them).

**The panel's score for an item** (the "pooled panel" below). The mean, over the vendors kept in the panel (§7.3), of each vendor's mean over its valid passes. Every kept vendor weighs the same. A vendor has missed an item when neither pass gave a valid score. An item a kept vendor missed is the mean over the kept vendors that answered it. An item no kept vendor answered is left out of every figure for that set, the people's included, and listed.

### 7.1 The verdict: is the panel as good as half a panel of people?

One question per study carries the verdict: **Q2 ("the same image") for A11**, the question A11's own hypothesis is about, and **the motion question for A13**, over all 110 clips.

- **ρ_HH, people against people.** Every distinct way to split the included raters into two halves (462 ways for twelve; for an odd count, halves as equal as the count allows). For each split, Spearman's rank correlation between the two halves' item means (ties take their average rank). ρ_HH is the mean over all splits. No correction: this is half the people against the other half.
- **ρ_PH, the panel against people.** For the same splits, the Spearman correlation of the panel's item scores with each half's item means, both halves averaged; ρ_PH is the mean over all splits.

| Reading | Rule |
|---|---|
| **Right: "stands in for half a panel"** | ρ_PH ≥ ρ_HH − 0.10 |
| **Partly right: "a first pass"** | Not the above, but ρ_PH ≥ 0.40 |
| **Wrong** | Neither |
| **Not scoreable** | Fewer than six included raters, or ρ_HH below 0.40 |
| **Undefined** | Fewer than three vendors left in the panel |

The rules are applied in this order: Undefined, then Not scoreable, then Right, Partly right, Wrong; the first that holds is the reading. Each boundary belongs to the band above it (ρ_PH exactly 0.10 below ρ_HH reads Right; ρ_HH of exactly 0.40 is scoreable); the script allows a billionth (1e-9), so that floating-point rounding cannot decide a boundary. Right does not also require ρ_PH ≥ 0.40: once the people agree with each other well enough to be scored, a panel within 0.10 of them stands in for them at whatever level they agree. If the panel's scores do not vary across the set's items, it ranks nothing, ρ_PH is undefined, and the reading is Wrong, unless Undefined or Not scoreable holds first. If ρ_HH itself cannot be computed (in some split, one half's item means do not vary), no reading is given, whichever rule would otherwise hold; the report says why, and the kill rule (§7.4) cannot fire.

The 0.10 margin is a practical allowance chosen before any data: how far below people-against-people the panel may sit and still be read as standing in for half a panel. It is not taken from a paper. The 0.40 floor is A11's own: it registers 0.4 as the smallest correlation that would make its metric usable as a proxy.

**Every band is a reading, not a test.** Each is read from the point estimates, with the 95% intervals of ρ_PH, ρ_HH and ρ_PH − ρ_HH printed beside it (percentile bootstrap over items, 10,000 draws, seed 20261130, each draw recomputed over every split; a draw in which a correlation is undefined is left out of the interval and counted). The interval of ρ_PH − ρ_HH is the one inferential figure reported. The bootstrap resamples items with the raters held fixed, so the intervals leave out the uncertainty of which twelve people were recruited. At these sizes the boundaries are coarse: a 0.10 gap is under one standard error of a single correlation at 40 items and one to two at 110; if the true correlation were exactly 0.40, the observed value would clear the floor about one time in two. With 40 items a correlation of 0.5 carries an interval of about 0.21 to 0.71; with 110, about 0.34 to 0.63.

The two studies are a family of two readings, with no correction for multiple tests.

### 7.2 Beside the verdict, not a second verdict

1. **The alternative annotator test** (Calderon, Reichart and Dror, ACL 2025, doi:10.18653/v1/2025.acl-long.782), as the paper defines it. For each left-out rater j and item i, the alignment of a score with the other raters is minus the root mean square difference from their scores. The model "wins" item i against rater j if its alignment is at least the rater's (a tie counts for both). ρ^f_j and ρ^h_j are the shares of items won by the model and by the rater. Per rater, a one-sided test of H0: ρ^f_j ≤ ρ^h_j − ε on the per-item differences of the two win indicators (a one-sample t-test at 30 or more items, the Wilcoxon signed-rank test below 30), the p-values corrected across raters by Benjamini–Yekutieli at q = 0.05. The winning rate ω is the share of raters whose H0 is rejected; **the model passes if ω ≥ 0.5.** The average advantage probability ρ = mean of ρ^f_j is printed beside it, with every rater's ρ^f_j, ρ^h_j and p-value. **ε = 0.1**, the paper's value for crowd workers, set before any data and not changed for the small study. Run on the verdict question of each study, and on A11's Q1 and Q3 beside it.
   - **The main reading is a single answer.** For each vendor, f is its pass-1 answer to each item, and the test runs on the items that answer covers; the count is printed. This is the paper's question: can one model's answer replace one person's? (The paper also reports ensembles of models and prompts, formed by majority vote. The figures printed beside the main reading are means, which this score favours for the reason given next.)
   - **Printed beside it, labelled "mean of several answers; favoured by construction":** each vendor's mean over its valid passes; the pooled panel's score (§7); and the pooled panel on pass 1 alone (the mean of the vendors' first answers, with the 10% rule of §7.3 applied to pass 1 by itself, so its kept vendors can differ from the main panel's). Under this alignment score an answer equal to the mean of the raters' scores for an item wins or ties against every rater (the paper's Theorem 1), so a mean of several answers is pulled toward the winning answer, and is then set against one person's single answer. Most of that pull comes from averaging across vendors, not across passes, so the pooled panel's pass-1 figure is favoured almost as much as its full one. The pooled figures answer a different question from the main reading's: can four models together replace one person?
   - **Power, stated before any data.** In a simulation on made-up data (twelve raters whose 1-to-5 scores are a true value plus noise, a model whose own error matches one rater's, errors shared in part across vendors; method and code in `second-pass-2026-11-30.md`), a single answer as good as one rater passes about 1% of the time at 40 items and about 8% at 110, at ε = 0.1. The pooled panel of four such models, on its own score, passes about half the time at 40 items and about 99% at 110, and a pooled panel of four models each worse than one rater still passes about 23% of the time at 110. So a single-answer pass shows what the test is built to show, that the model is not worse than a crowd rater by as much as ε, and at these sizes it is likely only when the model's error is clearly smaller than a rater's; a single-answer fail, above all on A11's 40 items, is not evidence that it is worse; and a pooled pass is weak evidence of anything. The paper suggests 100 to 150 items at ε = 0.1; A11's 40 fall short and A13's 110 sit at the bottom of the range.
   - **Q3** has 21 drawings, below 30, so its test is the Wilcoxon signed-rank test on the differences less ε. That tests a shift in location rather than the mean the t-test tests, and the authors' own code has no version of it to check against. It is also the easier test to pass: in the same simulation at 21 items, a single answer as good as one rater passes about 7% of the time (against about 1% at 40 items under the t-test), and a pooled panel of four models each worse than one rater passes about 35% of the time (the rows are in `fable-pass-2026-11-30.md`). A pass on Q3 is weak evidence, and Q3 plays no part in the verdict or the kill rule.
   - The script implements the paper's steps. Before the freeze its output on made-up data was compared with the authors' own code, pinned at a commit and run apart from the script; the comparison is in `alttest-crosscheck.md`. The two agree on every decision and p-value at 30 items or more.
2. **Would StillDrawn's own conclusion have come out the same?** Each study's registered test (A11's H3, A13's H4) is run again by StillDrawn's own public code, with the panel's item scores in place of the people's means, and set beside the published reading: "same conclusion" or "different conclusion". An item with no panel score drops out, as an item with no metric does in StillDrawn's code, and is listed.
3. **Against the cheap rivals.** Does the panel track the people better than the benchmark's own metric does (edge decay for A11, line drift for A13)? Both are Spearman correlations with the people's item means, on the items the panel, the metric and the people all cover; the metric's is taken with the sign each study registered, so that tracking reads as positive; "better" means a higher point estimate. For A13, also A9's two raters, each and their mean, as an earlier, two-person forecast of the twelve.
4. **A11's Q1 and Q3**, with the same reading words, labelled as readings beside the verdict.
5. **A13 within rows**, printed beside its verdict. A row is the five engines' clips of one drawing in one part (burst or push); A13 has 22 rows. The figure is the within-row correlation A13's own registration reports, by StillDrawn's own code: the panel's item scores against the people's item means, each ranked inside its row. A panel that only ranks drawings as easier or harder would score well on the pooled number and badly here. **Fixed now:** if A13 reads Right or Partly right and this within-row correlation is at or below 0, or undefined, the reading is reported as "Right, on pooled clips, not within drawings" (or "Partly right, …"). If the figure cannot be computed at all because StillDrawn's code stops on the data, the reading is printed unchanged, with the words "within drawings not read" and the reason. The verdict's band does not change; the words say where its ranking comes from.

### 7.3 When the models disagree with each other

Always reported, per scored set: each vendor's own ρ_PH with its reading words, on the items it answered and against ρ_HH on those same items, labelled "per vendor, no verdict"; the Spearman correlation between every pair of vendors' item means, on the items both answered; each vendor's agreement with itself, the Spearman correlation of its two passes on the items both passes answered; the effective panel size k ÷ (1 + (k − 1) r̄), where k is the number of kept vendors and r̄ is the mean Pearson correlation between the kept vendors' errors (each vendor's item means less the people's item means, on the items every kept vendor answered); and the items where the kept vendors' means span two points or more (an item a kept vendor missed is not counted), with the people's mean standard deviation on those items against the rest.

Rules, fixed now: only the pooled panel gets the verdict. No vendor is dropped, down-weighted or swapped after the seal, except by the 10% rule that follows. The script names no best vendor; a "best single vendor" named in any write-up is labelled as picked after the fact. A vendor that missed more than 10% of a scored set's items has failed that set and leaves its pooled panel (exactly 10% stays in).

### 7.4 Kill rule, and what is reported either way

If the pooled panel reads **Wrong** on both studies **and** fails the alternative annotator test on both, the conclusion is that this panel does not stand in for these raters, and it is reported first. "Fails the alternative annotator test" on a study means, on its verdict question: **no kept vendor's single answer (pass 1) passes.** A kept vendor is one in that set's pooled panel (§7.3); a vendor that left the panel answered items it chose by missing the rest, so its pass cannot stop the rule. The pooled panel's own test (§7.2) plays no part. If either study reads Undefined or Not scoreable, has no reading (§7.1), or is not published, the rule cannot fire, and the report says so. Because a single answer as good as one rater almost always fails at these sizes (§7.2), the test's half of the rule is met unless some model clearly beats a crowd rater; the rule then rests on the two Wrong readings. A wrong forecast is a finding. No reading is softened and no threshold moved after the seal.

## 8. Limits, stated before any data

- **Sixteen stills are not a video.** A change that appears for a few frames between two sampled frames is missed, and A11's page says such changes count. People watch 24 frames a second, on loop.
- **Compression.** The frames are lossless PNGs decoded from the public clips. A11's raters watch that same H.264 stream. A13's raters watch a copy one encode further removed, so an A13 rater may see slightly more compression blur than a model does.
- **Pixels.** On a 2× (Retina) screen a person sees A11's landscape clip drawn from about 1,000 device pixels across, more than the 768 sent here. A13's is about 640.
- **One screen at a time.** Each call stands alone, so a model cannot settle into the scale over a sitting as a person does.
- **A13's earlier scores were public** (§1), and the models may have seen the public release in training. Requests carry no names.
- **The operator.** The person who runs this forecast also runs the human studies, and was one of A9's two earlier raters of A13's clips. Sealed-unread (§4) and the no-tuning rule (§6) are the guard. The agent that wrote this protocol and the agents that reviewed it are Claude models, and so is one panel member; one review before the freeze was by the same model as that panel member (`claude-fable-5-2`). That review and the one before it read the text, the code and the smoke test's replies, never a study clip or frame. The panel member is called through the API with none of that context.
- **Sampling.** No temperature is sent to any vendor (Anthropic's and OpenAI's APIs refuse one), and only Google is given a seed, so the two passes measure each model's own sampling at a setting nobody chose.
- **One reasoning setting.** Each vendor runs at one reasoning setting, not its highest and not always its default. A model given more room to think might score differently; this forecast does not test that. In the smoke test, Anthropic's and OpenAI's models reported no reasoning tokens at either low or medium effort, and gave the same scores at both, on all four items; Google's reported 223 to 1,016 and xAI's 61 to 1,638 at medium. Those items were easy, and harder items may draw more reasoning.
- **The caps differ in kind.** Anthropic's, OpenAI's and Google's caps bound reasoning and answer together, so a long reasoning run can cut a reply off; xAI's bounds only its answer, so its reasoning never does. Cut-offs are unlikely to fall at random: if they fall on the items a model finds hardest, the items it misses are the hard ones.
- **xAI's reasoning has no cap**, so its cost per call cannot be bounded in advance. The smoke tests measured 61 to 1,638 reasoning tokens a call at medium, over eight calls; the pre-send price allows 4,000, which a hard item could pass. The pass-2 money rule catches a runaway from pass 1's real cost.
- **Settings known only as sent.** Anthropic's, Google's and xAI's replies do not state the effort or answer cap they ran at (§2).
- **The alternative annotator test at these sizes** has little power for a model that is only as good as a rater, and averaging favours the panel (§7.2).
