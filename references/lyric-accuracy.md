# Lyric accuracy: are the words the right words?

Every other gate in this kit measures **where** the words are. `vocal_align.py` puts a line on a sung
phrase, `qc.py` measures both edges against the vocal to the millisecond, `check_zones.py` keeps the line
off a face. None of them reads the words. A line list copied from a different song, a line pasted from the
verse, a line dropped in the middle that shifts every line after it: all of those time perfectly and all of
them pass `qc.py`. This document covers the one gate that reads the words, and it is explicit about where
that gate stops being able to tell you anything.

## Run it

```bash
# one-off, against a plan (audio, lyrics file and audio_start all come from the plan)
python3 tools/lyric_check.py --plan examples/example-05/plan.json \
  --source examples/example-04/lyrics_source.txt --report build/lyric-check.json

# or explicitly
python3 tools/lyric_check.py --audio build/hook04.wav --lyrics examples/example-04/lyrics.txt
```

First run downloads the Hindi acoustic model (42 MB, Apache-2.0, `alphacephei.com/vosk/models`) into
`build/models/`. Everything is offline after that. Dependencies: `ffmpeg`, `pip install vosk`. Optional
second opinion: `pip install faster-whisper`.

Exit codes: `0` the words are in the audio, `1` they are not, `2` cannot verify (and `--allow-unverified`
turns that into 0 for a run you are willing to ship unverified).

## What it does

1. **Source check.** The timed `lyrics.txt` must reassemble to `lyrics_source.txt`, line for line. Catches a
   line lost during timing, two lines merged into one, or a hand edit that only touched one of the files.
2. **Read the vocal.** Mono 16 kHz copy, band-limited 140–5200 Hz (ASR loses accuracy to cymbals and
   sub-bass), then Vosk's Hindi model with word timings.
3. **Line by line, is it there?** Each declared line's words are compared with the words the ASR heard
   inside that line's own time window. The comparison is phonetic, not literal: both sides go through the
   same Devanagari → Roman transliteration and the same folding rules (aspiration `kh/gh/ch/jh/th/dh/ph/bh`
   → plain, long/short vowels, `s/sh`, `z/j`, `f/p`, `w/v`), so `tujhko` and `तुझको` compare as one word and
   `pheka` matches `फेंका` at 0.89. Reported per line as **recall** = fraction of the declared words found.
4. **Null model.** The whole declared list is scored again against the same heard words in every rotation
   and 200 random orders. That gives the score the same words get when they are *not* the words being
   sung. The verdict comes from the gap between the two, not from an absolute number, because a
   hard-to-hear vocal drags every absolute score down at once while the gap survives.
5. **Timing witness.** The first heard word of each line against the declared start. This is a second,
   independent opinion on the timing gate: `qc.py` uses energy valleys, this uses the ASR's word onsets.
6. **Where did it go?** A line that scores nothing in its own window is searched against every other
   window. If its words turn up elsewhere, the list is shifted or a line above it is missing.

## Measured results

Self-test (`python3 tests/test_lyric_check.py`), synthetic stand-in track, 13 lines, Vosk small-hi:

| case | declared score | shuffled score | p | verdict |
|---|---|---|---|---|
| correct lines, reel pace (17.4 s) | 0.63 | 0.17 | 0.005 | WORDS MATCH |
| correct lines, natural pace | 0.83 | 0.23 | 0.005 | WORDS MATCH |
| another song's lines | 0.11 | 0.11 | 0.465 | WORDS DO NOT MATCH |
| one line dropped | 0.36 | 0.18 | 0.014 | WORDS OUT OF ORDER |
| two lines swapped | 0.55 | 0.17 | 0.005 | WORDS OUT OF ORDER |
| one line replaced | 0.61 | 0.16 | 0.005 | LINE NOT IN THE AUDIO |

End to end on `examples/example-05`, with the stand-in track at the plan's own `build/hook04.wav`:
`make_reel.py` runs all six stages and `qc.py` prints `GATE: PASS` (entry gap 0 ms, exit gap 60 ms, 13
lines on 13 phrases). `lyric_check.py` on the same plan: 48 words heard, 100% inside a lyric window,
declared 0.63 vs shuffled 0.17 (p = 0.005), `WORDS MATCH`.

Then the same pipeline with one line in `lyrics_source.txt` swapped for a line from another song, line
count unchanged: `qc.py` still prints `GATE: PASS` (entry 0 ms, exit 60 ms, hash ok) and the reel renders.
`lyric_check.py` returns `LINE NOT IN THE AUDIO`, exit 1, naming line 3 at 0.00 recall while its neighbours
score 1.00 and 0.75. That is the hole this gate closes, shown rather than claimed.

## What is provable and what is not

Provable:
- whether the words in the audio are the declared words, as a score per line and as a p-value for the list
- whether the list is shifted, has a line missing, or has a line from somewhere else
- whether the timed file still matches the source it claims to come from
- an independent timing reading (ASR word onsets) to set beside the energy-valley reading

Not provable, by this or any free tool:
- a phonetically similar wrong word scores the same as the right one (`dil se ka` for `dil pheka` scores 0.75)
- English loanwords inside Hindi lines are the weakest spot (`heaven`, `beauty`, `complex` come back as
  `जीवन`, `ड्यूटी`, `कॉम्प्लेक्स`); the gate marks those lines weak, not wrong
- a vocal buried under a loud mix will not transcribe, and the verdict then is `CANNOT VERIFY`, not PASS
- the sung melody stretches vowels and bends consonants; a real singer is harder than any TTS. The fixtures
  here are gTTS Hindi speech, and **no real sung Hindi vocal was available to test on**. Expect more
  `CANNOT VERIFY` on a real hook, not fewer.

Engine quality, measured on the same 17 s fixture, 1 CPU core: Vosk small-hi 2 s and 11 of 13 lines
word-perfect; faster-whisper small 65 s and 6 usable lines, with English hallucinations ("Chic1",
"Jeffrey", "Welcome"). Whisper medium or large would very likely beat Vosk on sung audio, and neither was
tested here because this machine has 1 GB of RAM. The biggest real-world lever is a vocal-isolation pass
(demucs, MIT licence) before the ASR; it is not wired in because it needs ~1.5 GB of torch.

## Wiring it into the pipeline

`make_reel.py` belongs to the skill/DX lane, so this gate is a separate command on purpose. To make it a
seventh stage, after the `qc` stage:

```python
run("lyric_check", [a.py, f"{here}/lyric_check.py", "--plan", a.plan,
                    "--source", a.lines or "", "--report", "build/lyric-check.json"])
```

Drop the `--source` argument when the run had no `--lines` (a plan that was timed earlier).

## A finding for the phrase detector

While building the fixtures: `vocal_align.py` finds phrase boundaries as deep energy valleys, and a music
bed that keeps playing through the gaps fills those valleys in. On a 13-line stand-in track it found
**13 of 13 phrases with no music bed**, **10 of 13 with a constant pad at −27 dBFS**, and **10–11 of 13 with
a pad that ducks to 35% in the gaps**. It then refuses the run with "10 sung phrases detected, but 13 lyric
lines were given", which is the right refusal but the wrong diagnosis: the line list is fine, the valley
detector is what gave up. On the real hook it found 13, so this is a fragility, not a bug in the current
examples. `lyric_check.py` deliberately does not depend on phrase counting for this reason: it scores
against each line's own declared window.
