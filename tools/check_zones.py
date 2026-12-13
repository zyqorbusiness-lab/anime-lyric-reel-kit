#!/usr/bin/env python3
"""Check that the art under every caption is clear, before you render.

usage: check_zones.py plan.json [--lyrics lyrics.txt] [--ass lyrics.ass] [--max 0.28] [--json]

Every caption that plays over a shot is checked, not one box per shot, and the area it is checked
on is the area libass actually draws (tools/assgeom.py) - not a rectangle estimated from the string
length. A length estimate is short for wide glyphs and for any tier smaller than the constant it was
tuned on, and a box that is too small reports "ok" on art the words really cover.

Three numbers per caption, against the framing the video shows:
  ink    share of the caption's own glyph area that sits on drawn art (density mask, because skin
         is bare paper in this style and colour tells you nothing)
  face   share of the glyph area inside a declared face box, after the same camera transform
  zone   the declared text_zone is reported with it, so a composition that was drawn for a hole can
         be checked against where the words really land

Placement only: this reads geometry, never words. Whether the words are the song's words is a
different check and no tool here can make it.

Exit code 1 when a caption sits on too much art or on a face: fix the panel, not the gate.
"""
import sys, os, json, argparse, subprocess
import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assgeom

try:                              # integration's single source of zone geometry (commit ff49be4)
    import zone_ink as _zone_ink
except ImportError:               # not in this tree yet; the rendered-mask path below stands in
    _zone_ink = None

PLACEMENT_BAR = 0.28              # the placement gate: a line placed by the composition rules
OVERRIDE_BAR = 0.12               # the safety bar for a line a human pinned to a zone by hand

ZONES = {"tc": (50, 9, "an8"), "bc": (50, 91, "an2"),
         "tl": (8, 11, "an7"), "tr": (92, 11, "an9"),
         "bl": (8, 89, "an1"), "br": (92, 89, "an3"),
         "ml": (8, 47, "an4"), "mr": (92, 47, "an6")}
RIGHT = ("an9", "an3", "an6")
LEFT = ("an7", "an1", "an4")


def frame_scale(zoom=0.08, move="drift"):
    """How far the camera pushes into the panel: zoompan shows 1+zoom of the frame."""
    return max(1.0 + float(zoom), 1.12 if move == "drift" else 1.0)


