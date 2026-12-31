"""Pick up newly published app data while the app runs (roadmap 4.1, decision D-069).

Each worker checks the data source's pointer on an interval and reloads only when it changed:

- S3 (Heroku): one GET of app/current.json, which the pipeline writes last (infra/state/sattrack_state.py). The
  pointer names the exact object version and SHA-256 of every file, so the check and the load see the same run.
- A local folder (SATTRACK_APP_DATA_DIR: development, CI): the data files' names, sizes and modification times.

The check runs at request time with a TTL: the first request after the interval starts it in a background thread and
is served at once, so no request waits for it, and an idle dyno makes no S3 requests at all.

Two ways to load the new data (SATTRACK_DATA_RELOAD):

- restart (production default: under gunicorn with S3): the worker restarts itself gracefully (SIGTERM: gunicorn lets
  its requests finish, then starts a replacement, which loads the new run at start-up). Workers take turns, so one
  keeps serving. Memory never holds two copies: the worker's whole process is freed first (D-069 measurements).
- swap (default otherwise): the new data is built in the worker, checked, and swapped in with one assignment. Requests
  pin the copy they started with (app/core/state.get_app_data), so a request never mixes two runs.
- off: no checks.

Fail closed, either way: a pointer whose files are missing, unreadable, fail their checksum, or whose datasets break
their contract's envelope (app/contracts) is refused, logged as a warning, and remembered so it is not retried; the
last good data stays in service. A replacement worker that can't load the new run starts on the last good pointer
instead. A reload that would drop a dataset the app serves is refused too (an accidental drop is likelier than a
planned one; a planned one ships with an app change, which deploys). Warnings name the exception type only, never a
key or the bucket.

State shared by the workers of one dyno lives in a small folder (SATTRACK_RELOAD_STATE_DIR, default: the system temp
folder): the reload slot (one worker at a time), refused pointers, and the last good pointer.
"""
import codecs
import gc
import gzip
import itertools
import hashlib
import json
import os
import signal
import sys
import tempfile
import threading
import time
import zipfile
import zlib
from pathlib import Path
from typing import NamedTuple

MODE_ENV = "SATTRACK_DATA_RELOAD"            # auto (default), restart, swap, off
CHECK_ENV = "SATTRACK_DATA_CHECK_SECONDS"     # seconds between checks per worker; 0 turns checking off
STATE_DIR_ENV = "SATTRACK_RELOAD_STATE_DIR"
DEFAULT_CHECK_SECONDS = 300
SLOT_SECONDS = 300          # a reload slot older than this is stale (its holder died): taken over
CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "contracts"
REQUIRED_FILES = ("satcat_tle.csv", "last_data_update.csv", "objects.json.gz")
BUILT_BY_APP = {"search", "home_globe", "launch_records", "reentry_list", "reentry_big", "launch_list", "launch_names"}   # datasets the app derives itself (app/core/search_index.py,
#                                          home_globe_data.py, launch_records.py, reentry_records.py): no published contract
# Datasets the app only serves as files (/data/<name>.json, app/core/data_files.py) and never parses (D-086 as built,
# 23 Dec 2026): satellite_lifecycle, "Full history", is about 140 MB of JSON, which takes about 400 MB at its peak to
# parse in Python, against 512 MB for the dyno's two workers. Their check streams the gzip copy instead: the envelope's
# fields before `records` are read and checked against the contract, and the records are counted by the start of each
# one, `{"<key>":`, which only a record can hold (a quote inside a JSON string is always escaped), so the key must be
# each record's first field (the contract lists it first; tests/app/test_data_reload.py checks), right after the brace
# as the pipeline writes every dataset (an indented file counts none, so it is refused). The pipeline validated
# every record before publishing, and the pointer pins the file's SHA-256.
# reentries_past (D-138) is about 31 MB of JSON: read a record at a time at start-up (reentry_records.py), so checked this way too.
SERVED_ONLY = {"satellite_lifecycle", "reentries_past"}
STREAM_CHUNK = 1 << 16       # compressed bytes per step of a streamed check
HEADER_LIMIT = 1 << 20       # an envelope whose fields before `records` run past this is refused


def log(message):
    print(f" - Data reload: {message}", flush=True)


