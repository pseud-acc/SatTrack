"""Checked parser for two-line element (TLE) text, as in Space-Track's yearly gp_history zip files.

Column positions follow the published two-line element format (Space-Track documentation, "Basic Description of
the Two Line Element (TLE) Format"; https://www.space-track.org/documentation). Rules quoted from that page
(FAQ and glossary, read 13 Dec 2026):

- Checksum: "add the values of the numbers in the first 68 characters on each line", "ignoring all letters,
  spaces, periods, and plus signs", "assign a value of 1 to all minus signs"; "The checksum is the last digit of
  that sum ... appended in the 69th character position."
- Epoch year: "Add 1900 for years >= 57, and 2000 for all others."
- Alpha-5: "replaces the first character of an object number over 99,999 with a letter"; "A is 10, B is 11 ...";
  "the 'I' and 'O' characters are not used".

Derived fields use Space-Track's FAQ ("Why did you add period, apogee, perigee, and semi-major axis ... and how do
you calculate them?"): period = 1440/n; a = (mu/(n*2*pi/(24*3600))^2)^(1/3) with mu = 398600.4418;
apogee = (a * (1 + e)) - 6378.135; perigee = (a * (1 - e)) - 6378.135.

Two layouts are read (D-087, "Lines without a checksum column"): the standard one, 69 characters a line with the
checksum in column 69, and the archive's padded layout, recognised only by its exact shape (PADDED_LINE1/2): 68
characters, explicit signs on line 1's three derivative fields, zero-padded angles and mean motion on line 2, and no
column 69. Space-Track's FAQ ("Do all ELSETs have checksums?", read 13 Dec 2026): "Space-Track.org has updated its code
to include checksums for all current and historical ELSETs", over "8 Million ELSETs that did not previously include
one". A padded set cannot be checksummed, so it is marked (ElementSet.without_checksum) and its revolution number,
which disagrees with the checked twin on 80% of shared keys, is not kept (None). Any other 68-character line is
rejected.

The parser never raises on bad input: it returns a reason, so a run can count rejected lines by reason.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

# Space-Track FAQ constants (see module docstring).
MU_EARTH_KM3_S2 = 398600.4418
EARTH_RADIUS_KM = 6378.135
MINUTES_PER_DAY = 1440.0
SECONDS_PER_DAY = 24 * 3600

_ALPHA5 = {ch: 10 + i for i, ch in enumerate("ABCDEFGHJKLMNPQRSTUVWXYZ")}  # no I, no O

# bytes.translate table for the checksum: digits keep their value, '-' counts 1, everything else 0.
_CHECKSUM_TABLE = bytes(
    (c - 48) if 48 <= c <= 57 else (1 if c == 45 else 0) for c in range(256)
)

# Rejection reasons (stable strings: they appear in the run summary).
R_LENGTH = "line_too_short"
R_TOO_LONG = "line_too_long"
R_NO_CHECKSUM = "no_checksum_not_padded_layout"   # 68 characters, but not the padded layout
R_PADDED_REJECTED = "padded_layout_rejected"       # the padded layout, when the run is told to reject it
R_LINE_NO = "wrong_line_number"
R_CHECKSUM = "checksum_mismatch"
R_CATNUM_MISMATCH = "catalogue_number_differs_between_lines"
R_FIELD = "unparseable_field"
R_MEAN_MOTION = "mean_motion_not_positive"
R_ORPHAN_LINE1 = "line1_without_line2"
R_ORPHAN_LINE2 = "line2_without_line1"


# The padded layout, column for column (measured on tle2004_1of8, tle2004_3of8, tle2019, tle2020: 98% to 99.97% of
# their 68-character sets match; the rest are rejected). Catalogue number right-aligned (spaces or zeros) or Alpha-5.
_CAT = rb"(?:[0-9 ]{4}[0-9]|[A-HJ-NP-Z][0-9]{4})"
PADDED_LINE1 = re.compile(
    rb"^1 " + _CAT + rb"[UCS] (?:[0-9]{5}[A-Z ]{3}| {8}) [0-9]{5}\.[0-9]{8} [+-]\.[0-9]{8} [+-][0-9]{5}[+-][0-9] "
    rb"[+-][0-9]{5}[+-][0-9] [0-9] [0-9 ]{3}[0-9]$")
PADDED_LINE2 = re.compile(
    rb"^2 " + _CAT + rb" [0-9]{3}\.[0-9]{4} [0-9]{3}\.[0-9]{4} [0-9]{7} [0-9]{3}\.[0-9]{4} [0-9]{3}\.[0-9]{4} "
    rb"[0-9]{2}\.[0-9]{8}[0-9 ]{4}[0-9]$")


def is_padded_pair(line1: bytes, line2: bytes) -> bool:
    return bool(PADDED_LINE1.match(line1) and PADDED_LINE2.match(line2))


def checksum_ok(line: bytes) -> bool:
    """True if character 69 equals the modulo-10 checksum of characters 1-68."""
    if len(line) < 69 or not (48 <= line[68] <= 57):
        return False
    return sum(line[:68].translate(_CHECKSUM_TABLE)) % 10 == line[68] - 48


def catalogue_number(field: bytes) -> int:
    """Columns 3-7: five digits, or Alpha-5 (a letter then four digits)."""
    text = field.decode("ascii")
    if text[0].isalpha():
        return _ALPHA5[text[0]] * 10000 + int(text[1:])
    return int(text)


def implied_decimal(field: bytes) -> float:
    """TLE 'assumed decimal point' notation, e.g. ' 10075-3' = 0.10075e-3, '-11606-4' = -0.11606e-4."""
    text = field.decode("ascii").strip()
    if not text:
        raise ValueError("empty field")
    sign = -1.0 if text[0] == "-" else 1.0
    if text[0] in "+-":
        text = text[1:]
    mantissa, exp_sign, exponent = text[:-2], text[-2], text[-1]
    if exp_sign not in "+-" or not exponent.isdigit() or not mantissa.strip().isdigit():
        raise ValueError(f"bad implied-decimal field {field!r}")
    return sign * float("0." + mantissa.strip()) * 10.0 ** (int(exponent) * (-1 if exp_sign == "-" else 1))


def epoch_from_tle(field: bytes) -> datetime:
    """Columns 19-32 of line 1: two-digit year and day of year with fraction, to a naive UTC datetime (microseconds,
    rounded half up)."""
    text = field.decode("ascii")
    yy = int(text[0:2])
    year = 1900 + yy if yy >= 57 else 2000 + yy
    day_text = text[2:].strip()
    whole, _, frac = day_text.partition(".")
    day = int(whole)
    if not 1 <= day <= 366:
        raise ValueError(f"day of year out of range {day}")
    frac_digits = len(frac)
    frac_int = int(frac) if frac else 0
    # microseconds = frac * 86400e6, in exact integer arithmetic, rounded half up.
    numer = frac_int * SECONDS_PER_DAY * 1_000_000
    denom = 10**frac_digits
    micro = (2 * numer + denom) // (2 * denom)
    return datetime(year, 1, 1) + timedelta(days=day - 1, microseconds=micro)


def derived_fields(mean_motion: float, eccentricity: float) -> tuple[float, float, float, float]:
    """(PERIOD min, SEMIMAJOR_AXIS km, APOAPSIS km, PERIAPSIS km) by Space-Track's FAQ formulas."""
    period = MINUTES_PER_DAY / mean_motion
    a = (MU_EARTH_KM3_S2 / (mean_motion * 2 * math.pi / SECONDS_PER_DAY) ** 2) ** (1.0 / 3.0)
    return period, a, a * (1 + eccentricity) - EARTH_RADIUS_KM, a * (1 - eccentricity) - EARTH_RADIUS_KM