def subject_mask(path, zoom=1.08, move="drift"):
    """The art, in the framing the video shows, as an edge-density map on the shared grid."""
    im = Image.open(path).convert("RGB")
    eff = frame_scale(zoom, move) if zoom < 1.0 else max(float(zoom), 1.0)
    if eff > 1.001:
        W0, H0 = im.size
        cw, ch = int(W0/eff), int(H0/eff)
        im = im.crop(((W0-cw)//2, (H0-ch)//2, (W0+cw)//2, (H0+ch)//2))
    im = im.resize((assgeom.W, assgeom.H))
    g = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    gx = np.zeros_like(g); gy = np.zeros_like(g)
    gx[:, 1:-1] = np.abs(g[:, 2:] - g[:, :-2]) * 0.5
    gy[1:-1, :] = np.abs(g[2:, :] - g[:-2, :]) * 0.5
    mag = np.hypot(gx, gy)
    mag[:3, :] = 0; mag[-3:, :] = 0; mag[:, :3] = 0; mag[:, -3:] = 0
    m8 = np.clip(mag * 255 * 4, 0, 255).astype(np.uint8)
    mb = np.asarray(Image.fromarray(m8).filter(ImageFilter.GaussianBlur(2)), dtype=np.float32) / 255.0
    ref = np.percentile(mb, 95) or 1.0
    return np.clip(mb / (ref * 0.6), 0.0, 1.0)


def map_face(rect, eff):
    """A face box declared on the panel -> where it lands in the frame the video shows."""
    fx, fy, fw, fh = [float(v) for v in rect]
    x0 = (fx - 0.5) * eff + 0.5
    y0 = (fy - 0.5) * eff + 0.5
    x1 = (fx + fw - 0.5) * eff + 0.5
    y1 = (fy + fh - 0.5) * eff + 0.5
    return max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1)


def face_share(mask, faces, eff):
    """Share of the caption's glyph area that lands inside any face box."""
    if not faces or not mask.any():
        return 0.0
    inside = np.zeros_like(mask)
    for rect in faces:
        x0, y0, x1, y1 = map_face(rect, eff)
        inside[int(y0*assgeom.H):max(int(y1*assgeom.H), int(y0*assgeom.H)+1),
               int(x0*assgeom.W):max(int(x1*assgeom.W), int(x0*assgeom.W)+1)] = True
    return float((mask & inside).sum()) / float(mask.sum())


def read_lyrics(path):
    rows = []
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if ln and not ln.startswith("#"):
            p = ln.split("|")
            if len(p) >= 2:
                rows.append(dict(start=float(p[0]), end=float(p[1]),
                                 hero=p[2] if len(p) > 2 else "", rest=p[3] if len(p) > 3 else "",
                                 override=(len(p) > 4 and bool(p[4].strip()))))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan"); ap.add_argument("--lyrics", default="")
    ap.add_argument("--ass", default="", help="the ASS to take the glyph geometry from")
    ap.add_argument("--max", type=float, default=PLACEMENT_BAR,
                    help=f"placement bar: busiest a caption may be ({PLACEMENT_BAR} by default)")
    ap.add_argument("--face", type=float, default=0.02, help="share of a caption allowed inside a face box")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    # The gate-appropriate check: the fixture marker and the zone vocabulary, never the render-path
    # requirements. A gate has to be able to say "no ASS, nothing to score" and let its own message stand.
    _here = os.path.dirname(os.path.abspath(__file__))
    if _here not in sys.path:
        sys.path.insert(0, _here)
    import plan_guard as _pg
    _bad = _pg.validate(plan, getattr(a, "lyrics", "") or "", os.path.dirname(os.path.abspath(a.plan)))
    if _bad:
        sys.exit("plan will not load:\n  " + "\n  ".join(_bad))

    lf = a.lyrics or (plan.get("lyrics") or {}).get("file", "")
    shots = plan["shots"]
    print(f"plan: {a.plan} - {len(shots)} shots, {sum(float(s.get('dur', 0)) for s in shots):.2f}s")
    if _zone_ink is not None:
        # One source of truth: when integration's zone_ink is in the tree it owns the geometry and
        # the numbers, so the two tools cannot report different boxes on the same pixels.
        cmd = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "zone_ink.py"),
               a.plan, "--bar", str(PLACEMENT_BAR), "--override-bar", str(OVERRIDE_BAR)]
        if lf: cmd += ["--lyrics", lf]
        if a.ass: cmd += ["--ass", a.ass]
        if a.json: cmd += ["--json"]
        p = subprocess.run(cmd, capture_output=True, text=True)
        sys.stdout.write(p.stdout); sys.stderr.write(p.stderr)
        sys.exit(p.returncode)
    # The box this tool can model is not the box the renderer draws: typography fits anchor and
    # size per line, so a modelled box earns no verdict. zone_ink measures the drawn glyphs; without
    # it there is nothing here worth a PASS or a FAIL, and a wrong PASS is worse than no answer.
    sys.exit("cannot verify placement: zone_ink is not in this tree. It reads the drawn glyph box "
             "from the rendered ASS and owns the placement decision; check_zones will not model a "
             "box the renderer does not draw. Merge integration ff49be4, or run a tree that has "
             "tools/zone_ink.py.")
    lines = read_lyrics(lf) if lf and os.path.exists(lf) else []
    ass = a.ass or plan.get("ass", "")
    total = sum(float(s["dur"]) for s in plan["shots"])
    # the captions can come from the ASS itself: it is the thing that knows when they are on screen
    if not lines and ass and os.path.exists(ass):
        lines = [dict(start=st, end=en, hero=t, rest="")
                 for (st, en, x, y, an, t) in assgeom.ass_boxes(ass)]
    masks = mfps = None
    if ass and os.path.exists(ass):
        masks, mfps = assgeom.ass_masks(ass, total, plan.get("fontsdir", ""))
    elif lines:
        # a gate that cannot measure the glyphs must not report ok
        sys.exit("cannot verify placement: no ASS to measure the glyphs from. Pass the track the "
                 "words will be drawn with (--ass), or run captions_ass.py first.")
    # Every caption is scored against EVERY shot it overlaps, and the worst shot is the row.
    # A line that crosses a cut was placed for the shot it starts in, so the shot it runs into was
    # never drawn for it - and a short overlap is not a free pass: 110 ms of words on a face is a
    # flash of words on a face. Duration is reported, never used to skip a shot.
    spans, t = [], 0.0
    for s in plan["shots"]:
        spans.append((t, t + float(s["dur"]), s)); t += float(s["dur"])
    art_cache, rows, bad, checked = {}, [], 0, 0
    if not lines:
        rows.append(dict(shot=None, line=None, zone=None, score=None, face=None, overlap=None,
                         shots=0, verdict="no captions to check (no lyric file)"))
    for ln in lines:
        scored = []
        for i, (s0, s1, s) in enumerate(spans):
            a0, a1 = max(s0, ln["start"]), min(s1, ln["end"])
            if a1 - a0 <= 0.001:
                continue
            if i not in art_cache:
                art_cache[i] = subject_mask(s["image"], float(s.get("zoom", 0.08)),
                                            s.get("move", "drift"))
            mask = assgeom.mask_at(masks, mfps, (a0 + a1) / 2) if masks is not None else None
            if mask is None or int(mask.sum()) < 15:
                continue
            eff = frame_scale(s.get("zoom", 0.08), s.get("move", "drift"))
            scored.append(dict(shot=i, overlap=round(a1 - a0, 2),
                               score=round(float(art_cache[i][mask].mean()), 2),
                               face=round(face_share(mask, s.get("faces") or [], eff), 3)))
        if not scored:
            over = any(ln["start"] < s1 and ln["end"] > s0 for (s0, s1, _s) in spans)
            rows.append(dict(shot=None, line=round(ln["start"], 2), zone=None, score=None,
                             face=None, overlap=None, shots=0,
                             verdict="no shot under this line" if not over
                             else "no glyph geometry for this line (pass --ass)"))
            continue
        checked += 1
        # a face beats ink, a violation beats a pass, then the bigger number wins
        worst = max(scored, key=lambda r: (r["face"] > a.face, r["score"] > a.max, r["face"], r["score"]))
        zone = spans[worst["shot"]][2].get("text_zone")
        # a line a human pinned to a zone by hand answers to the override bar, not the placement bar
        bar = OVERRIDE_BAR if ln.get("override") else a.max
        ok = worst["score"] <= bar and worst["face"] <= a.face
        rows.append(dict(shot=worst["shot"], line=round(ln["start"], 2), zone=zone,
                         score=worst["score"], face=worst["face"], overlap=worst["overlap"],
                         shots=len(scored),
                         bar=bar, override=bool(ln.get("override")),
                         verdict="ok" if ok else (
                             f"ON A FACE - {worst['face']*100:.0f}% of the glyphs are inside a face "
                             f"box on shot {worst['shot']} ({worst['overlap']}s of it)"
                             if worst["face"] > a.face else
                             f"TOO BUSY - {worst['score']*100:.0f}% of the glyphs sit on art on shot "
                             f"{worst['shot']} ({worst['overlap']}s of it) "
                             f"[{bar:.2f} {'override' if ln.get('override') else 'placement'} bar]"),
                         detail=scored))
        if not ok:
            bad += 1
    if a.json:
        print(json.dumps(dict(rows=rows, busy=bad, checked=checked, limit=a.max, face_limit=a.face)))
    else:
        for r in rows:
            sc = "" if r["score"] is None else f"{r['score']:.2f}"
            fc = "" if r.get("face") is None else f"{r['face']*100:.0f}%"
            ov = "" if not r.get("overlap") else f"{r['overlap']:.2f}s/{r['shots']}"
            print(f"line {str(r['line']):5s}  worst shot {str(r['shot']):4s}  zone {str(r['zone']):4s}  "
                  f"ink {sc:5s}  face {fc:5s}  over {ov:8s}  {r['verdict']}")
        print(f"\n{bad} of {checked} caption events over the bar "
              f"(placement {PLACEMENT_BAR}, override {OVERRIDE_BAR})")
    # Retired as a placement gate (2026-12-12): unreachable, see the refusal above. This tool models the box from the line's length at
    # the declared anchor; typography now fits anchor and size per line, so the box it models is not
    # the box the renderer draws. zone_ink reads the drawn glyph box and owns the decision. These
    # numbers are a diagnostic: they never fail a build, and nothing downstream may act on them.
    print(f"diagnostic only: this models the box, it does not measure the drawn glyphs "
          f"({bad} would sit over art by that model); zone_ink decides placement")
    sys.exit(0)


if __name__ == "__main__":
    main()
