# Prompt library

All prompts assume you already have the character sheet (Step 0). Paste the **style block** into every
prompt, unchanged, and only vary the scene sentence. Consistency comes from repetition of the block plus
using the sheet as an image reference.

## Step 0 — character sheet (generate once, keep forever)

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

Lock it: every later panel is generated as **edit of this sheet** ("same two characters, same style, now
they stand facing each other on a ground line, chest-up") or with the sheet attached as a reference image.
Never re-describe the characters from scratch — that is where drift comes from.

## Leave a hole for the words (do this on EVERY panel)

The lyric has to sit on empty paper, and this style fills the frame with the character. Do not try to fix
that after the fact: **compose the empty area into the panel** and record which side it is on.

Append one clause to every shot prompt:

```
character(s) placed in the <LEFT THIRD / RIGHT THIRD / BOTTOM HALF> of the frame, the <RIGHT 45 PERCENT /
TOP 40 PERCENT / LEFT 45 PERCENT> of the frame completely empty flat amber paper with only faint grain,
deliberate negative space for a lyric caption, no text, no letters, no watermark
```

and record it in the plan:

```
{"image": "examples/example-02/p2_faces_low.jpg", "dur": 1.42, "move": "in", "zoom": 0.07, "text_zone": "tc"}
```

`captions_ass.py --zones-from plan.json` uses `text_zone` first and only falls back to automatic scoring
when a shot does not declare one. This is the single biggest quality lever in the whole kit: a panel drawn
with a hole always beats a panel that has to be searched for a hole.

## Shot prompts (one per panel)

**1. two-shot facing**
`same two characters, same style block, chest-up two shot, facing each other in profile, three-quarter view, plain amber paper background with a single drawn ground line, one small cloud, eye level, no text`

**2. close-up eyes**
`same two characters, same style block, extreme close-up of both pairs of eyes at the same height, eyelashes drawn as ink strokes, paper background, no text`

**3. hands / tie detail**
`same characters, same style block, close-up of a hand pulling a black necktie, other hand holding a necklace with a small heart charm, paper background, screentone shadow, no text`

**4. walking away**
`same two characters, same style block, full body back view walking away down a long empty road, long ink shadows, ground line, paper sky, no text`

**5. running**
`same characters, same style block, one character running toward camera in three-quarter view, legs mid-stride, hair blown back, radial speed lines behind, paper background, no text`

**6. car interior**
`same characters, same style block, inside a car, driver seen from the passenger side, hands on the steering wheel, rear-view mirror in frame, window with paper sky, no text`

**7. crowd / stadium**
`same characters, same style block, two characters chest-up in the foreground, a crowd of tiny repeated ink figures filling the background behind a railing, paper background, no text`

**8. falling / tilted**
`same characters, same style block, the pair falling backwards through paper sky, tilted horizon 12 degrees, hair and tie lifted upward, speed lines at the frame edges, no text`

**9. half out of frame**
`same character, same style block, half the face outside the left frame edge, one eye visible, paper background, no text`

**10. hand reaching in**
`same characters, same style block, one character reaching a hand into frame from the left, fingers open, the other character's face at the right edge, paper background, no text`

## Image-to-video (Veo / any i2v model)

Pattern: **one action + one camera move, nothing else.**

```
Animate this panel: the character's hair drifts slightly to the right and their eyes blink once. Camera
pushes in 5%. Keep the drawing identical — same lines, same paper, no morphing, no new characters, no
colour shift, no added detail. 3 seconds, 24fps, 1280x720.
```

Do **not** write "cinematic", "photorealistic", "smooth motion", "8k". They pull the model off the line art.

## Negative prompt (always)

```
photo, 3d render, cgi, gradient background, airbrush shading, lens flare, bokeh, depth of field,
text, watermark, signature, extra fingers, deformed hands, asymmetric eyes, melted face, garbled letters,
devanagari, logo, frame border
```

## Text: generate with code, not with the image model

Never ask an image model to draw the lyric words. It produces misspelled letters and bakes them into the
frame. Render text with `tools/captions_ass.py` (ASS) or an HTML/canvas layer, then composite in ffmpeg.
That is also how the references do it: the text is crisp and re-editable while the art is soft.
