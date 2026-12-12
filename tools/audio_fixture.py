#!/usr/bin/env python3
"""Synthetic audio fixtures, so every audio number in this kit can be re-measured offline.

The repo ships no audio (songs are copyrighted and `*.wav` is gitignored), which is why the audio stage
could not be measured at all. These fixtures are deterministic: same seed, same bytes, so a measurement
quoted in a run log can be reproduced by anyone.

usage:
  audio_fixture.py hook  --out build/hook04.wav        # 17.5 s hook, 13 sung phrases on a music bed
  audio_fixture.py song  --out build/song.wav          # 91.2 s song with a known chorus and a known trap
  audio_fixture.py voice --out build/voice.wav         # 17 s spoken-ish track, for the ducking test

`song` also writes a sidecar JSON next to the wav (default <out>.json) with the ground truth: the chorus
window, the loud instrumental drop that has no vocal, and the bpm. That is what hook_score.py is scored
against; it is not a claim about real songs, only a check that the scorer prefers a sung hook over a loud
instrumental one.
"""
import argparse, json, wave
import numpy as np

SR = 44100


def _rng(seed):
    return np.random.default_rng(seed)


def _env(n, attack, release, sr=SR):
    e = np.ones(n, dtype=np.float32)
    a = max(1, int(attack * sr)); r = max(1, int(release * sr))
    a = min(a, n); r = min(r, n)
    e[:a] = np.linspace(0.0, 1.0, a, dtype=np.float32) ** 0.6
    e[-r:] *= np.linspace(1.0, 0.0, r, dtype=np.float32) ** 0.8
    return e


def _saw(f0, n, sr=SR, harmonics=8):
    t = np.arange(n, dtype=np.float32) / sr
    s = np.zeros(n, dtype=np.float32)
    for k in range(1, harmonics + 1):
        s += (np.sin(2 * np.pi * k * f0 * t) / k).astype(np.float32)
    return s


def _pad(chord, dur, sr=SR, detune=0.004):
    """A soft chord pad: every chord tone as three detuned sines. Stereo-ised by the caller."""
    n = int(dur * sr)
    s = np.zeros(n, dtype=np.float32)
    for f in chord:
        for d in (-detune, 0.0, detune):
            s += np.sin(2 * np.pi * f * (1 + d) * np.arange(n, dtype=np.float32) / sr).astype(np.float32)
    s /= (3.0 * max(1, len(chord)))
    return s * _env(n, 0.12, 0.25)


def _kick(sr=SR, dur=0.28, f0=110.0, f1=48.0):
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    f = f1 + (f0 - f1) * np.exp(-t * 28.0)
    ph = 2 * np.pi * np.cumsum(f) / sr
    return (np.sin(ph) * np.exp(-t * 9.0)).astype(np.float32)


def _noise_hit(rng, sr=SR, dur=0.08, decay=60.0, hp=0.0):
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    x = rng.standard_normal(n).astype(np.float32) * np.exp(-t * decay)
    if hp > 0:  # crude one-pole high-pass so a hat is not a thump
        y = np.empty_like(x); acc = 0.0
        for i in range(n):
            acc = hp * acc + (1 - hp) * x[i]; y[i] = x[i] - acc
        x = y
    return x


def vocal_phrase(rng, dur, f0, sr=SR, breath=0.02):
    """A sung phrase: a formant-filtered harmonic stack with vibrato, an attack and a consonant."""
    n = int(dur * sr)
    t = np.arange(n, dtype=np.float32) / sr
    vib = 1.0 + 0.010 * np.sin(2 * np.pi * 5.4 * t + rng.uniform(0, 6.28))
    ph = 2 * np.pi * np.cumsum(f0 * vib) / sr
    formants = ((650, 1.0, 110), (1180, 0.55, 130), (2650, 0.28, 180))
    s = np.zeros(n, dtype=np.float32)
    for k in range(1, 30):
        fk = k * f0
        if fk > 5200:
            break
        amp = sum(g * np.exp(-((fk - fc) ** 2) / (2 * bw * bw)) for fc, g, bw in formants)
        if amp > 1e-3:
            s += (amp * np.sin(k * ph)).astype(np.float32)
    s /= max(1e-6, float(np.max(np.abs(s))))
    s *= _env(n, 0.045, 0.10)
    c = int(0.035 * sr)
    if c > 2:
        s[:c] += _noise_hit(rng, dur=0.035, decay=90.0, hp=0.55)[:c] * 0.25
    s += rng.standard_normal(n).astype(np.float32) * breath * s.max()
    return s.astype(np.float32)


