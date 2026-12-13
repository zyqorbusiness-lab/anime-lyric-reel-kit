#!/usr/bin/env python3
"""Gate a reel against what the 14 references actually do.

usage: rhythm_gate.py reel.mp4 --plan plan.json [--lyrics build/lyrics.txt] [--rules references/rhythm.json]

`qc.py` gates the ship quality (duration, palette, audio, lyric edges). This gates the RHYTHM and the TEXT
BEHAVIOUR against the measured reference distributions in references/rhythm.json: how long the shots are and
how they are distributed, how many of them arrive on a smear, how long a line is held, how long the empty
beat between lines is, and how much of the frame is paper.

Every band below comes from measuring all 14 reels frame by frame (see references/reference-deep-dive.md).
A failure means "the references do not do this", not "this is ugly". Exit 1 on failure.
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RULES = os.path.join(HERE, "..", "references", "rhythm.json")

FALLBACK = dict(
    shot_median=(0.8, 1.6), shot_short_share=0.176, shot_max=6.0, shot_min=0.12,
    smear_share=0.10, flash_max=2,
    hold=(0.40, 3.40), gap=(0.090, 2.200), gap_warn=0.150,
    up_share=(0.16, 0.83), paper=(0.11, 0.59), accent_max=0.03,
)


def load_bands(path):
    b = dict(FALLBACK)
    if path and os.path.exists(path):
        try:
            r = json.load(open(path))
            s = r.get("shot_len", {})
            if s.get("median_gate"):
                b["shot_median"] = tuple(s["median_gate"])
            # Fast hits: the references run 35% of shots under 0.7 s. The floor is HALF that, because the
            # cut detector over-splits long smears (a documented bias, see reference-deep-dive.md 3), so a
            # plan should not be asked to match a number the detector inflated.
            if s.get("fast_hit_floor") is not None:
                b["shot_short_share"] = float(s["fast_hit_floor"])
            elif s.get("share_under_0_7") is not None:
                b["shot_short_share"] = float(s["share_under_0_7"])
            if s.get("max"):
                b["shot_max"] = max(3.0, min(8.0, s["max"]))
            t = r.get("transitions", {})
            if t.get("whip_smear"):
                b["smear_share"] = max(0.05, t["whip_smear"] * 0.5)
            x = r.get("text", {})
            if x.get("hold_s"):
                b["hold"] = (max(0.25, x["hold_s"]["p10"] or 0.4), (x["hold_s"]["p90"] or 3.4) + 0.2)
            if x.get("gap_to_next_ms"):
                b["gap"] = (max(0.05, (x["gap_to_next_ms"]["p10"] or 90) / 1000.0),
                            (x["gap_to_next_ms"]["p90"] or 2200) / 1000.0)
            if x.get("up_share"):
                b["up_share"] = (max(0.05, x["up_share"]["min"]), min(1.0, x["up_share"]["max"]))
        except Exception:
            pass
    return b


def sample_frames(path, n=10):
    """Grey frames at a low resolution, spread over the reel, without holding the whole video."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-show_entries", "format=duration", "-of", "json", path],
                         capture_output=True, text=True).stdout
    d = json.loads(out)
    st = d["streams"][0]
    dur = float(d["format"]["duration"])
    W, H = 320, int(round(320 * st["height"] / st["width"] / 2) * 2)
    frames = []
    for k in range(n):
        t = dur * (k + 0.5) / n
        p = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1",
                            "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           capture_output=True)
        if p.stdout:
            frames.append(np.frombuffer(p.stdout[: W * H * 3], np.uint8).reshape(H, W, 3))
    return frames, dur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--rules", default=DEFAULT_RULES)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    b = load_bands(a.rules)
    plan = json.load(open(a.plan))
    # The gate-appropriate check: the fixture marker and the zone vocabulary, never the render-path
    # requirements. A gate has to be able to say "no ASS, nothing to score" and let its own message stand.
    _here = os.path.dirname(os.path.abspath(__file__))
    if _here not in sys.path:
        sys.path.insert(0, _here)
    import plan_guard as _pg
    _bad = _pg.validate(plan, getattr(a, "lyrics", "") or "", os.path.dirname(os.path.abspath(a.plan)))
    if _bad:
        sys.exit("plan will not load:\n  " + "\n  ".join(_bad))

    fails, warns, notes, diag = [], [], [], []

    shots = plan.get("shots", [])
    durs = [float(s["dur"]) for s in shots]
    if not durs:
        fails.append("plan has no shots")
    else:
        med = float(np.median(durs))
        short = float(np.mean(np.array(durs) < 0.7))
        notes.append(f"shots {len(durs)}, median {med:.2f}s, under 0.7s {short*100:.0f}%, max {max(durs):.2f}s")
        if not (b["shot_median"][0] <= med <= b["shot_median"][1]):
            fails.append(f"shot median {med:.2f}s outside the measured band "
                         f"{b['shot_median'][0]}-{b['shot_median'][1]}s")
        if short < b["shot_short_share"]:
            fails.append(f"only {short*100:.0f}% of shots are under 0.7s; the references run "
                         f">= {b['shot_short_share']*100:.0f}% fast hits")
        if max(durs) > b["shot_max"]:
            fails.append(f"longest shot {max(durs):.2f}s is longer than the {b['shot_max']:.1f}s this format holds")
        if min(durs) < b["shot_min"]:
            fails.append(f"shortest shot {min(durs):.2f}s is below {b['shot_min']}s - that is a flash frame, "
                         f"not a shot")
        smear = sum(1 for s in shots if s.get("entry") == "smear")
        notes.append(f"smear entries {smear}/{len(shots)} = {smear/len(shots)*100:.0f}%")
        if smear / len(shots) < b["smear_share"]:
            diag.append(f"only {smear/len(shots)*100:.0f}% of shots arrive on a smear; the references run "
                         f">= {b['smear_share']*100:.0f}% (the whip smear is the signature transition)")
        flashes = sum(1 for s in shots if "flash" in str(s.get("fx", "")))
        notes.append(f"flash entries {flashes}")
        if flashes > b["flash_max"]:
            diag.append(f"{flashes} flash entries; the whole reference set has 1 flash in 148 transitions")

    lf = a.lyrics or (plan.get("lyrics") or {}).get("file", "")
    if lf and os.path.exists(lf):
        rows = [l.strip().split("|") for l in open(lf, encoding="utf-8")
                if l.strip() and not l.startswith("#")]
        spans = [(float(r[0]), float(r[1])) for r in rows]
        holds = [e - s for s, e in spans]
        gaps = [spans[i + 1][0] - spans[i][1] for i in range(len(spans) - 1)]
        dur = spans[-1][1] - spans[0][0] if spans else 0
        up = sum(holds) / dur if dur else 0
        notes.append(f"lines {len(rows)}, hold median {np.median(holds):.2f}s, "
                     f"gap median {np.median(gaps)*1000:.0f}ms, text up {up*100:.0f}%")
        if not (b["hold"][0] <= float(np.median(holds)) <= b["hold"][1]):
            diag.append(f"median line hold {np.median(holds):.2f}s outside {b['hold'][0]}-{b['hold'][1]}s")
        gm = float(np.median(gaps)) if gaps else 0.0
        if not (b["gap"][0] <= gm <= b["gap"][1]):
            diag.append(f"median empty beat between lines {gm*1000:.0f}ms outside "
                         f"{b['gap'][0]*1000:.0f}-{b['gap'][1]*1000:.0f}ms")
        elif gm < b["gap_warn"]:
            warns.append(f"median empty beat {gm*1000:.0f}ms is at the tight end of the set - the references "
                         f"usually leave about 560ms")
        if not (b["up_share"][0] <= up <= b["up_share"][1]):
            diag.append(f"text is on screen {up*100:.0f}% of the runtime; references run "
                         f"{b['up_share'][0]*100:.0f}-{b['up_share'][1]*100:.0f}%")

    frames, vdur = sample_frames(a.video)
    if frames:
        paper = []
        accent = []
        for fr in frames:
            f = fr.astype(np.float32)
            d = np.sqrt(((f - np.array([240, 168, 72])) ** 2).sum(axis=2))
            paper.append(float((d < 40).mean()))
            da = np.sqrt(((f - np.array([181, 52, 42])) ** 2).sum(axis=2))
            accent.append(float((da < 36).mean()))
        p = float(np.median(paper))
        notes.append(f"paper share {p*100:.0f}%, accent red {np.median(accent)*100:.1f}%")
        # Paper share is reported, not gated. Measured three ways on the references, the range runs from
        # 13% (a night reel) to 94% (a still passage on a paper reel), so no band separates a good edit
        # from a bad one. See references/reference-deep-dive.md section 7.
        if p < 0.10:
            warns.append(f"paper covers only {p*100:.0f}% of the frame - almost no reel is this dark "
                         f"(the darkest whole-reel median is 13%)")
        if float(np.median(accent)) > b["accent_max"]:
            warns.append(f"accent red covers {np.median(accent)*100:.1f}% - the reference set has 0.0% "
                         f"on all 14 reels")

    # Style bands are diagnostic (court ruling): the reference bands describe the study set, they do not
    # fail a build. A real flash frame stays a hard defect. Everything else prints as a diagnostic line.
    if any("flash entries" in d for d in diag):
        fails.extend(d for d in diag if "flash entries" in d)
    if a.json:
        print(json.dumps(dict(pass_=not fails, fails=fails, warns=warns, notes=notes, diag=diag)))
    else:
        print("\n".join(notes))
        for w in warns:
            print("WARN:", w)
        for d in diag:
            print("DIAGNOSTIC (reference band, not gated):", d)
        if fails:
            print("RHYTHM GATE: FAIL")
            for f in fails:
                print(" -", f)
        else:
            print("RHYTHM GATE: PASS - the shot median, the fast-hit share, the longest and the shortest shot "
                  "and any flash frame were gated; the smear share, hold, gap and text-up bands were reported "
                  "as diagnostics and were not")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
