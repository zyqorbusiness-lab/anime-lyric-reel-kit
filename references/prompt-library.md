# Prompt library

Prompts for the panels. Two things changed in this pass: the character is a **lock** rather than a
style block, and the negative space is **computed from the line** rather than described in vague
percentages.

Do not hand-write a panel prompt any more. The card, the pose and the hole clause are data:

```
python3 tools/panel_lock.py card                      # the lock card, for a one-off paste
python3 tools/panel_lock.py brief examples/example-05/plan.json \
    --panels examples/example-05/panels.json --out build/briefs.md    # one full prompt per shot
```

`brief` emits, per shot: style block + character card + the pose's framing + the expression clause +
the hole rectangle this line needs. Paste it whole. The reference for all of it is
`references/character-lock.md`.

## Step 0 - character sheet (generate once, keep forever)

```
Style block:
hand-drawn 2D anime line art, monochrome ink on warm amber paper, background solid #F0A860 with paper
grain, characters drawn in dark brown-black ink lines with white hair and white shirt fills, thin long
black necktie, screentone dots for shading, no colour gradients, no airbrush, no 3D, no photorealism,
flat lighting, high contrast line weight 3px, manga panel aesthetic, 16:9

Subject:
character reference sheet, two characters standing side by side facing camera, full body, neutral pose,
arms down: (1) a young man with messy white hair, thin wire glasses, white shirt with rolled sleeves,
black tie, black trousers; (2) a young woman with very long straight white hair, small hair bow, white
shirt, black pleated skirt. Same art style, same line weight, same paper background, no text.
```

Lock it: every later panel is an **edit of this sheet** ("same two characters, same style, now they
stand facing each other on a ground line, chest-up") or has the sheet attached as a reference image.
Never re-describe the characters from scratch - that is where drift comes from. The full card, with
costume invariants and the drift each one has produced, is in `character-lock.md`.

## The hole: computed, not described

The old clause said "the right 45 percent completely empty". That is a guess. What a line needs is the
rectangle its glyphs will occupy, plus air - and `panel_lock.py hole_clause` writes it as numbers:

```
composed negative space: keep the right side of the frame bare flat amber paper - no figure, no hair,
no prop inside x 62-96%, y 41-67% of the frame (a 434 x 190 px hole for the lyric), faint grain only,
no text, no letters, no watermark
```

Why it matters: a hole that is empty somewhere else is not a hole (traps.md #27), and a hole too small
for the line forces the caption engine to shrink the type or park the words on a head. Record the same
side as `text_zone` in the plan, and `panel_lock.py check` will fail the plan if the zone is not one of
the sides the pose leaves empty.

| `text_zone` | Words sit | The clause asks the drawing to keep clear |
|---|---|---|
| `tl` / `ml` / `bl` | left | left third, at the line's own height band |
| `tc` | top centre | top band, full width of the box |
| `tr` / `mr` / `br` | right | right third, at the line's own height band |
| `bc` | bottom centre | bottom band |

## Shot prompts

One per panel, each mapped to a pose in `character-lock.md`. Prefix every one with the style block and
the character card, then append the hole clause for the zone the shot declares.

**`two_shot_profile`** - `same two characters, chest-up two shot, facing each other in profile, three-quarter view, plain amber paper background with a single drawn ground line, one small cloud, eye level, no text`

**`two_shot_close`** - `same two characters, close two shot, both heads in the upper right, one hand up at the other's glasses, faces near the top edge, paper background, no text`

**`look_up`** - `same two characters, one seen from behind in three-quarter, the other facing camera, heads tilted up, paper background, no text`

**`eyes_close`** - `same two characters, extreme close-up of both pairs of eyes at the same height across the top third, eyelashes drawn as single ink strokes, the lower two thirds bare paper, no text`

**`apart_standing`** - `same two characters, full body, standing apart in the lower left, arms down, long ink shadows, ground line, one cloud, paper background, no text`

**`laugh_hand`** - `same two characters, medium two shot at the left, the near one laughing with a hand over the mouth, the other behind in a lighter ink weight, paper background, no text`

**`reach_face`** - `same two characters, medium two shot at the right, one reaching a hand to the other's cheek, profiles nearly touching, paper background, no text`

**`sit_wall`** - `same two characters, full body seated side by side on a low drawn wall, centre frame, feet down, wall in ink hatch, ground line, paper background, no text`

**`detail_charm`** - `same two characters, detail insert at the right, a hand holding a small heart-charm necklace against a shirt and tie, no full face in frame, screentone shadow, paper background, no text`

**`walk_toward`** - `same two characters, full body walking toward camera at the right of frame, mid stride, road under their feet, long shadows to the left, paper background, no text`

**`walk_toward_wide`** - `same two characters, full body walking toward camera at the left of frame, low horizon, road running out to the right, two poles, paper sky, no text`

**`single_eye`** - `same two characters, extreme close-up of one eye behind a round wire lens filling the right half, hair strands crossing the lens, bare paper on the left, no text`

**`road_apart`** - `same two characters, very wide, the pair far apart and small on a long road, one walking away, poles, field line, paper sky, no text`

## Three clauses that fix the drift this kit has actually produced

- **Line weight holds in close-up.** `p4_eyes` and `p12_eye` came back at 0.40x the sheet's line weight:
  a close-up drawn with finer lashes reads as a different artist on the cut. Add to every close-up:
  `same 2-4 px line weight as the character sheet even at this scale - do not thin the lashes or the
  lens outline`.
- **The tie is the tell.** It has come back wide (`p6_laugh`), dotted (`p9_charm`) and missing on her
  (`p1_twoshot`). The card says `thin long solid black necktie` for both; keep it in the prompt even
  when the chest is only half in frame.
- **One paper hue, no grey.** `grey concrete fill` is in the negative prompt for a reason: a grey wall
  or a pastel wash is the fastest way out of the palette (`panel_audit.py` fails a panel over 8%
  neutral grey).

## Image-to-video (Veo / any i2v model)

Pattern: **one action + one camera move, nothing else.**

```
Animate this panel: the character's hair drifts slightly to the right and their eyes blink once. Camera
pushes in 5%. Keep the drawing identical - same lines, same line weight, same paper, no morphing, no new
characters, no colour shift, no added detail. The composed negative space on the right stays still and
empty. 3 seconds, 24fps, 1280x720.
```

Do **not** write "cinematic", "photorealistic", "smooth motion", "8k". They pull the model off the line
art.

## Negative prompt (always)

```
photo, 3d render, cgi, gradient background, airbrush shading, lens flare, bokeh, depth of field,
text, letters, watermark, signature, extra fingers, deformed hands, asymmetric eyes, melted face,
garbled letters, devanagari, logo, frame border, extra person, duplicate character, a second pair of
characters, patterned tie, wide tie, coloured iris, grey concrete fill, pastel palette
```

## Text: generate with code, not with the image model

Never ask an image model to draw the lyric words. It produces misspelled letters and bakes them into the
frame. Render text with `tools/captions_ass.py` (ASS) or an HTML/canvas layer, then composite in ffmpeg.
That is also how the references do it: the text is crisp and re-editable while the art is soft.
