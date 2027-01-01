"""Tests that measure speed run alone. The browser tests run two at a time (pytest-xdist), and a test drawing a globe
beside a measurement slows it down: a frame budget failed at 5.2 ms against 5 on 31 Dec 2026 with nothing changed.

A test marked `@pytest.mark.alone` starts once the other workers' tests have ended, and they wait until it is done. Every
other test holds its own worker's lock while it runs; an alone test holds every worker's. The gate is what stops a new
test starting while one is waiting to be alone. The locks are the operating system's, so a worker that dies lets go."""
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path


def _try(f):
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


@contextmanager
def _lock(path):
    with open(path, "a+b") as f:   # closing the file lets go of the lock
        while not _try(f):
            time.sleep(0.02)
        yield


@contextmanager
def turn(folder, worker, workers, alone):
    """Hold this worker's turn: with the others, or alone."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    held = []
    gate = _lock(folder / "gate")
    gate.__enter__()
    try:
        for n in range(workers) if alone else [worker]:
            lock = _lock(folder / f"worker-{n}")
            lock.__enter__()
            held.append(lock)
        if not alone:
            gate.__exit__(None, None, None)
            gate = None
        yield
    finally:
        for lock in ([gate] if gate else []) + held:
            lock.__exit__(None, None, None)


def turn_for(item):
    """The turn of a pytest item, or None when the tests run one at a time."""
    name, count = os.environ.get("PYTEST_XDIST_WORKER"), int(os.environ.get("PYTEST_XDIST_WORKER_COUNT", 1))
    if not name or count < 2:
        return None
    folder = Path(tempfile.gettempdir()) / f"sattrack-e2e-{os.environ['PYTEST_XDIST_TESTRUNUID']}"
    return turn(folder, int(name.removeprefix("gw")), count, item.get_closest_marker("alone") is not None)


def until(page, met, timeout_s=15):
    """Give what should have happened by now more time on a busy machine; the caller's assert then says whether it did."""
    for _ in range(timeout_s * 10):
        if met():
            return
        page.wait_for_timeout(100)
