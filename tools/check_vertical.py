#!/usr/bin/env python3
"""Gate a 9:16 vertical reel, before the render and after it.

usage:
  check_vertical.py plan.json --lyrics lyrics.txt          # pre-render: geometry, zones, type scale
  check_vertical.py plan.json --video out/reel-v.mp4       # post-render: the frame it actually made

Pre-render it answers the questions a 9:16 frame raises and a 16:9 one never did:
  - is every word inside the Instagram clear area (x 60-960, y 250-1500)?
  - does a shelf line still clear the art band at the shot's WIDEST zoom, not its resting one?
  - is a line set on the art sitting on a composed hole, off a face?
  - is the type inside the vertical scale, and does it fit the shelf?
  - does the placement stay varied (no anchor three lines running, no bottom-centre twice)?

Post-render it reads the frames: canvas size, the two paper strips under the interface, the words
actually present inside the boxes the plan promises, the band's ink density against the panel's
(a centre crop of a 16:9 panel roughly doubles it, so this catches "just crop the 16:9 output"),
and a clean paper seam just above the band.

Exit code 1 on any failure. A warning never fails the run.
"""
import sys, os, json, argparse, subprocess, tempfile
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vertical_format as vf

HERO_BOUNDS = (round(vf.TYPE["hero_min"] * vf.W * 0.95), round(vf.TYPE["hero_max"] * vf.W * 1.05))
REST_BOUNDS = (round(vf.TYPE["rest_min"] * vf.W * 0.95), round(vf.TYPE["rest_max"] * vf.W * 1.05))


def read_lines(path):
    if not path or not os.path.exists(path):
        return []
    return [l.strip().split("|") for l in open(path, encoding="utf-8")
            if l.strip() and not l.startswith("#")]


def lyrics_path(plan, override=""):
    return override or (plan.get("lyrics") or {}).get("file", "")


def inband_now(plan_path, shot, zone, hero, rest):
    """Re-score an in-band line the lyric file moved by hand."""
    img = vf.resolve_image(shot.get("image", ""), plan_path)
    if not img or not os.path.exists(img):
        return None, None
    mz = vf.max_zoom(shot)
    hs, rs = vf.sizes(zone, hero, rest)
    frac, share = vf.inband_score(zone, hero, rest, hs, rs, vf.panel_mask(img, mz), mz,
                                  shot.get("faces"))
    return frac, share


def shot_times(plan):
    t, out = 0.0, []
    for s in plan["shots"]:
        out.append((t, t + s["dur"]))
        t += s["dur"]
    return out


def settled_zoom(shot):
    """The zoom a frame has late in the shot - when the gate samples the render."""
    amt = float(shot.get("zoom", 0.08))
    mv = shot.get("move", "drift")
    if mv == "pan_l":
        return 1.06
    if mv == "drift":
        return 1.12
    return 1.0 + amt


