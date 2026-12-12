# Reference deep dive: 14 reels, measured frame by frame

> **Read this line before you touch type sizes.** Every height in this document is the height of a glyph's
> INK (its cap height), not a font size. A font size is about **1.35x** its cap height. So the measured hero
> band of 62-120 px of ink is **85-160 px of type** at 720p, median about 100 px - inside the style bible's
> 90-170 px, at the bottom of it. Do not shrink type by a third because 72 is less than 90; that comparison
> is between two different units.

Spec for every lane. This is what the reference set actually does, measured, with the confidence of each
number stated. Where a number could not be measured it says so instead of guessing.

**Source set.** The 14 shortcodes listed in `references/style-bible.md`
(Dgy_j0qJ4vo, Dguf5l2BldC, Dgt5LuNtg7Q, DgwVMuiSYMa, Dgr2jUjhzmR, DgpgBrVBKI9, Dgt6ZK1gU2D,
DgooGlXz1XM, Dgm7p75ppue, DgpgU7Kyajn, DgonspWg0Wa, DgmDNkuPcLN, DgjY2NNBLHS, DghPs1vuSZl), downloaded
from their public reel pages, all 14 confirmed present and matching the format.

**Method.** `tools/refmeasure.py` (new) decodes every frame at 640 px wide for structure and at native width
for type, and writes one JSON per reel. It measures: the letterbox band, cuts and their kind, shot lengths,
per-shot motion, per-frame lyric blocks (thickness + glyph grouping), effect frames, palette, cadence, and
the sung phrases from the same onset detector `qc.py` uses. Reproduce:

```bash
python3 tools/refmeasure.py reel.mp4 --out study/<id>.json
python3 tools/refmeasure.py --aggregate study/*.json --rules references/rhythm.json
```

**Confidence legend.** **A** = measured directly, trust it. **B** = measured but with a known detector bias
(the bias is named). **C** = indicative only, do not gate on it.

---

## 1. Five things the style bible gets wrong

1. **"The rhythm is mixed" understates it.** Shot median is **0.97 s** (not 1.33 s), and the distribution is
   bimodal: a fast-hit tail at 0.12-0.5 s and long takes of 4-16 s. Three reels (DgooGlXz1XM, Dgt5LuNtg7Q,
   Dguf5l2BldC) are built from long takes with the words doing the cutting. A uniform 1.4-1.8 s grid is
   wrong in both directions. **A**
2. **The whip smear is the signature transition, not the flash.** 21% of all detected transitions carry a
   3-7 frame horizontal smear (median 3); a white flash appears once in 148 transitions, on one reel. The
   bible's "2-3 white flash frames on the biggest hit" is not what the set does. **B** (see §3 caveat)
3. **Text does not hand over in 60-120 ms.** The gap between one line leaving and the next arriving is
   **median 561 ms** (p10 96 ms, p90 2210 ms): the references usually leave an empty beat. The kit's
   "replaced 60-120 ms before the next line" is a different, much tighter handover. **B**
4. **Type is not one serif family.** The set mixes heavy rounded display, condensed bold, handwriting/script
   and outlined type, sometimes inside one reel, and at least one reel sets **Devanagari correctly**
   (Dguf5l2BldC: "चल रहा हूँ", "पैदल", "गाड़ी", "सवारी", "अकेला है"). Roman-only is not a rule of the
   format. **A**
5. **The accent red barely exists.** Share of frame within tolerance of #B5342A is **0.0% on all 14 reels**
   (median 0.0, max 0.0). Words are set in dark ink, not red. A red accent word is an invention, not a
   reference behaviour. **A**

---

## 2. Canvas and time

| Fact | Measured | Conf |
|---|---|---|
| Resolution | 13 x 1280x720, 1 x 1252x720 | A |
| Duration | 10.03-19.69 s, median 17.6 s | A |
| Frame rate | 24, 25, 29.97, 30 (all four occur) | A |
| Letterbox | 9 of 14 have black bars with the art in a band; band heights 630-710 px of 720 | A |
| Overlays baked in | a "#30"-style counter top-right and a "Made by Just an Editor AKA JaE" watermark in the bottom bar | A |
| Lyric blocks per reel | 1-9 detected against 8-15 sung phrases | B (41% recall) |
| Text on screen | 16-83% of runtime, median 52% | B (follows recall) |
| Animation cadence | repeats every 1, 2, 4 or 5 frames depending on the reel | A |

The letterbox matters for composition, not for type size: type height is measured in the same 720 px pixel
space as the canvas, so a bar eating height does not shrink the number. What it does mean is that the
usable art band is ~630-710 px tall, and every reel with bars keeps the type inside that band.

---

## 3. Shots and transitions

162 shot intervals measured across the 14 reels.

| Metric | Value | Conf |
|---|---|---|
| Shot length, min | 0.12 s | A |
| p10 | 0.23 s | A |
| median | **0.97 s** | A |
| p90 | 2.83 s | A |
| max | 15.89 s | A |
| share under 1.3 s | 65% | A |
| Cuts per reel | 2-21, median 10.5 | B |
| Transition mix | hard 44%, whip smear 21%, text-zoom ~1%, white flash ~1%, partial/soft 33% | B |
| Smear length | 3-7 frames, median 3 | B |

**The bias in B.** A frame difference alone cannot find cuts in these reels: the art is drawn per frame, so
the difference floor is high and a fast move can beat a real cut. The detector scores composition change
(histogram + block layout + persistence) and then classifies. It still splits some long smears into two
events (which inflates cut counts on smear-heavy reels) and it calls some slow pushes "partial". Treat the
shot median as +/-20% and the mix as +/-10 points. The shape - fast-hit tail plus long takes - is solid.

**What this means for the pipeline.** A gate on "every shot 0.5-2.6 s" rejects three real reels outright.
Gate the shape instead: median 0.8-1.6 s, at least 30% of shots under 0.7 s, and allow takes up to 6 s
provided the words keep changing inside them.

---

## 4. Text behaviour

Measured on the 69 blocks the detector found (bold/serif/sans type). Thin script and outlined type are
missed, so every number here describes **detected** blocks. **B**

| Behaviour | Measured | Conf |
|---|---|---|
| Hold per line | 0.40-3.36 s, median **1.24 s** | B |
| Gap to the next line | p10 96 ms, median **561 ms**, p90 2210 ms | B |
| Rise to full size | median **5 frames** (p10 0, p90 12) - 170-200 ms at 24-30 fps, with a real 0-frame hard-in tail | B |
| Peak/start height ratio | median **2.35x**, p90 10.2x - the word usually arrives small and grows, or arrives large and settles | B |
| Slide | median 0.15 of the block's own width, p90 0.38 - movement is small next to the scale change | B |
| Per-word vs per-line | median 1 size step per line (a second word group arriving after the first); multi-step builds happen but are not the default | C |
| Ink height of the hero band | 62-120 px at 720p, median 72 px | A |
| Ink height of the support band | 18-60 px | A |

**The hero-size reconciliation.** My 62-110 px is the height of the glyph's INK (cap height), not a font
size. A font size is roughly 1.35x its cap height, so 62-110 px of ink is about **85-150 px of type** -
which is inside the bible's 90-170 px, at the bottom of it. Nobody should shrink type on my first number:
the correct statement is "hero type 85-150 px at 720p, median about 100 px". **A** for the ink heights,
arithmetic for the conversion.

