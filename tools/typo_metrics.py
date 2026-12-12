#!/usr/bin/env python3
"""Type metrics and line layout for the lyric captions.

Why this file exists
--------------------
ASS `Fontsize` is not the em size. libass scales the face so that
(usWinAscent + usWinDescent) equals the Fontsize, so `Fontsize: 128` in Playfair Display
draws glyphs at a 90.8 px em (63 px cap height). The old caption code treated the style
number as the em size and estimated widths as `len(text) * size * 0.52`, which is wrong in
three ways at once: it ignores the face, it ignores that size correction, and it ignores
tracking. The result was hero type ~30% below the style bible's floor and support type at
39 px, under the 40 px floor - i.e. the "text as subtitles" failure the bible warns about.

Everything here is measured, not guessed:

    em      = fontsize * upem / (winAscent + winDescent)
    width   = PIL advance at that em + tracking * (glyphs - 1)
              (libass `Spacing` adds the gap between glyphs, measured: +20 on 12 glyphs
               widened the line by exactly 220 px)
    ink box = PIL getbbox on the real string, not the line box

The win metrics below were read from the shipped files' OS/2 tables. They are a table, not
a fontTools import, so the tools keep their only dependency (PIL). If a font file is ever
replaced, `typo_check.py --verify` re-renders a probe line and fails when the table no
longer matches the file.

Also in here, because captions_ass.py and typo_check.py must agree on it:
  * the zone table (one source of truth for the eight anchors),
  * the size tiers from references/style-bible.md, scaled to the canvas,
  * the stack geometry: ink boxes, a named gap, and a clamp into the 8% safe area.
"""
import os
from PIL import ImageFont

SAFE = 0.08          # 8% margin, the same one qc.py checks the picture against

# --- the faces that actually ship, under the family name libass must be given -----------
# 'Cormorant Garamond Light' is the family recorded inside CormorantGaramond.ttf. Asking for
# 'Cormorant Garamond' does NOT resolve: fontconfig falls through to a default sans (measured:
# identical pixels to a deliberately missing family), so every support line used to render in
# the fallback sans - the one thing the style bible forbids.
FACES = {
    "Playfair Display":         dict(file="PlayfairDisplay.ttf",  upem=1000, win_asc=1159, win_desc=251),
    "Cormorant Garamond Light": dict(file="CormorantGaramond.ttf", upem=1000, win_asc=1097, win_desc=283),
    "Marcellus":                dict(file="Marcellus.ttf",        upem=2048, win_asc=1995, win_desc=573),
    "Anton":                    dict(file="Anton.ttf",            upem=2048, win_asc=2876, win_desc=674),
    "Teko Light":               dict(file="Teko.ttf",             upem=1000, win_asc=958,  win_desc=475),
    "Inter":                    dict(file="Inter.ttf",            upem=2048, win_asc=2269, win_desc=660),
    # optional static cuts of the two variable faces, made by tools/make_weight_cuts.py. Same
    # vertical metrics as their source (instancing does not change them), one family per weight
    # so libass can ask for exactly these glyphs. Absent until the script is run.
    "Tiro Devanagari Hindi":    dict(file="TiroDevanagariHindi-Regular.ttf", upem=1000, win_asc=1091, win_desc=501),
    "Playfair Display Bold":       dict(file="PlayfairDisplay-Bold.ttf",       upem=1000, win_asc=1159, win_desc=251),
    "Cormorant Garamond SemiBold": dict(file="CormorantGaramond-SemiBold.ttf", upem=1000, win_asc=1097, win_desc=283),
}
FALLBACK_FAMILY = "Playfair Display"

# ASS numpad alignment: 1/2/3 bottom, 4/5/6 middle, 7/8/9 top; left/centre/right within each.
# Right-side zones MUST be 3/6/9 - centring them at x=92% pushes half the line off frame.
ZONES = {
    "tc": (50, 9, "an8"), "bc": (50, 91, "an2"),
    "tl": (8, 11, "an7"), "tr": (92, 11, "an9"),
    "bl": (8, 89, "an1"), "br": (92, 89, "an3"),
    "ml": (8, 47, "an4"), "mr": (92, 47, "an6"),
}
RIGHT = ("an9", "an3", "an6")
LEFT = ("an7", "an1", "an4")
TOP = ("an7", "an8", "an9")
BOTTOM = ("an1", "an2", "an3")

