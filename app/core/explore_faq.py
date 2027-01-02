"""Questions and answers (D-059): written once here, shown in full on the FAQ page and, a few at a
time, under the Explore view whose chart raises them.

Each answer is: plain paragraphs, optionally one figure from SatTrack's own data (agg, app/core/explore_data.py) with a
link into the app, and the published pages the statements come from. Every outside statement was read on its source
page on 29 Nov 2026; nothing here is from general knowledge. Where SatTrack's own rule differs from the published
definition the answer says so. The question set is the owner's (29 Nov 2026); the answers' wording awaits sign-off
(D-059, "Open for the owner").
"""
import html

from app.core.explore_render import GSTAT, GSYN, LOW, MED, TR, VHIGH, _prefix, flt

ESA_ORBITS = ("ESA, Types of orbits", "https://www.esa.int/Enabling_Support/Space_Transportation/Types_of_orbits")
ESA_STATS = ("ESA Space Debris Office, Space Environment Statistics (17 November 2026)",
             "https://sdup.esoc.esa.int/discosweb/statistics/")
ESA_DEBRIS = ("ESA, Space Debris FAQ", "https://www.esa.int/Space_Safety/Space_Debris/FAQ_Frequently_asked_questions")
ESA_KOUROU = ("ESA, Europe's Spaceport",
              "https://www.esa.int/Enabling_Support/Space_Transportation/Europe_s_Spaceport/Europe_s_Spaceport2")
NASA_ODPO = ("NASA Orbital Debris Program Office, Frequently Asked Questions", "https://orbitaldebris.jsc.nasa.gov/faq/")
NASA_ORBITS = ("NASA Earth Observatory, Catalog of Earth Satellite Orbits",
               "https://science.nasa.gov/earth/earth-observatory/catalog-of-earth-satellite-orbits")
NASA_GPS = ("NASA Space Place, How Does GPS Work?", "https://spaceplace.nasa.gov/gps/en/")
NASA_ISS = ("NASA, Spot the Station", "https://www.nasa.gov/spot-the-station/")
OPEN_METEO = ("Weather data by Open-Meteo.com", "https://open-meteo.com/")
NASA_1957 = ("NASA History, Chronology of Sputnik/Vanguard/Explorer Events 1957-58",
             "https://www.nasa.gov/history/sputnik/chronology.html")
GPS_GOV = ("GPS.gov, Space Segment", "https://www.gps.gov/space-segment")
UN_REG = ("United Nations, Convention on Registration of Objects Launched into Outer Space (1974)",
          "https://www.unoosa.org/oosa/en/ourwork/spacelaw/treaties/registration-convention.html")
SPACETRACK = ("USSPACECOM via Space-Track.org", "https://www.space-track.org")
GCAT = ("Jonathan McDowell, General Catalog of Artificial Space Objects (GCAT)", "https://planet4589.org/space/gcat/")
GCAT_ORBITS = ("GCAT, Orbit classes", "https://planet4589.org/space/gcat/web/intro/orbits.html")
CELESTRAK = ("CelesTrak", "https://celestrak.org")
IANA_TZ = ("IANA Time Zone Database (public domain)", "https://www.iana.org/time-zones")
NASA_ODPO_SIZE = ("J. Hostetler and H. Cowardin, Experimentally-Derived Phase Function Approximations in Support of "
                  "the Orbital Debris Program Office (NASA, 2019)", "https://ntrs.nasa.gov/citations/20190033905")
NOAA_WMM = ("NOAA NCEI, World Magnetic Model", "https://www.ncei.noaa.gov/products/world-magnetic-model")
NATURAL_EARTH = ("Natural Earth, 1:10m Populated Places (public domain)",
                 "https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-populated-places/")

# Explore view -> the topic whose questions sit under it, and how many
PAGE_TOPIC = {"orbits": "Orbits", "missions": "What satellites do", "constellations": "What satellites do",
              "launches": "Launches", "countries": "Ownership", "junk": "Space junk", "reentries": "Space junk", "reentries_numbers": "Space junk",
              "systems": "What satellites do"}
PAGE_LIMIT = 4


def _slug(text):
    return "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")


