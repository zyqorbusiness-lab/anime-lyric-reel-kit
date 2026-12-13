#!/usr/bin/env python3
"""Does every lyric line fit inside the reel?

The committed example-05 plan renders 16.96 s of shots against a lyric track whose last line ends
at 17.44 s, so the closing line was cut off by the end of the video and no gate said anything.
Nothing about that needs a pixel: the plan states its own shot lengths and the lyrics state their
own spans, so a timeline that ends before a line does is a structural fault, not a taste call.

  python tools/timeline_check.py plan.json                 # plan duration vs lyric spans
  python tools/timeline_check.py plan.json --video out.mp4 # measure the finished file instead
  python tools/timeline_check.py plan.json --json

Exit 1 if any line starts before 0 or ends after the timeline, and name every line that does.
"""
import argparse, json, os, subprocess, sys


def plan_duration(plan):
    return sum(float(s.get("dur", 0.0)) for s in plan["shots"])


def video_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", path], capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"cannot read {path}: {out.stderr.strip()}")
    return float(out.stdout.strip())


def read_lyrics(path):
    """(start, end, text) per line, same pipe-separated format the captions tool reads."""
    rows = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            p = [x.strip() for x in line.split("|")]
            try:
                rows.append((float(p[0]), float(p[1]), p[2] if len(p) > 2 else ""))
            except (ValueError, IndexError):
                continue
    return rows


def find_bad(rows, total, slack=0.0):
    bad = []
    for i, (start, end, text) in enumerate(rows):
        if start < -slack:
            bad.append(dict(line=i, start=start, end=end, text=text,
                            why=f"starts {abs(start):.2f}s before the reel does"))
        elif end > total + slack:
            bad.append(dict(line=i, start=start, end=end, text=text,
                            why=f"ends {end - total:.2f}s after the reel does"))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--lyrics", default="", help="lyric file (default: the plan's lyrics.file)")
    ap.add_argument("--video", default="", help="measure this file instead of the plan's shot lengths")
    ap.add_argument("--slack", type=float, default=0.0, help="seconds of tolerance (default 0)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    # Loading the plan is where a misspelled zone or a missing ASS belongs: fail here, once, before any
    # measurement, so no gate can turn a typo into "nothing to score".
    try:
        import plan_guard as _pg
        _bad = _pg.validate(plan, getattr(a, "lyrics", ""), os.path.dirname(os.path.abspath(a.plan)),
                          render_ready=True)
        if _bad:
            sys.exit("plan will not load:\n  " + "\n  ".join(_bad))
    except ImportError:
        pass
    lyr = a.lyrics or (plan.get("lyrics") or {}).get("file", "")
    if not lyr or not os.path.exists(lyr):
        raise SystemExit(f"cannot verify the timeline: no lyric file for {a.plan} ({lyr or 'unset'})")
    total = video_duration(a.video) if a.video else plan_duration(plan)
    rows = read_lyrics(lyr)
    if not rows:
        raise SystemExit(f"cannot verify the timeline: no timed lines in {lyr}")
    bad = find_bad(rows, total, a.slack)

    if a.json:
        print(json.dumps(dict(plan=a.plan, shots=len(plan["shots"]), timeline=round(total, 3),
                              lyrics=lyr, lines=len(rows), last_line_end=round(rows[-1][1], 3),
                              failing=bad), indent=1))
    else:
        src = f"measured from {a.video}" if a.video else f"{len(plan['shots'])} shots"
        print(f"timeline: {a.plan} - {total:.2f}s ({src}), lyrics {lyr} ({len(rows)} lines, "
              f"last ends {rows[-1][1]:.2f}s)")
        for b in bad:
            print(f"  line {b['line']} {b['start']:.2f}-{b['end']:.2f} {b['text']!r}: {b['why']}")
        print(f"\n{len(bad)} of {len(rows)} lyric lines fall outside the {total:.2f}s timeline")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
