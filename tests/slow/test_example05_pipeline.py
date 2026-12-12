"""The shipped example-05 plan, end to end, through the documented one-command path.

The real song is not in the repo (*.wav is gitignored and the track is not ours to ship), so this
run uses a synthetic stand-in with 13 known sung phrases. The lyric lines are the repo's own
examples/example-04/lyrics_source.txt - the song's real lines, the ones example-05's panels were
composed for, so the text boxes the zone gate scores are the ones the panels were drawn around.
Everything the audio does not decide - the panels, the zones, the plan's rhythm, the typography,
the assembly, the gates - is the real example-05 material, so a regression in any of them shows up
here as a failed gate.
"""
import json, os, shutil

import pytest

from kit import ROOT, parse_qc, run_tool, stream_info


@pytest.mark.slow
def test_example_05_renders_and_passes_every_gate(tmp_path, media):
    src = json.loads(open(os.path.join(ROOT, "examples", "example-05", "plan.json")).read())
    assert len(src["shots"]) == 13, "example-05 is the 13-panel worked reel"

    plan = json.loads(json.dumps(src))
    plan["audio"] = media.song13
    plan["ass"] = str(tmp_path / "lyrics-05.ass")
    plan["lyrics"] = dict(file=str(tmp_path / "lyrics.txt"), audio_sha256="PENDING",
                          title="synthetic stand-in (13 known phrases)")
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan, indent=1))

    lines = os.path.join(ROOT, "examples", "example-04", "lyrics_source.txt")
    assert len([l for l in open(lines, encoding="utf-8") if l.strip()]) == 13, \
        "example-05 has 13 panels and needs the 13-line source list"

    out = tmp_path / "reel.mp4"
    p = run_tool("make_reel.py", plan_path, "--lines", lines, "--out", out,
                 "--beatmap", str(tmp_path / "beatmap.json"), timeout=900)
    log = p.stdout + p.stderr
    assert p.returncode == 0, log[-3000:]

    q = parse_qc(p.stdout)
    assert q["gate"] == "PASS", log[-2000:]
    assert (q["width"], q["height"]) == (1280, 720)
    assert q["shots"] == 13
    assert q["duration"] == pytest.approx(17.0, abs=0.1)
    assert q["median"] == pytest.approx(1.29, abs=0.02)
    assert q["lyric_lines"] == 13 and q["phrases"] == 13
    assert -30 <= q["entry_min_ms"] and q["entry_max_ms"] <= 100
    assert -30 <= q["exit_min_ms"] and q["exit_max_ms"] <= 300
    assert -17 <= q["lufs"] <= -11
    assert "0 of 13 zones over the 0.28 limit" in p.stdout

    info = stream_info(str(out))
    assert info["has_audio"] and abs(info["audio_duration"] - info["duration"]) < 0.3

    art = os.environ.get("CI_ARTIFACT_DIR")
    if art:
        os.makedirs(art, exist_ok=True)
        shutil.copy(out, os.path.join(art, "example-05-reel.mp4"))
        with open(os.path.join(art, "example-05-qc.txt"), "w") as f:
            f.write(p.stdout)
