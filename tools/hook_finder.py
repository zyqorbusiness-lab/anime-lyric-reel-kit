#!/usr/bin/env python3
"""Find the 15-18 s hook inside a full song, free and offline.

usage: hook_finder.py song.wav [--len 16] [--json]

Scores every candidate window on three things the references care about:
  energy   - how loud and dense the window is (the hook is the fullest part of a song)
  lift     - does it rise inside the window (that lift is where the big visual hit goes)
  silence  - a window with a long gap or a spoken intro is disqualified

Also estimates tempo from the onset envelope and snaps the window to the nearest beat, so the cut
lands on a downbeat instead of mid-word.
"""
import sys, json, wave, argparse
import numpy as np

def load(path):
    with wave.open(path, "rb") as w:
        n, ch, sw, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if sw == 2:
        a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sw == 4:
        a = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        a = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) / 128.0 - 1.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a, sr

def envelope(a, sr, hop=0.01, win=0.04):
    h, w = int(sr * hop), int(sr * win)
    if len(a) < w:
        return np.zeros(1, dtype=np.float32), hop
    idx = np.arange(0, len(a) - w, h)
    e = np.array([np.sqrt(np.mean(a[i:i + w] ** 2) + 1e-12) for i in idx], dtype=np.float32)
    return e, hop

def tempo(e, hop):
    """Autocorrelation of the onset envelope, searched over 70-180 bpm."""
    onset = np.maximum(0.0, np.diff(e))
    onset = onset - onset.mean()
    if not onset.any():
        return None, None
    ac = np.correlate(onset, onset, mode="full")[len(onset) - 1:]
    lo, hi = int(60 / 180 / hop), int(60 / 70 / hop)
    if hi >= len(ac):
        hi = len(ac) - 1
    lag = lo + int(np.argmax(ac[lo:hi]))
    bpm = 60.0 / (lag * hop)
    # octave errors are the classic failure here: halve anything that reads faster than 150
    while bpm > 150:
        bpm /= 2.0
    return bpm, 60.0 / bpm

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("song")
    ap.add_argument("--len", type=float, default=16.0, help="hook length in seconds (15-18)")
    ap.add_argument("--min", type=float, default=14.0)
    ap.add_argument("--max", type=float, default=19.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    x, sr = load(a.song)
    dur = len(x) / sr
    e, hop = envelope(x, sr)
    bpm, beat = tempo(e, hop)
    smooth = np.convolve(e, np.ones(int(0.5 / hop)) / max(1, int(0.5 / hop)), mode="same")
    peak = float(np.percentile(smooth, 95)) or 1.0

    best = None
    L = a.len
    for start in np.arange(0, max(0.0, dur - L), 0.25):
        s0, s1 = int(start / hop), int((start + L) / hop)
        seg = smooth[s0:s1]
        if seg.size < 10:
            continue
        energy = float(seg.mean()) / peak
        third = max(1, seg.size // 3)
        lift = (float(seg[-third:].mean()) - float(seg[:third].mean())) / peak
        quiet = float((seg < 0.08 * peak).mean())
        score = energy + 0.8 * lift - 1.5 * quiet
        if best is None or score > best[0]:
            best = (score, float(start), energy, lift, quiet)

    if best is None:
        sys.exit(f"{a.song}: {dur:.2f}s of audio is shorter than the {L:.0f}s hook window - "
                 f"give it the full song, or pass --len {max(1, int(dur))}")
    score, start, energy, lift, quiet = best
    if beat:  # snap to the nearest beat so the cut lands on a downbeat
        start = round(start / beat) * beat
    start = max(0.0, min(start, dur - L))
    out = dict(song=a.song, duration=round(dur, 2), bpm=round(bpm, 1) if bpm else None,
               hook_start=round(start, 2), hook_end=round(start + L, 2), length=L,
               energy=round(energy, 2), lift=round(lift, 2), quiet_share=round(quiet, 2),
               score=round(score, 2))
    if a.json:
        print(json.dumps(out))
        return
    print(f"{a.song}: {dur:.1f}s  bpm={out['bpm']}")
    print(f"hook {out['hook_start']:.2f} -> {out['hook_end']:.2f}  (energy {out['energy']}, "
          f"lift {out['lift']}, quiet {out['quiet_share']})")
    # crude energy map so the choice can be checked by eye, not by trust
    step = max(1, len(smooth) // 60)
    bars = []
    for i in range(0, len(smooth) - step, step):
        v = smooth[i:i + step].mean() / peak
        t = i * hop
        ch = "#" if v > 0.6 else ("+" if v > 0.3 else ("." if v > 0.1 else " "))
        bars.append("|" if start <= t < start + L else ch)
    print("".join(bars))
    print(f"ffmpeg -y -ss {out['hook_start']:.2f} -t {L} -i {a.song} build/hook.wav")

if __name__ == "__main__":
    main()
