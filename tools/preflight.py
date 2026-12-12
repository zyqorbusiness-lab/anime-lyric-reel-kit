#!/usr/bin/env python3
"""Everything a plan needs before it is worth a render, checked in one pass.

usage: preflight.py plan.json [--lyrics lyrics.txt] [--json] [--max-ink 0.28] [--max-local 0.12]

`make_reel.py` stops on the first failing stage, and every check it runs needs the audio, the fonts and
a writable `build/` already in place. This runs the cheap checks first, all of them, and says which ones
failed, so a fresh clone finds out what is missing in seconds instead of after a render.

Checks, in the order they bite:

  P1  ffmpeg + ffprobe on PATH                (assemble, qc)
  P2  numpy + Pillow importable               (vocal_align, beatmap, captions, check_zones)
  P3  plan parses, has w/h/fps/shots
  P4  every shot's image exists               (relative paths resolve from the CWD, then the plan's dir)
  P5  plan.audio exists and is a wav          (beatmap.py refuses anything else)
  P6  fontsdir exists with the .ttf files     (ass filter, captions)
  P7  the directory holding plan.ass exists   (captions_ass.py does not create it - it crashes)
  P8  a lyric file resolves, and how many lines it has
  P9  the audio's sung phrases == the line count   (vocal_align's own detector)
  P10 every line sits inside exactly one shot, and the plan covers the last line's end
  P11 each declared text_zone: mean ink, worst local window, and whether its face boxes are on ink
  P12 a shot with a text_zone has face boxes  (without them the face gate cannot see anything)

P10 and P11 are the two that `qc.py` cannot see: qc never compares a line's times to the shot
boundaries, and its zone limit is a mean over the whole text box, so a head in the corner of a wide box
averages away. Exit code 1 when anything FAILs; warnings alone exit 0.
"""
import argparse
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

OK, WARN, FAIL = "PASS", "WARN", "FAIL"


class Report:
    def __init__(self):
        self.rows = []

    def add(self, cid, status, msg, detail=None):
        self.rows.append(dict(id=cid, status=status, message=msg, detail=detail or []))
        return status == FAIL

    def fails(self):
        return [r for r in self.rows if r["status"] == FAIL]

    def warns(self):
        return [r for r in self.rows if r["status"] == WARN]


def resolve(path, plan_dir):
    for cand in (path, os.path.join(plan_dir, path), os.path.join(plan_dir, "..", path)):
        if cand and os.path.exists(cand):
            return cand
    return None