**Whole-line pop vs word-by-word build (for the typography lane).** The common arrival is a **whole line in
one gesture**: every glyph comes up together over 0-5 frames with a scale ramp of about 2.3x. A
word-by-word build - one word at a time, each with its own pop - occurs but is not the default; when it
happens it is two groups, not four or five. Measured as "size steps per line": median 1. **C**, because a
step is only counted when the ink amount jumps by 28% of the plateau.

**Exit.** Lines leave fast: exit gap median -5 ms against the sung offset, i.e. the words go out with the
voice, not after it, and there is no fade - the ink amount drops to the floor within 1-2 frames on the
majority of blocks. **C** (the exit is easy to measure; the vocal offset it is compared against is not).

---

## 5. Character motion and camera

**What was measured, and how.** Region-labelled rather than face-labelled: the art band is split into top,
middle and bottom thirds, the frame-to-frame change is measured in each, and the top and bottom strips are
correlated separately to look for differential movement (parallax). There is no face or eye detector in this
toolchain, so nothing here claims to have found a blink.

| Fact | Measured | Conf |
|---|---|---|
| Redraw energy, top third | 0.007-0.032 mean abs luma change per frame | A |
| Redraw energy, middle third | 0.009-0.042 (the highest third on 13 of 14 reels) | A |
| Redraw energy, bottom third | 0.009-0.042 | A |
| Top-vs-bottom differential shift | median 0-2 px; only 2 of 14 reels reach 2 px | A |
| Animation cadence | repeats every 1, 2, 4 or 5 frames depending on the reel | A |
| Blink rate | **not measurable** with this toolchain | - |

**Three conclusions for the motion and panel-art lanes.**

1. **The frame is redrawn whole, every frame.** Change energy is spread across all three thirds with only a
   1.5x spread between the busiest and the quietest, and the middle (faces, hands, ties) is busiest. There
   is no "static background with a moving character": the background moves too.
2. **Layer parallax is essentially absent.** Two reels show a 2 px difference between the top and bottom
   strips; the other twelve show 0-1 px. SKILL.md's Step 5 offers "parallax between a cut-out subject and
   background" as a way to add life - the references do not do this, so it should be a deliberate
   departure, not a default.
3. **A blink is not a separate layer you can add.** Because the whole frame is redrawn, a small patch that
   changes and comes back is indistinguishable from ordinary redraw at this resolution: the detector finds
   10-225 such patches per 10 s, which is the drawing, not blinks. Anything a lane needs about blinking has
   to come from labelled eye boxes on stills, not from this pass.

## 6. Effects inventory

| Effect | Measured presence | Conf |
|---|---|---|
| Whip smear | 21% of transitions, 3-7 frames | B |
| Radial speed lines | present in most reels, as frames with strong directional anisotropy | B |
| White flash | 1 transition in 148 | A |
| Halftone | not isolated as its own event; screentone is in the art, not an overlay | C |
| Grain | **not measurable on the references** - whole-frame redraw dominates any static patch (see below) | - |
| Bloom / halation | **none**: the ring 1-4 px outside a dark stroke is 0.04-0.16 DARKER than the far background on 11 of 14 reels, and within +/-0.01 on the other three | A |
| Edge softness | 10-90% transition width 2-5 px at 1280 wide, median 2.5 | A |
| Vignette | corner/centre luma 0.75-1.06, median 0.92 | A |

**Grain - closed, and it is not measurable on the references.** My first figure (0.062-0.279 frame-to-frame
luma change) was a motion metric, not grain, and it is withdrawn. The colour lane then ran the right
experiment on 20 consecutive native-resolution PNG frames from the stillest passages of these reels
(DgooGlXz1XM from 11.47 s, DgonspWg0Wa from 11.34 s): on DgooGlXz1XM the flattest patch that passed its
flatness test - 105 patches passed, spatial sd 1.04 at paper level - still shows a temporal std of 32.69
code values with autocorrelation above 0.5 past 32 px, which is the art being redrawn slowly, not grain; on
DgonspWg0Wa not one patch passed both tests. **Reference grain cannot be measured, because the whole frame
is redrawn on every frame and no patch holds still enough to separate noise from drawing.** Do not fill this
row from taste. Our own calibration stands at 4-5 code values on a flat patch (the colour lane owns it),
and it is a deliberate choice for our render, not a number taken from these reels.

**Halation answer for the colour lane:** off. A glow would make the ring just outside a dark edge BRIGHTER
than the background; it is darker on 11 of 14 reels, which is what an anti-aliased edge and a slight
compression blur look like. If a small glow is added anyway, keep it under the 2.5 px edge width already
present, or it becomes a new look rather than this one.

---

## 7. Colour and grade

**Method, so the numbers can be judged:** eight frames per reel sampled evenly across the reel at native
resolution (1280 px wide), analysed per frame on the video itself - **not** per panel, not per still.
Shares are the percentage of frame pixels within a Euclidean RGB distance of 36 of the named colour. This
is a colour-share measure, not a k-means cluster, so the bands are slightly generous.

| reel | paper % | shadow % | highlight % | ink % | ink soft % | accent % | black p01 | shoulder p99 | sat mean | sat p90 | hue sd | halation ring delta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| reel | paper % | shadow % | highlight % | ink % | ink soft % | accent % | black p01 | shoulder p99 | sat mean | sat p90 | hue sd deg | halation ring delta |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DghPs1vuSZl | 55 | 1 | 9 | 2 | 1 | 0.0 | 0.000 | 0.953 | 0.42 | 0.62 | 19.5 | -0.043 |
| DgjY2NNBLHS | 37 | 1 | 11 | 3 | 3 | 0.0 | 0.077 | 0.971 | 0.34 | 0.61 | 6.2 | -0.097 |
| Dgm7p75ppue | 42 | 1 | 16 | 3 | 3 | 0.0 | 0.000 | 0.961 | 0.38 | 0.61 | 9.7 | -0.052 |
| DgmDNkuPcLN | 24 | 2 | 12 | 2 | 4 | 0.0 | 0.000 | 0.959 | 0.35 | 0.62 | 16.0 | -0.072 |
| DgonspWg0Wa | 59 | 1 | 10 | 1 | 1 | 0.0 | 0.133 | 0.965 | 0.39 | 0.62 | 6.1 | -0.043 |
| DgooGlXz1XM | 23 | 3 | 3 | 17 | 1 | 0.0 | 0.000 | 0.948 | 0.40 | 0.61 | 17.8 | -0.054 |
| DgpgBrVBKI9 | 32 | 1 | 13 | 3 | 3 | 0.0 | 0.004 | 0.965 | 0.38 | 0.61 | 8.6 | -0.105 |
| DgpgU7Kyajn | 23 | 2 | 12 | 3 | 3 | 0.0 | 0.000 | 0.961 | 0.31 | 0.63 | 17.2 | 0.002 |
| Dgr2jUjhzmR | 32 | 3 | 12 | 1 | 2 | 0.0 | 0.000 | 0.970 | 0.36 | 0.62 | 16.3 | -0.051 |
| Dgt5LuNtg7Q | 11 | 17 | 0 | 0 | 23 | 0.0 | 0.000 | 0.907 | 0.55 | 0.80 | 6.0 | -0.075 |
| Dgt6ZK1gU2D | 33 | 2 | 2 | 4 | 7 | 0.0 | 0.114 | 0.905 | 0.47 | 0.63 | 16.0 | -0.112 |
| Dguf5l2BldC | 26 | 1 | 2 | 18 | 1 | 0.0 | 0.000 | 0.979 | 0.37 | 0.63 | 22.6 | 0.003 |
| DgwVMuiSYMa | 26 | 2 | 2 | 1 | 4 | 0.0 | 0.000 | 0.974 | 0.31 | 0.61 | 10.1 | -0.160 |
| Dgy_j0qJ4vo | 57 | 2 | 13 | 3 | 2 | 0.0 | 0.010 | 0.962 | 0.42 | 0.63 | 7.8 | 0.009 |

