#!/usr/bin/env python3
"""Procedural manga overlays: speedlines, halftone, paper. usage: texture.py speedlines out.png [w h]"""
import sys, random, math
from PIL import Image, ImageDraw
def speedlines(path,w=1280,h=720,n=90,seed=3):
    random.seed(seed); im=Image.new("RGBA",(w,h),(0,0,0,0)); d=ImageDraw.Draw(im)
    cx,cy=w*random.uniform(0.4,0.6),h*random.uniform(0.35,0.5)
    for i in range(n):
        a=random.uniform(0,2*math.pi); r0=random.uniform(0.18,0.3)*w
        x0,y0=cx+math.cos(a)*r0,cy+math.sin(a)*r0
        x1,y1=cx+math.cos(a)*w*1.5,cy+math.sin(a)*w*1.5
        wd=random.choice([1,1,2,2,3])
        d.line([(x0,y0),(x1,y1)],fill=(26,21,18,random.randint(120,220)),width=wd)
    im.save(path); print(path)
def halftone(path,w=1280,h=720,step=8,seed=5):
    im=Image.new("RGBA",(w,h),(0,0,0,0)); d=ImageDraw.Draw(im)
    for y in range(0,h,step):
        for x in range(0,w,step):
            t=(x/w)
            r=max(0.6,(1-t)*2.2)
            d.ellipse([x-r,y-r,x+r,y+r],fill=(26,21,18,90))
    im.save(path); print(path)
if __name__=="__main__":
    k=sys.argv[1]; out=sys.argv[2]
    w=int(sys.argv[3]) if len(sys.argv)>3 else 1280; h=int(sys.argv[4]) if len(sys.argv)>4 else 720
    (speedlines if k=="speedlines" else halftone)(out,w,h)
