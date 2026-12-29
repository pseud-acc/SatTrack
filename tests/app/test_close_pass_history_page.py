"""Events > Close passes, past passes (D-111's page; the owner's picks of 24 Dec 2026: cph3-range=A, cph1-badge=A).

The sample (tests/app_data/close_pass_history_index.json.* and close_passes/history/*.json.*) is five days cut from the
live files of 24 Dec 2026 (tests/app_data/README.md). Read here directly (gzip + json, hashlib, jsonschema), never through
the app, for the expected figures. Checked:
  * the sample meets the index and day contracts, and each file matches the SHA-256 the index names;
  * the sample covers every case the page words: held, farther, no close approach, found on re-screen, re-screen only
    (no predictions kept), due and not re-screened; an open day and frozen ones; the longest name;
  * every sample day is served by the day route, and the index by the dataset route;
  * "How this is worked out" explains Predicted and Re-screened only when past passes are published, words the
    re-screen ± as measured for re-screens, keeps the caution and the Space-Track citation, and carries no decision-log
    text, decision numbers, internal table versions or the word "backfill";
  * the contracts list D-119's backward buckets;
  * the page script words every reason a pass was not re-screened and has no "backfill" tag.
"""
import gzip
import hashlib
import json
import re

import jsonschema
import pytest

from _support import APP_DATA_DIR, REPO_ROOT

CONTRACTS = REPO_ROOT / "app" / "contracts"
HISTORY = APP_DATA_DIR / "close_passes" / "history"
SCRIPT = (REPO_ROOT / "static" / "viewer" / "close_passes.js").read_text(encoding="utf-8")


def index():
    return json.loads(gzip.decompress((APP_DATA_DIR / "close_pass_history_index.json.gz").read_bytes()))


def day(d):
    return json.loads(gzip.decompress((HISTORY / f"{d}.json.gz").read_bytes()))


def kind(ev, predicted_h):
    """What happened to a pass, written out independently of the page script (D-111 section 3)."""
    p, r = ev["predicted"], ev["rescreened"]
    if p is None:
        return "found" if predicted_h > 0 else "nopred"
    if ev["rescreen_state"] == "due":
        return "due"
    if r is None or ev["rescreen_state"] != "rescreened" or r["outcome"] == "not_rescreened":
        return "notrs"
    return {"within_threshold": "held", "farther": "farther"}.get(r["outcome"], "gone")


def test_the_sample_meets_its_contracts_and_the_index_names_its_files():
    idx = index()
    jsonschema.validate(idx, json.loads((CONTRACTS / "close_pass_history_index.schema.json").read_text("utf-8")))
    day_schema = json.loads((CONTRACTS / "close_pass_history_day.schema.json").read_text("utf-8"))
    assert [r["day"] for r in idx["records"]] == sorted(p.name[:10] for p in HISTORY.glob("*.json.gz"))
    for r in idx["records"]:
        for enc, key in (("br", "br_sha256"), ("gz", "gz_sha256")):
            assert hashlib.sha256((HISTORY / f"{r['day']}.json.{enc}").read_bytes()).hexdigest() == r[key]
        d = day(r["day"])
        jsonschema.validate(d, day_schema)
        assert (d["status"], len(d["records"])) == (r["status"], r["events"])


def test_the_sample_covers_every_case_the_page_words():
    kinds, statuses, names = set(), set(), set()
    for r in index()["records"]:
        d = day(r["day"])
        statuses.add(d["status"])
        for ev in d["records"]:
            kinds.add(kind(ev, d["coverage"]["predicted_h"]))
            names |= {ev["a"]["object_name"], ev["b"]["object_name"]}
    assert kinds == {"held", "farther", "gone", "found", "nopred", "due", "notrs"}
    assert statuses == {"open", "frozen"}
    assert "FOREST-18 MANGOSHRIKHAND" in names   # the longest name in the live data (text-never-overflows)


def test_every_sample_day_and_the_index_are_served(client):
    idx = client.get("/data/close_pass_history_index.json", headers={"Accept-Encoding": "gzip"})
    assert idx.status_code == 200 and json.loads(gzip.decompress(idx.data))["count"] == len(index()["records"])
    for r in index()["records"]:
        res = client.get(f"/data/close_passes/history/{r['day']}.json", headers={"Accept-Encoding": "gzip"})
        assert res.status_code == 200 and res.headers["ETag"] == f'"{r["gz_sha256"]}"'
        assert json.loads(gzip.decompress(res.data))["day"] == r["day"]
    assert client.get("/data/close_passes/history/2026-12-17.json").status_code == 404   # a day not in the index


def test_the_panel_explains_past_passes_in_visitor_words(client):
    text = client.get("/explore/fragment/close-passes").get_data(as_text=True)
    panel = text[text.index('id="cp-about"'):]
    assert "<b>Predicted:</b> worked out ahead of time" in panel and "It stays a prediction after the moment has passed." in panel
    assert "<b>Re-screened:</b> worked out again about a day later" in panel
    assert "measured for re-screens" in panel and "likely smaller here" not in panel
    assert "no predictions were kept, so those days show re-screened passes only" in panel
    assert "must not be used for conjunction (collision) assessment" in panel and "USSPACECOM via Space-Track.org" in panel
    assert "backfill" not in text.lower()
    assert not re.search(r"\bD-\d{3}\b|Decided \(owner|run_\d{4}|m\d-spacetrack_gp", text)


def test_without_published_history_the_panel_says_nothing_about_past_passes():
    from app.core import close_passes
    from app.core.state import _dataset_doc, get_app_data
    doc = _dataset_doc(get_app_data()["data"]["datasets"]["close_passes"], "close_passes")
    assert "Re-screened" not in close_passes.page(doc, history=False)
    assert "Re-screened" in close_passes.page(doc, history=True)


@pytest.mark.parametrize("name", ["close_passes", "close_pass_history_day"])
def test_the_contracts_list_the_backward_error_buckets(name):
    text = (CONTRACTS / f"{name}.schema.json").read_text("utf-8")
    for bucket in ("after_0_6", "after_6_12", "after_12_24", "after_24_48", "after_48_72"):
        assert bucket in text


def test_the_page_script_words_every_reason_and_has_no_backfill_tag():
    schema = json.loads((CONTRACTS / "close_pass_history_day.schema.json").read_text("utf-8"))
    rec = schema["properties"]["records"]["items"]["properties"]
    notes = {n for n in rec["rescreen_note"]["enum"] if n}
    gone = {n for n in rec["rescreened"]["properties"]["reason"]["enum"] if n in ("beyond_50_km", "no_minimum_in_interval")}
    for n in notes:
        assert re.search(rf"\b{n}: \"", SCRIPT), f"no wording for {n}"
    for n in gone:
        assert re.search(rf"\b{n}: \"", SCRIPT), f"no wording for {n}"
    assert "backfill" not in re.sub(r"//.*", "", SCRIPT).lower()
