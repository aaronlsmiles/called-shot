# Called Shot: telling a model who to be

*Essay, 13 December 2026. Every number here comes from Stage 1's report, on 20 clips rated by six people, one benchmark of silent five-second ink clips. The full account is [`stage1/WRITE-UP.md`](stage1/WRITE-UP.md). The sealed forecast in [`A11/`](A11/SEAL.md) and [`A13/`](A13/SEAL.md) has not been opened.*

**In plain words.** We asked AI models to score 20 short animated clips that six people had already scored, to see how close the models come. We asked in several ways: four big companies' models together; one model asked six times; the same model told to act as six kinds of viewer (an illustrator, an animator, a video editor and so on); a bare question with no instructions; and an off-the-shelf tool. The models put the clips in much the same order as the people did on one question, whether the picture stays the same; on the other, whether it still looks hand-drawn, they matched the people less well. But telling a model "you are an illustrator" made no difference this small test could see. On 17 of the 20 clips, the model gave the same score six times, whichever viewer it was told to be. So on this small set, giving a model a character to play didn't make it rate more like a mix of real people. The test is small, so the honest wording is "not shown at this size", not "this never works".

## What it explores

By 3 December 2026, the flagship models of four vendors had rated the clips of two human rating studies that had not yet run. Their answers were sealed in this repository unread: every file hashed, the repository tagged, and an archived copy saved by Software Heritage within the hour. When the people's ratings are public, the answers are opened and scored once, against a rule written before any answer existed. That is the called shot.

The forecast cannot answer two questions before it opens. Does the panel's frozen page work on clips whose ratings already exist? And does a popular fix for a known weakness work? Models agree with each other far more than people do, so a common move is to tell one model who to be and ask it several times.

Stage 1 asked both on 20 clips from an earlier StillDrawn study, rated by six people, one of them me. It is a rehearsal on other clips, not the forecast. Like the forecast, it was frozen and hashed before the first call on a study clip. Anthropic's Claude Fable 5.2 rated every clip six times as itself, and six times as six kinds of viewer. Each persona was one sentence: "You are an illustrator who draws in pen and ink." "You are an animator who works frame by frame." "You are a video editor who checks footage for continuity." "You are an art teacher who marks students' drawings." "You read a lot of comics and manga and have never drawn them." "You have no training in art or film and watch a lot of short online video." The same pair ran on OpenAI's GPT-6.2 Astra. Beside them ran a cold prompt with no page, EDSL, an open-source persona library, as a buyer gets it, and each person's taste fitted as weights.

## Failures first

Ask Rally, an off-the-shelf persona panel product, could not be run. Its app was down for maintenance on every check from 3 to 12 December, past a deadline set before any message, so nothing was bought or sent. The people's page showed no gain over the cold prompt: on the verdict question, 0.856 against 0.857 in correlation with the people, "no difference this set can show". And the persona route ends on both models.

## Why it matters

Persona answers matched repeat answers in spread and in ranking. On the verdict question ("Apart from the movement itself, is this the same original image throughout?"), Fable's six answers were identical on 17 of the 20 clips, whether it was asked again or asked as six people. The mean spread of six answers per clip was 0.067 both ways; the six people's was 0.966. The two six-answer means ranked the 20 clips identically. GPT-6.2 Astra read the same way, with all six answers identical on 80 to 85% of clips. EDSL's six agents did no better (0.848 against 0.856, "no difference this set can show").

The persona sentence did reach the model. That is checked from what was sent, not from any reply: every one of Fable's persona calls carried 13 to 19 more input tokens per clip than a plain repeat, each persona by the length of its sentence. So the match is the model's behaviour, not a delivery fault.

The reason is simple. A persona can only move answers that move, and these barely did. The test has a reach, too: it misses a persona that follows a person by less than about a third of that person's departure from the crowd. So the reading is "not shown at this size", never "personas carry nothing".

The four-vendor panel, on the same 20 clips, read **Right** on the verdict question. It agreed with the people (ρ 0.841) about as well as they agree with each other (0.794), a difference of +0.047 [−0.071, 0.158]. On the other question ("Does this clip still look like a hand-drawn black-and-white ink picture, all the way through?") it read Right with six raters (0.579 against 0.675) and Partly right with the five recruited raters alone. The four vendors also erred together: on the verdict question the panel counted as 1.87 independent raters out of 4. This is a rehearsal on other clips. It is not the forecast's result, and nothing here predicts it.

On 20 clips, two arms must differ by about 0.35 to 0.45 in correlation with the people before this set can tell them apart; smaller gaps go unseen more often than not.

## What it suggests

First, **measure the spread before buying a persona.** Ask the same model the same question six times. If its answers don't move, a persona sentence has nothing to move, and a panel of personas is one rater with six names. Here that check cost $3.09, and it settles the question before any persona design starts.

Second, **seal the forecast when you rate with models.** Agreement with people is easy to quote and hard to trust, because the people's ratings may already be in a model's training data. This rehearsal has exactly that weakness: its six people's ratings have been public for months. Ratings that don't exist yet can't be in any model, so the forecast was made before either study's raters had rated a clip, then hashed, tagged and archived. It cost $40.42 to make, its smoke tests included, and nothing to seal. Anyone can check that the answers have not changed.

Third, **let the plan say what would end an idea, and then let it.** The rule that ended the persona route was written, simulated and frozen before any call. When it fired, no persona arm was added to the forecast's opening, and that is the whole of the decision.

## Limits

20 clips and six raters, and I am one of the six (on an earlier wording of the hand-drawn question). The people watched video; the models saw 16 stills. The six people's ratings have been public for months and may be in a model's training data. The persona arms are one Claude model and one OpenAI model, at one reasoning setting each. The analysis script was fixed once after the replies were in, by one line, and the fix changes no figure on any input the old script could read; the write-up quotes the two frozen sentences it departs from. Claude ran this stage and drafted this essay, and one panel member is a Claude model. No reply has been read by anyone, and nothing here scores a single clip.

## What happens next

The forecast opens within seven days of each study's human ratings appearing in StillDrawn's public release, or on 30 June 2027 if they have not. Its scoring script runs once. A firmer rehearsal of these arms, on the first study's 40 clips with twelve raters, is a separate decision at the opening.
