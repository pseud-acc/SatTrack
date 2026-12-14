"""CelesTrak SupGP (plan 4.2 and 4.3, D-091): download rules, keeping the last good copy per file, and the
element-set precedence model run on the result.

No network: a fake opener answers from the committed sample (tests/fixtures/celestrak/supgp/: CelesTrak's SupGP
directory and a few real rows of six SupGP files, from fetch run 49152669376 on GitHub's runners, 13 Dec 2026; and the
Space-Track GP sets of the same objects from SatTrack's published objects dataset of run_2026-12-13T151806Z). The dbt
models are rendered by substituting source(), ref(), var() and the audit macro, then run in DuckDB on the landed table,
so the precedence rule is tested in CI without a dbt build. Expected distances come from the sgp4 library
(fixtures/celestrak/supgp/make_expected_sgp4.py), never from the model.
"""
from __future__ import annotations

import csv
import io
import re
import socket
import sys
import time
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import jinja2
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import audit, celestrak, celestrak_groups, celestrak_supgp as sg, config, raw_writer  # noqa: E402
from sattrack_ingest.config import RunContext  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "celestrak" / "supgp"
TRANSFORM = Path(__file__).resolve().parents[2] / "transform"
DIRECTORY = (FIXTURES / "jsonDir_2026-12-13.json").read_text(encoding="utf-8")
FILES = ["starlink", "oneweb", "kuiper", "planet", "iridium", "gps"]
HOUR = 3600.0
NOW = datetime(2026, 12, 13, 19, 22, tzinfo=timezone.utc).timestamp()     # the fetch run's time


def sample(file: str) -> str:
    return (FIXTURES / f"{file}.csv").read_text(encoding="utf-8")


class Fake:
    """Answers URLs from a dict: a str is a 200 body, an int an HTTP error status, an exception is raised (a dropped
    connection). A list is answered in turn. Records every request."""

    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, request, timeout):
        url = request.full_url
        self.calls.append(url)
        answer = self.answers[url]
        if isinstance(answer, list):
            answer = answer.pop(0)
        if isinstance(answer, int):
            raise urllib.error.HTTPError(url, answer, "refused", {}, None)
        if isinstance(answer, BaseException):
            raise answer
        return io.BytesIO(answer.encode())


def answers(**override) -> dict:
    out = {sg.DIRECTORY_URL: DIRECTORY}
    out.update({sg.FILE_URL.format(file=f): sample(f) for f in FILES})
    out.update({sg.FILE_URL.format(file=f): v for f, v in override.items()})
    return out


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(raw_writer, "RAW_HISTORY_DIR", tmp_path / "raw_history")
    con = duckdb.connect(str(tmp_path / "wh.duckdb"))
    ops = duckdb.connect(str(tmp_path / "ops.duckdb"))
    ops.execute(audit.DDL)
    yield con, ops
    con.close()
    ops.close()


def ingest(env, fake, now=NOW, run="run_2026-12-13T192200Z"):
    con, ops = env
    ctx = RunContext(run_id=run, loaded_at=datetime.fromtimestamp(now, timezone.utc).isoformat())
    sleeps = []
    out = sg.ingest_celestrak_supgp(con, ops, ctx, opener=fake, sleep=sleeps.append, clock=lambda: now)
    return out, sleeps


def landed(con):
    return con.execute('select "FILE", count(*), max(_run_id), max(_source_updated_at) from raw_celestrak.supgp '
                       'group by 1 order by 1').fetchall()


# ---------------------------------------------------------------- config and parsing


def test_config_starts_with_the_roadmap_files():
    # roadmap 4.2: SpaceX (CelesTrak's FILE=starlink), OneWeb, Kuiper, Planet, Iridium, GPS
    assert config.CELESTRAK_SUPGP_FILES == FILES
    assert config.CELESTRAK_SUPGP_MIN_HOURS >= 2            # usage policy: "please use a 2-hour minimum"
    assert config.CELESTRAK_SUPGP_MAX_ATTEMPTS == 2         # one retry of a dropped connection, never more


