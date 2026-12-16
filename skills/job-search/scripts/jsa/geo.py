"""Small offline gazetteer: countries, aliases, major cities, and region membership.

Used to read free-text job locations ("Remote - EMEA", "Dubai, UAE", "Anywhere in LATAM").
It is deliberately compact; unknown places fall through to "unknown" rather than being guessed.
Country codes are ISO 3166-1 alpha-2. Region codes are the keys of REGION_PATTERNS.
"""
from __future__ import annotations

import re

# Region phrase -> region code. Order matters: longer/more specific phrases first.
REGION_PATTERNS: list[tuple[str, str]] = [
    (r"middle east (and|&) north africa|\bmena\b", "MENA"),
    (r"north(ern)? africa", "NORTH_AFRICA"),
    (r"sub-?saharan africa", "AFRICA"),
    (r"middle east", "MIDDLE_EAST"),
    (r"\bgcc\b|gulf (region|countries|cooperation)|arabian gulf", "GCC"),
    (r"\bemea\b", "EMEA"),
    (r"european union|\beu\b|\beea\b", "EU"),
    (r"europe", "EUROPE"),
    (r"africa", "AFRICA"),
    (r"latin america|\blatam\b|south america|central america", "LATAM"),
    (r"north america", "NORTH_AMERICA"),
    (r"\bamericas\b", "AMERICAS"),
    (r"asia[- ]pacific|\bapac\b", "APAC"),
    (r"\basia\b", "ASIA"),
    (r"oceania|australasia", "OCEANIA"),
]

WORLDWIDE = r"worldwide|anywhere|\bglobal(ly)?\b|all countries|any country|any location|international|work from anywhere"

