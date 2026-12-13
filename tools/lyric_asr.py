#!/usr/bin/env python3
"""Read the words out of the audio, so a line list can be *checked* and not only timed.

Free toolchain, no accounts, no paid API:
  ffmpeg  -> mono 16 kHz, band-limited copy of the track (ASR hates cymbals and sub-bass)
  Vosk    -> Hindi acoustic model, offline, 42 MB, Apache-2.0, word-level timings
  optional faster-whisper, only if it is already installed (see ENGINE NOTES below)

`vocal_align.py` places lines on sung phrases and `qc.py` measures both edges. Neither one reads the
words, so a line list from the wrong song - or one line swapped for a line from the verse - passes every
gate the kit has. This module is the missing reader: it transcribes the vocal, then compares what it heard
against the words the plan claims are being sung.

The comparison is phonetic, not literal, because the kit's lines are Roman Hinglish and the ASR answers in
Devanagari. Both sides are pushed through the same transliteration + folding rules (aspiration, long/short
vowels, s/sh, z/j, f/p, w/v) and then token-aligned, so "tujhko" and "तुझको" compare as the same word.

WHAT THIS PROVES AND WHAT IT DOES NOT
  proves:    the declared words are (or are not) the words in this audio, line by line, with a score
  proves:    the declared line boundaries sit where the ASR heard that line start and stop
  does not:  that a match means the words are right - a phonetically similar wrong word scores the same
  does not:  work on a track where the vocal is buried; the honest answer there is UNVERIFIED, not PASS

ENGINE NOTES (measured on the kit's own fixture, 2026-12-12, 1 CPU core)
  vosk small-hi   2 s for a 17 s clip, recovered 11 of 13 fixture lines word-perfect, word timings
  whisper small   65 s for the same clip, hallucinated English ("Chic1", "Jeffrey", "Welcome"), 6 usable
                  lines. Small is the wrong size for Hindi singing; medium/large need more RAM than this
                  box has, so whisper stays an optional second opinion, never the default.
  A vocal-isolation pass (demucs, MIT) is the single biggest lever on a real mix and is NOT wired in:
  it needs ~1.5 GB of torch. Documented in references/lyric-accuracy.md as the next step if it is free to
  install on the machine doing the check.

usage (as a library):
    from lyric_asr import preprocess, vosk_words, devanagari_to_latin, phone_key, align
"""
import json, os, re, subprocess, sys, urllib.request, zipfile

SR = 16000
VOSK_HI_URL = "https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip"
VOSK_HI_DIR = "vosk-model-small-hi-0.22"


# ---------------------------------------------------------------- audio
def preprocess(audio, out=None, sr=SR, band=(140, 5200)):
    """Mono, band-limited 16 kHz copy of the track, cached per source file.

    The cache key carries the source's path, size and mtime: keying on a fixed filename made two
    different tracks share one cache entry, and the second check then transcribed the first track.
    """
    import hashlib
    src = os.path.abspath(audio)
    st = os.stat(src)
    tag = hashlib.sha1(f"{src}:{st.st_size}:{st.st_mtime_ns}".encode()).hexdigest()[:12]
    if out is None:
        out = os.path.join("build", "asr", tag + ".16k.wav")
    else:
        out = os.path.join(os.path.dirname(out) or ".", tag + ".16k.wav")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    if os.path.exists(out):
        return out
    af = f"highpass=f={band[0]},lowpass=f={band[1]}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", str(sr),
                    "-af", af, out], check=True)
    return out


# ---------------------------------------------------------------- engines
def ensure_vosk_model(model_dir="build/models", url=VOSK_HI_URL):
    """Download + unpack the Hindi model once (42 MB). Returns the model directory."""
    path = os.path.join(model_dir, VOSK_HI_DIR)
    if os.path.isdir(path):
        return path
    os.makedirs(model_dir, exist_ok=True)
    z = os.path.join(model_dir, "vosk-hi.zip")
    print(f"[lyric_asr] downloading {url} (42 MB, Apache-2.0) ...", file=sys.stderr)
    urllib.request.urlretrieve(url, z)
    with zipfile.ZipFile(z) as zf:
        zf.extractall(model_dir)
    os.remove(z)
    return path


class NoEngine(RuntimeError):
    """The ASR engine this run asked for is not installed. Distinct from a verdict about the words."""


def vosk_words(wav, model_dir="build/models"):
    """[(word_devanagari, start_s, end_s), ...] from the offline Hindi model."""
    try:
        from vosk import Model, KaldiRecognizer, SetLogLevel
    except ImportError as e:
        raise NoEngine(f"vosk is not installed ({e}); pip install vosk and fetch the model")
    import wave
    SetLogLevel(-1)
    model = Model(ensure_vosk_model(model_dir))
    with wave.open(wav, "rb") as w:
        rec = KaldiRecognizer(model, w.getframerate())
        rec.SetWords(True)
        words = []
        while True:
            data = w.readframes(4000)
            if not data:
                break
            if rec.AcceptWaveform(data):
                words += _vosk_parse(rec.Result())
        words += _vosk_parse(rec.FinalResult())
    return words


