#!/usr/bin/env python3
"""9:16 vertical format for the anime lyric reel: canvas, Instagram safe areas, zones, type scale.

This module is the single source of truth for the vertical lane. The caption generator, the
pre-render gate and the assembler all import these numbers and the same zone decision, because a
gate that disagrees with the caption file by a few pixels - or a planner that moves a line the
generator did not move - is worse than no gate at all.

Provenance of the numbers
-------------------------
Canvas, shot rhythm and type tiers come from references/style-bible.md (measured on 14 reference
reels). The Instagram Reels interface margins are working figures published by two independent
safe-zone checkers, not an official Meta spec:

  top 250 px  header and Reels tab labels
  bottom 420 px  username, caption, hashtags, audio line, CTA
  right 120 px  like / comment / share / audio disc rail
  left 60 px  screen edge
  -> clear area 900 x 1250 px on a 1080x1920 frame
  https://socialcaptain.com/tools/instagram-reel-safe-zone-checker/
  https://dynapictures.com/tools/instagram-safe-zone-checker

Reels *ads* use a much taller bottom margin (672 px) and a narrower right rail; re-check the
figures before a paid placement. The interface changes without notice.

Why a band and not a crop
-------------------------
A 16:9 panel scaled until it fills 9:16 loses about 44% of its width, and in this style the
characters are the whole point. So a landscape panel is placed as a full-bleed band across the
middle of the canvas and the panel's own paper continues above and below it: the two clean
shelves that result are a second type area. The panel keeps every pixel, and the words get 1080 px
of width instead of the panel's leftover corner. A panel drawn natively tall (`layout: native`)
skips the band and uses the full frame, with the words inside the panel's composed hole.
"""
import math, os
import numpy as np
from PIL import Image, ImageFilter

W, H, FPS = 1080, 1920, 30

# Instagram Reels, organic. See the provenance block above.
SAFE_X0, SAFE_Y0, SAFE_X1, SAFE_Y1 = 60, 250, 960, 1500
SAFE_W, SAFE_H = SAFE_X1 - SAFE_X0, SAFE_Y1 - SAFE_Y0      # 900 x 1250

# The profile-grid preview of a Reel is cropped to 4:5, so the hero word wants to live in here too.
COVER = (0, 285, 1080, 1635)

PAD = 36          # 3.3% of the frame width - the type's own margin inside the safe box

# ---- the paper stage -------------------------------------------------------------------
# A 16:9 panel is not cropped into the vertical frame. It is placed as a full-bleed band across
# the middle of the canvas and the paper continues above and below it. The band height keeps the
# panel's own aspect ratio, so nothing is stretched and nothing is cut.
BAND_H = round(W * 720 / 1280)        # 608
BAND_Y0 = 560                          # band covers 560..1168, inside the safe box
BAND_Y1 = BAND_Y0 + BAND_H

CLEAR = 8          # px of air between the type box and the band edge at the shot's widest zoom