def test_directory_parses_every_file_with_its_update_time():
    d = sg.parse_directory(DIRECTORY)
    assert set(FILES) <= set(d) and len(d) == 13
    assert d["starlink"] == "2026-12-13T19:05:01" and d["gps"] == "2026-12-13T02:23:48"


@pytest.mark.parametrize("body", ["<html>blocked</html>", "[]", '[{"FILE_NAME": "x.txt"}]',
                                  '[{"FILE_NAME": "x.csv", "FILE_MTIME": "yesterday"}]'])
def test_an_unexpected_directory_is_a_layout_change(body):
    with pytest.raises(sg.LayoutChanged):
        sg.parse_directory(body)


def test_file_parses_with_its_header_and_rows():
    records, extra = sg.parse_file("gps", sample("gps"))
    assert len(records) == 3 and extra == []
    assert records[0]["FILE"] == "gps" and records[0]["NORAD_CAT_ID"] == "26407" and records[0]["DATA_SOURCE"] == "GPS-A"
    assert set(records[0]) == set(sg.TABLE_COLUMNS)


def test_a_new_column_is_reported_and_a_missing_one_is_a_layout_change():
    body = sample("gps").replace("DATA_SOURCE\n", "DATA_SOURCE,NEW_FIELD\n", 1)
    body = "\n".join(line + ",x" if i else line for i, line in enumerate(body.strip().split("\n"))) + "\n"
    records, extra = sg.parse_file("gps", body)
    assert extra == ["NEW_FIELD"] and "NEW_FIELD" not in records[0]
    with pytest.raises(sg.LayoutChanged):
        sg.parse_file("gps", sample("gps").replace("RMS,", "FIT,", 1))


@pytest.mark.parametrize("body", ["SupGP data has not updated since your last download", "<html>403</html>", ""])
def test_a_body_that_is_not_csv_is_a_refusal(body):
    with pytest.raises(celestrak.Refused):
        sg.parse_file("starlink", body)


# ---------------------------------------------------------------- download rules


def test_first_run_checks_the_directory_then_downloads_each_file_once(env):
    fake = Fake(answers())
    out, sleeps = ingest(env, fake)
    assert out["stage_status"] == "ok"
    assert fake.calls == [sg.DIRECTORY_URL] + [sg.FILE_URL.format(file=f) for f in FILES]   # 7 requests, in order
    assert all("FORMAT=csv" in u for u in fake.calls[1:])
    assert sleeps == [config.CELESTRAK_PAUSE_S] * len(FILES)
    assert out["files_landed"] == FILES and out["rows"] == 27
    con, ops = env
    assert [r[0] for r in landed(con)] == sorted(FILES)
    calls = ops.execute("select url, http_status, rows, retries from audit.ingestion_call order by started_at").fetchall()
    assert len(calls) == 7 and all(c[1] == 200 for c in calls)


def test_an_unchanged_file_is_not_downloaded_again(env):
    ingest(env, Fake(answers()))
    later = NOW + 6 * HOUR
    directory = DIRECTORY.replace("2026 Dec 13 19:17:48 UTC", "2026 Dec 14 01:10:00 UTC")    # only oneweb changed
    fake = Fake({**answers(), sg.DIRECTORY_URL: directory})
    out, _ = ingest(env, fake, now=later, run="run_2026-12-14T012200Z")
    assert fake.calls == [sg.DIRECTORY_URL, sg.FILE_URL.format(file="oneweb")]
    assert out["unchanged"] == ["starlink", "kuiper", "planet", "iridium", "gps"] and out["files_landed"] == ["oneweb"]
    runs = {f: run for f, _, run, _ in landed(env[0])}
    assert runs["oneweb"] == "run_2026-12-14T012200Z" and runs["starlink"] == "run_2026-12-13T192200Z"


def test_nothing_is_requested_within_two_hours_of_the_last_landing(env):
    ingest(env, Fake(answers()))
    fake = Fake(answers())
    out, _ = ingest(env, fake, now=NOW + 1.5 * HOUR)
    assert fake.calls == [] and out["stage_status"] == "skipped"


