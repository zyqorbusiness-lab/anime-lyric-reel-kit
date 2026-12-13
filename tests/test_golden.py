"""The regression gate: the numbers this kit produced before, pinned.

A change that quietly makes the reel shorter, the median shot slower, the mix quieter, the words
land late, or the aligner drop a phrase fails here even when every other test still passes.

Rewriting the baseline is deliberate:  UPDATE_GOLDEN=1 python -m pytest tests/test_golden.py
"""
import hashlib, json, os

import pytest

from kit import HERE, parse_qc, run_tool, stream_info

GOLDEN = os.path.join(HERE, "golden", "fixture-reel.json")

# how far a number may move before it counts as a regression
TOLERANCE = dict(duration=0.05, median=0.001, lufs=0.6, tp=0.8,
                 entry_min_ms=5, entry_max_ms=5, exit_min_ms=5, exit_max_ms=5,
                 onset_err_ms=15, offset_err_ms=15)


def _zones_busy(pipeline_take):
    for line in pipeline_take["stdout"].splitlines():
        if "zones over the" in line:
            return int(line.split()[0])
    return None


def _non_fixture_qc(pipeline_take, tmp_path):
    """qc skips its lyric gate on a plan marked fixture, so ask it again without the flag.

    The reel is the same file and the numbers are the same; the flag exists so layout fixtures do
    not have to carry a timed lyric source, and dropping it is what makes the gate speak.
    """
    plan = json.load(open(pipeline_take["plan"]))
    plan.pop("fixture", None)
    # make_reel writes the real track hash into its staged copy; the plan the fixture hands us still carries
    # the placeholder, and qc is right to refuse a lyric file timed for another track.
    plan["lyrics"]["audio_sha256"] = hashlib.sha256(open(plan["audio"], "rb").read()).hexdigest()
    path = str(tmp_path / "plan_nofx.json")
    json.dump(plan, open(path, "w"), indent=1)
    p = run_tool("qc.py", pipeline_take["out"], "--plan", path)
    assert p.returncode == 0, p.stdout + p.stderr
    q = parse_qc(p.stdout)
    assert q["gate"] == "PASS", p.stdout
    return q


def _facts(pipeline_take, media, tmp_path):
    q = pipeline_take["qc"]
    qn = _non_fixture_qc(pipeline_take, tmp_path)
    info = stream_info(pipeline_take["out"])
    out = tmp_path / "l.txt"
    meta = tmp_path / "l.json"
    p = run_tool("vocal_align.py", media.song13, media.lines13_path, "--out", out, "--meta", meta)
    assert p.returncode == 0, p.stderr
    m = json.loads(meta.read_text())
    return {
        "pipeline": {
            "rc": pipeline_take["rc"], "gate": q["gate"],
            "width": info["width"], "height": info["height"], "fps": info["fps"],
            "duration": round(q["duration"], 2), "shots": q["shots"], "median": q["median"],
            # read from the non-fixture view of the same reel, so the lyric gate actually speaks
            "lyric_lines": qn["lyric_lines"], "phrases": qn["phrases"],
            "entry_min_ms": qn["entry_min_ms"], "entry_max_ms": qn["entry_max_ms"],
            "exit_min_ms": qn["exit_min_ms"], "exit_max_ms": qn["exit_max_ms"],
            "lufs": round(q["lufs"], 1), "tp": round(q["tp"], 1),
            "zones_busy": _zones_busy(pipeline_take),
        },
        "align": {
            "phrases": m["phrases"], "lines": m["lines"],
            "onset_err_ms": round(max(abs(a - s[0]) * 1000
                                      for a, s in zip(m["onsets"], media.spans13)), 1),
            "offset_err_ms": round(max(abs(a - s[1]) * 1000
                                       for a, s in zip(m["offsets"], media.spans13)), 1),
        },
    }


@pytest.fixture(scope="module")
def facts(pipeline_take, media, tmp_path_factory):
    return _facts(pipeline_take, media, tmp_path_factory.mktemp("golden"))


def test_pipeline_numbers_match_the_committed_baseline(facts):
    if os.environ.get("UPDATE_GOLDEN"):
        json.dump(facts, open(GOLDEN, "w"), indent=1, sort_keys=True)
        pytest.skip("baseline rewritten from this run")
    assert os.path.exists(GOLDEN), \
        "no baseline yet: run UPDATE_GOLDEN=1 python -m pytest tests/test_golden.py"
    want = json.load(open(GOLDEN))
    diffs = []
    for section, values in want.items():
        for key, was in values.items():
            now = facts.get(section, {}).get(key)
            tol = TOLERANCE.get(key, 0)
            if isinstance(was, (int, float)) and not isinstance(was, bool) and tol:
                ok = now is not None and abs(now - was) <= tol
            else:
                ok = now == was
            if not ok:
                diffs.append(f"{section}.{key}: baseline {was} -> now {now}")
    assert not diffs, "regressions against the committed baseline:\n  " + "\n  ".join(diffs)
