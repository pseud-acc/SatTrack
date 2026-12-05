"""The run schedule and everything timed around it (D-078): one run every 6 hours.

The schedule is one line of the scheduler template, but seven other numbers have to fit it: the run gate, the
dispatch alarm, the report's age limit, each source's "skip while the landed copy is younger than" guard and each
source's freshness limit. They live in five files and in AWS, so nothing but these tests would notice one of them
left on the daily schedule's value (the 12-hour gate would have skipped three runs in four).

No network and no AWS. The template, the report script and the state script are read from the repo; the template
is read as text because its CloudFormation tags (!Ref, !Sub) are not plain YAML. What a publisher allows is written
out here from its own documentation as recorded in the decision records, never taken from the code under test:
  * Space-Track: GP at most once an hour, TIP at most once an hour, boxscore once a day, off :00 and :30
    (CLAUDE.md; D-076 quoting https://www.space-track.org/documentation).
  * CelesTrak groups: at most once a day, and nothing for 20 hours after a refusal (D-039).
"""
from __future__ import annotations

import importlib.util
import re
import sys
import types
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "pipeline" / "ingestion"))
try:   # the test environment (the `bouncer` group) has no requests; nothing here sends one
    import requests  # noqa: F401
except ImportError:
    sys.modules["requests"] = types.SimpleNamespace(Session=None, RequestException=OSError)
from sattrack_ingest import config, extractors  # noqa: E402

TEMPLATE = (ROOT / "infra" / "aws" / "sattrack-scheduler.yaml").read_text(encoding="utf-8")
SOURCES = ROOT / "pipeline" / "transform" / "models" / "staging"

RUN_HOURS_UTC = [3, 9, 15, 21]      # D-078
RUN_MINUTE = 17
INTERVAL_H = 6
DISPATCH_RETRY_H = 1                # the rule's MaximumEventAgeInSeconds: a dispatch can arrive this late
SPACETRACK_HOURLY_CLASS_MIN = 60    # minutes between two GP queries, and between two TIP queries


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


state = _load(ROOT / "infra" / "state" / "sattrack_state.py", "sattrack_state_for_cadence")
report = _load(ROOT / ".github" / "scripts" / "pipeline_report.py", "pipeline_report_for_cadence")


def _template_number(key: str, after: str) -> int:
    """The integer value of `key:` in the template resource that starts at the line `after`."""
    block = TEMPLATE.split(after, 1)[1]
    return int(re.search(rf"^\s+{key}: (\d+)\s*$", block, re.M).group(1))


def _fetches_per_day(guard_minutes: float, days: int = 14, late=()):
    """Runs at the scheduled times for `days`; a source is fetched when its landed copy is at least
    `guard_minutes` old, and lands at the start of the run that fetched it. `late`: {run number: minutes late}.
    Returns the number of fetches on each whole day after the first."""
    late = dict(late)
    last, per_day = None, [0] * days
    for n in range(days * len(RUN_HOURS_UTC)):
        day, slot = divmod(n, len(RUN_HOURS_UTC))
        start = day * 1440 + RUN_HOURS_UTC[slot] * 60 + RUN_MINUTE + late.get(n, 0)
        if last is None or start - last >= guard_minutes:
            last = start
            per_day[day] += 1
    return per_day[1:]


# ---- the schedule ----------------------------------------------------------------------------------------------

def test_the_rule_runs_every_six_hours_off_the_hour_and_half_hour():
    cron = re.search(r"^\s+Default: cron\((.+)\)\s*$", TEMPLATE, re.M).group(1).split()
    minute, hours, day_of_month, month, day_of_week, year = cron
    assert (day_of_month, month, day_of_week, year) == ("*", "*", "?", "*")      # every day
    assert int(minute) == RUN_MINUTE and int(minute) not in (0, 30)              # Space-Track: off :00 and :30
    assert [int(h) for h in hours.split(",")] == RUN_HOURS_UTC
    gaps = {(b - a) % 24 for a, b in zip(RUN_HOURS_UTC, RUN_HOURS_UTC[1:] + RUN_HOURS_UTC[:1])}
    assert gaps == {INTERVAL_H}                                                  # evenly spaced, midnight included
    assert 3 in RUN_HOURS_UTC                # the daily run's time is kept as one of the four


