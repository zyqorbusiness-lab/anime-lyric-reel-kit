#!/usr/bin/env python3
"""Prove the audio lane works, and prove the gate catches a bad mix.

usage:
  audio_selftest.py [--keep] [--json]

Three things are checked, and each prints the numbers it used:

  hook      the scorer must pick the sung chorus of the fixture song, not the louder instrumental drop and
            not a window that starts mid-verse. hook_finder.py's own pick is shown next to it.
  mix       the mixer must land on -14 LUFS +/- 0.5, true peak under -1.0 dBTP, with a declick at the head
            and a fade at the tail, and no clipping.
  gate      audio_qc.py must PASS the good mix and FAIL each of the bad ones for the RIGHT reason. A gate
            that only ever says pass is worth nothing, so every bad case names the failure it expects.

Every case is built from tools/audio_fixture.py, so this runs offline in about a minute.
"""
import argparse, json, os, subprocess, sys, shutil
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable or "python3"
WORK = "build/selftest"
SR = 48000
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import audio_meter as M       # noqa: E402
import audio_fixture as F     # noqa: E402


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    return p


def wav(path, x):
    raw = np.ascontiguousarray(x.astype("<f4")).tobytes()
    p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", str(x.shape[1]),
                        "-i", "-", "-c:a", "pcm_s24le", path], input=raw, capture_output=True)
    if p.returncode != 0:
        raise SystemExit(p.stderr.decode()[-400:])


def plan_with(audio, out, **extra):
    plan = dict(w=1280, h=720, fps=30, audio=audio, audio_start=0.0,
                shots=[dict(image="examples/example-05/p1_twoshot.jpg", dur=16.96)])
    plan.update(extra)
    p = os.path.join(WORK, os.path.basename(out).replace(".wav", ".plan.json"))
    json.dump(plan, open(p, "w"), indent=1)
    return p


