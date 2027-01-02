"""The re-entry pages' records and rules (D-138): app/core/reentry_records.py, reentry_pages.py and topic_tabs.py.

Data: tests/app_data/reentries_past.json.gz (383 real falls), reentry_messages and reentry_objects (the 14 objects of the forecast
sample). Expected figures are worked out here with plain Python and pandas from those files, never with the pages' own helpers:

- a fall Space-Track confirms and GCAT hasn't listed is counted once, marked as waiting, and stops waiting once GCAT lists it;
- how each object came down follows GCAT's class, with Starlink "Not recorded" and a crewed ship that never landed "Lost";
- the two files the browser reads hold every fall, and every one of a tonne or more;
- an object keeps its page after its messages leave the forecast file, and after GCAT lists it; every page is in the sitemap;
- a message about a time already past is a report, never scored as a forecast;
- what isn't recorded is never the first thing a page says;
- an object's page gives its weight and size from GCAT, or says they aren't recorded, in the page and in the words before the scripts.
"""
import gzip
import html
import json
import math
import re
from datetime import datetime, timedelta

import pandas as pd
import pytest

from _support import APP_DATA_DIR, forecast_time

GCAT_FALLS = {"R", "D", "L", "LF"}


def doc(name):
    return json.loads(gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes()))


def rows(name):
    return doc(name)["records"]


