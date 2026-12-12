"""assemble.py: the picture has to move, the audio has to be muxed, and the length must hold."""
import pytest

import fixtures_media as F
from kit import run_tool, stream_info, write_plan


def _shots(tmp_path, n=3, **kw):
    shots = []
    for i in range(n):
        img = str(tmp_path / f"p{i}.jpg")
        F.make_panel(img, w=640, h=360, ink_side="right")
        s = dict(image=img, dur=1.5, move="push", zoom=0.07)
        s.update(kw)
        shots.append(s)
    return shots


def test_renders_the_canvas_and_length_asked_for(tmp_path, media):
    plan = write_plan(tmp_path / "plan.json", _shots(tmp_path), w=640, h=360, fps=30,
                      audio=media.click120, ass="")
    out = tmp_path / "reel.mp4"
    p = run_tool("assemble.py", plan, "--out", out)
    assert p.returncode == 0, p.stderr
    info = stream_info(out)
    assert (info["width"], info["height"]) == (640, 360)
    assert info["fps"] == "30/1"
    assert abs(info["duration"] - 4.5) < 0.15, f"4.5s of shots rendered as {info['duration']}s"
    assert info["has_audio"], "the audio track was not muxed"
    assert abs(info["audio_duration"] - info["duration"]) < 0.2


def test_the_picture_moves_inside_a_shot(tmp_path, media):
    plan = write_plan(tmp_path / "plan.json", _shots(tmp_path, n=1, dur=1.8), w=640, h=360,
                      audio=media.click120, ass="")
    out = tmp_path / "reel.mp4"
    assert run_tool("assemble.py", plan, "--out", out).returncode == 0
    a, b = F.frame(str(out), 0.2), F.frame(str(out), 1.5)
    assert abs(a - b).mean() > 0.5, "two frames of the same shot are identical: it is a still"


def test_smear_entry_does_not_change_the_shot_length(tmp_path, media):
    plain = write_plan(tmp_path / "plain.json", _shots(tmp_path, n=2), w=640, h=360,
                       audio=media.click120, ass="")
    smear = write_plan(tmp_path / "smear.json",
                       _shots(tmp_path, n=2, entry="smear", whip_side="right"), w=640, h=360,
                       audio=media.click120, ass="")
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    assert run_tool("assemble.py", plain, "--out", a).returncode == 0
    assert run_tool("assemble.py", smear, "--out", b).returncode == 0
    assert abs(stream_info(a)["duration"] - stream_info(b)["duration"]) < 0.08


def test_an_unknown_move_still_renders(tmp_path, media):
    plan = write_plan(tmp_path / "plan.json", _shots(tmp_path, n=1, move="wobble"), w=640, h=360,
                      audio=media.click120, ass="")
    p = run_tool("assemble.py", plan, "--out", tmp_path / "reel.mp4")
    assert p.returncode == 0, p.stderr


def test_a_missing_panel_fails_loudly(tmp_path, media):
    shots = [dict(image=str(tmp_path / "gone.jpg"), dur=1.5, move="push")]
    plan = write_plan(tmp_path / "plan.json", shots, w=640, h=360, audio=media.click120, ass="")
    p = run_tool("assemble.py", plan, "--out", tmp_path / "reel.mp4")
    assert p.returncode != 0
    assert "FAILED" in p.stderr, p.stderr
