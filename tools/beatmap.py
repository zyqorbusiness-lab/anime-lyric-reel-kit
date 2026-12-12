#!/usr/bin/env python3
"""Song -> bpm, beat grid, energy per beat, suggested cut plan.
usage: beatmap.py hook.wav --out build/beatmap.json"""
import sys, json, wave, argparse
import numpy as np

def load(path):
    if path.endswith(".wav"):
        with wave.open(path) as w:
            sr=w.getframerate(); raw=w.readframes(w.getnframes())
            x=np.frombuffer(raw,dtype=np.int16).astype(np.float32)/32768.0
            if w.getnchannels()>1: x=x.reshape(-1,w.getnchannels()).mean(1)
            return x,sr
    raise SystemExit("convert to wav first: ffmpeg -i song.mp3 -ac 1 -ar 22050 hook.wav")

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("audio"); ap.add_argument("--out",default="beatmap.json")
    ap.add_argument("--bpm",type=float,default=0); a=ap.parse_args()
    x,sr=load(a.audio); dur=len(x)/sr
    hop=int(sr*0.01)
    env=np.array([np.sqrt(np.mean(x[i:i+hop]**2)) for i in range(0,len(x)-hop,hop)])
    env/= (env.max()+1e-9)
    onset=np.maximum(0,np.diff(env)); onset-=onset.mean()
    ac=np.correlate(onset,onset,"full")[len(onset)-1:]
    bpm=a.bpm
    if not bpm:
        lo=int(100/(190/60)); hi=int(100/(55/60))
        seg=ac[lo:hi]; k=int(np.argmax(seg))+lo
        bpm=round(6000.0/k,1)
        if bpm<80: bpm*=2   # octave fix: this format sits 85-140
        if bpm>160: bpm/=2
    beat=60.0/bpm
    beats=[]
    t=0.0
    while t<dur:
        i=int(t*100); e=float(env[min(i,len(env)-1):min(i+int(beat*100),len(env))].mean())
        beats.append({"t":round(t,3),"energy":round(e,3)})
        t+=beat
    emax=max(b["energy"] for b in beats) or 1
    for b in beats: b["rel"]=round(b["energy"]/emax,2)
    # cut plan: every 2nd beat where rel >= 0.55, else every 4th
    cuts=[]; i=0
    while i<len(beats):
        cuts.append(beats[i]["t"])
        i += 2 if beats[i]["rel"]>=0.55 else 4
    out=dict(duration=round(dur,3),bpm=bpm,beat=round(beat,4),beats=beats,
             cut_plan=[round(c,3) for c in cuts], lufs_target=-14, true_peak=-1.0)
    json.dump(out,open(a.out,"w"),indent=1)
    print(f"{a.out}: {dur:.1f}s  bpm={bpm}  beats={len(beats)}  cuts={len(cuts)}")
if __name__=="__main__": main()
