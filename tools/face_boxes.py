#!/usr/bin/env python3
"""Derive a panel's figure box from the art, so the face gate has boxes that describe the picture.

usage: face_boxes.py examples/example-05/plan.json [--apply] [--draw DIR]

Why this exists: zone_ink now checks that a caption never lands on a face, and it found p8_wall declaring
[[0.35, 0.30, 0.45, 0.50]] - a box reaching into the middle of a frame whose art is in the bottom right
corner. A declared box that does not describe the art is worse than no box: it fails honest captions and
passes dishonest ones.

What a box is here: the bounding region of the panel's drawn content, measured from edge density in the same
framing the renderer shows. In this style the skin is bare paper, so a head is not a colour region and cannot
be found by looking for skin - it is found by the lines around it (hair, lashes, jaw), which is exactly what
the subject mask measures. The box is deliberately the whole figure rather than the head alone: words on a
shoulder are as wrong as words on a cheek, and the reference reels keep captions off the figures entirely.

A box is reported with the share of the panel's ink it covers and the share of the frame it occupies, so a
reader can tell a tight figure box from one that swallowed the panel. --draw writes a copy of each panel with
the box outlined, because a measurement nobody looked at is how the stale box got in.
"""
import argparse
import glob
import json
import os
import sys


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def figure_box_dark(np, Image, ImageFilter, path, zoom, move, dark=0.32, blur_frac=0.05, cut=0.55,
                    pad=0.02):
    """Normalized [x, y, w, h] around the panel's figures, from DARK MASS rather than edge density.

    Edge density finds the scenery too - the horizon, the grass, a power line are all lines - and a box
    around "everything drawn" covers most of the frame and would fail every caption honestly placed in a
    zone the artist left empty. The figures are the large dark masses: hair, skirts, trousers, ties. Blurring
    the dark mask with a window wider than a line and keeping the cells above a fraction of the peak leaves
    the bodies and drops the scenery, which is what the words must stay off.
    """
    im = Image.open(path).convert("RGB")
    eff = max(float(zoom), 1.12 if move == "drift" else 1.0)
    if eff > 1.001:
        W0, H0 = im.size
        cw, ch = int(W0 / eff), int(H0 / eff)
        im = im.crop(((W0 - cw) // 2, (H0 - ch) // 2, (W0 + cw) // 2, (H0 + ch) // 2))
    g = np.asarray(im.convert("L"), dtype=np.float32) / 255.0
    H, W = g.shape
    m = (g < dark).astype(np.float32)
    r = max(3, int(blur_frac * min(W, H)))
    from PIL import Image as _I
    dens = np.asarray(_I.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(r)),
                      dtype=np.float32) / 255.0
    if dens.max() <= 1e-6:
        return None, 0.0
    hot = dens >= (cut * dens.max())
    if not hot.any():
        return None, 0.0
    ys, xs = hot.nonzero()
    x0, x1 = xs.min() / W, (xs.max() + 1) / W
    y0, y1 = ys.min() / H, (ys.max() + 1) / H
    # A head is a dark mass too, but on a wide shot the road can out-mass it and the box starts at the knees.
    # Take the topmost hot pixel among the hot COLUMNS: a figure's column reaches up through its hair, while
    # the road's columns do not, so the box grows upward over the head and stays where it was elsewhere.
    tops = []
    for cx in np.unique(xs):
        col = np.nonzero(hot[:, cx])[0]
        if col.size:
            tops.append(col.min())
    if tops:
        y0 = min(y0, float(np.percentile(tops, 5)) / H)
    x0, y0 = max(0.0, x0 - pad), max(0.0, y0 - pad)
    x1, y1 = min(1.0, x1 + pad), min(1.0, y1 + pad)
    share = float(m[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)].sum() / max(1e-9, m.sum()))
    return [round(x0, 3), round(y0, 3), round(x1 - x0, 3), round(y1 - y0, 3)], round(share, 3)