def _add(dst, src, at, gain=1.0):
    """Add src into dst at sample index `at`, clipped to the destination."""
    s0 = max(0, int(at))
    s1 = min(len(dst), s0 + len(src))
    if s1 > s0:
        dst[s0:s1] += src[:s1 - s0] * gain


def _bed(dur, bpm, chords, sr=SR, seed=3, kick=True, hats=True, bass=True, gain=1.0):
    """Music bed: pad + kick + hats + bass, on a beat grid."""
    rng = _rng(seed)
    n = int(dur * sr)
    out = np.zeros(n, dtype=np.float32)
    beat = 60.0 / bpm
    bar = beat * 4
    i = 0
    while i * bar < dur:
        ch = chords[i % len(chords)]
        seg = _pad(ch, min(bar, dur - i * bar), sr=sr)
        _add(out, seg, i * bar * sr)
        i += 1
    if bass:
        i = 0
        while i * beat < dur:
            f = chords[int(i * beat / bar) % len(chords)][0] / 2.0
            note = _saw(f, int(beat * 0.9 * sr), sr=sr, harmonics=4) * _env(int(beat * 0.9 * sr), 0.01, 0.12)
            _add(out, note, i * beat * sr, 0.35)
            i += 1
    if kick:
        k = _kick(sr=sr)
        i = 0
        while i * beat < dur:
            _add(out, k, i * beat * sr, 0.9)
            i += 1
    if hats:
        i = 0
        while i * beat / 2 < dur:
            h = _noise_hit(rng, dur=0.05, decay=90.0, hp=0.75) * (0.16 if i % 2 else 0.1)
            _add(out, h, i * beat / 2 * sr)
            i += 1
    return out * gain


def _place(dst, src, at, sr=SR, gain=1.0):
    s0 = int(round(at * sr))
    s1 = min(len(dst), s0 + len(src))
    if s1 > s0:
        dst[s0:s1] += src[:s1 - s0] * gain


def _stereo(mono, sr=SR, width=0.0, seed=0):
    """Mono -> stereo. width 0 = dead centre; >0 spreads the sides with a short decorrelation delay."""
    rng = _rng(seed)
    l = mono.copy()
    r = mono.copy()
    if width > 0:
        d = max(1, int(width * 0.002 * sr))
        r[d:] = mono[:-d] * 0.85 + mono[d:] * 0.15
        l = mono * (1.0 - 0.1 * width)
    return np.stack([l, r], axis=1)


def _write(path, x, sr=SR):
    x = np.clip(x, -1.0, 1.0)
    pcm = (x * 32767.0).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(x.shape[1] if x.ndim > 1 else 1)
        w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm.tobytes())


HOOK_PHRASES = [
    # (onset, offset, f0) - 13 sung phrases with 0.28 s of air between them, so every phrase boundary is a
    # real energy valley and the aligner can count them. Onsets are 1.30 s apart (100 bpm, 16th phrasing),
    # close to the timings in examples/example-04/lyrics.json. The last phrase ends at 16.74 s, inside the
    # 16.96 s of example-05, so the reel's out point lands in air and not in the middle of a word.
    (0.12, 1.14, 233.1), (1.42, 2.44, 220.0), (2.72, 3.74, 246.9), (4.02, 5.04, 233.1),
    (5.32, 6.34, 261.6), (6.62, 7.64, 233.1), (7.92, 8.94, 220.0), (9.22, 10.24, 246.9),
    (10.52, 11.54, 261.6), (11.82, 12.84, 233.1), (13.12, 14.14, 220.0), (14.42, 15.44, 246.9),
    (15.72, 16.74, 233.1),
]


def make_hook(seed=11, dur=17.5, bpm=100.0, peak=0.62):
    """17.5 s of song: music bed under 13 sung phrases. Peak-normalised so a loudness stage has work to do."""
    rng = _rng(seed)
    chords = [[220.0, 261.6, 329.6], [196.0, 246.9, 293.7], [174.6, 220.0, 261.6], [196.0, 246.9, 293.7]]
    mono = _bed(dur, bpm, chords, seed=seed, gain=0.09)
    for (on, off, f0) in HOOK_PHRASES:
        ph = vocal_phrase(rng, off - on, f0, breath=0.015)
        _place(mono, ph, on, gain=1.10)
    mono = mono / max(1e-6, float(np.max(np.abs(mono)))) * peak
    return _stereo(mono, width=0.6, seed=seed + 1)


VERSE_CHORDS = [[220.0, 261.6, 329.6], [174.6, 220.0, 261.6], [261.6, 329.6, 392.0], [196.0, 246.9, 293.7]]
CHORUS_CHORDS = [[174.6, 220.0, 261.6], [196.0, 246.9, 293.7], [220.0, 261.6, 329.6], [220.0, 261.6, 329.6]]
DROP_CHORDS = [[110.0, 164.8, 220.0], [98.0, 146.8, 196.0]]


