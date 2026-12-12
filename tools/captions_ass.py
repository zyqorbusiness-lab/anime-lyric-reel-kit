#!/usr/bin/env python3
"""lyric lines -> styled ASS. usage: captions_ass.py beatmap.json lyrics.txt --out lyrics.ass [--style paper|night] [--w 1280 --h 720]"""
import sys, json, argparse, random
STYLES={
 "paper":dict(hero_font="Playfair Display",rest_font="Cormorant Garamond",hero_size=112,rest_size=52,
              ink="&H00141D2A&",accent="&H002A34B5&",shadow="&H80000000&"),
 "night":dict(hero_font="Playfair Display",rest_font="Cormorant Garamond",hero_size=112,rest_size=52,
              ink="&H00F0F0F0&",accent="&H002A34B5&",shadow="&H80000000&"),
}
POS=[(7,72,"an1"),(9,18,"an7"),(62,10,"an7"),(8,40,"an4"),(5,78,"an1")]
def ts(t):
    h=int(t//3600); m=int(t%3600//60); s=t%60
    return f"{h:d}:{m:02d}:{s:05.2f}"
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("beatmap"); ap.add_argument("lyrics")
    ap.add_argument("--out",default="lyrics.ass"); ap.add_argument("--style",default="paper")
    ap.add_argument("--w",type=int,default=1280); ap.add_argument("--h",type=int,default=720)
    ap.add_argument("--seed",type=int,default=7); a=ap.parse_args()
    st=STYLES[a.style]; random.seed(a.seed)
    lines=[]
    for ln in open(a.lyrics):
        ln=ln.strip()
        if not ln or ln.startswith("#"): continue
        p=ln.split("|")
        if len(p)<4: raise SystemExit("bad line: "+ln)
        lines.append(dict(start=float(p[0]),end=float(p[1]),hero=p[2],rest=p[3]))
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
        x,y,an=POS[i%len(POS)]
        rot=random.choice([0,0,0,-3,3,-5,5])
        accent = (i%3==2)
        style="Accent" if accent else "Hero"
        # hero word: pop in 80ms, hold
        hero=l["hero"].strip()
        rest=l["rest"].strip()
        hx,hy=x,y
        rx,ry=x,y+ (st["hero_size"]+8 if an=="an1" else -(st["rest_size"]+10))
        if an=="an1": hy=y+st["rest_size"]+14; ry=y
        ev.append(f"Dialogue: 1,{ts(l['start'])},{ts(l['end'])},{style},,0,0,0,,{{\\an{an[2:]}\\pos({hx},{hy})\\fad(40,20)\\frz{rot}\\t(0,80,\\fscx100\\fscy100)\\t(0,0,\\fscx94\\fscy94)}}{hero}")
        if rest:
            ev.append(f"Dialogue: 1,{ts(l['start']+0.06)},{ts(l['end'])},Rest,,0,0,0,,{{\\an{an[2:]}\\pos({rx},{ry})\\fad(60,20)\\frz{rot}}}{rest}")
    open(a.out,"w").write(head+"\n".join(ev)+"\n")
    print(f"{a.out}: {len(lines)} lines")
if __name__=="__main__": main()