def packed(records):
    return gzip.compress(json.dumps({**doc("reentries_past"), "records": records}, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def words(markup):
    markup = re.sub(r"<(script|svg)\b.*?</\1>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup)).replace("\u00a0", " ")


def listed(body):
    d = json.loads(body)
    return [dict(zip(d["fields"], [d["lists"][f][v] if f in d["lists"] and v is not None else v for f, v in zip(d["fields"], r)])) for r in d["records"]]


def forecasts(messages=True, doc_=None, facts=True):
    from app.core.explore_forecasts import Forecasts
    return Forecasts(doc_ or doc("reentry_predictions"), [], rows("reentry_messages") if messages else None,
                     {r["satcat_id"]: r for r in rows("reentry_objects")} if facts else None)


def load(past=None, f=None):
    from app.core.reentry_records import load as read
    return read(packed(past if past is not None else rows("reentries_past")), rows("reentries_recent"), f or forecasts(),
                {r["satcat_id"]: r for r in rows("reentry_objects")}, "2026-12-05T17:05:48+00:00")


@pytest.fixture(scope="module")
def confirmed():
    """Objects whose latest message was sent after its own predicted time: Space-Track's final message."""
    df = pd.DataFrame(rows("reentry_predictions")).sort_values(["message_epoch", "tip_message_id"]).groupby("satcat_id").tail(1)
    return set(df[df["message_epoch"] > df["predicted_decay_epoch"]]["satcat_id"])


# ---- counting ----------------------------------------------------------------------------------------------------

def test_a_confirmed_fall_is_counted_once_and_waits_until_gcat_lists_it(confirmed):
    past = rows("reentries_past")
    waiting = confirmed - {r["satcat_id"] for r in past}
    assert len(waiting) >= 3 and confirmed - waiting                         # the sample has both kinds
    R = load()
    assert {x["satcat_id"] for x in R.pending} == waiting
    assert R.total == len(past) + len(waiting) and sum(R.by_year.values()) == R.total
    one = min(waiting)                                                      # GCAT lists it: the same total, one fewer waiting
    listed_now = {**past[-1], "jcat": "S99999", "satcat_id": one, "descent_date": "2026-12-04T00:00:00", "reentry_status_code": "R"}
    after = load(past + [listed_now])
    assert {x["satcat_id"] for x in after.pending} == waiting - {one} and after.total == R.total


def test_the_total_is_the_same_wherever_it_appears(client, callbacks, confirmed):
    from app.core.state import get_app_data
    from tests.app.test_pages import page, text
    waiting = len(confirmed - {r["satcat_id"] for r in rows("reentries_past")})
    summary = sum(r["object_count"] for r in rows("reentry_summary"))       # GCAT's own total, which the sample holds in full
    numbers = words(client.get("/explore/fragment/reentries/overview").get_data(as_text=True))
    assert f"{summary:,}" in numbers and "The totals on this page are GCAT’s alone" in numbers and f"confirmed {waiting} more recent falls" in numbers


# ---- how it came down --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("record, how", [
    ({"reentry_status_code": "R"}, "Fell by itself"), ({"reentry_status_code": "D"}, "Steered down"), ({"reentry_status_code": "L"}, "Landed"),
    ({"reentry_status_code": "LF"}, "Lost in an accident"),
    ({"reentry_status_code": "D", "sat_type": "PH"}, "Lost in an accident"),            # a crewed ship GCAT marks as deorbited
    ({"reentry_status_code": "R", "satellite_program_display_name": "Starlink"}, "Not recorded"),
    ({"reentry_status_code": "D", "satellite_program_display_name": "Starlink"}, "Not recorded")])
def test_how_it_came_down_follows_gcats_class(record, how):
    from app.core.reentry_records import HOW, how_of, kind_of
    r = {"sat_type": "P", "sat_type_class": "P", "gcat_name": "Test 1", **record}
    assert HOW[how_of(r, kind_of(r))] == how


def test_the_two_files_hold_every_fall_and_every_big_object(confirmed):
    past, R = rows("reentries_past"), load()

    every = listed(gzip.decompress(R.files["reentry_list"]["gzip"]))
    assert len(every) == R.total
    by_id = {x["satcat_id"]: x for x in every if x["satcat_id"]}
    for r in past:
        if r["satcat_id"]:
            x = by_id[r["satcat_id"]]
            assert x["date"] == r["descent_date"][:16] and x["owner"] == r["owner_state_name"] and x["awaiting_entry"] == 0
    big = listed(gzip.decompress(R.files["reentry_big"]["gzip"]))
    starlink = lambda r: r["satellite_program_display_name"] == "Starlink"
    lost = lambda r: r["sat_type"].startswith("PH") and r["reentry_status_code"] == "D"
    want = [r for r in past if (r["mass_kg"] or 0) >= 1000 and r["reentry_status_code"] in ("R", "D") and not starlink(r) and not lost(r)]
    assert sorted(b["satcat_id"] or 0 for b in big) == sorted(r["satcat_id"] or 0 for r in want) and len(big) > 50
    assert [b["mass_kg"] for b in big] == sorted((b["mass_kg"] for b in big), reverse=True)
    for b in big:
        if b["model"]:
            alike = [c for c in big if c["model"] == b["model"]]
            assert (b["same_model"], b["same_model_steered"]) == (len(alike), sum(c["how"] == 1 for c in alike)), b["name"]


# ---- one page per re-entry ---------------------------------------------------------------------------------------

def test_every_object_has_a_page_and_the_sitemap_lists_it(client):
    ids = {r["satcat_id"] for r in rows("reentry_predictions")} | {r["satcat_id"] for r in rows("reentries_recent") if r["satcat_id"]}
    sitemap = client.get("/sitemap.xml").get_data(as_text=True)
    assert {int(i) for i in re.findall(r"/re-entries/(\d+)</loc>", sitemap)} == ids
    titles = set()
    for i in sorted(ids):
        r = client.get(f"/re-entries/{i}")
        text = r.get_data(as_text=True)
        assert r.status_code == 200, i
        titles.add(re.search(r"<title>(.*?)</title>", text).group(1))
        assert re.search(rf'rel="canonical" href="[^"]*/re-entries/{i}"', text), i
        assert client.get(f"/explore/fragment/reentries/{i}").status_code == 200, i
    assert len(titles) > 0.9 * len(ids)                                     # a few pieces share one name in GCAT
    skylab = client.get("/re-entries/6633")                            # older than 12 months: a page, though not in the sitemap
    assert skylab.status_code == 200 and "Skylab came down on 11 July 1979" in words(skylab.get_data(as_text=True))
    assert client.get("/re-entries/99999999").status_code == 404


def test_a_page_outlives_its_forecast_messages(confirmed):
    """The forecast file drops an object 10 days after its last message. Its page then comes from the 12 months of messages, and
    from GCAT alone when those are gone too."""
    from app.core.reentry_pages import object_page, subject
    at, sid = forecast_time(), min(confirmed - {r["satcat_id"] for r in rows("reentries_past")})
    without = {**doc("reentry_predictions"), "records": [r for r in rows("reentry_predictions") if r["satcat_id"] != sid]}
    f = forecasts(doc_=without)
    text = words(object_page(f, load(f=f), sid, at))
    sent = sum(r["satcat_id"] == sid for r in rows("reentry_messages"))
    assert "Came down" in text and object_page(f, load(f=f), sid, at).split('id="fx-messages"')[1].split("</tbody>")[0].count("<tr>") == sent + 1
    assert sid not in {o["id"] for o in f.downs(at, at_least=9)}             # not news any more
    old = next(r for r in rows("reentries_past") if r["satcat_id"] == 16609)   # Mir: no messages at all
    text = words(object_page(f, load(f=f), old["satcat_id"], at))
    assert "23 March 2001" in text and "Steered down" in text and "Every message" not in text
    assert subject(f, load(f=f), 99999999, at) is None


def test_what_is_not_recorded_is_never_the_first_thing_said():
    from app.core.reentry_pages import object_page, object_words, subject
    f = forecasts()
    R = load(f=f)
    one = next(r for r in rows("reentries_past") if r["satellite_program_display_name"] == "Starlink" and r["descent_latitude"] is not None
               and r["satcat_id"] not in f.objects)
    text = words(object_page(f, R, one["satcat_id"], forecast_time()))
    lead = text.split("How it came down", 1)[1]
    assert lead.strip().startswith("It came down over") and "How Not recorded" in text
    body = " ".join(object_words(subject(f, R, one["satcat_id"], forecast_time()), forecast_time())[3])
    assert body.index("in orbit for") < body.index("isn’t recorded")


# ---- forecasts against what happened -----------------------------------------------------------------------------

def told(*messages):
    """Forecasts of one object from (sent, due, window) triples; the last is Space-Track's final message."""
    from app.core.explore_forecasts import Forecasts
    return Forecasts({"records": [{"tip_message_id": i, "satcat_id": 7, "object_name": "TEST", "object_type": "DEBRIS", "message_epoch": a, "predicted_decay_epoch": b,
                                   "decay_window_minutes": w, "flag_latest_message": int(i == len(messages) - 1)} for i, (a, b, w) in enumerate(messages)]})


def test_a_report_of_a_fall_is_not_scored_as_a_forecast():
    """Electron 102's real messages of 21 to 24 Dec 2026: the third, sent at 04:08, said it had come down at 01:21; the last, 06:59."""
    from app.core.reentry_pages import track_record, verdict
    F = told(("2026-12-21T02:07:00", "2026-12-24T09:33:00", 660), ("2026-12-24T00:30:00", "2026-12-24T06:48:00", 120),
             ("2026-12-24T04:08:00", "2026-12-24T01:21:00", 60), ("2026-12-24T11:38:00", "2026-12-24T06:59:00", 1))
    said = verdict(F.get(7))
    assert "too early" in said and "11 minutes too early" in said and "By 6 hours before" in said
    bands = [b for b in track_record(F)["bands"] if b]
    assert sum(b["forecasts"] for b in bands) == 2 and sum(b["held"] for b in bands) == 2
    assert verdict(told(("2026-12-24T11:38:00", "2026-12-24T06:59:00", 1)).get(7)) == "Space-Track sent no forecast before it fell."


def test_the_track_record_matches_the_messages(confirmed):
    from app.core.reentry_pages import track_record
    df = pd.DataFrame(rows("reentry_messages"))
    for c in ("message_epoch", "predicted_decay_epoch"):
        df[c] = pd.to_datetime(df[c])
    n = held = 0
    for sid, m in df[df["satcat_id"].isin(confirmed)].sort_values("message_epoch").groupby("satcat_id"):
        end = m.iloc[-1]["predicted_decay_epoch"]
        for _, x in m.iloc[:-1].iterrows():
            if x["message_epoch"] < x["predicted_decay_epoch"] and x["message_epoch"] < end - timedelta(minutes=5):
                n += 1
                held += abs((x["predicted_decay_epoch"] - end).total_seconds()) <= x["decay_window_minutes"] * 60
    bands = [b for b in track_record(forecasts())["bands"] if b]
    assert (sum(b["forecasts"] for b in bands), sum(b["held"] for b in bands)) == (n, held) and n > 5


def test_the_city_answer_counts_real_passes():
    """Each pass within 300 km before the window closes, counted here from the path itself, minute by minute."""
    from app.core.explore_forecasts import Forecasts
    from app.core.reentry_pages import CITIES, overhead
    elements = json.loads((APP_DATA_DIR / "reentry_forecast_elements.json").read_text(encoding="utf-8"))["records"]
    F, at = Forecasts(doc("reentry_predictions"), elements), forecast_time()
    checked = 0
    for sid in (48572, 38248):
        o = F.get(sid)
        half = o["last"]["window"]
        over, sea = overhead(F, o, at)
        track = F.track(o, o["last"]["due"], half, 1, start=max(-half, (at - o["last"]["due"]).total_seconds() / 60))
        for city, (la, lo) in CITIES.items():
            count, near = 0, False
            for _, lon, lat in track:
                h = math.sin(math.radians(lat - la) / 2) ** 2 + math.cos(math.radians(la)) * math.cos(math.radians(lat)) * math.sin(math.radians(lon - lo) / 2) ** 2
                now = 2 * 6371 * math.asin(math.sqrt(h)) <= 300
                count, near = count + (now and not near), now
            assert over.get(city, 0) == count, (sid, city)
            checked += count
        assert 0.4 < sea < 1
    assert checked > 5


# ---- the shared tabs ---------------------------------------------------------------------------------------------

def test_a_subjects_tabs_lead_to_pages_that_answer(client):
    from app.core.topic_tabs import SUBJECTS, topic_tabs
    for subject, (name, pages) in SUBJECTS.items():
        html = topic_tabs(subject, pages[0][0])
        assert f'aria-label="{name}"' in html and html.count('aria-current="page"') == 1 and topic_tabs(subject).count("aria-current") == 0
        for _, label, href in pages:
            assert f'href="{href}"' in html and label in html and client.get(href).status_code == 200, href


# ---- weight and size ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("facts,said", [
    ({"length_m": 36.1, "diameter_m": 6.6, "span_m": 36.1, "shape": "Cyl + Pan"}, "36.1 m long, 6.6 m wide"),           # panels no wider than the body
    ({"length_m": 10.4, "diameter_m": 3.3, "span_m": 18.4, "shape": "Step Cyl + 2 Pan"}, "10.4 m long, 3.3 m wide, 18.4 m across its panels"),
    ({"length_m": 0.2, "diameter_m": 2.8, "span_m": 9.0, "shape": "Box + pan"}, "2.8 m wide, 0.2 m thick, 9 m across its panels"),   # a flat body
    ({"length_m": 9.4, "diameter_m": 3.0, "span_m": 12.0, "shape": "Cyl"}, "9.4 m long, 3 m wide"),                      # no panels named: no reach
    ({"length_m": 2.0, "diameter_m": None, "span_m": None, "shape": None}, "2 m long"),
    ({"length_m": None, "diameter_m": 1.5}, "1.5 m wide"),
    ({"length_m": None, "diameter_m": None, "span_m": None, "shape": None}, None),
    ({}, None)])
