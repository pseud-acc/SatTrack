#!/usr/bin/env python

"""

This module initialises app state data used in the app 

Example:

        $ python state.py

Functions:
    import_data: Import satellite data and earth map
    initialise_app_data: Run functions to initialise app
    get_app_data: the app data in service (the same copy for a whole request)
    set_app_data: put a new copy in service (a data reload, app/core/data_reload.py)
    clear_app_data_cache: Clear cached app data
Todo:
    *

"""
## Packages
import pandas as pd
import gc
import hashlib
import io
import json
import zlib
from pathlib import Path
import os
import sys
import threading

## Internal Modules
sys.path.append("../../")
# user config
# helper scripts
from app.core.list_view import launch_dates, operator_names
from app.helper.helper__app_data import create_data_filters, group_options
from app.helper.helper__satellite_position import OMM_FIELDS_OBJECTS, satrec_sources, satrecs_for
from app.core import filter_spec
from app.core.search_index import search_dataset
from app.core.home_globe_data import home_globe_dataset
from app.core.catalogue_summary import build_summary
from app.core.explore_data import build_explore
from app.core.explore_render import render as render_explore
from app.core.explore_faq import with_questions
from app.core.list_download import COLUMNS as DOWNLOAD_COLUMNS, build_table as build_download_table

# Global cache for app data (lazy initialization). gunicorn runs threaded workers (Procfile), so the first requests
# can arrive together: the lock makes sure the data is loaded once per worker. A data reload (roadmap 4.1, D-069)
# replaces the whole dict with one assignment (set_app_data); get_app_data pins one copy per request.
_app_data_cache = None
_app_data_lock = threading.Lock()
_reloader = None   # app/core/data_reload.Reloader, set up with the first load

# Browser datasets (docs/app-data-contract.md, D-010): each is published pre-compressed twice. The app keeps the
# compressed bytes as they are and serves them (app/core/data_files.py). A dataset may also come as a zipped CSV with its
# definitions (satellite_lifecycle, "Full history"), kept and served the same way at /data/<name>.csv.zip.
DATASET_ENCODINGS = {"br": ".json.br", "gzip": ".json.gz", "zip": ".csv.zip"}

# The list view's columns from the objects dataset: what it shows, plus the element set it places objects with
LIST_COLUMNS = list(dict.fromkeys(["satcat_id", "object_name", "object_id", "object_type", "operational_status",
                                   "orbit_class", "flag_highly_elliptical", "launch_year", "owner_country",
                                   "satellite_constellation_name", *OMM_FIELDS_OBJECTS.values()]))


def _detail_records(dataset, name="object_detail"):
    '''A dataset's records from the app's copy ({encoding: {"body", "sha256"}}), or None when the dataset isn't
    published or can't be read: the pages then leave out what needs it (object_detail: D-059; the re-entry
    datasets: D-064, D-075).'''
    from app.core import shared_json
    try:
        doc = shared_json.load(dataset["gzip"]["body"])
        return doc["records"] if doc.get("dataset") == name else None
    except Exception:   # absent or unreadable: optional
        return None


def _dataset_doc(dataset, name):
    '''A dataset's whole document (its records and its envelope: generated_at, attribution, caution), or None when
    it isn't published or can't be read.'''
    from app.core import shared_json
    try:
        doc = shared_json.load(dataset["gzip"]["body"])
        return doc if doc.get("dataset") == name and isinstance(doc.get("records"), list) else None
    except Exception:   # absent or unreadable: optional
        return None


def _dataset_entry(name, encoded):
    '''{encoding: {"body": bytes, "sha256": hex}} for one dataset, given {encoding: bytes}.'''
    return {enc: {"body": body, "sha256": hashlib.sha256(body).hexdigest()} for enc, body in encoded.items()}

S3_APP_PREFIX = "app/"   # fixed: the pipeline's state script (infra/state/sattrack_state.py) publishes here


