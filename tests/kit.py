"""Helpers shared by the tests: run a tool as a subprocess, write a plan, read qc's report."""
import hashlib, importlib.util, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
FONTS = os.path.join(ROOT, "assets", "fonts")
PY = sys.executable


def tool_path(name):
    return os.path.join(TOOLS, name)


def run_tool(name, *args, cwd=None, timeout=600):
    """Run one tool the way a user does and hand back the finished process."""
    cmd = [PY, tool_path(name)] + [str(a) for a in args]
    return subprocess.run(cmd, cwd=cwd or ROOT, capture_output=True, text=True, timeout=timeout)


def load_tool(name):
    """Import a tool module so a test can call its functions directly.

    The tools import each other by bare name (assemble.py imports grade), so the tools directory has to be on
    sys.path. It used to be there by luck - whichever module happened to be loaded first - which made the
    order of tests decide whether the docs contract passed.
    """
    import sys
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), tool_path(name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_plan(path, shots, w=640, h=360, fps=30, audio="", ass="", lyrics=None, **extra):
    plan = dict(w=w, h=h, fps=fps, audio=audio, audio_start=0.0, ass=ass,
                fontsdir=FONTS, grain=0.0, vignette=0.0, shots=shots)
    if lyrics:
        plan["lyrics"] = lyrics
    plan.update(extra)
    # Plans are frame-level documents: a fixture plan with a fractional duration is refused by plan_guard, and
    # rightly - the render cannot agree with it. Quantise here, the same way the writers do.
    try:
        import plan_guard as _pg
        _pg.quantise(plan)
    except Exception:
        pass
    with open(path, "w") as f:
        json.dump(plan, f, indent=1)
    return str(path)


def write_lyrics(path, rows):
    """rows: (start, end, hero, rest[, zone])."""
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write("|".join(str(x) for x in r) + "\n")
    return str(path)


def read_lyrics(path):
    rows = []
    for ln in open(path, encoding="utf-8"):
        ln = ln.strip()
        if ln and not ln.startswith("#"):
            rows.append(ln.split("|"))
    return rows


def parse_qc(stdout):
    """Pull the numbers out of qc.py's report so a test can pin them."""
    out = {}
    m = re.search(r"(\d+)x(\d+) (\S+) ([\d.]+)s", stdout)
    if m:
        out["width"], out["height"] = int(m.group(1)), int(m.group(2))
        out["fps"] = m.group(3)
        out["duration"] = float(m.group(4))
    m = re.search(r"shot median ([\d.]+)s over (\d+) shots", stdout)
    if m:
        out["median"] = float(m.group(1)); out["shots"] = int(m.group(2))
    m = re.search(r"entry gap: min (-?\d+) ms, max (-?\d+) ms", stdout)
    if m:
        out["entry_min_ms"] = int(m.group(1)); out["entry_max_ms"] = int(m.group(2))
    m = re.search(r"exit gap:\s+min (-?\d+) ms, max (-?\d+) ms", stdout)
    if m:
        out["exit_min_ms"] = int(m.group(1)); out["exit_max_ms"] = int(m.group(2))
    m = re.search(r"lyric gate: (\d+) lines, (\d+) phrases", stdout)
    if m:
        out["lyric_lines"] = int(m.group(1)); out["phrases"] = int(m.group(2))
    m = re.search(r"lufs=(-?[\d.]+)", stdout)
    if m:
        out["lufs"] = float(m.group(1))
    m = re.search(r"tp=(-?[\d.]+)", stdout)
    if m:
        out["tp"] = float(m.group(1))
    out["gate"] = "PASS" if "GATE: PASS" in stdout else ("FAIL" if "GATE: FAIL" in stdout else "NONE")
    return out


def parse_zones(stdout):
    """check_zones.py --json -> dict(rows, busy, limit)."""
    return json.loads(stdout[stdout.index("{"):stdout.rindex("}") + 1])


def probe(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                       capture_output=True, text=True, check=True)
    return json.loads(p.stdout)


def stream_info(path):
    d = probe(path)
    v = [s for s in d["streams"] if s["codec_type"] == "video"][0]
    a = [s for s in d["streams"] if s["codec_type"] == "audio"]
    return dict(width=v["width"], height=v["height"], fps=v.get("avg_frame_rate"),
                duration=float(d["format"]["duration"]), has_audio=bool(a),
                audio_duration=float(a[0].get("duration", 0)) if a else 0.0)


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def ass_events(path):
    """Dialogue events from an .ass file as dicts: start, end, style, an, x, y, text, raw."""
    evs = []
    for ln in open(path, encoding="utf-8"):
        if not ln.startswith("Dialogue:"):
            continue
        parts = ln.split(",", 9)
        body = parts[9].strip()
        m = re.search(r"\\an(\d)", body)
        pos = re.search(r"\\pos\((-?\d+),(-?\d+)\)", body)
        text = body[body.rindex("}") + 1:] if "}" in body else body
        evs.append(dict(start=parts[1].strip(), end=parts[2].strip(), style=parts[3].strip(),
                        an=int(m.group(1)) if m else None,
                        x=int(pos.group(1)) if pos else None,
                        y=int(pos.group(2)) if pos else None,
                        text=text, raw=ln.strip()))
    return evs
