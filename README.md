# Called Shot

**A sealed forecast of human ratings.** Four vendors' flagship models (Anthropic's claude-fable-5-2, OpenAI's gpt-6.2-astra, Google's gemini-4-carbon and xAI's grok-4.7) rated the clips of two upcoming human rating studies, amendments A11 and A13 of the StillDrawn pre-registration, before any rater in those studies had rated them (A13's clips were scored earlier by two raters in another study, amendment A9; its `SEAL.md` carries that label). Each model saw what a person sees, as still images: the original drawing beside 16 frames of each clip (A11's drawings alone, on their own page), with the study's own questions, word for word. Every item was asked twice per model.

The answers are sealed here, unread. When the people's ratings are public, the answers are opened and scored once, by the script in this repository, against the rule written before any answer existed (protocol §7): is the panel of models as good as half a panel of people?

## What is here

| Folder | Study | Seal |
|---|---|---|
| [`A11/`](A11/SEAL.md) | Amendment A11: 40 clips and 21 drawings | `e293773dd050e47acbd7a5edd1f4990e3c83a415c90a2db3ef2d977754d688e9` |
| [`A13/`](A13/SEAL.md) | Amendment A13: 110 clips, burst and push | `1968a1879feb0cbf38308732dc463ab838c3627621cc286433ff39f2e3567c08` |

Each folder is one bundle, so each study can be opened alone. It holds the protocol (`protocol/protocol.md`), the prompts, the settings, the list of every image sent by sha256, the harness and the scoring script, all exactly as frozen (protocol hash `d6cf7ae9e5d2a978a864a9412ba1c10c249a8651ece019313ee01f57319376af`), and `SHA256SUMS`, which also lists every held-back file by name and hash. **The seal is the sha256 of `SHA256SUMS`.** `SEAL.md` gives the date, what is held back, when it will be shown, and how the run went (counts and costs only).

## Stage 1 and the essay

Before the opening, a rehearsal on other clips asked the same panel, and several other ways of asking, about 20 clips whose human ratings were already public: [`stage1/`](stage1/README.md), with its own frozen protocol and hash, and its write-up in [`stage1/WRITE-UP.md`](stage1/WRITE-UP.md). It is not the forecast and says nothing about the forecast's result. The essay, [*Telling a model who to be*](THESIS.md), is about what it found.

## What is held back

Every raw API response, whole, and the parsed scores. Nobody has read them, the person who runs the human studies included. Within seven days of a study's human ratings appearing in StillDrawn's public release, its held-back files are committed here and checked against these hashes, and the scoring script runs once. If a study's ratings are not public by 30 Jun 2027, its files are opened anyway and its forecast is reported as unscored.

## Check it

```
cd A11
shasum -a 256 SHA256SUMS                              # the seal
shasum -a 256 -c <(grep -v '  held/' SHA256SUMS)      # every public file
```

The seal is registered by this repository's annotated tag `sealed` and a Software Heritage save made in the same hour.

This is the only forecast made of these studies; any other would be listed here.
