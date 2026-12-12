# CI

`ci.yml` has two jobs and both must pass:

- **tool suite** (python 3.10 and 3.12): `pytest -m "not slow"`. Every tool is exercised as a
  subprocess; the fixtures are generated, so the job needs ffmpeg and nothing else.
- **example-05 pipeline gate**: `pytest -m slow`. Renders the shipped 13-panel plan through
  `make_reel.py` and fails on any gate failure or on a change to the pinned numbers. The rendered
  reel and the qc report are uploaded as an artifact.

The repo ignores `*.wav`, so the pipeline job runs on a generated stand-in track with 13 known sung
phrases. The panels, zones, plan rhythm, typography, assembly and gates are the real example-05
material; the song is not.