class Origin(NamedTuple):
    """Which published data a snapshot came from. fingerprint: the change-detection key; pointer: S3 only, the
    pointer's bytes (it pins every file's version, so the same bytes always load the same data)."""
    fingerprint: str
    run_id: str | None = None
    pointer: bytes | None = None


class SourceChanged(RuntimeError):
    """A local folder changed while it was being read: try again at the next check."""


class InvalidData(RuntimeError):
    """The published data breaks a contract or a reload rule. The message lists the problems (no data values)."""


# ---- sources -----------------------------------------------------------------------------------------------------

class S3Source:
    kind = "s3"

    def __init__(self, bucket, client=None):
        self.bucket = bucket
        self._client = client

    @property
    def client(self):
        if self._client is None:
            import boto3
            region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "eu-west-1"
            self._client = boto3.client("s3", region_name=region)
        return self._client

    def identity(self):
        return "s3:" + self.bucket

    def current(self):
        """The pointer as published now: one small GET."""
        from app.core.state import S3_APP_PREFIX
        body = self.client.get_object(Bucket=self.bucket, Key=S3_APP_PREFIX + "current.json")["Body"].read()
        return origin_from_pointer(body)

    def read(self, origin):
        from app.core.state import read_app_csvs_from_s3
        return read_app_csvs_from_s3(self.bucket, pointer_body=origin.pointer, client=self.client)

    def precheck(self, origin):
        """Problems found without downloading the data: the pointer lists every file the app needs, each pinned."""
        try:
            files = json.loads(origin.pointer)["files"]
        except Exception as exc:   # noqa: BLE001 - reported by type
            return [f"pointer unreadable ({type(exc).__name__})"]
        problems = [f"{name} not listed" for name in REQUIRED_FILES if name not in files]
        problems += [f"{name} not pinned" for name, entry in files.items()
                     if not all(isinstance(entry, dict) and entry.get(k) for k in ("key", "version_id", "sha256"))]
        return problems


class DirSource:
    kind = "local"

    def __init__(self, data_dir):
        self.data_dir = str(data_dir)

    def identity(self):
        return "dir:" + os.path.abspath(self.data_dir)

    def current(self):
        """Names, sizes and modification times of the folder's data files (no file is read)."""
        entries = []
        for entry in sorted(os.scandir(self.data_dir), key=lambda e: e.name):
            if entry.is_file() and (entry.name.endswith(".csv") or ".json" in entry.name):
                st = entry.stat()
                entries.append(f"{entry.name}:{st.st_size}:{st.st_mtime_ns}")
        run_id = None
        try:
            run_id = json.loads(Path(self.data_dir, "manifest.json").read_text(encoding="utf-8")).get("run_id")
        except Exception:   # noqa: BLE001 - the sample folder has no manifest
            pass
        return Origin(hashlib.sha256("\n".join(entries).encode()).hexdigest(), run_id)

    def read(self, origin):
        from app.core.state import read_app_csvs_from_dir
        out = read_app_csvs_from_dir(self.data_dir)
        if self.current().fingerprint != origin.fingerprint:
            raise SourceChanged("the data folder changed while it was read")
        return out

    def precheck(self, origin):
        return [f"{name} missing" for name in REQUIRED_FILES if not os.path.exists(os.path.join(self.data_dir, name))]


def origin_from_pointer(body):
    try:
        run_id = json.loads(body).get("run_id")
    except Exception:   # noqa: BLE001 - an unreadable pointer is refused by precheck/read
        run_id = None
    return Origin(hashlib.sha256(body).hexdigest(), run_id, body)


def source_from_env(environ=os.environ):
    bucket = environ.get("SATTRACK_S3_BUCKET")
    if bucket:
        return S3Source(bucket)
    data_dir = environ.get("SATTRACK_APP_DATA_DIR")
    if data_dir:
        return DirSource(data_dir)
    raise RuntimeError("No app data source: set SATTRACK_S3_BUCKET (the pipeline's S3 bucket) or "
                       "SATTRACK_APP_DATA_DIR (a folder with satcat_tle.csv and last_data_update.csv, "
                       "e.g. tests/app_data)")


# ---- contract checks ---------------------------------------------------------------------------------------------

