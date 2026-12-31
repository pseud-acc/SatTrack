# D-151 US satellite filings on the site: a page in Data, and what each fleet has asked for

**Status:** Proposed: the owner chose the design from the mock-ups on 31 Dec 2026; awaiting their look at the preview and the PR
**Date:** 2026-12-31 · **PRs:** part 1 the field and the Data page (`feature/fcc-filings-data`), part 2 the Fleets pages (`feature/fcc-filings-pages`)
**Component:** pipeline (`int__fcc__fleet_or_single_satellite`, `fct__fcc_application`), dataset `fcc_filings` (five fields added, and two in each notice), `app/core/fcc_filings.py`,
`app/core/fcc_filings_page.py`, `static/pages/fcc_filings.js`, `app/core/fleet_filings.py`, `static/pages/fleet_filings.js` · **Tier:** light (contained; the fields are additive)

Builds on D-140 (the FCC's notices) and D-146 (the FCC's filing system). It changes one line of D-146: "No fleet flag", because one can now be worked
out by rule for some filings and left empty for the rest.

## Context
The data has been in the open API since D-140, with no page to read it on. The owner's words over five rounds of mock-ups: SatTrack should be a "one stop
shop" for US space filings; the planned fleets page holds fleets only, with single requests easy to reach; always a visual plus a number; filings credited
on the Sources page. The picks exported from round 5 on 31 Dec 2026:

