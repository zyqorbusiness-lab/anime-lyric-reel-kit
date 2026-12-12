# The sound: hook, loudness, ducking, loop, and the gate that catches a bad mix

This is the audio lane's spec. Every number here was measured on `examples/example-05` with a synthetic
fixture hook, because the repo ships no audio (songs are copyrighted, `*.wav` is gitignored). The fixtures
are in `tools/audio_fixture.py`, so any number below can be reproduced offline:

```bash
python3 tools/audio_fixture.py hook  --out build/hook04.wav
python3 tools/audio_fixture.py song  --out build/song.wav
python3 tools/audio_fixture.py voice --out build/voice.wav
python3 tools/audio_selftest.py            # 21 checks, ~15 s
```

## Delivery targets, and where they come from

| Target | Value | Source |
|---|---|---|
| Integrated loudness | **-14 LUFS** (+/-0.5, gate +/-1.0) | Social delivery guidance, checked Dec 2026: sounddesignrv.com, adverrastudio.com, influanced.com, cutscore.io all give about -14 LUFS with peaks under -1 dBTP |
| True peak | **<= -1.0 dBTP** | same; a master at -0.2 dBTP clips after the platform's AAC pass |
| Sample peak | <= -0.2 dBFS | leaves room for the encoder |
| Codec | AAC stereo, **48 kHz**, 320 kbps | Meta's ad specs ask for stereo AAC at 128 kbps or more (marxx.ai, adverrastudio.com); 320k is cheap and leaves the platform nothing to fix |
| Channels | 2 | mono loses level on a phone speaker |

