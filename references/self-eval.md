# Self-eval: grade your own run before anyone else sees it

Run this top to bottom. Every item is a command with an expected result, or a frame you have to open.
If an item fails, fix it and start again from that item. Do not report a reel as done because `qc.py`
printed PASS: a PASS means the file obeys the measurable rules, not that the reel is good.

Record the numbers you got. They are the evidence a reviewer will ask for.

## Before you render

**A1. Prerequisites.** `python3 tools/preflight.py build/plan.json --lyrics build/lyrics.txt`
Expect `0 fail`. Warnings are yours to judge; read each one before ignoring it.
A fail on P5 means you have no track. A fail on P9 means your line list does not match the song's
phrasing. A fail on P10 means the words play over the wrong panels.

**A2. One line per sung phrase.** `python3 tools/vocal_align.py build/hook.wav lyrics_source.txt --out build/lyrics.txt --meta build/lyrics.json`
Expect `N lines on N sung phrases`. If it prints a phrase table and exits, your source list does not match
the audio: fix the list, do not force the count.

**A3. Shots timed to the lines.** `python3 tools/retime_shots.py build/plan.json --lyrics build/lyrics.txt`
Expect a shot per line, `median` inside 1.1-1.9 s, no shot outside 0.5-2.6 s. Then re-run A1 and expect
P10 PASS with every line inside its own shot.

**A4. Zones.** Same preflight run, item P11. Expect every declared zone calm on both the mean (under
0.28) and the worst head-sized window (under 0.12). A zone that passes the mean and fails the window will
put a word on hair or an eye. Move the line, or redraw the panel with the hole where the words go.

**A5. Face boxes.** Same run, item P11b. Expect no box under 0.10 ink. A box on empty paper means the
face gate is blind on that shot. Re-label it from the panel and re-run.

## After you render

**A6. The gate.** `python3 tools/qc.py out/reel.mp4 --plan build/plan.json`
Expect `GATE: PASS` plus these numbers, and write them down:

| number | expected |
|---|---|
| duration | 15-20 s (the gate allows 10-21; the format does not) |
| shot median | 1.1-1.9 s |
| entry gap | min and max between -30 and +100 ms |
| exit gap | min and max between -30 and +300 ms |
| lyric gate | lines == phrases, hash ok |
| lufs | -14, inside -17..-11 |
| true peak | under -0.5 dBTP |

An entry gap of exactly 0 ms on every line means the lines were timed by the same detector the gate uses.
That is expected and it does not prove the words are right (see C2).

**A7. The reel is as long as the words.** `ffprobe -v error -show_entries format=duration -of csv=p=0 out/reel.mp4`
Compare with the last line's end in `build/lyrics.txt`. If the file is shorter, `-shortest` cut the audio
and the last word lost its tail. Fix the hook length, not the plan.

## Frames you have to open yourself

The gate cannot see any of these. Pull one frame per item with
`ffmpeg -v error -y -ss <t> -i out/reel.mp4 -frames:v 1 /tmp/f.png` and look at it.

**C1. Words on paper, not on art.** Check the shots with the busiest panels, not the emptiest. A support
word resting on a hair edge is a fail even when the ink score says 0.09.

**C2. The words are the song's words.** Read the lyric file against the song. Nothing in the kit reads
them for you, and a wrong line list times perfectly.

**C3. The same two faces all the way through.** Hair length, the tie, the glasses, the bow. Drift shows up
as a different person in shot 7.

**C4. Every shot changes inside itself.** Watch muted once. If a shot is a still with a zoom on it, it is a
slideshow frame; that is the failure this format exists to avoid.

**C5. Typography is design, not captions.** No three lines in a row at the same size in the same place. If
you could paste the frames into a subtitle track, it is captions.

**C6. Nothing is off the frame.** Right-side zones are right-aligned; a centred alignment at x=92% pushes
half the line out and the size fitter then shrinks the glyphs to nothing.

## When you are not done

- Any A-item failing: not done.
- Any C-item failing: not done, and say which one in your report.
- A number missing from A6: not measured, so not done.
- `plan.fixture: true` anywhere in a real edit: the lyric gate is off, so nothing above was verified.
