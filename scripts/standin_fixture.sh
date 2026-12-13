#!/bin/sh
# Build a runnable example-05 fixture without the private song.
#
# The reference song is private and build/ is gitignored, so a clean clone cannot run the pipeline: the
# first stage needs build/standin-hook.wav. This makes a stand-in track with the same phrase structure, times the
# lyrics against it, and writes build/example-05-plan.json - identical to examples/example-05/plan.json
# except for the audio, the ASS path and the lyric file. It does not touch any tracked file.
#
#   scripts/standin_fixture.sh
#   python3 tools/make_reel.py build/example-05-plan.json --under-vocal \
#     --lines examples/example-04/lyrics_source.txt --out out/reel-05.mp4
#
# The timing gates then run for real. They prove the machinery, not the song: never ship a reel cut to this
# track.
set -e
cd "$(dirname "$0")/.."
mkdir -p build out
# The stand-in track must be exactly as long as the plan it will be rendered against: a fixture and a plan
# that disagree about length fail the timeline gate before anything renders, which is what happened on a
# clean clone. Derive the duration from the plan rather than hard-coding it.
PLAN_DUR=$(python3 -c "import json;print(round(sum(s.get('dur') or 0 for s in json.load(open('examples/example-05/plan.json'))['shots']),2))")
echo "stand-in track: ${PLAN_DUR}s, matching examples/example-05/plan.json"
# The documented path is a RHYTHM fixture: it exists to show the cut structure coming out of the audio, so the
# stand-in carries a percussive hit in every gap for beatmap.py to find. The sync control (example-02) uses the
# same tool with no accents, so its phrases sit exactly on the declared times and nothing else moves.
python3 tools/standin_hook.py examples/example-04/lyrics.txt --dur "$PLAN_DUR" --out build/standin-hook.wav \
  --accent 0.10 --accent-every 2
python3 tools/vocal_align.py build/standin-hook.wav examples/example-04/lyrics_source.txt \
  --out build/lyrics-05.txt --meta build/lyrics-05.json
python3 - <<'PY'
import json
p = json.load(open("examples/example-05/plan.json"))
p["audio"] = "build/standin-hook.wav"
p["ass"] = "build/lyrics-05.ass"
p["lyrics"] = {"file": "build/lyrics-05.txt", "title": "STAND-IN tone (gates only)"}
json.dump(p, open("build/example-05-plan.json", "w"), indent=1)
print("wrote build/example-05-plan.json -", len(p["shots"]), "shots")
PY

# The documented run, printed so it is not a secret: --under-vocal is the stage that gives the reel the
# reference's cut rhythm (cuts inside sung lines, caption running across the cut). Without it this fixture
# is one shot per line and rhythm_gate fails it for having no fast hits.
echo "next: python3 tools/make_reel.py build/example-05-plan.json \\"
echo "        --lines examples/example-04/lyrics_source.txt --under-vocal --out out/reel-05.mp4"
