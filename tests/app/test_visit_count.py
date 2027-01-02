"""The cookie-free visitor count (app/core/visit_count.py, D-137): what counts, what doesn't, what is kept, and that it is
off unless asked for and can't fail a page. A small Flask app stands in for the site where only the hook matters."""
import json
import re
import time
from datetime import datetime, timedelta, timezone

from pathlib import Path

import pytest
from flask import Flask, Response, redirect

from app.core import visit_count as V

CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
BROWSER = {"User-Agent": CHROME, "Accept-Language": "en-GB", "Accept": "text/html,*/*", "Sec-Fetch-Dest": "document",
           "X-Forwarded-For": "203.0.113.7"}


class Clock:
    def __init__(self):
        self.at = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)

    def __call__(self):
        return self.at


def site(environ=None):
    server = Flask(__name__)
    server.add_url_rule("/", "home", lambda: "<p>home")
    server.add_url_rule("/about", "about", lambda: "<p>about")
    server.add_url_rule("/satellite/<n>", "sat", lambda n: "<p>sat")
    server.add_url_rule("/explore/fragment/<n>", "part", lambda n: "<p>part")
    server.add_url_rule("/data/objects.json", "data", lambda: Response("{}", mimetype="application/json"))
    server.add_url_rule("/same", "same", lambda: Response(status=304))
    server.add_url_rule("/old", "old", lambda: redirect("/about", 301))
    count = V.register_visit_count(server, {V.ENV: "memory"} if environ is None else environ)
    return server.test_client(), count


def totals(count):
    return count.day.totals() if count.day else None


# ---- off by default -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("environ", [{}, {V.ENV: ""}, {V.ENV: "s4"}, {V.ENV: "1"}])
def test_off_unless_the_setting_names_a_store(environ):
    server = Flask(__name__)
    assert V.register_visit_count(server, environ) is None
    assert not server.after_request_funcs and not V.is_on(server)


def test_the_site_ships_with_it_off(app_module):
    assert not V.is_on(app_module.server)


# ---- what counts --------------------------------------------------------------------------------------------------------
def test_a_page_load_is_counted_once_with_coarse_facts_only():
    client, count = site()
    client.get("/about", headers={**BROWSER, "Referer": "https://www.example.org/private/path?q=me"})
    assert totals(count) == {"date": count.day.date, "boot": count.tally.boot, "visitors": 1, "pages": {"/about": {"2xx": 1}},
                             "referrers": {"example.org": 1}, "browsers": {"Chrome, computer": 1}, "events": {}}


@pytest.mark.parametrize("path, change", [
    ("/data/objects.json", {}), ("/explore/fragment/orbits", {}), ("/about", {"Sec-Fetch-Dest": "empty"}),
    ("/about", {"Sec-Fetch-Dest": "iframe"}), ("/about", {"Sec-Purpose": "prefetch;prerender"}), ("/about", {"Purpose": "prefetch"}),
    ("/about", {"X-Moz": "prefetch"}), ("/about", {"Accept-Language": None}), ("/about", {"User-Agent": None}),
    ("/about", {"Sec-Fetch-Dest": None, "Accept": "*/*"}),
    *[("/about", {"User-Agent": ua}) for ua in (
        "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", "curl/8.5.0", "python-requests/2.32",
        "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)",
        "Mozilla/5.0 (compatible; ClaudeBot/1.0)", "Mozilla/5.0 (compatible; bingbot/2.0)", "DuckDuckBot/1.1", "Mozilla/5.0 HeadlessChrome/143",
        "Mozilla/5.0 (compatible; UptimeRobot/2.0)", "facebookexternalhit/1.1", "Mozilla/5.0 (compatible; YandexBot/3.0)",
        "Mozilla/5.0 (compatible; Baiduspider/2.0)", "Mozilla/5.0 (compatible; AhrefsBot/7.0)", "Mozilla/5.0 (Linux) Google-InspectionTool/1.0")]])
