"""The design foundation (D-044, roadmap 3.12): the committed Bootstrap 5.3.8 and IBM Plex Sans files are the pinned
upstream ones, no page loads a stylesheet, font or icon set from a third party, the old Bootstrap 4 files are gone,
assets/ loads in the intended order, and the token colours meet WCAG contrast. Expected values come from the upstream
packages (npm bootstrap 5.3.8; @fontsource-variable/ibm-plex-sans 5.3.1, its npm shasum checked on download, 13 Dec
2026, the look refresh's font) and the WCAG
2.x relative-luminance formula, not from the app."""
import hashlib
import re

import pytest

from _support import REPO_ROOT

ASSETS = REPO_ROOT / "assets"
TOKENS = ASSETS / "03_tokens.css"

# SHA-256 of the files as published on npm (unchanged copies)
PINNED = {
    "assets/01_bootstrap-5.3.8.min.css": "d85327d99c7a3ee1f9b5d0500d1370acea3ad2db39c163c2f51f232baedbdede",
    "assets/fonts/ibm-plex-sans-latin-wght-normal.woff2":
        "e2291e842cf5af167122a22881a740c7f2dda7716f1e8cd76680264f4a859470",
    "assets/fonts/ibm-plex-sans-latin-ext-wght-normal.woff2":
        "d160e20920ae4d6556518d352d3af27a74e9b0de3d8fe17b1c1044fc75aa2f81",
}


@pytest.mark.parametrize("rel", sorted(PINNED))
def test_committed_vendor_files_are_the_pinned_upstream_files(rel):
    assert hashlib.sha256((REPO_ROOT / rel).read_bytes()).hexdigest() == PINNED[rel], (
        f"{rel} differs from the pinned upstream file: update it only together with this hash and D-044")


def test_licences_ship_with_the_vendored_files():
    for name, phrase in (("LICENSE-bootstrap.txt", "MIT License"), ("LICENSE-ibm-plex-sans.txt", "SIL Open Font License")):
        assert phrase in (REPO_ROOT / "vendor" / "shell" / name).read_text(encoding="utf-8")


def test_every_variable_the_stylesheets_use_is_set_somewhere():
    """A var(--st-...) nothing sets draws nothing, without an error: the Events icons went blank that way when the front
    page's old rules were removed (fixed in 2.40.1). One with a fallback, var(--x, y), may be unset."""
    sheets = sorted([*ASSETS.glob("*.css"), *(REPO_ROOT / "static").glob("[!v]*/**/*.css"), REPO_ROOT / "static" / "viewer" / "viewer.css"])
    code = [p for d in ("app", "assets", "static/pages", "static/passes", "static/viewer") for ext in ("css", "js", "py")
            for p in (REPO_ROOT / d).rglob(f"*.{ext}")]
    is_set = {name for p in code for name in re.findall(r"(--st-[a-z0-9-]+)[\"']?\s*[:,]", p.read_text(encoding="utf-8"))}
    unset = {(p.name, name) for p in sheets for name in re.findall(r"var\(\s*(--st-[a-z0-9-]+)\s*\)", p.read_text(encoding="utf-8"))
             if name not in is_set}
    assert not unset, sorted(unset)


def test_no_old_bootstrap_and_no_third_party_styles():
    assert not (ASSETS / "bootstrap.css").exists() and not (ASSETS / "bootstrap.min.css").exists()
    for path in sorted(ASSETS.rglob("*.css")):
        text = path.read_text(encoding="utf-8")
        assert "@import" not in text, f"{path.name} imports another stylesheet"
        assert not re.search(r"url\(\s*['\"]?https?:", text), f"{path.name} loads something from another host"
    for runner in ("run_app.py", "run_app_dev.py"):
        src = (REPO_ROOT / runner).read_text(encoding="utf-8")
        assert "dbc.themes" not in src and "fontawesome" not in src.lower() and "font-awesome" not in src, runner
        assert 'data-bs-theme="dark"' in src, f"{runner} must put Bootstrap in dark mode"


def test_assets_load_in_order():
    """Dash includes assets/*.css in filename order: Bootstrap, then the font, the tokens, then the component styles."""
    names = sorted(p.name for p in ASSETS.glob("*.css"))
    assert names == ["01_bootstrap-5.3.8.min.css", "02_ibm-plex-sans.css", "03_tokens.css", "04_shell.css",
                     "05_intro.css", "05_panel.css", "06_home.css", "08_data.css", "08_explore.css", "08_explore_close_passes.css", "08_explore_countries_orbits.css", "08_explore_faq.css", "08_explore_forecasts.css", "08_explore_landing.css",
                     "08_explore_more.css", "08_explore_orbit_changes.css", "08_explore_over_time.css", "08_explore_panels.css", "08_explore_reentries.css", "08_explore_reentry_pages.css", "08_fcc_filings.css", "08_fleet_filings.css", "08_fleets.css", "08_fleets_entry.css", "08_fleets_profile.css", "08_home_stories.css", "08_in_orbit.css", "08_launch_history.css", "08_launches.css", "08_radio.css", "08_satellite.css", "08_topic_tabs.css", "08_tracker_entry.css", "08_what_satellites_do.css", "08_who_for.css", "12_analytics_choice.css", "14_list.css"]


