# Changelog

## Cycle 1 — 2026-12-12

**Study.** Downloaded all 48 reels of @kishan_ku_2k. 14 match the target style (2D anime line-art couple
song edits, 1280x720, 10–19.7 s); the rest are the older chick-soldier engagement-bait reels and are
excluded per the user's scope correction. Measured 30 fps extraction, cut detection, palette clustering,
2 fps contact sheets on every matching reel, full-res inspection on the two anchors
(DghPs1vuSZl "Dil Dooba 2nd part", DgjY2NNBLHS "Dil Dooba 27th video").

**Built.** SKILL.md, style bible with measured numbers, prompt library (character lock + 10 shot prompts +
i2v pattern + negatives), song/hook/lyric-timing guide, 18 traps, QC checklist, and 6 working tools
(beatmap, captions_ass, assemble, qc, texture, reference_study pending).

**Test 1.** Generated the character sheet + 4 panels from the prompt library, assembled a 15.2 s 16:9 reel
on the "Dil Dooba" anchor audio with 7 lyric lines. `qc.py` first caught a real failure of mine — 5 shots at
3.0 s each, outside the measured 1.4–1.8 s shot length — and after the rebuild: **GATE: PASS** (15.20 s,
1280x720, 30 fps, 8 shots, no black frames, palette holds).

**What the test video showed**
- Art style lands: line art, paper amber, screentone, speed lines read as the reference at a glance.
- Typography renders (Playfair hero + Cormorant support, red accent word) — but **too small and too close to
  the top edge**; "jaunga" clips off the top. Safe-area bug in `captions_ass.py` POS table.
- Only 5 unique panels for 8 shots → eyes and hands repeat. Needs 10–12 unique panels.
- Motion is push-in/pan only. Missing the reference's whip-pan blur, 2–3 frame white flash, halftone hit.

**Next cycle:** fix safe-area + hero size, add flash/whip transitions to `assemble.py`, add halftone and
speedline overlay compositing, generate 12 unique panels, re-render, re-gate.

## Cycle 2 — 2026-12-12

**Fixed from the push check.** `tools/reference_study.py` now exists and works (ran it on Dguf5l2BldC:
1280x720, 17.9 s, 536 frames at 30 fps, 7 cuts, palette read). `assets/fonts/OFL.txt` carries the upstream
OFL text for all six families, and the README says so.

**Built.** 12 unique panels (walking away, car interior, crowd, falling, half-out-of-frame, reaching hand,
girl close-up, boy looking down) generated from the same character lock. assemble.py gained whip-pan entry
blur, a 3-frame white flash and halftone hits. captions_ass.py gained safe-area zones (tc/bc/tl/tr/bl/br/
ml/mr), per-line zone override, automatic hero/support size fitting so a long word cannot run off frame.

**Test 2 (out/test-04.mp4).** 15.67 s, 10 shots at 1.55 s, 8 lyric lines, GATE: PASS. Text is now inside the
frame and mostly in empty paper, the running shot's hero word sits in the paper at the right, the fall shot
gets the flash. Much closer to the reference than test 1.

**What still fails (cycle 3).**
- Text can still land on a head: the two-shot's top-centre zone overlaps hair. The automatic version
  (`--zones-from`, 12-box edge-density grid) picks empty paper but anchors text at the frame edges where it
  clips, so the example currently uses manual zones. Needs head/face detection or a subject mask before
  placement can be automatic.
- No whip-pan *between* shots (only an entry blur), no halftone hit yet, no drawn blink/hair motion — the
  panels are stills moved by camera only. The model route (image-to-video per panel) is the real fix and is
  not wired in yet.
- Song audio in the test is the reference's own track, private test only.

## Cycle 3 — 2026-12-12

**Changed.** Automatic text placement rewritten in `captions_ass.py`. The emptiness test now scores
saturation-defined paper instead of ink density, scores the framing the video actually shows (shot `zoom`
and the 1.12 `drift` scale applied before scoring), shrinks a line until it fits between its anchor and the
frame edge, and haloes glyphs in paper colour on shots with no calm cell. SKILL.md Step 6 documents the
three rules; traps 19-20 added.

