#!/usr/bin/env python3
"""Where the words actually are, from libass. One source of geometry for every gate.

The area a caption occupies is a property of the rendering - font, size, tier, alignment, the pop
and scale ramp - so it is read out of libass instead of estimated from the string length. A length
estimate (len * size * 0.52) is wrong for any glyph wider than average and for every tier smaller
than the one the constant was tuned on.

Both picture_gate.py (is there ink where the words claim?) and check_zones.py (is the art clear
under them?) use this module, so there is one geometry, not two.
"""
import re, subprocess
import numpy as np

W, H = 160, 90          # the small grid both gates compare on


def ass_res(path):
    """The canvas the captions were placed on (PlayResX/PlayResY)."""
    rx, ry = 1280, 720
    for ln in open(path, encoding="utf-8", errors="ignore"):
        if ln.startswith("PlayResX:"): rx = int(ln.split(":")[1])
        elif ln.startswith("PlayResY:"): ry = int(ln.split(":")[1])
    return rx, ry


def _hms(t):
    h, m, s = t.strip().split(":")
    return int(h)*3600 + int(m)*60 + float(s)


def ass_boxes(path):
    """(start, end, x, y, an, text) for every Dialogue event."""
    out = []
    for ln in open(path, encoding="utf-8", errors="ignore"):
        if not ln.startswith("Dialogue:"):
            continue
        p = ln.split(",", 9)
        body = p[9]
        m = re.search(r"\\an(\d)", body)
        pos = re.search(r"\\pos\((-?\d+),(-?\d+)\)", body)
        if not (m and pos):
            continue
        text = body[body.rindex("}")+1:].strip() if "}" in body else body.strip()
        try:
            out.append((_hms(p[1]), _hms(p[2]), int(pos.group(1)), int(pos.group(2)),
                        int(m.group(1)), text))
        except (IndexError, ValueError):
            pass
    return out


def ass_masks(ass, dur, fontsdir="", w=W, h=H, fps=10):
    """Render the ASS alone on white at the canvas, one frame per 100 ms -> boolean masks.

    White, not black: this style's ink is dark, so on black the glyphs would vanish. Returns
    (masks[n, h, w] bool, fps) or (None, fps) when nothing renders.
    """
    vf = f"ass={ass}" + (f":fontsdir={fontsdir}" if fontsdir else "") + f",scale={w}:{h}"
    o = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        f"color=c=white:s=1280x720:d={max(0.2, dur):.3f}:r={fps}",
                        "-vf", vf, "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True)
    a = np.frombuffer(o.stdout, dtype=np.uint8)
    n = a.size // (w*h)
    if n < 1:
        return None, fps
    return (a[:n*w*h].reshape(n, h, w) < 200), fps


def mask_at(masks, fps, t):
    """The mask covering time t, or None."""
    if masks is None:
        return None
    i = min(masks.shape[0]-1, max(0, int(round(t*fps))))
    return masks[i]