@pytest.mark.parametrize("rel", ["assets/08_tracker_entry.css", "assets/08_what_satellites_do.css", "assets/08_who_for.css", "assets/05_intro.css", "assets/05_panel.css", "assets/08_launches.css", "assets/08_launch_history.css", "assets/08_fleets.css", "assets/08_fleets_entry.css", "assets/08_fleets_profile.css", "assets/08_data.css", "assets/08_fcc_filings.css", "assets/08_fleet_filings.css", "assets/06_home.css", "assets/08_satellite.css", "assets/08_explore_reentries.css", "assets/08_explore_reentry_pages.css", "assets/08_topic_tabs.css",
                                 "assets/08_explore_forecasts.css", "assets/08_explore_landing.css", "assets/08_in_orbit.css", "assets/08_explore_close_passes.css", "assets/08_explore_countries_orbits.css",
                                 "assets/08_explore_over_time.css", "assets/08_explore_panels.css", "assets/14_list.css",
                                 "static/viewer/viewer.css", "static/passes/passes.css"])
def test_component_styles_use_only_tokens(rel):
    """The filter panel's (3.12 step 3) and the Cesium viewer's (step 4) styles take every colour from the tokens:
    no hex or rgb() colour values."""
    text = re.sub(r"/\*.*?\*/", "", (REPO_ROOT / rel).read_text(encoding="utf-8"), flags=re.S)
    values = re.findall(r":\s*([^;{}]+);", text)   # declaration values only, so #id selectors don't count
    assert not [v for v in values if re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(", v)], "colour values outside the tokens"


# ---- contrast ---------------------------------------------------------------------------------------------------

def tokens():
    return dict(re.findall(r"(--st-[a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\b", TOKENS.read_text(encoding="utf-8")))


def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


TEXT = 4.5       # WCAG 1.4.3, normal text
NON_TEXT = 3.0   # WCAG 1.4.11, control borders and icons


@pytest.mark.parametrize("fg,bg,minimum", [
    ("--st-fg", "--st-panel", TEXT), ("--st-fg", "--st-bg", TEXT), ("--st-fg", "--st-raised", TEXT),
    ("--st-muted", "--st-panel", TEXT), ("--st-muted", "--st-raised", TEXT),
    # theme B (look refresh): the blue --st-accent fills buttons and marks the active state, never text (checked in
    # test_the_accent_is_never_a_text_colour); text, links and outlines on the panels use --st-accent-hi
    ("--st-accent", "--st-panel", NON_TEXT), ("--st-accent-hi", "--st-panel", TEXT),
    ("--st-on-accent", "--st-accent", TEXT),
    ("--st-warn", "--st-panel", TEXT), ("--st-error", "--st-panel", TEXT), ("--st-ok", "--st-panel", TEXT),
    ("--st-payload", "--st-panel", TEXT), ("--st-rocket", "--st-panel", TEXT), ("--st-debris", "--st-panel", TEXT),
    ("--st-active", "--st-panel", TEXT), ("--st-inactive", "--st-panel", TEXT),
    ("--st-control", "--st-panel", NON_TEXT), ("--st-control", "--st-raised", NON_TEXT),
    # the time bar (D-065) sits on the panel colour: its marks, and its buttons (--st-raised with a --st-control
    # border; text on --st-control itself is 4.499:1, just under, so the bar doesn't use it as a background)
    ("--st-accent-hi", "--st-panel", NON_TEXT), ("--st-warn", "--st-panel", NON_TEXT),
    ("--st-fg", "--st-hover", TEXT),
    # "Colour by" (D-072): the key's swatches on the panel and the dots on the globe's dark backdrop
    *[(f"--st-cat-{k}", bg, NON_TEXT) for k in ("1", "2", "3", "4", "5", "6", "other")
      for bg in ("--st-panel", "--st-globe")],
    # the two extra categorical colours for a view naming eight groups (Explore Missions Over time): on the panel
    *[(f"--st-cat-{k}", "--st-panel", NON_TEXT) for k in ("7", "8")],
    # how objects came down (D-075): swatches on the panel, map pins on the page background
    *[(f"--st-how-{k}", bg, NON_TEXT) for k in ("re", "la", "de", "fl") for bg in ("--st-panel", "--st-bg")],
    # re-entry forecasts (D-077): the forecast colour (--st-warn) and "came down" (--st-how-re) as text, on the panel
    # and on the page
    ("--st-warn", "--st-bg", TEXT), ("--st-how-re", "--st-panel", TEXT), ("--st-how-re", "--st-bg", TEXT),
    # gradual climbs and descents (D-107): the amber band's tooltip line on the page background, its band on the panel
    ("--st-gradual", "--st-bg", TEXT), ("--st-gradual", "--st-panel", NON_TEXT),
])

def test_token_contrast(fg, bg, minimum):
    t = tokens()
    assert contrast(t[fg], t[bg]) >= minimum, f"{fg} on {bg}: {contrast(t[fg], t[bg]):.2f} < {minimum}"


def test_how_colours_are_not_type_colours():
    """Re-entries (owner, 5 Dec 2026): the ways of coming down have their own palette, so a reader never takes one for
    an object type (Reentered was Payload's blue)."""
    t = tokens()
    types = {t["--st-payload"], t["--st-rocket"], t["--st-debris"]}
    hows = [t[f"--st-how-{k}"] for k in ("re", "la", "de", "fl")]
    assert len(set(hows)) == 4 and not types & set(hows)


def test_data_colours_are_d017s():
    """D-017's Okabe-Ito payload and rocket colours; debris violet since D-100 (owner, 17 Dec 2026)."""
    t = tokens()
    assert (t["--st-payload"], t["--st-rocket"], t["--st-debris"]) == ("#56B4E9", "#E69F00", "#A78BFA")


def test_reentered_took_pink_when_debris_took_violet():
    """D-100: the owner's swap keeps the ways of coming down clear of the type colours (D-075's rule)."""
    t = tokens()
    assert t["--st-how-re"] == "#CC79A7" and t["--st-how-re"] != t["--st-debris"]


# ---- step 4: the app's own code takes colours from the tokens ----------------------------------------------------

COLOUR_LITERAL = re.compile(r"#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3}|rgba?\(")


@pytest.mark.parametrize("rel", sorted(
    str(p.relative_to(REPO_ROOT)).replace("\\", "/")
    for p in (REPO_ROOT / "app" / "layouts").rglob("*.py")
    if "Archive" not in p.parts))
def test_app_code_has_no_colour_literals(rel):
    """Layouts name no colours of their own (3.12 step 4): CSS classes or var(--st-*) instead. (The Plotly figure
    helper and app/styles/, which read the tokens for Plotly, went with the Plotly views in roadmap 3.6, D-080.)"""
    text = (REPO_ROOT / rel).read_text(encoding="utf-8")
    assert not COLOUR_LITERAL.findall(text), f"{rel} has colour literals"


def test_layouts_have_no_inline_styles():
    """Inline style= blocks moved to classes (3.12 step 4); the Plotly views that kept theirs are gone (D-080)."""
    offenders = [p.name for p in (REPO_ROOT / "app" / "layouts").rglob("*.py")
                 if "Archive" not in p.parts
                 and re.search(r"(style|inputStyle)\s*=\s*\{", p.read_text(encoding="utf-8"))]
    assert offenders == []


def test_the_accent_is_never_a_text_colour():
    """Theme B (look refresh, owner 13 Dec 2026): the blue --st-accent (#2563eb) is 3.3:1 on the panel, enough for a
    fill or an outline (WCAG 1.4.11) but not for text (1.4.3). Text in the accent's hue uses --st-accent-hi."""
    for path in [*sorted(ASSETS.glob("*.css")), *sorted((REPO_ROOT / "static").glob("*/*.css"))]:
        if path.name.startswith("01_bootstrap"):
            continue
        text = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
        assert not re.search(r"(^|[\s;{])color:\s*var\(--st-accent\)", text), path.name


def _cvd(hex_colour: str, kind: str) -> tuple[float, float, float]:
    """The colour as a person with deutan, protan or tritan colour vision would see it (Machado et al. 2009, severity
    1.0, on linear RGB), or as is ("normal"); back in sRGB 0..1."""
    rgb = [int(hex_colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    m = {"deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
         "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
         "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900))}
    if kind != "normal":
        lin = [min(1.0, max(0.0, sum(a * b for a, b in zip(row, lin)))) for row in m[kind]]
    return tuple(12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in lin)


def _lab(rgb):
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    xyz = [sum(a * b for a, b in zip(row, lin)) / w for row, w in zip(
        ((0.4124, 0.3576, 0.1805), (0.2126, 0.7152, 0.0722), (0.0193, 0.1192, 0.9505)), (0.95047, 1.0, 1.08883))]
    f = [v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116 for v in xyz]
    return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])


def test_the_two_extra_categorical_colours_stay_apart_from_the_rest():
    """--st-cat-7 and -8 (a view naming eight groups, owner 22 Dec 2026) are told apart from every other categorical
    colour, the grey of All others included, with normal vision and under deutan, protan and tritan simulation: a
    colour difference (CIE76) of at least 15 each time, more than the palette's own closest pair (pink and the grey)."""
    t = tokens()
    others = [f"--st-cat-{k}" for k in ("1", "2", "3", "4", "5", "6", "other")]
    for new in ("--st-cat-7", "--st-cat-8"):
        for old in others + (["--st-cat-7"] if new == "--st-cat-8" else []):
            for kind in ("normal", "deutan", "protan", "tritan"):
                a, b = _lab(_cvd(t[new], kind)), _lab(_cvd(t[old], kind))
                diff = sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
                assert diff >= 15, f"{new} vs {old} ({kind}): {diff:.1f}"