def read_app_csvs_from_s3(bucket, pointer_body=None, client=None):
    '''
    Read satellite and metadata csvs from the private S3 bucket (boto3, credentials from the environment:
    AWS_ACCESS_KEY_ID + AWS_SECRET_ACCESS_KEY, or AWS_PROFILE locally; region AWS_REGION, default eu-west-1).
    The pipeline writes app/current.json last; it names the exact object version and SHA-256 of each csv,
    so both files always come from the same run. Error text carries only the exception type, never keys.
    The browser datasets the pointer lists (entries with a "dataset" name) are read the same way, checksum
    verified, and kept as compressed bytes. A pointer from before the datasets existed simply has none.

    The log names keys and versions, never the bucket.

    @param bucket: (str) bucket name (SATTRACK_S3_BUCKET, the same variable the pipeline uses)
    @param pointer_body: (bytes) a pointer already fetched (a data reload checks it first, D-069); None reads it now
    @param client: a boto3 S3 client; None makes one
    @return satcat, metadata: dataframes; datasets: {name: {encoding: {"body", "sha256"}}}
    '''
    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "eu-west-1"
    pointer_key = S3_APP_PREFIX + "current.json"
    try:
        if client is None:
            import boto3
            client = boto3.client("s3", region_name=region)
        if pointer_body is None:
            pointer_body = client.get_object(Bucket=bucket, Key=pointer_key)["Body"].read()
        pointer = json.loads(pointer_body)
        print(f" - Data source: S3 {pointer_key} (region {region}), run {pointer.get('run_id')}, "
              f"published {pointer.get('published_at')}")
        frames = {}
        for name in ("satcat_tle.csv", "last_data_update.csv"):
            entry = pointer["files"][name]
            body = client.get_object(Bucket=bucket, Key=entry["key"], VersionId=entry["version_id"])["Body"].read()
            if hashlib.sha256(body).hexdigest() != entry["sha256"]:
                raise ValueError("checksum mismatch for " + name)
            frames[name] = pd.read_csv(io.BytesIO(body))
            print(f"   - {entry['key']} version {entry['version_id']}: {len(body):,} bytes, "
                  f"{len(frames[name]):,} rows, sha256 ok")
        datasets = {}
        for file_name, entry in pointer["files"].items():
            if "dataset" not in entry:
                continue
            encoding = next((enc for enc, ext in DATASET_ENCODINGS.items() if file_name == entry["dataset"] + ext), None)
            if encoding is None:
                continue
            body = client.get_object(Bucket=bucket, Key=entry["key"], VersionId=entry["version_id"])["Body"].read()
            if hashlib.sha256(body).hexdigest() != entry["sha256"]:
                raise ValueError("checksum mismatch for " + file_name)
            datasets.setdefault(entry["dataset"], {})[encoding] = body
            print(f"   - {entry['key']} version {entry['version_id']}: {len(body):,} bytes, sha256 ok")
    except Exception as exc:
        raise RuntimeError("Could not read app data from S3 (" + type(exc).__name__ + ")") from None
    return (frames["satcat_tle.csv"], frames["last_data_update.csv"],
            {name: _dataset_entry(name, enc) for name, enc in datasets.items()})

def read_app_csvs_from_dir(data_dir):
    '''
    Read satellite and metadata csvs from a local folder holding the pipeline's app files (satcat_tle.csv,
    last_data_update.csv): a downloaded copy of the bucket's app/ folder for local development, or the
    small committed sample in tests/app_data/ that CI runs the app with.

    The browser datasets are read when present (<name>.json.br and <name>.json.gz).

    @param data_dir: (str) folder (SATTRACK_APP_DATA_DIR)
    @return satcat, metadata: dataframes; datasets: {name: {encoding: {"body", "sha256"}}}
    '''
    print(f" - Data source: local folder {data_dir}")
    frames = {}
    for name in ("satcat_tle.csv", "last_data_update.csv"):
        path = os.path.join(data_dir, name)
        frames[name] = pd.read_csv(path)
        print(f"   - {path}: {len(frames[name]):,} rows")
    datasets = {}
    for name in sorted({f.split(".json.")[0] for f in os.listdir(data_dir) if ".json." in f}):
        encoded = {}
        for enc, ext in DATASET_ENCODINGS.items():
            path = os.path.join(data_dir, name + ext)
            if os.path.exists(path):
                with open(path, "rb") as fh:
                    encoded[enc] = fh.read()
                print(f"   - {path}: {len(encoded[enc]):,} bytes")
        if encoded:
            datasets[name] = _dataset_entry(name, encoded)
    return frames["satcat_tle.csv"], frames["last_data_update.csv"], datasets

def import_app_data(raw=None, kind=None):
    '''
    Import satellite data.

    Satellite data comes from the pipeline's app files (Space-Track + GCAT): the private S3 bucket when
    SATTRACK_S3_BUCKET is set (Heroku), otherwise the folder in SATTRACK_APP_DATA_DIR (local runs, CI).
    `raw` is what a data source has already read (satcat, metadata, datasets; app/core/data_reload.py) and `kind`
    that source's kind ('s3' or 'local'); without them the files are read here.

    @return satcat:  dataframe of satellite data
    @return tle_metadata: last update time of the element sets
    @return data_source: 's3' or 'local'
    @return datasets: browser datasets as compressed bytes ({name: {encoding: {"body", "sha256"}}})
    '''

    ## Satellite catalogue data - contains TLEs
    s3_bucket = os.environ.get("SATTRACK_S3_BUCKET")
    data_dir = os.environ.get("SATTRACK_APP_DATA_DIR")
    if raw is not None:
        satcat, metadata, datasets = raw
        datasets = dict(datasets)   # "search" is added below: never into the caller's dict
        data_source = kind
    elif s3_bucket:
        satcat, metadata, datasets = read_app_csvs_from_s3(s3_bucket)
        data_source = "s3"
    elif data_dir:
        satcat, metadata, datasets = read_app_csvs_from_dir(data_dir)
        data_source = "local"
    else:
        raise RuntimeError("No app data source: set SATTRACK_S3_BUCKET (the pipeline's S3 bucket) or "
                           "SATTRACK_APP_DATA_DIR (a folder with satcat_tle.csv and last_data_update.csv, "
                           "e.g. tests/app_data)")
    print("Satellite catalogue and TLE data successfully imported!")

    # Freshness of the element sets (Space-Track GP download)
    tle_metadata = metadata.loc[metadata["Source"] == "SpaceTrack_GP", "Last Update"].values[0]
    print("TLE metadata successfully imported!")    

    return satcat, tle_metadata, data_source, datasets

