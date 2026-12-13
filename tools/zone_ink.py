#!/usr/bin/env python3
"""Measure the ink under the caption boxes the renderer actually draws.

usage: zone_ink.py plan.json [--ass build/lyrics.ass] [--max 0.28] [--json]

check_zones.py models a caption's width as len(text) * 0.52 * size and measures the
declared text_zone. The renderer does not draw that box: captions_ass.py fits each
line to the width its zone leaves it, so the drawn box can be nearly twice as wide,
and a line that outlasts its shot is drawn over the next panel too.

This tool takes its boxes from the generated ASS itself (the same mask picture_gate
renders), then measures, for every caption event:

  - which shot(s) it is on screen over, and how much of it is over each
  - the ink under the drawn box, on the post-camera pixels of each of those panels,
    scored the same way check_zones scores a zone (mean and worst 3x3 cell)

It fails when any panel a line is drawn over carries more ink under the drawn box
than --max. It does not care where the plan says the zone is; it cares where the
glyphs land.
"""
import argparse
import json
import os
import sys

import numpy as np


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def shot_spans(plan):
    t, out = 0.0, []
    for i, s in enumerate(plan["shots"]):
        d = s.get("dur") or (s.get("end", 0) - s.get("start", 0))
        out.append((i, t, t + d))
        t += d
    return out, t


def face_overlap(box, faces, zoom, move, _cz=None, mask=None, instant=0.0, fps=30):
    """Share of the DRAWN GLYPH PIXELS that land inside a declared face box.

    Glyphs, not the box's rectangle: a caption whose bounding box clips a head by a corner has not put a
    word on the face, and scoring the rectangle would fail it for arithmetic. Ink cannot see a face in this
    style - the skin is bare paper - so the plan's declared faces are the only way to know, and this uses
    the same transform the renderer applies (check_zones.map_face).
    """
    """Share of the caption's drawn box that lands inside a declared face box.

    Ink cannot see a face in this style: the skin is bare paper, so a smooth cheek has almost no edges and
    scores clean. The plan declares where the faces are, and this is the only gate that uses it - the same
    transform the renderer applies (check_zones.map_face), so the box and the face are in one frame.
    """
    if not faces:
        return 0.0
    eff = max(float(zoom), 1.12 if move == "drift" else 1.0)
    bx0, bx1, by0, by1 = box
    glyphs = None
    if mask is not None:
        im = int(min(mask.shape[0] - 1, max(0, round(instant * fps))))
        m = mask[im] < 0.75
        H, W = m.shape
        sub = np.zeros_like(m)
        sub[int(by0 * H):int(by1 * H), int(bx0 * W):int(bx1 * W)] = m[int(by0 * H):int(by1 * H),
                                                                       int(bx0 * W):int(bx1 * W)]
        glyphs = sub
        area = max(1.0, float(sub.sum()))
    else:
        area = max(1e-9, (bx1 - bx0) * (by1 - by0))
    best = 0.0
    for rect in faces:
        x0, y0, x1, y1 = _cz.map_face(rect, eff)
        if glyphs is not None:
            H, W = glyphs.shape
            reg = glyphs[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]
            best = max(best, float(reg.sum()) / area)
        else:
            ix = max(0.0, min(bx1, x1) - max(bx0, x0))
            iy = max(0.0, min(by1, y1) - max(by0, y0))
            best = max(best, (ix * iy) / area)
    return best


def worst_cell(reg):
    h, w = reg.shape
    if h < 3 or w < 3:
        return float(reg.mean())
    cells = [float(reg[int(gy * h / 3):int((gy + 1) * h / 3),
                       int(gx * w / 3):int((gx + 1) * w / 3)].mean())
             for gy in range(3) for gx in range(3)]
    return max(cells)