def test_a_refusal_stops_at_once_keeps_the_rest_and_starts_the_cool_down(env):
    ingest(env, Fake(answers()))
    con, ops = env
    directory = DIRECTORY
    for stamp in ("2026 Dec 13 19:05:01 UTC", "2026 Dec 13 19:17:48 UTC", "2026 Dec 13 18:06:23 UTC"):
        directory = directory.replace(stamp, "2026 Dec 14 01:00:00 UTC")      # starlink, oneweb, kuiper changed
    fake = Fake({**answers(oneweb=403), sg.DIRECTORY_URL: directory})
    later = NOW + 6 * HOUR
    out, _ = ingest(env, fake, now=later, run="run_2026-12-14T012200Z")
    # starlink arrived; oneweb refused; kuiper never requested (stop on any non-200, no retry)
    assert fake.calls == [sg.DIRECTORY_URL, sg.FILE_URL.format(file="starlink"), sg.FILE_URL.format(file="oneweb")]
    assert out["stage_status"] == "warn" and "refused" in out["reason"]
    runs = {f: run for f, _, run, _ in landed(con)}
    assert runs["starlink"] == "run_2026-12-14T012200Z"
    assert runs["oneweb"] == runs["kuiper"] == "run_2026-12-13T192200Z"            # last good copies kept
    assert ops.execute("select source, http_status from audit.source_refusal").fetchall() == [("celestrak_supgp", 403)]
    # the next run, 6 hours later, makes no request to CelesTrak at all: SupGP...
    fake = Fake(answers())
    out, _ = ingest(env, fake, now=later + 6 * HOUR)
    assert fake.calls == [] and out["stage_status"] == "skipped" and "HTTP 403" in out["reason"]
    # ...nor the constellation groups (same host, same usage policy)
    assert celestrak_groups.last_refusal(ops)[1] == 403


def test_a_groups_refusal_also_stops_supgp(env):
    con, ops = env
    ops.execute("insert into audit.source_refusal values ('r', 'celestrak', ?, 429, 'HTTP 429')", [NOW - HOUR])
    fake = Fake(answers())
    out, _ = ingest(env, fake)
    assert fake.calls == [] and out["stage_status"] == "skipped" and "celestrak" in out["reason"]


def test_a_refused_directory_requests_nothing_else(env):
    fake = Fake({**answers(), sg.DIRECTORY_URL: 503})
    out, _ = ingest(env, fake)
    assert fake.calls == [sg.DIRECTORY_URL] and out["stage_status"] == "skipped"
    assert env[1].execute("select http_status from audit.source_refusal").fetchall() == [(503,)]


def test_a_dropped_connection_is_retried_once_with_backoff(env):
    dropped = urllib.error.URLError(socket.timeout("timed out"))
    fake = Fake({**answers(), sg.DIRECTORY_URL: [dropped, DIRECTORY]})
    out, sleeps = ingest(env, fake)
    assert out["stage_status"] == "ok"
    assert fake.calls[:2] == [sg.DIRECTORY_URL, sg.DIRECTORY_URL]
    assert sleeps[0] == config.CELESTRAK_SUPGP_RETRY_BACKOFF_S


def test_two_dropped_connections_stop_the_stage_without_a_cool_down(env):
    dropped = urllib.error.URLError(ConnectionResetError("reset"))
    fake = Fake({**answers(), sg.FILE_URL.format(file="starlink"): [dropped, dropped]})
    out, _ = ingest(env, fake)
    assert out["stage_status"] == "warn" and "after 2 attempts" in out["reason"]
    assert fake.calls == [sg.DIRECTORY_URL] + [sg.FILE_URL.format(file="starlink")] * 2   # nothing after it
    assert env[1].execute("select count(*) from audit.source_refusal").fetchone()[0] == 0


