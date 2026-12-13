#!/usr/bin/env python3
"""Run the whole pipeline in order, with the gates in the way.

usage: make_reel.py plan.json [--lines lyrics_source.txt] [--out out/reel.mp4] [--beatmap build/beatmap.json]

Stages, each one stopping the run if it fails:
  0. stage        the plan you passed -> a working copy under build/, which is the only plan written to
  1. vocal_align  real lyric lines + real audio -> timed lyrics.txt + lyrics.json  (only with --lines)
  2. beatmap      the hook -> bpm, beat grid, cut plan
  2b. plan_from_lyrics  cut every shot at its own lyric line, so the picture timeline and the sung
                  timeline are the same clock. The lyric file is the authority for when a line is sung.
  3b. timeline    every lyric line fits inside the reel the plan describes
  4. captions     timed lines -> styled ASS
  5. assemble     panels + motion + text + grade -> the reel
  6. picture      the rendered picture is the panels it claims, and the words are on screen
  7. qc           the ship gate, including the lyric gate

Nothing is rendered until the words are on the vocal and the zones are clean, so a bad plan fails in
seconds instead of after a render you then have to inspect by eye.

The plan you pass in is never modified. Earlier this tool rewrote its input in four places (the lyric
metadata, the rhythm pass, the placement repair, the mastered mix), so a second run measured a different
plan than the first: the same command could pass and then fail, and a gate whose verdict depends on how
many times it has run cannot certify anything. Every write now goes to build/staged-<name>.json, and the
staged path is printed first so a log says which plan produced the numbers.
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

def lyric_check_outcome(rc):
    """What the run does with lyric_check's exit code.

    0 is a clean verdict. 78 (EX_CONFIG) means this machine has no ASR engine, so the words were not
    verified - that is tolerated and said out loud. Anything else is a verdict about the words - 1 means
    lines that are not in the audio, 2 means nothing was heard at all - and a verdict fails the run. A gate
    must not become a note.
    """
    if rc == 0:
        return "ok"
    if rc == 78:
        return "skipped"
    return "fail"


SKIPPED = []


def skip(stage, why):
    """Record a stage this run did not gate, and say so. The banner at the end names them all."""
    SKIPPED.append(stage)
    print(f"[{stage}] skipped: {why}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--lines", default="", help="lyric source, one line per sung phrase, in order")
    ap.add_argument("--out", default="out/reel.mp4")
    ap.add_argument("--beatmap", default="build/beatmap.json")
    ap.add_argument("--py", default=sys.executable or "python3")
    ap.add_argument("--staged", default="",
                    help="where to write the working copy of the plan (default build/staged-<name>.json)")
    ap.add_argument("--rhythm", action="store_true",
                    help="retime the plan to the study's shape before captions. Off by default: on a dense "
                         "song it has no spare panel or gap to work with, and the shipped example is cut to "
                         "its lyric lines already")
    ap.add_argument("--under-vocal", action="store_true",
                    help="cut INSIDE sung lines on percussive beats, keeping the caption running across the "
                         "cut - the reference's fast cut. Each split is only made when both panels host the "
                         "caption, and every one is reported")
    ap.add_argument("--rhythm-share", type=float, default=0.0,
                    help="ask plan_rhythm for this share of shots under 0.7s; the cost is captions that "
                         "cross a cut, and it is reported")
    a = ap.parse_args()

    given = json.load(open(a.plan))
    # The fixture marker is refused on a plan that declares a real track: see plan_guard.fixture_marker_error.
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import plan_guard
    marker = plan_guard.fixture_marker_error(given)
    if marker:
        sys.exit(f"REFUSED: {marker}")
    audio = given.get("audio", "")
    if not audio or not os.path.exists(audio):
        sys.exit(f"plan.audio missing or not found: {audio!r}")
    here = os.path.dirname(os.path.abspath(__file__))

    # Stage 0. One working copy, and it is the only plan anything writes to.
    work = a.staged or os.path.join("build", "staged-" + os.path.basename(a.plan))
    os.makedirs(os.path.dirname(work) or ".", exist_ok=True)
    if os.path.abspath(work) == os.path.abspath(a.plan):
        sys.exit("--staged must not be the plan you passed: this tool never writes its input")
    # A mastered mix from an earlier run is a build artefact of THAT run: assemble honours it, so a stale
    # path cuts this reel to a foreign track (a 20s plan rendered as 17.67s because out/mix.wav belonged to
    # the stand-in). Drop it here; this run sets its own after mixing.
    given.pop("audio_master_file", None)
    json.dump(given, open(work, "w"), indent=1)
    print(f"[stage] working copy {work} (from {a.plan}; the input is never written)")
    plan = json.load(open(work))

    if a.lines:
        lyr = plan.get("lyrics") or {}
        out_lyr = lyr.get("file") or "build/lyrics.txt"
        os.makedirs(os.path.dirname(out_lyr) or ".", exist_ok=True)
        run("vocal_align", [a.py, f"{here}/vocal_align.py", audio, a.lines,
                            "--out", out_lyr, "--meta", os.path.splitext(out_lyr)[0] + ".json"])
        meta = json.load(open(os.path.splitext(out_lyr)[0] + ".json"))
        plan["lyrics"] = dict(file=out_lyr, audio_sha256=meta["audio_sha256"],
                              title=lyr.get("title", os.path.basename(audio)))
        json.dump(plan, open(work, "w"), indent=1)
        print(f"[vocal_align] plan.lyrics updated: {out_lyr}")

    os.makedirs(os.path.dirname(a.beatmap) or ".", exist_ok=True)
    run("beatmap", [a.py, f"{here}/beatmap.py", audio, "--out", a.beatmap])

    # Stage 2b. The picture timeline is the sung timeline. A plan hand-cut to a different recording (or
    # to a stand-in track) has cuts that fall between the lines, and a caption then runs over the cut
    # onto a panel composed for another line - which is what the placement gate kept finding.
    lyric_file = (plan.get("lyrics") or {}).get("file", "")
    if lyric_file and os.path.exists(lyric_file) and plan.get("fixture"):
        skip("plan_from_lyrics", "fixture plan")
    elif lyric_file and os.path.exists(lyric_file):
        if plan.get("rhythm"):
            # Already retimed against these lyrics: plan_rhythm cut every shot at its own line and kept the
            # original shot list in rhythm.source_shots. Re-cutting here would silently throw that away.
            print("[plan_from_lyrics] skipped: the plan is already retimed (plan.rhythm is present)")
        else:
            # Only re-cut when a sung line does not fit inside the shot that carries it: that is the
            # defect this stage exists to repair. A plan already cut at its lines is left alone, because
            # imposing this cut pattern on a plan that has one is not a repair, it is a rewrite.
            rows = [l.strip().split("|") for l in open(lyric_file, encoding="utf-8")
                    if l.strip() and not l.startswith("#")]
            spans, t = [], 0.0
            for sh in plan["shots"]:
                spans.append((t, t + float(sh.get("dur") or 0.0)))
                t += float(sh.get("dur") or 0.0)
            off = []
            for k, r in enumerate(rows):
                s0, s1 = float(r[0]), float(r[1])
                if not any(s0 >= a0 - 0.02 and s1 <= a1 + 0.02 for a0, a1 in spans):
                    off.append(k)
            if off:
                print(f"[plan_from_lyrics] {len(off)} line(s) do not fit inside the shot that carries "
                      f"them (first {off[:5]}): re-cutting every shot at its own line")
                run("plan_from_lyrics", [a.py, f"{here}/plan_from_lyrics.py", work, "--lyrics", lyric_file])
                plan = json.load(open(work))
            else:
                print("[plan_from_lyrics] skipped: every sung line already sits inside its own shot")

    run("timeline", [a.py, f"{here}/timeline_check.py", work, "--lyrics", lyric_file])

    ass = plan.get("ass") or "build/lyrics.ass"
    os.makedirs(os.path.dirname(ass) or ".", exist_ok=True)
    run("captions", [a.py, f"{here}/captions_ass.py", a.beatmap, lyric_file,
                     "--style", "paper", "--zones-from", work, "--out", ass])

    # Rhythm, second pass: a held take needs the ASS, because the panel it shows has to host every line
    # that plays over it. Build the captions first, retime with that measurement, then rebuild them.
    if a.rhythm and plan.get("fixture"):
        skip("plan_rhythm", "fixture plan")
    elif a.rhythm and os.path.exists(f"{here}/plan_rhythm.py"):
        rh = [a.py, f"{here}/plan_rhythm.py", work, "--beatmap", a.beatmap,
              "--lyrics", lyric_file, "--ass", ass, "--out", work]
        if a.rhythm_share:
            rh += ["--min-share", str(a.rhythm_share)]
        run("plan_rhythm", rh)
        plan = json.load(open(work))
        run("captions", [a.py, f"{here}/captions_ass.py", a.beatmap, lyric_file,
                         "--style", "paper", "--zones-from", work, "--out", ass])

    # Fast cuts under the running vocal: the picture hits on a beat inside a sung phrase while the caption
    # keeps running. Needs the ASS, because the caption has to be clean on both panels the cut joins.
    if a.under_vocal and plan.get("fixture"):
        skip("cut_under_vocal", "fixture plan")
    elif a.under_vocal and os.path.exists(f"{here}/cut_under_vocal.py"):
        uv = os.path.splitext(work)[0] + ".uv.json"
        run("cut_under_vocal", [a.py, f"{here}/cut_under_vocal.py", work, "--ass", ass,
                                "--beatmap", a.beatmap, "--lyrics", lyric_file, "--out", uv])
        work = uv
        plan = json.load(open(work))
        print(f"[cut_under_vocal] the split plan is {work}; the staged copy is left as it was")
        run("captions", [a.py, f"{here}/captions_ass.py", a.beatmap, lyric_file,
                         "--style", "paper", "--zones-from", work, "--out", ass])

    # Placement repair: a shot whose drawn caption box sits on art may take a panel that is free
    # anywhere in the sequence. It never reorders, never changes the shot count or the duration, and
    # every move is reported with both ink figures.
    if plan.get("fixture"):
        skip("plan_repair", "fixture plan")
    elif os.path.exists(f"{here}/plan_repair.py"):
        panels_dir = os.path.dirname(plan["shots"][0]["image"]) if plan.get("shots") else ""
        run("plan_repair", [a.py, f"{here}/plan_repair.py", work, "--ass", ass,
                            "--panels", panels_dir or ".", "--apply", "--out", work])
        plan = json.load(open(work))

    if plan.get("fixture"):
        skip("check_zones", "fixture plan")
    else:
        run("check_zones", [a.py, f"{here}/check_zones.py", work, "--lyrics", lyric_file])

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    run("assemble", [a.py, f"{here}/assemble.py", work, "--out", a.out])
    mix_out = os.path.join(os.path.dirname(a.out) or ".", "mix.wav")
    run("audio_mix", [a.py, f"{here}/audio_mix.py", work, "--out", mix_out])
    # The mastered mix is a build artefact: it goes into the working copy, never into the plan given.
    plan["audio_master_file"] = mix_out
    json.dump(plan, open(work, "w"), indent=1)
    run("picture_gate", [a.py, f"{here}/picture_gate.py", a.out, "--plan", work, "--ass", ass])
    run("qc", [a.py, f"{here}/qc.py", a.out, "--plan", work])
    if plan.get("fixture"):
        skip("qc.lyric_gate", "fixture plan (qc says so on its own line too)")
    lc = [a.py, f"{here}/lyric_check.py", "--plan", work, "--report", "build/lyric-check.json"]
    print(f"[lyric_check] {' '.join(lc)}")
    _lc = subprocess.run(lc, capture_output=True, text=True)
    if (_lc.stdout or "").strip():
        print("  " + _lc.stdout.strip().replace("\n", "\n  "))
    _outcome = lyric_check_outcome(_lc.returncode)
    if _outcome == "skipped":
        # No engine on this machine. That is the only code this stage tolerates: a verdict - the words are
        # not in the audio (1), or nothing was heard at all (2) - fails the run like any other gate.
        print("[lyric_check] SKIPPED: no ASR engine here, so the words were not verified against the song")
    elif _outcome == "fail":
        if (_lc.stderr or "").strip():
            print("  " + _lc.stderr.strip().replace("\n", "\n  "))
        sys.exit("FAILED at lyric_check")
    # A fixture plan is built to exercise the chain, not to look like the references: its panels carry no
    # grain and one saturation mode by construction, so the style gates cannot pass and are not asked to.
    # They are skipped by name and out loud; every other stage still runs.
    if plan.get("fixture"):
        skip("grade", "fixture plan (no grain, one saturation mode by construction)")
    else:
        run("grade", [a.py, f"{here}/grade.py", "measure", a.out, "--plan", work])
    aq = [a.py, f"{here}/audio_qc.py", a.out, "--plan", work,
          "--music", mix_out.rsplit(".", 1)[0] + ".music.wav"]
    if plan.get("voice", {}).get("file"):
        aq += ["--voice", plan["voice"]["file"]]
    run("audio_qc", aq)
    if plan.get("fixture"):
        skip("rhythm_gate", "fixture plan (its cut rhythm is the fixture's, not an edit's)")
    else:
        run("rhythm_gate", [a.py, f"{here}/rhythm_gate.py", a.out, "--plan", work])
    run("zone_ink", [a.py, f"{here}/zone_ink.py", work, "--ass", ass])
    print(f"\nDONE {a.out}\n     staged plan: {work}")
    if SKIPPED:
        print("\nNOT GATED: this plan is marked fixture, so these stages did not run: " + ", ".join(SKIPPED))
        print("           exit 3 means the pipeline ran and produced a file, but the reel was not gated.")
        sys.exit(3)

if __name__ == "__main__":
    main()