# code: (name, alias regex (case-insensitive, may be ""), case-sensitive alias regex, cities regex, regions)
_C = {
    # MENA / GCC
    "EG": ("Egypt", r"egypt", "", r"cairo|giza|alexandria|new cairo|nasr city|maadi|heliopolis|smart village|6th of october|sheikh zayed|new administrative capital|mansoura|tanta|assiut|ismailia", ["MENA", "NORTH_AFRICA", "AFRICA", "MIDDLE_EAST", "EMEA"]),
    "SA": ("Saudi Arabia", r"saudi|\bksa\b|kingdom of saudi", "", r"riyadh|jeddah|jiddah|dammam|khobar|dhahran|neom|makkah|mecca|madinah|medina", ["MENA", "GCC", "MIDDLE_EAST", "EMEA"]),
    "AE": ("United Arab Emirates", r"\buae\b|united arab emirates|emirates", "", r"dubai|abu dhabi|sharjah|ajman|ras al khaimah", ["MENA", "GCC", "MIDDLE_EAST", "EMEA"]),
    "QA": ("Qatar", r"qatar", "", r"doha", ["MENA", "GCC", "MIDDLE_EAST", "EMEA"]),
    "KW": ("Kuwait", r"kuwait", "", "", ["MENA", "GCC", "MIDDLE_EAST", "EMEA"]),
    "BH": ("Bahrain", r"bahrain", "", r"manama", ["MENA", "GCC", "MIDDLE_EAST", "EMEA"]),
    "OM": ("Oman", r"\boman\b", "", r"muscat", ["MENA", "GCC", "MIDDLE_EAST", "EMEA"]),
    "JO": ("Jordan", r"\bjordan\b", "", r"amman", ["MENA", "MIDDLE_EAST", "EMEA"]),
    "LB": ("Lebanon", r"lebanon", "", r"beirut", ["MENA", "MIDDLE_EAST", "EMEA"]),
    "IQ": ("Iraq", r"\biraq\b", "", r"baghdad|erbil|basra", ["MENA", "MIDDLE_EAST", "EMEA"]),
    "PS": ("Palestine", r"palestin", "", r"ramallah", ["MENA", "MIDDLE_EAST", "EMEA"]),
    "MA": ("Morocco", r"morocco", "", r"casablanca|rabat|marrakesh|tangier", ["MENA", "NORTH_AFRICA", "AFRICA", "EMEA"]),
    "TN": ("Tunisia", r"tunisia", "", r"\btunis\b|sfax", ["MENA", "NORTH_AFRICA", "AFRICA", "EMEA"]),
    "DZ": ("Algeria", r"algeria", "", r"algiers", ["MENA", "NORTH_AFRICA", "AFRICA", "EMEA"]),
    "LY": ("Libya", r"libya", "", r"tripoli", ["MENA", "NORTH_AFRICA", "AFRICA", "EMEA"]),
    "TR": ("Turkey", r"turkey|t[uü]rkiye", "", r"istanbul|ankara|izmir", ["EUROPE", "MIDDLE_EAST", "EMEA"]),
    "IL": ("Israel", r"israel", "", r"tel aviv|jerusalem|haifa", ["MIDDLE_EAST", "EMEA"]),
    "PK": ("Pakistan", r"pakistan", "", r"karachi|lahore|islamabad", ["ASIA", "APAC"]),
    # Sub-Saharan Africa
    "NG": ("Nigeria", r"nigeria", "", r"lagos|abuja", ["AFRICA", "EMEA"]),
    "KE": ("Kenya", r"kenya", "", r"nairobi", ["AFRICA", "EMEA"]),
    "ZA": ("South Africa", r"south africa", "", r"johannesburg|cape town|durban|pretoria", ["AFRICA", "EMEA"]),
    "GH": ("Ghana", r"ghana", "", r"accra", ["AFRICA", "EMEA"]),
    "ET": ("Ethiopia", r"ethiopia", "", r"addis ababa", ["AFRICA", "EMEA"]),
    "RW": ("Rwanda", r"rwanda", "", r"kigali", ["AFRICA", "EMEA"]),
    # Europe
    "GB": ("United Kingdom", r"united kingdom|great britain|england|scotland|wales", r"\bUK\b|\bU\.K\.", r"london|manchester|edinburgh|cambridge|oxford|bristol|birmingham|leeds|glasgow", ["EUROPE", "EMEA"]),
    "IE": ("Ireland", r"ireland", "", r"dublin|cork|galway", ["EUROPE", "EU", "EMEA"]),
    "DE": ("Germany", r"germany|deutschland", "", r"berlin|munich|m[uü]nchen|hamburg|frankfurt|cologne|k[oö]ln|stuttgart", ["EUROPE", "EU", "EMEA"]),
    "FR": ("France", r"france", "", r"paris|lyon|toulouse|marseille|nice", ["EUROPE", "EU", "EMEA"]),
    "NL": ("Netherlands", r"netherlands|holland", "", r"amsterdam|rotterdam|utrecht|eindhoven|the hague", ["EUROPE", "EU", "EMEA"]),
    "BE": ("Belgium", r"belgium", "", r"brussels|antwerp|ghent", ["EUROPE", "EU", "EMEA"]),
    "ES": ("Spain", r"spain|espa[nñ]a", "", r"madrid|barcelona|valencia|seville|malaga", ["EUROPE", "EU", "EMEA"]),
    "PT": ("Portugal", r"portugal", "", r"lisbon|porto", ["EUROPE", "EU", "EMEA"]),
    "IT": ("Italy", r"italy|italia", "", r"milan|rome|turin|bologna", ["EUROPE", "EU", "EMEA"]),
    "CH": ("Switzerland", r"switzerland", "", r"zurich|z[uü]rich|geneva|basel|lausanne", ["EUROPE", "EMEA"]),
    "AT": ("Austria", r"austria", "", r"vienna|wien", ["EUROPE", "EU", "EMEA"]),
    "SE": ("Sweden", r"sweden", "", r"stockholm|gothenburg|malm[oö]", ["EUROPE", "EU", "EMEA"]),
    "NO": ("Norway", r"norway", "", r"oslo|bergen", ["EUROPE", "EMEA"]),
    "DK": ("Denmark", r"denmark", "", r"copenhagen|aarhus", ["EUROPE", "EU", "EMEA"]),
    "FI": ("Finland", r"finland", "", r"helsinki|espoo", ["EUROPE", "EU", "EMEA"]),
    "PL": ("Poland", r"poland|polska", "", r"warsaw|krak[oó]w|wroc[lł]aw|gda[nń]sk", ["EUROPE", "EU", "EMEA"]),
    "CZ": ("Czechia", r"czech", "", r"prague|brno", ["EUROPE", "EU", "EMEA"]),
    "RO": ("Romania", r"romania", "", r"bucharest|cluj", ["EUROPE", "EU", "EMEA"]),
    "GR": ("Greece", r"greece", "", r"athens|thessaloniki", ["EUROPE", "EU", "EMEA"]),
    "HU": ("Hungary", r"hungary", "", r"budapest", ["EUROPE", "EU", "EMEA"]),
    "UA": ("Ukraine", r"ukraine", "", r"kyiv|kiev|lviv", ["EUROPE", "EMEA"]),
    "EE": ("Estonia", r"estonia", "", r"tallinn", ["EUROPE", "EU", "EMEA"]),
    "CY": ("Cyprus", r"cyprus", "", r"limassol|nicosia", ["EUROPE", "EU", "EMEA"]),
    "MT": ("Malta", r"malta", "", r"valletta", ["EUROPE", "EU", "EMEA"]),
    "RS": ("Serbia", r"serbia", "", r"belgrade", ["EUROPE", "EMEA"]),
    # Americas
    "US": ("United States", r"united states|\busa\b", r"\bUS\b|\bU\.S\.", r"new york|nyc|san francisco|bay area|seattle|austin|boston|chicago|los angeles|denver|atlanta|washington,? d\.?c|miami|palo alto|mountain view|california|texas", ["NORTH_AMERICA", "AMERICAS"]),
    "CA": ("Canada", r"canada", "", r"toronto|vancouver|montreal|ottawa|calgary|waterloo", ["NORTH_AMERICA", "AMERICAS"]),
    "MX": ("Mexico", r"mexico|m[eé]xico", "", r"guadalajara|monterrey|ciudad de m", ["LATAM", "NORTH_AMERICA", "AMERICAS"]),
    "BR": ("Brazil", r"brazil|brasil", "", r"s[aã]o paulo|rio de janeiro|belo horizonte|curitiba", ["LATAM", "AMERICAS"]),
    "AR": ("Argentina", r"argentina", "", r"buenos aires|c[oó]rdoba", ["LATAM", "AMERICAS"]),
    "CO": ("Colombia", r"colombia", "", r"bogot[aá]|medell[ií]n", ["LATAM", "AMERICAS"]),
    "CL": ("Chile", r"\bchile\b", "", r"santiago", ["LATAM", "AMERICAS"]),
    "PE": ("Peru", r"\bperu\b", "", r"\blima\b", ["LATAM", "AMERICAS"]),
    "UY": ("Uruguay", r"uruguay", "", r"montevideo", ["LATAM", "AMERICAS"]),
    "CR": ("Costa Rica", r"costa rica", "", r"san jos[eé]", ["LATAM", "AMERICAS"]),
    # Asia-Pacific
    "IN": ("India", r"\bindia\b", "", r"bangalore|bengaluru|hyderabad|pune|mumbai|delhi|gurgaon|gurugram|noida|chennai|kolkata", ["ASIA", "APAC"]),
    "SG": ("Singapore", r"singapore", "", "", ["ASIA", "APAC"]),
    "JP": ("Japan", r"japan", "", r"tokyo|osaka|kyoto", ["ASIA", "APAC"]),
    "KR": ("South Korea", r"south korea|korea", "", r"seoul|busan", ["ASIA", "APAC"]),
    "CN": ("China", r"\bchina\b", "", r"beijing|shanghai|shenzhen|hangzhou|guangzhou", ["ASIA", "APAC"]),
    "HK": ("Hong Kong", r"hong kong", "", "", ["ASIA", "APAC"]),
    "TW": ("Taiwan", r"taiwan", "", r"taipei", ["ASIA", "APAC"]),
    "PH": ("Philippines", r"philippines", "", r"manila|cebu|makati", ["ASIA", "APAC"]),
    "VN": ("Vietnam", r"vietnam|viet nam", "", r"hanoi|ho chi minh", ["ASIA", "APAC"]),
    "ID": ("Indonesia", r"indonesia", "", r"jakarta|bali", ["ASIA", "APAC"]),
    "MY": ("Malaysia", r"malaysia", "", r"kuala lumpur", ["ASIA", "APAC"]),
    "TH": ("Thailand", r"thailand", "", r"bangkok", ["ASIA", "APAC"]),
    "BD": ("Bangladesh", r"bangladesh", "", r"dhaka", ["ASIA", "APAC"]),
    "LK": ("Sri Lanka", r"sri lanka", "", r"colombo", ["ASIA", "APAC"]),
    "AU": ("Australia", r"australia", "", r"sydney|melbourne|brisbane|perth|adelaide|canberra", ["OCEANIA", "APAC"]),
    "NZ": ("New Zealand", r"new zealand", "", r"auckland|wellington", ["OCEANIA", "APAC"]),
}

