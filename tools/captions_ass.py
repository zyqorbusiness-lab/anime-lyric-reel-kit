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
GRID_X=[0.04,0.27,0.50,0.73]; GRID_Y=[0.05,0.38,0.71]; GW,GH=0.22,0.19

def _grid_boxes():
    boxes=[]
    for gy in GRID_Y:
        for gx in GRID_X:
            an="an7" if gx<0.4 else ("an8" if gx>0.55 else "an8")
            boxes.append(((gx,gy,an),(gx,gy,GW,GH)))
    return boxes

def auto_zones(plan_path):
    """Pick the emptiest paper region per shot: 12-box grid scored by edge density."""
    plan=json.load(open(plan_path)); base=os.path.dirname(os.path.abspath(plan_path))
    t=0.0; out=[]
    for s in plan["shots"]:
        img=s["image"]
        if not os.path.isabs(img) and not os.path.exists(img):
            img=os.path.join(base,img)
        if not os.path.exists(img):
            img=os.path.join(base,"..",s["image"])
        best=((50,9,"an8"),1e9)
        if os.path.exists(img):
            im=Image.open(img).convert("L").filter(ImageFilter.FIND_EDGES)
            W,H=im.size
            for pos,(fx,fy,fw,fh) in _grid_boxes():
                box=(int(fx*W),int(fy*H),int((fx+fw)*W),int((fy+fh)*H))
                d=sum(im.crop(box).getdata())/((box[2]-box[0])*(box[3]-box[1]))
                if d<best[1]: best=(pos,d)
        out.append((t, t+s["dur"], best[0]))
        t+=s["dur"]
    return out

def zone_at(zones, t):
    for a,b,z in zones:
        if a<=t<b: return z
    return None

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
        auto=zone_at(zones,l["start"]) if zones else None
        if l["zone"]:
            px,py,an=ZONES[l["zone"]]
        elif auto:
            px,py,an=auto
        else:
            px,py,an=POS[i%len(POS)]
        x,y=int(a.w*px/100),int(a.h*py/100)
        rot=random.choice([0,0,0,-3,3,-5,5])
        accent = (i%3==2)
        style="Accent" if accent else "Hero"
        # hero word: pop in 80ms, hold
        hero=l["hero"].strip()
        rest=l["rest"].strip()
        hsize=int(st["hero_size"]*min(1.0, 11.0/max(4,len(hero))))
        rsize=int(st["rest_size"]*min(1.0, 26.0/max(6,len(rest))))
        hx,hy=x,y
        rx,ry=x,y+ (st["rest_size"]+14 if an=="an1" else st["hero_size"]+6)
        if an=="an1": hy=y+st["rest_size"]+14; ry=y
        elif an=="an7": hy=y; ry=y+st["hero_size"]+6
        ev.append(f"Dialogue: 1,{ts(l['start'])},{ts(l['end'])},{style},,0,0,0,,{{\\an{an[2:]}\\pos({hx},{hy})\\fad(40,20)\\frz{rot}\\t(0,80,\\fscx100\\fscy100)\\t(0,0,\\fscx94\\fscy94)}}{hero}")
        if rest:
            ev.append(f"Dialogue: 1,{ts(l['start']+0.06)},{ts(l['end'])},Rest,,0,0,0,,{{\\an{an[2:]}\\pos({rx},{ry})\\fad(60,20)\\frz{rot}}}{rest}")
    open(a.out,"w").write(head+"\n".join(ev)+"\n")
    print(f"{a.out}: {len(lines)} lines")
if __name__=="__main__": main()
