"""A research journal: every query you run is recorded, so you can pick up where you left off.

Typical use in Colab::

    from nlm.journal import Journal
    j = Journal.open()            # Google Drive if mounted, else ./journal
    j.where_was_i()               # what you did last time

    hits = j.run(search_keyword, terms=["compassion", "mercy"], translation="WEB",
                 why="first pass on compassion terms")
    j.note("Mercy brings in many legal texts; try excluding Leviticus")

    j.history()                   # recent queries
    old = j.load("q-20261218-101502-3fa1")   # a past result, without re-running
    j.rerun("q-20261218-101502-3fa1")        # run it again with the same settings

Everything goes in one folder::

    journal.jsonl        one line per event: session start, query, note (append-only)
    results/<id>.csv     a query's result, if it is a table (pandas DataFrame)
    results/<id>.json    a query's result, if it is plain data (lists, dicts, numbers, text)

The journal is plain files, so it can be read without this library: open journal.jsonl in any
text editor, or the result CSVs in Google Sheets.
"""

from __future__ import annotations

import datetime as _dt
import importlib
import json
import os
import platform
import secrets
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

DRIVE_ROOT = Path("/content/drive/MyDrive/natural_language_mining/journal")
LOCAL_ROOT = Path("journal")


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _new_id(prefix: str) -> str:
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{prefix}-{stamp}-{secrets.token_hex(2)}"


def _jsonable(value: Any) -> Any:
    """Return value if it survives JSON, else a readable stand-in that says it was converted."""
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        if isinstance(value, dict):
            return {str(k): _jsonable(v) for k, v in value.items()}
        if isinstance(value, (list, tuple, set)):
            return [_jsonable(v) for v in value]
        return {"__repr__": repr(value)[:500]}


