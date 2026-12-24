"""Explore > Countries, the Now tab (D-109, the owner's pick of 22 Dec 2026, round 4 option A).

Four small world maps, one per kind of object (working, inactive, rocket bodies, debris), each shaded in that kind's
colour on a log scale with the top three owners under it; the owners with no country listed once under the maps; then
"What each owner has in orbit" as counted squares. Every finding sentence is computed here from the data.

Returns HTML with unprefixed class names (app/core/explore_render.render() prefixes them "x-"). The country outlines
are drawn once, in a hidden SVG's defs, and each map <use>s them, so four maps cost little more than one.
"""
from __future__ import annotations

import math

from app.core import explore_ui as ui

esc, n = ui.esc, ui.n
KEYS = "wird"
PER = 100   # objects per square in "What each owner has in orbit"
TOP_ROWS = 10


def short_owner(name: str) -> str:
    """An owner's name as the page shows it: the shorter form for long organisations ("Intelsat"), else the name in
    brackets at its end ("Orbital ... (Globalstar)" -> "Globalstar"), else the name."""
    if name in ui.OWNER_SHORT:
        return ui.OWNER_SHORT[name]
    return name.split(" (")[-1].rstrip(")") if "(" in name else name


def shade(value: int, top: int) -> float:
    """Fill opacity on a log scale: 0.16 for one object, 1 for the largest owner of that kind."""
    if value <= 0:
        return 0.0
    if top <= 1:
        return 1.0
    return round(0.16 + 0.84 * math.log10(value) / math.log10(top), 2)


def _tip(name: str, row: dict) -> str:
    return "|".join([name] + [f"{n(row[k])} {ui.KINDS[k].lower()}" for k in KEYS] + [f"{n(row['t'])} in all"])


def map_finding(cs: list[dict], totals: dict) -> str:
    """The maps panel's title: who owns the working satellites, and who owns the debris (up to three owners)."""
    lead = max(cs, key=lambda c: (c["w"], c["t"]))
    first = f'{ui.owner_label(lead["name"], start=True)} owns {ui.share_of(lead["w"], totals["w"], "working satellites")}'
    debris = [c for c in sorted(cs, key=lambda c: (-c["d"], -c["t"])) if c["d"] > 0][:3]
    if not debris:
        return first
    share = ui.share_of(sum(c["d"] for c in debris), totals["d"], "pieces of debris", half="the debris")
    if [c["name"] for c in debris] == [lead["name"]]:
        return f"{first}; it also owns {share}"
    who = ui.and_list([ui.owner_label(c["name"]) for c in debris])
    return f'{first}; {who} {"owns" if len(debris) == 1 else "own"} {share}'