def topics(A):
    """[(topic, [question dict])]. A question is {q, a: [paragraph], fig: (text, link label, href) | None, src: [...]}."""
    n = lambda v: f"{v:,}"
    t = A["totals"]
    rx = A.get("reentries")   # the Re-entries view's figures (D-075), or None
    orb = {r["name"]: r for r in A["orbits"]}
    ow = lambda k: orb.get(k, {}).get("w", 0)
    junk = t["i"] + t["r"] + t["d"]
    working = max(t["w"], 1)
    years = {r["name"]: r["w"] + r["i"] for r in A["years"] if r["name"]}
    latest = max(years) if years else None
    full = latest - 1 if latest and latest - 1 in years else latest   # the last complete year
    then = full - 6 if full and full - 6 in years else None
    country = {r["name"]: r for r in A["countries"]}
    ussr = country.get("USSR")
    top_c = A["countries"][:3]
    top_m = A["missions"][:4]
    cons = A["constellations"][0] if A["constellations"] else None
    oldest = A.get("oldest")
    site = A["sites"][0] if A["sites"] else None
    vehicle = A["vehicles"][0] if A["vehicles"] else None
    classes = [r for r in A["ownership"] if r["w"]][:4]

    def q(question, answer, fig=None, src=()):
        return {"q": question, "a": answer, "fig": fig, "src": list(src)}

    about = [
        q("What does SatTrack show?",
          [f"Every object in Earth orbit that the public catalogue tracks and SatTrack can describe: {n(A['tracked'])} "
           "today. That is working satellites, satellites that have stopped working, used rocket stages and debris.",
           "The tracker draws each one where it is now. The In orbit pages count the same data by owner, mission, "
           "orbit and launch."],
          (f"{n(t['w'])} working satellites, {n(t['i'])} inactive satellites, {n(t['r'])} rocket bodies and "
           f"{n(t['d'])} pieces of debris.", "Open the tracker", TR), [SPACETRACK, GCAT]),
        q("Where does the data come from, and how often is it updated?",
          ["Orbits and the list of tracked objects come from the United States Space Command's public catalogue, "
           "through Space-Track.org. Owners, operators, launch details and whether a satellite still works come from "
           "Jonathan McDowell's General Catalog of Artificial Space Objects. Constellation and satellite system "
           "groupings follow CelesTrak.",
           "SatTrack collects orbits and re-entry forecasts every six hours, and owners, operators and other catalogue "
           "details once a day. The tracker shows the age of each object's orbit data."],
          ("Publishers, licences and credits are listed in full.", "Sources", "/sources"), [SPACETRACK, GCAT, CELESTRAK]),
        q("How accurate are the positions?",
          ["Positions are worked out with the SGP4 model from the latest public element set for each object, updated "
           "every six hours; the tracker shows how old each element set is. They are good for seeing where things "
           "are, and must not be used for conjunction (collision) assessment."], None, [SPACETRACK]),
        q("Can I use SatTrack to predict a collision?",
          ["No. Public element sets must not be used for conjunction (collision) assessment. SatTrack shows where "
           "objects are to a precision suited to a map, not to the precision needed to judge a close approach."],
          None, [SPACETRACK]),
        q("How do I cite a figure from SatTrack?",
          ["Select an object in the tracker and press Cite: it copies a one-line citation naming the sources and "
           "their dates, with a link that opens the object. For a figure from any other page, credit SatTrack with "
           "the date and the publishers listed under Sources."],
          ("The publishers to credit.", "Sources", "/sources"), []),
    ]

    orbits = [
        q("What are the orbit classes?",
          ["SatTrack puts every object in one of five classes by how long one lap of the Earth takes, using the "
           "orbit classes of GCAT and NASA's names for the bands. Low Earth orbit takes under 2 hours 7 minutes "
           "(up to about 2,000 km). Medium Earth orbit takes from 2 hours 7 minutes to 23 hours: the GPS satellites "
           "fly there, taking 12 hours a lap.",
           "The geosynchronous ring takes 23 to 25 hours, about one day. Within it, a geostationary orbit is circular "
           "and directly over the equator, so the satellite does not move relative to the ground; GCAT's rule allows a "
           "tilt of up to 3 degrees. The other geosynchronous orbits are tilted or drifting. Very high Earth orbit "
           "takes longer than 25 hours.",
           "Highly elliptical orbits are not a class of their own. They swing far out and back, so they cross the "
           "bands, and SatTrack counts them by their period; their details say they are highly elliptical."],
          (f"{n(ow(LOW))} working satellites in low Earth orbit, {n(ow(MED))} in medium Earth orbit, "
           f"{n(ow(GSTAT))} geostationary, {n(ow(GSYN))} geosynchronous and {n(ow(VHIGH))} in very high Earth orbit.",
           "See the Orbits view", "/in-orbit/orbits"),
          [NASA_ORBITS, GCAT_ORBITS]),
        q("Why are most satellites in low Earth orbit?",
          ["Being close to the ground has practical advantages. Cameras see more detail, crews can reach a space "
           "station more easily, and communications satellites can work as a constellation, a net of many "
           "satellites that between them cover the whole Earth.",
           "Most of today's total comes from those constellations."],
          (f"{round(100 * ow(LOW) / working)}% of working satellites are in low Earth orbit"
           + (f"; {n(cons['w'])} of them belong to {cons['name']}." if cons else "."),
           "See the Constellations view", "/in-orbit/constellations"), [ESA_ORBITS]),
        q("Why do some satellites appear to stand still?",
          ["A geostationary satellite flies above the equator from west to east and takes 23 hours, 56 minutes and "
           "4 seconds to go round, the same time the Earth takes to turn once. From the ground it stays over one "
           "fixed spot, which is why a satellite dish can point at it without moving."],
          (f"{n(ow(GSTAT))} working satellites are geostationary.", "Show them on the globe",
           html.unescape(flt(orbit=GSTAT))), [ESA_ORBITS, NASA_ORBITS]),
        q("How fast does a satellite travel?",
          ["It depends on height: the higher the orbit, the slower the satellite moves. In low Earth orbit a "
           "satellite travels at about 7.8 km per second and goes round in about 90 minutes; the International "
           "Space Station circles the Earth roughly 16 times a day. At geostationary height one lap takes a day."],
          None, [ESA_ORBITS, NASA_ORBITS]),
        q("What is an orbital period, inclination, apogee and perigee?",
          ["The period is the time one lap of the Earth takes. Inclination is the angle of the orbit to the "
           "equator: 0 degrees stays above the equator and 90 degrees passes over both poles. Apogee is the "
           "highest point of an orbit and perigee the lowest; on a circular orbit they are the same.",
           "The tracker lists all four for any object you select."], None, [NASA_ORBITS, ESA_ORBITS]),
    ]

    uses = [
        q("What are satellites used for?",
          ["SatTrack groups each satellite's purpose into mission categories, taken from the catalogue's own "
           "record of what it was built to do. A satellite can serve more than one."],
          ("The largest today: " + "; ".join(f"{m['name']} ({n(m['w'])} working)" for m in top_m) + ".",
           "See the Missions view", "/in-orbit/missions") if top_m else None, [GCAT]),
        q("What is a constellation, and how is it different from a satellite system?",
          ["A constellation is near-identical satellites working together, such as Starlink. A satellite system is "
           "different satellites working together on one service, such as GPS; a satellite can belong to several, "
           "for example a weather satellite that also carries a search-and-rescue repeater."],
          (f"{len(A['constellations'])} constellations and {len(A['systems'])} satellite systems are in the data.",
           "See the Constellations view", "/in-orbit/constellations"), [CELESTRAK]),
        q("How does satellite navigation work?",
          ["Navigation satellites broadcast their position and the time. A receiver works out how far it is from "
           "four or more of them, and from those distances where it is.",
           "GPS satellites fly in medium Earth orbit at about 20,200 km and circle the Earth twice a day. The "
           "system is designed around 24 satellites in six orbital planes, so that enough are in view anywhere."],
          ("GPS and the other navigation systems can be shown on their own.", "Show GPS on the globe",
           html.unescape(flt(system="GPS"))) if any(s["name"] == "GPS" for s in A["systems"]) else None,
          [NASA_GPS, GPS_GOV]),
        q("Which satellites can I see from the ground?",
          ["The International Space Station is the easiest. It is visible because sunlight reflects off it against "
           "a darker sky, so sightings fall within a few hours of sunrise or sunset. It looks like a very bright "
           "star or an aeroplane crossing the sky, without flashing lights or a change of direction, and moves at "
           "about 28,000 km per hour."],
          ("The station's position now.", "Find the ISS", TR + "#v=1&sat=25544") if 25544 in A["present"] else None,
          [NASA_ISS]),
    ]

    launches = [
        q("How does a satellite get to orbit?",
          ["A rocket carries it above the atmosphere and brings it up to orbital speed, about 7.8 km per second "
           "for low Earth orbit. A satellite bound for geostationary orbit is first placed on a transfer orbit, a "
           "long oval path; when it reaches the top, 35,786 km up, it fires its own engine to make the orbit "
           "circular."],
          (f"The objects in orbit today came from {n(A['launches'])} launches"
           + (f"; the rocket family behind the most is {vehicle['name']} ({n(vehicle['t'])} objects)." if vehicle else "."),
           "See the Launches view", "/launches/left-in-orbit"), [ESA_ORBITS]),
        q("What happens to the rocket afterwards?",
          ["The last stage of a rocket often reaches orbit with its satellite and stays there once its work is "
           "done. The catalogue lists these as rocket bodies. International guidelines ask operators to limit how "
           "long spacecraft and rocket stages remain in low Earth orbit after their missions end."],
          (f"{n(t['r'])} rocket bodies are in orbit.", "Show them on the globe", TR + "?status=All&types=all"),
          [ESA_DEBRIS, NASA_ODPO]),
        q("Where are satellites launched from, and why there?",
          ["Launch sites near the equator have an advantage. The Earth's rotation adds to a rocket's speed, by 460 "
           "metres per second at Europe's Spaceport in French Guiana, and fewer changes are needed to reach "
           "geostationary transfer orbit. Sites are also chosen for safety, in sparsely populated areas."],
          (f"{len(A['sites'])} launch sites appear in the data"
           + (f"; {site['name']} has launched the most objects still in orbit ({n(site['n'])})." if site else "."),
           "See the Launches view", "/launches/left-in-orbit"), [ESA_KOUROU]),
    ]

    debris = [
        q("What counts as space junk?",
          ["NASA defines orbital debris as any human-made object orbiting Earth that no longer serves a useful "
           "purpose. ESA's definition is similar: all non-functional artificial objects in Earth orbit, including "
           "fragments.",
           "In SatTrack that is three kinds of object: inactive satellites, rocket bodies and debris."],
          (f"{n(junk)} of the {n(A['tracked'])} objects SatTrack tracks are space junk.", "Show space junk on the globe",
           TR + "?status=All&types=all"), [NASA_ODPO, ESA_DEBRIS]),
        q("How much of it is there?",
          ["Far more than can be tracked. Surveillance networks routinely track objects larger than about 10 cm. "
           "ESA's statistical model estimates 1.5 million debris objects between 1 cm and 10 cm, and 230 million "
           "between 1 mm and 1 cm. ESA puts the total mass of all objects in Earth orbit at more than 17,600 tonnes.",
           "SatTrack shows only tracked objects that the public catalogue publishes orbits for, so its count is "
           "lower than the totals ESA and NASA report."],
          (f"{n(t['i'])} inactive satellites, {n(t['r'])} rocket bodies and {n(t['d'])} pieces of debris.",
           "See everything in orbit", "/in-orbit"), [ESA_STATS, NASA_ODPO]),
        q("What is a rocket body?",
          ["A used rocket stage left in orbit after delivering its satellite. Space-Track classes every object as "
           "a payload, a rocket body or debris, and SatTrack uses that class as it stands."],
          (f"{n(t['r'])} rocket bodies are in orbit.", "See the Launches view", "/launches/left-in-orbit"),
          [SPACETRACK, NASA_ODPO]),
        q("Does debris ever come down?",
          ["Yes, and how soon depends on height. Below 600 km debris normally falls back within several years. At "
           "800 km it often takes centuries, and above 1,000 km a thousand years or more.",
           "Small tracked objects re-enter almost daily and moderate-sized ones about once a week. Most debris "
           "does not survive the heat of re-entry; what does is most likely to fall into an ocean or a sparsely "
           "populated area."],
          ((f"{n(rx['recent_count'])} tracked objects came down in the last 12 months, about {rx['recent_count'] / 365:.1f} a day "
            "(GCAT).", "See the Re-entries view", "/re-entries/numbers") if rx and "recent_count" in rx else None),
          [NASA_ODPO, ESA_DEBRIS] + ([GCAT] if rx and "recent_count" in rx else [])),
        q("When is a satellite \"inactive\"?",
          ["A satellite's status comes from GCAT, which records whether it is believed to be still operating. "
           "SatTrack shows a satellite as inactive when GCAT no longer lists it as operating, and treats every "
           "object Space-Track classes as a rocket body or debris as inactive, whatever the status record says."],
          (f"{n(t['i'])} satellites are inactive.", "Show space junk on the globe", TR + "?status=All&types=all"),
          [GCAT, SPACETRACK]),
        q("What is the difference between working, still transmitting and silent?",
          ["GCAT records two things separately: whether a satellite is believed to be still operating, and whether "
           "it is believed to be still transmitting. A working satellite is still operating. A satellite can stop "
           "operating and keep transmitting. A silent one does neither. SatTrack shows both records, with the "
           "dates GCAT gives."],
          (f"{n(A.get('still_transmitting', 0))} satellites have stopped operating but still transmit.", None, None),
          [GCAT]),
    ]

    ownership = [
        q("Who owns the satellites in orbit?",
          ["Each object's owning country comes from Space-Track (USSPACECOM), with GCAT filling in where "
           "Space-Track lists Soviet and Russian objects together (as CIS) or the owner as to be decided (TBD). The "
           "operator, and whether the owner is commercial, civil government, defence or academic, come from GCAT."],
          ("By country: " + "; ".join(f"{c['name']} ({n(c['t'])} objects)" for c in top_c) + "."
           + (" Working satellites by kind of owner: " + "; ".join(f"{c['name']} {n(c['w'])}" for c in classes) + "."
              if classes else ""), "See the Countries view", "/in-orbit/countries"), [SPACETRACK, GCAT]),
        q("Why does an object have more than one owner?",
          ["Some satellites are joint projects between countries or organisations, and the catalogue records every "
           "owner. International law expects this: where two or more states launch an object together, the "
           "Registration Convention has them decide between them which one registers it."],
          (f"{n(A.get('two_countries', 0))} objects have owners in two countries, and {n(A.get('several_orgs', 0))} "
           "have more than one owning organisation.", "See Missions and operators", "/in-orbit/missions"), [UN_REG, GCAT]),
    ]
    if ussr:
        ownership.append(q(
            "Why does the USSR still own objects?",
            ["Space-Track lists Soviet and Russian objects together, as CIS. For those, SatTrack takes the owner "
             "from GCAT, which records it as it was when the object was launched, and does not reassign it. Objects "
             "launched by the Soviet Union stay listed under the USSR, separately from those of the Russian "
             "Federation."],
            (f"{n(ussr['t'])} objects are listed under the USSR"
             + (f", {n(ussr['w'])} of them working satellites." if ussr["w"] else "; none is a working satellite."),
             "Show them on the globe", html.unescape(flt(owner="USSR", status="All", types="all"))), [GCAT]))

    history = [
        q("What was the first satellite?",
          ["Sputnik 1, launched by the USSR on 4 October 1957. It weighed 83.6 kg. It is no longer in orbit."],
          None, [NASA_1957]),
    ]
    if oldest:
        y, m, d = oldest["launched"][:10].split("-")
        month = ("January February March April May June July August September October November December".split())[int(m) - 1]
        history.append(q(
            "What is the oldest object still in orbit?",
            [f"In SatTrack's data it is {oldest['name'].title()}, launched on {int(d)} {month} {y}: no satellite in "
             "the catalogue has an earlier launch date."],
            ("Its position now.", f"Find {oldest['name'].title()}", f"{TR}#v=1&sat={oldest['satcat_id']}"),
            [NASA_1957, SPACETRACK]))
    if then:
        history.append(q(
            "How quickly is the number of satellites growing?",
            ["Quickly, and mostly because of large constellations. ESA counts about 28,840 satellites placed in "
             "orbit since 1957, of which about 19,770 are still in space."],
            (f"Of the satellites in orbit today, {n(years[full])} were launched in {full}, against {n(years[then])} "
             f"in {then}.", "See the Launches view", "/launches/left-in-orbit"), [ESA_STATS]))

    # The pass predictor (roadmap 7.1, D-081). The answers state SatTrack's own rules (static/passes/passes_core.js);
    # the one outside statement, when the station can be seen, is from NASA's Spot the Station page, read 7 Dec 2026.
    # Worth looking up's brightness is D-084's estimate (GCAT's size, NASA ODPO's method), shown in words since D-150.
    passes = [
        q("How does SatTrack predict passes?",
          ["Your browser works out where the satellite will be every few seconds for the coming days, from the "
           "latest public orbit data and the standard SGP4 model. A pass is the time it spends above the angle you "
           "choose: 10, 20 or 40 degrees above your horizon.",
           "Nothing is worked out on SatTrack's server: the Passes page does it on your device."],
          ("What's worth looking up tonight or in the next few days, or any satellite's passes for up to 10 days.",
           "Open Passes", "/passes"), [SPACETRACK]),
        q("Why can I only see some passes?",
          ["Satellites don't make light. NASA says space station sightings come within a few hours of sunrise or "
           "sunset, when the Sun reflects off the station and it stands out against the darker sky.",
           "SatTrack calls a pass visible when three things hold together for at least half a minute: the satellite "
           "is above your chosen angle, the Sun is at least 6 degrees below your horizon, and the satellite is in "
           "sunlight, not in the Earth's shadow. A pass can fade in mid-sky: that is the satellite entering the "
           "shadow. A small satellite can count as visible and still be too faint to see without binoculars: "
           "\"Worth looking up\" leaves those out."],
          None, [NASA_ISS]),
        q("How does \"Worth looking up\" choose satellites?",
          ["It shows the space stations, always included and listed first, plus the satellites bright enough to "
           "see easily on that pass.",
           "How bright a satellite looks is estimated from its size in GCAT, Jonathan McDowell's catalogue, with "
           "the method NASA's Orbital Debris Program Office uses to turn brightness into size (Hostetler and "
           "Cowardin, 2019), run the other way. Big satellites and rocket stages come out bright, small ones faint. "
           "It is approximate, so SatTrack says it in words, beside the stars you can compare it with. Open a pass to see "
           "the number, called the magnitude: the smaller it is, the brighter the satellite."],
          None, [GCAT, NASA_ODPO_SIZE]),
        q("How bright will a pass be?",
          ["The words on a pass say how bright the satellite looks, by comparing it with something in the sky, such as the "
           "North Star. They also count in the stars beside them: a faint satellite loses two or more.",
           "\"Brightness not known\" means the catalogue has no size for the satellite. Such a pass has three stars at most.",
           "The space stations have no estimate, because the size on record is of one part only. NASA calls the "
           "International Space Station the third brightest object in the sky."],
          None, [GCAT, NASA_ISS]),
        q("Where does the cloud forecast come from?",
          ["From Open-Meteo, a weather service, and only if you press \"Show the cloud forecast\". Your browser then asks it "
           "directly and sends your place, rounded to about 10 km. SatTrack never sees it.",
           "It covers the next 7 days, hour by hour. Turn it off at any time beside the forecast."],
          ("Tonight's passes, and the cloud for each.", "Open Passes", "/passes"), [OPEN_METEO]),
        q("What does \"All satellites\" show?",
          ["Every object SatTrack tracks, not only the bright ones, with only the passes you could see: the sky "
           "dark enough and the satellite lit by the Sun. With so many satellites, it covers tonight or the next "
           "3 days.",
           "Many will be too faint to see without binoculars. For the ones you can see easily, use \"Worth "
           "looking up\"."],
          None, [SPACETRACK]),
        q("How accurate are the pass times?",
          ["Usually within a few seconds for the next day or two. Orbits change: the thin air slows low satellites "
           "and some fire their engines, so passes more than 3 days ahead may shift by a few minutes. Each list "
           "shows the time of the orbit data it used, and SatTrack's data is refreshed several times a day.",
           "The predictions are for looking up, and must not be used for conjunction (collision) assessment."],
          None, [SPACETRACK]),
        q("Does SatTrack know where I am?",
          ["No. The place you choose stays in your browser. It is rounded to 0.01 degrees, about 1 km, before it is "
           "used, and it is never sent to SatTrack's server or put in a link. It is saved on your device only if "
           "you tick \"Remember on this device\"; untick it and it is removed.",
           "The one exception is the cloud forecast, if you ask for it: your browser sends your place, to about 10 km, to "
           "Open-Meteo, a weather service.",
           "\"My location\" asks your browser, which asks you first. A shared Passes link carries the satellite, "
           "never the place."]),
        q("What do the stars on a pass mean?",
          ["Every visible pass gets one star. It gets one more for each of these: its highest point is at least "
           "20 degrees above the horizon; at least 40 degrees; at least 60 degrees; it is visible for at least "
           "3 minutes. Five stars is a long pass that goes nearly overhead.",
           "A faint satellite then loses stars: two if it needs a dark sky, three if it is too faint for a town sky. One that needs "
           "binoculars or a telescope always has one star. If its brightness isn't known, it has three stars at most. Space stations keep "
           "the stars they earn.",
           "Cloud isn't counted: it has its own line on each pass if you ask for the forecast."]),
        q("Where does the \"rough guess from your time zone\" come from?",
          ["Your browser reports your device's time zone, such as Europe/London, without asking for any "
           "permission. The public IANA Time Zone Database lists a principal place with coordinates for each zone, "
           "and SatTrack suggests that place. It is a rough guess: one zone can cover a whole country.",
           "Place names such as \"near Leeds\" and the big-city buttons come from Natural Earth's public list of "
           "about 7,300 cities and towns. SatTrack names the nearest one within 100 km, in your browser."],
          None, [IANA_TZ, NATURAL_EARTH]),
        q("How does Look now know which way I'm facing?",
          ["It reads your phone's compass and tilt sensors, the ones a compass app uses. An iPhone asks your "
           "permission first. A compass points to magnetic north, so SatTrack adds the difference from true north "
           "at your place, worked out from NOAA's World Magnetic Model. If the compass is unsure it asks you to wave "
           "the phone in a figure of 8. How far up you are pointing comes from gravity, which phones measure well.",
           "With no compass (a laptop, or permission refused), north is at the top and you tap the way you are "
           "facing. The readings stay in your browser, like your place. The sensors only work on a secure (https) "
           "page."],
          None, [NOAA_WMM]),
    ]

    return [("About SatTrack", about), ("Orbits", orbits), ("What satellites do", uses), ("Launches", launches),
            ("Space junk", debris), ("Ownership", ownership), ("Seeing satellites pass", passes),
            ("A short history", history)]


