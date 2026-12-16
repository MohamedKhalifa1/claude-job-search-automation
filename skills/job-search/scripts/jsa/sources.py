"""Public job feeds that allow programmatic access without login.

Only documented public endpoints are used (employer ATS job-board APIs and remote-job boards with public APIs).
Sites that forbid automated access or require login (e.g. LinkedIn, Indeed, Glassdoor) are NOT fetched here;
Claude may consult them through ordinary web search/browsing within their terms, and record results with
`listings add`.

Every fetcher returns normalised dicts:
  {source, company, title, location, arrangement, url, posted, salary, restrictions, snippet, deadline}
Responses are cached for CACHE_HOURS to respect provider rate limits (Remotive asks for at most a few calls
per day). Boards that require attribution (Remotive, RemoteOK, Himalayas) keep their original URLs.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

from .paths import sub

CACHE_HOURS = 6          # provider rate limits are per day; 6h keeps at most 4 calls/day per feed
POLITE_DELAY_S = 1.0     # pause between live requests to the same family of hosts
TIMEOUT_S = 30
USER_AGENT = "job-search-skill/1.0 (+https://github.com/MohamedKhalifa1/claude-job-search-automation)"


def _cache_file(url: str):
    d = sub("cache")
    d.mkdir(parents=True, exist_ok=True)
    return d / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".json")


def get_json(url: str, refresh: bool = False):
    f = _cache_file(url)
    if not refresh and f.exists() and time.time() - f.stat().st_mtime < CACHE_HOURS * 3600:
        return json.loads(f.read_text(encoding="utf-8"))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    time.sleep(POLITE_DELAY_S)
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        body = resp.read().decode("utf-8")
    data = json.loads(body)
    f.write_text(body, encoding="utf-8")
    return data


def strip_html(text: str, limit: int = 4000) -> str:
    text = html.unescape(html.unescape(text or ""))
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()[:limit]


def _date(value) -> str:
    if value in (None, "", "None"):
        return ""
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
        v = int(value)
        if v > 10**11:      # milliseconds
            v //= 1000
        return datetime.fromtimestamp(v, tz=timezone.utc).date().isoformat()
    return str(value)[:10]


def job(source, company, title, location, arrangement, url, posted, salary="", restrictions=None, snippet="", deadline=""):
    return {"source": source, "company": (company or "").strip(), "title": (title or "").strip(),
            "location": (location or "").strip(), "arrangement": arrangement or "", "url": url or "",
            "posted": _date(posted), "salary": salary or "", "restrictions": restrictions or [],
            "snippet": snippet or "", "deadline": _date(deadline)}


# ---- parsers (pure; unit-tested with fixtures) -------------------------------------------------

def parse_greenhouse(data: dict, board: str) -> list[dict]:
    out = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        arr = "remote" if re.search(r"remote", loc, re.I) else ""
        out.append(job(f"greenhouse:{board}", j.get("company_name") or board, j.get("title"), loc, arr,
                       j.get("absolute_url"), j.get("first_published") or j.get("updated_at"),
                       snippet=strip_html(j.get("content", ""))))
    return out


def parse_lever(data: list, company: str) -> list[dict]:
    out = []
    for j in data if isinstance(data, list) else []:
        cats = j.get("categories") or {}
        locs = cats.get("allLocations") or [cats.get("location", "")]
        wt = (j.get("workplaceType") or "").lower()
        arr = "remote" if wt == "remote" else wt if wt in ("hybrid", "onsite", "on-site") else ""
        sal = ""
        sr = j.get("salaryRange") or {}
        if sr.get("min"):
            sal = f"{sr.get('currency', '')} {sr['min']:,}-{sr.get('max', sr['min']):,}/{(sr.get('interval') or 'year').replace('per-', '')}"
        out.append(job(f"lever:{company}", company, j.get("text"), "; ".join(l for l in locs if l), arr,
                       j.get("hostedUrl"), j.get("createdAt"), sal,
                       snippet=strip_html(j.get("descriptionPlain") or j.get("description", ""))))
    return out


def parse_ashby(data: dict, board: str) -> list[dict]:
    out = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location", "")] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        arr = "remote" if j.get("isRemote") or j.get("workplaceType") == "Remote" else (j.get("workplaceType") or "").lower()
        comp = (j.get("compensation") or {}).get("compensationTierSummary", "")
        out.append(job(f"ashby:{board}", board, j.get("title"), "; ".join(l for l in locs if l), arr,
                       j.get("jobUrl"), j.get("publishedAt"), comp, snippet=strip_html(j.get("descriptionPlain", ""))))
    return out


def parse_workable(data: dict, account: str) -> list[dict]:
    out = []
    company = data.get("name") or account
    for j in data.get("jobs", []):
        loc = ", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x)
        arr = "remote" if str(j.get("telecommuting")).lower() == "true" else ""
        out.append(job(f"workable:{account}", company, j.get("title"), loc, arr, j.get("url") or j.get("shortlink"),
                       j.get("published_on") or j.get("created_at")))
    return out


def parse_smartrecruiters(data: dict, company: str) -> list[dict]:
    out = []
    for j in data.get("content", []):
        loc = j.get("location") or {}
        text = ", ".join(x for x in (loc.get("city"), loc.get("region"), loc.get("country", "").upper()) if x)
        arr = "remote" if loc.get("remote") else "hybrid" if loc.get("hybrid") else ""
        url = f"https://jobs.smartrecruiters.com/{company}/{j.get('id')}"
        out.append(job(f"smartrecruiters:{company}", (j.get("company") or {}).get("name") or company, j.get("name"),
                       text, arr, url, j.get("releasedDate")))
    return out


def parse_remotive(data: dict) -> list[dict]:
    return [job("remotive", j.get("company_name"), j.get("title"), j.get("candidate_required_location"), "remote",
                j.get("url"), j.get("publication_date"), j.get("salary"), snippet=strip_html(j.get("description", "")))
            for j in data.get("jobs", [])]


def parse_remoteok(data: list) -> list[dict]:
    out = []
    for j in data if isinstance(data, list) else []:
        if "position" not in j:
            continue  # first element is the legal/attribution notice
        sal = ""
        if j.get("salary_min"):
            sal = f"USD {int(j['salary_min']):,}-{int(j.get('salary_max') or j['salary_min']):,}/year"
        out.append(job("remoteok", j.get("company"), j.get("position"), j.get("location"), "remote", j.get("url"),
                       j.get("date"), sal, snippet=strip_html(j.get("description", ""))))
    return out


def parse_himalayas(data: dict) -> list[dict]:
    out = []
    for j in data.get("jobs", []):
        restr = j.get("locationRestrictions") or []
        sal = ""
        if j.get("minSalary"):
            sal = f"{j.get('currency') or ''} {j['minSalary']:,}-{j.get('maxSalary') or j['minSalary']:,}/{j.get('salaryPeriod') or 'year'}".strip()
        loc = "; ".join(restr) if restr else "Remote - no location restriction listed on Himalayas (confirm hiring countries)"
        out.append(job("himalayas", j.get("companyName"), j.get("title"), loc, "remote",
                       j.get("applicationLink") or j.get("guid"), j.get("pubDate"), sal, restr,
                       strip_html(j.get("excerpt") or j.get("description", "")), j.get("expiryDate")))
    return out


# ---- orchestration ---------------------------------------------------------------------------

def plan(cfg: dict) -> list[tuple[str, str, object]]:
    """(label, url, parser) for every configured feed."""
    s, steps = cfg["sources"], []
    home = (cfg["candidate"].get("home_country") or "").upper()
    q = urllib.parse.quote
    for cat in s.get("remotive_categories", []):
        steps.append((f"remotive:{cat}", f"https://remotive.com/api/remote-jobs?category={q(cat)}", parse_remotive))
    for tag in s.get("remoteok_tags", []):
        steps.append((f"remoteok:{tag}", f"https://remoteok.com/api?tag={q(tag)}", parse_remoteok))
    for term in s.get("himalayas_queries", []):
        country = f"&country={home}" if home else ""
        steps.append((f"himalayas:{term}", f"https://himalayas.app/jobs/api/search?q={q(term)}{country}&limit=50", parse_himalayas))
    for b in s.get("greenhouse_boards", []):
        steps.append((f"greenhouse:{b}", f"https://boards-api.greenhouse.io/v1/boards/{q(b)}/jobs?content=true",
                      lambda d, b=b: parse_greenhouse(d, b)))
    for c in s.get("lever_companies", []):
        steps.append((f"lever:{c}", f"https://api.lever.co/v0/postings/{q(c)}?mode=json", lambda d, c=c: parse_lever(d, c)))
    for b in s.get("ashby_boards", []):
        steps.append((f"ashby:{b}", f"https://api.ashbyhq.com/posting-api/job-board/{q(b)}?includeCompensation=true",
                      lambda d, b=b: parse_ashby(d, b)))
    for a in s.get("workable_accounts", []):
        steps.append((f"workable:{a}", f"https://apply.workable.com/api/v1/widget/accounts/{q(a)}", lambda d, a=a: parse_workable(d, a)))
    for c in s.get("smartrecruiters_companies", []):
        steps.append((f"smartrecruiters:{c}", f"https://api.smartrecruiters.com/v1/companies/{q(c)}/postings?limit=100",
                      lambda d, c=c: parse_smartrecruiters(d, c)))
    return steps


def fetch_all(cfg: dict, title_filter, refresh: bool = False, only: str = "", today: date | None = None) -> tuple[list[dict], list[str], dict]:
    """Fetch every configured feed. Returns (jobs, errors, per-source counts). Failures never abort the run."""
    jobs, errors, counts = [], [], {}
    max_age = cfg["sources"].get("max_age_days", 30)
    cutoff = ((today or date.today()) - timedelta(days=max_age)).isoformat()
    for label, url, parser in plan(cfg):
        if only and not label.startswith(only):
            continue
        try:
            parsed = parser(get_json(url, refresh))
        except urllib.error.HTTPError as exc:
            errors.append(f"{label}: HTTP {exc.code} ({'board name wrong or removed' if exc.code == 404 else exc.reason})")
            continue
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError, OSError) as exc:
            errors.append(f"{label}: {type(exc).__name__}: {exc}")
            continue
        kept = [j for j in parsed if title_filter(j["title"]) and (not j["posted"] or j["posted"] >= cutoff)]
        counts[label] = {"fetched": len(parsed), "kept": len(kept)}
        jobs.extend(kept)
    return jobs, errors, counts
