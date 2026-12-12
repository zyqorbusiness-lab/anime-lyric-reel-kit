#!/usr/bin/env python3
"""Independent measurements for the audio stage: loudness, true peak, clipping, phase, fades, loop seam.

Everything here is measured from the decoded audio itself, with no reliance on what the mixer claims it did.
BS.1770-4 K-weighting uses the published 48 kHz coefficients, so the input is decoded to 48 kHz first.

usage (numbers for one file):
  audio_meter.py file.wav [--json]
"""
import argparse, json, math, subprocess, sys
import numpy as np

SR = 48000
# BS.1770-4 K-weighting, 48 kHz (the published coefficient sets)
_B1 = (np.array([1.53512485958697, -2.69169618940638, 1.19839281085285]),
       np.array([1.0, -1.69065929318241, 0.73248077421585]))
_B2 = (np.array([1.0, -2.0, 1.0]),
       np.array([1.0, -1.99004745483398, 0.99007225036621]))


def decode(path, sr=SR, mono=False):
    """Decode any ffmpeg-readable file to float32 (n, 2) at 48 kHz."""
    ac = "1" if mono else "2"
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", ac, "-ar", str(sr), "-"],
                       capture_output=True)
    if p.returncode != 0:
        raise SystemExit(f"decode failed: {path}: {p.stderr.decode()[-400:]}")
    x = np.frombuffer(p.stdout, dtype="<f4").astype(np.float64)
    if mono:
        return x.reshape(-1, 1)
    return x.reshape(-1, 2)


def _lfilter(b, a, x):
    """Direct-form-II transposed biquad. scipy if present, else a plain loop (same result)."""
    try:
        from scipy.signal import lfilter
        return lfilter(b, a, x)
    except Exception:
        n = len(x); y = np.empty(n, dtype=np.float64)
        b0, b1, b2 = b; a1, a2 = a[1], a[2]
        z1 = z2 = 0.0
        for i in range(n):
            v = x[i]
            y[i] = b0 * v + z1
            z1 = b1 * v - a1 * y[i] + z2
            z2 = b2 * v - a2 * y[i]
        return y


def kweight(x):
    """x: (n, ch) -> K-weighted, same shape."""
    out = np.empty_like(x)
    for c in range(x.shape[1]):
        y = _lfilter(_B1[0], _B1[1], x[:, c])
        out[:, c] = _lfilter(_B2[0], _B2[1], y)
    return out


def _ms_blocks(y, sr=SR, block=0.4, hop=0.1):
    """Mean square per 400 ms block, 75 % overlap, summed over channels (weights 1.0)."""
    n = int(block * sr); h = int(hop * sr)
    if len(y) < n:
        return np.array([float(np.mean(y ** 2)) if len(y) else 0.0])
    idx = np.arange(0, len(y) - n + 1, h)
    z = y ** 2
    c = np.concatenate([[0.0], np.cumsum(z.sum(axis=1))])
    return (c[idx + n] - c[idx]) / n


def loudness(x, sr=SR):
    """Integrated LUFS, LRA, short-term max, per BS.1770-4 with the standard gates."""
    y = kweight(x)
    z = _ms_blocks(y, sr)
    with np.errstate(divide="ignore"):
        l = -0.691 + 10 * np.log10(np.maximum(z, 1e-12))
    gated = l > -70.0
    if not gated.any():
        return dict(i=None, lra=None, st_max=None, blocks=len(l))
    rel = -0.691 + 10 * np.log10(float(np.mean(z[gated]))) - 10.0
    keep = gated & (l > rel)
    if not keep.any():
        keep = gated
    i_lufs = -0.691 + 10 * np.log10(float(np.mean(z[keep])))
    # LRA: 3 s window, 1 s hop, absolute -70, relative -20
    n = int(3.0 * sr); h = int(1.0 * sr)
    st = []
    if len(y) >= n:
        c = np.concatenate([[0.0], np.cumsum((y ** 2).sum(axis=1))])
        for s0 in range(0, len(y) - n + 1, h):
            st.append(float((c[s0 + n] - c[s0]) / n))
    st = np.array(st) if st else np.array([float(np.mean(y ** 2))])
    with np.errstate(divide="ignore"):
        sl = -0.691 + 10 * np.log10(np.maximum(st, 1e-12))
    sl = sl[sl > -70.0]
    lra = None
    if sl.size:
        rel20 = (-0.691 + 10 * np.log10(float(np.mean(10 ** ((sl + 0.691) / 10))))) - 20.0
        kept = sl[sl > rel20]
        if kept.size >= 2:
            lra = float(np.percentile(kept, 95) - np.percentile(kept, 10))
    return dict(i=round(float(i_lufs), 2), lra=round(lra, 2) if lra is not None else None,
                st_max=round(float(sl.max()), 2) if sl.size else None, blocks=int(len(l)))


