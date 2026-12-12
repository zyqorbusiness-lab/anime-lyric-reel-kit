# Clean-room notes: what a fresh model actually hits

This file is the record of one clean-room run of the kit: a fresh clone, no prior context, following
`SKILL.md` and `README.md` as written. Every item is numbered so it can be challenged one at a time.
Each one gives the claim, the command that reproduces it, the observed result, and what to do instead.

Nothing in here changes the rules in `SKILL.md`. It records where the rules are silent, where two
documents disagree, and where a gate says PASS on a reel that is visibly wrong.

## The run

Environment: Python 3.10, numpy 2.2.6, Pillow 12.3.0, ffmpeg 8.1.3 (with libass). Repo at `36840a2`.

The repo ships no audio (`build/*.wav` is gitignored, and every example plan points at
`build/hook0N.wav`), so the run needed a stand-in track first. The numbers below come from that run:

```bash
python3 tools/fixture_hook.py --out build/hook04.wav --phrases 13 --dur 17.5 --check
python3 tools/vocal_align.py build/hook04.wav examples/example-04/lyrics_source.txt \
  --out build/lyrics-05.txt --meta build/lyrics-05.json
python3 tools/retime_shots.py build/plan-05.json --lyrics build/lyrics-05.txt
python3 tools/preflight.py build/plan-05.json --lyrics build/lyrics-05.txt
python3 tools/make_reel.py build/plan-05.json --lines examples/example-04/lyrics_source.txt \
  --out out/reel-05.mp4 --beatmap build/beatmap-05.json
```

Observed, in order:

| stage | result |
|---|---|
| fixture_hook | 17.50 s mono 22050 Hz, detector finds 13 phrases from 12 boundaries |
| vocal_align | 13 lines on 13 sung phrases (0.00-17.50 s of 17.50 s) |
| retime_shots | 13 shots, frame-snapped, 17.567 s, min 1.20 max 1.53 median 1.37 |
| preflight | 0 fail, 1 warn (12 checks) |
| beatmap | bpm 115.4, 34 beats, 14 proposed cuts |
| check_zones | 0 of 13 zones over the 0.28 limit (worst mean ink 0.09) |
| captions | 13 lines |
| qc | 1280x720 30/1 17.50 s, shot median 1.37 s, entry gap 0-0 ms, exit gap 60-60 ms, 13 lines / 13 phrases, hash ok, lufs -13.99, tp -6.32, **GATE: PASS** |

**What that run proves:** every stage runs on this machine, the gates are wired in the documented order,
the lyric gate measures real onset and offset gaps, and the whole chain finishes in about 70 s.

**What it does not prove:** the track is a tone stack, not a song, so nobody sang those words. The run
proves the plumbing, not the edit. A reel built on a fixture hook must never be shipped. That is the same
line the kit already draws with `plan.fixture` (see F5).

## Blockers, in the order you hit them

### B1. There is no audio, and no instruction for getting any

*Reproduce:* `git clone ... && python3 tools/make_reel.py examples/example-05/plan.json --lines examples/example-04/lyrics_source.txt --out out/reel.mp4`

*Observed:* `plan.audio missing or not found: 'build/hook04.wav'` and nothing else runs.

Every example plan points at a `build/hook0N.wav` that is gitignored. `SKILL.md` Step 1 tells you to pick
a hook from a song you already have, which is fine for a real job and useless for the first five minutes,
because none of the shipped examples can be run to see what "right" looks like.

*Do instead:* `tools/fixture_hook.py` writes a deterministic stand-in with the phrase shape the detector
expects, so the pipeline can be exercised before a song exists. For a real edit, cut your own hook with
the ffmpeg line in `SKILL.md` and ignore the fixture entirely.

### B2. `build/` does not exist, and `captions_ass.py` does not create it

*Reproduce:* `python3 tools/captions_ass.py build/beatmap.json examples/example-04/lyrics.txt --out build/lyrics.ass` on a fresh clone.

*Observed:* `FileNotFoundError: [Errno 2] No such file or directory: 'build/lyrics.ass'` (traceback from
`captions_ass.py:195`).

`make_reel.py` creates every output directory it needs (lines 50, 59, 69, 74); `assemble.py` creates its
own (line 80); `captions_ass.py` does not. Running the stages individually, which `SKILL.md` explicitly
invites, hits this on the first one.

