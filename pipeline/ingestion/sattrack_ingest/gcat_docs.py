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
import time
from datetime import datetime, timezone

from . import audit
from .raw_writer import land_records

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


# --- Phase status codes (roadmap 7.5b, D-064) -------------------------------------------------------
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


# --- Launch failure codes (D-133) -------------------------------------------------------------------
FAILURE_CODES_URL = "https://planet4589.org/space/gcat/web/intro/success.html"
FAILURE_CODES_MARKER = "<H2>Failure codes</H2>"


def parse_launch_failure_codes(page: str) -> list[dict]:
    """GCAT's launch failure codes (success.html), verbatim: one record per code as listed, e.g. "SnP", "Propulsion
    failure in stage n, early shutdown including lack of propellant". n is the stage and m the burn.
    Raises GcatDocsError when the table is missing, a row does not parse, a code repeats or the plain stage code goes."""
    i = page.find(FAILURE_CODES_MARKER)
    j = page.upper().find("<TABLE", i)
    k = page.upper().find("</TABLE", j)
    if min(i, j, k) < 0:
        raise GcatDocsError(f"failure code table not found on {FAILURE_CODES_URL} (page layout changed?)")
    records = []
    for row in re.findall(r"<TR>(.*?)</TR>", page[j:k], flags=re.I | re.S):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip()
                 for c in re.split(r"<TD[^>]*>", row, flags=re.I)[1:]]
        if len(cells) != 2 or not re.fullmatch(r"- [A-Z][A-Za-z]*", cells[0]) or not cells[1]:
            raise GcatDocsError(f"unexpected failure code row on {FAILURE_CODES_URL}: {cells!r}")
        records.append({"failure_code": cells[0][2:], "failure_meaning": cells[1]})
    codes = [r["failure_code"] for r in records]
    dupes = sorted({c for c in codes if codes.count(c) > 1})
    if dupes or "Sn" not in codes:
        raise GcatDocsError(f"failure codes on {FAILURE_CODES_URL}: repeated {dupes} or no stage codes")
    return records


def ingest_doc_table(con, ops, ctx, name: str, url: str, parser, *, get, is_fresh, keep_last: bool = False):
    """Land one of GCAT's code tables (the code labels of pcols.html, the phase status codes of phases.html) as
    raw_jsr.<name>, parsed from its documentation page by `parser`. `get(url)` returns (response, retries) and raises
    RuntimeError when it gives up; `is_fresh(table)` says whether the landed copy is young enough to reuse.

    A failed download or a layout change raises, so the enrichment unit keeps its last good build instead of losing
    the codes' meanings. With keep_last (the phase status codes, D-064) the landed copy is kept instead when there
    is one: the failure is recorded in audit.ingestion_call and returned as the table's result, and the copy's age
    shows in the jsr source's freshness check. Without a landed copy the failure raises either way."""
    table = f"raw_jsr.{name}"
    if is_fresh(table):
        audit.record_call(ops, ctx.run_id, source="jsr", target_table=table, url=url,
                          started_at=datetime.now(timezone.utc), duration_s=0.0, http_status=None, bytes=0, rows=None,
                          retries=0, flag_skipped_fresh=1, error=None)
        return "skipped_fresh"
    t0 = time.time()
    err, rows, retries, status, size = None, 0, 0, None, 0
    try:
        r, retries = get(url)
        status, size = r.status_code, len(r.content)
        if status == 200:
            records = parser(r.content.decode("latin-1"))
            rows = land_records(con, ctx, "raw_jsr", name, records, source_url=url,
                                source_updated_at=None, source_file=url.rsplit("/", 1)[-1])
        else:
            err = f"HTTP {status}"
    except GcatDocsError as exc:
        err = f"parse: {exc}"
    except RuntimeError as exc:   # the download gave up after its retries
        err = f"download: {exc}"
    except Exception as exc:  # noqa: BLE001 - anything else while parsing or landing: recorded, then handled as above
        err = f"parse: {type(exc).__name__}: {exc}"
    audit.record_call(ops, ctx.run_id, source="jsr", target_table=table, url=url,
                      started_at=datetime.fromtimestamp(t0, timezone.utc), duration_s=time.time() - t0,
                      http_status=status, bytes=size, rows=rows, retries=retries, flag_skipped_fresh=0, error=err)
    has_copy = con.execute("select count(*) from duckdb_tables() where schema_name = 'raw_jsr' and table_name = ?",
                           [name]).fetchone()[0] > 0
    if err and keep_last and has_copy:
        return f"kept_last_copy ({err})"
    if err:
        raise RuntimeError(f"GCAT {name}: {err}")
    return rows
