#!/usr/bin/env python3
"""The audio stage: cut -> duck -> fade -> two-pass master, measured at every step.

usage:
  audio_mix.py plan.json --out build/mix.wav [--json] [--voice build/voice.wav]

Why this exists: `assemble.py` used to hand the raw cut to a single-pass `loudnorm` and encode whatever
sample rate came out of it (96 kHz AAC on ffmpeg 8). This stage does the four things a delivered reel
needs, each one measurable:

  1. cut       exactly the reel's duration, from plan.audio_start
  2. duck      music down under any voice track (sidechain, with hold), so the words stay readable
  3. fade      a short declick at the head, and either a musical fade-out or a loop declick at the tail
  4. master    TWO-PASS loudnorm (linear gain, not dynamic) to the Instagram target, then 48 kHz 24-bit

Plan keys it reads (all optional except audio):
  "audio": "build/hook04.wav", "audio_start": 0.0, "audio_duration": <seconds, default = sum of shot durs>
  "fade_in": 0.008, "fade_out": 0.18, "loop": false
  "voice": {"file": "build/voice.wav", "at": 0.0, "gain_db": 0.0}
  "duck":  {"depth_db": 12, "attack": 0.02, "release": 0.35, "hold": 0.10, "threshold_db": -38}
  "master": {"lufs": -14.0, "true_peak": -1.0, "lra": 9.0}

It writes a sidecar <out>.json with the measurements before and after, so a report never has to trust the
mixer's word for what it did.
"""
import argparse, json, math, os, subprocess, sys
import numpy as np

SR = 48000
DEFAULTS = dict(fade_in=0.008, fade_out=0.18, loop=False,
                duck=dict(depth_db=12.0, attack=0.015, release=0.35, hold=0.12, threshold_db=None, knee_db=6.0),
                master=dict(lufs=-14.0, true_peak=-1.0, lra=9.0))


# ---------------------------------------------------------------- io
def decode(path, sr=SR, mono=False):
    ac = "1" if mono else "2"
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", ac, "-ar", str(sr), "-"],
                       capture_output=True)
    if p.returncode != 0:
        raise SystemExit(f"decode failed: {path}\n{p.stderr.decode()[-500:]}")
    x = np.frombuffer(p.stdout, dtype="<f4").astype(np.float64)
    return x.reshape(-1, 1) if mono else x.reshape(-1, 2)