def test_a_layout_change_keeps_that_file_and_goes_on(env):
    fake = Fake(answers(planet=sample("planet").replace("RMS,", "FIT,", 1)))
    out, _ = ingest(env, fake)
    assert out["stage_status"] == "warn" and "planet kept its last copy" in out["reason"]
    assert "planet" not in out["files_landed"] and len(fake.calls) == 7


def test_a_file_dropped_from_the_directory_is_not_requested(env):
    directory = DIRECTORY.replace('"FILE_NAME": "kuiper.csv"', '"FILE_NAME": "kuiper-old.csv"')
    fake = Fake({**answers(), sg.DIRECTORY_URL: directory})
    out, _ = ingest(env, fake)
    assert sg.FILE_URL.format(file="kuiper") not in fake.calls and out["not_in_directory"] == ["kuiper"]


def test_first_run_with_nothing_landed_creates_the_empty_table(env):
    fake = Fake({sg.DIRECTORY_URL: 403})
    out, _ = ingest(env, fake)
    assert out["created_empty"] == ["supgp"]
    cols = [r[0] for r in env[0].execute("describe raw_celestrak.supgp").fetchall()]
    assert cols == list(sg.TABLE_COLUMNS) + raw_writer.METADATA_COLUMNS


# ---------------------------------------------------------------- the dbt models on the landed sample

VARS = {"supgp_precedence_enabled": True, "supgp_max_position_difference_km": 25}


def render(sql: str, variables: dict) -> str:
    sql = re.sub(r"\{\{\s*config\([^)]*\)\s*\}\}", "", sql)
    sql = re.sub(r"\{\{\s*source\('celestrak',\s*'(\w+)'\)\s*\}\}", r"raw_celestrak.\1", sql)
    sql = re.sub(r"\{\{\s*ref\('(\w+)'\)\s*\}\}", r"\1", sql)
    sql = sql.replace("{{ helper__audit_fields() }}",
                      "cast(current_timestamp as timestamp) as inserted_date_time, 'test' as inserted_by")
    return jinja2.Environment().from_string(sql).render(var=lambda name: variables[name])


def build(con, variables=VARS):
    stg = TRANSFORM / "models" / "staging" / "celestrak" / "stg__celestrak__supgp.sql"
    model = TRANSFORM / "models" / "intermediate" / "tracking" / "int__xsrc__tracking_element_set.sql"
    con.execute("create or replace view stg__celestrak__supgp as " + render(stg.read_text(encoding="utf-8"), variables))
    con.execute("create or replace table int__xsrc__tracking_element_set as "
                + render(model.read_text(encoding="utf-8"), variables))


def gp_catalogue(con):
    """int__spacetrack__satellite_catalogue for the sample's objects: their GP sets from the published objects
    dataset, the other columns empty."""
    con.execute(f"""
        create or replace table int__spacetrack__satellite_catalogue as
        select
            cast(satcat_id as integer) as satcat_id, object_name, cast(null as varchar) as object_id,
            'PAYLOAD' as object_type, cast(null as varchar) as country_code, cast(null as date) as launch_date,
            cast(null as varchar) as launch_site, cast(epoch as timestamp) as epoch, mean_motion, eccentricity,
            inclination, ra_of_asc_node, arg_of_pericenter, mean_anomaly, bstar, mean_motion_dot, mean_motion_ddot,
            cast(rev_at_epoch as integer) as rev_at_epoch, cast(element_set_no as integer) as element_set_no,
            cast(ephemeris_type as integer) as ephemeris_type, classification_type,
            cast(null as double) as semimajor_axis, orbital_period, cast(null as double) as apoapsis,
            cast(null as double) as periapsis, cast(null as varchar) as rcs_size, cast(null as varchar) as tle_line_1,
            cast(null as varchar) as tle_line_2, 'LEO' as orbit_class, cast(null as double) as tle_age_days,
            timestamp '2026-12-13 15:18:06' as _loaded_at
        from read_csv('{(FIXTURES / "gp_elements_2026-12-13.csv").as_posix()}', header = true)
    """)


@pytest.fixture
def built(env):
    ingest(env, Fake(answers()))
    con = env[0]
    gp_catalogue(con)
    build(con)
    return con


