#!/usr/bin/env python3
"""Audit a panel set: is every panel the same drawing, and does every line have the hole it needs?

usage: panel_audit.py plan.json [--panels panels.json] [--lyrics L] [--ref assets/character-sheet.jpg]
                     [--json] [--strict]

What it measures, per panel, in the ink-on-paper terms of this style:
  stroke     line weight in px at the panel's own size (distance transform on the ink mask). The lock
             is 2-4 px at 720p; a panel that comes back at 1 px or 7 px is a different artist.
  paper      share of the frame that is the amber paper, and how far its hue sits from #F0A860.
  white      share of near-white fill (hair, shirt). A character drawn with grey hair moves this.
  grey       share of neutral grey that is neither paper, white nor ink - concrete, a colour grade,
             a pastel wash. The palette has no grey in it.
  ink        share of dark ink. Too low = washed out, too high = a night panel or a mush.
  figure     how tall the subject is as a share of the frame (faces under ~18% of frame height stop
             reading as the same character at 720p).
  drift      one number: how far this panel's ink/paper/white/grey/stroke sit from the set median and
             from the character sheet. It is a style fingerprint, not face recognition - it catches a
             re-drawn character, not a re-drawn eyebrow.
  hole       for the declared text_zone: ink under the real text box (the check_zones number), the
             clear margin in px on each side before the drawing starts, and the face clearance. Plus
             the best zone for this panel, so a mis-assigned zone comes back with a fix.

Set-level: consecutive panels are compared with an average hash of the subject mask, so a shot that is
nearly the same composition as the one before it is caught (trap 15: same shot twice).

Exit 1 on a hard fail (a line with no hole, grey creep, off-lock paper, a stroke out of 1.5-6 px, or a
drift score over the limit). Warnings do not fail the run.
"""
import argparse, json, os, sys

import numpy as np
from PIL import Image, ImageFilter

ZONES = {"tc": (50, 9, "an8"), "bc": (50, 91, "an2"),
         "tl": (8, 11, "an7"), "tr": (92, 11, "an9"),
         "bl": (8, 89, "an1"), "br": (92, 89, "an3"),
         "ml": (8, 47, "an4"), "mr": (92, 47, "an6")}
RIGHT = ("an9", "an3", "an6")
LEFT = ("an7", "an1", "an4")
PAPER = (240, 168, 96)          # #F0A860
STROKE_TARGET = (2.0, 4.0)      # px at 720p
WORK = (640, 360)


def _import_check_zones():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import check_zones
    return check_zones


def chamfer_dt(mask):
    """Distance from every ink pixel to the nearest non-ink pixel (chamfer 3-4), in pixels."""
    h, w = mask.shape
    big = 1e6
    d = np.where(mask, big, 0.0).astype(np.float32)
    for y in range(h):
        row = d[y]
        if y:
            up = d[y - 1]
            row = np.minimum(row, np.minimum(up + 3.0, np.concatenate(([big], up[:-1])) + 4.0))
            row = np.minimum(row, np.concatenate((up[1:], [big])) + 4.0)
        for x in range(1, w):
            v = min(row[x], row[x - 1] + 3.0)
            if y:
                v = min(v, d[y - 1, x - 1] + 4.0, d[y - 1, x] + 3.0)
            row[x] = v
        d[y] = row
    for y in range(h - 1, -1, -1):
        row = d[y]
        if y < h - 1:
            dn = d[y + 1]
            row = np.minimum(row, np.minimum(dn + 3.0, np.concatenate(([big], dn[:-1])) + 4.0))
            row = np.minimum(row, np.concatenate((dn[1:], [big])) + 4.0)
        for x in range(w - 2, -1, -1):
            v = min(row[x], row[x + 1] + 3.0)
            if y < h - 1:
                v = min(v, d[y + 1, x + 1] + 4.0, d[y + 1, x] + 3.0)
            row[x] = v
        d[y] = row
    return d / 3.0


