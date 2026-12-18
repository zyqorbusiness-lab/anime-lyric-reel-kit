# Backlog

Open items, with the mechanism recorded where it is not obvious, so the next person does not have to
rediscover why something is on the list.

## The suite's pre-existing failures

`python3 -m pytest tests -q --ignore=tests/slow` is 15 failed, 75 passed, 11 skipped, 2 xfailed, 1 error, and
that is the same set at 2862133 as at b24fda3 (verified by running the suite in a worktree at each hash and
diffing the sorted FAILED list). None of them were introduced by the clock/staging work; none of them have
been diagnosed individually yet.

- `test_check_zones` (2): the fallback refusing to score without `zone_ink`, and refusing to guess without an ASS
- `test_docs_contract` (3): every tool mentioned in the docs, usage lines advertising only flags they have, every zone documented
- `test_gates` (1): `test_c30_unknown_zone_fails`
- `test_make_reel` (3): the whole chain, the busy zone, the wrong line count
- `test_picture_gate` (3): the real reel, the blank picture, the words never drawn
- `test_qc` (3): the long-shot band, `audio_start` shifting the vocal, the lyric gate on an aligned track
- `test_golden` (1 error): `test_pipeline_numbers_match_the_committed_baseline` - the golden baseline that is already on the queue

## The battery's "shifted 120 ms" case fires a different check than it was written for

The case was written to exercise the entry-gap tolerance. It now trips `plan_guard`'s containment check
("line does not sit inside one shot") first, because the shift moves the caption across a cut, so the case
passes for a different reason than its name says. Caught either way, but a test whose name and mechanism have
drifted apart stops protecting what it was written for.

Two ways to settle it, and the choice is deliberately left open: make the fixture's plan contain its line so
only the timing is wrong (keeps the case testing the tolerance it names), or assert both messages (cheap, but
leaves the case doing two jobs). Do not change a gate to suit a test's name.

## The planner cannot yet cut under a running vocal

The dense fixture stays red on `rhythm_gate` on purpose: 13 phrases with ~20 ms between them leave nowhere to
put a fast hit without cutting a sung phrase and drawing its caption across two panels. The gappy fixture
reaches the band's shape (33% of shots under 0.7 s) but its fast hits are 0.30 s lyric-less fillers in
instrumental gaps, while a reference fast hit is a cut under a continuous vocal with the words running across
it. Fast cuts under a running vocal are the next thing to build; neither fixture demonstrates them.

## The dense fixture is the only place a caption sits under a running vocal

Which means any future work on fast cuts under the vocal has to extend the DENSE fixture, not the accented
one: the gappy fixture's fast hits are lyric-less gap fillers, so it cannot show a caption running across a
cut at all. If the new capability is proven on the accented fixture instead, the only fixture that could
demonstrate it is the one that is red by design, and the proof would not exist.

## Nine panels still carry unverified declared face boxes

Four panels were corrected by hand and each was drawn over the frame and looked at before it went in
(p8_wall, p13_wide, p4_eyes, p12_eye). The other nine are as the redraw left them and nobody has checked them
against the art. `tools/face_boxes.py` exists to derive them and is not shippable: it takes the figures' dark
mass, which is right on close shots and wrong on wide ones - on p13_wide the road out-masses the hair, so the
box starts at the knees and leaves the heads out. A head is the top of a figure, not the densest cell of a
frame. What it needs is a head detector, then the same draw-and-look proof panel by panel. Until then the
nine are unverified, and that is stated rather than assumed.

## The 13 failures and 1 error, each with its cause

Named, not fixed: every one of these is a mechanism question and several are test fixtures that no longer
describe the code. The failure set is identical at 2862133 (verified by running the suite in a worktree at
each hash), so none of it is new.

- `test_check_zones::test_without_an_ass_it_refuses_to_guess` and `test_the_fallback_refuses_to_score_without_zone_ink`:
  check_zones now refuses at plan load through plan_guard, so its own "cannot verify placement" and
  "refuses to score without zone_ink" messages are unreachable. Two refusal paths, one dead. Same treatment
  as the eight deleted tests: re-point at the guard's message or delete.
- `test_docs_contract::test_every_zone_the_tools_accept_is_documented`: the test reads `captions_ass.ZONES`;
  the zone vocabulary lives in `typo_metrics.ZONES` now. The module moved, the test did not.
- `test_every_tool_is_mentioned_somewhere_in_the_docs`: `assemble_vertical.py` (the 9:16 lane) is in neither
  SKILL.md nor README.md.
- `test_every_tool_usage_line_advertises_only_flags_it_has`: grade.py's docstring usage line advertises
  `--plan` in a form the top-level parser does not accept, because `--plan` belongs to the `measure`
  subcommand. The contract test parses the docstring against the top-level parser.
- `test_gates::test_c30_unknown_zone_fails`: plan_guard names the unknown zone, but it exits before the JSON
  report exists, and the test reads the report. The zone IS named, on stderr.
- `test_make_reel::test_a_busy_zone_stops_the_run_before_anything_is_rendered` and
  `test_a_wrong_line_count_stops_at_the_aligner`: both die on `Media.shots_durs`, an attribute the conftest
  fixture no longer has. Fixture API drift; the tests never reach the behaviour they name.