def _qa(item, first=False):
    esc = html.escape
    body = "".join(f"<p>{esc(p)}</p>" for p in item["a"])
    if item["fig"]:
        text, label, href = item["fig"]
        link = f' <a href="{esc(href)}">{esc(label)}</a>' if href else ""
        body += f'<p class="inapp"><span class="inlab">In SatTrack today</span> {esc(text)}{link}</p>'
    if item["src"]:
        body += '<p class="cite">Sources: ' + "; ".join(
            f'<a href="{esc(u)}" target="_blank" rel="noopener noreferrer">{esc(t)}</a>' for t, u in item["src"]) + ".</p>"
    return (f'<details class="qa" id="q-{_slug(item["q"])}"{" open" if first else ""}><summary>{esc(item["q"])}</summary>'
            f'<div class="ans">{body}</div></details>')


def render_faq(A):
    """The FAQ page: a list of topics, each opening its questions."""
    ts = topics(A)
    # each topic's heading is a button that opens and closes its questions (assets/09_explore.js)
    main = "".join(
        f'<section class="topic" id="t-{_slug(t)}"><h2><button type="button" class="thead" aria-expanded="false">'
        f'<span>{html.escape(t)}<small>{len(qs)} questions</small></span><i aria-hidden="true"></i></button></h2>'
        f'<div class="tbody">' + "".join(_qa(x) for x in qs) + "</div></section>" for t, qs in ts)
    return _prefix('<div class="frame"><div class="page faqpage"><h1 class="ptitle">Frequently asked questions</h1>'
                   '<p class="plede">Short answers with their sources, and the figure from SatTrack\'s own data where '
                   'there is one.</p>'
                   f'<div class="faqtools"><button type="button" class="openall" aria-pressed="false">Open all</button></div>'
                   f'<div class="faqmain">{main}</div>'
                   "</div></div>")


def page_questions(A, view):
    """The few questions shown under one Explore view ('' when the view has none)."""
    topic = PAGE_TOPIC.get(view)
    qs = dict(topics(A)).get(topic, [])[:PAGE_LIMIT]
    if not qs:
        return ""
    return _prefix(f'<section class="pagefaq" aria-label="Questions about this page"><h2>Questions about this page</h2>'
                   + "".join(_qa(x) for x in qs)
                   + f'<p class="morefaq"><a href="/faq">More questions and answers</a></p></section>')


def with_questions(A, views):
    """views ({view: html} from explore_render.render) with each view's questions added inside its page, plus 'faq'."""
    out = dict(views)
    for view, fragment in views.items():
        extra = page_questions(A, view)
        if extra and fragment.endswith("</div></div>"):
            out[view] = fragment[:-len("</div></div>")] + extra + "</div></div>"
    out["faq"] = render_faq(A)
    return out
