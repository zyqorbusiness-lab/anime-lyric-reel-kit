#!/usr/bin/env python3
"""The character lock as code: one card every panel prompt carries, the pose and expression library,
and the negative-space contract each lyric line needs.

usage:
  panel_lock.py card                                  print the lock card (paste into the model)
  panel_lock.py lock [--json]                         the machine-readable lock
  panel_lock.py brief plan.json [--panels P] [--lyrics L] [--out brief.md]
  panel_lock.py check plan.json [--panels P] [--lyrics L]

Why this exists: the number one trap in this format is character drift - each panel generated fresh
drifts the face, the hair, the tie. A style block repeated is not a lock. A lock is a fixed card plus
a fixed pose/expression vocabulary plus a hole geometry derived from the line that will land on it.
`check` fails a plan whose zone sits on the side the pose fills, whose two neighbouring shots use the
same pose, or whose shot has no declared expression - all of which read as drift or as a stutter.

The prose version of this card is references/character-lock.md. If the two disagree, this file wins.
"""
import argparse, json, os, sys

LOCK_VERSION = "character-lock-v1"

STYLE_BLOCK = (
    "hand-drawn 2D anime line art, monochrome ink on warm amber paper, background solid #F0A860 with "
    "faint paper grain, characters drawn in dark brown-black ink (#1A1512) with white hair and white "
    "shirt fills, shading only as screentone dots or hatching, flat lighting, no gradients, single line "
    "weight 2-4 px at 720p, manga panel aesthetic, 16:9"
)

CHARACTER_CARD = (
    "the same two characters as the character sheet, unchanged: (1) a young man, tall and lean, messy "
    "white hair with strands breaking the silhouette, thin round wire glasses, white shirt with rolled "
    "sleeves, thin long solid black necktie, black trousers, black shoes; (2) a young woman, shorter, "
    "very long straight white hair past the waist, one small black bow on the left side of her head, "
    "white shirt, thin long solid black necktie, short black pleated skirt, black knee socks, black "
    "shoes. Same faces as the sheet: two line eyes, small mouth, no nose shadow, no blush gradient. "
    "Exactly these two people, nobody else in frame"
)

NEGATIVE = (
    "photo, 3d render, cgi, gradient background, airbrush shading, lens flare, bokeh, depth of field, "
    "text, letters, watermark, signature, extra fingers, deformed hands, asymmetric eyes, melted face, "
    "garbled letters, devanagari, logo, frame border, extra person, duplicate character, a second pair "
    "of characters, patterned tie, wide tie, coloured iris, grey concrete fill, pastel palette"
)

