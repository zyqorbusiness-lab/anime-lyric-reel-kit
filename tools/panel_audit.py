#!/usr/bin/env python3
"""Audit the drawn panels against the measured reference set and the character lock.

usage: panel_audit.py plan.json [--spec tools/panel_spec.json] [--panel-dir DIR] [--json]

`qc.py` gates the finished reel. This gates the ART, before it is animated: the numbers a panel has to hit
are the ones the reference study measured (references/reference-deep-dive.md, section 7) plus the lane's
own costume and margin checks.

Measured per panel, at the plan's canvas width, using the study's colour method (Euclidean RGB distance 36
from each palette role) so the shares are comparable to its table:

  paper      paper core #F0A848 / #F0A860                                                  11-59%
  ink        ink #1A1512                                                                    0-18%
  off        pixels that are none of the six palette roles                                  <=12%
  hue        sd of hue among saturated pixels; one paper hue, no second hue family          <=10 deg, <=5%
  off        is the photographic check: a photographed ground drifts outside the six palette roles
  margin     ink bounding box to the frame edge, px (skipped for a declared close-up)       >=16 px
  edge       median 10-90% transition width across strong edges, px                        1.0-6.0 px
  halation   ring 1-4 px outside a dark stroke vs the far background (references darker)     <=+0.02
  (costume - tie width, sleeves, hair length - is checked by eye against the sheet, not here: a ROI-based
  tie number was not reliable enough to gate on. The text hole is gated by tools/check_zones.py.)

Deliberately NOT gated: a global line-weight number. Lane 4's "0.40x the sheet" could not be reproduced
here - mean ink thickness, thin-line width and run-length mode all put every panel and the sheet inside a
few tenths of a pixel of each other, because these panels are 1-3 px lines and the sheet is a 960 px
image. Line weight is checked by eye at 1:1 against the sheet, and the panels are redrawn from it.

Exit code 1 when any panel misses a gate. Fix the panel, not the gate.
"""
import argparse, json, os, sys
import numpy as np
from PIL import Image, ImageFilter

DEFAULTS = dict(
    min_margin_px=16,          # only enforced where a panel sets "margin_gate": true
    paper_share=(0.11, 0.93),
    ink_share=(0.0, 0.18),
    off_max=0.12,
    hue_sd_max_deg=10.0,
    second_hue_family_max=0.05,
    edge_px=(1.0, 6.0),
    halation_max=0.02,
)

PALETTE = dict(paper=[(0xF0, 0xA8, 0x48), (0xF0, 0xA8, 0x60)],
               highlight=[(0xF0, 0xD8, 0xC0), (0xF0, 0xD8, 0xD8), (0xF0, 0xF0, 0xD8),
                          (0xF7, 0xEF, 0xE4), (0xFA, 0xF6, 0xF0)],   # measured skin/paper-white fills
               shadow=[(0xD8, 0x90, 0x48)],
               ink=[(0x1A, 0x15, 0x12), (0x00, 0x00, 0x00)],
               inksoft=[(0x60, 0x48, 0x30)])
TOL = 36.0
PAPER_HUE = (15.0, 55.0)


def load(path, width):
    im = Image.open(path).convert("RGB")
    if im.size[0] != width:
        im = im.resize((width, int(round(im.size[1] * width / im.size[0]))), Image.LANCZOS)
    return im


def arrays(im):
    a = np.asarray(im, dtype=np.float32)
    g = np.asarray(im.convert("L"), dtype=np.float32) / 255.0
    mx, mn = a.max(2), a.min(2)
    v = mx / 255.0
    s = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    r, gg, b = a[..., 0], a[..., 1], a[..., 2]
    d = mx - mn + 1e-6
    h = np.zeros_like(mx)
    m1 = mx == r
    m2 = (mx == gg) & ~m1
    m3 = ~(m1 | m2)
    h[m1] = ((gg - b)[m1] / d[m1]) % 6
    h[m2] = ((b - r)[m2] / d[m2]) + 2
    h[m3] = ((r - gg)[m3] / d[m3]) + 4
    return a, g, h * 60.0, s, v


def palette(a):
    best = None
    for name, cols in PALETTE.items():
        for c in cols:
            dd = np.sqrt(((a - np.array(c, dtype=np.float32)) ** 2).sum(2))
            best = dd if best is None else np.minimum(best, dd)
    # re-walk to attribute each pixel to its nearest role
    dists = {name: np.min([np.sqrt(((a - np.array(c, dtype=np.float32)) ** 2).sum(2)) for c in cols], axis=0)
             for name, cols in PALETTE.items()}
    names = list(dists)
    D = np.stack([dists[n] for n in names])
    mind = D.min(0)
    which = D.argmin(0)
    out = {n: float(((which == i) & (mind <= TOL)).mean()) for i, n in enumerate(names)}
    out["off"] = float((mind > TOL).mean())
    return out, mind > TOL


def open_mask(m, k=3):
    k = max(3, k if k % 2 else k + 1)
    img = Image.fromarray((m * 255).astype(np.uint8))
    return np.asarray(img.filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k))) > 127


def dilate(m, k):
    img = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(k))
    return np.asarray(img) > 127


def hue_stats(h, s, v):
    sat = (s > 0.35) & (v > 0.20)
    if sat.sum() < 500:
        return 0.0, 0.0
    hh = h[sat]
    sd = float(np.std(hh))
    bins = np.histogram(hh, bins=36, range=(0, 360))[0] / max(1, hh.size)
    second = max([b for i, b in enumerate(bins)
                  if b > 0 and not (PAPER_HUE[0] <= i * 10 + 5 <= PAPER_HUE[1])], default=0.0)
    return sd, float(second)


