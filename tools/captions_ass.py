#!/usr/bin/env python3
"""lyric lines -> styled ASS.

usage: captions_ass.py beatmap.json lyrics.txt --out lyrics.ass [--style paper|night]
       [--w 1280 --h 720] [--zones-from plan.json] [--kinetic pop|word|sweep]
       [--typography typo.json] [--report]

Sizes are em sizes, not ASS font sizes: typo_metrics.py converts them, because libass scales a
face so that (winAscent + winDescent) equals Fontsize - a Fontsize of 128 in Playfair Display
draws 90.8 px of type. Widths come from the real glyph advances plus tracking, not from
`len(text) * size * 0.52`, and the two tiers are stacked by their ink boxes inside the 8% safe
area (the old code stacked by a guessed box and gave middle anchors a 34 px gap where bottom
anchors got 8 px).

The beatmap argument is accepted for CLI compatibility with make_reel.py; the beat grid is not
used here - the words are already timed to the vocal by vocal_align.py.
"""
import sys, json, argparse, random, os, re

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import typo_metrics as tm          # noqa: E402
import kinetic_text as kt          # noqa: E402
import typo_check as tc            # noqa: E402  (its box reader is the one the gate uses)
from PIL import Image, ImageFilter  # noqa: E402

# The support face is Cormorant Garamond **Light** - that is the family recorded inside the
# shipped file. Naming it "Cormorant Garamond" made fontconfig fall through to a default sans,
# so every support line rendered in the one kind of face the style bible forbids.
#
# Bold=-1 is a real weight change on that file and a no-op on Playfair: libass synthesises a
# semi-bold for the Light face (measured: +43% ink on the same line) which is what the bible's
# "Cormorant Garamond SemiBold" asks for, while PlayfairDisplay.ttf is a variable font whose
# Regular instance is drawn unchanged (+0.3% ink, i.e. nothing). The hero therefore renders
# Regular until a real Playfair Bold is shipped - see references/typography.md.
STYLES = {
    "paper": dict(hero_font="Playfair Display", rest_font="Cormorant Garamond Light",
                  hero_bold=-1, rest_bold=-1,
                  ink="&H00141D2A&", accent="&H002A34B5&", shadow="&H80000000&",
                  halo="&H0060A8F0&"),
    "night": dict(hero_font="Playfair Display", rest_font="Cormorant Garamond Light",
                  hero_bold=-1, rest_bold=-1,
                  ink="&H00F0F0F0&", accent="&H002A34B5&", shadow="&H80000000&",
                  halo="&H00000000&"),
}

# Display modes, all built from the six faces already in assets/fonts. The reference set mixes a
# high-contrast serif, a heavy condensed display, a condensed sans and an inscriptional serif,
# sometimes inside one reel (reference-deep-dive.md §1.4), so the look is a per-reel choice.
DISPLAY = {
    "serif":     dict(hero_font="Playfair Display",       rest_font="Cormorant Garamond Light"),
    "heavy":     dict(hero_font="Anton",                  rest_font="Inter"),
    "condensed": dict(hero_font="Teko Light",             rest_font="Inter"),
    "roman":     dict(hero_font="Marcellus",              rest_font="Cormorant Garamond Light"),
    # hollow letters: the fill goes transparent and the border is drawn in the ink colour. The
    # references use outlined type as an accent, and this is the honest ASS way to do it - no
    # extra file, and the letterforms stay Playfair's.
    "outline":   dict(hero_font="Playfair Display",       rest_font="Cormorant Garamond Light",
                      hero_extra="\\1a&HFF&\\bord5\\3c{ink}"),
    "devanagari": dict(hero_font="Tiro Devanagari Hindi",  rest_font="Tiro Devanagari Hindi",
                       tracking_zero=True),
}
DEVANAGARI = re.compile(r"[\u0900-\u097F]")

DEFAULTS = dict(display="serif", support_display=None, min_gap_ms=0, hold_cap_ms=0, max_early_exit_ms=30,
hero_em=None, rest_em=None, tracking_hero=None, tracking_rest=None,
                hero_font=None, rest_font=None,
                kinetic="pop", pop_ms=170, pop_from=43, fade_in=0,
                word_stagger_ms=55, sweep_ms=140, sweep_steps=4, sweep_first=0.18,
                accent_every=0, halo_over=0.30, rot_choices=[0, 0, 0, -2, 2, -3, 3],
                gap=None)


