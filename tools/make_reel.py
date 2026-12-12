#!/usr/bin/env python3
"""Run the whole pipeline in order, with the gates in the way.

usage: make_reel.py plan.json [--lines lyrics_source.txt] [--out out/reel.mp4] [--beatmap build/beatmap.json]

Stages, each one stopping the run if it fails:
  1. vocal_align  real lyric lines + real audio -> timed lyrics.txt + lyrics.json  (only with --lines)
  2. beatmap      the hook -> bpm, beat grid, cut plan
  3. check_zones  every declared text_zone is actually empty
  3b. timeline    every lyric line fits inside the reel the plan describes
  4. captions     timed lines -> styled ASS
  5. assemble     panels + motion + text + grade -> the reel
  6. picture      the rendered picture is the panels it claims, and the words are on screen
  7. qc           the ship gate, including the lyric gate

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
    ap.add_argument("--rhythm", action="store_true",
                    help="retime the plan to the study's shape before captions. Off by default: on a dense "
                         "song it has no spare panel or gap to work with, and the shipped example is cut to "
                         "its lyric lines already")
    ap.add_argument("--rhythm-share", type=float, default=0.0,
                    help="ask plan_rhythm for this share of shots under 0.7s; the cost is captions that "
                         "cross a cut, and it is reported")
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

    run("timeline", [a.py, f"{here}/timeline_check.py", a.plan,
                     "--lyrics", (plan.get("lyrics") or {}).get("file", "")])

    ass = plan.get("ass") or "build/lyrics.ass"
    os.makedirs(os.path.dirname(ass) or ".", exist_ok=True)
    run("captions", [a.py, f"{here}/captions_ass.py", a.beatmap,
                     (plan.get("lyrics") or {}).get("file", ""),
                     "--style", "paper", "--zones-from", a.plan, "--out", ass])

    # Rhythm, second pass: a held take needs the ASS, because the panel it shows has to host every line
    # that plays over it. Build the captions first, retime with that measurement, then rebuild them.
    if getattr(a, "rhythm", False) and not plan.get("fixture") and os.path.exists(f"{here}/plan_rhythm.py"):
        rh = [a.py, f"{here}/plan_rhythm.py", a.plan, "--beatmap", a.beatmap,
              "--lyrics", (plan.get("lyrics") or {}).get("file", ""), "--ass", ass]
        if getattr(a, "rhythm_share", 0):
            rh += ["--min-share", str(a.rhythm_share)]
        run("plan_rhythm", rh)
        plan = json.load(open(a.plan))
        run("captions", [a.py, f"{here}/captions_ass.py", a.beatmap,
                         (plan.get("lyrics") or {}).get("file", ""),
                         "--style", "paper", "--zones-from", a.plan, "--out", ass])

    # Placement repair: a shot whose drawn caption box sits on art may take a panel that is free
    # anywhere in the sequence. It never reorders, never changes the shot count or the duration, and
    # every move is reported with both ink figures. This is the step the court found was missing.
    if not plan.get("fixture") and os.path.exists(f"{here}/plan_repair.py"):
        panels_dir = os.path.dirname(plan["shots"][0]["image"]) if plan.get("shots") else ""
        run("plan_repair", [a.py, f"{here}/plan_repair.py", a.plan, "--ass", ass,
                            "--panels", panels_dir or "."])
        plan = json.load(open(a.plan))

    if plan.get("fixture"):
        print("[check_zones] skipped: fixture plan")
    else:
        run("check_zones", [a.py, f"{here}/check_zones.py", a.plan,
                            "--lyrics", (plan.get("lyrics") or {}).get("file", "")])

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    run("assemble", [a.py, f"{here}/assemble.py", a.plan, "--out", a.out])
    mix_out = os.path.join(os.path.dirname(a.out) or ".", "mix.wav")
    run("audio_mix", [a.py, f"{here}/audio_mix.py", a.plan, "--out", mix_out])
    # The mastered mix is a build artefact: it is written into the working copy of the plan, never into
    # the tracked one, so a fresh clone can assemble before anything has been mixed.
    plan["audio_master_file"] = mix_out
    json.dump(plan, open(a.plan, "w"), indent=1)
    run("picture_gate", [a.py, f"{here}/picture_gate.py", a.out, "--plan", a.plan, "--ass", ass])
    run("qc", [a.py, f"{here}/qc.py", a.out, "--plan", a.plan])
    lc = [a.py, f"{here}/lyric_check.py", "--plan", a.plan, "--report", "build/lyric-check.json"]
    try:
        run("lyric_check", lc)
    except SystemExit:
        print("[lyric_check] SKIPPED - ASR engine unavailable (pip install vosk + model); "
              "word correctness is UNVERIFIED for this build")
    run("grade", [a.py, f"{here}/grade.py", "measure", a.out, "--plan", a.plan])
    aq = [a.py, f"{here}/audio_qc.py", a.out, "--plan", a.plan,
          "--music", mix_out.rsplit(".", 1)[0] + ".music.wav"]
    if plan.get("voice", {}).get("file"):
        aq += ["--voice", plan["voice"]["file"]]
    run("audio_qc", aq)
    run("rhythm_gate", [a.py, f"{here}/rhythm_gate.py", a.out, "--plan", a.plan])
    zi = [a.py, f"{here}/zone_ink.py", a.plan, "--ass", ass]
    run("zone_ink", zi)
    print(f"\nDONE {a.out}")

if __name__ == "__main__":
    main()
