"""Unit tests: the checked two-line element parser and the derived-field formulas (D-087 backfill).

Expected values are Space-Track's own: the TLE lines and typed GP fields below are copied from one GP landing
(raw_spacetrack.gp, run of 27 Nov 2026 20:38 UTC), so the parser and the formulas are checked against what
Space-Track itself published for the same element set, not against this code.
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sattrack_ingest import tle_format as tle  # noqa: E402

# (TLE_LINE1, TLE_LINE2, GP fields as Space-Track published them)
ISS = (
    "1 25544U 98067A   26331.39543039  .00005227  00000-0  10075-3 0  9993",
    "2 25544  51.6311 212.4074 0007387  70.5574 289.6212 15.49633135597058",
    dict(NORAD_CAT_ID=25544, EPOCH="2026-11-27T09:29:25.185696", MEAN_MOTION=15.49633135, ECCENTRICITY=0.0007387,
         INCLINATION=51.6311, RA_OF_ASC_NODE=212.4074, ARG_OF_PERICENTER=70.5574, MEAN_ANOMALY=289.6212,
         BSTAR=0.00010075, MEAN_MOTION_DOT=0.00005227, MEAN_MOTION_DDOT=0.0, REV_AT_EPOCH=59705,
         PERIOD=92.925, SEMIMAJOR_AXIS=6795.935, APOAPSIS=422.821, PERIAPSIS=412.780),
)
GALAXY_11 = (   # geostationary; a four-digit revolution number
    "1 26038U 99071A   26331.60933238 -.00000047  00000-0  00000-0 0  9996",
    "2 26038   7.1588  68.6326 0006365 306.7062   6.3358  0.99020086 98629",
    dict(NORAD_CAT_ID=26038, EPOCH="2026-11-27T14:37:26.317632", MEAN_MOTION=0.99020086, MEAN_MOTION_DOT=-0.00000047,
         REV_AT_EPOCH=9862, PERIOD=1454.250, SEMIMAJOR_AXIS=42519.320, APOAPSIS=36168.250, PERIAPSIS=36114.120),
)
DELTA_1_RB = (   # highly elliptical (e = 0.71)
    "1 00862U 64047B   26331.19781674 -.00000001  00000-0  00000-0 0  9997",
    "2 00862  16.5453 287.8969 7108876 111.4382 334.0305  2.05098410261509",
    dict(NORAD_CAT_ID=862, EPOCH="2026-11-27T04:44:51.366336", ECCENTRICITY=0.7108876, REV_AT_EPOCH=26150,
         PERIOD=702.102, SEMIMAJOR_AXIS=26167.384, APOAPSIS=38391.319, PERIAPSIS=1187.179),
)
ECHO_1_DEB = (   # negative B*
    "1 00051U 60009C   26331.50352803 -.00000131  00000-0 -45140-3 0  9996",
    "2 00051  47.2140 263.9912 0110043 323.1687  36.1580 12.18386970951088",
    dict(NORAD_CAT_ID=51, EPOCH="2026-11-27T12:05:04.821792", BSTAR=-0.00045140, REV_AT_EPOCH=95108,
         PERIOD=118.189, SEMIMAJOR_AXIS=7977.712, APOAPSIS=1687.366, PERIAPSIS=1511.788),
)

# Space-Track prints the derived values to 3 decimals and holds the eccentricity to 8 digits (TLE text: 7), so the
# formula on TLE text can differ from its value by the rounding plus a = 26,000 km x 5e-8.
DERIVED_TOLERANCE = {"PERIOD": 0.002, "SEMIMAJOR_AXIS": 0.002, "APOAPSIS": 0.003, "PERIAPSIS": 0.003}


def _checksum(body: str) -> str:
    """Independent of the module: digits count their value, '-' counts 1, mod 10."""
    return str(sum(int(c) if c.isdigit() else (1 if c == "-" else 0) for c in body[:68]) % 10)


def _with_checksum(body68: str) -> bytes:
    assert len(body68) == 68
    return (body68 + _checksum(body68)).encode()


@pytest.mark.parametrize("case", [ISS, GALAXY_11, DELTA_1_RB, ECHO_1_DEB], ids=["iss", "geo", "heo", "neg_bstar"])
def test_parse_matches_space_tracks_own_fields(case):
    line1, line2, expected = case
    es, why = tle.parse_pair(line1.encode(), line2.encode())
    assert why is None
    for name, value in expected.items():
        got = getattr(es, name)
        if name == "EPOCH":
            assert got == datetime.fromisoformat(value)
        elif name in DERIVED_TOLERANCE:
            assert got == pytest.approx(value, abs=DERIVED_TOLERANCE[name]), name
        elif isinstance(value, int):
            assert got == value, name
        else:
            assert got == pytest.approx(value, rel=1e-12, abs=1e-15), name


def test_derived_formulas_on_space_tracks_elements():
    """The FAQ formulas on GP's own MEAN_MOTION and ECCENTRICITY give GP's printed values (to its 3 decimals)."""
    period, a, apo, peri = tle.derived_fields(15.49633135, 0.00073872)
    assert (round(period, 3), round(a, 3), round(apo, 3), round(peri, 3)) == (92.925, 6795.935, 422.821, 412.780)
    period, a, apo, peri = tle.derived_fields(2.05098410, 0.71088763)
    assert (round(period, 3), round(a, 3), round(apo, 3), round(peri, 3)) == (702.102, 26167.384, 38391.319, 1187.179)


def test_constants_are_space_tracks():
    assert tle.MU_EARTH_KM3_S2 == 398600.4418
    assert tle.EARTH_RADIUS_KM == 6378.135


def test_checksum_rule():
    line1 = ISS[0].encode()
    assert tle.checksum_ok(line1)
    broken = line1[:20] + b"9" + line1[21:]          # one digit changed, checksum left alone
    assert not tle.checksum_ok(broken)
    es, why = tle.parse_pair(broken, ISS[1].encode())
    assert es is None and why == tle.R_CHECKSUM


def test_minus_sign_counts_one():
    body = "1 00051U 60009C   26331.50352803 -.00000131  00000-0 -45140-3 0  999"
    assert tle.checksum_ok(_with_checksum(body))
    assert _checksum(body) == "6"                     # as Space-Track published it (ECHO_1_DEB line 1)


def test_alpha5_catalogue_number():
    l1 = _with_checksum("1 A0001U 98067A   26331.39543039  .00005227  00000-0  10075-3 0  999")
    l2 = _with_checksum("2 A0001  51.6311 212.4074 0007387  70.5574 289.6212 15.4963313559705")
    es, why = tle.parse_pair(l1, l2)
    assert why is None and es.NORAD_CAT_ID == 100001
    l1 = _with_checksum("1 Z9999U 98067A   26331.39543039  .00005227  00000-0  10075-3 0  999")
    l2 = _with_checksum("2 Z9999  51.6311 212.4074 0007387  70.5574 289.6212 15.4963313559705")
    assert tle.parse_pair(l1, l2)[0].NORAD_CAT_ID == 339999


@pytest.mark.parametrize("field,year", [(b"57001.00000000", 1957), (b"99365.50000000", 1999), (b"00001.00000000", 2000),
                                        (b"56001.00000000", 2056)])
def test_epoch_year_pivot(field, year):
    assert tle.epoch_from_tle(field).year == year


def test_epoch_day_fraction():
    assert tle.epoch_from_tle(b"04001.50000000") == datetime(2004, 1, 1, 12)
    assert tle.epoch_from_tle(b"04366.00000000") == datetime(2004, 12, 31)    # 2004 is a leap year


@pytest.mark.parametrize("text,value", [(b" 10075-3", 0.10075e-3), (b"-45140-3", -0.45140e-3), (b" 00000-0", 0.0),
                                        (b"+10000-3", 0.1e-3), (b" 12345+1", 1.2345)])
def test_implied_decimal(text, value):
    assert tle.implied_decimal(text) == pytest.approx(value, rel=1e-12, abs=0)


def test_archive_line1_backslash_is_stripped():
    raw = ISS[0].encode() + b"\\\n"
    assert tle.clean_line(raw) == ISS[0].encode()


def test_the_padded_layout_is_kept_flagged_without_its_revolution_number():
    """tle2004_1of8, 2001 epochs: the padded layout (68 characters, no checksum). Kept by default, flagged, with
    REV_AT_EPOCH None; rejected by reason when the run asks for it."""
    l1 = b"1 20550U 90029B   01124.88532790 -.00000001 +00000-0 +10000-3 0 0557"
    l2 = b"2 20550 073.9754 266.6979 0008388 018.0565 342.0784 12.4907780650529"
    es, why = tle.parse_pair(l1, l2)
    assert why is None and es.without_checksum is True and es.REV_AT_EPOCH is None
    assert (es.NORAD_CAT_ID, es.INCLINATION, es.MEAN_MOTION, es.BSTAR) == (20550, 73.9754, 12.49077806,
                                                                         pytest.approx(0.1e-3))
    assert es.EPOCH.date().isoformat() == "2001-05-04"
    assert tle.parse_pair(l1, l2, accept_padded=False) == (None, tle.R_PADDED_REJECTED)


def test_checked_sets_are_not_flagged():
    es, _ = tle.parse_pair(ISS[0].encode(), ISS[1].encode())
    assert es.without_checksum is False and es.REV_AT_EPOCH == 59705


def test_other_68_character_lines_are_rejected():
    """Only the exact padded shape is accepted without a checksum. Real archive lines that miss it are rejected:"""
    # a standard set with its checksums cut off (spaces, no signs: not the padded shape)
    assert tle.parse_pair(ISS[0][:68].encode(), ISS[1][:68].encode()) == (None, tle.R_NO_CHECKSUM)
    # tle2020, analyst object: signed line 1 but a space-padded line 2 (a standard line 2 without its checksum)
    assert tle.parse_pair(b"1 81014U          20001.13070038 +.00020762 +00000+0 +18976-2 0    1",
                          b"2 81014  51.3103 274.3759 2809499 194.9834 154.7247  9.6410767721325") == (
        None, tle.R_NO_CHECKSUM)
    # tle2004_1of8: an international designator one digit short ("0133B")
    assert tle.parse_pair(b"1 26881U 0133B    01230.96042280 +.00337260 -63800-5 +40944-3 0 0006",
                          b"2 26881 051.6311 212.4074 0007387 070.5574 289.6212 15.4963313559705") == (
        None, tle.R_NO_CHECKSUM)
    # one checked line and one padded line
    assert tle.parse_pair(ISS[0].encode(),
                          b"2 25544 051.6311 212.4074 0007387 070.5574 289.6212 15.4963313559705") == (
        None, tle.R_NO_CHECKSUM)


# Real pairs from tle2016.txt.zip: the same object and epoch in both of the archive's layouts. The second layout pads
# every field with zeros, prints '+' signs, fills columns 65-68 with a zero-padded element number ("0001") and has no
# column 69. Checking its last digit as if it were a checksum of columns 1-67 matches about 1 time in 10 (chance), so
# the column is missing, not shifted (D-087, Evidence).
TWIN_CHECKED = (b"1 35800U 97051SJ  16157.85186778  .00007735  00000-0  87860-3 0  9521",
                b"2 35800  86.2681   7.2084 0029572 176.0154 184.1312 14.85842042376531")
TWIN_UNCHECKED = (b"1 35800U 97051SJ  16157.85186778 +.00007735 +00000-0 +87860-3 0 0001",
                  b"2 35800 086.2681 007.2084 0029572 176.0154 184.1312 14.8584204237634")


def test_the_zero_padded_layout_is_read_at_the_same_columns():
    """Not a parsing fault: the padded twin gives the checked set's elements. Only the revolution number differs
    (37634 against 37653), so it is not kept on padded sets."""
    checked, why = tle.parse_pair(*TWIN_CHECKED)
    assert why is None
    unchecked, why = tle.parse_pair(*TWIN_UNCHECKED)
    assert why is None and unchecked.without_checksum
    same = ("NORAD_CAT_ID", "EPOCH", "MEAN_MOTION", "ECCENTRICITY", "INCLINATION", "RA_OF_ASC_NODE",
            "ARG_OF_PERICENTER", "MEAN_ANOMALY", "BSTAR", "MEAN_MOTION_DOT", "MEAN_MOTION_DDOT")
    assert {k: getattr(unchecked, k) for k in same} == {k: getattr(checked, k) for k in same}
    assert (checked.REV_AT_EPOCH, unchecked.REV_AT_EPOCH) == (37653, None)
    raw, _ = tle.parse_pair(*TWIN_UNCHECKED, ignore_checksum=True)        # what the line says, for the record
    assert raw.REV_AT_EPOCH == 37634


def test_analyst_objects_in_the_padded_layout():
    """tle2019: objects numbered 80000-89999 with no international designator, in the padded layout."""
    l1 = b"1 81036U          19001.36102668 +.00001656 +00000-0 +32623-2 0 0171"
    l2 = b"2 81036 066.0762 016.2181 2726957 054.2135 328.2724 09.1196989641657"
    es, _ = tle.parse_pair(l1, l2)
    assert (es.NORAD_CAT_ID, es.MEAN_MOTION, es.REV_AT_EPOCH, es.ECCENTRICITY, es.without_checksum) == (
        81036, 9.11969896, None, 0.2726957, True)


def test_rejections_by_reason():
    l1, l2 = ISS[0].encode(), ISS[1].encode()
    assert tle.parse_pair(l1[:60], l2)[1] == tle.R_LENGTH
    assert tle.parse_pair(l1 + b"12", l2)[1] == tle.R_TOO_LONG
    assert tle.parse_pair(l2, l1)[1] == tle.R_LINE_NO
    other = _with_checksum("2 25545  51.6311 212.4074 0007387  70.5574 289.6212 15.4963313559705")
    assert tle.parse_pair(l1, other)[1] == tle.R_CATNUM_MISMATCH
    bad_field = _with_checksum("2 25544  51.6311 212.4074 00073x7  70.5574 289.6212 15.4963313559705")
    assert tle.parse_pair(l1, bad_field)[1] == tle.R_FIELD
    zero_n = _with_checksum("2 25544  51.6311 212.4074 0007387  70.5574 289.6212  0.0000000059705")
    assert tle.parse_pair(l1, zero_n)[1] == tle.R_MEAN_MOTION


def test_iter_pairs_reports_orphans():
    l1, l2 = ISS[0].encode() + b"\\\n", ISS[1].encode() + b"\n"
    lines = [l1, l1, l2, l2, b"\n", b"garbage\n", l1]
    out = [(n, a is None, b if a is None else None) for n, a, b in tle.iter_pairs(lines)]
    assert out == [(1, True, tle.R_ORPHAN_LINE1), (2, False, None), (4, True, tle.R_ORPHAN_LINE2),
                   (6, True, tle.R_LINE_NO), (7, True, tle.R_ORPHAN_LINE1)]
