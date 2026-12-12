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
| `tools/reference_study.py` | Re-run the frame study on any new reference reel, and `--plan` writes a plan.json skeleton that keeps that reel's own cut rhythm. |
| `tools/vocal_align.py` | Real lyric lines + real audio -> timed lines on the sung phrases, with a track hash for the gate. |
| `tools/hook_finder.py` | Finds the best 15–18 s hook window in a full song, offline: energy, lift, dead air, beat-snapped. |
| `tools/beatmap.py` | Song → bpm, beat grid, section energy, suggested cut plan. |
| `tools/texture.py` | Procedural manga speed lines, halftone, paper grain, flash frames. |
| `tools/make_reel.py` | Runs the whole chain in order with the gates in the way; stops before rendering on a bad line list or busy zone. |
| `tools/check_zones.py` | Pre-render check: is each shot's declared `text_zone` actually empty? |
| `tools/captions_ass.py` | The typography engine: lyric lines → styled ASS subtitles. |
| `tools/assemble.py` | Beat-synced assembly: panels + motion + overlays + text + grade. |
| `tools/timeline_check.py` | Does the reel last as long as the lyrics do: every line's span has to fit inside the plan's timeline. |
| `tools/assgeom.py` | Where the captions really are: the ASS rendered through libass, so every gate measures the glyphs that get drawn instead of estimating a box from the text length. |
| `tools/picture_gate.py` | Looks at the pixels: each shot's frame must be its own panel (not blank, not another panel), and each lyric line must have glyphs in the box the ASS claims. Motion is a diagnostic. |
| `tools/qc.py` | Automated checks on the finished file. |
| `examples/example-01/` | First worked reel: 12 panels, no composed text space, manual zones. |
| `examples/example-04/` | A real song with its real lyrics: `lyrics_source.txt` -> `vocal_align.py` -> timed lines on the vocal, gated. |
| `examples/example-02/` | The recommended way: 11 panels each drawn with a negative-space hole plus `text_zone`, so every lyric line lands on clean paper. |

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
# hits. With it the same fixture is 22 shots, median 0.94 s, 41% of shots under 0.7 s, rhythm_gate PASS.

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