*Do instead:* `mkdir -p build out` before the first stage. `tools/preflight.py` warns (P7) when the
directory holding `plan.ass` is missing.

### B3. The Python dependencies are not stated anywhere

numpy is imported by `beatmap`, `vocal_align`, `hook_finder`, `check_zones`, `qc`, `reference_study`;
Pillow by `captions_ass`, `check_zones`, `texture`, `reference_study`. Neither is mentioned in `SKILL.md`
or `README.md`, and there is no `requirements.txt`. A model that starts in a bare Python image gets
`ModuleNotFoundError` four stages deep.

*Do instead:* `pip install numpy pillow` (both work at numpy 2.2.6 / Pillow 12.3.0). ffmpeg must have
libass for the `ass` filter, and the six fonts in `assets/fonts/` must be reachable through `fontsdir`.

### B4. `make_reel.py` rewrites the plan file you passed it

*Reproduce:* run the documented command on a tracked plan, then `git status`.

*Observed:* `[vocal_align] plan.lyrics updated: ...` and a modified plan file. `make_reel.py:56` dumps the
plan back over itself to record the lyric source and the track hash.

On the shipped examples this dirties a tracked file, and on any plan it silently replaces whatever
`plan.lyrics` said before.

*Do instead:* copy the plan into `build/` and run the copy, which is what the run above does
(`build/plan-05.json`). Keep the tracked plan clean.

## Facts the docs leave out

### F1. Every path resolves from the current directory, not from the plan

`plan.audio`, `plan.ass`, `shot.image` and `plan.lyrics.file` are all used as given. `captions_ass.py`
tries a couple of fallbacks relative to the plan (lines 51-53), the rest do not. Run from the repo root or
nothing resolves.

### F2. `--lines` is optional in the parser and effectively required

`make_reel.py` only writes `plan.lyrics` when `--lines` is passed. Without it, `qc.py` fails the run with
"no lyric source declared in the plan" (qc.py:69-71). Same for a plan whose `plan.lyrics` you edited by
hand but whose `audio_sha256` no longer matches the track: `qc.py:79-80` fails it.

### F3. `faces` has to be hand-labelled, and a wrong box is invisible

`SKILL.md` mentions `"faces"` once, inside Step 6, in the middle of the `check_zones` paragraph. Nothing
says it is required, nothing says how to get the numbers, and a box that points at the wrong part of the
panel produces a cheerful `face 0%` on a shot where the words are on a head (see T3 and T4).

### F4. The `text_zone` values are a closed set, and the letters are not obvious

`tl tc tr ml mr bl bc br`, mapped to ASS numpad alignment in `check_zones.py:16-19` and
`captions_ass.py:14-19`. `ml`/`mr` are vertical middle, not "middle left of the bottom". A model that
guesses `center` or `bottom` gets a silently ignored zone and the blind fallback cycle.

### F5. There is an undocumented way to silence the lyric gate

`plan.fixture: true` makes `make_reel.py` skip `check_zones` (line 62) and makes `qc.py` skip the whole
lyric gate (lines 67-68). It is the right switch for a layout test and the wrong switch for anything else,
and it appears in neither `SKILL.md` nor the checklist. Treat it as a label you must earn, not a fix for a
failing gate.

### F6. Step 6 shows the weaker captions command first

`SKILL.md:181` runs `captions_ass.py` without `--zones-from`, and only at `SKILL.md:186` adds it. Without
`--zones-from` there are no masks at all, so `text_zone` is ignored and lines cycle through the eight
anchors in order (`captions_ass.py:21`, `POS[i%len(POS)]`). The second command is the real one; the first
is a debugging aid that quietly ignores the composition.

### F7. The example folder has a panel the plan does not use

`examples/example-05/p11_shoulder.jpg` is present and unreferenced; `plan.json` uses `p11_walk.jpg`. When
you copy the folder and edit the plan, the unused file is one more thing to wonder about. Harmless.

## Where two documents disagree

### X1. Shot length: 1.4-1.8 s in one place, 0.5-2.6 s in another

- `SKILL.md:218`: "`dur` is seconds and must stay in 1.4-1.8."
- `SKILL.md` rule 5 and `references/style-bible.md`: median 1.33 s, fast hits to 0.52 s, holds to 6.7 s.
- `qc.py:54-60`: every shot 0.5-2.6 s, and the **median** 1.1-1.9 s.
- `references/qc-checklist.md:6`: "every shot 1.2-2.2 s".