def true_peak_db(x, factor=4, taps=32, windows=256):
    """4x oversampled peak, measured around the loudest windows (inter-sample peaks live there).

    Each window is interpolated on its own, and the head/tail of the result is thrown away: a slice
    convolved at its own edge rings, and that ring reads up to +0.8 dB high if it is kept.
    """
    mono = np.max(np.abs(x), axis=1) if x.ndim > 1 else np.abs(x)
    if mono.size == 0:
        return None
    pk = float(mono.max())
    if pk <= 0:
        return -120.0
    n = taps * factor + 1          # odd length, so the kernel has an exact centre tap
    t = (np.arange(n) - (n - 1) / 2.0) / factor
    h = np.sinc(t) * np.blackman(n)
    # normalise each polyphase branch to unity DC gain, so integer sample positions come back unchanged
    for p in range(factor):
        s = float(np.sum(h[p::factor]))
        if s:
            h[p::factor] /= s
    half = (n - 1) // 2          # upsampled samples discarded at each end of a window
    pad = taps * 2
    top = np.argsort(mono)[-windows:]
    best = 0.0
    seen = set()
    for i in top:
        s0 = max(0, int(i) - pad); s1 = min(len(x), int(i) + pad)
        key = (s0 // 8, s1 // 8)
        if key in seen:
            continue
        seen.add(key)
        seg = x[s0:s1]
        if len(seg) * factor <= 2 * half + 2:
            continue
        for c in range(seg.shape[1] if seg.ndim > 1 else 1):
            v = seg[:, c] if seg.ndim > 1 else seg
            up = np.zeros(len(v) * factor)
            up[::factor] = v
            y = np.convolve(up, h, mode="full")[half:half + len(up)]
            best = max(best, float(np.max(np.abs(y[half:len(y) - half]))))
    return round(20 * math.log10(max(best, 1e-12)), 2)


def sample_peak_db(x):
    pk = float(np.max(np.abs(x))) if x.size else 0.0
    return round(20 * math.log10(max(pk, 1e-12)), 2)


def clipped_runs(x, thresh=0.9995, min_run=3):
    """Counts runs of >= min_run samples pinned at full scale: that is clipping, not a loud transient."""
    runs = 0
    for c in range(x.shape[1]):
        hot = np.abs(x[:, c]) >= thresh
        if not hot.any():
            continue
        d = np.diff(np.concatenate([[0], hot.astype(np.int8), [0]]))
        starts = np.where(d == 1)[0]; ends = np.where(d == -1)[0]
        runs += int(np.sum((ends - starts) >= min_run))
    return runs


def dc_offset(x):
    return [round(float(np.mean(x[:, c])), 6) for c in range(x.shape[1])]


def correlation(x):
    if x.shape[1] < 2:
        return None
    l, r = x[:, 0], x[:, 1]
    if l.std() < 1e-9 or r.std() < 1e-9:
        return 1.0
    return round(float(np.corrcoef(l, r)[0, 1]), 3)


def frames_rms(x, frame=0.05, sr=SR):
    n = max(1, int(frame * sr))
    k = len(x) // n
    if k == 0:
        return np.array([float(np.sqrt(np.mean(x ** 2)))]), n
    seg = x[:k * n].reshape(k, n, x.shape[1])
    return np.sqrt((seg ** 2).mean(axis=(1, 2))), n


def silence_gaps(x, sr=SR, frame=0.05, floor_db=-60.0, min_gap=0.25):
    rms, n = frames_rms(x, frame, sr)
    with np.errstate(divide="ignore"):
        db = 20 * np.log10(np.maximum(rms, 1e-12))
    quiet = db < floor_db
    gaps, s = [], None
    for i, q in enumerate(quiet):
        if q and s is None:
            s = i
        elif not q and s is not None:
            gaps.append((s * frame, i * frame)); s = None
    if s is not None:
        gaps.append((s * frame, len(quiet) * frame))
    return [g for g in gaps if g[1] - g[0] >= min_gap]


def edge_stats(x, sr=SR, edge=0.003):
    """Head/tail behaviour: is there a declick fade, or a hard step that will click?"""
    n = max(1, int(edge * sr))
    pk = float(np.max(np.abs(x))) or 1e-9
    head = x[:n]; tail = x[-n:]
    d = np.abs(np.diff(x.mean(axis=1)))
    body = float(np.percentile(d[len(d) // 20: max(len(d) // 20 + 1, len(d) - len(d) // 20)], 99.9)) or 1e-9
    return dict(
        head_peak_db=round(20 * math.log10(max(float(np.max(np.abs(head))), 1e-12) / pk), 1),
        tail_peak_db=round(20 * math.log10(max(float(np.max(np.abs(tail))), 1e-12) / pk), 1),
        head_step=round(float(abs(x[0].mean())) / pk, 5),
        tail_step=round(float(abs(x[-1].mean())) / pk, 5),
        head_jump_ratio=round(float(np.max(np.abs(np.diff(x[:n].mean(axis=1)))) / body), 2) if n > 1 else 0.0,
        tail_jump_ratio=round(float(np.max(np.abs(np.diff(x[-n:].mean(axis=1)))) / body), 2) if n > 1 else 0.0,
    )


def loop_seam(x, sr=SR, win=0.2):
    """How continuous is end -> start if the reel loops? Level step and sample step at the seam."""
    n = max(1, int(win * sr))
    head = float(np.sqrt(np.mean(x[:n] ** 2))); tail = float(np.sqrt(np.mean(x[-n:] ** 2)))
    with np.errstate(divide="ignore"):
        level = 20 * math.log10(max(head, 1e-9) / max(tail, 1e-9))
    step = abs(float(x[0].mean()) - float(x[-1].mean()))
    pk = float(np.max(np.abs(x))) or 1e-9
    return dict(level_delta_db=round(level, 1), step=round(step / pk, 5),
                head_db=round(20 * math.log10(max(head, 1e-9)), 1),
                tail_db=round(20 * math.log10(max(tail, 1e-9)), 1))


def gain_estimate(mix, stem, sr=SR, frame=0.05):
    """Frame-wise least-squares gain of `stem` inside `mix`: g = <mix, stem> / <stem, stem>.

    Voice and music are uncorrelated, so projecting the mix onto the music stem recovers the music's own
    gain without trusting the mixer. That is how the ducking depth is verified from the files alone.
    """
    n = min(len(mix), len(stem))
    k = max(1, int(frame * sr))
    m = n // k
    if m == 0:
        return np.array([1.0]), np.array([0.0]), k
    mix = mix[:m * k].reshape(m, k, -1)
    stem = stem[:m * k].reshape(m, k, -1)
    num = (mix * stem).sum(axis=(1, 2))
    den = (stem * stem).sum(axis=(1, 2)) + 1e-12
    g = num / den
    resid = mix - stem * g[:, None, None]
    rr = np.sqrt((resid ** 2).mean(axis=(1, 2)))
    return g, rr, k


def analyse(path):
    x = decode(path)
    l = loudness(x)
    return dict(file=path, seconds=round(len(x) / SR, 3), channels=int(x.shape[1]),
                lufs=l["i"], lra=l["lra"], short_term_max=l["st_max"],
                true_peak=true_peak_db(x), sample_peak=sample_peak_db(x),
                clipped_runs=clipped_runs(x), dc=dc_offset(x), lr_corr=correlation(x),
                edges=edge_stats(x), seam=loop_seam(x),
                silence=[(round(a, 2), round(b, 2)) for a, b in silence_gaps(x)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = analyse(a.file)
    if a.json:
        print(json.dumps(r))
        return
    print(f"{r['file']}  {r['seconds']}s  {r['channels']}ch")
    print(f"  loudness  {r['lufs']} LUFS  (LRA {r['lra']} LU, short-term max {r['short_term_max']})")
    print(f"  peaks     true peak {r['true_peak']} dBTP, sample peak {r['sample_peak']} dBFS, "
          f"clipped runs {r['clipped_runs']}")
    print(f"  other     DC {r['dc']}, L/R corr {r['lr_corr']}, silence {r['silence']}")
    print(f"  edges     {r['edges']}")
    print(f"  seam      {r['seam']}")


if __name__ == "__main__":
    main()
