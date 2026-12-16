"""Deterministic, explainable fit score plus a separate eligibility/listing gate.

Claude (following reference/matching.md) extracts requirements from a listing and judges each one against
the candidate's verified evidence. This module turns those judgments into a comparable number with fixed,
documented weights and caps, so a score cannot be inflated by keyword overlap and the same judgments always
produce the same result.

Eligibility is NOT a weighted component: it is a gate applied after scoring. A perfect-fit job the
candidate cannot legally take is "ineligible", not "strong match with a penalty".
"""
from __future__ import annotations

from datetime import date

DEFAULT_WEIGHTS = {
    "required": 35,      # mandatory qualifications satisfied
    "experience": 20,    # years and relevance of experience
    "evidence": 15,      # projects / portfolio / outcomes that prove the skills
    "preferred": 10,     # nice-to-have qualifications
    "seniority": 8,      # level of the role vs the candidate's realistic level
    "compensation": 6,   # stated pay vs the candidate's floor
    "preferences": 6,    # arrangement, employment type, industry
}
STATUS_CREDIT = {"met": 1.0, "partial": 0.5, "unverified": 0.0, "missing": 0.0}
RELEVANCE = {"direct": 1.0, "adjacent": 0.8, "transferable": 0.6, "none": 0.3}
EVIDENCE = {"strong": 1.0, "some": 0.6, "weak": 0.3, "none": 0.0}
SENIORITY = {"match": 1.0, "stretch": 0.55, "over": 0.6, "under": 0.3}
INDUSTRY = {"prefer": 1.0, "neutral": 0.7, "avoid": 0.0}
EFFORT_MINUTES = {"quick": 10, "standard": 25, "long": 45, "assessment": 90}   # estimates, not measurements
STRONG, POTENTIAL = 75, 55


def candidate_years(cfg: dict, today: date | None = None) -> float | None:
    c = cfg.get("candidate", {})
    if c.get("years_experience") is not None:
        return float(c["years_experience"])
    start = c.get("career_start")
    if not start:
        return None
    y, m = (int(x) for x in start.split("-")[:2])
    today = today or date.today()
    return round(max(0, (today.year - y) * 12 + (today.month - m)) / 12, 1)


def monthly_in_floor_currency(amount: float, currency: str, period: str, cfg: dict) -> float | None:
    comp = cfg.get("compensation", {})
    target = (comp.get("currency") or "USD").upper()
    cur = (currency or target).upper()
    if cur == target:
        rate = 1.0
    else:
        rate = (comp.get("fx_to_target") or {}).get(cur)
        if not rate:
            return None
    p = (period or "month").lower()
    monthly = amount / 12 if p.startswith("y") or p.startswith("a") else amount * 160 if p.startswith("h") else amount
    return monthly * rate


def _share(items: list[dict]) -> float | None:
    if not items:
        return None
    return sum(STATUS_CREDIT.get(i.get("status", "unverified"), 0.0) for i in items) / len(items)