def upgrade_pre_today_operator(records):
    """Objects files before schema 6 have no current_operator_group_name (today's operator, D-120 as built): until the
    pipeline's first schema 6 run after the merge, each record takes its operator at launch, as the app counted
    before. The browser's worker does the same (static/viewer/worker.js). Remove 14 days after schema 6 data, as
    upgrade_pre_d067 was."""
    if records and "current_operator_group_name" not in records[0]:
        for r in records:
            r["current_operator_group_name"] = r.get("operator_group_name")
        return True
    return False


def initialise_app_data(raw=None, source=None, origin=None):
    '''
        Run functions to initialise app

    @param raw: (satcat, metadata, datasets) already read by `source` (app/core/data_reload.py); None reads them now
    @param source, origin: where they came from (kept as app_data["origin"]: what a data reload compares against)
    '''

    print("Initialising app data...")
    # Import data for visualisations
    df, tle_metadata, data_source, datasets = import_app_data(raw, source.kind if source is not None else None)

    # Logging - to replace print w/ logging module later
    print(f" - Satellite catalogue size: {df.shape}")
    print(f" - TLE metadata: {tle_metadata}")
    print(f" - Data source: {data_source} (Space-Track + GCAT)")
    print(f" - Browser datasets: {sorted(datasets) or 'none'}")

    # Initialise Filters. The sidebar filters through the filter spec on the objects dataset (D-035): without it
    # the app must not start, so a missing dataset fails here, loudly, in the start-up log and CI's build check.
    options = create_data_filters(df)
    try:
        objects_doc = filter_spec.objects_document(datasets.get("objects"))
    except filter_spec.MissingObjectsDataset as exc:
        print(f" - FATAL: {exc}", flush=True)
        raise
    today_published = not upgrade_pre_today_operator(objects_doc["records"])
    filter_table = filter_spec.table_from_records(objects_doc["records"])
    options.update(group_options(filter_table))   # constellations and satellite systems (roadmap 3.14)
    # The list view's rows: every object type, with its element set (owner, 27 Nov 2026: debris and rocket bodies in
    # the list). Propagators built now, so the first list doesn't pay for them
    objects_df = pd.DataFrame.from_records(objects_doc["records"], columns=LIST_COLUMNS)
    satrecs_for(objects_df, OMM_FIELDS_OBJECTS)
    print(f" - List rows: {len(objects_df):,} objects; propagators: {satrec_sources(objects_df, OMM_FIELDS_OBJECTS)}")
    # The satellite search list (D-052), from the same parse: served at /data/search.json, fetched by the page
    datasets["search"] = _dataset_entry("search", search_dataset(objects_doc))
    print(f" - Search list: {len(objects_doc['records']):,} objects, "
          f"{len(datasets['search']['br']['body']):,} bytes (Brotli)")
    # The catalogue at a glance (home page and Explore pages, D-059): counted once, here, from the datasets
    # themselves. object_detail (operators, the records strip) is parsed for the count and dropped again.
    detail_records = _detail_records(datasets.get("object_detail"))
    # The list's Launch date column (D-105): the day of GCAT's launch_datetime, kept as a category (a few thousand
    # launches among ~33k objects), so it costs well under a megabyte per worker
    objects_df["launch_date"] = launch_dates(objects_df["satcat_id"], detail_records)
    # ... and its Operator column, searched too (owner, 18 Dec 2026): GCAT's operator_name, also a category
    objects_df["operator_name"] = operator_names(objects_df["satcat_id"], detail_records)
    # each payload's operator group today and at launch, for the Fleets Satellites tab (D-120 as built)
    for col in ("current_operator_group_name", "operator_group_name"):
        objects_df[col] = pd.Series([r.get(col) for r in objects_doc["records"]], dtype="category")
    objects_df["satellite_constellation_name"] = objects_df["satellite_constellation_name"].astype("category")
    summary = build_summary(objects_doc["records"], detail_records)
    # where past launches' satellites fly now, for the upcoming launches' orbit estimates (D-130)
    from app.core import launch_orbits
    past_launches, station_orbits = launch_orbits.past_launches(objects_doc["records"], detail_records), launch_orbits.stations(objects_doc["records"])
    # The Explore views and the questions under them, drawn once: {view: html}. Empty without object_detail, or if
    # the catalogue is too thin to draw (a cut-down data set): the pages then fall back to their plain tables.
    # The Re-entries view (D-075) reads the three re-entry datasets, each optional (D-064)
    reentry = {name: _detail_records(datasets.get(name), name)
               for name in ("reentries_recent", "reentry_summary", "reentry_launch_cohorts")}
    # The Explore landing and Over time tabs (D-109) read the two history datasets, each optional (#208, #209): counted
    # once, here
    history = {name: _dataset_doc(datasets.get(name), name) for name in ("history_yearly", "history_summary")}
    # ... and Constellations', Satellite systems' and Space junk's Over time tabs read fleet_yearly and debris_breakups
    # (app/core/explore_panels.py), each optional
    fleet_doc = _dataset_doc(datasets.get("fleet_yearly"), "fleet_yearly")
    history["fleet_yearly"] = fleet_doc
    # the Fleets pages' daily chart (D-131); optional: without it the chart is by year
    fleet_daily_doc = _dataset_doc(datasets.get("fleet_daily"), "fleet_daily")
    history["debris_breakups"] = _dataset_doc(datasets.get("debris_breakups"), "debris_breakups")
    explore_html = draw_explore(objects_doc["records"], detail_records, reentry, history, datasets=set(datasets))
    launches_by_country = explore_html.pop("launches-countries", "")   # Launches > Every launch's second view (D-143)
    # The Fleets section (/fleets, D-120): a page per constellation and satellite system, from the same parses; only
    # the figures it draws are kept, and each page is rendered on its first request (app/core/fleet_pages.py)
    from app.core.fleet_pages import build_store as build_fleet_pages
    # What operators and regulators say about the fleets (D-136), optional
    from app.core.fleet_profile_pages import use_facts
    use_facts(_dataset_doc(datasets.get("fleet_facts"), "fleet_facts"))
    # fleet_yearly (D-086 as built; D-120 as built, current operator): operators by today's operator, every one with a
    # page; parsed here and dropped once the store has taken its series
    fleet_pages = build_fleet_pages(objects_doc["records"], history.get("history_yearly"), datasets.get("groupings"),
                                    objects_doc.get("generated_at"), tle_metadata,
                                    fleet_doc, objects_df,
                                    today=today_published, fleet_names_dataset=datasets.get("fleet_names"),
                                    daily_doc=fleet_daily_doc,
                                    # the full pages (D-134), optional: without it every fleet has its shorter page
                                    profiles_doc=_dataset_doc(datasets.get("fleet_profiles"), "fleet_profiles"))
    if fleet_pages is not None:
        basis = "today's operator" if fleet_pages.current else "operator at launch"
        print(f" - Fleets section: {len(fleet_pages)} fleets, {len(fleet_pages.operators)} operators by {basis}; "
              f"satellites by {'today' if fleet_pages.today else 'launch'}'s operator")
    del history, fleet_doc, fleet_daily_doc
    # Events > Close passes (design round 19; PROVISIONAL dataset, pipeline/scripts/screen_close_passes.py): drawn only
    # when the close_passes dataset is published with passes in it; the browser reads the passes from /data/close_passes.json
    from app.core import close_passes
    try:
        close_doc = _dataset_doc(datasets.get("close_passes"), "close_passes")
        from app.core.close_pass_history import index_days
        close_html = close_passes.page(close_doc, history=bool(index_days(datasets)),   # past passes published (D-111)
                                       wrecks=close_passes.wreck_counts(objects_doc["records"]))
        if close_html:
            explore_html["close-passes"] = close_html
            print(f" - Close passes: {len(close_doc['records']):,} passes from {close_doc.get('window_start')}")
    except (KeyError, TypeError, ValueError) as error:
        print(f" - Close passes not shown ({type(error).__name__}: {error})")
    # Events > Orbit changes (design rounds 23-24; D-102, D-106): only while SATTRACK_ORBIT_CHANGES is "1". The pages'
    # data is read by the browser from /data/recent_manoeuvres.json and /data/history/<id>.json (app/core/orbit_history.py)
    from app.core import orbit_changes
    explore_html.update(orbit_changes.pages())
    # Re-entry forecasts (D-076, D-077): Space-Track's TIP messages by object, with the element set of each object
    # still tracked. Optional, and only with the Re-entries view they sit beside; drawn per request (they depend on
    # the time). A dataset that cannot be read leaves the Re-entries view as it was.
    forecasts = history_figures = None
    if "reentries" in explore_html:
        from app.core import explore_forecasts
        try:
            forecast_doc = _dataset_doc(datasets.get("reentry_predictions"), "reentry_predictions")
            if forecast_doc is not None:
                # every message of the last 12 months' objects and what each object is, so a re-entry's page outlives the
                # 10 days its messages stay in reentry_predictions (D-138); both optional
                facts = {r["satcat_id"]: r for r in _detail_records(datasets.get("reentry_objects"), "reentry_objects") or []}
                forecasts = explore_forecasts.Forecasts(forecast_doc, objects_doc["records"],
                                                        _detail_records(datasets.get("reentry_messages"), "reentry_messages"), facts)
                history_figures = explore_forecasts.history_figures(reentry.get("reentries_recent"))
                print(f" - Re-entry forecasts: {len(forecast_doc.get('records') or []):,} messages of {len(forecasts):,} objects")
        except (KeyError, TypeError, ValueError) as error:
            print(f" - Re-entry forecasts not shown ({type(error).__name__}: {error})")
            forecasts = None
    # Everything that has come down since 1957 (D-138), with the falls Space-Track confirms and GCAT hasn't listed yet: the
    # Re-entered objects page, each object's own page, and the totals the Events and front pages show. Read a record at a
    # time and kept compressed; without reentries_past the pages have the last 12 months
    reentry_records = None
    if "reentries" in explore_html:
        from app.core import reentry_records as fallen
        try:
            past = (datasets.get("reentries_past") or {}).get("gzip")
            reentry_records = fallen.load(past["body"] if past else None, reentry.get("reentries_recent"), forecasts,
                                          forecasts.facts if forecasts is not None else {}, objects_doc.get("generated_at"))
            if reentry_records is not None:
                print(f" - Re-entries: {reentry_records.total:,} objects since {reentry_records.first_year}, "
                      f"{len(reentry_records.pending)} awaiting their catalogue entry, {reentry_records.big_count:,} of a tonne or more")
        except (KeyError, TypeError, ValueError, zlib.error) as error:
            print(f" - Re-entries since 1957 not shown ({type(error).__name__}: {error})")
            reentry_records = None
    # Upcoming launches (D-118): Launch Library 2's list, for the front page's next launch and Launches > Coming up
    # launches. Optional; what is still to come, and whether the list is too old to show, is worked out per request
    from app.core import launches as launch_list
    try:
        launches = launch_list.load(_dataset_doc(datasets.get("launches_upcoming"), "launches_upcoming"), past_launches, station_orbits)
        if launches is not None:
            print(f" - Upcoming launches: {len(launches):,} launches, fetched {launches.fetched_at}")
    except (KeyError, TypeError, ValueError) as error:
        print(f" - Upcoming launches not shown ({type(error).__name__}: {error})")
        launches = None
    # Satellite radio (D-126, D-128): SatNOGS's signals, AMSAT's reports and the names operators use, for /radio and the
    # Radio section of the satellite pages. Optional: without the signals neither is shown
    from app.core import radio as radio_pages
    try:
        radio = radio_pages.load({name: _dataset_doc(datasets.get(name), name)
                                  for name in ("transmitters", "amateur_reports", "amateur_names")}, objects_doc["records"])
        if radio is not None:
            print(f" - Satellite radio: {len(radio):,} satellites with a signal, {len(radio.amateur):,} amateur")
    except (KeyError, TypeError, ValueError) as error:
        print(f" - Satellite radio not shown ({type(error).__name__}: {error})")
        radio = None
    # The front page globe's own dataset (D-103 note, 20 Dec 2026; every drawn object since round 7), from the same
    # parse; served at /data/home_globe.json?v=<version> and kept by browsers until the version moves
    home_body, home_version = home_globe_dataset(objects_doc, [s.id for s in radio.amateur] if radio is not None else ())
    datasets["home_globe"] = _dataset_entry("home_globe", home_body)
    dataset_versions = {"home_globe": home_version}
    # Past launches worked out for Events > Upcoming launches (D-135): kept small, and served at
    # /data/launch_records.json?v=<version>. Optional: without them the page is the list of planned launches
    from app.core import launch_records as past_records
    launch_records = None
    try:
        launch_records = past_records.load(_dataset_doc(datasets.get("launches_past"), "launches_past"), objects_doc["records"])
        if launch_records is not None:
            datasets["launch_records"] = _dataset_entry("launch_records", launch_records.body)
            dataset_versions["launch_records"] = launch_records.version
            launch_records.body = None   # held once, with the other datasets
            print(f" - Past launches: {len(launch_records.rockets):,} rockets flying, {len(launch_records.failures):,} failures")
    except (KeyError, TypeError, ValueError, IndexError) as error:
        print(f" - Past launches not shown ({type(error).__name__}: {error})")
        launch_records = None
    # Every launch since 1957 and what became of what each carried (D-143): the Every launch page and a page per launch, kept
    # compressed, and the two files its globe, list and search draw from. Read a record at a time; without satellite_lifecycle
    # the pages leave out what became of each satellite, and without launches_past there are none
    from app.core import launch_history as every_launch
    launch_history = None
    from app.core import fleet_past
    # the satellites the tracker doesn't hold, for the Fleets pages (D-156), read in the same pass
    past_satellites = fleet_past.Past(r["satcat_id"] for r in objects_doc["records"]) if fleet_pages is not None else None
    try:
        gz = {name: (datasets.get(name) or {}).get("gzip", {}).get("body") for name in ("launches_past", "satellite_lifecycle")}
        launch_history = every_launch.load(gz["launches_past"], gz["satellite_lifecycle"], objects_doc.get("generated_at"),
                                           also=past_satellites.add if past_satellites is not None else None)
        if launch_history is not None:
            for name, encoded in launch_history.files.items():
                datasets[name] = _dataset_entry(name, encoded)
            dataset_versions.update(launch_history.versions)
            launch_history.files = {}   # held once, with the other datasets
            print(f" - Every launch: {launch_history.count:,} launches, {launch_history.size():,} bytes compressed")
    except (KeyError, TypeError, ValueError, IndexError, zlib.error) as error:
        print(f" - Every launch not shown ({type(error).__name__}: {error})")
        launch_history = None
    if fleet_pages is not None:
        try:
            if launch_history is None:   # its pass didn't happen, or stopped part of the way
                body = (datasets.get("satellite_lifecycle") or {}).get("gzip", {}).get("body")
                past_satellites = fleet_past.load(body, (r["satcat_id"] for r in objects_doc["records"])) if body else None
            past_satellites = past_satellites.done() if past_satellites is not None and past_satellites.rows else None
            fleet_pages.take_past(past_satellites, reentry_records)
            if past_satellites is not None:
                print(f" - Fleets: {len(past_satellites.rows):,} more satellites that came down or have no public orbit")
        except (KeyError, TypeError, ValueError, zlib.error) as error:
            print(f" - Fleets list only what the tracker holds ({type(error).__name__}: {error})")
    if reentry_records is not None:   # served at /data/reentry_list.json and reentry_big.json, each with ?v=
        for name, encoded in reentry_records.files.items():
            datasets[name] = _dataset_entry(name, encoded)
        dataset_versions.update(reentry_records.versions)
        reentry_records.files = {}   # held once, with the other datasets
    print(f" - Home globe: {len(datasets['home_globe']['br']['body']):,} bytes (Brotli), version {home_version}")
    # The home page's Close passes card (front-page refresh): each pass's closest moment and pair type, read once from
    # the close_passes dataset when it is published (D-097/D-098); the card also needs its page drawn (app/core/home_now.py)
    from app.core.home_now import close_pass_summary
    close_summary = close_pass_summary(_dataset_doc(datasets.get("close_passes"), "close_passes"))
    # ...and its Orbit changes card: the recent-manoeuvres file, read only while the pages are switched on (D-102)
    import brotli
    from app.core import orbit_history
    from app.core.home_now import orbit_change_summary
    orbit_summary = None
    if orbit_history.enabled():
        try:
            body = orbit_history.recent_manoeuvres_bytes("br")
            orbit_summary = orbit_change_summary(json.loads(brotli.decompress(body))) if body else None
        except (orbit_history.Unavailable, brotli.error, ValueError) as error:
            print(f" - Orbit changes card not shown ({type(error).__name__}: {error})")
    # What satellites do and Who it's for (D-144): the counts, names and totals their pages state, a few kilobytes
    from app.core import satellite_uses, who_its_for
    uses = satellite_uses.build(objects_doc["records"], detail_records)
    counted = who_its_for.junk(objects_doc["records"])
    # The page per object (/satellite/<SATCAT number>, D-062): the fields it shows, kept compressed in blocks
    from app.core.satellite_page import PageStore   # imported here: that module reads this one's get_app_data
    satellite_pages = PageStore(objects_doc, detail_records)
    records = satellite_pages.records   # D-124: the same store answers /data/v1/objects/<id>.json
    print(f" - Satellite pages: {len(satellite_pages):,} objects, {satellite_pages.size():,} bytes compressed")
    # The list download's rows (roadmap 5.5, D-063): every object's CSV row rendered once, from the same two parses
    download = build_download_table(objects_doc, detail_records, tle_metadata)
    print(f" - List download: {len(download['ids']):,} rows of {len(DOWNLOAD_COLUMNS)} columns, "
          f"{sum(len(b) for b in download['blocks']):,} bytes compressed; details {'included' if download['has_details'] else 'not published'}")
    del detail_records
    print(f" - Catalogue summary: {summary['totals']['tracked']:,} tracked, {summary['totals']['working']:,} working; "
          f"details {'read' if summary['records'] else 'not published'}")
    # "Colour by" choices the data can colour by (D-073: Operator needs schema 4's operator_group_name)
    from app.layouts.components.filters.colour_by import offered
    colour_choices = offered(set(objects_doc["records"][0]) if objects_doc["records"] else set())
    from app.core.fleet_menu import build_fleets   # the top bar's Fleets menu (look refresh)
    # hosted systems in a group of their own (look refresh round 4)
    fleets = build_fleets(objects_doc["records"], split_hosted=True)
    from app.core.fleet_menu import build_stations
    fleet_stations = build_stations(objects_doc["records"])
    from app.core.home_now import home_figures   # the home page's Now card (owner's pick W1, 20 Dec 2026)
    home_figs = home_figures(objects_doc["records"])
    from app.core import home_stories   # the front page's stories (round 7, 27 Dec 2026)
    home_closest = home_stories.closest_ahead(_dataset_doc(datasets.get("close_passes"), "close_passes"))
    home_fleets = home_stories.fleet_figures(objects_doc["records"])
    home_has_iss = any(r.get("satcat_id") == home_stories.ISS for r in objects_doc["records"])
    from app.core.home_now import lifecycle_figures   # the History card: the history_summary dataset (D-086), optional
    lifecycle_figs = lifecycle_figures(_detail_records(datasets.get("history_summary"), "history_summary"))
    del objects_doc
    missing = int((~df["SatCatId"].isin(filter_table["satcat_id"])).sum())
    print(f" - Filter table: {len(filter_table):,} objects from the objects dataset; "
          f"{missing} app CSV satellites not in it (these can't be shown)")

    # Store app data in dictionary
    app_data = dict()
    app_data['origin'] = origin   # data_reload.Origin: the published run this copy holds (None: read directly)

    # Satellite Visualisation Data
    app_data['data'] = dict()
    app_data['data']['satcat_df'] = df   # the app CSV: the panel's owner, vehicle, purpose and year options
    app_data['data']['tle_metadata'] = tle_metadata
    app_data['data']['data_source'] = data_source  # 's3' or 'local'; both are the pipeline's Space-Track + GCAT files
    app_data['data']['datasets'] = datasets   # served by app/core/data_files.py
    app_data['data']['dataset_versions'] = dataset_versions   # ?v= of the datasets served immutable (data_files.py)
    app_data['data']['objects_df'] = objects_df   # the list view's rows (every object type)
    app_data['data']['fleet_stations'] = fleet_stations
    app_data['data']['fleets'] = fleets   # PREVIEW ONLY: the top bar's Fleets menu (app/core/fleet_menu.py)
    app_data['data']['explore_html'] = explore_html   # app/core/explore_render.py, served by /explore/fragment/<view>
    # The home page's "New: Re-entries" row (D-075): the last 12 months' count, only when the view was drawn
    # every page's count is the same one, with the falls awaiting GCAT's entry (D-138)
    app_data['data']['reentry_records'] = reentry_records   # app/core/reentry_records.py (None: not published)
    app_data['data']['reentry_recent_count'] = (reentry_records.recent_count if reentry_records is not None
                                               else len(reentry["reentries_recent"] or [])
                                               if "reentries" in explore_html and reentry.get("reentries_recent") else None)
    app_data['data']['close_pass_summary'] = close_summary   # app/core/home_now.py (None: not published)
    app_data['data']['orbit_change_summary'] = orbit_summary   # app/core/home_now.py (None: off or not published)
    app_data['data'].update(home_closest=home_closest, home_fleets=home_fleets, home_has_iss=home_has_iss)
    app_data['data']['home_figures'] = home_figs   # app/core/home_now.py home_figures
    app_data['data']['lifecycle_figures'] = lifecycle_figs   # None until the history_summary dataset is published
    app_data['data']['forecasts'] = forecasts   # app/core/explore_forecasts.py (None: not published)
    app_data['data']['launches'] = launches   # app/core/launches.py (None: not published; D-118)
    app_data['data']['launch_records'] = launch_records   # app/core/launch_records.py (None: launches_past not published; D-135)
    app_data['data'].update(uses=uses, counted=counted)   # app/core/satellite_uses.py, app/core/who_its_for.py (D-144)
    app_data['data']['launch_history'] = launch_history   # app/core/launch_history.py (None: launches_past not published; D-143)
    app_data['data']['launches_by_country'] = launches_by_country   # HTML ("": no yearly history)
    app_data['data']['radio'] = radio   # app/core/radio.py (None: not published; D-128)
    app_data['data']['reentry_history_figures'] = history_figures
    app_data['data']['records'] = records
    app_data['data']['satellite_pages'] = satellite_pages  # app/core/satellite_page.py, served at /satellite/<id>
    app_data['data']['fleet_pages'] = fleet_pages   # app/core/fleet_pages.py, served at /fleets (None: not built)
    app_data['data']['summary'] = summary   # home page and Explore pages (app/core/catalogue_summary.py)
    app_data['data']['download'] = download   # served by app/core/list_download.py (POST /download/objects.csv)

    # Visualisation filters
    app_data['filter'] = dict()
    app_data['filter']['options'] = options
    app_data['filter']['table'] = filter_table   # objects dataset's filterable fields (app.core.filter_spec)
    app_data['filter']['colour_by'] = colour_choices

    return app_data

