"""Check whether a job listing is still open, using evidence rather than assumption.

Order of evidence (strongest first):
  1. The employer ATS API for that exact listing (Greenhouse, Lever): 200 = open, 404 = closed.
  2. schema.org JobPosting JSON-LD on the page: validThrough in the past = expired; also yields datePosted,
     applicantLocationRequirements, employmentType, baseSalary.
  3. HTTP status (404/410 = closed) and closure phrases on the page.
  4. Redirect from a specific listing to a generic careers page = probably closed.

Blocked or login-walled pages (401/403/429/999) are reported as "unverifiable", never as closed or open.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import date, datetime

from . import textcheck
from .sources import TIMEOUT_S, USER_AGENT, strip_html

CLOSED_PHRASES = [
    r"no longer (accepting applications|available|open|active)", r"(this|the) (job|position|role|posting|vacancy) (has been|was|is) (filled|closed|removed|expired)",
    r"job (not found|has expired|is closed)", r"position (is )?(no longer|not) available", r"applications? (are|is) (now )?closed",
    r"this job is no longer", r"the page you are looking for (does not|doesn't) exist", r"listing (has )?expired",
]


def _fetch(url: str) -> tuple[int, str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return r.status, r.geturl(), r.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""


def _ats_api(url: str) -> str | None:
    m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/jobs/(\d+)", url) or \
        re.search(r"[?&]for=([\w-]+).*?[?&]token=(\d+)", url)
    if m:
        return f"https://boards-api.greenhouse.io/v1/boards/{m.group(1)}/jobs/{m.group(2)}"
    m = re.search(r"jobs\.lever\.co/([\w.-]+)/([0-9a-f-]{36})", url)
    if m:
        return f"https://api.lever.co/v0/postings/{m.group(1)}/{m.group(2)}"
    return None


def json_ld_jobposting(page: str) -> dict | None:
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for it in items:
            if isinstance(it, dict) and "JobPosting" in str(it.get("@type")):
                return it
    return None


def _summarise_ld(ld: dict) -> dict:
    def loc(x):
        if isinstance(x, list):
            return "; ".join(filter(None, (loc(i) for i in x)))
        if isinstance(x, dict):
            a = x.get("address")
            if isinstance(a, dict):
                country = a.get("addressCountry", "")
                country = country.get("name", "") if isinstance(country, dict) else str(country or "")
                return ", ".join(filter(None, [a.get("addressLocality"), a.get("addressRegion"), country]))
            return str(a or x.get("name", ""))
        return str(x or "")
    sal = ld.get("baseSalary") or {}
    val = sal.get("value", {}) if isinstance(sal, dict) else {}
    salary = ""
    if isinstance(val, dict) and (val.get("minValue") or val.get("value")):
        salary = f"{sal.get('currency', '')} {val.get('minValue', val.get('value'))}-{val.get('maxValue', '')}/{val.get('unitText', '')}".strip()
    return {"title": ld.get("title", ""), "company": (ld.get("hiringOrganization") or {}).get("name", "") if isinstance(ld.get("hiringOrganization"), dict) else "",
            "date_posted": str(ld.get("datePosted", ""))[:10], "valid_through": str(ld.get("validThrough", ""))[:10],
            "location": loc(ld.get("jobLocation")), "remote_type": ld.get("jobLocationType", ""),
            "applicant_location_requirements": loc(ld.get("applicantLocationRequirements")),
            "employment_type": ld.get("employmentType", ""), "salary": salary}


def check(url: str, today: date | None = None) -> dict:
    today = today or date.today()
    res = {"url": url, "status": "unknown", "evidence": [], "details": {}, "injection_signals": [], "scam_signals": [],
           "checked_on": today.isoformat()}
    api = _ats_api(url)
    if api:
        try:
            code, _, body = _fetch(api)
            if code == 200:
                res["status"] = "open"
                res["evidence"].append(f"ATS API returned the listing ({api})")
                try:
                    j = json.loads(body)
                    text = strip_html(j.get("content") or j.get("descriptionPlain") or j.get("description") or "", 20000)
                    res["injection_signals"] = textcheck.injection_signals(text)
                    res["scam_signals"] = textcheck.scam_signals(text)
                except json.JSONDecodeError:
                    pass
                return res
            if code == 404:
                res["status"] = "closed"
                res["evidence"].append(f"ATS API returned 404 for this listing ({api})")
                return res
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            res["evidence"].append(f"ATS API check failed: {exc}")
    try:
        code, final, page = _fetch(url)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        res["status"] = "unreachable"
        hint = (" - Python could not validate the TLS certificate (proxy/antivirus or missing CA bundle); check the page "
                "with your web-fetch tool or a browser instead") if "CERTIFICATE" in str(exc).upper() else ""
        res["evidence"].append(f"request failed: {type(exc).__name__}: {exc}{hint}")
        return res
    res["details"]["http_status"] = code
    if code in (404, 410):
        res["status"] = "closed"
        res["evidence"].append(f"HTTP {code}")
        return res
    if code in (401, 403, 429, 999) or code >= 500:
        res["status"] = "unverifiable"
        res["evidence"].append(f"HTTP {code}: site blocks automated checks or needs login - open the link manually")
        return res
    text = strip_html(page, 200000)
    res["injection_signals"] = textcheck.injection_signals(page[:300000])
    res["scam_signals"] = textcheck.scam_signals(text)
    ld = json_ld_jobposting(page)
    if ld:
        s = _summarise_ld(ld)
        res["details"].update(s)
        if s["valid_through"] and s["valid_through"] < today.isoformat():
            res["status"] = "closed"
            res["evidence"].append(f"JobPosting validThrough {s['valid_through']} is in the past")
            return res
    for pat in CLOSED_PHRASES:
        m = re.search(pat, text, re.I)
        if m:
            res["status"] = "closed"
            res["evidence"].append(f"page says: '{m.group(0)}'")
            return res
    if final.rstrip("/") != url.rstrip("/") and re.search(r"/(careers|jobs)/?$", final):
        res["status"] = "probably_closed"
        res["evidence"].append(f"redirected from the listing to a generic page: {final}")
        return res
    if ld:
        res["status"] = "open"
        res["evidence"].append("page contains a current JobPosting record")
    elif re.search(r"\bapply\b", text, re.I) and len(text) > 500:
        res["status"] = "probably_open"
        res["evidence"].append("page loads with an apply option and no closure notice (no structured data)")
    else:
        res["status"] = "unknown"
        res["evidence"].append("page loaded but content is too thin to judge (likely rendered by JavaScript) - check in a browser")
    return res


def age_days(posted: str, today: date | None = None) -> int | None:
    try:
        return ((today or date.today()) - datetime.fromisoformat(posted[:10]).date()).days
    except ValueError:
        return None
