"""Words, numbers and dates for the fleets' full pages (app/core/fleet_profile_pages.py): small, pure helpers.
static/viewer/fleet_profile.js has the same few for the rows it adds."""
import datetime as dt
import html
import math
from urllib.parse import urlparse

esc = html.escape
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
YEAR = 365.25

SITES = {"Baykonur": "Baikonur", "NIIP-5": "Baikonur", "GIK-5": "Baikonur", "Canaveral": "Cape Canaveral", "CC": "Cape Canaveral",
         "KSC": "Kennedy", "Vandenberg": "Vandenberg, California", "VSFBS": "Vandenberg, California", "VS": "Vandenberg, California",
         "Kourou": "French Guiana", "CSG": "French Guiana", "Tanegashima": "Tanegashima, Japan", "TNSC": "Tanegashima, Japan",
         "Hainan CLS": "Hainan", "Wenchang": "Hainan", "Wallops I": "Virginia", "MARS": "Virginia", "Wallops MARS": "Virginia",
         "Sriharikota": "Sriharikota, India", "SHAR": "Sriharikota, India", "Vostochniy": "Vostochny", "VOST": "Vostochny",
         "Kirimati": "Odyssey platform, Pacific", "Yasniy": "Yasny, Russia", "East China Sea": "At sea, China",
         "Huang Hai": "At sea, China", "Yangjiang": "At sea, China", "Starbase": "Starbase, Texas", "Taiyuan": "Taiyuan, China",
         "TYSC": "Taiyuan, China", "Jiuquan": "Jiuquan, China", "JQ": "Jiuquan, China", "Xichang": "Xichang, China",
         "Mahia": "Mahia, New Zealand", "MAHIA": "Mahia, New Zealand"}
OPERATORS = {"USSF SSC": "US Space Force", "PLA ASF": "China’s military space force", "EU SPA": "European Union", "VVKO VKS": "Russian military",
             "Resehetnev ISS": "Reshetnev, Russia", "CNSA": "China", "SSST": "Shanghai Spacecom", "Kuiper Systems": "Amazon",
             "OneWeb": "Eutelsat OneWeb", "NOAA": "NOAA, US", "GSFC": "NASA", "ESA": "European Space Agency",
             "Copernicus": "European Union", "NUSS": "Japan’s Cabinet Office", "DMCii": "DMCii, UK", "INMARSAT-Ltd": "Inmarsat",
             "SES Sat. Leasing": "SES", "EutelsatSA": "Eutelsat", "Intelsat SA (US)": "Intelsat"}
# operators known here by a code, by the name GCAT gives the organisation
OPERATOR_TITLES = {"USSF SSC": "US Space Force", "PLA ASF": "China’s military space force", "VVKO VKS": "Russian Aerospace Forces",
                   "SSST": "Shanghai Spacecom", "Intelsat SA (US)": "Intelsat", "EutelsatSA": "Eutelsat", "Astra (GB)": "SES O3b",
                   "MO RF": "Russian Ministry of Defence", "ZLZB?": "China’s Strategic Support Troops (likely)", "CNSA": "China National Space Administration",
                   "SDA": "Space Development Agency (SDA)", "ASI": "Italian Space Agency (ASI)", "ESA": "European Space Agency (ESA)",
                   "GSFC": "NASA Goddard", "TASA": "Taiwan Space Agency (TASA)", "EU SPA": "EU Agency for the Space Programme",
                   "G. Cehui dili": "China’s mapping bureau", "NRO": "National Reconnaissance Office (NRO)", "STTs": "Special Technology Center",
                   "URUGUS S.A.": "Satellogic", "ISRO": "Indian Space Research Organization (ISRO)", "SAST": "Shanghai Academy of Space Technology",
                   "CAST": "Chinese Academy of Space Technology", "Guoxing": "ADA Space (Guoxing)"}