- `test_make_reel::test_one_command_runs_the_whole_chain`: the pipeline runs and then grade rejects the
  fixture reel on two numbers - grain 0.0 (band 2.5-5.5) and saturation 0.596 (band top 0.58). The fixture's
  panels are synthetic flat fills: no grain to measure and one saturation mode across every panel.

  RULED (main, 23:52): do not exempt the gates and do not weaken the test to "the pipeline runs" silently.
  Scope it to what it names - it is a PIPELINE test, so it asserts the stages run and hand off, and it must
  not assert the style gates on a fixture that has no grain and one saturation mode by construction. Say
  that in the test's own docstring in one sentence, and keep the style gates asserted where a fixture can
  satisfy them. A flat fill proving the plumbing is fine; a flat fill graded as if it were art is the thing
  to stop. Not implemented yet.

  Housekeeping on the rest of this list (main, 23:52): fix each by asserting the property or the current
  mechanism, never by deleting the coverage.
- `test_picture_gate::test_a_real_reel_passes_and_every_shot_shows_its_panel` and
  `test_a_reel_with_the_words_never_drawn_fails`: both pin the exact string "16 of 16 shots show their own
  panel"; the pipeline fixture now produces 19 shots because make_reel re-cuts at the lyric lines. Count in a
  message, same class as the two already rewritten to assert the property.
- `test_qc::test_audio_start_shifts_the_vocal_into_reel_time` and `test_lyric_gate_passes_a_track_timed_by_the_aligner`:
  qc rejects lyric line 0 at -0.4s with "does not sit inside the shot(s) drawn for it". The fixture's hook
  starts mid-phrase, so the first line legitimately begins before reel time.

  RULED (main, 23:52): clamp the start to zero and print it as a note, do not fail it - a reel legitimately
  begins mid-phrase and the caption should be on screen at frame 0 with the words already running. Two
  conditions: the clamp applies only when the line's END is after reel time (a line that ends before the
  reel starts is orphaned and must still fail - that is an authoring error, not a hook), and the note must
  say the line was clamped and by how much, so a reader sees the reel opens mid-word rather than being told
  nothing. A caption not visible at frame 0 is still a failure. Not implemented yet.
- `test_golden::test_pipeline_numbers_match_the_committed_baseline` (error): it needs the pipeline's numbers,
  and the pipeline fixture fails at grade for the reason above.

## Golden fixture: the pipeline plan still fails zone_ink on one panel
The pipeline fixture now cuts start-to-start on the lines vocal_align returns, so qc's lyric gate passes and
the reel reaches zone_ink. zone_ink then fails two lines at 13.14 s on `p10.jpg`: ink 0.42 under the drawn
box (x 0.09-0.70, y 0.08-0.37), against 24 of 26 boxes clean. The panels come from `fixtures_media.make_panel`,
whose subject sits at 0.625-0.825 of the width for `variant % 5 == 0`, so the caption box's right edge lands
on the subject. Two honest ways out: draw the fixture's panels with the subject further right (a fixture
change, and the picture gate still needs them distinct), or shrink the fixture's caption box so it stops
before the subject. Neither is done; `test_golden` errors until it is, and its baseline has not been
regenerated.

## The three older examples cannot be rendered as shipped
Ran each once at d444d04 with its own plan, its own lyrics file and its own hook: all three stop at
vocal_align, because the lyric file and the hook disagree about how many phrases the track has.

    example-01  build/hook.wav    14 phrases detected,  8 lines given
    example-02  build/hook02.wav  13 phrases detected, 11 lines given
    example-03  build/hook03.wav  14 phrases detected, 12 lines given

This is not caused by removing `fixture: true` - vocal_align runs whether or not the marker is there, so
these examples were already unrenderable. It matters because SKILL.md names example-02 as the reference
implementation to copy. Fixing it means either re-timing each lyrics file against the hook it ships with
(vocal_align will not do it when the counts differ, by design) or re-cutting each hook to the line count its
example declares. Not started: it changes the examples' content, and the line counts are the user's material.

## The sparse-panel comparator cannot separate example-02's shot 9, and that is measured, not assumed
Shot 9 of example-02 is declared as `p10_wide` and `picture_gate` scores it 0.22 against a 0.35 bar. The frame
IS that panel: at 12.9-14.1 s the frame's edge map matches `p10_wide` better than any other panel.

What it cannot do is separate it from `p11_walk_away`, the next shot's panel, which is the same road with the
same two figures a step further on. Measured on the edge grid the gate uses (320x180, panel cropped to the
sampled zoom):

    frame at 13.5 s   p10_wide 0.17   p11_walk_away 0.15   p9_hand_in 0.10
    frame at 14.1 s   p10_wide 0.14   p11_walk_away 0.17   p9_hand_in 0.10

At 640x360 the wrong neighbour wins outright (0.14 against 0.08), so this is not a resolution problem, and an
ink-box crop made the right panel score lower still (0.14). Two sparse near-duplicate panels have less
separating them than the grain does.

So no threshold, crop or resolution change passes the right panel and fails the wrong one here.

