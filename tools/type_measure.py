#!/usr/bin/env python3
"""Measure how big the type on a frame really is, in the currency a comparison needs.

usage: type_measure.py frame.png [--box x0,y0,x1,y1] [--face "Playfair Display"] [--cap-frac 0.0] [--json]

It measures what is on the frame, so there is no text argument: the line is whatever the box contains.

A measured "hero 62-110 px, median 72" means nothing until it says what was measured. Three
different numbers come out of the same line:

    ink height   every dark pixel in the text, ascender to descender   (a line with a 'j' is
                                                                        ~0.98 em)
    cap height   a capital letter, baseline to cap line                 (0.70 em in Playfair)
    em           the type size a designer would type into a box         (1.00 em by definition)

So the same 72 px reference reads as 73 em, or 103 em, or 72 em. This tool reports all of them
for a frame, and the em each reading implies for a named face, so two studies can be compared
without guessing which currency the other one used.

The box defaults to the whole frame minus a 2% border; pass --box to isolate the text from art
that also carries ink.
"""
import sys, os, json, argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import typo_metrics as tm  # noqa: E402


def ink_rows(path, box=None, thresh=110):
    import numpy as np
    from PIL import Image
    a = np.asarray(Image.open(path).convert("L"), dtype=np.float32)
    h, w = a.shape
    if box:
        x0, y0, x1, y1 = box
        a = a[y0:y1, x0:x1]
    else:
        m = int(0.02 * min(w, h))
        a = a[m:h - m, m:w - m]
    dark = a < thresh
    if not dark.any():
        return None
    rows = dark.any(axis=1).nonzero()[0]
    cols = dark.any(axis=0).nonzero()[0]
    return dict(h=int(rows.max() - rows.min() + 1), w=int(cols.max() - cols.min() + 1),
                top=int(rows.min()), bottom=int(rows.max()), px=int(dark.sum()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frame")
    ap.add_argument("--box", default="")
    ap.add_argument("--face", default="Playfair Display")
    ap.add_argument("--cap-frac", type=float, default=0.0,
                    help="cap height as a share of em; 0 reads it from the face table")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    box = tuple(int(v) for v in a.box.split(",")) if a.box else None
    m = ink_rows(a.frame, box)
    if not m:
        raise SystemExit("no ink found in the box - widen it or raise the threshold")
    cap = a.cap_frac or {"Playfair Display": 0.700, "Marcellus": 0.690,
                         "Cormorant Garamond Light": 0.660}.get(a.face, 0.700)
    out = dict(frame=a.frame, box=box or "frame minus 2%", ink_h=m["h"], ink_w=m["w"], ink_px=m["px"],
               cap_h=round(m["h"] * cap, 1) if m["h"] else None,
               em_if_ink=round(m["h"] / 0.98, 1),
               em_if_cap=round(m["h"] / cap, 1))
    # what a study's number would mean in each currency
    out["interpretation"] = {
        "if 72 px was cap height": f"{72 / cap:.0f} em",
        "if 72 px was ink height": f"{72 / 0.98:.0f} em",
        "if 72 px was em": "72 em",
    }
    if a.json:
        print(json.dumps(out, indent=1))
    else:
        print(f"{os.path.basename(a.frame)}  ink {m['h']} px tall, {m['w']} wide, {m['px']} ink px")
        print(f"  reads as: ink height {m['h']} px = {out['em_if_ink']:.0f} em"
              f"  |  cap height {out['cap_h']} px = {out['em_if_cap']:.0f} em"
              f"  (cap = {cap:.3f} em in {a.face})")
        print("  a 72 px measurement in that study means: "
              f"{72/cap:.0f} em if it was cap height, {72/0.98:.0f} em if it was ink height, 72 em if it was em")


if __name__ == "__main__":
    main()
