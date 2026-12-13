#!/usr/bin/env python3
"""Build a natively tall 1080x1920 panel from a 16:9 one, without cropping the art.

usage: vertical_panels.py in.jpg out.jpg

plan_vertical.py takes a plan and writes every panel into a directory, and calls this tool for each one.

A 16:9 panel cannot fill 9:16 without losing 44% of its width. This builds the tall canvas the art
should have been drawn on: the panel sits as a full-bleed band, its own paper continues above and
below, and the two clean shelves are left empty on purpose - that is where the words go.

Two uses:
  - as the art brief. Hand the output to the image model as an edit of the character sheet and ask
    it to draw the shelf areas in the same ink and paper. The composition is then native.
  - as the fallback panel. Rendered as-is it is exactly the paper stage assemble_vertical.py builds,
    so a reel can ship from 16:9 art while new art is drawn.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
import assemble_vertical as av


def build(src, dst, layout="band"):
    shot = dict(image=src, layout=layout)
    stage = av.stage_native(shot, src) if layout == "native" else av.stage_band(shot, src)
    os.makedirs(os.path.dirname(os.path.abspath(dst)) or ".", exist_ok=True)
    stage.save(dst, quality=92, subsampling=0)
    return dst


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    p = build(sys.argv[1], sys.argv[2])
    print(f"{p}: 1080x1920")
