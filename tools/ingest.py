"""Stage 0: download a public-domain translation and write it into data/ (SPEC.md sections 4 and 6).

    .venv/bin/python tools/ingest.py --translation WEB

Needs the internet, so run it in Colab with colab/pipeline.ipynb. It:

1. downloads the source zip into cache/downloads/ and records its SHA-256;
2. parses every book (nlm/usfm.py) and writes data/text/<translation>/<Book>/<chapter>.md,
   one verse per line: "<verse_id> <text>";
3. for the base translation (WEB), writes data/books.csv from the text itself: order, codes,
   name, chapter count, verse count;
4. writes the source's entry in data/SOURCES.md: URL, licence, retrieval date, checksum, what
   was removed, verse bridges and empty verses; and keeps the source's own copyright file in
   data/sources/<translation>/;
5. makes the files it wrote read-only.

It refuses to overwrite a translation already in data/ unless given --replace. A source with an
unknown marker, an unknown book or a licence that is not recorded stops the run.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import os
import re
import shutil
import stat
import sys
import urllib.request
import zipfile
from pathlib import Path

from nlm import usfm
from nlm.books import ORDER, USFM_TO_OSIS

# Every source must be listed here, with its licence, before it can be ingested (SPEC.md §10).
SOURCES = {
    "WEB": {
        "name": "World English Bible",
        "url": "https://ebible.org/Scriptures/engwebp_usfm.zip",
        "licence": "Public domain. \"World English Bible\" is a trademark of eBible.org.",
        "licence_url": "https://ebible.org/engwebp/copyright.htm",
        "base": True,  # the versification base and the source of data/books.csv (SPEC.md §5)
    },
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, cache: Path) -> tuple[bytes, Path]:
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / url.rsplit("/", 1)[-1]
    print(f"Downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "natural_language_mining-ingest"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    target.write_bytes(data)
    return data, target


def _chmod(p: Path, mode: int) -> None:
    try:
        p.chmod(mode)
    except OSError:
        pass  # some folders (e.g. Google Drive in Colab) don't support permissions


def _writable(path: Path) -> None:
    for p in [path, *path.rglob("*")] if path.is_dir() else [path]:
        if p.exists():
            _chmod(p, p.stat().st_mode | stat.S_IWUSR)


def _read_only(paths: list[Path]) -> None:
    for p in paths:
        _chmod(p, p.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def _write(path: Path, text: str, written: list[Path]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        _writable(path)
    path.write_text(text, encoding="utf-8")
    written.append(path)


def ingest(translation: str, zip_bytes: bytes, data_dir: Path, retrieved: str,
           replace: bool = False) -> dict:
    src = SOURCES[translation]
    out_dir = data_dir / "text" / translation
    if out_dir.exists():
        if not replace:
            raise SystemExit(f"{out_dir} already exists. data/ is read-only: use --replace only "
                             "if you mean to re-ingest, and say why in the commit.")
        _writable(out_dir)
        shutil.rmtree(out_dir)

    books, skipped, copyright_files = [], [], {}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        for info in sorted(z.infolist(), key=lambda i: i.filename):
            name = info.filename.rsplit("/", 1)[-1]
            if re.search(r"copr|copyright|licen[cs]e", name, re.I):
                copyright_files[name] = z.read(info)
            if not name.lower().endswith((".usfm", ".sfm")):
                continue
            book = usfm.parse(z.read(info).decode("utf-8-sig"))
            if book.usfm not in USFM_TO_OSIS:
                skipped.append(book.usfm)  # front matter, glossary, or books outside the canon
                continue
            books.append(book)
    if not books:
        raise SystemExit("no USFM books found in the download")
    books.sort(key=lambda b: ORDER[USFM_TO_OSIS[b.usfm]])

    written: list[Path] = []
    rows, removed, bridges, empty = [], {}, [], []
    for b in books:
        osis = USFM_TO_OSIS[b.usfm]
        chapters: dict[int, list[str]] = {}
        seen = set()
        for c, v, text in b.verses:
            if (c, v) in seen:
                raise SystemExit(f"{osis} {c}:{v} appears twice")
            seen.add((c, v))
            chapters.setdefault(c, []).append(f"{osis}.{c}.{v} {text}".rstrip())
        for c, lines in chapters.items():
            _write(out_dir / osis / f"{c}.md", "\n".join(lines) + "\n", written)
        rows.append({"order": ORDER[osis], "osis": osis, "usfm": b.usfm, "name": b.name or "",
                     "chapters": len(chapters), "verses": len(b.verses)})
        for k, n in b.removed.items():
            removed[k] = removed.get(k, 0) + n
        bridges += [f"{osis} {x}" for x in b.bridges]
        empty += [f"{osis} {x}" for x in b.empty]

    if src.get("base"):
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        _write(data_dir / "books.csv", buf.getvalue(), written)

    for fname, content in copyright_files.items():
        _write(data_dir / "sources" / translation / fname,
               content.decode("utf-8", errors="replace"), written)

    summary = {
        "books": len(rows), "chapters": sum(r["chapters"] for r in rows),
        "verses": sum(r["verses"] for r in rows), "skipped": skipped, "removed": removed,
        "bridges": bridges, "empty": empty, "copyright_files": sorted(copyright_files),
    }
    _write_sources_entry(data_dir / "SOURCES.md", translation, src, retrieved,
                         sha256(zip_bytes), summary, written)
    _read_only([p for p in written if p.name != "SOURCES.md"])
    return summary


def _write_sources_entry(path: Path, translation: str, src: dict, retrieved: str, digest: str,
                         s: dict, written: list[Path]) -> None:
    start, end = f"<!-- {translation} start -->", f"<!-- {translation} end -->"
    removed = ", ".join(f"\\{k} ×{n}" if k != "attributes" else f"word attributes ×{n}"
                        for k, n in sorted(s["removed"].items())) or "nothing"
    entry = f"""{start}
