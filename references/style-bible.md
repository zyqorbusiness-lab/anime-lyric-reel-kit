# Style bible — measured from 14 reels of @kishan_ku_2k

Source set (all animated song reels, 2D line-art couple):
Dgy_j0qJ4vo · Dguf5l2BldC · Dgt5LuNtg7Q · DgwVMuiSYMa · Dgr2jUjhzmR · DgpgBrVBKI9 · Dgt6ZK1gU2D ·
DgooGlXz1XM · Dgm7p75ppue · DgpgU7Kyajn · DgonspWg0Wa · DgmDNkuPcLN · DgjY2NNBLHS · DghPs1vuSZl
Method: download → 30 fps frame extraction → scene-diff cut detection → palette clustering → contact-sheet
review of every reel at 2 fps → full-res frame inspection of key frames.

## Canvas and time

| Fact | Measured |
|---|---|
| Resolution | 1280x720 (16:9) on all 14; one at 1252x720 |
| Frame rate | 24, 25, 29.97, 30 — mixed; the motion is drawn, not shot |
| Duration | 10.0 – 19.7 s, median 17.5 s |
| Shots | 4 – 19 detected hard changes, median 8; shot length median **1.33 s** across 120 intervals |
| Lyric lines | 10 – 14 per reel → one line per 1.2 – 1.6 s |
| Text on screen | 90 – 100% of the runtime has words up |

### The rhythm is mixed, not uniform

Re-measured across all 14 matching reels (120 cut intervals): median **1.33 s**, p10 **0.52 s**,
p90 **4.10 s**, longest hold **6.7 s**. 47% of intervals are under 1.3 s. The reels are not cut on a
metronome - they alternate fast hits with long holds on the emotional beat. A uniform 1.4-1.8 s grid reads
as a slideshow on one end and as a stutter on the other.

So `qc.py` gates the shape, not each shot: every shot inside 0.5-2.6 s and the **median** inside 1.1-1.9 s.
A faithful copy of the anchor reel (DghPs1vuSZl: 9 shots, 0.80-2.60 s) passes; a uniform 3 s slideshow fails.

**Canvas for a 9:16 render:** keep the 16:9 composition as a "panel" and fill the top and bottom with the
same paper + a soft vignette; or recompose to a tall frame with the character in the lower 2/3 and the text
in the top third. Do not crop a 16:9 render.

## Palette (pixel cluster, % of frame)

| Role | Hex | Share |
|---|---|---|
| Paper (base) | `#F0A860` | 25 – 45% |
| Paper (shadow side) | `#D89048` | 8 – 20% |
| Paper (highlight) | `#F0D8C0` / `#F0F0D8` | 8 – 30% |
| Ink (lines, hair shadow) | `#1A1512` (near-black warm) | 10 – 25% |
| Ink soft | `#604830` | 5 – 15% |
| Accent red | `#B5342A` – `#C0392B` | <3% (stamps, one word, a bow) |
| Night variant | `#181800` / `#000018` backgrounds with paper-coloured figures | used in ~4 of 14 |

Rule: **one paper hue per reel**. Do not mix a warm paper reel with a cool night reel.

## Ink and rendering

- Single-weight ink line, 2–4 px at 720p, slightly broken at hair ends.
- Characters: white/silver hair drawn as line bundles with white fill; white shirt; black tie (thin, long);
  black skirt or trousers; glasses on the boy in most reels.
- Faces: minimal — two line eyes, small mouth, no nose shadow, no blush gradient.
- Shading is **screentone dots or hatching**, never airbrush.
- Backgrounds are flat paper with one or two drawn elements (ground line, cloud, crowd as repeated marks,
  city silhouette, car interior), drawn in the same ink.

## Composition (what actually appears)

1. Two-shot, characters facing each other, chest-up, centred.
2. Close-up: eyes only, or a face filling half the frame.
3. Detail insert: hands, a tie being pulled, a necklace, a shoe, a steering wheel.
4. Back view / walking away, long ground shadow.
5. Movement shot: running, falling, tilted horizon.
6. Interior: car seat, mirror, window light.
7. Crowd/stadium: dozens of repeated small figures behind the subject.

Camera: eye level, straight on. Movement is push-in (3–8%), whip pan, or a 2–4° tilt — never a drone move.

## Motion vocabulary

| Effect | How it looks | Where used |
|---|---|---|
| Whip-pan blur | frame smears horizontally 2–4 frames between shots | shot changes on the chorus |
| Speed lines | radial ink lines from the subject's head/body | impact beats, running shots |
| Halftone flash | one frame of dots at 30–50% | on the snare |
| White flash | 2–3 frames full white | biggest hit, once or twice per reel |
| Hair drift | 3–6 px sinusoidal on the hair edge | every shot |
| Blink | 2 frames closed | every 2–3 s on a face shot |
| Shake | 1–2 px random, 3–5 frames | on impact words |
| Paper grain | static noise at 3–6% opacity | whole reel, constant |
| Vignette | 10–18% corners | whole reel |

## Typography

- Faces: Playfair Display Bold / Cormorant Garamond SemiBold / Marcellus. No sans, no script, no
  "Instagram" fonts.
- Colour: ink `#2A1D14`; accent red `#B5342A` for one word per 3–4 lines; white only when the panel is dark.
- Size: hero word 90–170 px, support words 40–70 px (720p canvas). A line is rarely one size.
- Case: sentence case or all-lower for soft lines; ALL CAPS only for a shouted word.
- Placement: bottom-left, top-right, beside a face, rotated ±3–6°, inside a speech bubble. Never centred at
  the bottom of the frame for more than one line in a row.
- Reveal: whole line pops in 80 ms (scale 0.94→1.0) on the syllable; hero word can come 1 beat later.
- Tracking: slightly loose (+2 to +6) on small words, tight on hero words.
- Hinglish in Roman script is the norm. Devanagari only if you can set it correctly.

## Structure of a reel

| Time | What happens |
|---|---|
| 0.0 – 0.8 s | cold open, character already mid-action, first word lands by 0.3 s |
| 0.8 – 14 s | shots of 1.4–1.8 s, one lyric line per shot or per 1.5 s |
| 14 – 17 s | last shot holds, final line, small push-in, no fade |
| end | hard stop on the downbeat; audio tail cut, not faded |

## Audio

- Song hook only. No voiceover. SFX: a whoosh on 1–2 transitions and an impact on the biggest word, nothing
  more (most references have none).
- Loudness: normalize to −14 LUFS integrated, true peak −1 dBTP.