def test_what_is_not_a_visitor_opening_a_page_is_left_out(path, change):
    client, count = site()
    headers = {k: v for k, v in {**BROWSER, **change}.items() if v is not None}
    if "User-Agent" not in headers:
        headers["User-Agent"] = ""
    assert client.get(path, headers=headers).status_code == 200
    assert totals(count) is None
    client.head("/about", headers=BROWSER)
    client.post("/about", headers=BROWSER)
    assert totals(count) is None


def test_a_real_phone_whose_name_ends_in_bot_is_no_crawler():
    assert not V.is_bot("Mozilla/5.0 (Linux; Android 13; CUBOT KINGKONG 9) AppleWebKit/537.36 Chrome/143.0 Mobile Safari/537.36", "fr")


def test_an_old_browser_without_fetch_headers_and_a_page_already_held_count():
    client, count = site()
    client.get("/about", headers={k: v for k, v in BROWSER.items() if k != "Sec-Fetch-Dest"})
    client.get("/same", headers=BROWSER)   # 304
    assert totals(count)["pages"] == {"/about": {"2xx": 1}, "other": {"2xx": 1}} and totals(count)["visitors"] == 1


def test_redirects_and_missing_pages_are_answers_not_visitors():
    client, count = site()
    client.get("/old", headers=BROWSER)
    client.get("/wp-login.php", headers=BROWSER)
    assert totals(count) == {"date": count.day.date, "boot": count.tally.boot, "visitors": 0, "pages": {"other": {"3xx": 1, "4xx": 1}}, "referrers": {}, "browsers": {}, "events": {}}


@pytest.mark.parametrize("path, group", [
    ("/", "/"), ("/sat_visualisation", "/sat_visualisation"), ("/satellite/25544", "/satellite/*"), ("/fleets", "/fleets"),
    ("/fleets/starlink", "/fleets/*"), ("/data/objects", "/data/*"), ("/what-satellites-do", "/what-satellites-do"), ("/what-satellites-do/weather", "/what-satellites-do/*"), ("/for/journalists", "/for/*"),
    ("/forum", "other"),
    # a page that moved with the menu by topic keeps the group it was saved under before (D-147), so its series carries on
    ("/in-orbit/orbit-history/25544", "/events/orbit-history"), ("/in-orbit/orbits/", "/explore/orbits"), ("/in-orbit", "/explore"), ("/in-orbit/growth", "/explore/growth"),
    ("/re-entries/soon", "/events/reentries/soon"), ("/re-entries", "/re-entries"), ("/re-entries/25544", "/events/reentries"), ("/re-entries/past", "/events/reentries/history"),
    ("/launches/upcoming", "/events/launches"), ("/launches/1958-bet", "/events/launches"), ("/launches", "/launches"), ("/launches/", "/launches"), ("/launches/left-in-orbit", "/explore/launches"),
    ("/events", "other"), ("/explore/orbits", "other"),   # the old addresses themselves only redirect now
    ("/privacy", "/privacy"), ("/a/made-up/address", "other"), ("/satellite", "other")])
def test_page_groups_are_a_closed_list(path, group):
    assert V.page_group(path) == group


@pytest.mark.parametrize("referrer, domain", [
    (None, "none"), ("", "none"), ("https://www.sattrackapp.com/fleets", "this site"), ("https://sattrackapp.com", "this site"),
    ("https://news.ycombinator.com/item?id=1", "news.ycombinator.com"), ("https://user:pw@www.bbc.co.uk:8443/x", "bbc.co.uk"),
    ("http://192.168.1.4/", "other"), ("http://localhost/", "other"), ("android-app://com.reddit.frontpage/", "com.reddit.frontpage"),
    ("http://[bad", "other"), ("https://<script>.com", "other"), ("https://" + "a" * 300 + ".com", "other"), ("nonsense", "other")])
