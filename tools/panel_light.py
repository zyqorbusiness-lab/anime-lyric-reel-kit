#!/usr/bin/env python3
"""Put the style's own white cloud into a panel's empty sky, at the panel's own scale.

usage: panel_light.py panel.jpg --sprite cloud.png --at 0.58,0.10 [--mirror] [--peak 0.94] \
         [--out panel-lit.jpg] [--report]

Why this exists
---------------
The grade gate reads the median per-frame p99 of relative luminance and needs it at or above 0.895, the
study's own floor (grade.py, TARGET["shoulder_p99"]). In the reference reels that p99 is carried by near-white
area: lit clouds, white collars, eye whites, over roughly 1-3% of the frame. These panels have the vocabulary
but not the area - a cloud here and there, drawn at 0.84-0.90 - so the top 1% of the frame sits at 0.79-0.88
and the gate is right to say the reel has no highlight.

Two things were tried before this and both are wrong: a soft radial patch of light (measures fine, reads as a
bloom, and this style has no halation - references/grade.md), and a luminance lift of the drawn whites (whitens
bare skin, because skin IS paper in this style). So the light here is added as what the references add: a
drawn cloud, taken from the set's own art so the line weight, the fill and the stipple are the same artist's,
placed at 1:1 in empty sky, with only that cloud's own fill lifted to --peak. Nothing already drawn is moved,
rescaled or restaged, and no pixel outside the pasted cloud is touched.

--sprite is the cloud to paste (crop one from a panel that already has it). --at is the top-left corner in
normalised panel coordinates. --mirror flips it, so the same sprite does not read as a stamp across a set.
--report prints the panel's p99 before and after.
"""
import argparse, os, sys

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from grade import rel_y, _YROW

# The paper the sprite was cut from; pixels this close to it are background, not cloud.
SPRITE_PAPER = (237, 165, 93)
TARGET_LIN = np.array([1.0, 0.97, 0.90], dtype=np.float64)     # warm near-white, the cloud's lit fill
TARGET_Y = float(TARGET_LIN @ _YROW)


def srgb_decode(rgb):
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def srgb_encode(lin):
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(np.clip(lin, 0, None), 1 / 2.4) - 0.055)


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def sprite_mask(sprite, feather=1.2):
    a = np.asarray(sprite, dtype=np.float64) / 255.0
    paper = np.array(SPRITE_PAPER, dtype=np.float64) / 255.0
    alpha = np.clip((np.abs(a - paper).max(-1) - 0.03) / 0.05, 0.0, 1.0)
    if feather:
        alpha = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8))
                           .filter(ImageFilter.GaussianBlur(feather)), dtype=np.float64) / 255.0
    return alpha


def light(panel, sprite, at, mirror=False, peak=0.94):
    im = panel.convert("RGB").copy()
    W, H = im.size
    if mirror:
        sprite = sprite.transpose(Image.FLIP_LEFT_RIGHT)
    alpha = sprite_mask(sprite)
    px, py = int(float(at[0]) * W), int(float(at[1]) * H)
    if px + sprite.width > W or py + sprite.height > H:
        raise SystemExit(f"cloud at {at} runs off the {W}x{H} panel; move it inside")
    layer = im.copy()
    layer.paste(sprite, (px, py))
    mask = Image.new("L", im.size, 0)
    mask.paste(Image.fromarray((alpha * 255).astype(np.uint8)), (px, py))
    im = Image.composite(layer, im, mask)

    # Lift only the pasted cloud's own fill. The stipple and the outline are dark and stay put; the paper
    # around it is outside the mask, so skin, hair and the drawing are untouched.
    arr = np.asarray(im, dtype=np.float64) / 255.0
    lin = srgb_decode(arr)
    y = rel_y(arr)
    m = np.zeros((H, W))
    m[py:py + sprite.height, px:px + sprite.width] = alpha
    w = np.clip((y - 0.55) / 0.20, 0.0, 1.0)
    w = (w * w * (3 - 2 * w)) * m
    target = TARGET_LIN * (float(peak) / TARGET_Y)
    if target.max() > 1.0:
        raise SystemExit(f"--peak {peak} is above what this warm hue reaches without clipping "
                         f"({TARGET_Y:.3f})")
    out = lin + (target - lin) * w[..., None]
    return Image.fromarray((np.clip(srgb_encode(out), 0, 1) * 255).round().astype(np.uint8))


