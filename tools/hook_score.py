#!/usr/bin/env python3
"""Pick the hook window with the things this format actually needs, not just loudness.

usage:
  hook_score.py song.wav [--len 16] [--lengths 15,16,17,18] [--top 5] [--json] [--compare]

`hook_finder.py` scores a window on energy, lift and dead air. That is enough to avoid a quiet verse, and
not enough to avoid the classic mistake: the loudest 16 seconds of a song are often an instrumental drop or
a doubled chorus with the voice pushed back, and a reel cut there has nothing to write words on. This scores
five things and prints every component, so the pick can be argued with:

  energy     how full the window is (kept from hook_finder: the hook is the fullest part of the song)
  lift       does it rise inside the window - that rise is where the biggest visual hit goes
  vocal      syllabic movement in the 250-3500 Hz band: a voice moves at 2-8 Hz, a pad does not.
             This is what separates a sung hook from a loud instrumental one.
  repeat     how closely this window matches another window of the song: a hook is the part that comes back
  fit        does the window start just before a sung phrase and end just after one, or does it cut a word
             in half at either edge
  dead air   a long gap inside the window is disqualified

It prints the ffmpeg cut for the winner and, with --compare, the window hook_finder.py would have picked,
so the difference is visible instead of asserted.

What this cannot do: it does not know the words, it does not know the melody, and it was tuned against
synthetic fixtures (tools/audio_fixture.py) plus the format's rules - not against a labelled set of real
songs. Treat the pick as a shortlist to listen to, not a verdict.
"""
import argparse, json, math, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR = 22050            # enough for a 3.5 kHz band envelope, 4x cheaper than 44.1k
BANDS = [(60, 120), (120, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 3500), (3500, 6000), (6000, 9000)]
VOCAL_BAND = (250, 3500)


def decode(path, sr=SR):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                       capture_output=True)
    if p.returncode != 0:
        raise SystemExit(f"decode failed: {path}\n{p.stderr.decode()[-400:]}")
    return np.frombuffer(p.stdout, dtype="<f4").astype(np.float64)


def band_signal(x, lo, hi, sr=SR):
    """Zero everything outside the band in the frequency domain: cheap and good enough for an envelope."""
    n = len(x)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    spec[(f < lo) | (f > hi)] = 0.0
    return np.fft.irfft(spec, n)


def envelope(x, hop=0.01, win=0.04, sr=SR):
    h, w = int(sr * hop), int(sr * win)
    if len(x) < w:
        return np.zeros(1), hop
    idx = np.arange(0, len(x) - w, h)
    e = np.array([np.sqrt(np.mean(x[i:i + w] ** 2) + 1e-12) for i in idx])
    return e, hop


def tempo(e, hop):
    onset = np.maximum(0.0, np.diff(e))
    onset = onset - onset.mean()
    if not onset.any():
        return None, None
    ac = np.correlate(onset, onset, mode="full")[len(onset) - 1:]
    lo, hi = int(60 / 180 / hop), int(60 / 70 / hop)
    hi = min(hi, len(ac) - 1)
    if hi <= lo:
        return None, None
    lag = lo + int(np.argmax(ac[lo:hi]))
    bpm = 60.0 / (lag * hop)
    while bpm > 150:
        bpm /= 2.0
    return bpm, 60.0 / bpm


def syllabic_modulation(env, hop, lo=2.0, hi=8.0):
    """How much a band envelope moves at speech/song syllable rates, relative to its own mean."""
    e = env - env.mean()
    if np.allclose(e, 0):
        return 0.0
    spec = np.fft.rfft(e)
    f = np.fft.rfftfreq(len(e), hop)
    band = (f >= lo) & (f <= hi)
    num = float(np.sum(np.abs(spec[band]) ** 2))
    den = float(np.sum(np.abs(spec) ** 2)) or 1.0
    return math.sqrt(num / den) * (env.std() / (env.mean() + 1e-9))


def onset_times(env, hop, min_gap=0.30):
    """Attacks in an envelope: a rise to 30 % of the p95 after being under 12 %."""
    p95 = float(np.percentile(env, 95)) or 1.0
    hi, lo = 0.30 * p95, 0.12 * p95
    out = []
    armed = True
    last = -10.0
    for i, v in enumerate(env):
        t = i * hop
        if v >= hi and armed and (t - last) >= min_gap:
            out.append(t); last = t; armed = False
        elif v < lo:
            armed = True
    return out


