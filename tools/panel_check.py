#!/usr/bin/env python3
"""Keep a new panel on-model with the reel it is joining.

usage:
  panel_check.py new_panel.jpg --ref examples/example-05        # gate one panel
  panel_check.py --calibrate examples/example-05                # print the reference model as JSON

Trap 1 in `references/traps.md` is character drift: each panel drawn fresh drifts the face, the hair, the
tie. Colour and ink drift the same way and are measurable, so this checks the half of "on-model" that is a
number instead of an opinion:

  paper     the panel's modal colour against the reference set's paper (dE76)
  ink       the darkest line against the set's darkest line (L*)
  ink share how much of the panel is ink - too little means the lines got thinner or paler
  edges     edge density, a proxy for stroke weight
  value     the L* histogram against the set's, which catches a panel that is overall too dark or too flat

The reference model is the reel's own approved panels, not a number I chose: every tolerance is the set's
own spread, with a floor so a suspiciously uniform set does not produce a zero tolerance. `--calibrate`
prints exactly what it measured, so the model can be checked and argued with.

What this cannot do: it cannot tell whether the face is the same face. Two different people drawn on the
same paper with the same ink pass. Identity is a drawing problem - see lane 4 / the character sheet.
"""
import argparse, json, os, sys
import numpy as np
from PIL import Image, ImageFilter

# floors, so a set that happens to be uniform still gets a usable tolerance
FLOOR = dict(paper_dE=4.0, ink_L=4.0, ink_ab=6.0, ink_share=0.45, edges=0.35, hist=0.35)


def _lab(rgb):
    M = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    W = np.array([0.95047, 1.0, 1.08883])
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    xyz = (lin @ M.T) / W
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def stats(path):
    im = Image.open(path).convert("RGB")
    if im.size[0] > 640:                       # measurements are scale-free, so work small and fast
        im = im.resize((640, int(round(640 * im.size[1] / im.size[0]))))
    arr = np.asarray(im)
    rgb = arr.reshape(-1, 3).astype(np.float32) / 255.0
    lab = _lab(rgb)
    q = (arr // 8).reshape(-1, 3).astype(np.int32)
    keys = q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2]
    vals, cnt = np.unique(keys, return_counts=True)
    paper = rgb[keys == vals[cnt.argmax()]].mean(0)
    ink = rgb[lab[:, 0] <= np.percentile(lab[:, 0], 0.5)].mean(0)
    g = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    gx = np.zeros_like(g); gy = np.zeros_like(g)
    gx[:, 1:-1] = np.abs(g[:, 2:] - g[:, :-2]) * 0.5
    gy[1:-1, :] = np.abs(g[2:, :] - g[:-2, :]) * 0.5
    edges = float((np.hypot(gx, gy) > 0.08).mean())
    hist = np.histogram(lab[:, 0], bins=16, range=(0, 100), density=False)[0].astype(np.float64)
    hist /= max(hist.sum(), 1)
    ink_lab = _lab(ink)
    return dict(file=os.path.basename(path), paper_lab=[float(x) for x in _lab(paper)],
                ink_L=float(ink_lab[0]), ink_ab=[float(ink_lab[1]), float(ink_lab[2])],
                ink_share=float((lab[:, 0] < 25).mean()),
                edges=edges, hist=hist.tolist())


