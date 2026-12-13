#!/usr/bin/env python3
"""One gated command for the whole vertical chain.

usage: make_reel_vertical.py build/plan-v.json --lines examples/example-04/lyrics_source.txt \
         --out out/reel-v.mp4

Stages, each one stopping the run before the render if it fails:
  1. vocal_align      real lyric lines + real audio -> timed lines + the track hash
  2. beatmap          the hook -> bpm, beat grid
  3. check_vertical   the 9:16 gate: safe area, shelf clearance at the widest zoom, zones, type scale
  4. captions         timed lines -> ASS at 1080x1920
  5. assemble         paper stage + band + move + text + grade -> the reel
  6. qc               the shared ship gate (duration, shot rhythm, lyric timing, loudness, black frames)
  7. check_vertical   the render gate: the frame it actually made

Nothing renders until the words are on the vocal and every line is inside the Instagram clear area,
so a 900 px-wide mistake costs seconds instead of a render you then have to watch.
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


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
    ap.add_argument("--out", default="out/reel-v.mp4")
    ap.add_argument("--beatmap", default="build/beatmap.json")
    ap.add_argument("--stages", default="", help="keep the paper stages here for inspection")
    ap.add_argument("--py", default=sys.executable or "python3")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    audio = plan.get("audio", "")
    if not audio or not os.path.exists(audio):
        sys.exit(f"plan.audio missing or not found: {audio!r}")

    # One command, not two. A 16:9 plan has to be re-framed to 1080x1920 before anything vertical can score
    # it, and asking the reader to run plan_vertical.py first is how this command used to fail with "plan is
    # 1280x720, a vertical reel is 1080x1920". Stage the vertical plan here and carry it through every stage.
    work = a.plan
    if (int(plan.get("w", 0)), int(plan.get("h", 0))) != (1080, 1920):
        stem = os.path.splitext(os.path.basename(a.plan))[0]
        staged = os.path.join(os.path.dirname(a.plan) or "build", f"{stem}-vertical.json")
        run("plan_vertical", [a.py, f"{HERE}/plan_vertical.py", a.plan, "--out", staged])
        work = staged
        plan = json.load(open(work))
        print(f"[plan_vertical] working plan: {work}")

    if a.lines:
        lyr = plan.get("lyrics") or {}
        out_lyr = lyr.get("file") or "build/lyrics-v.txt"
        os.makedirs(os.path.dirname(out_lyr) or ".", exist_ok=True)
        run("vocal_align", [a.py, f"{HERE}/vocal_align.py", audio, a.lines,
                            "--out", out_lyr, "--meta", os.path.splitext(out_lyr)[0] + ".json"])
        meta = json.load(open(os.path.splitext(out_lyr)[0] + ".json"))
        plan["lyrics"] = dict(file=out_lyr, audio_sha256=meta["audio_sha256"],
                              title=lyr.get("title", os.path.basename(audio)))
        json.dump(plan, open(work, "w"), indent=1)
        print(f"[vocal_align] plan.lyrics updated: {out_lyr}")

    os.makedirs(os.path.dirname(a.beatmap) or ".", exist_ok=True)
    run("beatmap", [a.py, f"{HERE}/beatmap.py", audio, "--out", a.beatmap])

    lyr_file = (plan.get("lyrics") or {}).get("file", "")
    # The shots were timed to the OLD lyric lines. Re-aligning the words without re-timing the shots leaves
    # every caption running past the shot it was cut for - measured at 0.02 to 0.12 s on six of thirteen lines,
    # which qc reports as "does not sit inside the shot(s) drawn for it". Re-time them to the lines the
    # aligner just wrote, then quantise (plan_from_lyrics does both).
    if a.lines and lyr_file:
        run("plan_from_lyrics", [a.py, f"{HERE}/plan_from_lyrics.py", work, "--lyrics", lyr_file])
        plan = json.load(open(work))
    run("check_vertical", [a.py, f"{HERE}/check_vertical.py", work, "--lyrics", lyr_file])

    ass = plan.get("ass") or "build/lyrics-v.ass"
    os.makedirs(os.path.dirname(ass) or ".", exist_ok=True)
    run("captions", [a.py, f"{HERE}/captions_vertical.py", a.beatmap, lyr_file,
                     "--zones-from", work, "--out", ass])

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    asm = [a.py, f"{HERE}/assemble_vertical.py", work, "--out", a.out]
    if a.stages:
        asm += ["--keep-stages", a.stages]
    run("assemble", asm)

    run("qc", [a.py, f"{HERE}/qc.py", a.out, "--plan", work])
    run("check_vertical", [a.py, f"{HERE}/check_vertical.py", work, "--video", a.out,
                           "--lyrics", lyr_file])
    print(f"\nDONE {a.out}")


if __name__ == "__main__":
    main()
