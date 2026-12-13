"""qc.py: the ship gate. Every check it claims to run gets a passing case and a failing case.

A gate that cannot fail is not a gate, so each assertion below pairs a clean file with the exact
defect the check exists for.
"""
import json

import pytest

import fixtures_media as F
from kit import parse_qc, run_tool, write_lyrics, write_plan


@pytest.fixture(scope="module")
def env(tmp_path_factory, media):
    d = tmp_path_factory.mktemp("qc")
    e = dict(dir=str(d))
    e["ok"] = F.make_flat_video(str(d / "ok.mp4"), 16.0)
    e["short"] = F.make_flat_video(str(d / "short.mp4"), 12.0)
    e["black"] = F.make_flat_video(str(d / "black.mp4"), 16.0, black=(3.0, 4.0))
    e["quiet"] = F.make_flat_video(str(d / "quiet.mp4"), 16.0, gain_db=-24, loudnorm=False)
    # a real timed lyric track on the 8-phrase fixture song
    out = d / "lyrics8.txt"
    meta = d / "lyrics8.json"
    p = run_tool("vocal_align.py", media.song_take, media.lines_take_path, "--out", out, "--meta", meta)
    assert p.returncode == 0, p.stderr
    e["lyrics8"] = str(out)
    e["meta8"] = json.loads(meta.read_text())
    e["rows8"] = [l.split("|") for l in out.read_text().splitlines() if l.strip()]
    return e


def _plan(tmp_path, media, name="plan.json", shots=None, **extra):
    shots = shots or [dict(image=media.panel, dur=1.6) for _ in range(10)]
    return write_plan(tmp_path / name, shots, w=320, h=180, ass="build/lyrics.ass", **extra)


def test_a_clean_fixture_reel_passes(tmp_path, media, env):
    plan = _plan(tmp_path, media, fixture=True)
    p = run_tool("qc.py", env["ok"], "--plan", plan)
    assert p.returncode == 0, p.stdout + p.stderr
    q = parse_qc(p.stdout)
    assert q["gate"] == "PASS"
    assert q["duration"] == 16.0 and q["shots"] == 10 and q["median"] == 1.6
    assert -17 <= q["lufs"] <= -11
    assert "FIXTURE" in p.stdout, "a fixture plan must say the lyric gate was skipped"


def test_duration_outside_the_band_fails(tmp_path, media, env):
    plan = _plan(tmp_path, media, fixture=True)
    p = run_tool("qc.py", env["short"], "--plan", plan)
    assert p.returncode == 1
    assert "outside 15-20s" in p.stdout, p.stdout


def test_black_frames_fail(tmp_path, media, env):
    """blackdetect reports at info level: read under -v error it silently found nothing."""
    plan = _plan(tmp_path, media, fixture=True)
    p = run_tool("qc.py", env["black"], "--plan", plan)
    assert p.returncode == 1
    assert "black frames" in p.stdout, p.stdout


def test_a_quiet_mix_fails_the_loudness_gate(tmp_path, media, env):
    plan = _plan(tmp_path, media, fixture=True)
    p = run_tool("qc.py", env["quiet"], "--plan", plan)
    assert p.returncode == 1, p.stdout
    assert "loudness" in p.stdout and "outside -17..-11" in p.stdout, p.stdout


def test_a_long_shot_that_is_not_a_held_take_fails(tmp_path, media, env):
    """A shot past the held-take cap is only legitimate when the words change inside it.

    Asserted as the property, not as a band: this test used to pin "outside 0.5-2.6s", which was the old
    band's text and said nothing about WHY a long shot is wrong.
    """
    shots = [dict(image=media.panel, dur=3.0)] + [dict(image=media.panel, dur=1.5) for _ in range(5)]
    plan = _plan(tmp_path, media, fixture=True, shots=shots)
    p = run_tool("qc.py", env["ok"], "--plan", plan)
    assert p.returncode == 1
    assert "held take with the words changing inside it" in p.stdout, p.stdout


def test_a_uniform_slow_plan_fails_the_median_check(tmp_path, media, env):
    shots = [dict(image=media.panel, dur=2.5) for _ in range(5)]
    plan = _plan(tmp_path, media, fixture=True, shots=shots)
    p = run_tool("qc.py", env["ok"], "--plan", plan)
    assert p.returncode == 1
    assert "median shot" in p.stdout, p.stdout


