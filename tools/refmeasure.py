#!/usr/bin/env python3
"""Frame-level study of a reference reel: shots, transitions, text behaviour, effects, motion, grade.

usage:
  refmeasure.py reel.mp4 --out study/DghPs1vuSZl.json [--sheet out.jpg]
  refmeasure.py --aggregate study/*.json --rules references/rhythm.json

The style bible in this repo was read off 2 fps contact sheets, so it could say "median shot 1.33 s" but not
"the words come up 2 frames before the syllable", "the smear lasts 3 frames", "the art is drawn on twos".
This tool measures the things that decide whether an edit feels like the references, per frame, and writes
them as numbers a gate or another lane can use.

Per reel it records:
  canvas      size, fps, duration, frames, the letterbox band the art lives in
  cuts        every change of scene with the frame it lands on, and what kind it is: hard, whip_smear,
              white_flash, radial_blast (a blur that keeps the composition), text_zoom (the words scale, the
              scene does not change)
  shots       lengths, motion energy, whether the camera translates, zooms or sits still
  text        one record per line: in, out, hold, rise frames, overshoot, scale and position curves,
              per-word vs per-line, glyph band heights in px at 720p, ink colour
  effects     frames that carry a white flash, a smear, radial speed lines, halftone, and how long each lasts
  motion      how much the drawing moves per frame, and whether it is animated on twos/threes
  grade       paper / ink / accent hexes and shares, saturation, vignette, grain, sharpness
  audio       bpm, every cut's distance to the nearest beat, the sung phrases, and every text edge's
              distance to the voice - the same detector qc.py gates on

What it cannot do: it does not read the words, cannot name a typeface, and cannot see a face. It measures a
text BLOCK (when it comes up, how big, where, how it moves), not what it says.
"""
import argparse
import glob
import importlib.util
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
INK = 0.42          # ink is #2A1D14-ish; paper is ~0.70, pale hair ~0.85
PAPER_HUE = 0.08


# ---------------------------------------------------------------- decode

def probe(path):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate,nb_frames",
                        "-show_entries", "format=duration", "-of", "json", path],
                       capture_output=True, text=True).stdout
    d = json.loads(o)
    s = d["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return dict(w=int(s["width"]), h=int(s["height"]), fps=round(float(num) / float(den), 3),
                duration=round(float(d["format"]["duration"]), 3))


def decode(path, w, h, pix="gray"):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={w}:{h}",
                        "-f", "rawvideo", "-pix_fmt", pix, "-"], capture_output=True)
    if p.returncode != 0:
        sys.exit("ffmpeg could not decode " + path + "\n" + p.stderr.decode()[-800:])
    a = np.frombuffer(p.stdout, np.uint8)
    n = len(a) // (w * h * (3 if pix == "rgb24" else 1))
    if pix == "rgb24":
        return a[: n * w * h * 3].reshape(n, h, w, 3)
    return a[: n * w * h].reshape(n, h, w)


def audio_wav(path, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", "22050", out],
                   check=True)
    return out


# ---------------------------------------------------------------- helpers

def runs(mask, min_len=1):
    out, start = [], None
    for i, v in enumerate(mask):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= min_len:
                out.append((start, i - 1))
            start = None
    if start is not None and len(mask) - start >= min_len:
        out.append((start, len(mask) - 1))
    return out


def art_band(G):
    """Rows that are the reel's own art, not the letterbox bars around it."""
    dark = np.median((G < 25).mean(axis=2), axis=0)
    h = len(dark)
    y0 = 0
    while y0 < h - 4 and dark[y0] > 0.80:
        y0 += 1
    y1 = h
    while y1 > 4 and dark[y1 - 1] > 0.80:
        y1 -= 1
    return (y0, y1) if y1 - y0 > h * 0.4 else (0, h)


def blur_index(f):
    return float(np.abs(np.diff(f, axis=1)).mean() / (np.abs(np.diff(f, axis=0)).mean() + 1e-6))


def anisotropy(f):
    """How much the frame's detail runs one way. Speed lines and radial blasts are strongly one-way;
    ordinary line art is close to isotropic."""
    gx = np.abs(np.diff(f, axis=1))
    gy = np.abs(np.diff(f, axis=0))
    m = min(gx.shape[0], gy.shape[0]), min(gx.shape[1], gy.shape[1])
    gx, gy = gx[:m[0], :m[1]], gy[:m[0], :m[1]]
    ang = np.arctan2(gy, gx)
    mag = np.hypot(gx, gy)
    tot = mag.sum() + 1e-9
    hist, _ = np.histogram(ang, bins=12, range=(-np.pi, np.pi), weights=mag)
    return float(hist.max() / tot * 12 / 1.0), float(np.percentile(mag, 99))


def sharpness(f):
    lap = np.abs(np.diff(f, axis=0)[:, :-1] + np.diff(f, axis=1)[:-1, :])
    return float(lap.mean())


def hist_dist(a, b, bins=24):
    ha, _ = np.histogram(a, bins=bins, range=(0, 1))
    hb, _ = np.histogram(b, bins=bins, range=(0, 1))
    ha = ha / (ha.sum() + 1e-9); hb = hb / (hb.sum() + 1e-9)
    return float(np.abs(ha - hb).sum() / 2)


