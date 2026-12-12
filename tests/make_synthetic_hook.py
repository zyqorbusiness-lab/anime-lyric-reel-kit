#!/usr/bin/env python3
"""Build a stand-in "hook" track so the lyric-accuracy checks can be tested end to end.

usage: tests/make_synthetic_hook.py --hi tests/synthetic_hi.txt --out build/hook04.wav \
         [--timings examples/example-04/lyrics.txt] [--gap 0.42] [--bed 0.03]

WHY THIS EXISTS
The real hook used by examples/example-05 (`build/hook04.wav`) is a commercial song and is gitignored,
so it is not in the repo and cannot be fetched. Every check that reads the audio therefore has nothing
to run on out of the box. This script renders a stand-in track with the SAME phrase layout (each line
placed at the onset/offset the real track produced) from the same words, using a free offline pipeline:

  line text (Devanagari) -> gTTS Hindi speech -> placed in order with a fixed gap between phrases
  plus a quiet synth music bed and a noise floor, so the track is not a clean read-aloud.

Speech is NOT time-stretched by default: stretching is an artifact that wrecks ASR, and a fixture the
transcriber cannot read measures nothing. The line timings come from the fixture itself (vocal_align
re-derives them), so natural lengths are the honest choice.

WHAT IT IS NOT
It is NOT the real song, NOT the real singer, and it does not prove anything about the real hook. It is
a fixture with known ground truth: we know exactly which words are sung and when. That makes it the only
way to measure whether an ASR cross-check actually catches a wrong line list.

Requires: gTTS (pip install gTTS) and ffmpeg. Both free.
"""
import argparse, hashlib, json, os, subprocess, sys, wave
import numpy as np

SR = 22050


def tts_wav(text, cache):
    """Hindi speech for one line, decoded to SR mono float32. Cached by text hash."""
    os.makedirs(cache, exist_ok=True)
    key = hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]
    wav = os.path.join(cache, key + ".wav")
    if not os.path.exists(wav):
        mp3 = os.path.join(cache, key + ".mp3")
        from gtts import gTTS
        gTTS(text, lang="hi").save(mp3)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-ac", "1", "-ar", str(SR),
                        "-f", "wav", wav], check=True)
    with wave.open(wav, "rb") as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    return a


def fit(a, target, tmp):
    """Time-fit speech to `target` seconds: atempo for the bulk, silence padding if it is short."""
    dur = len(a) / SR
    if dur <= 0.02:
        return a
    if dur > target * 0.98:
        tempo = min(2.2, dur / (target * 0.96))
        src = os.path.join(tmp, "in.wav")
        dst = os.path.join(tmp, "out.wav")
        with wave.open(src, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-filter:a", f"atempo={tempo:.4f}",
                        "-f", "wav", dst], check=True)
        with wave.open(dst, "rb") as w:
            a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    k = int(0.012 * SR)  # 12 ms click-free edges
    if len(a) > 4 * k:
        a[:k] *= np.linspace(0, 1, k); a[-k:] *= np.linspace(1, 0, k)
    return a