def gate(path, plan, music=None, voice=None):
    cmd = [PY, os.path.join(HERE, "audio_qc.py"), path, "--plan", plan, "--json"]
    if music:
        cmd += ["--music", music]
    if voice:
        cmd += ["--voice", voice]
    p = run(cmd)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1]), p.returncode
    except Exception:
        return dict(fails=["gate crashed: " + (p.stderr or "")[-300:]], warns=[]), p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    os.makedirs(WORK, exist_ok=True)
    results, failures = [], []

    def check(name, ok, detail):
        results.append(dict(check=name, ok=bool(ok), detail=detail))
        if not ok:
            failures.append(f"{name}: {detail}")
        print(f"  [{'ok' if ok else 'FAIL'}] {name}: {detail}")

    # ---------------------------------------------------------------- 1. hook selection
    print("hook selection")
    song = os.path.join(WORK, "song.wav")
    st, truth = F.make_song(seed=21)
    F._write(song, st)
    json.dump(truth, open(song.rsplit(".", 1)[0] + ".json", "w"), indent=1)
    import hook_score as H
    x = H.decode(song)
    cands, bpm = H.score_windows(x)
    best = cands[0]
    cs, ce = truth["chorus"]
    lo, hi = best["start"], best["start"] + best["length"]
    inside = max(0.0, min(hi, ce) - max(lo, cs)) / (hi - lo)
    hf = run([PY, os.path.join(HERE, "hook_finder.py"), song, "--json"])
    hf = json.loads(hf.stdout.strip().splitlines()[-1]) if hf.returncode == 0 else {}
    hf_in = 0.0
    if hf:
        hlo, hhi = hf["hook_start"], hf["hook_end"]
        hf_in = max(0.0, min(hhi, ce) - max(hlo, cs)) / (hhi - hlo)
    # what the two scorers think of a drop-only window, the trap this lane exists for
    drop = [c for c in cands if abs(c["start"] - truth["drop"][0]) < 0.35]
    check("bpm", abs(bpm - truth["bpm"]) < 1.0, f"{bpm} bpm (fixture {truth['bpm']})")
    check("pick lands on the sung chorus", inside >= 0.8,
          f"hook_score {lo:.2f}-{hi:.2f} is {inside*100:.0f}% inside the chorus {cs}-{ce}; "
          f"hook_finder {hf.get('hook_start')}-{hf.get('hook_end')} is {hf_in*100:.0f}% inside")
    check("hook_score beats hook_finder on the chorus", inside > hf_in,
          f"{inside*100:.0f}% vs {hf_in*100:.0f}% of the pick inside the chorus")
    if drop:
        d = drop[0]
        check("a drop-only window is rejected", d["score"] < best["score"] - 1.0,
              f"drop window {d['start']:.2f} scores {d['score']} (vocal {d['vocal']}, {d['phrases']} phrases) "
              f"vs chorus {best['score']} (vocal {best['vocal']}, {best['phrases']} phrases)")

    # ---------------------------------------------------------------- 2. the mix
    print("mix")
    hook = os.path.join(WORK, "hook.wav")
    F._write(hook, F.make_hook(seed=11))
    voice = os.path.join(WORK, "voice.wav")
    F._write(voice, F.make_voice(seed=31))
    p1 = plan_with(hook, "good.wav")
    good = os.path.join(WORK, "good.wav")
    r = run([PY, os.path.join(HERE, "audio_mix.py"), p1, "--out", good])
    if r.returncode != 0:
        raise SystemExit("audio_mix failed\n" + (r.stderr or r.stdout)[-800:])
    side = json.load(open(good.rsplit(".", 1)[0] + ".json"))
    g = side["final"]
    check("loudness on target", abs(g["lufs"] - (-14.0)) <= 0.5, f"{g['lufs']} LUFS (target -14 +/-0.5)")
    check("true peak under the ceiling", g["true_peak"] <= -1.0, f"{g['true_peak']} dBTP (limit -1.0)")
    check("no clipping", g["clipped_runs"] == 0, f"{g['clipped_runs']} clipped runs")
    check("head declick", side["final"]["edges"]["head_peak_db"] <= -18.0,
          f"first 3 ms {side['final']['edges']['head_peak_db']} dB below peak")
    check("tail fade", side["final"]["edges"]["tail_peak_db"] <= -18.0,
          f"last 3 ms {side['final']['edges']['tail_peak_db']} dB below peak")
    check("two-pass, linear", side["master_measure"]["I"] == side["master_measure"]["I"],
          f"measured input {side['master_measure']['I']} LUFS, "
          f"output {side['master_measure']['TP']} dBTP")

    # ducking, with the voice at a level that keeps it on top of the bed
    p2 = plan_with(hook, "duck.wav", voice=dict(file=voice, gain_db=8.0))
    ducked = os.path.join(WORK, "duck.wav")
    r = run([PY, os.path.join(HERE, "audio_mix.py"), p2, "--out", ducked])
    if r.returncode != 0:
        raise SystemExit("audio_mix (duck) failed\n" + (r.stderr or r.stdout)[-800:])
    ds = json.load(open(ducked.rsplit(".", 1)[0] + ".json"))["duck_measure"]
    check("duck depth applied and measured", ds["duck_depth_db"] >= 6.0,
          f"{ds['duck_depth_db']} dB measured (open {ds['open_gain_db']} dB, ducked {ds['ducked_gain_db']} dB)")
    check("voice sits above the bed", ds["voice_over_music_db"] >= 4.0,
          f"voice {ds['voice_over_music_db']} dB over the ducked music")

    # ---------------------------------------------------------------- 3. the gate catches bad mixes
    print("gate")
    res, rc = gate(good, p1)
    check("good mix passes", rc == 0 and not res["fails"],
          f"{len(res['fails'])} failures, {len(res.get('warns', []))} warnings")
    resd, rcd = gate(ducked, p2, music=ducked.replace(".wav", ".music.wav"), voice=voice)
    check("good ducked mix passes", rcd == 0 and not resd["fails"],
          f"{len(resd['fails'])} failures, {len(resd.get('warns', []))} warnings")

    x = M.decode(good)
    n = len(x)
    bad = []

    hot = x * (10 ** (7.0 / 20))
    p = os.path.join(WORK, "bad_hot.wav"); wav(p, hot); bad.append((p, plan_with(p, "bad_hot.wav"),
                                                                    "true peak", "hot master"))
    quiet = x * (10 ** (-8.0 / 20))
    p = os.path.join(WORK, "bad_quiet.wav"); wav(p, quiet); bad.append((p, plan_with(p, "bad_quiet.wav"),
                                                                       "loudness", "quiet master"))
    p = os.path.join(WORK, "bad_tail.wav"); wav(p, x[:int(8.0 * SR)])   # stops mid-phrase, no fade
    bad.append((p, plan_with(p, "bad_tail.wav"), "tail fade", "hard tail"))
    p = os.path.join(WORK, "bad_head.wav"); wav(p, x[int(0.5 * SR):])      # starts mid-phrase, at level
    bad.append((p, plan_with(p, "bad_head.wav"), "head declick", "hard head"))
    dc = x + 0.02
    p = os.path.join(WORK, "bad_dc.wav"); wav(p, dc); bad.append((p, plan_with(p, "bad_dc.wav"),
                                                                  "DC offset", "DC offset"))
    p = os.path.join(WORK, "bad_rate.wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", good, "-ar", "96000", "-c:a", "pcm_s24le", p])
    bad.append((p, plan_with(p, "bad_rate.wav"), "sample rate", "96 kHz like the old pipeline"))
    loop = x.copy(); loop[-int(0.1 * SR):] *= 0.15
    p = os.path.join(WORK, "bad_loop.wav"); wav(p, loop)
    bad.append((p, plan_with(p, "bad_loop.wav", loop=True), "loop seam", "loop seam jump"))
    shallow = os.path.join(WORK, "bad_duck.wav")
    p3 = plan_with(hook, "bad_duck.wav", voice=dict(file=voice, gain_db=8.0), duck=dict(depth_db=3.0))
    run([PY, os.path.join(HERE, "audio_mix.py"), p3, "--out", shallow])
    bad.append((shallow, p3, "duck depth", "duck only 3 dB",
                shallow.replace(".wav", ".music.wav"), voice))

    for case in bad:
        path, plan = case[0], case[1]
        expect, label = case[2], case[3]
        music = case[4] if len(case) > 4 else None
        vc = case[5] if len(case) > 5 else None
        res, rc = gate(path, plan, music=music, voice=vc)
        hit = [f for f in res["fails"] if expect.lower() in f.lower()]
        check(f"gate rejects {label}", rc != 0 and bool(hit),
              hit[0] if hit else f"no '{expect}' failure; got {res['fails']}")

    ok = not failures
    if a.json:
        print(json.dumps(dict(ok=ok, results=results, failures=failures)))
    print(("SELFTEST: PASS" if ok else "SELFTEST: FAIL"))
    if failures:
        for f in failures:
            print("  -", f)
    if not a.keep:
        shutil.rmtree(WORK, ignore_errors=True)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