def load_cfg(args, plan_path):
    """Typography settings: CLI defaults <- plan["typography"] <- --typography file."""
    cfg = dict(DEFAULTS)
    if plan_path:
        try:
            plan = json.load(open(plan_path))
            cfg.update({k: v for k, v in (plan.get("typography") or {}).items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass
    if args.typography:
        cfg.update({k: v for k, v in json.load(open(args.typography)).items() if k in DEFAULTS})
    if args.kinetic:
        cfg["kinetic"] = args.kinetic
    if getattr(args, "display", None):
        cfg["display"] = args.display
    if args.fade_in is not None:
        cfg["fade_in"] = args.fade_in
    if args.seed is not None:
        cfg["seed"] = args.seed
    return cfg


def shot_masks(plan_path):
    """Per shot: (start, end, subject_mask, declared_text_zone, face_boxes).

    subject_mask is line density, not colour: in this style the skin is bare paper, so a face
    and the background are the same colour and no colour test can keep words off a face. Hair
    strands, lashes and folds are dense edges; empty paper has almost none.
    The panel is cropped to the framing assemble.py will show before scoring.
    """
    import numpy as np
    plan = json.load(open(plan_path))
    base = os.path.dirname(os.path.abspath(plan_path))
    _FPS[0] = float(plan.get("fps", 30) or 30)
    t = 0.0
    out = []
    for s in plan["shots"]:
        img = s["image"]
        for cand in (img, os.path.join(base, img), os.path.join(base, "..", s["image"])):
            if os.path.exists(cand):
                img = cand
                break
        subj = None
        if os.path.exists(img):
            im = Image.open(img).convert("RGB")
            eff = max(1.0 + float(s.get("zoom", 0.08)), 1.12 if s.get("move") == "drift" else 1.0)
            if eff > 1.001:
                W0, H0 = im.size
                cw, ch = int(W0 / eff), int(H0 / eff)
                im = im.crop(((W0 - cw) // 2, (H0 - ch) // 2, (W0 + cw) // 2, (H0 + ch) // 2))
            im = im.resize((320, 180))
            g = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
            gy = np.zeros_like(g); gx = np.zeros_like(g)
            gx[:, 1:-1] = np.abs(g[:, 2:] - g[:, :-2]) * 0.5
            gy[1:-1, :] = np.abs(g[2:, :] - g[:-2, :]) * 0.5
            mag = np.hypot(gx, gy)
            mag[:3, :] = 0; mag[-3:, :] = 0; mag[:, :3] = 0; mag[:, -3:] = 0
            m8 = np.clip(mag * 255 * 4, 0, 255).astype(np.uint8)
            mb = np.asarray(Image.fromarray(m8).filter(ImageFilter.GaussianBlur(2)), dtype=np.float32) / 255.0
            ref = np.percentile(mb, 95) or 1.0
            subj = np.clip(mb / (ref * 0.6), 0.0, 1.0)
        out.append((t, t + s["dur"], subj, s.get("text_zone"), s.get("faces") or []))
        t += s["dur"]
    return out


_FPS = [30.0]


def mask_at(masks, t):
    """-> (subject_mask, declared_text_zone, faces) for the shot covering t.

    A time that lands exactly on a cut belongs to the shot that STARTS there, not the one that ends
    there. The spans are built by adding up durations, so the boundary is 5.5199999... while the
    lyric file says 5.52: without this the line was given the previous panel's zone, and the caption
    was drawn in a zone that panel was composed for but the new one was not - measured at 0.93 ink.
    """
    # Snap to the frame grid first: on a quantised plan a line written 9.69 s and a cut at frame 291 (9.7 s) are
    # the same instant, and comparing raw floats put the line in the previous shot's zone.
    try:
        import plan_guard as _pg
        t = _pg.snap_to_frame(t, float(_FPS[0]))
    except Exception:
        pass
    for row in masks:
        if row[0] - 1e-9 <= t < row[1] - 1e-9:
            return row[2], row[3], row[4]
    return None, None, []


def shots_covered(masks, start, end):
    """Every shot the line is on screen for. A line is NOT bound to a picture cut - its sung
    timing decides its span, and the box it needs must be safe in every shot it crosses."""
    if not masks:
        return []
    return [i for i, row in enumerate(masks) if row[0] < end - 1e-6 and row[1] > start + 1e-6]


PLACEMENT_INK = 0.28     # the bar check_zones.py gates placement on
OVERRIDE_INK = 0.12      # the stricter bar an explicit per-line override has to clear
MAX_FACE = 0.02


def worst_cell(reg):
    """Worst 3x3 cell of a box. zone_ink.py scores max(mean, worst cell): a line can sit on 5%
    mean ink and still put a whole word across an eye, and the mean alone hides that."""
    h, w = reg.shape
    if h < 3 or w < 3:
        return float(reg.mean())
    return max(float(reg[int(gy * h / 3):int((gy + 1) * h / 3),
                          int(gx * w / 3):int((gx + 1) * w / 3)].mean())
               for gy in range(3) for gx in range(3))


def eval_shots(masks, start, end, rect, w, h, max_ink=OVERRIDE_INK, max_face=MAX_FACE,
               min_overlap=0.12, placement_ink=PLACEMENT_INK):
    """Per-shot verdict for one rendered box: ink under it, face overlap, inside the safe area.

    A line can be on screen across a picture cut. Each shot gets its verdict and the time the
    line is actually over it; a shot the line only clips for a few milliseconds is reported but
    does not veto an override, while any shot it really sits on does.
    """
    out = []
    for i in shots_covered(masks, start, end):
        a0, b0, subj, _zone, faces = masks[i]
        mean = ink_under(subj, rect, w, h)
        ink = max(mean, ink_under_worst(subj, rect, w, h))
        fv = tm.face_share(rect, faces, w, h)
        ov = round(min(b0, end) - max(a0, start), 3)
        inside = tm.inside_safe(rect, w, h)
        out.append(dict(shot=i, start=round(a0, 2), end=round(b0, 2), overlap=ov,
                        ink=round(ink, 3), ink_mean=round(mean, 3), ink_worst=round(ink, 3),
                        face=round(fv, 3),
                        # two separate verdicts, named for the two bars: a line at 0.20 ink
                        # passes placement and still fails an override, and the trace says so
                        placement_ok=bool(ink <= placement_ink and fv <= max_face and inside),
                        override_ok=bool(ink <= max_ink and fv <= max_face and inside),
                        placement_bar=placement_ink, override_bar=max_ink,
                        veto=bool(ov >= min_overlap)))
    return out


def rendered_box(events, w, h):
    """The box the WRITTEN events occupy, read back the way typo_check.py reads the file.

    The override decision must not use a recomputed estimate: it uses the same override tags
    that go into the ASS (\\fs, \\fsp, \\pos, \\an, \\frz) turned into a box by the same
    reader the ship gate uses, so the ink is measured under the glyphs that will be burnt in.
    """
    rects = []
    for e in events:
        ov = tc.parse_override(e["text"])
        if not ov["pos"] or None in ov["pos"]:
            continue
        st = e.get("_style") or {}
        size = ov["fs"] or int(float(st.get("Fontsize", 128)))
        tracking = ov["fsp"] if ov["fsp"] is not None else float(st.get("Spacing", 0))
        an = ov["an"] or int(float(st.get("Alignment", 5)))
        rect, _em, _w, _up = tc.ink_box(e["_family"], ov["body"], size, tracking, an,
                                        ov["pos"], ov["frz"])
        rects.append(rect)
    if not rects:
        return None
    return (min(r[0] for r in rects), min(r[1] for r in rects),
            max(r[2] for r in rects), max(r[3] for r in rects))


def ink_under_worst(subj, rect, w, h):
    """Worst 3x3 cell of the box - the same statistic zone_ink.py applies."""
    if subj is None:
        return 0.0
    H, W = subj.shape
    x0, y0, x1, y1 = rect
    c0, c1 = max(0, int(x0 / w * W)), max(int(x1 / w * W), int(x0 / w * W) + 1)
    r0, r1 = max(0, int(y0 / h * H)), max(int(y1 / h * H), int(y0 / h * H) + 1)
    reg = subj[r0:min(H, r1), c0:min(W, c1)]
    return worst_cell(reg) if reg.size else 1.0


def ink_under(subj, rect, w, h):
    """Share of the text box that sits on drawn ink (0 when there is no mask)."""
    if subj is None:
        return 0.0
    H, W = subj.shape
    x0, y0, x1, y1 = rect
    c0, c1 = int(x0 / w * W), max(int(x1 / w * W), int(x0 / w * W) + 1)
    r0, r1 = int(y0 / h * H), max(int(y1 / h * H), int(y0 / h * H) + 1)
    reg = subj[max(0, r0):min(H, r1), max(0, c0):min(W, c1)]
    return float(reg.mean()) if reg.size else 1.0


union_rect = tm.union_rect
face_share = tm.face_share


def choose_anchor(subj, faces, hero, rest, st, cfg, w, h):
    """Pick the anchor whose REAL ink box covers the least ink and the least face.

    Scoring the ink rectangle rather than a fixed grid cell is what stops a line being cleared
    into an empty cell while its glyphs still reach across a head; the face term is the same
    rule check_zones.py applies, applied while choosing instead of after.
    """
    best = None
    for name in tm.ZONES:
        geo = tm.layout(name, hero, rest, w, h, cfg, st["hero_font"], st["rest_font"])
        rect = union_rect(geo)
        score = ink_under(subj, rect, w, h) + 2.0 * face_share(rect, faces, w, h)
        if best is None or score < best[0]:
            best = (score, name)
    return best[1]


def ts(t):
    # ASS has no negative timestamps. A clamped line (one that opens before the reel does) used to be
    # written as "-1:59:59.80", which renders only because libass clamps it; another renderer may drop the
    # event. Write the time the renderer will use.
    if t < 0:
        t = 0.0
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("beatmap")
    ap.add_argument("lyrics")
    ap.add_argument("--out", default="lyrics.ass")
    ap.add_argument("--style", default="paper")
    ap.add_argument("--w", type=int, default=1280)
    ap.add_argument("--h", type=int, default=720)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--fade-in", type=int, default=None,
                    help="ms of fade-in on each line; 0 puts the word up with the voice")
    ap.add_argument("--zones-from", default="",
                    help="plan.json: use each shot's declared text_zone, else place the line in the emptiest region")
    ap.add_argument("--display", default=None, choices=sorted(DISPLAY),
                    help="hero/support face pair (default serif)")
    ap.add_argument("--stats", action="store_true", help="print the behaviour numbers as JSON")
    ap.add_argument("--trace", default="", help="write the per-line box, sizes and per-shot verdicts as JSON")
    ap.add_argument("--kinetic", default=None, choices=["pop", "word", "sweep"],
                    help="how a line arrives (default pop)")
    ap.add_argument("--typography", default="", help="json file of typography settings")
    ap.add_argument("--fontsdir", default="", help="folder holding the TTFs (default assets/fonts)")
    ap.add_argument("--report", action="store_true", help="print the numbers for every line")
    a = ap.parse_args()
    st = STYLES[a.style]
    tm.set_fonts_dir(a.fontsdir)
    cfg = load_cfg(a, a.zones_from)
    # a plan or --typography file may name its own faces; keep the style's other fields
    disp = DISPLAY.get((cfg.get("display") or "serif").lower())
    if disp is None:
        print(f"WARN display {cfg.get('display')!r} unknown - using 'serif'", file=sys.stderr)
        disp = DISPLAY["serif"]
    st = dict(st, hero_font=disp["hero_font"], rest_font=disp["rest_font"])
    # one reel, more than one voice: the reference set mixes a display hero with a different
    # support face inside a single reel, so the support tier can name its own mode.
    sd = cfg.get("support_display")
    if sd:
        if sd in DISPLAY:
            st["rest_font"] = DISPLAY[sd]["rest_font"]
        else:
            print(f"WARN support_display {sd!r} unknown - ignored", file=sys.stderr)
    st = dict(st, hero_font=cfg.get("hero_font") or st["hero_font"],
                  rest_font=cfg.get("rest_font") or st["rest_font"])
    # A real Bold / SemiBold cut beats libass's synthetic embolden, which thickens the strokes
    # but keeps the Regular letterforms. Use the cut when tools/make_weight_cuts.py has been
    # run, otherwise stay on the variable file and let the bold flag do what it can.
    if not cfg.get("hero_font") and st["hero_font"] == "Playfair Display":
        if tm.has_face("Playfair Display Bold"):
            st["hero_font"], st["hero_bold"] = "Playfair Display Bold", 0
    if not cfg.get("rest_font") and st["rest_font"] == "Cormorant Garamond Light":
        if tm.has_face("Cormorant Garamond SemiBold"):
            st["rest_font"], st["rest_bold"] = "Cormorant Garamond SemiBold", 0
    for fam in (st["hero_font"], st["rest_font"]):
        if not tm.face(fam)["resolved"]:
            print(f"WARN font family {fam!r} is not in the kit - falling back to "
                  f"{tm.face(fam)['family']!r}", file=sys.stderr)
    seed = cfg.get("seed", a.seed)
    random.seed(seed)
    w, h = a.w, a.h
    tiers = tm.tiers(w, h)

    lines = []
    for ln in open(a.lyrics, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        p = [x.strip() for x in ln.split("|")]
        if len(p) < 4:
            raise SystemExit("bad line: " + ln)
        # field 5 is the zone; fields 6+ are explicit per-line overrides, key=value:
        #   hero_em=150  rest_em=60  tracking_hero=0  tracking_rest=6  zone=tr  rot=2
        # They change THIS line only - the defaults and the global sizing are untouched.
        zone = p[4] if len(p) > 4 and p[4] in tm.ZONES else None
        over = {}
        for f in p[4 if zone is None else 5:]:
            if "=" not in f:
                continue
            k, v = (x.strip() for x in f.split("=", 1))
            if k in ("zone", "anchor"):
                if v in tm.ZONES:
                    zone = v
                else:
                    raise SystemExit(f"bad zone {v!r} on line {ln!r}")
            elif k in ("hero_em", "rest_em", "tracking_hero", "tracking_rest", "rot"):
                over[k] = float(v)
            else:
                raise SystemExit(f"unknown override {k!r} on line {ln!r}")
        lines.append(dict(start=float(p[0]), end=float(p[1]), hero=p[2], rest=p[3],
                          zone=zone, over=over))

    hero_size = tm.size_of(st["hero_font"], cfg.get("hero_em") or tiers["hero_em"])
    rest_size = tm.size_of(st["rest_font"], cfg.get("rest_em") or tiers["rest_em"])
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hero,{st['hero_font']},{hero_size},{st['ink']},&H000000FF&,{st['ink']},{st['shadow']},{st['hero_bold']},0,0,0,100,100,0,0,1,0,2,5,20,20,20,1
Style: Rest,{st['rest_font']},{rest_size},{st['ink']},&H000000FF&,{st['ink']},{st['shadow']},{st['rest_bold']},0,0,0,100,100,4,0,1,0,1,5,20,20,20,1
Style: Accent,{st['hero_font']},{hero_size},{st['accent']},&H000000FF&,{st['accent']},{st['shadow']},{st['hero_bold']},0,0,0,100,100,0,0,1,0,2,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    masks = shot_masks(a.zones_from) if a.zones_from else None
    fallback = list(tm.ZONES.values())
    ev, warns, rows = [], [], []
    accent_every = int(cfg.get("accent_every") or 0)

    for i, l in enumerate(lines):
        hero, rest = l["hero"].strip(), l["rest"].strip()
        subj, declared, faces = mask_at(masks, l["start"]) if masks else (None, None, [])
        if l["zone"]:
            zone = l["zone"]
        elif declared in tm.ZONES:
            zone = declared                      # the panel was DRAWN with this area left empty
        elif masks:
            zone = choose_anchor(subj, faces, hero, rest, st, cfg, w, h)
        else:
            zone = list(tm.ZONES)[i % len(tm.ZONES)]

        rot_choices = cfg.get("rot_choices") or [0]
        base_cfg = dict(cfg, rot=random.choice(rot_choices))
        # Devanagari: its own face, and no tracking - letter-spacing is applied between shaped
        # glyphs and pulls matras off their consonants. Detected per line, so a reel can mix
        # (and kept per line: a Latin line after a Devanagari one goes back to the reel's faces).
        deva = bool(DEVANAGARI.search(hero) or DEVANAGARI.search(rest))
        st_line = st
        if deva:
            st_line = dict(st, hero_font="Tiro Devanagari Hindi", rest_font="Tiro Devanagari Hindi")

        def build(ov, zone_name):
            cl = dict(base_cfg)
            cl.update({k: float(v) for k, v in ov.items()
                       if k in ("hero_em", "rest_em", "tracking_hero", "tracking_rest")})
            if deva:
                cl.update(tracking_hero=0, tracking_rest=0)
            g = tm.layout(zone_name, hero, rest, w, h, cl, st_line["hero_font"],
                          st_line["rest_font"], faces=faces, subj=subj)
            return g, cl

        # hold / gap, bounded by the voice lock
        end = l["end"]
        nxt = lines[i + 1]["start"] if i + 1 < len(lines) else None
        early = float(cfg.get("max_early_exit_ms", 30)) / 1000.0
        if early > 0.030:
            print(f"WARN max_early_exit_ms={early*1000:.0f} is past qc.py's 30 ms voice-lock "
                  f"tolerance - clamped to 30", file=sys.stderr)
            early = 0.030
        floor_end = l["end"] - early
        if nxt is not None:
            end = min(end, nxt - float(cfg.get("min_gap_ms", 0) or 0) / 1000.0)
        cap = float(cfg.get("hold_cap_ms", 0) or 0) / 1000.0
        if cap > 0:
            end = min(end, l["start"] + cap)
        end = max(floor_end, end)

        hero_extra = disp.get("hero_extra")
        style = "Accent" if (accent_every and i % accent_every == 2) else "Hero"

        def emit_for(g, cl):
            """Build the events, then read the box back out of the text that will be written."""
            evs = kt.line_events(g, l["start"], end, style, "Rest", cl)
            rect = union_rect(g)
            frac = g.get("ink_share", ink_under(subj, rect, w, h))
            halo = ""
            if frac > float(cfg.get("halo_over", 0.30)):
                bord = max(2, int(round(0.04 * g["hero"]["em"])))
                halo = f"\\bord{bord}\\3c{st['halo']}"
            for e in evs:
                p = g["hero"] if e["style"] in ("Hero", "Accent") else g["rest"]
                extra = ""
                if hero_extra and e["style"] in ("Hero", "Accent"):
                    extra = hero_extra.replace("{ink}", st["ink"])
                e["tags"] = e["tags"] + f"\\fs{p['size']}\\fsp{p['tracking']:g}" + halo + extra
                e["family"] = p["family"]
                e["field"] = "{" + e["tags"] + "}" + e["text"]
            box = rendered_box(evs, w, h) or rect
            tr = eval_shots(masks, l["start"], l["end"], box, w, h) if masks else []
            return evs, box, tr, frac, bool(halo)

        over = l.get("over") or {}
        geo, cfg_line = build(over, zone)
        events, box_r, trace, frac, halo = emit_for(geo, cfg_line)
        applied = bool(over)
        if applied and trace and not all(t["override_ok"] for t in trace if t["veto"]):
            bad = [t for t in trace if t["veto"] and not t["override_ok"]]
            # An override is used only where it clears the override bar in EVERY shot the line
            # really sits on. The line cannot move per cut, so one failing shot fails the line.
            geo, cfg_line = build({}, zone)
            events, box_r, trace, frac, halo = emit_for(geo, cfg_line)
            applied = False
            warns.append(f"line {i} ({zone}): per-line override rejected - over the "
                         f"{OVERRIDE_INK} ink bar (or a face) in shot(s) "
                         f"{', '.join(str(t['shot']) for t in bad)}; reel defaults used")
        elif applied and not masks:
            warns.append(f"line {i} ({zone}): per-line override applied without a plan, so it "
                         f"could not be traced to a shot")
        warns.extend(f"line {i} ({zone}): {m}" for m in geo["warn"])

        for e in events:
            ev.append(f"Dialogue: 1,{ts(e['start'])},{ts(e['end'])},{e['style']},,0,0,0,,{e['field']}")
        capf = tm.face(st_line["hero_font"])["cap_frac"]
        capr = tm.face(st_line["rest_font"])["cap_frac"]
        rows.append(dict(line=i, zone=zone, rot=geo["rot"], ink=round(frac, 3),
                         hero_em=round(geo["hero"]["em"], 1), rest_em=round(geo.get("rest", {}).get("em", 0), 1),
                         hero_cap=round(geo["hero"]["em"] * capf, 1),
                         rest_cap=round(geo.get("rest", {}).get("em", 0) * capr, 1),
                         hero_px=geo["hero"]["size"], rest_px=geo.get("rest", {}).get("size", 0),
                         events=len(events), halo=halo, desc=tm.describe(geo, w, h),
                         overrides=over, override_applied=applied,
                         box=[round(v, 1) for v in box_r], box_source="rendered ASS",
                         placement_bar=PLACEMENT_INK, override_bar=OVERRIDE_INK,
                         shots=trace,
                         hero_font=st_line["hero_font"], rest_font=st_line["rest_font"]))

    open(a.out, "w", encoding="utf-8").write(head + "\n".join(ev) + "\n")
    if a.trace:
        json.dump(dict(canvas=[w, h], style=a.style, display=cfg.get("display"),
                       kinetic=cfg.get("kinetic"), lines=rows), open(a.trace, "w"), indent=1)
        print(f"{a.trace}: trace for {len(rows)} lines")
    if a.stats:
        import statistics as _st
        spans = [(r["line"], l["end"] - l["start"]) for r, l in zip(rows, lines)]
        # on-screen share: the union of the emitted event spans over the reel
        iv = sorted((e["start"], e["end"]) for e in [dict(start=x[0], end=x[1]) for x in
                    [(float(ln.split(",")[1].strip().split(":")[0]) * 0 + 0, 0)]]) if False else None
        import re as _re
        def _ts(x):
            hh, mm, ss = x.split(":"); return int(hh) * 3600 + int(mm) * 60 + float(ss)
        spans2 = []
        for line in ev:
            f = line.split(",", 3)
            spans2.append((_ts(f[1]), _ts(f[2])))
        spans2.sort()
        merged = []
        for s0, s1 in spans2:
            if merged and s0 <= merged[-1][1] + 1e-6:
                merged[-1] = (merged[-1][0], max(merged[-1][1], s1))
            else:
                merged.append((s0, s1))
        covered = sum(b - a0 for a0, b in merged)
        reel = max(b for _, b in merged) - min(a0 for a0, _ in merged)
        gaps = [lines[k + 1]["start"] - lines[k]["end"] for k in range(len(lines) - 1)]
        print(json.dumps(dict(
            lines=len(lines), events=len(ev),
            on_screen_share=round(covered / reel, 3) if reel else 0,
            hold_s_median=round(_st.median([b - a0 for a0, b in merged]), 2),
            gap_ms_median=round(_st.median(gaps) * 1000) if gaps else None,
            gap_ms_min=round(min(gaps) * 1000) if gaps else None,
            pop_ms=cfg.get("pop_ms"), pop_from=cfg.get("pop_from"),
            ramp_ratio=round(100.0 / float(cfg.get("pop_from") or 100), 2),
            display=cfg.get("display"), kinetic=cfg.get("kinetic"))))
    if a.report:
        for r in rows:
            print(f"line {r['line']:2d} {r['zone']:2s} rot{r['rot']:+g} ink {r['ink']:.2f} "
                  f"hero {r['hero_em']:.0f}em/{r['hero_cap']:.0f}cap  rest {r['rest_em']:.0f}em/{r['rest_cap']:.0f}cap  "
                  f"box [{r['box'][0]:.0f},{r['box'][1]:.0f},{r['box'][2]:.0f},{r['box'][3]:.0f}] "
                  f"events {r['events']}{' halo' if r['halo'] else ''}"
                  f"{' OVERRIDE' + str(r['overrides']) + (' applied' if r['override_applied'] else ' REJECTED') if r['overrides'] else ''}"
                  + "  shots " + str([(t['shot'], t['overlap'], t['ink'],
                                        'place ok' if t['placement_ok'] else 'PLACEMENT FAIL',
                                        'override ok' if t['override_ok'] else 'override fail')
                                       for t in r['shots']]))
    for m in warns:
        print("WARN " + m, file=sys.stderr)
    print(f"{a.out}: {len(lines)} lines")


if __name__ == "__main__":
    main()
