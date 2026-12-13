#!/usr/bin/env python3
"""Prove the words on screen are the words in the audio - or say honestly that it cannot be proven.

usage:
  lyric_check.py --audio build/hook04.wav --lyrics examples/example-04/lyrics.txt \
      [--source examples/example-04/lyrics_source.txt] [--plan examples/example-05/plan.json] \
      [--engine vosk|whisper] [--model build/models] [--report build/lyric-check.json] \
      [--md build/lyric-check.md] [--allow-unverified] [-q]

exit codes:  0 the declared words are the words in the audio
             1 they are not (a line is missing, wrong, or belongs to another song)
             2 cannot verify (the ASR could not hear enough of the vocal to judge)

Why this exists
---------------
`vocal_align.py` puts lines on sung phrases and `qc.py` measures both edges of every line. Both are
deaf to the words: a line list copied from another song times perfectly and passes every gate the kit
has. This is the reader that was missing. It transcribes the vocal with a free offline ASR (see
`lyric_asr.py`), then asks, line by line, whether the words the plan claims are being sung are actually
in the audio at that moment.

What it measures
----------------
recall   fraction of the declared line's words the ASR heard at that spot (phonetic match, so Roman
         Hinglish and Devanagari compare as the same word)
timing   how far the first heard word sits from the declared start - a second, independent witness to
         the timing gate, from a different algorithm than the energy valleys `qc.py` uses
absent   a line where essentially none of its words are in the audio there: a wrong line, a dropped
         line, or a line list shifted by one

What it cannot prove
--------------------
A high score does not prove the words are right: a phonetically similar wrong word scores the same.
A low score on a buried vocal proves nothing either, which is why there is a third verdict instead of
a coin flip. `--allow-unverified` lets a run continue past "cannot verify"; nothing lets it past "wrong".
"""
import argparse, json, os, statistics, sys, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def read_lines(path):
    """[(start, end, hero, rest, zone)] from a kit lyrics.txt."""
    rows = []
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        f = ln.split("|")
        rows.append((float(f[0]), float(f[1]), f[2].strip() if len(f) > 2 else "",
                     f[3].strip() if len(f) > 3 else "", f[4].strip() if len(f) > 4 else ""))
    return rows


def norm(s):
    return " ".join(s.lower().split())