def read_lyrics(path):
    rows = []
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        p = [x.strip() for x in ln.split("|")]
        rows.append(p)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--max-ink", type=float, default=0.28, help="check_zones.py's own limit")
    ap.add_argument("--max-local", type=float, default=0.12,
                    help="worst head-sized window inside the text box; calibrated on example-05 only")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    R = Report()
    plan_dir = os.path.dirname(os.path.abspath(a.plan))

    # ---- P1 tools -------------------------------------------------------------------------------
    missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
    R.add("P1", FAIL if missing else OK,
          f"ffmpeg/ffprobe missing: {', '.join(missing)}" if missing else "ffmpeg + ffprobe on PATH")

    # ---- P2 python deps -------------------------------------------------------------------------
    try:
        import numpy
        from PIL import Image  # noqa: F401
        R.add("P2", OK, f"numpy {numpy.__version__}, Pillow {__import__('PIL').__version__}")
    except Exception as e:
        R.add("P2", FAIL, f"python deps missing ({e}); needs numpy and Pillow")
        numpy = None

    # ---- P3 plan --------------------------------------------------------------------------------
    try:
        plan = json.load(open(a.plan))
    except Exception as e:
        R.add("P3", FAIL, f"{a.plan} does not parse: {e}")
        return finish(R, a)
    shots = plan.get("shots") or []
    need = [k for k in ("w", "h", "fps") if k not in plan]
    total = sum(float(s.get("dur", 0)) for s in shots)
    if need or not shots:
        R.add("P3", FAIL, f"plan is missing {need or 'shots'}")
    else:
        R.add("P3", OK, f"{len(shots)} shots, {plan['w']}x{plan['h']} @{plan['fps']}fps, {total:.2f}s")

    # ---- P4 images ------------------------------------------------------------------------------
    bad = [s.get("image") for s in shots if not resolve(s.get("image", ""), plan_dir)]
    R.add("P4", FAIL if bad else OK,
          f"{len(bad)} panel image(s) not found: {bad[:3]}" if bad else f"all {len(shots)} panels found")

    # ---- P5 audio -------------------------------------------------------------------------------
    audio = plan.get("audio", "")
    apath = resolve(audio, plan_dir) if audio else None
    dur = None
    if not audio:
        R.add("P5", FAIL, "plan.audio is not set")
    elif not apath:
        R.add("P5", FAIL, f"plan.audio not found: {audio!r} - the repo ships no audio (build/*.wav is "
                          f"gitignored); make one with tools/fixture_hook.py or point at your own hook")
    elif not apath.endswith(".wav"):
        R.add("P5", FAIL, f"plan.audio must be a .wav for beatmap.py: {audio}")
    else:
        import wave
        with wave.open(apath, "rb") as w:
            dur = w.getnframes() / float(w.getframerate())
        start = float(plan.get("audio_start", 0) or 0)
        if start:
            R.add("P5", WARN, f"audio {audio} is {dur:.2f}s, audio_start={start}s: lyrics.txt must be "
                              f"in REEL time (vocal_align writes FILE time - subtract {start}s)")
        else:
            R.add("P5", OK, f"audio {audio} is {dur:.2f}s wav")

    # ---- P6 fonts -------------------------------------------------------------------------------
    fdir = resolve(plan.get("fontsdir", "assets/fonts"), plan_dir)
    nfont = len([f for f in os.listdir(fdir) if f.endswith(".ttf")]) if fdir and os.path.isdir(fdir) else 0
    R.add("P6", FAIL if not nfont else OK,
          f"fontsdir {plan.get('fontsdir')!r} has no .ttf files" if not nfont
          else f"fontsdir has {nfont} .ttf files")

    # ---- P7 ass dir -----------------------------------------------------------------------------
    ass = plan.get("ass", "")
    adir = os.path.dirname(ass)
    if adir and not os.path.isdir(adir):
        R.add("P7", WARN, f"'{adir}/' does not exist: captions_ass.py will crash with FileNotFoundError "
                          f"(mkdir -p {adir})")
    else:
        R.add("P7", OK, f"output dir for {ass or 'the ass'} exists")

    # ---- P8/P9 lyrics ---------------------------------------------------------------------------
    lf = a.lyrics or (plan.get("lyrics") or {}).get("file", "")
    lpath = resolve(lf, plan_dir) if lf else None
    rows = []
    if not lf:
        R.add("P8", FAIL, "no lyric file: pass --lyrics or set plan.lyrics.file")
    elif not lpath:
        R.add("P8", FAIL, f"lyric file not found: {lf!r}")
    else:
        rows = read_lyrics(lpath)
        R.add("P8", OK if rows else FAIL, f"{len(rows)} lyric lines in {lf}")

    if rows and apath and apath.endswith(".wav") and numpy is not None:
        import vocal_align as va
        x, sr = va.load(apath)
        cuts = va.boundaries(x, sr)
        phrases = len(cuts) + 1
        if phrases != len(rows):
            R.add("P9", FAIL, f"{len(rows)} lyric lines but the audio has {phrases} sung phrases - "
                              f"vocal_align.py will refuse this list")
        else:
            R.add("P9", OK, f"{phrases} sung phrases == {len(rows)} lyric lines")
    elif rows:
        R.add("P9", WARN, "phrase count not checked (no readable wav)")

    # ---- P10 line inside its own shot -----------------------------------------------------------
    if rows and shots:
        t = 0.0
        spans = []
        for s in shots:
            spans.append((t, t + float(s.get("dur", 0))))
            t += float(s.get("dur", 0))
        outside = []
        for i, r in enumerate(rows):
            st, en = float(r[0]), float(r[1])
            # a line that starts exactly on a boundary belongs to the shot that starts there; float
            # accumulation makes that boundary a hair later than the line time, so compare with a nudge
            k = None
            for j, (x, y) in enumerate(spans):
                if st + 1e-6 >= x:
                    k = j
            fps = float(plan.get("fps", 30) or 30)
            if k is None:
                outside.append((i, st, en, "starts before the first shot"))
            elif en > spans[k][1] + 1.5 / fps:
                # 1.5 frames of slack: shot boundaries are whole frames and a line may start or end
                # mid-frame. Beyond that the line plays over a panel it does not belong to.
                outside.append((i, st, en,
                                f"runs {(en - spans[k][1]) * 1000:.0f} ms past the end of shot {k} "
                                f"(tolerance {1500 / fps:.0f} ms)"))
        detail = [f"line {i}: {st:.2f}-{en:.2f} - {why}" for i, st, en, why in outside[:8]]
        R.add("P10", FAIL if outside else OK,
              f"{len(outside)} of {len(rows)} lyric lines are not inside their own shot "
              f"(the words play over the wrong panel)" if outside
              else f"all {len(rows)} lyric lines sit inside their own shot", detail)
        # what actually renders: assemble.py muxes with -shortest, so the reel is the shorter of the
        # plan and the trimmed audio, whatever the plan claims.
        last_end = float(rows[-1][1])
        reel = t
        if dur:
            reel = min(t, dur - float(plan.get("audio_start", 0) or 0))
        over = last_end - reel
        if over > 0.10:
            R.add("P10b", FAIL, f"the reel renders {reel:.2f}s but the last line ends at {last_end:.2f}s - "
                                f"no video under the last {over:.2f}s of words "
                                f"(fix: tools/retime_shots.py, or cut a longer hook)")
        elif over > 0.001:
            R.add("P10b", WARN, f"the reel renders {reel:.2f}s (assemble.py muxes with -shortest, so the "
                                f"audio caps it) and the last line ends at {last_end:.2f}s: its last "
                                f"{over * 1000:.0f}ms falls outside the reel")
        else:
            R.add("P10b", OK, f"the reel renders {reel:.2f}s and covers the last line's end "
                               f"({last_end:.2f}s)")

    # ---- P11 zones ------------------------------------------------------------------------------
    if numpy is not None and rows:
        import check_zones as cz
        w, h = plan.get("w", 1280), plan.get("h", 720)
        hot, emptyfaces, nofaces = [], [], []
        for i, s in enumerate(shots):
            zone = s.get("text_zone")
            faces = s.get("faces") or []
            m = cz.subject_mask(resolve(s["image"], plan_dir), float(s.get("zoom", 0.08)),
                                s.get("move", "drift"))
            H, W = m.shape
            for j, (fx, fy, fw, fh) in enumerate(faces):
                reg = m[int(fy * H):int((fy + fh) * H), int(fx * W):int((fx + fw) * W)]
                if reg.size and reg.mean() < 0.10:
                    emptyfaces.append(f"shot {i} face {j}: ink {reg.mean():.3f} - that box is empty paper, "
                                      f"so the face gate is blind here")
            if not zone:
                continue
            if not faces:
                nofaces.append(f"shot {i}: text_zone {zone} but no faces - nothing can catch a collision")
            if i >= len(rows):
                continue
            hero = rows[i][2] if len(rows[i]) > 2 else ""
            rest = rows[i][3] if len(rows[i]) > 3 else ""
            x0, x1, y0, y1 = cz.box(zone, hero, rest, w, h)
            reg = m[int(y0 * H):max(int(y1 * H), int(y0 * H) + 1),
                    int(x0 * W):max(int(x1 * W), int(x0 * W) + 1)]
            if not reg.size:
                continue
            mean = float(reg.mean())
            bh, bw = reg.shape
            wh, ww = max(2, bh // 2), max(2, bw // 3)
            peak = 0.0
            for yy in range(0, max(1, bh - wh + 1), 2):
                for xx in range(0, max(1, bw - ww + 1), 2):
                    v = float(reg[yy:yy + wh, xx:xx + ww].mean())
                    peak = max(peak, v)
            if mean > a.max_ink:
                hot.append(f"shot {i} zone {zone}: mean ink {mean:.2f} over {a.max_ink} - check_zones fails this")
            elif peak > a.max_local:
                hot.append(f"shot {i} zone {zone}: mean ink {mean:.2f} but a head-sized window peaks at "
                           f"{peak:.2f} - the words can sit on hair or an eye")
        R.add("P11", FAIL if hot else OK,
              f"{len(hot)} zone(s) too busy or locally hot" if hot else "every declared zone is calm", hot)
        if emptyfaces:
            R.add("P11b", WARN, f"{len(emptyfaces)} declared face box(es) are on empty paper", emptyfaces)
        if nofaces:
            R.add("P12", WARN, f"{len(nofaces)} shot(s) declare a zone but no faces", nofaces)

    return finish(R, a)


def finish(R, a):
    if a.json:
        print(json.dumps(dict(checks=R.rows, fail=len(R.fails()), warn=len(R.warns())), indent=1))
    else:
        for r in R.rows:
            print(f"[{r['id']:>4}] {r['status']:4s}  {r['message']}")
            for d in r["detail"]:
                print(f"          {d}")
        print(f"\n{len(R.fails())} fail, {len(R.warns())} warn, {len(R.rows)} checks")
        if R.fails():
            print("PREFLIGHT: FAIL - fix the FAILs before rendering")
        else:
            print("PREFLIGHT: OK" + (" (warnings above)" if R.warns() else ""))
    return 1 if R.fails() else 0


if __name__ == "__main__":
    sys.exit(main())