def glyph_box(mask, instant, fps):
    im = min(mask.shape[0] - 1, max(0, int(instant * fps)))
    m = mask[im] < 0.75
    if not m.any():
        return None
    ys, xs = m.nonzero()
    H, W = m.shape
    return (xs.min() / W, (xs.max() + 1) / W, ys.min() / H, (ys.max() + 1) / H)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--ass", default="")
    ap.add_argument("--max", "--bar", dest="max", type=float, default=0.28,
                    help="placement bar: busiest a drawn caption box may be")
    ap.add_argument("--face", type=float, default=0.02,
                    help="share of the caption's drawn box allowed inside a declared face box")
    ap.add_argument("--override-bar", dest="override_bar", type=float, default=0.12,
                    help="the override safety bar, reported beside the placement bar, not used to pass/fail")
    ap.add_argument("--lyrics", default="", help="accepted for CLI symmetry with check_zones; boxes come from the ASS")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    # Loading the plan is where a misspelled zone or a missing ASS belongs: fail here, once, before any
    # measurement, so no gate can turn a typo into "nothing to score".
    if getattr(a, "ass", "") and not plan.get("ass"):
        plan["ass"] = a.ass
    try:
        import plan_guard as _pg
        _bad = _pg.validate(plan, getattr(a, "lyrics", ""), os.path.dirname(os.path.abspath(a.plan)),
                          render_ready=True)
        if _bad:
            sys.exit("plan will not load:\n  " + "\n  ".join(_bad))
    except ImportError:
        pass
    w, h = int(plan.get("w", 1280)), int(plan.get("h", 720))
    fps = int(plan.get("fps", 30))
    here = os.path.dirname(os.path.abspath(__file__))
    pg = load("pg", os.path.join(here, "picture_gate.py"))
    cz = load("cz", os.path.join(here, "check_zones.py"))

    ass = a.ass or plan.get("ass", "")
    if not ass or not os.path.exists(ass):
        sys.exit(f"no ASS to measure: {ass!r}")

    spans, dur = shot_spans(plan)
    mask = pg.text_mask(ass, plan, dur)
    if mask is None:
        sys.exit("the ASS mask would not render")

    rows, fails = [], []
    for (st, en, x, y, an, text) in pg.ass_boxes(ass):
        box = glyph_box(mask, (st + en) / 2, fps)
        if box is None:
            fails.append(f"{text!r} at {st:.2f}s draws no glyphs")
            continue
        # every panel this line is actually on screen over
        for (i, s0, s1) in spans:
            over = min(en, s1) - max(st, s0)
            if over <= 0.02:
                continue
            shot = plan["shots"][i]
            m = cz.subject_mask(shot["image"], float(shot.get("zoom", 0.08)), shot.get("move", "drift"))
            H, W = m.shape
            reg = m[int(box[2] * H):int(box[3] * H), int(box[0] * W):int(box[1] * W)]
            if not reg.size:
                continue
            ink = max(float(reg.mean()), worst_cell(reg))
            fsh = face_overlap(box, shot.get("faces") or [], float(shot.get("zoom", 0.08)),
                               shot.get("move", "drift"), cz, mask, (st + en) / 2, fps)
            row = dict(text=text, start=round(st, 2), end=round(en, 2), shot=i,
                       panel=os.path.basename(shot["image"]), over=round(over, 2),
                       box=[round(v, 3) for v in box], ink=round(ink, 3), face=round(fsh, 3),
                       ok=(ink <= a.max and fsh <= a.face))
            rows.append(row)
            if not row["ok"]:
                if fsh > a.face:
                    fails.append(f"{text!r} at {st:.2f}s is ON A FACE on {row['panel']} - "
                                 f"{fsh * 100:.0f}% of its drawn box is inside a declared face box")
                else:
                    fails.append(f"{text!r} at {st:.2f}s sits on {row['panel']} with ink {ink:.2f} "
                                 f"under its drawn box (x {box[0]:.2f}-{box[1]:.2f} y {box[2]:.2f}-{box[3]:.2f})")

    if a.json:
        print(json.dumps(dict(pass_=not fails, rows=rows, fails=fails), indent=1))
    else:
        for r in rows:
            print(f"{'ok  ' if r['ok'] else 'FAIL'} {r['text'][:22]:24s} {r['start']:6.2f}-{r['end']:6.2f}s "
                  f"on {r['panel']:18s} ({r['over']:.2f}s) box x {r['box'][0]:.2f}-{r['box'][1]:.2f} "
                  f"y {r['box'][2]:.2f}-{r['box'][3]:.2f}  ink {r['ink']:.2f}")
        print(f"\n{len(rows) - len(fails)} of {len(rows)} drawn caption boxes sit on clean ground "
              f"(limit {a.max})")
        if fails:
            print("ZONE INK: FAIL")
            for f in fails:
                print(" -", f)
        else:
            print("ZONE INK: PASS")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
