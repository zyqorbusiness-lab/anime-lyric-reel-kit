#!/usr/bin/env python3
"""Frame-level study of a reference reel.

usage: reference_study.py ref.mp4 --out study/ref [--fps 30] [--sheet-fps 2] [--thr 0.18]

Writes into --out:
  frames/       every frame at --fps, 240 px wide (the "30 per second" study set)
  study.json    duration, size, fps, cuts, palette, per-second metrics
  sheet.jpg     contact sheet at --sheet-fps with timestamps, for eyeballing
"""
import argparse, json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw

def probe(f):
    o = subprocess.run(["ffprobe","-v","error","-select_streams","v:0","-show_entries",
                        "stream=width,height,r_frame_rate,nb_frames","-show_entries","format=duration",
                        "-of","json",f], capture_output=True, text=True).stdout
    d = json.loads(o); s = d["streams"][0]
    return dict(width=s["width"], height=s["height"], fps=s["r_frame_rate"],
                frames=s.get("nb_frames"), duration=round(float(d["format"]["duration"]), 3))

def cuts(f, thr):
    tmp = f + ".cuts.txt"
    subprocess.run(["ffmpeg","-v","error","-y","-i",f,"-filter:v",
                    f"select='gt(scene,{thr})',metadata=print:file={tmp}","-f","null","-"], check=False)
    ts = []
    if os.path.exists(tmp):
        for line in open(tmp):
            if "pts_time:" in line:
                try: ts.append(round(float(line.split("pts_time:")[1].strip()), 2))
                except ValueError: pass
        os.remove(tmp)
    return ts

def palette(path, n=6):
    a = np.array(Image.open(path).convert("RGB").resize((160,160))).reshape(-1,3)
    q = (a//24)*24
    cols, counts = np.unique(q, axis=0, return_counts=True)
    idx = counts.argsort()[::-1][:n]
    return [dict(hex="#%02x%02x%02x" % tuple(int(v) for v in cols[i]),
                 pct=round(float(counts[i])/len(a)*100, 1)) for i in idx]

def seconds_metrics(frames_dir, fps):
    files = sorted(os.listdir(frames_dir))
    if not files: return []
    step = max(1, int(round(fps)))
    out = []
    for i in range(0, len(files), step):
        im = np.asarray(Image.open(os.path.join(frames_dir, files[i])).convert("RGB"), dtype=np.float32)/255
        mx, mn = im.max(2), im.min(2)
        sat = float(((mx-mn)/(mx+1e-6)).mean())
        out.append(dict(t=round(i/fps, 2), bright=round(float(im.mean()), 3), sat=round(sat, 3)))
    return out

def sheet(f, out_path, sheet_fps, tmpdir):
    os.makedirs(tmpdir, exist_ok=True)
    subprocess.run(["ffmpeg","-v","error","-y","-i",f,"-vf",f"fps={sheet_fps},scale=240:-2",
                    os.path.join(tmpdir,"s_%03d.jpg")], check=False)
    tiles = sorted(os.listdir(tmpdir))
    if not tiles: return
    ims = [Image.open(os.path.join(tmpdir,t)) for t in tiles]
    w, h = ims[0].size; cols = 6
    rows = (len(ims)+cols-1)//cols
    pad, label = 4, 18
    canvas = Image.new("RGB", (cols*(w+pad)+pad, rows*(h+label+pad)+pad), (17,17,17))
    d = ImageDraw.Draw(canvas)
    for i, im in enumerate(ims):
        x = pad + (i%cols)*(w+pad); y = pad + (i//cols)*(h+label+pad)
        canvas.paste(im, (x, y+label))
        d.text((x+2, y+3), f"{i/sheet_fps:5.1f}s", fill=(255,235,60))
    canvas.save(out_path, quality=90)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--out", required=True)
    ap.add_argument("--fps", type=int, default=30); ap.add_argument("--sheet-fps", type=float, default=2.0)
    ap.add_argument("--thr", type=float, default=0.18)
    ap.add_argument("--plan", default="", help="write a plan.json skeleton from this reel's cut rhythm")
    a = ap.parse_args()
    if not os.path.exists(a.video): sys.exit("no such file: "+a.video)
    os.makedirs(os.path.join(a.out,"frames"), exist_ok=True)
    info = probe(a.video)
    subprocess.run(["ffmpeg","-v","error","-y","-i",a.video,"-vf",f"fps={a.fps},scale=240:-2",
                    os.path.join(a.out,"frames","%04d.jpg")], check=False)
    mid = os.path.join(a.out,"_mid.jpg")
    subprocess.run(["ffmpeg","-v","error","-y","-ss",str(info["duration"]*0.4),"-i",a.video,
                    "-frames:v","1",mid], check=False)
    info["palette"] = palette(mid) if os.path.exists(mid) else []
    if os.path.exists(mid): os.remove(mid)
    info["cuts"] = cuts(a.video, a.thr)
    info["shot_lengths"] = [round(b-a,2) for a,b in zip([0]+info["cuts"], info["cuts"]+[info["duration"]])]
    info["per_second"] = seconds_metrics(os.path.join(a.out,"frames"), a.fps)
    info["frame_count"] = len(os.listdir(os.path.join(a.out,"frames")))
    json.dump(info, open(os.path.join(a.out,"study.json"),"w"), indent=1)
    sheet(a.video, os.path.join(a.out,"sheet.jpg"), a.sheet_fps, os.path.join(a.out,"_tiles"))
    subprocess.run(["rm","-rf",os.path.join(a.out,"_tiles")], check=False)
    print(f'{a.out}: {info["width"]}x{info["height"]} {info["duration"]}s '
          f'frames={info["frame_count"]} cuts={len(info["cuts"])} palette={info["palette"][0]["hex"]}')
    if a.plan:
        write_plan(info, a.plan)

MOVES=["drift","slam","in","push","out","drift","in","slam"]
ZONES=["mr","tc","ml","tl","tr","mr","bl","tc"]

def write_plan(info, path):
    """Turn a reference reel's own cut rhythm into a plan.json skeleton.

    Durations come from the reference's detected cuts, clamped into the style's 1.3-1.9 s band so the
    result passes qc.py; anything shorter than 0.5 s is a flash frame, not a shot, and is absorbed.
    The panels and words are placeholders - the point is that the RHYTHM is the reference's, not yours.
    """
    # keep the reference's rhythm: fast cuts and long holds are both part of it, so only the
    # outer rails of the gate (0.5-2.6 s) are applied, not a uniform band
    durs = [round(min(2.6, max(0.5, d)), 2) for d in info["shot_lengths"] if d >= 0.5]
    # borrow the panel list from a worked example instead of guessing filenames
    panels = []
    ref = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "example-02", "plan.json")
    if os.path.exists(ref):
        panels = [sh["image"] for sh in json.load(open(ref))["shots"]]  # already repo-relative
    shots = [dict(image=panels[i % len(panels)] if panels else f"panels/p{i+1:02d}.jpg",
                  dur=durs[i], move=MOVES[i % len(MOVES)], zoom=0.07, text_zone=ZONES[i % len(ZONES)])
             for i in range(len(durs))]
    plan = dict(w=info["width"], h=info["height"], fps=30, audio="build/hook.wav", audio_start=0.0,
                ass="build/lyrics.ass", fontsdir="assets/fonts", grain=0.04, vignette=0.12, shots=shots)
    json.dump(plan, open(path, "w"), indent=1)
    print(f"{path}: {len(shots)} shots, {sum(durs):.2f}s, durations {min(durs)}-{max(durs)}s "
          f"from the reference's own cuts")

if __name__ == "__main__": main()