def _library_commit() -> str | None:
    """The git commit of the library in use, so a result can be traced to the code that made it."""
    here = Path(__file__).resolve().parent
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=here, capture_output=True,
                           text=True, timeout=5)
        if r.returncode != 0:
            return None
        commit = r.stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", str(here)], cwd=here,
                               capture_output=True, text=True, timeout=5).stdout.strip()
        return commit + ("+uncommitted" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return None


def _func_name(fn: Callable) -> str:
    return f"{getattr(fn, '__module__', '?')}.{getattr(fn, '__qualname__', repr(fn))}"


def _resolve(name: str) -> Callable:
    # qualname may contain dots (Class.method); walk back until a module imports
    parts = name.split(".")
    for i in range(len(parts) - 1, 0, -1):
        try:
            obj: Any = importlib.import_module(".".join(parts[:i]))
        except ImportError:
            continue
        for attr in parts[i:]:
            obj = getattr(obj, attr)
        return obj
    raise LookupError(f"cannot import {name}")


class Journal:
    """An append-only record of queries, results and notes in one folder."""

    def __init__(self, root: str | os.PathLike, session_label: str | None = None):
        self.root = Path(root)
        self.results = self.root / "results"
        self.results.mkdir(parents=True, exist_ok=True)
        self.file = self.root / "journal.jsonl"
        self.session = _new_id("s")
        self._write({
            "type": "session", "id": self.session, "time": _now(),
            "label": session_label, "library_commit": _library_commit(),
            "python": platform.python_version(), "platform": platform.platform(),
            "colab": Path("/content").is_dir() and "COLAB_RELEASE_TAG" in os.environ,
        })

    # ---------------------------------------------------------------- opening

    @classmethod
    def open(cls, root: str | os.PathLike | None = None, session_label: str | None = None) -> "Journal":
        """Open the journal. With no root: Google Drive if mounted, otherwise ./journal."""
        if root is None:
            drive = Path("/content/drive/MyDrive")
            root = DRIVE_ROOT if drive.is_dir() else LOCAL_ROOT
            if root == LOCAL_ROOT:
                print("Google Drive is not mounted: journal is in ./journal and will be lost "
                      "when this runtime ends.")
        j = cls(root, session_label)
        print(f"Journal: {j.root}  (session {j.session})")
        return j

    # ---------------------------------------------------------------- writing

    def _write(self, event: dict) -> None:
        line = json.dumps(_jsonable(event), ensure_ascii=False)
        with open(self.file, "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())

    def _save_result(self, qid: str, result: Any) -> tuple[str | None, dict]:
        info: dict = {"result_type": type(result).__name__}
        if hasattr(result, "to_csv") and hasattr(result, "shape"):  # pandas DataFrame
            path = self.results / f"{qid}.csv"
            result.to_csv(path, index=False)
            info["rows"], info["columns"] = int(result.shape[0]), list(map(str, result.columns))
            return path.name, info
        try:
            text = json.dumps(result, ensure_ascii=False, indent=1)
        except (TypeError, ValueError):
            info["preview"] = repr(result)[:300]
            info["saved"] = False  # not reloadable: rerun instead
            return None, info
        path = self.results / f"{qid}.json"
        path.write_text(text, encoding="utf-8")
        if isinstance(result, (list, dict)):
            info["rows"] = len(result)
        return path.name, info

    def run(self, fn: Callable, *args: Any, why: str | None = None, **params: Any) -> Any:
        """Run fn(*args, **params), record it and its result, and return the result.

        `why` is your own note on the purpose of the query; it is not passed to fn.
        """
        qid = _new_id("q")
        event = {"type": "query", "id": qid, "session": self.session, "time": _now(),
                 "function": _func_name(fn), "args": list(args), "params": params, "why": why}
        started = time.perf_counter()
        try:
            result = fn(*args, **params)
        except Exception as exc:
            event.update(status="error", error=f"{type(exc).__name__}: {exc}",
                         seconds=round(time.perf_counter() - started, 3))
            self._write(event)
            raise
        event["seconds"] = round(time.perf_counter() - started, 3)
        event["result_file"], info = self._save_result(qid, result)
        event.update(status="ok", **info)
        self._write(event)
        print(f"[{qid}] {event['function'].rsplit('.', 1)[-1]}"
              + (f": {info['rows']} rows" if "rows" in info else ""))
        return result

    def note(self, text: str, about: str | None = None) -> None:
        """Write a note. `about` can be a query id the note refers to."""
        self._write({"type": "note", "session": self.session, "time": _now(),
                     "text": text, "about": about})

    # ---------------------------------------------------------------- reading

    def events(self) -> list[dict]:
        if not self.file.exists():
            return []
        out = []
        with open(self.file, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    # a half-written last line (runtime died mid-write) is skipped, not fatal
                    out.append({"type": "damaged", "line": n})
        return out

    def get(self, qid: str) -> dict:
        for e in reversed(self.events()):
            if e.get("type") == "query" and e.get("id") == qid:
                return e
        raise KeyError(f"no query {qid} in {self.file}")

    def history(self, n: int = 20, contains: str | None = None, include_notes: bool = True):
        """Recent queries (and notes), newest last. As a DataFrame if pandas is installed."""
        rows = []
        for e in self.events():
            if e.get("type") == "query" or (include_notes and e.get("type") == "note"):
                blob = json.dumps(e, ensure_ascii=False).lower()
                if contains and contains.lower() not in blob:
                    continue
                rows.append({
                    "time": e.get("time"), "id": e.get("id", ""), "type": e["type"],
                    "what": (e.get("function", "").rsplit(".", 1)[-1] if e["type"] == "query"
                             else e.get("text", "")),
                    "params": e.get("params", "") if e["type"] == "query" else e.get("about") or "",
                    "why": e.get("why") or "", "rows": e.get("rows"),
                    "status": e.get("status", ""),
                })
        rows = rows[-n:]
        try:
            import pandas as pd
            return pd.DataFrame(rows)
        except ImportError:
            return rows

    def load(self, qid: str) -> Any:
        """Load a saved result without re-running the query."""
        e = self.get(qid)
        name = e.get("result_file")
        if not name:
            raise ValueError(f"{qid} has no saved result ({e.get('status')}); use rerun()")
        path = self.results / name
        if path.suffix == ".csv":
            import pandas as pd
            return pd.read_csv(path)
        return json.loads(path.read_text(encoding="utf-8"))

    def last(self) -> Any:
        """The most recent saved result."""
        for e in reversed(self.events()):
            if e.get("type") == "query" and e.get("result_file"):
                return self.load(e["id"])
        raise LookupError("no saved results yet")

    def rerun(self, qid: str, fn: Callable | None = None, why: str | None = None) -> Any:
        """Run a past query again with the same settings, as a new recorded query.

        Library functions are found by name. For a function defined in the notebook,
        pass it as fn.
        """
        e = self.get(qid)
        fn = fn or _resolve(e["function"])
        return self.run(fn, *e.get("args", []), why=why or f"rerun of {qid}", **e.get("params", {}))

    def where_was_i(self, sessions: int = 1, n: int = 15) -> None:
        """Print what happened in your last session(s) before this one."""
        events = self.events()
        starts = [e for e in events if e.get("type") == "session" and e["id"] != self.session]
        if not starts:
            print("No earlier sessions: this is the first.")
            return
        wanted = {s["id"] for s in starts[-sessions:]}
        first = starts[-sessions]
        print(f"Last session started {first['time']}"
              + (f" ({first['label']})" if first.get("label") else "")
              + (f", library {first['library_commit'][:10]}" if first.get("library_commit") else ""))
        recent = [e for e in events if e.get("session") in wanted][-n:]
        if not recent:
            print("  (nothing was run in it)")
        for e in recent:
            if e["type"] == "query":
                p = ", ".join([repr(a) for a in e.get("args") or []]
                              + [f"{k}={v!r}" for k, v in (e.get("params") or {}).items()])
                p = p if len(p) <= 120 else p[:117] + "..."
                size = f" -> {e['rows']} rows" if e.get("rows") is not None else ""
                flag = "" if e.get("status") == "ok" else f"  [{e.get('status')}: {e.get('error', '')}]"
                print(f"  {e['time'][11:16]}  {e['id']}  {e['function'].rsplit('.', 1)[-1]}({p}){size}{flag}")
                if e.get("why"):
                    print(f"          why: {e['why']}")
            elif e["type"] == "note":
                print(f"  {e['time'][11:16]}  note: {e['text']}")
        damaged = sum(1 for e in events if e.get("type") == "damaged")
        if damaged:
            print(f"  ({damaged} damaged line(s) skipped in {self.file.name})")
