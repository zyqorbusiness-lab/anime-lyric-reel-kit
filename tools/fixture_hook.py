#!/usr/bin/env python3
"""Write a stand-in hook wav so the pipeline can be run with no song on disk.

usage: fixture_hook.py --out build/hook.wav [--phrases 13] [--dur 17.5] [--sr 22050]

The repo ships no audio: `build/*.wav` is gitignored and every example plan points at
`build/hook0N.wav`, so a fresh clone cannot run any stage that touches the track. This writes a
deterministic stand-in with the same shape the kit's detector expects - a steady bed with N louder
phrases separated by dips - so vocal_align, beatmap, captions, assemble and qc can all be exercised
end to end before a real song exists.

THIS IS NOT A SONG AND A REEL MADE WITH IT IS NOT AN EDIT. It proves the plumbing (phrase count,
gate wiring, render, loudness), nothing about the words, because there are no words. Every plan
built on a fixture hook is a layout test; keep `plan.fixture` off so qc still runs the lyric gate,
and never ship the output.
"""
import argparse
import sys
import os
import wave
import numpy as np

BED = 0.035          # music under every line, so a gap is a dip and not silence
PHRASE = 0.42        # the "voice"
GAP = 0.24           # breath between phrases
RAMP = 0.015         # attack/release, so the onset detector has a real edge to find


def envelope(dur, phrases, sr, seed=3):
    """Amplitude envelope: steady bed, N phrase blocks with ramps, dips between them."""
    rng = np.random.default_rng(seed)
    gap_n = max(0, phrases - 1)
    # phrase lengths jittered a little so the cut rhythm is not a metronome
    body = dur - gap_n * GAP
    if body <= 0:
        sys.exit(f"--dur {dur}s cannot hold {phrases} phrases with {GAP}s gaps")
    w = rng.uniform(0.85, 1.15, size=phrases)
    w = w / w.sum() * body
    if w.min() < 0.9:
        sys.exit(f"phrase length {w.min():.2f}s is under the 0.9s floor the detector needs; "
                 f"raise --dur or lower --phrases")
    env = np.full(int(round(dur * sr)), BED, dtype=np.float32)
    t = 0.0
    for i, d in enumerate(w):
        s, e = int(round(t * sr)), int(round((t + d) * sr))
        n = e - s
        blk = np.full(n, PHRASE, dtype=np.float32)
        r = max(1, int(RAMP * sr))
        blk[:r] = np.linspace(BED, PHRASE, r)
        blk[-r:] = np.linspace(PHRASE, BED, r)
        env[s:e] = blk
        t += d + GAP
    return env


def carrier(n, sr, seed=5):
    """Steady-amplitude tone stack: no tremolo, so the only envelope minima are the phrase dips."""
    t = np.arange(n, dtype=np.float32) / sr
    x = (0.60 * np.sin(2 * np.pi * 196.0 * t)
         + 0.25 * np.sin(2 * np.pi * 294.0 * t)
         + 0.15 * np.sin(2 * np.pi * 392.0 * t))
    return x.astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="build/hook.wav")
    ap.add_argument("--phrases", type=int, default=13, help="sung phrases to leave in the envelope")
    ap.add_argument("--dur", type=float, default=17.5, help="total length in seconds")
    ap.add_argument("--sr", type=int, default=22050)
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--check", action="store_true",
                    help="run vocal_align.boundaries on the result and assert it finds --phrases")
    a = ap.parse_args()

    env = envelope(a.dur, a.phrases, a.sr, a.seed)
    x = carrier(len(env), a.sr) * env
    x = np.clip(x, -1.0, 1.0)
    pcm = (x * 32767).astype("<i2")
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with wave.open(a.out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(a.sr)
        w.writeframes(pcm.tobytes())
    print(f"{a.out}: {len(env)/a.sr:.2f}s mono {a.sr}Hz, {a.phrases} phrase blocks, {GAP}s dips")
    print("STAND-IN AUDIO - a reel built on this proves the pipeline runs, not that the edit is real")

    if a.check:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import vocal_align as va
        audio, sr = va.load(a.out)
        cuts = va.boundaries(audio, sr)
        found = len(cuts) + 1
        print(f"detector: {found} phrases from {len(cuts)} boundaries "
              f"({', '.join(f'{c:.2f}' for c in cuts)})")
        if found != a.phrases:
            sys.exit(f"the detector found {found} phrases, not {a.phrases} - the fixture is useless "
                     f"for this line count; tune --dur/--phrases")
        print(f"ok: detector agrees on {found} phrases")


if __name__ == "__main__":
    main()