def bed(n, sr=SR, level=0.045):
    """Quiet chord pad + noise floor, so the vocal is not alone in a silent room."""
    t = np.arange(n) / sr
    out = np.zeros(n, dtype=np.float32)
    chords = [(196.0, 246.9, 293.7), (174.6, 220.0, 261.6), (220.0, 277.2, 329.6), (164.8, 207.7, 246.9)]
    seg = 2.2
    for i in range(int(np.ceil(n / sr / seg))):
        s, e = int(i * seg * sr), min(n, int((i + 1) * seg * sr))
        tt = t[s:e] - t[s]
        env = np.minimum(1.0, tt / 0.35) * np.minimum(1.0, np.maximum(0.0, (seg - tt) / 0.35))
        acc = np.zeros(e - s, dtype=np.float32)
        for f in chords[i % len(chords)]:
            acc += np.sin(2 * np.pi * f * tt).astype(np.float32)
        out[s:e] += (acc / 3.0) * env.astype(np.float32)
    rng = np.random.default_rng(7)
    out += rng.standard_normal(n).astype(np.float32) * 0.02
    return out * (level / max(1e-6, float(np.sqrt(np.mean(out ** 2)))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timings", default="",
                    help="optional lyrics.txt whose onsets the stand-in copies; omit for natural pacing")
    ap.add_argument("--gap", type=float, default=0.30, help="silence between phrases in natural mode")
    ap.add_argument("--fit-total", type=float, default=0.0,
                    help="scale the speech so the whole track is this many seconds (0 = leave natural)")
    ap.add_argument("--hi", required=True, help="the same lines in Devanagari, one per line, in order")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default="build/tts-cache")
    ap.add_argument("--bed", type=float, default=0.045, help="music bed RMS relative to full scale")
    a = ap.parse_args()

    hi = [l.strip() for l in open(a.hi, encoding="utf-8") if l.strip() and not l.strip().startswith("#")]
    rows = []
    if a.timings:
        rows = [l.strip().split("|") for l in open(a.timings, encoding="utf-8")
                if l.strip() and not l.startswith("#")]
        if len(rows) != len(hi):
            sys.exit(f"{len(rows)} timed lines but {len(hi)} Devanagari lines - they must line up one to one")

    tmp = os.path.join(os.path.dirname(a.out) or ".", "tts-tmp")
    os.makedirs(tmp, exist_ok=True)
    speech = [tts_wav(t, a.cache) for t in hi]
    if a.fit_total and not rows:
        avail = a.fit_total - a.gap * (len(speech) - 1) - 0.24
        factor = (sum(len(s) for s in speech) / SR) / max(0.5, avail)
        if factor > 1.02:
            speech = [fit(s, len(s) / SR / factor, tmp) for s in speech]
    if rows:
        starts = [float(r[0]) for r in rows]
        spans = [max(0.30, float(r[1]) - float(r[0])) for r in rows]
        speech = [fit(s, sp, tmp) for s, sp in zip(speech, spans)]
    else:
        starts, spans, t = [], [], 0.12
        for s in speech:
            starts.append(t); spans.append(len(s) / SR); t += len(s) / SR + a.gap
    total = int((starts[-1] + spans[-1] + 0.12) * SR)
    # The music ducks under the gaps between phrases. A real mix breathes in the gaps, and the kit's
    # phrase detector needs those valleys: with a constant pad it finds 10 of 13 phrases, with the duck
    # it finds 13 (measured, 2026-12-12).
    duck = np.full(total, 0.35, dtype=np.float32)
    for start, s in zip(starts, speech):
        i0, i1 = int(start * SR), min(total, int(start * SR) + len(s))
        duck[i0:i1] = 1.0
    k = int(0.05 * SR)
    duck = np.convolve(duck, np.ones(k) / k, mode="same").astype(np.float32)
    buf = bed(total, level=a.bed) * duck
    placed = []
    for i, (start, s) in enumerate(zip(starts, speech)):
        i0 = int(start * SR)
        i1 = min(total, i0 + len(s))
        buf[i0:i1] += s[:i1 - i0]
        placed.append(dict(line=i, start=round(start, 3), end=round(start + len(s) / SR, 3),
                           tts=round(len(s) / SR, 3), text=hi[i]))
    peak = float(np.max(np.abs(buf))) or 1.0
    buf = buf * (0.89 / peak)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with wave.open(a.out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(buf, -1, 1) * 32767).astype("<i2").tobytes())
    h = hashlib.sha256(open(a.out, "rb").read()).hexdigest()
    meta = dict(path=a.out, sr=SR, duration=round(total / SR, 3), audio_sha256=h,
                fixture="synthetic stand-in, gTTS Hindi + synth bed, NOT the real song",
                lines=placed)
    json.dump(meta, open(os.path.splitext(a.out)[0] + ".fixture.json", "w"), indent=1, ensure_ascii=False)
    print(f"{a.out}: {len(placed)} lines, {total/SR:.2f}s, sha256 {h[:12]}... (synthetic stand-in)")


if __name__ == "__main__":
    main()
