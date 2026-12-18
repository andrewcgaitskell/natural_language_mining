import csv
import io
import os
import zipfile
from pathlib import Path

import pytest

from tools import ingest

FIX = Path(__file__).parent / "fixtures"


def make_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("engwebp/02-GENsynthetic.usfm", (FIX / "synthetic_a.usfm").read_text())
        z.writestr("engwebp/03-EXOsynthetic.usfm", (FIX / "synthetic_b.usfm").read_text())
        z.writestr("engwebp/00-FRTsynthetic.usfm", "\\id FRT front matter\n\\h Front\n")
        z.writestr("engwebp/copr.htm", "<p>Synthetic copyright statement</p>")
    return buf.getvalue()


def run(tmp_path, **kw):
    return ingest.ingest("WEB", make_zip(), tmp_path / "data", "2026-12-18", **kw)


def test_writes_chapter_files(tmp_path):
    s = run(tmp_path)
    assert (s["books"], s["chapters"], s["verses"]) == (2, 3, 8)
    lines = (tmp_path / "data/text/WEB/Gen/1.md").read_text().splitlines()
    assert lines[0] == "Gen.1.1 One word here."
    assert (tmp_path / "data/text/WEB/Gen/2.md").read_text().splitlines()[-1] == "Gen.2.4"
    assert s["skipped"] == ["FRT"]


def test_books_csv_comes_from_the_text(tmp_path):
    run(tmp_path)
    rows = list(csv.DictReader(open(tmp_path / "data/books.csv")))
    assert rows == [
        {"order": "1", "osis": "Gen", "usfm": "GEN", "name": "Alpha", "chapters": "2", "verses": "6"},
        {"order": "2", "osis": "Exod", "usfm": "EXO", "name": "Beta", "chapters": "1", "verses": "2"},
    ]


def test_sources_entry_and_copyright_file(tmp_path):
    run(tmp_path)
    src = (tmp_path / "data/SOURCES.md").read_text()
    assert "https://ebible.org/Scriptures/engwebp_usfm.zip" in src and "2026-12-18" in src
    assert "Gen 2:2-3" in src and "Gen 2:4" in src and "SHA-256" in src
    assert (tmp_path / "data/sources/WEB/copr.htm").read_text().startswith("<p>Synthetic")


def test_files_are_read_only_and_not_overwritten(tmp_path):
    run(tmp_path)
    f = tmp_path / "data/text/WEB/Gen/1.md"
    assert not os.access(f, os.W_OK) or os.geteuid() == 0  # root ignores permissions
    assert not (f.stat().st_mode & 0o222)
    with pytest.raises(SystemExit, match="already exists"):
        run(tmp_path)
    run(tmp_path, replace=True)
    src = (tmp_path / "data/SOURCES.md").read_text()
    assert src.count("<!-- WEB start -->") == 1


def test_cli_with_local_zip(tmp_path, capsys):
    z = tmp_path / "src.zip"
    z.write_bytes(make_zip())
    assert ingest.main(["--translation", "WEB", "--source-zip", str(z),
                        "--data-dir", str(tmp_path / "data")]) == 0
    assert "2 books, 3 chapters, 8 verses" in capsys.readouterr().out


def test_folders_without_permissions_still_work(tmp_path, monkeypatch):
    # Google Drive in Colab can refuse chmod; ingest must carry on
    def refuse(self, mode):
        raise PermissionError("chmod not supported")
    monkeypatch.setattr(Path, "chmod", refuse)
    s = run(tmp_path)
    assert s["verses"] == 8
    run(tmp_path, replace=True)
