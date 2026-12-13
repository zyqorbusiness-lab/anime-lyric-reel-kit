"""The 9:16 path, end to end, through its one command.

The vertical chain is a different composition (a paper stage with the panel as a full-bleed band, the words on
the shelves above and below it), its own caption engine and its own gate. It had no test and had never been run
to a gate before the paper-patch bug was found by hand; this pins the green so it cannot go away quietly.
"""
import json, os

import pytest

from kit import ROOT, run_tool


@pytest.mark.slow
def test_example_05_vertical_chain_renders_and_passes_both_gates(tmp_path, media):
    src = json.loads(open(os.path.join(ROOT, "examples", "example-05", "plan.json")).read())
    assert len(src["shots"]) == 13, "example-05 is the 13-panel worked reel"

    plan = json.loads(json.dumps(src))
    plan["audio"] = media.song13
    plan["ass"] = str(tmp_path / "lyrics-v.ass")
    plan["lyrics"] = dict(file=str(tmp_path / "lyrics.txt"), audio_sha256="PENDING",
                          title="synthetic stand-in (13 known phrases)")
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan, indent=1))

    lines = os.path.join(ROOT, "examples", "example-04", "lyrics_source.txt")
    out = tmp_path / "reel-v.mp4"
    p = run_tool("make_reel_vertical.py", plan_path, "--lines", lines, "--out", out,
                 "--beatmap", str(tmp_path / "beatmap.json"), timeout=900)
    log = p.stdout + p.stderr
    assert p.returncode == 0, log[-3000:]
    # The plan-side gate, then the render-side gate: both are the same tool, and both have to pass. Assert them
    # BY NAME - qc prints "GATE: PASS" too, so counting that line alone can be satisfied without the render gate
    # ever having run.
    import re
    for header in ("vertical gate (plan)", "vertical gate (render)"):
        m = re.search(re.escape(header) + r"[^\n]*\n(?:.*\n){0,40}?\s*GATE: (PASS|FAIL)", log)
        assert m, f"{header} did not run: {log[-3000:]}"
        assert m.group(1) == "PASS", f"{header} said {m.group(1)}: {log[-3000:]}"
    assert log.count("GATE: PASS") >= 2, log[-3000:]
    assert "FAILED at" not in log, log[-3000:]
    assert "DONE " + str(out) in log, log[-3000:]
    # and the render really is a vertical reel with words on it
    w, h = _probe(out)
    assert (w, h) == (1080, 1920), (w, h)


def _probe(path):
    import subprocess
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",
                        "-of", "json", str(path)], capture_output=True, text=True).stdout
    s = json.loads(o)["streams"][0]
    return int(s["width"]), int(s["height"])