# ---------------------------------------------------------------- cuts

def cut_candidates(G, band, fps):
    """Scene changes, separated from the three things that look like one in this format.

    Frame difference alone cannot do it: these reels are drawn per frame, so the difference floor is high
    and a fast move beats a real cut. A scene change is the only event that changes the frame's whole
    COMPOSITION - its brightness histogram and the layout of its blocks - and keeps it changed.
    A text zoom or a radial blast keeps the composition and only rescales or smears it.
    """
    y0, y1 = band
    n = len(G)
    hh, ww = y1 - y0, G.shape[2]
    bs = 8
    hb, wb = hh // bs, ww // bs
    d = np.zeros(n); spread = np.zeros(n); hd = np.zeros(n); persist = np.zeros(n)
    prev = None
    for i in range(n):
        cur = G[i, y0:y1].astype(np.int16)
        if prev is not None:
            dif = np.abs(cur - prev)
            d[i] = dif.mean() / 255.0
            blk = dif[:hb * bs, :wb * bs].astype(np.float32) / 255.0
            blk = blk.reshape(hb, bs, wb, bs).mean(axis=(1, 3))
            spread[i] = float((blk > 0.06).mean())
            hd[i] = hist_dist(prev.astype(np.float32) / 255.0, cur.astype(np.float32) / 255.0)
        prev = cur
    for i in range(1, n - 4):
        persist[i] = np.abs(G[min(n - 1, i + 3), y0:y1].astype(np.int16) - G[i - 1, y0:y1].astype(np.int16)).mean() / 255.0
    score = hd * 1.6 + np.minimum(d, 0.25) * 1.2 + spread * 0.6
    score[0] = 0
    cands = []
    i = 2
    while i < n - 5:
        if score[i] == score[i - 2:i + 3].max() and score[i] > 0.10:
            local = np.concatenate([score[max(0, i - 15):max(0, i - 2)], score[i + 3:min(n, i + 16)]])
            med = float(np.median(local)) if local.size else 0.0
            if score[i] > max(0.12, med * 2.0) and persist[i] > 0.045 and spread[i] > 0.40:
                cands.append(dict(frame=int(i), t=round(i / fps, 3), score=round(float(score[i]), 3),
                                  hist=round(float(hd[i]), 3), spread=round(float(spread[i]), 2),
                                  persist=round(float(persist[i]), 3)))
                i += 4
                continue
        i += 1
    return cands, d, hd, spread


def classify_transition(G, band, cuts, fps):
    y0, y1 = band
    frames = [G[i, y0:y1].astype(np.float32) / 255.0 for i in range(len(G))]
    luma = np.array([x.mean() for x in frames])
    hb = np.array([blur_index(x) for x in frames])
    hb_ref = float(np.median(hb))
    sh = np.array([sharpness(x) for x in frames])
    sh_ref = float(np.median(sh))
    g = frames
    for c in cuts:
        k = c["frame"]
        lo, hi = max(0, k - 4), min(len(g) - 1, k + 3)
        win = list(range(lo, hi + 1))
        flash = [i for i in win if luma[i] > 0.90]
        # a smear is a frame blurred RELATIVE TO ITS OWN NEIGHBOURS: a reel-wide sharpness threshold just
        # picks the palest frame, because an empty paper frame has no edges either.
        near = list(range(max(0, k - 14), max(0, k - 3))) + list(range(min(len(g), k + 4), min(len(g), k + 16)))
        ref_sh = float(np.median([sh[i] for i in near])) if near else sh_ref
        ref_hb = float(np.median([hb[i] for i in near])) if near else hb_ref
        smear = [i for i in win if sh[i] < 0.62 * ref_sh and hb[i] < 0.85 * ref_hb]
        c["flash_frames"] = len(flash)
        c["smear_frames"] = len(smear)
        c["blur_ratio"] = round(float(min(hb[i] for i in win) / (hb_ref + 1e-6)), 3)
        c["sharp_ratio"] = round(float(min(sh[i] for i in win) / (sh_ref + 1e-6)), 3)
        if flash:
            c["kind"] = "white_flash"
        elif len(smear) >= 2:
            c["kind"] = "whip_smear"
        elif c["hist"] < 0.10 and c["persist"] < 0.10:
            c["kind"] = "text_zoom"
        elif c["spread"] < 0.55:
            c["kind"] = "partial"
        else:
            c["kind"] = "hard"
        if smear:
            i = smear[0]
            prof_prev = g[max(0, i - 2)].mean(axis=0)
            prof_now = g[i].mean(axis=0)
            best, shift = 1e9, 0
            for s in range(-24, 25, 2):
                if s < 0:
                    err = np.abs(prof_prev[-s:] - prof_now[:s]).mean()
                elif s > 0:
                    err = np.abs(prof_prev[:-s] - prof_now[s:]).mean()
                else:
                    err = np.abs(prof_prev - prof_now).mean()
                if err < best:
                    best, shift = err, s
            c["smear_dir"] = "right" if shift > 0 else ("left" if shift < 0 else "none")
    return cuts


