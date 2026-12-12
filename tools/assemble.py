#!/usr/bin/env python3
"""Beat-synced assembly. usage: assemble.py plan.json --out out/reel.mp4"""
import json, subprocess, argparse, os, tempfile
import grade

def run(cmd):
    p=subprocess.run(cmd,capture_output=True,text=True)
    if p.returncode!=0: raise SystemExit("FAILED: "+" ".join(cmd[:8])+"\n"+p.stderr[-1500:])
    return p

MOVES={"drift":"z='min({zmax},1+{amt}*on/{frames})'",
       "in":"z='min({zmax},1+{amt}*on/{frames})'",
       "out":"z='max(1.0,{zmax}-{amt}*on/{frames})'",
       "pan_l":"z='1.06'",
       "none":"z='1.0'",
       # slam: land hard from a close crop and settle in 4 frames - manga impact grammar
       "slam":"z='if(lt(on,4),1.0+{amt}*2.4*(4-on)/4,min({zmax},1.0+{amt}))'",
       # push: slow creep in that never stops, for held beats
       "push":"z='min({zmax},1+{amt}*on/{frames})'"}

def shot_clip(s,i,td):
    w,h,fps=td["w"],td["h"],td["fps"]
    # Frames, not seconds. Rounding each shot's length to whole frames on its own let the video drift from
    # the plan by up to half a frame per shot - 0.3s over a 22-shot reel - so a gate probing the plan's own
    # time could land on a cut. The caller hands in the frame count computed from cumulative boundaries, so
    # frame N of the video is the frame the plan says it is.
    frames=int(s.get("_frames") or max(1,int(round(s["dur"]*fps))))
    dur_exact=frames/float(fps)
    zmax=1.0+float(s.get("zoom",0.08)); amt=zmax-1.0
    mv=s.get("move","in")
    if mv=="pan_l":
        z="1.06"; x="(iw-iw/zoom)*(1-on/{f})".format(f=frames); y="ih/2-(ih/zoom/2)"
    else:
        z=MOVES.get(mv,MOVES["in"]).format(zmax=zmax,amt=amt,frames=frames)
        x="iw/2-(iw/zoom/2)"; y="ih/2-(ih/zoom/2)"
    vf=(f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},"
        f"zoompan={z}:x='{x}':y='{y}':d=1:s={w}x{h}:fps={fps},setsar=1")
    if mv=="drift":
        vf+=(f",scale={int(w*1.12)}:{int(h*1.12)},rotate='0.006*sin(2*PI*t/3.4)':fillcolor=black@0,"
             f"crop={w}:{h}:(iw-{w})/2+2*sin(t*1.3):(ih-{h})/2+2*cos(t*1.1)")
    if s.get("entry")=="whip":
        # whip-in: the frame slides in from the side over 4 frames, so a cut reads as a pan
        side=s.get("whip_side","right")
        vf+=(f",scale={int(w*1.12)}:{int(h*1.12)},"
             f"crop={w}:{h}:x='(iw-{w})/2{'+' if side=='right' else '-'}if(lt(n,4),(iw-{w})/2*(4-n)/4,0)':y=(ih-{h})/2,"
             f"scale={w}:{h}")
    if s.get("shake"): vf+=f",crop={w-8}:{h-8}:8+3*sin(n*1.7):8+3*cos(n*2.3),scale={w}:{h}"
    fx=s.get("fx","")
    if "whip" in fx:
        # horizontal smear on the first 3 frames of the shot
        vf+=f",split[a][b];[b]tmix=frames=3:weights='1 2 4'[bl];[a][bl]blend=all_expr='if(lt(N,3),A*0.35+B*0.65,A)'"
    if "flash" in fx:
        vf+=",drawbox=x=0:y=0:w=iw:h=ih:color=white@0.75:t=fill:enable='lt(n,3)'"
    if "halftone" in fx:
        vf+=f",noise=alls=8:allf=t+u"
    out=os.path.join(td["tmp"],f"c{i:02d}.mp4")
    enc=["-c:v","libx264","-preset","veryfast","-crf","17","-pix_fmt","yuv420p","-r",str(fps)]
    run(["ffmpeg","-v","error","-y","-loop","1","-framerate",str(fps),"-i",s["image"],
         "-t",f"{dur_exact:.6f}","-vf",vf]+enc+[out])
    if s.get("entry")=="smear":
        # A real whip-pan is a SMEAR, not a slide: 3 frames panned hard with a horizontal blur, then the
        # shot proper starts. boxblur has no timeline support, so the head is built as its own clip and
        # the untouched remainder is appended - same codec, so concat -c copy is exact.
        n=3
        head=os.path.join(td["tmp"],f"h{i:02d}.mp4"); tail=os.path.join(td["tmp"],f"t{i:02d}.mp4")
        side=s.get("whip_side","right"); sgn="+" if side=="right" else "-"
        run(["ffmpeg","-v","error","-y","-loop","1","-framerate",str(fps),"-i",s["image"],
             "-frames:v",str(n),"-vf",
             f"scale={int(w*1.16)}:{int(h*1.16)},"
             f"crop={w}:{h}:x='(iw-{w})/2{sgn}(iw-{w})/2*(1-n/{n})':y=(ih-{h})/2,"
             f"avgblur=sizeX=40:sizeY=1,scale={w}:{h},setsar=1"]+enc+[head])
        run(["ffmpeg","-v","error","-y","-ss",f"{n/fps:.3f}","-i",out]+enc+[tail])
        lst=os.path.join(td["tmp"],f"cat{i:02d}.txt")
        open(lst,"w").write(f"file '{head}'\nfile '{tail}'\n")
        run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",lst,"-c","copy",out])
    return out

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("plan"); ap.add_argument("--out",default="out/reel.mp4")
    a=ap.parse_args(); plan=json.load(open(a.plan))
    td=dict(w=plan.get("w",1280),h=plan.get("h",720),fps=plan.get("fps",30),tmp=tempfile.mkdtemp())
    # Exact frame boundaries: shot i owns the frames between round(start_i*fps) and round(start_{i+1}*fps).
    fps=td["fps"]; t=0.0; bounds=[]
    for sh in plan["shots"]:
        bounds.append(int(round(t*fps))); t+=float(sh.get("dur") or 0.0)
    bounds.append(int(round(t*fps)))
    shots=[]
    for i,sh in enumerate(plan["shots"]):
        n=max(1,bounds[i+1]-bounds[i])
        shots.append(dict(sh, _frames=n, dur=n/float(fps)))
    clips=[shot_clip(s,i,td) for i,s in enumerate(shots)]
    lst=os.path.join(td["tmp"],"list.txt")
    open(lst,"w").write("".join(f"file '{c}'\n" for c in clips))
    joined=os.path.join(td["tmp"],"joined.mp4")
    run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",lst,"-c","copy",joined])
    os.makedirs(os.path.dirname(a.out) or ".",exist_ok=True)
    vf=[]
    if plan.get("ass"): vf.append(f"ass={plan['ass']}:fontsdir={plan.get('fontsdir','assets/fonts')}")
    # The look - paper/ink anchor, vignette, halation, grain - lives in tools/grade.py, which also
    # measures every one of those numbers on a finished reel (grade.py measure) and on a test chart
    # (grade.py probe). A plan opts out of the grade with "grade": false.
    vf += grade.look_chain(plan)
    vf.append("format=yuv420p")
    cmd=["ffmpeg","-v","error","-y","-i",joined]
    # lane/audio: the sound is cut, ducked, faded and mastered by audio_mix.py. When the plan carries
    # audio_master_file, that file is already the right length and already at the delivery target, so this
    # stage only ENCODES it. Otherwise the old single-pass path still works for a raw cut. Either way the
    # output is forced to 48 kHz: ffmpeg 8's loudnorm leaves the stream at 96 kHz and a 96 kHz AAC is a
    # delivery bug, not a quality win.
    mastered = plan.get("audio_master_file")
    asrc = mastered or plan.get("audio")
    if asrc:
        cmd += (["-i", asrc] if mastered else ["-ss", str(plan.get("audio_start", 0)), "-i", asrc])
    cmd+=["-vf",",".join(vf)]
    if asrc:
        if mastered:
            cmd += ["-af", "aresample=48000", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
                    "-shortest"]
        else:
            cmd += ["-af", "loudnorm=I=-14:TP=-1:LRA=11,aresample=48000", "-c:a", "aac", "-b:a", "320k",
                    "-ar", "48000", "-ac", "2", "-shortest"]
    cmd+=["-c:v","libx264","-preset","medium","-crf","18","-movflags","+faststart",a.out]
    run(cmd)
    print("wrote",a.out)

if __name__=="__main__": main()
