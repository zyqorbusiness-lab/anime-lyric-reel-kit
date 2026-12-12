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

    if plan.get("fixture"):
        print("[check_zones] skipped: fixture plan")
    else:
        run("check_zones", [a.py, f"{here}/check_zones.py", a.plan,
                            "--lyrics", (plan.get("lyrics") or {}).get("file", "")])

    run("timeline", [a.py, f"{here}/timeline_check.py", a.plan,
                     "--lyrics", (plan.get("lyrics") or {}).get("file", "")])

    ass = plan.get("ass") or "build/lyrics.ass"
    os.makedirs(os.path.dirname(ass) or ".", exist_ok=True)
    run("captions", [a.py, f"{here}/captions_ass.py", a.beatmap,
                     (plan.get("lyrics") or {}).get("file", ""),
                     "--style", "paper", "--zones-from", a.plan, "--out", ass])

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    run("assemble", [a.py, f"{here}/assemble.py", a.plan, "--out", a.out])
    run("picture", [a.py, f"{here}/picture_gate.py", a.out, "--plan", a.plan,
                    "--ass", plan.get("ass") or ""])
    run("qc", [a.py, f"{here}/qc.py", a.out, "--plan", a.plan, "--beatmap", a.beatmap])
    print(f"\nDONE {a.out}")

if __name__ == "__main__":
    main()