# --- pose library -------------------------------------------------------------------------------
# `subject` is where the figures sit, `hole` the sides that stay empty paper. A shot's text_zone has
# to fall on a hole side, or the words land on the drawing (trap 27: a zone that is empty somewhere
# else). `action` is the internal change rule 8 demands, written as the one thing that moves.
POSES = {
    "two_shot_profile": dict(
        framing="chest-up two shot, both figures in profile facing each other, three-quarter view",
        subject="left", hole=("right", "top"),
        action="the girl's hair drifts right and her eyes blink once",
        draws="ground line, one small cloud"),
    "two_shot_close": dict(
        framing="close two shot, both heads in the upper right, one hand up at the other's glasses, "
                "faces near the top edge",
        subject="right", hole=("left", "bottom"),
        action="the hand tilts the glasses a few degrees and the near eye blinks",
        draws="paper only, a single ink shadow under the jaw"),
    "look_up": dict(
        framing="medium two shot, one figure seen from behind in three-quarter, the other facing "
                "camera, heads tilted up, faces at mid height",
        subject="centre", hole=("left", "right"),
        action="the nearer figure's hair lifts once and the far figure's mouth parts",
        draws="paper only"),
    "eyes_close": dict(
        framing="extreme close-up, two pairs of eyes across the top third, lashes as single ink strokes",
        subject="top", hole=("bottom",),
        action="one pair blinks once, the other's pupils shift a hair",
        draws="nothing but the eyes - the lower two thirds stay bare paper"),
    "apart_standing": dict(
        framing="full-body wide, the pair standing apart in the lower left, arms down, small in frame",
        subject="left", hole=("right", "top"),
        action="one figure shifts weight and both shadows move a pixel",
        draws="ground line with two long ink shadows, one cloud"),
    "laugh_hand": dict(
        framing="medium two shot, the pair at the left, the near figure laughing with a hand over the "
                "mouth, the other behind in a lighter ink weight",
        subject="left", hole=("right",),
        action="the shoulders shake once and the hand drops a little",
        draws="paper only"),
    "reach_face": dict(
        framing="medium two shot at the right, one figure reaching a hand to the other's cheek, "
                "profiles nearly touching",
        subject="right", hole=("left", "bottom"),
        action="the fingers curl slightly and the receiving eyes close for two frames",
        draws="paper only"),
    "sit_wall": dict(
        framing="full-body two shot seated side by side on a low drawn wall, centre frame, feet down",
        subject="centre", hole=("top", "left", "right"),
        action="one figure swings a foot and the other turns their head a few degrees",
        draws="the wall in ink hatch, ground line"),
    "detail_charm": dict(
        framing="detail insert at the right, a hand holding a small heart-charm necklace against a "
                "shirt and tie, no full face in frame",
        subject="right", hole=("left",),
        action="the charm turns once and catches one ink highlight",
        draws="paper only, screentone shadow behind the hand"),
    "walk_toward": dict(
        framing="full-body two shot walking toward camera, figures at the right of frame, road under "
                "their feet, mid stride",
        subject="right", hole=("left",),
        action="both take one step and the hair lifts back",
        draws="road edge, long shadows to the left"),
    "walk_toward_wide": dict(
        framing="full-body two shot walking toward camera at the left of frame, low horizon, road "
                "running out to the right",
        subject="left", hole=("right", "top"),
        action="one step each, the road dashes slide a pixel",
        draws="road with centre dashes, two poles, grass tufts"),
    "single_eye": dict(
        framing="extreme close-up of one eye behind a round wire lens filling the right half, hair "
                "strands crossing the lens",
        subject="right", hole=("left", "top"),
        action="the eye blinks once and a strand slides off the lens",
        draws="nothing - bare paper on the hole side"),
    "road_apart": dict(
        framing="very wide two shot, the pair far apart and small on a long road, one walking away",
        subject="centre", hole=("top", "left", "right"),
        action="one figure takes a step and the horizon line holds dead still",
        draws="road to a vanishing point, poles, field line, sky as paper"),
}

# --- expression sheet ---------------------------------------------------------------------------
# Pick by what the line is doing, not at random. The arc of a hook is
# see -> drawn -> admire -> speak -> apart -> laugh -> reach -> quiet -> ache -> walk.
EXPRESSIONS = {
    "neutral_soft": "eyes open level, mouth a short flat line, brows level",
    "soft_smile": "eyes half-lidded, mouth a small upward curve, one cheek raised",
    "longing": "head tilted up 8 degrees, eyes wide with the lower lid raised, mouth slightly parted",
    "wide_eyed": "eyes fully open, pupils small, brows lifted, mouth a small open oval",
    "averted_sad": "eyes looking away and down, inner brow ends lifted, mouth a flat line pulled down",
    "laughing": "eyes closed into upward arcs, mouth open with a drawn upper lip, two cheek creases",
    "tender_close": "eyes nearly closed, mouth soft and slightly open, no smile line",
    "quiet_hurt": "eyes level and still, brows flat, mouth a thin line, one blink line under the eye",
    "bashful": "eyes down, three short hatch lines on each cheek, mouth pressed",
    "wistful": "eyes half-lidded looking past camera, small closed smile",
    "startled": "eyes wide, pupils small, brows high, mouth a small open oval, one sweat drop",
    "resigned": "eyes closed, mouth flat, head tilted down 6 degrees",
    "no_face_detail": "no face in frame - a hand or a prop carries the shot, faces stay out",
}