def shot_motion(G, band, bounds, fps):
    """Per shot: how much the drawing moves, and whether the whole frame translates or zooms."""
    y0, y1 = band
    g = G
    out = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], min(bounds[i + 1], len(g) - 1)
        if b - a < 3:
            out.append(dict(f0=a, f1=b, start=round(a / fps, 3), end=round(b / fps, 3),
                            dur=round((b - a) / fps, 3), motion=0.0, drift=0.0, zoom=0.0,
                            move="short"))
            continue
        seg = g[a:b, y0:y1].astype(np.int16)
        dd = np.abs(np.diff(seg, axis=0)).mean(axis=(1, 2)) / 255.0
        first = g[a, y0:y1].astype(np.float32) / 255.0
        last = g[b, y0:y1].astype(np.float32) / 255.0
        # global translation, from the column/row profile shift between the shot's ends
        def shift_of(p, q):
            best, s = 1e9, 0
            for k in range(-20, 21, 2):
                if k < 0:
                    e = np.abs(p[-k:] - q[:k]).mean()
                elif k > 0:
                    e = np.abs(p[:-k] - q[k:]).mean()
                else:
                    e = np.abs(p - q).mean()
                if e < best:
                    best, s = e, k
            return s
        dx = shift_of(first.mean(axis=0), last.mean(axis=0))
        dy = shift_of(first.mean(axis=1), last.mean(axis=1))
        # zoom: how much the block layout expands, from the spread of the edge map
        def spread_of(x):
            e = np.abs(np.diff(x, axis=1))
            xs = np.nonzero(e.mean(axis=0) > np.percentile(e.mean(axis=0), 92))[0]
            return float(xs.std()) if xs.size else 0.0
        z = (spread_of(last) - spread_of(first)) / (spread_of(first) + 1e-6)
        out.append(dict(f0=a, f1=b, start=round(a / fps, 3), end=round(b / fps, 3),
                        dur=round((b - a) / fps, 3),
                        motion=round(float(dd.mean()), 4), drift=round(float(dx), 1),
                        drift_y=round(float(dy), 1), zoom=round(float(z), 3),
                        move=("zoom" if abs(z) > 0.06 else
                              "pan" if abs(dx) + abs(dy) > 4 else
                              "still" if dd.mean() < 0.012 else "drawn")))
    return out


# ---------------------------------------------------------------- text

def thick_mask(f, dark=True, size=3):
    """Thick strokes only: lyric glyphs are solid strokes 4-16 px wide at native size, the drawn line art
    is 1-4 px, so a small erosion keeps the words and drops most of the drawing."""
    from scipy import ndimage
    ink = (f < INK) if dark else (f > 0.78)
    return ndimage.minimum_filter(ink.astype(np.uint8), size=size)


def stream_gray(path, w, h):
    """Decode frame by frame at native width without holding the reel in memory."""
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={w}:{h}",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], stdout=subprocess.PIPE)
    n = w * h
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield np.frombuffer(b, np.uint8).reshape(h, w)
    finally:
        p.stdout.close()
        p.wait()


