#!/usr/bin/env python3
"""Turn a landscape plan into a 9:16 vertical plan.

usage: plan_vertical.py plan.json --out build/plan-v.json [--native] [--panels DIR]

What it changes: the canvas, the lyric file the captions are written to, and each shot's zone -
the side a panel was drawn with is kept and snapped onto a vertical shelf (a hole on the panel's
right becomes the top-right or bottom-right shelf). Everything that is the edit itself - the
panels, the durations, the moves, the entries, the face boxes, the audio - is copied untouched,
so the vertical render is the same reel, recomposed.

--native marks the shots as natively tall art (layout: native) for panels drawn for the frame.
--panels writes 1080x1920 paper-stage panels for the art step and points the plan at them.
"""
import json, argparse, os, sys, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vertical_format as vf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", default="build/plan-v.json")
    ap.add_argument("--ass", default="build/lyrics-v.ass")
    ap.add_argument("--lyrics-out", default="build/lyrics-v.txt",
                    help="where the vertical run writes its timed lines (keeps the source example untouched)")
    ap.add_argument("--native", action="store_true", help="panels are already tall (layout: native)")
    ap.add_argument("--panels", default="", help="write 1080x1920 stage panels into this directory")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    src = (plan.get("lyrics") or {})
    out = dict(plan)
    out["w"], out["h"] = vf.W, vf.H
    out["format"] = "vertical"
    out["ass"] = a.ass
    out["fontsdir"] = plan.get("fontsdir", "assets/fonts")

    lyr = dict(src)
    lyr["file"] = a.lyrics_out
    lyr.pop("audio_sha256", None)
    audio = plan.get("audio", "")
    if audio and os.path.exists(audio):
        lyr["audio_sha256"] = hashlib.sha256(open(audio, "rb").read()).hexdigest()
    out["lyrics"] = lyr

    zones = [d["zone"] for d in vf.plan_zones(plan["shots"])]
    shots = []
    for i, s in enumerate(plan["shots"]):
        n = {k: v for k, v in s.items() if k not in ("text_zone", "layout")}
        n["text_zone"] = vf.map_landscape_zone(s.get("text_zone", "")) or zones[i]
        # A shot the source plan marks native keeps it: a full-bleed close-up has no shelves, which is how a
        # panel with no clean paper patch avoids the flat-shelf fallback (p4_eyes: its flattest 240 px patch
        # still carries 0.0054 of ink, so its tiled shelves read smoother than its neighbours').
        n["layout"] = "native" if (a.native or s.get("layout") == "native") else "band"
        n["line"] = s.get("line", i)
        shots.append(n)
    # the variety rules run again on the mapped zones: snapping every panel onto a shelf can put
    # the same anchor three lines running, which reads as a caption stack
    fixed = [d["zone"] for d in vf.plan_zones(shots)]
    for n, z in zip(shots, fixed):
        n["text_zone"] = z
    out["shots"] = shots

    if a.panels:
        import vertical_panels
        os.makedirs(a.panels, exist_ok=True)
        for i, n in enumerate(shots):
            dst = os.path.join(a.panels, f"v{i+1:02d}_{os.path.basename(n['image'])}")
            vertical_panels.build(n["image"], dst)
            n["image"] = dst
            n["layout"] = "native"
        out["format"] = "vertical-native"

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=1)
    used = {}
    for n in shots:
        used[n["text_zone"]] = used.get(n["text_zone"], 0) + 1
    print(f"{a.out}: {len(shots)} shots, {vf.W}x{vf.H}, "
          f"zones " + " ".join(f"{k}x{v}" for k, v in sorted(used.items())))


if __name__ == "__main__":
    main()
