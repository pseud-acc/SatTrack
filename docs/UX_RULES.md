# SatTrack UX rules

Every design issue the owner has flagged, turned into a rule with the owner's words and a check. Read this before drawing a mock or building a page, and run the checklist before anything reaches the owner. Brief every UI subagent with it. When the owner flags a new issue, add it here as a rule (and update the review page, https://claude.ai/artifact/WkgjcwvN4CARhxs19S4J4U). **(repeat)** marks issues flagged more than once.

## Checklist before the owner sees anything

1. **Is every feature equally easy to find?** Each section reachable from the top bar; every item on an entry page at the same level; nothing nested, hidden or "one click deeper" by accident (N1–N4).
2. **Is this the whole decided design?** Check the Decided table of the options artifact; if a PR is only a slice, say so up front (P3).
3. **Does any text overflow, at 1440 / 1280 / 1024 / 901 / 768 / 390 / 360 / 320 px, with the longest real names?** (L1)
4. **Is any line repeating something already on screen?** Timestamps, credits, month under a month heading, the date twice (W2, W3).
5. **Could any label be read the wrong way?** What does it sit next to, and what will people think it describes (W4)?
6. **Do all counts on the page describe the same set?** Change the filter and watch every number (W5).
7. **Spacing:** content not flush to card edges, hover highlights inside the card, gentle 4–6 px corners, no double dividers, no big gaps between related columns (L3–L6).
8. **Style:** site fonts only (monospace only in code), no rings, no basic bars, no ornamental plots, small line icons, controls styled like the existing ones (S1–S6). No two panels say the same thing or reuse a colour for another meaning (S9).
9. **Is every visible control working in the production config,** and listed in test_production_controls (E1)?
10. **Visitor text in plain words:** no decision-log text, no internal ids, sources as ⓘ only, no Wikipedia (W1, D1).

## Process

How design work reaches the owner.

### P1 · Mocks on real data, not bullet lists
Design proposals are drawn mock-ups with A/B options on an options page (Pick this, notes, Copy my picks), laptop and phone frames. Two variants by default. Keep one artifact per topic across rounds.
- *Check:* The proposal can be judged by looking, not by imagining.
- *Owner:* “There should be mock ups - impossible to simply visualise the options via bullet points.” — 21 Dec · Explore review

