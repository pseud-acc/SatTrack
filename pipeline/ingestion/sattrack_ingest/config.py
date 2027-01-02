"""Paths and the source registry for SatTrack ingestion.

Every raw table is landed unchanged (all VARCHAR, original column names) plus metadata columns.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("SATTRACK_DATA_DIR", REPO_ROOT / "data"))
WAREHOUSE_DIR = DATA_DIR / "warehouse"
RAW_HISTORY_DIR = DATA_DIR / "raw_history"

LIVE_DB = WAREHOUSE_DIR / "sattrack.duckdb"          # what the app reads; replaced only on success
BUILD_DB = WAREHOUSE_DIR / "sattrack_build.duckdb"   # this run's working copy
OPS_DB = WAREHOUSE_DIR / "sattrack_ops.duckdb"       # permanent: Elementary + audit

# dbt v2's bundled DuckDB driver reads storage versions 64-68 only, while the Python duckdb 2.0 library
# writes "latest" (999) by default. Every Python connection pins a version dbt can read (phase 0 finding).
DUCKDB_STORAGE_VERSION = "v1.4.0"

RAW_HISTORY_RETENTION_DAYS = int(os.environ.get("SATTRACK_RAW_HISTORY_DAYS", "90"))
# Orbit history (D-087 part (a)): every GP element set once, by GP_ID, as typed Parquet, written once and never pruned.
# Mirrors the S3 prefix orbit_history/; prune_history() only walks RAW_HISTORY_DIR, so nothing here is ever deleted.
ORBIT_HISTORY_DIR = DATA_DIR / "orbit_history"
SPACETRACK_BASE = "https://www.space-track.org"
GCAT_BASE = "https://planet4589.org/space/gcat/tsv"

# Space-Track login backoff (plan section 15.3): stop after this many consecutive failed logins.
SPACETRACK_MAX_CONSECUTIVE_LOGIN_FAILURES = 3


@dataclass(frozen=True)
class GcatFile:
    table: str          # raw table name in schema raw_jsr
    path: str           # path under GCAT_BASE
    doc_url: str        # publisher's column documentation


GCAT_FILES = [
    GcatFile("satcat", "cat/satcat.tsv", "https://planet4589.org/space/gcat/web/cat/cols.html"),
    GcatFile("satcat100k", "cat/satcat100k.tsv", "https://planet4589.org/space/gcat/web/cat/cols.html"),
    GcatFile("psatcat", "cat/psatcat.tsv", "https://planet4589.org/space/gcat/web/cat/pcols.html"),
    GcatFile("psatcat100k", "cat/psatcat100k.tsv", "https://planet4589.org/space/gcat/web/cat/pcols.html"),
    GcatFile("currentcat", "derived/currentcat.tsv", "https://planet4589.org/space/gcat/web/cat/curcols.html"),
    GcatFile("launchlog", "derived/launchlog.tsv", "https://planet4589.org/space/gcat/web/cat/llog.html"),
    # Every launch attempt, with why the failed ones failed, and the payloads that never reached orbit (D-133)
    GcatFile("launch", "launch/launch.tsv", "https://planet4589.org/space/gcat/web/launch/lcols.html"),
    GcatFile("ftocat", "cat/ftocat.tsv", "https://planet4589.org/space/gcat/web/cat/cols.html"),
    GcatFile("orgs", "tables/orgs.tsv", "https://planet4589.org/space/gcat/web/orgs/index.html"),
    GcatFile("sites", "tables/sites.tsv", "https://planet4589.org/space/gcat/web/sites/index.html"),
    GcatFile("lv", "tables/lv.tsv", "https://planet4589.org/space/gcat/web/lvs/lv/index.html"),
]


@dataclass(frozen=True)
class GcatExtraFile:
    """A GCAT file only one feature reads (D-156). It holds no unit: one that can't be read, or has lost a column or most of
    its rows, leaves the last good copy, so it can never hold back the site's other data."""
    table: str
    url: str
    min_rows: int
    columns: tuple      # every column the staging model reads