def test_the_rule_and_its_metrics_keep_their_name():
    """Renaming the rule (or its logical ID) makes CloudFormation replace it and starts new metrics (D-078)."""
    assert "\n  DailyDispatchRule:\n" in TEMPLATE.replace("\r\n", "\n")
    assert "Name: sattrack-daily-dispatch" in TEMPLATE
    assert TEMPLATE.count("Value: !Ref DailyDispatchRule") == 3     # both alarms' RuleName and the output


def test_a_dispatch_is_retried_for_at_most_an_hour():
    assert _template_number("MaximumEventAgeInSeconds", "  DailyDispatchRule:") == DISPATCH_RETRY_H * 3600


def test_the_missing_dispatch_alarm_fits_the_schedule():
    """Hourly periods. Fewer than 6 would alarm between two good dispatches; 12 or more would let a missed
    dispatch pass unnoticed until the one after it was missed too. 8 = one interval plus 2 hours, the slack the
    daily schedule had (26 for 24)."""
    period = _template_number("Period", "  DispatchMissingAlarm:")
    periods = _template_number("EvaluationPeriods", "  DispatchMissingAlarm:")
    assert period == 3600 and periods == _template_number("DatapointsToAlarm", "  DispatchMissingAlarm:")
    assert periods == INTERVAL_H + 2
    assert INTERVAL_H + DISPATCH_RETRY_H <= periods < 2 * INTERVAL_H
    assert f"AlarmName: sattrack-no-successful-dispatch-{periods}h" in TEMPLATE
    assert f"in the last {periods} hours" in TEMPLATE


# ---- the gate and the report -----------------------------------------------------------------------------------

def test_the_gate_lets_every_scheduled_run_through_and_stops_a_second_one():
    gate = state.MIN_HOURS_BETWEEN_RUNS
    # a run goes live a few minutes after its dispatch; the next dispatch is 6 hours after this one's. Worst case
    # for the gate: this dispatch arrived an hour late and the run took an hour instead of 5 minutes.
    assert gate <= INTERVAL_H - DISPATCH_RETRY_H - 1
    # never under Space-Track's hour between two GP (or TIP) queries, with room: the extractors' own guards are
    # the first line (below), the gate the second
    assert gate * 60 >= 2 * SPACETRACK_HOURLY_CLASS_MIN
    assert gate == INTERVAL_H / 2


def test_the_report_names_the_same_gate():
    assert report.GATE_HOURS == state.MIN_HOURS_BETWEEN_RUNS


def test_the_report_alerts_on_positions_older_than_one_run_plus_slack():
    assert INTERVAL_H + DISPATCH_RETRY_H <= report.MAX_POSITIONS_AGE_H < 2 * INTERVAL_H
    assert report.MAX_DETAILS_AGE_D == 14      # the owner's rule for GCAT details; not tied to the schedule


# ---- what each source is asked, at four runs a day -------------------------------------------------------------

def test_spacetrack_gp_and_tip_are_asked_once_a_run_and_never_twice_in_an_hour():
    for guard in (extractors.MAX_AGE_MINUTES["raw_spacetrack.gp"], extractors.TIP_MIN_MINUTES):
        assert 55 <= guard < INTERVAL_H * 60
        assert set(_fetches_per_day(guard)) == {len(RUN_HOURS_UTC)}
    # the hourly limit is kept by the schedule and the gate together: two runs are never closer than the gate
    assert state.MIN_HOURS_BETWEEN_RUNS * 60 >= SPACETRACK_HOURLY_CLASS_MIN


def test_the_tip_look_back_covers_many_missed_runs():
    """D-076: one query for the messages of the last 10 days, new IDs appended. At four runs a day a message is
    offered to 40 runs before it leaves the look-back."""
    assert extractors.TIP_LOOKBACK_DAYS == 10
    assert f"now-{extractors.TIP_LOOKBACK_DAYS}/" in extractors.TIP_QUERY
    assert extractors.TIP_LOOKBACK_DAYS * 24 / INTERVAL_H == 40