What did work is a second sampling point. `picture_gate` now scores each shot twice - 0.02 s in, where the
frame is closest to its panel, and at 80% of the shot - and lets the sample with the most decisive margin
decide (own score minus the best other panel). Measured:

    example-02, shot 9 as declared (p10_wide)      0.396 at the start, 0.136 at 80%   PASS (11 of 11, min 0.38)
    the same reel with shot 9 declared as p11      0.231 at the start, 0.171 at 80%   FAIL (0.34 < 0.35)

The margin between the right panel and its near-duplicate is 0.04 with the bar at 0.35 - thin, and worth
knowing: the gate catches this pair, but not by much. Choosing the most decisive sample rather than the
highest score is what keeps the synthetic fixture honest, whose panels are near-identical by construction and
whose start sample lifts a neighbour as much as its own panel.

## The exact-onset stand-in fixed the sync control and changed the rhythm fixture
`tools/standin_hook.py` now places each phrase exactly on the lyric file's declared span instead of on an even
grid. That was the right control: with the tone on the words, a caption that lands late is a defect and
nothing else. Two consequences, both measured on the same day:

- example-02: picture_gate PASS, qc's lyric gate fails on ONE line at the exact edge of the documented exit
  tolerance - "line 5 disappears 30 ms BEFORE the voice stops (text out 8.44 s, voice ends 8.47 s)". Entry
  gaps 0-50 ms, exit gaps -30..+10 ms over 11 lines and 11 phrases, hash ok. The 30 ms is the phrase detector's
  estimate of where the stand-in's tone ends, not the reel leaving early: the caption leaves on the declared
  end. [WRONG, and corrected: on the frame grid this reel passes qc with entry 10..50 ms and exit -20..+20 ms.
  The 30 ms was the plan's fractional shot durations drifting the render away from the plan, not the phrase
  detector. Any "fixture artifact" written before the frame grid is suspect for the same reason.]
- example-05, the documented path: rhythm_gate now FAILS. 16 shots, median 1.23 s, 25% of shots under 0.7 s
  against a 30% floor (it was 22 shots and passed). The even grid gave beatmap.py a different beat grid, and
  cut_under_vocal split fewer lines under the vocal.

So the stand-in is doing two jobs - sync control and rhythm fixture - and they pull apart. The open question is
whether the documented path should get its fast cuts from a stand-in built for rhythm (accented gaps, as
`--accent` already supports) while the sync control keeps the exact onsets. Not decided here, and rhythm_gate
was not touched.

## Comparator calibration, current (two-sample, same-image excluded, rendered reference)
    documented path, example-05, 24 shots
      own-panel score:  min 0.327   p10 0.975   median 0.995   max 0.998
      best-other score: max 0.515   median 0.424
    sync control, example-02, 11 shots
      own:  min 0.425   p10 0.509   median 0.995
      other: max 0.472   median 0.334

An earlier version of this section blamed the documented path's low score on motion blur and put the own min
at 0.334. Both were wrong: the low score was C50 (shots compared against their own picture), and with that
fixed and the reference rendered through the shot's own move, the distribution is the one above. The lowest
honest own score is 0.327 on a 4-frame shot, and the zoom ladder plus frame-aligned sampling is what keeps it
scoring at all.

## C50: the margin rule was degenerate on a third of the documented path
best_other included shots that declare the SAME panel, so on the documented path (9 of 24 shots repeat a panel,
because cut_under_vocal splits a line over a panel already on screen) a shot was compared against its own
picture: the margin was identically 0.000 and max() picked the first sample, the blurriest one. Same-image
shots are now excluded from best_other and ties break toward the higher own score. The calibration below was
re-measured after that, and after the reference became a rendered one.

## Rendered reference: the gate compares like for like, with four limits
The reference for a shot is now the declared panel put through the shot's own move and zoom at the sampled
frame, so a `slam`'s upscaled softness is on both sides. Limits, written here so the next reader does not have
to rediscover them:
- Two panels that render within noise of each other are indistinguishable at that crop, and the honest output
  is to say so rather than pick one. On this tree the near-duplicate pair is example-02's p10_wide/p11_walk_away.
- The reference is computed by picture_gate's own `z_at`, mirroring assemble.py's expressions rather than
  calling them: if both sides came from assemble's code, a bug there would be invisible to the gate.
- A severely blurred frame is a diagnostic, not a decision - the gate says the frame is soft and why.
- It costs about 0.2-0.5 s per distinct panel, which is why the whole gate went from ~7 s to ~20 s on 24 shots.

## Near-duplicate panels are judged on the panels, not on rendered frames
Fixed crop, fixed zoom, same edge comparison, no render: deterministic, milliseconds, and a verdict about the
art cannot depend on the gate's eyesight. Only ADJACENT shots are judged, because reusing a panel across a
split is the edit working. Measured separation on this tree: an identical adjacent pair scores 1.000, the
closest distinct adjacent pair 0.514, so the 0.95 threshold has a wide margin rather than a tuned one. Failing
by default is deliberate - a flag-and-allow would be the silent pass with a sentence attached. The one way to
say yes is `repeat_ok` on the later shot, and then the gate prints that it was accepted by the plan.

