#!/bin/sh
# Make an example runnable without the private song.
#
# Every example plan points at a track in build/, which is gitignored, so a clean clone cannot render any
# example. This writes a stand-in hook with exactly one voiced phrase per lyric line, at the times the
# example's own lyric file gives - the words are never touched, the track is generated to fit them - and
# stages a plan in build/ that points at it.
#
#   sh scripts/example_fixture.sh 02
#   python3 tools/make_reel.py build/example-02-plan.json --under-vocal --out out/example-02.mp4
#
# examples 01-03 ship a TIMED lyric file (start|end|hero|rest), so there is no --lines: vocal_align is for an
# untimed lyric sheet, and running it on a timed file reads the timestamps as words.
#
# Two fixtures, two controls. This script builds the SYNC control: no accents, so every phrase sits exactly on
# the time its lyric line declares, and a caption that lands late is a defect rather than a measurement of the
# stand-in. The documented path (scripts/standin_fixture.sh) builds the RHYTHM fixture instead - irregular
# accented hits in the gaps - because that one exists to show the cut structure coming out of the audio.
# Neither proves anything about a real song: never ship a reel cut to either track.
set -e
cd "$(dirname "$0")/.."
ID=${1:?usage: scripts/example_fixture.sh 01|02|03}
PLAN="examples/example-$ID/plan.json"
LINES="examples/example-$ID/lyrics.txt"
[ -f "$PLAN" ] || { echo "no such example: $PLAN" >&2; exit 2; }
mkdir -p build out

# The plan's shots are in REEL time; the lyric file is in AUDIO-FILE time, and audio_start is the difference.
# The hook is built in file time: shift the words by audio_start and make it that much longer, or every phrase
# lands early by exactly the offset.
OFF=$(python3 -c "import json;print(float(json.load(open('$PLAN')).get('audio_start') or 0))")
SHOT_SUM=$(python3 -c "import json;print(round(sum(s.get('dur') or 0 for s in json.load(open('$PLAN'))['shots']),2))")
DUR=$(python3 -c "print(round($SHOT_SUM + $OFF, 2))")
python3 tools/shift_lyrics.py "$LINES" "$OFF" "build/example-$ID-hook-lyrics.txt"
echo "stand-in track: ${DUR}s (shots ${SHOT_SUM}s + audio_start ${OFF}s), one phrase per line in $LINES"
python3 tools/standin_hook.py "build/example-$ID-hook-lyrics.txt" --out "build/example-$ID-hook.wav" --dur "$DUR"
python3 tools/stage_example_plan.py "$ID"
echo "next: python3 tools/make_reel.py build/example-$ID-plan.json --under-vocal --out out/example-$ID.mp4"