Four different bands. `qc.py` is the one that runs. A plan built to the 1.4-1.8 line passes, and so does
a 0.9 s slam, which is the point of the mixed rhythm rule. Do not tune to 1.4-1.8 as a hard constraint.

### X2. The checklist claims checks that `qc.py` does not run

`references/qc-checklist.md` says the automated gate covers fps (24/25/30), the safe area (8% margin),
text present in every shot, and paper palette share ≥ 20%. `qc.py` has no fps check, no safe-area check,
no per-shot text check (it only notes that the ASS is global, line 61-62) and no palette check at all.
`grep -n "palette\|safe area\|fps" tools/qc.py` returns nothing.

Everything in that list still matters. It is just yours to check by eye, not the gate's.

### X3. `README.md` says the traps file has 25 items; it has 31

`README.md:19` "The 25 ways this format breaks". `references/traps.md` has 31 numbered entries. A model
told to read the 25 traps may stop early.

### X4. The `plan.json` example teaches a deprecated value

`SKILL.md:222` shows `"entry": "whip"`, and Step 5 says `whip` is the older slide version and `smear` is
the real whip-pan. The format section is what a model copies.

### X5. Two tools produce the same file with different rules

`vocal_align.py` writes `lyrics.txt`; `captions_ass.py` accepts a 5th field for a zone override that
`vocal_align` never emits. Nothing documents that you add the 5th field by hand afterwards, or that
re-running `vocal_align` wipes it.

## Traps that pass every gate and still ruin the reel

These are the expensive ones: `qc.py` says PASS.

### T1. Shot durations equal to line spans make the words drift off their panels

`plan_from_lyrics.py` sets each shot's `dur` to its line's span and drops the gap before the next line
(`plan_from_lyrics.py:28-31`). The gaps accumulate. Measured on the repo's own pair, the shipped
`examples/example-05/plan.json` against `examples/example-04/lyrics.txt`:

```
shot       shot span      line span
   0   0.00-  1.16     0.11-  1.27     line ends 0.11s after its shot
   4   4.41-  5.31     4.74-  5.63     line ends 0.32s after its shot
  12  15.11- 16.96    15.59- 17.44     line ends 0.48s after the reel
lines not inside their own shot: 13 of 13
```

So every line starts on one panel and ends on the next, and the last 0.48 s of the final line has no video
under it at all. `qc.py` cannot see this: its shot loop checks durations only (qc.py:50-62), and the lyric
gate compares line times to the vocal (qc.py:63-121), never to the shot boundaries.

*Do instead:* `tools/retime_shots.py` keeps the one-shot-per-line idea and times the shots start to start
(shot k runs from line k's start to line k+1's start), so shot k covers every frame its line is on screen.
After retiming the run above, `preflight.py` P10 reports 13 of 13 lines inside their own shot, and the
last line renders (evidence: `references/evidence/t1-last-line-at-16s95.jpg`, taken at 16.95 s).

If `plan_from_lyrics.py` is fixed in place instead, keep this: the bug is the duration source, not the
panel order.

### T2. Shot boundaries are quantized to frames, so the plan and the render drift apart

`assemble.py:21` renders each shot for `round(dur * fps)` frames and concatenates. A `dur` that is not a
whole number of frames moves the boundary it shares with the next shot, and the error accumulates. With
30 fps and 13 shots that is up to 16.7 ms per boundary.

*Do instead:* snap boundaries to frames, which `retime_shots.py` does, and snap line starts **down** so a
cut lands a frame early rather than a frame late (a late cut puts the first frame of the word on the panel
before it). `preflight.py` P10 allows 1.5 frames of slack for this and reports the overflow in ms.

### T3. The zone limit is a mean, so a head in a wide box averages away

`check_zones.py:79` scores `reg.mean()` over the whole text box against 0.28. On shot 4 of example-05 the
declared `tl` box scores **mean ink 0.09** and passes, while a head-sized window inside that same box peaks
at **0.17**. The rendered frame shows the support word sitting on the boy's hair
(`references/evidence/t3-words-on-hair-before.jpg`, a 2x crop of frame 6.00 s).

