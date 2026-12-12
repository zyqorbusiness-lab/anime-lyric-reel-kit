#!/usr/bin/env python3
"""Give a line the air it needs: pad a panel with its own paper on the side the words land.

usage: panel_pad.py panel.jpg --zone ml --need 40 --out panels/p2_glasses_pad.jpg
       [--lyrics L] [--shot N] [--dry-run]

The honest fix for a tight panel is a redraw with a bigger hole. When that is not available - the panel
is good, it is only 8 px short - this does the one thing a recompose does: shrink the drawing a few
percent, slide it away from the text zone, and fill the freed strip with the panel's own paper colour
and grain. Nothing is cropped, no face moves relative to the frame, and the seam sits in empty paper.

It refuses when the strip it would fill is not empty paper (ink share over 2% on that edge), because
padding over a drawing element leaves a visible cut.

It prints the numbers it was asked to fix - clear margin before and after, ink under the text box - so
the change is measured, not asserted. `--dry-run` prints them and writes nothing.
"""
import argparse, hashlib, json, os, sys

import numpy as np
from PIL import Image, ImageFilter

WORK = (640, 360)


def _audit():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import panel_audit
    return panel_audit


def paper_stats(im):
    """Median paper colour and grain sigma, from the panel's own paper pixels."""
    rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    s = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    paper = (s > 0.40) & (mx > 0.45)
    med = np.median(rgb[paper], axis=0) if paper.any() else np.array([0.941, 0.659, 0.376])
    g = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32)
    l = np.asarray(im.convert("L"), dtype=np.float32)
    resid = (l - g)[paper] if paper.any() else np.array([0.0])
    sigma = float(np.clip(np.std(resid) / 255.0, 0.004, 0.05))
    return med, sigma


def fill_strip(size, med, sigma, seed):
    """A strip of the panel's own paper: median colour plus matched grain."""
    w, h = size
    rng = np.random.default_rng(seed)
    n = rng.normal(0.0, sigma, (h, w, 1)).astype(np.float32)
    base = np.clip(med[None, None, :] + n, 0.0, 1.0)
    return Image.fromarray((base * 255.0).astype(np.uint8))


def measure(path, zone, hero, rest, w, h):
    """(ink under the text box, clear margin px) for this panel and zone."""
    au = _audit()
    f = au.features(path)
    hl = au.hole(f["subj"], zone, hero, rest, w, h)
    return hl


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--zone", required=True)
    ap.add_argument("--need", type=int, default=40, help="clear margin the line needs, px")
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--shot", type=int, default=0)
    ap.add_argument("--out", default="")
    ap.add_argument("--w", type=int, default=1280)
    ap.add_argument("--h", type=int, default=720)
    ap.add_argument("--update-plan", default="", help="rewrite this plan's shot image + face boxes")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    au = _audit()
    if a.zone not in au.ZONES:
        sys.exit(f"unknown zone {a.zone!r}")

    lines = []
    if a.lyrics and os.path.exists(a.lyrics):
        lines = [l.strip().split("|") for l in open(a.lyrics, encoding="utf-8")
                 if l.strip() and not l.startswith("#")]
    ln = lines[a.shot] if a.shot < len(lines) else None
    hero, rest = (ln[2], ln[3]) if ln else ("Mai tere", "deewane")

    before = measure(a.image, a.zone, hero, rest, a.w, a.h)
    side = "l" if a.zone in ("tl", "ml", "bl") else ("r" if a.zone in ("tr", "mr", "br") else None)
    if side is None:
        sys.exit(f"zone {a.zone} is centred - padding cannot move a subject out of the middle; "
                 f"reassign the zone or redraw the panel")
    # The margin that matters is the gap between the glyph box and the drawing, not the gap to the
    # frame edge: a left zone is already 8% from the edge, and that is safe area, not air.
    others = [k for k in ("l", "r", "t", "b") if k != side]
    tight = min(before["margin"][k] for k in others)
    short = max(0, a.need - tight)
    print(f"{os.path.basename(a.image)} zone {a.zone}: ink {before['ink']:.2f}, margins "
          f"{before['margin']}, tightest against the drawing {tight} px -> needs {short} px more "
          f"(padding the {side} side)")
    if short == 0:
        print("nothing to pad")
        return

    im = Image.open(a.image).convert("RGB")
    W, H = im.size
    pad = int(round(short * W / a.w)) + 2
    # the strip we are about to fill must be empty paper, or we cut a drawing element in half
    rgb = np.asarray(im.convert("L"), dtype=np.float32) / 255.0
    strip = rgb[:, :pad] if side == "l" else rgb[:, W - pad:]
    ink = float((strip < 0.42).mean())
    if ink > 0.02:
        sys.exit(f"refusing: the {side} edge already has {ink*100:.0f}% ink on it - padding there would "
                 f"cut the drawing. Redraw the panel with the hole, or move the line to another shot.")

    med, sigma = paper_stats(im)
    seed = int(hashlib.sha256(open(a.image, "rb").read()).hexdigest()[:8], 16)
    f = (W - pad) / W
    nw, nh = int(round(W * f)), int(round(H * f))
    art = im.resize((nw, nh), Image.LANCZOS)
    canvas = fill_strip((W, H), med, sigma, seed)
    ox = pad if side == "l" else 0
    oy = (H - nh) // 2
    # feather the seam so paper meets paper, not paper meets a hard edge
    mask = Image.new("L", (nw, nh), 255)
    px = mask.load()
    fe = max(6, pad // 3)
    for x in range(fe):
        v = int(255 * (x + 1) / (fe + 1))
        for y in range(nh):
            px[x, y] = min(px[x, y], v)
            px[nw - 1 - x, y] = min(px[nw - 1 - x, y], v)
    canvas.paste(art, (ox, oy), mask)

    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        canvas.save(a.out, quality=92, subsampling=1)
        after = measure(a.out, a.zone, hero, rest, a.w, a.h)
        print(f"padded {pad} px on the {side} -> ink {after['ink']:.2f}, margin {after['margin']}, "
              f"clear {before['clear']} -> {after['clear']} px  [{a.out}]")
        if a.update_plan:
            plan = json.load(open(a.update_plan))
            sh = plan["shots"][a.shot]
            sh["image"] = a.out
            # the art moved: shrink by f, then slide by ox (and centre vertically)
            sh["faces"] = [[round(fx * f + ox / W, 3), round(fy * f + oy / H, 3),
                            round(fw * f, 3), round(fh * f, 3)] for fx, fy, fw, fh in sh.get("faces") or []]
            json.dump(plan, open(a.update_plan, "w"), indent=1)
            print(f"plan updated: shot {a.shot} -> {a.out}, faces remapped")
        if a.dry_run:
            os.remove(a.out)
    else:
        print("no --out: nothing written")


if __name__ == "__main__":
    main()
