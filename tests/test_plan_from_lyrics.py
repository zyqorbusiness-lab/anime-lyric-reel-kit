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
    # shot k runs from line k's start to line k+1's start, so it covers its own line AND the gap after
    # it; the last shot covers the closing caption plus the tail. Clamping to the line length here is
    # what used to make every later line drift over the next panel.
    assert [s["dur"] for s in out["shots"]] == [1.3, 1.3, 1.6]
    assert "panels are reused in order" in p.stdout


def test_a_long_line_stays_whole_unless_splitting_is_asked_for(tmp_path):
    # One line, one shot is the default: a cut inside a sung phrase draws the caption across two panels,
    # and the panel it crosses into was never composed for that line. --split-long opts back in for a
    # caller that has composed both panels for it.
    plan = _plan(tmp_path, n=2)
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.0, 4.0, "A", "b"), (4.1, 4.5, "C", "d")])
    p = run_tool("plan_from_lyrics.py", plan, "--lyrics", lyrics)
    assert p.returncode == 0, p.stderr
    shots = json.loads(open(plan).read())["shots"]
    assert [s["line"] for s in shots] == [0, 1], "a 4.0s line is kept on one panel by default"
    assert all(s["of"] == 1 for s in shots), "no part split in the default path"

    plan = _plan(tmp_path, n=2)
    p = run_tool("plan_from_lyrics.py", plan, "--lyrics", lyrics, "--split-long")
    assert p.returncode == 0, p.stderr
    shots = json.loads(open(plan).read())["shots"]
    durs = [s["dur"] for s in shots]
    assert [s["line"] for s in shots] == [0, 0, 1], "both halves keep the line they belong to"
    assert abs(sum(durs[:2]) - 4.1) < 0.01, f"the split must cover the whole line and its gap: {durs}"


def test_audio_running_past_the_last_line_gets_a_final_shot(tmp_path, media):
    plan = write_plan(tmp_path / "plan.json",
                      [dict(image="panels/p0.jpg", dur=1.4, text_zone="tl")], audio=media.song_take)
    lyrics = write_lyrics(tmp_path / "l.txt", [(0.0, 1.2, "A", "b"), (1.3, 2.4, "C", "d")])
    p = run_tool("plan_from_lyrics.py", plan, "--lyrics", lyrics)
    assert p.returncode == 0, p.stderr
    shots = json.loads(open(plan).read())["shots"]
    # No trailing shot is appended any more: the last shot absorbs the difference so the reel ends on the
    # closing caption plus a short tail, and the invariant refuses any plan that would clip it.
    assert len(shots) == 2, f"one shot per line, no trailing shot: {len(shots)}"
    assert sum(s["dur"] for s in shots) >= 2.4, "the reel must cover the last caption"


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
