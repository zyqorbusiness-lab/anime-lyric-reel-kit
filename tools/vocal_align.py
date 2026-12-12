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
import sys, os, json, wave, hashlib, argparse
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

def _envelope(a, sr, hop=0.01):
    h, w = int(sr * hop), int(sr * 0.04)
    idx = np.arange(0, max(1, len(a) - w), h)
    e = np.array([np.sqrt(np.mean(a[i:i + w] ** 2) + 1e-12) for i in idx], dtype=np.float32)
    k = max(1, int(0.05 / hop))
    return np.convolve(e, np.ones(k) / k, mode="same")


def _band(a, sr, lo=200.0, hi=4000.0):
    """Zero everything outside the vocal band. A kick and a bass line live below 200 Hz and never help."""
    if getattr(a, "ndim", 1) > 1:
        a = a.mean(axis=1)
    n = len(a)
    spec = np.fft.rfft(a)
    f = np.fft.rfftfreq(n, 1.0 / sr)
    spec[(f < lo) | (f > hi)] = 0.0
    return np.fft.irfft(spec, n).astype(np.float32)


def _contrast(sm, hop, win=1.2):
    """Level relative to its own slow floor: a valley is a dip against the music, not against silence.

    With a steady pad under the lines the absolute envelope never falls far, so an absolute depth test
    stops seeing phrase breaks. Dividing by a 1.2 s running mean makes the dip scale-free, which is what a
    ducked pad or a constant pad both leave behind.
    """
    k = max(3, int(win / hop))
    floor = np.convolve(sm, np.ones(k) / k, mode="same")
    return (sm / (floor + 1e-9)).astype(np.float32)


def _valleys(sm, hop, min_phrase, dur, rel=True):
    """Local minima of a 1-D level curve, deepest first, kept if they leave plausible phrases."""
    rad = int(0.25 / hop)
    cands = []
    for i in range(int(min_phrase / hop), len(sm) - int(min_phrase / hop)):
        lo, hi = max(0, i - rad), min(len(sm), i + rad + 1)
        peak = float(sm[lo:hi].max())
        if sm[i] <= sm[lo:hi].min() + 1e-9:
            depth = (peak - float(sm[i])) / (peak + 1e-9) if rel else (peak - float(sm[i]))
            cands.append((depth, i * hop))
    cands.sort(reverse=True)
    keep = []
    for depth, t in cands:
        if any(abs(t - c) < min_phrase for c in keep):
            continue
        edges = [0.0] + sorted(keep + [t]) + [dur]
        if min(b - a2 for a2, b in zip(edges, edges[1:])) < min_phrase:
            continue
        keep.append(t)
    return sorted(keep)


def boundary_variants(a, sr, hop=0.01, min_phrase=0.9, max_phrase=3.4):
    """Phrase boundaries under four readings of the same audio, most literal first.

    A constant or ducked music bed keeps the absolute envelope up in the gaps, and then the plain detector
    finds fewer valleys than the song has lines. It used to fail the run and blame the line list. These
    variants are cheap to compute and each is a legitimate reading:

      1 full band        the original detector, absolute level, deepest dips
      2 vocal band       same, but with everything outside 200-4000 Hz removed
      3 vocal contrast   vocal band, level divided by its own 1.2 s floor (a dip against the music)
      4 full contrast    the same relative test on the whole band

    `boundaries()` picks the reading whose phrase count matches the line count when it knows the count, and
    otherwise keeps the original behaviour, so nothing silently changes for audio that already worked.
    """
    dur = len(a) / sr
    out = []
    sm_full = _envelope(a, sr, hop)
    sm_band = _envelope(_band(a, sr), sr, hop)
    # reading 1 is the original detector, absolute depth and all: it must stay identical to what every
    # existing caller already gets.
    out.append(("full band", _valleys(sm_full, hop, min_phrase, dur, rel=False)))
    out.append(("vocal band 200-4000", _valleys(sm_band, hop, min_phrase, dur)))
    out.append(("vocal contrast", _valleys(_contrast(sm_band, hop), hop, min_phrase, dur)))
    out.append(("full contrast", _valleys(_contrast(sm_full, hop), hop, min_phrase, dur)))
    return out


def _mean_energy(a, sr, t0, t1):
    i0, i1 = max(0, int(t0 * sr)), min(len(a), int(t1 * sr))
    if i1 <= i0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(a[i0:i1])) + 1e-12))


def _phrase_threshold(a, sr, win=0.04):
    """The same bar phrases() uses: 12% of the 95th percentile of the smoothed envelope."""
    hop = 0.01
    h, w = int(sr * hop), int(sr * win)
    idx = np.arange(0, max(1, len(a) - w), h)
    e = np.array([np.sqrt(np.mean(a[i:i + w] ** 2) + 1e-12) for i in idx], dtype=np.float32)
    k = max(1, int(0.08 / hop))
    sm = np.convolve(e, np.ones(k) / k, mode="same")
    return max(0.12 * float(np.percentile(sm, 95)), 0.004)