## rhythm_gate at 24 shots, 11 cuts under the vocal (first measurement)
    shots 24, median 0.59s, under 0.7s 54%, max 2.12s
    smear entries 3/24 = 12%   flash entries 0
    RHYTHM GATE: FAIL - shot median 0.59s outside the measured band 0.8-1.6s
With the irregular accented stand-in the planner now clears the fast-cut floor (54% against 30%) and breaks the
other side of the band: eleven splits across thirteen lines pull the median to 0.59 s. That is a kit finding in
cut_under_vocal, not a fixture artifact - the split count is not bounded by the median band. rhythm_gate was not
touched.

## The documented path is green again, and what each part of that took
    command: sh scripts/standin_fixture.sh && python3 tools/make_reel.py build/example-05-plan.json \
             --lines examples/example-04/lyrics_source.txt --under-vocal --out out/reel-05.mp4
    exit 0. 23 shots, median 0.80 s, 48% of shots under 0.7 s, picture_gate 23 of 23 (min 0.48),
    qc PASS, grade PASS, audio PASS, rhythm_gate PASS.

Four things got it there, in order of how much they mattered:
- C50: best_other no longer includes shots that declare the same panel.
- The reference is rendered through the shot's own move and zoom, with a +/-4% zoom ladder and frame-aligned
  sampling, so a 4-frame shot's sample cannot land a frame inside its neighbour and the renderer's quantised
  zoom is not read as a wrong panel.
- A split's second half must show a panel that is not on screen at that moment (this shot, and the shots
  either side). Shots 9 and 10 both showing p6_laugh is gone.
- The split count is bounded by the duration distribution, not by taste: each split is taken only while the
  projected shot median stays inside the study's 0.8-1.6 s band. On 13 lines that is 10 splits, 23 shots,
  median 0.80 s - at the floor, which is why the next one is refused. Lengthening the non-split shots cannot
  buy more cuts: the reel's length is the track's.

The study's minimum shot is 0.12 s (reference-deep-dive line 79), 4 frames at 30 fps, so a 4-frame shot is
legitimate material and gets scored, not excused - the "too short to verify" escape I tried is withdrawn.

## The crop bug, and why the absolute bar cannot be the thing that separates
assemble.py's `drift` and `whip` entries scale the frame by 1.12 on top of the zoompan crop, so they have margin
to rotate or slide inside. picture_gate's rendered reference ignored that factor, so on those shots it compared
a frame 12% tighter than the panel it was rendering - example-02's shot 9 scored 0.25 against its own panel, and
the frame was correct all along. Fixed in ref_at.

Distributions with the crop fixed (two-sample, same-image excluded, zoom ladder, rendered reference):

    example-02 (sync control, 11 shots)  own min 0.486  p10 0.981  median 0.997 | other max 0.470  median 0.348
    example-05 (documented, 23 shots)    own min 0.989  p10 0.993  median 0.996 | other max 0.539  median 0.422

The true minimum (0.486) and the worst wrong-panel score (0.539) OVERLAP. No absolute bar separates them: any bar
above 0.539 fails a true shot, any bar below 0.486 lets that wrong shot through. What separates them is the
asymmetric rule the gate already had - the frame must match its own panel, and no other panel may beat that by
more than the margin. So the absolute bar stays low (0.35, below every true score) as a blank-frame floor, and
the margin rule does the discriminating. Raising it to the 0.6-0.75 the court suggested would fail true shots,
which is why it was not raised.

## The comparison set was declared-only, and that let a wrong panel pass
The gate compared a frame against the panels OTHER SHOTS DECLARE. Substitute one shot's panel and the true panel
is declared nowhere, so it never entered the comparison: shot 15 of the documented path, declared as p8_wall,
passed at 0.54 while the frame was p9_charm. The near-duplicate rule caught the court's first attempt only by
accident, because the substituted panel happened to be adjacent.

The comparison set is now every panel image in the plan's panel directories, compared through the shot's own move
and zoom. The true panel is always in it, so the documented path's true minimum went from 0.48 to 0.99 and the
court's case fails: "shot 15 matches p9_charm (1.00) better than its own (0.54)". Cost: the documented path's
gate run went from ~20 s to ~40 s (24 shots, ~13 panels, two samples).

The full substitution sweep, `scripts/wrong_panel_sweep.py`, one run per substitution, every shot of both
examples: 33 substitutions, 33 failures, none passed. The margin rule now carries the decision the absolute bar
cannot - which is the whole reason the bar stays at 0.35.

## The sweep covered 33 of 383 substitutions, and three of them passed
The sweep above was wrong about its own coverage, and the number it printed is the reason nobody could see it.
It substituted `others[0]` - the FIRST panel in the pool that was not the shot's own - once per shot. 21 + 11
shots is 33 runs, and every one of them used the same wrong panel. It reported "33 substitutions, none passed",
which reads as "every shot against every other panel" and was 8.6% of the cross product on a 14-panel and an
11-panel directory.

The court's sweep found what the subset missed, all three on the documented reel:

| shot (0-based) | true panel | declared | own / best rival | what happened |
| --- | --- | --- | --- | --- |
| 18 | p13_wide | p5_apart | 0.342 / 0.367 | PASS: the wrong panel scored higher than the true one |
| 7 | p5_apart | p4_eyes | 0.785 | panel check passed; failed only on the adjacency rule |
| 17 | p5_apart | p9_charm | 0.374 / 0.388 | PASS by the same overlap |