def test_lyrics_timed_for_another_track_fail(tmp_path, media, env):
    plan = _plan(tmp_path, media, audio=media.song_take,
                 lyrics=dict(file=env["lyrics8"], audio_sha256="0" * 64, title="wrong"))
    p = run_tool("qc.py", env["ok"], "--plan", plan)
    assert p.returncode == 1
    assert "DIFFERENT track" in p.stdout, p.stdout


def test_lyrics_that_come_in_early_fail(tmp_path, media, env):
    shifted = write_lyrics(tmp_path / "early.txt",
                           [(max(0.0, float(r[0]) - 0.5), max(0.1, float(r[1]) - 0.5), r[2], r[3])
                            for r in env["rows8"]])
    plan = _plan(tmp_path, media, audio=media.song_take,
                 lyrics=dict(file=shifted, audio_sha256=env["meta8"]["audio_sha256"], title="early"))
    p = run_tool("qc.py", env["ok"], "--plan", plan)
    assert p.returncode == 1
    assert "BEFORE the vocal" in p.stdout, p.stdout


def test_a_plan_with_words_but_no_declared_source_fails(tmp_path, media, env):
    plan = _plan(tmp_path, media, audio=media.song_take)
    p = run_tool("qc.py", env["ok"], "--plan", plan)
    assert p.returncode == 1
    assert "no lyric source declared" in p.stdout, p.stdout


def test_missing_lyrics_file_fails(tmp_path, media, env):
    plan = _plan(tmp_path, media, audio=media.song_take,
                 lyrics=dict(file=str(tmp_path / "gone.txt"),
                             audio_sha256=env["meta8"]["audio_sha256"], title="gone"))
    p = run_tool("qc.py", env["ok"], "--plan", plan)
    assert p.returncode == 1
    assert "lyrics file missing" in p.stdout, p.stdout


def test_audio_start_shifts_the_vocal_into_reel_time(tmp_path, media, env):
    """A hook cut with -ss starts mid-song; the gate must compare reel time to reel time."""
    a0 = 0.5
    rows = [(round(float(r[0]) - a0, 2), round(float(r[1]) - a0, 2), r[2], r[3])
            for r in env["rows8"]]
    shifted = write_lyrics(tmp_path / "reel_time.txt", rows)
    plan = _plan(tmp_path, media, audio=media.song_take, audio_start=a0,
                 lyrics=dict(file=shifted, audio_sha256=env["meta8"]["audio_sha256"], title="reel time"))
    # Cut the shots at their own lyric lines, as the pipeline does: qc now holds a line to the shot(s) drawn
    # for it, and uniform 1.6s cuts against aligned lyrics are a plan that no longer exists.
    assert run_tool("plan_from_lyrics.py", plan, "--lyrics", shifted).returncode == 0
    p = run_tool("qc.py", env["ok"], "--plan", plan)
    # Assert what this test is about - the shift into reel time - not the whole gate: this fixture's line
    # spacing sits outside the study's median band and its lyrics outlast its video, so the style gates
    # reject it by construction. Those gates stay asserted in the tests that own them.
    assert "audio_start=0.5s" in p.stdout, p.stdout
    assert "appears" not in p.stdout and "BEFORE the vocal" not in p.stdout, p.stdout
    assert "does not sit inside the shot(s) drawn for it" not in p.stdout, p.stdout


def test_lyric_gate_passes_a_track_timed_by_the_aligner(tmp_path, media, env):
    plan = _plan(tmp_path, media, audio=media.song_take,
                 lyrics=dict(file=env["lyrics8"], audio_sha256=env["meta8"]["audio_sha256"],
                             title="aligned"))
    # Same reason as the audio_start case: the plan has to be cut at its lyric lines before qc holds each
    # line to the shot that carries it.
    assert run_tool("plan_from_lyrics.py", plan, "--lyrics", env["lyrics8"]).returncode == 0
    p = run_tool("qc.py", env["ok"], "--plan", plan)
    # The lyric gate is what this test names, and it is asserted below on its own numbers. The whole-gate
    # verdict is not: this fixture's line spacing is outside the study's median band and its lyrics run past
    # its video, so the style and coverage gates reject it by construction - they are asserted where a
    # fixture can satisfy them.
    q = parse_qc(p.stdout)
    assert q["lyric_lines"] == 10 and q["phrases"] == 10, p.stdout
    assert -30 <= q["entry_min_ms"] <= 100 and -30 <= q["exit_min_ms"] <= 300, p.stdout