def garment(panel, boxes, peak=0.97, sat_max=0.35, lo=0.55, hi=0.75):
    """Lift the drawn whites of the garments inside the given boxes, and nothing else.

    Garment whites (collars, shirt folds) are near-neutral and bright; skin in this style is warm paper. A
    saturation gate alone is not enough - a girl's bare legs read pale and neutral too, which is how an earlier
    whole-panel lift turned them into stockings - so the lift is also confined to boxes drawn around the
    garments. Every pixel outside those boxes is returned unchanged.
    """
    arr = np.asarray(panel.convert("RGB"), dtype=np.float64) / 255.0
    lin = srgb_decode(arr)
    y = rel_y(arr)
    mx = arr.max(-1); mn = arr.min(-1)
    sat = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    w = smoothstep((y - lo) / max(hi - lo, 1e-6))
    w = w * (1.0 - smoothstep((sat - sat_max * 0.6) / max(sat_max * 0.4, 1e-6)))
    h, W = y.shape
    m = np.zeros((h, W))
    for box in boxes:
        x0, y0, x1, y1 = box
        m[int(y0 * h):int(y1 * h), int(x0 * W):int(x1 * W)] = 1.0
    m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3)),
                   dtype=np.float64) / 255.0
    w = w * m
    target = TARGET_LIN * (float(peak) / TARGET_Y)
    if target.max() > 1.0:
        raise SystemExit(f"--peak {peak} is above what this warm hue reaches without clipping "
                         f"({TARGET_Y:.3f})")
    out = lin + (target - lin) * w[..., None]
    return Image.fromarray((np.clip(srgb_encode(out), 0, 1) * 255).round().astype(np.uint8))


def report(panel, tag=""):
    rgb = np.asarray(panel.convert("RGB"), dtype=np.float64) / 255.0
    y = rel_y(rgb)
    print(f"{tag}p99 {np.percentile(y, 99):.3f}  >=0.895 {100 * (y >= 0.895).mean():.2f}%  "
          f">=0.93 {100 * (y >= 0.93).mean():.2f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("panel")
    ap.add_argument("--sprite", default="", help="the cloud image to paste, cropped from a panel that has one")
    ap.add_argument("--at", default="", help="top-left corner in normalised panel coordinates, x,y")
    ap.add_argument("--mirror", action="store_true", help="flip the sprite so it is not a stamp")
    ap.add_argument("--peak", type=float, default=0.94,
                    help="relative luminance the cloud's fill reaches (floor 0.895, ceiling 0.985)")
    ap.add_argument("--out", default="", help="where to write; defaults to overwriting the panel")
    ap.add_argument("--quality", type=int, default=95)
    ap.add_argument("--garment", action="append", default=[],
                    help="x0,y0,x1,y1 box around a garment to lift instead of pasting a cloud; repeatable")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()

    at = ()
    if not a.garment:
        at = tuple(float(v) for v in a.at.split(","))
        if len(at) != 2:
            sys.exit(f"--at wants x,y, got {a.at!r}")
    panel = Image.open(a.panel)
    if a.report:
        report(panel, f"{os.path.basename(a.panel)} before: ")
    if a.garment:
        boxes = [tuple(float(v) for v in b.split(",")) for b in a.garment]
        for b in boxes:
            if len(b) != 4:
                sys.exit(f"--garment wants x0,y0,x1,y1, got {b!r}")
        lit = garment(panel, boxes, a.peak)
    else:
        lit = light(panel, Image.open(a.sprite), at, a.mirror, a.peak)
    if a.report:
        report(lit, f"{os.path.basename(a.panel)} after:  ")
    out = a.out or a.panel
    lit.save(out, quality=a.quality, subsampling=0)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
