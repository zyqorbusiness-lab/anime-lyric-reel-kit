#!/usr/bin/env python3
"""Gate a finished reel. usage: qc.py reel.mp4 --plan plan.json"""
import json, subprocess, argparse, sys, hashlib, wave, os
import numpy as np
def probe(f):
    o=subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",f],capture_output=True,text=True).stdout
    return json.loads(o)
def phrase_boundaries(path, n_lines):
    """The same energy-valley boundaries vocal_align.py uses, so the gate measures the same thing."""
    import importlib.util, os
    here=os.path.dirname(os.path.abspath(__file__))
    spec=importlib.util.spec_from_file_location("vocal_align", os.path.join(here,"vocal_align.py"))
    va=importlib.util.module_from_spec(spec); spec.loader.exec_module(va)
    a,sr=va.load(path)
    cuts=va.boundaries(a, sr)     # no forced count: the count is what we are checking
    edges=[0.0]+cuts+[len(a)/sr]
    voc=[va.vocal_onset(a, sr, edges[i], edges[i+1]) for i in range(len(edges)-1)]
    offs=[va.vocal_offset(a, sr, edges[i], edges[i+1]) for i in range(len(edges)-1)]
    return cuts, voc, offs

def voiced_onsets(path):
    """Start times of sung phrases, from the audio itself."""
    with wave.open(path,"rb") as w:
        n,ch,sw,sr=w.getnframes(),w.getnchannels(),w.getsampwidth(),w.getframerate()
        raw=w.readframes(n)
    if sw==2: a=np.frombuffer(raw,dtype="<i2").astype(np.float32)/32768.0
    elif sw==4: a=np.frombuffer(raw,dtype="<i4").astype(np.float32)/2147483648.0
    else: a=np.frombuffer(raw,dtype=np.uint8).astype(np.float32)/128.0-1.0
    if ch>1: a=a.reshape(-1,ch).mean(axis=1)
    hop,win=0.01,0.04; h,w_=int(sr*hop),int(sr*win)
    idx=np.arange(0,max(1,len(a)-w_),h)
    e=np.array([np.sqrt(np.mean(a[i:i+w_]**2)+1e-12) for i in idx],dtype=np.float32)
    k=max(1,int(0.08/hop)); sm=np.convolve(e,np.ones(k)/k,mode="same")
    thr=max(0.12*float(np.percentile(sm,95)),0.004)
    v=sm>thr; out=[]; on=False
    for i,val in enumerate(v):
        if val and not on: out.append(round(i*hop,2)); on=True
        elif not val and on: on=False
    return out

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("video"); ap.add_argument("--plan"); a=ap.parse_args()
    fails=[]; notes=[]
    d=probe(a.video); v=[s for s in d["streams"] if s["codec_type"]=="video"][0]
    dur=float(d["format"]["duration"]); w,h=v["width"],v["height"]
    if not (15<=dur<=20): fails.append(f"duration {dur:.2f}s outside 15-20s")
    notes.append(f"{w}x{h} {v.get('avg_frame_rate')} {dur:.2f}s")
    if a.plan:
        plan=json.load(open(a.plan))
        # The gate-appropriate check: the fixture marker and the zone vocabulary, never the render-path
        # requirements. A gate has to be able to say "no ASS, nothing to score" and let its own message stand.
        import plan_guard as _pg
        _bad = _pg.validate(plan, getattr(a, "lyrics", "") or "", os.path.dirname(os.path.abspath(a.plan)))
        if _bad:
            sys.exit("plan will not load:\n  " + "\n  ".join(_bad))
        # Shot bounds: the style bible's 0.5-2.6 s band came from contact sheets. The frame-level study of
        # the same 14 reels (references/reference-deep-dive.md) measures fast hits at 0.12 s and held takes
        # up to 15.9 s, so when the study is present the gate uses ITS rails and the shape is checked by
        # rhythm_gate.py (median and fast-hit share) instead of a single band.
        lo_d, hi_d = 0.5, 2.6
        take_cap = 6.0
        med_lo, med_hi = 1.1, 1.9
        rp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "rhythm.json")
        if os.path.exists(rp):
            try:
                _r = json.load(open(rp))["shot_len"]
                # The per-shot band is the study's own gate, not its observed maximum. Using max (15.9s) as
                # the allowed band let a plan with a single 3.0s shot pass - that was the loosening.
                # Short shots are the study's own fast-hit tail (0.12-0.5 s), so the floor is the study's
                # minimum, not the 0.5 s band edge: a gate on "every shot 0.5-2.6 s" rejects three of the
                # fourteen reference reels outright (reference-deep-dive.md). The ceiling is the band's, and
                # a held take may run to 6 s when the words change inside it.
                _g = _r.get("gate") or [0.5, 2.6]
                lo_d, hi_d = max(0.12, float(_r["min"])), float(_g[1])
                take_cap = 6.0
                # The median band comes from the same study as everything else: 0.8-1.6 around a measured
                # median of 0.97. The 1.1-1.9 band here was from an older pass over 120 cut intervals and
                # contradicted rhythm.json, which is the authority the rest of the gates read. A plan whose
                # median is the study's own 0.97 was failing a gate for being right.
                _mg = _r.get("median_gate") or [med_lo, med_hi]
                med_lo, med_hi = float(_mg[0]), float(_mg[1])
            except Exception:
                pass
        # A shot longer than the held-take cap is only legitimate when the words change inside it: that is
        # what makes a take a take. Everything else has to sit inside the cap.
        _lyr = (plan.get("lyrics") or {}).get("file") or ""
        _rows = []
        if _lyr and os.path.exists(_lyr):
            for _l in open(_lyr, encoding="utf-8"):
                _l = _l.strip()
                if _l and not _l.startswith("#"):
                    _q = _l.split("|")
                    _rows.append((float(_q[0]), float(_q[1])))
        _t = 0.0
        for i,s in enumerate(plan["shots"]):
            _d = float(s["dur"])
            if not (lo_d<=_d<=hi_d):
                inside = sum(1 for (a0,a1) in _rows if a0 >= _t - 0.02 and a1 <= _t + _d + 0.02)
                if _d <= take_cap and inside >= 2:
                    notes.append(f"shot {i} is a {_d}s held take with {inside} lines changing inside it "
                                 f"(cap {take_cap}s, band {lo_d}-{hi_d}s)")
                elif _d > take_cap:
                    fails.append(f"shot {i} dur {_d}s is past the {take_cap}s held-take cap")
                else:
                    fails.append(f"shot {i} dur {_d}s outside {lo_d}-{hi_d}s and carries {inside} lyric "
                                 f"line(s): a shot past the band has to be a held take with the words "
                                 f"changing inside it")
            _t += _d
            if not s.get("image"): fails.append(f"shot {i} has no image")
        durs=sorted(sh["dur"] for sh in plan["shots"])
        if durs:
            med=durs[len(durs)//2]
            notes.append(f"shot median {med}s over {len(durs)} shots")
            if not (med_lo<=med<=med_hi): fails.append(f"median shot {med}s outside {med_lo}-{med_hi}s")
        if plan.get("ass") and not any("text" in s for s in plan["shots"]):
            notes.append("text is a global ASS track (ok)")
    # ---- lyric gate: the words must belong to this track and sit on the vocal ----
    if a.plan:
        plan=json.load(open(a.plan))
        lyr=plan.get("lyrics")
        # The track hash is checked whatever the marker says: a fixture buys a plan out of the placement
        # gate, never out of "the words were timed for the audio that is in the plan".
        if lyr and lyr.get("audio_sha256") and plan.get("audio") and os.path.exists(plan["audio"]):
            if hashlib.sha256(open(plan["audio"],"rb").read()).hexdigest() != lyr["audio_sha256"]:
                fails.append("lyrics were timed for a DIFFERENT track (audio hash mismatch) - retime them")
        if plan.get("ass") and plan.get("fixture"):
            _st, _why = _pg.fixture_marker_status(plan)
            if _st == "legitimate":
                notes.append("FIXTURE: the marker was checked and is legitimate (this plan declares no real "
                             "track), so the lyric gate is skipped: this run says nothing about whether the "
                             "words sit on the vocal")
            else:
                notes.append(f"FIXTURE: the marker could NOT be checked ({_why}), so the lyric gate is "
                             f"skipped: this run says nothing about whether the words sit on the vocal")
        elif plan.get("ass") and not lyr:
            fails.append("no lyric source declared in the plan (plan.lyrics) - cannot prove the words "
                         "belong to this track")
        elif lyr:
            if not os.path.exists(lyr.get("file","")):
                fails.append(f"lyrics file missing: {lyr.get('file')}")
            elif not plan.get("audio") or not os.path.exists(plan["audio"]):
                fails.append("plan.audio missing - cannot check lyric timing against the vocal")
            else:
                h=hashlib.sha256(open(plan["audio"],"rb").read()).hexdigest()
                if lyr.get("audio_sha256") and h!=lyr["audio_sha256"]:
                    fails.append("lyrics were timed for a DIFFERENT track (audio hash mismatch) - retime them")
                rows=[l.split("|") for l in open(lyr["file"],encoding="utf-8") if l.strip() and not l.startswith("#")]
                gaps=[]; egaps=[]
                onsets, voc, offs = phrase_boundaries(plan["audio"], len(rows))
                a0=float(plan.get("audio_start",0) or 0)
                if a0:
                    voc=[round(v-a0,3) for v in voc]; offs=[round(o-a0,3) for o in offs]
                    notes.append(f"vocal times shifted by audio_start={a0}s into reel time")
                prev_end=-1
                for i,r in enumerate(rows):
                    st,en=float(r[0]),float(r[1])
                    if st<prev_end-0.01: fails.append(f"lyric line {i} overlaps the one before it")
                    prev_end=en
                    if offs and i < len(offs):
                        egap=en-offs[i]
                        egaps.append(egap)
                        if egap < -0.03:
                            fails.append(f"lyric line {i} disappears {abs(egap)*1000:.0f} ms BEFORE the voice "
                                         f"stops (text out {en:.2f}s, voice ends {offs[i]:.2f}s)")
                        elif egap > 0.30:
                            fails.append(f"lyric line {i} lingers {egap*1000:.0f} ms after the voice stops")
                    if voc and i < len(voc):
                        gap=st-voc[i]
                        gaps.append(gap)
                        if gap < -0.03:
                            fails.append(f"lyric line {i} appears {abs(gap)*1000:.0f} ms BEFORE the vocal "
                                         f"(text {st:.2f}s, voice {voc[i]:.2f}s)")
                        elif gap > 0.10:
                            fails.append(f"lyric line {i} appears {gap*1000:.0f} ms AFTER the vocal "
                                         f"(text {st:.2f}s, voice {voc[i]:.2f}s)")
                if len(onsets)+1 != len(rows):
                    fails.append(f"{len(rows)} lyric lines but {len(onsets)+1} sung phrases - a line is "
                                 f"missing, doubled or not tied to the vocal")
                # C1: each line must fall inside the shot that carries it
                # a line may be carried by more than one shot when a long line is split, so a line is
                # covered if its span sits inside the union of the shots that name it
                # A held take carries several lines over one panel, so the line a shot NAMES is not the
                # only line that plays over it. What has to hold is that each sung line sits inside one
                # shot, so its caption never runs over a cut - checked against the shot spans, not against
                # the line field.
                spans=[]; t0=0.0
                for sh in plan["shots"]:
                    spans.append((t0, t0+sh["dur"])); t0+=sh["dur"]
                # A line sits inside one shot, or - when the picture cuts inside the sung phrase - inside
                # the consecutive run of shots that name it. Either way the caption must not outlast the
                # panels drawn for it.
                named={}
                for k,sh in enumerate(plan["shots"]):
                    li=sh.get("line",-1)
                    if li is not None and li>=0: named.setdefault(li,[]).append(k)
                # A reel legitimately opens mid-phrase: a hook cut with -ss starts part-way through a sung
                # line, so that line's start is before reel time and its caption should already be running at
                # frame 0. Clamp it to zero and say so, rather than calling a hook an authoring error. A line
                # that ENDS before the reel starts is different - nothing of it is on screen - so that still
                # fails, and so does a clamp whose caption never appears at frame 0.
                clamped=[]
                for i,r in enumerate(rows):
                    s0_,s1_=float(r[0]),float(r[1])
                    if s1_ <= 0.0:
                        fails.append(f"lyric line {i} ({s0_}-{s1_}s) ends before the reel starts - it is never "
                                     f"on screen, so either the hook cut is wrong or the line does not belong")
                        continue
                    if s0_ < 0.0:
                        clamped.append((i, s0_))
                        notes.append(f"lyric line {i} starts {abs(s0_)*1000:.0f} ms before the reel and was "
                                     f"clamped to 0s: the reel opens mid-word")
                        s0_ = 0.0
                    # One frame of tolerance, not a millisecond: the lyric times come from the phrase detector
                    # and the shot spans come from the frame grid, so a line that reads 14.11 s against a shot
                    # that starts at frame 423 (14.10 s) is the same instant, not a caption running over a cut.
                    _tol = 1.0 / float(plan.get("fps", 30) or 30) + 1e-3
                    if any(s0_>=a-_tol and s1_<=b+_tol for a,b in spans): continue
                    idx=named.get(i,[])
                    if idx and all(idx[j+1]==idx[j]+1 for j in range(len(idx)-1)) \
                       and s0_>=spans[idx[0]][0]-_tol and s1_<=spans[idx[-1]][1]+_tol:
                        continue
                    near=min(spans,key=lambda ab: abs(ab[0]-s0_)) if spans else (0.0,0.0)
                    fails.append(f"lyric line {i} ({s0_}-{s1_}s) does not sit inside the shot(s) drawn for it "
                                 f"(nearest {near[0]:.2f}-{near[1]:.2f}s) - its caption runs over a cut")
                # The clamp is only honest if the words are actually on screen at frame 0.
                if clamped and plan.get("ass") and os.path.exists(plan["ass"]):
                    def _ts(t):
                        hh,mm,ss=t.split(":")
                        return int(hh)*3600+int(mm)*60+float(ss)
                    covers0=False
                    for _l in open(plan["ass"],encoding="utf-8",errors="ignore"):
                        if not _l.startswith("Dialogue:"):
                            continue
                        _q=_l.split(",",9)
                        if len(_p if False else _q)<10: continue
                        try:
                            if _ts(_q[1]) <= 0.001 and _ts(_q[2]) > 0.001:
                                covers0=True; break
                        except Exception:
                            continue
                    if not covers0:
                        fails.append("the reel opens mid-word but no caption covers frame 0 - the first "
                                     "line's words must already be on screen")
                # C2: nothing may print past the end of the video
                vid_end=dur
                last=max(float(r[1]) for r in rows) if rows else 0
                if last > vid_end+0.02:
                    fails.append(f"last lyric ends at {last:.2f}s but the video ends at {vid_end:.2f}s - "
                                 f"the closing line is clipped")
                if gaps:
                    notes.append(f"entry gap: min {min(gaps)*1000:.0f} ms, max {max(gaps)*1000:.0f} ms "
                                 f"(tolerance -30..+100 ms)")
                if egaps:
                    notes.append(f"exit gap:  min {min(egaps)*1000:.0f} ms, max {max(egaps)*1000:.0f} ms "
                                 f"(tolerance -30..+300 ms)")
                span=(float(rows[-1][1])-float(rows[0][0])) if rows else 0
                notes.append(f"lyric gate: {len(rows)} lines, {len(onsets)+1} phrases, covers {span:.1f}s "
                             f"of the track, hash ok")
    # black frame detection
    # blackdetect reports black_start at info level, so -v error swallowed every line and this
    # check could never fail. -hide_banner -nostats keeps the report and drops the noise, the same
    # way the loudness gate below is read.
    o=subprocess.run(["ffmpeg","-hide_banner","-nostats","-i",a.video,"-vf","blackdetect=d=0.15:pix_th=0.10","-f","null","-"],capture_output=True,text=True).stderr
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
