# Traps

1. **Character drift.** Re-prompting the couple each panel changes the face. Fix: one character sheet, every
   panel is an edit of it.
2. **Captions instead of typography.** Same font, same size, bottom-centre every line. Fix: hero/support
   tiers, varied placement, one accent word.
3. **Slideshow motion.** Slow zoom on a still + crossfade = slideshow. Fix: hard cuts, an internal action in
   every shot, whip-pan between two of them.
4. **Text baked into the art.** Image models misspell. Fix: render text in code.
5. **Devanagari garbling.** If the model draws Hindi letters they will be wrong. Roman Hinglish only unless
   you set the Devanagari yourself in code.
6. **Too long.** A 45 s version of this format dies at 12 s. Fix: 15–20 s, one hook.
7. **Colour creep.** One panel comes back in full colour or with a purple/teal grade. Fix: palette gate in
   `qc.py`; regenerate the panel.
8. **Bloom soup.** Adding glow, particles, lens flares to look "premium". The references have none. Fix:
   delete the effect layer.
9. **Wrong beat.** Cutting on every 4th beat regardless of the song. Fix: cut on the energy column from
   `beatmap.py`, not on the grid.
10. **Silent first frame.** Reel opens on black or on an empty frame. Fix: character on screen at frame 0.
11. **Fade in / fade out.** The references start and stop hard. Fix: no fades except a 2-frame white flash.
12. **Line too long on screen.** A 7-word line at hero size runs off the frame. Fix: max 3 words at hero
    size, wrap the rest.
13. **Audio clipped or too quiet.** Fix: loudnorm to −14 LUFS / −1 dBTP in `assemble.py`.
14. **Aspect crime.** Cropping 16:9 into 9:16 cuts heads. Fix: recompose, or pad with paper.
15. **Same shot twice.** Two near-identical panels in a row read as a stutter. Fix: no two shots from the
    same composition back to back.
16. **Effect stack.** Speed lines + halftone + flash + shake all on one frame = mush. One effect per beat.
17. **Fake "hand-drawn" texture.** A grain overlay on a 3D render does not make it line art. Fix: the art
    itself must be ink on paper.
18. **Skipping the gate.** Every failure above is caught by `qc.py` before upload. Run it.
19. **Words on a head.** Auto-placement parks a lyric on hair or a shirt. Cause: the emptiness test reads
    brightness, and pale hair and white shirts are as bright as paper. Fix: score paper by saturation
    (`captions_ass.py`), and score the cropped framing, not the panel.
20. **Words under the crop.** A zone is empty in the panel but the zoom/drift crop pulls a head into it. Fix:
    apply the shot's effective zoom before scoring, or override the zone for that line.
21. **Right-aligned text at the edge.** A "top right" zone built on a centred ASS alignment (`\an8` at x=92%)
    renders half the line off frame, and any width-fitting then shrinks the glyphs to a fraction of hero
    size. Fix: right zones are `\an9`/`\an3`/`\an6`; left zones `\an7`/`\an1`/`\an4`.
22. **Cell scored, glyphs not.** Clearing a line into an "empty" 24%x22% grid cell while the actual text box
    is wider than the cell puts the words back on a head. Fix: score the text rectangle, not the cell.
23. **Trying to keep words off faces with a colour mask.** In this style the skin is left as bare
    paper, so a face and an empty background are the SAME colour. No colour, saturation or "paper share"
    test can separate them, and a subject mask built on colour will happily park a lyric across a pair of
    eyes (tested: it did). What differs is line density: hair strands, lashes, shirt folds are dense
    edges; paper has almost none. Score candidate text boxes by edge density, not colour. A first pass at
    this scored the frame border and the halftone texture as subject too and needs a border crop before it
    is usable.
24. **One lyric line across two shots.** If a line's start and end fall in different shots, its placement
    is decided by the first shot and the words then drift over whatever the next shot shows. Keep each
    line inside one shot.
25. **Hunting for empty space after the panel is drawn.** No mask wins this: in this style skin is paper
    colour, so the "emptiest" region of a face-heavy panel is a cheek. Fix: prompt the negative space into
    the panel (see prompt library) and record it as `text_zone`. Tested both ways - 8 of 11 shots placed on
    art with automatic scoring, 11 of 11 clean once the space was composed in.
26. **Placeholder lyrics in a real edit.** A render with sample lines cycled over a song is a template, not
    an edit - the words are wrong and they land wherever the beat grid puts them. Fix: `vocal_align.py` on
    the real track with the song's real lines, and `plan.lyrics` declaring the source. `qc.py` now FAILS a
    plan with text but no lyric source, a track whose hash does not match the one the lines were timed
    against, and lines that do not start on a vocal phrase boundary.
27. **A zone that is empty somewhere else.** The panel has a hole, the plan points at a different side, and
    the words land on a head. Fix: `check_zones.py` before the render; it scores the declared zone with the
    real text box and fails when it is busy. Matching the zone to the panel took three shots in example-05
    from "TOO BUSY" to clean without redrawing anything.
28. **Text early, or text gone early.** The line appears before the word and vanishes before the last
    syllable. Cause: the phrase boundary (an energy valley, sitting in the gap around the line) was used as
    the line edge. Fix: lock the entry to the vocal onset and the exit to the vocal offset plus a small
    named tail (`--lead 0`, `--tail 0.06`), and let qc measure both edges per line.
29. **A timing bug that only shows when the audio is trimmed.** Lyric times are in reel time, the detector
    works in file time. If `audio_start` is not zero, every comparison is off by that amount. `qc.py` shifts
    the detected vocal times by `audio_start` before comparing.
30. **Words on a face while the ink score says fine.** A panel can be mostly empty and still put a line across
    a face. Fix: hand-label a face box per panel in the plan (`faces`) and let `check_zones.py` fail any
    overlap over 2% of the text box. When a panel cannot hold its line at all, either redraw it with the hole
    or move the line to a shot that has the room - tuning a threshold is not a fix.
31. **Shot boundaries drifting off the lyric timings.** Re-aligning the lyrics without re-timing the shots
    puts every line over the previous panel. Fix: `plan_from_lyrics.py` rebuilds the shot list one-shot-per-line.