# --- size tiers, measured in em px on a 720p canvas (references/style-bible.md) ----------
HERO_EM = (90.0, 170.0)      # hero word: 90-170 px
REST_EM = (40.0, 70.0)       # support words: 40-70 px
HERO_TARGET = 128.0          # what the style has always asked for, now actually delivered
REST_TARGET = 54.0
# The reference study measures the hero band as glyph INK (cap height): 62-120 px at 720p,
# support 18-60 px. That is the band the gate checks, alongside the em band the bible quotes.
CAP_HERO = (62.0, 120.0)
CAP_REST = (18.0, 60.0)
GAP_FRAC = 0.16              # ink-to-ink gap between the two tiers, as a share of hero em

_font_cache, _adv_cache = {}, {}
_DEFAULT_DIR = ""


def set_fonts_dir(path):
    """Point every later face lookup at a folder. Used by the --fontsdir flag; without it the
    tools resolve assets/fonts next to the repo, which is where the shipped faces live."""
    global _DEFAULT_DIR
    if path:
        _DEFAULT_DIR = path
        _font_cache.clear()


def fonts_dir(explicit=""):
    if explicit:
        return explicit
    if _DEFAULT_DIR:
        return _DEFAULT_DIR
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(here), "assets", "fonts")


def face(family, fontsdir=""):
    """Resolve a family to its metrics + PIL font object. Unknown families fall back loudly."""
    fam = family if family in FACES else FALLBACK_FAMILY
    key = (fam, fontsdir)
    if key in _font_cache:
        return _font_cache[key]
    spec = FACES[fam]
    path = os.path.join(fonts_dir(fontsdir), spec["file"])
    if not os.path.exists(path):
        raise SystemExit(f"font file missing: {path} (family {fam})")
    d = dict(spec)
    d["family"] = fam
    d["path"] = path
    d["requested"] = family
    d["resolved"] = fam == family
    # em = fontsize * em_factor; asc_frac = share of the ASS line box above the baseline
    total = spec["win_asc"] + spec["win_desc"]
    d["em_factor"] = spec["upem"] / float(total)
    d["asc_frac"] = spec["win_asc"] / float(total)
    d["font"] = ImageFont.truetype(path, 200)   # one reference size; all maths is proportional
    b = d["font"].getbbox("H")
    d["cap_frac"] = (b[3] - b[1]) / 200.0       # cap height as a share of em, from the file
    _font_cache[key] = d
    return d


def has_face(family, fontsdir=""):
    """True when the family is in the table AND its file is on disk."""
    spec = FACES.get(family)
    return bool(spec) and os.path.exists(os.path.join(fonts_dir(fontsdir), spec["file"]))


def em_of(fam, size):
    return size * face(fam)["em_factor"]


def size_of(fam, em):
    """The Fontsize to put in the ASS so the glyphs come out at `em` pixels."""
    return max(6, int(round(em / face(fam)["em_factor"])))


def advance(fam, text, em):
    """Advance width in px at a given em, from the real glyph metrics."""
    f = face(fam)["font"]
    key = (fam, text, round(em, 2))
    if key in _adv_cache:
        return _adv_cache[key]
    w = f.getlength(text, "ltr") * em / 200.0
    _adv_cache[key] = w
    return w


def width(fam, text, em, tracking=0.0):
    """Rendered width: advances plus the tracking libass adds between glyphs."""
    n = len(text)
    return advance(fam, text, em) + (tracking * max(0, n - 1))


def ink(fam, text, em, tracking=0.0):
    """(width, ink_above_baseline, ink_below_baseline) for the real string."""
    f = face(fam)["font"]
    ascent = f.getmetrics()[0]
    b = f.getbbox(text, "ltr")
    scale = em / 200.0
    above = max(0.0, (ascent - b[1])) * scale
    below = max(0.0, (b[3] - ascent)) * scale
    return width(fam, text, em, tracking), above, below


def tiers(w, h):
    """Target sizes for this canvas. Bound by width as well as height: a 9:16 frame is
    narrower than the 720p reference, so scaling the em off the height alone would ask for
    type that cannot fit across the frame."""
    s = min(w / 1280.0, h / 720.0)
    return dict(scale=s,
                hero_em=HERO_TARGET * s, rest_em=REST_TARGET * s,
                hero_lo=HERO_EM[0] * s, hero_hi=HERO_EM[1] * s,
                rest_lo=REST_EM[0] * s, rest_hi=REST_EM[1] * s,
                gap=GAP_FRAC * HERO_TARGET * s)