def _envelope_validator(name):
    """A validator for the dataset's envelope (everything but the records, which the pipeline validates one by one
    before publishing): the contract with `records` loosened to any array. None if the dataset has no contract."""
    import jsonschema
    path = CONTRACTS_DIR / f"{name}.schema.json"
    if not path.exists():
        return None
    contract = json.loads(path.read_text(encoding="utf-8"))
    contract["properties"] = {**contract["properties"], "records": {"type": "array"}}
    return jsonschema.Draft202012Validator(contract)


class _Stream:
    """A gzip body decompressed a chunk at a time: never more than a chunk of output in memory beyond what the
    caller keeps."""

    def __init__(self, body):
        self.body = memoryview(body)
        self.offset = 0
        self.inflate = zlib.decompressobj(16 + zlib.MAX_WBITS)   # gzip framing: the trailer's CRC and size are checked

    def chunks(self):
        while self.offset < len(self.body):
            piece = self.body[self.offset:self.offset + STREAM_CHUNK]
            self.offset += STREAM_CHUNK
            out = self.inflate.decompress(piece)
            if out:
                yield out
        tail = self.inflate.flush()
        if tail:
            yield tail
        if not self.inflate.eof or self.inflate.unused_data:
            raise ValueError("gzip stream truncated or followed by other data")


def stream_envelope(body):
    """(the envelope's fields before `records`, with `records` empty; the number of records counted by their first
    field) from a dataset's gzip copy, read as a stream. Raises ValueError when the stream is not one gzip member, the
    document is not an object whose last field is `records`, or the header runs past HEADER_LIMIT."""
    decoder = json.JSONDecoder()
    utf8 = codecs.getincrementaldecoder("utf-8")()
    chunks = _Stream(body).chunks()
    raw, text, pos = bytearray(), "", 0

    def more():
        nonlocal text
        if len(raw) > HEADER_LIMIT:   # more than this read and the fields before `records` still not done
            raise ValueError("envelope header too long")
        try:
            piece = next(chunks)
        except StopIteration:
            return False
        raw.extend(piece)
        text += utf8.decode(piece)
        return True

    def skip_space():
        nonlocal pos
        while True:
            while pos < len(text) and text[pos] in " \t\r\n":
                pos += 1
            if pos < len(text) or not more():
                return

    def expect(char):
        nonlocal pos
        skip_space()
        if pos >= len(text) or text[pos] != char:
            raise ValueError(f"expected {char!r} in the envelope")
        pos += 1

    def value():
        """The JSON value at pos; one that ends the text read so far may be cut short (a number), so read on."""
        nonlocal pos
        skip_space()
        while True:
            try:
                parsed, end = decoder.raw_decode(text, pos)
                if end < len(text):
                    pos = end
                    return parsed
            except json.JSONDecodeError:
                pass
            if not more():
                parsed, pos = decoder.raw_decode(text, pos)   # raises if the document ends inside the value
                return parsed

    header = {}
    expect("{")
    while True:
        key = value()
        if not isinstance(key, str):
            raise ValueError("envelope field name is not a string")
        expect(":")
        if key == "records":
            expect("[")
            break
        header[key] = value()
        expect(",")
    header["records"] = []
    # count the records in the bytes after `[`, carrying a marker's length across chunk boundaries
    start = len(text[:pos].encode("utf-8"))
    marker = b'{"' + str(header.get("key")).encode("utf-8") + b'":'
    rest = bytes(raw[start:])
    del raw, text
    count, carry, last = 0, b"", rest[-16:]
    for piece in itertools.chain([rest], chunks):
        window = carry + piece
        count += window.count(marker)
        carry = window[-(len(marker) - 1):] if len(window) >= len(marker) else window
        if piece:
            last = (last + piece)[-16:]
        del window
    if not b"".join(last.split()).endswith(b"]}"):
        raise ValueError("document does not end with the records")
    return header, count


