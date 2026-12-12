#!/bin/sh
# Build the rhythm fixture: a stand-in track whose phrases are separated by real gaps.
#
# The shipped example is a dense song: 13 phrases with ~20 ms between them, so there is nowhere to put a
# fast hit without cutting a sung phrase and putting its caption across two panels. This fixture exists to
# show the other case - a song with room between phrases - so plan_rhythm can demonstrate the study's shape
# (many fast hits plus a couple of long holds) with no caption crossing a cut.
#
#   scripts/gappy_fixture.sh
#   python3 tools/make_reel.py build/gappy-plan.json --out out/gappy.mp4 --rhythm
#
# It proves the machinery, not a song: never ship a reel cut to this track.
set -e
cd "$(dirname "$0")/.."
mkdir -p build out
GAP=${GAP:-0.45}
DUR=${DUR:-20.0}
python3 tools/standin_hook.py examples/example-04/lyrics.txt --dur "$DUR" --gap "$GAP" \
  --out build/gappy-hook.wav
python3 tools/vocal_align.py build/gappy-hook.wav examples/example-04/lyrics_source.txt \
  --out build/gappy-lyrics.txt --meta build/gappy-lyrics.json
python3 tools/beatmap.py build/gappy-hook.wav --out build/gappy-beatmap.json
python3 - <<'PY'
import json
p = json.load(open("examples/example-05/plan.json"))
p.pop("rhythm", None)
p["audio"] = "build/gappy-hook.wav"
p["ass"] = "build/gappy.ass"
p["lyrics"] = {"file": "build/gappy-lyrics.txt", "title": "STAND-IN with real gaps (rhythm fixture)"}
json.dump(p, open("build/gappy-plan.json", "w"), indent=1)
print("wrote build/gappy-plan.json")
PY
python3 tools/plan_from_lyrics.py build/gappy-plan.json --lyrics build/gappy-lyrics.txt
python3 tools/captions_ass.py build/gappy-beatmap.json build/gappy-lyrics.txt --style paper \
  --zones-from build/gappy-plan.json --out build/gappy.ass
python3 tools/plan_rhythm.py build/gappy-plan.json --beatmap build/gappy-beatmap.json \
  --lyrics build/gappy-lyrics.txt --ass build/gappy.ass --out build/gappy-plan.json
python3 tools/captions_ass.py build/gappy-beatmap.json build/gappy-lyrics.txt --style paper \
  --zones-from build/gappy-plan.json --out build/gappy.ass