COUNTRIES = {code: {"name": v[0], "regions": v[4]} for code, v in _C.items()}


def _compile(code: str) -> tuple[re.Pattern | None, re.Pattern | None]:
    name, alias, cs_alias, cities, _ = _C[code]
    ci = "|".join(p for p in (alias, cities) if p)
    return (re.compile(ci, re.I) if ci else None, re.compile(cs_alias) if cs_alias else None)


_COMPILED = {code: _compile(code) for code in _C}
_REGION_COMPILED = [(re.compile(p, re.I), code) for p, code in REGION_PATTERNS]
_WORLDWIDE = re.compile(WORLDWIDE, re.I)


def country_name(code: str) -> str:
    return COUNTRIES.get(code.upper(), {}).get("name", code)


def regions_of(code: str) -> set[str]:
    return set(COUNTRIES.get(code.upper(), {}).get("regions", []))


def find_countries(text: str) -> list[str]:
    """ISO codes of countries (or their major cities) mentioned in text, in order of first mention."""
    hits = []
    for code, (ci, cs) in _COMPILED.items():
        positions = []
        if ci and (m := ci.search(text)):
            positions.append(m.start())
        if cs and (m := cs.search(text)):
            positions.append(m.start())
        if positions:
            hits.append((min(positions), code))
    return [c for _, c in sorted(hits)]


def find_regions(text: str) -> list[str]:
    found = []
    for pat, code in _REGION_COMPILED:
        if pat.search(text) and code not in found:
            found.append(code)
    # "North Africa" also matches the generic "africa" pattern; that is fine (broader region).
    return found


def is_worldwide(text: str) -> bool:
    return bool(_WORLDWIDE.search(text or ""))


def resolve_place(token: str) -> set[str]:
    """Expand an ISO code or region code from user config into a set of ISO country codes."""
    t = token.strip().upper()
    if t in COUNTRIES:
        return {t}
    return {c for c, v in COUNTRIES.items() if t in v["regions"]}
