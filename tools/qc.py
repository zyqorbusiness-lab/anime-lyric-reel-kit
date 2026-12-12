#!/usr/bin/env python3
"""Gate a finished reel. usage: qc.py reel.mp4 --plan plan.json"""
import json, subprocess, argparse, sys
def probe(f):
    o=subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",f],capture_output=True,text=True).stdout
    return json.loads(o)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("video"); ap.add_argument("--plan"); a=ap.parse_args()
    fails=[]; notes=[]
    d=probe(a.video); v=[s for s in d["streams"] if s["codec_type"]=="video"][0]
    dur=float(d["format"]["duration"]); w,h=v["width"],v["height"]
    if not (10<=dur<=21): fails.append(f"duration {dur:.2f}s outside 10-21s")
    notes.append(f"{w}x{h} {v.get('avg_frame_rate')} {dur:.2f}s")
    if a.plan:
        plan=json.load(open(a.plan))
        for i,s in enumerate(plan["shots"]):
            # Measured across 120 cut intervals in 14 references: median 1.33 s, 47% under 1.3 s, and
            # holds up to 6.7 s. A single narrow band would reject a faithful copy, so gate the shape:
            # every shot inside 0.5-2.6 s and the MEDIAN inside 1.1-1.9 s.
            if not (0.5<=s["dur"]<=2.6): fails.append(f"shot {i} dur {s['dur']}s outside 0.5-2.6s")
            if not s.get("image"): fails.append(f"shot {i} has no image")
        durs=sorted(sh["dur"] for sh in plan["shots"])
        if durs:
            med=durs[len(durs)//2]
            notes.append(f"shot median {med}s over {len(durs)} shots")
            if not (1.1<=med<=1.9): fails.append(f"median shot {med}s outside 1.1-1.9s")
        if plan.get("ass") and not any("text" in s for s in plan["shots"]):
            notes.append("text is a global ASS track (ok)")
    # black frame detection
    o=subprocess.run(["ffmpeg","-v","error","-i",a.video,"-vf","blackdetect=d=0.15:pix_th=0.10","-f","null","-"],capture_output=True,text=True).stderr
    blacks=[l for l in o.splitlines() if "black_start" in l]
    if blacks: fails.append(f"black frames: {len(blacks)}")
    # loudness
    # loudnorm prints its JSON at info level; with -v error the summary never appears and the
    # loudness gate silently passed everything. -nostats keeps the output parseable.
    o=subprocess.run(["ffmpeg","-hide_banner","-nostats","-i",a.video,"-af","loudnorm=print_format=json","-f","null","-"],capture_output=True,text=True).stderr
    try:
        j=json.loads(o[o.rindex("{"):o.rindex("}")+1])
        lufs=float(j["input_i"]); tp=float(j["input_tp"])
        notes.append(f"lufs={lufs} tp={tp}")
        if lufs< -17 or lufs> -11: fails.append(f"loudness {lufs} LUFS outside -17..-11")
        if tp> -0.5: fails.append(f"true peak {tp} dBTP too hot")
    except Exception:
        o=subprocess.run(["ffmpeg","-hide_banner","-nostats","-i",a.video,"-af","ebur128=framelog=quiet","-f","null","-"],capture_output=True,text=True).stderr
        lufs=None
        for ln in o.splitlines():
            t=ln.split()
            if len(t)==2 and t[0]=="I:": lufs=float(t[1])
        if lufs is None:
            notes.append("loudness unreadable - GATE DOES NOT COVER AUDIO")
            fails.append("loudness could not be measured")
        else:
            notes.append(f"lufs={lufs} (ebur128)")
            if lufs< -17 or lufs> -11: fails.append(f"loudness {lufs} LUFS outside -17..-11")
    print("\n".join(notes))
    if fails:
        print("GATE: FAIL"); [print(" -",f) for f in fails]; sys.exit(1)
    print("GATE: PASS")
if __name__=="__main__": main()