def score(analysis: dict, cfg: dict | None = None, today: date | None = None) -> dict:
    cfg = cfg or {}
    weights = {**DEFAULT_WEIGHTS, **(cfg.get("scoring_weights") or {})}
    total_w = sum(weights.values())
    notes, caps, pts = [], [], {}

    req, pref = analysis.get("required", []), analysis.get("preferred", [])
    missing = [i["req"] for i in req if i.get("status") == "missing"]
    unverified = [i["req"] for i in req if i.get("status") == "unverified"]
    share = _share(req)
    if share is None:
        share = 0.5
        notes.append("required: none extracted - scored at 50%; re-read the listing")
    else:
        notes.append(f"required: {sum(i.get('status') == 'met' for i in req)} met, "
                     f"{sum(i.get('status') == 'partial' for i in req)} partial, {len(missing)} missing, {len(unverified)} unverified")
    pts["required"] = weights["required"] * share

    p_share = _share(pref)
    pts["preferred"] = weights["preferred"] * (0.5 if p_share is None else p_share)

    exp = analysis.get("experience", {})
    cand = analysis.get("candidate_years", candidate_years(cfg, today))
    lo, hi = exp.get("min_years"), exp.get("max_years")
    rel = RELEVANCE.get(exp.get("relevance", "adjacent"), 0.8)
    if lo is None or cand is None:
        yrs = 0.7
        notes.append(f"experience: {'no minimum stated' if lo is None else 'candidate years unknown'} (relevance {exp.get('relevance', 'adjacent')})")
    else:
        gap = lo - cand
        yrs = 1.0 if gap <= 0 else 0.7 if gap <= 1 else 0.4 if gap <= 2 else 0.1
        if hi is not None and cand > hi + 3:
            yrs = min(yrs, 0.7)
            notes.append("experience: candidate well above the stated range (possible over-qualification concern)")
        notes.append(f"experience: requires {lo}{'-' + str(hi) if hi is not None else '+'} yrs, candidate {cand} yrs, relevance {exp.get('relevance', 'adjacent')}")
        if gap > 2:
            caps.append((60, f"experience {gap:.1f} yrs below the stated minimum"))
    pts["experience"] = weights["experience"] * yrs * rel

    pts["evidence"] = weights["evidence"] * EVIDENCE.get(analysis.get("evidence_strength", "some"), 0.6)
    fit = analysis.get("seniority_fit", "match")
    pts["seniority"] = weights["seniority"] * SENIORITY.get(fit, 0.55)
    if fit == "over":
        caps.append((74, "role is below the candidate's level (over-qualification risk; check title, pay and growth before investing)"))
    elif fit == "under":
        caps.append((60, "role is well above the candidate's current level"))

    # Compensation vs the configured floor for this kind of location.
    sal = analysis.get("salary") or {}
    c_credit = 0.6
    top = sal.get("max") or sal.get("min")
    if top:
        monthly = monthly_in_floor_currency(float(top), sal.get("currency", ""), sal.get("period", "month"), cfg)
        floor = (cfg.get("compensation", {}).get("monthly_floor") or {}).get(analysis.get("region_kind", "remote"))
        cur = cfg.get("compensation", {}).get("currency", "USD")
        if monthly is None:
            notes.append(f"salary: stated in {sal.get('currency')} with no fx rate configured - compare manually")
        elif floor:
            if monthly >= floor:
                c_credit = 1.0
                notes.append(f"salary: top of range ~{monthly:,.0f} {cur}/month meets floor {floor:,.0f}")
            else:
                c_credit = 0.0
                caps.append((65, f"salary top ~{monthly:,.0f} {cur}/month is below your floor {floor:,.0f}"))
        else:
            notes.append("salary: stated; no floor configured")
    else:
        notes.append("salary: not stated")
    pts["compensation"] = weights["compensation"] * c_credit

    pr = analysis.get("preferences", {})
    p_parts = [1.0 if pr.get("arrangement_ok", True) else 0.0,
               1.0 if pr.get("employment_type_ok", True) else 0.0,
               INDUSTRY.get(pr.get("industry", "neutral"), 0.7)]
    pts["preferences"] = weights["preferences"] * sum(p_parts) / len(p_parts)

    if len(missing) >= 2:
        caps.append((54, f"{len(missing)} mandatory requirements missing"))
    elif len(missing) == 1:
        caps.append((72, f"mandatory requirement missing: {missing[0]}"))
    if len(unverified) >= 2:
        caps.append((74, f"{len(unverified)} mandatory requirements not evidenced - confirm with the user before treating as strong"))

    raw = round(sum(pts.values()) * 100 / total_w)
    value = min([raw] + [c for c, _ in caps])
    match_class, gate = _classify(value, analysis)
    return {
        "score": value, "raw_score": raw, "class": match_class, "gate": gate,
        "breakdown": {k: round(v * 100 / total_w, 1) for k, v in pts.items()},
        "weights": weights,
        "caps_applied": [why for c, why in caps if c < raw],
        "missing_required": missing, "unverified_required": unverified,
        "effort_minutes_estimate": EFFORT_MINUTES.get(analysis.get("application_effort", "standard"), 25),
        "next_action": _next_action(match_class, gate, analysis),
        "notes": notes,
        "disclaimer": "A fit score summarises evidence against stated requirements; it does not predict interviews or offers.",
    }


def _elig_status(analysis: dict) -> tuple[str, str]:
    e = analysis.get("eligibility", "unknown")
    if isinstance(e, dict):
        return e.get("status", "unknown"), "; ".join(e.get("reasons", []))
    return e, ""


def _classify(value: int, analysis: dict) -> tuple[str, list[str]]:
    gate = []
    status, why = _elig_status(analysis)
    listing = analysis.get("listing", {})
    scams = analysis.get("scam_signals", [])
    if status == "ineligible":
        return "ineligible", [f"eligibility: {why or 'ineligible'}"]
    if analysis.get("dealbreakers_hit"):
        return "unsuitable", [f"dealbreaker: {d}" for d in analysis["dealbreakers_hit"]]
    if listing.get("verification") == "closed":
        return "unsuitable", ["listing is closed/expired"]
    if listing.get("verification") == "suspicious" or len(scams) >= 2:
        return "unsuitable", ["listing looks suspicious: " + ", ".join(scams or ["flagged during verification"])]
    if status in ("conditional", "unknown"):
        gate.append(f"eligibility {status}: {why or 'confirm before applying'}")
    if listing.get("verification") in (None, "", "unverified"):
        gate.append("listing not yet verified as open")
    if scams:
        gate.append(f"possible scam signal: {scams[0]}")
    if value >= STRONG:
        verified = listing.get("verification") == "open"
        return ("strong" if status == "eligible" and verified else "potential"), gate
    if value >= POTENTIAL:
        return "potential", gate
    return "weak", gate


def _next_action(cls: str, gate: list[str], analysis: dict) -> str:
    if cls == "ineligible":
        return "skip - record the reason so it is not re-reviewed"
    if cls == "unsuitable":
        return "skip - " + gate[0]
    if cls == "weak":
        return "skip unless strategically important; note the gaps"
    if any(g.startswith("eligibility") for g in gate):
        return "confirm eligibility (sponsorship / remote-country policy) before preparing materials"
    if any("not yet verified" in g for g in gate):
        return "verify the listing is open, then prepare materials"
    if analysis.get("unverified_required") or any(i.get("status") == "unverified" for i in analysis.get("required", [])):
        return "ask the user to confirm unverified requirements, then prepare materials"
    return "prepare tailored application" if cls == "strong" else "prepare if capacity allows after strong matches"
