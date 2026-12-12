# QC checklist (run `tools/qc.py`, then eyeball these)

Automated by `qc.py` (a failure exits 1):
- [ ] duration 15–20 s
- [ ] canvas and frame rate match the plan
- [ ] every shot 0.5–6.7 s; the median 0.8–1.6 s
- [ ] the rhythm is mixed, not a metronome: at least 20% of shots under 1.3 s, or a longest shot at least 1.8× the median
- [ ] a hold longer than 2.6 s changes the words inside it
- [ ] at least 80% of cuts within ±80 ms of the beat grid (`beatmap.py` supplies it)
- [ ] lyric lines: one per sung phrase, in order, timed on this track (audio hash), entry −30…+100 ms, exit −30…+300 ms
- [ ] the gap rule: for every gap of 400 ms or more between the voice stopping and the next line starting, the text is off screen for at least 60% of it. Gaps under 150 ms need nothing; 150–400 ms is reported only
- [ ] no black frames, and no run of fully-white frames longer than 3 (a flash holds 2–3)
- [ ] integrated loudness −17…−11 LUFS, true peak ≤ −0.5 dBTP

Printed as diagnostics, never gated: the gap distribution, text coverage % (with the phrase count and mean gap), the per-line entry/exit gaps.

Automated by `picture_gate.py` (runs inside `make_reel.py` after assembly):
- [ ] every shot's frame at its midpoint matches its own panel, and no other panel matches it better
- [ ] every lyric line has glyph-dark pixels in the box its ASS event claims
- [ ] frame change inside a shot is printed as a diagnostic only: grain reads as motion and a quiet animation reads as none, so this number cannot be gated

Checked somewhere else, not here:
- [ ] text inside the safe area, no word over a face, the declared zone actually empty → `tools/check_zones.py`
- [ ] paper palette share ≥ 20% on light reels → the look gate (colour lane)
- [ ] the words are the song's real words → a human or an ASR pass; no tool here can read them

By eye (open the file, watch it twice):
- [ ] the same two faces all the way through
- [ ] no misspelled or garbled words
- [ ] no extra fingers / melted hands
- [ ] text never covers an eye
- [ ] the first frame is not empty
- [ ] the last frame holds, no fade
- [ ] watch muted once: the picture alone still tells the story
