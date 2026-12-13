#!/usr/bin/env python3
"""Validate a plan before anything measures it.

usage: plan_guard.py plan.json [--lyrics FILE] [--json]

Why this is its own module: the checks here belong to loading a plan, not to any one
gate. A gate that refuses to score (check_zones without zone_ink, for example) never
reaches a zone vocabulary, so a misspelled zone was slipping through as "nothing to
score" rather than as the typo it is. Loading the plan and validating it first means
every tool that reads a plan fails once, on the same terms, and names the offender.

Checks:
  - every shot's text_zone, when declared, is one of the known zone names
  - every shot declares an image that exists
  - the reel covers its last caption (unless the plan is marked a fixture)
  - a non-fixture plan declares an ASS track
  - the plan's own two clocks agree: a shot's declared `start` must equal the sum of the
    durations before it. Every gate and the renderer walk the shot list by adding up
    `dur`, so a plan whose `start` says one thing and whose durations say another is
    measured against the wrong panel - which is exactly how a caption composed for one
    panel got scored on its neighbour.
  - every line-bearing shot covers its lyric line, when a lyric file is available. The
    lyric file is the authority for when a line is sung, so the shot that carries a line
    must be on screen for that line's whole sung span.
"""
import argparse
import hashlib
import json
import os
import re
import sys

# The exact titles this repo's own scripts write on a stand-in track. This was a substring allowlist
# (stand-in, fixture, synthetic, probe...), which was a hole: a real song titled with one of those words was
# ALLOWED - the hash matches because the lyrics really were timed for that audio, and the hash proves that, not
# that the audio is a song. Six words an author controls skipped seven gates. Exact titles only, so satisfying
# it is a deliberate act, not a word in a title.
STANDIN_TITLES = {"stand-in hook", "stand-in tone (gates only)", "fixture"}


def fixture_marker_error(plan):
    """Return why a plan may not carry `fixture: true`, or None if the marker is legitimate.

    `fixture: true` buys a plan out of seven gates, so it is only honest on a plan whose track is not the
    real one. A plan that declares a track whose hash matches lyrics.audio_sha256, under a title that is not
    a stand-in, is a real edit: on that plan the marker is an error rather than a shortcut, and it would
    quietly ship a reel nobody gated.
    """
    status, msg = fixture_marker_status(plan)
    return msg if status == "refused" else None


def fixture_marker_status(plan):
    """("absent" | "legitimate" | "unchecked" | "refused", message).

    "legitimate" means the marker was CHECKED and the plan declares no real track. "unchecked" means there
    was nothing to check it against - no track in the plan, or no hash - and that is not the same statement,
    so a gate must not print one when it means the other.
    """
    if not plan.get("fixture"):
        return "absent", None
    lyr = plan.get("lyrics") or {}
    audio = plan.get("audio") or ""
    sha = (lyr.get("audio_sha256") or "").strip().lower()
    if not audio or not sha or not os.path.exists(audio):
        return "unchecked", ("the plan declares no track (or no hash) to check the marker against")
    h = hashlib.sha256(open(audio, "rb").read()).hexdigest().lower()
    if h != sha:
        return "legitimate", None                     # the plan is not even pointing at that track
    title = (lyr.get("title") or "").strip().lower()
    if title in STANDIN_TITLES:
        return "legitimate", None
    return "refused", (f"plan is marked fixture: true but declares a real track: lyrics.audio_sha256 matches "
                       f"{audio} and the title {title!r} is not a stand-in. The marker is for a plan with no "
                       f"real track; on a real edit it is an error, not a shortcut")

KNOWN_ZONES = ("tc", "bc", "tl", "tr", "bl", "br", "ml", "mr")


