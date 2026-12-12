#!/usr/bin/env python3
"""Check that every declared text_zone is actually empty, before you render.

usage: check_zones.py plan.json [--lyrics lyrics.txt] [--max 0.28] [--json]

A panel can be drawn with a hole and still have the hole in the wrong place, or too small for the line
that lands on it. This scores each shot's declared zone with the box the words will really occupy, using
line density as the subject mask (skin is paper colour in this style, so colour tells you nothing).

Exit code 1 when a zone is too busy: fix the panel, not the gate.
"""
import sys, os, json, argparse
import numpy as np
from PIL import Image, ImageFilter

ZONES = {"tc": (50, 9, "an8"), "bc": (50, 91, "an2"),
         "tl": (8, 11, "an7"), "tr": (92, 11, "an9"),
         "bl": (8, 89, "an1"), "br": (92, 89, "an3"),
         "ml": (8, 47, "an4"), "mr": (92, 47, "an6")}
RIGHT = ("an9", "an3", "an6")
LEFT = ("an7", "an1", "an4")

def subject_mask(path, zoom=1.08, move="drift"):
    im = Image.open(path).convert("RGB")
    eff = max(1.0 + zoom, 1.12 if move == "drift" else 1.0)
    if eff > 1.001:
        W0, H0 = im.size
        cw, ch = int(W0 / eff), int(H0 / eff)
        im = im.crop(((W0 - cw) // 2, (H0 - ch) // 2, (W0 + cw) // 2, (H0 + ch) // 2))
    im = im.resize((320, 180))
    g = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    gx = np.zeros_like(g); gy = np.zeros_like(g)
    gx[:, 1:-1] = np.abs(g[:, 2:] - g[:, :-2]) * 0.5
    gy[1:-1, :] = np.abs(g[2:, :] - g[:-2, :]) * 0.5
    mag = np.hypot(gx, gy)
    mag[:3, :] = 0; mag[-3:, :] = 0; mag[:, :3] = 0; mag[:, -3:] = 0
    m8 = np.clip(mag * 255 * 4, 0, 255).astype(np.uint8)
    mb = np.asarray(Image.fromarray(m8).filter(ImageFilter.GaussianBlur(2)), dtype=np.float32) / 255.0
    ref = np.percentile(mb, 95) or 1.0
    return np.clip(mb / (ref * 0.6), 0.0, 1.0)

def est(text, size):
    return len(text) * size * 0.52

def fit(text, size, avail):
    """The same shrink captions_ass.py applies, so the gate scores the box that will be drawn."""
    e = est(text, size)
    return max(18, int(size * (avail / e))) if e > avail else size

def box(zone, hero, rest, w, h, hero_px=128, rest_px=54):
    px, py, an = ZONES[zone]
    x = px / 100.0 * w
    avail = (x - 16) if an in RIGHT else ((w - x - 16) if an in LEFT else 2 * min(x, w - x) - 16)
    hs = fit(hero, min(hero_px, int(hero_px * 10 / max(4, len(hero)))), avail)
    rs = fit(rest, min(rest_px, int(rest_px * 22 / max(6, len(rest)))), avail) if rest else 0
    bw = max(len(hero) * hs * 0.52, len(rest) * rs * 0.52 if rest else 0)
    bh = hs + (rs + 18 if rest else 0)
    x0 = (x - bw) / w if an in RIGHT else (x / w if an in LEFT else (x - bw / 2) / w)
    y0 = (py / 100.0) - (bh / h) if an in ("an1", "an2", "an3") else py / 100.0
    return max(0.0, x0), min(1.0, x0 + bw / w), max(0.0, y0), min(1.0, y0 + bh / h)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("--lyrics", default="")
    ap.add_argument("--max", type=float, default=0.28, help="busiest a zone may be (share of ink under the words)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    w, h = plan.get("w", 1280), plan.get("h", 720)
    lines = []
    lf = a.lyrics or (plan.get("lyrics") or {}).get("file", "")
    if lf and os.path.exists(lf):
        lines = [l.strip().split("|") for l in open(lf, encoding="utf-8") if l.strip() and not l.startswith("#")]
    t, rows, bad = 0.0, [], 0; fails_tiny = []; fails_zone = []
    for i, s in enumerate(plan["shots"]):
        zone = s.get("text_zone")
        if zone and zone not in ZONES:
            # A declared zone that is not a known name is a typo, not "no zone": skipping it would
            # silently disable the check on that shot.
            rows.append(dict(shot=i, zone=zone, score=None, verdict=f"unknown zone {zone!r}"))
            fails_zone.append(f"shot {i} declares text_zone {zone!r}, which is not one of "
                              f"{', '.join(sorted(ZONES))}")
            bad += 1
            continue
        if not zone:
            rows.append(dict(shot=i, zone=None, score=None, verdict="no zone declared"))
        else:
            li = s.get("line", i)          # a held take covers several lines; its first one is what plays
            if not isinstance(li, int):
                li = i                     # a shot with no line (lead-in, trailing) falls back to its index
            ln = lines[li] if 0 <= li < len(lines) else None
            hero = ln[2] if ln else "Mai tere"
            rest = ln[3] if ln else "deewane"
            m = subject_mask(s["image"], float(s.get("zoom", 0.08)), s.get("move", "drift"))
            x0, x1, y0, y1 = box(zone, hero, rest, w, h)
            H, W = m.shape
            reg = m[int(y0 * H):max(int(y1 * H), int(y0 * H) + 1), int(x0 * W):max(int(x1 * W), int(x0 * W) + 1)]
            # A head inside a wide box averages away against the empty paper around it, so score the
            # worst cell of a 3x3 split as well as the mean.
            H2, W2 = reg.shape
            worst = 0.0
            for gy in range(3):
                for gx in range(3):
                    cell = reg[int(gy*H2/3):int((gy+1)*H2/3), int(gx*W2/3):int((gx+1)*W2/3)]
                    if cell.size:
                        worst = max(worst, float(cell.mean()))
            frac = max(float(reg.mean()) if reg.size else 1.0, worst)
            faces = s.get("faces") or []
            if any(f[2] * f[3] < 0.01 for f in faces):
                fails_tiny.append(i)
            hit = 0.0
            for fx, fy, fw, fh in faces:
                ix = max(0.0, min(x1, fx + fw) - max(x0, fx))
                iy = max(0.0, min(y1, fy + fh) - max(y0, fy))
                hit = max(hit, ix * iy)
            box_area = max(1e-6, (x1 - x0) * (y1 - y0))
            hit_share = hit / box_area
            ok = frac <= a.max and hit_share <= 0.02
            bad += 0 if ok else 1
            if hit_share > 0.02:
                verdict = f"ON A FACE - {hit_share*100:.0f}% of the text box is inside a face box"
            elif frac > a.max:
                verdict = "TOO BUSY - redraw with a bigger hole"
            else:
                verdict = "ok"
            rows.append(dict(shot=i, zone=zone, score=round(frac, 2),
                             face=round(hit_share, 3), verdict=verdict))
        t += s["dur"]
    if a.json:
        print(json.dumps(dict(rows=rows, busy=bad, limit=a.max, fails_zone=fails_zone)))
    else:
        for r in rows:
            sc = "" if r["score"] is None else f"{r['score']:.2f}"
            fc = "" if r.get("face") is None else f"{r['face']*100:.0f}%"
            print(f"shot {r['shot']:2d}  zone {str(r['zone']):4s}  ink {sc:5s}  face {fc:5s}  {r['verdict']}")
        for f in fails_zone:
            print(f" - {f}")
        if fails_tiny:
            print(f"\nface labels implausible on shots {fails_tiny}: a head box under 1% of the frame is a "
                  f"mislabel, not a small head")
        print(f"\n{bad} of {len(rows)} zones over the {a.max} limit (worst-cell scoring)")
    sys.exit(1 if (bad or fails_tiny or fails_zone) else 0)

if __name__ == "__main__":
    main()