# Vertical zone table. Anchors are measured from the SAFE box, not the frame edge, so a zone can
# never put glyphs under the interface. ASS numpad alignment: 7/8/9 top, 4/5/6 middle, 1/2/3 bottom.
# The names mean the same region of the composition as the landscape zones - a corner is a shelf,
# a middle side is a line set on the band's own hole.
ZONES = {
    "tl": (SAFE_X0 + PAD, SAFE_Y0 + PAD, "an7"),
    "tc": ((SAFE_X0 + SAFE_X1) // 2, SAFE_Y0 + PAD, "an8"),
    "tr": (SAFE_X1 - PAD, SAFE_Y0 + PAD, "an9"),
    "bl": (SAFE_X0 + PAD, SAFE_Y1 - PAD, "an1"),
    "bc": ((SAFE_X0 + SAFE_X1) // 2, SAFE_Y1 - PAD, "an2"),
    "br": (SAFE_X1 - PAD, SAFE_Y1 - PAD, "an3"),
    # in-band zones: on the art, for a panel that was drawn with a hole on that side
    "ml": (SAFE_X0 + PAD, (BAND_Y0 + BAND_Y1) // 2, "an4"),
    "mr": (SAFE_X1 - PAD, (BAND_Y0 + BAND_Y1) // 2, "an6"),
}
SHELF = ("tl", "tc", "tr", "bl", "bc", "br")     # clean paper above/below the band
INBAND = ("ml", "mr")                            # on the art - needs a composed hole
RIGHT = ("an9", "an3", "an6")
LEFT = ("an7", "an1", "an4")
TOP = ("an7", "an8", "an9")

# Type tiers as a fraction of the 1080 px frame width.
#
# Target from references/reference-deep-dive.md section 4, which measures the reference set frame by
# frame: hero INK height 62-120 px and support INK height 18-60 px on a 1280 px canvas. Those are cap
# heights, not font sizes - a font size is about 1.35x its cap height - so the hero band is 84-162 px
# of type and the support band 24-81 px. Divided by the 1280 px canvas that is 0.066-0.127 W for the
# hero and 0.019-0.063 W for the support, and the median hero ink of 72 px is 0.076 W.
#
# So the default hero is 0.078 W (84 px here, the median of the measured set) and the default support
# is 0.042 W (45 px). The first draft of this file used 0.115 W, which is the top of the measured
# range rather than its middle: readable, but louder than anything in the reference set.
TYPE = dict(hero=0.078, rest=0.042, hero_min=0.066, hero_max=0.127,
            rest_min=0.022, rest_max=0.063)
GAP = 8            # px between the hero block and the support line
LINE = 0.52        # mean glyph advance as a fraction of the size, for this face

# The in-band limit is much tighter than the landscape gate's 0.28. The vertical in-band box is
# 864 px wide - twice the landscape one - so at 0.28 a shoulder or a hair edge is comfortably
# inside the words. 0.12 is what the panels whose hole is genuinely clear score.
INBAND_MAX_INK = 0.12
INBAND_MAX_FACE = 0.02


def hero_px(frac=None):
    return round(W * (TYPE["hero"] if frac is None else frac))


def rest_px(frac=None):
    return round(W * (TYPE["rest"] if frac is None else frac))


def est(text, size):
    """Estimated width of a string at a size, in px. Same estimate captions_ass.py uses."""
    return len(text) * size * LINE


def fit(text, size, avail):
    """Shrink until the estimated width fits the space between the anchor and the safe edge."""
    e = est(text, size)
    return max(18, int(size * (avail / e))) if e > avail else size


def avail_width(zone):
    """Usable width from a zone's anchor to the far edge of the SAFE box."""
    x = ZONES[zone][0]
    an = ZONES[zone][2]
    if an in RIGHT:
        return x - SAFE_X0
    if an in LEFT:
        return SAFE_X1 - x
    return 2 * min(x - SAFE_X0, SAFE_X1 - x)


def sizes(zone, hero, rest, hero_frac=None, rest_frac=None):
    """(hero_px, rest_px) after fitting the line into its zone. Matches captions_vertical.py.

    The landscape generator also scales the hero down for a long one (10/len). Vertical drops that:
    it was calibrated against a 128 px hero, and at the measured 0.078 W it pushed a 13-character
    hero to 0.060 W, below the 0.066 W floor of the reference set. Width fitting alone is enough -
    the widest hero in the example set needs 568 px of the 900 px the safe box gives it.
    """
    avail = avail_width(zone)
    hs = fit(hero, hero_px(hero_frac), avail)
    rs = fit(rest, rest_px(rest_frac), avail) if rest else 0
    return hs, rs


def stack(zone, hs, rs):
    """(hero anchor y, rest anchor y, box top, box bottom) in px.

    A bottom anchor puts the hero's bottom edge on the anchor, so the support line stacks ABOVE
    the hero; a top anchor stacks it below. This is what captions_vertical.py emits.
    """
    y = ZONES[zone][1]
    an = ZONES[zone][2]
    if an in ("an1", "an2", "an3"):
        return y, y - hs - GAP, y - (hs + GAP + rs), y
    if an in ("an4", "an6"):
        return y, y + hs / 2.0 + GAP, y - hs / 2.0, y + hs / 2.0 + GAP + rs
    return y, y + hs + GAP, y, y + hs + GAP + rs


def rect(zone, hero, rest, hs, rs, rot=0.0):
    """The box the words will really occupy, in frame px: (x0, y0, x1, y1).

    Rotation is bounded: a tilted line sweeps a wider box than its glyph run, and the safe box is
    only 900 px wide, so the sweep is added as slack rather than ignored.
    """
    x, _, an = ZONES[zone]
    bw = max(est(hero, hs), est(rest, rs) if rest else 0.0)
    bh = hs + (GAP + rs if rest else 0)
    if an in RIGHT:
        x0, x1 = x - bw, x
    elif an in LEFT:
        x0, x1 = x, x + bw
    else:
        x0, x1 = x - bw / 2.0, x + bw / 2.0
    _, _, y0, y1 = stack(zone, hs, rs)
    if rot:
        slack = abs(math.sin(math.radians(rot))) * (bw + bh) / 2.0
        x0 -= slack
        x1 += slack
        y0 -= slack
        y1 += slack
    return x0, y0, x1, y1


def in_safe(r, tol=0.5):
    """True when a box sits inside the Instagram clear area."""
    return (r[0] >= SAFE_X0 - tol and r[2] <= SAFE_X1 + tol
            and r[1] >= SAFE_Y0 - tol and r[3] <= SAFE_Y1 + tol)


def max_zoom(shot):
    """The widest the frame gets during the shot, so the gate scores the framing the video shows.

    assemble_vertical.py builds these moves; slam lands from 1+2.4*amt and settles, drift holds a
    1.12 scale for its handheld wobble. Scoring the resting framing instead is how a zone passes
    the gate and still has a head in it on screen (traps.md #20).
    """
    amt = float(shot.get("zoom", 0.08))
    mv = shot.get("move", "drift")
    z = 1.0 + amt
    if mv == "slam":
        z = max(z, 1.0 + 2.4 * amt)
    if mv == "drift":
        z = max(z, 1.12)
    if mv == "pan_l":
        z = max(z, 1.06)
    return z


def band_at_zoom(zoom):
    """(top, bottom) of the art band at a zoom, zooming about the frame centre like the renderer."""
    cy = H / 2.0
    return cy - (cy - BAND_Y0) * zoom, cy + (BAND_Y1 - cy) * zoom


def room(zone, zoom):
    """Free height (px) between the band edge at `zoom` and the type anchor's limit."""
    top, bot = band_at_zoom(zoom)
    if ZONES[zone][2] in TOP:
        return (top - CLEAR) - (SAFE_Y0 + PAD)
    if ZONES[zone][2] in ("an1", "an2", "an3"):
        return (SAFE_Y1 - PAD) - (bot + CLEAR)
    return (BAND_Y1 - BAND_Y0) * 0.5


def fits_shelf(zone, hs, rs, zoom):
    """True when a shelf line clears the band at the shot's widest zoom."""
    if zone not in SHELF:
        return True
    return (hs + (GAP + rs if rs else 0)) <= room(zone, zoom)


# ---------------------------------------------------------------- the art, as the band shows it
def ink_mask(im, size=(320, 180)):
    """Line density 0..1. Skin is bare paper in this style, so colour cannot find a face; hair
    strands, lashes and folds are dense edges and paper has almost none."""
    im = im.convert("L").resize(size)
    g = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    gx = np.zeros_like(g)
    gy = np.zeros_like(g)
    gx[:, 1:-1] = np.abs(g[:, 2:] - g[:, :-2]) * 0.5
    gy[1:-1, :] = np.abs(g[2:, :] - g[:-2, :]) * 0.5
    mag = np.hypot(gx, gy)
    mag[:3, :] = 0
    mag[-3:, :] = 0
    mag[:, :3] = 0
    mag[:, -3:] = 0
    m8 = np.clip(mag * 255 * 4, 0, 255).astype(np.uint8)
    mb = np.asarray(Image.fromarray(m8).filter(ImageFilter.GaussianBlur(2)), dtype=np.float32) / 255.0
    ref = np.percentile(mb, 95) or 1.0
    return np.clip(mb / (ref * 0.6), 0.0, 1.0)


def edge_frac(im, thr=8.0, exclude=None):
    """Share of pixels that carry a real ink edge, on an absolute gradient scale.

    A normalised density (ink_mask) is the right measure on a clean panel, but a rendered frame has
    paper grain and a vignette everywhere, and normalising by the 95th percentile turns that grain
    into "ink 0.6" on an empty shelf. An absolute threshold separates them cleanly: measured on a
    rendered frame, bare paper sits at mean 0.35 and 0.0000 of pixels over 8, the art band at 0.10.

    exclude is an (x0, y0, x1, y1) rect of the image to leave out, for measuring the art under a
    line that is set on the art.
    """
    g = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32)
    gx = np.zeros_like(g)
    gy = np.zeros_like(g)
    gx[:, 1:-1] = np.abs(g[:, 2:] - g[:, :-2]) * 0.5
    gy[1:-1, :] = np.abs(g[2:, :] - g[:-2, :]) * 0.5
    hit = np.hypot(gx, gy) > thr
    if exclude:
        x0, y0, x1, y1 = (int(v) for v in exclude)
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = max(x0, min(x1, hit.shape[1])), max(y0, min(y1, hit.shape[0]))
        keep = np.ones_like(hit)
        keep[y0:y1, x0:x1] = False
        return float(hit[keep].sum() / max(1, keep.sum()))
    return float(np.mean(hit))


def resolve_image(path, plan_path=""):
    """Find a panel image relative to the plan, the way assemble.py does."""
    if not path:
        return ""
    if os.path.exists(path):
        return path
    base = os.path.dirname(os.path.abspath(plan_path or "plan.json"))
    for cand in (os.path.join(base, path), os.path.join(base, "..", path)):
        if os.path.exists(cand):
            return cand
    return path


def panel_mask(path, zoom):
    """Ink mask of the panel as the band shows it at a zoom (the band crops, it never reframes)."""
    im = Image.open(path).convert("RGB")
    if zoom > 1.001:
        W0, H0 = im.size
        cw, ch = int(W0 / zoom), int(H0 / zoom)
        im = im.crop(((W0 - cw) // 2, (H0 - ch) // 2, (W0 + cw) // 2, (H0 + ch) // 2))
    return ink_mask(im)


def frame_to_panel(x, y, zoom):
    """Frame px -> panel normalised coords, for the band at a zoom."""
    top, bot = band_at_zoom(zoom)
    return x / W, (y - top) / max(1e-6, bot - top)


def inband_score(zone, hero, rest, hs, rs, mask, zoom, faces=None, rot=0.0):
    """(ink share, face share) under the real text box, measured on the panel at this zoom."""
    r = rect(zone, hero, rest, hs, rs, rot)
    px0, py0 = frame_to_panel(r[0], r[1], zoom)
    px1, py1 = frame_to_panel(r[2], r[3], zoom)
    px0, px1 = max(0.0, px0), min(1.0, px1)
    py0, py1 = max(0.0, py0), min(1.0, py1)
    Hm, Wm = mask.shape
    reg = mask[int(py0 * Hm):max(int(py1 * Hm), int(py0 * Hm) + 1),
               int(px0 * Wm):max(int(px1 * Wm), int(px0 * Wm) + 1)]
    frac = float(reg.mean()) if reg.size else 1.0
    hit = 0.0
    for fx, fy, fw, fh in (faces or []):
        ix = max(0.0, min(px1, fx + fw) - max(px0, fx))
        iy = max(0.0, min(py1, fy + fh) - max(py0, fy))
        hit = max(hit, ix * iy)
    share = hit / max(1e-6, (px1 - px0) * (py1 - py0))
    return frac, share


MIRROR = {"tl": "tr", "tr": "tl", "bl": "br", "br": "bl", "ml": "mr", "mr": "ml",
          "tc": "bc", "bc": "tc"}
LANDSCAPE_TO_VERTICAL = {z: z for z in ZONES}


def map_landscape_zone(z):
    """Keep the region the panel was drawn with; the geometry is what changed."""
    return LANDSCAPE_TO_VERTICAL.get(z)


def hero_rest(line):
    """(hero, support) from either a split lyric row or a parsed line dict."""
    if isinstance(line, dict):
        return str(line.get("hero", "")).strip(), str(line.get("rest", "")).strip()
    if len(line) > 3:
        return str(line[2]).strip(), str(line[3]).strip()
    return "", ""


def plan_zones(shots, lines=(), base="", max_ink=INBAND_MAX_INK,
               order=("tl", "br", "tc", "bl", "tr", "bc")):
    """Where each lyric line goes, decided once so the generator and the gate cannot disagree.

    Returns one dict per shot: zone, the ink/face score if the line was set on the art, and which
    zone it was moved out of when the art there was too busy. A declared zone wins unless it is an
    in-band one that scores over the limit - then the line moves to the shelf on the same side,
    alternating top and bottom, because a hole in the drawing that the words do not fit is exactly
    the case the landscape kit handles with a per-line override (SKILL.md, Step 6).
    """
    out, prev = [], []
    for i, s in enumerate(shots):
        hero, rest = hero_rest(lines[i]) if i < len(lines) else ("", "")
        declared = s.get("text_zone")
        z = declared if declared in ZONES else order[i % len(order)]
        note = dict(zone=z, ink=None, face=None, moved_from=None)
        if z in INBAND and hero:
            img = resolve_image(s.get("image", ""), base)
            if img and os.path.exists(img):
                mz = max_zoom(s)
                hs, rs = sizes(z, hero, rest)
                frac, share = inband_score(z, hero, rest, hs, rs, panel_mask(img, mz), mz,
                                           s.get("faces"))
                note.update(ink=round(frac, 3), face=round(share, 3))
                if frac > max_ink or share > INBAND_MAX_FACE:
                    note["moved_from"] = z
                    z = ("tl" if i % 2 == 0 else "bl") if z == "ml" else ("tr" if i % 2 == 0 else "br")
                    note["zone"] = z
        if len(prev) >= 2 and prev[-1] == prev[-2] == z:
            z = MIRROR.get(z, z)
            note["zone"] = z
        if z == "bc" and prev and prev[-1] == "bc":
            z = "br" if i % 2 else "bl"
            note["zone"] = z
        out.append(note)
        prev.append(z)
    return out


def describe():
    """One-screen dump of the spec, for the gate header and for a human reading the reference."""
    top, bot = band_at_zoom(1.12)
    return "\n".join([
        f"canvas        {W}x{H} @ {FPS}fps  (9:16)",
        f"safe area     x {SAFE_X0}-{SAFE_X1}, y {SAFE_Y0}-{SAFE_Y1}  ({SAFE_W}x{SAFE_H})",
        f"4:5 cover     x {COVER[0]}-{COVER[2]}, y {COVER[1]}-{COVER[3]}",
        f"art band      y {BAND_Y0}-{BAND_Y1}  ({W}x{BAND_H}, 16:9 kept)",
        f"at 1.12 zoom  band y {top:.0f}-{bot:.0f}",
        f"top shelf     y {SAFE_Y0 + PAD}-{top - CLEAR:.0f}  ({room('tl', 1.12):.0f} px)",
        f"bottom shelf  y {bot + CLEAR:.0f}-{SAFE_Y1 - PAD}  ({room('bl', 1.12):.0f} px)",
        f"hero          {hero_px()} px  ({TYPE['hero_min']*W:.0f}-{TYPE['hero_max']*W:.0f} allowed)",
        f"support       {rest_px()} px  ({TYPE['rest_min']*W:.0f}-{TYPE['rest_max']*W:.0f} allowed)",
    ])


if __name__ == "__main__":
    print(describe())
