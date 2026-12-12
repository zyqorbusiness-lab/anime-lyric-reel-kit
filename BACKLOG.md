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