def figure_box(cz, np, path, zoom, move, thresh=0.30, pad=0.02):
    """Normalized [x, y, w, h] around the panel's drawn content, in the framed crop."""
    m = cz.subject_mask(path, float(zoom), move)
    H, W = m.shape
    hot = m >= thresh
    if not hot.any():
        return None, 0.0
    ys, xs = hot.nonzero()
    x0, x1 = xs.min() / W, (xs.max() + 1) / W
    y0, y1 = ys.min() / H, (ys.max() + 1) / H
    # A head is a dark mass too, but on a wide shot the road can out-mass it and the box starts at the knees.
    # Take the topmost hot pixel among the hot COLUMNS: a figure's column reaches up through its hair, while
    # the road's columns do not, so the box grows upward over the head and stays where it was elsewhere.
    tops = []
    for cx in np.unique(xs):
        col = np.nonzero(hot[:, cx])[0]
        if col.size:
            tops.append(col.min())
    if tops:
        y0 = min(y0, float(np.percentile(tops, 5)) / H)
    x0, y0 = max(0.0, x0 - pad), max(0.0, y0 - pad)
    x1, y1 = min(1.0, x1 + pad), min(1.0, y1 + pad)
    cover = float(m[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)].sum() / max(1e-9, m.sum()))
    return [round(x0, 3), round(y0, 3), round(x1 - x0, 3), round(y1 - y0, 3)], round(cover, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--apply", action="store_true", help="write the derived boxes into the plan")
    ap.add_argument("--out", default="", help="where to write the plan (default: in place when --apply)")
    ap.add_argument("--draw", default="", help="directory for panels with the box outlined")
    ap.add_argument("--method", choices=("dark", "edges"), default="dark",
                    help="dark = the figures' dark mass (default); edges = every drawn line, which finds the "
                         "scenery too and covers most of the frame")
    ap.add_argument("--dark", type=float, default=0.32, help="luma below this counts as ink")
    ap.add_argument("--blur", type=float, default=0.05, help="density window as a fraction of the short side")
    ap.add_argument("--cut", type=float, default=0.55, help="keep cells at this fraction of the peak density")
    ap.add_argument("--thresh", type=float, default=0.30)
    a = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    cz = load("cz", os.path.join(here, "check_zones.py"))
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter

    plan = json.load(open(a.plan))
    boxes = {}
    print(f"{'panel':22s} {'derived box':34s} {'ink covered':>11s}  {'was':34s}")
    for sh in plan["shots"]:
        img = sh["image"]
        if img in boxes:
            continue
        if a.method == "edges":
            box, cover = figure_box(cz, np, img, sh.get("zoom", 0.08), sh.get("move", "drift"), a.thresh)
        else:
            box, cover = figure_box_dark(np, Image, ImageFilter, img, sh.get("zoom", 0.08),
                                         sh.get("move", "drift"), a.dark, a.blur, a.cut)
        boxes[img] = box
        old = sh.get("faces")
        print(f"{os.path.basename(img):22s} {str(box):34s} {cover:11.2f}  {str(old):34s}")
        if a.draw and box:
            im = Image.open(img).convert("RGB")
            W, H = im.size
            d = ImageDraw.Draw(im)
            d.rectangle([box[0] * W, box[1] * H, (box[0] + box[2]) * W, (box[1] + box[3]) * H],
                        outline=(200, 30, 30), width=6)
            os.makedirs(a.draw, exist_ok=True)
            im.save(os.path.join(a.draw, os.path.basename(img)))

    missing = [b for b, v in boxes.items() if v is None]
    if missing:
        print(f"no box derived for {len(missing)} panel(s): {missing}")

    if a.apply:
        for sh in plan["shots"]:
            b = boxes.get(sh["image"])
            if b:
                sh["faces"] = [b]
        out = a.out or a.plan
        if a.out and os.path.abspath(a.out) == os.path.abspath(a.plan):
            sys.exit("--out must not be the plan passed in when --out is given")
        json.dump(plan, open(out, "w"), indent=1)
        print(f"boxes written to {out}")
    print(f"{len(boxes)} panel(s) measured")


if __name__ == "__main__":
    main()
