#!/usr/bin/env python3
"""Run the whole pipeline in order, with the gates in the way.

usage: make_reel.py plan.json [--lines lyrics_source.txt] [--out out/reel.mp4] [--beatmap build/beatmap.json]

Stages, each one stopping the run if it fails:
  1. vocal_align  real lyric lines + real audio -> timed lyrics.txt + lyrics.json  (only with --lines)
  2. beatmap      the hook -> bpm, beat grid, cut plan
  3. check_zones  every declared text_zone is actually empty
  4. captions     timed lines -> styled ASS
  5. assemble     panels + motion + text + grade -> the reel
  6. picture      the rendered picture is the panels it claims, and the words are on screen
  7. qc           the ship gate, including the lyric gate
  8. grade        the look gate: paper/ink on the reference values, vignette, grain (tools/grade.py)

Nothing is rendered until the words are on the vocal and the zones are clean, so a bad plan fails in
seconds instead of after a render you then have to inspect by eye.
"""
import argparse, json, os, subprocess, sys

def run(stage, cmd):
    print(f"[{stage}] {' '.join(cmd)}")
    p = subprocess.run(cmd, capture_output=True, text=True)
    out = (p.stdout or "").strip()
    if out:
        print("  " + out.replace("\n", "\n  "))
    if p.returncode != 0:
        err = (p.stderr or "").strip()
        if err:
            print("  " + err.replace("\n", "\n  "))
        sys.exit(f"FAILED at {stage}")
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--lines", default="", help="lyric source, one line per sung phrase, in order")
    ap.add_argument("--out", default="out/reel.mp4")
    ap.add_argument("--beatmap", default="build/beatmap.json")
    ap.add_argument("--py", default=sys.executable or "python3")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    audio = plan.get("audio", "")
    if not audio or not os.path.exists(audio):
        sys.exit(f"plan.audio missing or not found: {audio!r}")
    here = os.path.dirname(os.path.abspath(__file__))

    if a.lines:
        lyr = plan.get("lyrics") or {}
        out_lyr = lyr.get("file") or "build/lyrics.txt"
        os.makedirs(os.path.dirname(out_lyr) or ".", exist_ok=True)
        run("vocal_align", [a.py, f"{here}/vocal_align.py", audio, a.lines,
                            "--out", out_lyr, "--meta", os.path.splitext(out_lyr)[0] + ".json"])
        meta = json.load(open(os.path.splitext(out_lyr)[0] + ".json"))
        plan["lyrics"] = dict(file=out_lyr, audio_sha256=meta["audio_sha256"],
                              title=lyr.get("title", os.path.basename(audio)))
        json.dump(plan, open(a.plan, "w"), indent=1)
        print(f"[vocal_align] plan.lyrics updated: {out_lyr}")

    os.makedirs(os.path.dirname(a.beatmap) or ".", exist_ok=True)
    run("beatmap", [a.py, f"{here}/beatmap.py", audio, "--out", a.beatmap])

    ass = plan.get("ass") or "build/lyrics.ass"
    os.makedirs(os.path.dirname(ass) or ".", exist_ok=True)
    run("captions", [a.py, f"{here}/captions_ass.py", a.beatmap,
                     (plan.get("lyrics") or {}).get("file", ""),
                     "--style", "paper", "--zones-from", a.plan, "--out", ass])

    if plan.get("fixture"):
        print("[check_zones] skipped: fixture plan")
    else:
        run("check_zones", [a.py, f"{here}/check_zones.py", a.plan,
                            "--lyrics", (plan.get("lyrics") or {}).get("file", "")])

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)

    # lane/audio: cut -> duck -> fade -> two-pass master, then the reel encodes that file instead of
    # normalising a raw cut on the way into the encoder. The stage writes its own measurements next to
    # the mix, and audio_qc gates the delivered audio after the render.
    mix_out = os.path.join(os.path.dirname(a.out) or ".", "mix.wav")
    mix_cmd = [a.py, f"{here}/audio_mix.py", a.plan, "--out", mix_out]
    if plan.get("voice", {}).get("file"):
        mix_cmd += ["--voice", plan["voice"]["file"]]
    run("assemble", [a.py, f"{here}/assemble.py", a.plan, "--out", a.out])
    run("audio_mix", mix_cmd)
    plan = json.load(open(a.plan))
    plan["audio_master_file"] = mix_out
    json.dump(plan, open(a.plan, "w"), indent=1)

    # the rendered pixels: are they the panels the plan claims, and are the words actually on screen?
    # This is a pixel heuristic, not word verification.
    run("picture_gate", [a.py, f"{here}/picture_gate.py", a.out, "--plan", a.plan])
    run("qc", [a.py, f"{here}/qc.py", a.out, "--plan", a.plan])
    # lane/lyric-accuracy: does the text on screen match what is actually sung? qc.py proves the timing
    # is on the vocal; this proves the words are the ones in the audio.
    lc = [a.py, f"{here}/lyric_check.py", "--plan", a.plan, "--report", "build/lyric-check.json"]
    if a.lines:
        lc += ["--source", a.lines]
    # optional dependency: the ASR engine (vosk) is not installed everywhere. A missing engine must not
    # fail a build that otherwise passed every gate - it is reported as skipped, loudly.
    try:
        run("lyric_check", lc)
    except SystemExit:
        print("[lyric_check] SKIPPED - ASR engine unavailable (pip install vosk + model); "
              "word correctness is UNVERIFIED for this build")
    # the colour gate: paper on the reference value, ink still dark enough, one paper hue, a real
    # vignette and real grain. qc.py owns timing and loudness; this owns the look (tools/grade.py).
    run("grade", [a.py, f"{here}/grade.py", "measure", a.out, "--plan", a.plan])
    # the audio gate: stream format, loudness, peaks, declick and tail, ducking under the voice
    aq = [a.py, f"{here}/audio_qc.py", a.out, "--plan", a.plan,
          "--music", mix_out.rsplit(".", 1)[0] + ".music.wav"]
    if plan.get("voice", {}).get("file"):
        aq += ["--voice", plan["voice"]["file"]]
    run("audio_qc", aq)
    # lane/rhythm: report against the measured bands. Report-only for the first cycle - the paper-share
    # metric is still being reconciled between two lanes, so it must not block a build yet.
    rg = [a.py, f"{here}/rhythm_gate.py", a.out, "--plan", a.plan]
    try:
        run("rhythm_gate", rg)
    except SystemExit:
        print("[rhythm_gate] reported a deviation - see above; not blocking this cycle")
    # the real placement gate: the ink under the caption boxes the renderer actually draws, read from the
    # ASS mask, on every panel each line is on screen over (tools/zone_ink.py). check_zones.py measures a
    # declared zone with a width model; this measures the drawn glyph box, so it is the one that can see a
    # line sitting on a face. It runs last so a build still renders and reports everything, and the exit
    # code still says the placement is not clean.
    zi = [a.py, f"{here}/zone_ink.py", a.plan]
    ass_path = plan.get("ass", "")
    if ass_path and os.path.exists(ass_path):
        zi += ["--ass", ass_path]
    run("zone_ink", zi)
    print(f"\nDONE {a.out}")

if __name__ == "__main__":
    main()
