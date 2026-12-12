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
# ASS numpad alignment: 1/2/3 bottom-left/centre/right, 4/5/6 middle, 7/8/9 top.
# Right-side zones MUST be 3/6/9 - centring them at x=92% pushes half the line off frame.
ZONES={
 "tc":(50,9,"an8"), "bc":(50,91,"an2"),
 "tl":(8,11,"an7"), "tr":(92,11,"an9"),
 "bl":(8,89,"an1"), "br":(92,89,"an3"),
 "ml":(8,47,"an4"), "mr":(92,47,"an6"),
}
RIGHT=("an9","an3","an6"); LEFT=("an7","an1","an4")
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

def shot_masks(plan_path):
    """Per shot: (start, end, subject_mask).

    subject_mask is 1 - paper, where paper is the saturated orange fill. Pale hair, white
    shirts, skin highlights and eye whites are all near-neutral, so they count as SUBJECT
    (something the words must not cover) even though they are as bright as paper.
    The panel is cropped to the framing assemble.py will show before scoring.
    """
    import numpy as np
    plan=json.load(open(plan_path)); base=os.path.dirname(os.path.abspath(plan_path))
    t=0.0; out=[]
    for s in plan["shots"]:
        img=s["image"]
        for cand in (img, os.path.join(base,img), os.path.join(base,"..",s["image"])):
            if os.path.exists(cand): img=cand; break
        subj=None
        if os.path.exists(img):
            im=Image.open(img).convert("RGB")
            eff=max(1.0+float(s.get("zoom",0.08)), 1.12 if s.get("move")=="drift" else 1.0)
            if eff>1.001:
                W0,H0=im.size; cw,ch=int(W0/eff),int(H0/eff)
                im=im.crop(((W0-cw)//2,(H0-ch)//2,(W0+cw)//2,(H0+ch)//2))
            im=im.resize((320,180))
            # Subject = LINE DENSITY, not colour. In this style the skin is left as bare paper, so a
            # face and the background are the same colour and no colour test can keep words off a face.
            # Hair strands, lashes and folds are dense edges; empty paper has almost none.
            g=np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32)/255.0
            gy=np.zeros_like(g); gx=np.zeros_like(g)
            gx[:,1:-1]=np.abs(g[:,2:]-g[:,:-2])*0.5
            gy[1:-1,:]=np.abs(g[2:,:]-g[:-2,:])*0.5
            mag=np.hypot(gx,gy)
            mag[:3,:]=0; mag[-3:,:]=0; mag[:,:3]=0; mag[:,-3:]=0   # panel border is not a subject
            m8=np.clip(mag*255*4,0,255).astype(np.uint8)
            mb=np.asarray(Image.fromarray(m8).filter(ImageFilter.GaussianBlur(2)), dtype=np.float32)/255.0
            ref=np.percentile(mb,95) or 1.0
            subj=np.clip(mb/(ref*0.6),0.0,1.0)
        out.append((t, t+s["dur"], subj, s.get("text_zone")))
        t+=s["dur"]
    return out

def _est(text,size):
    return len(text)*size*0.52

def _fit(text,size,avail):
    """Shrink until the estimated width fits between the anchor and the frame edge."""
    e=_est(text,size)
    return max(18,int(size*(avail/e))) if e>avail else size

def _rect(px,py,an,w,h,bw,bh):
    """Normalised box the words will actually occupy, for a given anchor."""
    x=px/100.0; y=py/100.0
    if an in RIGHT:    x0,x1=x-bw/w,x          # right-aligned: glyphs grow leftwards
    elif an in LEFT:   x0,x1=x,x+bw/w
    else:              x0,x1=x-bw/w/2,x+bw/w/2  # centred
    if an in ("an1","an2","an3"): y0,y1=y-bh/h,y
    else:                         y0,y1=y,y+bh/h
    return max(0.0,x0),min(1.0,x1),max(0.0,y0),min(1.0,y1)

def choose_anchor(subj,hero,rest,st,w,h):
    """Pick the anchor whose REAL text box covers the least subject.

    Scoring the text rectangle rather than a fixed grid cell is what stops a line being
    cleared into an empty cell while its glyphs still reach across a head.
    """
    best=None
    for name,(px,py,an) in ZONES.items():
        x=px/100.0*w
        avail=(x-16) if an in RIGHT else ((w-x-16) if an in LEFT else 2*min(x,w-x)-16)
        if avail<70: continue
        hs=_fit(hero,int(st["hero_size"]*min(1.0,10.0/max(4,len(hero)))),avail)
        rs=_fit(rest,int(st["rest_size"]*min(1.0,22.0/max(6,len(rest)))),avail) if rest else 0
        bw=max(_est(hero,hs), _est(rest,rs) if rest else 0.0)
        bh=hs+(rs+18 if rest else 0)
        x0,x1,y0,y1=_rect(px,py,an,w,h,bw,bh)
        H,W=subj.shape
        reg=subj[int(y0*H):max(int(y1*H),int(y0*H)+1), int(x0*W):max(int(x1*W),int(x0*W)+1)]
        frac=float(reg.mean()) if reg.size else 1.0
        if best is None or frac<best[5]: best=(px,py,an,hs,rs,frac)
    return best

def mask_at(masks,t):
    """-> (subject_mask, declared_text_zone) for the shot covering t."""
    for row in masks:
        if row[0]<=t<row[1]: return row[2], (row[3] if len(row)>3 else None)
    return None, None

def ts(t):
    h=int(t//3600); m=int(t%3600//60); s=t%60
    return f"{h:d}:{m:02d}:{s:05.2f}"
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("beatmap"); ap.add_argument("lyrics")
    ap.add_argument("--out",default="lyrics.ass"); ap.add_argument("--style",default="paper")
    ap.add_argument("--w",type=int,default=1280); ap.add_argument("--h",type=int,default=720)
    ap.add_argument("--seed",type=int,default=7)
    ap.add_argument("--fade-in",type=int,default=0,help="ms of fade-in on each line; 0 puts the word up with the voice")
    ap.add_argument("--zones-from",default="",help="plan.json: place each line in the emptiest region of its shot")
    a=ap.parse_args()
    st=STYLES[a.style]; random.seed(a.seed)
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
    masks=shot_masks(a.zones_from) if a.zones_from else None
    for i,l in enumerate(lines):
        hero=l["hero"].strip(); rest=l["rest"].strip()
        frac=0.0
        if l["zone"]:
            px,py,an=ZONES[l["zone"]]
        elif masks:
            subj,declared=mask_at(masks,l["start"])
            if declared in ZONES:
                # the panel was DRAWN with this area left empty - trust the composition
                px,py,an=ZONES[declared]
            else:
                got=choose_anchor(subj,hero,rest,st,a.w,a.h) if subj is not None else None
                if got: px,py,an,_,_,frac=got
                else:   px,py,an=POS[i%len(POS)]
        else:
            px,py,an=POS[i%len(POS)]
        x,y=int(a.w*px/100),int(a.h*py/100)
        rot=random.choice([0,0,0,-2,2,-3,3])
        # hard shots (words must cross art): halo the glyphs in paper colour so ink stays readable
        halo="\\bord6\\3c&H0060A8F0&" if frac>0.30 else ""
        style="Accent" if (i%3==2) else "Hero"
        avail=(x-16) if an in RIGHT else ((a.w-x-16) if an in LEFT else 2*min(x,a.w-x)-16)
        hsize=_fit(hero, int(st["hero_size"]*min(1.0, 10.0/max(4,len(hero)))), avail)
        rsize=_fit(rest, int(st["rest_size"]*min(1.0, 22.0/max(6,len(rest)))), avail) if rest else 0
        hx,hy=x,y; rx=x
        if an in ("an1","an2","an3"):
            # bottom anchors: the hero's bottom edge is y, so the rest line stacks above the hero's TOP
            ry=y-hsize-8
        else:
            ry=y+hsize+8
        ev.append(f"Dialogue: 1,{ts(l['start'])},{ts(l['end'])},{style},,0,0,0,,{{\\an{an[2:]}\\pos({hx},{hy})\\fad({a.fade_in},20)\\frz{rot}{halo}\\t(0,80,\\fscx100\\fscy100)\\t(0,0,\\fscx94\\fscy94)}}{hero}")
        if rest:
            ev.append(f"Dialogue: 1,{ts(l['start']+0.06)},{ts(l['end'])},Rest,,0,0,0,,{{\\an{an[2:]}\\pos({rx},{ry})\\fad({a.fade_in},20)\\frz{rot}{halo}}}{rest}")
    open(a.out,"w").write(head+"\n".join(ev)+"\n")
    print(f"{a.out}: {len(lines)} lines")
if __name__=="__main__": main()