Two of those numbers are the whole lesson: at a frame inside an entry smear, the TRUE panel scores 0.34 while a
wrong one scores 0.37. No bar separates that, and the margin rule cannot help when the true panel is the lower
number. The failure was not the bar - it was where the frame was sampled.

### What changed
1. **The sample is chosen by the picture, not by the claim.** It used to be chosen as the sample where the
   DECLARED panel beat the best rival by the most - so a wrong declaration could steer the gate to a frame
   where nothing matched. Shot 18 did exactly that: at its sharp frame the honest score is 0.98, and the
   substitution run picked a blurred frame where own 0.35 and rival 0.33 were the best numbers available. The
   sample set is now the sharpest of six candidates inside the shot's own frame span (gradient energy measured
   on the render, no reference built), plus the 80% frame, plus the first frame on a sparse panel; the sample
   that decides is the one with the highest match ANYWHERE in the pool, ties to the sharper frame. A
   substitution cannot move the sample any more, because the sample no longer depends on the declared panel.
2. **A third verdict, for the case the scores cannot decide.** `verdict_of` returns blank / wrong / unreadable /
   ok. Unreadable is "own and the best rival are both under 0.60 and within 0.05 of each other": the gate
   prints "these panels cannot be told apart at this frame" and FAILS. It fails closed rather than passing a
   coin flip, and it is a different claim from "wrong panel", so it gets its own name. The 0.60 floor is not a
   tuned threshold: the honest scores on the sync control run down to 0.486 (shot 9, whip entry) and wrong
   panels have scored as high as 0.539, so below 0.60 the absolute number says nothing and only the margin can
   decide. A weak frame whose own panel still wins by more than the margin is NOT refused - example-02 shot 9
   is 0.49 against 0.28 and stays green, which is the difference between "weak" and "undecided".
3. **The sweep runs the whole cross product and prints the count.** `picture_gate.py --sweep` judges each
   shot's frame against every panel in the pool in one run, through the same scoring and the same verdict the
   reel is judged by, and prints "substitutions run: N = S shots x (P-1) other panels in the pool (P panels)".
   `scripts/wrong_panel_sweep.py --verify N` then takes N of those substitutions through the real command line,
   one gate process each, because a cross product computed in the same process as the gate is the gate grading
   its own homework.
4. **The references are cached per run**, keyed on (panel, zoom rounded to 0.01), because every shot compares
   against every panel and the same crops were being rebuilt once per shot per sample. Measured on the
   documented path: 112 references built, 672 reused (86% hit rate), gate run 40 s -> 13 s. The cached arrays
   are copied before the caption mask is applied - zeroing a shared reference in place would corrupt every
   later shot that asks for the same panel and zoom.

### The result at this head
- Cross product: 273 substitutions on example-05 (21 shots x 13 panels) + 110 on example-02 (11 x 10) = **383,
  none passed**. 38 caught as "wrong panel", 345 as "blank/unrelated", 0 refused as unreadable, 0 passed.
- Real CLI, end to end: 6 sampled substitutions (seed 11) all caught; plus the court's three cases, each now
  failing on the panel check itself rather than by adjacency: shot 18 declared p5_apart own 0.30 (blank),
  shot 17 declared p9_charm own -0.11, shot 7 declared p4_eyes own -0.08.
- Documented path at this head: 21 shots, median 0.90 s, 48% under 0.7 s, picture_gate 21 of 21 (min 0.99),
  qc, grade, audio and rhythm all PASS.
- example-02: picture_gate green, 11 of 11, min 0.49 on shot 9's whip entry; qc still red on the 30 ms line,
  which is the documented fixture artifact. It is not a gated result and is not called one. [SUPERSEDED: since the
  frame grid, example-02 passes qc - entry 10..50 ms, exit -20..+20 ms. The 30 ms was frame drift, not the phrase
  detector, and the fixture-artifact explanation was wrong. It now stops at grade instead, on the panels' own paper
  spread of 36 dE76 and a 0.996 highlight on p8_eye_left.]

### Found while doing this
`tests/test_picture_gate.py` defined `test_z_at_agrees_with_the_framing_assemble_actually_produced` and
`test_two_adjacent_shots_with_the_same_panel_fail_unless_the_plan_says_so` twice each. The second definition
silently replaced the first, so two tests were never run and the suite count was two higher than the tests it
actually executed. Both pairs are now one test each, keeping the stronger assertions.

## The gate's frame boundaries were one frame behind assemble's, and that scored a correct shot as blank
`picture_gate` built each shot's frame span by adding `round(dur * fps)` per shot. `assemble.py` builds it from
the CUMULATIVE start time - `round(start_i * fps)` to `round(start_{i+1} * fps)` - and the two models part
company as soon as the per-shot rounding errors accumulate. On the 13-shot fixture they first disagree at shot 9
and are one frame apart from shot 12 on: the gate thought shot 12 started at frame 489, the render started it
at 490.

