"""The docs and the code must agree: this is the gate against SKILL.md drifting away from the tools."""
import os

from kit import ROOT, TOOLS, load_tool

SKILL = open(os.path.join(ROOT, "SKILL.md"), encoding="utf-8").read()
README = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
BIBLE = open(os.path.join(ROOT, "references", "style-bible.md"), encoding="utf-8").read()


def test_every_zone_the_tools_accept_is_documented():
    # The zone vocabulary lives in typo_metrics, which owns the layout; captions_ass reads it from there.
    zones = load_tool("typo_metrics.py").ZONES
    assert "tl tc tr ml mr bl bc br" in SKILL, "SKILL.md no longer lists the zone vocabulary"
    for z in zones:
        assert z in SKILL, f"zone {z!r} exists in the tools but not in SKILL.md"


def test_every_camera_move_is_documented():
    moves = load_tool("assemble.py").MOVES
    for mv in moves:
        assert mv in SKILL, f"move {mv!r} exists in assemble.py but not in SKILL.md"


def test_every_plan_key_the_tools_read_is_documented():
    # layout is read by plan_vertical and by check_vertical (band vs full-bleed); a key the guide teaches and
    # this list ignores is the same hole one level down.
    for key in ("audio", "audio_start", "ass", "fontsdir", "grain", "vignette", "shots", "lyrics", "layout"):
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
        # Only the usage block makes the promise. Prose below it may name another tool's flag.
        block = doc[1].split("usage:", 1)[-1].split("\n\n", 1)[0]
        flags = set(re.findall(r"--[a-z][a-z0-9-]+", block))
        if not flags:
            continue
        help_text = run_tool(f, "--help")
        if help_text.returncode != 0:
            continue                      # texture.py takes no arguments at all
        # A flag may belong to a subcommand rather than the top level (grade.py's --plan is `measure`'s), so a
        # subcommand's help counts as the tool having the flag.
        subs = []
        for group in re.findall(r"\{([a-z0-9,]+)\}", help_text.stdout):
            subs.extend(x for x in group.split(",") if x)
        sub_help = ""
        for name in subs:
            h2 = run_tool(f, name, "--help")
            if h2.returncode == 0:
                sub_help += h2.stdout
        for flag in flags:
            assert flag in help_text.stdout or flag in sub_help, \
                f"{f} documents {flag} but does not accept it"