def test_only_the_referring_domain_is_read(referrer, domain):
    assert V.referring_domain(referrer) == domain


@pytest.mark.parametrize("ua, kind", [
    (CHROME, "Chrome, computer"), (IPHONE, "Safari, phone"), (CHROME + " Edg/143.0", "Edge, computer"), (CHROME + " OPR/120", "Other, computer"),
    ("Mozilla/5.0 (Android 15; Mobile; rv:140.0) Gecko/140.0 Firefox/140.0", "Firefox, phone"), ("Mozilla/5.0 (Something)", "Other, computer")])
def test_browser_classes_are_coarse(ua, kind):
    assert V.browser_class(ua) == kind


# ---- the visitor's address and the daily key ----------------------------------------------------------------------------
def test_the_address_is_the_one_herokus_router_appended():
    assert V.client_address("203.0.113.7", "10.1.2.3") == "203.0.113.7"
    assert V.client_address("6.6.6.6, 7.7.7.7,203.0.113.7", "10.1.2.3") == "203.0.113.7"   # the rest is the client's to invent
    assert V.client_address(None, "127.0.0.1") == "127.0.0.1" and V.client_address("", None) == ""


def test_a_visitor_counts_once_a_day_and_a_made_up_address_does_not_make_two():
    client, count = site()
    for forwarded in ("203.0.113.7", "1.1.1.1, 203.0.113.7", "2.2.2.2, 203.0.113.7"):
        client.get("/", headers={**BROWSER, "X-Forwarded-For": forwarded})
    assert totals(count)["visitors"] == 1 and totals(count)["pages"]["/"]["2xx"] == 3
    client.get("/", headers={**BROWSER, "X-Forwarded-For": "203.0.113.8"})
    client.get("/", headers={**BROWSER, "User-Agent": IPHONE})
    assert totals(count)["visitors"] == 3


def test_the_key_is_new_each_day_and_the_old_day_leaves_only_totals():
    clock = Clock()
    count = V.VisitCount(V.MemoryStore(), now=clock)
    visit = ("/", 200, "203.0.113.7", CHROME, None)
    count.record(*visit)
    held = lambda: bytes(count.tally.block[18:50])   # noqa: E731
    key, tally = held(), count.day.tally
    count.record(*visit)
    assert held() == key and len(set(key)) > 8 and count.day.tally == tally
    clock.at += timedelta(days=1)
    count.record(*visit)
    assert held() != key and count.day.tally != tally   # the same visitor can't be matched to yesterday's mark
    assert count.waiting == [{"date": "2026-12-30", "boot": count.tally.boot, "visitors": 1, "pages": {"/": {"2xx": 2}}, "referrers": {"none": 2},
                              "browsers": {"Chrome, computer": 2}, "events": {}}]
    assert not any(V.VisitCount(V.MemoryStore()).tally.block[18:50])


def test_a_restarted_worker_does_not_count_todays_visitors_again():
    """The app restarts its worker when new data arrives; gunicorn's process holds the tally (gunicorn.conf.py)."""
    clock, block = Clock(), V.shared_tally()
    first, second, later = (V.VisitCount(V.MemoryStore(), now=clock) for _ in range(3))
    first.share(block)
    first.record("/", 200, "203.0.113.7", CHROME, None)
    second.share(block)
    second.record("/", 200, "203.0.113.7", CHROME, None)
    second.record("/", 200, "203.0.113.8", CHROME, None)
    a, b = first.day.totals(), second.day.totals()
    assert b["visitors"] == 2 and a["boot"] == b["boot"] and first.part != second.part
    assert a["pages"]["/"]["2xx"] + b["pages"]["/"]["2xx"] == 3   # page loads add up across parts
    later.share(V.shared_tally())
    later.record("/", 200, "203.0.113.7", CHROME, None)
    assert later.day.totals()["boot"] != a["boot"]   # a new dyno is told apart