def write_wav(path, x, sr=SR):
    """32-bit float intermediate -> 24-bit PCM wav through ffmpeg (keeps the full headroom)."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    raw = np.ascontiguousarray(x.astype("<f4")).tobytes()
    p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", str(x.shape[1]),
                        "-i", "-", "-c:a", "pcm_s24le", path], input=raw, capture_output=True)
    if p.returncode != 0:
        raise SystemExit(f"write failed: {path}\n{p.stderr.decode()[-500:]}")


def frame_rms(x, frame=0.01, sr=SR):
    n = max(1, int(frame * sr))
    k = max(1, len(x) // n)
    seg = x[:k * n].reshape(k, n, -1)
    return np.sqrt((seg ** 2).mean(axis=(1, 2)))


# ---------------------------------------------------------------- processing
def slice_reel(x, start, dur, sr=SR):
    a = max(0, int(round(start * sr)))
    n = int(round(dur * sr))
    out = x[a:a + n]
    short = n - len(out)
    if short > 0:                      # the song ran out: pad with silence rather than speed the reel up
        out = np.concatenate([out, np.zeros((short, x.shape[1]))])
    return out, short


def duck_curve(voice, sr=SR, depth_db=12.0, attack=0.015, release=0.35, hold=0.12, threshold_db=None,
               knee_db=6.0):
    """Gain envelope (dB, <= 0) that pulls the music down while the voice is talking.

    Per 10 ms frame the voice's level sets the target: full depth once it is `knee_db` above the threshold,
    nothing at or below it. Then attack/release smoothing and a hold keep it from pumping between words.
    `threshold_db=None` means auto: 8 dB under the voice's own 85th percentile, so a quiet narration and a
    loud one both duck by the full amount instead of one of them barely ducking at all.
    """
    env = frame_rms(voice, 0.01, sr)
    db = 20 * np.log10(np.maximum(env, 1e-9))
    live = db[db > -90]
    if threshold_db is None:
        threshold_db = float(np.percentile(live, 85) - 8.0) if live.size else -38.0
    over = np.clip((db - threshold_db) / max(0.5, knee_db), 0.0, 1.0)
    target = -abs(depth_db) * over
    hop = 0.01
    a = math.exp(-hop / max(1e-3, attack))
    r = math.exp(-hop / max(1e-3, release))
    hold_frames = int(round(hold / hop))
    g = np.zeros(len(target))
    cur = 0.0
    last_on = -10 ** 9
    for i, t in enumerate(target):
        if t < -1e-9:
            last_on = i
        elif i - last_on > hold_frames:
            t = 0.0
        coef = a if t < cur else r
        cur = coef * cur + (1 - coef) * t
        g[i] = cur
    idx = np.arange(len(voice)) / (hop * sr)
    return np.interp(idx, np.arange(len(g)), g), round(threshold_db, 1)


def apply_fades(x, sr=SR, fade_in=0.008, fade_out=0.18, loop=False):
    n = len(x)
    fi = max(1, int(round(fade_in * sr)))
    if loop:
        fo = max(1, int(round(0.005 * sr)))       # a loop keeps its tail: declick only
    else:
        fo = max(1, int(round(fade_out * sr)))
    fi = min(fi, n); fo = min(fo, n)
    ramp_in = 0.5 - 0.5 * np.cos(np.linspace(0, math.pi, fi))
    ramp_out = 0.5 + 0.5 * np.cos(np.linspace(0, math.pi, fo))
    x = x.copy()
    x[:fi] *= ramp_in[:, None]
    x[n - fo:] *= ramp_out[:, None]
    return x, fi / sr, fo / sr


def loudnorm_two_pass(path_in, path_out, lufs=-14.0, tp=-1.0, lra=9.0, sr=SR):
    """Pass 1 measures, pass 2 applies ONE linear gain (dynamic mode is what squashed the dynamics)."""
    base = f"loudnorm=I={lufs}:TP={tp}:LRA={lra}"
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path_in, "-af", base + ":print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True)
    err = p.stderr
    try:
        j = json.loads(err[err.rindex("{"):err.rindex("}") + 1])
    except Exception:
        raise SystemExit("loudnorm pass 1 produced no JSON\n" + err[-800:])
    meas = dict(I=float(j["input_i"]), TP=float(j["input_tp"]), LRA=float(j["input_lra"]),
                thresh=float(j["input_thresh"]), offset=float(j["target_offset"]))
    af = (base + f":measured_I={meas['I']}:measured_TP={meas['TP']}:measured_LRA={meas['LRA']}"
                f":measured_thresh={meas['thresh']}:offset={meas['offset']}:linear=true:print_format=json")
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-i", path_in, "-af", af,
                        "-ar", str(sr), "-ac", "2", "-c:a", "pcm_s24le", path_out], capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit("loudnorm pass 2 failed\n" + p.stderr[-800:])
    return meas


# ---------------------------------------------------------------- measurement (local, no circular import)
def _meter():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import audio_meter
    return audio_meter


def measure(path):
    m = _meter()
    x = m.decode(path)
    l = m.loudness(x)
    return dict(seconds=round(len(x) / SR, 3), lufs=l["i"], lra=l["lra"], short_term_max=l["st_max"],
                true_peak=m.true_peak_db(x), sample_peak=m.sample_peak_db(x),
                clipped_runs=m.clipped_runs(x), dc=m.dc_offset(x), lr_corr=m.correlation(x),
                edges=m.edge_stats(x), seam=m.loop_seam(x))


def voice_stats(mix_path, music_path, voice_path):
    """Independent ducking measurement: project the mix onto the music stem, frame by frame.

    The depth is the OPEN music gain (90th percentile: music at its own level) minus the gain in frames
    where the voice is at its own loud level (85th percentile and up). Measuring against the quiet frames
    instead understates the duck, because the hold and release keep the music down between words.
    """
    m = _meter()
    mix = m.decode(mix_path); mus = m.decode(music_path); voc = m.decode(voice_path, mono=True)[:, 0]
    g, resid, k = m.gain_estimate(mix, mus)
    n = min(len(g), len(voc) // k)
    vdb = np.array([20 * np.log10(max(np.sqrt(np.mean(voc[i * k:(i + 1) * k] ** 2)), 1e-9)) for i in range(n)])
    gdb = 20 * np.log10(np.maximum(np.abs(g[:n]), 1e-9))
    loud = vdb >= np.percentile(vdb, 85)
    if loud.sum() < 3 or (~loud).sum() < 3:
        return dict(measurable=False, frames=n)
    open_db = float(np.percentile(gdb, 90))
    ducked_db = float(np.median(gdb[loud]))
    res_db = 20 * np.log10(np.maximum(resid[:n], 1e-9))
    vmr = float(np.median(res_db[loud]) - ducked_db)
    return dict(measurable=True, duck_depth_db=round(open_db - ducked_db, 1),
                open_gain_db=round(open_db, 1), ducked_gain_db=round(ducked_db, 1),
                voice_over_music_db=round(vmr, 1),
                voice_share=round(float((vdb > -45).mean()), 2), frames=int(n))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", default="build/mix.wav")
    ap.add_argument("--voice", default="", help="override plan.voice.file")
    ap.add_argument("--duration", type=float, default=0.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    cfg = json.loads(json.dumps(DEFAULTS))
    for k in ("fade_in", "fade_out", "loop", "loop_xfade"):
        if k in plan:
            cfg[k] = plan[k]
    for k in ("duck", "master"):
        if isinstance(plan.get(k), dict):
            cfg[k].update(plan[k])

    src = plan.get("audio", "")
    if not src or not os.path.exists(src):
        raise SystemExit(f"plan.audio missing or not found: {src!r}")
    dur = a.duration or float(plan.get("audio_duration") or sum(s["dur"] for s in plan.get("shots", [])))
    start = float(plan.get("audio_start", 0) or 0)
    tmp = a.out + ".pre.wav"

    src_meas = measure(src)
    x = decode(src)
    loop_x = float(cfg.get("loop_xfade", 0.12)) if cfg["loop"] else 0.0
    reel, padded = slice_reel(x, start, dur)
    loop_blend = None
    if loop_x > 0:
        # A loop is not a fade. Read on past the out point and morph the last 120 ms of the reel into the
        # material that follows, so end -> start carries the song's own continuation instead of a hole where
        # both ends were faded to nothing. Without the extra material, fall back to a declick.
        longer, _ = slice_reel(x, start, dur + loop_x)
        n_x = int(round(loop_x * SR))
        if len(longer) >= len(reel) + n_x and n_x < len(reel) // 2:
            w = np.linspace(0.0, 1.0, n_x)
            tail = longer[len(reel) - n_x:len(reel)]
            head = reel[:n_x]
            blend = tail * np.cos(w * math.pi / 2)[:, None] + head * np.sin(w * math.pi / 2)[:, None]
            reel = np.concatenate([reel[:len(reel) - n_x], blend])
            loop_blend = round(loop_x, 3)
    music = reel.copy()          # the music as cut, kept for the ducking measurement
    pre = reel.copy()

    # ---- voice + ducking
    voice_plan = plan.get("voice") or {}
    vpath = a.voice or voice_plan.get("file", "")
    duck_info = None
    if vpath:
        if not os.path.exists(vpath):
            raise SystemExit(f"voice file not found: {vpath!r}")
        v = decode(vpath, mono=True)[:, 0]
        v = v[int(round(float(voice_plan.get("at", 0) or 0) * SR)):]
        v = v[:len(reel)]
        if len(v) < len(reel):
            v = np.concatenate([v, np.zeros(len(reel) - len(v))])
        vgain = 10 ** (float(voice_plan.get("gain_db", 0.0)) / 20.0)
        v = v * vgain
        g_db, thr_used = duck_curve(v, SR, **cfg["duck"])
        ducked = reel * (10 ** (g_db / 20.0))[:, None]
        reel = ducked + np.stack([v, v], axis=1)
        duck_info = dict(voice=vpath, gain_db=float(voice_plan.get("gain_db", 0.0)),
                         settings=cfg["duck"], threshold_used_db=thr_used,
                         applied_depth_db=round(float(-np.percentile(g_db, 5)), 1),
                         applied_depth_median_db=round(float(-np.median(g_db[g_db < -0.5])), 1)
                         if np.any(g_db < -0.5) else 0.0)

    stem_path = a.out.rsplit(".", 1)[0] + ".music.wav"
    music_faded, fi, fo = apply_fades(music, SR, float(cfg["fade_in"]), float(cfg["fade_out"]), bool(cfg["loop"]))
    write_wav(stem_path, music_faded)
    reel, fi, fo = apply_fades(reel, SR, float(cfg["fade_in"]), float(cfg["fade_out"]), bool(cfg["loop"]))
    write_wav(tmp, reel)
    pre_meas = measure(tmp)

    master = loudnorm_two_pass(tmp, a.out, float(cfg["master"]["lufs"]), float(cfg["master"]["true_peak"]),
                               float(cfg["master"]["lra"]))
    post = measure(a.out)

    out = dict(out=a.out, source=src, audio_start=start, duration=round(dur, 3),
               padded_seconds=round(padded / SR, 3), fade_in=round(fi, 4), fade_out=round(fo, 4),
               loop=bool(cfg["loop"]), loop_xfade=loop_blend, source_measurements=src_meas,
               pre_master=pre_meas,
               master_target=cfg["master"], master_measure=master, final=post, duck=duck_info,
               music_stem=stem_path)
    if duck_info:
        out["duck_measure"] = voice_stats(a.out, stem_path, vpath)
    side = a.out.rsplit(".", 1)[0] + ".json"
    if os.path.abspath(side) == os.path.abspath(a.plan):      # never overwrite the plan with our sidecar
        side = a.out + ".mix.json"
    json.dump(out, open(side, "w"), indent=1)
    os.remove(tmp)

    if a.json:
        print(json.dumps(out))
        return
    print(f"{a.out}: {out['duration']:.2f}s cut from {src} @ {start:.2f}s"
          + (f" (+{out['padded_seconds']}s silence padded)" if padded else ""))
    print(f"  source   {src_meas['lufs']} LUFS, TP {src_meas['true_peak']} dBTP, peak {src_meas['sample_peak']} dBFS")
    print(f"  premaster{pre_meas['lufs']:>7} LUFS, TP {pre_meas['true_peak']} dBTP  (fades {fi*1000:.0f}/{fo*1000:.0f} ms)")
    print(f"  final    {post['lufs']} LUFS, LRA {post['lra']}, TP {post['true_peak']} dBTP, "
          f"peak {post['sample_peak']} dBFS, clipped {post['clipped_runs']}")
    if duck_info:
        dm = out.get("duck_measure", {})
        print(f"  duck     {duck_info['applied_depth_db']} dB applied, measured {dm.get('duck_depth_db')} dB, "
              f"voice over music {dm.get('voice_over_music_db')} dB")
    print(f"  sidecar  {side}")


if __name__ == "__main__":
    main()
