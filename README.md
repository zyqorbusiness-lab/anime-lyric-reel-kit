# anime-lyric-reel-kit

A working kit for one format: the **2D anime line-art couple lyric reel** — a 15–20 s vertical/horizontal
music edit where a hand-drawn couple acts out a Hindi/Hinglish song hook while the lyric words appear on
screen in hand-set display type.

Built from a frame-level study of @kishan_ku_2k's animated song reels (14 reels, 30 fps extraction,
~9,000 frames measured). Everything here is free to run: ffmpeg + Python + free fonts + any image/video
model you already have (Gemini/Veo, Imagen, local).

## What is in the box

| Path | What it does |
|---|---|
| `SKILL.md` | The skill itself. Drop this into Gemini Task mode. Rules, pipeline, prompts, traps. |
| `references/style-bible.md` | The measured look: palette hex, type sizes, shot lengths, effect list. |
| `references/prompt-library.md` | Copy-paste image and image-to-video prompts per shot type + character lock. |
| `references/song-hook-and-lyrics.md` | How to find the song, cut the hook, time the lyric lines. |
| `references/traps.md` | The 25 ways this format breaks, and the fix for each. |
| `references/qc-checklist.md` | Ship gate: every box or it does not go out. |
| `tools/assemble.py` | Beat-synced assembly: panels + motion + overlays + text + grade. |
| `tools/assemble_vertical.py` | The 9:16 path: the same chain assembled for a phone screen, with `make_reel_vertical.py` as its one command. |
| `tools/assgeom.py` | Where the captions really are: the ASS rendered through libass, so every gate measures the glyphs that get drawn instead of estimating a box from the text length. |
| `tools/audio_fixture.py` | Builds a synthetic track with known phrase times, for tests that need audio without a song. |
| `tools/audio_meter.py` | Measures loudness and true peak on a mix, used by the audio gate and the fixture builders. |
| `tools/audio_mix.py` | Cuts the hook, ducks it under the vocal, fades the ends and masters to the delivery target. |
| `tools/shift_lyrics.py` | Shift a timed lyric file by a constant, so a stand-in hook can be built in the same clock the file uses. |
| `tools/stage_example_plan.py` | Stage an example plan in `build/` against the stand-in hook `scripts/example_fixture.sh` generated. |
| `tools/audio_qc.py` | The audio gate: loudness, true peak, silence at the ends, and the lyric-cut count. |
| `tools/audio_selftest.py` | Prove the audio lane works, and prove the gate catches a bad mix. |
| `tools/beatmap.py` | Song → bpm, beat grid, section energy, suggested cut plan. |
| `tools/captions_ass.py` | The typography engine: lyric lines → styled ASS subtitles. |
| `tools/check_zones.py` | Pre-render check: is each shot's declared `text_zone` actually empty? |
| `tools/cut_under_vocal.py` | Cut inside a sung line, under the running vocal, and keep the words across the cut. |
| `tools/face_boxes.py` | Derive a panel's figure box from the art, so the face gate has boxes that describe the picture. |
| `tools/fixture_hook.py` | Write a stand-in hook wav so the pipeline can be run with no song on disk. |
| `tools/grade.py` | The grade: put the reel's paper and ink on the reference values, then add the film look. |
| `tools/hook_finder.py` | Finds the best 15–18 s hook window in a full song, offline: energy, lift, dead air, beat-snapped. |
| `tools/hook_score.py` | Pick the hook window with the things this format actually needs, not just loudness. |
| `tools/kinetic_text.py` | Kinetic type for the lyric captions: how a line arrives on screen. |
| `tools/lyric_asr.py` | Read the words out of the audio, so a line list can be *checked* and not only timed. |
| `tools/lyric_check.py` | Prove the words on screen are the words in the audio - or say honestly that it cannot be proven. |
| `tools/make_reel.py` | Runs the whole chain in order with the gates in the way; stops before rendering on a bad line list or busy zone. |
| `tools/make_weight_cuts.py` | Cut static weight instances out of the variable fonts that ship in assets/fonts. |
| `tools/panel_audit.py` | Audit the drawn panels against the measured reference set and the character lock. |
| `tools/panel_check.py` | Keep a new panel on-model with the reel it is joining. |
| `tools/panel_lock.py` | The character lock as code: one card every panel prompt carries, the pose and expression library, |
| `tools/panel_pad.py` | Give a line the air it needs: pad a panel with its own paper on the side the words land. |
| `tools/paper_tone.py` | Put every panel on the spec paper tone and prove it with dE76. |
| `tools/picture_gate.py` | Looks at the pixels: each shot's frame must be its own panel (not blank, not another panel), and each lyric line must have glyphs in the box the ASS claims. Motion is a diagnostic. |
| `tools/plan_guard.py` | Validate a plan before anything measures it. |
| `tools/plan_repair.py` | Move a caption to a free panel, and nothing else. |
| `tools/plan_rhythm.py` | Re-time a plan to the rhythm the references actually have. |
| `tools/preflight.py` | Everything a plan needs before it is worth a render, checked in one pass. |
| `tools/qc.py` | Automated checks on the finished file. |
| `tools/reference_study.py` | Re-run the frame study on any new reference reel, and `--plan` writes a plan.json skeleton that keeps that reel's own cut rhythm. |
| `tools/refmeasure.py` | Frame-level study of a reference reel: shots, transitions, text behaviour, effects, motion, grade. |
| `tools/retime_shots.py` | Re-time the shots to the lyric lines, start-to-start, so shot k really is line k's frame. |
| `tools/rhythm_gate.py` | Gate a reel against what the 14 references actually do. |
| `tools/standin_fixture.py` | Write a stand-in hook so the pipeline can be run without the real song. |
| `tools/texture.py` | Procedural manga speed lines, halftone, paper grain, flash frames. |
| `tools/timeline_check.py` | Does the reel last as long as the lyrics do: every line's span has to fit inside the plan's timeline. |
| `tools/type_measure.py` | Measure how big the type on a frame really is, in the currency a comparison needs. |
| `tools/typo_check.py` | Gate the typography of a rendered caption track, before anything is encoded. |
| `tools/typo_metrics.py` | Type metrics and line layout for the lyric captions. |
| `tools/vertical_format.py` | 9:16 vertical format for the anime lyric reel: canvas, Instagram safe areas, zones, type scale. |
| `tools/vertical_panels.py` | Build a natively tall 1080x1920 panel from a 16:9 one, without cropping the art. |
| `tools/vocal_align.py` | Real lyric lines + real audio -> timed lines on the sung phrases, with a track hash for the gate. |
| `tools/zone_ink.py` | Measure the ink under the caption boxes the renderer actually draws. |
| `examples/example-01/` | First worked reel: 12 panels, no composed text space, manual zones. **Legacy, not runnable to a gated result**: on the stand-in hook it renders to `check_zones` and fails `zone_ink` on four panels - p1_twoshot 0.77 (the worst), p2_eyes 0.51, p6_car 0.63, p12_boydown 0.50, each failing on two lines because the hero and its rest line sit under the same box. The panels have no hole where a caption goes, which is exactly what example-02 was drawn to fix. |
| `examples/example-03/` | Twelve panels with varied sung spans. **Legacy, not runnable to a gated result, and it no longer reaches `zone_ink`**: `scripts/example_fixture.sh 03` refuses to build the stand-in at all - "a declared line is shorter than 0.5s: the phrase detector cannot see it, so this track would not be a control for that line" - so the pipeline never stages this example. The `zone_ink` failure on p5_running (0.83) recorded here came from a staged plan built before that refusal existed. |
| `examples/example-04/` | A real song with its real lyrics: `lyrics_source.txt` -> `vocal_align.py` -> timed lines on the vocal, gated. |
| `examples/example-02/` | The recommended way: 11 panels each drawn with a negative-space hole plus `text_zone`, so every lyric line lands on clean paper. On the SYNC-control stand-in (`sh scripts/example_fixture.sh 02`) it renders and passes `picture_gate` 11 of 11 (min 0.54), `qc` (entry gaps 10-50 ms, exit gaps -20..+20 ms), `grade` (plan hue spread 4.58 against 5.0; median per-frame p99 0.932 against 0.895-0.985) and `audio_qc`. It stops at `rhythm_gate`: "only 0% of shots are under 0.7s; the references run >= 30% fast hits" - all 11 shots are 1.43 s, because the fixture is built one shot per sung line and this example exists to test sync, not cut rhythm. The "30 ms fixture artifact" this row used to record was frame drift from a plan with fractional shot durations, and is gone since the frame grid; the hue and shoulder readings it also used to fail are now gated at the quantile and quantity their bands were measured on. |

