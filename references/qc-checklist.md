# QC checklist (run `tools/qc.py`, then eyeball these)

Automated by `qc.py`:
- [ ] duration 15–20 s
- [ ] resolution matches the plan; fps 24/25/30
- [ ] every shot 1.2–2.2 s
- [ ] ≥ 80% of cuts within ±80 ms of a beat
- [ ] text present in every shot except at most one
- [ ] text inside the safe area (8% margin)
- [ ] paper palette share ≥ 20% on light reels
- [ ] no black frames, no fully-white frame longer than 3 frames
- [ ] audio: no clipping, integrated loudness within −16…−12 LUFS

By eye (open the file, watch it twice):
- [ ] the same two faces all the way through
- [ ] no misspelled or garbled words
- [ ] no extra fingers / melted hands
- [ ] text never covers an eye
- [ ] the first frame is not empty
- [ ] the last frame holds, no fade
- [ ] watch muted once: the picture alone still tells the story
