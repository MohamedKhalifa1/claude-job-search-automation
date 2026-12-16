"""Location and work-authorization eligibility, separate from the fit score.

Status (strongest to weakest):
  eligible     - the candidate can take the job as described.
  conditional  - eligible only if a stated condition holds (sponsorship, entity/EOR in the candidate's country, ...).
  unknown      - the listing does not say enough; verify before investing effort.
  ineligible   - an explicit restriction or the candidate's own preferences rule it out (see `category`).

Silence never becomes "eligible": missing information maps to "unknown".
"Remote" is never assumed to mean "worldwide".
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from . import geo

REMOTE_WORDS = r"\bremote\b|work from home|\bwfh\b|telecommut|distributed team|fully distributed"
NARROW_REGIONS = {"MENA", "NORTH_AFRICA", "MIDDLE_EAST", "GCC", "LATAM", "NORTH_AMERICA", "OCEANIA"}
# Broad regions: employers frequently hire only where they have a legal entity inside them.
BROAD_REGIONS = {"EMEA", "EUROPE", "EU", "AMERICAS", "APAC", "ASIA", "AFRICA"}

NO_SPONSOR = (r"\b(no|not|unable to|cannot|can't|won't|will not|do not|don't)\b( be able to)?( currently)? "
              r"(offer|provide|support|sponsor)\w*( any)?( work)? ?(visa )?(sponsor\w*)?|without (visa )?sponsorship|"
              r"sponsorship (is )?not (available|offered|provided)")
SPONSOR_YES = (r"visa sponsorship (is )?(provided|available|offered|included)|(we|will) sponsor|sponsorship available|"
               r"relocation (package|support|assistance|allowance|provided)|work (visa|permit) (provided|included|sponsored)")
LOCAL_ONLY = (r"local candidates only|only (candidates|applicants) (currently )?(based|residing|located) in|"
              r"(must|should) (hold|have|possess) (a )?(valid )?(local )?(residence|residency|work) (visa|permit)|"
              r"transferable (iqama|visa)")
NATIONALS = (r"\b(saudi|emirati|qatari|kuwaiti|omani|bahraini|egyptian|jordanian|us|u\.s\.|american|british|uk|german|french|"
             r"canadian|australian|indian)\s+(nationals?|citizens?)( only)?\b|\bnationals only\b|saudi[sz]ation|emirati[sz]ation|"
             r"\bfor (saudis|emiratis|qataris|kuwaitis)\b|citizenship (is )?required|must be a (\w+ ){0,2}citizen")
CLEARANCE = r"security clearance|clearance required|active (secret|top secret|ts/sci)|\bts/sci\b"
AUTH_IN = r"(authori[sz]ed|eligible|legally (able|permitted)|right) to work in ([\w\s.,/&-]{2,60})|work authori[sz]ation (in|for) ([\w\s.,/&-]{2,60})"
RESIDE_IN = r"(must|should|need to|required to) (reside|be located|be based|live|be residing|be physically located) in ([\w\s.,/&()-]{2,60})"

NATIONALITY_TO_ISO = {"saudi": "SA", "emirati": "AE", "qatari": "QA", "kuwaiti": "KW", "omani": "OM", "bahraini": "BH",
                      "egyptian": "EG", "jordanian": "JO", "us": "US", "u.s.": "US", "american": "US", "british": "GB",
                      "uk": "GB", "german": "DE", "french": "FR", "canadian": "CA", "australian": "AU", "indian": "IN",
                      "saudis": "SA", "emiratis": "AE", "qataris": "QA", "kuwaitis": "KW"}

LANGS = {"english": "en", "arabic": "ar", "german": "de", "french": "fr", "spanish": "es", "portuguese": "pt",
         "italian": "it", "dutch": "nl", "turkish": "tr", "japanese": "ja", "mandarin": "zh", "chinese": "zh",
         "hindi": "hi", "russian": "ru", "polish": "pl", "korean": "ko", "hebrew": "he", "urdu": "ur", "swedish": "sv"}
LEVELS = {"basic": 1, "conversational": 2, "intermediate": 2, "professional": 3, "business": 3, "working": 3,
          "fluent": 4, "advanced": 4, "c1": 4, "c2": 5, "native": 5, "bilingual": 5}


@dataclass
class Eligibility:
    status: str
    category: str = ""          # for ineligible/conditional: authorization | preference | listing
    countries: list = field(default_factory=list)
    regions: list = field(default_factory=list)
    remote: bool = False
    location_rank: int = 9      # 1 home country, 2.. relocation targets, 5 remote, 9 other/unknown
    reasons: list = field(default_factory=list)
    flags: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text or "", re.I) is not None


def _expand(countries: list[str], regions: list[str]) -> set[str]:
    out = set(countries)
    for r in regions:
        out |= geo.resolve_place(r)
    return out


def _candidate(cfg: dict) -> dict:
    c = (cfg or {}).get("candidate", {})
    home = (c.get("home_country") or "").upper()
    auths = {code for x in c.get("work_authorizations", []) for code in geo.resolve_place(x)} | ({home} if home else set())
    reloc_order: list[str] = []
    for tok in c.get("willing_to_relocate_to", []):
        for code in sorted(geo.resolve_place(tok)):
            if code not in reloc_order:
                reloc_order.append(code)
    return {"home": home, "auths": auths, "reloc": reloc_order,
            "citizenships": {x.upper() for x in c.get("citizenships", [])} or ({home} if home else set()),
            "needs_sponsor": c.get("needs_sponsorship_elsewhere", True),
            "home_city": (c.get("home_city") or "").lower(),
            "relocate_within": c.get("relocate_within_country", True),
            "languages": {k.lower(): v.lower() for k, v in (c.get("languages") or {}).items()},
            "clearance": bool(c.get("has_security_clearance", False))}


def _flags(text: str, cand: dict, desc_text: str = "") -> list[str]:
    flags = []
    if _has(r"\b(pst|pdt|est|edt|cst|cdt|mst)\b|us time ?zones?|overlap with (the )?(us|north america|americas)|americas hours", text):
        flags.append("time zone: overlap with US hours requested - check against your time zone")
    if _has(r"\bcontract(or)?\b|freelance|\bb2b\b|fixed[- ]term|independent contractor", text):
        flags.append("employment type: contract/freelance - check payroll, benefits and tax handling")
    if _has(r"\beor\b|employer of record|\bdeel\b|remote\.com|oyster", text):
        flags.append("hiring via contractor/EOR platform mentioned - cross-border hiring may be possible")
    if _has(r"immediate joiners?|(based|located|residing) in [\w\s]{2,25} (is )?preferred|local candidates preferred", text):
        flags.append("preference for locally-based or immediate joiners - lowers odds for remote/relocating applicants")
    if _has(SPONSOR_YES, text):
        flags.append("visa sponsorship / relocation support mentioned")
    # Language requirements vs the candidate's stated levels. Only the description is scanned (location lists
    # such as "French Polynesia; Russian Federation" are not language requirements), and a bare mention counts
    # only with language context ("Spanish speaker", "speak German", "French is a plus").
    level = r"native|fluent|fluency|bilingual|advanced|business|professional|working|c1|c2|excellent|strong"
    for name, code in LANGS.items():
        m = re.search(rf"\b({level})\b[\w\s,/&-]{{0,25}}\b{name}\b|\b{name}\b[\w\s-]{{0,15}}\b(native|fluent|fluency|c1|c2|proficien\w*)\b",
                      desc_text, re.I)
        mention = m or re.search(rf"\b{name}\b\s+(language|speakers?|speaking|skills?|is (a plus|required|a must|mandatory))|"
                                 rf"\b(speak|speaks|speaking|spoken|written)\b(\s+and\s+(spoken|written))?\s+(\w+\s+){{0,2}}{name}\b", desc_text, re.I)
        if not mention:
            continue
        words = (m.group(0) if m else "").lower()
        need = 4 if re.search(r"native|fluent|fluency|bilingual|c1|c2|excellent|advanced|proficien", words) else \
            3 if re.search(r"business|professional|working|strong", words) else 0
        have = LEVELS.get(cand["languages"].get(code, ""), 0)
        if need and have < need:
            flags.append(f"language: {name.title()} at {'fluent' if need == 4 else 'professional'} level requested"
                         f" (profile: {cand['languages'].get(code, 'not stated')}) - gap to address or confirm")
        elif not need and code not in cand["languages"] and code != "en":
            flags.append(f"language: {name.title()} mentioned (not in profile)")
    return flags


def classify(location: str = "", title: str = "", description: str = "", arrangement: str = "",
             restrictions: list[str] | None = None, cfg: dict | None = None) -> Eligibility:
    """Classify one listing for the configured candidate.

    `restrictions` is an explicit allowed-country/region list provided by a structured feed (empty = none stated).
    """
    cand = _candidate(cfg or {})
    home, loc = cand["home"], (location or "").strip()
    desc = f"{title}\n{description}"
    every = f"{loc}\n{arrangement}\n{desc}"
    remote = arrangement.lower() == "remote" or _has(REMOTE_WORDS, f"{arrangement} {loc}")
    onsite_words = _has(r"hybrid|on-?site|in[- ]office", arrangement)
    if onsite_words:
        remote = remote and not _has(r"hybrid|on-?site", arrangement)
    countries, regions = geo.find_countries(loc), geo.find_regions(loc)
    flags = _flags(every, cand, desc)

    def out(status, reasons, category="", rank=9):
        return Eligibility(status, category, countries, regions, remote, rank, reasons, flags)

    if not home:
        return out("unknown", ["candidate.home_country not configured - cannot judge eligibility"], "listing")

    def rank_for(code: str) -> int:
        if code == home:
            return 1
        if code in cand["reloc"]:
            return 2 + min(cand["reloc"].index(code), 2)
        return 9

    # 1. Explicit restrictions written in the listing text.
    m = re.search(NATIONALS, desc, re.I)
    if m:
        nat = NATIONALITY_TO_ISO.get((m.group(1) or "").lower())
        if not nat:
            nat_countries = geo.find_countries(m.group(0)) or countries[:1]
            nat = nat_countries[0] if nat_countries else ""
        if not nat or nat not in cand["citizenships"]:
            return out("ineligible", [f"citizenship/nationality restriction: '{m.group(0).strip()}'"], "authorization", rank_for(nat) if nat else 9)
    if _has(CLEARANCE, desc) and not cand["clearance"]:
        return out("ineligible", ["security clearance required (not in profile)"], "authorization")
    m = re.search(AUTH_IN, desc, re.I)
    if m:
        target = m.group(3) or m.group(5) or ""
        req = _expand(geo.find_countries(target), geo.find_regions(target))
        if req and not (req & cand["auths"]):
            if _has(SPONSOR_YES, desc):
                return out("conditional", [f"requires work authorization in {target.strip()[:40]}; listing mentions sponsorship"], "authorization", 9)
            return out("ineligible", [f"requires existing work authorization in {target.strip()[:40]}"], "authorization")
    m = re.search(RESIDE_IN, desc, re.I)
    if m:
        target = m.group(3)
        req = _expand(geo.find_countries(target), geo.find_regions(target))
        if req and home not in req and not geo.is_worldwide(target):
            return out("ineligible", [f"must reside in {target.strip()[:40]}"], "authorization")
    job_countries_not_authorised = [c for c in countries if c not in cand["auths"]]
    if _has(LOCAL_ONLY, desc) and countries and home not in countries and job_countries_not_authorised:
        return out("ineligible", ["listing requires existing local residency/visa"], "authorization", rank_for(countries[0]))

    # 2. Structured allowed-location list from a feed.
    if restrictions:
        joined = "; ".join(restrictions)
        if geo.is_worldwide(joined):
            return out("eligible", ["feed: open worldwide"], rank=5)
        allowed = _expand(geo.find_countries(joined), geo.find_regions(joined))
        if home in allowed:
            return out("eligible", [f"feed lists {geo.country_name(home)} (or its region) among allowed locations"], rank=5 if remote else 1)
        return out("ineligible", [f"allowed locations exclude {geo.country_name(home)}: {joined[:80]}"], "authorization")

    # 3. Remote listings.
    if remote:
        if not countries and not regions:
            if geo.is_worldwide(loc) or _has(r"(work|hire|hiring) from anywhere|remote[- ]first.{0,40}(worldwide|globally)", desc):
                return out("eligible", ["remote, open worldwide"], rank=5)
            if _has(rf"{geo.country_name(home)}", desc):
                return out("eligible", [f"remote; listing mentions {geo.country_name(home)}"], rank=5)
            return out("unknown", ["remote, but no location policy stated - confirm hiring in your country (payroll/EOR)"], "listing", 5)
        allowed = _expand(countries, regions)
        if home in countries:
            return out("eligible", [f"remote within {geo.country_name(home)}"], rank=1)
        if home in allowed:
            via_narrow = bool(set(regions) & NARROW_REGIONS & geo.regions_of(home))
            if via_narrow:
                return out("eligible", [f"remote open to {', '.join(regions)}"], rank=5)
            return out("conditional", [f"remote {', '.join(regions)}: broad regions are often limited to countries where the employer has an entity - confirm {geo.country_name(home)} (or EOR) is supported"], "authorization", 5)
        if allowed & cand["auths"]:
            return out("conditional", [f"remote restricted to {loc[:60]}; you hold authorization there but residency may be required"], "authorization", 5)
        return out("ineligible", [f"remote restricted to: {loc[:80]}"], "authorization")

    # 4. On-site / hybrid / unspecified.
    if not countries:
        if not loc:
            return out("unknown", ["location not stated - verify on the original listing"], "listing")
        if geo.is_worldwide(loc):
            return out("unknown", [f"location '{loc[:40]}' is ambiguous for an on-site role"], "listing")
        return out("unknown", [f"unrecognised location '{loc[:40]}' - check manually"], "listing")
    if home in countries:
        if cand["home_city"] and cand["home_city"] not in loc.lower() and not cand["relocate_within"]:
            return out("conditional", [f"in {geo.country_name(home)} but not in {cand['home_city'].title()}; you said you won't relocate within the country"], "preference", 1)
        return out("eligible", [f"located in {geo.country_name(home)}"], rank=1)

    job = countries[0]
    name = geo.country_name(job)
    in_prefs = job in cand["reloc"]
    if not in_prefs:
        return out("ineligible", [f"on-site/hybrid in {name}, outside your relocation preferences"], "preference", 9)
    if job in cand["auths"] or not cand["needs_sponsor"]:
        return out("eligible", [f"on-site in {name}; you are authorised to work there"], rank=rank_for(job))
    if _has(NO_SPONSOR, desc):
        return out("ineligible", [f"on-site in {name} and the listing says no visa sponsorship"], "authorization", rank_for(job))
    if _has(SPONSOR_YES, desc):
        return out("eligible", [f"on-site in {name}; listing offers visa/relocation support"], rank=rank_for(job))
    return out("conditional", [f"on-site in {name}: needs employer visa sponsorship + relocation - confirm before investing effort"], "authorization", rank_for(job))