@pytest.mark.parametrize("source, guard_minutes", [
    ("Space-Track boxscore", extractors.MAX_AGE_MINUTES["raw_spacetrack.boxscore"]),
    ("GCAT", extractors.MAX_AGE_MINUTES["raw_jsr"]),
    ("CelesTrak groups", config.CELESTRAK_MIN_HOURS * 60),
], ids=["boxscore", "gcat", "celestrak"])
def test_once_a_day_sources_are_fetched_once_a_day(source, guard_minutes):
    """Each is downloaded by one run a day and skipped by the other three, whether runs start on time or a few
    minutes either way. A guard of exactly 6 hours (GCAT's, before D-078) is the one value that can't promise
    that: seconds decide."""
    assert INTERVAL_H * 3 * 60 < guard_minutes < INTERVAL_H * 4 * 60, source     # between 18 and 24 hours
    assert set(_fetches_per_day(guard_minutes)) == {1}
    for late in ({5: 40}, {4: 55, 9: 30}, {n: (n * 7) % 11 for n in range(56)}):   # late dispatches, jitter
        assert set(_fetches_per_day(guard_minutes, late=late)) == {1}, (source, late)


def test_boxscore_is_never_asked_twice_in_a_day():
    assert extractors.MAX_AGE_MINUTES["raw_spacetrack.boxscore"] >= 23 * 60


def test_a_celestrak_refusal_is_not_repeated_by_the_next_three_runs():
    """D-039: nothing for 20 hours after a refusal; the runs 6, 12 and 18 hours later stay away."""
    assert config.CELESTRAK_REFUSAL_COOLDOWN_HOURS > INTERVAL_H * 3


# ---- freshness limits: no warning on a healthy run -------------------------------------------------------------

def _hours(warn_after: dict) -> float:
    return warn_after["count"] * {"hour": 1, "day": 24}[warn_after["period"]]


def _freshness(source_file: str):
    """{table: warn-after hours} for a sources file: the table's own limit, else the source's."""
    source = yaml.safe_load((SOURCES / source_file).read_text(encoding="utf-8"))["sources"][0]
    default = source["config"]["freshness"]["warn_after"]
    return {t["name"]: _hours((t.get("config", {}).get("freshness") or {}).get("warn_after") or default)
            for t in source["tables"]}


def test_spacetrack_freshness_limits_follow_how_often_each_table_is_fetched():
    limits = _freshness("spacetrack/_spacetrack__sources.yml")
    assert set(limits) == {"gp", "boxscore", "tip"}
    # gp: every run. Warn once a run has gone by without new element sets, not before.
    assert INTERVAL_H + DISPATCH_RETRY_H <= limits["gp"] < 2 * INTERVAL_H
    # boxscore: skipped until its copy is 23 hours old, so a limit under that warns on good runs (it did at 12)
    assert limits["boxscore"] > extractors.MAX_AGE_MINUTES["raw_spacetrack.boxscore"] / 60 + INTERVAL_H
    # tip: only moves when a new message arrives (D-076)
    assert limits["tip"] == 72


def test_celestrak_freshness_warns_after_three_days():
    """D-008, D-039: only a refusal lasting 3 days is worth an email; far above the 20-hour fetch guard."""
    assert set(_freshness("celestrak/_celestrak__sources.yml").values()) == {72}


def test_gcat_freshness_is_measured_from_gcats_own_update_time():
    """So fetching it once a day instead of every run can't make it look stale: the limit is the owner's 14 days
    against the '# Updated' line of the files, not against when they were downloaded."""
    source = yaml.safe_load((SOURCES / "jsr" / "_jsr__sources.yml").read_text(encoding="utf-8"))["sources"][0]
    assert "_source_updated_at" in source["config"]["loaded_at_field"]
    assert _hours(source["config"]["freshness"]["warn_after"]) == 14 * 24
