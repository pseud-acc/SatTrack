"""Tests: infra/state/visits_page.py, the private visits dashboard built from the site's daily totals (D-141).

Scope: which files are read; what counts as a view; a day's visitors as a range over the app's restarts; whole days only;
unreadable files left out; names never becoming markup; publishing that can't fail a run. S3 is a small fake. That the app's
own files fit is tested with the app: tests/app/test_visits_dashboard.py.
"""
from __future__ import annotations

import importlib.util
import io
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("visits_page", ROOT / "infra" / "state" / "visits_page.py")
visits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(visits)

TODAY = date(2027, 1, 10)
NOW = datetime(2027, 1, 10, 9, 30, tzinfo=timezone.utc)


def totals(day, boot="b1", visitors=10, pages=None, referrers=None, browsers=None, **more):
    return {"date": day, "boot": boot, "visitors": visitors, "pages": pages if pages is not None else {"/": {"2xx": 5}},
            "referrers": referrers or {}, "browsers": browsers or {}, **more}


class FakeS3:
    def __init__(self, files):
        self.files = {k: v if isinstance(v, bytes) else json.dumps(v).encode() for k, v in files.items()}
        self.read, self.put = [], {}

    def get_paginator(self, name):
        assert name == "list_objects_v2"
        return self

    def paginate(self, Bucket, Prefix, StartAfter):
        keys = sorted(k for k in self.files if k.startswith(Prefix) and k > StartAfter)
        for i in range(0, len(keys), 2):   # two a page, so following pages matters
            yield {"Contents": [{"Key": k} for k in keys[i:i + 2]]}
        yield {}

    def get_object(self, Bucket, Key):
        self.read.append(Key)
        return {"Body": io.BytesIO(self.files[Key])}

    def put_object(self, Bucket, Key, Body, ContentType):
        self.put[Key] = (Body.decode(), ContentType)


def key(day, part="aa11"):
    return f"site_stats/daily/{day}/{part}.json"


def named(rows):
    return {r["n"]: r["v"] for r in rows}


def summary(files, today=TODAY):
    by_day, left_out = visits.load(FakeS3(files), "b", today)
    return visits.summarise(by_day, today, left_out, NOW)


def test_parts_of_a_day_add_up_and_a_day_without_a_file_is_zero():
    got = summary({key("2027-01-07"): totals("2027-01-07", pages={"/": {"2xx": 5}, "/passes": {"2xx": 2}}),
                   key("2027-01-07", "bb22"): totals("2027-01-07", pages={"/": {"2xx": 4}}),
                   key("2027-01-09"): totals("2027-01-09", pages={"/": {"2xx": 1}})})
    assert got["dates"] == ["2027-01-07", "2027-01-08", "2027-01-09"]
    assert named(got["pages"]) == {"Front page": [9, 0, 1], "Passes over me": [2, 0, 0]}


def test_redirects_and_errors_are_not_views():
    got = summary({key("2027-01-09"): totals("2027-01-09", pages={"/": {"2xx": 5, "3xx": 7}, "other": {"4xx": 3}, "/data": {"5xx": 2}})})
    assert named(got["pages"]) == {"Front page": [5]}
    assert (got["missing"], got["failed"]) == ([3], [2])


def test_visitors_are_the_largest_boot_to_the_sum_of_boots():
    # two workers of one boot share a tally (60 is the later reading of 40); a second boot starts again
    got = summary({key("2027-01-09", "a1"): totals("2027-01-09", "x", 40), key("2027-01-09", "a2"): totals("2027-01-09", "x", 60),
                   key("2027-01-09", "a3"): totals("2027-01-09", "y", 25)})
    assert (got["low"], got["high"]) == ([60], [85])


def test_today_is_so_far_and_never_a_day_to_compare():
    got = summary({key("2027-01-09"): totals("2027-01-09"), key("2027-01-10"): totals("2027-01-10", pages={"/": {"2xx": 3, "3xx": 9}})})
    assert got["dates"] == ["2027-01-09"] and got["today"] == {"date": "2027-01-10", "views": 3}


def test_only_the_days_the_page_can_show_are_read():
    s3 = FakeS3({key("2026-07-13"): totals("2026-07-13"), key("2026-07-14"): totals("2026-07-14"), key("2027-01-09"): totals("2027-01-09"),
                 key("2027-01-11"): totals("2027-01-11"), "site_stats/daily/notes.txt": b"x", "site_stats/other/2027-01-09/aa.json": b"x"})
    by_day, left_out = visits.load(s3, "b", TODAY)
    assert sorted(by_day) == ["2026-07-14", "2027-01-09"] and left_out == 0 and len(s3.read) == 2


@pytest.mark.parametrize("bad", [b"not json", b"[]", b"{}", totals("2027-01-08"), totals("2027-01-09", visitors="many"),
                                 totals("2027-01-09", pages={"/": {"2xx": -1}}), totals("2027-01-09", pages={"/": 5})])
def test_a_file_in_another_shape_is_left_out_and_counted(bad):
    got = summary({key("2027-01-09"): totals("2027-01-09"), key("2027-01-09", "ff"): bad})
    assert got["left_out"] == 1 and named(got["pages"]) == {"Front page": [5]}


def test_names_never_become_markup():
    page = visits.render(visits.summarise({"2027-01-09": [visits.read_totals(
        totals("2027-01-09", referrers={"</script><img src=x>": 1}), "2027-01-09")]}, TODAY, 0, NOW))
    assert "</script><img" not in page and "\\u003c/script>\\u003cimg" in page
    assert "__DATA__" not in page and "__FONT__" not in page


def test_the_page_asks_no_other_site_for_anything():
    page = visits.render(visits.summarise({}, TODAY, 0, NOW))
    assert "http://" not in page and "https://" not in page


def test_publish_writes_one_private_page():
    s3, said = FakeS3({key("2027-01-09"): totals("2027-01-09")}), []
    visits.publish(s3, "b", said.append, NOW)
    assert list(s3.put) == ["reports/visits.html"] and s3.put["reports/visits.html"][1].startswith("text/html")
    assert "Front page" not in " ".join(said)   # the log is public: no figures by page


def test_nothing_counted_yet_makes_no_page():
    s3, said = FakeS3({}), []
    visits.publish(s3, "b", said.append, NOW)
    assert s3.put == {} and said == ["visits page: nothing counted yet"]


def test_a_failed_read_keeps_the_last_page_and_never_raises():
    s3, said = FakeS3({key("2027-01-09"): totals("2027-01-09")}), []

    def refuse(**_):
        raise PermissionError("arn:aws:iam::secret")
    s3.get_object = refuse
    visits.publish(s3, "b", said.append, NOW)
    assert s3.put == {} and "PermissionError" in said[0] and "secret" not in said[0]


@pytest.mark.parametrize("group, name", [
    ("/explore", "In orbit"), ("/explore/junk", "In orbit: junk"), ("/explore/orbit-changes", "In orbit: orbit changes"),
    ("/events", "Events (retired)"), ("/launches", "Launches: the entry page"), ("/re-entries", "Re-entries: the entry page"),
    ("/events/launches", "Launches: coming up, and single launches"), ("/explore/reentries", "Re-entries: in numbers"),
    ("/a/new/group", "/a/new/group")])
def test_page_groups_are_named_as_the_menu_names_them(group, name):
    """The saved groups keep the addresses the pages had before the menu by topic, so each series carries on; the names
    follow the menu of today. A group with no name shows its address."""
    assert visits.page_name(group) == name
