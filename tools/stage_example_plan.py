#!/usr/bin/env python3
"""Stage an example plan in build/ against the stand-in hook scripts/example_fixture.sh generated.

usage: stage_example_plan.py 02
"""
import hashlib
import json
import sys

i = sys.argv[1]
p = json.load(open(f"examples/example-{i}/plan.json"))
p["audio"] = f"build/example-{i}-hook.wav"
p["ass"] = f"build/example-{i}.ass"
# These examples ship a TIMED lyric file, so it goes straight to the captions: no vocal_align, no --lines.
p["lyrics"] = {"file": f"examples/example-{i}/lyrics.txt",
               "audio_sha256": hashlib.sha256(open(p["audio"], "rb").read()).hexdigest(),
               "title": "STAND-IN tone (gates only)"}
try:
    import plan_guard as _pg
    _pg.quantise(p)
except Exception:
    pass
json.dump(p, open(f"build/example-{i}-plan.json", "w"), indent=1)
print(f"wrote build/example-{i}-plan.json -", len(p["shots"]), "shots")
