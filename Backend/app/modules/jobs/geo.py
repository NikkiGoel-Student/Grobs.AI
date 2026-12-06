"""
Countries of a job's free-text location (Q7.3): "Bangalore, Karnataka" -> {"IN"}, "Remote - United States" -> {"US"},
"Remote, Global" -> {"*"} (anyone, anywhere), "Hybrid" -> set() (unknown). Word lists, no network, no guessing beyond them.
"""
import re
import unicodedata
from typing import Dict, Set

ANYWHERE = "*"

COUNTRIES: Dict[str, str] = {
    "IN": "India", "US": "United States", "GB": "United Kingdom", "IE": "Ireland", "DE": "Germany", "FR": "France", "NL": "Netherlands",
    "ES": "Spain", "PT": "Portugal", "IT": "Italy", "CH": "Switzerland", "AT": "Austria", "BE": "Belgium", "SE": "Sweden", "NO": "Norway",
    "DK": "Denmark", "FI": "Finland", "PL": "Poland", "CZ": "Czech Republic", "RO": "Romania", "GR": "Greece", "EE": "Estonia", "LT": "Lithuania",
    "CA": "Canada", "MX": "Mexico", "BR": "Brazil", "AR": "Argentina", "CO": "Colombia", "CL": "Chile", "AU": "Australia", "NZ": "New Zealand",
    "SG": "Singapore", "JP": "Japan", "KR": "South Korea", "CN": "China", "HK": "Hong Kong", "TW": "Taiwan", "ID": "Indonesia", "MY": "Malaysia",
    "PH": "Philippines", "TH": "Thailand", "VN": "Vietnam", "AE": "United Arab Emirates", "SA": "Saudi Arabia", "IL": "Israel", "TR": "Turkey",
    "EG": "Egypt", "ZA": "South Africa", "NG": "Nigeria", "KE": "Kenya", "PK": "Pakistan", "BD": "Bangladesh", "LK": "Sri Lanka", "NP": "Nepal", "RS": "Serbia", "UA": "Ukraine", "HU": "Hungary",
}

_ALIASES = {
    "IN": "india bharat bangalore bengaluru mumbai bombay delhi new delhi ncr noida gurgaon gurugram hyderabad pune chennai madras kolkata calcutta "
          "ahmedabad jaipur chandigarh kochi cochin coimbatore indore lucknow nagpur thiruvananthapuram trivandrum mysore mysuru vadodara surat "
          "bhubaneswar visakhapatnam sonipat sonepat faridabad ghaziabad mohali karnataka maharashtra telangana tamil nadu haryana kerala gujarat "
          "rajasthan uttar pradesh west bengal andhra pradesh madhya pradesh punjab odisha goa",
    "US": "united states usa u.s. u.s.a. america san francisco new york nyc new york city seattle austin boston chicago los angeles washington d.c. "
          "denver atlanta miami dallas houston san jose palo alto mountain view menlo park sunnyvale redwood city oakland berkeley portland "
          "bellevue redmond irvine d.c. philadelphia pittsburgh san diego salt lake city raleigh nashville minneapolis detroit phoenix las vegas brooklyn manhattan "
          "california texas florida massachusetts illinois colorado georgia virginia oregon arizona michigan minnesota ohio utah "
          "north carolina pennsylvania new jersey",
    "GB": "united kingdom uk u.k. great britain england scotland wales london manchester edinburgh cambridge oxford bristol leeds glasgow belfast",
    "IE": "ireland dublin cork galway", "DE": "germany deutschland berlin munich münchen hamburg frankfurt cologne köln stuttgart düsseldorf",
    "FR": "france paris lyon marseille toulouse nantes lille bordeaux île-de-france ile-de-france", "NL": "netherlands nederland holland amsterdam rotterdam utrecht the hague eindhoven noord-holland",
    "ES": "spain españa madrid barcelona valencia seville", "PT": "portugal lisbon lisboa porto", "IT": "italy italia milan milano rome roma turin",
    "CH": "switzerland schweiz suisse zurich zürich geneva genève basel lausanne bern", "AT": "austria vienna wien", "BE": "belgium brussels antwerp",
    "SE": "sweden stockholm gothenburg malmö malmo", "NO": "norway oslo", "DK": "denmark copenhagen", "FI": "finland helsinki", "PL": "poland warsaw kraków krakow wroclaw",
    "CZ": "czech republic czechia prague", "RO": "romania bucharest", "GR": "greece athens", "EE": "estonia tallinn", "LT": "lithuania vilnius",
    "CA": "canada toronto vancouver montreal montréal ottawa calgary waterloo ontario british columbia quebec", "MX": "mexico mexico city guadalajara",
    "BR": "brazil brasil são paulo sao paulo rio de janeiro", "AR": "argentina buenos aires", "CO": "colombia bogotá bogota medellín medellin", "CL": "chile santiago",
    "AU": "australia sydney melbourne brisbane perth canberra", "NZ": "new zealand auckland wellington", "SG": "singapore",
    "JP": "japan tokyo osaka kyoto", "KR": "south korea korea seoul", "CN": "china beijing shanghai shenzhen", "HK": "hong kong", "TW": "taiwan taipei",
    "ID": "indonesia jakarta", "MY": "malaysia kuala lumpur", "PH": "philippines manila", "TH": "thailand bangkok", "VN": "vietnam ho chi minh hanoi",
    "AE": "united arab emirates uae dubai abu dhabi", "SA": "saudi arabia riyadh", "IL": "israel tel aviv jerusalem", "TR": "turkey türkiye istanbul ankara",
    "EG": "egypt cairo", "ZA": "south africa johannesburg cape town", "NG": "nigeria lagos", "KE": "kenya nairobi", "PK": "pakistan karachi lahore islamabad",
    "BD": "bangladesh dhaka", "LK": "sri lanka colombo", "NP": "nepal kathmandu", "RS": "serbia belgrade novi sad", "UA": "ukraine kyiv kiev lviv",
    "HU": "hungary budapest",
}
_US_STATES = set("al ak az ar ca co ct de fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc nd oh ok or pa ri sc sd tn tx ut vt va wa wv wi wy dc".split())
_GLOBAL = re.compile(r"\b(?:global|worldwide|anywhere|distributed|international|work from anywhere|fully remote|remote first)\b", re.I)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text or "").lower()).strip()