def test_size_is_said_in_words_from_gcats_figures(facts, said):
    from app.core.reentry_pages import size_words
    assert size_words(facts) == said


def test_an_objects_page_gives_its_weight_and_size_or_says_they_are_not_recorded():
    """A recorded weight is one of the figures at the top, with what GCAT's mass means behind its ⓘ; the size is under "What it was".
    What GCAT doesn't give reads "Not recorded", in the page and in the words sent before the scripts. Nothing is said about what survives."""
    from app.core.reentry_pages import object_page, object_words, subject
    f, at = forecasts(), forecast_time()
    R = load(f=f)
    past = [r for r in rows("reentries_past") if r["satcat_id"] and r["satcat_id"] not in f.objects]
    known = next(r for r in past if r["mass_kg"] and r["length_m"] and r["diameter_m"] and not r["flag_mass_estimated"])
    guessed = next(r for r in past if r["mass_kg"] and r["flag_mass_estimated"])
    bare = next(r for r in past if not r["mass_kg"] and not r["length_m"] and not r["diameter_m"])

    page = object_page(f, R, known["satcat_id"], at)
    top, what = words(page.split("<h2>How it ended</h2>")[1].split("</section>")[0]), words(page.split('id="fx-what"')[1])
    assert top.rstrip().endswith(" weight") and "estimated" not in top and "Not recorded" not in top
    assert f"Size {known['length_m']:g} m" in what or f"Size {known['diameter_m']:g} m wide" in what
    assert "Weight" not in what                                              # said once, at the top
    notes = html.unescape(" ".join(re.findall(r'data-note="([^"]*)"', page)))
    assert "a reasonable proxy for the mass of the object after its active lifetime" in notes    # GCAT's words for its dry mass
    assert "at launch (meaning, at initial orbital insertion)" in notes                           # ... and for its mass
    assert "of the main body of the object" in notes and "hopefully good to about 20 percent" not in notes
    assert "planet4589.org/space/gcat" in notes                                                    # GCAT credited behind the ⓘ, as elsewhere
    text = " ".join(object_words(subject(f, R, known["satcat_id"], at), at)[3])
    assert re.search(r"It was [\d.]+ m (long|wide), [\d.]+ m (wide|thick)", text) and "recorded" not in text.split("It was")[-1]

    page = object_page(f, R, guessed["satcat_id"], at)
    assert "weight, estimated" in words(page.split("<h2>How it ended</h2>")[1].split("</section>")[0])
    assert "hopefully good to about 20 percent" in html.unescape(" ".join(re.findall(r'data-note="([^"]*)"', page)))

    page = object_page(f, R, bare["satcat_id"], at)
    top, what = words(page.split("<h2>How it ended</h2>")[1].split("</section>")[0]), words(page.split('id="fx-what"')[1])
    assert "weight" not in top and "Size Not recorded" in what and "Weight Not recorded" in what
    assert what.index("Not recorded") > what.index("Country") if "Country" in what else True      # never the first thing said
    said = object_words(subject(f, R, bare["satcat_id"], at), at)
    assert said[3][-1] == "Its weight and size aren’t recorded." and "recorded" not in said[1]
    for each in (known, guessed, bare):
        assert not re.search(r"surviv", words(object_page(f, R, each["satcat_id"], at)).split("What it was")[1], re.I)


