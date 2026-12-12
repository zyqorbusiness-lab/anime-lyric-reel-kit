"""texture.py: the procedural overlays are deterministic and the size asked for."""
import numpy as np
from PIL import Image

from kit import run_tool


def test_speedlines_are_transparent_overlay_of_the_right_size(tmp_path):
    out = tmp_path / "sl.png"
    p = run_tool("texture.py", "speedlines", out, "640", "360")
    assert p.returncode == 0, p.stderr
    im = Image.open(out)
    assert im.size == (640, 360) and im.mode == "RGBA"
    alpha = np.asarray(im)[:, :, 3]
    assert (alpha > 0).mean() > 0.02, "the overlay is empty"


def test_same_seed_same_texture(tmp_path):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    assert run_tool("texture.py", "speedlines", a).returncode == 0
    assert run_tool("texture.py", "speedlines", b).returncode == 0
    assert a.read_bytes() == b.read_bytes()


def test_halftone_covers_the_frame(tmp_path):
    out = tmp_path / "ht.png"
    p = run_tool("texture.py", "halftone", out, "320", "180")
    assert p.returncode == 0, p.stderr
    im = Image.open(out)
    assert im.size == (320, 180)
    assert (np.asarray(im)[:, :, 3] > 0).any()