# ---------------------------------------------------------------- pre-render
def check_plan(plan_path, lyr_override="", max_ink=vf.INBAND_MAX_INK, rot_max=0.0):
    plan = json.load(open(plan_path))
    fails, warns, rows = [], [], []
    if (plan.get("w"), plan.get("h")) != (vf.W, vf.H):
        return [f"plan is {plan.get('w')}x{plan.get('h')}, a vertical reel is {vf.W}x{vf.H} - "
                f"run tools/plan_vertical.py first"], [], []
    lines = read_lines(lyrics_path(plan, lyr_override))
    if not lines:
        return ["no lyric lines to check - pass --lyrics or set plan.lyrics.file"], [], []

    decided = vf.plan_zones(plan["shots"], lines, plan_path, max_ink=max_ink)
    prev = []
    for i, s in enumerate(plan["shots"]):
        if i >= len(lines):
            break
        hero = lines[i][2].strip()
        rest = lines[i][3].strip() if len(lines[i]) > 3 else ""
        z = decided[i]["zone"]
        ink, face, moved = decided[i]["ink"], decided[i]["face"], decided[i]["moved_from"]
        if len(lines[i]) > 4 and lines[i][4].strip() in vf.ZONES:
            z = lines[i][4].strip()
            if z in vf.INBAND:
                ink, face = inband_now(plan_path, s, z, hero, rest)
                moved = None
        hs, rs = vf.sizes(z, hero, rest)
        r = vf.rect(z, hero, rest, hs, rs, rot_max)
        mz = vf.max_zoom(s)
        verdict = "ok"

        if not vf.in_safe(r):
            fails.append(f"line {i} ({z}): text box x {r[0]:.0f}-{r[2]:.0f} y {r[1]:.0f}-{r[3]:.0f} is "
                         f"outside the Instagram clear area "
                         f"(x {vf.SAFE_X0}-{vf.SAFE_X1}, y {vf.SAFE_Y0}-{vf.SAFE_Y1})")
            verdict = "OUTSIDE SAFE AREA"
        if z in vf.SHELF and not vf.fits_shelf(z, hs, rs, mz):
            top, bot = vf.band_at_zoom(mz)
            edge = top if vf.ZONES[z][2] in vf.TOP else bot
            reach = r[3] if vf.ZONES[z][2] in vf.TOP else r[1]
            fails.append(f"line {i} ({z}): the line reaches y {reach:.0f} but the band edge is at "
                         f"y {edge:.0f} at {mz:.2f}x zoom - it will land on the art")
            verdict = "ON THE ART"
        if z in vf.INBAND:
            if face is not None and face > vf.INBAND_MAX_FACE:
                fails.append(f"line {i} ({z}): {face*100:.0f}% of the text box is inside a face box")
                verdict = "ON A FACE"
            elif ink is not None and ink > max_ink:
                fails.append(f"line {i} ({z}): ink {ink:.2f} under the words, over the {max_ink} limit")
                verdict = "TOO BUSY"

        if not (HERO_BOUNDS[0] <= hs <= HERO_BOUNDS[1]):
            fails.append(f"line {i}: hero {hs}px is outside {HERO_BOUNDS[0]}-{HERO_BOUNDS[1]}px "
                         f"for a {vf.W}px frame")
        if rs and not (REST_BOUNDS[0] <= rs <= REST_BOUNDS[1]):
            fails.append(f"line {i}: support {rs}px is outside {REST_BOUNDS[0]}-{REST_BOUNDS[1]}px")
        if hs < vf.TYPE["hero_min"] * vf.W * 1.15:
            warns.append(f"line {i}: hero fitted down to {hs}px ({hs/vf.W:.3f} W) - long hero, it "
                         f"reads as a caption rather than display type")
        if r[3] < vf.COVER[1] or r[1] > vf.COVER[3]:
            warns.append(f"line {i}: outside the 4:5 cover crop, so this line is lost in the "
                         f"profile grid")
        if moved:
            warns.append(f"line {i}: {moved} scored {ink:.2f} ink on this panel - moved to {z}")

        if len(prev) >= 2 and prev[-1] == prev[-2] == z:
            fails.append(f"line {i}: zone {z} three lines running - the placement stops reading as design")
        if z == "bc" and prev and prev[-1] == "bc":
            fails.append(f"line {i}: bottom-centre twice in a row - that is the subtitle tell")
        prev.append(z)
        rows.append(dict(shot=i, zone=z, ink=ink, face=face, verdict=verdict,
                         box=(round(r[0]), round(r[1]), round(r[2]), round(r[3]))))
    native_n = sum(1 for s in plan["shots"] if s.get("layout") == "native")
    warns.append(f"{len(plan['shots'])} shots planned: {len(plan['shots']) - native_n} band, {native_n} "
                 f"full-bleed (the render gate checks the words on both, and the band geometry on the band "
                 f"ones)")
    return fails, warns, rows


# ---------------------------------------------------------------- post-render
def probe(path):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",
                        "-of", "json", path], capture_output=True, text=True).stdout
    s = json.loads(o)["streams"][0]
    return int(s["width"]), int(s["height"])


def grab(video, t, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-ss", f"{t:.3f}",
                    "-frames:v", "1", out], check=True)
    return Image.open(out).convert("RGB")


