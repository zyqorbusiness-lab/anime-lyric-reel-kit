#!/usr/bin/env python3
"""Check the rendered reel against the panels and the words it claims to show.

usage: picture_gate.py reel.mp4 --plan plan.json [--ass lyrics.ass] [--json]

qc.py reads the plan and the mix; it never looks at the pixels. So a flat colour, a frozen frame or
the same panel sixteen times all pass it. This gate looks at the picture:

  panel   for each shot, the frame at its midpoint must look like ITS panel, and more like its own
          panel than any other panel in the plan. A blank frame, a wrong panel and a repeated panel
          all fail here. Features are edge energy, not brightness: a flat fill has no edges, and
          this style's paper, pale hair and white shirts are all the same brightness.
  text    for each lyric line, the box the ASS puts it in must actually contain glyph-dark pixels.
          Independent of the ASS's own claim that it drew something.
  motion  frame-to-frame change inside a shot: REPORTED, never gated. Grain reads as motion and a
          quiet animation reads as none, so this number cannot tell them apart; it is a diagnostic.

Exit 1 when a shot's picture is not the panel it claims, or when most lines have no text pixels.
"""
import argparse, json, os, re, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageFilter

W, H = 320, 180

def duration(video):
    o = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","json",video],
                       capture_output=True, text=True).stdout
    return float(json.loads(o)["format"]["duration"])

class Frames:
    """The whole reel decoded once, small: 16 s at 30 fps is a 20 MB array, one ffmpeg call."""
    def __init__(self, video, fps=30):
        self.fps = fps
        o = subprocess.run(["ffmpeg","-v","error","-i",video,"-vf",f"scale={W}:{H}",
                            "-f","rawvideo","-pix_fmt","rgb24","-"], capture_output=True)
        a = np.frombuffer(o.stdout, dtype=np.uint8)
        n = a.size // (W*H*3)
        self.n = n
        self.a = (a[:n*W*H*3].reshape(n, H, W, 3).astype(np.float32) / 255.0) if n else None
        self.dur = n / fps if n else 0.0

    def at(self, t):
        if not self.n:
            raise SystemExit("could not decode any frame from the reel")
        i = min(self.n-1, max(0, int(round(t*self.fps))))
        return self.a[i]

def grab(frames, t):
    return frames.at(t)


def caption_box(mask, t, fps, pad=0.01):
    """Normalized box of the drawn glyphs at time t, read from the ASS mask the renderer itself obeys."""
    if mask is None:
        return None
    im = int(min(mask.shape[0] - 1, max(0, round(t * fps))))
    m = mask[im] < 0.75
    if not m.any():
        return None
    ys, xs = m.nonzero()
    H, W = m.shape
    return (max(0.0, xs.min() / W - pad), min(1.0, (xs.max() + 1) / W + pad),
            max(0.0, ys.min() / H - pad), min(1.0, (ys.max() + 1) / H + pad))

