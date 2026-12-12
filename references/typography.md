# Typography — the text system, measured

Everything here was measured on the shipped files with ffmpeg + libass + PIL, not assumed. The
numbers are the reason the caption tool looks the way it does; change a rule and re-run
`tools/typo_check.py --verify` to see whether the type still lands where this says.

## 1. ASS `Fontsize` is not the em size

libass scales a face so that `usWinAscent + usWinDescent` equals the Fontsize. A line set at
`Fontsize: 128` therefore draws glyphs at a 90.8 px em in Playfair Display — 63 px of cap
height, roughly half the 90–170 px the style bible asks of a hero word.

    em   = fontsize * upem / (winAscent + winDescent)
    size = em * (winAscent + winDescent) / upem

| Face (family name libass must be given) | file | upem | winAsc | winDesc | em per Fontsize |
|---|---|---|---|---|---|
| Playfair Display | PlayfairDisplay.ttf | 1000 | 1159 | 251 | 0.709 |
| Cormorant Garamond Light | CormorantGaramond.ttf | 1000 | 1097 | 283 | 0.725 |
| Marcellus | Marcellus.ttf | 2048 | 1995 | 573 | 0.798 |
| Anton | Anton.ttf | 2048 | 2876 | 674 | 0.577 |
| Teko Light | Teko.ttf | 1000 | 958 | 475 | 0.698 |
| Inter | Inter.ttf | 2048 | 2269 | 660 | 0.699 |

The caption tool now takes em sizes and converts. A 128 px hero is `Fontsize: 180`, not 128.

**Width** is the real advance from the file, plus tracking:

    width = advance(text at em) + tracking * (glyphs - 1)

libass `Spacing` adds the gap *between* glyphs (measured: +20 on a 12-glyph line widened it by
exactly 220 px). The old `len(text) * size * 0.52` estimate was wrong three ways at once: it
ignored the face, it treated the Fontsize as an em, and it ignored tracking.

## 2. Name the family that is inside the file

`CormorantGaramond.ttf` records its family as **Cormorant Garamond Light**. Asking libass for
`Cormorant Garamond` does not resolve: fontconfig falls through to a default sans. Measured by
rendering the same line three ways on a white canvas:

| family asked for | rendered width | verdict |
|---|---|---|
| `Cormorant Garamond` | 800 px (clipped) | fallback sans |
| `NoSuchFontFamily` | 800 px (clipped) | the same fallback — proof it never matched |
| `Cormorant Garamond Light` | 559 px | the real face |

Every support line rendered before this fix was in the fallback sans, the one thing the bible
forbids. The `Rest` style now names the family that exists.

**Weight.** `Bold=-1` is a real change on the Light face (libass synthesises a semi-bold:
+43% ink on the same line) and a no-op on Playfair (variable font, Regular instance drawn
unchanged: +0.3%). So the support tier gets the semi-bold the bible asks for, and the hero
still renders Regular — a real Playfair Bold is the missing piece (§7).

## 3. Size tiers

Measured at 720p from the style bible, and scaled to the canvas by
`scale = min(w/1280, h/720)` — bound by width as well as height, because a 9:16 frame is
narrower than the reference and scaling off height alone would ask for type that cannot fit
across it.