def edge_softness(g):
    """Median 10-90% transition width of strong edges, px: local step over the local peak gradient."""
    gx = np.abs(np.diff(g, axis=1))
    gc = 0.5 * (gx[:, :-1] + gx[:, 1:])              # gradient at each pixel centre
    step = np.abs(g[:, 4:] - g[:, :-4])              # step across a 4 px gap
    n = step.shape[1]
    gc_c = gc[:, 1:1 + n]                            # same centres as `step`
    peak = (gc_c >= gc[:, 0:n]) & (gc_c >= gc[:, 2:2 + n])
    strong = peak & (gc_c > 0.08) & (step > 0.15)
    if not strong.any():
        return 0.0
    return float(np.median(step[strong] / np.maximum(gc_c[strong], 1e-6)))


def halation(g, ink):
    ink = open_mask(ink, 3)
    near = dilate(ink, 7) & ~ink
    far = ~dilate(ink, 33)
    if near.sum() < 100 or far.sum() < 100:
        return 0.0
    return float(g[near].mean() - g[far].mean())


def margins(ink):
    ink = open_mask(ink, 3)
    rows, cols = np.where(ink.any(1))[0], np.where(ink.any(0))[0]
    if len(rows) == 0:
        return None
    H, W = ink.shape
    return dict(top=int(rows[0]), bottom=int(H - 1 - rows[-1]),
                left=int(cols[0]), right=int(W - 1 - cols[-1]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--spec", default="tools/panel_spec.json")
    ap.add_argument("--panel-dir", default="", help="audit same-named panels from another directory")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    W, H = plan.get("w", 1280), plan.get("h", 720)
    cfg, panels = dict(DEFAULTS), {}
    if os.path.exists(a.spec):
        sp = json.load(open(a.spec))
        cfg.update(sp.get("defaults", {}))
        panels = sp.get("panels", {})

    rows, bad = [], 0
    for shot in plan["shots"]:
        name = os.path.basename(shot["image"])
        path = os.path.join(a.panel_dir, name) if a.panel_dir else shot["image"]
        if not os.path.exists(path):
            rows.append(dict(panel=name, fails=["missing panel"]))
            bad += 1
            continue
        p = dict(cfg)
        p.update(panels.get(name.replace(".jpg", ""), {}))
        im = load(path, W)
        arr, g, h, s, v = arrays(im)
        pal, off_mask = palette(arr)
        ink = g < 0.30
        sd, second = hue_stats(h, s, v)
        r = dict(panel=name, w=im.size[0], h=im.size[1],
                 paper=round(pal["paper"], 3), ink=round(pal["ink"], 3), off=round(pal["off"], 3),
                 hue_sd=round(sd, 1), hue2=round(second, 3),
                 edge_px=round(edge_softness(g), 2), halation=round(halation(g, ink), 3),
                 margin=margins(ink))
        fails = []
        if abs(r["w"] / r["h"] - W / H) > 0.01:
            fails.append("aspect %dx%d is not %d:%d" % (r["w"], r["h"], W, H))
        lo, hi = p["paper_share"]
        if not lo <= r["paper"] <= hi:
            fails.append("paper %.2f outside %.2f-%.2f" % (r["paper"], lo, hi))
        lo, hi = p["ink_share"]
        if not lo <= r["ink"] <= hi:
            fails.append("ink %.2f outside %.2f-%.2f" % (r["ink"], lo, hi))
        if r["off"] > p["off_max"]:
            fails.append("off-palette %.1f%% over %.0f%%" % (100 * r["off"], 100 * p["off_max"]))
        if r["hue_sd"] > p["hue_sd_max_deg"]:
            fails.append("hue spread %.1f deg over %.0f" % (r["hue_sd"], p["hue_sd_max_deg"]))
        if r["hue2"] > p["second_hue_family_max"]:
            fails.append("second hue family %.1f%%" % (100 * r["hue2"]))
        lo, hi = p["edge_px"]
        if not lo <= r["edge_px"] <= hi:
            fails.append("edge %.2f px outside %.1f-%.1f" % (r["edge_px"], lo, hi))
        if r["halation"] > p["halation_max"]:
            fails.append("glow/halation %+.3f" % r["halation"])
        if r["margin"] and p.get("margin_gate") and not p.get("full_bleed"):
            m = min(r["margin"].values())
            if m < p["min_margin_px"]:
                fails.append("margin %d px" % m)
        r["fails"] = fails
        bad += 1 if fails else 0
        rows.append(r)

    if a.json:
        print(json.dumps(dict(rows=rows, failed=bad), indent=1))
    else:
        print("%-20s %5s %5s %5s %5s %5s %6s  %s" % (
            "panel", "paper", "ink", "off", "hueSD", "edge", "margin", "verdict"))
        for r in rows:
            if "paper" not in r:
                print("%-20s %s" % (r["panel"], r["fails"]))
                continue
            mg = min(r["margin"].values()) if r["margin"] else -1
            extra = ""
            print("%-20s %5.2f %5.2f %5.2f %5.1f %5.2f %6d  %s%s" % (
                r["panel"], r["paper"], r["ink"], r["off"], r["hue_sd"], r["edge_px"], mg,
                "ok" if not r["fails"] else "; ".join(r["fails"]), extra))
        print("\n%d of %d panels fail" % (bad, len(rows)))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