def edges(img):
    """Edge energy, blurred: the subject mask this style is made of. Flat fill -> nothing."""
    g = np.asarray(Image.fromarray((img*255).astype(np.uint8)).convert("L")
                   .filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    gx = np.zeros_like(g); gy = np.zeros_like(g)
    gx[:,1:-1] = np.abs(g[:,2:] - g[:,:-2]) * 0.5
    gy[1:-1,:] = np.abs(g[2:,:] - g[:-2,:]) * 0.5
    mag = np.hypot(gx, gy)
    m = Image.fromarray(np.clip(mag*255*3, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))
    return np.asarray(m, dtype=np.float32) / 255.0

def panel_frame(path, zoom=1.08):
    im = Image.open(path).convert("RGB")
    if zoom > 1.001:
        w0, h0 = im.size
        cw, ch = int(w0/zoom), int(h0/zoom)
        im = im.crop(((w0-cw)//2, (h0-ch)//2, (w0+cw)//2, (h0+ch)//2))
    return np.asarray(im.resize((W, H)), dtype=np.float32) / 255.0

def ink_box(arr, q=0.10, pad=0.04):
    """Where a panel's ink is, and how much of it there is: (bbox in normalised coords, ink share).

    A sparse panel - two small figures on flat paper - is where one edge comparison has least to work with,
    because most of the frame is paper and the grade and grain decide the score. The share says whether a
    shot needs the second sample.
    """
    g = arr.mean(axis=2) if arr.ndim == 3 else arr
    thr = np.quantile(g, q)
    m = g <= thr
    if not m.any():
        return (0.0, 1.0, 0.0, 1.0), 0.0
    H, W = g.shape
    ys, xs = np.nonzero(m)
    return ((max(0.0, xs.min() / W - pad), min(1.0, (xs.max() + 1) / W + pad),
             max(0.0, ys.min() / H - pad), min(1.0, (ys.max() + 1) / H + pad)), float(m.mean()))


def ncc(a, b):
    a = a.ravel() - a.mean(); b = b.ravel() - b.mean()
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    return float(a.dot(b) / (na*nb)) if na > 1e-6 and nb > 1e-6 else 0.0

def ass_res(path):
    rx, ry = 1280, 720
    for ln in open(path, encoding="utf-8", errors="ignore"):
        if ln.startswith("PlayResX:"): rx = int(ln.split(":")[1])
        elif ln.startswith("PlayResY:"): ry = int(ln.split(":")[1])
    return rx, ry

def ass_boxes(path):
    """(start, end, x, y, an, text) for every Hero line: where the words claim to be."""
    out = []
    for ln in open(path, encoding="utf-8", errors="ignore"):
        if not ln.startswith("Dialogue:"):
            continue
        p = ln.split(",", 9)
        if len(p) < 10:            # a Dialogue line whose text field is empty has no 10th field
            continue
        body = p[9]
        m = re.search(r"\\an(\d)", body); pos = re.search(r"\\pos\((-?\d+),(-?\d+)\)", body)
        if not (m and pos):
            continue
        hh, mm, ss = p[1].strip().split(":")
        st = int(hh)*3600 + int(mm)*60 + float(ss)
        hh, mm, ss = p[2].strip().split(":")
        en = int(hh)*3600 + int(mm)*60 + float(ss)
        text = body[body.rindex("}")+1:].strip() if "}" in body else body.strip()
        out.append((st, en, int(pos.group(1)), int(pos.group(2)), int(m.group(1)), text))
    return out

def text_box(x, y, an, text, w, h, size=128):
    size = size * (w / 1280.0)
    bw = max(24, len(text) * size * 0.52)
    bh = size * 1.1
    if an in (3, 6, 9):   x0, x1 = x - bw, x
    elif an in (1, 4, 7): x0, x1 = x, x + bw
    else:                 x0, x1 = x - bw/2, x + bw/2
    if an in (1, 2, 3):   y0, y1 = y - bh, y
    else:                 y0, y1 = y, y + bh
    return (max(0.0, x0/w), min(1.0, x1/w), max(0.0, y0/h), min(1.0, y1/h))

def text_mask(ass, plan, dur, fontsdir=""):
    """Render the SAME ASS to a small mask, so the gate uses the drawn geometry, not an estimate.

    White canvas, the real ASS, the real fonts, the real canvas size. Every pixel the subtitles darken
    is a pixel where a glyph must exist in the render. This is why the gate cannot drift from the
    typography: there is only one source of truth for where the words are, and this reads it.
    """
    w, h = int(plan.get("w", 1280)), int(plan.get("h", 720))
    fd = fontsdir or plan.get("fontsdir") or "assets/fonts"
    vf = f"ass={ass}:fontsdir={fd},scale={W}:{H},format=gray"
    o = subprocess.run(["ffmpeg","-v","error","-f","lavfi",
                        "-i",f"color=c=white:s={w}x{h}:r={int(plan.get('fps',30))}",
                        "-t",f"{dur:.3f}","-vf",vf,"-f","rawvideo","-"],
                       capture_output=True)
    a = np.frombuffer(o.stdout, dtype=np.uint8)
    n = a.size // (W*H)
    if n == 0:
        return None
    return (a[:n*W*H].reshape(n, H, W).astype(np.float32)/255.0)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--plan", required=True)
    ap.add_argument("--ass", default=""); ap.add_argument("--json", action="store_true")
    ap.add_argument("--min-match", type=float, default=0.35, help="NCC the frame needs with its own panel")
    ap.add_argument("--margin", type=float, default=0.05,
                    help="how much better another panel may match before the frame is the wrong one")
    ap.add_argument("--min-text", type=float, default=0.55,
                    help="share of the ASS mask's glyph pixels that must be dark in the render")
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

    w, h = int(plan.get("w",1280)), int(plan.get("h",720))
    dur = duration(a.video)
    frames = Frames(a.video)
    fails, notes, rows = [], [], []
    shots = plan["shots"]
    # How many DIFFERENT panels does the plan name? A plan that names one panel for every shot renders one
    # picture for the whole reel and every per-shot check passes, because each shot really does show the
    # panel it declared. That is a lie about the edit, and it is invisible to a comparison done shot by shot.
    _distinct = len({s.get("image") for s in shots if s.get("image")})
    if _distinct == 1 and len(shots) > 1:
        fails.append(f"the plan names one repeated panel for all {len(shots)} shots: a reel of one picture is "
                     f"not an edit")
    elif _distinct < len(shots):
        notes.append(f"{len(shots) - _distinct} shot(s) repeat a panel another shot already uses "
                     f"({_distinct} distinct over {len(shots)} shots)")
    feats, ink_share = [], []
    for i, s in enumerate(shots):
        img = s["image"]
        if not os.path.exists(img):
            fails.append(f"shot {i}: panel missing: {img}")
            feats.append(None); ink_share.append(1.0); continue
        # The frame is sampled at 80% of the shot, and a ramp move has reached 80% of its zoom there - not
        # all of it. Building the reference at full zoom compares a 1.056x crop against a 1.07x one, which on
        # a sparse panel (two small figures on flat paper) drops the match under any sane threshold. Keep both
        # crops and let the better one speak: a wrong panel matches neither.
        _z = float(s.get("zoom", 0.08))
        _pf = panel_frame(img, 1.0 + _z)
        _refs = [edges(_pf), edges(panel_frame(img, 1.0 + _z * 0.8))]
        feats.append(_refs)
        ink_share.append(ink_box(_pf)[1])
    _mask = None
    if a.ass and os.path.exists(a.ass):
        try:
            _mask = text_mask(a.ass, plan, dur)
        except Exception:
            _mask = None
    _fps = int(plan.get("fps", 30))
    t = 0.0
    motion = []
    def score_at(i, when, ref):
        """(own, [(other_j, ncc)]) for shot i's frame at `when`, glyphs masked out of both sides."""
        ef = edges(grab(frames, when))
        # The panel match is about the PICTURE. Mask the drawn glyphs out of both sides: on a panel whose top
        # is bare paper a big hero line carries more edge energy than the art does, which dragged an honest
        # frame to 0.14. Masking also stops the words from making a wrong panel look right.
        cb = caption_box(_mask, when, _fps) if _mask is not None else None
        refs = list(ref) if ref is not None else []
        if cb is not None and refs:
            x0, x1, y0, y1 = cb
            Hh, Ww = ef.shape
            ef = ef.copy()
            ef[int(y0 * Hh):int(y1 * Hh), int(x0 * Ww):int(x1 * Ww)] = 0.0
            refs = [r.copy() for r in refs]
            for r in refs:
                r[int(y0 * Hh):int(y1 * Hh), int(x0 * Ww):int(x1 * Ww)] = 0.0
        own = max(ncc(ef, r) for r in refs) if refs else 0.0
        others = []
        for j in range(len(shots)):
            if j == i or feats[j] is None:
                continue
            rjs = list(feats[j])
            if cb is not None:
                x0, x1, y0, y1 = cb
                Hh, Ww = ef.shape
                rjs = [r.copy() for r in rjs]
                for r in rjs:
                    r[int(y0 * Hh):int(y1 * Hh), int(x0 * Ww):int(x1 * Ww)] = 0.0
            others.append((j, max(ncc(ef, r) for r in rjs)))
        return own, others

    for i, s in enumerate(shots):
        # Two samples, and the better one decides. 80% of the shot is past a ramp move's zoom, but on a sparse
        # panel the grade and the grain have had the whole shot to drift, and the caption has had time to
        # cover what little ink there is - at the shot's start the frame is closest to the panel it came from.
        # Measured on example-02 shot 9: 0.396 against its own panel at the start, 0.136 at 80%, while its
        # near-duplicate neighbour scores 0.231 at the start. One sample cannot see that; two can.
        dur_s = float(s["dur"])
        # Two samples only where the panel is sparse enough for one sample to be dominated by the grade: on a
        # panel with plenty of ink the 80% sample is the better one, and adding the start sample there only
        # lets near-identical panels borrow each other's score.
        samples = (t + 0.02, t + dur_s * 0.8) if ink_share[i] < 0.12 else (t + dur_s * 0.8,)
        cands = []
        for when in samples:
            own_s, others_s = score_at(i, when, feats[i])
            cands.append((own_s, when, others_s))
        # The sample that decides is the one where the evidence is most decisive, not the one with the
        # highest own score: on a fixture whose panels are near-identical the start sample lifts the wrong
        # panel as much as the right one, and on a sparse panel it lifts the right one clear.
        own, mid, others = max(cands, key=lambda c: c[0] - max([o[1] for o in c[2]] or [-1.0]))
        best_j, best = max(others, key=lambda x: x[1]) if others else (-1, -1.0)
        # Panels of the same two characters legitimately score alike, so the test is asymmetric:
        # the frame must match its own panel well enough, and no other panel may beat that by a
        # margin. Requiring the own panel to win by a margin would reject honest reels.
        ok = own >= a.min_match and best <= own + a.margin
        rows.append(dict(shot=i, t=round(mid,2), match=round(own,3), best_other=round(best,3),
                         best_other_shot=best_j, ok=ok))
        if not ok:
            if own < a.min_match:
                fails.append(f"shot {i} at {mid:.2f}s does not show its panel (match {own:.2f} < "
                             f"{a.min_match}): a blank or unrelated frame")
            else:
                fails.append(f"shot {i} at {mid:.2f}s matches panel {best_j} ({best:.2f}) better than "
                             f"its own ({own:.2f}) - the wrong or a repeated panel")
        # motion: diagnostic only, grain and quiet animation are not separable here
        try:
            m1 = np.abs(grab(frames, t + 0.1) - grab(frames, t + max(0.12, float(s["dur"]) - 0.1))).mean()
            motion.append(round(float(m1), 4))
        except Exception:
            motion.append(None)
        t += float(s["dur"])
    good = sum(1 for r in rows if r["ok"])
    notes.append(f"panel match: {good} of {len(rows)} shots show their own panel "
                 f"(min {min((r['match'] for r in rows), default=0):.2f})")
    if motion:
        mv = [x for x in motion if x is not None]
        notes.append(f"frame change per shot (diagnostic, not gated - grain reads as motion and a "
                     f"quiet animation reads as none): min {min(mv):.4f}, median "
                     f"{sorted(mv)[len(mv)//2]:.4f}, max {max(mv):.4f}")
    # ---- text pixels: compare the render against a mask rendered from the SAME ASS ----
    ass = a.ass or plan.get("ass", "")
    trows = []
    if ass and os.path.exists(ass):
        mask = text_mask(ass, plan, dur)
        boxes = ass_boxes(ass)
        if mask is None:
            notes.append("text pixels: skipped, the ASS mask would not render")
        else:
            fps = int(plan.get("fps", 30))
            for (st, en, x, y, an, text) in boxes:
                if not text:
                    # a positioned line with no words is a missing caption, not an absent one
                    trows.append(dict(start=round(st,2), text="(no text)", dark=0.0, ok=False))
                    continue
                mid = min(dur-0.02, (st+en)/2)
                im = min(mask.shape[0]-1, max(0, int(mid*fps)))
                mk = mask[im] < 0.75                          # glyphs in the mask, at the same instant
                if not mk.any():
                    trows.append(dict(start=round(st,2), text=text[:24], dark=0.0, ok=False))
                    continue
                fr = grab(frames, mid)
                dark_frame = fr.mean(axis=2) < 0.45
                share = float(dark_frame[mk].mean())
                trows.append(dict(start=round(st,2), text=text[:24], dark=round(share,3),
                                  ok=share >= a.min_text))
            hon = sum(1 for r in trows if r["ok"])
            notes.append(f"text pixels: {hon} of {len(trows)} lyric lines are dark where the ASS mask "
                         f"puts glyphs (needs {a.min_text:.0%})")
            bad = [r for r in trows if not r["ok"]]
            if not trows:
                fails.append("the ASS track carries no caption text at all - a blank-caption build "
                             "cannot pass this gate")
            if trows and len(bad) > max(1, int(0.2*len(trows))):
                fails.append(f"{len(bad)} of {len(trows)} lyric lines are missing where the ASS mask puts "
                             f"them (first: {bad[0]['text']!r} at {bad[0]['start']}s)")
    else:
        # A plan that declares no ASS cannot prove its words were drawn. Skipping was a hole: the gate
        # printed PASS on a reel whose captions it never looked at.
        if plan.get("fixture"):
            notes.append("text pixels: skipped, the plan is marked a fixture")
        else:
            fails.append("the plan declares no ASS track, so the words on screen cannot be checked")
    out = dict(rows=rows, text=trows, motion=motion, fails=fails)
    if a.json:
        print(json.dumps(out, indent=1))
    else:
        print("\n".join(notes))
        if fails:
            print("PICTURE GATE: FAIL"); [print(" -", f) for f in fails]; sys.exit(1)
        print("PICTURE GATE: PASS")
if __name__ == "__main__":
    main()