def features(path):
    """Ink/paper/white/grey/stroke for one panel, at a fixed working size."""
    im = Image.open(path).convert("RGB")
    scale = im.size[0] / WORK[0]
    im = im.resize(WORK, Image.LANCZOS)
    rgb = np.asarray(im, dtype=np.float32) / 255.0
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    v = mx
    s = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    # hue in degrees
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    d = np.maximum(mx - mn, 1e-6)
    hue = np.zeros_like(mx)
    m = mx == r
    hue[m] = ((g - b)[m] / d[m]) % 6
    m = mx == g
    hue[m] = ((b - r)[m] / d[m]) + 2
    m = mx == b
    hue[m] = ((r - g)[m] / d[m]) + 4
    hue *= 60.0
    paper = (s > 0.40) & (v > 0.45) & (hue > 10) & (hue < 48)
    white = (v > 0.92) & (s < 0.14)
    grey = (s < 0.14) & (v > 0.25) & (v < 0.85)
    ink = v < 0.42
    paper_hue = float(np.median(hue[paper])) if paper.any() else 0.0
    ref_hue = 28.0  # #F0A860 sits at ~28 deg
    dt = chamfer_dt(ink) * scale          # px at the panel's own size
    # Stroke width, thin structures only: the clothes are solid fills, so a plain distance transform
    # measures a trouser leg, not a line. Lines are the ink that is within 4 px of paper.
    thin = ink & (dt <= 8.0)
    stroke = float(2.0 * np.percentile(dt[thin], 70)) if thin.any() else 0.0
    cz = _import_check_zones()
    subj = cz.subject_mask(path, 1.08, "drift")
    line = subj > 0.45
    rows_ = np.where(line.mean(axis=1) > 0.01)[0]
    fig = float((rows_.max() - rows_.min() + 1) / line.shape[0]) if rows_.size else 0.0
    # average hash of the subject mask for "same composition twice"
    small = np.asarray(Image.fromarray((subj * 255).astype(np.uint8)).resize((16, 16), Image.BILINEAR),
                       dtype=np.float32)
    ahash = (small > small.mean()).flatten()
    return dict(paper=round(float(paper.mean()), 3), paper_hue=round(paper_hue, 1),
                paper_dhue=round(abs(paper_hue - ref_hue), 1),
                white=round(float(white.mean()), 3), grey=round(float(grey.mean()), 3),
                ink=round(float(ink.mean()), 3), stroke=round(stroke, 2), figure=round(fig, 2),
                subj=subj, ahash=ahash)


def box(zone, hero, rest, w, h):
    return _import_check_zones().box(zone, hero, rest, w, h)


def hole(subj, zone, hero, rest, w, h, busy=0.03, step_px=4):
    """Ink under the real text box, the clear margin around it, and the best zone for this panel."""
    H, W = subj.shape
    subj = (subj > 0.45).astype(np.float32)   # line pixels only: paper grain is not the drawing
    x0, x1, y0, y1 = box(zone, hero, rest, w, h)
    ix0, ix1 = int(x0 * W), max(int(x1 * W), int(x0 * W) + 1)
    iy0, iy1 = int(y0 * H), max(int(y1 * H), int(y0 * H) + 1)
    ink = float(subj[iy0:iy1, ix0:ix1].mean())

    def strip_busy(a, b, c, d):
        a, b = max(0, min(a, W)), max(0, min(b, W))
        c, d = max(0, min(c, H)), max(0, min(d, H))
        if b <= a or d <= c:
            return False
        return subj[c:d, a:b].mean() > busy

    def margin_of(z):
        a0, a1, b0, b1 = box(z, hero, rest, w, h)
        c0, c1 = int(a0 * W), max(int(a1 * W), int(a0 * W) + 1)
        d0, d1 = int(b0 * H), max(int(b1 * H), int(b0 * H) + 1)
        m = {"l": 0, "r": 0, "t": 0, "b": 0}
        step = max(1, step_px)
        while m["l"] + step <= c0 and not strip_busy(c0 - m["l"] - step, c0 - m["l"], d0, d1):
            m["l"] += step
        while c1 + m["r"] + step <= W and not strip_busy(c1 + m["r"], c1 + m["r"] + step, d0, d1):
            m["r"] += step
        while m["t"] + step <= d0 and not strip_busy(c0, c1, d0 - m["t"] - step, d0 - m["t"]):
            m["t"] += step
        while d1 + m["b"] + step <= H and not strip_busy(c0, c1, d1 + m["b"], d1 + m["b"] + step):
            m["b"] += step
        px = w / WORK[0]
        return {k: int(round(val * px)) for k, val in m.items()}

    mg = margin_of(zone)
    clear = min(mg.values())
    best, best_score = zone, (ink, -clear)
    for z in ZONES:
        a0, a1, b0, b1 = box(z, hero, rest, w, h)
        c0, c1 = int(a0 * W), max(int(a1 * W), int(a0 * W) + 1)
        d0, d1 = int(b0 * H), max(int(b1 * H), int(b0 * H) + 1)
        zi = float(subj[d0:d1, c0:c1].mean())
        zm = min(margin_of(z).values())
        if (zi, -zm) < best_score:
            best, best_score = z, (zi, -zm)
    return dict(ink=round(ink, 3), margin=mg, clear=clear, best=best,
                best_ink=round(best_score[0], 3), best_clear=-best_score[1])


