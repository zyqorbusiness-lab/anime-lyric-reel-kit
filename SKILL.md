---
name: anime-lyric-reel
description: Make a 15-20 second 2D anime line-art couple lyric reel — a hand-drawn couple acting out a Hindi/Hinglish song hook with the lyric words set on screen in display type. Use when the task is a "song edit", "animated song video", "lyric reel", or a reel in the kishan_ku_2k / @i.iz.jae look.
---

# Anime lyric reel

You are making one thing: a short music edit where **drawn characters act, and the song's words appear on
screen as part of the design**. Not a slideshow with subtitles. Not a lyric video with a static picture.
The picture moves because the characters move.

Every rule below comes from measuring 14 real reels of this format (30 fps frame extraction, 9,000+ frames).
Deviating from a rule is allowed only if you say which rule and why in the run log.

## The ten hard rules

1. **One song, one hook, 15–20 s.** Not the whole song. The hook is 4–6 lyric lines repeated, or the
   chorus's first 8 bars. Cut on a downbeat, end on a downbeat. References: 10–20 s, median 17.5 s.
2. **16:9 or 9:16, chosen once.** The reference set is 1280x720 (16:9). If you want a native reel, render
   1080x1920 and recompose (see `style-bible.md` §Canvas) — do not just crop the 16:9.
