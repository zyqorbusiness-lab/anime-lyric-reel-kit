"""beatmap.py: tempo, beat grid and cut plan from a track with a known tempo."""
import json

from kit import run_tool


def test_reads_the_tempo_of_a_120_bpm_click_track(tmp_path, media):
    out = tmp_path / "bm.json"
    p = run_tool("beatmap.py", media.click120, "--out", out)
    assert p.returncode == 0, p.stderr
    b = json.loads(out.read_text())
    assert abs(b["bpm"] - 120.0) <= 3.0, f"bpm {b['bpm']} is not the metronome's 120"
    assert abs(b["beat"] - 60.0 / b["bpm"]) < 1e-6


def test_beat_grid_and_cut_plan_cover_the_track(tmp_path, media):
    out = tmp_path / "bm.json"
    assert run_tool("beatmap.py", media.click120, "--out", out).returncode == 0
    b = json.loads(out.read_text())
    assert abs(b["duration"] - 8.0) <= 0.05
    assert len(b["beats"]) == int(b["duration"] / b["beat"]), "one beat row per beat in the track"
    assert [x["t"] for x in b["beats"]] == sorted(x["t"] for x in b["beats"])
    cuts = b["cut_plan"]
    assert cuts and cuts == sorted(cuts) and cuts[0] == 0.0
    assert max(cuts) < b["duration"]
    for x in b["beats"]:
        assert 0.0 <= x["rel"] <= 1.0


def test_explicit_bpm_skips_detection(tmp_path, media):
    out = tmp_path / "bm90.json"
    p = run_tool("beatmap.py", media.click120, "--out", out, "--bpm", "90")
    assert p.returncode == 0, p.stderr
    b = json.loads(out.read_text())
    assert b["bpm"] == 90 and abs(b["beat"] - 60 / 90) < 1e-3


def test_refuses_anything_that_is_not_a_wav(tmp_path):
    bad = tmp_path / "song.mp3"
    bad.write_bytes(b"ID3 not really audio")
    p = run_tool("beatmap.py", bad, "--out", tmp_path / "bm.json")
    assert p.returncode != 0
    assert "convert to wav first" in p.stderr, p.stderr
