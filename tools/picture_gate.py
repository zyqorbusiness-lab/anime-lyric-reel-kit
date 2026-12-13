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


def z_at(move, zmax, amt, frames, n):
    """The zoom assemble.py has applied at frame n of the shot. Same expressions, same rounding.

    The reference has to be rendered through the shot's own move: a `slam` starts at 2.4x the zoom and settles,
    and a 2.4x crop upscaled to the canvas is soft. Comparing that frame against a sharp panel scores the
    camera's own softness as a mismatch - which is exactly what happened to example-05's shot 7.
    """
    n = max(0, int(n))
    if move == "pan_l":
        return 1.06
    if move == "none":
        return 1.0
    if move == "slam":
        return 1.0 + amt * 2.4 * (4 - n) / 4 if n < 4 else min(zmax, 1.0 + amt)
    if move == "out":
        return max(1.0, zmax - amt * n / float(frames or 1))
    return min(zmax, 1.0 + amt * n / float(frames or 1))       # drift, in, push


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

def verdict_of(own, best, min_match, margin, unreadable, own_name="this shot's panel", rival_name="another panel"):
    """(state, why) for one comparison. Three failing states, because they are not the same claim.

    blank       the frame does not look like the panel it names at all
    wrong       another panel is clearly the better match
    unreadable  own and the best rival are both weak and within the margin: the measurement cannot separate
                them, so the gate refuses to decide instead of passing a coin flip. The court's sweep is
                why this state exists: example-05 shot 18 declared as p5_apart printed PASS at 0.367
                against its own 0.342, and no higher bar separates that from an honest frame at 0.49.
    ok          the frame is its panel and no other panel comes within the margin
    """
    if own < min_match:
        # Name the rival even here: a frame that is a clean picture of the WRONG panel scores low against its
        # own and used to be reported as "blank", which is a different and less useful claim than "this is
        # panel X". The reader has to be able to tell a blank frame from a wrong one.
        rival = (f"; the best match in the pool is {rival_name} at {best:.2f}" if best >= min_match else
                 " and nothing in the pool matches it")
        return "blank", (f"does not show its panel (match {own:.2f} < {min_match}){rival}: a blank or "
                         f"unrelated frame")
    if best > own + margin:
        return "wrong", (f"matches {rival_name} better ({best:.2f}) than its own panel {own_name} "
                         f"({own:.2f}) - the wrong or a repeated panel")
    # A tie is a tie at any level. If the best rival comes within the margin of the own panel, the comparison
    # has not separated them, and calling that "ok" is how a near-duplicate declared at 0.62 against a true 0.65
    # passes as confident. Same verdict as the weak tie below; the floor only changes the wording.
    if best >= own - margin:
        return "unreadable", (f"these panels cannot be told apart at this frame: {own_name} {own:.2f} and "
                              f"{rival_name} {best:.2f} are within {margin:.2f} of each other - redraw or swap "
                              f"one of them")
    if own < unreadable and best < unreadable and abs(best - own) <= margin:
        # Both weak AND near-tied: the scores say nothing about which panel this is. A weak frame whose own
        # panel still wins by more than the margin is NOT this case - example-02's shot 9 scores 0.49 against
        # 0.28 on a whip entry, a weak absolute match but a decisive comparison, and it must not be refused.
        return "unreadable", (f"these panels cannot be told apart at this frame: {own_name} {own:.2f} and "
                              f"{rival_name} {best:.2f} are both under {unreadable:.2f} - redraw or swap one "
                              f"of them")
    return "ok", ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--plan", required=True)
    ap.add_argument("--ass", default=""); ap.add_argument("--json", action="store_true")
    ap.add_argument("--min-match", type=float, default=0.35, help="NCC the frame needs with its own panel")
    ap.add_argument("--margin", type=float, default=0.05,
                    help="how much better another panel may match before the frame is the wrong one")
    ap.add_argument("--min-text", type=float, default=0.55,
                    help="share of the ASS mask's glyph pixels that must be dark in the render")
    ap.add_argument("--unreadable", type=float, default=0.60,
                    help="below this, both the own panel and the best rival are too weak to separate: the "
                         "gate refuses to decide and fails instead of passing a coin flip")
    ap.add_argument("--sweep", action="store_true",
                    help="judge every shot against every other panel in the pool and print the count, instead "
                         "of judging the plan as declared")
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
    # Near-duplicate panels, decided on the PANELS and not on rendered frames: the same edge comparison at a
    # fixed crop and zoom, no render, deterministic, milliseconds. A verdict about the art must not depend on
    # the gate's eyesight, and frame noise, grain and the move make a rendered comparison unstable.
    # Only ADJACENT shots are judged: the documented path reuses 13 panels over 24 shots because
    # cut_under_vocal splits a line over a panel already on screen, and that is the edit working. Measured
    # separation on this tree: an identical adjacent pair scores 1.000, the closest distinct adjacent pair
    # 0.514, so 0.95 is a wide margin rather than a tuned number.
    _pcache = {}
    def _pedges(path):
        if path not in _pcache:
            _pcache[path] = edges(panel_frame(path, 1.08))
        return _pcache[path]
    for i in range(len(shots) - 1):
        pa, pb = shots[i].get("image"), shots[i + 1].get("image")
        if not pa or not pb or not (os.path.exists(pa) and os.path.exists(pb)):
            continue
        d = ncc(_pedges(pa), _pedges(pb))
        if d < 0.95:
            continue
        if shots[i + 1].get("repeat_ok"):
            notes.append(f"near-duplicate panels at shots {i} and {i+1} "
                         f"({os.path.basename(pa)}, distance {d:.3f}) accepted by the plan")
        else:
            fails.append(f"shots {i} and {i+1} show near-duplicate panels "
                         f"({os.path.basename(pa)} and {os.path.basename(pb)}, edge distance {d:.3f}): "
                         f"two adjacent pictures the viewer cannot tell apart is the one-panel failure at "
                         f"smaller scale. Set repeat_ok on shot {i+1} if it is deliberate")
    # The comparison set is every panel the plan's panel directories offer, NOT only the panels other shots
    # declare: substitute one shot's panel and the true panel is declared nowhere, so a declared-only set never
    # compares it and a wrong panel passes. That is exactly what the court's sweep found.
    _dirs = sorted({os.path.dirname(s["image"]) for s in shots if s.get("image")})
    _pool = []
    for _d in _dirs:
        try:
            _pool += [os.path.join(_d, f) for f in sorted(os.listdir(_d))
                      if f.lower().endswith((".jpg", ".jpeg", ".png"))]
        except OSError:
            pass
    if not _pool:
        _pool = [s["image"] for s in shots if s.get("image")]
    feats, ink_share = [], []
    for i, s in enumerate(shots):
        img = s["image"]
        if not os.path.exists(img):
            fails.append(f"shot {i}: panel missing: {img}")
            feats.append(None); ink_share.append(1.0); continue
        _z = float(s.get("zoom", 0.08))
        ink_share.append(ink_box(panel_frame(img, 1.0 + _z))[1])
        feats.append((img, _z))
    _mask = None
    if a.ass and os.path.exists(a.ass):
        try:
            _mask = text_mask(a.ass, plan, dur)
        except Exception:
            _mask = None
    _fps = int(plan.get("fps", 30))
    t = 0.0
    motion = []
    # Frame boundaries, the way assemble.py computes them: a shot's first frame is where the previous shot's
    # frames end. Plan time and frame time drift by a frame over a short reel (0.013 s here), and a sample taken
    # on plan time can land one frame inside the neighbouring shot.
    # assemble.py's own boundary arithmetic, not a lookalike: shot i owns the frames between
    # round(start_i * fps) and round(start_{i+1} * fps), computed from the CUMULATIVE start time. Adding
    # round(dur*fps) per shot instead drifts against it - on the 13-shot fixture the two models part company at
    # shot 9 and are one frame apart by shot 12, and that one frame is the last frame of the PREVIOUS shot. The
    # gate sampled it, found the previous panel at 0.997 and scored the shot as "blank" when the render was
    # perfectly correct. A boundary that is one frame early is not a small error: it is the wrong picture.
    _fb, _cum = [], 0.0
    for _s in shots:
        _d = float(_s["dur"])
        _fb.append((int(round(_cum * float(_fps))), int(round((_cum + _d) * float(_fps)))))
        _cum += _d

    # Reference cache. A reference is one panel cropped at a zoom and upscaled to the comparison grid - the
    # same work for every shot that asks for the same (panel, zoom). Every shot compares against every panel
    # in the pool, so without a cache the same 14 crops are rebuilt once per shot per sample. Keyed on the
    # zoom rounded to 0.01: the ladder already absorbs the sub-percent gap between the plan's declared zoom
    # and the renderer's frame-quantised one, so a hundredth is finer than the evidence.
    _refcache, _refhits = {}, [0, 0]

    def ref_at(panel, zoom, move, dur_s, when, t0, shot=None):
        """The panel as the camera has it at `when`: cropped by the shot's own zoom at that frame, then
        upscaled to the comparison grid. That is the same softness the renderer produced, so the comparison
        is like for like and the camera's blur cannot read as a wrong panel."""
        fps_ = float(_fps) or 30.0
        frames_ = max(1, int(round(dur_s * fps_)))
        n = int(round((when - t0) * fps_))
        z = max(1.0, z_at(move, 1.0 + zoom, zoom, frames_, n))
        # assemble.py's drift and whip entries scale the frame by 1.12 ON TOP of the zoompan crop (it needs the
        # extra margin to rotate or slide inside). A reference that ignores it is 12% tighter than the panel and
        # the gate scores a correct frame at 0.25 - which is what example-02's shot 9 was doing.
        if move == "drift" or (shot is not None and shot.get("entry") == "whip"):
            z *= 1.12
        key = (panel, round(z, 2))
        got = _refcache.get(key)
        if got is None:
            # The renderer's zoom is quantised to whole frames and the plan's `dur` is not, so the frame on
            # screen can sit a few percent off the zoom the plan declares. Search a small window around it
            # rather than pretending the declared number is exact; the ladder is symmetric, so it cannot
            # favour a wrong panel.
            got = [edges(panel_frame(panel, z * k)) for k in (0.96, 0.98, 1.0, 1.02, 1.04)]
            _refcache[key] = got
            _refhits[0] += 1
        else:
            _refhits[1] += 1
        return got

    def scores_at(when, s, dur_s, t0):
        """{panel: ncc} for the frame at `when` against EVERY panel in the pool, through this shot's move.

        One frame, every panel: the same numbers a substitution would be judged on, so the sweep mode below
        and the ordinary verdict cannot disagree about what a panel scored.
        """
        ef = edges(grab(frames, when))
        # The panel match is about the PICTURE. Mask the drawn glyphs out of both sides: on a panel whose top
        # is bare paper a big hero line carries more edge energy than the art does, which dragged an honest
        # frame to 0.14. Masking also stops the words from making a wrong panel look right.
        cb = caption_box(_mask, when, _fps) if _mask is not None else None
        mv = s.get("move", "in")
        if cb is not None:
            x0, x1, y0, y1 = cb
            Hh, Ww = ef.shape
            ef = ef.copy()
            ef[int(y0*Hh):int(y1*Hh), int(x0*Ww):int(x1*Ww)] = 0.0
        out = {}
        for pth in _pool:
            refs = ref_at(pth, float(s.get("zoom", 0.08)), mv, dur_s, when, t0, s)
            if cb is not None:
                # copy before masking: the cached reference is shared with every shot and sample that asks
                # for the same (panel, zoom), and zeroing it in place would corrupt the cache
                refs = [r.copy() for r in refs]
                x0, x1, y0, y1 = cb
                Hh, Ww = ef.shape
                for r in refs:
                    r[int(y0*Hh):int(y1*Hh), int(x0*Ww):int(x1*Ww)] = 0.0
            out[pth] = max(ncc(ef, r) for r in refs)
        return out

    def verdict(own, best, own_name="", rival_name=""):
        return verdict_of(own, best, a.min_match, a.margin, a.unreadable,
                          own_name or "this shot's panel", rival_name or "another panel")

    def sharpness(at):
        """How much fine detail the rendered frame carries. A frame inside an entry smear, a whip or a
        cut-blend has little, and a reference built for it matches nothing well - the sample is
        uninformative whatever panel is asked."""
        g = grab(frames, at).mean(axis=2)
        gx = np.abs(g[:, 2:] - g[:, :-2]); gy = np.abs(g[2:, :] - g[:-2, :])
        return float(gx.mean() + gy.mean())

    chosen = {}       # shot -> {panel: ncc} at the sample that decided; the sweep reads these
    for i, s in enumerate(shots):
        img = s["image"]
        if not os.path.exists(img):
            continue
        dur_s = float(s["dur"])
        n_frames = _fb[i][1] - _fb[i][0]
        # Where to sample. The frame has to be READABLE before the comparison means anything: an entry smear
        # or a whip's first frames are motion blur, and on those a true panel scores below a wrong one. So
        # pick the sharpest frame of the shot's own span first (measured on the render, no reference built),
        # then keep 80% of the shot as the second sample: it is past a ramp move's zoom and it is where the
        # caption has had time to sit. A sparse panel (little ink) also gets the first frame.
        _cands = sorted({min(n_frames - 1, max(0, int(n_frames * f))) for f in (0.0, 0.2, 0.4, 0.6, 0.8, 0.95)})
        _sharp = {n: sharpness((_fb[i][0] + n) / float(_fps)) for n in _cands}
        _best_sharp = max(_sharp, key=lambda n: _sharp[n])
        _ns = {_best_sharp, min(n_frames - 1, int(n_frames * 0.8))}
        if ink_share[i] < 0.12:
            _ns.add(0)
        samples = sorted((_fb[i][0] + n) / float(_fps) for n in _ns)
        cands = []
        for when in samples:
            sc = scores_at(when, s, dur_s, t)
            # The sample that decides is the one where the frame is most legible AS SOME PANEL - the highest
            # match anywhere in the pool - and NOT the one where the declared panel happens to do best.
            # Choosing on the declared panel let a wrong declaration steer the gate to a frame where nothing
            # matched: example-05 shot 18 declared p5_apart scored 0.35 against 0.33 for its own panel, while
            # the same shot's honest frame scores 0.98. The sample has to be chosen by the picture, not by the
            # claim under test, or the test can pick its own evidence.
            cands.append((max(sc.values()), sharpness(when), when, sc))
        _, _, mid, sc = max(cands, key=lambda c: (c[0], c[1]))
        own = sc.get(img, 0.0)
        chosen[i] = sc
        others = [(k, v) for k, v in sc.items() if k != img]
        best_j, best = max(others, key=lambda x: x[1]) if others else ("", -1.0)
        state, why = verdict(own, best, os.path.basename(img), os.path.basename(best_j or ""))
        ok = state == "ok"
        rows.append(dict(shot=i, t=round(mid,2), match=round(own,3), best_other=round(best,3),
                         best_other_shot=best_j, ok=ok, state=state))
        if not ok:
            if state == "wrong":
                fails.append(f"shot {i} at {mid:.2f}s matches panel {os.path.basename(best_j)} ({best:.2f}) "
                             f"better than its own ({own:.2f}) - the wrong or a repeated panel")
            else:
                fails.append(f"shot {i} at {mid:.2f}s: {why}")
        # motion: diagnostic only, grain and quiet animation are not separable here
        try:
            m1 = np.abs(grab(frames, t + 0.1) - grab(frames, t + max(0.12, float(s["dur"]) - 0.1))).mean()
            motion.append(round(float(m1), 4))
        except Exception:
            motion.append(None)
        t += float(s["dur"])
    if a.sweep:
        # Every shot against every other panel in the pool, one substitution at a time, judged by the same
        # verdict the reel is judged by. The count is printed because a sweep that covers a subset and says
        # "all failed" is worse than no sweep: it is a claim about coverage that was never run.
        tot = 0
        passed = []
        by_state = {}
        for i, s in enumerate(shots):
            sc = chosen.get(i)
            if not sc:
                continue
            for pth in _pool:
                if pth == s.get("image"):
                    continue
                tot += 1
                own = sc[pth]
                rj, rv = max(((q, v) for q, v in sc.items() if q != pth), key=lambda x: x[1])
                st, why = verdict(own, rv)
                by_state[st] = by_state.get(st, 0) + 1
                if st == "ok":
                    passed.append((i, pth, own, rj, rv))
        print(f"substitutions run: {tot} = {len(chosen)} shots x {len(_pool)-1} other panels in the pool "
              f"({len(_pool)} panels)")
        print(f"  caught as wrong panel: {by_state.get('wrong', 0)}")
        print(f"  caught as blank/unrelated: {by_state.get('blank', 0)}")
        print(f"  refused as unreadable: {by_state.get('unreadable', 0)}")
        print(f"  PASSED (the gate did not catch them): {len(passed)}")
        for i, pth, own, rj, rv in passed:
            print(f"    shot {i} declared {os.path.basename(pth)}: own {own:.3f}, best rival "
                  f"{os.path.basename(rj)} {rv:.3f}")
        sys.exit(0 if not passed else 1)
    good = sum(1 for r in rows if r["ok"])
    notes.append(f"panel match: {good} of {len(rows)} shots show their own panel "
                 f"(min {min((r['match'] for r in rows if r.get('match') is not None), default=0):.2f})")
    notes.append(f"references: {_refhits[0]} built, {_refhits[1]} reused from the run cache")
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
