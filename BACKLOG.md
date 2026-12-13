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
  end.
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