# The people who have been to space (a part of GCAT with an address of its own) and the objects without a US catalogue
# number, which hold most pieces of the space stations. Rows in the files of 25 Dec 2026: 1,662 rides, 3,364 segments,
# 794 people and 430 missions; 12,107 objects in the file of 1 Jan 2027.
GCAT_ASTRO_BASE = "https://planet4589.org/space/astro/tsv"
GCAT_EXTRA_FILES = [
    GcatExtraFile("rides", f"{GCAT_ASTRO_BASE}/rides.tsv", 1000,
                  ("No", "RoleCode", "Mission", "HSFID", "Role", "ID", "LDate", "Segments")),
    GcatExtraFile("segments", f"{GCAT_ASTRO_BASE}/segments.tsv", 2500,
                  ("RideRoleCode", "SegNo", "SegRoleCode", "ID", "Date1", "Event1", "Date2", "Event2")),
    GcatExtraFile("astro", f"{GCAT_ASTRO_BASE}/astro.tsv", 400, ("No", "Name", "Citizen", "Missions")),
    GcatExtraFile("missions", f"{GCAT_ASTRO_BASE}/missions.tsv", 300,
                  ("HSFID", "HSFTAG", "JTAG", "Ship", "LDate", "EDate", "Station")),
    GcatExtraFile("auxcat", f"{GCAT_BASE}/cat/auxcat.tsv", 10_000,
                  ("JCAT", "Satcat", "Launch_Tag", "Piece", "Type", "Name", "PLName", "LDate", "Parent", "SDate", "Primary", "DDate",
                   "Status", "Dest", "Owner", "State", "Manufacturer", "Bus", "Motor", "Mass", "MassFlag", "DryMass", "DryFlag",
                   "TotMass", "TotFlag", "Length", "LFlag", "Diameter", "DFlag", "Span", "SpanFlag", "Shape", "ODate", "Perigee", "PF",
                   "Apogee", "AF", "Inc", "IF", "OpOrbit", "OQUAL", "AltNames")),
]


# CelesTrak groups (D-026, D-047). CelesTrak is the golden source for constellations and satellite systems: only the
# groups listed here are downloaded, and the dbt models name each grouping by CelesTrak's own title. Every other group
# on CelesTrak's GP index is excluded; the excluded list holds the groups the index showed on 2026-11-22 (fetch run
# 45061938995), so a dbt check can warn (never fail) when the index lists a group that is in no list. Changing a list
# is a config change in a PR, decided against D-047. Kinds:
#   * constellation: near-identical satellites working together (Starlink, OneWeb, ...). Order is precedence: an
#     object in two groups takes the first.
#   * system: a satellite system (non-identical satellites working together). Members whose names don't fit the group
#     are dropped, then GCAT completes the system with every payload of the kept members' programme families.
#   * system_hosted: satellites carrying a system's payload as a guest (Cospas-Sarsat repeaters). A membership,
#     never a satellite's primary system, and never completed from GCAT.
#   * system_hosted_umbrella: a group named after an umbrella term (sbas: "SBAS" covers WAAS, EGNOS, MSAS, GAGAN, ...).
#     Never a system itself: each member's hosted system is the token CelesTrak writes before "/PRN" in its name.
CELESTRAK_CONSTELLATION_GROUPS = [
    "starlink", "oneweb", "kuiper", "qianfan", "hulianwang", "iridium-NEXT", "globalstar", "orbcomm",
]
CELESTRAK_SYSTEM_GROUPS = ["gps-ops", "glo-ops", "galileo", "beidou", "tdrss", "dmc"]
CELESTRAK_SYSTEM_HOSTED_GROUPS = ["sarsat"]
CELESTRAK_SYSTEM_HOSTED_UMBRELLA_GROUPS = ["sbas"]
# Member-name prefix (D-046): a group listed here gives its name only to members whose CelesTrak OBJECT_NAME starts
# with the prefix (case-insensitive); its other members are treated as not in the group. Empty since D-047: tdrss, the
# case it was made for, is a system group now, and system groups keep only members whose names fit the group (their
# most common leading word, TDRS for tdrss). Changing this is a config change in a PR, decided against D-046.
CELESTRAK_MEMBER_NAME_PREFIX: dict[str, str] = {}
# The space station group (D-043): downloaded like the groups above, but it sets flag_space_station and never the
# constellation (the ISS and Tiangong modules plus the spacecraft visiting them are not a constellation).
CELESTRAK_STATION_GROUPS = ["stations"]
# The amateur radio group (D-126): a membership and a source of the names operators use (SO-50 for SAUDISAT 1C), never
# a constellation or a system (D-047 is unchanged).
CELESTRAK_AMATEUR_GROUPS = ["amateur"]
CELESTRAK_EXCLUDED_GROUPS = [
    "last-30-days", "visual", "active", "analyst", "fengyun-1c-debris", "iridium-33-debris",
    "cosmos-2251-debris", "weather", "resource", "sar", "argos", "geo", "satnogs", "x-comm",
    "other-comm", "science", "geodetic", "engineering", "education", "military", "radar", "cubesat",
    # gnss: "GNSS" is the umbrella term for every navigation system, not a system itself (owner, D-047); it also
    # lists SBAS host satellites. Its systems come from their own groups or the ad-hoc seed (NavIC, QZSS).
    "gnss",
    # D-047: operator fleets are neither constellations nor systems (GCAT gives each satellite's operator)
    "planet", "spire", "intelsat", "ses", "eutelsat", "telesat",
]
# Download cadence (D-039): at most once per CELESTRAK_MIN_HOURS (CelesTrak updates GP every 2 hours, so this
# is well inside "once per update"), and no request at all for CELESTRAK_REFUSAL_COOLDOWN_HOURS after any refusal
# (the policy's 15-minute stop after a 5xx is the minimum; a 403/404/429/301 is not retried the same day either).
CELESTRAK_MIN_HOURS = 20
CELESTRAK_REFUSAL_COOLDOWN_HOURS = 20
CELESTRAK_PAUSE_S = 5.0          # between requests, as in the analysis fetch (#62)