### P2 · Early look first, checks in the background
Publish as soon as the page loads without errors; run the long checks afterwards. Small tweaks are edited directly, not sent round a 25-minute loop.
- *Check:* The owner gets the link within minutes of the first error-free load.
- *Owner:* “would prefer you to give me an early read on the change before implementing round trip checks” — 13 Dec · repeated 23 Dec (#244 held back its preview) **(repeat)**

### P3 · Build the whole decided design, or say clearly that it's a slice
Before building, list every pick in the Decided table. A PR that covers only part (e.g. the top bar) must say what is left and when it comes.
- *Check:* Every decided pick appears in the preview or in a stated follow-up.
- *Owner:* “I thought the front page view was also discussed? Alongside the events entry page? … this minimalist view barely has any of the flagged changes” — 24 Dec · #244

### P4 · Preview before every merge
A local preview of each PR on the LAN address, one or two at a time (the laptop runs out of memory with four), and the owner's go before merging.
- *Check:* The owner has seen this exact commit in a preview.
- *Owner:* “I'll need a quick preview spun up before each merge” — 22 Dec

### P5 · UX choices are discussed, not settled by a "Recommended: yes"
Frame options against both audiences, give something to try, and raise every decision in the main chat.
- *Check:* The owner could try it before choosing.
- *Owner:* “UX is subjective by nature” — 28 Nov

### P6 · Research similar sites and UX practice before a new area
For a new section (data workbench, fleets), look at how the best sites in the field do it and name the patterns used.
- *Check:* The mock says which patterns it follows and where they come from.
- *Owner:* “See Space-track for how it surfaces data/options to the user … back down the UX design best practices + similar pages on other sites” — 24 Dec · Data section

### P7 · Make the page's best visual do the work before adding another
Capture the whole page first, find its strongest visual and ask what it could say. Then name the assumption all earlier options share and draw one option without it. One stage, one message at a time, in a form that suits it. The method and how it was found: `docs/DESIGN_METHOD.md`.
- *Check:* The proposal says what the existing visual now does, and what was removed.
- *Owner:* “the type of creativity that should be brought to the table in every tool/feature within the app. It's intuitive, leverages existing visuals without overloading, its informative, its novel” — 27 Dec · front page round 3


## Navigation & finding things

The site's main promise is being the easiest to navigate.

### N1 · Never hide functionality: equal billing at every entry point
Every feature in a section sits at the same level on its entry page and in its menu, in the same style. No feature nested under another, demoted to a link, or dropped because its data is missing (show a plain fallback instead).
- *Check:* List the section's features; each has its own equal row on the entry page and an entry in the menu.
- *Owner:* “why are reentries nestled below - all events should get equal billing on the entry point. Doesn't make sense to hide functionality in this way” — 24 Dec · Events (launches also missing) **(repeat)**

### N2 · Popular features stay one obvious click away
Don't bury a feature people use to save a label. Passes lives under Tools (pages that take your input); Space stations is pinned on Fleets, first in search and in the filter.
- *Check:* Click count from home for the six common tasks doesn't go up.
- *Owner:* “Passes is now buried - almost impossible to find … Space stations is far too hidden - no way a user finds it unless specifically told about it” — 24 Dec · #244

### N3 · Every section is reachable from the top bar
No page that needs an exact URL. A new section ships with its top-bar entry.
- *Check:* From the home page, every section opens by clicking.
- *Owner:* “No way of reaching it through the toolbar (needs exact url)” — 24 Dec · Data section

### N4 · Top-bar labels get short preview menus
Clicking a label opens its landing page; a short menu (at most 6 items, picked by a rule from the data, ending "All … →"; In orbit has two groups and Tracker two steps, D-153, D-154) opens on hover and from a caret button for keyboard and touch. Same caret style and spacing as the existing menus.
- *Check:* Each label: page on click, menu on hover/caret, Esc closes, one open at a time.
- *Owner:* “is it not worth having preview options? … Should be similar for other tabs - events should also show preview options” · “Arrows are too close to the text - what happened to the old style of arrow?” — 24 Dec · #244

### N5 · One entry point per kind of thing
Datasets live in the Data section; on other pages, downloads sit beside what they describe (chart, list) with one "All SatTrack data ›" link, not a second data tab.
- *Check:* No page has its own competing "Data" area.
- *Owner:* “SHouldn't there just be one entry point for data?” — 24 Dec · fleet Data tab

### N6 · Every page is a way in, with links both ways
A numbers page and its event list link to each other; fleet and operator pages have "See these on the globe" in easy reach and a list of their satellites.
- *Check:* Every detail page links back to its section and on to the globe or list.
- *Owner:* “no click through to tracker … would it make sense to have a list of the satellites in a fleet somewhere?” — 24 Dec · operator pages

### N7 · Browse first, then search
Pickers show a browsable list; never require knowing a name or number. Place each view under its subject (Launches, Re-entries, In orbit: the menu by topic, 31 Dec); a subject's tabs carry both its dated records and its totals.
- *Check:* A visitor who knows no satellite names can still find something.
- *Owner:* “too much cognitive load on the user knowing the satellite ahead of time” — 24 Nov · repeated 12 Dec (intent)

### N8 · An area with several pages has a short page of its own
The bar's label opens it in one press; it never opens one of the tabs. On a phone the tab opens the area's list, with this page in it (D-153). The server writes the page in full, so it reads with scripts off and a search engine gets all of it: a title, description and heading that say what is there, one focal thing, then one row per page with one figure the app already holds. No tab row, no chart, no control. Build it with `app/core/entry_page.py`; the focal thing must not claim more than the data supports (a re-entry forecast gets its margin, not a countdown).
- *Check:* With scripts off, the label's page names every page of its area, each with a figure and a link.
- *Owner:* “launches should have a relatively lean entry page rather than requiring a user to force select a tab” · “This should be the structure for any area that's multi-tabbed. Entry page for easier user navigation and SEO” — 31 Dec


## Layout & spacing

Alignment discipline is what makes a page feel clean.

### L1 · Text never overflows
Overflow means the structure is wrong; redesign, don't shrink. Test with the longest real names (24-character unbroken names) at 1440, 1280, 1024, 901, 768, 390, 360 and 320 px.
- *Check:* The worst-case test passes at all eight widths.
- *Owner:* “an unacceptable design bug” — 22 Dec **(repeat)**

### L8 · Short windows count
A laptop's browser window can be 560 to 700 px tall. Check every full-height page at 560, 640 and 700 px as well.
- *Check:* Nothing is cut at 1280×560, 1366×640 and 1024×700.
- *Owner:* “Bottom panel is obscured” — 27 Dec · front page

### L9 · Part what does different jobs, within one width
Search and content that changes need a clear gap or one thin line between them. The line and the words keep to the width of the box above.
- *Check:* Measure the right edges.
- *Owner:* “the line should never extend past the search box, and the text below should also be restricted to the same width” — 27 Dec · front page

### L2 · Equal cards, aligned rows, no ragged pill rows
Cards in a row share heights and set heights per content type; buttons in a group are equal sizes and fit one line, or use a grid or list. Nothing reflows on toggle.
- *Check:* Figures, rows and buttons start and end at the same height across cards.
- *Owner:* “floating buttons/pills - always looks untidy … so much (unequal) whitespace and buttons of different sizes” — 12 Dec · repeated 22 Dec **(repeat)**

### L3 · Content has real padding inside its card
About 16 px inside every card and its hover background; align a row with the content above by offsetting the row, never by putting text flush on the card edge.
- *Check:* Hover each card: the highlight reaches past the text on every side.
- *Owner:* “the indent from the left of the card border centralises "Next" etc. too much” · “Pill now overlaps with left edge” — 24 Dec · home figures **(repeat)**

### L4 · Highlights and chips: gentle corners, room inside
4–6 px corners, never a full pill; about 4 px × 8–10 px padding around icon and label; fully inside their card.
- *Check:* No highlight touches its text or its card's edge.
- *Owner:* “can the curvature be made less extreme” · “Not enough padding for text so it sits too close to pill border” — 24 Dec

### L5 · One divider, not two
Stacked borders from adjacent elements read as a mistake.
- *Check:* No two horizontal lines within a few pixels of each other.
- *Owner:* “double divider looks odd” — 24 Dec · home

### L6 · No big gaps between things that belong together
Size columns to their content and let the free column (names) take spare width, so a status sits next to its time, not at the far edge.
- *Check:* At 1680 px, related columns are still next to each other.
- *Owner:* “reduce the space between time and status as there's far too much empty space” — 24 Dec · close passes

### L7 · Expanded lists indent under their header
- *Check:* Menu and group items sit to the right of their heading text.
- *Owner:* “looks weird” — 12 Dec · Fleets menu


## Visual style

Clean, conventional, trustworthy. House references: Re-entries and Passes; satellitemap's toolbar and info card.

### S1 · No gimmicks
No novelty controls (sentence filters), decorative marks on charts, or invented pictograms where real data would do. Conventional, labelled controls.
- *Check:* A journalist would trust it; a child wouldn't find it fussy.
- *Owner:* “Too busy and gimicky … Children would be put off and professionals would find it tacky and untrustworthy.” — 11 Dec

### S2 · No rings, no basic bar previews
No donuts, rings or radial gauges anywhere; previews use icons or pictures, never a basic bar chart.
- *Check:* Search the mock for ring/donut/bar previews.
- *Owner:* “Never use basic bar charts” · rings to be avoided “at all costs” — 5 Dec · 21 Dec

### S3 · Every chart must earn its place
Drop a plot whose message is already in the numbers beside it.
- *Check:* Say in one sentence what the chart shows that nothing else on the page does.
- *Owner:* “This plot isnt needed for close passes - its clunky” — 24 Dec · passes-per-day timeline

### S9 · Design against the whole page, not the new piece alone
Before drawing, list what each thing already on the page says. Give every plot one message nothing else carries. Don't repeat a neighbour's form, don't restate its figures, and don't use its colours for a different meaning. Changing or removing something beats adding. Show options as the whole page.
- *Check:* Name each panel's message in a few words; no two match. Each colour means one thing on the page.
- *Owner:* “you're not looking at the design holistically i.e. in reference to what already exists on the page … there's visual duplication which removes the intuitiveness and focus on message that each plot is supposed to represent” — 26 Dec · Missions

### S4 · Site fonts only
Monospace only inside real code or URL snippets, never for table columns or labels.
- *Check:* No monospace outside <code>.
- *Owner:* “The columns use lucinda code font - looks strange compared to other themes” — 24 Dec · Data section

### S5 · Icons small and minimal
Line icons in the label colour, about 18 px beside a label, never larger than the figure they accompany.
- *Check:* Icons are the same size and style across a row.
- *Owner:* “Small icons for cards would also look nice - but keep it relatively small and minimalist” · 18 px “feels about right” — 24 Dec · home

### S6 · New controls look like the existing ones
Reuse the site's caret, chip, toggle and card styles; state shown by the blue highlight, no ticks on toggles.
- *Check:* Put the new control next to an old one: same family.
- *Owner:* “what happened to the old style of arrow?” · ticks “just crowd the button” — 24 Dec · 13 Dec

### S7 · Lead with something visual, not a plain list
A page that is only a table or list feels too plain; lead with a globe, cards or pictures, then the detail.
- *Check:* The first screen isn't just rows of text.
- *Owner:* “Current one is far too list like and has poor UX design” — 24 Dec · Data landing · also 12 Dec re-entries **(repeat)**
- *Owner:* “reads too much like a list” — 27 Dec · front page section (columns of text links under headings are still a list)

### S8 · Uncluttered: fewer things, clear sections
Group options into a few named sections with an obvious direction; remove anything that doesn't serve a task.
- *Check:* A first-time visitor can say what each part of the page is for.
- *Owner:* “Overall feel of workbench is cluttered and messy … options feel scattered, no clear direction or sections” — 24 Dec · Data section **(repeat)**
- Controls above a list: at most two rows, in at most two styles (tabs, then one joined search-and-filter bar), and one
  control changes one thing.
- *Owner:* “buttons look very busy up top - quite a few floating pills and buttons” · “the tooling itself isn't intuitive in
  terms of the buttons carrying that function” — 27 Dec · Radio satellites


## Words & labels

Every word on screen should earn its place and mean one thing.

### W1 · Plain visitor text, no decision log
No "Decided (owner…)", D-numbers, internal table or run ids, PR numbers or process notes on the site. Say what was done and how.
- *Check:* The visitor-text test passes; read every ⓘ and "How it's worked out".
- *Owner:* “things that should only be in the decision log arent filtering into the main app website” — 24 Dec · close passes

### W2 · No repeated information
Don't repeat what's already on screen: the data-updated time lives in the top bar; credits in the footer or ⓘ; a row never repeats its heading's month or date.
- *Check:* For each line ask: is this already visible?
- *Owner:* “Is this second "data updated at" note needed” · “is month-year not redundant here” · “Duplication now in launches” — 23–24 Dec **(repeat)**

### W3 · Cut bloat; precise but simple
Drop qualifiers the visitor doesn't need ("screened to…", "screen"); prefer "in the next 24 hours".
- *Check:* Read the line aloud; remove anything a casual visitor would skip.
- *Owner:* “"screened to XX" isnt needed - adds bloat” · “the screening part was the excessive bit” — 24 Dec · home **(repeat)**

### W8 · Entry points talk to the visitor, briefly
On the front page and section openings: one short point that leads to the button, not a display of facts. Bold the figures.
- *Check:* Under 36 words a story.
- *Owner:* “more of a conversation rather than pure display of facts”; “Dont overload the stories with text” — 27 Dec · front page

### W4 · Labels must not mislead by placement
A tag describes whatever it sits next to. A status that applies to a whole row goes in its own row-level column, never under one value.
- *Check:* Cover the heading: would a visitor still know what the tag describes?
- *Owner:* “it infers that it's only the time that's predicted but really its the distance too” — 24 Dec · close passes

### W5 · All counts on a page describe the same set
Summary, filter counts, list and globe change together; a filtered view says "14 of 36,289 match", with Clear filter.
- *Check:* Apply a filter: every number on the page updates.
- *Owner:* “the counts below the date filter dont change when you apply the actual filter … Will be misleading” — 24 Dec · close passes
- A chip that switches a chart switches every sentence with it: title, caption, figures, labels, key and ⓘ text, each
  worked out for that chip's set (write the true finding for each set; reserve room so nothing moves).
- Where two tabs count different sets (e.g. GCAT's everything-in-orbit against Space-Track's tracked objects), keep
  both numbers and put an ⓘ beside each total that quotes both and says why they differ.
- *Owner:* “'Every band holds more now than ever' - shouldn't this also filter down to working satellites when filter
  is clicked?” · “happy to list the values but note down the caveats too so it's clear to the user why they differ”
  — 25 Dec · History Over time

### W6 · Numbers say what they count; cards say where they go
"8 launches", not a bare 8; each card ends with its destination ("See close passes →").
- *Check:* No unlabeled number; no card whose destination you have to guess.
- *Owner:* “not super intuitive what number next to month-year is” · “is it worth actually indicating what each card takes them to” — 23–24 Dec

### W7 · Dated rows carry what their heading doesn't
Under a day heading, the time; under a month heading, the day and time; "Day not set" when unknown.
- *Check:* No row with a bare time under a month heading; no row repeating its heading.
- *Owner:* “launch has time but not date” — 23 Dec · launches


## Data & trust

For analysts and journalists as much as casual visitors.

### D1 · Verified space sources only; citations as ⓘ
ESA, NASA, EUSPA, UNOOSA, CelesTrak, GCAT, Space-Track, operators. Never Wikipedia. Citations are a small ⓘ bubble at most, never a visible citation line.
- *Check:* No wikipedia.org link; no visible citation paragraphs.
- *Owner:* “Only verified space sources - never wikipedia … the citation is too obtrusive” — 23 Dec · fleets

### D2 · Say what's predicted and what's measured
Status words (Predicted / Re-screened, Not confirmed) are honest and visible on every row, with uncertainty where we have it.
- *Check:* A journalist could quote a figure and know how firm it is.
- *Owner:* “Rescreened is the only tag that's needed” · “keeping the status column for all instances” — 24 Dec

### D3 · Analysts need ranges, comparisons and downloads
Pick a range, not just one day; downloads beside the chart or list; dated copies that can be cited for good.
- *Check:* "Every pass in November" and "download this chart's data" are each a few clicks.
- *Owner:* “is it not too restrictive to force the user to select a specific day rather than range of days?” — 23 Dec

### D4 · Explain the terms
Short plain definitions (about 30 words, real examples, sourced) for words like constellation, system, operator.
- *Check:* A visitor can find what each section's key words mean.
- *Owner:* “should be some kind of description/about to tell a user what constellation, satellite system and operator actually means” — 23 Dec · fleets


## Tracker & globes

The globe is the engaging element; controls serve it.

### T1 · Panels over the sky, capped
Controls may float over the sky, never over the Earth at the opening zoom; at most one-fifth of the view covered with one panel open; one drawer at a time.
- *Check:* The automated overlap check at 1366×768, 390 and 360 px passes.
- *Owner:* “Panels shouldn't obscure more than a 1/6 to 1/5 of the view.” — 11–12 Dec

### T2 · Keep the filter at the top left; keep the bottom clear
The bottom edge carries the time control only (plus the colour key on wide screens).
- *Check:* Nothing new stacked along the bottom.
- *Owner:* “I much prefer the old positioning of the filter. Bottom half of screen feels cluttered with new version” — 24 Dec · #244

### T3 · Every globe behaves like the tracker
Wheel zoom, drag, auto-rotate, sun and sky; large, with clean labelled marks. A small, messy globe is worse than none.
- *Check:* Try zoom both ways and drag on every globe.
- *Owner:* “a small, clunky globe with messy dots is worse than none” (summary) — 12 Dec

### T5 · Labels keep clear of what they mark
A label on a globe or map sits beside, above or below its marker with a gap, never over it.
- *Check:* The label test in tests/e2e/test_home.py passes at phone size.
- *Owner:* “annotations can overlap or are too close to the event indicator on the globe” — 27 Dec · front page

### T4 · Main controls one step away in full screen and on phones
- *Check:* No leave-full-screen, change tab, come-back loops.
- *Owner:* “might be frustrating for users trying to see satellites in the location that's covered” — 6 Dec


## Build quality

Things that make a design feel broken even when it looks right.

### E1 · No dead controls
Every visible control works in the production config and is listed in test_production_controls.
- *Check:* The production-controls test passes.
- *Owner:* #82 shipped switches that did nothing — late Nov

### E2 · Fast on a phone
Set and measure download and memory budgets for heavy pages (e.g. 30 days of close passes, every pass on the globe: 0.35 MB, 82 MB).
- *Check:* Measure on a 390 px headless phone profile.
- *Owner:* performance, trust and accessibility gate every tool — 11 Dec

### E3 · Keyboard and touch work as well as a mouse
Menus, bubbles and toggles open by tap and keyboard, with Esc to close. Every page has one main part, one heading in it and "Skip to content" as Tab's first stop (tests/e2e/test_accessibility.py checks each menu page).
- *Check:* Tab through the page; tap on a phone profile.
- *Owner:* from the ⓘ bubble bug and the preview menus — 24 Dec