def test_gunicorns_settings_hand_the_tally_to_each_worker():
    import importlib.util
    from types import SimpleNamespace
    from _support import REPO_ROOT
    spec = importlib.util.spec_from_file_location("gunicorn_conf", REPO_ROOT / "gunicorn.conf.py")
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    conf.on_starting(None)
    counts = []
    for _ in range(2):
        server = Flask(__name__)
        counts.append(V.register_visit_count(server, {V.ENV: "memory"}))
        conf.post_worker_init(SimpleNamespace(wsgi=server))
    assert counts[0].tally.block is counts[1].tally.block is conf.visit_tally
    conf.post_worker_init(SimpleNamespace(wsgi=Flask(__name__)))   # the count off: nothing to do


def test_the_s3_store_writes_one_file_a_part_and_reads_nothing():
    class Client:
        calls = []

        def put_object(self, **k):
            self.calls.append(k)

    count = V.VisitCount(V.S3Store(Client(), {"SATTRACK_S3_BUCKET": "b"}), now=Clock())
    for _ in range(2):
        count.record("/", 200, "203.0.113.7", CHROME, None)
        count.save()
    assert [c["Key"] for c in Client.calls] == [f"site_stats/daily/2026-12-30/{count.part}.json"] * 2
    body = json.loads(Client.calls[-1]["Body"])
    assert body["pages"] == {"/": {"2xx": 2}} and body["visitors"] == 1 and Client.calls[-1]["Bucket"] == "b"
    assert "203.0.113" not in str(Client.calls) and "Mozilla" not in str(Client.calls)


def test_the_address_and_browser_are_kept_nowhere_and_logged_nowhere(capsys):
    client, count = site()
    client.get("/", headers=BROWSER)
    count.save()
    held = repr({k: v for k, v in vars(count).items()}) + repr(vars(count.day)) + repr(count.store.days)
    assert "203.0.113.7" not in held and "AppleWebKit" not in held
    said = capsys.readouterr()
    assert "203.0.113" not in said.out + said.err and "Mozilla" not in said.out + said.err


# ---- bounds --------------------------------------------------------------------------------------------------------------
def test_memory_is_bounded_and_the_estimate_is_close():
    count = V.VisitCount(V.MemoryStore(), now=Clock())
    for i in range(20_000):
        count.record(f"/made-up/{i}", 200, f"10.{i >> 16}.{i >> 8 & 255}.{i & 255}", CHROME, f"https://site{i}.example/")
    day = count.day.totals()
    assert len(count.day.tally) == 16_384 and len(day["referrers"]) <= V.MAX_REFERRERS + 1 and list(day["pages"]) == ["other"]
    assert day["referrers"]["other"] == 20_000 - V.MAX_REFERRERS
    assert abs(day["visitors"] - 20_000) < 400
    assert len(json.dumps(day)) < 10_000


def test_finished_days_wait_for_a_store_that_is_down_and_no_more_than_a_few():
    class Down:
        saved = []
        up = False

        def save(self, totals, part):
            if not self.up:
                raise OSError("secret 203.0.113.7")
            self.saved.append(totals["date"])

    clock, store = Clock(), Down()
    count = V.VisitCount(store, now=clock)
    for _ in range(6):
        count.record("/", 200, "203.0.113.7", CHROME, None)
        V.quietly(count.save)
        clock.at += timedelta(days=1)
    assert [w["date"] for w in count.waiting] == ["2027-01-01", "2027-01-02", "2027-01-03"]
    store.up = True
    count.save()
    assert store.saved == ["2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04"] and count.waiting == []


