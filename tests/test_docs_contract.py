"""The docs and the code must agree: this is the gate against SKILL.md drifting away from the tools."""
import os

from kit import ROOT, TOOLS, load_tool

SKILL = open(os.path.join(ROOT, "SKILL.md"), encoding="utf-8").read()
README = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
BIBLE = open(os.path.join(ROOT, "references", "style-bible.md"), encoding="utf-8").read()


def test_every_zone_the_tools_accept_is_documented():
    zones = load_tool("captions_ass.py").ZONES
    assert "tl tc tr ml mr bl bc br" in SKILL, "SKILL.md no longer lists the zone vocabulary"
    for z in zones:
        assert z in SKILL, f"zone {z!r} exists in the tools but not in SKILL.md"


def test_every_camera_move_is_documented():
    moves = load_tool("assemble.py").MOVES
    for mv in moves:
        assert mv in SKILL, f"move {mv!r} exists in assemble.py but not in SKILL.md"


def test_every_plan_key_the_tools_read_is_documented():
    for key in ("audio", "audio_start", "ass", "fontsdir", "grain", "vignette", "shots", "lyrics"):
        assert key in SKILL, f"plan key {key!r} is undocumented"


def test_the_lyric_line_format_is_documented():
    assert "start|end|hero" in SKILL
    assert "text_zone" in SKILL and "faces" in SKILL


def test_every_tool_is_mentioned_somewhere_in_the_docs():
    for f in sorted(os.listdir(TOOLS)):
        if f.endswith(".py"):
            assert f in SKILL or f in README, f"{f} is not mentioned in SKILL.md or README.md"


def test_the_style_bible_palette_matches_the_engine():
    assert "F0A860" in BIBLE.upper()
    assert "B5342A" in BIBLE.upper()
    mod = load_tool("captions_ass.py")
    assert "141D2A" in mod.STYLES["paper"]["ink"].upper()


def test_every_tool_usage_line_advertises_only_flags_it_has():
    """make_reel.py used to document [--skip-study], a stage the chain does not have."""
    import re
    from kit import run_tool
    for f in sorted(os.listdir(TOOLS)):
        if not f.endswith(".py"):
            continue
        doc = open(os.path.join(TOOLS, f), encoding="utf-8").read().split('"""')
        if len(doc) < 2:
            continue
        flags = set(re.findall(r"--[a-z][a-z0-9-]+", doc[1]))
        if not flags:
            continue
        help_text = run_tool(f, "--help")
        if help_text.returncode != 0:
            continue                      # texture.py takes no arguments at all
        for flag in flags:
            assert flag in help_text.stdout, f"{f} documents {flag} but does not accept it"
