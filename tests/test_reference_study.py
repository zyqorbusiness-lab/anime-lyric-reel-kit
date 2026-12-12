"""reference_study.py: a reel's own cuts, and the plan skeleton built from that rhythm."""
import json, os

from kit import run_tool


def test_detects_the_known_cuts(tmp_path, media):
    out = tmp_path / "study"
    p = run_tool("reference_study.py", media.cut_video, "--out", out)
    assert p.returncode == 0, p.stderr
    s = json.loads((out / "study.json").read_text())
    assert (s["width"], s["height"]) == (320, 180)
    assert abs(s["duration"] - 3.2) <= 0.15
    cuts = s["cuts"]
    assert len(cuts) == 3, f"expected the 3 internal cuts, found {cuts}"
    for got, want in zip(cuts, [0.8, 1.6, 2.4]):
        assert abs(got - want) <= 0.15, f"cut at {got}s, expected about {want}s"
    assert s["frame_count"] >= 90


def test_study_records_palette_and_shot_lengths(tmp_path, media):
    out = tmp_path / "study"
    assert run_tool("reference_study.py", media.cut_video, "--out", out).returncode == 0
    s = json.loads((out / "study.json").read_text())
    assert s["palette"] and "hex" in s["palette"][0]
    assert abs(sum(s["shot_lengths"]) - s["duration"]) < 0.1
    assert len(s["shot_lengths"]) == len(s["cuts"]) + 1
    assert s["per_second"] and "sat" in s["per_second"][0]
    assert os.path.exists(out / "sheet.jpg")


def test_plan_skeleton_keeps_the_reference_rhythm(tmp_path, media):
    out = tmp_path / "study"
    plan = tmp_path / "plan.json"
    p = run_tool("reference_study.py", media.cut_video, "--out", out, "--plan", plan)
    assert p.returncode == 0, p.stderr
    pl = json.loads(plan.read_text())
    assert pl["w"] == 320 and pl["h"] == 180
    assert len(pl["shots"]) >= 3
    for s in pl["shots"]:
        assert 0.5 <= s["dur"] <= 2.6, f"plan duration {s['dur']} is outside the qc band"
        assert s["image"].startswith("examples/example-02/")
        assert s["text_zone"] in ("tl", "tc", "tr", "ml", "mr", "bl", "bc", "br")


def test_missing_reference_exits_nonzero(tmp_path):
    p = run_tool("reference_study.py", tmp_path / "nope.mp4", "--out", tmp_path / "study")
    assert p.returncode != 0
    assert "no such file" in p.stderr