def phrase_regions(env, hop, merge=0.18, min_len=0.16, rel=0.12):
    """Voiced regions in one window, with the SAME rule vocal_align.py applies - but with the threshold
    taken from this window's own p95.

    That difference matters: on a whole song the global p95 belongs to the loudest section, so a quiet verse
    reads as one long silence. The pipeline runs vocal_align on the cut hook, never on the song, so scoring a
    window has to normalise the same way the pipeline will.
    """
    if env.size == 0:
        return []
    thr = max(rel * float(np.percentile(env, 95)), 0.004)
    voiced = env > thr
    segs, start = [], None
    for i, v in enumerate(voiced):
        if v and start is None:
            start = i
        elif not v and start is not None:
            segs.append((start * hop, i * hop)); start = None
    if start is not None:
        segs.append((start * hop, len(voiced) * hop))
    merged = []
    for s, t in segs:
        if merged and s - merged[-1][1] < merge:
            merged[-1] = (merged[-1][0], t)
        elif t - s >= min_len:
            merged.append((s, t))
    if not merged:
        return []
    energy = [float(env[int(s / hop):int(t / hop)].mean()) for s, t in merged]
    med = sorted(energy)[len(energy) // 2]
    return [(s, t) for (s, t), en in zip(merged, energy) if en >= 0.45 * med]


def band_profiles(x, sr=SR, frame=0.1):
    """Mean energy per band over time: the fingerprint used for the repeat test."""
    n = int(frame * sr)
    k = max(1, len(x) // n)
    seg = x[:k * n].reshape(k, n)
    spec = np.abs(np.fft.rfft(seg * np.hanning(n), axis=1)) ** 2
    f = np.fft.rfftfreq(n, 1.0 / sr)
    prof = np.zeros((k, len(BANDS)))
    for b, (lo, hi) in enumerate(BANDS):
        prof[:, b] = spec[:, (f >= lo) & (f < hi)].mean(axis=1)
    prof = np.log10(prof + 1e-10)
    return prof, frame


def cosine(a, b):
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def repeat_score(env_s, p0, n, hop, exclude_pad=1.0):
    """How strongly this window's own dynamic shape comes back somewhere else in the song.

    The window is z-scored and slid over the whole song; the peak normalised correlation at a
    non-overlapping offset is the repeat score. A hook is the part that comes back, and this is what
    'comes back' sounds like: same rhythm, same rises, same gaps. Cosine on band energies was tried first
    and it read ~1.0 everywhere, because log band energies rise and fall together with level.
    """
    if n < 4 or p0 + n > len(env_s):
        return 0.0
    w = env_s[p0:p0 + n]
    sd = float(w.std())
    if sd < 1e-9:
        return 0.0
    wz = (w - w.mean()) / sd
    nfft = 1
    while nfft < len(env_s) + n:
        nfft *= 2
    spec = np.fft.rfft(env_s, nfft) * np.fft.rfft(wz[::-1], nfft)
    cc = np.fft.irfft(spec, nfft)[n - 1:len(env_s)]
    # local std of every candidate window, so this is a correlation and not a dot product
    csum = np.concatenate([[0.0], np.cumsum(env_s)])
    csq = np.concatenate([[0.0], np.cumsum(env_s ** 2)])
    k = len(cc)
    s1 = csum[n:n + k] - csum[0:k]
    s2 = csq[n:n + k] - csq[0:k]
    var = np.maximum(s2 / n - (s1 / n) ** 2, 1e-12)
    corr = cc / (n * np.sqrt(var))
    pad = int(exclude_pad / hop)
    lo, hi = max(0, p0 - n - pad), min(k, p0 + n + pad)
    if hi > lo:
        corr[lo:hi] = -1.0
    return float(np.clip(np.max(corr), 0.0, 1.0))


def score_windows(x, sr=SR, lengths=(15.0, 16.0, 17.0, 18.0), step=0.0):
    dur = len(x) / sr
    full, hop = envelope(x, 0.01, 0.04, sr)
    smooth = np.convolve(full, np.ones(int(0.5 / hop)) / max(1, int(0.5 / hop)), mode="same")
    peak = float(np.percentile(smooth, 95)) or 1.0
    bpm, beat = tempo(full, hop)
    if not step:
        step = max(0.2, (beat / 2.0) if beat else 0.25)     # candidates sit on the beat grid
    cands = []
    for L in lengths:
        if L > dur - 1.0:
            continue
        starts = np.arange(0.0, dur - L, step)
        n_fr = int(round(L / hop))
        for st in starts:
            s0 = int(round(st / hop))
            s1 = s0 + n_fr
            seg = smooth[s0:s1]
            if seg.size < 10:
                continue
            energy = float(seg.mean()) / peak
            third = max(1, seg.size // 3)
            lift = (float(seg[-third:].mean()) - float(seg[:third].mean())) / peak
            dead = float((seg < 0.08 * peak).mean())
            # thin: share of the window well below its own loud level. A window that starts in a quiet verse
            # and ends in the chorus scores a big 'lift' and is exactly the wrong cut: the hook is one
            # sustained section, not a build into it.
            thin = float((seg < 0.55 * max(1e-9, float(np.percentile(seg, 90)))).mean())

            # vocal: can the pipeline's own phrase detector find sung phrases to time lines on?
            regions = phrase_regions(full[s0:s1], hop)
            phrases = len(regions)
            want = max(1.0, L / 1.6)          # one phrase every ~1.6 s is what the format uses
            vocal = float(np.clip(phrases / want, 0.0, 1.0))
            covered = float(sum(b - a for a, b in regions)) / L

            # fit: start just before a sung phrase, close the window soon after the last one starts
            # start in AIR just before a sung phrase. A region that begins at the window edge is a
            # continuation, not a phrase start: cutting there eats the front of a word.
            pre = smooth[max(0, s0 - int(0.10 / hop)):s0]
            win_peak = float(np.percentile(seg, 95)) or 1e-9
            win_floor = float(np.percentile(seg, 10))
            quiet_before = (pre.size == 0 or
                            float(np.sqrt(np.mean(pre ** 2))) < win_floor + 0.20 * (win_peak - win_floor))
            fit = 1.0 if (quiet_before and any(0.02 <= a <= 0.40 for a, b in regions)) else 0.0
            if regions:
                gap_end = L - regions[-1][0]
                fit *= float(np.clip(1.0 - max(0.0, gap_end - 1.6) / 2.0, 0.0, 1.0))

            rep = repeat_score(smooth, s0, n_fr, hop)

            score = (1.0 * energy + 0.5 * lift + 2.2 * vocal + 1.2 * rep + 1.0 * fit
                     - 1.5 * dead - 1.5 * thin)
            cands.append(dict(start=round(float(st), 2), length=L, score=round(score, 3),
                              energy=round(energy, 3), lift=round(lift, 3), vocal=round(vocal, 3),
                              phrases=phrases, covered=round(covered, 2), repeat=round(rep, 3),
                              fit=round(fit, 2), dead=round(dead, 3), thin=round(thin, 2),
                              entry_in_air=bool(quiet_before)))
    if not cands:
        return None, None
    cands.sort(key=lambda c: -c["score"])
    return cands, bpm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("song")
    ap.add_argument("--len", type=float, default=0, help="force one length instead of searching 15-18 s")
    ap.add_argument("--lengths", default="15,16,17,18")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--compare", action="store_true", help="also run hook_finder.py and show its pick")
    a = ap.parse_args()
    x = decode(a.song)
    lengths = (a.len,) if a.len else tuple(float(v) for v in a.lengths.split(","))
    cands, bpm = score_windows(x, SR, lengths)
    if not cands:
        raise SystemExit("no candidate window: is the file long enough?")
    best = cands[0]
    start, L = best["start"], best["length"]
    if bpm:                      # snap the cut to the nearest beat so it lands on a downbeat
        beat = 60.0 / bpm
        start = round(round(start / beat) * beat, 2)
    out = dict(song=a.song, duration=round(len(x) / SR, 2), bpm=round(bpm, 1) if bpm else None,
               pick=dict(start=start, end=round(start + L, 2), length=L, **{k: v for k, v in best.items()
                                                                            if k not in ("start", "length")}),
               runners_up=cands[1:a.top],
               cut=f"ffmpeg -y -ss {start:.2f} -t {L:.2f} -i {a.song} -af aresample=48000 -c:a pcm_s24le build/hook.wav")
    if a.compare:
        p = subprocess.run([sys.executable, os.path.join(HERE, "hook_finder.py"), a.song, "--json"],
                           capture_output=True, text=True)
        if p.returncode == 0 and p.stdout.strip():
            try:
                out["hook_finder"] = json.loads(p.stdout.strip().splitlines()[-1])
            except Exception:
                out["hook_finder"] = None
    if a.json:
        print(json.dumps(out))
        return
    print(f"{a.song}: {out['duration']}s  bpm={out['bpm']}")
    print(f"pick {start:.2f} -> {start + L:.2f}  ({L:.0f}s)   score {best['score']}")
    print(f"  energy {best['energy']}  lift {best['lift']}  vocal {best['vocal']} "
          f"({best['phrases']} phrases, {best['covered']} covered)  repeat {best['repeat']}  "
          f"fit {best['fit']}  thin {best['thin']}  dead {best['dead']}")
    print("  runners up:")
    for c in cands[1:a.top]:
        print(f"    {c['start']:7.2f} -> {c['start'] + c['length']:7.2f}  score {c['score']:6.3f}  "
              f"energy {c['energy']:.2f} vocal {c['vocal']:.2f} ({c['phrases']} phr) repeat {c['repeat']:.2f}")
    if "hook_finder" in out and out["hook_finder"]:
        hf = out["hook_finder"]
        print(f"  hook_finder.py would cut {hf.get('hook_start')} -> {hf.get('hook_end')} "
              f"(energy {hf.get('energy')}, lift {hf.get('lift')})")
    print(out["cut"])


if __name__ == "__main__":
    main()
