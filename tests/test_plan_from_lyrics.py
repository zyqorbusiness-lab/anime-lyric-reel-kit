"""plan_from_lyrics.py: one shot per lyric line, so line k plays over panel k."""
import json

from kit import run_tool, write_lyrics, write_plan


def _plan(tmp_path, n=2):
    shots = [dict(image=f"panels/p{i}.jpg", dur=1.4, move="push", zoom=0.07, text_zone="ml")
             for i in range(n)]
    return write_plan(tmp_path / "plan.json", shots)


def test_one_shot_per_line_with_the_line_index(tmp_path):
    plan = _plan(tmp_path, n=2)
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.0, 1.2, "A", "b"), (1.3, 2.5, "C", "d"),
                                               (2.6, 3.9, "E", "f")])
    p = run_tool("plan_from_lyrics.py", plan, "--lyrics", lyrics)
    assert p.returncode == 0, p.stderr
    out = json.loads(open(plan).read())
    assert len(out["shots"]) == 3
    assert [s["line"] for s in out["shots"]] == [0, 1, 2]
    assert [s["dur"] for s in out["shots"]] == [1.2, 1.2, 1.3]
    assert "panels are reused in order" in p.stdout


def test_durations_are_clamped_to_the_gate_band(tmp_path):
    plan = _plan(tmp_path, n=2)
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.0, 4.0, "A", "b"), (4.1, 4.5, "C", "d")])
    p = run_tool("plan_from_lyrics.py", plan, "--lyrics", lyrics)
    assert p.returncode == 0, p.stderr
    durs = [s["dur"] for s in json.loads(open(plan).read())["shots"]]
    assert durs == [2.6, 0.9], f"4.0s line and 0.4s line should clamp to 2.6 and 0.9, got {durs}"


def test_panel_move_and_zone_survive_the_retime(tmp_path):
    plan = _plan(tmp_path, n=2)
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.0, 1.2, "A", "b"), (1.3, 2.5, "C", "d")])
    assert run_tool("plan_from_lyrics.py", plan, "--lyrics", lyrics).returncode == 0
    shots = json.loads(open(plan).read())["shots"]
    assert [s["image"] for s in shots] == ["panels/p0.jpg", "panels/p1.jpg"]
    assert all(s["move"] == "push" and s["text_zone"] == "ml" and s["zoom"] == 0.07 for s in shots)


def test_a_plan_with_no_shots_is_refused(tmp_path):
    plan = write_plan(tmp_path / "empty.json", [])
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.0, 1.2, "A", "b")])
    p = run_tool("plan_from_lyrics.py", plan, "--lyrics", lyrics)
    assert p.returncode != 0
    assert "plan has no shots" in p.stderr
