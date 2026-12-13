#!/usr/bin/env python3
"""Assemble a 1080x1920 vertical reel. usage: assemble_vertical.py plan.json --out out/reel-v.mp4

The frame is composed, not cropped. A 16:9 panel is placed as a full-bleed band across the middle
of a paper stage, with the panel's own paper continued above and below it, so the two clean
shelves become the type area (see tools/vertical_format.py for the geometry and why). A panel drawn
natively tall (`layout: native`) fills the frame instead and the words go in its composed hole.

Per shot: paper stage (PIL) -> camera move inside the frame (ffmpeg zoompan) -> flash/halftone ->
concat -> grain, vignette, ASS, loudnorm. The camera move runs on the whole page, so the art band
breathes with the paper around it and the words stay where the caption file put them.
"""
import json, subprocess, argparse, os, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vertical_format as vf

INK = (26, 21, 18)          # #1A1512, style-bible.md ink
# The band edge is left bare by default. An ink rule at each edge reads as a divider across the
# frame, which is the letterbox look this layout is trying not to have; with the shelf tiled from
# the panel's own paper the seam is already invisible wherever the art's edge is paper. --rule and
# --shadow are still here for a panel whose art runs hard to its edge and needs a stated cut.
RULE = 0                    # px of ink rule at each band edge
SHADOW = 0                  # px of paper shadow under the band


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit("FAILED: " + " ".join(cmd[:8]) + "\n" + p.stderr[-1500:])
    return p


MOVES = {"drift": "z='min({zmax},1+{amt}*on/{frames})'",
         "in": "z='min({zmax},1+{amt}*on/{frames})'",
         "out": "z='max(1.0,{zmax}-{amt}*on/{frames})'",
         "pan_l": "z='1.06'",
         "none": "z='1.0'",
         "slam": "z='if(lt(on,4),1.0+{amt}*2.4*(4-on)/4,min({zmax},1.0+{amt}))'",
         "push": "z='min({zmax},1+{amt}*on/{frames})'"}


def paper_colour(im):
    """The panel's own paper, read off its border ring. Median, so a cloud or a shoulder on the
    edge does not tint the stage. The shelf has to match the art or the seam reads as a letterbox."""
    a = np.asarray(im.convert("RGB"), dtype=np.uint8)
    ring = np.concatenate([a[0, :], a[-1, :], a[:, 0], a[:, -1]])
    return tuple(int(v) for v in np.median(ring, axis=0))


