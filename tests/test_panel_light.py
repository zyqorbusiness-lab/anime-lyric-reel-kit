"""The panel lighting pass: a cloud the set already drew, lifted, and nothing else touched.

The grade gate's shoulder is carried by near-white area, and the panels do not have enough of it. The pass
that adds it has to be surgical: a pasted cloud lifted to the target luma, with every pixel outside that cloud
exactly as it was, because the alternative (a luminance lift over the whole panel) whitens bare skin - in this
style skin IS paper - and a soft patch of light reads as a bloom.
"""
import numpy as np
from PIL import Image, ImageDraw

from kit import load_tool


def rel_y(rgb):
    # grade lives in tools/, which kit.load_tool puts on sys.path; importing it at module level would fail
    # before any test runs.
    return load_tool("grade.py").rel_y(rgb)


def _paper_panel(path, w=640, h=360, value=(237, 165, 93)):
    im = Image.new("RGB", (w, h), value)
    d = ImageDraw.Draw(im)
    d.line([(0, int(0.55 * h)), (w, int(0.55 * h))], fill=(26, 21, 18), width=2)   # a horizon, as ink
    im.save(path)
    return str(path)


def _cloud(path, w=95, h=52):
    """A stand-in cloud: dark outline, paper-ish fill, stipple. Same shape the real sprite has."""
    im = Image.new("RGB", (w, h), (237, 165, 93))
    d = ImageDraw.Draw(im)
    d.ellipse([1, 1, w - 2, h - 2], fill=(240, 236, 214), outline=(26, 21, 18), width=2)
    for x in range(8, w - 8, 9):
        d.point((x, h - 10), fill=(60, 50, 40))
    im.save(path)
    return str(path)


def test_the_cloud_is_lifted_and_nothing_else_moves(tmp_path):
    panel = _paper_panel(tmp_path / "panel.png")
    sprite = _cloud(tmp_path / "cloud.png")
    mod = load_tool("panel_light.py")

    before = Image.open(panel).convert("RGB")
    after = mod.light(before, Image.open(sprite), (0.55, 0.10), mirror=False, peak=0.97)

    y0 = rel_y(np.asarray(before, dtype=np.float64) / 255.0)
    y1 = rel_y(np.asarray(after, dtype=np.float64) / 255.0)
    assert np.percentile(y1, 99) > np.percentile(y0, 99) + 0.1, "the pasted cloud did not raise the p99"
    assert np.percentile(y1, 99) >= 0.895, "the lift did not reach the study's shoulder floor"

    # Outside the pasted cloud the pixels must be identical: the pass adds light, it does not re-light the art.
    a0 = np.asarray(before)
    a1 = np.asarray(after)
    mask = np.ones(a0.shape[:2], dtype=bool)
    mask[int(0.10 * a0.shape[0]):int(0.10 * a0.shape[0]) + 52, int(0.55 * a0.shape[1]):int(0.55 * a0.shape[1]) + 95] = False
    assert np.array_equal(a0[mask], a1[mask]), "the pass changed pixels outside the cloud it pasted"


def test_a_cloud_that_runs_off_the_panel_is_refused(tmp_path):
    panel = _paper_panel(tmp_path / "panel.png")
    sprite = _cloud(tmp_path / "cloud.png")
    mod = load_tool("panel_light.py")
    import pytest
    with pytest.raises(SystemExit):
        mod.light(Image.open(panel), Image.open(sprite), (0.95, 0.10))
    with pytest.raises(SystemExit):
        mod.light(Image.open(panel), Image.open(sprite), (0.10, 0.95))