def make_song(seed=21, bpm=100.0):
    """91.2 s: intro / verse / CHORUS / verse / loud instrumental DROP / CHORUS again / outro.

    Ground truth for the hook scorer: the chorus is the sung hook, it comes back at 64.8 s, and the drop at
    50.4 s is louder than the chorus but has no voice in it. A scorer that only reads energy picks the drop.
    The chorus and the drop also use different chords, so a repeat test has something to find.
    """
    rng = _rng(seed)
    beat = 60.0 / bpm
    total = 91.2
    x = np.zeros(int(total * SR), dtype=np.float32)

    def section(t0, t1, gain, chords, kick=True, hats=True, bass=True):
        d = t1 - t0
        seg = _bed(d, bpm, chords, seed=seed + int(t0), kick=kick, hats=hats, bass=bass, gain=gain)
        _place(x, seg, t0, gain=1.0)

    def melody(t0, t1, step, f0s, gain=0.5):
        t = t0
        k = 0
        while t < t1 - 0.2:
            d = min(step, t1 - t)
            f0 = f0s[k % len(f0s)]
            ph = vocal_phrase(rng, d * 0.8, f0, breath=0.012)
            _place(x, ph, t, gain=gain)
            t += d; k += 1

    section(0.0, 7.2, 0.10, VERSE_CHORDS, kick=False, hats=False, bass=False)      # intro: pad only
    section(7.2, 21.6, 0.10, VERSE_CHORDS)                                        # verse 1
    melody(7.2, 21.6, 1.2, [220.0, 246.9, 233.1], gain=0.55)                      # sparse vocal
    section(21.6, 40.8, 0.11, CHORUS_CHORDS)                                      # CHORUS 1
    melody(21.6, 40.8, 1.2, [261.6, 233.1, 220.0, 246.9], gain=0.95)              # dense vocal
    section(40.8, 50.4, 0.10, VERSE_CHORDS)                                       # verse 2
    melody(40.8, 50.4, 1.2, [220.0, 233.1], gain=0.55)
    section(50.4, 64.8, 0.55, DROP_CHORDS)                                        # DROP: loud, no vocal
    section(64.8, 84.0, 0.11, CHORUS_CHORDS)                                      # CHORUS 2 (same as 1)
    melody(64.8, 84.0, 1.2, [261.6, 233.1, 220.0, 246.9], gain=0.95)
    section(84.0, 91.2, 0.10, VERSE_CHORDS, kick=False, bass=False)               # outro
    x = x / max(1e-6, float(np.max(np.abs(x)))) * 0.66
    st = _stereo(x, width=0.6, seed=seed + 1)
    truth = dict(bpm=bpm, duration=total, chorus=[21.6, 40.8], chorus_repeat=[64.8, 84.0],
                 drop=[50.4, 64.8], hook_len=16.0,
                 note="synthetic ground truth: the hook is the sung chorus, the drop is louder but has no voice")
    return st, truth


def make_voice(seed=31, dur=17.0, peak=0.5):
    """A spoken-ish track: bursts of formant noise with pauses, centred, for the ducking test."""
    rng = _rng(seed)
    x = np.zeros(int(dur * SR), dtype=np.float32)
    t = 0.6
    while t < dur - 0.8:
        d = float(rng.uniform(0.35, 0.9))
        f0 = float(rng.uniform(110, 150))
        seg = vocal_phrase(rng, d, f0, breath=0.06)
        seg = seg * np.linspace(1.0, 0.85, len(seg), dtype=np.float32)
        _place(x, seg, t, gain=0.9)
        t += d + float(rng.uniform(0.25, 0.7))
    x = x / max(1e-6, float(np.max(np.abs(x)))) * peak
    return _stereo(x, width=0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["hook", "song", "voice"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    if a.kind == "hook":
        _write(a.out, make_hook(seed=a.seed or 11))
        print(f"{a.out}: 17.5 s hook, {len(HOOK_PHRASES)} sung phrases, 100 bpm, peak 0.62")
    elif a.kind == "song":
        st, truth = make_song(seed=a.seed or 21)
        _write(a.out, st)
        meta = a.out.rsplit(".", 1)[0] + ".json"
        json.dump(truth, open(meta, "w"), indent=1)
        print(f"{a.out}: {truth['duration']} s song, chorus {truth['chorus']}, drop {truth['drop']}")
        print(f"{meta}: ground truth")
    else:
        _write(a.out, make_voice(seed=a.seed or 31))
        print(f"{a.out}: 17 s voice track")


if __name__ == "__main__":
    main()
