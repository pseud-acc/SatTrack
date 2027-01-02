"""The three datasets behind Satellite stories (D-156): their samples follow their contracts, both copies are the same, the app
serves them, and what the pages rely on holds in them. Expected figures are counted here, from the samples' records."""
import gzip
import json
import re

import brotli
import pytest
from jsonschema import Draft202012Validator

from app.core import data_reload
from tests.app._support import APP_DATA_DIR, REPO_ROOT

NAMES = ("station_crews", "station_components", "satellite_stories")


def sample(name):
    body = gzip.decompress((APP_DATA_DIR / f"{name}.json.gz").read_bytes())
    assert brotli.decompress((APP_DATA_DIR / f"{name}.json.br").read_bytes()) == body
    return json.loads(body)


@pytest.mark.parametrize("name", NAMES)
def test_the_sample_follows_its_contract_and_is_served(client, name):
    doc = sample(name)
    schema = json.loads((REPO_ROOT / "app" / "contracts" / f"{name}.schema.json").read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(doc)) == []
    key = doc["key"] if isinstance(doc["key"], list) else [doc["key"]]
    keys = [tuple(r[k] for k in key) for r in doc["records"]]
    assert keys == sorted(set(keys)) and doc["count"] == len(keys)
    assert client.get(f"/data/{name}.json").get_json(force=True) == doc


def test_no_one_is_both_home_and_aboard_and_every_stay_ends_after_it_starts():
    rows = sample("station_crews")["records"]
    for r in rows:
        assert (r["landing_datetime"] is None) == bool(r["flag_aboard"]), r
        assert r["landing_datetime"] is None or r["landing_datetime"] > r["launch_datetime"], r
    assert len({r["people_updated_at"] for r in rows}) == 1       # one issue of GCAT's tables, never two mixed


def test_every_story_names_its_sources_and_its_photos_their_licence():
    """No Wikipedia and no rival tracker; a plan that may change has a page whose words the weekly watch can check, or is a PDF."""
    stories = sample("satellite_stories")["records"]
    links, photos = [], []

    def walk(node):
        if isinstance(node, dict):
            links.extend(v for k, v in node.items() if k.endswith("url") and v)
            if "licence" in node:
                photos.append(node)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(stories)
    assert len(links) > 50 and not [u for u in links if re.search("wikipedia|orbitalradar|satellitemap", u)]
    assert photos and all(p["credit"] and p["licence"] and p["changes"] and p["original_url"] for p in photos)
    for s in stories:
        if s["ending"] and s["ending"]["flag_plan_may_change"]:
            pages = s["ending"]["sources"]
            assert any(p.get("quote") for p in pages) or all(p["url"].endswith(".pdf") for p in pages), s["story_key"]


def test_every_piece_a_story_weighs_is_in_the_catalogue():
    held = {(r["component_name"], r["joined_datetime"][:10]) for r in sample("station_components")["records"]}
    asked = {(c["component_name"], c["joined_date"]) for s in sample("satellite_stories")["records"] if s["built"]
             for p in s["built"]["pieces"] for c in p["gcat_components"]}
    assert asked and asked <= held


@pytest.mark.parametrize("name", NAMES)
def test_the_app_refuses_the_dataset_when_it_breaks_its_contract(name):
    from tests.app.test_data_reload import held
    doc = sample(name)
    assert data_reload.dataset_problems({name: held(doc)}) == []
    assert data_reload.dataset_problems({name: held({**doc, "key": "x"})}) == [f"{name}: envelope breaks its contract at key"]
