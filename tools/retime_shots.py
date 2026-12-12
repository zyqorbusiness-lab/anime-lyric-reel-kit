#!/usr/bin/env python3
"""Re-time the shots to the lyric lines, start-to-start, so shot k really is line k's frame.

usage: retime_shots.py plan.json --lyrics lyrics.txt [--dry-run] [--max 2.6] [--min 0.5]

`plan_from_lyrics.py` sets each shot's duration to its line's SPAN (end - start) and drops the gap
between one line's end and the next line's start. Those gaps accumulate: on the shipped example-05 the
plan is 0.48 s shorter than the last line's end, so the final line's tail has no video under it, and
every line straddles the shot boundary before it. This tool keeps the same one-shot-per-line idea but
times the shots start-to-start:

    shot k   = line k's start .. line k+1's start        (last shot: .. the end of the reel)

so shot k covers every frame its line is on screen for. The last shot runs to the audio's length (in
reel time, i.e. minus `audio_start`) so the reel never ends before the last word does.

Every boundary is snapped to a whole frame (`round(t * fps)`), because assemble.py renders each shot for
`round(dur*fps)` frames and concatenates: a duration that is not a whole number of frames shifts the
boundary it shares with the next shot, and that error accumulates down the reel.

Panels, moves, entries, zones and face boxes are kept in order; panels are reused when there are more
lines than panels. A shot longer than --max is split into equal parts that reuse the same panel (qc
gates every shot to 0.5-2.6 s). --dry-run prints the table and writes nothing.
"""
import argparse
import json
import math
import os
import sys
import wave


def audio_len(path, start=0.0):
    """Length of the reel in reel time: file length minus the trim offset."""
    try:
        with wave.open(path, "rb") as w:
            return w.getnframes() / float(w.getframerate()) - start
    except Exception:
        return None


def read_lines(path):
    out = []
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        p = [x.strip() for x in ln.split("|")]
        if len(p) < 2:
            sys.exit(f"{path}: not a lyric line: {ln!r}")
        out.append((float(p[0]), float(p[1]), ln))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--lyrics", required=True)
    ap.add_argument("--max", type=float, default=2.6, help="longest shot before it is split (qc limit)")
    ap.add_argument("--min", type=float, default=0.5, help="shortest shot qc accepts")
    ap.add_argument("--audio-dur", type=float, default=None,
                    help="reel length in seconds; default: read plan.audio and subtract audio_start")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    shots = plan.get("shots") or []
    if not shots:
        sys.exit(f"{a.plan}: no shots")
    lines = read_lines(a.lyrics)
    if not lines:
        sys.exit(f"{a.lyrics}: no lyric lines")

    total = a.audio_dur
    if total is None:
        audio = plan.get("audio", "")
        if audio and os.path.exists(audio):
            total = audio_len(audio, float(plan.get("audio_start", 0) or 0))
    if total is None:
        total = lines[-1][1] + 0.10
        print(f"note: no readable plan.audio - assuming the reel ends {total - lines[-1][1]:.2f}s "
              f"after the last line ({total:.2f}s)", file=sys.stderr)
    if total < lines[-1][1] - 1e-6:
        print(f"note: the reel ({total:.2f}s) is shorter than the last line's end "
              f"({lines[-1][1]:.2f}s) - the last shot will hold to the end of the audio", file=sys.stderr)

    bounds = [ln[0] for ln in lines[1:]] + [max(total, lines[-1][1])]
    fps = float(plan.get("fps", 30) or 30)
    # Snap every boundary to a whole frame. assemble.py builds each clip for round(dur*fps) frames and
    # concatenates them, so a duration that is not a whole number of frames moves the boundary it shares
    # with the next shot, and the error accumulates down the reel.
    # Line starts snap DOWN: a cut that lands one frame early reads as a cut, a cut that lands one frame
    # late puts the first frame of the word on the panel before it.
    fb = [int(math.floor(t * fps + 1e-6)) for t in [ln[0] for ln in lines]]
    fb.append(int(math.ceil(bounds[-1] * fps - 1e-6)))
    if any(b <= a for a, b in zip(fb, fb[1:])):
        sys.exit("two lyric lines fall on the same frame - the line list is too dense for this fps")
    new = []
    for i in range(len(fb) - 1):
        f0, f1 = fb[i], fb[i + 1]
        span = (f1 - f0) / fps
        parts = max(1, int(-(-(f1 - f0) // int(round(a.max * fps)))))
        cuts = [f0 + int(round(k * (f1 - f0) / parts)) for k in range(parts)] + [f1]
        for f_lo, f_hi in zip(cuts, cuts[1:]):
            src = shots[i % len(shots)]
            new.append(dict(src, dur=round((f_hi - f_lo) / fps, 6), line=i, frames=f_hi - f_lo))

    durs = [s["dur"] for s in new]
    med = sorted(durs)[len(durs) // 2]
    print(f"{'shot':>4} {'line':>4} {'frames':>6} {'dur':>7}  panel")
    for i, s in enumerate(new):
        print(f"{i:4d} {s['line']:4d} {s['frames']:6d} {s['dur']:7.3f}  {os.path.basename(s.get('image', '?'))}")
    print(f"\n{len(new)} shots over {len(lines)} lines, {sum(durs):.3f}s, "
          f"min {min(durs):.2f} max {max(durs):.2f} median {med:.2f}")

    warn = []
    if min(durs) < a.min:
        warn.append(f"shortest shot {min(durs):.2f}s is under qc's {a.min}s floor")
    if not (1.1 <= med <= 1.9):
        warn.append(f"median shot {med:.2f}s is outside qc's 1.1-1.9s band")
    for w in warn:
        print("WARN:", w)

    if a.dry_run:
        print("dry run - nothing written")
        return
    plan["shots"] = new
    json.dump(plan, open(a.plan, "w"), indent=1)
    print(f"wrote {a.plan}")


if __name__ == "__main__":
    main()