def expected():
    return {int(r["satcat_id"]): r for r in csv.DictReader(open(FIXTURES / "expected_sgp4.csv", encoding="utf-8"))}


def test_staging_casts_every_row(built):
    rows = built.execute("select count(*), count(epoch), count(supgp_fit_rms), min(classification_type), "
                         "max(classification_type), count(supgp_file_updated_at) from stg__celestrak__supgp").fetchone()
    assert rows == (27, 27, 27, "C", "C", 27)


def test_position_difference_matches_the_sgp4_library(built):
    """SGP4's secular terms in SQL against the full sgp4 library. On the 12,495 pairs of 13 Dec 2026 the difference was
    under 0.25 km for 99% (D-091); in this sample the largest is KUIPER-00535 (101459, BSTAR -0.058, a very high drag
    term), 2.1 km off a 0.19 km distance."""
    # rows beyond the bound have no chosen set; read every newer candidate's distance with the bound lifted
    build(built, {**VARS, "supgp_max_position_difference_km": 1e9})
    got = dict(built.execute("select satcat_id, supgp_position_difference_km from int__xsrc__tracking_element_set "
                             "where supgp_position_difference_km is not null").fetchall())
    want = {k: float(v["position_difference_km"]) for k, v in expected().items()
            if v["supgp_epoch"] > v["gp_epoch"]}
    assert set(got) == set(want) and len(want) == 24
    errors = sorted(abs(got[k] - km) for k, km in want.items())
    for satcat_id, km in want.items():
        assert abs(got[satcat_id] - km) <= max(2.5, 0.02 * km), (satcat_id, got[satcat_id], km)
    assert errors[len(errors) // 2] < 0.25


def test_precedence_takes_newer_supgp_within_the_bound_and_gp_otherwise(built):
    rows = {r[0]: r[1:] for r in built.execute(
        "select satcat_id, element_source, element_source_reason, epoch, gp_epoch from int__xsrc__tracking_element_set"
    ).fetchall()}
    for satcat_id, e in expected().items():
        source, reason, epoch, gp_epoch = rows[satcat_id]
        km, newer = float(e["position_difference_km"]), e["supgp_epoch"] > e["gp_epoch"]
        if newer and km <= 25:
            assert source.startswith("celestrak_supgp:") and reason == "supgp_newer_and_within_bound", satcat_id
            assert epoch > gp_epoch
        else:
            assert source == "spacetrack_gp" and epoch == gp_epoch, satcat_id
            assert reason == ("supgp_beyond_bound" if newer else "supgp_not_newer_than_gp"), satcat_id
    # the sample's named cases
    assert rows[100110][:2] == ("spacetrack_gp", "supgp_beyond_bound")          # 8,519 km: Starlink after manoeuvre
    assert rows[45675][:2] == ("spacetrack_gp", "supgp_not_newer_than_gp")       # SupGP older than GP
    assert rows[100012][:2] == ("spacetrack_gp", "supgp_beyond_bound")          # 25.7 km, just over
    assert rows[100001][:2] == ("celestrak_supgp:SpaceX-E", "supgp_newer_and_within_bound")   # 13.4 km
    assert rows[26407][0] == "celestrak_supgp:GPS-A"                              # almanac epoch 2 days ahead


def test_the_chosen_set_is_the_supgp_row_whole(built):
    row = built.execute("select epoch, mean_motion, eccentricity, inclination, ra_of_asc_node, arg_of_pericenter, "
                        "mean_anomaly, bstar, mean_motion_dot, mean_motion_ddot, rev_at_epoch, element_set_no, "
                        "ephemeris_type, classification_type, round(orbital_period, 6) "
                        "from int__xsrc__tracking_element_set where satcat_id = 41917").fetchone()
    raw = next(r for r in csv.DictReader(io.StringIO(sample("iridium"))) if r["NORAD_CAT_ID"] == "41917")
    assert row[0] == datetime.fromisoformat(raw["EPOCH"])
    assert row[1:10] == tuple(float(raw[c]) for c in ("MEAN_MOTION", "ECCENTRICITY", "INCLINATION", "RA_OF_ASC_NODE",
                                                       "ARG_OF_PERICENTER", "MEAN_ANOMALY", "BSTAR", "MEAN_MOTION_DOT",
                                                       "MEAN_MOTION_DDOT"))
    assert row[10:14] == (1, 347, 0, "C")
    assert row[14] == round(1440.0 / float(raw["MEAN_MOTION"]), 6)


def test_precedence_off_keeps_gp_everywhere_and_says_what_it_would_do(built):
    build(built, {**VARS, "supgp_precedence_enabled": False})
    rows = built.execute("select element_source, element_source_reason, count(*) from int__xsrc__tracking_element_set "
                         "group by all order by all").fetchall()
    assert {r[0] for r in rows} == {"spacetrack_gp"}
    assert dict((r[1], r[2]) for r in rows)["supgp_precedence_off"] == 17
    assert built.execute("select count(*) from int__xsrc__tracking_element_set where epoch <> gp_epoch").fetchone()[0] == 0


def test_an_object_without_supgp_keeps_gp(built):
    built.execute("insert into int__spacetrack__satellite_catalogue select * replace (25544 as satcat_id) "
                  "from int__spacetrack__satellite_catalogue where satcat_id = 41917")
    build(built)
    assert built.execute("select element_source, element_source_reason from int__xsrc__tracking_element_set "
                         "where satcat_id = 25544").fetchone() == ("spacetrack_gp", "no_supgp_set")


def test_several_supgp_rows_for_one_object_are_chosen_deterministically(built):
    con = built
    # three more rows for IRIDIUM 106 (41917): a later epoch still before the download, one after it, one with a
    # worse fit at the same epoch as the original. The copies keep the original's elements, so their positions are
    # off; the bound is lifted here to test the ordering alone
    wide = {**VARS, "supgp_max_position_difference_km": 1e9}
    base = ("select * replace ({cols}) from raw_celestrak.supgp "
            "where \"NORAD_CAT_ID\" = '41917' and \"FILE\" = 'iridium'")
    con.execute("insert into raw_celestrak.supgp " + base.format(
        cols="'iridium-b' as \"FILE\", '2026-12-13T17:30:00.000000' as \"EPOCH\""))
    con.execute("insert into raw_celestrak.supgp " + base.format(
        cols="'iridium-c' as \"FILE\", '2026-12-13T21:00:00.000000' as \"EPOCH\""))
    con.execute("insert into raw_celestrak.supgp " + base.format(
        cols="'iridium-d' as \"FILE\", '0.900' as \"RMS\""))
    build(con, wide)
    # the latest epoch at or before the download (19:22) wins; mean anomaly etc. are the same rows', so only the file
    # tells them apart
    assert con.execute("select supgp_file, supgp_set_count from int__xsrc__tracking_element_set "
                       "where satcat_id = 41917").fetchone() == ("iridium-b", 4)
    # with every epoch after the download, the earliest wins; at equal epochs the lower fit RMS
    con.execute("update raw_celestrak.supgp set _loaded_at = '2026-12-13T12:00:00+00:00' "
                "where \"NORAD_CAT_ID\" = '41917'")
    build(con, wide)
    assert con.execute("select supgp_file from int__xsrc__tracking_element_set where satcat_id = 41917").fetchone() \
        == ("iridium",)
    # the same answer whatever order the rows are stored in
    con.execute("create or replace table raw_celestrak.supgp as select * from raw_celestrak.supgp order by random()")
    build(con, wide)
    assert con.execute("select supgp_file from int__xsrc__tracking_element_set where satcat_id = 41917").fetchone() \
        == ("iridium",)


def test_one_row_per_gp_object(built):
    n, distinct, gp = built.execute("select count(*), count(distinct satcat_id), "
                                    "(select count(*) from int__spacetrack__satellite_catalogue) "
                                    "from int__xsrc__tracking_element_set").fetchone()
    assert n == distinct == gp == 27