def test_a_forecast_objects_page_gives_weight_and_size_too():
    from app.core.reentry_pages import object_page, object_words, subject
    f, at = forecasts(), forecast_time()
    R = load(f=f)
    assert f.objects
    for sid in sorted(f.objects):
        s = subject(f, R, sid, at)
        r = s["facts"]
        page, said = object_page(f, R, sid, at), object_words(s, at)[3]
        what = words(page.split('id="fx-what"')[1])
        sized = bool(r.get("length_m") or r.get("diameter_m"))
        assert ("Size Not recorded" in what) != sized, sid
        assert ("Weight Not recorded" in what) != bool(r.get("mass_kg")), sid
        assert any("recorded." in p or re.match(r"It (is|was) [\d.]+ m ", p) for p in said), sid
        assert len(said[0]) > 20 and "recorded" not in said[0], sid


def test_each_photo_says_its_own_size():
    """The card keeps the photo's place from these numbers while it loads, so they must be the file's own (read from its JPEG header)."""
    from pathlib import Path
    from app.core.reentry_pages import PICTURES
    for picture in PICTURES.values():
        raw = (Path(__file__).resolve().parents[2] / picture["file"].lstrip("/")).read_bytes()
        at = 2
        while not 0xC0 <= raw[at + 1] <= 0xC3:   # from one segment to the next, to the frame's header
            at += 2 + int.from_bytes(raw[at + 2:at + 4], "big")
        assert picture["size"] == (int.from_bytes(raw[at + 7:at + 9], "big"), int.from_bytes(raw[at + 5:at + 7], "big")), picture["file"]