def check_source(rows, source_path):
    """The timed file must be the source lines, in order, none dropped or merged."""
    src = [l.strip() for l in open(source_path, encoding="utf-8")
           if l.strip() and not l.lstrip().startswith("#")]
    timed = [norm(f"{h} {r}") for _, _, h, r, _ in rows]
    out = dict(source=source_path, source_lines=len(src), timed_lines=len(timed), mismatches=[])
    if len(src) != len(timed):
        out["mismatches"].append(f"{len(src)} source lines but {len(timed)} timed lines")
    for i, (a, b) in enumerate(zip(src, timed)):
        if norm(a) != b:
            out["mismatches"].append(f"line {i}: source {a!r} != timed {b!r}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", default="")
    ap.add_argument("--lyrics", default="")
    ap.add_argument("--source", default="", help="lyrics_source.txt the timed file was built from")
    ap.add_argument("--plan", default="", help="read audio / lyrics / audio_start from a plan.json")
    ap.add_argument("--audio-start", type=float, default=None,
                    help="seconds the reel's audio was trimmed from the file (plan.audio_start)")
    ap.add_argument("--engine", default="vosk", choices=["vosk", "whisper"])
    ap.add_argument("--model", default="build/models", help="directory the Vosk Hindi model lives in")
    ap.add_argument("--work", default="build/asr", help="scratch dir for the 16 kHz copy + transcript")
    ap.add_argument("--report", default="", help="write the full result as JSON here")
    ap.add_argument("--md", default="", help="write a readable report as markdown here")
    ap.add_argument("--thr", type=float, default=0.62, help="phonetic similarity needed to call a word heard")
    ap.add_argument("--allow-unverified", action="store_true", help="exit 0 when the verdict is 'cannot verify'")
    ap.add_argument("-q", "--quiet", action="store_true")
    a = ap.parse_args()

    audio, lyrics, a0 = a.audio, a.lyrics, (a.audio_start or 0.0)
    plan = None
    if a.plan:
        plan = json.load(open(a.plan))
        audio = audio or plan.get("audio", "")
        lyrics = lyrics or (plan.get("lyrics") or {}).get("file", "")
        if a.audio_start is None:
            a0 = float(plan.get("audio_start", 0) or 0)
    if not audio or not os.path.exists(audio):
        sys.exit(f"audio not found: {audio!r}")
    if not lyrics or not os.path.exists(lyrics):
        sys.exit(f"lyrics not found: {lyrics!r}")

    la = _load("lyric_asr", "lyric_asr.py")
    rows = read_lines(lyrics)
    try:
        words, wav, engine = la.transcribe(audio, a.engine, work=a.work, model_dir=a.model)
    except la.NoEngine as e:
        # 78 is EX_CONFIG: this machine cannot run the check. It is not a verdict on the words.
        print(f"lyric_check: not run: no ASR engine here ({e})")
        print("              the lines are placed on the detected sung phrases in order; this cannot tell "
              "you the words are what is sung, and a wrong file with the same line count passes every "
              "other gate")
        sys.exit(78)
    if not words:
        print("lyric_check: the ASR heard no words at all - nothing can be verified")
        sys.exit(2)

    # ---- which heard words sit inside each line's window ----
    wins = [(st + a0, en + a0) for st, en, *_ in rows]
    heard_in = [[w for (w, ws, we) in words if ws >= s - 0.15 and we <= e + 0.30] for s, e in wins]
    toks_in = [f"{hero} {rest}".split() for _, _, hero, rest, _z in rows]

    def score(tokens, heard):
        pairs = la.align(tokens, heard, thr=a.thr)
        return len(pairs) / max(1, len(tokens)), pairs

    res, claimed = [], set()
    for i, (tokens, heard) in enumerate(zip(toks_in, heard_in)):
        recall, pairs = score(tokens, heard)
        idx = [k for k, (_w, ws, we) in enumerate(words)
               if ws >= wins[i][0] - 0.15 and we <= wins[i][1] + 0.30]
        claimed.update(idx)
        res.append(dict(line=i, start=round(rows[i][0], 2), end=round(rows[i][1], 2),
                        declared=" ".join(tokens), heard=" ".join(heard),
                        recall=round(recall, 2), heard_words=len(heard),
                        timing_ms=(round((words[idx[0]][1] - wins[i][0]) * 1000) if idx else None),
                        matched=[tokens[q[0]] for q in pairs]))

    # ---- a line the ASR did not hear here: is it sung somewhere else? ----
    for r in res:
        if r["recall"] > 0.15 or not heard_in[r["line"]]:
            continue
        best, best_i = 0.0, None
        for j in range(len(res)):
            if j == r["line"]:
                continue
            sc, _ = score(toks_in[r["line"]], heard_in[j])
            if sc > best:
                best, best_i = sc, j
        if best_i is not None and best >= 0.6:
            r["elsewhere"] = dict(line=best_i, score=round(best, 2))
            r["hint"] = (f"these words are sung in the window of line {best_i} "
                         f"({best:.2f} match) - the list looks shifted, or a line is missing above it")

    # ---- is the declared list better than a shuffled list? (null model) ----
    # A permutation test answers the only question that matters here: do THESE words, in THIS order,
    # fit THIS audio better than the same words shuffled? Absolute per-line scores cannot, because a
    # hard-to-hear vocal lowers every line at once.
    import random
    observed = sum(r["recall"] for r in res) / len(res)
    null = []
    n = len(res)
    for k in range(1, n):                      # rotations: catches an off-by-one list
        null.append(sum(score(toks_in[i], heard_in[(i + k) % n])[0] for i in range(n)) / n)
    rng = random.Random(11)
    for _ in range(200):                       # random orders: the general "wrong words" null
        perm = list(range(n))
        rng.shuffle(perm)
        null.append(sum(score(toks_in[i], heard_in[perm[i]])[0] for i in range(n)) / n)
    p_value = (1 + sum(1 for x in null if x >= observed)) / (1 + len(null))
    null_mean = sum(null) / len(null)

    recall_med = statistics.median(r["recall"] for r in res)
    absent = [r["line"] for r in res if r["recall"] <= 0.15 and r["heard_words"]]
    weak = [r["line"] for r in res if 0.15 < r["recall"] < 0.5]
    misplaced = [r["line"] for r in res if r.get("elsewhere")]
    # A line the ASR heard nothing of, while the lines on both sides of it came through clean, is a line
    # that is not being sung there. If the neighbours are just as bad, the vocal itself is hard to hear
    # and the honest answer is that this line could not be verified.
    suspect = []
    for ln in absent:
        nb = [res[j]["recall"] for j in (ln - 1, ln + 1) if 0 <= j < len(res)]
        if nb and statistics.median(nb) >= 0.5:
            suspect.append(ln)
    coverage = len(claimed) / len(words)
    src = check_source(rows, a.source) if a.source and os.path.exists(a.source) else None

    # ---- verdict ----
    if src and src["mismatches"]:
        verdict, code = "SOURCE MISMATCH", 1
    elif coverage < 0.4 or len(words) < max(4, n // 2):
        verdict, code = "CANNOT VERIFY", 2
    elif p_value > 0.05 and observed < 0.45:
        # the words do not fit this audio any better than a shuffle of themselves: not this song
        verdict, code = "WORDS DO NOT MATCH", 1
    elif misplaced:
        verdict, code = "WORDS OUT OF ORDER", 1
    elif suspect:
        verdict, code = "LINE NOT IN THE AUDIO", 1
    elif p_value > 0.05 or observed < 0.35:
        verdict, code = "WORDS DO NOT MATCH", 1
    elif observed >= 0.50 and p_value <= 0.01:
        verdict, code = "WORDS MATCH", 0
    else:
        verdict, code = "CANNOT VERIFY", 2

    # ---- report ----
    out = dict(audio=audio, audio_sha256=_sha(audio), lyrics=lyrics, engine=engine,
               asr_words=len(words), lines=len(res), coverage=round(coverage, 3),
               recall_mean=round(observed, 3), recall_median=round(recall_med, 3),
               null_mean=round(null_mean, 3), p_value=round(p_value, 4), shuffles=len(null),
               absent_lines=absent, weak_lines=weak, misplaced_lines=misplaced, suspect_lines=suspect,
               verdict=verdict, exit=code,
               audio_start=a0, source_check=src, per_line=res,
               heard_transcript=" ".join(w for (w, _s, _e) in words))
    if a.report:
        os.makedirs(os.path.dirname(a.report) or ".", exist_ok=True)
        json.dump(out, open(a.report, "w"), indent=1, ensure_ascii=False)

    if not a.quiet:
        print(f"lyric accuracy check  (engine {engine}, "
              f"{'Vosk small-hi, offline' if engine == 'vosk' else 'faster-whisper'})")
        print(f"audio   {audio}  ({_dur(audio):.2f}s, sha {out['audio_sha256'][:12]})")
        print(f"lines   {lyrics}  {len(res)} lines"
              + (f", audio_start {a0}s" if a0 else ""))
        if src:
            print(f"source  {src['source']}  {src['source_lines']} lines, "
                  + ("all match the timed file" if not src["mismatches"]
                     else f"{len(src['mismatches'])} MISMATCH"))
        print(f"ASR     {len(words)} words heard, {coverage*100:.0f}% of them fall in a lyric window\n")
        print(f"{'#':>2}  {'window':>13}  {'declared':<34} {'heard':<34} {'recall':>6} {'timing':>7}")
        for r in res:
            t = "" if r["timing_ms"] is None else f"{r['timing_ms']:+d}ms"
            print(f"{r['line']:>2}  {r['start']:>6.2f}-{r['end']:<6.2f}  {r['declared'][:34]:<34} "
                  f"{r['heard'][:34]:<34} {r['recall']:>6.2f} {t:>7}")
            if r.get("hint"):
                print(f"    -> {r['hint']}")
        if src and src["mismatches"]:
            print("\nsource vs timed file:")
            for m in src["mismatches"][:10]:
                print("  -", m)
        t = [r["timing_ms"] for r in res if r["timing_ms"] is not None]
        if t:
            print(f"\nASR timing witness: first heard word sits {min(t):+d}..{max(t):+d} ms from the "
                  f"declared start (median {int(statistics.median(t)):+d} ms)")
        print(f"\ndeclared list scores {observed:.2f} against the audio; the same words shuffled score "
              f"{null_mean:.2f} (p={p_value:.3f} over {len(null)} shuffles)")
        print(f"recall mean {observed:.2f}, median {recall_med:.2f}; "
              f"{len(res)-len(absent)-len(weak)} matched, {len(weak)} weak, {len(absent)} absent"
              + (f", {len(misplaced)} sung elsewhere" if misplaced else ""))
        print(f"VERDICT: {verdict}")

    if a.md:
        os.makedirs(os.path.dirname(a.md) or ".", exist_ok=True)
        open(a.md, "w", encoding="utf-8").write(_markdown(out, a0))
    if code == 2 and a.allow_unverified:
        code = 0
    sys.exit(code)


def _dur(path):
    import subprocess
    o = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip()
    return float(o or 0)


def _sha(path):
    import hashlib
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def _markdown(out, a0):
    L = []
    L.append("# Lyric accuracy check\n")
    L.append(f"- audio: `{out['audio']}` ({out['audio_sha256'][:16]}...)")
    L.append(f"- timed lines: `{out['lyrics']}` ({out['lines']} lines)")
    L.append(f"- engine: {out['engine']} ({out['asr_words']} words heard, "
             f"coverage {out['coverage']*100:.0f}%)")
    if out.get("source_check"):
        s = out["source_check"]
        L.append(f"- source: `{s['source']}` ({s['source_lines']} lines, "
                 f"{len(s['mismatches'])} mismatches)")
    L.append(f"\n**Verdict: {out['verdict']}** - declared list scores {out['recall_mean']:.2f}, "
             f"shuffled {out['null_mean']:.2f}, p={out['p_value']:.3f} over {out['shuffles']} shuffles\n")
    L.append("| # | window | declared | heard | recall | timing |")
    L.append("|---|--------|----------|-------|--------|--------|")
    for r in out["per_line"]:
        t = "" if r["timing_ms"] is None else f"{r['timing_ms']:+d} ms"
        L.append(f"| {r['line']} | {r['start']:.2f}-{r['end']:.2f} | {r['declared']} | "
                 f"{r['heard']} | {r['recall']:.2f} | {t} |")
    L.append(f"\nHeard transcript: {out['heard_transcript']}\n")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
