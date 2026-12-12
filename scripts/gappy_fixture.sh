#!/bin/sh
# Build the rhythm fixture: a stand-in track whose phrases are separated by real gaps.
#
# The shipped example is a dense song: 13 phrases with ~20 ms between them, so there is nowhere to put a
# fast hit without cutting a sung phrase and putting its caption across two panels. This fixture exists to
# show the other case - a song with room between phrases - so plan_rhythm can demonstrate the study's shape
# with no caption crossing a cut.
#
#   scripts/gappy_fixture.sh            # the study's shape: fast hits in the accented gaps + a held take
#   HOLD=0 scripts/gappy_fixture.sh     # same track, no held take
# The hold is a gate: if no panel in the run can host every line of it, the run stops and names the run.
#   python3 tools/make_reel.py build/gappy-plan.json --out out/gappy.mp4
#
# Inputs are rebuilt from scratch on every run and no step writes the file it read, so two runs of this
# script measure the same thing. It proves the machinery, not a song: never ship a reel cut to this track.
set -e
cd "$(dirname "$0")/.."
mkdir -p build out
GAP=${GAP:-0.45}
DUR=${DUR:-20.0}
# --accent puts a percussive hit in every second gap: a fast hit is placed on a percussive beat, so a
# track with silent gaps cannot show the study's fast-hit share no matter how good the planner is. The
# unaccented gaps are what leave a quiet run for the held take - the study's shape is BOTH halves.
python3 tools/standin_hook.py examples/example-04/lyrics.txt --dur "$DUR" --gap "$GAP" \
  --accent "${ACCENT:-0.14}" --accent-every "${ACCENT_EVERY:-2}" --accent-offset "${ACCENT_OFFSET:-1}" --out build/gappy-hook.wav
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
json.dump(p, open("build/gappy-base.json", "w"), indent=1)
print("wrote build/gappy-base.json")
PY
# Cut every shot at its own lyric line first: the picture timeline and the sung timeline must be one clock
# before a retimer touches anything.
python3 tools/plan_from_lyrics.py build/gappy-base.json --lyrics build/gappy-lyrics.txt
python3 tools/captions_ass.py build/gappy-beatmap.json build/gappy-lyrics.txt --style paper \
  --zones-from build/gappy-base.json --out build/gappy.ass
HOLDFLAG=""
if [ "${HOLD:-1}" = "1" ]; then HOLDFLAG="--hold"; fi
# shellcheck disable=SC2086
python3 tools/plan_rhythm.py build/gappy-base.json --beatmap build/gappy-beatmap.json \
  --lyrics build/gappy-lyrics.txt --ass build/gappy.ass --out build/gappy-plan.json $HOLDFLAG
python3 tools/captions_ass.py build/gappy-beatmap.json build/gappy-lyrics.txt --style paper \
  --zones-from build/gappy-plan.json --out build/gappy.ass
echo "retimed plan: build/gappy-plan.json (input build/gappy-base.json left untouched)"
