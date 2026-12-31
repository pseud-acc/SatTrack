"""Build the Data section's dictionary (app/core/data/data_dictionary.json) from the sourced column definitions.

The app's Data pages (/data/dictionary and each dataset page's ⓘ help) show every field of the published datasets in
plain words with its source. The app cannot read the definitions at run time (pipeline/ and docs/ are left out of the
Heroku slug, .slugignore), so this script writes them into a committed file, and a test
(pipeline/ingestion/tests/test_data_dictionary.py) fails when the file is not what a fresh build gives.

For each dataset in DATASETS, in its contract's record order (app/contracts/<dataset>.schema.json):
- definition: the dbt docs block the analysis YAML names for the column (transform/analyses/app_export), else the
  block `col__<field>` (transform/docs: the sourced definitions, docs/column_definitions), else the contract's own
  description of the field. A field with none is listed with an empty definition.
- source: the block's "Source:" line, reduced to its publishers and their addresses (a derived field names the
  publishers of its inputs and says SatTrack worked it out). A contract description has no source of its own; the page
  then shows the dataset's credits.
Visitor text (owner rule, 24 Dec 2026): no decision numbers, batch references or internal model names reach the file;
a sentence naming a dbt model (`xxx__yyy`) is dropped, and "(D-123)" and "batch 8 #24" phrases are removed.
Deterministic: the same inputs give the same bytes.

    python pipeline/scripts/build_data_dictionary.py          # write the file
    python pipeline/scripts/build_data_dictionary.py --check  # exit 1 if the committed file differs
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
CONTRACTS = REPO / "app" / "contracts"
OUT = REPO / "app" / "core" / "data" / "data_dictionary.json"
DOCS = ROOT / "transform" / "docs"
ANALYSES_YML = ROOT / "transform" / "analyses" / "app_export" / "_app_export__analyses.yml"
# The published datasets with dated copies (D-122), in the Data pages' order
DATASETS = ("objects", "object_detail", "satellite_lifecycle", "close_passes", "reentry_predictions",
            "reentries_recent", "recent_manoeuvres", "history_yearly", "groupings", "fcc_filings")
_BLOCK = re.compile(r"\{%\s*docs\s+([a-z_0-9]+)\s*%\}(.*?)\{%\s*enddocs\s*%\}", re.S)
_REF = re.compile(r"-\s+name:\s+([a-z_0-9]+)\s*\n\s+description:\s*'\{\{\s*doc\(\s*\"([a-z_0-9]+)\"\s*\)\s*\}\}'")
URL = re.compile(r"https?://[^\s;,)]+")
# Publishers by address (the docs' Source lines cite these); anything else is cited by its host
PUBLISHERS = (("planet4589.org", "GCAT (J. McDowell)"), ("space-track.org", "Space-Track.org"),
              ("ccsds.org", "CCSDS"), ("celestrak.org", "CelesTrak (Dr T.S. Kelso)"),
              ("thespacedevs.com", "Launch Library 2 (The Space Devs)"), ("pycountry", "ISO 3166 country lists (pycountry)"),
              ("geonames.org", "GeoNames"), ("fcc.gov", "FCC"), ("govinfo.gov", "Code of Federal Regulations"), ("nasa.gov", "NASA"), ("esa.int", "ESA"))


def blocks() -> dict:
    out = {}
    for f in sorted(DOCS.rglob("*.md")):
        for name, text in _BLOCK.findall(f.read_text(encoding="utf-8").replace("\r\n", "\n")):
            out.setdefault(name, text.strip())
    return out


def analysis_refs() -> dict:
    """{dataset: {column: block}} from the analysis YAML's column lists."""
    yml = ANALYSES_YML.read_text(encoding="utf-8").replace("\r\n", "\n")
    out = {}
    for part in re.split(r"\n  - name: app__", yml)[1:]:
        name, _, rest = part.partition("\n")
        out[name.strip()] = dict(_REF.findall(rest))
    return out


def record_fields(dataset: str) -> list[tuple[str, dict]]:
    contract = json.loads((CONTRACTS / f"{dataset}.schema.json").read_text(encoding="utf-8"))
    record = contract.get("$defs", {}).get("record") or contract["properties"]["records"].get("items", {})
    if "$ref" in record:
        record = contract["$defs"][record["$ref"].rsplit("/", 1)[-1]]
    return list(record.get("properties", {}).items())


def visitor_text(text: str) -> str:
    """Plain words for visitors: no decision numbers, batch references or model names."""
    text = " ".join(text.split())
    text = re.sub(r"\s*\((?:[^()]*\b)?D-\d{3}(?:[^()]*)?\)", "", text)
    text = re.sub(r"\s*\(Batch [^)]*\)", "", text, flags=re.I)
    text = re.sub(r",?\s*(?:by )?the Vague Date rule of batch \d+[a-z]? #\d+", " by GCAT's vague-date rule", text)
    text = re.sub(r"\s*(?:of |in )?batch \d+[a-z]?(?: #\d+)?", "", text, flags=re.I)
    text = re.sub(r"\bD-\d{3}\b", "", text)
    sentences = re.split(r"(?<=[.;])\s+(?=[A-Z`(\"])", text)
    kept = [s for s in sentences if not re.search(r"`?[a-z0-9]+__[a-z0-9_]+`?", s)]
    out = " ".join(kept).strip().replace("`", "")   # markdown code marks: plain text on the page and in the CSV
    return re.sub(r"\s+([.,;])", r"\1", re.sub(r"\s{2,}", " ", out))


def source_of(text: str) -> dict | None:
    """{"derived": bool, "publishers": [[name, url], ...]} from a block's "Source:" line, or None."""
    _, sep, src = text.rpartition("\n\nSource:")
    if not sep:
        return None
    derived = src.strip().startswith("SatTrack-derived")
    if derived:
        src = src.split("Inputs:", 1)[1] if "Inputs:" in src else ""
    pubs, seen = [], set()
    for url in URL.findall(src):
        url = url.rstrip(".")
        name = next((p for host, p in PUBLISHERS if host in url), url.split("/")[2])
        if name not in seen:
            seen.add(name)
            pubs.append([name, url])
    return {"derived": derived, "publishers": pubs}


def build() -> dict:
    docs, refs = blocks(), analysis_refs()
    out = []
    for ds in DATASETS:
        fields = []
        for field, prop in record_fields(ds):
            block = refs.get(ds, {}).get(field) or (f"col__{field}" if f"col__{field}" in docs else None)
            text = docs.get(block) if block else None
            if text:
                definition, sep, _ = text.rpartition("\n\nSource:")
                definition = definition if sep else text
                fields.append({"field": field, "definition": visitor_text(definition), "source": source_of(text)})
            else:
                fields.append({"field": field, "definition": visitor_text(prop.get("description", "")),
                               "source": None})
        out.append({"dataset": ds, "fields": fields})
    return {"schema": 1, "datasets": out}


def render() -> str:
    return json.dumps(build(), indent=1, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    text = render()
    if args.check:
        have = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if have.replace("\r\n", "\n") != text:
            print(f"{OUT.relative_to(REPO)} is out of date: run python pipeline/scripts/build_data_dictionary.py")
            return 1
        return 0
    OUT.write_bytes(text.encode("utf-8"))
    print(f"wrote {OUT.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
