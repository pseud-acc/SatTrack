"""tests/e2e/alone.py: a test that measures speed never runs beside another, and the others still run side by side."""
import subprocess
import sys
import time
from pathlib import Path

E2E = Path(__file__).resolve().parents[1] / "e2e"
# one worker's tests: each writes when it began and ended. "a" is a test that must be alone, "n" any other
WORKER = """import sys, time
sys.path.insert(0, sys.argv[1])
from alone import turn
folder, worker, kinds = sys.argv[2], int(sys.argv[3]), sys.argv[4]
for kind in kinds:
    with turn(folder, worker, 2, kind == "a"):
        began = time.time(); time.sleep(0.15); print(kind, began, time.time(), flush=True)
"""


def spans(folder, *kinds):
    began = [subprocess.Popen([sys.executable, "-c", WORKER, str(E2E), str(folder), str(n), k], stdout=subprocess.PIPE, text=True)
             for n, k in enumerate(kinds)]
    out = []
    for p in began:
        said, _ = p.communicate(timeout=60)
        assert p.returncode == 0
        out.append([(k, float(a), float(b)) for k, a, b in (line.split() for line in said.splitlines())])
    return out


def meet(x, y):
    return x[1] < y[2] and y[1] < x[2]


def test_a_measuring_test_never_runs_beside_another_and_the_rest_do(tmp_path):
    first, second = spans(tmp_path / "mixed", "nnannan", "nnnnann")
    assert [len(first), len(second)] == [7, 7]   # and none waits for ever, two alone at once included
    assert not [(x, y) for x in first for y in second if "a" in (x[0], y[0]) and meet(x, y)]
    first, second = spans(tmp_path / "plain", "nnnnnn", "nnnnnn")
    assert [1 for x in first for y in second if meet(x, y)]


def test_a_worker_that_dies_lets_go(tmp_path):
    hold = WORKER.replace("time.sleep(0.15); print(kind, began, time.time(), flush=True)", "print('held', flush=True); time.sleep(60)")
    p = subprocess.Popen([sys.executable, "-c", hold, str(E2E), str(tmp_path), "0", "a"], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "held"
    p.kill()
    p.wait()
    t = time.time()
    assert len(spans(tmp_path, "n")[0]) == 1 and time.time() - t < 20


def test_every_speed_limit_is_measured_alone():
    """The tests that hold a time limit, by the names their limits go by."""
    import re
    limits = r"assert[^\n]*(MAIN_MS_PER_FRAME|CEILING_MS|FILTER_MAIN_MS|\bms\"\) <)|failed_phases\(rows\)|busy = sum\("
    found = {}
    for f in E2E.glob("test_*.py"):
        for m in re.finditer(r"(?ms)^((?:@[^\n]*\n)*)def (test_\w+)\(.*?(?=^(?:@|def )|\Z)", f.read_text(encoding="utf-8")):
            if re.search(limits, m[0]):
                found[m[2]] = "@pytest.mark.alone" in m[1]
    assert len(found) == 5 and all(found.values()), found