def quantise(plan):
    """Put every shot on whole frames, with the plan's TOTAL preserved: dur = n / fps, sum(n) = round(total*fps).

    A duration that is not a whole number of frames cannot be rendered as written. assemble.py computes each
    shot's span from cumulative round(start * fps), so a 0.16 s shot at 30 fps (4.8 frames) renders 4 frames and
    every later cut is a frame early - the plan, the model and the render then disagree, and a gate probing the
    plan's own time samples the neighbouring shot.

    Rounding each shot on its own is NOT enough. Eleven fractional shots rounded independently moved the
    documented path's total from 17.670 s to 17.600 s (-2.1 frames), and the lyrics run to 17.59 s, so the last
    caption ran off the end of the track and the phrase detector lost a phrase; qc then reported entry gaps of
    -1720 ms. Largest-remainder rounding assigns the frames so the sum is exactly round(total * fps): floor every
    shot, then hand the leftover frames to the shots with the largest fractional parts. Idempotent by
    construction - a plan already on whole frames has no remainder and quantising twice changes nothing.
    """
    fps = int(plan.get("fps", 30) or 30)
    shots = plan.get("shots") or []
    if not shots:
        return plan
    try:
        durs = [float(s["dur"]) for s in shots]
    except (KeyError, TypeError, ValueError):
        return plan
    total = sum(durs)
    target = max(len(shots), int(round(total * fps)))
    exact = [d * fps for d in durs]
    frames = [max(1, int(x)) for x in exact]
    leftover = target - sum(frames)
    if leftover > 0:
        order = sorted(range(len(exact)), key=lambda i: exact[i] - int(exact[i]), reverse=True)
        for j in range(leftover):
            frames[order[j % len(order)]] += 1
    elif leftover < 0:
        order = sorted(range(len(exact)), key=lambda i: exact[i] - int(exact[i]))
        taken = 0
        for i in order:
            if taken >= -leftover:
                break
            if frames[i] > 1:
                frames[i] -= 1
                taken += 1
    for s, n in zip(shots, frames):
        s["dur"] = round(n / float(fps), 9)
    return plan


def frame_spans(plan):
    """[(first_frame, last_frame_exclusive)] per shot, from the CUMULATIVE start time, plus fps.

    The same arithmetic assemble.py renders with. A span built by adding float durations drifts: on a quantised
    plan a boundary that should be 9.700000 reads 9.699999, and a lyric line at 9.69 then belongs to the shot
    BEFORE the cut and gets that panel's zone - which is how "Kehna hai" ended up drawn in p8_wall's upper right
    at ink 0.99.
    """
    fps = float(plan.get("fps", 30) or 30)
    spans, cum = [], 0.0
    for s in plan.get("shots") or []:
        d = float(s["dur"])
        a = int(round(cum * fps))
        cum += d
        spans.append((a, int(round(cum * fps))))
    return spans, fps


def snap_to_frame(t, fps, tol_frames=1.0):
    """Snap a time onto the nearest whole frame when it is within tol_frames of one."""
    f = round(t * fps)
    return f / fps if abs(t - f / fps) <= tol_frames / fps + 1e-9 else t


def fractional_shots(plan, tol=1e-4):
    """[(index, dur, frames)] for every shot whose duration is not a whole number of frames."""
    fps = float(plan.get("fps", 30) or 30)
    bad = []
    for i, s in enumerate(plan.get("shots") or []):
        try:
            n = float(s["dur"]) * fps
        except (KeyError, TypeError, ValueError):
            bad.append((i, s.get("dur"), None))
            continue
        if abs(n - round(n)) > tol:
            bad.append((i, float(s["dur"]), n))
    return bad