**Test 3 (out/test-13.mp4).** 15.66 s, 11 shots at 1.42 s, 8 lyric lines, GATE: PASS. Placement is now
correct on 9 of 11 shots: "Mai tere" sits in clean paper at the top right, "aisi / vaisi baatein" moved from
the shirt to empty paper at bottom left, "Dil ye mera" and "Mai tera" on the closing wide are in the sky.
No line runs off the frame any more.

**What still fails (cycle 4).**
- Two shots still put words on pale hair: the two-shot at 0-1.4 s (top-right corner clips the girl's hair)
  and the long-hair close-up. When a panel is 80% subject there is no calm cell, and the halo keeps the text
  readable but it still sits on hair. Real fix: a subject mask (segment the line art, then score the
  remaining paper) instead of a 12-cell grid.
- Camera-only motion still. The image-to-video route in the prompt library is not wired into `assemble.py`.

## Cycle 4 — 2026-12-12

**Changed.** Placement now scores the real text rectangle against a subject mask instead of a 4x3 grid of
cells. `captions_ass.py` builds `1 - paper` per shot (cropped to the framing assemble shows), then for each
line tries all eight anchors, sizes the glyphs for that anchor, and keeps the anchor whose actual text box
covers the least subject. Two real bugs fixed on the way: right-side zones were built on centred ASS
alignments (`\an8` at x=92%), which pushed half the line off frame and made the size fitter shrink hero words
to ~24 px - they are now `\an9`/`\an3`/`\an6`; and the "rest" line of a bottom-anchored zone was placed below
the frame. Traps 21-22, SKILL.md Step 6 updated.

**Test 4 (out/test-18.mp4).** 15.66 s, 11 shots at 1.42 s, GATE: PASS. No line clips the frame any more, the
hero word holds its size, and placement reads correctly on 8 of 11 shots. "Dil ye mera", "Mai tera" (closing
wide), "Mai tere" and the flash shot are in clean paper.

**What still fails (cycle 5).**
- Three shots still put words on the subject: the opening two-shot (top-right touches the girl's hair), the
  shirt close-up ("aisi / vaisi baatein" sits on the collar) and the long-hair close-up. On those panels the
  character covers most of the frame, so the least-subject box is still art. A subject mask narrows the
  choice; it cannot create empty paper. The honest fixes are: pick a different panel for that beat, or add a
  paper panel in the edit, or accept the halo.
- Motion is still camera-only. Image-to-video per panel remains the next real upgrade.

## Cycle 5 — 2026-12-12 (experiment, reverted)

Tried two things and did not keep either, because the test videos showed them worse than cycle 4.

1. **Retiming so every lyric line sits inside a single shot** (lines previously spanned two shots, so the
   placement was decided by the first panel and the words drifted over the second). Sound rule, kept as
   trap 24, but on its own it moved "aisi / vaisi baatein" onto the eyes close-up.
2. **Edge-density subject mask** instead of the colour mask. The reason is real and now written down as
   trap 23: in this style the skin is bare paper, so a face and the background are the same colour and no
   colour test can keep words off a face. But the first edge pass also counted the frame border and the
   halftone grain as subject, and it placed a line under the frame edge. Not good enough to ship.

Both are reverted; `tools/captions_ass.py` and `examples/example-01/lyrics.txt` are back at cycle 4. Next
attempt needs a border-cropped, blur-normalised edge map, and the retiming only once placement can be
trusted on a face-heavy panel.

## Cycle 6 — 2026-12-12

**Changed.** Placement moved from post-hoc guessing to composition. The prompt library now ends every shot
prompt with a negative-space clause ("characters in the left third, the right 45 percent empty amber paper
for a lyric caption"), each plan shot carries `text_zone`, and `captions_ass.py` uses the declared zone
before it ever scores a mask. SKILL.md Step 4, the prompt library and trap 25 document it.

**Test 6 (out/test-22.mp4, example-02).** New 11-panel reel generated with the clause, 15.6 s, 11 shots at
1.42 s, 11 lyric lines, GATE: PASS. Every line sits on clean paper - including the face close-up, the
eye close-up and the hand-reach panel, which is exactly where automatic placement used to fail. Placement
also varies by side across the reel instead of clustering in one corner.

**What still fails.**
- The crowd panel's top zone is clean but the crowd sits right under the words; readable, tight.
- Motion is still camera-only. Image-to-video per panel is the next real upgrade, and now that panels are
  composed with a hole, the hole has to stay still in the generated motion.
- Song audio in the test is the reference's own track: private test only.

## Cycle 7 — 2026-12-12

**Changed.** `assemble.py` gets two new camera moves and a transition. `slam` lands from a close crop and
settles in 4 frames (impact beats), `push` is a steady creep for held beats, and `entry: "whip"` slides the
frame in from the side over 4 frames so a cut reads as a pan. SKILL.md Step 5 lists the moves and the 6%
framing cost of the whip.

**Test 7 (out/test-23.mp4).** example-02 re-rendered with moves cycling slam/drift/push/in/out and whips on
shots 4, 7 and 10. 15.6 s, 11 shots, GATE: PASS. Frame checks at 4.30 / 4.40 / 5.00 s show the whip sliding
in and settling inside 4 frames with the lyric already parked in the composed paper. No line moved.

**What still fails.**
- The whip's 6% zoom is a visible framing pop between whip shots and the rest. It works, but a real whip
  needs a smear, not just a slide, and ffmpeg's boxblur has no timeline support for a 4-frame smear.
- Motion is still camera only. That is the last structural gap between this and the references.

## Cycle 8 — 2026-12-12

**Dogfooded the skill as a fresh agent would.** Followed SKILL.md literally, built a plan only from the
schema printed in it, and ran the documented commands. Two real defects fell out.

1. **No file formats in the skill.** SKILL.md told you to run `assemble.py build/plan.json` but never showed
   the plan schema, the `lyrics.txt` shape or what `beatmap.json` is. A model following it could not build a
   plan. Added a `## File formats` section with the full plan object, the lyric line format, the note that
   beatmap is generated not hand-written, and the ffmpeg hook-cut command.
2. **The loudness gate was dead.** `qc.py` ran loudnorm with `-v error`, so its JSON never appeared, the
   parse failed, and every reel passed the audio check with "loudness unreadable". Now measured properly
   (with an ebur128 fallback), and an unmeasurable track fails the gate instead of passing it. Shot-length
   gate tightened from 1.0-2.6 s to 1.3-1.9 s against the measured 1.4-1.8 s.

Also: worked example now points at example-02, Step 6's command uses example-02, Step 4's paragraph was
repaired, README status was three cycles stale.

**Test 8 (dogfood run).** beatmap -> captions -> assemble -> qc, every command exactly as written in
SKILL.md, plan built from the documented schema: 15.77 s, GATE: PASS, lufs -13.4, tp -0.9. Both existing
example reels still pass the tightened gate.

## Cycle 9 — 2026-12-12

**Changed.** New `tools/hook_finder.py`: the first half of the workflow ("find a viral or cute song, then turn
it into a video") had no tool, only advice. It reads a wav, scores every 15–18 s window on sustained energy,
lift inside the window and dead air, snaps the start to the nearest beat, and prints an energy map with the
window marked plus the exact ffmpeg cut. Step 1 of SKILL.md, `references/song-hook-and-lyrics.md` and the
README table now use it.

**Test 9.** Ran it on three 35–51 s audio files: it picked the densest stretch each time and the printed
ffmpeg command produced a clean 16.00 s hook that `beatmap.py` then read normally (16.0 s, 25 beats, 9 cuts).
First version reported 181 bpm on one file - a classic octave error - so the tempo estimate is now folded
down into the 70–150 range.

**What still fails.**
- The bpm estimate disagrees with `beatmap.py` on the same audio (117.6 vs 93.75), so it is a hint, not a
  number to build on. Documented that way.
- The finder is only validated on short extracts, because the study set is 15–50 s reel audio. On a full
  three-minute song it has not been tried.
- Motion is still camera-only; the whip is still a slide, not a smear.

## Cycle 10 — 2026-12-12

**Changed.** Re-measured the rhythm across all 14 matching reels (120 cut intervals) and the old rule was
wrong. Median interval 1.33 s, p10 0.52 s, p90 4.10 s, longest hold 6.7 s, 47% under 1.3 s. The reels mix
fast hits with long holds; my 1.4-1.8 s band was a summary of the middle, and as a gate it would have
rejected a faithful copy of the anchor reel. `qc.py` now gates the shape: every shot 0.5-2.6 s and the
MEDIAN 1.1-1.9 s, with the median printed in the QC notes. Rule 5 of SKILL.md and the style bible say this.

Also new: `reference_study.py --plan out.json` writes a plan skeleton from a reference reel's own cuts, so
a new reference becomes a starting plan instead of a mood board.

**Test 10 (out/test-26, /downloads/test-26-refrhythm.mp4).** Studied DgjY2NNBLHS, got a 12-shot / 16.71 s
plan with the reference's real durations (0.52-2.60 s), filled it with example-02 panels as placeholders and
cycled lyric lines, rendered and gated: GATE: PASS, median shot printed, lufs -13.3. This is a mechanism
test, not a quality reel - the panels are placeholders against someone else's rhythm.

**What still fails.**
- Because the panels are placeholders, some lines land on art in that test. With real panels drawn for each
  shot's `text_zone`, the same plan would be clean; that is the next real reel.
- The tempo estimate in hook_finder still disagrees with beatmap; motion is still camera-only.

## Cycle 11 — 2026-12-12

**The defect.** Every test reel up to cycle 10 used placeholder lines cycled from an example over a track
they had nothing to do with. That is a template, not an edit, and no gate caught it.

**Changed.**
- New `tools/vocal_align.py`: takes the song's real lines in order plus the real audio and places one line on
  each sung phrase. Phrase boundaries come from energy valleys, not from silence: a song has music under
  every line, so the first version (looking for quiet gaps) found one giant segment and produced a perfectly
  uniform 2.15 s per line - a metronome wearing a lyric track. Valleys are where a line actually ends.
- `qc.py` gains a lyric gate. It FAILS when a plan carries text but declares no lyric source; when the
  audio's sha256 does not match the one the lines were timed against; when the line count does not match the
  number of sung phrases; and when a line does not start on a detected phrase boundary.
- `examples/example-04/` is the first real edit: "Maine Tujhko Dekha" (Golmaal Again) on the reel audio that
  uses that song, lyrics sourced from the published lyric sheet, 8 lines on 8 phrases, 18.4 s.
- Layout fixtures (example-01/02/03) are marked `"fixture": true` so qc reports loudly that the lyric gate
  is skipped, instead of pretending they are real edits.

**What the gate can and cannot verify.** It can prove the words were timed against this exact audio file, that
there is one line per sung phrase, and that each line starts where a phrase starts. It cannot read the words:
a wrong-but-in-order lyric list still passes. Only a person or an ASR pass can confirm the words are right.

**Test 11 (out/test-28.mp4).** 18.40 s, 11 shots, GATE: PASS with the lyric gate active ("8 lines, 8 phrases,
covers 18.1s of the track, hash ok"). Negative tests: the same reel with no `plan.lyrics` FAILS; with a
different track declared it FAILS on both the hash and the phrase boundaries.

**What still fails.**
- The phrase detector split this hook into 8 phrases where the song's own phrasing may have more; a 4.4 s
  segment suggests two lines were merged. It needs a smarter boundary (spectral, not just energy).
- Panels in example-04 are reused from example-03, so a few lines sit on art. A real reel draws panels for
  its own zones.

## Cycle 12 — 2026-12-12

**Changed.**
- `vocal_align.py` no longer forces the phrase count to the number of lines. That forcing was hiding the
  4.4 s "phrase" that was really two sung lines. It now detects every phrase the audio supports (0.9-3.4 s
  each) and, when the count does not match the line list, refuses and prints the detected phrase times so
  the list can be fixed. On the example track it found 13 phrases, not the 8 I had written.
- `examples/example-04/lyrics_source.txt` corrected to the song's own 13-line sequence, re-aligned: 13 lines
  on 13 phrases, 0.05-18.20 s.
- `examples/example-05/` is the first reel with its own panels: 13 panels generated for the 13 phrases, each
  drawn with the negative space its line needs, 16.6 s, gated.
- Archive policy: example panels are stored at 960 px q72-80 and the checkpoint ships as a git bundle, which
  carries the whole history in 17 MB instead of a 27 MB tar.

**Test 12 (out/test-29.mp4).** 16.59 s, 13 shots, GATE: PASS with the lyric gate active ("13 lines, 13
phrases, covers 18.1s of the track, hash ok"), median shot 1.14 s. Ten of 13 lines sit on clean paper.

**What still fails.**
- Three lines still sit on art: the eyes close-up, the eye extreme close-up and the charm close-up are drawn
  so full that the composed hole is thin. Those shots need either a wider composition or the line moved to a
  neighbouring phrase.
- The gate cannot read words; it proves timing against this track, not correctness of the lyrics.

## Cycle 13 — 2026-12-12

**Changed.**
- New `tools/check_zones.py`: scores each shot's declared `text_zone` with the box the words will actually
  occupy and exits non-zero when the zone is busy. It found exactly the three shots I had seen by eye, in
  under a second, before any render. Documented in SKILL.md Step 6 and trap 27.
- Fixed a real placement bug: on bottom anchors (`bc`, `bl`, `br`) the second line was stacked on top of the
  hero word instead of above it, so "Kehna hai" and "nazron ka" printed on top of each other. The rest line
  now stacks above the hero's top edge.
- Regenerated the eyes panel, which had come back with a hard rectangular border that read as a pasted
  collage, and re-paired two panels with the zones their compositions actually left empty.

**Test 13 (out/test-31.mp4).** 13 shots, real 13-line lyric track, `check_zones.py` reports 0 of 13 zones
busy, GATE: PASS ("13 lines, 13 phrases, covers 18.1s of the track, hash ok"), median shot 1.14 s. Every
line now sits on paper, and the two-line stacks read correctly.

**What still fails.**
- "Teri ore dil pheka" on the reach panel sits close to the boy's head - inside the limit, but tight.
- The gate still cannot read words; timing against this track is proven, lyric correctness is not.
- The whip is still a slide, not a smear; motion is camera-only.

## Cycle 14 — 2026-12-12

**Changed.** `entry: "smear"` in `assemble.py`: a real whip-pan instead of the slide. Three frames panned hard
with a horizontal blur (`avgblur=sizeX=40:sizeY=1`), then the untouched shot. ffmpeg's boxblur has no timeline
support, so the head is rendered as its own three-frame clip and the remainder is appended with `concat -c
copy` - same codec, exact join, no re-encode of the whole shot. Frame check at 4.20 / 4.24 / 4.30 s shows the
art smeared and displaced, then sharp by 4.50 s, with the lyric parked and still.

**Test 14 (out/test-32.mp4).** example-05 with smears on shots 5 and 11: 16.63 s, 13 shots, `check_zones`
0 of 13 busy, GATE: PASS ("13 lines, 13 phrases, covers 18.1s, hash ok"). The 2 fps contact sheet catches the
two smear frames mid-blur, which is what a three-frame effect looks like when sampled every half second.

**What still fails.**
- Motion is still camera-only. The smear fixes the transition, not the character animation.
- The gate cannot read words: timing against this track is proven, lyric correctness is not.

## Cycle 15 — 2026-12-12

**Changed.** New `tools/make_reel.py`: one command runs vocal_align -> beatmap -> check_zones -> captions ->
assemble -> qc, stopping at the first failure. It rewrites `plan.lyrics` with the fresh track hash after
aligning, so the lyric gate is always checking the audio that was actually used. SKILL.md and the README now
lead with it; the stage-by-stage commands stay for iterating.

**Test 15.** Ran it end to end on example-05 with the real lyric source: all six stages, GATE: PASS, 16.63 s,
"13 lines, 13 phrases, covers 18.1s of the track, hash ok". Then the negative case - the same plan with only
8 of the 13 lyric lines: it stops at vocal_align, prints the 13 detected phrases, and writes no video at all.

**What still fails.**
- Motion is camera-only; the smear fixed transitions, not character animation.
- The gate cannot read words.

## Cycle 16 — 2026-12-12

**The defect.** Text came in before the word and left before the last syllable. Both edges were being cut on
phrase boundaries, and a boundary is an energy valley that sits in the gap around the line, not on the voice.

**Changed.**
- `vocal_align.py` now locks each line's entry to the phrase's vocal ONSET and its exit to the vocal OFFSET,
  with two named offsets and nothing else: `--lead` (default 0.0 s) and `--tail` (default 0.06 s). Entry gaps
  on example-04 are 0 ms for all 13 lines; exit gaps run -10 to +60 ms.
- `captions_ass.py` no longer fades a line in: `--fade-in` defaults to 0, so the word is up on the frame the
  voice starts. Previously a 40 ms fade meant the text was half-visible before the syllable.
- `qc.py` measures BOTH edges per line against the audio and fails outside -30..+100 ms at entry and
  -30..+300 ms at exit, printing the min/max of each.
- Same class of error found elsewhere: lyric times are in reel time but the detector works in file time, so a
  non-zero `audio_start` shifted every comparison. The gate now shifts the detected times by `audio_start`.

**Test 16 (out/test-35.mp4).** 16.63 s, 13 shots, GATE: PASS - "entry gap: min 0 ms, max 0 ms", "exit gap:
min -10 ms, max 60 ms", lyric gate 13/13 lines on 13 phrases, hash ok. Frame check at 1.20 / 1.30 / 2.45 /
2.60 s: the line appears on the onset frame, holds to the offset, and the next line takes over without a gap.
Negative tests: a lyrics file shifted 120 ms early FAILS on entry; one ending 250 ms early FAILS on exit.

**What the check can and cannot prove.** It proves the lyric file's edges match this audio's own measured
onsets and offsets, so a hand edit, a swapped track or a trim offset cannot slip through. It cannot prove the
onset detector found the true syllable - music under the voice can move its estimate by tens of milliseconds,
and only listening or an ASR pass settles that.

## Cycle 17 — 2026-12-12

**The defect.** Lines sat on faces and hair. Two causes, both structural: the plan's shot boundaries had
drifted off the re-aligned lyric timings (so each line played over the previous panel), and `check_zones`
only measured "is this zone busy", never "is this zone a face".

**Changed.**
- New `tools/plan_from_lyrics.py`: rebuilds the shot list one-shot-per-line from the timed lyrics, so shot k is
  the frame line k plays over. Panels, moves and zones keep their order.
- `check_zones.py` takes hand-labelled face boxes per shot (`faces`) and fails any text box that overlaps one
  by more than 2% of its area. Face boxes are head-only; the ink score stays as a second test.
- Every panel in example-05 now carries its head boxes. Four zones were moved off faces (2 ml, 6 bl, 7 tl,
  10 tr) and three panels were **redrawn** because no zone on them could hold the line: the look-up panel
  (now characters right, left half empty), the wall panel (now bottom-right, top-left empty) and the walking
  pair (now bottom-left, top-right empty).
- SKILL.md Step 6 and traps 30-31 document both.

**Test 17 (out/test-36.mp4).** 13 shots, 16.96 s, `check_zones` 0 of 13 busy and 0 of 13 touching a face,
GATE: PASS with the lyric gate active (entry 0 ms, exit -10..+60 ms). Frame at the midpoint of every line
confirms all 13 sit on paper: /downloads/lines-36.jpg.

**What still fails.** The face boxes are hand-labelled, so a new panel needs its own labels before the check
means anything; there is no automatic face detector in this toolchain (no OpenCV, no paid models).
## 2026-12-12 - main and branch disagree on two gates

- qc.py black-frame check: main (06e5fd3) runs ffmpeg at -v error, which swallows blackdetect's report, so the check cannot fire. integration reads it at info level (commit e36244d). Verified both ways with a clip carrying 0.5 s of black.
- check_zones.subject_mask: main crops with eff = max(zoom, ...), which never crops because zoom is a travel fraction (0.07 means 1.07x). integration uses max(1.0 + zoom, ...) at line 25.
- Reading main and assuming the branch matches cost this lane a cycle twice. Check the commit, not the file name.

## One clock, one plan, and fixtures that cannot lie

Three defects, each of which made an earlier number in this file mean nothing.

**A fixture overwrote the example's song.** `scripts/standin_fixture.sh` used to write `build/hook04.wav`,
which is the file the tracked example-05 plan points at. Running the fixture silently replaced the example's
track, so every later run read lyrics timed against a different recording and every caption looked out of
sync. Two cycles of "plan_rhythm placement bug" were this. The fixture now writes `build/standin-hook.wav`.

**A build artefact was baked into a tracked plan.** `examples/example-05/plan.json` carried
`audio_master_file: out/mix.wav`. `assemble.py` honours that field, so a 20 s plan rendered as a 17.67 s
video cut to whatever `out/mix.wav` last held - another reel's master. Removed from the tracked plan;
`make_reel.py` drops any inherited master and sets its own after mixing.

**The plan had two clocks.** `plan_rhythm` wrote a `start` per shot and capped durations at `--max-take`,
while every consumer - `captions_ass`, `picture_gate`, `typo_check`, `zone_ink`, `assemble` - places shots
by adding up `dur` from zero. The two disagreed by the lead-in (0.11 s) and by every capped shot, so a
caption composed for one panel was measured against its neighbour. Now the durations are derived from the
starts, so adding them up reproduces `start`, and `plan_guard` fails a plan whose two clocks disagree or
whose shot does not contain its own sung line.

**No tool writes the plan it was given.** `make_reel.py` staged a copy under `build/staged-<name>.json`
after it was found to rewrite its input in four places (lyric metadata, rhythm, repair, mastered mix). The
same command could pass and then fail because the second run measured the first run's edits. Every write
now goes to the staged copy, the path is printed first, and `plan_rhythm` / `plan_repair` refuse to write
their input.

**A caption that lands exactly on a cut belongs to the shot that starts there.** `mask_at` compared
`t` against spans built by adding up floats, so 5.52 s (the lyric file's time) was 5.5199999 in the plan and
the line was given the previous panel's zone: `p5_apart` drew a caption at 0.93 ink in a zone composed for
`p4_eyes`. Fixed at the comparison, not by moving the times.

**A fast hit no longer sits under a caption, and the straddle counter counts every crossing.** Hits start
and end a clearance away from the sung phrase, and `caption_straddles` is now computed from the lyric spans
against the shot spans instead of counting only the splits the planner made itself - it used to report 0
while a hit was cutting the last frames off a caption.

**The hold is a gate.** A held take shows one panel while several lines play over it, so that panel must
host every line: if none does, the run stops and names the run, the panel and the ink. It used to shrink the
run until something fit and report success.

**The rhythm fixture has beats to cut to.** `standin_hook.py --accent` puts a percussive hit in every Nth
gap. A track with silent gaps cannot show the study's fast-hit share however good the planner is, and a
track with a hit in every gap has no quiet run, so it cannot show a held take either. The fixture accents
every second gap: 18 shots, median 1.26 s, 6 fast hits (33%), a 2.77 s held take, 0 captions across a cut.

### Why the fixture carries accents, stated where a reader meets it

The gappy fixture's stand-in track puts a percussive hit in every second gap. That is not the statistic being
tuned until it passes: a fast hit is a shot of 0.12-0.5 s placed on a percussive moment, so a track with
silent gaps has no moment to place one and cannot show the share however good the planner is. A track with a
hit in every gap fails the other way - every gap becomes a hit and there is no quiet run left for the held
take, which is the other half of the study's shape. Accenting every second gap is the smallest change that
leaves both halves reachable, and the two fixtures then divide the work: the dense one proves the pipeline
survives a song where the shape is impossible without cutting a phrase (it stays red on rhythm_gate, by
design), and the gappy one shows the shape itself.

The gappy fixture's 33% needs the same qualifier as its accents: those six fast hits are 0.30 s filler shots
with no lyric sitting in instrumental gaps, while a reference fast hit is a cut under a continuous vocal with
the words running across it. The fixture shows the machinery reaches the band's shape when the track offers
percussive moments; it does not show the references' fast cutting under a running vocal, which the planner
cannot do yet.

## The face gate was dead, and turning it on found a stale box

`zone_ink` now checks that a caption's drawn glyph pixels never land inside a declared face box, with the same
transform the renderer applies. The branch was dead before this: `check_zones` forwards placement to
`zone_ink`, and its own face cases were skipped as "scoring retired", so nothing has been checking faces at
all. Ink cannot see a face in this style - the skin is bare paper, so a smooth cheek scores clean - which is
why the boxes are declared in the first place. The case that proves the branch is load-bearing is
`tests/test_gates.py::test_zone_ink_fails_a_caption_that_lands_on_a_declared_face`: it passes with the branch
and fails when the face term is removed from the verdict (checked by removing it).

It found a stale declared box immediately: line 10, "Teri beauty / ka nasha hai" at 13.67s, has 5% of its
glyph pixels inside `p8_wall`'s declared box `[[0.35, 0.30, 0.45, 0.50]]`. The frame at 13.75s shows the
caption on clean paper in the top left and the two characters in the bottom right corner, so the box is
describing a panel that does not exist: it starts at x 0.35, across an empty middle.

**State, stated plainly: the documented run FAILS `zone_ink` on that line until the declared face boxes are
corrected. Nothing in this repository is green on that path tonight.**

`tools/face_boxes.py` is the re-derivation, and it is not finished. Two methods, both drawing an overlay so a
box can be looked at:
- `--method dark` (default) takes the figures' dark mass - hair, skirts, trousers - because edge density
  finds the scenery too and a box around "everything drawn" covers most of the frame. Verified by eye on
  `p8_wall`: the box sits on the two characters and the tree, and leaves the caption's half of the frame
  empty. That is the box the panel needed.
- It is WRONG on wide shots. On `p13_wide` it starts at y 0.661 and cuts the heads off, because the road's
  dark texture out-masses the hair; a box that excludes the heads protects the wrong region. Growing the box
  up through the hot columns did not fix it (the road's columns are the hot ones).
So the boxes are not applied to the tracked plan yet: one method verified on one panel and wrong on another
is not a measurement to ship. What is needed is a head detector - the head is the top of a figure, not the
densest cell of a frame - and then the same visual proof, panel by panel, before any box goes in.

### The caption that collided with a cloud, and the zone that fixed it

With the face boxes corrected, `zone_ink` failed line 10 on `p13_wide` for a different reason: ink 0.34
against the 0.28 bar, the caption box (x 0.28-0.72, y 0.09-0.34) clipping the cloud's outline, and
`plan_repair` could not move it ("no free panel hosts it, best free 0.685"). The panel has a clear left side
and the cloud sits top right, so the fix was the plan's declared zone for that panel: `tc` -> `tl`. Both
panels of the split pair now carry the line in the top left, clear of the cloud and clear of the figures,
checked by eye on the rendered frames at 13.75 s and 14.20 s. zone_ink is 44 of 44 again.

Nine panels still carry unverified declared face boxes; see BACKLOG.md.
