#!/usr/bin/env python3
"""lyric lines -> styled ASS. usage: captions_ass.py beatmap.json lyrics.txt --out lyrics.ass [--style paper|night] [--w 1280 --h 720]"""
import sys, json, argparse, random, os
from PIL import Image, ImageFilter
STYLES={
 "paper":dict(hero_font="Playfair Display",rest_font="Cormorant Garamond",hero_size=128,rest_size=54,
              ink="&H00141D2A&",accent="&H002A34B5&",shadow="&H80000000&"),
 "night":dict(hero_font="Playfair Display",rest_font="Cormorant Garamond",hero_size=128,rest_size=54,
              ink="&H00F0F0F0&",accent="&H002A34B5&",shadow="&H80000000&"),
}
# safe-area zones: name -> (x%, y%, alignment). Never within 6% of an edge.
ZONES={
 "tc":(50,9,"an8"), "bc":(50,91,"an2"),
 "tl":(8,11,"an7"), "tr":(92,11,"an8"),
 "bl":(8,89,"an1"), "br":(92,89,"an2"),
 "ml":(8,47,"an4"), "mr":(92,47,"an6"),
}
POS=list(ZONES.values())  # fallback cycle when a line names no zone
GRID_X=[0.05,0.27,0.49,0.71]; GRID_Y=[0.05,0.36,0.67]; GW,GH=0.24,0.22

def _grid_boxes():
    """Candidate text boxes: 4x3 grid, anchors clamped inside an 8% safe margin."""
    boxes=[]
    for gy in GRID_Y:
        for gx in GRID_X:
            if gx<0.4:
                an="an7"; ax=gx
            elif gx>0.6:
                an="an8"; ax=min(0.88, gx+GW)
            else:
                an="an8"; ax=min(0.88, gx+GW/2)
            boxes.append(((round(ax*100,1), round(gy*100,1), an), (gx,gy,GW,GH)))
    return boxes

