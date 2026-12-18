# The grade: paper, ink, grain, halation, vignette

`tools/grade.py` owns the look. It puts the reel's paper and ink on the values measured in
`references/reference-deep-dive.md` (which supersedes the style bible wherever the two disagree), adds only
the texture the reference set actually has, and then measures the finished reel so the claim is a number
instead of a taste.

```
python3 tools/grade.py probe   --out build/grade-probe      # what the grade does, on a test chart
python3 tools/grade.py measure out/reel.mp4 --plan plan.json # gate a finished reel
python3 tools/grade.py calibrate plan.json                   # what the anchor does to these panels
python3 tools/grade.py chain plan.json                       # the ffmpeg filters, for reading
```

`make_reel.py` runs `measure` as its last stage, so the look is gated the same way timing and loudness are.

## What is matched, and to what

| | reference (deep dive §7, 14 reels, 8 frames each at native width) | value |
|---|---|---|
| paper core | `#F0A848 - #F0A860` | L* 74.4, a* 19.3, b* 47.2 at the top of the range |
| paper shadow | `#D89048` | 1-17% of frame, median 2% |
| paper highlight | `#F0D8C0` / `#F0D8D8` / `#F0F0D8` | 0-16%, median 10% |
| ink | `#1A1512` (pure `#000000` on the two night reels) | 0-18%, median 3% |
| ink soft | `#604830` | 1-23%, median 3% |
| accent | `#B5342A` | **0.0% on all 14 reels** |
| ink on paper | contrast ratio | 9.03:1 |
| shoulder | p99 luma | 0.905-0.979 |
| saturation | mean / p90 | 0.26-0.58 / 0.61-0.72 |
| hue spread | sd among saturated pixels | under 10 deg |
| vignette | corner/centre luma | 0.75-1.06, median 0.92, two reels brighter at the corners |
| halation | ring outside a dark stroke | 0.04-0.16 DARKER on 11 of 14, +/-0.01 on the other 3 |
| grain | frame-to-frame luma change | 0.062-0.279 (size in px not measured) |

The gate bands live in one place, `TARGET` and `BANDS` at the top of `grade.py`. If
`references/reference-deep-dive.md` lands with its own measured table, that is the file to edit.

## The order, and why

```
anchor (paper gain) -> halation -> vignette -> grain
```

0. **Halation is off by default.** The reference set has none: the ring just outside a dark stroke measures
   0.04-0.16 *darker* than the background on 11 of the 14 reels, and edge transitions run 2-5 px at 1280 wide
   (median 2.5), which is an anti-aliased edge plus compression, not a bloom. The code path stays, a plan
   opts in with `"grade": {"halation": 0.12}`, and the probe still measures what it costs.
1. **Anchor.** One per-channel gain, from the median paper of the plan's panels to `#F0A860`. A gain and
   not a two-point curve, because mapping the ink as well would drag the black point up to the reference's
   L* 7.2 - and that 7.2 is measured off compressed video frames, so it is video black lift, not the
   artist's ink. The panels' own ink is darker than the reference; only the paper is off.
2. **Halation**, when a plan opts in, adds a warm glow around the brightest areas. The mask comes from luma, not from a channel
   threshold: paper's red channel is 240, so a per-channel threshold makes the whole paper glow. It ADDS
   light rather than screen-blending it - screen against paper that is already at R 235 moves the pixel by
   1.7 code values, which is invisible, while adding moves it by 9.
3. **Vignette** comes after the halation because ffmpeg's vignette only runs on yuv, and putting it first
   forces the halation blend back through a yuv format, at which point the whole graph negotiates to GRAY
   and silently desaturates the reel. The probe caught that; the comment in `look_chain()` records it.
4. **Grain** on the luma plane only. The old chain noised all three planes, which measured 4.34 code values
   of temporal noise in blue against 2.81 in green: coloured speckle, a video artifact, not film grain.

`vignette=angle=` is a lens angle in radians, not a percentage. A plan asking for `"vignette": 0.12` used
to render a **1.7%** corner drop. `vignette_angle()` maps the percentage to radians through a table measured
on this ffmpeg build with a flat `#F0A860` frame:

| angle (rad) | 0.12 | 0.30 | 0.45 | 0.628 | 0.80 |
|---|---|---|---|---|---|
| L* corner drop | 1.7% | 9.9% | 21.3% | 38.2% | 56.4% |

## Measured, examples/example-05, 13 shots, 17.0 s