def avail_px(zone, w):
    """Horizontal room between the anchor and the safe margin on the far side."""
    px, _py, an = ZONES[zone]
    x = px / 100.0 * w
    if an in RIGHT:
        return max(0.0, x - SAFE * w)
    if an in LEFT:
        return max(0.0, (1.0 - SAFE) * w - x)
    return max(0.0, 2.0 * min(x - SAFE * w, (1.0 - SAFE) * w - x))


def fit_em(fam, text, target, avail, tracking, lo, hi):
    """Largest em <= target that still fits the room, floored so the type never collapses
    into subtitle size. Returns (em, overflow) - overflow means even the floor is too wide."""
    em = min(target, hi)
    wpx = width(fam, text, em, tracking)
    if wpx <= avail:
        return em, False
    em = max(lo, em * avail / wpx)
    return em, width(fam, text, em, tracking) > avail


def tracking_px(fam, em, kind):
    """Style bible: tracking is tight on the hero word and loose on the small words."""
    if kind == "hero":
        return max(-1.0, round(-0.006 * em))
    return float(min(8, max(2, round(0.07 * em))))


def ink_box_to_pos(an, fam, size, ink_top, ink_bottom, ink_above, ink_below):
    """\\pos y for a line whose ink box is [ink_top, ink_bottom].

    `ink_above`/`ink_below` are the ink's extent above and below the baseline (from ink()).
    The ASS line box is `size` tall, with the baseline at asc_frac * size from its top.
    """
    f = face(fam)
    a, s = f["asc_frac"], float(size)
    baseline = ink_top + ink_above
    box_top = baseline - a * s
    box_bottom = box_top + s
    if an in TOP:
        return box_top
    if an in BOTTOM:
        return box_bottom
    return box_top + s / 2.0            # an4/an5/an6 anchor the vertical CENTRE


def rotate_aabb(rect, deg, ox, oy):
    """Axis-aligned box a rotated line really occupies (\\frz turns the line about \\pos)."""
    if not deg:
        return rect
    import math
    x0, y0, x1, y1 = rect
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    xs, ys = [], []
    for x, y in pts:
        dx, dy = x - ox, y - oy
        xs.append(ox + dx * c - dy * s)
        ys.append(oy + dx * s + dy * c)
    return min(xs), min(ys), max(xs), max(ys)


def face_share(rect, faces, w, h):
    """Largest share of a text box that falls inside any labelled face box (0-1)."""
    if not faces:
        return 0.0
    x0, y0, x1, y1 = rect[0] / w, rect[1] / h, rect[2] / w, rect[3] / h
    area = max(1e-6, (x1 - x0) * (y1 - y0))
    best = 0.0
    for fx, fy, fw, fh in faces:
        ix = max(0.0, min(x1, fx + fw) - max(x0, fx))
        iy = max(0.0, min(y1, fy + fh) - max(y0, fy))
        best = max(best, ix * iy / area)
    return best


def union_rect(geo):
    rs = [geo[k]["rect"] for k in ("hero", "rest") if geo.get(k)]
    return (min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs))


def ink_stats(subj, rect, w, h, an):
    """(mean ink over the box, ink in the leading 12% band).

    The band matters because a mean over a wide box dilutes a neighbour's hair or a shoulder
    that the words only just reach into: on example-05 shot 0 the mean is 0.11 - comfortably
    under any sane limit - while 38% of the box's leading band is solid ink. The text grows
    towards the anchor, so the leading band is the left edge for a right zone, the right edge
    for a left zone, and both for a centred one.
    """
    if subj is None:
        return 0.0, 0.0
    H, W = subj.shape
    x0, y0, x1, y1 = rect
    c0, c1 = max(0, int(x0 / w * W)), max(int(x1 / w * W), int(x0 / w * W) + 1)
    r0, r1 = max(0, int(y0 / h * H)), max(int(y1 / h * H), int(y0 / h * H) + 1)
    reg = subj[r0:min(H, r1), c0:min(W, c1)]
    if not reg.size:
        return 1.0, 1.0
    mean = float(reg.mean())
    band = max(1, int(reg.shape[1] * 0.12))
    sides = [reg[:, :band]]
    if an in ("an8", "an5", "an2"):
        sides.append(reg[:, -band:])
    edge = max(float((b >= 0.5).mean()) for b in sides)
    return mean, edge


