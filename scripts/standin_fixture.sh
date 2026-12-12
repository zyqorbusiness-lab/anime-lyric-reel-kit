#!/bin/sh
# Build a runnable example-05 fixture without the private song.
#
# The reference song is private and build/ is gitignored, so a clean clone cannot run the pipeline: the
# first stage needs build/hook04.wav. This makes a stand-in track with the same phrase structure, times the
# lyrics against it, and writes build/example-05-plan.json - identical to examples/example-05/plan.json
# except for the audio, the ASS path and the lyric file. It does not touch any tracked file.
#
#   scripts/standin_fixture.sh
#   python3 tools/make_reel.py build/example-05-plan.json \
#     --lines examples/example-04/lyrics_source.txt --out out/reel-05.mp4
#
# The timing gates then run for real. They prove the machinery, not the song: never ship a reel cut to this
# track.
set -e
cd "$(dirname "$0")/.."
mkdir -p build out
python3 tools/standin_hook.py examples/example-04/lyrics.txt --out build/hook04.wav
python3 tools/vocal_align.py build/hook04.wav examples/example-04/lyrics_source.txt \
  --out build/lyrics-05.txt --meta build/lyrics-05.json
python3 - <<'PY'
import json
p = json.load(open("examples/example-05/plan.json"))
p["audio"] = "build/hook04.wav"
p["ass"] = "build/lyrics-05.ass"
p["lyrics"] = {"file": "build/lyrics-05.txt", "title": "STAND-IN tone (gates only)"}
json.dump(p, open("build/example-05-plan.json", "w"), indent=1)
print("wrote build/example-05-plan.json -", len(p["shots"]), "shots")
PY