# how far north a tilt reaches, in places people know
REACH = ((0, "the equator"), (13, "Chennai"), (19, "Mumbai"), (28, "the Canary Islands"), (31, "Cairo"), (33.5, "Casablanca"),
         (38, "Athens"), (42, "Rome"), (43.3, "Marseille"), (47, "Zurich"), (48.8, "Paris"), (51.4, "London"), (53, "Dublin"),
         (55.5, "Edinburgh"), (60, "Oslo"), (64, "Reykjavik"), (69.3, "Tromsø"), (78, "Svalbard"))
COMPASS = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")


def num(value):
    return f"{round(value):,}"


def signed(value):
    return "no change" if value == 0 else f"+{num(value)}" if value > 0 else f"−{num(-value)}"


def pl(count, one, many=None):
    return f"{num(count)} {one if count == 1 else many or one + 's'}"


def trim(value, places=1):
    """A number to `places`, without a trailing .0."""
    return f"{value:.{places}f}".rstrip("0").rstrip(".") if places else num(value)


def day(text):
    """"28 Dec 2026", "Dec 2026" or "2026", as exact as the date given."""
    if len(text) < 7:
        return text
    month = MONTHS[int(text[5:7]) - 1]
    return f"{month} {text[:4]}" if len(text) < 10 else f"{int(text[8:10])} {month} {text[:4]}"


def as_date(text):
    """The date, a month's middle or a year's middle for one less exact."""
    return dt.date.fromisoformat(text if len(text) >= 10 else f"{text}-15" if len(text) == 7 else f"{text}-07-01")


def years_between(a, b):
    return (as_date(b) - as_date(a)).days / YEAR


def hours(minutes):
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h" + (f" {minutes % 60} min" if minutes % 60 else "")


def period(minutes):
    return f"{round(minutes)} minutes" if minutes < 120 else f"{trim(minutes / 60)} hours"


def weight(tonnes):
    if tonnes < 1:
        return f"{num(tonnes * 1000)} kg"
    return f"{tonnes:.1f} tonnes" if tonnes < 100 else f"{num(round(tonnes / 10) * 10)} tonnes"


def share(percent):
    return "under 0.1" if percent < .1 else trim(percent) if percent < 1 else str(round(percent))


def percent_of_day(value):
    """Never rounded up to a whole day: 99.7 is 99, not 100."""
    return trim(value) if 0 < value < 10 else str(math.floor(value))


def lower_first(text):
    return text[:1].lower() + text[1:]


def rocket(name):
    """GCAT's rocket in the words people use: "Chang Zheng 6A" is Long March 6A; the upper stage after "/" is dropped."""
    name = (name or "").replace("Chang Zheng", "Long March").replace("Yinli", "Gravity")
    head, _, stage = name.partition("/")
    if stage.startswith(("YZ-", "HAPS", "SVS", "DM-2", "Briz-M")):
        name = head
    return "Falcon 9" if name == "Falcon" else name


def site(name):
    return SITES.get(name, name) if name else "Not recorded yet"


def reach(tilt):
    return 180 - tilt if tilt > 90 else tilt


def reach_name(tilt):
    r = reach(tilt)
    return "both poles" if r >= 80 else [name for at, name in REACH if at <= r + .6][-1]


def compass(azimuth):
    return COMPASS[round(azimuth / 45) % 8]


def brightness(magnitude):
    return ("bright" if magnitude <= 3 else "easy to see in a dark sky" if magnitude <= 4.5
            else "faint, needs a dark sky" if magnitude <= 6 else "too faint without binoculars")


def source_name(url):
    host = (urlparse(url).hostname or "source").removeprefix("www.")
    return "company filing" if host.endswith("sec.gov") else "US regulator" if host.endswith("fcc.gov") else host


def link(url, words=None, **attrs):
    more = "".join(f' {k}="{esc(v)}"' for k, v in attrs.items())
    return f'<a href="{esc(url)}" target="_blank" rel="noopener"{more}>{esc(words or source_name(url))}</a>'
