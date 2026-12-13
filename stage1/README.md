# Stage 1: the rehearsal on other clips

Stage 1 asked the forecast's panel, and several other ways of asking, about 20 clips that six people had already rated (amendment A6 of the StillDrawn pre-registration). It is not the forecast and says nothing about the forecast's result. The findings are in [`WRITE-UP.md`](WRITE-UP.md); the essay is [`../THESIS.md`](../THESIS.md).

## The protocol and its hash

**Stage 1 hash: `66a9fcc343ec9db0b98175f2a6824212c89942e9d96b60b3287c1fb1434db3c2`**, the sha256 of [`MANIFEST.sha256`](MANIFEST.sha256), which lists the 26 frozen files by sha256. The text of record is [`protocol-stage1.md`](protocol-stage1.md). The forecast's own protocol hash, `d6cf7ae9e5d2…`, is unchanged by Stage 1.

**The analysis script was fixed once after the replies were in.** The first attempt to run the analysis stopped with `KeyError: 'note'` before it wrote anything or computed any figure: the harness keeps a model's optional note beside its scores, and the frozen `report.py` passed that note on as if it were a third question. The fix is one line, so that only the two question scores are read, as the forecast's frozen scorer already does; a test was added, and the stage was frozen a third time and read by an independent expert reviewer before the run. So two sentences of the frozen text are no longer true of the script, §5(7) ("The analysis runs once, after the last arm is collected, by a script tested on made-up data and hashed before the first call on an A6 clip.") and §9 ("**Frozen twice, both times before any call on an A6 clip.**"). The route followed is §9's own rule: "a change means a new freeze and a new read, and is reported." The fix runs only after both scores have validated and returns exactly those two scores, so every input the old script read without crashing gives the same output. The hash above is the third freeze's.

## What is here, and what is held back

25 of the 26 frozen files are here, at the paths the manifest names: the protocol text, the persona sentences and the cold prompt (`wrappers/`), the settings, the list of every image sent by sha256 (`images.json`), the run code and the analysis (`report.py`, `figures.py`, `sizing.py`). The code imports the forecast's harness, `called_shot/`, which is published in [`../A11/called_shot/`](../A11/called_shot/).

Held back until A13's opening, listed by name and hash only:

- `stage1/a13-twelve.json` (`651805a96c23cfb2f045ca75def1a758872b2af45df4134d49241a2507fa5266`): which twelve of the 20 clips are also in A13. No Stage 1 score or note on those twelve is read or shown before A13's ratings are public.

Never published: the raw replies, the library's logs and the report's own output files (they carry internal reference numbers; their readings are in the write-up, word for word).

## Check it

From the repository root:

```
shasum -a 256 stage1/MANIFEST.sha256                                  # the Stage 1 hash
shasum -a 256 -c <(grep -v 'a13-twelve' stage1/MANIFEST.sha256)      # every public file
```
