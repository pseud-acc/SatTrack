"""Tests: the private visits dashboard (infra/state/visits_page.py, D-141) fits what the app saves and the pages it has.

The dashboard's own rules are tested beside it, in infra/state/tests/test_visits_page.py, where the app isn't installed.
"""
import importlib.util
import json
from datetime import date, datetime, timezone
from pathlib import Path

from app.core import page_intro
from app.core.visit_count import VisitCount

spec = importlib.util.spec_from_file_location("visits_page", Path(__file__).resolve().parents[2] / "infra" / "state" / "visits_page.py")
visits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(visits)


def named(rows):
    return {r["n"]: r["v"] for r in rows}


def test_the_dashboard_reads_the_totals_the_app_saves():
    saved = {}

    class Store:
        def save(self, totals, part):
            saved[part] = json.loads(json.dumps(totals))
    count = VisitCount(Store(), now=lambda: datetime(2027, 1, 9, 12, tzinfo=timezone.utc))
    count.record("/satellite/25544", 200, "192.0.2.1", "Mozilla/5.0 Chrome/140.0", "https://www.reddit.com/r/space")
    count.record("/", 200, "192.0.2.2", "Mozilla/5.0 Chrome/140.0", None)
    count.save()
    (part, doc), = saved.items()
    assert visits.NAME.fullmatch(f"{visits.PREFIX}2027-01-09/{part}.json")
    got = visits.summarise({"2027-01-09": [visits.read_totals(doc, "2027-01-09")]}, date(2027, 1, 10))
    assert named(got["pages"]) == {"Front page": [1], "Satellite pages": [1]}
    assert named(got["sources"]) == {"No referring site": [1], "reddit.com": [1]}
    assert (got["low"], got["high"]) == ([2], [2])


# pages whose name still has to be added to infra/state/visits_page.py, where it needs the owner's yes: the report shows their
# address until then. Take each out once it is named
UNNAMED = ()


def test_every_page_of_the_site_has_a_name_people_read():
    from app.core.visit_count import page_group
    # by the group each page is saved under: a page that moved (D-147) keeps the group it had, so the report's names hold
    assert [p for p in list(page_intro.PAGES) + ["/re-entries/25544", "/launches/1958-bet"] if visits.page_name(page_group(p)).startswith("/")] == list(UNNAMED)
    others = ("/what-satellites-do", "/what-satellites-do/weather", "/for", "/for/journalists")   # drawn by their own modules
    assert [p for p in others if visits.page_name(page_group(p)).startswith("/")] == []