def _vosk_parse(js):
    d = json.loads(js)
    return [(w["word"], float(w["start"]), float(w["end"])) for w in d.get("result", [])]


def whisper_words(wav, size="small"):
    """Optional second opinion. Slower and weaker on Hindi at small sizes - see ENGINE NOTES."""
    from faster_whisper import WhisperModel
    model = WhisperModel(size, device="cpu", compute_type="int8")
    segs, _ = model.transcribe(wav, language="hi", word_timestamps=True, beam_size=1,
                               condition_on_previous_text=False, vad_filter=False)
    out = []
    for s in segs:
        for w in (s.words or []):
            t = w.word.strip()
            if t:
                out.append((t, float(w.start), float(w.end)))
    return out


def transcribe(audio, engine="vosk", work="build/asr", model_dir="build/models", whisper_size="small"):
    """Words for `audio` from `engine` ('vosk' | 'whisper'). Returns (words, wav_path, engine)."""
    wav = preprocess(audio, os.path.join(work, "x"), sr=SR)
    if engine == "vosk":
        return vosk_words(wav, model_dir), wav, engine
    if engine == "whisper":
        return whisper_words(wav, whisper_size), wav, engine
    raise SystemExit(f"unknown engine {engine!r} (vosk | whisper)")


# ---------------------------------------------------------------- script + sound
_CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s",
    "ह": "h", "ळ": "l", "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z",
    "ड़": "r", "ढ़": "rh", "फ़": "f", "य़": "y", "ऱ": "r", "ऩ": "n",
}
_VOW = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e", "ऎ": "e",
}
_MATRA = {
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e",
    "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e", "ॆ": "e",
}
_MARKS = {"ं": "n", "ँ": "n", "ः": "h", "़": "", "ऽ": "", "्": ""}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def devanagari_to_latin(s):
    """Devanagari -> Roman, roughly ITRANS, so the two sides of the comparison can meet."""
    s = s.translate(_DIGITS)
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if c in _CONS:
            out.append(_CONS[c])
            if nxt == "्":                      # virama: no inherent vowel
                i += 2
                continue
            if nxt in _MATRA:                   # matra replaces the inherent 'a'
                out.append(_MATRA[nxt])
                i += 2
                continue
            if nxt in ("ं", "ँ"):               # anusvara right after a consonant
                out.append("a")
                i += 1
                continue
            out.append("a")                     # inherent vowel
            i += 1
            continue
        if c in _VOW:
            out.append(_VOW[c]); i += 1; continue
        if c in _MARKS:
            out.append(_MARKS[c]); i += 1; continue
        if c.isalpha() or c.isdigit():
            out.append(c); i += 1; continue
        out.append(" "); i += 1
    return re.sub(r"\s+", " ", "".join(out)).strip()


def phone_key(s):
    """A coarse sound key: what has to match for two spellings to be the same sung word."""
    if not s:
        return ""
    if any("\u0900" <= ch <= "\u097f" for ch in s):
        s = devanagari_to_latin(s)          # the ASR answers in Devanagari, the kit writes Roman
    s = s.lower()
    s = re.sub(r"[^a-z]", "", s)
    for a, b in (("chh", "c"), ("ch", "c"), ("sh", "s"), ("kh", "k"), ("gh", "g"), ("jh", "j"),
                 ("th", "t"), ("dh", "d"), ("ph", "p"), ("bh", "b"), ("rh", "r"), ("lh", "l"),
                 ("aa", "a"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"),
                 ("ai", "e"), ("au", "o"), ("z", "j"), ("f", "p"), ("q", "k"), ("x", "ks"),
                 ("w", "v")):
        s = s.replace(a, b)
    s = re.sub(r"(.)\1+", r"\1", s)              # doubled letters carry no meaning here
    return s


def token_sim(a, b):
    """0..1 similarity of two sound keys."""
    ka, kb = phone_key(a), phone_key(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    import difflib
    return difflib.SequenceMatcher(None, ka, kb, autojunk=False).ratio()


def align(declared, heard, thr=0.62):
    """Order-preserving alignment of two word lists. Returns [(i, j, sim), ...] for matched pairs."""
    n, m = len(declared), len(heard)
    if not n or not m:
        return []
    NEG = -1e9
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    back = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        score[i][0] = NEG
    for j in range(1, m + 1):
        score[0][j] = NEG
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            sim = token_sim(declared[i - 1], heard[j - 1])
            best, op = score[i - 1][j - 1] + (sim if sim >= thr else NEG), "m"
            if score[i - 1][j] > best:            # declared word dropped
                best, op = score[i - 1][j], "d"
            if score[i][j - 1] > best:            # heard word not in the line
                best, op = score[i][j - 1], "h"
            score[i][j], back[i][j] = best, op
    pairs = []
    i, j = n, m
    while i > 0 and j > 0:
        op = back[i][j]
        if op == "m":
            pairs.append((i - 1, j - 1, token_sim(declared[i - 1], heard[j - 1]))); i -= 1; j -= 1
        elif op == "d":
            i -= 1
        else:
            j -= 1
    return sorted(pairs)
