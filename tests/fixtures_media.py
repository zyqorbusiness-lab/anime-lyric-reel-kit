"""Deterministic media fixtures for the test suite.

Nothing binary is committed: the repo ignores *.wav and the example panels are photographs of a
copyrighted style study, so every fixture is generated here, seeded, and identical on every machine.
Synthetic audio is built from a list of phrase spans, so a test knows the ground truth (where each
sung phrase starts and stops) and can measure a tool against it instead of against itself.
"""
import math, os, wave

import numpy as np
from PIL import Image, ImageDraw

PAPER = (240, 168, 96)          # the kit's paper core, #F0A860
INK = (26, 21, 18)              # dark brown-black ink


# ---------------------------------------------------------------- audio
def phrase_spans(durations, gap=0.18, lead=0.12):
    """Turn a list of phrase lengths into (start, end) spans with silent-ish gaps between."""
    spans, t = [], lead
    for d in durations:
        spans.append((round(t, 3), round(t + d, 3)))
        t += d + gap
    return spans


def synth_song(path, spans, sr=22050, total=None, bed=0.02, amp=0.5, seed=3):
    """A stand-in 'song': a music bed under every frame, and a voiced burst on each phrase span.

    The bed matters: a real song has music under every line, so a detector that treats digital
    silence as the only phrase break will fail here the way it would fail on a real track.
    """
    rng = np.random.default_rng(seed)
    end = total if total else (spans[-1][1] + 0.3)
    n = int(round(end * sr))
    x = np.zeros(n, dtype=np.float64)
    t = np.arange(n) / sr
    x += bed * (0.6 * np.sin(2 * math.pi * 98.0 * t) + 0.4 * np.sin(2 * math.pi * 146.8 * t))
    x += bed * 0.25 * rng.standard_normal(n)
    for k, (s, e) in enumerate(spans):
        i0, i1 = int(s * sr), int(e * sr)
        tt = np.arange(i1 - i0) / sr
        f0 = (196.0 if k % 2 == 0 else 220.0) * (1.0 + 0.02 * np.sin(2 * math.pi * 5.5 * tt))
        ph = 2 * math.pi * np.cumsum(f0) / sr
        voice = sum((1.0 / h) * np.sin(h * ph) for h in range(1, 7))
        voice /= np.max(np.abs(voice))
        env = np.ones_like(tt)
        a, r = min(int(0.03 * sr), len(env) // 4), min(int(0.06 * sr), len(env) // 4)
        if a:
            env[:a] = np.linspace(0.0, 1.0, a)
        if r:
            env[-r:] = np.linspace(1.0, 0.0, r)
        env *= 0.78 + 0.22 * np.sin(2 * math.pi * 3.0 * tt)
        x[i0:i1] += amp * env * voice
    peak = float(np.max(np.abs(x))) or 1.0
    x = 0.89 * x / peak
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767.0).astype("<i2").tobytes())
    return spans


def click_track(path, bpm=120.0, dur=8.0, sr=22050):
    """A metronome: one short click per beat, at a known tempo."""
    n = int(dur * sr)
    x = np.zeros(n)
    beat = 60.0 / bpm
    k = 0
    while k * beat < dur - 0.05:
        i = int(k * beat * sr)
        seg = int(0.02 * sr)
        x[i:i + seg] += np.exp(-np.arange(seg) / (0.004 * sr)) * 0.8
        k += 1
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return bpm


