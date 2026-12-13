"""The fixture marker buys a plan out of seven gates, so it has to be refused where it would be a lie."""
import hashlib, json, os

from kit import load_tool, run_tool


def _plan(tmp_path, title, hash_matches=True, fixture=True):
    wav = str(tmp_path / "track.wav")
    if not os.path.exists(wav):
        open(wav, "wb").write(b"RIFF0000WAVEfake")
    real = hashlib.sha256(open(wav, "rb").read()).hexdigest()
    plan = dict(w=640, h=360, fps=30, audio=wav, audio_start=0.0, ass=str(tmp_path / "l.ass"),
                fontsdir="assets/fonts", grain=0.0, vignette=0.0,
                shots=[dict(image=str(tmp_path / "p.jpg"), dur=1.0, move="push", zoom=0.05,
                            text_zone="tl")],
                lyrics=dict(file=str(tmp_path / "l.txt"),
                            audio_sha256=real if hash_matches else "0" * 64, title=title))
    if fixture:
        plan["fixture"] = True
    path = str(tmp_path / "plan.json")
    json.dump(plan, open(path, "w"))
    return path


def test_the_marker_is_refused_on_a_real_track(tmp_path):
    pg = load_tool("plan_guard.py")
    assert pg.fixture_marker_error(json.load(open(_plan(tmp_path, "Tum Hi Ho"))))
    assert pg.fixture_marker_error(json.load(open(_plan(tmp_path, "stand-in hook")))) is None
    assert pg.fixture_marker_error(json.load(open(_plan(tmp_path, "Tum Hi Ho", hash_matches=False)))) is None
    assert pg.fixture_marker_error(json.load(open(_plan(tmp_path, "Tum Hi Ho", fixture=False)))) is None


def test_make_reel_refuses_the_marker_before_any_stage(tmp_path):
    out = str(tmp_path / "reel.mp4")
    p = run_tool("make_reel.py", _plan(tmp_path, "Tum Hi Ho"), "--out", out)
    assert p.returncode != 0, p.stdout
    assert "REFUSED" in p.stdout + p.stderr
    assert not os.path.exists(out), "a refused plan must not render"


def test_a_fixture_run_exits_three(pipeline_take):
    """3 is the machine-readable "ran but not gated", and it has to be named, not just printed."""
    assert pipeline_take["rc"] == 3, pipeline_take["stdout"][-800:]
    assert "NOT GATED" in pipeline_take["stdout"]
    assert "grade" in pipeline_take["stdout"].split("NOT GATED")[1]


def test_a_gate_refuses_the_marker_too(tmp_path, media):
    """qc is documented as a standalone command: it must refuse a real-track plan marked fixture as well."""
    import hashlib
    wav = str(tmp_path / "song.wav")
    open(wav, "wb").write(b"RIFF0000WAVEfake")
    plan = dict(w=640, h=360, fps=30, audio=wav, audio_start=0.0, ass=str(tmp_path / "l.ass"),
                fontsdir="assets/fonts", grain=0.0, vignette=0.0, fixture=True,
                shots=[dict(image=str(tmp_path / "p.jpg"), dur=1.0, move="push", zoom=0.05,
                            text_zone="tl")],
                lyrics=dict(file=str(tmp_path / "l.txt"), title="Maine Tujhko Dekha",
                            audio_sha256=hashlib.sha256(open(wav, "rb").read()).hexdigest()))
    path = str(tmp_path / "plan.json")
    json.dump(plan, open(path, "w"))
    p = run_tool("qc.py", media.cut_video, "--plan", path)
    assert p.returncode != 0, p.stdout
    assert "fixture" in (p.stdout + p.stderr)