def glyph_bands(m, W, band_h):
    """Group thick strokes into text bands: two or more glyph-sized pieces sharing a row.

    A tie, a hair mass or a skirt is thick too, but it is one big piece, so the size filter and the
    two-or-more rule together keep it out. Lyric glyphs in this format are 8-40 px tall at 640 wide and
    never wider than a tenth of the frame.
    """
    from scipy import ndimage
    lab, nlab = ndimage.label(m)
    if nlab == 0:
        return []
    objs = ndimage.find_objects(lab)
    comps = []
    for k, sl in enumerate(objs):
        ys, xs = sl
        h = ys.stop - ys.start; w = xs.stop - xs.start
        area = int((lab[sl] == k + 1).sum())
        if area < 30 or h < 7 or h > 0.17 * band_h or w < 3 or w > 0.25 * W:
            continue
        fill = area / float(h * w)
        if not (0.18 <= fill <= 0.95):
            continue
        comps.append(dict(y0=ys.start, y1=ys.stop - 1, x0=xs.start, x1=xs.stop - 1, h=h, w=w, area=area))
    comps.sort(key=lambda c: c["y0"])
    bands = []
    for c in comps:
        placed = False
        for b in bands:
            ov = min(b["y1"], c["y1"]) - max(b["y0"], c["y0"])
            if ov > 0.55 * min(b["y1"] - b["y0"] + 1, c["h"]):
                b["c"].append(c)
                b["y0"] = min(b["y0"], c["y0"]); b["y1"] = max(b["y1"], c["y1"])
                b["x0"] = min(b["x0"], c["x0"]); b["x1"] = max(b["x1"], c["x1"])
                placed = True
                break
        if not placed:
            bands.append(dict(y0=c["y0"], y1=c["y1"], x0=c["x0"], x1=c["x1"], c=[c]))
    keep = []
    for b in bands:
        hs = sorted(c["h"] for c in b["c"])
        med = hs[len(hs) // 2]
        xspan = b["x1"] - b["x0"]
        if len(b["c"]) < 2:
            # one connected word (script or outline type): it must still be a wide, short band
            if not (len(b["c"]) == 1 and xspan > 2.6 * med and xspan < 0.85 * W and med >= 9):
                continue
        same = sum(1 for h in hs if 0.55 * med <= h <= 1.8 * med)
        if len(b["c"]) >= 2 and (same < 2 or med < 8):
            continue
        if xspan < 0.04 * W or xspan < 1.2 * med:
            continue
        if (b["y1"] - b["y0"]) > 0.20 * band_h:
            continue
        b["h"] = med
        b["area"] = sum(c["area"] for c in b["c"])
        keep.append(b)
    return keep


def paper_ring(f, box, pad=0.45):
    """Is this band sitting on paper? The ring around a lyric line is bare paper; the ring around a tie,
    a skirt or a table edge is more drawing. Returns (ring luma, ring edge density)."""
    x, y, w, h = box
    px, py = int(w * pad) + 3, int(h * pad) + 3
    H, W = f.shape
    x0, x1 = max(0, x - px), min(W, x + w + px)
    y0, y1 = max(0, y - py), min(H, y + h + py)
    ring = f[y0:y1, x0:x1].copy()
    ix0, iy0 = max(0, x - x0), max(0, y - y0)
    ring[iy0:iy0 + h, ix0:ix0 + w] = np.nan
    vals = ring[~np.isnan(ring)]
    if vals.size < 20:
        return 0.0, 1.0
    g = np.nan_to_num(ring, nan=float(np.nanmedian(vals)))
    edge = float(np.abs(np.diff(g, axis=1)).mean() + np.abs(np.diff(g, axis=0)).mean()) / 2
    return float(np.median(vals)), edge


def text_track(G, band, fps, ero=3):
    """The text timeline: per frame, the lyric bands on screen, where they are and how big."""
    y0, y1 = band
    n = len(G)
    track = []
    for i in range(n):
        fr = G[i, y0:y1].astype(np.float32) / 255.0
        m = thick_mask(fr, True, size=ero)
        bands = glyph_bands(m, fr.shape[1], y1 - y0)
        keep = []
        for b in bands:
            ring, edge = paper_ring(fr, (b["x0"], b["y0"], b["x1"] - b["x0"], b["y1"] - b["y0"]))
            if ring < 0.52 or edge > 0.055:
                continue
            b["ring"] = round(ring, 2)
            keep.append(b)
        bands = keep
        track.append(dict(
            px=int(sum(b["area"] for b in bands)), nbands=len(bands),
            box=([min(b["x0"] for b in bands), min(b["y0"] for b in bands),
                  max(b["x1"] for b in bands) - min(b["x0"] for b in bands),
                  max(b["y1"] for b in bands) - min(b["y0"] for b in bands)] if bands else None),
            heights=[int(b["h"]) for b in bands],
            glyphs=[len(b["c"]) for b in bands]))
    return track


def text_events(track, fps, n, G, band):
    """Split the track into lyric lines and time every edge of each one."""
    amt = np.array([t["px"] for t in track], dtype=np.float32)
    live = amt[amt > 0]
    if live.size == 0:
        return []
    thr = max(150.0, 0.22 * float(np.percentile(live, 90)))
    hot = amt >= thr
    segs = []
    for a, b in runs(hot):
        if segs and a - segs[-1][1] <= 4:
            segs[-1] = (segs[-1][0], b)
        else:
            segs.append((a, b))
    segs = [(a, b) for a, b in segs if b - a >= 4]
    evs = []
    for a, b in segs:
        # the plateau is the median of the middle of the hold, so a scale animation does not move it
        mid = track[a:b + 1]
        plateau = float(np.median([t["px"] for t in mid]))
        i_in = a
        for i in range(max(0, a - 6), a + 1):
            if amt[i] < 0.35 * plateau:
                i_in = i + 1
                break
        i_out = b
        for i in range(b, min(n, b + 8)):
            if amt[i] < 0.35 * plateau:
                i_out = i - 1
                break
        heights = [h for t in mid for h in t["heights"]]
        nb = [t["nbands"] for t in mid]
        box = [t["box"] for t in mid if t["box"]]
        if not box:
            continue
        bx0 = min(bx[0] for bx in box); by0 = min(bx[1] for bx in box)
        bx1 = max(bx[0] + bx[2] for bx in box); by1 = max(bx[1] + bx[3] for bx in box)
        # scale and position over the hold: the difference between a pop, a scale-in and a slide
        h_mid = float(np.median([t["box"][3] for t in mid if t["box"]]))
        cx = float(np.median([t["box"][0] + t["box"][2] / 2 for t in mid if t["box"]]))
        cy = float(np.median([t["box"][1] + t["box"][3] / 2 for t in mid if t["box"]]))
        edge = [t for t in mid if t["box"]]
        first = edge[0]["box"]; last = edge[-1]["box"]
        scale_curve = [round(t["box"][3] / (h_mid + 1e-6), 2) for t in edge[:12]]
        pos_curve = [round((t["box"][0] + t["box"][2] / 2 - cx) / max(1.0, bx1 - bx0), 2) for t in edge[:12]]
        rise = 0
        for i in range(i_in, min(n, i_in + 20)):
            if amt[i] >= 0.85 * plateau:
                rise = i - i_in
                break
        steps = 0
        prev = float(amt[i_in]) if i_in < n else 0.0
        for i in range(i_in + 1, min(n, i_in + int(1.0 * fps))):
            if amt[i] - prev > 0.28 * plateau:
                steps += 1
            prev = max(prev, float(amt[i]))
        evs.append(dict(
            in_frame=int(i_in), out_frame=int(i_out),
            in_t=round(i_in / fps, 3), out_t=round(i_out / fps, 3),
            hold=round((i_out - i_in) / fps, 3), rise_frames=int(rise), steps=int(steps),
            plateau_px=int(plateau), bands=int(np.median(nb)),
            band_heights_px=[int(x) for x in sorted(set(heights))][:4],
            box=[int(bx0), int(by0), int(bx1 - bx0), int(by1 - by0)],
            scale_curve=scale_curve, pos_curve=pos_curve,
            scale_span=round(float(max(scale_curve) / max(1e-6, min(scale_curve))), 2) if scale_curve else 1.0,
            slide_span=round(float(max(pos_curve) - min(pos_curve)), 2) if pos_curve else 0.0,
            cx=round(cx, 1), cy=round(cy, 1)))
    return evs


# ---------------------------------------------------------------- character motion

def character_motion(G, band, fps):
    """Named motion events, measured by region rather than by face.

    There is no face detector in this toolchain, so nothing here claims to have found an eye. What it finds
    are the three motion events this format actually uses, by their shape in time and space:

      transient   a small patch changes for a few frames and comes back - a blink, a twitch, a hand flick.
                  Small (<4% of the frame), short (2-8 frames), and it RETURNS to what it was.
      redraw      a region keeps changing for a while without returning - hair drift, cloth, a pose change.
      parallax    the top strip and the bottom strip of the frame shift by different amounts, which is what
                  a background/foreground separation looks like when the camera moves.

    Region means the frame split into top / middle / bottom thirds of the art band.
    """
    from scipy import ndimage
    from PIL import Image
    y0, y1 = band
    n = len(G)
    h = y1 - y0
    sw, sh = 160, 90
    small = [np.asarray(Image.fromarray(G[i, y0:y1]).resize((sw, sh)), dtype=np.int16) for i in range(n)]
    reg_change = np.zeros((n, 3))
    transients = []
    for i in range(2, n - 1):
        d = np.abs(small[i] - small[i - 1]).astype(np.float32) / 255.0
        for k in range(3):
            a, b = k * sh // 3, (k + 1) * sh // 3
            reg_change[i, k] = d[a:b].mean()
        if i < 4 or i > n - 8:
            continue
        m = d > 0.18
        if m.sum() < 6:
            continue
        lab, nl = ndimage.label(m)
        for k in range(1, nl + 1):
            ys, xs = np.nonzero(lab == k)
            area = ys.size
            if area < 6 or area > 0.04 * sw * sh:
                continue
            cy = int(ys.mean())
            # did it come back? compare the patch before the change with the patch after it
            r = 4
            ylo, yhi = max(0, cy - r), min(sh, cy + r + 1)
            xlo, xhi = max(0, int(xs.mean()) - r), min(sw, int(xs.mean()) + r + 1)
            before = small[max(0, i - 2)][ylo:yhi, xlo:xhi].astype(np.float32)
            after = small[min(n - 1, i + 6)][ylo:yhi, xlo:xhi].astype(np.float32)
            now = small[i][ylo:yhi, xlo:xhi].astype(np.float32)
            back = float(np.abs(after - before).mean()) / 255.0
            moved = float(np.abs(now - before).mean()) / 255.0
            if moved > 0.06 and back < 0.05:
                # how many frames does the change last?
                dur = 0
                for j in range(i + 1, min(n, i + 10)):
                    dj = np.abs(small[j][ylo:yhi, xlo:xhi] - small[i - 2][ylo:yhi, xlo:xhi]).astype(np.float32).mean() / 255.0
                    if dj > 0.05:
                        dur = j - i + 1
                    else:
                        break
                transients.append(dict(t=round(i / fps, 2), area_px=int(area * (h / sh) * (G.shape[2] / sw)),
                                       dur_frames=int(max(2, dur)), y_third=int(min(2, cy * 3 // sh))))
    # parallax: horizontal shift of the top strip vs the bottom strip, over the whole reel
    par = []
    for i in range(0, n - 1, max(1, n // 12)):
        top0 = small[i][:sh // 4].mean(axis=0)
        top1 = small[min(n - 1, i + 8)][:sh // 4].mean(axis=0)
        bot0 = small[i][-sh // 4:].mean(axis=0)
        bot1 = small[min(n - 1, i + 8)][-sh // 4:].mean(axis=0)
        def sh_of(p, q):
            best, s = 1e9, 0
            for k in range(-10, 11):
                if k < 0:
                    e = np.abs(p[-k:] - q[:k]).mean()
                elif k > 0:
                    e = np.abs(p[:-k] - q[k:]).mean()
                else:
                    e = np.abs(p - q).mean()
                if e < best:
                    best, s = e, k
            return s
        par.append(abs(sh_of(top0, top1) - sh_of(bot0, bot1)))
    return dict(
        region_change=[round(float(reg_change[1:, k].mean()), 4) for k in range(3)],
        transient_count=len(transients),
        transient_per_10s=round(len(transients) / (n / fps) * 10, 1),
        transient_dur_frames=[t["dur_frames"] for t in transients],
        transient_y_third=[t["y_third"] for t in transients],
        transient_area_px=[t["area_px"] for t in transients],
        parallax_px=par,
        parallax_present=bool(np.median(par) >= 2) if par else False,
        transients=transients[:60],
    )


# ---------------------------------------------------------------- effects / grade

def effect_frames(G, band, fps):
    y0, y1 = band
    g = [G[i, y0:y1].astype(np.float32) / 255.0 for i in range(len(G))]
    luma = np.array([x.mean() for x in g])
    sh = np.array([sharpness(x) for x in g])
    an, mag = zip(*[anisotropy(x) for x in g])
    an = np.array(an); mag = np.array(mag)
    sh_ref = float(np.median(sh))
    out = dict(
        white_flash=[round(i / fps, 2) for i in np.nonzero(luma > 0.90)[0]],
        smear=[round(i / fps, 2) for i in np.nonzero(sh < 0.55 * sh_ref)[0]],
        speedlines=[round(i / fps, 2) for i in np.nonzero((an > 2.2) & (mag > np.percentile(mag, 80)))[0]],
        luma_series=[round(float(x), 3) for x in luma[::max(1, int(fps // 4))]],
        sharp_ref=round(sh_ref, 4),
    )
    return out


def grade(G, RGB, band, fps):
    """Paper, ink, accent: what the reel is made of, in numbers."""
    y0, y1 = band
    h = G.shape[1]
    r0, r1 = int(y0 * RGB.shape[1] / h), int(y1 * RGB.shape[1] / h)
    sample = RGB[:: max(1, len(RGB) // 12), r0:r1].reshape(-1, 3).astype(np.int32)
    q = (sample // 24) * 24
    cols, counts = np.unique(q, axis=0, return_counts=True)
    order = counts.argsort()[::-1][:8]
    pal = [dict(hex="#%02x%02x%02x" % tuple(int(v) for v in cols[i]),
                pct=round(float(counts[i]) / len(sample) * 100, 1)) for i in order]
    idx = list(range(0, len(G), max(1, len(G) // 12)))
    f = np.stack([G[i, y0:y1].astype(np.float32) / 255.0 for i in idx])
    mx = RGB[idx].max(axis=3).astype(np.float32) / 255.0
    mn = RGB[idx].min(axis=3).astype(np.float32) / 255.0
    sat = ((mx - mn) / (mx + 1e-6))
    s = sat[:, r0:r1]
    # vignette: corner vs centre brightness of the art band
    def corner_c(sig):
        hh, ww = sig.shape
        c = sig[hh // 3:2 * hh // 3, ww // 3:2 * ww // 3].mean()
        k = np.concatenate([sig[:hh // 6, :ww // 6].ravel(), sig[:hh // 6, -ww // 6:].ravel(),
                            sig[-hh // 6:, :ww // 6].ravel(), sig[-hh // 6:, -ww // 6:].ravel()]).mean()
        return float(k / (c + 1e-6))
    vig = float(np.median([corner_c(f[i]) for i in range(len(f))]))
    # grain: frame-to-frame noise, measured on the sampled stack
    noise = float(np.median(np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))))
    return dict(palette=pal, sat_mean=round(float(s.mean()), 3), sat_p90=round(float(np.percentile(s, 90)), 3),
                luma_mean=round(float(f.mean()), 3), luma_p05=round(float(np.percentile(f, 5)), 3),
                luma_p95=round(float(np.percentile(f, 95)), 3), vignette=round(vig, 3),
                frame_noise=round(noise, 4))


def cadence(d, fps):
    """Is the drawing animated on twos or threes? A drawn-on-twos reel repeats itself every other frame,
    which shows as a 2-frame period in the frame-difference signal."""
    x = d[1:] - d[1:].mean()
    ac = np.correlate(x, x, "full")[len(x) - 1:]
    ac = ac / (ac[0] + 1e-9)
    best = 1 + int(np.argmax(ac[1:6]))
    return dict(period_frames=int(best), ac=round(float(ac[best]), 3),
                art_fps=round(fps / best, 2))


# ---------------------------------------------------------------- audio

def load_va():
    spec = importlib.util.spec_from_file_location("vocal_align", os.path.join(HERE, "vocal_align.py"))
    va = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(va)
    return va


def vocal_phrases(wav):
    va = load_va()
    a, sr = va.load(wav)
    dur = len(a) / sr
    cuts = va.boundaries(a, sr)
    edges = [0.0] + cuts + [dur]
    return [(va.vocal_onset(a, sr, edges[i], edges[i + 1]), va.vocal_offset(a, sr, edges[i], edges[i + 1]))
            for i in range(len(edges) - 1)], dur


def beat_grid(wav):
    import wave
    with wave.open(wav) as w:
        sr = w.getframerate()
        raw = w.readframes(w.getnframes())
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    hop = int(sr * 0.01)
    env = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2)) for i in range(0, len(x) - hop, hop)])
    env = env / (env.max() + 1e-9)
    onset = np.maximum(0, np.diff(env)); onset -= onset.mean()
    ac = np.correlate(onset, onset, "full")[len(onset) - 1:]
    lo, hi = int(100 / (190 / 60)), int(100 / (55 / 60))
    k = int(np.argmax(ac[lo:hi])) + lo
    bpm = round(6000.0 / k, 1)
    if bpm < 80: bpm *= 2
    if bpm > 160: bpm /= 2
    beat = 60.0 / bpm
    dur = len(x) / sr
    beats, t = [], 0.0
    while t < dur:
        i = int(t * 100)
        e = float(env[min(i, len(env) - 1):min(i + int(beat * 100), len(env))].mean())
        beats.append((round(t, 3), e))
        t += beat
    emax = max(b[1] for b in beats) or 1
    return bpm, beat, [(t, e / emax) for t, e in beats]


# ---------------------------------------------------------------- per reel

def measure(path, out_json, sheet_path=""):
    info = probe(path)
    W = 640
    H = int(round(W * info["h"] / info["w"] / 2) * 2)
    G = decode(path, W, H)
    RGB = decode(path, 320, int(round(320 * info["h"] / info["w"] / 2) * 2), "rgb24")
    fps = len(G) / info["duration"]
    band = art_band(G)
    sc = info["h"] / float(H)

    cands, d, hd, spread = cut_candidates(G, band, fps)
    cuts = classify_transition(G, band, cands, fps)
    bounds = [0] + [c["frame"] for c in cuts] + [len(G)]
    shots = shot_motion(G, band, bounds, fps)
    track = text_track(G, band, fps)
    events = text_events(track, fps, len(track), G, band)
    for e in events:
        e["bands_px"] = [int(round(v * sc)) for v in e["band_heights_px"]]
        e["box_px"] = [int(round(v * sc)) for v in e["box"]]

    tmp = os.path.join(os.path.dirname(os.path.abspath(out_json)) or ".", "_" + os.path.basename(out_json) + ".wav")
    os.makedirs(os.path.dirname(os.path.abspath(out_json)) or ".", exist_ok=True)
    audio_wav(path, tmp)
    phrases, adur = vocal_phrases(tmp)
    bpm, beat, beats = beat_grid(tmp)
    os.remove(tmp)

    for c in cuts:
        t, e = min(beats, key=lambda b: abs(b[0] - c["t"]))
        c["beat_off_ms"] = int(round((c["t"] - t) * 1000))
        c["beat_rel"] = round(e, 2)
    for e in events:
        # which sung phrase is this block on? the one its hold overlaps most. Matching by nearest onset
        # breaks as soon as one block is missed, and then every gap after it is wrong.
        best, bi = -1.0, None
        for i, (on, off) in enumerate(phrases):
            ov = min(e["out_t"], off + 0.25) - max(e["in_t"], on - 0.25)
            if ov > best:
                best, bi = ov, i
        if bi is not None and best > 0.05:
            on, off = phrases[bi]
            e["phrase"] = bi
            e["entry_gap_ms"] = int(round((e["in_t"] - on) * 1000))
            e["exit_gap_ms"] = int(round((e["out_t"] - off) * 1000))
    for i in range(len(events) - 1):
        events[i]["gap_to_next_ms"] = int(round((events[i + 1]["in_t"] - events[i]["out_t"]) * 1000))

    dur = info["duration"]
    up = sum(max(0.0, min(e["out_t"], dur) - e["in_t"]) for e in events)
    info["character"] = character_motion(G, band, fps)
    info.update(
        band_px=[int(round(band[0] * sc)), int(round(band[1] * sc))],
        text_measured_width_px=1280,
        cuts=cuts, shots=shots, text=events,
        text_up_share=round(up / dur, 3),
        effects=effect_frames(G, band, fps),
        grade=grade(G, RGB, band, fps),
        cadence=cadence(d, fps),
        bpm=bpm, beat=round(beat, 4),
        phrases=[[round(o, 3), round(f, 3)] for o, f in phrases],
    )
    json.dump(info, open(out_json, "w"), indent=1)
    if sheet_path:
        draw_sheet(path, info, sheet_path, G)
    return info


def draw_sheet(path, info, out, G, cols=6):
    from PIL import Image, ImageDraw
    W = 300
    ims = [Image.fromarray(G[i]).convert("RGB").resize((W, int(W * G.shape[1] / G.shape[2])))
           for i in range(0, len(G), max(1, len(G) // 24))]
    w, h = ims[0].size
    rows = (len(ims) + cols - 1) // cols
    pad, label = 4, 15
    canvas = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + label + pad) + pad), (17, 17, 17))
    d = ImageDraw.Draw(canvas)
    step = len(G) / len(ims) / info["frames_per_sec"] if False else None
    for i, im in enumerate(ims):
        x = pad + (i % cols) * (w + pad); y = pad + (i // cols) * (h + label + pad)
        canvas.paste(im, (x, y + label))
        d.text((x + 2, y + 2), f"{i*len(G)/len(ims)/ (len(G)/info['duration']):5.2f}s", fill=(255, 235, 60))
    canvas.save(out, quality=88)


# ---------------------------------------------------------------- aggregate

def pct(v, p):
    return round(float(np.percentile(v, p)), 3) if len(v) else None


def aggregate(files, rules_path):
    reels = [json.load(open(f)) for f in files]
    shot, off_ms, on_beat, kinds, smear, flash = [], [], [], [], [], []
    entry, exit_, hold, gap, rise, up, lines, hero, rest, steps, scale_span, slide = ([] for _ in range(12))
    for r in reels:
        for s in r["shots"]:
            shot.append(s["dur"])
        for c in r["cuts"]:
            kinds.append(c["kind"])
            if "beat_off_ms" in c:
                off_ms.append(abs(c["beat_off_ms"]))
                on_beat.append(abs(c["beat_off_ms"]) <= 80)
            if c["kind"] == "whip_smear":
                smear.append(c["smear_frames"])
            if c["kind"] == "white_flash":
                flash.append(c["flash_frames"])
        up.append(r["text_up_share"]); lines.append(len(r["text"]))
        for e in r["text"]:
            if "entry_gap_ms" in e:
                entry.append(e["entry_gap_ms"])
            if "exit_gap_ms" in e:
                exit_.append(e["exit_gap_ms"])
            hold.append(e["hold"]); rise.append(e["rise_frames"]); steps.append(e["steps"])
            scale_span.append(e["scale_span"]); slide.append(e["slide_span"])
            if "gap_to_next_ms" in e:
                gap.append(e["gap_to_next_ms"])
            for b in e["bands_px"]:
                (hero if b >= 60 else rest).append(b)
    nk = len(kinds) or 1
    rules = dict(
        source=dict(reels=len(reels), ids=sorted(os.path.basename(f).replace(".json", "") for f in files)),
        shot_len=dict(n=len(shot), min=round(min(shot), 3), p10=pct(shot, 10), median=pct(shot, 50),
                      p90=pct(shot, 90), max=round(max(shot), 3),
                      share_under_1_3=round(float(np.mean(np.array(shot) < 1.3)), 3),
                      share_under_0_7=round(float(np.mean(np.array(shot) < 0.7)), 3),
                      gate=[0.5, 2.6], median_gate=[1.1, 1.9]),
        cuts=dict(n=len(kinds), on_beat_share=round(float(np.mean(on_beat)), 3) if on_beat else None,
                  abs_offset_ms=dict(median=pct(off_ms, 50), p90=pct(off_ms, 90)),
                  gate_min_on_beat_share=0.55),
        transitions=dict(hard=round(kinds.count("hard") / nk, 3),
                         whip_smear=round(kinds.count("whip_smear") / nk, 3),
                         white_flash=round(kinds.count("white_flash") / nk, 3),
                         text_zoom=round(kinds.count("text_zoom") / nk, 3),
                         smear_frames=dict(median=pct(smear, 50) if smear else None,
                                           max=int(max(smear)) if smear else None),
                         flash_frames=dict(median=pct(flash, 50) if flash else None,
                                           max=int(max(flash)) if flash else None),
                         gate_min_whip_share=0.10),
        text=dict(lines_per_reel=dict(min=int(min(lines)), median=pct(lines, 50), max=int(max(lines))),
                  up_share=dict(min=round(min(up), 3), median=pct(up, 50), max=round(max(up), 3)),
                  entry_gap_ms=dict(n=len(entry), p10=pct(entry, 10), median=pct(entry, 50),
                                    p90=pct(entry, 90), min=int(min(entry)) if entry else None,
                                    max=int(max(entry)) if entry else None),
                  exit_gap_ms=dict(n=len(exit_), p10=pct(exit_, 10), median=pct(exit_, 50),
                                   p90=pct(exit_, 90), min=int(min(exit_)) if exit_ else None,
                                   max=int(max(exit_)) if exit_ else None),
                  hold_s=dict(p10=pct(hold, 10), median=pct(hold, 50), p90=pct(hold, 90)),
                  gap_to_next_ms=dict(p10=pct(gap, 10), median=pct(gap, 50), p90=pct(gap, 90)),
                  rise_frames=dict(p10=pct(rise, 10), median=pct(rise, 50), p90=pct(rise, 90)),
                  steps_median=pct(steps, 50),
                  scale_span=dict(median=pct(scale_span, 50), p90=pct(scale_span, 90)),
                  slide=dict(median=pct(slide, 50), p90=pct(slide, 90)),
                  hero_px=dict(p10=pct(hero, 10), median=pct(hero, 50), p90=pct(hero, 90)),
                  rest_px=dict(p10=pct(rest, 10), median=pct(rest, 50), p90=pct(rest, 90))),
    )
    json.dump(rules, open(rules_path, "w"), indent=1)
    print(json.dumps(rules, indent=1))
    return rules


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--sheet", default="")
    ap.add_argument("--aggregate", nargs="*", default=[])
    ap.add_argument("--rules", default="references/rhythm.json")
    a = ap.parse_args()
    if a.aggregate:
        aggregate(sorted(a.aggregate), a.rules)
        return
    if not a.video or not a.out:
        ap.error("give a video and --out, or --aggregate")
    info = measure(a.video, a.out, a.sheet)
    print(f'{os.path.basename(a.video)}: {info["w"]}x{info["h"]} {info["duration"]}s '
          f'{len(info["cuts"])} cuts, {len(info["shots"])} shots, {len(info["text"])} text blocks, '
          f'bpm {info["bpm"]}, {len(info["phrases"])} phrases, cadence 1/{info["cadence"]["period_frames"]}')


if __name__ == "__main__":
    main()