# CelesTrak SupGP (plan 4.2, D-091): the SupGP files downloaded, by CelesTrak's FILE= name on its SupGP page
# (https://celestrak.org/NORAD/elements/supplemental/), each fitted to its operator's own orbit data. One request per
# file per CelesTrak update: CelesTrak's SupGP directory (jsonDir.php, one small request) is read first and a file
# whose FILE_MTIME matches the landed copy is not downloaded. The usage policy (2026-11-16) asks for "a 2-hour
# minimum" between SupGP downloads and the directory "not more than once per hour"; the pipeline runs every 6 hours
# (D-078). Changing the list is a config change in a PR, decided against D-091.
CELESTRAK_SUPGP_FILES = ["starlink", "oneweb", "kuiper", "planet", "iridium", "gps"]
CELESTRAK_SUPGP_MIN_HOURS = 2
# Retries are for a dropped connection only (no HTTP answer at all): at most CELESTRAK_SUPGP_MAX_ATTEMPTS tries per
# request, CELESTRAK_SUPGP_RETRY_BACKOFF_S apart, then the stage stops. Any HTTP answer but 200 (a redirect, 403, 404,
# 429, 5xx) or a body that isn't SupGP CSV is a refusal: never retried, and no CelesTrak request for
# CELESTRAK_REFUSAL_COOLDOWN_HOURS (shared with the groups download, D-039).
CELESTRAK_SUPGP_MAX_ATTEMPTS = 2
CELESTRAK_SUPGP_RETRY_BACKOFF_S = 30.0


@dataclass(frozen=True)
class ReferenceFile:
    """One reference data file for the Passes page (D-082, amended 8 Dec 2026): a fixed version from its publisher's
    own host, pinned by SHA-256, that reference_data.py turns into the app dataset `dataset`."""
    dataset: str        # the app dataset it becomes: <dataset>.json.br/.gz, contract app/contracts/<dataset>.schema.json
    publisher: str      # who to credit
    title: str
    version: str        # must appear in url, so the address never serves different bytes
    url: str
    sha256: str
    licence: str
    homepage: str       # the publisher's page for the data (the credit's link)