## {translation}: {src['name']}

| | |
|---|---|
| URL | {src['url']} |
| Licence | {src['licence']} |
| Licence page | {src['licence_url']} |
| Upstream copyright file | {', '.join(f'`data/sources/{translation}/{f}`' for f in s['copyright_files']) or 'none in the download: check the licence page'} |
| Retrieved | {retrieved} |
| SHA-256 of download | `{digest}` |
| Written by | `tools/ingest.py` |
| Books, chapters, verses | {s['books']}, {s['chapters']}, {s['verses']} |
| Books in the download not ingested | {', '.join(s['skipped']) or 'none'} |
| Removed from the text | {removed} |
| Verse bridges (keyed by first verse) | {', '.join(s['bridges']) or 'none'} |
| Verses with no text | {', '.join(s['empty']) or 'none'} |

Normalisation: footnotes, cross-references, headings, psalm superscriptions (`\\d`) and word
attributes removed; character styles (words of Jesus, translator additions, divine name)
kept as plain text; whitespace collapsed. No words changed.
{end}"""
    header = "# Sources\n\nEvery input in `data/`, written by `tools/ingest.py`. Do not edit by hand.\n"
    text = path.read_text(encoding="utf-8") if path.exists() else header
    if start in text:
        text = re.sub(re.escape(start) + r".*?" + re.escape(end), lambda _: entry, text, flags=re.S)
    else:
        text = text.rstrip("\n") + "\n\n" + entry + "\n"
    _write(path, text, written)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--translation", required=True, choices=sorted(SOURCES))
    ap.add_argument("--data-dir", default="data", type=Path)
    ap.add_argument("--cache-dir", default="cache/downloads", type=Path)
    ap.add_argument("--source-zip", type=Path,
                    help="use this local zip instead of downloading (for tests or re-runs)")
    ap.add_argument("--replace", action="store_true",
                    help="re-ingest a translation already in data/")
    a = ap.parse_args(argv)

    if a.source_zip:
        data = a.source_zip.read_bytes()
    else:
        data, _ = download(SOURCES[a.translation]["url"], a.cache_dir)
    retrieved = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    s = ingest(a.translation, data, a.data_dir, retrieved, a.replace)
    print(f"{a.translation}: {s['books']} books, {s['chapters']} chapters, {s['verses']} verses")
    for key in ("skipped", "bridges", "empty"):
        if s[key]:
            print(f"  {key}: {', '.join(s[key])}")
    print(f"  licence: {SOURCES[a.translation]['licence']}")
    print("  Check data/SOURCES.md and the upstream copyright file before committing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