def check_video(plan_path, video, lyr_override=""):
    plan = json.load(open(plan_path))
    fails, warns, rows = [], [], []
    w, h = probe(video)
    if (w, h) != (vf.W, vf.H):
        return [f"canvas is {w}x{h}; a vertical reel is {vf.W}x{vf.H}"], [], []
    lines = read_lines(lyrics_path(plan, lyr_override))
    decided = vf.plan_zones(plan["shots"], lines, plan_path)
    zones = [d["zone"] for d in decided]
    for i, l in enumerate(lines):
        if i < len(zones) and len(l) > 4 and l[4].strip() in vf.ZONES:
            zones[i] = l[4].strip()

    td = tempfile.mkdtemp()
    # The ASS mask, rendered once from the same track the renderer used: the glyph comparison below needs it,
    # and building it per shot would re-render the whole subtitle track for every cut.
    mask = None
    fps_ = float(plan.get("fps", vf.FPS) or vf.FPS)
    _ass = plan.get("ass") or ""
    if _ass and os.path.exists(_ass):
        try:
            import picture_gate as _pg
            _dur = sum(float(s["dur"]) for s in plan["shots"])
            mask = _pg.text_mask(_ass, plan, _dur)
        except Exception as _e:
            mask = None
    for i, (s, (t0, t1)) in enumerate(zip(plan["shots"], shot_times(plan))):
        # A native shot is full-bleed: no band, no shelves. That removes the band/seam checks, and it used to
        # remove the shot from the table entirely - the render table had 12 rows for a 13-shot plan and a plan
        # that marked every shot native would have printed an empty table and passed. The checks that still
        # apply - the two strips the Instagram interface covers, and the words being inside their box on the
        # panel's own ground - run for every shot.
        native = s.get("layout") == "native"
        # Sample where the WORDS are, not where the shot ends. A caption leaves when the voice stops, so the
        # last 60 ms of a shot is exactly where it is absent by design - which is how four lines read as "no
        # text found inside the line box" on a correct render. Take the middle of the line's own span, clamped
        # inside the shot.
        _t = max(0.0, t1 - 0.06)
        if i < len(lines) and len(lines[i]) > 1:
            try:
                _mid = (float(lines[i][0]) + float(lines[i][1])) / 2.0
                _t = min(max(_mid, t0 + 0.02), max(t0 + 0.02, t1 - 0.02))
            except (TypeError, ValueError):
                pass
        im = grab(video, _t, os.path.join(td, f"f{i:02d}.png"))
        zoom = settled_zoom(s)
        top, bot = vf.band_at_zoom(zoom)
        # 1. the two strips the interface covers must be clean paper - a band composition's rule. A full-bleed
        # shot covers them by design, so it is not held to it; what it IS held to is the words being inside
        # their box, which runs below for every shot.
        for name, y0, y1 in ((("top", 0, vf.SAFE_Y0), ("bottom", vf.SAFE_Y1, vf.H)) if not native else ()):
            m = vf.edge_frac(im.crop((0, y0, vf.W, y1)))
            if m > 0.01:
                fails.append(f"shot {i}: the {name} strip under the Instagram interface is not clean "
                             f"paper (ink {m:.4f} of pixels)")
        # 2. the band is there, carrying the panel's own density. The line's own box is left out of
        # the measurement: on an in-band line the words are inside the band, and counting them
        # makes a low-ink panel look like a cropped one.
        band = None
        if native:
            # no band and no seam to check: a full-bleed shot is the panel
            bi, pi, ratio = 1.0, 1.0, 1.0
        else:
            band = im.crop((0, int(top) + 2, vf.W, int(bot) - 2))
        excl = None
        if i < len(lines):
            hero = lines[i][2].strip()
            rest = lines[i][3].strip() if len(lines[i]) > 3 else ""
            hs, rs = vf.sizes(zones[i], hero, rest)
            tr_ = vf.rect(zones[i], hero, rest, hs, rs)
            excl = (tr_[0], tr_[1] - (top + 2), tr_[2], tr_[3] - (top + 2))
            bi = vf.edge_frac(band, exclude=excl) if band is not None else 0.0
            panel = vf.resolve_image(s["image"], plan_path)
            pi = vf.edge_frac(Image.open(panel).convert("RGB")) if os.path.exists(panel) else 0.0
            ratio = bi / pi if pi > 1e-6 else 0.0
        if not native and bi < 0.01:
            fails.append(f"shot {i}: the art band is blank (ink {bi:.3f})")
        if not native and pi > 1e-6 and not (0.6 <= ratio <= 1.6):
            fails.append(f"shot {i}: band ink {bi:.3f} vs panel ink {pi:.3f} (x{ratio:.2f}) - the art "
                         f"is cropped or scaled away, not placed")
        # 3. a clean paper seam just above the band
        seam = 0.0
        if not native:
            seam = vf.edge_frac(im.crop((0, max(0, int(top) - 14), vf.W, max(1, int(top) - 4))))
        if seam > 0.01:
            fails.append(f"shot {i}: the paper above the band is not clean at y {top:.0f} "
                         f"(ink {seam:.4f}) - the band moved off its planned place")
        # 4. the words are really in the box the plan promises - and they are WORDS, not ink. The old test
        # measured edge energy inside the box, which a full-bleed shot passes on its own art (0.035 against a
        # 0.02 bar, with no caption on screen at all), so it printed as a check and was not one. Compare
        # against a mask rendered from the same ASS instead, exactly as picture_gate does: a pixel the mask
        # says is a glyph has to be dark in the render. No second render, and nothing the art can satisfy.
        ti = None
        if i < len(lines):
            hero = lines[i][2].strip()
            rest = lines[i][3].strip() if len(lines[i]) > 3 else ""
            z = zones[i]
            hs, rs = vf.sizes(z, hero, rest)
            r = vf.rect(z, hero, rest, hs, rs)
            ti = vf.edge_frac(im.crop((int(r[0]), int(r[1]), int(r[2]), int(r[3]))))
            if mask is None:
                ti = None
                # Say which it is: an empty track and a track that will not render are different problems, and
                # "would not render" reads like a tool error when the real answer is "there are no words".
                _no_dialogue = not any(ln.startswith("Dialogue:") for ln in
                                       open(_ass, encoding="utf-8", errors="ignore")) if os.path.exists(_ass) else True
                fails.append(f"shot {i}: the ASS track carries no dialogue, so there are no words to check"
                             if _no_dialogue else
                             f"shot {i}: the ASS mask would not render, so the words cannot be checked")
            else:
                im_i = min(mask.shape[0] - 1, max(0, int(round(_t * fps_))))
                # 0.5, not 0.75: the mask's lighter pixels are the PAPER-COLOURED halo the vertical captions
                # carry for in-band lines, and a halo cannot be dark by design - counting it read a correct
                # render at 0.34 on the two haloed shots. The core strokes read 0.84-1.00 there, and an absent
                # caption still reads 0 because the mask draws nothing at all.
                mk = mask[im_i] < 0.5
                if not mk.any():
                    ti = None
                    fails.append(f"shot {i}: the ASS draws no glyphs at {_t:.2f}s - the caption is missing")
                else:
                    small = np.asarray(im.convert("L").resize((mask.shape[2], mask.shape[1])),
                                       dtype=np.float32) / 255.0
                    share = float((small[mk] < 0.45).mean())
                    ti = share
                    if share < 0.55:
                        fails.append(f"shot {i}: {share * 100:.0f}% of the glyph pixels the ASS draws are "
                                     f"dark in the render (needs 55%) - the words are missing or drawn "
                                     f"somewhere else")
        rows.append(dict(shot=i, zone=zones[i] if i < len(zones) else None,
                         band_ink=None if native else round(bi, 3),
                         panel_ink=None if native else round(pi, 3),
                         ratio=None if native else round(ratio, 2),
                         text_ink=None if ti is None else round(ti, 3),
                         text_note=("no glyphs to measure" if ti is None else None)))
    return fails, warns, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--video", default="")
    ap.add_argument("--max-ink", type=float, default=vf.INBAND_MAX_INK)
    ap.add_argument("--rot-max", type=float, default=0.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.video:
        fails, warns, rows = check_video(a.plan, a.video, a.lyrics)
        head = f"vertical gate (render) {a.video}"
    else:
        fails, warns, rows = check_plan(a.plan, a.lyrics, a.max_ink, a.rot_max)
        head = f"vertical gate (plan) {a.plan}"
    if a.json:
        print(json.dumps(dict(rows=rows, fails=fails, warns=warns)))
    else:
        print(vf.describe())
        print("")
        for r in rows:
            if "band_ink" in r and r["band_ink"] is not None:
                # A number beside a judgment it did not make is the defect this whole thread is about: when
                # the text check had nothing to measure, the row says so instead of printing edge energy.
                _t_ = r["text_note"] or r["text_ink"]
                extra = f"band {r['band_ink']:.3f} panel {r['panel_ink']:.3f} x{r['ratio']:.2f}  text {_t_}"
            elif "band_ink" in r:
                # a native shot: full-bleed, no band and no seam to score. It is still in the table, because a
                # shot the gate did not check must be visible as such rather than absent.
                _t_ = r["text_note"] or r["text_ink"]
                extra = f"full-bleed (no band)  text {_t_}"
            elif r.get("ink") is not None:
                extra = f"ink {r['ink']:.2f}  face {(r.get('face') or 0)*100:.0f}%  box {r['box']}"
            elif r.get("box"):
                extra = f"box {r['box']}"
            else:
                extra = ""
            print(f"shot {r['shot']:2d}  zone {str(r['zone']):4s}  {extra:44s}  {r.get('verdict', '')}")
        print("")
        print(head)
    for w in warns:
        print(" warn:", w)
    if fails:
        print("GATE: FAIL")
        for f in fails:
            print(" -", f)
        sys.exit(1)
    print("GATE: PASS")


if __name__ == "__main__":
    main()
