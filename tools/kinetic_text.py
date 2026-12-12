#!/usr/bin/env python3
"""Kinetic type for the lyric captions: how a line arrives on screen.

Three behaviours, all inside what the references actually do (the words land on the voice and
stay put; the movement is in the arrival, not in a drifting line):

  pop    the whole line lands in one gesture: 170 ms scale 0.43 -> 1.0. The default, because
         that is what the 14 reels do (reference-deep-dive.md §4: rise to full size median 5
         frames, peak/start height ratio median 2.35x). The old tag pair was written in the
         wrong order, so libass applied the 0.94 as a permanent state and the line never
         reached full size (552 px wide at 120 ms, 521 px at 1200 ms on the old output).
  word   the support line arrives in two groups, each popping on its own stagger. Words
         are positioned by their measured advances, so the line never reflows; the hero word
         still lands whole, on the syllable.
  sweep  a mask sweep: the line is revealed left to right in four clip steps over ~140 ms.
         ASS cannot animate \\clip, so the wipe is stacked events with widening clips -
         deterministic, and it reads as a wipe at 30 fps.

Everything returns plain event dicts so captions_ass.py stays the only place that writes the
file, and typo_check.py can re-measure what was written.
"""

# vertical anchor is preserved when a word is placed by its own left edge, so a right- or
# centre-anchored line can be split into words without moving the baseline.
LEFT_OF = {"an7": "an7", "an8": "an7", "an9": "an7",
           "an4": "an4", "an5": "an4", "an6": "an4",
           "an1": "an1", "an2": "an1", "an3": "an1"}


def pop_tags(pop_ms=80, from_scale=94):
    """Scale pop, written in the order libass needs: the start state first, then the animation.
    (The old code emitted the \\t-to-100 before the \\t-to-94, so the 94 won and stuck.)"""
    if pop_ms <= 0:
        return ""
    return f"\\fscx{from_scale}\\fscy{from_scale}\\t(0,{int(pop_ms)},\\fscx100\\fscy100)"


def _base(p, rot=0.0):
    return f"\\an{p['an'][2:]}\\pos({int(round(p['x']))},{int(round(p['y']))})\\frz{rot:g}"


def _ev(start, end, style, tags, text):
    return dict(start=start, end=end, style=style, tags=tags, text=text)


def pop_events(geo, start, end, hero_style, rest_style, cfg, rest_delay=0.06):
    """The whole line arrives together (the hero a hair before the support words)."""
    pop = pop_tags(cfg.get("pop_ms", 80), cfg.get("pop_from", 94))
    fade_in = int(cfg.get("fade_in", 0) or 0)
    out = []
    h = geo["hero"]
    out.append(_ev(start, end, hero_style, _base(h, geo["rot"]) + f"\\fad({fade_in},20){pop}", h["text"]))
    r = geo.get("rest")
    if r:
        out.append(_ev(start + rest_delay, end, rest_style,
                       _base(r, geo["rot"]) + f"\\fad({fade_in},20)", r["text"]))
    return out


def word_events(geo, start, end, hero_style, rest_style, cfg, rest_delay=0.06):
    """Hero whole, support line word by word on a stagger that always finishes inside the line."""
    import typo_metrics as tm
    pop = pop_tags(cfg.get("pop_ms", 80), cfg.get("pop_from", 94))
    fade_in = int(cfg.get("fade_in", 0) or 0)
    out = []
    h = geo["hero"]
    out.append(_ev(start, end, hero_style, _base(h, geo["rot"]) + f"\\fad({fade_in},20){pop}", h["text"]))
    r = geo.get("rest")
    if not r:
        return out
    words = r["text"].split()
    # The study's "per-word vs per-line" row: when a build happens it is two groups, not four or
    # five (median 1 size step per line). Fold the words into at most two groups.
    if len(words) > 2:
        half = (len(words) + 1) // 2
        words = [" ".join(words[:half]), " ".join(words[half:])]
    if len(words) < 2:
        out.append(_ev(start + rest_delay, end, rest_style, _base(r, geo["rot"]) + f"\\fad({fade_in},20)", r["text"]))
        return out
    fam, em, tr = r["family"], r["em"], r["tracking"]
    space = tm.advance(fam, " ", em)
    stagger = float(cfg.get("word_stagger_ms", 55)) / 1000.0
    span = max(0.0, (end - start - rest_delay))
    # never let the stagger push the last word past 45% of the line, or the words arrive late
    if stagger * (len(words) - 1) > 0.45 * span:
        stagger = 0.45 * span / max(1, len(words) - 1)
    cursor = r["rect"][0]
    an = LEFT_OF[r["an"]]
    for i, word in enumerate(words):
        w = tm.width(fam, word, em, tr)
        p = dict(x=cursor, y=r["y"], an=an)
        t0 = start + rest_delay + i * stagger
        out.append(_ev(t0, end, rest_style, _base(p, geo["rot"]) + f"\\fad({fade_in},20){pop}", word))
        cursor += w + space
    return out


def sweep_events(geo, start, end, hero_style, rest_style, cfg, rest_delay=0.06):
    """Mask sweep, left to right, in N clip steps. The first step already shows a sliver so the
    word is up on the voice (qc allows -30..+100 ms on the entry edge)."""
    n = max(2, int(cfg.get("sweep_steps", 4)))
    sweep = float(cfg.get("sweep_ms", 140)) / 1000.0
    fade_in = int(cfg.get("fade_in", 0) or 0)
    first = float(cfg.get("sweep_first", 0.18))     # share of the width visible at step 0
    pad = 6
    out = []
    for key, style, t0 in (("hero", hero_style, start), ("rest", rest_style, start + rest_delay)):
        p = geo.get(key)
        if not p:
            continue
        x0, y0, x1, y1 = p["rect"]
        span = max(1.0, x1 - x0)
        for i in range(n):
            a = first if i == 0 else first + (1 - first) * i / (n - 1)
            cut = x0 + span * a
            tags = (_base(p, geo["rot"]) +
                    f"\\clip({int(x0 - pad)},{int(y0 - pad)},{int(cut)},{int(y1 + pad)})")
            if i == 0:
                tags += f"\\fad({fade_in},0)"
            elif i == n - 1:
                tags += "\\fad(0,20)"
            else:
                tags += "\\fad(0,0)"
            s = t0 + sweep * i / n
            e = (t0 + sweep * (i + 1) / n) if i < n - 1 else end
            out.append(_ev(s, e, style, tags, p["text"]))
    return out


def line_events(geo, start, end, hero_style, rest_style, cfg):
    kind = (cfg.get("kinetic") or "pop").lower()
    if kind == "word":
        return word_events(geo, start, end, hero_style, rest_style, cfg)
    if kind == "sweep":
        return sweep_events(geo, start, end, hero_style, rest_style, cfg)
    return pop_events(geo, start, end, hero_style, rest_style, cfg)