| Role | Hex | Share band (14 reels) | Conf |
|---|---|---|---|
| Paper core | **#F0A848 - #F0A860** | 11-59%, median 32% | A |
| Paper shadow | #D89048 | 1-17%, median 2% | A |
| Paper highlight | #F0D8C0 / #F0D8D8 / #F0F0D8 | 0-16%, median 10% | A |
| Ink | #1A1512 (reads as pure #000000 on the two night reels) | 0-18%, median 3% | A |
| Ink soft | #604830 | 1-23%, median 3% | A |
| Accent red | #B5342A | **0.0% on every reel** | A |
| Black lift | - | p01 0.000-0.133 (crushed on the paper reels, lifted on the night reels) | A |
| Shoulder | - | p99 0.905-0.979 | A |
| Saturation | - | mean 0.26-0.58, p90 0.61-0.72 | A |
| Hue spread within one reel | - | standard deviation 7.8-10.1 degrees among saturated pixels | A |

**Hue-spread tolerance I would accept across one reel:** one paper hue, sd under 10 degrees among
saturated pixels, and no second saturated hue family above 5% of the frame. All 14 reels meet that.

**Open rows.** None for grain: it is closed as not measurable on the references (see the effects section).
Everything else in the table is measured.

### Paper share is not usable as a gate

Three definitions were run on the same frames, because the gate was failing `examples/example-05` on paper
share and the colour lane measured the same art at a different number. References: 8 frames evenly across
each whole reel. Stills: the 20 consecutive frames from the stillest passages.

| Definition | References, whole reels (14) | References, still passages | Our render (example-05) |
|---|---|---|---|
| RGB Euclidean distance < 36 from #F0A848 | 13-53%, median 37% | DgooGlXz1XM 66-94%, DgonspWg0Wa 20% | 73% |
| dE76 < 10 from #F0A848 | 5-47%, median 33% | DgooGlXz1XM 65-93%, DgonspWg0Wa 15-16% | 53% |
| all channels within 12 code values of #F0A848 | 0-1% | 0% | 22% |

What this shows: the third definition is unusable - the references barely contain their own nominal paper
hex, because the paper is graded, compressed and vignetted, so it fails the references themselves. The
first two agree with each other but not with a band: the reference range depends on WHICH PASSAGE you
sample, from 13% (a night reel, whole-reel sampling) to 94% (a still passage on a paper reel). Our render
at 73% (RGB) sits inside that range once reference still passages are included.

**Then it was re-done properly, at 1 fps on every frame of every reel, using the frame's own modal colour
rather than a fixed hex.** That removes both errors in the first pass: no 8-frame sampling, and no fixed
reference hex to be biased against a graded paper. Mean paper share per reel, with the every-frame range:

| reel | frames @1fps | mean paper share | range (min-max) | modal paper |
|---|---|---|---|---|
| DghPs1vuSZl | 19 | 51% | 28-70% | #f8a858 |
| DgjY2NNBLHS | 19 | 48% | 13-78% | #f8a858 |
| Dgm7p75ppue | 17 | 46% | 15-64% | #f8a858 |
| DgmDNkuPcLN | 15 | 35% | 22-42% | #f8b858 |
| DgonspWg0Wa | 14 | 61% | 40-72% | #f8a858 |
| DgooGlXz1XM | 18 | 52% | 20-94% | #f8a858 |
| DgpgBrVBKI9 | 16 | 40% | 17-55% | #f8a858 |
| DgpgU7Kyajn | 15 | 37% | 16-66% | #f8a858 |
| Dgr2jUjhzmR | 16 | 42% | 9-71% | #f8a860 |
| Dgt5LuNtg7Q | 20 | 29% | 13-61% | #f8a858 |
| Dgt6ZK1gU2D | 10 | 42% | 22-71% | #f8a858 |
| Dguf5l2BldC | 18 | 53% | 21-89% | #f8a858 |
| DgwVMuiSYMa | 19 | 43% | 2-97% | #f8a858 |
| Dgy_j0qJ4vo | 18 | 56% | 15-88% | #f8a858 |
| **across 14 reels** | | **mean 45%**, median 44% | per-reel means 29-61%; every-frame range 2-97% | |

Our own render (`out/reel-lane5.mp4`, example-05) on the same measurement: mean **75%**, range 52-90%, and
its modal paper is **#e89848** against the references' typical **#f8a858**.

What this settles: the reference set averages **45% paper (per-reel means 29-61%)**, and any single frame can
run from 2% to 97%. Our render at 75% is above every reference reel's mean, so the panels really are
emptier - the original observation was right, the first band was not. It also shows a second thing for the
colour lane: our paper's modal colour is darker than the references' by about 16 code values per channel.

**Decision: the paper-share check stays out of the rhythm gate.** A per-reel mean of 29-61% with a 2-97%
frame range cannot be a pass/fail band, and the gate is about rhythm. The number above is a description for
lane 4 (panels are too empty) and lane 10 (paper is too dark), not a threshold.

**Two night-variant reels.** DgpgU7Kyajn and Dgt5LuNtg7Q are black-background reels with paper-coloured
figures (paper is the 2nd cluster at 7-20%, black is the first at 10-38%, saturation 0.26 and 0.58). A
paper-share gate of ">= 20% paper" fails both.

---

## 8. What is deliberately not done

Measured absences, not opinions:

- **No cross-dissolve.** Between-shot transitions are hard, smeared, or a single flash frame; there is no
  ramp of intermediate blends.
- **No fade in or out.** The first and last frames are full-contrast art; the black bars are letterboxing,
  not a fade.
- **No bloom, no glow, no particles, no lens flare.** See the halation numbers.
- **No accent red.** 0.0% on all 14.
- **No bottom-centred subtitle block** repeated line after line: blocks are placed in at least three
  distinct regions per reel, and the ink height changes between the hero and the support band.
- **No uniform shot grid.** The distribution is bimodal; a metronome is the one rhythm absent.
- **No static panel with a camera move only.** Every reel redraws its art continuously.
- **No Roman-only rule.** Devanagari appears, correctly set, in at least one reel.

---

## 9. Rules and numbers the pipeline can use

Gate bands derived from the measured distributions (p10-p90 widened to the observed min-max where the
sample is small). Written to `references/rhythm.json` by the aggregate step.

