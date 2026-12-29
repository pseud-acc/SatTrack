"""Tests: scripts/build_data_dictionary.py. The committed app/core/data/data_dictionary.json (the Data section's
dictionary, read by the app) must match a fresh build from the docs blocks and the contracts, list every field of
every copied dataset's contract in order, and carry no internal text for visitors (decision numbers, model names)."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

PIPELINE = Path(__file__).resolve().parents[2]
REPO = PIPELINE.parent
_spec = importlib.util.spec_from_file_location("build_data_dictionary", PIPELINE / "scripts" / "build_data_dictionary.py")
b = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(b)


def test_committed_dictionary_is_up_to_date():
    assert b.main(["--check"]) == 0, "run: python pipeline/scripts/build_data_dictionary.py"


def test_every_contract_field_is_listed_in_order_with_a_definition():
    built = b.build()
    assert [d["dataset"] for d in built["datasets"]] == list(b.DATASETS)
    for ds in built["datasets"]:
        contract = json.loads((REPO / "app" / "contracts" / f"{ds['dataset']}.schema.json").read_text(encoding="utf-8"))
        records = contract["properties"]["records"]
        record = records.get("items") or {}
        if "$ref" in record:
            record = contract["$defs"][record["$ref"].rsplit("/", 1)[-1]]
        assert [f["field"] for f in ds["fields"]] == list(record["properties"]), ds["dataset"]
        for f in ds["fields"]:
            assert len(f["definition"]) >= 20, (ds["dataset"], f["field"])


def test_no_internal_text_reaches_visitors():
    text = json.dumps(b.build(), ensure_ascii=False)
    assert not re.search(r"\bD-\d{3}\b", text)
    assert not re.search(r"\b[a-z0-9]+__[a-z0-9_]+\b", text)
    assert not re.search(r"\bbatch \d", text, flags=re.I)
    assert "wikipedia" not in text.lower()


def test_visitor_text_drops_decision_numbers_and_model_sentences():
    assert b.visitor_text("Active or Inactive (D-123). Built in int__thing from GCAT. E.g. Active.") == \
        "Active or Inactive. E.g. Active."


def test_source_line_becomes_publishers():
    text = "A thing.\n\nSource: SatTrack-derived. Inputs: GCAT https://planet4589.org/space/gcat/ and Space-Track https://www.space-track.org/documentation."
    assert b.source_of(text) == {"derived": True, "publishers": [["GCAT (J. McDowell)", "https://planet4589.org/space/gcat/"],
                                                                 ["Space-Track.org", "https://www.space-track.org/documentation"]]}
    assert b.source_of("No source line.") is None