def layout(zone, hero, rest, w, h, cfg, hero_family=None, rest_family=None, faces=(),
           subj=None, max_face=0.02, max_ink=0.12, max_edge=0.10):
    """Lay out one lyric line in one zone, keeping the words off the panel's faces and art.

    A panel drawn with a hole can still have a face inside the declared zone, and the bigger
    type the em fix produces reaches further into whatever sits beside the hole. Rather than
    fail the line, try a small vertical shift first, then a smaller hero, and take the first
    placement whose ink box keeps the face overlap at or under `max_face`, the mean ink under
    `max_ink` and the leading-band ink under `max_edge`. The search is bounded and
    deterministic; when nothing clears, the best attempt is returned and the caller decides
    (captions_ass.py then leans on the glyph halo).
    """
    cands = [(1.0, 0.0)]
    for dy in (-10, 10, -20, 20, -32, 32, -46, 46):
        cands.append((1.0, dy))
    for sc in (0.94, 0.88, 0.82, 0.76):
        cands.append((sc, 0.0))
        for dy in (-14, 14, -28, 28):
            cands.append((sc, dy))
    best, best_cost = None, None
    for sc, dy in cands:
        geo = _place(zone, hero, rest, w, h, cfg, hero_family, rest_family, sc, dy)
        rect = union_rect(geo)
        share = face_share(rect, faces, w, h)
        mean, edge = ink_stats(subj, rect, w, h, geo["an"])
        geo["face_share"] = round(share, 3)
        geo["ink_share"] = round(mean, 3)
        geo["edge_share"] = round(edge, 3)
        geo["adjusted"] = (sc, dy)
        cost = (2.0 * share + max(0.0, mean - max_ink) + 3.0 * max(0.0, edge - max_edge)
                + (1.0 - sc))
        if best is None or cost < best_cost:
            best, best_cost = geo, cost
        if share <= max_face and mean <= max_ink and edge <= max_edge:
            if sc != 1.0 or dy:
                how = []
                if sc != 1.0:
                    how.append(f"shrinking the hero to {sc:.2f}x")
                if dy:
                    how.append(f"shifting {dy:+.0f}px")
                geo["warn"].append("kept clear of the art by " + " and ".join(how))
            return geo          # the candidate that PASSED, not the best so far
    best["warn"].append(f"no placement clears the art (face {best['face_share']*100:.0f}%, "
                        f"ink {best['ink_share']:.2f}, edge {best['edge_share']:.2f}) - halo will carry it")
    return best


