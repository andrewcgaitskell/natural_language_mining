"""Parse a USFM book file into plain verse text.

What is kept: the words of each verse, including words inside character styles such as
\\wj (words of Jesus), \\add (translator additions), \\nd (divine name), \\qs (Selah).

What is removed, and reported: footnotes (\\f), cross-references (\\x), headings and titles
(\\s, \\ms, \\mt, \\r, \\d psalm superscriptions, ...), word-level attributes such as Strong's
numbers (\\w word|strong="H1234"\\w*), alternate numbering (\\ca, \\va, \\vp), figures.

Any marker this parser does not know is an error, so nothing is dropped silently.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

# Notes and other inline spans whose whole content is removed.
_DROP_SPANS = ("f", "fe", "ef", "x", "ex", "rq", "fig", "ca", "va", "vp", "cat")
# Character styles: the tags go, the words stay.
_CHAR = {"w", "wj", "add", "nd", "qs", "tl", "sc", "bk", "k", "em", "bd", "it", "bdit", "no",
         "pn", "png", "ord", "sig", "sls", "dc", "qt", "qac", "jmp", "wg", "wh", "wa", "ndx",
         "rb", "lit", "sup", "addpn"}
# Paragraph and poetry markers inside verse text: become a space.
_BODY = {"p", "m", "po", "pr", "cls", "pmo", "pm", "pmc", "pmr", "pi", "pi1", "pi2", "pi3",
         "mi", "nb", "pc", "ph", "ph1", "ph2", "ph3", "b", "q", "q1", "q2", "q3", "q4", "qr",
         "qc", "qa", "qm", "qm1", "qm2", "qm3", "qd", "li", "li1", "li2", "li3", "li4", "lh",
         "lf", "lim", "lim1", "lim2", "pb", "tr", "th1", "th2", "th3", "tc1", "tc2", "tc3",
         "thr1", "thr2", "tcr1", "tcr2", "periph"}
# Headings, titles, identification and introductions: their text is not verse text.
_HEADING = re.compile(
    r"^(id|ide|h|h\d|toc\d|toca\d|rem|sts|usfm|mt\d?|mte\d?|ms\d?|mr|s\d?|sr|r|d|sp|sd\d?|"
    r"cl|cp|cd|imt\d?|is\d?|ip|ipi|im|imi|ipq|imq|ipr|iq\d?|ib|ili\d?|iot|io\d?|iex|imte\d?|ie)$")

_TOKEN = re.compile(r"\\(\+?)([a-z]+\d*)(\*?)")


class USFMError(ValueError):
    pass


@dataclass
class Book:
    usfm: str
    name: str | None
    verses: list[tuple[int, int, str]]  # (chapter, verse, text)
    removed: Counter = field(default_factory=Counter)  # marker -> count, for the record
    bridges: list[str] = field(default_factory=list)   # e.g. "3:13-14"
    empty: list[str] = field(default_factory=list)     # verses with no text


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse(text: str) -> Book:
    removed: Counter = Counter()

    def drop(m):
        removed[m.group(1)] += 1
        return " "

    for tag in _DROP_SPANS:
        text = re.sub(rf"\\\+?({tag})\s.*?\\\+?{tag}\*", drop, text, flags=re.S)
    # word attributes:  \w word|strong="H1"\w*  ->  \w word\w*
    attrs = len(re.findall(r"\|[^\\|]*(?=\\\+?[a-z]+\d*\*)", text))
    if attrs:
        removed["attributes"] += attrs
    text = re.sub(r"\|[^\\|]*(?=\\\+?[a-z]+\d*\*)", "", text)

    m = re.search(r"\\id\s+([A-Z0-9]{3})", text)
    if not m:
        raise USFMError("no \\id line")
    usfm = m.group(1)
    name = None
    for marker in ("toc2", "h"):
        nm = re.search(rf"^\\{marker}\s+(.+)$", text, flags=re.M)
        if nm:
            name = _clean(_TOKEN.sub(" ", nm.group(1)))
            break

    verses: list[tuple[int, int, str]] = []
    bridges, unknown = [], Counter()
    chapter = verse = None
    buf: list[str] = []
    skipping = False

    def flush():
        if chapter is not None and verse is not None:
            verses.append((chapter, verse, _clean("".join(buf))))

    pos = 0
    for tok in _TOKEN.finditer(text):
        if not skipping and verse is not None:
            buf.append(text[pos:tok.start()])
        pos = tok.end()
        name_ = tok.group(2)
        closing = tok.group(3) == "*"
        if not closing and text[pos:pos + 1] == " ":
            pos += 1  # the space after an opening marker is part of the marker, not text
        if name_ in _CHAR:
            continue
        if name_ in ("c", "v"):
            num = re.match(r"\s*(\d+)(?:-(\d+))?[a-z]?\s?", text[pos:])
            if not num:
                raise USFMError(f"\\{name_} without a number near: {text[pos:pos + 40]!r}")
            pos += num.end()
            flush()
            buf, skipping = [], False
            if name_ == "c":
                chapter, verse = int(num.group(1)), None
            else:
                if chapter is None:
                    raise USFMError(f"verse {num.group(1)} before any chapter")
                verse = int(num.group(1))
                if num.group(2):
                    bridges.append(f"{chapter}:{num.group(1)}-{num.group(2)}")
            continue
        if _HEADING.match(name_):
            removed[name_] += 1
            skipping = True
            continue
        if name_ in _BODY:
            buf.append(" ")
            skipping = False
            continue
        unknown[name_] += 1
    if not skipping and verse is not None:
        buf.append(text[pos:])
    flush()

    if unknown:
        raise USFMError(f"{usfm}: unknown markers {dict(unknown)}; add them to nlm/usfm.py "
                        "after checking what they hold")
    empty = [f"{c}:{v}" for c, v, t in verses if not t]
    return Book(usfm, name, verses, removed, bridges, empty)