def model(paths):
    st = [stats(p) for p in paths]
    paper = np.median(np.array([s["paper_lab"] for s in st]), axis=0)
    spread = max(float(np.sqrt(((np.array(s["paper_lab"]) - paper) ** 2).sum())) for s in st)
    ink_L = np.median([s["ink_L"] for s in st])
    ink_spread = max(abs(s["ink_L"] - ink_L) for s in st)
    ink_ab = np.median(np.array([s["ink_ab"] for s in st]), axis=0)
    ink_ab_spread = max(float(np.sqrt(((np.array(s["ink_ab"]) - ink_ab) ** 2).sum())) for s in st)
    ish = np.median([s["ink_share"] for s in st])
    ish_spread = max(abs(s["ink_share"] - ish) for s in st) / max(ish, 1e-6)
    ed = np.median([s["edges"] for s in st])
    ed_spread = max(abs(s["edges"] - ed) for s in st) / max(ed, 1e-6)
    hist = np.median(np.array([s["hist"] for s in st]), axis=0)
    h_spread = max(float(np.abs(np.array(s["hist"]) - hist).sum()) for s in st)
    return dict(panels=len(st), files=[s["file"] for s in st],
                paper_lab=[round(float(x), 2) for x in paper], paper_spread_dE=round(spread, 2),
                ink_L=round(float(ink_L), 2), ink_L_spread=round(float(ink_spread), 2),
                ink_ab=[round(float(x), 2) for x in ink_ab], ink_ab_spread=round(ink_ab_spread, 2),
                ink_share=round(float(ish), 4), ink_share_spread=round(float(ish_spread), 3),
                edges=round(float(ed), 4), edges_spread=round(float(ed_spread), 3),
                hist=[round(float(x), 4) for x in hist], hist_spread=round(h_spread, 3),
                tol=dict(paper_dE=round(max(FLOOR["paper_dE"], spread * 1.25), 2),
                         ink_L=round(max(FLOOR["ink_L"], ink_spread * 1.25), 2),
                         ink_ab=round(max(FLOOR["ink_ab"], ink_ab_spread * 1.25), 2),
                         ink_share=round(max(FLOOR["ink_share"], ish_spread * 1.25), 2),
                         edges=round(max(FLOOR["edges"], ed_spread * 1.25), 2),
                         hist=round(max(FLOOR["hist"], h_spread * 1.25), 2)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("panel", nargs="?", default="")
    ap.add_argument("--ref", default="examples/example-05", help="directory of approved panels")
    ap.add_argument("--calibrate", default="", help="print the reference model for a directory")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    refdir = a.calibrate or a.ref
    files = sorted(os.path.join(refdir, f) for f in os.listdir(refdir)
                   if f.lower().endswith((".jpg", ".jpeg", ".png")))
    if not files:
        sys.exit(f"no panels in {refdir}")
    m = model(files)
    if a.calibrate:
        print(json.dumps(m, indent=1))
        return
    if not a.panel:
        sys.exit("give a panel to check, or --calibrate a directory")
    if os.path.abspath(a.panel) in [os.path.abspath(f) for f in files]:
        m = model([f for f in files if os.path.abspath(f) != os.path.abspath(a.panel)])

    s = stats(a.panel)
    d_paper = float(np.sqrt(((np.array(s["paper_lab"]) - np.array(m["paper_lab"])) ** 2).sum()))
    d_ink = abs(s["ink_L"] - m["ink_L"])
    r_ink = s["ink_share"] / max(m["ink_share"], 1e-6)
    r_ed = s["edges"] / max(m["edges"], 1e-6)
    d_hist = float(np.abs(np.array(s["hist"]) - np.array(m["hist"])).sum())
    d_ink_ab = float(np.sqrt(((np.array(s["ink_ab"]) - np.array(m["ink_ab"])) ** 2).sum()))
    # Gated: the three that do not depend on what the shot is. Paper, line darkness and line hue are
    # properties of the paper and the pen, so every approved panel agrees on them (the set's own spread
    # is dE 3.6 on paper and L* 4.5 on ink), and a panel that disagrees is off the reel's model.
    # Reported, not gated: ink share, edge density and the L* histogram move 1.3x / 2.4x / 0.7 L1 inside
    # the approved set, because a close-up of eyes carries far more line than a wide two-shot. Gating them
    # would fail approved panels - the same mistake as gating a flat panel against video-frame palette
    # shares. They stay in the report as context for a human looking at the panel.
    rows = [
        ("paper", f"dE76 {d_paper:.1f} vs set paper L*{m['paper_lab'][0]} a*{m['paper_lab'][1]} "
                  f"b*{m['paper_lab'][2]}", d_paper, m["tol"]["paper_dE"], "dE76", True),
        ("ink darkness", f"L* {s['ink_L']:.1f} vs set {m['ink_L']}", d_ink, m["tol"]["ink_L"], "L*", True),
        ("ink hue", f"a*{s['ink_ab'][0]:.1f} b*{s['ink_ab'][1]:.1f} vs set a*{m['ink_ab'][0]} "
                    f"b*{m['ink_ab'][1]}", d_ink_ab, m["tol"]["ink_ab"], "dE76", True),
        ("ink share", f"{s['ink_share'] * 100:.1f}% of frame vs set {m['ink_share'] * 100:.1f}% "
                      f"({r_ink:.2f}x)", abs(r_ink - 1.0), m["tol"]["ink_share"], "x", False),
        ("stroke weight", f"edge density {s['edges']:.3f} vs set {m['edges']:.3f} ({r_ed:.2f}x)",
         abs(r_ed - 1.0), m["tol"]["edges"], "x", False),
        ("value structure", f"L* histogram L1 {d_hist:.2f} from the set median", d_hist,
         m["tol"]["hist"], "L1", False),
    ]
    fails = [r for r in rows if r[5] and r[2] > r[3]]
    out = dict(panel=a.panel, ref=refdir, reference_model=dict(panels=m["panels"],
               paper_lab=m["paper_lab"], ink_L=m["ink_L"], ink_share=m["ink_share"], edges=m["edges"]),
               measured=dict(paper_lab=[round(x, 2) for x in s["paper_lab"]], ink_L=round(s["ink_L"], 2),
                             ink_share=round(s["ink_share"], 4), edges=round(s["edges"], 4)),
               checks=[dict(name=n, detail=d, value=round(v, 3), limit=l, unit=u, gated=g,
                            verdict=("ok" if v <= l else "OFF MODEL") if g else "reported") for n, d, v, l, u, g in rows],
               verdict="PASS" if not fails else "FAIL")
    if a.json:
        print(json.dumps(out, indent=1))
    else:
        print(f"{a.panel}  against {refdir} ({m['panels']} approved panels)")
        for n, d, v, l, u, g in rows:
            tag = ("ok  " if v <= l else "FAIL") if g else "info"
            print(f"  {tag}  {n:16s} {d}   ({'limit ' + str(l) + u if g else 'reported, not gated'})")
        print("PANEL: PASS" if not fails else f"PANEL: FAIL - {len(fails)} check(s) off model")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
