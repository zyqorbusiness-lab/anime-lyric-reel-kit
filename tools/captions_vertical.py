#!/usr/bin/env python3
"""Lyric lines -> styled ASS for a 1080x1920 vertical reel.

usage: captions_vertical.py beatmap.json lyrics.txt --out build/lyrics-v.ass [--zones-from plan.json]

Same two-tier typography as the landscape generator (hero + support, one accent line in three),
but every anchor is measured from the Instagram safe box instead of the frame edge, and the
stacking direction follows the shelf the line sits on: on the top shelf the support line hangs
below the hero, on the bottom shelf it sits above it, so the block always grows away from the art.

The geometry lives in tools/vertical_format.py, which the pre-render gate also imports - the file
this writes and the box the gate measures are the same box.
"""
import sys, json, argparse
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import vertical_format as vf

STYLES = {
    "paper": dict(hero_font="Playfair Display", rest_font="Cormorant Garamond",
                  ink="&H00141D2A&", accent="&H002A34B5&", shadow="&H80000000&",
                  halo="&H0060A8F0&"),
    "night": dict(hero_font="Playfair Display", rest_font="Cormorant Garamond",
                  ink="&H00F0F0F0&", accent="&H002A34B5&", shadow="&H80000000&",
                  halo="&H00201810&"),
}


def ts(t):
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("beatmap")
    ap.add_argument("lyrics")
    ap.add_argument("--out", default="build/lyrics-v.ass")
    ap.add_argument("--style", default="paper")
    ap.add_argument("--w", type=int, default=vf.W)
    ap.add_argument("--h", type=int, default=vf.H)
    ap.add_argument("--rot-max", type=float, default=0.0,
                    help="max |tilt| in degrees; 0 by default - the safe box is only 900 px wide")
    ap.add_argument("--zones-from", default="", help="plan.json: use each shot's declared vertical zone")
    ap.add_argument("--accent", default="off", choices=("off", "third"),
                    help="'third' sets every third line in accent red. Off by default: the deep dive "
                         "measures accent red at 0.0%% of the frame on all 14 reference reels, so a red "
                         "word is an invention, not this format")
    ap.add_argument("--rise", type=float, default=2.35,
                    help="how much a line grows into place: 1.0 is a hard-in, 2.35 is the measured "
                         "median peak/start height ratio (deep dive section 4)")
    ap.add_argument("--rise-ms", type=int, default=170,
                    help="length of that rise; the measured median is 5 frames, ~170 ms at 30 fps")
    a = ap.parse_args()
    if (a.w, a.h) != (vf.W, vf.H):
        sys.exit(f"this generator is 9:16 only: {vf.W}x{vf.H}, got {a.w}x{a.h}")
    st = STYLES[a.style]

    lines = []
    for ln in open(a.lyrics, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        p = [x.strip() for x in ln.split("|")]
        if len(p) < 4:
            sys.exit("bad line: " + ln)
        lines.append(dict(start=float(p[0]), end=float(p[1]), hero=p[2], rest=p[3],
                          zone=p[4] if len(p) > 4 and p[4] in vf.ZONES else None))

    if a.zones_from:
        plan = json.load(open(a.zones_from))
        decided = vf.plan_zones(plan["shots"], lines, a.zones_from)
    else:
        decided = vf.plan_zones([{} for _ in lines], lines)
    zones = [d["zone"] for d in decided]
    # a zone named in the lyric file wins over the shot's, like the landscape generator
    for i, l in enumerate(lines):
        if l["zone"]:
            zones[i] = l["zone"]

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {a.w}
PlayResY: {a.h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hero,{st['hero_font']},{vf.hero_px()},{st['ink']},&H000000FF&,{st['ink']},{st['shadow']},-1,0,0,0,100,100,1,0,1,0,2,5,20,20,20,1
Style: Rest,{st['rest_font']},{vf.rest_px()},{st['ink']},&H000000FF&,{st['ink']},{st['shadow']},-1,0,0,0,100,100,2,0,1,0,1,5,20,20,20,1
Style: Accent,{st['hero_font']},{vf.hero_px()},{st['accent']},&H000000FF&,{st['accent']},{st['shadow']},-1,0,0,0,100,100,1,0,1,0,2,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    s0 = max(20, round(100.0 / max(1.0, a.rise)))
    for i, l in enumerate(lines):
        z = zones[i]
        hero, rest = l["hero"].strip(), l["rest"].strip()
        hs, rs = vf.sizes(z, hero, rest)
        hx, hy, ry = vf.ZONES[z][0], int(vf.stack(z, hs, rs)[0]), int(vf.stack(z, hs, rs)[1])
        rx = hx
        an = vf.ZONES[z][2][2:]          # "7" / "8" / "6" ...
        rot = 0
        if a.rot_max:
            rot = (0, 0, 0, -2, 2)[i % 5]
            rot = max(-a.rot_max, min(a.rot_max, rot))
        halo = f"\\bord6\\3c{st['halo']}" if z in vf.INBAND else ""
        style = "Accent" if (a.accent == "third" and i % 3 == 2) else "Hero"
        ev.append(f"Dialogue: 1,{ts(l['start'])},{ts(l['end'])},{style},,0,0,0,,"
                  f"{{\\an{an}\\pos({hx},{hy})\\fad(0,20)\\frz{rot}{halo}"
                  f"\\fscx{s0}\\fscy{s0}\\t(0,{a.rise_ms},\\fscx100\\fscy100)}}{hero}")
        if rest:
            ev.append(f"Dialogue: 1,{ts(l['start'] + 0.06)},{ts(l['end'])},Rest,,0,0,0,,"
                      f"{{\\an{an}\\pos({rx},{ry})\\fad(0,20)\\frz{rot}{halo}"
                      f"\\fscx{s0}\\fscy{s0}\\t(0,{a.rise_ms},\\fscx100\\fscy100)}}{rest}")
    open(a.out, "w", encoding="utf-8").write(head + "\n".join(ev) + "\n")
    used = {}
    for z in zones:
        used[z] = used.get(z, 0) + 1
    print(f"{a.out}: {len(lines)} lines, zones " + " ".join(f"{k}x{v}" for k, v in sorted(used.items())))


if __name__ == "__main__":
    main()