def draw_explore(objects, details, reentry=None, history=None, datasets=None):
    """{view: html} for the Explore pages, the home page's quick links and the FAQ; {} when they cannot be drawn.
    reentry: {dataset name: records or None} for the Re-entries view (D-075); without reentry_summary there is no
    such view, and a fault in it leaves the other views drawn. history: {dataset name: document or None} for the
    landing page's lifecycle (D-109; app/core/explore_landing.py); without them, or if they cannot be counted, the
    landing keeps what the tracked catalogue gives. The Over time tabs (app/core/explore_over_time.py) read
    history_yearly; without it a page has no such tab. datasets: the names of the datasets the app holds, so a page's
    "Get this data" button links only to a Data section page that exists (None: not checked)."""
    agg = build_explore(objects, details)
    if not agg:
        return {}
    agg["datasets"] = None if datasets is None else frozenset(datasets)
    from app.core import explore_reentries
    try:
        r = reentry or {}
        agg["reentries"] = explore_reentries.build(r.get("reentries_recent"), r.get("reentry_summary"),
                                                   r.get("reentry_launch_cohorts"))
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as error:
        print(f" - Re-entries view not drawn ({type(error).__name__}: {error})")
        agg["reentries"] = None
    from app.core import explore_over_time   # registers the pages' Over time tabs (explore_ui.OVER_TIME)
    try:
        agg["history_yearly"] = explore_over_time.index((history or {}).get("history_yearly"))
    except (KeyError, TypeError, ValueError) as error:
        print(f" - Explore without Over time ({type(error).__name__}: {error})")
        agg["history_yearly"] = None
    from app.core import explore_panels   # registers Orbits', Space junk's, Re-entries', Constellations' and Systems'
    from app.core.fleet_pages import yearly_index
    try:   # only the constellations and systems: the operators' series stay with the Fleets section
        doc = (history or {}).get("fleet_yearly")
        doc = dict(doc, records=[r for r in doc["records"] if r.get("fleet_kind") in ("constellation", "satellite_system")]) \
            if isinstance(doc, dict) and isinstance(doc.get("records"), list) else None
        agg["fleet_yearly"] = yearly_index(doc)
    except (KeyError, TypeError, ValueError) as error:
        print(f" - Constellations and systems without Over time ({type(error).__name__}: {error})")
        agg["fleet_yearly"] = None
    agg["debris_breakups"] = (history or {}).get("debris_breakups")
    if agg.get("reentries") and agg.get("history_yearly"):
        agg["reentries"]["part"] = explore_over_time.part_year(agg["history_yearly"])
    from app.core import explore_landing
    try:
        h = history or {}
        agg["history"] = explore_landing.figures(h.get("history_yearly"), h.get("history_summary"))
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as error:
        print(f" - Explore landing without the history ({type(error).__name__}: {error})")
        agg["history"] = None
    world = json.loads((Path(__file__).parent / "data" / "world_110m.json").read_text(encoding="utf-8"))
    try:
        return with_questions(agg, render_explore(agg, world))
    except (IndexError, KeyError, ZeroDivisionError, ValueError) as error:
        print(f" - Explore views not drawn ({type(error).__name__}: {error}); showing the plain tables instead")
        return {}