def boundaries(a, sr, hop=0.01, min_phrase=0.9, max_phrase=3.4, n_hint=None):
    """Every phrase boundary the audio supports - no forced count.

    A song has music under every line, so quiet gaps are not phrase breaks; the dip where a line ends
    and the breath starts is. Boundaries are the deepest local minima of the smoothed envelope, and a
    boundary is only kept if it leaves plausible phrase lengths on both sides (0.9-3.4 s). Forcing the
    count to the number of lines hides a wrong line list - better to report the mismatch.

    `n_hint` is the number of lyric lines, when the caller knows it. It does not force the count: it only
    lets the caller pick which of the four readings to believe. Without a hint the original full-band
    reading is returned, which is the behaviour every existing caller already had.
    """
    def voiced_only(cuts):
        # A boundary between two silent stretches is not a phrase break: silence padded at the head or the
        # tail of a cut hook made this tool report 7 phrases for 3 tone bursts. Keep a boundary only when
        # the audio either side of it actually carries voice.
        edges = [0.0] + list(cuts) + [len(a) / float(sr)]
        keep = []
        for c in cuts:
            before = [e for e in edges if e < c]
            after = [e for e in edges if e > c]
            if not before or not after:
                continue
            b0, a1 = before[-1], after[0]
            if _mean_energy(a, sr, b0, c) > _phrase_threshold(a, sr) and \
               _mean_energy(a, sr, c, a1) > _phrase_threshold(a, sr):
                keep.append(c)
        return keep

    variants = [(n, voiced_only(c)) for n, c in boundary_variants(a, sr, hop, min_phrase, max_phrase)]
    if not n_hint:
        return variants[0][1]
    want = max(1, int(n_hint) - 1)
    for name, cuts in variants:
        if len(cuts) == want:
            return cuts
    # Nothing matches: fall back to the plain reading, never to a "closer" one. Picking the nearest count
    # looked helpful and was not - on the lyrics lane's fixture it chose a reading with 13 boundaries for a
    # 13-line song and refused a run the plain reading had already got right.
    return variants[0][1]


def vocal_onset(a, sr, t0, t1, hop=0.01):
    """Where the voice actually starts inside a phrase window.

    Phrase boundaries come from energy valleys, and a valley sits in the GAP before the line, so using the
    boundary as the line start puts the text on screen before the word is sung. This walks into the window
    and returns the attack: the last quiet frame before the envelope climbs to 30% of the phrase peak.
    """
    h, w = int(sr * hop), int(sr * 0.04)
    i0, i1 = int(t0 / hop), min(int(t1 / hop), int(len(a) / sr / hop))
    seg = _band(a[i0 * h:i1 * h], sr)   # a bed under the voice would otherwise keep the level up
    if seg.size < w * 2:
        return t0
    e = np.array([np.sqrt(np.mean(seg[i:i + w] ** 2) + 1e-12) for i in range(0, len(seg) - w, h)])
    k = max(1, int(0.03 / hop))
    sm = np.convolve(e, np.ones(k) / k, mode="same")
    peak = float(np.percentile(sm, 95)) or 1.0
    floor = float(np.percentile(sm, 10))          # whatever the music is holding up between words
    loud = np.where(sm >= floor + 0.30 * (peak - floor))[0]
    if loud.size == 0:
        return t0
    i = int(loud[0])
    while i > 0 and sm[i] > floor + 0.15 * (peak - floor):
        i -= 1
    return round(t0 + i * hop, 3)