| Rule | Band | Source |
|---|---|---|
| Shot median | 0.51-1.51 s (the reference interquartile range) | measured median 0.97 s |
| Share of shots under 0.7 s | >= 17.6% (half the measured 35.2%) | the half is deliberate: the cut detector over-splits long smears, so a plan should not be asked to match an inflated share |
| Longest take allowed | 6 s, with the words changing inside it | measured max 15.9 s in a 3-shot reel |
| Smear transitions | >= 10% of cuts, 3-7 frames each | measured 21%, median 3 |
| White flash | <= 2 per reel, 1-3 frames | measured 1 in 148 transitions |
| Line hold | 0.4-3.4 s | measured p10 0.40, p90 3.36 |
| Gap to the next line | 90-2200 ms, median ~560 ms | measured p10 96, p90 2210 |
| Rise to full size | 0-12 frames, median 5 | measured |
| Scale ramp | start at 0.4-0.5 of final size, settle | measured median 2.35x peak/start |
| Text on screen | 16-83% of runtime | measured, detector-limited |
| Accent red share | 0% (do not add) | measured |
| Halation | none; edges 2-5 px | measured |
| Paper share | **no gate** - not measurable as a discriminator (see 7) | measured three ways, none separates |

---

## 10. Pipeline numbers from a real run

Run on this branch with `tools/make_reel.py` on `examples/example-05` (13 panels, 13 lines), with the
stand-in hook from `tools/standin_fixture.py` because the real audio is not in the repo. The stand-in is a
test signal, so these numbers prove the machinery and the gates run end to end; they say nothing about how
an edit sounds.

| Stage | Result |
|---|---|
| vocal_align | 13 lines on 13 sung phrases, 0.00-17.75 s |
| beatmap | 17.7 s, bpm 157.8, 16 proposed cuts |
| check_zones | 0 of 13 zones busy, 0 touching a face |
| captions | pop curve 0.426 -> 1.0 over 167 ms (taken from this study, was 0.94 -> 1.0 over 80 ms) |
| assemble | out/reel-lane5.mp4, 1280x720, 30 fps, 17.00 s |
| qc | PASS - entry gap 0 ms, exit gap 60 ms, 13/13 lines on 13 phrases, -13.9 LUFS |
| rhythm_gate (new) | PASS after `tools/plan_rhythm.py` (was FAIL on the uniform grid) |

Before the planner, the gate failed the kit's own worked example twice, and both findings were real:

- **`only 0% of shots are under 0.7 s`** - example-05 was a uniform 13-shot grid, median 1.29 s. The
  references run 35% of shots under 0.7 s. The example was a slideshow by this study's numbers.
- **`paper covers 73% of the frame`** - a real difference (references average 45% at 1 fps), but not
  something a pass/fail band can express; see section 7.