def auto_zones(plan_path):
    """Pick the calmest PAPER region per shot, and report how calm it is.

    Two masks on a 320x180 downscale:
      paper - orange paper fill (r high, r-b large) that lyric ink can sit on legibly;
      ink   - dark line art (hair, tie, clothing) that ink text disappears into.
    Score = paper share minus ink share. A white eye sclera is neither, so close-ups
    stop scoring as "empty" the way a pure luminance check made them.
    """
    plan=json.load(open(plan_path)); base=os.path.dirname(os.path.abspath(plan_path))
    t=0.0; out=[]; prev=None
    for s in plan["shots"]:
        img=s["image"]
        for cand in (img, os.path.join(base,img), os.path.join(base,"..",s["image"])):
            if os.path.exists(cand): img=cand; break
        best=((50,9,"an8"),-1e9); scored=[]
        if os.path.exists(img):
            im=Image.open(img).convert("RGB")
            # score the FRAMING the video actually shows: assemble zooms/pushes in, so a
            # zone that is empty paper in the panel can be under a head after the crop.
            eff=max(1.0+float(s.get("zoom",0.08)), 1.12 if s.get("move")=="drift" else 1.0)
            if eff>1.001:
                W0,H0=im.size; cw,ch=int(W0/eff),int(H0/eff)
                im=im.crop(((W0-cw)//2,(H0-ch)//2,(W0+cw)//2,(H0+ch)//2))
            im=im.resize((320,180))
            import numpy as np
            a=np.asarray(im, dtype=np.float32)
            r,g,b=a[...,0],a[...,1],a[...,2]
            lum=(0.299*r+0.587*g+0.114*b)/255.0
            mx=a.max(axis=2); mn=a.min(axis=2); sat=np.where(mx>0,(mx-mn)/np.maximum(mx,1),0)
            # paper is the only SATURATED orange in this style; pale hair, white shirts and
            # skin highlights are near-neutral, so saturation separates them where value cannot.
            paper=((sat>0.35)&(mx>110)&((r-b)>40)).astype(np.float32)
            ink=(lum<0.45).astype(np.float32)
            score=paper-1.1*ink
            H,W=score.shape
            for pos,(fx,fy,fw,fh) in _grid_boxes():
                box=score[int(fy*H):int((fy+fh)*H), int(fx*W):int((fx+fw)*W)]
                if box.size==0: continue
                d=float(box.mean())
                scored.append((pos,d))
                if d>best[1]: best=(pos,d)
        # variety: back-to-back shots in the same corner read as a template, so a
        # near-tie goes to a different vertical band than the previous shot used
        if scored and prev is not None:
            alt=[(p_,d_-0.10*(p_[1]==prev)) for p_,d_ in scored]
            alt.sort(key=lambda r:-r[1])
            if alt[0][1]>best[1]: best=(alt[0][0],alt[0][1])
            prev=best[0][1]
        out.append((t, t+s["dur"], best[0], best[1]))
        t+=s["dur"]
    return out

def zone_at(zones, t):
    """-> (pos, calm) for the shot covering t, or (None, None)."""
    for row in zones:
        a,b,z = row[0], row[1], row[2]
        calm = row[3] if len(row)>3 else 1.0
        if a<=t<b: return z, calm
    return None, None

def ts(t):
    h=int(t//3600); m=int(t%3600//60); s=t%60
    return f"{h:d}:{m:02d}:{s:05.2f}"
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("beatmap"); ap.add_argument("lyrics")
    ap.add_argument("--out",default="lyrics.ass"); ap.add_argument("--style",default="paper")
    ap.add_argument("--w",type=int,default=1280); ap.add_argument("--h",type=int,default=720)
    ap.add_argument("--seed",type=int,default=7)
    ap.add_argument("--zones-from",default="",help="plan.json: place each line in the emptiest region of its shot")
    a=ap.parse_args()
    st=STYLES[a.style]; random.seed(a.seed)
    zones=auto_zones(a.zones_from) if a.zones_from else None
    lines=[]
    for ln in open(a.lyrics):
        ln=ln.strip()
        if not ln or ln.startswith("#"): continue
        p=[x.strip() for x in ln.split("|")]
        if len(p)<4: raise SystemExit("bad line: "+ln)
        lines.append(dict(start=float(p[0]),end=float(p[1]),hero=p[2],rest=p[3],
                          zone=p[4] if len(p)>4 and p[4] in ZONES else None))
    head=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {a.w}
PlayResY: {a.h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hero,{st['hero_font']},{st['hero_size']},{st['ink']},&H000000FF&,{st['ink']},{st['shadow']},-1,0,0,0,100,100,2,0,1,0,2,5,20,20,20,1
Style: Rest,{st['rest_font']},{st['rest_size']},{st['ink']},&H000000FF&,{st['ink']},{st['shadow']},-1,0,0,0,100,100,3,0,1,0,1,5,20,20,20,1
Style: Accent,{st['hero_font']},{st['hero_size']},{st['accent']},&H000000FF&,{st['accent']},{st['shadow']},-1,0,0,0,100,100,2,0,1,0,2,5,20,20,20,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev=[]
    for i,l in enumerate(lines):
        auto,calm=(zone_at(zones,l["start"]) if zones else (None,None))
        if l["zone"]:
            px,py,an=ZONES[l["zone"]]
        elif auto:
            px,py,an=auto
        else:
            px,py,an=POS[i%len(POS)]
        x,y=int(a.w*px/100),int(a.h*py/100)
        rot=random.choice([0,0,0,-2,2,-3,3])
        # hard shots (no calm paper anywhere): halo the glyphs in paper colour so ink stays readable
        halo="\\bord6\\3c&H0060A8F0&" if (calm is not None and calm<0.22) else ""
        accent = (i%3==2)
        style="Accent" if accent else "Hero"
        # hero word: pop in 80ms, hold
        hero=l["hero"].strip()
        rest=l["rest"].strip()
        def fit(text, size, ax, an):
            """Shrink until the estimated text width fits between the anchor and the frame edge."""
            est = len(text)*size*0.52
            avail = (ax-14) if an=="an8" else (a.w-ax-14)
            return max(18, int(size*(avail/est))) if est>avail else size
        hsize=fit(hero, int(st["hero_size"]*min(1.0, 10.0/max(4,len(hero)))), x, an)
        rsize=fit(rest, int(st["rest_size"]*min(1.0, 22.0/max(6,len(rest)))), x, an) if rest else 0
        hx,hy=x,y
        rx,ry=x,y+ (st["rest_size"]+14 if an=="an1" else st["hero_size"]+6)
        if an=="an1": hy=y+st["rest_size"]+14; ry=y
        elif an=="an7": hy=y; ry=y+st["hero_size"]+6
        ev.append(f"Dialogue: 1,{ts(l['start'])},{ts(l['end'])},{style},,0,0,0,,{{\\an{an[2:]}\\pos({hx},{hy})\\fad(40,20)\\frz{rot}{halo}\\t(0,80,\\fscx100\\fscy100)\\t(0,0,\\fscx94\\fscy94)}}{hero}")
        if rest:
            ev.append(f"Dialogue: 1,{ts(l['start']+0.06)},{ts(l['end'])},Rest,,0,0,0,,{{\\an{an[2:]}\\pos({rx},{ry})\\fad(60,20)\\frz{rot}{halo}}}{rest}")
    open(a.out,"w").write(head+"\n".join(ev)+"\n")
    print(f"{a.out}: {len(lines)} lines")
if __name__=="__main__": main()
