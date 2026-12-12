#!/usr/bin/env python3
"""Put every panel on the spec paper tone and prove it with dE76.

usage: paper_tone.py examples/example-05 [--target F0A860] [--mode paper|global]
                      [--apply] [--json] [--compare]

The paper is fixed by the spec: SKILL.md line 21 ("Paper, not white ... #F0A860 core,
#F0D8C0 highlight"), the style-bible palette table and the prompt-library style block.
The mask is saturation, the same discriminator the placement gate uses: paper is the only
strongly saturated colour in a frame, so pale hair, cream skin and eye whites stay out of it.

--mode paper (default) applies the per-channel gain target/paper_median to the paper pixels
only. Because the gain is linear it also carries the paper's own shadow side (#D89048) and
highlight (#F0D8C0) along with it, so the frame keeps its tonal structure.
--mode global applies the same gain to the whole frame, which also moves ink and cream;
--compare reports what that would do to the cream fill without writing anything.

--apply rewrites the JPEGs in place. Without it the tool only reports.
"""
import sys, os, glob, json, argparse
import numpy as np
from PIL import Image

def srgb_to_lab(rgb):
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, xyz ** (1 / 3), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16,
                     500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], -1)

def de76(c1, c2):
    return float(np.linalg.norm(srgb_to_lab(np.array(c1, float)) - srgb_to_lab(np.array(c2, float))))

def masks(a):
    mx = a.max(2); mn = a.min(2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    val = mx / 255.0
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hue = np.zeros_like(mx); d = mx - mn + 1e-6
    c1 = (mx == r); c2 = (mx == g) & ~c1; c3 = ~(c1 | c2)
    hue[c1] = ((g - b)[c1] / d[c1]) % 6
    hue[c2] = ((b - r)[c2] / d[c2]) + 2
    hue[c3] = ((r - g)[c3] / d[c3]) + 4
    hue *= 60
    # val < 0.96 keeps a near-white highlight fill (the lit clouds sit at (251,239,225),
    # saturation 0.104) out of the paper mask even if a future fill were more saturated
    hard = (sat > 0.45) & (val > 0.55) & (val < 0.96) & (hue > 12) & (hue < 50)
    ramp = (np.clip((sat - 0.35) / 0.15, 0, 1) * np.clip((val - 0.45) / 0.15, 0, 1)
            * np.clip((hue - 8) / 6, 0, 1) * np.clip((56 - hue) / 6, 0, 1))
    return hard, ramp.astype(np.float32)

def measure_arr(a):
    hard, ramp = masks(a)
    if hard.sum() < 500:
        return None, None, None
    return hard, ramp, np.median(a[hard], axis=0)

def cream_stats(a):
    mx = a.max(2); mn = a.min(2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0.0)
    cream = (sat < 0.25) & (mx > 180) & (mx < 255)
    if cream.sum() < 200:
        return None
    v = a[cream]
    return dict(median=[round(float(x), 1) for x in np.median(v, axis=0)],
                clipped=round(float((v >= 254.5).any(1).mean()), 4),
                share=round(float(cream.mean()), 3))

def p99(a):
    lum = a @ np.array([0.299, 0.587, 0.114]) / 255.0
    return round(float(np.percentile(lum, 99)), 3)

def ink_stats(a):
    lum = a @ np.array([0.299, 0.587, 0.114])
    ink = lum < 40
    if ink.sum() < 200:
        return None
    return [round(float(x), 1) for x in np.median(a[ink], axis=0)]

def retone(a, hard, ramp, target, mode):
    med = np.median(a[hard], axis=0)
    gain = np.array(target, np.float32) / np.maximum(med, 1e-6)
    if mode == "global":
        return np.clip(a * gain, 0, 255), gain
    m = ramp[..., None]
    return np.clip(a * gain, 0, 255) * m + a * (1 - m), gain

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--target", default="F0A860")
    ap.add_argument("--mode", default="paper", choices=["paper", "global"])
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    t = a.target.lstrip("#")
    target = tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))
    rows = []
    for p in sorted(glob.glob(os.path.join(a.dir, "*.jpg"))):
        arr = np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
        hard, ramp, med = measure_arr(arr)
        if med is None:
            rows.append(dict(panel=os.path.basename(p), skipped="no paper pixels")); continue
        row = dict(panel=os.path.basename(p),
                   paper_before=[round(float(x), 1) for x in med],
                   de76_before=round(de76(med, target), 2),
                   paper_share=round(float(hard.mean()), 3),
                   p99_before=p99(arr))
        if a.compare:
            g_out, gain = retone(arr, hard, ramp, target, "global")
            h2, _, m2 = measure_arr(g_out)
            row["global_mode"] = dict(paper_after=[round(float(x), 1) for x in m2],
                                      de76_after=round(de76(m2, target), 2),
                                      cream_after=cream_stats(g_out),
                                      ink_after=ink_stats(g_out))
        if a.apply:
            out, gain = retone(arr, hard, ramp, target, a.mode)
            Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(p, quality=96, subsampling=0)
            arr2 = np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
            h3, _, m3 = measure_arr(arr2)
            row.update(paper_after=[round(float(x), 1) for x in m3],
                       de76_after=round(de76(m3, target), 2),
                       gain=[round(float(g), 3) for g in gain],
                       p99_after=p99(arr2),
                       cream_before=cream_stats(arr), cream_after=cream_stats(arr2),
                       ink_before=ink_stats(arr), ink_after=ink_stats(arr2))
        rows.append(row)
    after = [r["de76_after"] for r in rows if "de76_after" in r]
    out = dict(target="#%02X%02X%02X" % target, mode=a.mode, applied=a.apply, panels=rows,
               worst_de76=max(after) if after else None,
               mean_de76=round(float(np.mean(after)), 2) if after else None)
    if a.json:
        print(json.dumps(out, indent=1)); return
    for r in rows:
        if "skipped" in r:
            print("%-18s skipped (%s)" % (r["panel"], r["skipped"])); continue
        line = "%-18s %-18s dE76 %6.2f  share %.2f  p99 %.3f" % (
            r["panel"], str(r["paper_before"]), r["de76_before"], r["paper_share"], r["p99_before"])
        if "de76_after" in r:
            line += "  -> %-18s dE76 %5.2f  gain %s  p99 %.3f -> %.3f" % (
                str(r["paper_after"]), r["de76_after"], r["gain"],
                r["p99_before"], r["p99_after"])
        print(line)
        if a.compare and "global_mode" in r:
            g = r["global_mode"]
            print("   global gain would give %-18s dE76 %5.2f  cream %s clipped %.4f  ink %s"
                  % (str(g["paper_after"]), g["de76_after"],
                     g["cream_after"]["median"] if g["cream_after"] else "-",
                     g["cream_after"]["clipped"] if g["cream_after"] else -1,
                     g["ink_after"]))
    if after:
        print("worst dE76 %.2f  mean %.2f  target %s  mode %s"
              % (max(after), float(np.mean(after)), out["target"], a.mode))

if __name__ == "__main__":
    main()