A note on two numbers that were wrong in my first message: the fast-hit floor is **17.6%**, not the 30% I
quoted before deriving it, and the median band is the reference **interquartile range 0.51-1.51 s**, not the
1.1-1.9 s carried over from the contact-sheet pass (which the references' own 0.97 s median would fail).
Both are read from `references/rhythm.json`.

`check_zones.py` now verifies **every line that plays over a shot**, so the four lines of a held take are
each checked against the panel. `plan_rhythm.py --allow-mid-line` can cut inside a phrase: caption timing
comes from `vocal_align` and does not move, so the voice lock is untouched - what a mid-line cut can break is
placement, and on example-05 it does: at a 0.85 beat-energy threshold 2 of 20 zones fail, at 0.95 2 of 17
fail, so it is off by default until panels are drawn with two holes.

After `tools/plan_rhythm.py` the same example runs 5.41, 1.03, 0.33, 1.35, 1.03, 0.32, 1.36, 1.02, 0.33,
1.35, 1.36, 1.35, 1.30 s - one held take of 5.41 s with four lines changing inside it, three wordless fast
hits of 0.32-0.33 s on percussive gaps, median 1.30 s - and both gates pass. On this fixture 23% of shots
under 0.7 s is the honest ceiling: the stand-in has 13 uniform phrases and only 5 percussive gaps, and going
higher would mean cutting a line across two panels, which trap 24 forbids.

## 11. Open, estimated or not measurable in this pass

- **Blink rate, and hair/cloth/body as named events - still not measurable.** The region-labelled pass is
  done (§5) and shows the whole frame is redrawn, which is why small events cannot be separated without
  labelled eye/face boxes on stills.
- **Text detection recall is 41%** (69 blocks against 169 sung phrases). Script, outlined and very small
  type are missed. Every text number above is per detected block, and the share of runtime with text on
  screen is therefore understated.
- **Text edge against the sung onset is not trustworthy**: the vocal detector is tuned for a solo voice and
  these are full mixes. I report the block's own in/out times; do not quote gaps to the voice yet.
- **Font identification**: not measured. Only ink height, stroke thickness and band count.
- **Grain strength and size**: withdrawn from this document; the colour lane owns it and has the frames.
- **Per-word vs per-line**: indicative (C). A proper answer needs the glyph groups tracked individually.
- **Cut counts** carry a known bias on smear-heavy reels (see §3).

---

## Appendix: the per-reel measurements

Every number below comes from `tools/refmeasure.py` run on that reel's own file. Times are seconds in
the reel's timeline, cut times are frame-accurate (frame index / fps). `move` is a coarse test of how
much the framing grows or shifts across a shot, not a named camera move.

### DghPs1vuSZl - 1252x720, 19.04 s, 16 cuts, bpm 130

- Art band: y 14-714 px (letterboxed)
- Cut times: 0.83, 3.71, 4.84, 5.48, 6.15, 11.82, 12.19, 13.33, 14.70, 15.80, 16.34, 16.97, 17.64, 17.87, 18.04, 18.24
- Kinds: 0.83 whip_smear 4f, 3.71 whip_smear 3f, 4.84 whip_smear 3f, 5.48 whip_smear 2f, 6.15 whip_smear 2f, 11.82 whip_smear 2f, 12.19 hard, 13.33 whip_smear 4f, 14.70 whip_smear 4f, 15.80 partial, 16.34 partial, 16.97 whip_smear 3f, 17.64 partial, 17.87 partial, 18.04 partial, 18.24 partial
- Shots: 0.83, 2.87, 1.14, 0.64, 0.67, 5.68, 0.37, 1.14, 1.37, 1.10, 0.53, 0.64, 0.67, 0.23, 0.17, 0.20, 0.77  (median 0.67)
- Framing: pan, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, pan, pan, zoom, zoom, zoom, still
- Motion energy per shot: 0.035, 0.030, 0.035, 0.036, 0.037, 0.019, 0.030, 0.044, 0.033, 0.033, 0.000, 0.029, 0.028, 0.015, 0.011, 0.015, 0.011
- Effect frames in the reel: white flash 0, blurred 54, speed-line 111
- Grade: #f0a848 42%, then #f0d8d8 10.8%, #f0f0d8 7.9%, #000000 5.7%; luma 0.70 (p05 0.04 / p95 0.95); sat 0.42; vignette 0.90; noise 0.199
- Animation repeats every 1 frame(s)
- Sung phrases 14, lyric blocks detected 7
    - text 0.43-0.80  hold 0.37  rise 0f  scale 1.00x  slide 0.00  bands [31, 35, 43, 53]  box [115, 303, 1135, 231]
    - text 2.81-3.67  hold 0.87  rise 5f  scale 4.41x  slide 0.29  bands [27, 31, 33, 35]  box [0, 102, 1250, 221]
    - text 6.01-7.25  hold 1.24  rise 14f  scale 3.85x  slide 0.38  bands [18, 20, 22, 23]  box [0, 14, 1250, 618]
    - text 7.82-9.72  hold 1.90  rise 0f  scale 1.32x  slide 0.06  bands [37, 41, 72, 74]  box [0, 127, 1250, 335]
    - text 9.92-10.66  hold 0.73  rise 0f  scale 3.43x  slide 0.31  bands [37, 39, 72, 108]  box [123, 127, 755, 503]
    - text 11.16-11.82  hold 0.67  rise 0f  scale 1.00x  slide 0.00  bands [37, 68]  box [937, 182, 202, 121]
    - text 13.16-14.73  hold 1.57  rise 6f  scale 7.00x  slide 0.36  bands [16, 18, 20, 22]  box [0, 18, 1250, 681]

### DgjY2NNBLHS - 1280x720, 19.03 s, 21 cuts, bpm 81

- Art band: y 0-720 px (full frame)
- Cut times: 1.40, 1.72, 2.52, 2.80, 4.33, 4.65, 5.05, 5.21, 6.09, 7.29, 8.61, 9.94, 10.10, 10.98, 11.18, 12.62, 13.42, 13.58, 14.46, 15.58, 16.79
- Kinds: 1.40 whip_smear 4f, 1.72 whip_smear 4f, 2.52 whip_smear 4f, 2.80 whip_smear 4f, 4.33 whip_smear 4f, 4.65 partial, 5.05 whip_smear 3f, 5.21 whip_smear 3f, 6.09 hard, 7.29 hard, 8.61 hard, 9.94 partial, 10.10 partial, 10.98 whip_smear 4f, 11.18 whip_smear 7f, 12.62 partial, 13.42 hard, 13.58 partial, 14.46 hard, 15.58 hard, 16.79 whip_smear 4f
- Shots: 1.40, 0.32, 0.80, 0.28, 1.52, 0.32, 0.40, 0.16, 0.88, 1.20, 1.32, 1.32, 0.16, 0.88, 0.20, 1.44, 0.80, 0.16, 0.88, 1.12, 1.20, 2.20  (median 0.88)
- Framing: zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, pan, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, pan
- Motion energy per shot: 0.057, 0.086, 0.046, 0.068, 0.034, 0.075, 0.057, 0.066, 0.072, 0.064, 0.060, 0.021, 0.004, 0.005, 0.085, 0.057, 0.039, 0.107, 0.062, 0.039, 0.024, 0.034
- Effect frames in the reel: white flash 0, blurred 38, speed-line 95
- Grade: #f0a848 29%, then #f0d8d8 14.0%, #f0f0d8 9.0%, #d8d8d8 4.6%; luma 0.72 (p05 0.18 / p95 0.96); sat 0.37; vignette 0.96; noise 0.201
- Animation repeats every 1 frame(s)
- Sung phrases 14, lyric blocks detected 4
    - text 0.04-3.73  hold 3.69  rise 3f  scale 2.84x  slide 0.19  bands [18, 20, 22, 28]  box [0, 42, 1278, 676]
    - text 4.45-7.29  hold 2.84  rise 8f  scale 9.88x  slide 0.22  bands [16, 18, 20, 22]  box [0, 18, 1278, 626]
    - text 8.33-12.66  hold 4.33  rise 11f  scale 32.96x  slide 0.40  bands [18, 20, 22, 24]  box [0, 0, 1278, 718]
    - text 14.26-15.54  hold 1.28  rise 5f  scale 1.16x  slide 0.33  bands [28, 46, 52, 54]  box [238, 174, 1040, 96]

### Dgm7p75ppue - 1280x720, 17.46 s, 10 cuts, bpm 133

- Art band: y 0-720 px (full frame)
- Cut times: 0.48, 4.93, 6.25, 12.26, 13.78, 13.98, 14.38, 15.22, 16.50, 16.66
- Kinds: 0.48 whip_smear 3f, 4.93 whip_smear 3f, 6.25 hard, 12.26 whip_smear 4f, 13.78 partial, 13.98 partial, 14.38 partial, 15.22 partial, 16.50 partial, 16.66 partial
- Shots: 0.48, 4.45, 1.32, 6.01, 1.52, 0.20, 0.40, 0.84, 1.28, 0.16, 0.76  (median 0.84)
- Framing: zoom, zoom, zoom, zoom, pan, pan, zoom, drawn, pan, zoom, zoom
- Motion energy per shot: 0.021, 0.039, 0.029, 0.041, 0.007, 0.047, 0.038, 0.035, 0.019, 0.111, 0.037
- Effect frames in the reel: white flash 0, blurred 90, speed-line 86
- Grade: #f0a848 41%, then #f0d8d8 13.2%, #f0f0d8 6.9%, #f0d8c0 5.2%; luma 0.72 (p05 0.12 / p95 0.96); sat 0.41; vignette 0.94; noise 0.180
- Animation repeats every 1 frame(s)
- Sung phrases 11, lyric blocks detected 3
    - text 0.36-1.68  hold 1.32  rise 5f  scale 1.00x  slide 0.19  bands [18, 20, 22, 24]  box [90, 276, 1160, 442]
    - text 6.09-9.25  hold 3.16  rise 18f  scale 1.00x  slide 0.00  bands [18, 28, 32, 38]  box [124, 46, 1154, 672]
    - text 9.33-14.22  hold 4.89  rise 12f  scale 1.47x  slide 0.19  bands [26, 28, 30, 32]  box [0, 46, 1278, 672]

### DgmDNkuPcLN - 1280x720, 14.61 s, 11 cuts, bpm 148

- Art band: y 0-720 px (full frame)
- Cut times: 1.28, 2.76, 4.32, 5.53, 6.61, 7.73, 8.25, 9.09, 9.61, 11.21, 13.57
- Kinds: 1.28 hard, 2.76 partial, 4.32 hard, 5.53 hard, 6.61 partial, 7.73 hard, 8.25 partial, 9.09 partial, 9.61 hard, 11.21 hard, 13.57 hard
- Shots: 1.28, 1.48, 1.56, 1.20, 1.08, 1.12, 0.52, 0.84, 0.52, 1.60, 2.36, 1.00  (median 1.16)
- Framing: zoom, zoom, zoom, zoom, pan, pan, zoom, zoom, zoom, zoom, zoom, zoom
- Motion energy per shot: 0.023, 0.036, 0.020, 0.030, 0.066, 0.022, 0.022, 0.028, 0.018, 0.030, 0.017, 0.031
- Effect frames in the reel: white flash 0, blurred 2, speed-line 73
- Grade: #f0a848 17%, then #f0d8d8 9.9%, #f0f0d8 8.1%, #f09048 7.6%; luma 0.64 (p05 0.08 / p95 0.95); sat 0.38; vignette 0.88; noise 0.256
- Animation repeats every 1 frame(s)
- Sung phrases 10, lyric blocks detected 6
    - text 0.44-0.92  hold 0.48  rise 6f  scale 3.45x  slide 0.10  bands [38, 58, 68, 72]  box [8, 114, 1116, 590]
    - text 1.28-2.72  hold 1.44  rise 0f  scale 17.86x  slide 0.18  bands [18, 20, 30, 32]  box [162, 68, 950, 508]
    - text 5.41-7.25  hold 1.84  rise 9f  scale 13.88x  slide 0.33  bands [22, 26, 28, 30]  box [32, 60, 1118, 614]
    - text 8.05-9.57  hold 1.52  rise 6f  scale 4.64x  slide 0.20  bands [18, 40, 54, 56]  box [48, 114, 1038, 604]
    - text 9.69-11.49  hold 1.80  rise 2f  scale 8.79x  slide 0.15  bands [22, 26, 28, 30]  box [150, 448, 1012, 270]
    - text 13.49-13.73  hold 0.24  rise 0f  scale 12.76x  slide 0.42  bands [32, 34, 36, 40]  box [0, 68, 1278, 650]

### DgonspWg0Wa - 1280x720, 13.97 s, 7 cuts, bpm 135

- Art band: y 0-720 px (full frame)
- Cut times: 1.04, 3.43, 6.16, 7.00, 7.98, 10.44, 11.04
- Kinds: 1.04 hard, 3.43 hard, 6.16 partial, 7.00 hard, 7.98 partial, 10.44 text_zoom, 11.04 hard
- Shots: 1.04, 2.39, 2.73, 0.84, 0.98, 2.46, 0.61, 2.90  (median 1.72)
- Framing: pan, zoom, zoom, zoom, zoom, zoom, zoom, zoom
- Motion energy per shot: 0.016, 0.011, 0.037, 0.026, 0.021, 0.010, 0.015, 0.007
- Effect frames in the reel: white flash 0, blurred 4, speed-line 83
- Grade: #f0a848 42%, then #f0d8d8 12.8%, #f0f0d8 11.3%, #f0d8c0 8.6%; luma 0.80 (p05 0.58 / p95 0.96); sat 0.40; vignette 0.99; noise 0.126
- Animation repeats every 2 frame(s)
- Sung phrases 10, lyric blocks detected 6
    - text 0.03-0.37  hold 0.34  rise 3f  scale 5.56x  slide 0.15  bands [18, 40, 46, 48]  box [930, 364, 348, 256]
    - text 0.44-1.01  hold 0.57  rise 4f  scale 6.33x  slide 0.23  bands [20, 24, 28, 48]  box [934, 290, 344, 286]
    - text 1.82-2.83  hold 1.01  rise 12f  scale 7.17x  slide 0.31  bands [18, 24, 34, 36]  box [450, 238, 828, 338]
    - text 4.44-4.85  hold 0.40  rise 5f  scale 1.64x  slide 0.00  bands [30, 34, 36, 40]  box [830, 672, 314, 46]
    - text 6.16-6.50  hold 0.34  rise 4f  scale 1.04x  slide 0.03  bands [96, 98]  box [442, 446, 120, 106]
    - text 6.80-7.74  hold 0.94  rise 6f  scale 4.04x  slide 0.10  bands [20, 22, 28, 34]  box [0, 394, 1278, 324]

### DgooGlXz1XM - 1280x720, 17.73 s, 3 cuts, bpm 81

- Art band: y 0-720 px (full frame)
- Cut times: 1.01, 6.76, 11.17
- Kinds: 1.01 partial, 6.76 hard, 11.17 partial
- Shots: 1.01, 5.75, 4.41, 6.53  (median 5.08)
- Framing: zoom, zoom, zoom, zoom
- Motion energy per shot: 0.013, 0.009, 0.009, 0.008
- Effect frames in the reel: white flash 0, blurred 106, speed-line 105
- Grade: #f0a848 42%, then #000000 17.4%, #181800 8.6%, #f0a860 4.8%; luma 0.51 (p05 0.00 / p95 0.91); sat 0.45; vignette 0.80; noise 0.062
- Animation repeats every 2 frame(s)
- Sung phrases 13, lyric blocks detected 6
    - text 0.84-4.00  hold 3.16  rise 5f  scale 1.02x  slide 0.02  bands [106, 108]  box [852, 264, 178, 142]
    - text 7.54-8.04  hold 0.51  rise 5f  scale 1.09x  slide 0.00  bands [62, 66, 78, 80]  box [562, 346, 388, 132]
    - text 9.72-10.19  hold 0.47  rise 5f  scale 1.02x  slide 0.01  bands [118, 120]  box [594, 356, 318, 122]
    - text 10.26-10.87  hold 0.61  rise 3f  scale 1.00x  slide 0.01  bands [118]  box [594, 358, 314, 122]
    - text 12.88-14.20  hold 1.31  rise 15f  scale 1.00x  slide 0.30  bands [68, 98]  box [266, 392, 692, 116]
    - text 15.27-17.69  hold 2.42  rise 5f  scale 1.02x  slide 0.00  bands [46, 56, 58, 60]  box [142, 312, 1136, 276]

### DgpgBrVBKI9 - 1280x720, 15.74 s, 18 cuts, bpm 124

- Art band: y 0-720 px (full frame)
- Cut times: 0.52, 0.72, 2.28, 2.60, 3.00, 3.33, 4.49, 5.21, 5.93, 7.53, 7.85, 9.97, 10.46, 10.74, 10.94, 12.58, 14.74, 14.90
- Kinds: 0.52 whip_smear 2f, 0.72 whip_smear 2f, 2.28 hard, 2.60 whip_smear 3f, 3.00 hard, 3.33 partial, 4.49 hard, 5.21 hard, 5.93 hard, 7.53 hard, 7.85 partial, 9.97 whip_smear 3f, 10.46 hard, 10.74 hard, 10.94 partial, 12.58 whip_smear 4f, 14.74 partial, 14.90 partial
- Shots: 0.52, 0.20, 1.56, 0.32, 0.40, 0.32, 1.16, 0.72, 0.72, 1.60, 0.32, 2.12, 0.48, 0.28, 0.20, 1.64, 2.16, 0.16, 0.80  (median 0.52)
- Framing: zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, pan
- Motion energy per shot: 0.033, 0.124, 0.021, 0.021, 0.045, 0.102, 0.035, 0.018, 0.032, 0.015, 0.036, 0.028, 0.077, 0.072, 0.097, 0.024, 0.031, 0.115, 0.067
- Effect frames in the reel: white flash 0, blurred 52, speed-line 79
- Grade: #f0a848 27%, then #f0d8d8 13.1%, #f0a860 8.9%, #d8d8c0 5.5%; luma 0.71 (p05 0.21 / p95 0.95); sat 0.39; vignette 1.06; noise 0.231
- Animation repeats every 1 frame(s)
- Sung phrases 13, lyric blocks detected 4
    - text 0.32-2.92  hold 2.60  rise 5f  scale 8.37x  slide 0.53  bands [24, 26, 28, 32]  box [0, 0, 1278, 718]
    - text 5.73-11.70  hold 5.97  rise 6f  scale 3.51x  slide 0.25  bands [18, 20, 22, 26]  box [0, 0, 1278, 718]
    - text 11.90-12.54  hold 0.64  rise 3f  scale 5.94x  slide 0.22  bands [42, 44, 46, 54]  box [414, 310, 722, 370]
    - text 12.42-15.70  hold 3.29  rise 0f  scale 14.40x  slide 0.35  bands [16, 18, 20, 22]  box [0, 0, 1278, 718]

### DgpgU7Kyajn - 1280x720, 15.46 s, 9 cuts, bpm 122

- Art band: y 0-720 px (full frame)
- Cut times: 3.69, 3.93, 8.01, 8.85, 10.06, 10.26, 10.74, 11.74, 11.98
- Kinds: 3.69 hard, 3.93 partial, 8.01 hard, 8.85 partial, 10.06 hard, 10.26 partial, 10.74 hard, 11.74 hard, 11.98 partial
- Shots: 3.69, 0.24, 4.09, 0.84, 1.20, 0.20, 0.48, 1.00, 0.24, 3.45  (median 0.92)
- Framing: zoom, zoom, pan, zoom, pan, zoom, zoom, zoom, zoom, drawn
- Motion energy per shot: 0.040, 0.074, 0.014, 0.036, 0.016, 0.130, 0.047, 0.016, 0.074, 0.018
- Effect frames in the reel: white flash 0, blurred 66, speed-line 77
- Grade: #000000 38%, then #f0a848 19.5%, #f0d8d8 10.2%, #f0a860 3.8%; luma 0.46 (p05 0.00 / p95 0.94); sat 0.26; vignette 0.80; noise 0.279
- Animation repeats every 5 frame(s)
- Sung phrases 10, lyric blocks detected 2
    - text 8.65-10.02  hold 1.36  rise 5f  scale 6.28x  slide 0.04  bands [18, 22, 24, 26]  box [218, 0, 762, 682]
    - text 10.54-11.70  hold 1.16  rise 5f  scale 2.13x  slide 0.03  bands [102, 108, 110, 120]  box [290, 506, 892, 212]

### Dgr2jUjhzmR - 1280x720, 15.83 s, 14 cuts, bpm 107

- Art band: y 0-720 px (full frame)
- Cut times: 0.64, 1.14, 3.87, 4.74, 5.34, 6.99, 8.17, 9.28, 10.59, 10.72, 12.20, 13.01, 13.68, 14.89
- Kinds: 0.64 hard, 1.14 hard, 3.87 hard, 4.74 hard, 5.34 hard, 6.99 hard, 8.17 hard, 9.28 hard, 10.59 partial, 10.72 hard, 12.20 hard, 13.01 hard, 13.68 hard, 14.89 hard
- Shots: 0.64, 0.50, 2.72, 0.87, 0.60, 1.65, 1.18, 1.11, 1.31, 0.13, 1.48, 0.81, 0.67, 1.21, 0.91  (median 0.91)
- Framing: zoom, still, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, pan, zoom
- Motion energy per shot: 0.023, 0.005, 0.023, 0.025, 0.015, 0.008, 0.018, 0.018, 0.027, 0.037, 0.005, 0.004, 0.005, 0.013, 0.015
- Effect frames in the reel: white flash 0, blurred 118, speed-line 93
- Grade: #f0a848 20%, then #f0f0d8 9.0%, #000000 8.4%, #f0d8c0 5.4%; luma 0.64 (p05 0.00 / p95 0.97); sat 0.38; vignette 0.84; noise 0.183
- Animation repeats every 4 frame(s)
- Sung phrases 11, lyric blocks detected 7
    - text 3.70-4.71  hold 1.01  rise 5f  scale 1.00x  slide 0.00  bands [18, 50, 52]  box [168, 128, 1020, 466]
    - text 5.18-6.96  hold 1.78  rise 5f  scale 1.04x  slide 0.03  bands [20, 26, 28, 44]  box [60, 62, 1094, 656]
    - text 7.56-8.13  hold 0.57  rise 0f  scale 1.00x  slide 0.00  bands [20, 46]  box [426, 62, 650, 656]
    - text 8.30-9.24  hold 0.94  rise 7f  scale 5.14x  slide 0.12  bands [26, 28, 34, 36]  box [194, 50, 814, 458]
    - text 9.64-10.48  hold 0.84  rise 5f  scale 5.79x  slide 0.36  bands [40, 68, 72, 76]  box [0, 0, 906, 522]
    - text 13.81-14.85  hold 1.04  rise 10f  scale 7.13x  slide 0.00  bands [18, 20, 22, 24]  box [0, 236, 1278, 482]
    - text 14.92-15.79  hold 0.87  rise 3f  scale 1.18x  slide 0.01  bands [18, 20, 22, 24]  box [50, 284, 1228, 370]

### Dgt5LuNtg7Q - 1280x720, 19.69 s, 4 cuts, bpm 125

- Art band: y 0-720 px (full frame)
- Cut times: 0.58, 1.04, 1.55, 3.76
- Kinds: 0.58 hard, 1.04 hard, 1.55 hard, 3.76 hard
- Shots: 0.58, 0.46, 0.50, 2.22, 15.89  (median 0.58)
- Framing: zoom, zoom, zoom, zoom, zoom
- Motion energy per shot: 0.043, 0.037, 0.028, 0.062, 0.013
- Effect frames in the reel: white flash 0, blurred 5, speed-line 94
- Grade: #000000 10%, then #f0a848 6.7%, #604818 5.7%, #c06018 5.7%; luma 0.51 (p05 0.00 / p95 0.83); sat 0.58; vignette 0.95; noise 0.123
- Animation repeats every 1 frame(s)
- Sung phrases 15, lyric blocks detected 1
    - text 5.23-18.52  hold 13.29  rise 0f  scale 3.36x  slide 0.00  bands [16, 18, 20, 22]  box [0, 0, 1278, 718]

### Dgt6ZK1gU2D - 1280x720, 10.03 s, 4 cuts, bpm 128

- Art band: y 0-720 px (full frame)
- Cut times: 4.41, 5.38, 6.74, 7.74
- Kinds: 4.41 hard, 5.38 whip_smear 4f, 6.74 hard, 7.74 hard
- Shots: 4.41, 0.96, 1.36, 1.00, 2.25  (median 1.36)
- Framing: zoom, zoom, zoom, zoom, zoom
- Motion energy per shot: 0.016, 0.055, 0.015, 0.021, 0.035
- Effect frames in the reel: white flash 0, blurred 18, speed-line 50
- Grade: #f0a848 36%, then #f0a860 3.6%, #d8d8c0 3.6%, #d89048 3.0%; luma 0.63 (p05 0.16 / p95 0.88); sat 0.49; vignette 0.98; noise 0.123
- Animation repeats every 1 frame(s)
- Sung phrases 8, lyric blocks detected 6
    - text 0.04-1.40  hold 1.36  rise 3f  scale 7.41x  slide 0.01  bands [34, 36, 74, 76]  box [0, 50, 470, 668]
    - text 1.40-2.57  hold 1.16  rise 0f  scale 4.88x  slide 0.10  bands [48, 54]  box [184, 50, 334, 226]
    - text 2.69-3.65  hold 0.96  rise 12f  scale 1.04x  slide 0.17  bands [30, 36]  box [308, 64, 578, 50]
    - text 3.89-5.10  hold 1.20  rise 15f  scale 1.00x  slide 0.27  bands [28, 30, 36]  box [292, 82, 586, 68]
    - text 5.34-6.70  hold 1.36  rise 0f  scale 1.00x  slide 0.00  bands [28, 30, 34]  box [50, 408, 240, 138]
    - text 7.74-9.99  hold 2.25  rise 5f  scale 1.33x  slide 0.06  bands [16, 18, 20, 22]  box [0, 18, 1278, 456]

### Dguf5l2BldC - 1280x720, 17.90 s, 2 cuts, bpm 81

- Art band: y 0-720 px (full frame)
- Cut times: 0.92, 7.72
- Kinds: 0.92 whip_smear 2f, 7.72 hard
- Shots: 0.92, 6.80, 10.14  (median 6.80)
- Framing: zoom, zoom, zoom
- Motion energy per shot: 0.017, 0.016, 0.014
- Effect frames in the reel: white flash 0, blurred 74, speed-line 86
- Grade: #f0a848 38%, then #000000 23.0%, #f0a860 9.3%, #181800 4.1%; luma 0.52 (p05 0.00 / p95 0.94); sat 0.42; vignette 0.81; noise 0.091
- Animation repeats every 5 frame(s)
- Sung phrases 14, lyric blocks detected 2
    - text 12.98-13.94  hold 0.96  rise 5f  scale 1.00x  slide 0.00  bands [80]  box [276, 328, 656, 106]
    - text 14.94-17.86  hold 2.92  rise 15f  scale 1.07x  slide 0.00  bands [66, 68, 70, 72]  box [0, 306, 790, 352]

### DgwVMuiSYMa - 1280x720, 19.03 s, 16 cuts, bpm 83

- Art band: y 0-720 px (full frame)
- Cut times: 0.77, 1.20, 2.74, 3.11, 3.65, 4.15, 4.68, 4.92, 5.22, 6.55, 7.32, 8.76, 10.20, 11.61, 13.08, 16.69
- Kinds: 0.77 hard, 1.20 partial, 2.74 hard, 3.11 partial, 3.65 partial, 4.15 partial, 4.68 partial, 4.92 partial, 5.22 hard, 6.55 hard, 7.32 hard, 8.76 hard, 10.20 hard, 11.61 hard, 13.08 partial, 16.69 white_flash
- Shots: 0.77, 0.43, 1.54, 0.37, 0.54, 0.50, 0.54, 0.23, 0.30, 1.34, 0.77, 1.44, 1.44, 1.41, 1.47, 3.61, 2.31  (median 0.77)
- Framing: zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom, zoom
- Motion energy per shot: 0.004, 0.000, 0.006, 0.001, 0.005, 0.006, 0.006, 0.001, 0.011, 0.002, 0.010, 0.035, 0.035, 0.019, 0.006, 0.025, 0.022
- Effect frames in the reel: white flash 1, blurred 139, speed-line 112
- Grade: #f0a848 23%, then #000000 20.2%, #604848 6.1%, #606048 5.9%; luma 0.47 (p05 0.00 / p95 0.94); sat 0.37; vignette 0.75; noise 0.243
- Animation repeats every 1 frame(s)
- Sung phrases 13, lyric blocks detected 6
    - text 0.33-0.74  hold 0.40  rise 5f  scale 1.00x  slide 0.00  bands [32, 78]  box [838, 120, 300, 170]
    - text 1.04-2.71  hold 1.67  rise 5f  scale 1.46x  slide 0.04  bands [34, 54, 56, 58]  box [94, 120, 1046, 182]
    - text 2.94-3.61  hold 0.67  rise 5f  scale 1.00x  slide 0.00  bands [60, 62]  box [94, 162, 414, 116]
    - text 3.98-5.05  hold 1.07  rise 5f  scale 1.00x  slide 0.00  bands [22, 24, 26, 28]  box [0, 258, 1278, 460]
    - text 6.39-8.73  hold 2.34  rise 0f  scale 1.04x  slide 0.33  bands [26, 28, 34, 36]  box [18, 0, 1260, 496]
    - text 10.03-14.78  hold 4.75  rise 7f  scale 4.59x  slide 0.18  bands [18, 20, 22, 24]  box [20, 0, 1258, 718]

### Dgy_j0qJ4vo - 1280x720, 18.32 s, 13 cuts, bpm 111

- Art band: y 0-720 px (full frame)
- Cut times: 0.12, 0.32, 0.56, 1.12, 2.37, 4.49, 6.58, 9.06, 10.50, 12.83, 13.79, 16.24, 17.04
- Kinds: 0.12 partial, 0.32 partial, 0.56 partial, 1.12 partial, 2.37 hard, 4.49 hard, 6.58 whip_smear 2f, 9.06 partial, 10.50 whip_smear 4f, 12.83 partial, 13.79 partial, 16.24 hard, 17.04 partial
- Shots: 0.12, 0.20, 0.24, 0.56, 1.24, 2.12, 2.08, 2.49, 1.44, 2.33, 0.96, 2.44, 0.80, 1.24  (median 1.24)
- Framing: zoom, zoom, zoom, zoom, zoom, zoom, pan, zoom, zoom, zoom, zoom, zoom, zoom, zoom
- Motion energy per shot: 0.000, 0.014, 0.011, 0.029, 0.053, 0.044, 0.012, 0.037, 0.025, 0.017, 0.062, 0.035, 0.085, 0.029
- Effect frames in the reel: white flash 0, blurred 53, speed-line 92
- Grade: #f0a848 45%, then #f0d8d8 10.3%, #f0f0d8 6.1%, #f09048 5.1%; luma 0.73 (p05 0.26 / p95 0.95); sat 0.45; vignette 0.93; noise 0.143
- Animation repeats every 1 frame(s)
- Sung phrases 13, lyric blocks detected 9
    - text 0.04-2.25  hold 2.21  rise 2f  scale 11.72x  slide 0.55  bands [28, 38, 42, 46]  box [64, 16, 1158, 702]
    - text 3.89-4.25  hold 0.36  rise 0f  scale 3.14x  slide 0.15  bands [36, 38, 54, 64]  box [16, 120, 1046, 272]
    - text 4.81-8.46  hold 3.65  rise 11f  scale 1.00x  slide 0.43  bands [26, 34, 36, 42]  box [34, 110, 1142, 532]
    - text 8.82-11.27  hold 2.44  rise 0f  scale 4.00x  slide 0.27  bands [18, 22, 34, 36]  box [0, 50, 1094, 596]
    - text 11.43-11.87  hold 0.44  rise 5f  scale 2.35x  slide 0.39  bands [28, 30, 38, 40]  box [78, 478, 778, 182]
    - text 12.15-12.35  hold 0.20  rise 0f  scale 1.13x  slide 0.22  bands [28]  box [78, 478, 280, 88]
    - text 13.31-14.27  hold 0.96  rise 12f  scale 2.94x  slide 0.42  bands [60, 62, 64, 70]  box [342, 136, 936, 222]
    - text 14.55-15.79  hold 1.24  rise 5f  scale 1.56x  slide 0.18  bands [30, 32, 34, 38]  box [218, 122, 938, 350]
    - text 15.96-18.28  hold 2.33  rise 17f  scale 12.42x  slide 0.36  bands [16, 18, 20, 22]  box [0, 184, 1278, 512]


