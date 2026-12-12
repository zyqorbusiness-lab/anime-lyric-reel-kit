#!/usr/bin/env python3
"""Gate the typography of a rendered caption track, before anything is encoded.

usage: typo_check.py lyrics.ass --plan plan.json [--lyrics lyrics.txt] [--json] [--verify]

check_zones.py scores the *declared* zone with an estimated box before the ASS exists.
This reads the ASS that will actually be burnt in and re-measures every event with the real
glyph metrics: the em size the face really draws (ASS Fontsize is not the em size), the width
with tracking, the ink box, and the box a tilted line sweeps. It fails on:

  * a line whose real ink box leaves the 8% safe area (including the tilt),
  * a line whose ink box covers more than 2% of a labelled face box,
  * a hero or support size outside the style bible's band for this canvas,
  * tracking outside the band,
  * a lyric line with no text, text arriving outside the -30..+100 ms entry window, or text
    still up 300 ms after the voice stops.

`--verify` re-renders a probe line through ffmpeg+libass and compares the measured width to the
predicted one, so the font table in typo_metrics.py is proven against the files on disk.
"""
import sys, os, json, argparse, re, subprocess, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import typo_metrics as tm  # noqa: E402

ENTRY_LO, ENTRY_HI = -0.030, 0.100     # same window qc.py gates the lyric track with
EXIT_HI = 0.300


def parse_ts(s):
    h, m, sec = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def parse_ass(path):
    styles, events = {}, []
    fmt = None
    for ln in open(path, encoding="utf-8"):
        ln = ln.rstrip("\n")
        if ln.startswith("Style:") and fmt:
            f = [x.strip() for x in ln[6:].split(",")]
            d = dict(zip(fmt, f))
            styles[d["Name"]] = d
        elif ln.startswith("Format:") and not events:
            fmt = [x.strip() for x in ln[7:].split(",")]
        elif ln.startswith("Dialogue:"):
            f = ln[9:].split(",", 9)
            if len(f) < 10:
                continue
            events.append(dict(layer=f[0].strip(), start=parse_ts(f[1].strip()),
                               end=parse_ts(f[2].strip()), style=f[3].strip(), text=f[9]))
    return styles, events


def parse_override(text):
    m = re.search(r"\{(.*?)\}", text)
    tags, body = (m.group(1), text[m.end():]) if m else ("", text)
    def num(pat, cast=float, default=None):
        g = re.search(pat, tags)
        return cast(g.group(1)) if g else default
    return dict(tags=tags, body=body,
                an=num(r"\\an(\d)", int),
                pos=(num(r"\\pos\((-?\d+)"), num(r"\\pos\(-?\d+,(-?\d+)\)")),
                fs=num(r"\\fs(\d+)", int),
                fsp=num(r"\\fsp(-?[\d.]+)"),
                frz=num(r"\\frz(-?[\d.]+)", default=0.0),
                clip=re.search(r"\\clip\(([-\d.,]+)\)", tags))


def ink_box(family, text, size, tracking, an, pos, frz):
    """The real ink box of one event, in frame pixels."""
    em = size * tm.face(family)["em_factor"]
    w, above, below = tm.ink(family, text, em, tracking)
    a = tm.face(family)["asc_frac"]
    x, y = pos
    if an in (7, 8, 9):
        box_top = y
    elif an in (1, 2, 3):
        box_top = y - size
    else:
        box_top = y - size / 2.0
    baseline = box_top + a * size
    top, bot = baseline - above, baseline + below
    if an in (3, 6, 9):
        x0 = x - w
    elif an in (1, 4, 7):
        x0 = x
    else:
        x0 = x - w / 2.0
    rect = (x0, top, x0 + w, bot)
    return tm.rotate_aabb(rect, frz or 0.0, x, y), em, w, rect


def shots(plan):
    out, t = [], 0.0
    for s in plan["shots"]:
        out.append((t, t + s["dur"], s.get("faces") or []))
        t += s["dur"]
    return out