def quiet_then_loud(path, sr=22050, quiet=12.0, loud=16.0):
    """A full song: a quiet intro, then a dense loud section. The hook is the loud one."""
    spans = [(quiet + i * 1.2, quiet + i * 1.2 + 1.0) for i in range(int(loud // 1.2))]
    total = quiet + loud
    synth_song(path, spans, sr=sr, total=total, bed=0.004, amp=0.6, seed=11)
    with wave.open(path, "rb") as w:
        n, ch, sw, r = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    x = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    x[:int(quiet * r)] *= 0.18
    with wave.open(path, "wb") as w:
        w.setnchannels(ch); w.setsampwidth(sw); w.setframerate(r)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return dict(quiet_end=quiet, total=total)


# ---------------------------------------------------------------- images
def make_panel(path, w=640, h=360, ink_side="right", busy=0.0, variant=0, subject_frac=None):
    """Paper with an ink subject on one side and clean paper on the other.

    variant shifts and sizes the subject, so every panel in a fixture is a different picture: a
    picture gate that cannot tell panel 3 from panel 7 is not testing anything.
    """
    im = Image.new("RGB", (w, h), PAPER)
    d = ImageDraw.Draw(im)
    x0 = 0 if ink_side == "left" else w // 2
    cx = x0 + w // 4 + (variant % 5) * (w // 20) - (w // 40)
    _dy = 0
    if subject_frac is not None:                  # a panel that leaves a hole where a caption goes
        cx = int(subject_frac * w)
        # ... and still moves on every shot: a fixture whose panels are indistinguishable makes the picture
        # gate untestable, which is the failure mode this whole exercise is about.
        _dy = (variant % 3) * (h // 20)
    d.ellipse([cx - w // 10, h // 6 + _dy, cx + w // 10, h // 2 + _dy], fill=(250, 245, 238),
              outline=INK, width=3)
    d.ellipse([cx - w // 14, h // 4 + _dy, cx + w // 14, h // 2 + h // 6 + _dy], fill=PAPER,
              outline=INK, width=3)
    for i in range(28):
        yy = h // 6 + _dy + i * (h // 3) // 28
        d.line([cx - w // 10, yy, cx + w // 10, yy], fill=INK, width=1)
    for i in range(10):
        xx = cx - w // 12 + i * (w // 6) // 10
        d.line([xx, h // 3 + _dy, xx, h // 2 + h // 8 + _dy], fill=INK, width=1)
    if variant:
        for k in range(3 + variant % 4):          # kept on the subject's side, off the text zone
            yy = h // 2 + (k + 1) * (h // 14)
            d.line([2 * w // 3, yy, w, yy], fill=INK, width=2)
    for i in range(int(busy * 400)):
        yy = (i * 37) % h
        d.line([0, yy, w, yy], fill=INK, width=1)
    im.save(path, quality=92)
    return path


def make_flat_panel(path, w=640, h=360):
    Image.new("RGB", (w, h), PAPER).save(path, quality=92)
    return path


# ---------------------------------------------------------------- video
def make_cut_video(path, n_shots=4, dur=0.8, fps=30, w=320, h=180):
    """A video of hard cuts between flat colours, so cut detection has a known answer."""
    import subprocess
    cols = ["0xF0A860", "0x203040", "0xC05030", "0xE8E0D0", "0x405060"]
    tmp = os.path.join(os.path.dirname(path) or ".", "_seg")
    os.makedirs(tmp, exist_ok=True)
    parts = []
    for i in range(n_shots):
        p = os.path.join(tmp, f"seg{i}.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"color=c={cols[i % len(cols)]}:s={w}x{h}:d={dur}:r={fps}",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", p], check=True)
        parts.append(p)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        f.write("".join(f"file '{p}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", path], check=True)
    return path


def frame(path, t):
    """One frame as a small grey array, for 'the picture changes' assertions."""
    import subprocess, tempfile
    d = tempfile.mkdtemp()
    out = os.path.join(d, "f.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", path,
                    "-frames:v", "1", out], check=True)
    return np.asarray(Image.open(out).convert("L").resize((64, 36)), dtype=np.float64)


def make_hatch_panel(path, w=640, h=360, step=3):
    """Full-frame dense ink hatching: the style's own subject texture, so a density mask must see it."""
    im = Image.new("RGB", (w, h), PAPER)
    d = ImageDraw.Draw(im)
    for x in range(-h, w, step):
        d.line([x, h, x + h, 0], fill=INK, width=1)
    im.save(path, quality=92)
    return path


def make_flat_video(path, dur=12.0, w=320, h=180, fps=30, black=None, gain_db=None, loudnorm=True):
    """A flat paper-coloured clip with a steady tone, for the qc gate's own tests.

    black=(t0, t1) paints a black rectangle for that span so blackdetect has something to find.
    gain_db sets the tone level; loudnorm=True brings it to the kit's -14 LUFS target.
    """
    import subprocess
    vf, af = [], []
    if black:
        vf.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,{black[0]},{black[1]})'")
    if gain_db is not None:
        af.append(f"volume={gain_db}dB")
    if loudnorm:
        af.append("loudnorm=I=-14:TP=-1:LRA=11")
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-f", "lavfi", "-i", f"color=c=0xF0A860:s={w}x{h}:d={dur}:r={fps}",
           "-f", "lavfi", "-i", f"sine=frequency=220:duration={dur}:sample_rate=44100"]
    if vf:
        cmd += ["-vf", ",".join(vf)]
    if af:
        cmd += ["-af", ",".join(af)]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path]
    subprocess.run(cmd, check=True)
    return path


# ---------------------------------------------------------------- lyric line lists
LINES13 = [
    "Pehli baat yahi hai",
    "Doosri baat phir se",
    "Teesri baat sun le",
    "Chauthi baat chhup ke",
    "Paanchvi baat yaad hai",
    "Chhati baat bhool ke",
    "Saatvi baat keh de",
    "Aathvi baat raat mein",
    "Nauvi baat neend mein",
    "Dasvi baat khwab mein",
    "Gyarahvi baat subah",
    "Barahvi baat dopahar",
    "Terahvi baat shaam ko",
]

LINES_TAKE = [f"Aa bb {i} cc dd" for i in range(10)]