def vocal_offset(a, sr, t0, t1, hop=0.01):
    """Where the voice stops inside a phrase window.

    The next valley is not the end of the sung word - it is the gap after it, and cutting the text there
    makes the last word vanish early. This returns the last frame of the phrase that is still voiced.
    """
    h, w = int(sr * hop), int(sr * 0.04)
    i0, i1 = int(t0 / hop), min(int(t1 / hop), int(len(a) / sr / hop))
    seg = _band(a[i0 * h:i1 * h], sr)   # same reason: the bed must not hold the offset out to the edge
    if seg.size < w * 2:
        return t1
    e = np.array([np.sqrt(np.mean(seg[i:i + w] ** 2) + 1e-12) for i in range(0, len(seg) - w, h)])
    k = max(1, int(0.03 / hop))
    sm = np.convolve(e, np.ones(k) / k, mode="same")
    peak = float(np.percentile(sm, 95)) or 1.0
    floor = float(np.percentile(sm, 10))
    voiced = np.where(sm >= floor + 0.20 * (peak - floor))[0]
    if voiced.size == 0:
        return t1
    return round(t0 + int(voiced[-1]) * hop + 0.04, 3)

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
    ap.add_argument("--song", dest="title", default="",
                    help="song title to record in the meta file")
    ap.add_argument("--lead", type=float, default=0.0,
                    help="seconds of deliberate lead before the vocal onset (default 0 - word and text together)")
    ap.add_argument("--tail", type=float, default=0.06,
                    help="seconds the text stays after the voice stops, so the last word does not vanish on the frame")
    a = ap.parse_args()

    raw = open(a.lines, encoding="utf-8").read()
    lines = [l.strip() for l in raw.splitlines() if l.strip() and not l.strip().startswith("#")]
    x, sr = load(a.song)
    dur = len(x) / sr
    variants = boundary_variants(x, sr)
    cuts = boundaries(x, sr, n_hint=len(lines))
    edges = [0.0] + cuts + [dur]
    ph = [(edges[i], edges[i + 1]) for i in range(len(edges) - 1)]
    if len(ph) != len(lines):
        # Two different problems produce the same refusal, and the old message blamed the line list for
        # both. The variants tell them apart: if a bed-masked reading finds more valleys than the plain one,
        # the music is hiding the gaps and the line list is probably fine.
        counts = [(name, len(c) + 1) for name, c in variants]
        plain = counts[0][1]
        best = max(c for _, c in counts)
        msg = [f"{a.song}: {len(ph)} sung phrases detected, but {len(lines)} lyric lines were given.",
               "Readings of the same audio (phrases found):"]
        used_name = next((name for name, n in counts if n == len(ph)), None)
        msg += [f"  {name:22s} {n:3d}" + ("   <- used" if name == used_name else "") for name, n in counts]
        if best > plain:
            msg += ["",
                    f"Diagnosis: the plain detector finds {plain} phrases, but with the music bed removed or",
                    f"relative to it, the same audio yields {best}. The gaps between lines are being filled by",
                    "music, so the phrase count is short - the line list is probably fine.",
                    "Fix the audio, not the list: use a stem with the bed quieter, low-pass the bed, or cut the",
                    "hook where the arrangement thins. A pad that ducks in the gaps is enough to fix it."]
        else:
            msg += ["",
                    f"Diagnosis: every reading agrees on {plain} phrases, so this is most likely the line list,",
                    "not the audio - a line is missing, doubled, or two lines belong on one phrase. Split or",
                    "merge the source list to match the song's own phrasing."]
        msg += ["", f"Detected phrases from the {'most complete' if best > plain else 'plain'} reading:"]
        ref = max(variants, key=lambda v: len(v[1]))[1] if best > plain else cuts
        ref_edges = [0.0] + ref + [dur]
        msg += [f"  {i+1:2d}  {s0:5.2f} - {s1:5.2f}" for i, (s0, s1) in enumerate(zip(ref_edges, ref_edges[1:]))]
        sys.exit("\n".join(msg))

    out = []; onsets = []; offsets = []
    for i, (ln, (s, t)) in enumerate(zip(lines, ph)):
        words = ln.split()
        hero = " ".join(words[:2]) if len(words) > 2 else " ".join(words[:1])
        rest = " ".join(words[len(hero.split()):])
        on = vocal_onset(x, sr, s, t)
        off = vocal_offset(x, sr, s, t)
        onsets.append(on); offsets.append(off)
        start = max(0.0, on + a.lead)
        end = off + a.tail
        if i + 1 < len(ph):
            nxt = vocal_onset(x, sr, ph[i + 1][0], ph[i + 1][1])
            end = min(end, nxt - 0.02)
        out.append(f"{start:.2f}|{end:.2f}|{hero}|{rest}")
    open(a.out, "w", encoding="utf-8").write("\n".join(out) + "\n")

    h = hashlib.sha256(open(a.song, "rb").read()).hexdigest()
    meta = dict(song=a.song, title=a.title or os.path.basename(a.song),
                audio_sha256=h, phrases=len(ph), lines=len(lines),
                method="energy-valley phrase boundaries, one line per phrase, in order",
                boundaries=[round(c, 2) for c in cuts],
                onsets=[round(o, 2) for o in onsets],
                offsets=[round(o, 2) for o in offsets], lead=a.lead, tail=a.tail)
    if a.meta:
        json.dump(meta, open(a.meta, "w"), indent=1)
    print(f"{a.out}: {len(out)} lines on {len(ph)} sung phrases "
          f"({ph[0][0]:.2f}-{ph[-1][1]:.2f}s of {len(x)/sr:.2f}s)")

if __name__ == "__main__":
    main()