def _place(zone, hero, rest, w, h, cfg, hero_family=None, rest_family=None, hero_scale=1.0, dy=0.0):
    """One placement attempt: the geometry captions_ass.py emits and typo_check.py re-measures.

      hero/rest: dict(text, family, em, size, tracking, x, y, an, rect(px))
      rot:       degrees, 0 when the rotated box would leave the safe area
      warn:      list of things a human should look at
    """
    t = tiers(w, h)
    hf = hero_family or cfg.get("hero_font") or "Playfair Display"
    rf = rest_family or cfg.get("rest_font") or "Cormorant Garamond Light"
    px, py, an = ZONES[zone]
    x = px / 100.0 * w
    y = py / 100.0 * h + float(dy)
    avail = avail_px(zone, w)
    warn = []

    hemo = float(cfg.get("hero_em") or t["hero_em"]) * float(hero_scale)
    remo = float(cfg.get("rest_em") or t["rest_em"])
    htr = cfg.get("tracking_hero")
    htr = tracking_px(hf, hemo, "hero") if htr is None else float(htr)
    rtr = cfg.get("tracking_rest")
    rtr = tracking_px(rf, remo, "rest") if rtr is None else float(rtr)

    hemo, o1 = fit_em(hf, hero, hemo, avail, htr, t["hero_lo"], t["hero_hi"])
    if o1:
        warn.append(f"hero {hero!r} does not fit {avail:.0f}px even at the {t['hero_lo']:.0f}px floor")
    hw, hab, hbe = ink(hf, hero, hemo, htr)
    hsize = size_of(hf, hemo)

    parts = []
    if rest:
        remo, o2 = fit_em(rf, rest, remo, avail, rtr, t["rest_lo"], t["rest_hi"])
        if o2:
            warn.append(f"rest {rest!r} does not fit {avail:.0f}px even at the {t['rest_lo']:.0f}px floor")
        rw, rab, rbe = ink(rf, rest, remo, rtr)
        parts.append(dict(kind="rest", text=rest, family=rf, em=remo, size=size_of(rf, remo),
                          tracking=rtr, w=rw, above=rab, below=rbe))
    parts.append(dict(kind="hero", text=hero, family=hf, em=hemo, size=hsize,
                      tracking=htr, w=hw, above=hab, below=hbe))

    # stack order: reading order is rest-above-hero for bottom anchors, hero-above-rest for top.
    order = sorted(parts, key=lambda p: 0 if p["kind"] == "hero" else 1)
    if an in BOTTOM:
        order = list(reversed(order))          # rest on top, hero at the bottom edge

    gap = float(cfg.get("gap") or t["gap"])
    total = sum(p["below"] + p["above"] for p in order) + gap * (len(order) - 1)

    # where the stack's ink goes: bottom zones grow upwards from y, top zones downwards,
    # middle zones are centred on y.
    if an in BOTTOM:
        cursor = y - total
    elif an in TOP:
        cursor = y
    else:
        cursor = y - total / 2.0

    # clamp the whole stack into the safe area rather than clamping lines one by one
    lo, hi = SAFE * h, (1.0 - SAFE) * h
    if total > hi - lo:
        warn.append(f"stack is {total:.0f}px tall, taller than the {hi - lo:.0f}px safe area")
    if cursor < lo:
        cursor = lo
    if cursor + total > hi:
        cursor = hi - total

    for p in order:
        p["ink_top"] = cursor
        p["ink_bottom"] = cursor + p["above"] + p["below"]
        cursor = p["ink_bottom"] + gap

    out = {}
    for p in order:
        py_pos = ink_box_to_pos(an, p["family"], p["size"], p["ink_top"], p["ink_bottom"],
                                p["above"], p["below"])
        # x: right zones grow leftwards from the anchor, left zones rightwards, centre splits
        if an in RIGHT:
            x0 = x - p["w"]
        elif an in LEFT:
            x0 = x
        else:
            x0 = x - p["w"] / 2.0
        # \pos must be the ANCHOR (the right edge for a right zone, the centre for a centre
        # zone), never the left edge of the ink: getting that wrong slides a right-aligned line
        # a full line-width to the left of where it belongs.
        p["x"], p["x0"], p["y"] = x, x0, py_pos
        p["an"] = an
        p["rect"] = (x0, p["ink_top"], x0 + p["w"], p["ink_bottom"])
        out[p["kind"]] = p

    rot = float(cfg.get("rot", 0) or 0)
    if rot:
        # A tilted line occupies more than its upright box. Nudge the whole line back inside the
        # safe area when that only costs a few pixels; drop the tilt when it would cost more.
        boxes = [rotate_aabb(p["rect"], rot, x, p["y"]) for p in out.values()]
        ux0 = min(b[0] for b in boxes); uy0 = min(b[1] for b in boxes)
        ux1 = max(b[2] for b in boxes); uy1 = max(b[3] for b in boxes)
        lo_x, hi_x = SAFE * w, (1.0 - SAFE) * w
        lo_y, hi_y = SAFE * h, (1.0 - SAFE) * h
        dx = (lo_x - ux0) if ux0 < lo_x else ((hi_x - ux1) if ux1 > hi_x else 0.0)
        dy = (lo_y - uy0) if uy0 < lo_y else ((hi_y - uy1) if uy1 > hi_y else 0.0)
        if abs(dx) > 0.03 * w or abs(dy) > 0.03 * h:
            warn.append(f"rotated {rot:+.0f} deg needs a {dx:+.0f},{dy:+.0f} px shift - tilt dropped")
            rot = 0.0
        else:
            for p in out.values():
                p["x"] += dx
                p["x0"] += dx
                p["y"] += dy
                p["rect"] = (p["rect"][0] + dx, p["rect"][1] + dy, p["rect"][2] + dx, p["rect"][3] + dy)

    return dict(zone=zone, an=an, rot=rot, warn=warn, tiers=t, **out)


def rect_n(rect, w, h):
    return (rect[0] / w, rect[1] / h, rect[2] / w, rect[3] / h)


def inside_safe(rect, w, h, tol=0.5):
    return (rect[0] >= SAFE * w - tol and rect[1] >= SAFE * h - tol and
            rect[2] <= (1 - SAFE) * w + tol and rect[3] <= (1 - SAFE) * h + tol)


def describe(geo, w, h):
    """One line of numbers per tier, for run logs and the gate."""
    bits = []
    for k in ("hero", "rest"):
        p = geo.get(k)
        if not p:
            continue
        bits.append(f"{k} {p['em']:.0f}px em (ass {p['size']}, tr {p['tracking']:+.0f}) "
                    f"w {p['w']:.0f} box [{p['rect'][0]:.0f},{p['rect'][1]:.0f},"
                    f"{p['rect'][2]:.0f},{p['rect'][3]:.0f}]")
    return "  ".join(bits)