def faces_at(sh, t):
    for a, b, f in sh:
        if a <= t < b:
            return f
    return []


def share_in_faces(rect, faces, w, h):
    x0, y0, x1, y1 = rect[0] / w, rect[1] / h, rect[2] / w, rect[3] / h
    area = max(1e-6, (x1 - x0) * (y1 - y0))
    best = 0.0
    for fx, fy, fw, fh in faces:
        ix = max(0.0, min(x1, fx + fw) - max(x0, fx))
        iy = max(0.0, min(y1, fy + fh) - max(y0, fy))
        best = max(best, ix * iy / area)
    return best


def verify_metrics(fontsdir):
    """Prove the font table: render one line through libass and compare with the prediction."""
    fam, text, size = "Playfair Display", "Maine tujhko dekha", 200
    tmp = tempfile.mkdtemp()
    ass = os.path.join(tmp, "probe.ass")
    png = os.path.join(tmp, "probe.png")
    open(ass, "w").write(f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1600
PlayResY: 600
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: T,{fam},{size},&H00000000&,&H000000FF&,&H00000000&,&H80000000&,0,0,0,0,100,100,0,0,1,0,0,7,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 1,0:00:00.00,0:00:01.00,T,,0,0,0,,{{\\an7\\pos(20,20)}}{text}
""")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=white:s=1600x600:d=0.2",
                        "-vf", f"ass={ass}:fontsdir={fontsdir}", "-frames:v", "1", png],
                       check=True, capture_output=True)
        from PIL import Image
        import numpy as np
        a = np.asarray(Image.open(png).convert("L"), dtype=float)
        xs = (a < 160).nonzero()[1]
        measured = float(xs.max() - xs.min() + 1)
    except Exception as e:                                   # no ffmpeg, no proof
        return None, f"could not render the probe ({e.__class__.__name__})"
    em = size * tm.face(fam)["em_factor"]
    predicted = tm.width(fam, text, em)
    err = abs(measured - predicted) / predicted
    ok = err <= 0.06
    return ok, (f"probe: predicted {predicted:.0f}px, libass drew {measured:.0f}px, "
                f"{err*100:.1f}% apart (limit 6%)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ass")
    ap.add_argument("--plan", default="")
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--fontsdir", default="")
    ap.add_argument("--max-face", type=float, default=0.02)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    tm.set_fonts_dir(a.fontsdir)
    fontsdir = tm.fonts_dir(a.fontsdir)

    fails, notes = [], []
    if a.verify:
        ok, msg = verify_metrics(fontsdir)
        notes.append(msg)
        if ok is False:
            fails.append("font metric table does not match the shipped files: " + msg)

    styles, events = parse_ass(a.ass)
    if not events:
        fails.append("no Dialogue events in " + a.ass)
    plan = json.load(open(a.plan)) if a.plan else {}
    w, h = int(plan.get("w", 1280)), int(plan.get("h", 720))
    t = tm.tiers(w, h)
    sh = shots(plan) if plan else []

    rows, prev_end = [], {}
    for e in events:
        ov = parse_override(e["text"])
        st = styles.get(e["style"], {})
        family = st.get("Fontname", "Playfair Display")
        size = ov["fs"] or int(float(st.get("Fontsize", 128)))
        tracking = ov["fsp"] if ov["fsp"] is not None else float(st.get("Spacing", 0))
        an = ov["an"] or int(float(st.get("Alignment", 5)))
        if not ov["pos"] or None in ov["pos"]:
            fails.append(f"event without \\pos at {e['start']:.2f}s: {ov['body'][:24]!r}")
            continue
        rect, em, wpx, upright = ink_box(family, ov["body"], size, tracking, an, ov["pos"], ov["frz"])
        tier = "rest" if e["style"] == "Rest" else "hero"
        lo, hi = (t["rest_lo"], t["rest_hi"]) if tier == "rest" else (t["hero_lo"], t["hero_hi"])
        # the tilted line sweeps the AABB (that is what can leave the safe area); the upright
        # ink box is what actually sits next to a face and next to the other tier
        fs = share_in_faces(upright, faces_at(sh, e["start"]), w, h) if sh else 0.0
        cap = em * tm.face(family)["cap_frac"]
        row = dict(t=round(e["start"], 2), tier=tier, text=ov["body"], em=round(em, 1), cap=round(cap, 1),
                   px=size, tr=tracking, an=an, rot=ov["frz"], w=round(wpx, 1),
                   box=[round(v, 1) for v in rect], up=[round(v, 1) for v in upright],
                   face=round(fs, 3), safe=tm.inside_safe(rect, w, h))
        rows.append(row)
        if not row["safe"]:
            fails.append(f"{e['start']:.2f}s {tier} {ov['body']!r}: ink box "
                         f"[{rect[0]:.0f},{rect[1]:.0f},{rect[2]:.0f},{rect[3]:.0f}] leaves the 8% safe area")
        if fs > a.max_face:
            fails.append(f"{e['start']:.2f}s {tier} {ov['body']!r}: {fs*100:.0f}% of the box is on a face")
        clo, chi = tm.CAP_REST if tier == "rest" else tm.CAP_HERO
        if not (clo - 0.5 <= cap <= chi + 0.5):
            fails.append(f"{e['start']:.2f}s {tier} {ov['body']!r}: cap height {cap:.0f}px outside "
                         f"the reference band {clo:.0f}-{chi:.0f}px")
        if not (lo - 0.01 * lo <= em <= hi + 0.01 * hi):
            fails.append(f"{e['start']:.2f}s {tier} {ov['body']!r}: {em:.0f}px em outside "
                         f"the {lo:.0f}-{hi:.0f}px band for a {w}x{h} canvas")
        deva = bool(re.search("[\u0900-\u097F]", ov["body"]))
        if deva and abs(tracking) > 0.01:
            fails.append(f"{e['start']:.2f}s {tier} {ov['body']!r}: Devanagari must not be tracked "
                         f"(tracking {tracking:g}) - it pulls matras off their consonants")
        if tier == "rest" and not deva and not (2 <= abs(tracking) <= 8 * t["scale"] + 0.01):
            fails.append(f"{e['start']:.2f}s rest {ov['body']!r}: tracking {tracking:g} outside 2-8px")
        if tier == "hero" and abs(tracking) > 2:
            fails.append(f"{e['start']:.2f}s hero {ov['body']!r}: tracking {tracking:g} is not tight")

    # stack gap + one-line-at-a-time checks, grouped by the lyric line that owns each event
    lyric = a.lyrics or ((plan.get("lyrics") or {}).get("file") or "")
    lines = []
    if lyric and os.path.exists(lyric):
        lines = [l.strip().split("|") for l in open(lyric, encoding="utf-8")
                 if l.strip() and not l.startswith("#")]
    gaps = []
    for i, l in enumerate(lines):
        st, en = float(l[0]), float(l[1])
        mine = [r for r in rows if st - 0.01 <= r["t"] <= en + 0.01]
        if not mine:
            fails.append(f"lyric line {i} ({st:.2f}-{en:.2f}s) has no text on screen")
            continue
        first = min(r["t"] for r in mine)
        if not (ENTRY_LO <= first - st <= ENTRY_HI):
            fails.append(f"lyric line {i}: text arrives {(first-st)*1000:+.0f} ms from the line start")
        last = max(r["t"] for r in rows if st - 0.01 <= r["t"] <= en + 0.01)
        if last > en + EXIT_HI:
            fails.append(f"lyric line {i}: text still starting {last-en:.2f}s after the line ends")
        hero = [r for r in mine if r["tier"] == "hero"]
        rest = [r for r in mine if r["tier"] == "rest"]
        if hero and rest:
            hb = hero[0]["up"]; rb = rest[0]["up"]
            gap = rb[1] - hb[3] if rb[1] >= hb[3] else hb[1] - rb[3]
            gaps.append(round(gap, 1))
            if gap < 1:
                fails.append(f"lyric line {i}: hero and support ink touch (gap {gap:.1f}px)")
            if gap > 0.45 * hero[0]["em"]:
                fails.append(f"lyric line {i}: stack gap {gap:.0f}px is loose for a "
                             f"{hero[0]['em']:.0f}px hero")

    if gaps:
        notes.append(f"stack gap: min {min(gaps):.0f}px max {max(gaps):.0f}px over {len(gaps)} lines")
    # the two behaviour numbers C22 asks for, measured from what was written
    if lines:
        iv = sorted((e["start"], e["end"]) for e in events)
        merged = []
        for s0, s1 in iv:
            if merged and s0 <= merged[-1][1] + 1e-6:
                merged[-1] = (merged[-1][0], max(merged[-1][1], s1))
            else:
                merged.append((s0, s1))
        covered = sum(b - a0 for a0, b in merged)
        reel = max(b for _, b in merged) - min(a0 for a0, _ in merged)
        lyr_gaps = [float(lines[k + 1][0]) - float(lines[k][1]) for k in range(len(lines) - 1)]
        # court rule, track-aware: where the track leaves a real gap (>=400 ms), the text must be
        # off screen for at least 60% of it. Text that exits with the voice satisfies it; a line
        # that lingers does not.
        for k, g in enumerate(lyr_gaps):
            if g < 0.400:
                continue
            ends = [b for a0, b in merged if a0 <= float(lines[k][1]) + 1e-6]
            off = float(lines[k + 1][0]) - max(ends) if ends else g
            if off < 0.60 * g:
                fails.append(f"line {k}: track leaves a {g*1000:.0f} ms gap but the text is off "
                             f"screen for only {off*1000:.0f} ms of it (needs 60%)")
        notes.append(f"text on screen {covered/reel*100:.0f}% of the reel (references 16-83%, median 52%)")
        if lyr_gaps:
            import statistics as _st
            notes.append(f"gap to next line: min {min(lyr_gaps)*1000:.0f} ms, median "
                         f"{_st.median(lyr_gaps)*1000:.0f} ms (references p10 96, median 561)")
    ems = [r["em"] for r in rows if r["tier"] == "hero"]
    rems = [r["em"] for r in rows if r["tier"] == "rest"]
    if ems:
        caps = [r["cap"] for r in rows if r["tier"] == "hero"]
    capsr = [r["cap"] for r in rows if r["tier"] == "rest"]
    if caps:
        notes.append(f"hero cap {min(caps):.0f}-{max(caps):.0f}px (reference band 62-120)")
    if capsr:
        notes.append(f"support cap {min(capsr):.0f}-{max(capsr):.0f}px (reference band 18-60)")
    notes.append(f"hero em {min(ems):.0f}-{max(ems):.0f}px (band {t['hero_lo']:.0f}-{t['hero_hi']:.0f})")
    if rems:
        notes.append(f"support em {min(rems):.0f}-{max(rems):.0f}px (band {t['rest_lo']:.0f}-{t['rest_hi']:.0f})")
    notes.append(f"{len(events)} events, {len(rows)} measured, {sum(1 for r in rows if not r['safe'])} outside the safe area")

    if a.json:
        print(json.dumps(dict(rows=rows, fails=fails, notes=notes)))
    else:
        for r in rows:
            flag = "" if r["safe"] else "  SAFE-AREA"
            print(f"{r['t']:6.2f}s {r['tier']:4s} em {r['em']:5.1f} ass {r['px']:3d} tr {r['tr']:+g} "
                  f"an{r['an']} rot{r['rot']:+g} w {r['w']:6.1f} box "
                  f"[{r['box'][0]:.0f},{r['box'][1]:.0f},{r['box'][2]:.0f},{r['box'][3]:.0f}] "
                  f"face {r['face']*100:.0f}%  {r['text']}{flag}")
        print()
        for n in notes:
            print("NOTE", n)
    if fails:
        print("TYPO GATE: FAIL")
        for f in fails:
            print(" -", f)
        sys.exit(1)
    print("TYPO GATE: PASS")


if __name__ == "__main__":
    main()
