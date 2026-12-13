#!/usr/bin/env python3
"""Move a caption to a free panel, and nothing else.

usage: plan_repair.py plan.json --ass build/lyrics.ass [--panels DIR] [--apply] [--json]

The rule this enforces, in order:

  1. A line keeps its own shot and its own panel. Nothing is reordered.
  2. Shot count, total duration and every line-to-shot mapping stay exactly as they are.
  3. Only a shot whose drawn caption box measures over the ink limit may move, and only to a
     panel that is not already used anywhere in the sequence.
  4. Every substitution is reported with the panel it replaced and both ink figures.
  5. If no free panel can host the line, the shot keeps its panel and is reported as a
     placement failure. It is never given a worse panel to make a number look better.

Ink is measured from the ASS mask (the pixels the renderer draws), on the post-camera
panel, scored the same way zone_ink scores it.
"""
import argparse
import glob
import json
import os
import sys


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--ass", default="")
    ap.add_argument("--panels", default="")
    ap.add_argument("--max", type=float, default=0.28)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--out", default="", help="where to write the repaired plan (default: beside the input; "
                                             "make_reel passes its staged copy)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    pg = load("pg", os.path.join(here, "picture_gate.py"))
    cz = load("cz", os.path.join(here, "check_zones.py"))
    zi = load("zi", os.path.join(here, "zone_ink.py"))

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

    ass = a.ass or plan.get("ass", "")
    if not ass or not os.path.exists(ass):
        sys.exit(f"no ASS to read boxes from: {ass!r}")

    spans, dur = zi.shot_spans(plan)
    mask = pg.text_mask(ass, plan, dur)
    if mask is None:
        sys.exit("the ASS mask would not render")
    fps = int(plan.get("fps", 30))

    # the box each shot's own line is drawn in
    per_shot = {}
    for (st, en, x, y, an, text) in pg.ass_boxes(ass):
        box = zi.glyph_box(mask, (st + en) / 2, fps)
        if box is None:
            continue
        for (i, s0, s1) in spans:
            over = min(en, s1) - max(st, s0)
            if over > 0.02 and (i not in per_shot or over > per_shot[i][0]):
                per_shot[i] = (over, box, text)

    def ink_of(panel, shot, box):
        s = plan["shots"][shot]
        m = cz.subject_mask(panel, float(s.get("zoom", 0.08)), s.get("move", "drift"))
        H, W = m.shape
        reg = m[int(box[2] * H):int(box[3] * H), int(box[0] * W):int(box[1] * W)]
        return max(float(reg.mean()), zi.worst_cell(reg)) if reg.size else 9.0

    used = {s["image"] for s in plan["shots"]}
    pool = sorted(glob.glob(os.path.join(a.panels, "*.jpg"))) if a.panels else []
    pool = [p for p in pool if p not in used and "gutter" not in os.path.basename(p)]

    rows, subs, stuck = [], [], []
    for i in sorted(per_shot):
        over, box, text = per_shot[i]
        own = plan["shots"][i]["image"]
        ink = ink_of(own, i, box)
        row = dict(shot=i, text=text, panel=os.path.basename(own), ink=round(ink, 3), moved_to=None)
        if ink > a.max:
            options = sorted(((ink_of(p, i, box), p) for p in pool if p not in used))
            if options and options[0][0] <= a.max:
                new_ink, new_panel = options[0]
                row.update(moved_to=os.path.basename(new_panel), ink_after=round(new_ink, 3))
                subs.append(row)
                if a.apply:
                    plan["shots"][i]["image"] = new_panel
                used.add(new_panel)
            else:
                row["best_free"] = round(options[0][0], 3) if options else None
                stuck.append(row)
        rows.append(row)

    if a.apply and subs:
        out = a.out or a.plan
        if os.path.abspath(out) == os.path.abspath(a.plan) and a.out:
            sys.exit("--out must not be the plan passed in")
        try:
            import plan_guard as _pg
            _pg.quantise(plan)
        except Exception:
            pass
        json.dump(plan, open(out, "w"), indent=1)
        print(f"repaired plan written to {out}")

    if a.json:
        print(json.dumps(dict(rows=rows, substitutions=subs, placement_failures=stuck,
                              applied=a.apply), indent=1))
    else:
        for r in rows:
            if r["moved_to"]:
                print(f"shot {r['shot']:2d} {r['text'][:20]:22s} {r['panel']:18s} ink {r['ink']:.2f} -> "
                      f"{r['moved_to']:18s} ink {r['ink_after']:.2f}  (free panel, nothing else moved)")
        for r in stuck:
            print(f"shot {r['shot']:2d} {r['text'][:20]:22s} {r['panel']:18s} ink {r['ink']:.2f}  "
                  f"PLACEMENT FAILURE - no free panel hosts it (best free {r['best_free']})")
        print(f"\n{len(subs)} substitution(s), {len(stuck)} placement failure(s), "
              f"{len(rows)} lines checked{'  (applied)' if a.apply else '  (dry run)'}")
    sys.exit(0)


if __name__ == "__main__":
    main()