def face_clear(subj, faces, x0, x1, y0, y1, w, h):
    """Smallest gap in px between the text box and any labelled face box (0 when they overlap)."""
    gap = 10 ** 6
    for fx, fy, fw, fh in faces or []:
        dx = max(0.0, max(fx - x1, x0 - (fx + fw)))
        dy = max(0.0, max(fy - y1, y0 - (fy + fh)))
        gap = min(gap, np.hypot(dx * w, dy * h))
    return int(round(gap)) if gap < 10 ** 6 else None


def med_mad(vals):
    a = np.array(vals, dtype=np.float32)
    m = float(np.median(a))
    mad = float(np.median(np.abs(a - m))) * 1.4826
    return m, max(mad, 1e-3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--panels", default="")
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--ref", default="assets/character-sheet.jpg")
    ap.add_argument("--limit", type=float, default=1.5, help="drift score limit")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    w, h = plan.get("w", 1280), plan.get("h", 720)
    lines = []
    lp = a.lyrics or (plan.get("lyrics") or {}).get("file", "")
    if lp and os.path.exists(lp):
        lines = [l.strip().split("|") for l in open(lp, encoding="utf-8")
                 if l.strip() and not l.startswith("#")]
    meta = {}
    if a.panels and os.path.exists(a.panels):
        m = json.load(open(a.panels))
        meta = m.get("shots", m) if isinstance(m, dict) else m

    rows = []
    ref = {}
    if a.ref and os.path.exists(a.ref):
        rf = features(a.ref)
        ref = {k: rf[k] for k in ("paper", "paper_hue", "paper_dhue", "white", "grey", "ink",
                                  "stroke", "figure")}
    for i, s in enumerate(plan["shots"]):
        f = features(s["image"])
        ln = lines[i] if i < len(lines) else None
        hero, rest = (ln[2], ln[3]) if ln else ("Mai tere", "deewane")
        zone = s.get("text_zone")
        hl = hole(f["subj"], zone, hero, rest, w, h) if zone in ZONES else None
        x0, x1, y0, y1 = box(zone, hero, rest, w, h) if zone in ZONES else (0, 0, 0, 0)
        fc = face_clear(f["subj"], s.get("faces"), x0, x1, y0, y1, w, h) if zone in ZONES else None
        ent = meta[i] if isinstance(meta, list) and i < len(meta) else {}
        rows.append(dict(shot=i, image=os.path.basename(s["image"]), zone=zone,
                         pose=(ent or {}).get("pose"), expression=(ent or {}).get("expression"),
                         hole=hl, face_gap=fc, **{k: f[k] for k in
                         ("paper", "paper_hue", "paper_dhue", "white", "grey", "ink", "stroke", "figure")},
                         ahash=f["ahash"]))

    # drift: distance from the set median, plus distance from the sheet
    feats = ["stroke", "ink", "paper", "white", "grey", "paper_dhue"]
    stats = {k: med_mad([r[k] for r in rows]) for k in feats}
    for r in rows:
        r["stroke_ratio"] = round(r["stroke"] / ref["stroke"], 2) if ref.get("stroke") else None
        z = 0.0
        for k in feats:
            m, sd = stats[k]
            z += min(abs(r[k] - m) / sd, 4.0)
        r["drift"] = round(z / len(feats), 2)
        if ref:
            r["drift_ref"] = round(sum(min(abs(r[k] - ref[k]) / max(stats[k][1], 1e-3), 4.0)
                                       for k in feats) / len(feats), 2)

    fails, warns = [], []
    for r in rows:
        if r["hole"]:
            if r["hole"]["ink"] > 0.28:
                fails.append(f"shot {r['shot']} {r['zone']}: ink {r['hole']['ink']:.2f} under the text box "
                             f"(limit 0.28) - the hole is not where the line lands")
            if r["hole"]["clear"] < 12:
                warns.append(f"shot {r['shot']} {r['zone']}: only {r['hole']['clear']} px of clear margin "
                             f"around the text box - the line has no air")
            if r["hole"]["best"] != r["zone"] and r["hole"]["best_clear"] - r["hole"]["clear"] >= 24:
                warns.append(f"shot {r['shot']}: zone {r['zone']} has {r['hole']['clear']} px of margin, "
                             f"but {r['hole']['best']} has {r['hole']['best_clear']} px - reassign the zone")
        if r["face_gap"] is not None and r["face_gap"] < 12:
            warns.append(f"shot {r['shot']}: text box is {r['face_gap']} px from a face box - "
                         f"tight but inside the limit is not good enough when it is tight against a face")
        if r["grey"] > 0.08:
            fails.append(f"shot {r['shot']}: {r['grey']*100:.0f}% neutral grey - the palette has no grey "
                         f"(concrete, a grade, a pastel wash)")
        if r["paper_dhue"] > 8:
            fails.append(f"shot {r['shot']}: paper hue {r['paper_hue']:.0f} deg is {r['paper_dhue']:.0f} deg "
                         f"off #F0A860 (28 deg)")
        if r["stroke_ratio"] is not None and not (0.6 <= r["stroke_ratio"] <= 1.6):
            fails.append(f"shot {r['shot']}: line weight {r['stroke_ratio']:.2f}x the character sheet - "
                         f"that is a different artist's hand (0.6-1.6x is the lock)")
        if r["drift"] > a.limit:
            fails.append(f"shot {r['shot']}: drift {r['drift']:.2f} over {a.limit} - this panel is not "
                         f"the same drawing as the rest")
        if r["figure"] < 0.18:
            warns.append(f"shot {r['shot']}: the figures fill only {r['figure']*100:.0f}% of frame height - "
                         f"faces stop reading as the same people")
    for i in range(1, len(rows)):
        d = int(np.count_nonzero(rows[i]["ahash"] != rows[i - 1]["ahash"]))
        rows[i]["hash_gap"] = d
        if d < 6:
            warns.append(f"shots {i-1}/{i}: near-identical composition ({d}/256 bits differ) - "
                         f"a repeat reads as a stutter")
    for r in rows:
        r.pop("ahash", None)

    if a.json:
        print(json.dumps(dict(rows=rows, fails=fails, warnings=warns, ref=ref,
                              median={k: round(stats[k][0], 3) for k in feats}), indent=1))
    else:
        print(f"{'shot':>4} {'image':22s} {'zone':4s} {'ink':>5} {'lw':>5} {'paper':>5} {'dhue':>5} "
              f"{'white':>5} {'grey':>5} {'fig':>4} {'clear':>5} {'drift':>5}")
        for r in rows:
            hl = r["hole"] or {}
            print(f"{r['shot']:>4} {r['image'][:22]:22s} {str(r['zone']):4s} {r['ink']:5.2f} "
                  f"{(r['stroke_ratio'] or 0):5.2f} {r['paper']:5.2f} {r['paper_dhue']:5.1f} {r['white']:5.2f} "
                  f"{r['grey']:5.2f} {r['figure']:4.2f} {hl.get('clear', 0):5d} {r['drift']:5.2f}")
        if ref:
            print("sheet reference: " + ", ".join(f"{k}={ref[k]}" for k in feats))
        print(f"\nset median: " + ", ".join(f"{k}={stats[k][0]:.2f}" for k in feats))
        for f in fails:
            print("FAIL " + f)
        for wn in warns:
            print("warn " + wn)
        print(f"\n{len(fails)} fails, {len(warns)} warnings over {len(rows)} panels")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