def validate(plan, lyrics_path="", base_dir="", render_ready=False):
    """Return a list of failure strings; empty means the plan is loadable.

    `render_ready` adds the two checks only the render path needs: a declared ASS track and a declared lyric
    source. A gate asked to score a plan has to be able to say "no ASS, nothing to score"; making that a load
    failure would take the words away from the gate whose job is to report them.
    """
    fails = []
    # Whole frames, or the render cannot agree with the plan. Refused rather than rounded here: a plan that says
    # 0.16 s is asking for 4.8 frames, and silently rendering 4 makes every later cut a frame early.
    for i, d, n in fractional_shots(plan):
        fps = int(plan.get("fps", 30) or 30)
        near = f"{round(n)}/{fps} = {round(n)/fps:.4f}s" if n is not None else "not a number"
        fails.append(f"shot {i} has dur {d!r}s, which is not a whole number of frames at {fps} fps "
                     f"(nearest: {near}); quantise the plan (plan_guard.quantise) before writing it")
    marker = fixture_marker_error(plan)
    if marker:
        fails.append(marker)
    shots = plan.get("shots") or []
    if not shots and render_ready:
        fails.append("the plan declares no shots")
    for i, s in enumerate(shots):
        zone = s.get("text_zone")
        if zone and zone not in KNOWN_ZONES:
            fails.append(f"shot {i} declares text_zone {zone!r}, which is not one of "
                         f"{', '.join(KNOWN_ZONES)}")
        img = s.get("image")
        if img and base_dir and not os.path.exists(os.path.join(base_dir, img)) and render_ready:
            if not os.path.exists(img):
                fails.append(f"shot {i} points at a missing image: {img}")
    if not plan.get("fixture") and render_ready:
        if not (plan.get("ass") or "").strip():
            fails.append("the plan declares no ASS track, so the words on screen cannot be checked")
        if not (plan.get("lyrics") or {}).get("file") and not lyrics_path:
            fails.append("the plan declares no lyric source (plan.lyrics), so the words cannot be "
                         "proven against the track")

    # The plan's two clocks. Everything downstream - captions_ass, picture_gate, typo_check,
    # zone_ink, and assemble.py itself - places a shot by adding up `dur` from zero, while the
    # `start` field carries the time the retimer meant. When they disagree, a caption is scored
    # against whatever panel the accumulated clock puts under it.
    t = 0.0
    for i, s in enumerate(shots):
        d = float(s.get("dur") or 0.0)
        if "start" in s and s["start"] is not None:
            drift = float(s["start"]) - t
            if abs(drift) > 0.02:
                fails.append(f"shot {i} declares start {float(s['start']):.2f}s but the durations "
                             f"before it add up to {t:.2f}s (drift {drift:+.2f}s): the plan has two "
                             f"clocks, and every gate walks the second one")
        t += d

    # A line's shot must be on screen for the line's whole sung span. The lyric file is the
    # authority for that span, so this compares the shot's own span against it rather than
    # trusting any time the retimer wrote.
    lyr = lyrics_path or (plan.get("lyrics") or {}).get("file") or ""
    if lyr and base_dir and not os.path.isabs(lyr):
        for cand in (os.path.join(base_dir, lyr), os.path.join(base_dir, "..", lyr)):
            if os.path.exists(cand):
                lyr = cand
                break
    if lyr and os.path.exists(lyr) and render_ready:
        rows = [l.strip().split("|") for l in open(lyr, encoding="utf-8")
                if l.strip() and not l.startswith("#")]
        lines = [(float(r[0]), float(r[1]), " ".join(r[2:])) for r in rows]
        spans, t = [], 0.0
        for s in shots:
            spans.append((t, t + float(s.get("dur") or 0.0)))
            t += float(s.get("dur") or 0.0)
        # A line may be carried by more than one shot when the picture cuts INSIDE the sung phrase - the
        # reference's fast cut under a running vocal. Then the caption crosses the cut on purpose, and what
        # has to hold is that the shots carrying the line are consecutive and together cover its sung span.
        # zone_ink is the gate that decides whether every panel it crosses can host the words.
        by_line = {}
        for i, s in enumerate(shots):
            k = s.get("line", -1)
            if k is None or k < 0 or k >= len(lines):
                continue
            by_line.setdefault(k, []).append(i)
        for k, idx in sorted(by_line.items()):
            s0, s1, text = lines[k]
            a0, a1 = spans[idx[0]][0], spans[idx[-1]][1]
            gap = any(idx[j + 1] != idx[j] + 1 for j in range(len(idx) - 1))
            if gap:
                fails.append(f"line {k} ({text!r}) is carried by shots {idx}, which are not consecutive")
            elif s0 < a0 - 0.02 or s1 > a1 + 0.02:
                where = (f"shot {idx[0]}" if len(idx) == 1 else f"shots {idx[0]}-{idx[-1]}")
                fails.append(f"{where} carries line {k} ({text!r}, sung {s0:.2f}-{s1:.2f}s) but is on "
                             f"screen {a0:.2f}-{a1:.2f}s: the caption would run past the last panel drawn "
                             f"for it")
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    fails = validate(plan, a.lyrics, os.path.dirname(os.path.abspath(a.plan)))
    if a.json:
        print(json.dumps(dict(ok=not fails, fails=fails), indent=1))
    else:
        print(f"plan: {a.plan} - {len(plan.get('shots') or [])} shots")
        for f in fails:
            print(f" - {f}")
        print("PLAN GUARD: " + ("PASS" if not fails else "FAIL"))
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
