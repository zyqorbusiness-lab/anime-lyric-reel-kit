#!/usr/bin/env python3
"""Put real lyric lines on the real vocal.

usage: vocal_align.py song.wav lines.txt --out lyrics.txt [--meta lyrics.json] [--song "Title"]

`lines.txt` is the song's own lyric lines in singing order, one per line, plain text (no timings).
The tool finds the sung phrases in the audio - voiced regions separated by pauses - and places each line
on its own phrase, in order, so a line starts where that line is sung instead of on a generic beat grid.

It writes:
  --out    lyrics.txt in the kit's format: start|end|hero|rest
  --meta   lyrics.json: the song name, the audio's sha256, the phrase count and the method, so qc.py can
           later prove these words were timed against THIS track.

What it cannot do: it cannot read the words. If the line list is wrong, out of order, or belongs to another
song, the timings will still be self-consistent and the render will still be wrong. qc.py catches a swapped
track; only a human or an ASR pass can catch wrong words.
"""
import sys, json, wave, hashlib, argparse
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

def phrases(a, sr, hop=0.01, win=0.04):
    """Voiced regions separated by pauses, in seconds."""
    h, w = int(sr * hop), int(sr * win)
    idx = np.arange(0, max(1, len(a) - w), h)
    e = np.array([np.sqrt(np.mean(a[i:i + w] ** 2) + 1e-12) for i in idx], dtype=np.float32)
    k = max(1, int(0.08 / hop))
    sm = np.convolve(e, np.ones(k) / k, mode="same")
    thr = max(0.12 * float(np.percentile(sm, 95)), 0.004)
    voiced = sm > thr
    segs, start = [], None
    for i, v in enumerate(voiced):
        if v and start is None:
            start = i
        elif not v and start is not None:
            segs.append((start * hop, i * hop)); start = None
    if start is not None:
        segs.append((start * hop, len(voiced) * hop))
    # merge short gaps, drop clicks
    merged = []
    for s, t in segs:
        if merged and s - merged[-1][1] < 0.18:
            merged[-1] = (merged[-1][0], t)
        elif t - s >= 0.16:
            merged.append((s, t))
    if not merged:
        return []
    energy = [float(sm[int(s / hop):int(t / hop)].mean()) for s, t in merged]
    med = sorted(energy)[len(energy) // 2]
    return [(s, t) for (s, t), en in zip(merged, energy) if en >= 0.45 * med]

def boundaries(a, sr, n, hop=0.01):
    """N-1 phrase boundaries at the deepest energy valleys.

    Songs are not silence-separated: there is music under every line, so looking for quiet gaps finds
    one giant segment. What a singer does leave is a dip where the line ends and the breath starts, so
    the boundaries are the deepest local minima of the smoothed envelope, spaced at least 0.5 s apart.
    """
    h, w = int(sr * hop), int(sr * 0.04)
    idx = np.arange(0, max(1, len(a) - w), h)
    e = np.array([np.sqrt(np.mean(a[i:i + w] ** 2) + 1e-12) for i in idx], dtype=np.float32)
    k = max(1, int(0.05 / hop))
    sm = np.convolve(e, np.ones(k) / k, mode="same")
    rad = int(0.25 / hop)
    cands = []
    for i in range(int(0.5 / hop), len(sm) - int(0.5 / hop)):
        lo, hi = max(0, i - rad), min(len(sm), i + rad + 1)
        if sm[i] <= sm[lo:hi].min() + 1e-9:
            cands.append((float(sm[lo:hi].max()) - float(sm[i]), i * hop))
    cands.sort(reverse=True)
    chosen = []
    for _, t in cands:
        if all(abs(t - c) >= 0.5 for c in chosen):
            chosen.append(t)
        if len(chosen) == n - 1:
            break
    return sorted(chosen)

def fit_phrases(ph, n):
    """Make exactly n phrases: merge the closest neighbours, or split the longest."""
    ph = list(ph)
    while len(ph) > n:
        gaps = [(ph[i + 1][0] - ph[i][1], i) for i in range(len(ph) - 1)]
        _, i = min(gaps)
        ph[i] = (ph[i][0], ph[i + 1][1]); del ph[i + 1]
    while len(ph) < n and ph:
        i = max(range(len(ph)), key=lambda j: ph[j][1] - ph[j][0])
        s, t = ph[i]; mid = (s + t) / 2
        ph[i:i + 1] = [(s, mid), (mid, t)]
    return ph

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("song"); ap.add_argument("lines")
    ap.add_argument("--out", required=True); ap.add_argument("--meta", default="")
    ap.add_argument("--song", default="")
    ap.add_argument("--pad-in", type=float, default=0.05)
    ap.add_argument("--pad-out", type=float, default=0.12)
    a = ap.parse_args()

    raw = open(a.lines, encoding="utf-8").read()
    lines = [l.strip() for l in raw.splitlines() if l.strip() and not l.strip().startswith("#")]
    x, sr = load(a.song)
    dur = len(x) / sr
    cuts = boundaries(x, sr, len(lines))
    edges = [0.0] + cuts + [dur]
    ph = [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]
    if len(ph) != len(lines):
        sys.exit(f"could not find {len(cuts)+1} sung phrases in {a.song}")

    out = []
    for i, (ln, (s, t)) in enumerate(zip(lines, ph)):
        words = ln.split()
        hero = " ".join(words[:2]) if len(words) > 2 else " ".join(words[:1])
        rest = " ".join(words[len(hero.split()):])
        start = max(0.0, s + a.pad_in)
        end = t - a.pad_out
        if i + 1 < len(ph):
            end = min(end, ph[i + 1][0] - 0.06)
        out.append(f"{start:.2f}|{end:.2f}|{hero}|{rest}")
    open(a.out, "w", encoding="utf-8").write("\n".join(out) + "\n")

    h = hashlib.sha256(open(a.song, "rb").read()).hexdigest()
    meta = dict(song=a.song, title=a.song_title if hasattr(a, "song_title") else a.song,
                audio_sha256=h, phrases=len(ph), lines=len(lines),
                method="energy-valley phrase boundaries, one line per phrase, in order",
                boundaries=[round(c, 2) for c in cuts])
    if a.meta:
        json.dump(meta, open(a.meta, "w"), indent=1)
    print(f"{a.out}: {len(out)} lines on {len(ph)} sung phrases "
          f"({ph[0][0]:.2f}-{ph[-1][1]:.2f}s of {len(x)/sr:.2f}s)")

if __name__ == "__main__":
    main()
