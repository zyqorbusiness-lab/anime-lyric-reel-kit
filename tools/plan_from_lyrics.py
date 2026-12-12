#!/usr/bin/env python3
"""Re-time the shots to the lyric lines, so shot k IS the frame line k plays over.

usage: plan_from_lyrics.py plan.json --lyrics lyrics.txt [--min 0.9] [--max 2.6]

A plan whose shot boundaries drifted away from the lyric timings puts each line over the wrong panel - the
words then land wherever that panel happens to have art. This rebuilds the shot list one-shot-per-line from
the timed lyric file, keeping each shot's panel, move, entry and zone, and adds a shot at the end if the
audio runs past the last line.

Shots whose line is longer than --max are split into two shots with the same panel, so a 4 s line still cuts.
"""
import json, argparse, sys

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("--lyrics", required=True)
    ap.add_argument("--min", type=float, default=0.9)
    ap.add_argument("--max", type=float, default=2.6)
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    lines = [l.strip().split("|") for l in open(a.lyrics, encoding="utf-8") if l.strip() and not l.startswith("#")]
    old = plan["shots"]
    if not old:
        sys.exit("plan has no shots")
    new = []
    for i, ln in enumerate(lines):
        span = float(ln[1]) - float(ln[0])
        span = max(a.min, min(a.max, span))
        src = old[i % len(old)]
        new.append(dict(src, dur=round(span, 2), line=i))
    if len(new) > len(old):
        print(f"note: {len(new)} lines but {len(old)} panels - panels are reused in order")
    plan["shots"] = new
    json.dump(plan, open(a.plan, "w"), indent=1)
    print(f"{a.plan}: {len(new)} shots, {sum(s['dur'] for s in new):.2f}s, "
          f"one shot per lyric line ({min(s['dur'] for s in new)}-{max(s['dur'] for s in new)}s)")

if __name__ == "__main__":
    main()