def page_parts(A: dict, shapes: dict, alias: dict, width: float, height: float, flt) -> dict:
    """{finding, sub, now}: the page head's sentences (HTML) and the Now pane."""
    cs = [c for c in A["countries"] if c["name"]]
    T, tracked = A["totals"], A["tracked"]
    top = cs[0]
    debris_lead = max(cs, key=lambda c: (c["d"], c["t"]))
    finding = esc(ui.owner_label(top["name"], start=True) + " owns "
                  + ui.share_of(top["t"], tracked, "objects in orbit", half="everything in orbit"))
    sub = f'{n(top["t"])} of {n(tracked)} objects, {ui.pct(top["w"], T["w"])}% of working satellites. '
    if debris_lead["d"]:
        sub += (f'It also owns the most debris: {n(debris_lead["d"])} pieces.' if debris_lead is top else
                f'{esc(ui.owner_label(debris_lead["name"], start=True))} owns the most debris: {n(debris_lead["d"])} pieces.')

    # ---- four maps, one per kind
    on_map, off_map = {}, []
    for c in cs:
        key = alias.get(c["name"], c["name"])
        if key in shapes:
            on_map[key] = c
        else:
            off_map.append(c)
    ids = {name: f"cm-{i}" for i, name in enumerate(shapes)}
    defs = ('<svg class="mapdefs" width="0" height="0" aria-hidden="true" focusable="false"><defs>'
            f'<path id="cm-land" d="{"".join(shapes.values())}"/>'
            + "".join(f'<path id="{ids[name]}" d="{shapes[name]}"/>' for name in on_map) + "</defs></svg>")

    def one_map(k: str) -> str:
        peak = max((c[k] for c in on_map.values()), default=0)
        label = ui.KINDS[k]
        out = [f'<svg class="map kmap" viewBox="0 0 {width:.0f} {height:.0f}" role="img" '
               f'aria-label="World map of {label.lower()} by owner country"><use href="#cm-land" class="cm-base"/>']
        for name, c in sorted(on_map.items(), key=lambda kv: kv[1][k]):
            if c[k] > 0:
                out.append(f'<use href="#{ids[name]}" class="cm {k}" fill-opacity="{shade(c[k], peak)}" '
                           f'data-tip="{esc(short_owner(c["name"]))}|{n(c[k])} {label.lower()}"/>')
        return "".join(out) + "</svg>"

    def card(k: str) -> str:
        lead3 = [c for c in sorted(cs, key=lambda c: (-c[k], -c["t"])) if c[k] > 0][:3]
        owners = " · ".join(f'{esc(short_owner(c["name"]))} {n(c[k])}' for c in lead3)
        return (f'<div class="mm" id="kmap-{k}"><div class="mmh"><b class="tone-{k}">{ui.KINDS[k]}</b><span>{n(T[k])}</span></div>'
                f'{one_map(k)}<p class="mmc">{owners}</p></div>')

    merged: dict[str, dict] = {}
    for c in off_map:
        m = merged.setdefault(short_owner(c["name"]), {**dict.fromkeys(KEYS, 0), "t": 0})
        for k in (*KEYS, "t"):
            m[k] += c[k]
    off_sorted = sorted(merged.items(), key=lambda kv: (-kv[1]["t"], kv[0]))
    shown, rest = off_sorted[:8], off_sorted[8:]
    offmap = ""
    if shown:
        offmap = ('<p class="offlist"><b>Not on the map</b>'
                  + "".join(f'<span data-tip="{esc(_tip(name, row))}">{esc(name)} <em>{n(row["t"])}</em></span>' for name, row in shown)
                  + (f'<span>and {len(rest)} more with {n(sum(r["t"] for _, r in rest))} objects</span>' if rest else "") + "</p>")
    maps = ui.panel(
        esc(ui.sentence(map_finding(cs, T))),
        defs + '<div class="mm4">' + "".join(card(k) for k in KEYS) + "</div>" + offmap,
        cap="Each map shows one kind of object. Darker means more. Point at a country for its figure.",
        method=("Owner is the country or organisation Space-Track (USSPACECOM) records for the object. Space-Track lists "
                "Soviet and Russian objects together (as CIS), and some owners as to be decided (TBD): for those, SatTrack "
                "takes the owner from GCAT, which keeps the USSR apart from Russia. Debris is counted under the "
                "owner of the object it came from. Former states (the USSR) and international organisations (ESA, "
                "Intelsat) have no country on the map, so they are listed under it. Shading uses a log scale, so owners "
                "with a handful of objects still show; each map is shaded to its own largest owner."),
        pid="countries-maps")

    # ---- what each owner has in orbit: counted squares, the top ten, then the rest under "Show all"
    rows = [dict(c, label=short_owner(c["name"]), href=flt(owner=c["name"], status="All", types="all")) for c in cs]
    more = ""
    if len(rows) > TOP_ROWS:
        more = (f'<details class="showall" id="owners-all"><summary><span class="sa-more">Show all {len(rows)} owners</span>'
                f'<span class="sa-less">Show the top {TOP_ROWS} only</span></summary>'
                + ui.square_rows(rows[TOP_ROWS:], KEYS, PER) + "</details>")
    owners = ui.panel(
        "What each owner has in orbit",
        ui.square_rows(rows[:TOP_ROWS], KEYS, PER) + more,
        legend=ui.kind_chips(KEYS),
        cap=(f"One square is {PER} objects; any kind an owner has shows at least one square. Point at a row for its "
             "figures; select it to see that owner's objects on the globe."),
        pid="countries-owners")
    src = ('<p class="srcline">Owner and object type from USSPACECOM via Space-Track.org; owner for Space-Track\'s CIS '
           '(USSR or Russia) and TBD objects from GCAT (J. McDowell, planet4589.org). An object with several owners is '
           'counted under the first on record.</p>')
    return {"finding": finding, "sub": sub, "now": maps + owners + src}