def paper_patch(im, size=240):
    """The flattest 240 px patch of the panel's own paper, to texture the shelves with.

    A flat fill of the panel's median colour matches the band's tone to within 4/255 but not its
    TEXTURE: measured on a rendered frame, the shelf sits at a pixel sd of 2.2 and the band at 3.5,
    and the eye reads that as a tonal step along the seam. Tiling the panel's own paper into the
    shelves makes the stage one sheet.
    """
    a = np.asarray(im.convert("RGB"), dtype=np.float32)
    best, best_sd, best_ink = None, 1e9, 1.0
    step = max(1, size // 3)
    for y in range(0, max(1, a.shape[0] - size), step):
        for x in range(0, max(1, a.shape[1] - size), step):
            p = a[y:y + size, x:x + size]
            sd = float(p.reshape(-1, 3).std(axis=0).mean())
            # The patch has to be CLEAN paper, not just flat: it is TILED over the whole stage, so any ink in
            # it is repeated across the shelves. On p4_eyes - a close-up with hair across the frame - the
            # flattest patch still carried strands, and tiling it put them 35 px above the art band, where
            # the vertical render gate found them ("the paper above the band is not clean at y 532").
            ink = vf.edge_frac(Image.fromarray(p.astype(np.uint8)))
            if (ink > 0.002, sd) < (best_ink > 0.002, best_sd):
                best_sd, best, best_ink = sd, p, ink
    if best is None or best_ink > 0.002:
        # No clean patch: fall back to the panel's own paper colour. A flat shelf is a tonal step the eye can
        # see at 4/255; a shelf with someone's hair tiled into it is worse.
        return Image.new("RGB", (size, size), paper_colour(im))
    return Image.fromarray(best.astype(np.uint8))


def paper_field(patch):
    """Tile the patch over the frame, flipping tiles so the repeat does not read as a pattern."""
    pw = patch.width
    a = np.asarray(patch, dtype=np.int16)
    out = np.zeros((vf.H, vf.W, 3), dtype=np.int16)
    rng = np.random.default_rng(5)
    for y in range(0, vf.H, pw):
        for x in range(0, vf.W, pw):
            p = a[::-1, ::-1] if rng.random() < 0.5 else a
            h = min(pw, vf.H - y)
            w = min(pw, vf.W - x)
            out[y:y + h, x:x + w] = p[:h, :w]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def stage_band(shot, path, rule=None, shadow=None):
    """1080x1920 paper stage with the panel as a full-bleed band, every pixel of the art kept."""
    im = Image.open(path).convert("RGB")
    stage = paper_field(paper_patch(im))
    band = im.resize((vf.W, vf.BAND_H), Image.LANCZOS)
    stage.paste(band, (0, vf.BAND_Y0))
    rule = RULE if rule is None else rule
    shadow = SHADOW if shadow is None else shadow
    if rule or shadow:
        ov = Image.new("RGBA", stage.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        if rule:
            d.rectangle([0, vf.BAND_Y0, vf.W - 1, vf.BAND_Y0 + rule - 1], fill=INK + (150,))
            d.rectangle([0, vf.BAND_Y1 - rule, vf.W - 1, vf.BAND_Y1 - 1], fill=INK + (150,))
        for i in range(shadow):
            alpha = int(34 * (1 - i / shadow) ** 2)
            d.rectangle([0, vf.BAND_Y1 + i, vf.W - 1, vf.BAND_Y1 + i], fill=INK + (alpha,))
        stage = Image.alpha_composite(stage.convert("RGBA"), ov).convert("RGB")
    return stage


def stage_native(shot, path):
    """A natively drawn tall panel: cover-fit the frame, never letterboxed."""
    im = Image.open(path).convert("RGB")
    s = max(vf.W / im.width, vf.H / im.height)
    im = im.resize((max(vf.W, int(im.width * s + 0.5)), max(vf.H, int(im.height * s + 0.5))), Image.LANCZOS)
    return im.crop(((im.width - vf.W) // 2, (im.height - vf.H) // 2,
                    (im.width - vf.W) // 2 + vf.W, (im.height - vf.H) // 2 + vf.H))


def shot_clip(s, i, td, plan_path):
    w, h, fps = vf.W, vf.H, int(plan_path.get("fps", vf.FPS))
    frames = max(1, int(round(s["dur"] * fps)))
    zmax = 1.0 + float(s.get("zoom", 0.08))
    amt = zmax - 1.0
    mv = s.get("move", "drift")
    img = s["image"]
    if not os.path.exists(img):
        base = os.path.dirname(os.path.abspath(s.get("_plan", "plan.json")))
        for cand in (os.path.join(base, img), os.path.join(base, "..", img)):
            if os.path.exists(cand):
                img = cand
                break
    stage = stage_native(s, img) if s.get("layout") == "native" else stage_band(
        s, img, s.get("band_rule"), s.get("band_shadow"))
    stage_path = os.path.join(td["tmp"], f"s{i:02d}.png")
    stage.save(stage_path)
    if td.get("stages"):
        stage.save(os.path.join(td["stages"], f"stage{i:02d}.png"))

    if mv == "pan_l":
        z = "1.06"
        x = "(iw-iw/zoom)*(1-on/{f})".format(f=frames)
        y = "ih/2-(ih/zoom/2)"
    else:
        z = MOVES.get(mv, MOVES["in"]).format(zmax=zmax, amt=amt, frames=frames)
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    vf_chain = f"zoompan={z}:x='{x}':y='{y}':d=1:s={w}x{h}:fps={fps},setsar=1"
    if mv == "drift":
        vf_chain += (f",scale={int(w*1.12)}:{int(h*1.12)},"
                     f"rotate='0.006*sin(2*PI*t/3.4)':fillcolor=black@0,"
                     f"crop={w}:{h}:(iw-{w})/2+2*sin(t*1.3):(ih-{h})/2+2*cos(t*1.1)")
    if s.get("entry") == "whip":
        side = s.get("whip_side", "right")
        vf_chain += (f",scale={int(w*1.12)}:{int(h*1.12)},"
                     f"crop={w}:{h}:x='(iw-{w})/2{'+' if side=='right' else '-'}"
                     f"if(lt(n,4),(iw-{w})/2*(4-n)/4,0)':y=(ih-{h})/2,scale={w}:{h}")
    if s.get("shake"):
        vf_chain += f",crop={w-8}:{h-8}:8+3*sin(n*1.7):8+3*cos(n*2.3),scale={w}:{h}"
    fx = s.get("fx", "")
    if "whip" in fx:
        vf_chain += (f",split[a][b];[b]tmix=frames=3:weights='1 2 4'[bl];"
                     f"[a][bl]blend=all_expr='if(lt(N,3),A*0.35+B*0.65,A)'")
    if "flash" in fx:
        vf_chain += ",drawbox=x=0:y=0:w=iw:h=ih:color=white@0.75:t=fill:enable='lt(n,3)'"
    if "halftone" in fx:
        vf_chain += ",noise=alls=8:allf=t+u"

    out = os.path.join(td["tmp"], f"c{i:02d}.mp4")
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(fps)]
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(fps), "-i", stage_path,
         "-t", f"{s['dur']:.3f}", "-vf", vf_chain] + enc + [out])
    if s.get("entry") == "smear":
        # a whip-pan is a smear: 3 frames panned hard with a horizontal blur, then the shot proper
        n = 3
        head = os.path.join(td["tmp"], f"h{i:02d}.mp4")
        tail = os.path.join(td["tmp"], f"t{i:02d}.mp4")
        side = s.get("whip_side", "right")
        sgn = "+" if side == "right" else "-"
        run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(fps), "-i", stage_path,
             "-frames:v", str(n), "-vf",
             f"scale={int(w*1.16)}:{int(h*1.16)},"
             f"crop={w}:{h}:x='(iw-{w})/2{sgn}(iw-{w})/2*(1-n/{n})':y=(ih-{h})/2,"
             f"avgblur=sizeX=40:sizeY=1,scale={w}:{h},setsar=1"] + enc + [head])
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{n/fps:.3f}", "-i", out] + enc + [tail])
        lst = os.path.join(td["tmp"], f"cat{i:02d}.txt")
        open(lst, "w").write(f"file '{head}'\nfile '{tail}'\n")
        run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", default="out/reel-v.mp4")
    ap.add_argument("--keep-stages", default="", help="directory to keep the paper stages in, for inspection")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    if (plan.get("w"), plan.get("h")) != (vf.W, vf.H):
        raise SystemExit(f"this assembler is 9:16 only: {vf.W}x{vf.H}, plan says "
                         f"{plan.get('w')}x{plan.get('h')} - run tools/plan_vertical.py first")
    td = dict(w=vf.W, h=vf.H, fps=int(plan.get("fps", vf.FPS)), tmp=tempfile.mkdtemp())
    if a.keep_stages:
        os.makedirs(a.keep_stages, exist_ok=True)
        td["stages"] = a.keep_stages
    clips = []
    for i, s in enumerate(plan["shots"]):
        s["_plan"] = a.plan
        clips.append(shot_clip(s, i, td, plan))
    lst = os.path.join(td["tmp"], "list.txt")
    open(lst, "w").write("".join(f"file '{c}'\n" for c in clips))
    joined = os.path.join(td["tmp"], "joined.mp4")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    grain = float(plan.get("grain", 0.05))
    vig = float(plan.get("vignette", 0.12))
    chain = []
    if plan.get("ass"):
        chain.append(f"ass={plan['ass']}:fontsdir={plan.get('fontsdir', 'assets/fonts')}")
    if grain > 0:
        chain.append(f"noise=alls={int(grain*100)}:allf=t")
    if vig > 0:
        chain.append(f"vignette=angle={vig}")
    chain.append("format=yuv420p")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", joined]
    if plan.get("audio"):
        cmd += ["-ss", str(plan.get("audio_start", 0)), "-i", plan["audio"]]
    cmd += ["-vf", ",".join(chain)]
    if plan.get("audio"):
        cmd += ["-af", "loudnorm=I=-14:TP=-1:LRA=11", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    # veryfast, not medium: a 1080x1920 grade with grain and vignette costs about 4x the wall clock
    # of the same grade at 720p, and this box renders on one core. crf 18 is the quality control
    # here, not the preset - the difference against medium on this material is under 1 dB SSIM
    # (measured, see references/vertical-format.md).
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-movflags", "+faststart", a.out]
    run(cmd)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