Instagram does **not** publish a loudness target for Reels (marxx.ai checked Meta's specs in Nov 2026), so
-14 LUFS is a convention that every delivery guide agrees on, not a platform rule. The reel is normalised
against the rest of the feed either way, which is why a hot master buys nothing: it just gets turned down,
and any peak damage stays.

## What was wrong before this lane

`assemble.py` handed the raw cut to a single-pass `loudnorm` on the way into the encoder. Measured on the
old output (`out/before-reel.mp4`), against the new one (`out/after-reel.mp4`), both on example-05:

| | before | after |
|---|---|---|
| audio sample rate | **96000 Hz** (ffmpeg 8's loudnorm leaves the stream at 96k) | 48000 Hz |
| audio bitrate | 196 kbps | 320 kbps |
| normalisation | single pass, `normalization_type: dynamic` | two pass, linear gain |
| integrated loudness | -14.02 LUFS | -13.97 LUFS |
| true peak | -7.76 dBTP | -7.75 dBTP |
| first 3 ms vs peak | -22.6 dB | **-32.8 dB** (8 ms raised-cosine declick) |
| last 3 ms vs peak | -34.1 dB (luck: the cut landed in air) | **-93.0 dB** (180 ms fade) |
| ducking under a voice | not possible | 10.0 dB measured, voice 5.5 dB over the bed |
| gate on the delivered audio | loudness only, tolerance -17..-11 | 15 checks, see below |

The 96 kHz stream is the one that mattered most: it is a delivery bug, not a quality win, and it was
invisible because nothing measured the format of the delivered file.

## The stage

`tools/audio_mix.py` does four things and writes a sidecar with the measurement of each:

1. **Cut** exactly the reel's duration from `plan.audio_start`. If the song runs out, pad silence and say so.
2. **Duck** the music under `plan.voice` (sidechain, 12 dB, 15 ms attack, 350 ms release, 120 ms hold).
3. **Fade** 8 ms raised cosine at the head, and either a 180 ms fade at the tail or, with `"loop": true`,
   a 5 ms declick at both ends so the loop keeps its tail.
4. **Master** with two-pass `loudnorm` (pass 1 measures, pass 2 applies one linear gain). Single-pass
   loudnorm is dynamic: it rides the level and squashes the hook. 48 kHz 24-bit out.

```bash
python3 tools/audio_mix.py build/plan.json --out build/mix.wav [--voice build/voice.wav]
```

Plan keys (all optional except `audio`):

```json
"audio": "build/hook04.wav", "audio_start": 0.0, "fade_in": 0.008, "fade_out": 0.18, "loop": false,
"voice": {"file": "build/voice.wav", "at": 0.0, "gain_db": 8},
"duck":  {"depth_db": 12, "attack": 0.015, "release": 0.35, "hold": 0.12, "knee_db": 6},
"master": {"lufs": -14.0, "true_peak": -1.0, "lra": 9.0}
```

`assemble.py` then only encodes: `plan.audio_master_file` is the mastered wav, and the AAC is forced to
48 kHz. `plan.audio` keeps pointing at the source track so `qc.py`'s lyric hash gate still means something.

**Ducking is measured, not asserted.** `audio_mix.py` writes the music stem next to the mix
(`mix.music.wav`), and both the mixer and the gate recover the music's own gain by projecting the mix onto
that stem, frame by frame: `g = <mix, stem> / <stem, stem>`. Voice and music are uncorrelated, so this
reads the duck without trusting the mixer. Depth is the open gain (90th percentile) minus the gain in
frames where the voice is at its own loud level. On the fixture: 12 dB applied, **10.1 dB measured**, voice
**5.6 dB** over the bed. Two things have to be true for words to read: music down at least 6 dB, voice at
least 4 dB above what is left.

## Fades and the loop

`references/reference-deep-dive.md` says "no fade in or out" - that is about the **picture**: the first and
last frames are full-contrast art. It says nothing about the sound, and an audio fade does not touch the
video stream. A hard start clicks and a hard stop sounds like a mistake, so both ends get a short ramp.

A reel that loops needs the opposite of a fade: the tail has to still be there when the head comes round.
`"loop": true` reads 120 ms past the out point and morphs the last 120 ms of the reel into the material
that follows (equal power), then applies a 5 ms declick at both ends. The gate then checks the seam instead
of the fade: level step under 1.5 LU over 200 ms and sample step under 0.02 of full scale.

Measured across the loop point (last 200 ms played into the first 200 ms), on the delivered files:

| render | level, 200 ms | level, 50 ms | sample step | click (peak diff vs body) | 4 ms at the junction |
|---|---|---|---|---|---|
| example-05, loop on | **14.8 dB** | 0.8 dB | 0.00056 | 0.01x | -14.1 dB |
| example-05, loop off | 19.0 dB | - | 0.00049 | 0.01x | -22.8 dB |
| song fixture, out point in music, loop on | **-1.2 dB** | - | 0.00000 | 0.18x | -7.3 dB |

There is no click in any of them (sample step at the junction under 0.001 of full scale, no high-frequency
burst). The example-05 number is not a mixer fault: its hook's last 220 ms is air (the last phrase ends at
16.74 s and the reel is 16.96 s), so the loop restarts after a 220 ms hole and the 200 ms window reads a
14.8 dB step while the 50 ms window reads 0.8 dB. **The gate fails that reel on purpose** - a loop point
has to land in music. The song-fixture row is the same code with an out point in music: 1.2 dB, no step.

## The gate: `tools/audio_qc.py`

It measures the **decoded audio of the delivered file**, not the wav that went in, because that is what the
platform re-encodes. Fifteen checks: loudness, true peak, sample peak, clipping runs, sample rate, channels,
DC offset, L/R correlation, head declick, tail fade (or loop seam), silent holes, duration against the
picture, the out point against the last sung line, duck depth, voice-over-music, and the true-peak change
across the AAC encode.

```bash
python3 tools/audio_qc.py out/reel.mp4 --plan build/plan.json \
  --music out/mix.music.wav [--voice build/voice.wav]
```

It runs inside `make_reel.py` after `qc.py`. A gate that only ever passes is worthless, so
`tools/audio_selftest.py` builds nine bad mixes and requires the gate to reject each one for the right
reason: hot master, quiet master, hard tail, hard head, DC offset, 96 kHz, loop seam jump, and a duck of
only 3 dB. It also requires the gate to pass the good mix and the good ducked mix - measured, 21 checks.

## Hook selection: `tools/hook_score.py`

`hook_finder.py` scores energy, lift and dead air. That avoids a quiet verse and cannot tell a sung hook
from a loud instrumental drop. `hook_score.py` scores five things and prints every component:

| signal | what it measures | weight |
|---|---|---|
| energy | how full the window is | 1.0 |
| lift | does it rise inside the window | 0.5 |
| vocal | how many sung phrases the pipeline's **own** phrase detector finds (one per ~1.6 s expected) | 2.2 |
| repeat | how strongly the window's own dynamic shape comes back elsewhere in the song | 1.2 |
| fit | does the window start just before a phrase and close just after one | 1.0 |
| thin | share of the window well below its own loud level (a quiet verse in front of the chorus) | -1.5 |
| dead | a long gap inside the window | -1.5 |

The vocal signal uses `vocal_align.phrase_regions`, the same rule the aligner applies, with the threshold
taken from the window's own p95. That is deliberate: the question "can this hook be timed" is answered by
the tool that will time it.

On the fixture song (91.2 s, chorus at 21.6-40.8, a louder instrumental drop at 50.4-64.8):

```
hook_score   22.20-39.20  100% inside the chorus
hook_finder  16.20-32.20   66% inside the chorus, starts mid-verse
drop window  50.10         score 3.351 (vocal 0.36, 4 phrases) vs chorus 4.755 (vocal 1.00, 15 phrases)
```

The reference set's bpm spread is 81-148 (deep dive, per-reel appendix), so the tempo estimate folds
anything above 150 and snaps cuts to the beat grid.

**What this cannot do:** it does not know the words or the melody, and it was tuned on synthetic fixtures,
not a labelled set of real songs. Treat the pick as a shortlist to listen to.

## The phrase detector under a music bed

`vocal_align.py` used to read phrase boundaries from the absolute level of the whole mix. A steady pad, or
a pad that ducks in the gaps, keeps that level up, so it found fewer valleys than the song has lines and
refused the run - blaming the line list, which was fine.

Three changes:

1. **Four readings of the same audio** (`boundary_variants`): full band, vocal band 200-4000 Hz, and each of
   those divided by its own 1.2 s running floor (a dip against the music, not against silence). Valley
   depth is now relative, not absolute.
2. **`n_hint`**: when the caller knows how many lines there are, the reading that matches that count is
   used. It does not force the count - a wrong line list still fails - it only decides which reading to
   believe. Without a hint, behaviour is exactly as before.
3. **Onset and offset measure against the segment's own floor** (10th percentile) instead of against zero,
   so a bed cannot pull the first line's start to 0.00 or hold the last line out to the end of the file.

Measured on the fixture hook with 13 lines, pad swept from -30 to -11 dBFS RMS (level relative to peak),
before and after the floor fix:

| bed | phrases found (full / vocal / vocal-contrast / full-contrast) | first line starts | last line ends |
|---|---|---|---|
| none | 13 / 13 / 13 / 13 | 0.09 | 16.81 |
| -18 dBFS pad | 13 / 13 / 13 / 13 | 0.10 | 17.05 |
| -11 dBFS pad | 13 / 13 / 13 / 13 | 0.07 | 17.11 |
| -11 dBFS, ducked to 35% in gaps | 13 / 13 / 13 / 13 | 0.10 | 16.81 |

Truth is 0.12 and 16.80. Before the floor fix the first line started at **0.00** and the last line ran to
**17.54** at -11 dBFS, i.e. 0.7 s past the end of the phrase.

The refusal message now names the cause: it prints all four readings' counts, and says either "the plain
detector finds N but the bed-masked readings find M - the gaps are filled by music, the line list is
probably fine" or "every reading agrees on N - this is most likely the line list".

## Not verified

- No real song was used: the repo has no audio and the original track is copyrighted. Every number above is
  from `tools/audio_fixture.py`, which is synthetic (formant tones for the voice, sine pads for the bed).
- Instagram's loudness behaviour is taken from delivery guidance, not measured on Instagram: no upload was
  made, and the platform publishes no target.
- The ducking numbers come from a synthetic narration, not a real recorded voice.
- The 10/13 count failure the lyrics lane reported was not reproduced exactly here (my pad reproduced the
  edge-timing failure, not the count); the four-reading fallback covers it by construction, but confirming
  it needs their fixture file.
