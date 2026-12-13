#!/usr/bin/env python3
"""The audio ship gate: does this reel's sound survive Instagram, and is the mix actually usable?

usage:
  audio_qc.py out/reel.mp4 --plan build/plan05.json [--music build/mix.music.wav] [--voice build/voice.wav]

It measures the DECODED audio of the delivered file (that is what the platform re-encodes), not the wav that
went into the encoder, and it fails on the things that make a reel sound amateur:

  loudness      -14 LUFS +/- 1 (Instagram normalises to about -14; outside this window the reel gets pulled
                up or down against every other reel in the feed)
  true peak     <= -1.0 dBTP (AAC re-encode overshoots; -0.2 dBTP masters clip after upload)
  clipping      no runs of pinned samples, sample peak under -0.2 dBFS
  encode rate   44.1 or 48 kHz (a 96 kHz AAC stream is a delivery bug, not a quality win)
  head/tail     a declick at the head and a fade or loop declick at the tail: no step at either end
  loop          if the plan loops, the end->start seam must not jump in level or in sample value
  holes         no silence inside the reel
  ducking       if there is a voice, the music must go down >= 6 dB under it and sit >= 4 dB below it
  out point     the reel must not end in the middle of the last sung phrase (needs plan.lyrics)

Every line prints the measured number next to the target, so a failure says what to change.
"""
import argparse, json, os, subprocess, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import audio_meter as M  # noqa: E402

TARGET = dict(lufs=-14.0, lufs_tol=1.0, true_peak=-1.0, sample_peak=-0.2, dc=0.002,
              corr_warn=0.2, seam_level=1.5, seam_step=0.02, duck_min=6.0, vmr_min=4.0)


def stream_info(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                       capture_output=True, text=True)
    return json.loads(p.stdout or "{}")


def audio_duration(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=duration,sample_rate,channels,bit_rate", "-of", "json", path],
                       capture_output=True, text=True)
    s = json.loads(p.stdout or "{}").get("streams", [{}])[0]
    return s