# text_zone -> which side of the frame the words occupy
ZONE_SIDE = {"tl": "left", "ml": "left", "bl": "left",
             "tr": "right", "mr": "right", "br": "right",
             "tc": "top", "bc": "bottom"}


def _box(zone, hero, rest, w, h):
    """Where the words will really land - the same box check_zones.py scores."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import check_zones
    return check_zones.box(zone, hero, rest, w, h)


def hole_rect(zone, hero, rest, w, h, margin=0.02):
    """The hole a line needs, as normalised (x0, x1, y0, y1) with a little air around the glyphs."""
    x0, x1, y0, y1 = _box(zone, hero, rest, w, h)
    return (max(0.0, x0 - margin), min(1.0, x1 + margin),
            max(0.0, y0 - margin), min(1.0, y1 + margin))


def hole_clause(zone, hero, rest, w, h, margin=0.02):
    """The negative-space clause, with the real geometry of this line's text box."""
    x0, x1, y0, y1 = hole_rect(zone, hero, rest, w, h, margin)
    side = ZONE_SIDE.get(zone, "right")
    return (f"composed negative space: keep the {side} side of the frame bare flat amber paper - no "
            f"figure, no hair, no prop inside x {x0*100:.0f}-{x1*100:.0f}%, y {y0*100:.0f}-{y1*100:.0f}% "
            f"of the frame (a {int((x1-x0)*w)} x {int((y1-y0)*h)} px hole for the lyric), faint grain only, "
            f"no text, no letters, no watermark")


def load_panels(path, plan):
    """Panel metadata per shot: pose, expression, from a panels.json (list, dict, or plan fields)."""
    meta = json.load(open(path)) if path and os.path.exists(path) else {}
    shots = meta.get("shots") if isinstance(meta, dict) and "shots" in meta else meta
    out = {}
    for i, s in enumerate(plan["shots"]):
        entry = None
        if isinstance(shots, list) and i < len(shots):
            entry = shots[i]
        elif isinstance(shots, dict):
            entry = shots.get(str(i)) or shots.get(os.path.basename(s.get("image", "")))
        if entry is None:
            entry = {k: s[k] for k in ("pose", "expression") if s.get(k)}
        out[i] = entry or {}
    return out


def load_lines(path, plan):
    p = path or (plan.get("lyrics") or {}).get("file", "")
    if not p or not os.path.exists(p):
        return []
    return [l.strip().split("|") for l in open(p, encoding="utf-8")
            if l.strip() and not l.startswith("#")]


def cmd_card(a):
    print(f"LOCK {LOCK_VERSION}\n")
    print("Style block:\n" + STYLE_BLOCK + "\n")
    print("Character card:\n" + CHARACTER_CARD + "\n")
    print("Negative prompt:\n" + NEGATIVE)


def cmd_lock(a):
    print(json.dumps(dict(version=LOCK_VERSION, style=STYLE_BLOCK, characters=CHARACTER_CARD,
                          negative=NEGATIVE, poses=POSES, expressions=EXPRESSIONS,
                          zone_side=ZONE_SIDE), indent=1))


def cmd_brief(a):
    plan = json.load(open(a.plan))
    w, h = plan.get("w", 1280), plan.get("h", 720)
    meta = load_panels(a.panels, plan)
    lines = load_lines(a.lyrics, plan)
    out = [f"# Panel briefs - {os.path.basename(os.path.dirname(os.path.abspath(a.plan)))}", "",
           f"Lock `{LOCK_VERSION}`. One brief per shot: style block + character card + pose + expression + "
           f"the hole this line needs. Paste the whole prompt; do not re-describe the characters.", ""]
    for i, s in enumerate(plan["shots"]):
        m = meta.get(i) or {}
        pose = m.get("pose") or "two_shot_profile"
        expr = m.get("expression") or "neutral_soft"
        zone = s.get("text_zone")
        ln = lines[i] if i < len(lines) else None
        hero, rest = (ln[2], ln[3]) if ln else ("", "")
        p = POSES.get(pose, POSES["two_shot_profile"])
        out.append(f"## shot {i:02d} - {os.path.basename(s.get('image',''))} - pose `{pose}` - "
                   f"expression `{expr}` - zone `{zone}`")
        if ln:
            out.append(f"Line: **{hero}** {rest}".rstrip())
        out += ["", "```"]
        out.append(" ".join([STYLE_BLOCK + ",", CHARACTER_CARD + ",", p["framing"] + ",",
                             "expressions: " + EXPRESSIONS.get(expr, EXPRESSIONS["neutral_soft"]) + ",",
                             p["draws"] + ",", p["action"] + ".",
                             hole_clause(zone, hero, rest, w, h) if zone else "no text on this panel."]))
        out += ["", "Negative: " + NEGATIVE, "```", "",
                f"Internal change for the shot: {p['action']}.", ""]
    text = "\n".join(out)
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        open(a.out, "w").write(text + "\n")
        print(f"wrote {a.out} ({len(plan['shots'])} briefs)")
    else:
        print(text)


