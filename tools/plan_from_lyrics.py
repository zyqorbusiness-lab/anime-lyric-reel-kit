#!/usr/bin/env python3
"""Re-time the shots to the lyric lines, so shot k IS the frame line k plays over.

usage: plan_from_lyrics.py plan.json --lyrics lyrics.txt [--min 0.9] [--max 2.6]

A plan whose shot boundaries drifted away from the lyric timings puts each line over the wrong panel - the
words then land wherever that panel happens to have art. This rebuilds the shot list one-shot-per-line from
the timed lyric file, keeping each shot's panel, move, entry and zone, and adds a shot at the end if the
audio runs past the last line.

Shots whose line is longer than --max are split into two shots with the same panel, so a 4 s line still cuts.
"""
import json, argparse, math, os, sys, wave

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
    # A shot must COVER its line, including the gap to the next line, or the gaps accumulate and by the
    # last lines every line is printing over the next panel. So shot k runs from line k's start to line
    # k+1's start, and the last shot runs to the end of the audio.
    audio_end = None
    if plan.get("audio"):
        import subprocess
        try:
            audio_end = float(subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", plan["audio"]],
                capture_output=True, text=True).stdout.strip())
        except Exception:
            audio_end = None
    if audio_end is None:
        audio_end = float(lines[-1][1]) + 0.25
    new = []
    for i, ln in enumerate(lines):
        # Kept from the integrator's fix: shot 0 starts at t=0 so it carries the lead-in, and every
        # later shot starts where its own line starts - otherwise each shot is short by the lead-in and
        # the drift accumulates down the reel. Kept from lane QA/CI: a line longer than --max is split
        # with ceil so a 4 s line cuts in two, durations are clamped, and the last part absorbs rounding.
        start = 0.0 if i == 0 else float(ln[0])
        nxt = float(lines[i + 1][0]) if i + 1 < len(lines) else max(audio_end, float(ln[1]) + 0.10)
        span = max(0.4, nxt - start)   # exact: clamping here shifts every later boundary
        src = old[i % len(old)]
        parts = max(1, int(math.ceil(span / a.max - 1e-9)))
        step = round(span / parts, 2)
        for k in range(parts):
            dur = step if k + 1 < parts else round(span - step * (parts - 1), 2)
            new.append(dict(src, dur=round(max(0.4, min(a.max, dur)), 2),
                            line=i, part=k + 1, of=parts))
    if len(new) > len(old):
        print(f"note: {len(new)} shots from {len(lines)} lines but {len(old)} panels - panels are reused in order")
    end = float(lines[-1][1]) if lines else 0.0
    audio = plan.get("audio") or ""
    total = 0.0
    if audio and os.path.exists(audio):
        try:
            with wave.open(audio) as w:
                total = w.getnframes() / w.getframerate()
        except Exception:
            total = 0.0
    if total - end > 0.05 and new:
        tail = round(total - end, 2)
        new.append(dict(new[-1], dur=tail, line=None))
        print(f"note: audio runs {total:.2f}s and the last line ends {end:.2f}s - added a {tail:.2f}s shot")
    plan["shots"] = new
    json.dump(plan, open(a.plan, "w"), indent=1)
    print(f"{a.plan}: {len(new)} shots, {sum(s['dur'] for s in new):.2f}s, audio {audio_end:.2f}s, "
          f"each shot covers its line plus the gap to the next "
          f"({min(s['dur'] for s in new)}-{max(s['dur'] for s in new)}s)")

if __name__ == "__main__":
    main()
