"""The groupings dataset (roadmap 3.14b): every constellation and satellite system SatTrack shows, with its definition
and source where its publisher gives one and its member and working counts (docs/app-data-contract.md).

load(dataset) -> Groupings, or None when the dataset is not published or can't be read. `dataset` is the app's copy of
one dataset ({encoding: {"body", "sha256"}}, app/core/state.py), e.g. app_data["data"]["datasets"].get("groupings").
The dataset is optional (like the re-entry datasets, D-064): a page that would show a grouping's definition or source
leaves it out when this returns None, and a grouping the dataset doesn't list gets None from Groupings.get.

Nothing reads this yet: the filter rows' popovers and the Explore pages come in later pull requests (after the look
refresh, #164). The records keep the mart's own field names (dim__satellite_grouping), with no renaming layer.
A definition is null for a CelesTrak grouping, because CelesTrak publishes a group's title only; grouping_source_name
and grouping_source_url always say where the grouping comes from.
"""
import gzip
import json

NAME = "groupings"
SCHEMAS = {1}                     # the envelope versions this reader knows; any other is refused (the data contract)
KINDS = ("constellation", "system")


class Groupings:
    """The dataset's records, looked up by kind and name, with its envelope's credit lines."""

    def __init__(self, doc):
        self.records = doc["records"]
        self.attribution = list(doc.get("attribution") or [])
        self.generated_at = doc.get("generated_at")
        self._by_key = {(r["grouping_kind"], r["grouping_name"]): r for r in self.records}

    def __len__(self):
        return len(self.records)

    def get(self, kind, name):
        """The record of one grouping, e.g. get("constellation", "Starlink"), or None when it isn't listed."""
        return self._by_key.get((kind, name))

    def of_kind(self, kind):
        """Every record of one kind, in the dataset's order (by name)."""
        return [r for r in self.records if r["grouping_kind"] == kind]


def load(dataset):
    """Groupings from the app's copy of the dataset, or None when it is absent, unreadable, of an unknown schema, or
    inconsistent (its count, its key)."""
    try:
        doc = json.loads(gzip.decompress(dataset["gzip"]["body"]))
    except Exception:   # absent or unreadable: optional
        return None
    if not isinstance(doc, dict) or doc.get("dataset") != NAME or doc.get("schema") not in SCHEMAS:
        return None
    records = doc.get("records")
    if not isinstance(records, list) or doc.get("count") != len(records):
        return None
    try:
        keys = [(r["grouping_kind"], r["grouping_name"]) for r in records]
    except (KeyError, TypeError):
        return None
    if len(set(keys)) != len(keys) or any(k not in KINDS or not name for k, name in keys):
        return None
    return Groupings(doc)
