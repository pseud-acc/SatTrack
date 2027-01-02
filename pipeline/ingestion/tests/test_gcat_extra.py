"""GCAT's people tables and auxiliary catalogue (D-156): a good file is landed with its own date, and nothing that goes wrong
with one raises, replaces the last good copy or lets people tables of two issues mix. No network: each address answers here."""
from __future__ import annotations

import contextlib
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import requests  # noqa: F401 - the tests' environment has none
except ImportError:
    sys.modules["requests"] = SimpleNamespace(Session=None, RequestException=OSError)
from sattrack_ingest import extractors, raw_writer  # noqa: E402
from sattrack_ingest.config import GCAT_EXTRA_FILES, RunContext  # noqa: E402

PEOPLE = {"rides", "segments", "astro", "missions"}
ROWS = 3


def page(f, rows=ROWS, drop=None, updated="# Updated 2026 Dec 25 1114:13", mark="a"):
    cols = [c for c in f.columns if c != drop]
    return "\n".join(["#" + "\t".join(cols), *([updated] if updated else []), "#", "# A heading",
                      *("\t".join(f"{mark}{i}{c}" for c in cols) for i in range(rows))]) + "\n"


@pytest.fixture
def site(monkeypatch, tmp_path):
    """{table: what its address answers}: a page's text, an HTTP status or an exception. `asked` lists the addresses read."""
    held = {f.table: page(f) for f in GCAT_EXTRA_FILES}
    by_url = {f.url: f.table for f in GCAT_EXTRA_FILES}
    asked = []

    def get(session, url):
        asked.append(by_url[url])
        answer = held[by_url[url]]
        if isinstance(answer, Exception):
            raise answer
        return (SimpleNamespace(status_code=answer, content=b"") if isinstance(answer, int) else
                SimpleNamespace(status_code=200, content=answer.encode())), 0
    # its own stand-in: whichever test file ran first may have left another one
    monkeypatch.setattr(extractors, "requests", SimpleNamespace(Session=contextlib.nullcontext, RequestException=OSError))
    monkeypatch.setattr(extractors, "_get", get)
    monkeypatch.setattr(raw_writer, "RAW_HISTORY_DIR", tmp_path)
    monkeypatch.setattr(extractors, "GCAT_EXTRA_FILES", [SimpleNamespace(**{**vars(f), "min_rows": ROWS}) for f in GCAT_EXTRA_FILES])
    monkeypatch.setattr(extractors.audit, "record_call", lambda *a, **k: None)
    return SimpleNamespace(held=held, asked=asked)


@pytest.fixture
def con():
    with duckdb.connect() as c:
        yield c


def run(con):
    return extractors.ingest_gcat_extra(con, None, RunContext("run_test", datetime.now(timezone.utc).isoformat()))


def first(con, table):
    return con.execute(f"select * exclude (_loaded_at) from raw_jsr.{table} order by 1").fetchall()


def age(con):
    for f in GCAT_EXTRA_FILES:
        con.execute(f"update raw_jsr.{f.table} set _loaded_at = '2026-12-01T00:00:00+00:00'")


def test_each_file_is_landed_with_its_own_date_and_asked_for_once_a_day(con, site):
    assert run(con) == {f.table: ROWS for f in GCAT_EXTRA_FILES}
    for f in GCAT_EXTRA_FILES:
        have = [r[0] for r in con.execute(f"select column_name from (describe raw_jsr.{f.table})").fetchall()]
        assert set(f.columns) <= set(have)
        assert con.execute(f"select distinct cast(_source_updated_at as timestamptz) = timestamptz '2026-12-25 11:14:13+00' from raw_jsr.{f.table}").fetchall() == [(True,)]
    assert con.execute("select min(No) from raw_jsr.astro").fetchone() == ("a0No",)      # GCAT's '#' is not part of the name
    site.asked.clear()
    assert set(run(con).values()) == {"skipped_fresh"} and site.asked == []


@pytest.mark.parametrize("problem, said", [
    ("down", "ConnectionError"), ("refused", "HTTP 403"), ("column", "no column ID"), ("short", "only 2 rows"), ("undated", "Updated")])
def test_a_bad_people_file_keeps_all_four_as_they_were(con, site, problem, said):
    run(con)
    age(con)
    before = {t: first(con, t) for t in PEOPLE}
    for f in GCAT_EXTRA_FILES:
        site.held[f.table] = page(f, mark="b")
    f = next(f for f in GCAT_EXTRA_FILES if f.table == "segments")
    site.held["segments"] = {"down": ConnectionError("no answer"), "refused": 403, "column": page(f, drop="ID"), "short": page(f, rows=2),
                             "undated": page(f, updated=None)}[problem]
    out = run(con)
    assert out["stage_status"] == "warn" and "segments" in out["reason"] and said in out["reason"]
    assert {t: first(con, t) for t in PEOPLE} == before                         # never rides of one issue and segments of another
    assert out["auxcat"] == ROWS and first(con, "auxcat")[0][0] == "b0JCAT"     # the catalogue doesn't wait for them


def test_before_the_first_good_copy_an_empty_table_stands_in(con, site):
    for t in site.held:
        site.held[t] = 404
    assert run(con)["stage_status"] == "warn"
    for f in GCAT_EXTRA_FILES:
        assert con.execute(f"select count(*) from raw_jsr.{f.table}").fetchone() == (0,)
    site.held.update({f.table: page(f) for f in GCAT_EXTRA_FILES})
    assert run(con) == {f.table: ROWS for f in GCAT_EXTRA_FILES}                # the next run fills it, with no day's wait
