"""User configuration: defaults, loading, validation.

The config file is <data dir>/config.json. Every key is optional; missing keys fall back to DEFAULTS,
which are deliberately conservative (search-only mode, no auto-submit, small limits).
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path

from . import geo
from .paths import TEMPLATES_DIR, sub

MODES = ("search_only", "prepare_review", "authorized_apply")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
FREQUENCIES = ("once", "daily", "weekdays", "weekly", "custom")

DEFAULTS: dict = {
    "schema_version": 1,
    "candidate": {
        "home_country": "",              # ISO 3166-1 alpha-2, e.g. "EG", "DE", "BR"
        "home_city": "",
        "timezone": "",                  # IANA name, e.g. "Africa/Cairo"
        "work_authorizations": [],       # ISO codes where the candidate may already work
        "needs_sponsorship_elsewhere": True,
        "willing_to_relocate_to": [],    # ISO codes and/or region codes (GCC, EU, ...)
        "relocate_within_country": True,
        "career_start": "",              # "YYYY-MM" of first relevant full-time role (optional)
        "years_experience": None,        # explicit override (number)
        "languages": {},                 # {"en": "fluent", "ar": "native"}
    },
    "targets": {
        "titles": [],                    # e.g. ["AI Engineer", "Registered Nurse"]
        "title_keywords": [],            # extra words that make a title relevant
        "title_exclude": [],             # words that make a title irrelevant (e.g. "intern", "principal")
        "seniority": [],                 # entry | junior | mid | senior | lead | executive
        "employment_types": ["full-time"],
        "arrangements": ["remote", "hybrid", "onsite"],
        "industries_prefer": [],
        "industries_avoid": [],
        "companies_avoid": [],
        "dealbreakers": [],              # free text the analyst checks, e.g. "no night shifts"
    },
    "compensation": {
        "currency": "USD",               # currency of the floors below
        "monthly_floor": {"home": None, "relocation": None, "remote": None},
        "fx_to_target": {},              # e.g. {"EGP": 0.0204} = 1 EGP in floor currency; user-maintained
    },
    "mode": "search_only",
    "limits": {
        "max_jobs_reviewed_per_session": 25,
        "max_applications_prepared_per_session": 3,
        "max_submissions_per_day": 3,
        "max_submissions_per_week": 10,
        "week_starts_on": "mon",
    },
    "authorization_policy": {
        "submit_requires_per_application_approval": True,
        "auto_submit_allowed": False,
        "auto_submit_min_class": "strong",
        "auto_submit_portals": [],       # e.g. ["greenhouse", "lever"]; only used if auto_submit_allowed
        "granted": None,                 # {"date": "YYYY-MM-DD", "words": "<user's own words>"} - required for auto-submit
        "allowed_profile_fields": ["name", "email", "phone", "city", "country", "linkedin", "github", "portfolio"],
        "never_share": ["national_id", "passport_number", "date_of_birth", "bank_details", "religion",
                        "marital_status", "health", "current_salary"],
    },
    "session": {
        "minutes": 45,
        "allocation": {"discover": 0.20, "verify_rank": 0.25, "prepare": 0.40, "track_report": 0.15},
        "wrapup_reserve_minutes": 5,
    },
    "schedule": {
        "enabled": False,
        "timezone": "",
        "frequency": "weekdays",
        "days": ["mon", "tue", "wed", "thu", "fri"],
        "start": "19:00",
        "minutes": 45,
        "backend": "none",               # none | claude-code-cron | desktop | cloud-routine | os-scheduler
    },
    "sources": {
        "max_age_days": 30,
        "remotive_categories": [],
        "remoteok_tags": [],
        "himalayas_queries": [],
        "greenhouse_boards": [],
        "lever_companies": [],
        "ashby_boards": [],
        "workable_accounts": [],
        "smartrecruiters_companies": [],
    },
    "notifications": {"session_report_file": True, "email_draft": False},
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def config_path() -> Path:
    return sub("config.json")


def load(path: Path | None = None) -> dict:
    path = path or config_path()
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return _merge(DEFAULTS, raw)


def exists() -> bool:
    return config_path().exists()


def preferences_hash(cfg: dict) -> str:
    """Hash of the parts of the config that change which jobs are suitable.

    Stored on skipped listings so they are revisited only when preferences change.
    """
    relevant = {k: cfg.get(k) for k in ("candidate", "targets", "compensation")}
    return hashlib.sha1(json.dumps(relevant, sort_keys=True).encode()).hexdigest()[:12]


def title_matches(title: str, cfg: dict) -> bool:
    """True if a listing title is plausibly relevant. Empty targets -> everything matches."""
    t = cfg["targets"]
    words = [w for w in t.get("titles", []) + t.get("title_keywords", []) if w]
    low = (title or "").lower()
    if any(re.search(rf"\b{re.escape(x.lower())}\b", low) for x in t.get("title_exclude", []) if x):
        return False
    if not words:
        return True
    for w in words:
        w = w.lower().strip()
        if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", low):   # whole words: "rag" must not match "storage"
            return True
        # 3+ word targets: all words present in any order ("Backend AI Engineer" ~ "AI Backend Engineer").
        # Two-word targets need the exact phrase, otherwise "AI Engineer" would match "iOS Engineer - AI Evaluator".
        toks = [x for x in re.findall(r"[a-z0-9+#.]+", w) if len(x) > 1 or x in {"ai", "ml"}]
        if len(toks) >= 3 and all(re.search(rf"\b{re.escape(x)}\b", low) for x in toks):
            return True
    return False


def validate(cfg: dict) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors block automation; warnings are shown to the user."""
    errors, warnings = [], []
    c, lim, sch, pol = cfg["candidate"], cfg["limits"], cfg["schedule"], cfg["authorization_policy"]

    if cfg["mode"] not in MODES:
        errors.append(f"mode must be one of {MODES}, got {cfg['mode']!r}")
    hc = (c.get("home_country") or "").upper()
    if not hc:
        warnings.append("candidate.home_country is empty: location eligibility will be 'unknown' for most listings")
    elif hc not in geo.COUNTRIES:
        warnings.append(f"candidate.home_country {hc!r} is not in the built-in gazetteer; eligibility will rely on explicit mentions only")
    for tok in c.get("willing_to_relocate_to", []) + c.get("work_authorizations", []):
        if not geo.resolve_place(tok):
            warnings.append(f"unrecognised place code {tok!r} (use ISO-2 country codes or region codes like GCC, EU, EMEA)")
    if c.get("career_start") and not re.fullmatch(r"\d{4}-\d{2}", c["career_start"]):
        errors.append("candidate.career_start must be YYYY-MM")

    for k in ("max_jobs_reviewed_per_session", "max_applications_prepared_per_session",
              "max_submissions_per_day", "max_submissions_per_week"):
        v = lim.get(k)
        if not isinstance(v, int) or v < 0:
            errors.append(f"limits.{k} must be a non-negative integer")
    if isinstance(lim.get("max_submissions_per_day"), int) and isinstance(lim.get("max_submissions_per_week"), int) \
            and lim["max_submissions_per_day"] > lim["max_submissions_per_week"]:
        warnings.append("daily submission limit exceeds the weekly limit; the weekly limit will bind")
    if lim.get("week_starts_on") not in DAYS:
        errors.append(f"limits.week_starts_on must be one of {DAYS}")

    alloc = cfg["session"].get("allocation", {})
    total = sum(alloc.values()) if alloc else 0
    if alloc and abs(total - 1.0) > 0.01:
        warnings.append(f"session.allocation sums to {total:.2f}; it will be normalised to 1.0")
    if not isinstance(cfg["session"].get("minutes"), (int, float)) or cfg["session"]["minutes"] <= 0:
        errors.append("session.minutes must be a positive number")

    if pol.get("auto_submit_allowed"):
        if cfg["mode"] != "authorized_apply":
            errors.append("authorization_policy.auto_submit_allowed requires mode 'authorized_apply'")
        if not pol.get("auto_submit_portals"):
            errors.append("auto_submit_allowed is true but auto_submit_portals is empty; list the portals you authorise")
        if pol.get("submit_requires_per_application_approval", True):
            errors.append("auto_submit_allowed has no effect while submit_requires_per_application_approval is true; set it to false")
        if not (pol.get("granted") or {}).get("words") or not (pol.get("granted") or {}).get("date"):
            errors.append("auto-submit needs authorization_policy.granted = {\"date\": \"YYYY-MM-DD\", \"words\": \"<the user's own words>\"}")
        warnings.append("auto-submit is enabled: the skill may submit without asking per application, within your limits and portals")

    if sch.get("enabled"):
        if sch.get("frequency") not in FREQUENCIES:
            errors.append(f"schedule.frequency must be one of {FREQUENCIES}")
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", sch.get("start", "")):
            errors.append("schedule.start must be HH:MM (24h)")
        bad = [d for d in sch.get("days", []) if d not in DAYS]
        if bad:
            errors.append(f"schedule.days contains invalid values {bad}")
        if not (sch.get("timezone") or c.get("timezone")):
            errors.append("schedule.enabled but no timezone set (schedule.timezone or candidate.timezone)")
    return errors, warnings


def init(force: bool = False) -> Path:
    """Create the data directory and a starter config from the template."""
    dest = config_path()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if force or not dest.exists():
        template = json.loads((TEMPLATES_DIR / "config.example.json").read_text(encoding="utf-8"))
        template.pop("_comment", None)
        dest.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for d in ("applications", "searches", "sessions", "cache", "cv"):
        sub(d).mkdir(exist_ok=True)
    gi = dest.parent / ".gitignore"
    if not gi.exists():
        gi.write_text("# personal job-search data: never commit\n*\n", encoding="utf-8")
    return dest
