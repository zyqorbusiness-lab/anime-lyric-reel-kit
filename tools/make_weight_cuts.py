#!/usr/bin/env python3
"""Cut static weight instances out of the variable fonts that ship in assets/fonts.

usage: make_weight_cuts.py [--out assets/fonts] [--check]

Why: the hero is set in Playfair Display, and the style bible asks for Bold. The file in the
kit is a variable font, and libass cannot pin a weight axis - it asks fontconfig for a family
and, at most, a bold flag. With only the variable file present, `Bold=-1` gets libass's
synthetic embolden, which thickens the strokes but keeps the Regular letterforms (measured on
' Maine tujhko dekha' at Fontsize 200: 34610 ink pixels regular, 43091 synthetic, 51863 with a
real 700 instance).

Two static cuts fix that. They are ordinary OFL fonts derived from the files already in the kit,
and they are optional: captions_ass.py uses them when they exist and falls back to the variable
file plus synthetic bold when they do not.

    PlayfairDisplay-Bold.ttf          family "Playfair Display Bold"        weight 700
    CormorantGaramond-SemiBold.ttf    family "Cormorant Garamond SemiBold"  weight 600

Each cut gets its own family name on purpose: libass selects a family, not a style, so a
subfamily called "Bold" inside the family "Playfair Display" is only reachable through the bold
flag (and then the metrics of the Regular file are used to lay the line out, which is 3.4%
narrower than the bold really draws). A unique family keeps the measured metrics and the
rendered glyphs the same face.

Run with --check to verify the cuts that are present without writing anything.
"""
import argparse, os, sys

CUTS = [
    dict(src="PlayfairDisplay.ttf", out="PlayfairDisplay-Bold.ttf", wght=700,
         family="Playfair Display Bold", style="Regular", weight=700, ps="PlayfairDisplay-Bold"),
    dict(src="CormorantGaramond.ttf", out="CormorantGaramond-SemiBold.ttf", wght=600,
         family="Cormorant Garamond SemiBold", style="Regular", weight=600,
         ps="CormorantGaramond-SemiBold"),
]


def here():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts")


def cut(spec, fontsdir):
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    src = os.path.join(here(), spec["src"])   # always cut from the kit's own variable font
    dst = os.path.join(fontsdir, spec["out"])
    font = TTFont(src)
    if "fvar" not in font:
        raise SystemExit(f"{spec['src']} is not a variable font - nothing to cut")
    inst = instancer.instantiateVariableFont(font, {"wght": spec["wght"]}, updateFontNames=False)
    # one family per weight, so libass can ask for it by name and get exactly these glyphs
    name = inst["name"]
    for nid, value in ((1, spec["family"]), (2, spec["style"]), (3, f"{spec['family']} {spec['wght']}"),
                       (4, spec["family"]), (6, spec["ps"]), (16, spec["family"]), (17, spec["style"])):
        name.setName(value, nid, 3, 1, 0x409)
        name.setName(value, nid, 1, 0, 0)
    inst["OS/2"].usWeightClass = spec["weight"]
    inst["OS/2"].fsSelection = (inst["OS/2"].fsSelection & ~0b100001) | (0b100000 if spec["weight"] >= 700 else 0)
    inst["head"].macStyle = 1 if spec["weight"] >= 700 else 0
    inst.save(dst)
    return dst


def verify(spec, fontsdir):
    from fontTools.ttLib import TTFont
    path = os.path.join(fontsdir, spec["out"])
    if not os.path.exists(path):
        return False, f"{spec['out']}: missing (hero/support fall back to the variable file)"
    t = TTFont(path)
    fam = t["name"].getDebugName(1)
    weight = t["OS/2"].usWeightClass
    ok = (fam == spec["family"] and weight == spec["weight"] and "fvar" not in t)
    return ok, f"{spec['out']}: family {fam!r} weight {weight} fvar {'fvar' in t} -> {'ok' if ok else 'WRONG'}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    fontsdir = a.out or here()
    if not a.check:
        for spec in CUTS:
            print("cut", cut(spec, fontsdir))
    bad = 0
    for spec in CUTS:
        ok, msg = verify(spec, fontsdir)
        print(("ok   " if ok else "note ") + msg)
        bad += 0 if ok else 1
    print(f"{len(CUTS)-bad} of {len(CUTS)} weight cuts present in {fontsdir}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
