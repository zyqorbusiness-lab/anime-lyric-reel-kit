#!/usr/bin/env python3
"""Self-test for the lyric accuracy gate: prove it says PASS when the words are right and FAIL when
they are not, with the numbers printed.

usage: tests/test_lyric_check.py [--fast]

What it does, all offline and free:
  1. builds the synthetic stand-in track (tests/make_synthetic_hook.py) at two paces:
       natural  - speech at its own pace, the ASR's best case
       reel     - compressed to 17.4 s, the pace examples/example-05 actually renders at
  2. times the 13 real lines on each with vocal_align.py, so the timings are the kit's own
  3. runs tools/lyric_check.py against five line lists and checks the verdict it returns:
       correct lines                -> WORDS MATCH
       another song's lines         -> WORDS DO NOT MATCH
       one line dropped             -> WORDS OUT OF ORDER
       two lines swapped            -> WORDS OUT OF ORDER
       timed file that dropped a
       line its source file has     -> SOURCE MISMATCH

Every case writes its report to build/selftest/. Nothing here touches the real song, which is not in the
repo; see the honesty note at the bottom of the printout.
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "build", "selftest")
PY = sys.executable


def sh(cmd):
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def build(name, *args):
    wav = os.path.join("build", name + ".wav")
    if not os.path.exists(os.path.join(ROOT, wav)):
        rc, out = sh([PY, "tests/make_synthetic_hook.py", "--hi", "tests/synthetic_hi.txt",
                      "--out", wav] + list(args))
        if rc:
            sys.exit(f"fixture build failed:\n{out}")
        print("  " + out.strip())
    lyr = os.path.join("build", name + "-lyrics.txt")
    rc, out = sh([PY, "tools/vocal_align.py", wav, "examples/example-04/lyrics_source.txt",
                  "--out", lyr, "--meta", os.path.join("build", name + "-lyrics.json")])
    if rc:
        # The kit's phrase detector needs deep valleys between phrases, and finds 23 boundaries in the
        # natural-pace fixture (gTTS leaves a dip at every comma). For the ASR measurement that does not
        # matter: fall back to the fixture's own known line spans.
        fx = json.load(open(os.path.join(ROOT, "build", name + ".fixture.json"), encoding="utf-8"))
        src = [l.strip() for l in open(os.path.join(ROOT, "examples/example-04/lyrics_source.txt"),
                                      encoding="utf-8") if l.strip()]
        out_rows = []
        for rec, line in zip(fx["lines"], src):
            w = line.split()
            hero = " ".join(w[:2]) if len(w) > 2 else w[0]
            rest = " ".join(w[len(hero.split()):])
            out_rows.append(f"{rec['start']:.2f}|{rec['end']:.2f}|{hero}|{rest}")
        open(os.path.join(ROOT, lyr), "w", encoding="utf-8").write("\n".join(out_rows) + "\n")
        print(f"  {name}: phrase detector found another count, using the fixture's known line spans")
    return wav, lyr


def rows(path):
    return [l.rstrip("\n").split("|") for l in open(os.path.join(ROOT, path), encoding="utf-8")
            if l.strip() and not l.startswith("#")]


def write_variant(base_lyrics, name, lines):
    """Same windows as `base_lyrics`, different words. `lines` is a list of 'hero|rest' or None to keep."""
    out = []
    for r, ln in zip(rows(base_lyrics), lines):
        if ln is None:
            out.append("|".join(r))
        else:
            hero, _, rest = ln.partition("|")
            out.append(f"{r[0]}|{r[1]}|{hero}|{rest}")
    p = os.path.join("build", "selftest", name + ".txt")
    os.makedirs(os.path.join(ROOT, os.path.dirname(p)), exist_ok=True)
    open(os.path.join(ROOT, p), "w", encoding="utf-8").write("\n".join(out) + "\n")
    return p


def check(wav, lyrics, source=None, plan=None):
    rep = os.path.join(OUT, os.path.basename(lyrics).replace(".txt", ".json"))
    cmd = [PY, "tools/lyric_check.py", "--audio", wav, "--lyrics", lyrics, "--report", rep]
    if source:
        cmd += ["--source", source]
    if plan:
        cmd += ["--plan", plan]
    rc, out = sh(cmd)
    verdict = ""
    for ln in out.splitlines():
        if ln.startswith("VERDICT:"):
            verdict = ln.split(":", 1)[1].strip()
    stats = ""
    for ln in out.splitlines():
        if ln.startswith("declared list scores"):
            stats = ln.strip()
    return rc, verdict, stats, rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="skip the natural-pace fixture")
    a = ap.parse_args()
    os.makedirs(os.path.join(ROOT, OUT), exist_ok=True)

    print("building fixtures ...")
    reel_wav, reel_lyr = build("fx_reel", "--gap", "0.30", "--fit-total", "17.4", "--bed", "0")
    natural = None
    if not a.fast:
        natural = build("fx_natural", "--gap", "0.45", "--bed", "0")

    other = [f"{r[2]}|{r[3]}" for r in rows("examples/example-01/lyrics.txt")]
    good = [f"{r[2]}|{r[3]}" for r in rows(reel_lyr)]
    while len(other) < len(good):
        other += other
    other = other[:len(good)]
    dropped = list(good[:6]) + list(good[7:]) + ["placeholder line here"]
    swapped = list(good)
    swapped[5], swapped[6] = swapped[6], swapped[5]
    one_wrong = list(good)
    one_wrong[3] = "aisi vaisi baatein"          # same line count, one line from another song

    cases = [("correct lines", good, "WORDS MATCH", 0),
             ("another song's lines", other, "WORDS DO NOT MATCH", 1),
             ("one line dropped", dropped, "WORDS OUT OF ORDER", 1),
             ("two lines swapped", swapped, "WORDS OUT OF ORDER", 1),
             ("one line replaced", one_wrong, "LINE NOT IN THE AUDIO", 1)]

    print("\n== reel pace (17.4 s stand-in, the pace example-05 renders at)")
    fails = 0
    for label, lines, want, want_rc in cases:
        p = write_variant(reel_lyr, "reel-" + label.replace(" ", "_").replace("'", ""), lines)
        # only the correct list is allowed to claim the kit's source file: a variant's words are its own
        src = "examples/example-04/lyrics_source.txt" if label == "correct lines" else None
        rc, verdict, stats, rep = check(reel_wav, p, src)
        ok = (verdict == want and rc == want_rc)
        fails += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:<24} -> {verdict:<22} (exit {rc}, wanted {want})")
        print(f"        {stats}")

    # a timed file that no longer matches the source it claims to come from: one line lost
    kept = "\n".join("|".join(r) for r in rows(reel_lyr)[:12]) + "\n"
    p = os.path.join("build", "selftest", "reel-source_mismatch.txt")
    open(os.path.join(ROOT, p), "w", encoding="utf-8").write(kept)
    rc, verdict, stats, rep = check(reel_wav, p, "examples/example-04/lyrics_source.txt")
    ok = verdict == "SOURCE MISMATCH" and rc == 1
    fails += 0 if ok else 1
    print(f"  {'ok  ' if ok else 'FAIL'}  {'timed file lost a line':<24} -> {verdict:<22} (exit {rc})")

    if natural:
        print("\n== natural pace (no compression, the ASR's best case)")
        for label, lines, want, want_rc in cases[:1] + cases[1:2]:
            p = write_variant(natural[1], "nat-" + label.replace(" ", "_").replace("'", ""), lines)
            rc, verdict, stats, rep = check(natural[0], p)
            ok = (verdict == want and rc == want_rc)
            fails += 0 if ok else 1
            print(f"  {'ok  ' if ok else 'FAIL'}  {label:<24} -> {verdict:<22} (exit {rc}, wanted {want})")
            print(f"        {stats}")

    print(f"\n{len(cases) + 1 + (2 if natural else 0)} cases, {fails} failed")
    print("HONESTY NOTE: these fixtures are gTTS Hindi speech plus a synth bed. They are NOT the real song,\n"
          "and no real sung Hindi vocal was available to test on. A real mix will transcribe worse than\n"
          "this, so expect more 'CANNOT VERIFY' verdicts in real use, not fewer. The gate never claims a\n"
          "verification it does not have; that is the whole point of the third verdict.")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