@dataclass(frozen=True)
class ElementSet:
    """The 16 fields D-087 keeps that TLE text carries, under Space-Track's GP field names (GP_ID and CREATION_DATE
    are not in TLE text)."""

    NORAD_CAT_ID: int
    EPOCH: datetime
    MEAN_MOTION: float
    ECCENTRICITY: float
    INCLINATION: float
    RA_OF_ASC_NODE: float
    ARG_OF_PERICENTER: float
    MEAN_ANOMALY: float
    BSTAR: float
    MEAN_MOTION_DOT: float
    MEAN_MOTION_DDOT: float
    REV_AT_EPOCH: int | None
    PERIOD: float
    SEMIMAJOR_AXIS: float
    APOAPSIS: float
    PERIAPSIS: float
    without_checksum: bool = False      # the padded layout: no checksum; REV_AT_EPOCH is then None


def clean_line(raw: bytes) -> bytes:
    """Strip the line ending, trailing spaces and the trailing backslash the archive puts after line 1."""
    line = raw.rstrip(b"\r\n").rstrip()
    if line.endswith(b"\\"):
        line = line[:-1].rstrip()
    return line


def parse_pair(line1: bytes, line2: bytes, *, accept_padded: bool = True,
               ignore_checksum: bool = False) -> tuple[ElementSet | None, str | None]:
    """Parse one element set from two cleaned lines. Returns (element set, None) or (None, reason).

    Standard sets need both checksums. A pair in the padded layout (both lines, exact shape) is accepted without one,
    marked without_checksum, its REV_AT_EPOCH None; with accept_padded False it is rejected as padded_layout_rejected.
    Any other 68-character line is rejected as no_checksum_not_padded_layout. ignore_checksum (diagnostics only) reads
    any 68- or 69-character pair's fields without checking the checksum or the padded shape."""
    padded = False
    if not ignore_checksum and len(line1) == 68 and len(line2) == 68 and is_padded_pair(line1, line2):
        if not accept_padded:
            return None, R_PADDED_REJECTED
        padded = True
    for line, number in ((line1, 49), (line2, 50)):
        if len(line) < 68:
            return None, R_LENGTH
        if len(line) > 69:
            return None, R_TOO_LONG
        if line[0] != number or line[1] != 32:
            return None, R_LINE_NO
        if padded or ignore_checksum:
            continue
        if len(line) == 68:
            return None, R_NO_CHECKSUM
        if not checksum_ok(line):
            return None, R_CHECKSUM
    try:
        catnum = catalogue_number(line1[2:7])
        if catalogue_number(line2[2:7]) != catnum:
            return None, R_CATNUM_MISMATCH
        epoch = epoch_from_tle(line1[18:32])
        mean_motion_dot = float(line1[33:43].decode("ascii").replace(" ", ""))
        mean_motion_ddot = implied_decimal(line1[44:52])
        bstar = implied_decimal(line1[53:61])
        inclination = float(line2[8:16])
        raan = float(line2[17:25])
        eccentricity = float("0." + line2[26:33].decode("ascii").strip())
        argp = float(line2[34:42])
        mean_anomaly = float(line2[43:51])
        mean_motion = float(line2[52:63])
        rev_text = line2[63:68].decode("ascii").strip()
        rev = None if padded else (int(rev_text) if rev_text else 0)
    except (ValueError, KeyError, UnicodeDecodeError, IndexError):
        return None, R_FIELD
    if not mean_motion > 0:
        return None, R_MEAN_MOTION
    period, a, apo, peri = derived_fields(mean_motion, eccentricity)
    return (
        ElementSet(
            NORAD_CAT_ID=catnum,
            EPOCH=epoch,
            MEAN_MOTION=mean_motion,
            ECCENTRICITY=eccentricity,
            INCLINATION=inclination,
            RA_OF_ASC_NODE=raan,
            ARG_OF_PERICENTER=argp,
            MEAN_ANOMALY=mean_anomaly,
            BSTAR=bstar,
            MEAN_MOTION_DOT=mean_motion_dot,
            MEAN_MOTION_DDOT=mean_motion_ddot,
            REV_AT_EPOCH=rev,
            PERIOD=period,
            SEMIMAJOR_AXIS=a,
            APOAPSIS=apo,
            PERIAPSIS=peri,
            without_checksum=padded,
        ),
        None,
    )


def iter_pairs(lines):
    """Pair a stream of raw lines into (line_number_of_line1, line1, line2) or (line_number, None, reason).

    A line 1 must be followed by a line 2; anything else is reported as an orphan, and pairing restarts at the next
    line 1. Blank lines are skipped.
    """
    pending: tuple[int, bytes] | None = None
    for n, raw in enumerate(lines, start=1):
        line = clean_line(raw)
        if not line:
            continue
        if line[:1] == b"1":
            if pending is not None:
                yield pending[0], None, R_ORPHAN_LINE1
            pending = (n, line)
        elif line[:1] == b"2":
            if pending is None:
                yield n, None, R_ORPHAN_LINE2
            else:
                yield pending[0], pending[1], line
                pending = None
        else:
            if pending is not None:
                yield pending[0], None, R_ORPHAN_LINE1
                pending = None
            yield n, None, R_LINE_NO
    if pending is not None:
        yield pending[0], None, R_ORPHAN_LINE1
