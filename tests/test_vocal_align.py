"""vocal_align.py: the words are placed on the vocal, and the placement is measured against truth.

The synthetic fixture has known phrase spans, so these tests check the tool's output against the
answer rather than against the tool's own idea of the answer.
"""
import json, os

from kit import run_tool, write_lyrics


def _align(tmp_path, media, lines_path=None, extra=()):
    out = tmp_path / "lyrics.txt"
    meta = tmp_path / "lyrics.json"
    p = run_tool("vocal_align.py", media.song13, lines_path or media.lines13_path,
                 "--out", out, "--meta", meta, *extra)
    return p, out, meta


def test_finds_every_phrase_at_the_designed_onset(tmp_path, media):
    p, out, meta = _align(tmp_path, media)
    assert p.returncode == 0, p.stderr
    m = json.loads(meta.read_text())
    assert m["phrases"] == len(media.spans13) == 13
    assert m["lines"] == 13
    onset_err = max(abs(a - s[0]) * 1000 for a, s in zip(m["onsets"], media.spans13))
    offset_err = max(abs(a - s[1]) * 1000 for a, s in zip(m["offsets"], media.spans13))
    assert onset_err <= 60, f"worst onset {onset_err:.0f} ms off the designed start"
    assert offset_err <= 80, f"worst offset {offset_err:.0f} ms off the designed end"


def test_output_is_the_documented_four_field_format(tmp_path, media):
    p, out, _ = _align(tmp_path, media)
    assert p.returncode == 0, p.stderr
    rows = [l.split("|") for l in out.read_text().splitlines() if l.strip()]
    assert len(rows) == 13
    prev_end = -1.0
    for i, r in enumerate(rows):
        assert len(r) == 4, f"line {i} is not start|end|hero|rest: {r}"
        st, en = float(r[0]), float(r[1])
        assert 0.0 <= st < en, f"line {i} has no positive span: {st}..{en}"
        assert st >= prev_end - 0.01, f"line {i} starts before line {i-1} ends"
        assert r[2].strip(), f"line {i} has no hero word"
        prev_end = en


def test_meta_records_the_hash_of_the_track_it_was_timed_on(tmp_path, media):
    from kit import sha256
    p, out, meta = _align(tmp_path, media)
    assert p.returncode == 0, p.stderr
    m = json.loads(meta.read_text())
    assert m["audio_sha256"] == sha256(media.song13)
    for key in ("song", "phrases", "lines", "method", "boundaries", "onsets", "offsets"):
        assert key in m, f"meta is missing {key}"
    assert len(m["boundaries"]) == 12


def test_refuses_a_line_list_that_does_not_match_the_sung_phrases(tmp_path, media):
    bad = write_lyrics(tmp_path / "short.txt", [f"Only line {i} here" for i in range(12)])
    p, out, _ = _align(tmp_path, media, bad)
    assert p.returncode != 0, "a 12-line list for a 13-phrase track must not be accepted"
    assert "13 sung phrases" in p.stderr and "12 lyric lines" in p.stderr, p.stderr
    assert not out.exists(), "no timed file should be written when the count is wrong"


def test_hero_is_at_most_two_words_and_the_line_survives_the_split(tmp_path, media):
    p, out, _ = _align(tmp_path, media)
    assert p.returncode == 0, p.stderr
    rows = [l.split("|") for l in out.read_text().splitlines() if l.strip()]
    for src, r in zip(media.lines13, rows):
        hero, rest = r[2], r[3]
        assert len(hero.split()) <= 2, f"hero '{hero}' is more than two words"
        assert " ".join((hero + " " + rest).split()) == " ".join(src.split()), \
            f"{src!r} came back as {hero!r} + {rest!r}"


def test_lead_and_tail_are_the_only_deliberate_offsets(tmp_path, media):
    p, out, meta = _align(tmp_path, media, extra=("--lead", "0.10", "--tail", "0.20"))
    assert p.returncode == 0, p.stderr
    m = json.loads(meta.read_text())
    rows = [l.split("|") for l in out.read_text().splitlines() if l.strip()]
    for i, (r, on, off) in enumerate(zip(rows, m["onsets"], m["offsets"])):
        assert abs(float(r[0]) - (on + 0.10)) <= 0.011, f"line {i} start ignores --lead"
        if i + 1 < len(rows):
            assert float(r[1]) <= float(rows[i + 1][0]) - 0.019, \
                f"line {i} runs into the next line"
        else:
            assert abs(float(r[1]) - (off + 0.20)) <= 0.011, f"last line end ignores --tail"


def test_the_song_flag_becomes_the_meta_title(tmp_path, media):
    """--song used to be dead: meta.title was always the file path, whatever was passed."""
    out, meta = tmp_path / "l.txt", tmp_path / "l.json"
    p = run_tool("vocal_align.py", media.song13, media.lines13_path, "--out", out,
                 "--meta", meta, "--song", "Maine Tujhko Dekha")
    assert p.returncode == 0, p.stderr
    m = json.loads(meta.read_text())
    assert m["title"] == "Maine Tujhko Dekha"
    assert m["song"] == media.song13, "the flag must not clobber the track path"


def test_the_title_falls_back_to_the_track_name(tmp_path, media):
    out, meta = tmp_path / "l.txt", tmp_path / "l.json"
    p = run_tool("vocal_align.py", media.song13, media.lines13_path, "--out", out, "--meta", meta)
    assert p.returncode == 0, p.stderr
    assert json.loads(meta.read_text())["title"] == os.path.basename(media.song13)