def _table():
    multi = {
        "IN": ["new delhi", "tamil nadu", "uttar pradesh", "west bengal", "andhra pradesh", "madhya pradesh"],
        "US": ["united states", "san francisco", "new york city", "new york", "los angeles", "washington d.c.", "san jose", "palo alto", "mountain view",
               "menlo park", "redwood city", "salt lake city", "san diego", "las vegas", "north carolina", "new jersey"],
        "GB": ["united kingdom", "great britain"], "NL": ["the hague"], "CZ": ["czech republic"], "CA": ["british columbia"], "MX": ["mexico city"],
        "BR": ["são paulo", "sao paulo", "rio de janeiro"], "AR": ["buenos aires"], "NZ": ["new zealand"], "KR": ["south korea"], "HK": ["hong kong"],
        "MY": ["kuala lumpur"], "VN": ["ho chi minh"], "AE": ["united arab emirates", "abu dhabi"], "SA": ["saudi arabia"], "IL": ["tel aviv"],
        "ZA": ["south africa", "cape town"], "LK": ["sri lanka"],
    }
    phrases = {}
    for code, words in _ALIASES.items():
        rest = " " + words + " "
        for p in multi.get(code, []):
            phrases[p] = code
            rest = rest.replace(" " + p + " ", " ")
        for w in rest.split():
            phrases.setdefault(w, code)
    for code, name in COUNTRIES.items():
        phrases[_norm(name)] = code
    rx = re.compile(r"(?<![\w.])(" + "|".join(re.escape(p) for p in sorted(phrases, key=len, reverse=True)) + r")(?![\w])")
    return phrases, rx


_PHRASE_TO_CODE, _RX = _table()


def countries_of(location: str, remote: bool = False) -> Set[str]:
    """ISO codes named in a job location; {"*"} for a remote job open to anyone; empty when unknown."""
    low = _norm(location)
    found = {_PHRASE_TO_CODE[m.group(1)] for m in _RX.finditer(low)}
    # "Austin, TX": a US state code after a comma; codes that are also country codes (IN, CA, DE…) are ignored
    for m in re.finditer(r",\s*([A-Z]{2})\b", location or ""):
        if m.group(1).lower() in _US_STATES and m.group(1) not in COUNTRIES:
            found.add("US")
    # multi-word names are matched first (the pattern is longest-first), so "new york" is never read as "york"
    if re.search(r"(?<![A-Za-z])US(?![A-Za-z])", location or ""):          # "Remote - US", "US-Remote"
        found.add("US")
    if not found and (remote or "remote" in low or re.fullmatch(r"distributed|anywhere|worldwide", low)) and _GLOBAL.search(low):
        found = {ANYWHERE}
    return found


def country_of_text(text: str) -> str:
    """The first country named in a person's location ("Sonepat, Haryana" -> "IN"); "" when unknown."""
    found = [(m.start(), _PHRASE_TO_CODE[m.group(1)]) for m in _RX.finditer(_norm(text))]
    return min(found)[1] if found else ""
