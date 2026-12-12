# Tests

```bash
pip install -r requirements-dev.txt      # plus ffmpeg on PATH
python -m pytest -q -m "not slow"        # the suite, about a minute
python -m pytest -q                      # including the example-05 end-to-end render
```

Every fixture is generated at test time (`tests/fixtures_media.py`): synthetic audio with known
phrase spans, synthetic panels, a synthetic cut video. Nothing binary is committed, and the suite
needs no network. The tools are run as a user runs them, as subprocesses with real exit codes.

`tests/golden/fixture-reel.json` pins the numbers the kit produces (duration, median shot, lyric
entry/exit gaps, loudness, aligner accuracy). A change that moves them fails `test_golden.py`.
Rewrite the baseline deliberately, never casually:

```bash
UPDATE_GOLDEN=1 python -m pytest tests/test_golden.py
```

The defects this suite found are fixed and their tests are plain assertions now: the black-frame
gate reads blackdetect's report, the zone gate scores the framing the video shows and the box the
glyphs occupy, the duration gate matches the documented 15-20 s, `plan_from_lyrics` splits a long
line and covers audio past the last word, `vocal_align --song` reaches the meta title, `hook_finder`
explains a clip shorter than the window, and every usage line advertises only flags that exist.

What this suite cannot check: whether the lyric words are the song's real words (no ASR pass here),
how the artwork looks, or the real song's mix. Those stay human checks - see
`references/qc-checklist.md`.