The other 12 zones in that plan peak between 0.05 and 0.10, so the separation is clear. Moving that one
line to `tr` and re-rendering puts it on clean paper
(`references/evidence/t3-words-on-paper-after.jpg`).

*Do instead:* run `tools/preflight.py`, which reports both the mean and the worst local window for every
declared zone, and move the line or redraw the panel when the local window is hot. The 0.12 threshold is
calibrated on the 13 panels of example-05 only; treat it as a warning, not a law.

### T4. Three of thirteen declared face boxes in example-05 sit on empty paper

Measured ink inside each declared `faces` box: ten shots score 0.50-0.73, and three score 0.076 (shot 4),
0.094 (shot 6) and 0.086 (shot 12). Cropping those three boxes shows bare paper, with the actual face at
the edge of the crop (`references/evidence/t4-face-box-on-empty-paper.jpg`, shot 6). The face gate cannot
fail a collision it cannot see, which is how T3 got through on shot 4.

*Do instead:* `preflight.py` P11b flags any face box under 0.10 ink. Re-label it from the panel, then let
the check confirm the new box is on ink. Do not trust a hand-labelled box you have not measured.

### T5. `audio_start` puts the lyrics and the render on different clocks

`SKILL.md` says lyric times are reel time. `vocal_align.py` writes **file** time and has no offset flag.
`qc.py:84-87` shifts the detected vocal times by `audio_start` into reel time before comparing, so the two
agree only when `audio_start` is 0, which is true of every shipped example.

Measured: take the passing reel and the same plan with `audio_start: 0.5` (no other change).

```
=== audio_start=0.5, lyrics as vocal_align wrote them (file time)
 - lyric line 9 appears 500 ms AFTER the vocal (text 12.30s, voice 11.80s)
 ... same 500 ms late on every line
```

Shifting the lyric times down by 0.5 s fixes 12 of 13 lines; line 0 cannot be fixed because a 0.5 s trim
eats the first 0.5 s of its phrase.

*Do instead:* keep `audio_start` at 0, or subtract it from every line after `vocal_align`. Never trim into
the first sung phrase.

### T6. `-shortest` caps the reel at the audio, whatever the plan says

`assemble.py:91` muxes with `-shortest`. A plan longer than the audio loses its tail silently. In the run
above the plan is 17.567 s and the audio is 17.50 s, so the last line's 60 ms tail (`vocal_align --tail`)
falls outside the reel. Harmless there, not harmless if you extended the last shot to hold a beat.

*Do instead:* `preflight.py` P10b reports the rendered length, not the plan length, and warns when the
audio caps it.

## What this lane could not verify

- **No real song.** The repo has no audio and no way to obtain it, so the shipped plans' `audio_sha256`
  values cannot be matched from a clean clone, and no number in this file was produced against a real
  vocal. Every timing number here comes from a synthetic stand-in of the same shape.
- **No image generation.** The prompt library, the character lock and the negative-space clause were not
  exercised: no image model was called, and every panel used here ships with the repo.
- **Only the 16:9 paper style.** 9:16, the night variant, `smear`/`slam` motion and the typography tiers
  were rendered but not judged; those belong to the lanes that own them.
- **The words are unverified by design.** Nothing here reads the lyrics. `vocal_align` puts the given
  lines on the given phrases; if the lines are wrong the timings are still self-consistent.
- **Two thresholds are calibrated on one example.** The 0.12 local-ink window and the 0.10 face-box ink
  floor come from 13 panels of example-05. They separated cleanly there; they are not measured across the
  reference set.

## The three tools this lane adds

| tool | what it is for |
|---|---|
| `tools/fixture_hook.py` | Writes a deterministic stand-in hook with N sung phrases, so the chain can be run with no song on disk. Prints a warning and never pretends to be an edit. |
| `tools/retime_shots.py` | Re-times the shots start-to-start, frame-snapped, and runs the last shot to the end of the reel. The fix for T1 and T2. |
| `tools/preflight.py` | A dozen cheap checks in one pass: tools, deps, paths, audio, fonts, output dirs, phrase count, line-inside-shot, rendered length, zone ink (mean and local peak), face boxes. The two checks `qc.py` cannot do are P10 and P11. |

None of them replaces a stage. They run before the render and say what would fail, or what would pass and
still be wrong.