| | before (old chain) | after (grade) | reference |
|---|---|---|---|
| paper | `#EB9B4B` L* 70.5 a* 22.8 b* 52.8 | `#E9A45B` L* 72.6 a* 18.1 b* 47.6 | L* 74.4 a* 19.3 b* 47.2 |
| paper dE76 | 7.71 (fail) | **2.24** | 0 |
| ink | L* 3.75 | L* 3.09 | L* 7.2 |
| ink contrast | 8.55:1 | **9.00:1** | 9.03:1 |
| paper hue spread | 3.50 dE76 | 3.86 dE76 | one hue per reel |
| vignette corner drop | 1.5% (fail) | 10.9% | -6..+25%, median 8% |
| grain, temporal std | 4.02 | 4.85 | 3-6% opacity (our calibration) |
| hue sd, saturated px | - | 3.7 deg | under 10 deg |
| saturation mean / p90 | - | 0.523 / 0.633 | 0.26-0.58 / 0.61-0.72 |
| shoulder p99 | - | 0.902 | 0.905-0.979 |
| accent red | 0.17% | 0.17% | **0.0% on all 14 reels** |

Probe chart, same chain, halation measured by rendering with and without it:

| | off | on |
|---|---|---|
| paper dE76 vs `#F0A860` | 7.99 | 2.03 |
| ink contrast | 8.07:1 | 8.96:1 |
| vignette corner drop | 1.9% | 11.7% |
| grain, temporal std | 4.55 | 3.84 |

Halation, rendered at the opt-in strength 0.12 (not the default), into an ink field, in code values of red,
distance from the highlight edge: +4.6 at 4 px, +2.2 at 8 px, 0 at 24 px. Over paper the same highlight adds
+2.6 at 4 px, because paper's red is already at 236 and the addition clips.

## What is not verified

- **The style bible has no halation figure.** Its measured motion vocabulary has whip-pan, speed lines,
  halftone, white flash, hair drift, blink, shake, paper grain and vignette - no halation. So the default
  strength 0.12 is a bounded addition, not a match: it is under +7 code values of red within 2 px of a
  highlight and reaches zero by 16 px. A plan that wants none sets `"grade": {"halation": 0}`. If the
  deep-dive measures a real halation number, that number should replace it.
- **Palette shares are reported, not gated, and the two measures are not comparable.** The deep dive's
  paper share (11-59%, median 32%) is a percentage of pixels within an RGB distance of 36 of the named
  colour; this gate's share is dE76 under 10. On this kit's flat panels the gate's share reads 67%, which
  is above the deep dive's band for a different reason, not a wrong reason. The gate reports both and does
  not fail on either.
- **The paper cannot be made brighter without clipping.** After an 11% vignette the reel's paper sits
  L* 72.6 against the reference's 74.4. Paper red is already 240/255, so a gain large enough to close that
  gap clips red and shifts the hue. The residual 1.8 L* is the vignette the reference itself has.
- **Grain strength is measured on a flat patch, not perceived.** 4.85 code values of temporal std is where
  4% opacity lands on this build; whether that reads as film grain or as noise is an eye question.
- **Our grain is finer than film.** `grade.py grain` measures the noise three ways: temporal std 5.21 code
  values on the stillest patches, a spatial correlation length of 0.71 px, and a whole-frame
  frame-to-frame luma change of 0.031. 0.71 px means ffmpeg's noise is per-pixel white noise with no spatial
  structure; film grain at 720p would correlate over 1-3 px. The old chain's all-plane noise measured 1.1 px
  because its chroma planes were subsampled, not because it was coarser film.
- **The study's grain figure is not comparable.** Its 0.062-0.279 is a frame-to-frame luma change, which on
  a reel that "redraws its art continuously" is dominated by motion and cuts. This reel, cut-heavy but
  camera-moved only, measures 0.031 on the same metric - half the study's minimum - and its grain alone
  accounts for 0.018 of that. A grain figure 2-9x larger than a whole cut-heavy frame cannot be grain at
  3-6% opacity, so the two numbers should not be put side by side. Measuring the reference side needs the
  reel pixels, which this lane does not have.
- The song is private, so the numbers above come from a stand-in track (`tools/standin_hook.py`, one voiced
  phrase per lyric line). Every number here is a picture measurement and does not depend on the audio.

## Why the example plan's vignette is 0.08 and not 0.12

Measured on 2026-12-18, three runs of the documented path with everything else identical:

| plan `vignette` | corner drop measured by `grade measure` | shoulder p99 median | central near-white |
|---|---|---|---|
| 0.08 | 6.8% | 0.839 | 0.38% |
| 0.12 (the old value) | 11.0% | 0.814 | 0.16% |
| 0.16 | 14.9% | 0.801 | 0.09% |

The reference set measures a corner drop of **-6% to +25%, median 8%** (deep dive section 7). At 0.12 this kit
was at 11%, roughly 1.4x the style's median, and the extra darkening cost 0.025 of the shoulder - the quantity
the grade gate fails on. At 8% the paper is flat to the border the way the references are, and the shoulder is
0.839.

The example plan therefore uses 0.08. This is a correction toward the measured style, not a tuning to pass a
gate: the shoulder still does not reach 0.895 at 8% (0.839), so the vignette was never the whole gap, only part
of it. The remaining gap is near-white area in the central field, which is an art question (see BACKLOG).

Do not lower it below the reference band's low end (-6%, two reels brighter at the corners) and do not raise it
back toward 0.12 without a measurement that says the references are darker than this table says.
