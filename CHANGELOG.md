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