def _load():
    """The worker's first copy (data_reload.load_initial: the current run, or the last good one), and its reloader."""
    global _reloader
    from app.core import data_reload
    source = data_reload.source_from_env()
    shared = data_reload.SharedState(source.identity())
    data = data_reload.load_initial(initialise_app_data, source, shared)
    data_reload.release_memory()
    if data_reload.choose_mode(source) == "restart":
        # The start-up data lives as long as the worker: the collector need not walk it again (and read it back from swap)
        gc.freeze()
    _reloader = data_reload.Reloader(source, initialise_app_data, current=lambda: _app_data_cache, install=set_app_data,
                                     mode=data_reload.choose_mode(source), interval=data_reload.check_seconds(),
                                     shared=shared, after_swap=_keep_current_satrecs)
    print(f" - Data reload: {_reloader.mode}, checking every {_reloader.interval:g} s"
          if _reloader.enabled else " - Data reload: off")
    return data


def get_app_data():
    """The app data in service, loaded on first use. Within a request every call returns the same copy, even if a
    data reload swaps in a new one meanwhile (D-069): a page or callback never mixes two runs."""
    global _app_data_cache
    if _app_data_cache is None:
        with _app_data_lock:
            if _app_data_cache is None:
                _app_data_cache = _load()
    from flask import g, has_request_context
    if has_request_context():
        pinned = g.get("_sattrack_app_data")
        if pinned is None:
            pinned = g._sattrack_app_data = _app_data_cache
        return pinned
    return _app_data_cache


def set_app_data(app_data):
    """Put a new copy in service (one assignment: requests already running keep theirs)."""
    global _app_data_cache
    _app_data_cache = app_data


def _keep_current_satrecs():
    """After a swap, drop the cached propagators only the old copy used (D-005's cache, D-069)."""
    from app.helper.helper__satellite_position import keep_satrecs
    data = _app_data_cache["data"]
    keep_satrecs([(data["objects_df"], OMM_FIELDS_OBJECTS)])


def data_reloader():
    """The worker's data_reload.Reloader (None until the data is first loaded)."""
    return _reloader


def check_for_new_data():
    """Called before every request (register_data_reload): starts a background check when one is due. Never waits."""
    if _reloader is not None:
        _reloader.poke()


def register_data_reload(server):
    """Check for newly published data at request time (roadmap 4.1, D-069)."""
    server.before_request(check_for_new_data)

def clear_app_data_cache():
    """Force reinitialization (useful for testing or data reload)"""
    global _app_data_cache
    _app_data_cache = None