One frame was enough. Frame 489 is the LAST frame of shot 11, so the sample the gate took for shot 12 was a
clean picture of p12_eye (0.997 against p12_eye, 0.02 against the declared p2_glasses) and the gate reported
"shot 12 does not show its panel: a blank or unrelated frame" on a render that was completely correct. With the
sample chosen by "the highest match anywhere in the pool", the gate actively preferred that frame, because a
frame of the neighbouring shot matches its own panel better than any frame inside the shot matches anything.

Both halves are fixed: the gate now uses assemble's cumulative boundary arithmetic, verbatim, and the sample
candidates are clamped inside the shot's own span. The same fixture now reports 13 of 13, min 0.99.

The lesson is in the boundary comment and worth repeating here: a boundary one frame early is not a small
error, it is the wrong picture, and a sampling rule that picks the most legible frame in a set is only safe if
every frame in that set is inside the shot.

## Honest scores before and after the sampling change, because a sampling change can buy its wins from the wrong side
| measurement | decisive-sample (before) | sharpest-of-six + pool-max (after) | after the boundary fix |
| --- | --- | --- | --- |
| documented path, own-panel min | 0.98 | 0.99 | 0.99 |
| sync control (example-02), own-panel min | 0.49 | 0.49 | 0.54 |
| 13-shot fixture, own-panel min | not reached (the chain stopped at check_zones) | 0.02 | 0.99 |
| cross product, substitutions that passed | 0 of 383 (subset sweep was 0 of 33) | 0 of 383 | 0 of 383 |
| caught as "wrong panel" / "blank" | 34 / 239 | 32 / 241 | 32 / 241 |

Honest scores went up or stayed level and the wrong-panel separation did not move: the sampling change did not
buy its detections from the honest side.

## Every number written before the frame grid is suspect
Every number written before the frame grid was measured against a reel whose shot boundaries could sit a frame
off the plan, and the ones quoted most often are the most likely to have been quoted from a stale run. Three
went today: the sync control's "30 ms fixture artifact" (it was frame drift; the reel passes qc now), the copy of
that claim in this file, and README's under-vocal line "22 shots, median 0.94 s, 41%" (the measured run is 21
shots, 0.90 s, 48%). When a number from before 63dac00 is quoted again, re-measure it on frame-grid artifacts or
say which timebase it came from.

## What each grade band gates, at which quantile, and why that is the quantity it was measured on
Two of grade's bands were being applied to a statistic they were never derived from. Both are fixed in the gate,
neither band moved.

**Shoulder.** The study's band is p99 0.905-0.979 per frame, 14 reels, 8 frames each (reference-deep-dive section
7). The gate read p99.9 over every 4 fps frame and applied that band to it - a quantile mismatch in both
directions: at p99.9 the 0.895 floor is met by almost anything, and a p99 ceiling cannot judge a p99.9 reading.
The sync control's 0.992 against 0.985 was that mismatch, not a blown highlight. The gate now reads the MEDIAN of
the per-frame p99, because the study records one number per reel while this gate reads 63-71 frames, and the max
swings 0.040 on sampling alone (documented reel: 0.820 over 8 evenly spaced frames, 0.860 over 71) against a 0.01
slack. Max and p99.9 are printed as reported numbers and no longer claim to be gated.

At the honest quantile the two reels are: documented 0.773 median (FAIL, floor 0.895), sync control 0.932 (PASS).
The documented reel is short at every aggregate - median 0.773, max 0.860, pooled 0.773 - so this is a finding
about the reel's highlights, not a sampling artefact.

**Hue.** BANDS["hue_spread_dE"] = 5.0 was justified by a plan-level measurement (example-05's own panels read 3.99
when it was set, 2.24 now) but applied to rendered frames, where the anchor's per-channel gain stretches
example-02's 4.58 to 7.84. The gate now judges the plan's own panel spread - the quantity the band came from -
and prints the rendered spread as a reported number. If "one paper hue per reel" ever turns out to mean the
rendered reel, 5.0 has to be re-derived from reference renders, and the reference reels are not in this tree.