# ---- it can't touch a page ---------------------------------------------------------------------------------------------
def test_a_failure_never_reaches_the_page_or_tells_the_log_who(monkeypatch, capsys):
    client, count = site()
    monkeypatch.setattr(V, "_said", set())

    def broken(*args):
        raise RuntimeError("203.0.113.7 " + CHROME)
    monkeypatch.setattr(count, "record", broken)
    for _ in range(3):
        response = client.get("/about", headers=BROWSER)
        assert response.status_code == 200 and response.data == b"<p>about"
    out = capsys.readouterr().out
    assert out.count("Visit count: RuntimeError") == 1 and "203.0.113" not in out and "Mozilla" not in out


def test_saving_waits_its_turn_off_the_request_and_a_slow_store_delays_nobody():
    class Slow(V.MemoryStore):
        def save(self, totals, part):
            time.sleep(1)
            super().save(totals, part)

    client, count = site()
    count.store, count.save_seconds = Slow(), 0
    start = time.perf_counter()
    for _ in range(20):
        client.get("/", headers=BROWSER)
    assert time.perf_counter() - start < 0.8
    deadline = time.time() + 10
    while not count.store.days and time.time() < deadline:
        time.sleep(0.05)
    [(date, part)] = count.store.days
    assert part == count.part and re.fullmatch(r"[0-9a-f]{8}", part)


def test_counting_adds_no_measurable_delay():
    count = V.VisitCount(V.MemoryStore())
    count.record("/", 200, "a", CHROME, None)
    start = time.perf_counter()
    for i in range(2_000):
        V.is_bot(CHROME, "en")
        count.record("/satellite/25544", 200, "203.0.113.7", CHROME, "https://example.org/")
    each = (time.perf_counter() - start) / 2_000
    print(f"visit count: {each * 1e6:.0f} microseconds a page load")
    assert each < 0.002


# ---- actions inside a page (D-142) -----------------------------------------------------------------------------------------
ACTION = {"User-Agent": CHROME, "Accept-Language": "en-GB", "Sec-Fetch-Site": "same-origin", "Content-Type": "text/plain;charset=UTF-8"}


def test_an_action_adds_one_to_the_day_s_total_and_nothing_else():
    client, count = site()
    for _ in range(2):
        r = client.post(V.EVENT_ROUTE, data="satellite_follow", headers=ACTION)
        assert (r.status_code, r.data) == (204, b"")
    got = totals(count)
    assert got["events"] == {"Followed a satellite": 2}
    assert (got["pages"], got["visitors"], got["referrers"], got["browsers"]) == ({}, 0, {}, {})


@pytest.mark.parametrize("body, change", [
    ("something else", {}), ("", {}), ("satellite_follow " * 10, {}), ("satellite_follow", {"Sec-Fetch-Site": "cross-site"}),
    ("satellite_follow", {"User-Agent": "curl/8.5.0"}), ("satellite_follow", {"Accept-Language": ""})])
def test_any_other_name_or_sender_is_ignored_with_the_same_answer(body, change):
    client, count = site()
    assert client.post(V.EVENT_ROUTE, data=body, headers={**ACTION, **change}).status_code == 204
    assert totals(count) is None


def test_the_route_answers_the_same_while_the_count_is_off():
    client, count = site({})
    assert count is None and client.post(V.EVENT_ROUTE, data="satellite_follow", headers=ACTION).status_code == 204


def test_the_scripts_and_the_list_name_the_same_actions():
    root = Path(V.__file__).resolve().parents[2]
    text = "\n".join(p.read_text(encoding="utf-8") for d in ("assets", "static/viewer", "static/pages", "static/passes") for p in (root / d).glob("*.js"))
    sent = set(re.findall(r'(?:sattrackDid(?:Once)?|\bdid)\("(\w+)"\)', text)) | {"satellite_follow", "satellite_orbit", "link_copied", "data_taken"}
    kinds = re.search(r"const FILTER_KIND = \{(.*?)\};", text, re.S)[1]
    sent |= {f"filter_{k}" for k in re.findall(r': "(\w+)"', kinds)}
    assert sent == set(V.EVENTS) and max(map(len, V.EVENTS)) <= 40