3. **Paper, not white.** Background is warm amber paper (#F0A860 core, #F0D8C0 highlight), never pure
   white and never a gradient mesh. 25–45% of every frame is that paper.
4. **Ink line art, monochrome characters.** Characters are drawn in black-brown ink on the paper: white or
   silver hair, white shirt, black tie, black skirt/trousers. Skin is paper. Colour is reserved for
   background washes, one accent (red #B5342A) and the text.
5. **The rhythm is mixed.** Measured across 14 reels: shot median 1.33 s, with fast hits down to 0.5 s and
   holds up to 2.6 s. 10–12 shots in a 17 s reel. Hard cuts on beats, never a cross-dissolve; 2–3 white
   flash frames on the biggest hit. A uniform shot length is the tell of a slideshow.
6. **Text is the design.** Lyric words are set in a high-contrast serif (Playfair Display Bold,
   Cormorant Garamond SemiBold, Marcellus), dark brown-black, 40–170 px on a 720p canvas, placed where the
   drawing leaves room — bottom-left, top-right, beside a face, inside a bubble. Two sizes per line
   (hero word large, rest small) beats one even size.
7. **Words land with the voice, not with the cut.** A lyric line appears on the syllable, holds through the
   phrase, and is replaced 60–120 ms *before* the next line starts. Never leave a line up for the whole shot.
8. **The characters act.** Every shot has a change inside it: hair drift, blink, a hand move, a step, a head
   turn, the camera pushing in 3–8%. A shot that is a still image is a failure.
9. **Manga grammar, not filters.** Speed lines radiate from the subject, screentone dots shade, comic burst
   shapes frame a hit, sweat drops and impact stars accent. Never a generic bloom/glitch/particle preset.
10. **No AI mush.** No extra fingers, no melted faces, no garbled Devanagari, no watermark, no soft-focus
    "cinematic" haze. If a frame has any of those, regenerate it — do not ship it and hope.

## Vertical (9:16)

The vertical reel is a separate format, not a crop of the horizontal one: a paper stage at 1080x1920 with the
panel as a full-bleed band across the middle, the words on the paper shelves above and below it, and its own
gate. One command does the whole chain, including the re-framing:

```bash
python3 tools/make_reel_vertical.py build/example-05-plan.json \
  --lines examples/example-04/lyrics_source.txt --out out/reel-v.mp4
```

Give it the same 16:9 plan you use for the horizontal reel. The order is fixed, and the cheap gate runs before
anything is drawn:

```
plan_vertical.py      only when the plan is not already 1080x1920
vocal_align.py -> beatmap.py -> plan_from_lyrics.py    re-times the shots, quantises to whole frames
check_vertical.py on the PLAN     <- stops here, before any render, on a shelf or zone mistake
captions_vertical.py -> assemble_vertical.py -> qc.py -> check_vertical.py on the RENDER
```

The staged copy is written beside your plan as `<name>-vertical.json`, and only when the plan you pass is not
already 1080x1920. Pass a plan that is already vertical and that copy is skipped, so the re-aligned lyrics are
written back into the file you passed - hand the command a copy if you want to keep the original.
`--stages DIR` keeps the paper stages for inspection.

**`layout`** decides whether a shot is a band or full-bleed. `"band"` (the default, and what `plan_vertical.py`
writes) puts the panel in the band and leaves the shelves for the words. `"native"` fills the frame from
whatever panel you give it: it cover-fits, so a 1280x720 panel is upscaled about 2.7x and centre-cropped to the
middle third, keeping about 32% of the width and throwing away the other 68%. That suits a close-up you are
happy to see that big; art actually drawn tall (1080x1920) needs no crop and fills the frame at 1:1.
`plan_vertical.py` prints the scale factor and the share of the picture each native shot keeps, so the cost
shows up while the plan is being written instead of as a soft shot in a finished reel. A native shot has no
shelves, so its words go on the panel's own paper and the render gate checks them there. A shot the plan marks
`"native"` keeps that layout through `plan_vertical.py`.

The vertical gate's numbers, so you know what it is judging: the two strips the Instagram interface covers must
be clean paper (band shots), the band's ink must be 0.6-1.6x the panel's own, the paper above the band must be
clean, and every caption's glyphs must be dark in the render where the ASS mask puts them - 55% of the core
stroke pixels, compared against a mask rendered from the same track, so art cannot satisfy it.

## Pipeline

One command runs the whole chain with the gates in the way:

```
python3 tools/make_reel.py examples/example-05/plan.json \
  --lines examples/example-04/lyrics_source.txt --under-vocal --out out/reel.mp4
```
`--under-vocal` is not optional decoration: it is the stage that gives the reel the reference's cut rhythm.
It cuts inside a sung line on a percussive beat and keeps that line's caption running across the cut, and it
only makes a cut where both panels host the caption's drawn box. Leave it out and every shot is one line long,
which is the metronome the study says never appears, and `rhythm_gate` fails the reel for having no fast hits.
Stages: vocal_align (real lines on the real vocal) → beatmap → check_zones → captions → assemble → qc. A
failure stops the run before anything is rendered, so a wrong line list or a busy text zone costs seconds,
not a render you then have to inspect. The steps below are what each stage does; use them individually when
you are iterating on one of them.

### Step 1 — Song
If you are trying the kit before you have a song, build the stand-in fixture instead of hunting for audio:
**Exit codes.** `make_reel.py` has three, and a harness must read them rather than the log:
`0` the reel ran and every gate passed; `1` a gate failed (the log says which stage); `3` the reel ran and
produced a file but some stages did not run, because the plan is marked `fixture: true` - the last line of
the output is `NOT GATED: ...` and names them. A plan marked `fixture` whose track is real (the hash in
`lyrics.audio_sha256` matches `plan.audio` and the title is not a stand-in) is refused before any stage.

`sh scripts/standin_fixture.sh` writes a track the same length as `examples/example-05/plan.json`, times the
lyrics against it, and leaves `build/example-05-plan.json` ready for `make_reel`. It proves the machinery,
not the song: never ship a reel cut to that track.

There are two fixtures because the study's shape has two halves, and no single track shows both:

- `scripts/standin_fixture.sh` is a DENSE song: 13 phrases with about 20 ms between them. It cannot show
  the fast-hit share, and it is not supposed to. A fast hit is a shot of 0.12–0.5 s dropped on a percussive
  moment between phrases; with no room between phrases, the only way to place one is to cut a sung phrase
  and draw its caption across two panels. So this fixture stays red on `rhythm_gate` (0% under 0.7 s) and
  its job is to prove the pipeline handles a song where the study's shape is impossible without doing that.
  Do not accent it to make the number green.
- `scripts/gappy_fixture.sh` is a track with room between phrases, and with a percussive hit in every second
  gap (`standin_hook.py --accent`). That accent is the whole point, and it is not the statistic being
  tuned: a fast hit needs a percussive moment to land on, so a track with silent gaps cannot show the share
  however good the planner is, and a track with a hit in EVERY gap has no quiet run, so it cannot show a
  held take either. Accenting every second gap is the smallest change that leaves both halves reachable:
  18 shots, median 1.26 s, 6 fast hits (33%), one 2.77 s held take, 0 captions across a cut. The hold is a
  gate, so if no panel can host every line of the run the run stops and names the run and the panel.

What that 33% is not: those six fast hits are 0.30 s filler shots with no lyric (`line: -1`) sitting in
instrumental gaps, while in the references a fast hit is a cut under a CONTINUOUS vocal, where the words keep
running across it. "33% of shots under 0.7 s" here therefore means "33% of shots are gap fillers", which is
not the same object as the study's fast cutting, and it should not be quoted as fidelity. The claim it does
support is real and narrower: the machinery reaches the band's shape when the track offers percussive
moments, and the planner cannot yet demonstrate the references' rhythm on a real song. That gap - fast cuts
under a running vocal - is the next thing to build, not something this fixture proves.

Pick the hook first, then design. `tools/hook_finder.py song.wav` scores every 15–18 s window for energy,
lift and dead air and prints the ffmpeg cut; use it to find the window, then judge it by ear. `references/song-hook-and-lyrics.md` has the search patterns and the
selection test (is the phrase short, is it singable, does it name a feeling the drawing can act out).
Write down: song, artist, timestamp range, bpm, and the exact lyric lines.

### Step 1b — Put the real words on the real vocal
```
python3 tools/vocal_align.py build/hook.wav lyrics_source.txt \
  --out examples/example-04/lyrics.txt --meta examples/example-04/lyrics.json
```
`lyrics_source.txt` is the song's own lines, in singing order, one per line, no timings. The tool finds the
sung phrases in the audio (energy-valley boundaries: a song has music under every line, so quiet gaps are
not phrase breaks - the dip where the line ends is) and puts one line on each phrase, in order. It writes
the timed `lyrics.txt` plus `lyrics.json`, which records the song and the audio's sha256.

Both edges are locked to the voice, not to the phrase window: the text comes in at the vocal ONSET of its
phrase and goes out at the vocal OFFSET plus a small tail. Phrase boundaries are energy valleys, and a valley
sits in the gap before or after the line, so using the boundary as the edge is what puts the word on screen
early and takes it away before the last syllable. `--lead` (default 0.0 s) and `--tail` (default 0.06 s) are
the only deliberate offsets; keep both small.

Three rules, and the gate enforces them:
1. The lines come from the song that is actually in the audio, in order. Never reuse another example's lines.
2. One line per sung phrase. The tool detects the phrases first and refuses when the count does not match
   your list, printing the detected times so you can fix the list. A long line that does not fit its phrase
   gets split in the source list, not stretched on screen.
3. The plan declares where the words came from:
   `"lyrics": {"file": "...", "audio_sha256": "...", "title": "..."}`.

`qc.py` measures both edges per line and FAILS when the text appears more than 30 ms before the voice, more
than 100 ms after it, disappears more than 30 ms before the voice stops, or lingers more than 300 ms. It
prints the min/max entry and exit gaps.

What this cannot do: it cannot read the words. If the line list is wrong or belongs to another song, the
timing will still look self-consistent. The gate catches a swapped track and lines that are not tied to the
vocal; only a person (or an ASR pass) can confirm the words themselves.

### Step 2 — Beat map
```
python3 tools/beatmap.py hook.wav --out build/beatmap.json
```
Gives bpm, beat grid, per-beat energy, and a proposed cut plan. Trust the energy column over the bpm:
the cut goes where the song lifts, not on a mathematical grid.

### Step 3 — Shot list
10–12 shots. Each shot is one drawn panel with one action. Write it as a table:

| # | in | out | shot | character action | text |
|---|----|-----|------|------------------|------|

Shot vocabulary that the references actually use (pick from these, don't invent):
two-shot facing each other · close-up eyes · close-up hands/tie · walking away · running · car interior ·
crowd/stadium behind · sky with one cloud · ground line with long shadow · back view over shoulder ·
face half out of frame · falling/tilted horizon · hand reaching into frame.

### Step 4 — Draw the panels

Generate every panel from the **same character lock** (see `references/prompt-library.md`), same paper,
same ink weight, same palette. 16:9 or 9:16 at 1K+, then upscale to at least 1.5× your output size.
Reject and regenerate on rule 10.

Every panel prompt ends with the negative-space clause from `references/prompt-library.md`, and every shot
in the plan carries `text_zone` naming the side that was left empty (`tl tc tr ml mr bl bc br`). The words
then have somewhere to go by construction. Fixing placement after the fact cannot work in this style: the
skin is bare paper, so a face and an empty background are the same colour.

**Give every panel a lit core.** `grade` gates the median per-frame p99 against the study's 0.895-0.985, and
paper alone cannot reach it: the palette's brightest paper (#F0F0D8) is luma 0.858, and the vignette takes
another 4-10% off it. What reaches the floor is near-white *content* - a specular in a wet eye, a lit rim on
hair, a white collar, a sky or window patch, a flash - about 5% of the frame at luma 0.93 or above, in the
central field where the vignette is weakest, with 10-15% of the frame in the highlight family overall. Panels
without one fail with "no frame reaches the highlight shoulder", and the fix is a lighting pass on the panel,
never a lighter paper and never a wider band.

`tools/panel_light.py` is that pass. It pastes a cloud the set already drew (`assets/cloud-sprite.png`, taken
from the set's own art at 1:1, `--mirror` so it is not a stamp) into empty sky and lifts only that cloud's own
fill to the target luma, leaving every pixel outside it alone: `panel_light.py panel.jpg --sprite
assets/cloud-sprite.png --at 0.58,0.10 --mirror --report`. Two other routes look fine on a number and are
wrong: a soft radial patch of light reads as a bloom (this style has no halation), and a luminance lift of the
drawn whites whitens bare skin, because in this style skin IS paper. Check the result by eye before shipping -
a cloud that is out of scale with the panel's own clouds reads as pasted.

### Step 5 — Move them

Camera moves are set per shot with `move` in the plan: `drift` (slow push plus a tiny handheld wobble, the
default), `push` (steady creep in), `in` / `out` (zoom over the shot), `slam` (land from a close crop and
settle in 4 frames, for a beat that hits), `pan_l`, `none`. `entry: "smear"` is the real whip-pan: three frames
panned hard with a horizontal blur, then the shot settles - a cut reads as a fast pan, not a slide. It costs
about 4% of the framing for three frames only. `entry: "whip"` is the older slide version, kept for
comparison; prefer `smear`.

Motion is camera only. That is honest to the references, which are stills moved the same way. If you wire an
image-to-video model in, the composed negative space has to stay still or the words will land on the art.
Two routes, both valid:
- **Model route (best):** image → image-to-video, 2–4 s per panel, camera move + one character action,
  no morphing, no new characters. Prompt pattern in the prompt library.
- **Code route (free, always works):** `tools/assemble.py` animates the stills itself — push-in, parallax
  between a cut-out subject and background, 1–3 px handheld drift, speed-line overlay, flash frames. Less
  alive than the model route, but deterministic and never melts a face.

### Step 6 — Set the words
```
python3 tools/captions_ass.py build/beatmap.json lyrics.txt --style paper --out build/lyrics.ass
```
Two tiers per line (`hero` + `rest`), jitter, 80 ms pop-in, safe margins. Then check every line against the
frame it lands on: no word over a face, no word off the edge, no line longer than 3 words at hero size.

**Re-time the shots to the lines first.** If a plan's shot boundaries drift away from the lyric timings, each
line plays over the wrong panel and lands on whatever art that panel has:
```
python3 tools/plan_from_lyrics.py build/plan.json --lyrics lyrics.txt
```
One shot per line, durations from the line spans, panels and zones kept in order.

**Check the zones before you render.**
```
python3 tools/check_zones.py build/plan.json --lyrics lyrics.txt
```
It scores every declared `text_zone` with the box the words will really occupy, and exits non-zero when the
zone is too busy (over 0.28 ink) or when the text box touches a face. Label the faces per panel with
`"faces": [[x, y, w, h], ...]` (normalised) and any overlap over 2% of the text box fails: "tight but inside
the limit" is not good enough when the thing it is tight against is a face. Fix the panel or move the line; do not render and hope. A panel can be
drawn with a hole and still have the hole where the line is not - this is how that gets caught in seconds
instead of after a render.

**Placement.** Add `--zones-from examples/example-02/plan.json`: a shot that declares `text_zone` gets that
anchor (the panel was drawn for it), and the rest are placed by scoring
the box its glyphs will actually occupy against a subject mask of the shot: the anchor with the least
subject under the real text rectangle wins.

- The mask is **saturation**, not brightness. Paper `#F0A860` is the only strongly saturated colour in the
  frame; pale hair, white shirts and eye whites are near-neutral. A brightness or "ink density" test treats
  all three as empty and parks lyrics on a head. This is the single biggest placement bug.
- Score the **framing the video shows**, not the panel file. `assemble.py` zooms (`zoom`, default 1.08) and
  the `drift` move scales 1.12 before cropping, which drags edge subjects inward under the text. The tool
  applies the same crop before scoring.
- Hard shots (close-ups where nothing scores calm) get a paper-coloured glyph halo so ink text stays legible
  on top of art instead of vanishing into a tie.
- **Override per line** when a shot has no good spot: put a zone name in the 5th field of the lyric line
  (`start|end|hero|rest|tr`), zones `tl tc tr ml mr bl bc br`. Judge it on a rendered frame, not on the panel.
- Zone anchors use ASS numpad alignment: right-side zones are 3/6/9, never 2/5/8. A right zone built on a
  centred alignment puts half the line off frame, and the size-fitting code then shrinks the text to fit a
  space it was never in.

```
python3 tools/captions_ass.py build/beatmap.json lyrics.txt --style paper \
  --zones-from examples/example-02/plan.json --out build/lyrics.ass
```

### Step 7 — Assemble and gate
```
python3 tools/assemble.py build/plan.json --out out/reel.mp4
python3 tools/qc.py out/reel.mp4 --plan build/plan.json
```
`qc.py` fails the build on: wrong duration, shot length out of range, cuts off-beat, text outside safe
area, palette drift, audio clipping, black frames, missing text in a shot.

## File formats

Everything the tools read is plain text. These are the exact shapes; the examples in `examples/example-02/`
follow them.

**`plan.json`** — one object, top-level keys:

```json
{
 "w": 1280, "h": 720, "fps": 30,
 "audio": "build/hook.wav", "audio_start": 0.6,
 "ass": "build/lyrics.ass", "fontsdir": "assets/fonts",
 "grain": 0.04, "vignette": 0.12,
 "shots": [
  {"image": "examples/example-02/p1_twoshot_left.jpg", "dur": 1.433333,
   "move": "drift", "zoom": 0.07, "text_zone": "mr",
   "entry": "whip", "whip_side": "right", "fx": "flash", "shake": false}
 ]
}
```

`dur` is seconds and must stay in 1.4–1.8, and it must be a whole number of FRAMES: 43/30 = 1.433333 s, not
1.42 s. A duration that is not a whole frame cannot be rendered as written - the renderer rounds each shot's
start to the nearest frame, so 1.42 s (42.6 frames) makes every later cut land a frame off the plan and the
gates sample the wrong shot. The pipeline refuses such a plan and names the offending shot, and every tool that
writes a plan (`plan_from_lyrics`, `cut_under_vocal`, `plan_repair`) quantises to n/fps for you, preserving the
reel's total frame count. `zoom` is how far the move travels (0.05–0.10). `text_zone`,
`entry`, `whip_side`, `fx` and `shake` are optional; `fx` takes `flash`, `halftone` or `whip`.

**`lyrics.txt`** — one line per lyric, pipe separated, seconds:

```
start|end|hero word|rest of the line|zone
0.10|1.34|Mai tere|deewane|mr
```

The zone field is optional; leave it off and the placement rules in Step 6 decide. Keep every line inside
one shot, and keep the hero to three words or fewer.

**`beatmap.json`** — written by `beatmap.py`, read by `captions_ass.py` for the beat grid and by nothing
else. Do not hand-write it.

**Cutting the hook** (free, ffmpeg only):

```bash
ffmpeg -y -ss 0:47 -t 17 -i song.mp3 -af "afade=t=in:st=0:d=0.02,afade=t=out:st=16.9:d=0.1" build/hook.wav
```

Start on a downbeat. 15–18 s is the target, and the reel ends on the same beat it started on.

## Traps that kill this format

Read `references/traps.md` before your second attempt. The three that ruin most runs:

1. **Character drift.** Each panel generated fresh drifts the face, the hair length, the tie. Fix: one
   character sheet image, then every panel is an *edit* of that sheet, not a new prompt.
2. **Text as subtitles.** Bottom-centred, one size, same font, every line — that reads as captions, not as
   design. Vary placement and size per line; let one word be huge.
3. **Animation that isn't.** Slow zoom on a still, over a whole shot, with a fade between shots. It looks
   like a slideshow because it is one. Every shot needs an internal change and a hard entry.

## Worked example

`examples/example-02/` is the reference implementation: 11 panels each drawn with a negative-space hole,
`plan.json` with a `text_zone` per shot, `lyrics.txt` with 11 lines, and the moves that produced
`out/test-24.mp4`. Copy that folder, replace the panels and the words, keep the structure.
`examples/example-01/` and `example-03/` are legacy: they render but do not reach a gated result, because
their panels have no composed space for a caption and `zone_ink` fails them (the numbers are in README).
`examples/example-01/` is the older, weaker version — 12 panels with no composed space — kept only to show
what the problem looks like.

## What this skill does not do

It does not write the song, does not clear rights (the references use film songs as fan edits — that is the
user's call, not yours), and does not post anything.
