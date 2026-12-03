# Called Shot: the seal of the forecast of A13

**Seal: `1968a1879feb0cbf38308732dc463ab838c3627621cc286433ff39f2e3567c08`**

The sha256 of `SHA256SUMS` in this folder, which lists every file of this bundle by sha256: the public files here, and the held-back files by name and hash only.

| | |
|---|---|
| Study | Amendment A13 of the StillDrawn pre-registration; 110 items: 55 clips on the burst page and 55 on the push page |
| Sealed | 3 Dec 2026 |
| Protocol hash | `d6cf7ae9e5d2a978a864a9412ba1c10c249a8651ece019313ee01f57319376af` (`FROZEN.sha256`; `protocol/` and `called_shot/` here hash to it) |
| Files listed | 917: 36 public, 881 held back |

This is the only forecast made of these studies; any other would be listed here.

## What is held back, and when it will be shown

Held back, listed in `SHA256SUMS` under `held/` by name and sha256 only:

- every raw API response, whole: `held/<vendor>/pass<1|2>/raw/<item code>-<attempt>.json`, one file per reply (880 files: 4 vendors, 2 passes, every item, no retry needed);
- the parsed scores: `held/parsed_scores.json`.

They are shown when this study's human ratings appear in StillDrawn's public release, as a tagged commit: within seven days of that, the held-back files are committed to this repository, where anyone can check them against the hashes above, and the scoring script (`called_shot/run_score.py`) runs once. They also go into a Zenodo record. If the ratings are not public by 30 Jun 2027, the files are opened anyway and the forecast is reported as unscored (protocol §5).

## The run

Every count below is one the run script prints; no score, mean or note was opened by anyone.

| Vendor | Model | Pass 1 valid | Pass 2 valid | Cut off | Refused | Retried |
|---|---|---|---|---|---|---|
| Anthropic | claude-fable-5-2 | 171 of 171 | 171 of 171 | 0 | 0 | 0 |
| OpenAI | gpt-6.2-astra | 171 of 171 | 171 of 171 | 0 | 0 | 0 |
| Google | gemini-4-carbon | 171 of 171 | 171 of 171 | 0 | 0 | 0 |
| xAI | grok-4.7 | 171 of 171 | 171 of 171 | 0 | 0 | 0 |

The counts cover both studies' 171 items; this bundle holds this study's share. Settings: arm `medium_3000_g5000` of `protocol/settings.json`. Cost of both passes, both studies: $38.97, with the smoke tests $40.42, under the stop of £55 ($68.75).

- **Cut-off pause (protocol §4.5): not reached.** No vendor had a cut-off reply in pass 1, so no cap was raised and no gap accepted.
- **Pass 2 was sent for every vendor**, so each vendor's agreement with itself is defined.
- **Key limits: none changed during the run**; they are those in the frozen `protocol/settings.json`.

## If raters start before the seal

**Label: "sealed before the twelve Prolific raters; two earlier raters' scores were public"** (protocol §1): two earlier raters scored the same 110 clips with the same question in amendment A9, and those scores were public before this seal. No rater of A13 itself, pilot included, had rated when this seal was made: the study's rating store held no A13 rating (read-only count, 3 Dec 2026). The label of protocol §5, "sealed after the first raters began; no rating was seen", does not apply.

## Checking this seal

```
shasum -a 256 SHA256SUMS                              # equals the seal above
shasum -a 256 -c <(grep -v '  held/' SHA256SUMS)      # every public file in this bundle
```

At opening, the same check without the `grep` covers the held-back files too.