- colour: yes (a pale, nearly clear blue inside a blue edge means allowed and not flying yet, everywhere)
- settled points: no answer given, built as drawn
- way in: A (a card on the site's own card surface, with the hint)
- list: A (the standard card in a drawer, from "Download or use in code")
- rule: B (three buttons: All, Fleets, Single satellites)

## Decision
### The field
1. `fcc_fleet_or_single_satellite` is `fleet`, `single_satellite` or null, with `fcc_fleet_or_single_satellite_basis` naming the rule that answered. The first
   rule that applies wins: a count of two or more satellites, or of one, read by D-140; a geostationary orbit in the filing's own orbit field; a count in the words;
   the word constellation or non-geostationary system; a geostationary position in the words; a new request that names one craft.
2. **47 CFR 25.114 is why no single field answers it.** One application may cover one satellite or a whole constellation, so the filing kind does not say.
   A geostationary satellite is filed for one position, which is why that orbit means a single satellite.
3. A filing that says nothing takes the answer of the other filings under the same FCC call sign, only when they all agree.
4. **Unknown stays unknown**, is counted on the page ("in neither group: nothing in them says") and is never guessed. There is no hand list.
5. Emails and US phone numbers inside a filing's description are replaced before the file is written. Contacts were never published (D-146).

### Outcomes of rulings, and orders the FCC replaces
D-140 read no outcome from a ruling, because its sentences are worded too freely. The first preview showed the cost: the list said "Company not given ... No
outcome given" for SpaceX's one million satellites while the Fleets pages said it was partly approved.
- **A ruling's outcome, date and company are read only from its grant stamp**, the form page whose facts stand behind printed labels: the file numbers after
  "ICFS File No(s):", the outcome in capitals, "Licensee/Grantee:", and "Action Date:" (or "Adopted:" when that is blank). No label, no value. Sentences are
  still never read for an outcome, so an order without a stamp (DA 26-1221, DA 26-398, the Globalstar and Iridium transfers) gives none.
- **An erratum that rescinds document X and reissues it as Y** puts Y in force and marks X as replaced, when both are held and all three name the same file
  number. The decision keeps its first date, from the reissued order's own "Action Date:", and the day of the reissue is a field of its own.
- A filing with no outcome that a ruling names ("Adopted:" at its top) says so and links the order, in place of "No outcome given".
- Measured on the 431 filings: seven orders have a stamp, covering 17 filings. Three filings gained a company (18 without one, now 15) and four an outcome (80 "No outcome given",
  now 76), and 12 more now point to the order that names them. Every value read from a stamp was checked against its order by eye; for the 13 filings that a list of decisions also
  covers, stamp and list agree on the outcome every time.

### The page `/data/fcc_filings`
6. It keeps the order of every dataset page. Two things differ, as picked: the rows are a list to search and narrow, because the FCC's words are what
   people come for, and "Get this data" is the standard card opened from one button.
7. Every filter is in the address and the server writes the answer, so it works without scripts, a link can be shared, and the downloads hold exactly
   the rows shown.
8. **An outcome is shown only when the FCC's own list of decisions, or a ruling's grant stamp, gives one.** The filing system's codes have no published meaning (D-146), so such a filing
   says "No outcome given" with the system's own word for its state. "Pending" is shown as still with the FCC.
9. The dyno holds the file once, compressed, plus a compressed index of what the list shows. With 7,300 made-up filings the index keeps under 1 MB and
   needs 16 MB for a quarter of a second while it is built; a search needs 11 MB for under 0.1 s.
10. With no filings file the page says so and the rest of the site is as before.
11. A description that is only a pointer ("See narrative.", "See Exhibit A.") is told by its words and reads "The description is in a document attached to the
    filing." The exact words stay in the row's bubble and in the downloads.

### The Fleets pages (part 2)
12. **A way in on `/fleets`**: a card with what the filings are, the two ways into them, and one switch. The switch is on to begin with, and one choice, kept in the
    browser, applies to the main page and every fleet's page. Fleets with a request, or with new satellites allowed, say so on their row.
13. **`/fleets/planned` holds fleets only**, one bar each on one ruler, with everything working today marked on it. Its buttons lead to the single-satellite
    requests and to all filings. The numbers are never added up. From 1,024 px the pressed fleet's details are beside the bars, below that under its bar.
14. **A fleet's page has a tower**: what flies, what it may fly, what it has asked for, each floor to one scale with its label level. A floor more than three
    times all the others together is drawn torn and says it is not to scale.
15. **A company is matched to a fleet by rule, never by a list**, by the first of: an FCC document that `fleet_facts` cites for one fleet and that names one company; the
    company's exact name in the words `fleet_facts` quotes for one fleet; the same name as an operator in the operators' dataset; the same FCC registration
    number as a company already matched. No match, no line on a row: the request is still on the planned page and in the list.
16. **Allowed** comes from `fleet_facts`: the US licence steps count as one network, by the largest; another approval is added when it has a number of satellites and every
    date to fly them by is ahead, or names a request for a new system. Sharing a date with a licence step means it is already inside it.
17. **Asked for** is a request for a new fleet, with a number, that neither the FCC's lists, a ruling's grant stamp, the filing system nor `fleet_facts` says is decided.
18. **An order the FCC replaced** is cited by the one in force: where `fleet_facts` cites a document the filings say was replaced, the page says "reissued" with the day and
    links the new one, and the words quoted are given as the first version's. A test holds the list and the Fleets pages to the same answer on every decided filing.

What the mock-ups showed that is left out, because it was typed in by hand and no source we read gives it as data: the 14,988 Starlink satellites whose decision was
put off (it is only in the words of DA 26-36), project names, heights asked for, and the lines from the FCC's "approved space stations" list, which is a file someone has to
download. Kuiper's tower is one allowed floor of 7,736, with both dates, in place of two floors.

## Options not taken
| Option | Why not |
|---|---|
| A list of fleets kept by hand | Against the rule on unattended, deterministic data; wrong the day after it is written |
| Count a filing with no answer as a single satellite | A guess, and wrong for many: a change to a constellation's licence often says nothing |
| Send all rows to the browser and filter there | About 12 MB at full size; a page of 30 rows is 29 KB compressed |
| Match companies to fleets by a list | The same objection; the four rules match SpaceX, Amazon, OneWeb, Planet, HawkEye 360, BlackSky, Kineis and Eutelsat today |
| Work the field out in the app | The downloads and the API would not have it |

## What is not known yet
The rule was measured on 431 real filings: 354 from the notices and 133 read from the filing system. It sorts 101 as fleets and 105 as single satellites and leaves 225
unknown. **How it does on the full filing system is not known** until the catch-up of D-146 ends. To measure it:
`select fcc_fleet_or_single_satellite, fcc_fleet_or_single_satellite_basis, count(*) from marts.fct__fcc_application group by all`, then read ten filings of each basis.

## Revisit when
- A company with a request and a fleet stays unmatched for long: Globalstar's own filings are, until one of its file numbers or registration numbers is in the data.
- The measurement above finds a basis that is wrong more than about one time in twenty, or leaves most filings unknown.
- The FCC publishes the number of satellites, or what its codes mean.
- An applicant turns out to be a private person: names of applicants are the public record, but the owner may prefer to leave those out.
