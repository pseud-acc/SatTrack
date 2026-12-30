"""The datasets are read with each repeated text value held once, and pages are cached compressed (D-069, memory)."""
import gzip
import json

import pytest

from app.core import shared_json
from app.core.data_pages import PageCache

DOC = {"dataset": "x", "count": 2, "records": [
    {"owner": "Société Européenne", "n": 1, "f": 1.5, "none": None, "yes": True, "at": {"owner": "Société Européenne"}},
    {"owner": "Société Européenne", "n": 2, "tags": ["a", "a"], "empty": "", "at": {"owner": "other"}},
]}


def packed(doc):
    return gzip.compress(json.dumps(doc).encode("utf-8"))


def test_a_dataset_reads_exactly_as_json_would():
    assert shared_json.load(packed(DOC)) == DOC
    assert list(shared_json.load(packed(DOC))["records"][0]) == list(DOC["records"][0])   # field order kept


def test_equal_text_is_one_object_within_and_across_datasets():
    seen = {}
    first, second = shared_json.load(packed(DOC), seen), shared_json.load(packed(DOC), seen)
    owners = [r["owner"] for d in (first, second) for r in d["records"]] + [first["records"][0]["at"]["owner"]]
    assert len({id(o) for o in owners}) == 1


@pytest.mark.parametrize("body", [b"not gzip", gzip.compress(b"{broken"), gzip.compress(b"\xff\xfe")])
def test_a_damaged_file_still_raises(body):
    with pytest.raises(Exception):
        shared_json.load(body)


def test_a_cached_page_comes_back_unchanged_and_is_made_once():
    cache, made = PageCache(2), []
    text = "<p>Société · 5 km ± 1 🛰</p>" * 500

    def make():
        made.append(1)
        return text

    assert cache.get("a", make) == text == cache.get("a", make)
    assert made == [1]
    assert len(cache.pages["a"]) < len(text) / 10


def test_the_page_cache_drops_the_page_used_longest_ago():
    cache = PageCache(2)
    for key in ("a", "b", "a", "c"):
        cache.get(key, lambda key=key: key)
    assert list(cache.pages) == ["a", "c"]