def dataset_problems(datasets):
    """Problems with the browser datasets as the app holds them ({name: {encoding: {"body", "sha256"}}}): each must
    have a contract (app/contracts/<name>.schema.json), a gzip copy that parses, an envelope that matches the contract
    (dataset name, schema number, key, attribution, ...) and a count equal to its records. One dataset is parsed at
    a time and dropped again, so the check never holds more than the largest one; a SERVED_ONLY dataset is read as a
    stream and never held whole (stream_envelope)."""
    problems = []
    for name in sorted(set(datasets) - BUILT_BY_APP):
        validator = _envelope_validator(name)
        if validator is None:
            problems.append(f"{name}: no contract in app/contracts")
            continue
        if "gzip" not in datasets[name]:
            problems.append(f"{name}: no gzip copy")
            continue
        try:
            if name in SERVED_ONLY:
                doc, found = stream_envelope(datasets[name]["gzip"]["body"])
            else:
                doc = json.loads(gzip.decompress(datasets[name]["gzip"]["body"]))
                found = len(doc["records"]) if isinstance(doc, dict) and isinstance(doc.get("records"), list) else None
        except Exception as exc:   # noqa: BLE001 - reported by type
            problems.append(f"{name}: unreadable ({type(exc).__name__})")
            continue
        errors = sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path))
        if errors:
            where = "/".join(str(p) for p in errors[0].absolute_path) or "envelope"
            problems.append(f"{name}: envelope breaks its contract at {where}")
        elif doc.get("count") != found:
            problems.append(f"{name}: count {doc.get('count')} but {found} records")
        del doc
        if "zip" in datasets[name]:
            problems += zip_problems(name, datasets[name]["zip"]["body"])
    return problems


def zip_problems(name, body):
    """A dataset's zipped CSV must open, hold <name>.csv and <name>_definitions.csv, and pass every member's CRC
    (read a block at a time, never whole)."""
    import io
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as zf:
            missing = {f"{name}.csv", f"{name}_definitions.csv"} - set(zf.namelist())
            if missing:
                return [f"{name}: zipped CSV lacks {', '.join(sorted(missing))}"]
            if zf.testzip() is not None:
                return [f"{name}: zipped CSV fails its CRC"]
    except Exception as exc:   # noqa: BLE001 - reported by type
        return [f"{name}: zipped CSV unreadable ({type(exc).__name__})"]
    return []


# ---- shared state (one folder per data source, shared by the dyno's workers) -------------------------------------