| Tier | em at 720p | Floor | Ceiling |
|---|---|---|---|
| hero | 128 (cap 90 px, inside the study's 62-120 px ink band) | 90 | 170 |
| support | 54 | 40 | 70 |

A line is fitted to the room between its anchor and the far safe margin, floored at the tier's
floor. A hero that cannot fit even at the floor is a content problem (too many words), not a
reason to shrink to 60 px — the tool warns instead.

Canvas check: 1280x720 gives hero 128 em / support 54 em; 1080x1920 gives 108 / 46, both inside
their scaled bands.

## 4. Tracking

Style bible: tight on the hero, loose on the small words.

- hero: `round(-0.006 * em)`, never tighter than -1 px (a serif's hairlines collide below that).
- Never on Devanagari: tracking is applied between shaped glyphs and pulls matras off their
  consonants. No Devanagari face ships in the kit either, so a Devanagari line would fall back
  per glyph to a system face, with metrics this table does not describe.
- support: `clamp(round(0.07 * em), 2, 8)` px — 4 px at a 54 em support line.

Both are emitted per event as `\fsp`, so a line whose size was reduced to fit keeps tracking in
proportion to its own size.

## 5. Stacking

The two tiers are stacked by their **ink boxes**, not by the ASS line boxes. An ASS line box is
`winAsc + winDesc` tall (1.41 em for Playfair), so stacking by line box leaves a ~0.46 em hole
above every cap.

- Order: support above the hero for bottom anchors (`an1/2/3`), hero above support for top
  anchors (`an7/8/9`), and the pair centred for middle anchors (`an4/5/6`).
- Gap: `0.16 * hero em` ink to ink — 20 px at a 128 em hero.
- The whole stack is clamped into the 8% safe area together; lines never clamp individually.
- A tilted line (`\frz`) is checked as the axis-aligned box it really sweeps. A ±3° tilt on an
  800 px line adds ±21 px of height. Small overflows are fixed by nudging the line; a tilt that
  would need more than 3% of the frame is dropped, with a warning.
- `\pos` is the **anchor** (the right edge for a right zone, the centre for a centre zone), never
  the left edge of the ink. Getting that wrong slides a right-aligned line a full line-width
  left of where it belongs — which is exactly what a naive fix for "the box is measured from
  the wrong side" produces.

The old code's middle-anchor stack put the support line 34 px from the hero where bottom
anchors got 8 px, on 6 of 13 shots in example-05. It is one gap now.

## 6. Kinetic behaviour

Three arrivals, chosen with `"kinetic"` in `plan.typography` or `--kinetic`:

| mode | what it does | measured |
|---|---|---|
| `pop` (default) | whole line lands in one gesture, 170 ms scale 0.43 → 1.0 | width 353 → 429 → 508 → 585 → 693 px over 170 ms (1.96x ramp) |
| `word` | support line word by word on a 55 ms stagger, each word placed by its measured advance so the line never reflows | first word only (58 px) at the line start, full line (211 px) 55 ms later |
| `sweep` | mask sweep: four `\clip` steps, left to right, ~140 ms | ink right edge 570 → 772 → 974 → 1175 px in 105 ms |

`pop` is the default because that is what the references were measured doing:
`references/reference-deep-dive.md` §4 measures a rise to full size of median 5 frames with a
peak/start height ratio of 2.35x, and a whole line in one gesture as the common arrival (median
1 size step per line). The earlier 80 ms / 0.94 ramp came from the style bible and was too
gentle by half. ASS cannot animate `\clip`, so
the sweep is stacked events with widening clips — deterministic, and it reads as a wipe at
30 fps.

The old pop tag pair was emitted in the wrong order (`\t`-to-100 before `\t`-to-94), so libass
applied the 0.94 as a permanent state: the line was 552 px wide at 120 ms and 521 px at 1200 ms,
i.e. the pop ran backwards and the line finished 6% small.

Nothing in the kinetic layer delays the first visible word past the vocal onset: the entry edge
stays inside the -30..+100 ms window `qc.py` measures.

## 7. Known gaps

- **No Playfair Display Bold.** The shipped file is a variable font whose Regular instance
  libass draws unchanged when `Bold=-1`. The bible wants Bold; until a static Bold face is added
  to `assets/fonts/`, the hero is Regular. A `\bord` in ink colour would thicken it but flattens
  Playfair's hairline contrast — deliberately not done.
- **No Devanagari.** The reference set sets it correctly on at least one reel
  (`reference-deep-dive.md` §1.4), so Roman-only is a limit of this kit, not of the format. A
  Devanagari line needs: a Devanagari display face in `assets/fonts/` with its own row in
  `FACES`, tracking forced to 0, and per-line script detection before the fit runs - otherwise
  the width maths is measured against a face that is not drawing the glyphs.
- **`check_zones.py` still uses the old box model** (`len*size*0.52`, and `an4/an6` scored as if
  they were top-anchored, so its box sits about half a stack below the real one). It agrees with
  this system on declared zones in example-05 only by luck of the numbers. `typo_check.py` is
  the gate that measures the ASS that will actually be burnt in; wiring `check_zones.py` to
  `typo_metrics` would make the two agree.

## 8. Using it

```bash
# write the captions (em sizes, correct families, kinetic arrival)
python3 tools/captions_ass.py build/beatmap.json lyrics.txt --zones-from plan.json \
  --out build/lyrics.ass --kinetic sweep --report

# gate the type before rendering
python3 tools/typo_check.py build/lyrics.ass --plan plan.json --verify
```

Per-reel overrides live in the plan, so `make_reel.py` needs no new arguments:

```json
"typography": {"hero_em": 132, "rest_em": 50, "kinetic": "word",
               "accent_every": 0, "halo_over": 0.30}
```

Display modes: `serif` (default), `roman`, `condensed`, `heavy`, `outline`, and Devanagari by
script detection. `"support_display"` sets the support tier from another mode, which is how one
reel carries two voices (serif hero, condensed support). The outline is a 5 px border in the ink
colour with a transparent fill: at 3 px the hollow disappeared when the frame was shown at half
size, which is how a feed shows it.

### Per-line size and anchor overrides

A lyric line may carry explicit overrides in fields 6+ of `lyrics.txt`, `key=value`:

```
0.11|1.27|Maine tujhko|dekha|mr|hero_em=104|rest_em=52
```

Keys: `hero_em`, `rest_em`, `tracking_hero`, `tracking_rest`, `zone` (or `anchor`), `rot`. They
change that line only; the reel defaults and the global sizing are untouched.

**Where the box comes from.** The override decision reads the box back out of the events that
will be written - the same `\fs`, `\fsp`, `\pos`, `\an`, `\frz` tags, parsed by the same reader
`typo_check.py` uses - not from a second estimate of the layout. `--trace FILE` records it with
`"box_source": "rendered ASS"`.

**The ink statistic is zone_ink's.** A box is scored as `max(mean, worst 3x3 cell)`, the same
statistic `tools/zone_ink.py` applies: a line can sit on 5% mean ink and still put a whole word
across an eye, and the mean alone hides it. The mean is kept beside it as `ink_mean` in the
trace. Measured against zone_ink on the integration tree (13 shots, 17.67 s), the two readers
now agree to +/-0.001 on the eleven clean lines and to -0.028 / +0.012 on the two busy ones; the
residual is the box, not the statistic - this reader takes the rotated AABB of the ink box,
zone_ink takes the pixel AABB of the drawn glyphs at the caption's mid instant, which differ by
2-6 px upright and 7-19 px tilted.

**Two bars, named separately.** `check_zones.py` gates placement at **0.28** ink under the box.
An explicit override has to clear a stricter **0.12**. The trace reports both per shot
(`placement_ok`, `override_ok`, `placement_bar`, `override_bar`), so a line at 0.20 ink reads as
passing placement and failing the override, and neither verdict is silently reused for the other.

**A line is not bound to a picture cut.** Its sung span decides where it is; the trace reports
which shots it covers and for how long. An override is applied only when every shot the line
really sits on (>= 120 ms of overlap) clears the override bar; otherwise the whole line falls
back to the reel defaults and the warning names the shot that vetoed it. A shot the line only
clips for a few milliseconds is reported with `veto: false` and does not decide.

**This is a complement to re-timing, not the fix.** If lines land on panels drawn for other
lines, `plan_from_lyrics.py` is the lever: on example-05's public plan, whose shot durations
equal the lyric spans and so cannot carry the gaps between phrases, 12 of 13 lines end up over
two shots and 5 pairs fail even the 0.28 placement bar. Per-line overrides do not repair a
panel that has art where the words go; they only let a line that is already over the right panel
take a different size or side.

`typo_check.py` fails on: ink outside the 8% safe area (tilt included), more than 2% of a text
box on a labelled face, a tier outside its band, tracking outside its band, a lyric line with
no text, an entry edge outside -30..+100 ms, and a stack gap under 1 px or over 0.45 hero em.