**The art job that follows from the shoulder red**, sized per panel from the frame-grid reel (per-shot p99,
median over the shot's frames): at or above 0.895 - p3_lookup 0.929, p6_laugh 0.912, p4_eyes 0.906, p9_charm
0.906, p12_eye 0.906. Below it - p2_glasses 0.894, p11_walk 0.876, p13_wide 0.859, p10_walk 0.847, p8_wall
0.804, p5_apart 0.763. Six panels carry no lit core. Measured on one of the lit ones, the vignette costs 0.041
of p95 (0.965 without it, 0.924 with it) and the study's own reference is corner/centre 0.75-1.06, median 0.92
against our 0.887 - so the vignette is faithful and is not the deficit. What the six need: about 5% of the frame
at luma 0.93 or above in the central field, in the highlight family (a specular, a lit rim, a white collar, a sky
patch), which is what the five lit panels already carry.

## The sync control is green through grade and stops only at rhythm
At 398e7f1 the sync control passes picture_gate (11 of 11, min 0.54), qc (entry 10-50 ms, exit -20..+20 ms),
grade (plan hue spread 4.58 against 5.0, median per-frame p99 0.932 against 0.895-0.985) and audio_qc, and stops
at rhythm_gate: "only 0% of shots are under 0.7s; the references run >= 30% fast hits". All eleven shots are
1.43 s because `scripts/example_fixture.sh 02` builds one shot per sung line - the fixture exists to prove sync,
not cut rhythm, and it has no fast hit to have. Everything this control used to fail was either frame drift
(the 30 ms) or a band applied to the wrong statistic (hue, shoulder); neither was ever a defect in the reel.

## The paper above the vertical band was the panel's own strands, tiled there
The vertical stage is built by taking the flattest 240 px patch of the panel's own paper and TILING it over the
1080x1920 page, so the shelves carry the panel's texture instead of a flat fill that reads as a tonal step at
4/255. `paper_patch` chose that patch by lowest pixel sd alone. On p4_eyes - a close-up with hair across the
whole frame - the flattest patch still contained strands, and tiling repeated them into the paper above the band:
measured on the stage, before any zoom, 0.018-0.021 of edge pixels at y 490-525 against 0.0000 at y 500-510 where
the tiled patch happened to land flat. The zoomed frame then read as ink at 490-525 with the band's mass starting
at 530, which the render gate reports as "the paper above the band is not clean at y 532".

The patch now has to be clean as well as flat: `edge_frac <= 0.002`, or the shelves fall back to the panel's own
paper colour. Do not loosen 0.002 to make a panel pass - a flat shelf is a tonal step the eye can read, a shelf
with someone's hair tiled into it is a defect that only the render gate sees, and it cost a full cycle to trace
because the stage measurement is the only place it is visible. And do not exempt the panel from the gate
either: p4_eyes is full-bleed in the vertical reel now, which is the right composition for a close-up, but that
must not become the way a panel avoids being checked - see below, and note that full-bleed on a 16:9 panel is a
2.67x upscale with two thirds of the drawing cropped away (measured further down).

## The vertical text check measures ink in the box, not glyphs
`check_vertical`'s post-render text test crops the line's box and asks whether there are ink edges inside it
(0.02 of pixels). It does not compare against the ASS mask, so a box that overlaps the art band could pass with
no words in it at all - the band's own lines are ink. It is sound today because every box the vertical plan
places sits on paper, and the shelves are measured clean separately. Do not put a caption box next to the band,
or on a native full-bleed shot, without replacing this with a glyph check like picture_gate's. On a native shot
there is no ink-in-box check at all in the first version of this - the gate skipped the shot before any test ran,
so the risk there was not ink passing for glyphs, it was that nothing was measured. A native shot is now held to
the text-in-box test on the panel's own ground (the whole frame is the panel), and the render table prints
"full-bleed (no band) text <ink>" for it so the difference is visible rather than absent.

## The vertical glyph mask is 320x180, so one pixel is about 0.9% of a short line
`picture_gate.text_mask` renders the ASS at 320x180 and the vertical gate counts core strokes there. A short
line gives a few hundred mask pixels, so a single pixel is worth about 0.9% of the sample and a line that sits
near the 0.55 bar would be noisy. It is not near the bar today: correct renders read 0.84-1.00 and a missing
caption reads 0.00, so the margin is the discrimination. If a shot ever lands in the 0.5-0.6 range, raise the
mask resolution rather than lower the bar.

## `layout: native` on a 16:9 panel is a 2.67x upscale and a 68% crop, and the plan now says so
p4_eyes, the kit's own full-bleed example, is 1280x720. `assemble_vertical.stage_native` cover-fits, so
`max(1080/1280, 1920/720)` = 2.667: the panel is scaled to 3413x1920 and centre-cropped to 1080x1920. That keeps
405 px of its 1280 px width - 32% of the drawing reaches the frame, 68% is discarded - and every surviving pixel
is interpolated up 2.67x. That is what the full-bleed shot in the vertical test reel has been all along.

SKILL.md taught the flag with the opposite premise ("the panel is already tall art and covers the whole frame"),
which the kit's own example contradicts: a reader who followed the guide on a landscape panel got a crop they
were never told about. The sentence is now what the code does, and `plan_vertical.py` prints, per native shot,
the scale it applies and the share of width and height that survives, plus one notice naming the worst native
shot. It is a notice, not a gate - the render gate still judges the frame it made, and no threshold was added,
moved or relaxed. It prints at plan time because the cost is invisible afterwards: a 2.67x upscale of line art
reads as slightly soft line work, not as a mistake, and the only person who can say whether that suits a shot is
the one choosing the composition. `--panels` builds genuinely tall 1080x1920 panels and reports x1.00 / 100%, so
the honest path sits next to the cheap one in the same log.

What this does not settle: whether p4_eyes should be native at all. Full-bleed is what a close-up wants (no
shelves, and its flattest 240 px patch carries 0.0054 of ink, which is why the tiled shelves read smoother than
its neighbours'), but two thirds of the drawing is being thrown away to get it. That is a composition decision
and it belongs with the panels' lighting pass, not here.

## The vertical chain writes its re-timed lyrics into the plan you passed when that plan is already vertical
`make_reel_vertical.py` stages a vertical copy only when the plan it is given is not 1080x1920. Hand it a plan
that is already vertical and `work = a.plan`: `vocal_align` and `plan_from_lyrics` write the timed lines and the
re-timed shots straight back into that file. It is the right behaviour for the common case (a 16:9 plan gets a
copy, the original is untouched) and it was documented as an unconditional promise. SKILL.md now says when the
copy happens and that an already-vertical plan is edited in place. Do not make it always copy: a staged copy of a
plan the caller already owns is a second file that drifts from the one they edit.

## The paper share is 65% against the bible's 25-45%, and it is a separate gap from the shoulder
Measured by `grade.py measure` on the documented run at e3b2984 (out/reel-05.mp4, stand-in fixture): paper
share 65%, ink share 6%, clipped 0.0%, against the bible's video bands of paper 25-45% and ink 10-25%. This is
reported, not gated, and it is not the same defect as the shoulder.

Why it is high: the reference frames carry two more tones than our panels do - a paper highlight family
(#F0D8C0 / #F0F0D8, 9-16% of the frame, median 10%) and a paper shadow (#D89048, median 2%) - so their paper
share is broken up by tone, while our panels are one flat paper with thin line art on top. Nothing about the
timing, the words or the composition is involved.

Two ways out, both for later, neither free:
1. Art: draw the panels with the study's own two extra tones (a lit area and a shadow area inside the paper
   family). That is what the references have, it lands the share in band, and it changes no composition - but
   it is a redraw of every panel, so it belongs to a panel pass, not to a lighting fix.
2. Grade: split the paper into core and highlight tones in the render instead of the art. Cheaper, but the
   anchor is one per-channel gain to #F0A860 and the hue gate reads the paper mode, so a second tone moves the
   paper reading and needs its own measurement before it is trusted. Do not assume it is a small change.

Do not solve this by recomposing approved art, and do not treat the shoulder fix as having fixed it: they are
different measurements of different things.

## The shoulder floor cannot be reached by lighting these panels: the paper family tops out at 0.858
The grade gate needs the median per-frame p99 of relative luminance at or above 0.895. Measured on the six
dark panels at e3b2984: near-white (Y >= 0.895) covers 0.17-0.74% of the frame, and the p99 needs about 1% of
the frame up there. The study's own paper-highlight colours cannot supply it: #F0D8C0 is Y 0.714 and the
brightest of the family, #F0F0D8, is 0.858 - under the floor by construction. The reference reels reach
0.905-0.979 with near-white *area*: lit clouds, white collars, the whites of eyes, over roughly 1-3% of frame.

Three things were tried and measured before this was written down, and all three are wrong for a reason:
- A soft radial patch of light in the empty sky: p99 0.939, and it reads as a bloom. This style has no
  halation (references/grade.md: the ring outside a dark stroke measures DARKER on 11 of the 14 reference
  reels), so a soft glow is the one thing that cannot be added to it.
- A luminance lift of the drawn whites: p99 0.939, but it whitens bare skin - p11_walk's legs go white, which
  reads as stockings - and flattens hair, because in this style skin IS paper and the drawn whites are the
  same value as skin highlights.
- The same lift gated on saturation so paper and skin stay put: skin survives, hair still flattens in the
  close-up, and p5_apart only reaches 0.864, because its whites are two small clouds.

So the honest fix is white AREA, not a curve: a drawn cloud in the empty sky of the panels that are short, or
white garments as the references have. Both are art additions and both are the user's call. The pass that does the
white-area route is `tools/panel_light.py`; it pastes a cloud the set already drew and lifts only that
cloud's own fill, so nothing already drawn moves.

## Recorded exception: the shoulder, 0.839 against 0.895 (named, not silent)
This build ships with **one recorded exception**. It is not a quiet failure and it is not a lowered threshold:
the floor does not move.

- **Every gate passes except the shoulder.** Timeline, zone ink (26 of 26 drawn caption boxes), the picture gate
  (21 of 21 shots show their own panel, every lyric line dark under the ASS mask), qc, audio and the grade's
  paper, ink, hue, saturation, vignette and grain readings all pass on the documented path.
- **The shoulder reads 0.839 against a floor of 0.895.** Measured by `grade.py measure` on `out/reel-05.mp4`
  from the documented command, stand-in fixture, every frame at 4 fps with cut frames dropped.
- **That floor is the median of fourteen reference reels**, measured the same way
  (`references/shoulder-recheck.md`). Three of the fourteen fall below it - Dgt5LuNtg7Q 0.664, Dgt6ZK1gU2D
  0.857, DgooGlXz1XM 0.880 - and the median of their medians is 0.906. A reel at 0.895 is a typical reference
  reel, not a minimum the references themselves meet.
- **The gap is art-limited.** Our central field carries 0.16-0.38% near-white against a reference median of
  3.4%. The vignette correction (0.12 -> 0.08, grade.md) recovered 0.025 of it; the rest needs near-white AREA
  in the central field, which means new panels or white garments on the figures. Neither is in this pass: the
  garment pass was built and measured and it adds whites where the render takes them back, and the cloud pass
  only reaches the six panels that have real sky.

So: **passes with one recorded exception, named.** If a later cycle wants the last 0.056, it is an art decision
(new panels, or white garments on the characters), not a grade value, and 0.895 does not move to meet it.