# Reference data (D-082, amended 8 Dec 2026: "no data should be stored as code"). Each pin is downloaded once, checked
# against its SHA-256, kept in the warehouse (schema reference_data) and published as an app dataset by the export.
# Upgrading: change version, url and sha256 together, from the publisher's own file (never a mirror).
REFERENCE_FILES = [
    # IANA Time Zone Database: zone.tab, zone1970.tab and 'backward' give each zone's principal place, for the Passes
    # page's "Rough guess from your time zone". Public domain (the database's LICENSE file).
    ReferenceFile("zones", "IANA", "Time Zone Database", "2026f",
                  "https://data.iana.org/time-zones/releases/tzdata2026f.tar.gz",
                  "01b4a91cec5167ed48c11e8ab78f2048cead78ce94b0cafcad0ae8c5a3044d3d", "Public domain",
                  "https://www.iana.org/time-zones"),
    # Natural Earth 1:10m Populated Places, simple: 7,342 places, for "near <town>" and the big-city chips. Public
    # domain (naturalearthdata.com terms of use). Natural Earth's own repository at the release tag.
    ReferenceFile("places", "Natural Earth", "1:10m Populated Places (simple)", "5.1.2",
                  "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/"
                  "ne_10m_populated_places_simple.geojson",
                  "fd3fa867a320cbd5c5b6bb5bc550afeec2939fb2cef688e508007282a55ac42f", "Public domain",
                  "https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-populated-places/"),
    # NOAA NCEI World Magnetic Model 2025 (valid 2025.0 to 2030.0): the coefficient file, for turning a phone
    # compass's magnetic heading into a true one in Look now (D-083). A work of the US Government: public domain.
    ReferenceFile("wmm", "NOAA NCEI", "World Magnetic Model", "2025",
                  "https://www.ncei.noaa.gov/sites/default/files/2024-12/WMM2025COF.zip",
                  "2e76569370d081f2cd7919490218bd094ca9afde347b198eff5621e0af460d03", "Public domain",
                  "https://www.ncei.noaa.gov/products/world-magnetic-model"),
]
# The only hosts the reference step contacts (HTTPS only): the publishers' own
REFERENCE_HOSTS = {"data.iana.org", "raw.githubusercontent.com", "www.ncei.noaa.gov"}
REFERENCE_MAX_BYTES = 20_000_000   # refuse anything absurdly large (Natural Earth's places are 4.9 MB)

# SatTrack's own reference files (D-136): facts and measured tables no publisher offers as a file. They are kept in the
# private bucket at warehouse/reference/<dataset>/<version>_<first 12 digits of the SHA-256>.<ext>, never in the
# repository, which holds only their pins. `sattrack_state.py pull` puts them in REFERENCE_DIR before the run.
# A new version: upload it under its new address, then change version and sha256 in the pin (docs/DATA_HYGIENE.md).
REFERENCE_DIR = DATA_DIR / "reference"
OWN_PINS_PATH = REPO_ROOT / "reference" / "files.json"
OWN_PREFIX = "warehouse/reference/"


def own_reference_files(path: Path = OWN_PINS_PATH) -> list[ReferenceFile]:
    """The pins as ReferenceFile, whose `url` is the file's address in the bucket. sattrack_state.py own_files()
    builds the same address (infra/state/tests/test_sattrack_state.py checks)."""
    return [ReferenceFile(p["dataset"], "SatTrack", p["title"], p["version"],
                          f"{OWN_PREFIX}{p['dataset']}/{p['version']}_{p['sha256'][:12]}{Path(p['file']).suffix}",
                          p["sha256"], "sources named in each record", "https://www.sattrackapp.com")
            for p in json.loads(path.read_text(encoding="utf-8"))]


OWN_REFERENCE_FILES = own_reference_files()


@dataclass
class RunContext:
    run_id: str
    loaded_at: str                     # ISO UTC timestamp shared by every table in the run
    stage_status: dict = field(default_factory=dict)


def connect(path, read_only: bool = False, retries: int = 6, wait_s: float = 5.0):
    """Open a DuckDB file in a storage format dbt v2 can read.

    Retries when another process briefly holds the file (sync clients, antivirus, an editor);
    phase 0 hit this with Dropbox. Keep SATTRACK_DATA_DIR outside synced folders in any case.
    """
    import time

    import duckdb
    cfg = {} if read_only else {"storage_compatibility_version": DUCKDB_STORAGE_VERSION}
    for attempt in range(retries + 1):
        try:
            return duckdb.connect(str(path), read_only=read_only, config=cfg)
        except duckdb.IOException as exc:
            if "being used by another process" not in str(exc) and "Could not set lock" not in str(exc) or attempt == retries:
                raise
            time.sleep(wait_s)
