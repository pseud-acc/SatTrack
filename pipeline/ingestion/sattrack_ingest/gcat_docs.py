"""Parse GCAT's code tables from its documentation pages into label records (plan section 15.1).

No human wording: gcat_meaning is GCAT's text verbatim; short_label is derived by a fixed rule:
  1. cut at the first comma or sentence end that is outside brackets;
  2. drop a bracketed part of 18+ characters ("Civil (government but not military)" -> "Civil"),
     keep short qualifiers ("Imaging (optical)", "Business (commercial)").
Raises GcatDocsError when the page layout changes or two short labels collide, so the enrichment unit
fails closed and keeps its last good build. Codes GCAT adds later get labels on the next run.
"""
from __future__ import annotations

import html
import re

CODE_LABELS_URL = "https://planet4589.org/space/gcat/web/cat/pcols.html"
# label domain -> sentence that precedes its table on the page
CODE_LABEL_TABLES = {
    "mission_category": "The defined categories are",
    "ownership_class": "The four supported single-letter values are",
}


class GcatDocsError(RuntimeError):
    pass


def _table_after(page: str, marker: str) -> list[tuple[str, str]]:
    i = page.find(marker)
    if i < 0:
        raise GcatDocsError(f"marker not found on {CODE_LABELS_URL}: {marker!r} (page layout changed?)")
    j = page.upper().find("<TABLE", i)
    k = page.upper().find("</TABLE", j)
    rows = re.findall(r"<TR>\s*<TD>\s*([^<]+?)\s*<TD>\s*(.+?)\s*</TR>", page[j:k], flags=re.I | re.S)
    if not rows:
        raise GcatDocsError(f"no rows parsed after {marker!r}")
    return [(html.unescape(c).strip(), re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m))).strip())
            for c, m in rows]


def short_label(meaning: str) -> str:
    depth, cut = 0, len(meaning)
    for idx, ch in enumerate(meaning):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(depth - 1, 0)
        elif depth == 0 and (ch == "," or (ch == "." and (idx + 1 == len(meaning) or meaning[idx + 1] == " "))):
            cut = idx
            break
    text = meaning[:cut].strip()
    text = re.sub(r"\s*\(([^()]{18,})\)", "", text).strip()   # drop long bracketed parts (18+ chars)
    return text.rstrip(".").strip()


def parse_code_labels(page: str) -> list[dict]:
    records = []
    for domain, marker in CODE_LABEL_TABLES.items():
        rows = _table_after(page, marker)
        labels = [short_label(m) for _, m in rows]
        dupes = sorted({lbl for lbl in labels if labels.count(lbl) > 1})
        if dupes:
            raise GcatDocsError(f"{domain}: short labels collide: {dupes}; adjust the rule, not the labels")
        records += [{"domain": domain, "gcat_code": code, "gcat_meaning": meaning, "short_label": label}
                    for (code, meaning), label in zip(rows, labels)]
    return records


# --- Phase status codes (spike, roadmap 7.5b; proposal D-064) -------------------------------------------------------
PHASE_STATUS_URL = "https://planet4589.org/space/gcat/web/intro/phases.html"
PHASE_STATUS_HEADER = ["Status value", "Description", "Interpretation", "Externality"]


def parse_phase_statuses(page: str) -> list[dict]:
    """GCAT's table of phase status codes (phases.html), verbatim: one record per code with GCAT's description,
    interpretation and externality, and the heading of the group it is listed under (what the Dest field holds).
    A code written "TOA (was ALO)" keeps the current code and drops the bracketed note.
    Raises GcatDocsError when the table's header is missing, no row parses or a code repeats."""
    marker = "<TH>".join(PHASE_STATUS_HEADER[:2])
    i = page.find("<TR><TH>" + marker)
    if i < 0:
        raise GcatDocsError(f"status table header not found on {PHASE_STATUS_URL} (page layout changed?)")
    k = page.upper().find("</TABLE", i)
    records, group = [], None
    for row in re.findall(r"<TR>(.*?)</TR>", page[i:k], flags=re.I | re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip()
                 for c in re.split(r"<T[DH][^>]*>", row, flags=re.I)[1:]]
        if cells == PHASE_STATUS_HEADER:
            continue
        if len(cells) == 1:                     # a group heading spanning the table
            group = cells[0]
            continue
        if len(cells) not in (3, 4) or not cells[0] or not cells[1]:   # GCAT leaves the last cell off one row (EN)
            raise GcatDocsError(f"unexpected status row on {PHASE_STATUS_URL}: {cells!r}")
        cells = (cells + [""])[:4]
        records.append({"status_code": re.sub(r"\s*\(.*\)$", "", cells[0]), "status_description": cells[1],
                        "status_interpretation": cells[2], "status_externality": cells[3],
                        "status_group": group})
    codes = [r["status_code"] for r in records]
    dupes = sorted({c for c in codes if codes.count(c) > 1})
    if not records or dupes:
        raise GcatDocsError(f"status table on {PHASE_STATUS_URL}: no rows parsed or repeated codes {dupes}")
    return records
