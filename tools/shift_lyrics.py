#!/usr/bin/env python3
"""Shift a timed lyric file by a constant, so a hook can be built in the same clock the file uses.

usage: shift_lyrics.py in.txt SECONDS out.txt
"""
import sys

src, off, dst = sys.argv[1], float(sys.argv[2]), sys.argv[3]
out = []
for ln in open(src, encoding="utf-8"):
    if not ln.strip() or ln.startswith("#"):
        continue
    f = ln.rstrip("\n").split("|")
    f[0] = f"{float(f[0]) + off:.2f}"
    f[1] = f"{float(f[1]) + off:.2f}"
    out.append("|".join(f))
open(dst, "w", encoding="utf-8").write("\n".join(out) + "\n")
print(f"{dst}: {len(out)} lines shifted by {off:+.2f}s")
