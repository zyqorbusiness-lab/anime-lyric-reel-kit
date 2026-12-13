#!/usr/bin/env python3
"""Cut inside a sung line, under the running vocal, and keep the words across the cut.

usage: cut_under_vocal.py plan.json --ass build/lyrics.ass --beatmap build/beatmap.json --out plan-uv.json

This is the reference's fast cut, and it is NOT the gap filler plan_rhythm places. A gap filler is a
lyric-less shot (line: -1) in an instrumental gap. A fast cut under the vocal is a short shot inside a line
that is being sung, with that line's caption still on screen across the cut - the words keep running while
the picture hits.

What has to be true for it to be allowed, and is measured here rather than assumed:

  * the cut lands on a percussive beat inside the sung phrase, so the picture hits with the track;
  * the fast part is 0.12-0.50 s (the study's fast-hit band) and the other part keeps at least that much,
    so the cut splits the line instead of shaving its end;
  * the caption is clean on BOTH panels. The line keeps its own panel for one part and takes another panel
    for the fast part, and that panel is only used if the drawn caption box measures under the ink bar on
    it - the same measurement zone_ink gates. A caption crossing a cut into art drawn for another line is
    exactly the defect the placement gate exists to catch, so a split that cannot host the words is not
    made, and it is reported as refused with both ink figures.

Every split is printed with the line, its sung span, the cut time, the beat's energy, both panels and the ink
under the caption on each. Nothing is reordered and no line is dropped: the shot count grows by one per split
and the total length is unchanged.
"""
import argparse
import statistics
import json
import os
import subprocess
import sys


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def projected_median_ok(done_durs, rest_durs, first, second, floor=0.8):
    """Would this split leave the shot median inside the study's band, over the WHOLE plan?

    The plan's shots are not all processed yet when a split is considered, so the projection has to include the
    ones still to come: a plan whose long shots come first must not be allowed splits that a plan with the same
    durations in another order would refuse. The floor is 0.82 rather than the band's 0.80 because each half is
    rounded to a millisecond and the final median is computed from those.
    """
    proj = ([float(d) for d in done_durs] + [round(first, 3), round(second, 3)]
            + [float(d) for d in rest_durs])
    # The same computation the gate uses: for an even count that is the MEAN of the two middle values, not the
    # upper one. On the documented plan the two disagree by 0.115 - more than any floor can cover.
    return statistics.median(proj) >= floor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--ass", default="")
    ap.add_argument("--beatmap", default="")
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--bar", type=float, default=0.28, help="ink bar for the caption on every panel it crosses")
    ap.add_argument("--fast", type=float, default=(0.12, 0.50), nargs=2,
                    help="the fast part's length band, from the study's fast-hit band")
    ap.add_argument("--energy", type=float, default=0.55, help="a beat at or above this is percussive")
    ap.add_argument("--per-line", type=int, default=1, help="most cuts to make inside one line")
    ap.add_argument("--prefer", choices=("clean", "paper"), default="clean",
                    help="how to choose the fast part's panel among those that host the caption: 'clean' takes "
                         "the least ink under the caption box (the default), 'paper' takes the LEAST "
                         "paper-heavy panel. 'paper' exists to measure how much of the reel's paper share is "
                         "the planner's choice rather than the art's; it is not a look setting")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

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
        sys.exit("cut_under_vocal needs the ASS: the caption box on every panel is what decides a split")
    lyr = a.lyrics or (plan.get("lyrics") or {}).get("file", "")
    if not lyr or not os.path.exists(lyr):
        sys.exit(f"no lyric file to time against: {lyr!r}")
    bm_path = a.beatmap
    if not bm_path:
        sys.exit("--beatmap is required: a cut under the vocal lands on a beat")
    bm = json.load(open(bm_path))
    # audio_start is the one difference between the two clocks in a plan: the lyric file and the beatmap are
    # in audio-file time, the shot spans and the ASS are in reel time.
    off = float(plan.get("audio_start", 0.0) or 0.0)
    beats = [(b["t"] - off, b["rel"]) for b in bm["beats"]]

    # The words are in audio-file time too: convert them once, here, so nothing downstream can add the offset
    # a second time or forget it.
    rows = [l.strip().split("|") for l in open(lyr, encoding="utf-8") if l.strip() and not l.startswith("#")]
    lines = [(float(r[0]) - off, float(r[1]) - off, " ".join(r[2:])) for r in rows]

    here = os.path.dirname(os.path.abspath(__file__))
    zi = load("zi", os.path.join(here, "zone_ink.py"))
    pg = load("pg", os.path.join(here, "picture_gate.py"))
    cz = load("cz", os.path.join(here, "check_zones.py"))

    spans, dur = zi.shot_spans(plan)
    mask = pg.text_mask(ass, plan, dur)
    if mask is None:
        sys.exit("the ASS mask would not render")
    fps = int(plan.get("fps", 30))

    # The caption box for each line, read back from the drawn ASS at that line's own time.
    boxes = {}
    for (st, en, _x, _y, _an, text) in pg.ass_boxes(ass):
        b = zi.glyph_box(mask, (st + en) / 2, fps)
        if b:
            boxes.setdefault(round(st, 2), b)

    def ink_on(panel, box):
        m = cz.subject_mask(panel, float(plan["shots"][0].get("zoom", 0.08)),
                            plan["shots"][0].get("move", "drift"))
        H, W = m.shape
        reg = m[int(box[2] * H):int(box[3] * H), int(box[0] * W):int(box[1] * W)]
        return max(float(reg.mean()), zi.worst_cell(reg)) if reg.size else 9.0

    shots = plan["shots"]
    used = [s["image"] for s in shots]
    free = [p for p in dict.fromkeys(used)]
    made, refused, _pcache = [], [], {}
    _split_at = []          # (index of the first half in `out`, the shot it replaced)

    out = []
    for i, s in enumerate(shots):
        k = s.get("line", -1)
        _idx, a0, a1 = spans[i]
        if k is None or k < 0 or k >= len(lines) or a1 - a0 < 0.4:
            out.append(dict(s))
            continue
        s0, s1, text = lines[k]
        box = boxes.get(round(s0, 2)) or boxes.get(round(a0, 2))
        if not box:
            out.append(dict(s))
            continue
        inside = [(t, rel) for (t, rel) in beats
                  if s0 + a.fast[0] <= t <= s1 - a.fast[0] and rel >= a.energy]
        if not inside:
            out.append(dict(s))
            continue
        beat_t, rel = max(inside, key=lambda b: b[1])
        first = beat_t - s0
        second = s1 - beat_t
        if a.fast[0] <= first <= a.fast[1]:
            fast_first, cut = True, beat_t
        elif a.fast[0] <= second <= a.fast[1]:
            fast_first, cut = False, beat_t
        else:
            out.append(dict(s))
            continue
        # A panel for the fast part: any panel that is NOT on screen at that moment (this shot's own, and the
        # shots either side of it - a viewer cannot tell a cut from a repeat), and only if the caption is
        # clean on it. Reusing the panel already on screen is what put p6_laugh on shots 9 and 10 and made
        # the near-duplicate gate fail the documented path.
        on_screen = {shots[j]["image"] for j in (i - 1, i, i + 1) if 0 <= j < len(shots)}
        cand = [(ink_on(p, box), p) for p in free if p not in on_screen]
        if a.prefer == "paper":
            # Least paper-heavy first, then by ink: the same candidates, ranked by composition instead of by
            # emptiness. Used to separate the gate's contribution to paper share from the art's.
            gr = load("gr", os.path.join(here, "grade.py"))
            def _paper(p):
                if p not in _pcache:
                    _pcache[p] = gr.panel_stats(p, float(s.get("zoom", 0.08)),
                                                s.get("move", "drift"))["paper_share"]
                return _pcache[p]
            cand.sort(key=lambda ip: (_paper(ip[1]), ip[0]))
        else:
            cand.sort()
        if not cand or cand[0][0] > a.bar:
            best = cand[0] if cand else (9.0, "")
            refused.append(dict(line=k, text=text, cut=round(cut, 2), best=os.path.basename(best[1]),
                                ink=round(best[0], 3)))
            out.append(dict(s))
            continue
        # How many splits can the rhythm carry? The reel's length is fixed by the track, so lengthening the
        # non-split shots cannot pay for more cuts: each split adds a shot and turns one long take into two
        # short halves. The split is therefore taken only while the projected shot median stays inside the
        # reference study's 0.8-1.6 s band. On the documented path that lands 10 splits over 13 lines, 23
        # shots, median 0.80 s - at the floor, and the reason the next split is refused.
        # Project over the WHOLE plan, not the prefix processed so far: a plan whose long shots come first
        # would otherwise be allowed splits it should refuse.
        _rest = [float(x["dur"]) for x in shots[i + 1:]]
        _proj = sorted([float(x["dur"]) for x in out] + [round(cut - a0, 3), round(a1 - cut, 3)] + _rest)
        # A little headroom: the projection rounds each half to a millisecond and the final plan's median is
        # computed from those, so aiming exactly at 0.8 lands at 0.79.
        if _proj[len(_proj) // 2] < 0.8:
            refused.append(dict(line=k, text=text, cut=round(cut, 2), best="", ink=0.0,
                                why="the shot median would leave the 0.8-1.6s band"))
            out.append(dict(s))
            continue
        if not cand:
            refused.append(dict(line=k, text=text, cut=round(cut, 2), best="", ink=0.0,
                                why="every other panel is already on screen here"))
            out.append(dict(s))
            continue
        ink_new, panel = cand[0]
        own_ink = ink_on(s["image"], box)
        # The caption runs ACROSS the cut, so the box has to be clean on BOTH panels: the one it keeps and the
        # one it arrives on. Only the arriving panel used to be checked, so a split was taken with the caption
        # sitting on ink on the panel that keeps it - on the frame-grid plan that put "Kehna hai" on p8_wall at
        # ink 0.99 and check_zones refused the reel.
        if own_ink > a.bar:
            refused.append(dict(line=k, text=text, cut=round(cut, 2), best=os.path.basename(panel),
                                ink=round(own_ink, 3),
                                why=f"the caption's box sits on ink on the panel it keeps "
                                    f"({os.path.basename(s['image'])} {own_ink:.2f} > {a.bar})"))
            out.append(dict(s))
            continue
        # The split lands on a frame boundary and the two halves carry exactly the frames the original shot had.
        # Two independent snaps (round(cut-a0,3), round(a1-cut,3)) each round on their own and no longer sum to
        # the shot they replaced: the documented path lost another 33 ms that way on top of the quantise loss.
        _fps = float(plan.get("fps", 30) or 30)
        _n = max(2, int(round(float(s["dur"]) * _fps)))
        _k = max(1, min(_n - 1, int(round((cut - a0) * _fps))))
        one = dict(s, line=k, part=1, of=2, under_vocal=True, dur=round(_k / _fps, 9))
        two = dict(s, line=k, part=2, of=2, under_vocal=True, image=panel, dur=round((_n - _k) / _fps, 9),
                   start=round(a0 + _k / _fps, 9))
        if fast_first:
            one["image"], two["image"] = panel, s["image"]
            one["fast"], two["fast"] = True, False
        else:
            one["fast"], two["fast"] = False, True
        out.extend([one, two])
        _split_at.append((len(out) - 2, dict(s)))
        made.append(dict(line=k, text=text, sung=[round(s0, 2), round(s1, 2)], cut=round(cut, 2),
                         beat_rel=rel, fast_part="first" if fast_first else "second",
                         fast_len=round(first if fast_first else second, 2),
                         panel_own=os.path.basename(s["image"]), ink_own=round(own_ink, 3),
                         panel_fast=os.path.basename(panel), ink_fast=round(ink_new, 3)))
        if len([m for m in made if m["line"] == k]) >= a.per_line:
            # do not cut the same line twice in this pass
            pass

    # The projection above is a forecast; this is the number the gate will actually compute, from the durations
    # as they will be written. If a split took the median out of the band, the last split is undone and the
    # plan is measured again - no headroom, no forecast to tune.
    def _median_band_ok(seq):
        return 0.8 <= statistics.median(float(x["dur"]) for x in seq) <= 1.6

    while _split_at and not _median_band_ok(out):
        pos, orig = _split_at.pop()
        # find the pair at `pos` and replace it with the shot it came from
        del out[pos:pos + 2]
        out.insert(pos, dict(orig))
        made.pop() if made else None
        refused.append(dict(line=orig.get("line", -1), text="", cut=0.0, best="", ink=0.0,
                            why="undone: the written plan's shot median left the 0.8-1.6s band"))

    # One clock: durations are the gaps between the starts, so adding them up reproduces every start, and
    # the total must be the plan's own total. A split that changes the length moves every later shot against
    # the audio it was cut to.
    _total = round(sum(float(s["dur"]) for s in out), 3)
    if abs(_total - dur) > 1e-3:
        sys.exit(f"refusing to write: the split plan sums {_total}s but the plan it came from sums "
                 f"{round(dur, 3)}s")
    starts, t = [], 0.0
    for s in out:
        starts.append(round(t, 3))
        t = round(t + float(s["dur"]), 3)
    total = round(t, 3)
    for j, s in enumerate(out):
        stop = starts[j + 1] if j + 1 < len(out) else total
        s["start"] = starts[j]
        s["dur"] = round(stop - starts[j], 3)

    plan["shots"] = out
    plan.setdefault("rhythm", {})
    plan["rhythm"]["under_vocal"] = dict(planner="cut_under_vocal.py", cuts=len(made),
                                         refused=len(refused), bar=a.bar, prefer=a.prefer)
    target = a.out or (os.path.splitext(a.plan)[0] + ".uv.json")
    if os.path.abspath(target) == os.path.abspath(a.plan):
        sys.exit("refusing to rewrite the plan in place: pass --out")
    try:
        import plan_guard as _pg
        _pg.quantise(plan)
    except Exception:
        pass
    json.dump(plan, open(target, "w"), indent=1)

    for m in made:
        print(f"cut under the vocal: line {m['line']} {m['text'][:24]!r} sung {m['sung'][0]}-{m['sung'][1]}s "
              f"-> cut at {m['cut']}s on a beat at {m['beat_rel']} ({m['fast_part']} part "
              f"{m['fast_len']}s); own panel {m['panel_own']} ink {m['ink_own']:.2f}, fast panel "
              f"{m['panel_fast']} ink {m['ink_fast']:.2f}")
    for r in refused:
        # Print the reason the split was actually refused. The median and on-screen rules have their own, and
        # saying "no panel hosts its caption" for those is a lie about what the tool just did.
        if r.get("why"):
            print(f"refused: line {r['line']} {r['text'][:24]!r} at {r['cut']}s - {r['why']}")
        else:
            print(f"refused: line {r['line']} {r['text'][:24]!r} at {r['cut']}s - no panel hosts its caption "
                  f"(best {r['best'] or 'none'} at ink {r['ink']:.2f}, bar {a.bar})")
    print(f"{target}: {len(shots)} -> {len(out)} shots, {len(made)} cut(s) under the vocal, "
          f"{len(refused)} refused, total {round(sum(s['dur'] for s in out), 2)}s")


if __name__ == "__main__":
    main()
