"""hook_finder.py: the hook window is the loud part of the song, snapped and in range."""
import json

from kit import run_tool


def test_finds_the_loud_section_as_the_hook(tmp_path, media):
    p = run_tool("hook_finder.py", media.ql, "--json")
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    quiet_end = media.ql_info["quiet_end"]
    assert abs((out["hook_end"] - out["hook_start"]) - 16.0) < 1e-6
    assert out["hook_start"] >= quiet_end - 4.0, \
        f"hook starts at {out['hook_start']}s, back inside the quiet intro (ends {quiet_end}s)"
    assert out["hook_end"] <= media.ql_info["total"] + 0.01
    assert out["quiet_share"] <= 0.15, f"hook window is {out['quiet_share']} quiet"


def test_json_report_has_the_fields_a_caller_needs(tmp_path, media):
    p = run_tool("hook_finder.py", media.ql, "--json")
    out = json.loads(p.stdout)
    for key in ("song", "duration", "bpm", "hook_start", "hook_end", "length",
                "energy", "lift", "quiet_share", "score"):
        assert key in out, f"missing {key}"


def test_prints_the_ffmpeg_cut_for_the_window(tmp_path, media):
    p = run_tool("hook_finder.py", media.ql)
    assert p.returncode == 0, p.stderr
    assert "ffmpeg -y -ss" in p.stdout and "-t 16.0" in p.stdout
    assert "|" in p.stdout, "the energy map should mark the chosen window"


def test_missing_file_exits_nonzero(tmp_path):
    p = run_tool("hook_finder.py", tmp_path / "nope.wav")
    assert p.returncode != 0
