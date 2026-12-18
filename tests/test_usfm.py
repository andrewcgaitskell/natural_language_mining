from pathlib import Path

import pytest

from nlm import usfm

FIX = Path(__file__).parent / "fixtures"


def book():
    return usfm.parse((FIX / "synthetic_a.usfm").read_text())


def test_ids_and_name():
    b = book()
    assert b.usfm == "GEN" and b.name == "Alpha"


def test_verse_text_keeps_words_and_drops_notes():
    v = {(c, n): t for c, n, t in book().verses}
    assert v[(1, 1)] == "One word here."
    assert v[(1, 2)] == "Two (added) words, spoken words and Name."
    assert v[(1, 3)] == "Line one line two Selah"
    assert v[(2, 1)] == "Chapter two verse one."


def test_headings_and_superscriptions_are_not_verse_text():
    text = " ".join(t for _, _, t in book().verses)
    assert "heading" not in text and "superscription" not in text and "footnote" not in text


def test_removed_things_are_counted():
    r = book().removed
    assert r["f"] == 1 and r["x"] == 1 and r["d"] == 1 and r["attributes"] == 1
    assert r["s1"] == 2 and r["mt1"] == 1


def test_bridges_and_empty_verses_reported():
    b = book()
    assert b.bridges == ["2:2-3"] and b.empty == ["2:4"]
    assert [(c, n) for c, n, _ in b.verses][-2:] == [(2, 2), (2, 4)]


def test_unknown_marker_stops():
    with pytest.raises(usfm.USFMError, match="unknown markers"):
        usfm.parse("\\id GEN\n\\c 1\n\\p\n\\v 1 text \\zzz odd\n")


def test_verse_before_chapter_stops():
    with pytest.raises(usfm.USFMError):
        usfm.parse("\\id GEN\n\\v 1 text\n")
