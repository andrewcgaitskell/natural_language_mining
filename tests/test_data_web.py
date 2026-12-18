"""Checks on the real WEB text in data/ (SPEC.md M1). Skipped until tools/ingest.py has run.

These compare data/ with itself (books.csv against the chapter files) and check structure. They
contain verse IDs only, never verse text, so nothing is quoted from memory (AGENT.md).
"""
import csv
import re
from pathlib import Path

import pytest

from nlm.books import CANON

DATA = Path(__file__).resolve().parent.parent / "data"
WEB = DATA / "text" / "WEB"
pytestmark = pytest.mark.skipif(not WEB.is_dir(), reason="WEB not ingested yet (run tools/ingest.py)")
LINE = re.compile(r"^([1-3]?[A-Z][a-z]+)\.(\d+)\.(\d+)(?: (.+))?$")


def books():
    return list(csv.DictReader(open(DATA / "books.csv", encoding="utf-8")))


def test_all_66_books_in_canonical_order():
    assert [r["osis"] for r in books()] == [osis for _, osis in CANON]
    assert [int(r["order"]) for r in books()] == list(range(1, 67))


def test_books_csv_counts_match_the_chapter_files():
    for r in books():
        files = sorted((WEB / r["osis"]).glob("*.md"), key=lambda p: int(p.stem))
        assert [int(p.stem) for p in files] == list(range(1, int(r["chapters"]) + 1)), r["osis"]
        n = sum(len(p.read_text(encoding="utf-8").splitlines()) for p in files)
        assert n == int(r["verses"]), r["osis"]


def test_every_line_is_a_well_formed_verse_in_order():
    for book_dir in WEB.iterdir():
        for f in book_dir.glob("*.md"):
            last = 0
            for line in f.read_text(encoding="utf-8").splitlines():
                m = LINE.match(line)
                assert m, f"{f}: {line[:60]!r}"
                assert m.group(1) == book_dir.name and int(m.group(2)) == int(f.stem)
                assert int(m.group(3)) > last, f"{f}: verse {m.group(3)} out of order"
                last = int(m.group(3))


@pytest.mark.parametrize("verse_id", ["Gen.1.1", "Ps.23.1", "Luke.10.33", "John.11.35", "Rev.22.21"])
def test_spot_check_verses_exist_with_text(verse_id):
    book, chapter, _ = verse_id.split(".")
    lines = (WEB / book / f"{chapter}.md").read_text(encoding="utf-8").splitlines()
    match = [l for l in lines if l.split(" ", 1)[0] == verse_id]
    assert len(match) == 1 and len(match[0]) > len(verse_id) + 1, verse_id


def test_sources_records_the_download():
    text = (DATA / "SOURCES.md").read_text(encoding="utf-8")
    assert "<!-- WEB start -->" in text and "SHA-256" in text
