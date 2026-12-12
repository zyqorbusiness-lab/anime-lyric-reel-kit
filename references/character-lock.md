# Character lock and panel quality

The prose of `tools/panel_lock.py`. That file is the source of truth: the card, the pose library, the
expression sheet and the hole geometry live there as data, and `panel_lock.py brief` turns them into the
prompt for a shot. If this file and the tool disagree, the tool is right and this file is stale.

Version `character-lock-v1`.

## What the lock is

A repeated style block is not a lock. Four things together are:

1. **One card** - the exact same sentence about the two people, pasted into every prompt, plus the
   character sheet attached as an image reference. Every panel is an *edit* of the sheet, never a fresh
   description (traps.md #1).
2. **A fixed pose vocabulary** - thirteen poses, each stating where the figures sit and which sides stay
   empty. A shot picks one; it does not invent a framing.
3. **A fixed expression sheet** - twelve faces plus a no-face case. The face is the acting; an
   undeclared expression is an undeclared performance.
4. **The hole, measured** - the empty rectangle each lyric line actually needs, computed from that line's
   glyph box, and required of the panel before it is accepted.

## Measured baseline

Every number below is measured, not chosen. Source is named for each.

| Fact | Value | Source |
|---|---|---|
| Canvas | 1280x720, 30 fps | style-bible.md (all 14 reels are 1280x720) |
| Paper | `#F0A860`, hue 28 deg | style-bible.md palette cluster |
| Paper share of frame | 25-45% | style-bible.md |
| Ink | `#1A1512`, warm near-black | style-bible.md |
| Line weight | 2-4 px at 720p, single weight | style-bible.md, "ink and rendering" |
| Faces | two line eyes, small mouth, no nose shadow, no blush gradient | style-bible.md |
| Shading | screentone dots or hatching only | style-bible.md |
| Palette | one paper hue per reel, one accent red `#B5342A` under 3% | style-bible.md |
| Panel line weight, example-05 | 0.80-1.07x the character sheet | `panel_audit.py` on 13 panels |
| Panel paper hue | 0.9-2.9 deg off `#F0A860` | `panel_audit.py` |
| Neutral grey in panels | 0.0-5% (limit 8%) | `panel_audit.py` |

The lock's tolerances come from those measurements: line weight 0.6-1.6x the sheet, paper hue within
8 deg, neutral grey under 8% of frame, paper share at least 20%. A panel outside them is a different
hand, not a different mood.

## Character card (paste verbatim)

```
the same two characters as the character sheet, unchanged: (1) a young man, tall and lean, messy
white hair with strands breaking the silhouette, thin round wire glasses, white shirt with rolled
sleeves, thin long solid black necktie, black trousers, black shoes; (2) a young woman, shorter, very
long straight white hair past the waist, one small black bow on the left side of her head, white
shirt, thin long solid black necktie, short black pleated skirt, black knee socks, black shoes. Same
faces as the sheet: two line eyes, small mouth, no nose shadow, no blush gradient. Exactly these two
people, nobody else in frame
```

## Costume invariants, and the drift that actually happens

Each of these has been seen wrong in a panel of `examples/example-05/`, which is why it is on the list:

| Invariant | Seen drifting in | What it looks like |
|---|---|---|
| She wears the thin black tie too | `p1_twoshot` (no tie, open shirt) | the pair stops matching the sheet |
| The tie is thin and solid black | `p6_laugh` (wide), `p9_charm` (screentone dots on the tie) | reads as a different uniform |
| Her hair reaches past the waist | `p7_reach` (mid-back), `p13_wide` (ponytail) | she becomes a different girl |
| One small black bow, left side | `p7_reach` (long ribbon at the back) | accessory drift |
| His sleeves are rolled | `p2_glasses` (long sleeve) | small, but it shows on a cut |
| Glasses are thin round wire | `p12_eye` (large flat lens) | his face changes shape |
| The line weight is one weight | `p4_eyes`, `p12_eye` (0.40x the sheet) | close-ups come back finer than the rest |

None of these fail `qc.py`. That is the point: `qc.py` gates the reel, `panel_audit.py` gates the
drawing, and the card is what stops the drift in the first place.

## Expression sheet

Pick by what the line is doing. A hook runs see -> drawn -> admire -> speak -> apart -> laugh -> reach
-> quiet -> ache -> walk, and the face should follow it.

`neutral_soft` · `soft_smile` · `longing` · `wide_eyed` · `averted_sad` · `laughing` · `tender_close` ·
`quiet_hurt` · `bashful` · `wistful` · `startled` · `resigned` · `no_face_detail`

The exact face clause for each is in `panel_lock.py` (`EXPRESSIONS`). One rule that is not in the
vocabulary: never let a shot declare no expression. A face with no declared expression is how a panel
comes back with a smile on the line about being apart.

## Pose library

Each pose fixes a framing, the side the figures occupy, and the sides that stay empty paper. A shot's
`text_zone` must fall on a hole side - `panel_lock.py check` fails the plan when it does not.

| Pose | Figures sit | Leaves empty | Internal change |
|---|---|---|---|
| `two_shot_profile` | left | right, top | her hair drifts, one blink |
| `two_shot_close` | right | left, bottom | hand tilts his glasses, near eye blinks |
| `look_up` | centre | left, right | hair lifts, mouth parts |
| `eyes_close` | top | bottom | one pair blinks, pupils shift |
| `apart_standing` | left | right, top | weight shifts, shadows move |
| `laugh_hand` | left | right | shoulders shake, hand drops |
| `reach_face` | right | left, bottom | fingers curl, eyes close two frames |
| `sit_wall` | centre | top, left, right | foot swings, head turns |
| `detail_charm` | right | left | the charm turns once |
| `walk_toward` | right | left | one step, hair lifts back |
| `walk_toward_wide` | left | right, top | one step, road dashes slide |
| `single_eye` | right | left, top | one blink, a strand slides |
| `road_apart` | centre | top, left, right | one step, horizon dead still |

Two rules the library enforces by structure: the hole side has to match the pose, and no two
neighbouring shots may use the same pose (traps.md #15 - two shots from one composition read as a
stutter).

## The hole contract

The words need a rectangle, not a vibe. For each line, `panel_lock.py hole_rect` computes the glyph box
from the hero and support words (the same box `check_zones.py` scores) and asks for it plus 2% of frame
of air. On a 1280x720 frame that is typically 250-550 px wide and 150-220 px tall.

What a panel has to satisfy before it ships:

| Check | Limit | Why |
|---|---|---|
| Ink under the text box | <= 0.28 | the words sit on paper, not on a shirt |
| Face boxes vs text box | <= 2% overlap, and >= 12 px clearance | "tight but inside the limit" still reads as words on a face |
| Clear margin around the box | >= 24 px on the sides facing the drawing | the line needs air, not a wall |
| Zone vs pose | zone side must be a hole side of the pose | a hole that is empty somewhere else is not a hole |

`examples/example-05` failed the last row: shot 4 (`p5_apart`) declared `tl` while the pair stands at
the lower left, so the line landed on the boy's head. `panel_audit.py` measured 0 px of clearance and a
0 px face gap where `br` offered 40 px. The fix is one word in the plan; the numbers before and after
are in the run log.

## Reading the drift score

`panel_audit.py` reports `drift`: the mean, over six features (line weight, ink share, paper share,
white-fill share, grey share, paper hue), of how far a panel sits from the set median, capped at 4
sigma. Under 1.5 the panel belongs to the set. Over 1.5 it does not.

It is a style fingerprint, not face recognition. It catches a panel drawn by a different pass - thinner
lines, grey fill, a pastel wash, a different paper - and it cannot catch a re-drawn eyebrow or a
slightly different jaw. For faces, the card and the sheet are the only real lock; this score is the
alarm that tells you to look.

## Escalation ladder

When a panel is off-lock, in order, cheapest first:

1. **Re-brief.** Attach the sheet, use the card verbatim, keep the pose and expression from the library.
   Most drift is a prompt that re-described the characters.
2. **Same pose, new seed.** Drift is often one bad sample, not a bad prompt.
3. **Pad the hole** (`tools/panel_pad.py`) when the drawing is right and only the air is short: it
   shrinks the panel a few percent, slides it away from the zone and fills the freed strip with the
   panel's own paper colour and grain. It refuses when the strip is not empty paper.
4. **Move the line** to a shot whose panel has the room. Cheaper than a redraw and honest to the format.
5. **Redraw** the panel with the hole composed in. This is the only fix when the hole is the wrong
   shape or the character is wrong.

## Image-to-video consistency clause

```
Animate this panel: <the pose's internal change>. Camera <move> <amount>%. Keep the drawing identical -
same lines, same line weight, same paper colour, same two faces, no morphing, no new characters, no
colour shift, no added detail. The composed negative space on the <side> stays still and empty.
```

The last sentence is the one people forget. If the model drifts the camera into the hole, the words
land on the art even though the panel was composed correctly.

## What this does not do

It does not draw. It does not verify identity - no embedding is compared, no face is recognised. It
does not clear rights, and it does not decide the song. Everything here is a gate and a brief; the
drawing still comes from a model or a person.
