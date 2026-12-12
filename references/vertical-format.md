# Vertical format — 1080x1920

The kit's other reference files describe a 16:9 reel. This one is the 9:16 format: canvas, the Instagram
interface margins, where the words go, and what a landscape panel does when it has to live in a tall
frame. Numbers come from `references/reference-deep-dive.md` (the 14-reel measurement), from
`references/style-bible.md`, and from the two interface checkers named below.

The implementation is `tools/vertical_format.py` (geometry and the zone decision), and it is imported by
`tools/captions_vertical.py`, `tools/check_vertical.py` and `tools/assemble_vertical.py`, so the gate
measures the same box the caption file draws in.

## Canvas

| Fact | Value |
|---|---|
| Frame | 1080x1920, 30 fps, square pixels |
| Safe area (organic Reel) | x 60–960, y 250–1500 — 900x1250 clear |
| 4:5 cover crop (profile grid) | x 0–1080, y 285–1635 |
| Art band (16:9 panel) | y 560–1168, 1080x608 |
| Top shelf (type) | y 286–504, 218 px at the widest zoom |
| Bottom shelf (type) | y 1201–1464, 263 px at the widest zoom |

The safe-area figures are working numbers published by two independent safe-zone checkers, not an official
Meta spec: top 250 px for the header and Reels labels, bottom 420 px for the username, caption, audio line
and CTA, a 120 px action rail on the right and 60 px on the left edge.

- https://socialcaptain.com/tools/instagram-reel-safe-zone-checker/ (table: Reels organic 250/120/420/60,
  "safe area 900 x 1250")
- https://dynapictures.com/tools/instagram-safe-zone-checker ("roughly the top 250 px, the bottom 420 px and
  a 120 px rail on the right")

Reels **ads** use a taller bottom margin (672 px) and a narrower rail (65 px). Re-check before a paid
placement; the interface changes. The 4:5 cover crop is the other constraint worth knowing: a Reel is
cropped to 4:5 in the profile grid, so a hero word parked outside y 285–1635 is invisible there.

## Type

The deep dive measures hero **ink** height at 62–120 px and support ink at 18–60 px on a 1280 px canvas.
Ink is cap height; a font size is about 1.35x it, so that is 84–162 px of hero type and 24–81 px of
support, i.e. 0.066–0.127 W for the hero and 0.019–0.063 W for the support, with the median hero at
0.076 W. The vertical scale takes those as the target:

| Tier | Default | Allowed | Example at 1080 |
|---|---|---|---|
| Hero | 0.078 W | 0.066–0.127 W | 84 px (71–137) |
| Support | 0.042 W | 0.022–0.063 W | 45 px (24–68) |

Two consequences worth knowing:

- The landscape generator also shrinks the hero by `10/len(hero)` for a long line. Vertical drops that:
  against a 128 px hero it was invisible, but at 84 px it pushed a 13-character hero to 0.060 W, below the
  bottom of the measured band. Width fitting alone is enough — the widest hero in the example set needs
  568 px of the 900 px the safe box gives it.
- The accent red is **off by default** here (`--accent third` turns it back on). The deep dive measures
  accent red at 0.0 % of the frame on all 14 reference reels.

## Where the words go

The zone names mean the same region of the composition as the landscape ones, measured from the safe box
instead of the frame edge: a corner is a shelf, a middle side is a line set on the band's own hole.

```
        y=250  +---------------- safe area ----------------+
               | tl                 tc                 tr   |   top shelf
        y=560  |==================== art band ==============|   full bleed, 1080x608
               | ml                                        mr|   on the art, in the hole
       y=1168  |============================================|
               | bl                 bc                 br   |   bottom shelf
        y=1500  +--------------------------------------------+
```

Rules the planner and the gate share (`vertical_format.plan_zones`):

1. A declared zone wins — the panel was drawn with its negative space there.
2. An in-band line is scored on the real text box at the shot's **widest** zoom. Over 0.12 ink, or over 2 %
   of the box inside a face, the line moves to the shelf on the same side instead. The in-band limit is
   tighter than the landscape gate's 0.28 because the vertical box is 864 px wide, roughly twice the
   landscape one: at 0.28 a shoulder is comfortably inside the words. On example-05 three of the thirteen
   lines move for this reason at the first type size, none at the measured one.
