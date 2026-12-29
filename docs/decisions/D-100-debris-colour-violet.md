# D-100 Debris colour: violet across the site, and what re-entered takes instead

**Status:** Accepted (owner, 17 Dec 2026: option 1, the swap) · **Date:** 2026-12-17 · **PRs:** #187
**Supersedes:** D-017's debris colour (pink `#CC79A7`) and D-075's re-entered colour (violet `#A78BFA`)
**Component:** data colours (`assets/03_tokens.css`), tracker, re-entry views, close passes · **Tier:** light (contained)

The number is provisional: open PRs #185 (D-097), #186 (D-098) and the stacked close-pass error PR may also claim
numbers near this one. Renumber at merge if needed.

## Context

On 17 Dec 2026 the owner picked violet `#A78BFA` for debris on the close-pass page (design round 25, option C),
then asked for the tracker's debris to switch to violet too: "yes, switch the tracker's debris to violet too - small
PR not urgent". D-017 (Okabe-Ito type colours) set debris to pink `#CC79A7`.

Making the switch as asked breaks an earlier owner decision. `--st-how-re` (re-entered, D-075) is already exactly
`#A78BFA`. D-075 and the token comment record that the ways of coming down have "a palette of its own, clear of the
type colours (owner, 5 Dec 2026)", and `tests/app/test_design_tokens.py::test_how_colours_are_not_type_colours`
enforces it. The re-entries pages show object types and ways of coming down side by side:
- `static/viewer/reentry_globe.js`: "Colour by" type or how, with type breakdowns in the panel.
- `assets/08_explore.css` (`--d`) and `assets/08_explore_reentries.css` (`--rx-re`): the type bars and the how bars,
  on the same page.
- `assets/08_explore_forecasts.css`: `--fx-down` uses `--st-how-re`.

So debris and re-entered would be the same colour on the same page. The PR first proposed the options below, changing
no code; the owner then chose option 1.

## Options

Measured with the same method as round 25: Machado, Oliveira and Fernandes (2009) colour-blindness matrices at full
strength, CIE76 ΔE between the closest pair (higher is more distinct; below about 20 starts to look alike on small
marks), and WCAG contrast against the globe `#020305`, sea `#0b1320`, land `#1f2734` and panel `#161d2b`.

| Option | Types: smallest ΔE (normal / deut / prot / trit) | Hows: smallest ΔE (normal / deut / prot / trit) | Contrast of the changed colours | Against |
|---|---|---|---|---|
| **1. Swap:** debris violet `#A78BFA`, re-entered pink `#CC79A7` | 50 / **14** / 24 / 39 | 51 / 23 / 25 / 33 | violet 5.5–7.6 : 1, pink 4.9–6.7 : 1 | Re-entered changes colour, which regular re-entry readers will notice. Debris sits close to payload blue for deuteranopia (ΔE 14, as the owner was told in round 25) |
| **2. Debris violet, re-entered stays violet** | 50 / 14 / 24 / 39 | unchanged | violet 5.5–7.6 : 1 | Breaks D-075's owner rule; the test has to go. Debris and re-entered are identical on the re-entries pages |
| **3. Tracker keeps pink; close passes uses violet** | tracker unchanged 57 / 31 / 21 / 17 | unchanged | none | Two debris colours on one site, which the owner asked to avoid |
| **4. Re-entered takes another new colour** (not pink) | 50 / 14 / 24 / 39 | depends on the colour | to measure | Needs a new colour clear of the four type and how colours and of `--st-cat-*`; a design round |

Today, for reference: types with pink debris score 57 / 31 / 21 / 17; the hows score 58 / 28 / 25 / 35.

## Decision

**Option 1, the swap** (recommended, and chosen by the owner on 17 Dec 2026). It does what the owner asked, keeps D-075's rule (no shared colour between types and ways of
coming down), and the how palette stays distinct for all three kinds of colour blindness (lowest 23). Pink is already
a site token (`--st-cat-6`), so nothing new is invented.

This PR:
- sets `--st-debris: #A78BFA` and `--st-how-re: #CC79A7`;
- updates the hex fallbacks in `static/viewer/viewer.js` and `static/viewer/reentry_globe.js`;
- updates `test_data_colours_are_d017s` and adds a test that re-entered took pink;
- marks D-075's re-entered colour as superseded in the token comment;
- marks D-017 as superseded for debris by this record;
- folds the close-pass page's own `--st-cp-debris` (the same violet, added while this PR was open) into
  `--st-debris`, as that token's comment planned; nothing changes on screen there;
- takes the next patch version (2.10.3 when updated to main on 19 Dec 2026; first written as 2.5.2).

The D-044 tables still list pink for debris. They record that decision as it was made and are not rewritten; this
record supersedes the colour.

`--st-cat-6` (pink, the sixth "Colour by" category) is left as it is. Pink stays a category colour; it no longer means
debris.

## Revisit when

- A reader confuses debris with payloads on the globe (deuteranopia ΔE 14).
- A new view shows types and ways of coming down together in a way option 1 doesn't cover.