class SharedState:
    def __init__(self, identity, root=None):
        root = root or os.environ.get(STATE_DIR_ENV) or tempfile.gettempdir()
        # named by a hash of the source, so a bucket name never appears on disk and two sources never share state
        self.dir = Path(root) / ("sattrack-reload-" + hashlib.sha256(identity.encode()).hexdigest()[:12])
        self.dir.mkdir(parents=True, exist_ok=True)
        self.slot = self.dir / "slot.json"

    # refused pointers
    def refuse(self, fingerprint):
        (self.dir / f"refused-{fingerprint}").touch()

    def refused(self, fingerprint):
        return (self.dir / f"refused-{fingerprint}").exists()

    # the last good pointer (S3 only: it pins every file's version, so it can be loaded again)
    def save_last_good(self, origin):
        if origin.pointer is None:
            return
        tmp = self.dir / f"last-good.{os.getpid()}.tmp"
        tmp.write_bytes(origin.pointer)
        os.replace(tmp, self.dir / "last-good.json")

    def last_good(self):
        try:
            return origin_from_pointer((self.dir / "last-good.json").read_bytes())
        except FileNotFoundError:
            return None

    # the reload slot: one worker per dyno reloads at a time
    def take_slot(self, mode, now=time.time):
        for _ in range(2):
            try:
                fd = os.open(self.slot, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    held = json.loads(self.slot.read_text())
                    stale = now() - float(held["at"]) > SLOT_SECONDS
                except Exception:   # noqa: BLE001 - half-written or unreadable: treat as stale
                    stale = True
                if not stale:
                    return False
                self.slot.unlink(missing_ok=True)
                continue
            with os.fdopen(fd, "w") as fh:
                json.dump({"pid": os.getpid(), "mode": mode, "at": now()}, fh)
            return True
        return False

    def release_slot(self, mode=None, pid=None):
        """Free the slot: the holder after a swap (pid), or a worker that has just started (mode 'restart': the
        restarted worker hands the slot on once its replacement has loaded)."""
        try:
            held = json.loads(self.slot.read_text())
        except Exception:   # noqa: BLE001 - no slot (or unreadable): nothing to free
            return
        if (mode is None or held.get("mode") == mode) and (pid is None or held.get("pid") == pid):
            self.slot.unlink(missing_ok=True)


# ---- loading ------------------------------------------------------------------------------------------------------

def build_checked(source, origin, build, serving=None):
    """Read and build the data `origin` names, refusing it if a dataset breaks its contract or one the app serves now
    (`serving`: the current snapshot's datasets), or its zipped CSV, is missing."""
    satcat, metadata, datasets = source.read(origin)
    problems = dataset_problems(datasets)
    if serving is not None:
        problems += [f"{name}: served now but missing from the new data"
                     for name in sorted(set(serving) - set(datasets) - BUILT_BY_APP)]
        problems += [f"{name}: zipped CSV served now but missing from the new data"
                     for name in sorted(set(serving) & set(datasets))
                     if isinstance(serving, dict) and "zip" in (serving[name] or {}) and "zip" not in datasets[name]]
    if problems:
        raise InvalidData("; ".join(problems))
    return build((satcat, metadata, datasets), source, origin)


def load_initial(build, source=None, shared=None):
    """The data a worker starts with: the source's current data, or, if that fails and this dyno has a last good
    pointer (S3), that one. Without one, invalid data still loads (warned), as before 4.1: there is nothing older to
    keep; a missing objects dataset still stops start-up (D-035)."""
    source = source or source_from_env()
    shared = shared or SharedState(source.identity())
    origin = source.current()
    try:
        data = build_checked(source, origin, build)
    except Exception as exc:   # noqa: BLE001 - reported by type, then the fallback decides
        fallback = shared.last_good()
        if fallback is not None and fallback.fingerprint != origin.fingerprint:
            log(f"WARNING run {origin.run_id} refused ({_why(exc)}); starting on the last good run {fallback.run_id}")
            shared.refuse(origin.fingerprint)
            origin = fallback
            data = build_checked(source, origin, build)
        elif isinstance(exc, InvalidData):
            log(f"WARNING run {origin.run_id} loaded with problems, no older run to fall back to: {exc}")
            data = build(source.read(origin), source, origin)
        else:
            raise
    shared.save_last_good(origin)
    shared.release_slot(mode="restart")
    return data


def _why(exc):
    return str(exc) if isinstance(exc, InvalidData) else type(exc).__name__


def release_memory():
    """Hand freed memory back to the system after a swap (glibc keeps it otherwise; no-op elsewhere)."""
    gc.collect()
    if sys.platform.startswith("linux"):
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:   # noqa: BLE001 - not glibc: nothing to do
            pass


DRAIN_SECONDS = 2.0
_gunicorn_worker = None   # set by gunicorn.conf.py's post_worker_init hook


def set_gunicorn_worker(worker):
    global _gunicorn_worker
    _gunicorn_worker = worker


def stop_accepting(wait=DRAIN_SECONDS, worker=None):
    """Before a gunicorn worker restarts itself: stop taking new connections, then give the ones it has accepted a
    moment to be read. gunicorn's threaded worker (gthread) closes connections it has accepted but not yet read when
    it stops, which resets that visitor's request (found by tests/app/test_data_reload.py in CI). With the listener
    taken out of the worker's poller (under the worker's own lock, as gunicorn does when it re-registers keep-alive
    connections), new connections go to the other worker; requests already read finish within the graceful timeout.

    The worker comes from gunicorn.conf.py (post_worker_init). Returns False (and waits for nothing) without one, or
    when it isn't a gthread worker.
    """
    worker = worker or _gunicorn_worker
    if worker is None or not all(getattr(worker, a, None) is not None for a in ("poller", "_lock", "sockets")):
        return False
    with worker._lock:
        for sock in worker.sockets:
            try:
                worker.poller.unregister(sock)
            except (KeyError, ValueError, OSError):   # already gone
                pass
    time.sleep(wait)
    return True


def under_gunicorn(environ=os.environ):
    return environ.get("SERVER_SOFTWARE", "").startswith("gunicorn/")


def choose_mode(source, environ=os.environ):
    """restart under gunicorn with S3 (production), swap otherwise; SATTRACK_DATA_RELOAD overrides. restart needs
    gunicorn (it restarts the worker); without it, swap."""
    mode = environ.get(MODE_ENV, "auto").strip().lower() or "auto"
    if mode not in {"auto", "restart", "swap", "off"}:
        log(f"WARNING unknown {MODE_ENV}={mode!r}: using auto")
        mode = "auto"
    if mode == "auto":
        mode = "restart" if under_gunicorn(environ) and source.kind == "s3" else "swap"
    if mode == "restart" and not under_gunicorn(environ):
        mode = "swap"
    return mode


def check_seconds(environ=os.environ):
    try:
        return max(0.0, float(environ.get(CHECK_ENV, DEFAULT_CHECK_SECONDS)))
    except ValueError:
        log(f"WARNING {CHECK_ENV} is not a number: using {DEFAULT_CHECK_SECONDS}")
        return float(DEFAULT_CHECK_SECONDS)


class Reloader:
    """One per worker. poke() on every request; check_now() does one check (tests call it directly).

    @param source: S3Source or DirSource
    @param build: (raw, source, origin) -> app data: builds a snapshot from what source.read() returned
    @param current: () -> the snapshot in service (its "origin" and data["datasets"] are read)
    @param install: (snapshot) -> None: puts a new snapshot in service (one assignment)
    """

    def __init__(self, source, build, current, install, mode="swap", interval=DEFAULT_CHECK_SECONDS, shared=None,
                 kill=os.kill, clock=time.monotonic, after_swap=None, drain=stop_accepting):
        self.source, self.build, self.current, self.install = source, build, current, install
        self.mode, self.interval, self.kill, self.clock = mode, interval, kill, clock
        self.drain = drain
        self.after_swap = after_swap
        self.shared = shared or SharedState(source.identity())
        self._lock = threading.Lock()
        self._running = False
        self._next = clock() + interval
        self.last_outcome = None

    @property
    def enabled(self):
        return self.mode != "off" and self.interval > 0

    def poke(self):
        """Start a check in the background if one is due and none is running. Costs a clock read otherwise."""
        if not self.enabled or self.clock() < self._next:
            return False
        with self._lock:
            if self._running or self.clock() < self._next:
                return False
            self._running = True
            self._next = self.clock() + self.interval
        threading.Thread(target=self._background, name="sattrack-data-check", daemon=True).start()
        return True

    def _background(self):
        try:
            self.check_now()
        except Exception as exc:   # noqa: BLE001 - a check must never take the worker down
            log(f"WARNING check failed ({type(exc).__name__}); keeping the data in service")
        finally:
            with self._lock:
                self._running = False

    def check_now(self):
        self.last_outcome = outcome = self._check()
        return outcome

    def _check(self):
        serving = self.current()
        loaded = serving["origin"]
        try:
            origin = self.source.current()
        except Exception as exc:   # noqa: BLE001 - S3 or the folder unreachable: try again next time
            log(f"WARNING could not read the data pointer ({type(exc).__name__}); keeping run {loaded.run_id}")
            return "unreachable"
        if origin.fingerprint == loaded.fingerprint:
            return "unchanged"
        if self.shared.refused(origin.fingerprint):
            return "refused before"
        problems = self.source.precheck(origin)
        if problems:
            return self._refuse(origin, "; ".join(problems), loaded)
        if not self.shared.take_slot(self.mode):
            return "waiting for another worker"
        if self.mode == "restart":
            log(f"new run {origin.run_id} published; restarting this worker to load it (pid {os.getpid()})")
            log("stopped taking new connections" if self.drain() else "not a gthread worker: restarting without draining")
            self.kill(os.getpid(), signal.SIGTERM)   # gunicorn: finish this worker's requests, then replace it
            return "restarting"
        try:
            try:
                new = build_checked(self.source, origin, self.build, serving["data"].get("datasets", {}))
            except SourceChanged:
                return "source changing"
            except Exception as exc:   # noqa: BLE001 - refused, reported by type
                return self._refuse(origin, _why(exc), loaded)
            self.install(new)
            del serving, new
            if self.after_swap:
                self.after_swap()
            release_memory()
            self.shared.save_last_good(origin)
        finally:
            self.shared.release_slot(pid=os.getpid())
        log(f"now serving run {origin.run_id} (was {loaded.run_id})")
        return "reloaded"

    def _refuse(self, origin, why, loaded):
        self.shared.refuse(origin.fingerprint)
        log(f"WARNING run {origin.run_id} refused ({why}); keeping run {loaded.run_id}")
        return "refused"