def cmd_check(a):
    plan = json.load(open(a.plan))
    w, h = plan.get("w", 1280), plan.get("h", 720)
    meta = load_panels(a.panels, plan)
    lines = load_lines(a.lyrics, plan)
    errs, warns = [], []
    prev_pose = None
    for i, s in enumerate(plan["shots"]):
        m = meta.get(i) or {}
        zone = s.get("text_zone")
        pose = m.get("pose")
        expr = m.get("expression")
        if not zone:
            errs.append(f"shot {i}: no text_zone - the panel cannot have been composed for a line")
            continue
        if zone not in ZONE_SIDE:
            errs.append(f"shot {i}: unknown text_zone {zone!r}")
            continue
        if not pose:
            errs.append(f"shot {i}: no pose declared - every panel needs one from the pose library")
        elif pose not in POSES:
            errs.append(f"shot {i}: pose {pose!r} is not in the library (invent one, then add it)")
        else:
            side = ZONE_SIDE[zone]
            if side not in POSES[pose]["hole"]:
                errs.append(f"shot {i}: zone {zone} ({side}) sits on the side pose {pose} fills - "
                            f"that pose leaves {', '.join(POSES[pose]['hole'])} empty")
            if prev_pose == pose:
                errs.append(f"shot {i}: same pose as the shot before it ({pose}) - two shots from one "
                            f"composition in a row read as a stutter")
        if not expr:
            errs.append(f"shot {i}: no expression declared - the face is the acting")
        elif expr not in EXPRESSIONS:
            warns.append(f"shot {i}: expression {expr!r} is not on the sheet")
        ln = lines[i] if i < len(lines) else None
        if ln:
            hero = ln[2]
            if len(hero.split()) > 3:
                errs.append(f"shot {i}: hero {hero!r} is {len(hero.split())} words - 3 is the limit at "
                            f"hero size, move the rest to the support tier")
            x0, x1, y0, y1 = hole_rect(zone, hero, ln[3], w, h)
            if (x1 - x0) * w < 0.28 * w:
                warns.append(f"shot {i}: the hole this line needs is only {int((x1-x0)*w)} px wide")
        prev_pose = pose
    if a.json:
        print(json.dumps(dict(errors=errs, warnings=warns, ok=not errs), indent=1))
    else:
        for e in errs:
            print("FAIL " + e)
        for wn in warns:
            print("warn " + wn)
        print(f"\n{len(errs)} errors, {len(warns)} warnings over {len(plan['shots'])} shots")
    sys.exit(1 if errs else 0)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("card"); p.set_defaults(f=cmd_card)
    p = sub.add_parser("lock"); p.add_argument("--json", action="store_true"); p.set_defaults(f=cmd_lock)
    for name, fn in (("brief", cmd_brief), ("check", cmd_check)):
        p = sub.add_parser(name)
        p.add_argument("plan")
        p.add_argument("--panels", default="")
        p.add_argument("--lyrics", default="")
        p.add_argument("--out", default="")
        p.add_argument("--json", action="store_true")
        p.set_defaults(f=fn)
    a = ap.parse_args()
    if getattr(a, "json", False) and a.cmd == "check":
        pass
    a.f(a)


if __name__ == "__main__":
    main()
