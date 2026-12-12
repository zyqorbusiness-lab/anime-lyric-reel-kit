#!/usr/bin/env python3
"""Re-time a plan to the rhythm the references actually have.

usage: plan_rhythm.py plan.json --beatmap build/beatmap.json --lyrics build/lyrics.txt [--max-take 6]

The problem this fixes: a plan built one-shot-per-line gives every shot the length of its lyric line, which
on a steady track is a uniform 1.0-1.3 s grid - a metronome. Measured across the 14 references
(references/reference-deep-dive.md), the real shape is bimodal:

  * fast hits of 0.12-0.5 s, dropped on percussive moments, 29%+ of all shots;
  * a median near 1 s;
  * at least one held take of 4-6 s where the WORDS keep changing inside the shot.

All three come from the track itself here - the beat grid's energy column and the sung phrase spans - so the
result is that song's rhythm, not a pattern.

What it does, in order:
  1. a fast hit is placed in an inter-phrase gap whose nearest beat is strong: a shot with no lyric of its
     own, so no line is ever cut in half;
  2. the longest run of low-energy phrases is merged into ONE held take (default up to 6 s), with its lines
     still playing inside it;
  3. every remaining phrase gets its own shot, its duration being its own span.

Each shot keeps the panel it was built with and gains a `line` field naming the lyric line that plays over
it (-1 for a fast hit with no line), so check_zones and qc can still match words to panels.
"""
import argparse
import json
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--beatmap", required=True)
    ap.add_argument("--lyrics", required=True)
    ap.add_argument("--min-hit", type=float, default=0.12, help="shortest fast hit worth its own shot")
    ap.add_argument("--max-hit", type=float, default=0.70)
    ap.add_argument("--hit-energy", type=float, default=0.55, help="a beat at or above this is percussive")
    ap.add_argument("--take", type=float, default=4.5, help="target length of the held take")
    ap.add_argument("--max-take", type=float, default=6.0)
    ap.add_argument("--out", default="")
    ap.add_argument("--min-share", type=float, default=0.0,
                    help="aim for this share of shots under 0.7s; gap hits first, then the longest "
                         "line-bearing shots are split at a beat, which puts that line's caption across a "
                         "cut. The report says how many captions that costs.")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    bm = json.load(open(a.beatmap))
    beats = [(b["t"], b["rel"]) for b in bm["beats"]]
    rows = [l.strip().split("|") for l in open(a.lyrics, encoding="utf-8")
            if l.strip() and not l.startswith("#")]
    lines = [(float(r[0]), float(r[1])) for r in rows]
    if not lines:
        sys.exit("no lyric lines")
    total = lines[-1][1]

    def energy_at(t):
        if not beats:
            return 0.0
        return max(beats, key=lambda b: -abs(b[0] - t))[1]

    gaps = []
    for i in range(len(lines) - 1):
        g0, g1 = lines[i][1], lines[i + 1][0]
        if g1 - g0 >= 0.25:            # a gap worth cutting into at all
            gaps.append((i, g0, g1, energy_at((g0 + g1) / 2)))

    # 1. the held take: the longest run of phrases whose beats are NOT percussive
    best = (0.0, 0, 0)
    i = 0
    while i < len(lines):
        j = i
        while j + 1 < len(lines) and energy_at(lines[j][1] + 0.02) < a.hit_energy:
            j += 1
        span = lines[j][1] - lines[i][0]
        if span > best[0]:
            best = (span, i, j)
        i = j + 1
    take_span, take_i, take_j = best
    use_take = take_span >= a.take
    if use_take:
        # trim the take so it does not run past the cap
        while lines[take_j][1] - lines[take_i][0] > a.max_take and take_j > take_i:
            take_j -= 1
        take_span = lines[take_j][1] - lines[take_i][0]

    # 2. build the shot list as a timeline of STARTS, then take the differences: every shot runs until the
    #    next one starts, so the picture covers the whole track instead of stopping at the last phrase.
    base = plan["shots"]
    events = []                       # (start, line)
    gap_by_line = {g[0]: g for g in gaps}
    for i, (s0, s1) in enumerate(lines):
        if use_take and take_i <= i <= take_j:
            if i == take_i:
                events.append((s0, i))     # one held take; the words change inside it
            continue
        events.append((s0, i))
        g = gap_by_line.get(i)
        if g and g[3] >= a.hit_energy and (g[2] - g[1]) - 0.06 >= a.min_hit:
            events.append((g[1] + 0.03, -1))   # percussive gap: a fast hit with no lyric of its own
    events.sort()
    end = total + 0.30
    shots = []
    for k, (st, line) in enumerate(events):
        stop = events[k + 1][0] if k + 1 < len(events) else end
        dur = stop - st
        if dur < 0.12:
            # Too short to be a shot: give its time to the shot before it rather than dropping it, which
            # used to shorten the reel and leave the closing caption hanging past the last cut.
            if shots:
                shots[-1]["dur"] = round(shots[-1]["dur"] + dur, 2)
            continue
        # A line keeps the panel it was composed for; a fast hit with no line takes a panel that carries no
        # line in this plan, and only then falls back to cycling. Reusing panels by shot index put two
        # different lines on the same picture and moved a caption onto art it was never composed for.
        if line >= 0 and line < len(base):
            src = dict(base[line])
        else:
            line_panels = {base[l]["image"] for l in range(min(len(base), len(lines)))}
            spare = [b for b in base if b["image"] not in line_panels]
            n_hits = len([sh for sh in shots if sh.get("line", -1) < 0])
            src = dict(spare[n_hits % len(spare)]) if spare else dict(base[len(shots) % len(base)])
        src["dur"] = round(min(dur, a.max_take), 2)
        src["line"] = line
        src["start"] = round(st, 2)
        shots.append(src)

    want = round(end, 2)
    have = round(sum(sh["dur"] for sh in shots), 2)
    if shots and have < want:
        shots[-1]["dur"] = round(shots[-1]["dur"] + (want - have), 2)

    straddles = 0
    if a.min_share > 0:
        def share():
            d = [s["dur"] for s in shots]
            return sum(1 for x in d if x < 0.7) / max(1, len(d))
        guard = 0
        while share() < a.min_share and guard < 40:
            guard += 1
            cand = [i for i, sh in enumerate(shots)
                    if sh.get("line", -1) >= 0 and sh["dur"] >= 1.0
                    and sum(1 for t in shots if t.get("line") == sh.get("line")) == 1]
            if not cand:
                break
            i = max(cand, key=lambda k: shots[k]["dur"])
            st = shots[i].get("start", 0.0)
            half = 0.5 if not (0.3 <= shots[i]["dur"] / 2 < 0.7) else round(shots[i]["dur"] / 2.0, 2)
            first = dict(shots[i]); first["dur"] = half
            second = dict(shots[i]); second["dur"] = round(shots[i]["dur"] - half, 2)
            second["start"] = round(st + half, 2)
            shots[i:i + 1] = [first, second]
            straddles += 1

    durs = sorted(s["dur"] for s in shots)
    med = durs[len(durs) // 2]
    plan["shots"] = shots
    plan["rhythm"] = dict(planner="plan_rhythm.py", median=round(med, 2),
                          fast_hits=sum(1 for d in durs if d < 0.7),
                          held_take=round(take_span, 2) if use_take else 0.0,
                          take_lines=[take_i, take_j] if use_take else [],
                          shots=len(shots), total=round(sum(durs), 2),
                          fast_hit_share=round(sum(1 for d in durs if d < 0.7) / max(1, len(durs)), 3),
                          caption_straddles=straddles)
    out = a.out or a.plan
    json.dump(plan, open(out, "w"), indent=1)
    print(f"{out}: {len(shots)} shots, median {med:.2f}s, {plan['rhythm']['fast_hits']} under 0.7s, "
          f"held take {plan['rhythm']['held_take']:.2f}s over lines {take_i}-{take_j}, "
          f"total {sum(durs):.2f}s for {total:.2f}s of lyric, "
          f"fast-hit share {plan['rhythm']['fast_hit_share']*100:.0f}%, "
          f"captions across a cut {straddles}")
    print("  " + ", ".join(f"{s['dur']:.2f}" + ("" if s.get("line", -1) >= 0 else "*") for s in shots))
    print("  (* = fast hit with no line of its own)")


if __name__ == "__main__":
    main()