def video_duration(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=duration", "-of", "json", path], capture_output=True, text=True)
    streams = (json.loads(p.stdout or "{}").get("streams") or [])
    if not streams:
        return None          # audio-only file: nothing to compare the sound against
    try:
        return float(streams[0].get("duration"))
    except (TypeError, ValueError):
        return None


def last_lyric_end(plan):
    lyr = (plan.get("lyrics") or {}).get("file")
    if not lyr or not os.path.exists(lyr):
        return None
    rows = [l.split("|") for l in open(lyr, encoding="utf-8") if l.strip() and not l.startswith("#")]
    if not rows:
        return None
    return max(float(r[1]) for r in rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--plan", default="")
    ap.add_argument("--music", default="", help="music-only stem written by audio_mix.py, to verify ducking")
    ap.add_argument("--voice", default="", help="voice stem, to verify ducking")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    plan = json.load(open(a.plan)) if a.plan else {}
    # The gate-appropriate check: the fixture marker and the zone vocabulary, never the render-path
    # requirements. A gate has to be able to say "no ASS, nothing to score" and let its own message stand.
    _here = os.path.dirname(os.path.abspath(__file__))
    if _here not in sys.path:
        sys.path.insert(0, _here)
    import plan_guard as _pg
    _bad = _pg.validate(plan, getattr(a, "lyrics", "") or "", os.path.dirname(os.path.abspath(a.plan)))
    if _bad:
        sys.exit("plan will not load:\n  " + "\n  ".join(_bad))

    fails, warns, notes = [], [], []
    x = M.decode(a.file)
    l = M.loudness(x)
    tp = M.true_peak_db(x)
    sp = M.sample_peak_db(x)
    dc = M.dc_offset(x)
    corr = M.correlation(x)
    edges = M.edge_stats(x)
    seam = M.loop_seam(x)
    holes = M.silence_gaps(x)
    info = audio_duration(a.file)
    sr = int(info.get("sample_rate") or 0)
    ch = int(info.get("channels") or 0)
    adur = len(x) / M.SR
    vdur = video_duration(a.file)

    def line(name, got, ok, target, unit=""):
        tag = "ok  " if ok else "FAIL"
        notes.append(f"  {name:12s} {got}{unit:3s} target {target:14s} {tag}")
        return ok

    # ---- loudness and peaks
    lufs = l["i"]
    if lufs is None:
        fails.append("loudness unmeasurable: the audio is silent or missing")
    else:
        if not line("loudness", f"{lufs:.2f}", abs(lufs - TARGET["lufs"]) <= TARGET["lufs_tol"],
                    f"{TARGET['lufs']:.1f} +/-{TARGET['lufs_tol']}", " LUFS"):
            fails.append(f"loudness {lufs:.2f} LUFS is outside {TARGET['lufs']:.1f}+/-{TARGET['lufs_tol']} - "
                         f"{'raise' if lufs < TARGET['lufs'] else 'lower'} it by "
                         f"{abs(lufs - TARGET['lufs']):.1f} dB")
        elif abs(lufs - TARGET["lufs"]) > 0.4:
            warns.append(f"loudness {lufs:.2f} LUFS is inside the gate but more than 0.4 LU off target")
    if tp is None:
        fails.append("true peak unmeasurable")
    elif not line("true peak", f"{tp:.2f}", tp <= TARGET["true_peak"], f"<= {TARGET['true_peak']}", " dBTP"):
        fails.append(f"true peak {tp:.2f} dBTP is over {TARGET['true_peak']} - it will clip after Instagram's "
                     f"AAC pass; pull the master down {abs(tp - TARGET['true_peak']):.1f} dB")
    if not line("sample peak", f"{sp:.2f}", sp <= TARGET["sample_peak"], f"<= {TARGET['sample_peak']}", " dBFS"):
        fails.append(f"sample peak: {sp:.2f} dBFS is at or over the ceiling")
    runs = M.clipped_runs(x)
    if not line("clipping", str(runs), runs == 0, "0 runs"):
        fails.append(f"clipping: {runs} clipped runs in the delivered audio")
    if l["lra"] is not None:
        notes.append(f"  {'LRA':12s} {l['lra']:.2f} LU        (reported, not gated: a real song sits 3-8 LU)")
        if l["lra"] is not None and l["lra"] < 0.4:
            warns.append(f"LRA {l['lra']:.2f} LU is almost flat - the master is squashed or the source is a loop")
        if l["lra"] is not None and l["lra"] > 14:
            warns.append(f"LRA {l['lra']:.1f} LU is wide - a quiet verse next to a loud hook will be hard to "
                         f"level on a phone")

    # ---- delivery format
    if sr not in (44100, 48000):
        fails.append(f"sample rate: {sr} Hz - deliver 44100 or 48000; anything else is re-sampled by the "
                     f"platform and wastes bitrate")
        notes.append(f"  {'sample rate':12s} {sr} Hz      target 44100/48000   FAIL")
    else:
        notes.append(f"  {'sample rate':12s} {sr} Hz      target 44100/48000   ok  ")
    if ch != 2:
        fails.append(f"channels: {ch} audio channel(s) - deliver stereo")
    if not line("DC offset", f"{max(abs(v) for v in dc):.5f}", max(abs(v) for v in dc) <= TARGET["dc"],
                f"<= {TARGET['dc']}"):
        fails.append(f"DC offset: the master rides {max(abs(v) for v in dc):.4f} off centre - high-pass it")
    if corr is not None:
        if corr < 0.0:
            fails.append(f"L/R correlation: {corr} - the channels fight each other and the reel loses level "
                         f"on a phone speaker")
        elif corr < TARGET["corr_warn"]:
            warns.append(f"L/R correlation {corr} is low - check for a phase problem when summed to mono")
        notes.append(f"  {'L/R corr':12s} {corr}       target >= 0.0        "
                     f"{'ok  ' if corr >= 0 else 'FAIL'}")

    # ---- head, tail, loop
    loop = bool(plan.get("loop"))
    if not line("head declick", f"{edges['head_peak_db']}", edges["head_peak_db"] <= -18.0, "<= -18 dB"):
        fails.append(f"head declick: the first 3 ms are only {edges['head_peak_db']} dB down from the peak - a hard start "
                     f"clicks; add a 5-10 ms fade in")
    tail_ok = edges["tail_peak_db"] <= -18.0
    if loop:
        if not line("loop seam", f"{seam['level_delta_db']}", abs(seam["level_delta_db"]) <= TARGET["seam_level"],
                    f"<= {TARGET['seam_level']} LU", " dB"):
            fails.append(f"loop seam: jumps {seam['level_delta_db']} dB between the last 200 ms and the first 200 ms - the loop point lands in a gap or on a different level; end the cut in music, or set loop false")
        if not line("loop step", f"{seam['step']}", seam["step"] <= TARGET["seam_step"], f"<= {TARGET['seam_step']}"):
            fails.append(f"loop step: steps {seam['step']:.3f} of full scale - that is an audible tick")
    else:
        if not line("tail fade", f"{edges['tail_peak_db']}", tail_ok, "<= -18 dB"):
            fails.append(f"tail fade: the last 3 ms are only {edges['tail_peak_db']} dB down from the peak - the reel "
                         f"stops mid-sound instead of ending")
    if holes:
        worst = max(b - a0 for a0, b in holes)
        if worst >= 0.5:
            fails.append(f"holes: {len(holes)} silent gap(s), worst {worst:.2f}s at {holes[0][0]:.2f}s - dead air")
        else:
            warns.append(f"{len(holes)} quiet gap(s) of up to {worst:.2f}s")

    # ---- duration against the picture
    if vdur:
        if adur < vdur - 0.10:
            fails.append(f"duration: audio is {adur:.2f}s but the picture is {vdur:.2f}s - {vdur - adur:.2f}s of the "
                         f"reel has no sound")
        elif adur > vdur + 0.25:
            warns.append(f"audio {adur:.2f}s runs {adur - vdur:.2f}s past the picture")
        notes.append(f"  {'duration':12s} {adur:.2f}s      picture {vdur:.2f}s      ok  ")

    # ---- out point vs the last sung line
    le = last_lyric_end(plan)
    if le:
        if adur < le - 0.10:
            warns.append(f"the reel ends at {adur:.2f}s but the last sung line runs to {le:.2f}s - the cut "
                         f"lands {le - adur:.2f}s inside the last phrase (fix the shot durations, not the mix)")
        notes.append(f"  {'out point':12s} {adur:.2f}s      last line {le:.2f}s    "
                     f"{'ok  ' if adur >= le - 0.10 else 'warn'}")

    # ---- ducking, measured from the stems, not from what the mixer said
    if a.voice and a.music:
        import audio_mix
        ds = audio_mix.voice_stats(a.file, a.music, a.voice)
        if not ds.get("measurable"):
            warns.append("ducking could not be measured (voice too short or too quiet in the stems)")
        else:
            if not line("duck depth", f"{ds['duck_depth_db']}", ds["duck_depth_db"] >= TARGET["duck_min"],
                        f">= {TARGET['duck_min']} dB", " dB"):
                fails.append(f"duck depth: the music only drops {ds['duck_depth_db']} dB under the voice - the words will "
                             f"fight the song; duck at least {TARGET['duck_min']} dB")
            if not line("voice/music", f"{ds['voice_over_music_db']}", ds["voice_over_music_db"] >= TARGET["vmr_min"],
                        f">= {TARGET['vmr_min']} dB", " dB"):
                fails.append(f"voice/music: the voice sits {ds['voice_over_music_db']} dB over the music - raise the voice "
                             f"gain until it is {TARGET['vmr_min']} dB or more above the bed")
            notes.append(f"  {'duck frames':12s} {ds['frames']} frames, voice present {ds['voice_share']*100:.0f}% "
                         f"of the reel")

    # ---- encode overshoot, when the sidecar from audio_mix is there
    side = ""
    if plan.get("audio"):
        cand = plan["audio"].rsplit(".", 1)[0] + ".json"
        if os.path.exists(cand):
            try:
                if json.load(open(cand)).get("out") == plan["audio"]:
                    side = cand
            except Exception:
                side = ""
    if side:
        try:
            s = json.load(open(side))
            pre = s.get("final", {}).get("true_peak")
            if pre is not None and tp is not None and tp - pre > 0.5:
                warns.append(f"AAC encode raised the true peak by {tp - pre:.2f} dB "
                             f"({pre} dBTP before encode, {tp} dBTP after)")
            notes.append(f"  {'encode':12s} {tp - pre:+.2f} dB      true peak change    ok  ")
        except Exception:
            pass

    result = dict(file=a.file, seconds=round(adur, 3), sample_rate=sr, channels=ch,
                  lufs=l["i"], lra=l["lra"], short_term_max=l["st_max"], true_peak=tp, sample_peak=sp,
                  clipped_runs=runs, dc=dc, lr_corr=corr, edges=edges, seam=seam,
                  silence=[(round(p, 2), round(q, 2)) for p, q in holes],
                  fails=fails, warns=warns)
    if a.json:
        print(json.dumps(result))
    else:
        print(f"{a.file}: {adur:.2f}s, {sr} Hz, {ch} ch")
        print("\n".join(notes))
        for w in warns:
            print("  WARN", w)
        if fails:
            print("AUDIO GATE: FAIL")
            for f in fails:
                print("  -", f)
        else:
            print("AUDIO GATE: PASS")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