## Quick start

On a fresh clone there is no song and no `build/`, so start by building the stand-in fixture. It makes a
track the same length as the example plan, times the lyrics against it, and writes a runnable plan; it
touches no tracked file. The gates then run for real. It proves the machinery, not the song: never ship a
reel cut to this track.

```bash
# 0. a runnable fixture, then the whole chain, gated, in one command
sh scripts/standin_fixture.sh
python3 tools/make_reel.py build/example-05-plan.json \
  --lines examples/example-04/lyrics_source.txt --under-vocal --out out/reel-05.mp4

# --under-vocal is what makes the cut rhythm the references have: it cuts INSIDE a sung line on a
# percussive beat and keeps the caption running across the cut, only where both panels host the words.
# Without it the reel is one shot per line - a metronome - and rhythm_gate fails it for having no fast
# hits. With it the same fixture is 21 shots, median 0.90 s, 48% of shots under 0.7 s, rhythm_gate PASS
# (measured at 7479626 on the frame grid: 21 shots, 17.6667 s = 530 frames, zone_ink 42 of 42,
#  picture_gate 21 of 21 min 0.99, qc entry 0/0 ms and exit -10..+60 ms).

# with your own song instead:
# python3 tools/make_reel.py examples/example-05/plan.json \
#   --lines examples/example-04/lyrics_source.txt --out out/reel.mp4

# or stage by stage:
# 1. study a new reference
python3 tools/reference_study.py ref.mp4 --out study/ref

# 2. map the song
python3 tools/beatmap.py song.mp3 --out build/beatmap.json

# 3. build the lyric track from your lines
python3 tools/captions_ass.py build/beatmap.json lyrics.txt --out build/lyrics.ass

# 4. assemble
python3 tools/assemble.py build/plan.json --out out/reel.mp4

# 5. gate it
python3 tools/qc.py out/reel.mp4 --plan build/plan.json
```

## Fonts

Six families ship in `assets/fonts/` (Playfair Display, Cormorant Garamond, Marcellus, Anton, Teko, Inter).
All are under the SIL Open Font License 1.1; the upstream licence texts are in `assets/fonts/OFL.txt`.

## Status

Cycle 7 — style study, kit, seven self-made test reels, all gated. Text placement is solved by composing
the negative space into every panel (example-02: 11 of 11 lyric lines on clean paper). Motion is camera-only
by design: every image-to-video model is paid, so that route stays documented, not wired in.
See `CHANGELOG.md` for each cycle: what changed, what the test reel showed, what still fails.