3. No zone three lines running, and never bottom-centre twice in a row. The deep dive's "no bottom-centred
   subtitle block" is the same rule stated as a measurement.

## What a landscape panel does in a tall frame

`layout: native` is the format's intended layout: art drawn for the frame, filling it. **`layout: band` is
the fallback**, and it is the default only because every panel in this repo is 16:9. It places the panel as
a full-bleed band across the middle and continues its own paper above and below. The panel keeps **every pixel** — nothing is cropped, nothing is
stretched — and the two shelves that result are a second type area 1080 px wide, which is more room than
the panel's leftover corner ever had.

`layout: native` takes a panel drawn tall. It fills the frame, the words go in the composed hole, and it is
the only way to match the reference look, where the art fills 88–99 % of the frame. `tools/vertical_panels.py`
turns a 16:9 panel into a 1080x1920 canvas with its paper continued, to hand to the image model as the
brief for that repaint.

**What the band costs.** A 16:9 panel at full width is 608 of 1920 px, so most of the frame is not art, and
the frame reads as a page with a panel on it rather than as a full-frame reel. Native tall art is the fix;
the band is the bridge.

**The seam carries no divider.** An ink rule at each band edge reads as a bar across the frame, so the
default is a bare edge (`band_rule: 0`, `band_shadow: 0`; a shot can ask for either). What is left is
texture: the shelf paper is tiled from the panel's own flattest paper patch, because a flat fill of its
median colour matches the band's tone to within 4/255 but not its grain, and the grain step is what the eye
reads as a letterbox bar (shelf pixel sd 2.2 vs band 3.5 with a flat fill, 3.4-3.5 vs 3.5 with the patch).
Where the art itself runs hard to its edge, that edge is the drawing's own boundary and stays visible.

## The gates

```
python3 tools/plan_vertical.py examples/example-05/plan.json --out build/plan-v.json
python3 tools/make_reel_vertical.py build/plan-v.json \
  --lines examples/example-04/lyrics_source.txt --out out/reel-v.mp4
```

Pre-render (`check_vertical.py --plan`): every text box inside the clear area; shelf lines clear the band at
the widest zoom; in-band lines scored for ink and faces; type inside the vertical scale; the variety rules.
Post-render (`check_vertical.py --video`): canvas size; the two strips under the interface are clean paper;
the words are present inside the boxes the plan promises; the band carries the panel's own ink density
(±0.6–1.6x — a centre crop of a 16:9 panel measures 0.47x, so "just crop it" fails here); a clean paper
seam above the band. `qc.py` still runs unchanged on top: duration, shot rhythm, lyric timing, loudness,
black frames.

Measured on the example: 13 shots, 1080x1920, 17.00 s, shot median 1.29 s, entry gap 0 ms, exit gap
−10..+60 ms, −14.01 LUFS, band/panel ink ratio 0.89–1.35 across the 13 shots.

## What is not verified

- The interface margins are third-party working figures. **Nothing here has been checked on a phone against
  a current Instagram build**, and the numbers move between app versions. Treat phone-UI fit as unverified.
- The band placement, the shelf heights and the 0.12 in-band limit were tuned on one example (13 panels,
  one paper hue). A night-variant reel has not been rendered.
- No genuinely drawn 9:16 panel exists in this repo, so `layout: native` has been exercised only with a
  **test fixture**: three existing example-05 panels stacked at full width on a 1080x1920 canvas (no crop,
  no distortion, art edge to edge, a 96 px paper strip inside the caption zone). That fixture is a test
  input, not artwork drawn for the frame, and it proves the code path only. No real tall panel has ever
  been through this path, so native is unproven as a look.
- Type rise (`--rise 2.35` over 170 ms) follows the deep dive's median peak/start ratio. It is visible in
  motion, not in a still, and has not been judged frame by frame.
