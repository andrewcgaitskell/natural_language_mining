import json

import pandas as pd
import pytest

from nlm.journal import Journal


def count_words(words, min_len=0):
    return {w: len(w) for w in words if len(w) >= min_len}


def table(n):
    return pd.DataFrame({"verse_id": [f"Luke.10.{i}" for i in range(n)], "score": range(n)})


def boom():
    raise ValueError("bad input")


def test_run_records_query_and_saves_json(tmp_path):
    j = Journal(tmp_path)
    out = j.run(count_words, ["mercy", "pity"], min_len=5, why="test")
    assert out == {"mercy": 5}
    q = [e for e in j.events() if e["type"] == "query"][0]
    assert q["params"] == {"min_len": 5} and q["args"] == [["mercy", "pity"]]
    assert q["why"] == "test" and q["status"] == "ok" and q["rows"] == 1
    assert j.load(q["id"]) == {"mercy": 5}


def test_dataframe_saved_as_csv_and_reloaded(tmp_path):
    j = Journal(tmp_path)
    j.run(table, 3)
    q = [e for e in j.events() if e["type"] == "query"][0]
    assert q["result_file"].endswith(".csv") and q["rows"] == 3
    pd.testing.assert_frame_equal(j.last(), table(3))


def test_errors_are_recorded_and_raised(tmp_path):
    j = Journal(tmp_path)
    with pytest.raises(ValueError):
        j.run(boom)
    q = [e for e in j.events() if e["type"] == "query"][0]
    assert q["status"] == "error" and "bad input" in q["error"]


def test_new_session_sees_previous_one(tmp_path, capsys):
    j1 = Journal(tmp_path, session_label="monday")
    j1.run(count_words, ["compassion"], why="first look")
    j1.note("try lemma search next")
    j2 = Journal(tmp_path)
    capsys.readouterr()
    j2.where_was_i()
    out = capsys.readouterr().out
    assert "monday" in out and "count_words" in out and "first look" in out
    assert "try lemma search next" in out


def test_rerun_by_name_makes_new_query(tmp_path):
    j = Journal(tmp_path)
    j.run(count_words, ["mercy"], min_len=1)
    qid = [e for e in j.events() if e["type"] == "query"][0]["id"]
    # test functions live in a module pytest imported, so they resolve by name
    assert j.rerun(qid) == {"mercy": 5}
    queries = [e for e in j.events() if e["type"] == "query"]
    assert len(queries) == 2 and queries[1]["why"] == f"rerun of {qid}"


def test_unserialisable_result_and_params_do_not_break(tmp_path):
    j = Journal(tmp_path)
    j.run(lambda x: object(), x=object())
    q = [e for e in j.events() if e["type"] == "query"][0]
    assert q["result_file"] is None and q["saved"] is False
    assert "__repr__" in q["params"]["x"]
    with pytest.raises(ValueError):
        j.load(q["id"])


def test_damaged_last_line_is_skipped(tmp_path):
    j = Journal(tmp_path)
    j.run(count_words, ["a"])
    with open(j.file, "a") as f:
        f.write('{"type": "query", "id": "q-half')  # runtime died mid-write
    j2 = Journal(tmp_path)
    assert any(e["type"] == "damaged" for e in j2.events())
    assert len(j2.history()) == 1


def test_history_filter(tmp_path):
    j = Journal(tmp_path)
    j.run(count_words, ["mercy"])
    j.run(table, 2)
    j.note("about tables")
    h = j.history(contains="table")
    assert list(h["type"]) == ["query", "note"]


def test_where_was_i_shows_positional_args(tmp_path, capsys):
    Journal(tmp_path).run(count_words, ["mercy"])
    j2 = Journal(tmp_path)
    capsys.readouterr()
    j2.where_was_i()
    assert "count_words(['mercy'])" in capsys.readouterr().out
