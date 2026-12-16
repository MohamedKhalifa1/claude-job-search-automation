"""Application tracker: <data dir>/tracker.csv (opens in Excel / Google Sheets; one row per opportunity).

Rules enforced here (not left to prompt discipline):
  * status values come from a fixed list;
  * a row cannot be marked "submitted" without `submission_evidence` (confirmation text, email subject, screenshot path);
  * duplicates are detected by canonical URL, source listing id, or normalised company + title;
  * writes are atomic (temp file + replace) so an interrupted session cannot corrupt the tracker.
"""
from __future__ import annotations

import csv
import hashlib
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .paths import sub

FIELDS = [
    "id", "company", "title", "url", "canonical_url", "listing_id", "source", "location", "arrangement",
    "employment_type", "eligibility", "eligibility_reason", "match_class", "fit_score", "fit_summary", "salary",
    "deadline", "date_listed", "date_found", "last_verified", "posting_status", "status", "status_reason",
    "prefs_hash", "content_hash", "materials_dir", "cv_version", "prepared_date", "approved_date",
    "submitted_date", "submission_evidence", "contacts", "follow_up", "interview_stage", "feedback",
    "next_action", "notes",
]
STATUSES = ["discovered", "shortlisted", "preparing", "prepared", "awaiting_approval", "submitted", "screening",
            "assessment", "interview", "offer", "accepted", "rejected", "withdrawn", "closed", "ghosted", "skipped"]
POSTING_STATUSES = ["", "open", "closed", "unverified", "unreachable", "suspicious"]
OPEN_PIPELINE = {"discovered", "shortlisted", "preparing", "prepared", "awaiting_approval"}
ACTIVE = {"submitted", "screening", "assessment", "interview", "offer"}
RESPONDED = {"screening", "assessment", "interview", "offer", "accepted"}
TERMINAL = {"accepted", "rejected", "withdrawn", "closed", "ghosted", "skipped"}
STALE_VERIFY_DAYS = 10      # re-check an unapplied listing after this many days
GHOST_DAYS = 21             # no response after this many days -> suggest "ghosted"
FOLLOW_UP_DAYS = 7          # default follow-up after submission
DATE_FIELDS = ("deadline", "date_listed", "date_found", "last_verified", "prepared_date", "approved_date",
               "submitted_date", "follow_up")
# Query parameters that identify a listing; everything else (utm_*, ref, source...) is tracking noise.
KEEP_QUERY = {"gh_jid", "jk", "currentjobid", "jobid", "job_id", "id", "token", "for", "vjk", "lever-via"}


def tracker_path() -> Path:
    return sub("tracker.csv")


def normalize_url(url: str) -> str:
    if not url:
        return ""
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query) if k.lower() in KEEP_QUERY and k.lower() != "lever-via"]
    host = parts.netloc.lower().removeprefix("www.")
    path = re.sub(r"/(apply|application|applications/new)/?$", "", parts.path.rstrip("/"))
    if "linkedin.com" in host:
        m = re.search(r"/jobs/view/(?:[^/]*?-)?(\d+)", path)
        path = f"/jobs/view/{m.group(1)}" if m else path.lower()
        query = []
    return urlunsplit(("https", host, path, urlencode(sorted(query)), ""))


def listing_id(url: str, source: str = "") -> str:
    """Stable external id when the URL carries one (Greenhouse, Lever, Ashby, Workable, LinkedIn, Indeed)."""
    u = url or ""
    for pat, prefix in [(r"gh_jid=(\d+)", "greenhouse"), (r"greenhouse\.io/[^/]+/jobs/(\d+)", "greenhouse"),
                        (r"jobs\.lever\.co/[^/]+/([0-9a-f-]{36})", "lever"), (r"jobs\.ashbyhq\.com/[^/]+/([0-9a-f-]{36})", "ashby"),
                        (r"apply\.workable\.com/[^/]+/j/([0-9A-F]+)", "workable"), (r"linkedin\.com/jobs/view/(?:[^/]*?-)?(\d+)", "linkedin"),
                        (r"[?&]jk=([0-9a-f]+)", "indeed"), (r"smartrecruiters\.com/[^/]+/(\d+)", "smartrecruiters")]:
        m = re.search(pat, u, re.I)
        if m:
            return f"{prefix}:{m.group(1)}"
    return ""


_NOISE = (r"\b(the|inc|llc|ltd|limited|co|corp|corporation|company|group|gmbh|s\.?a\.?e?|fz-?llc|fze|plc|bv|"
          r"technologies|technology|tech|holding|holdings)\b")


def _norm(text: str) -> str:
    text = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())
    return re.sub(r"\s+", " ", re.sub(_NOISE, " ", text)).strip()


def dedupe_key(company: str, title: str) -> str:
    t = re.sub(r"\s*[\(\[].*?[\)\]]", "", title or "")          # drop "(Remote)", "[Cairo]"
    t = re.sub(r"\s+[-|–]\s+.*$", "", t)                        # drop " - Cairo", " | Remote"
    return f"{_norm(company)}|{_norm(t)}"


def content_hash(*parts: str) -> str:
    text = re.sub(r"\s+", " ", " ".join(p or "" for p in parts)).strip().lower()
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def load(path: Path | None = None) -> list[dict]:
    path = path or tracker_path()
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        unknown = [c for c in (reader.fieldnames or []) if c not in FIELDS]
        rows = []
        for row in reader:
            r = {k: (row.get(k) or "") for k in FIELDS}
            if unknown:   # keep user-added columns' content instead of silently dropping it
                extra = "; ".join(f"{c}={row[c]}" for c in unknown if row.get(c))
                if extra and extra not in r["notes"]:
                    r["notes"] = (r["notes"] + " | " if r["notes"] else "") + extra
            rows.append(r)
        return rows


def save(rows: list[dict], path: Path | None = None) -> None:
    path = path or tracker_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    tmp.replace(path)


def find_duplicates(rows: list[dict], company: str, title: str, url: str, source_id: str = "") -> list[tuple[dict, str]]:
    nurl, key = normalize_url(url), dedupe_key(company, title)
    lid = source_id or listing_id(url)
    hits = []
    for r in rows:
        if nurl and (r["canonical_url"] or normalize_url(r["url"])) == nurl:
            hits.append((r, "same URL"))
        elif lid and r["listing_id"] == lid:
            hits.append((r, "same listing id"))
        elif key.strip("|") and dedupe_key(r["company"], r["title"]) == key:
            hits.append((r, "same company + title (repost or cross-posted)"))
    return hits


def should_revisit(row: dict, new_content_hash: str, prefs_hash: str) -> str:
    """For a previously skipped row: reason to look again, or '' to keep it skipped."""
    if row["status"] != "skipped":
        return ""
    if prefs_hash and row["prefs_hash"] and row["prefs_hash"] != prefs_hash:
        return "your preferences changed since it was skipped"
    if new_content_hash and row["content_hash"] and row["content_hash"] != new_content_hash:
        return "the listing text changed since it was skipped"
    return ""


def next_id(rows: list[dict]) -> str:
    nums = [int(r["id"][1:]) for r in rows if re.fullmatch(r"J\d+", r["id"] or "")]
    return f"J{(max(nums) + 1) if nums else 1:04d}"


def _validate(row: dict) -> None:
    if row["status"] not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}, got {row['status']!r}")
    if row["posting_status"] not in POSTING_STATUSES:
        raise ValueError(f"posting_status must be one of {POSTING_STATUSES[1:]}, got {row['posting_status']!r}")
    for k in DATE_FIELDS:
        if row[k] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[k]):
            raise ValueError(f"{k} must be YYYY-MM-DD, got {row[k]!r}")
    if row["status"] == "submitted" and not row["submission_evidence"].strip():
        raise ValueError("cannot mark as submitted without submission_evidence (confirmation message, email, or "
                         "screenshot path). If submission is unconfirmed keep status 'awaiting_approval' or 'prepared'.")
    if row["status"] == "skipped" and not row["status_reason"].strip():
        raise ValueError("status 'skipped' needs a status_reason so the listing is not re-reviewed blindly")


def add(fields: dict, force: bool = False, today: date | None = None) -> tuple[dict | None, list]:
    rows = load()
    dups = find_duplicates(rows, fields.get("company", ""), fields.get("title", ""), fields.get("url", ""),
                           fields.get("listing_id", ""))
    if dups and not force:
        return None, dups
    today_s = (today or date.today()).isoformat()
    row = {k: "" for k in FIELDS}
    row.update({k: str(v) for k, v in fields.items() if k in FIELDS and v is not None})
    row["id"] = next_id(rows)
    row["canonical_url"] = row["canonical_url"] or normalize_url(row["url"])
    row["listing_id"] = row["listing_id"] or listing_id(row["url"], row["source"])
    row["date_found"] = row["date_found"] or today_s
    row["status"] = row["status"] or "discovered"
    row["posting_status"] = row["posting_status"] or "unverified"
    _apply_side_effects(row, fields, today or date.today())
    _validate(row)
    rows.append(row)
    save(rows)
    return row, dups


def update(job_id: str, fields: dict, today: date | None = None) -> dict:
    rows = load()
    for r in rows:
        if r["id"] == job_id:
            before = dict(r)
            for k, v in fields.items():
                if k in FIELDS and v is not None and k != "id":
                    r[k] = str(v)
            _apply_side_effects(r, fields, today or date.today())
            try:
                _validate(r)
            except ValueError:
                r.clear()
                r.update(before)
                raise
            save(rows)
            return r
    raise KeyError(f"no tracker row with id {job_id}")


def _apply_side_effects(r: dict, fields: dict, today: date) -> None:
    st = fields.get("status")
    if st == "prepared" and not r["prepared_date"]:
        r["prepared_date"] = today.isoformat()
    if st == "submitted":
        if not r["submitted_date"]:
            r["submitted_date"] = today.isoformat()
        if not fields.get("follow_up") and not r["follow_up"]:
            r["follow_up"] = (date.fromisoformat(r["submitted_date"]) + timedelta(days=FOLLOW_UP_DAYS)).isoformat()


def _days_since(d: str, today: date) -> int | None:
    return (today - date.fromisoformat(d)).days if d else None


def annotate(rows: list[dict], today: date | None = None) -> list[dict]:
    """Computed warnings: stale verification, due follow-ups, near deadlines, likely ghosting."""
    today = today or date.today()
    out = []
    for r in rows:
        warn = []
        if r["status"] in OPEN_PIPELINE:
            age = _days_since(r["last_verified"], today)
            if age is None or age > STALE_VERIFY_DAYS:
                warn.append(f"re-verify listing ({'never verified' if age is None else f'{age}d since check'})")
            if r["deadline"]:
                left = (date.fromisoformat(r["deadline"]) - today).days
                warn.append("DEADLINE PASSED" if left < 0 else f"deadline in {left}d" if left <= 5 else "")
        if r["follow_up"] and r["status"] not in TERMINAL and r["follow_up"] <= today.isoformat():
            warn.append("follow-up due")
        sub_age = _days_since(r["submitted_date"], today)
        if r["status"] == "submitted" and sub_age is not None and sub_age >= GHOST_DAYS:
            warn.append(f"no response in {sub_age}d - consider follow-up or 'ghosted'")
        if r["status"] == "awaiting_approval":
            warn.append("awaiting your approval")
        out.append({**r, "warnings": "; ".join(w for w in warn if w)})
    return out


def counts_in_window(rows: list[dict], field: str, start: date, end: date) -> int:
    """Rows whose `field` date falls in [start, end]."""
    s, e = start.isoformat(), end.isoformat()
    return sum(1 for r in rows if r.get(field) and s <= r[field] <= e)


def stats(rows: list[dict]) -> dict:
    """Funnel overall and per source / match_class / cv_version, counting submitted rows only."""
    submitted = [r for r in rows if r["submitted_date"]]
    by_status = defaultdict(int)
    for r in rows:
        by_status[r["status"]] += 1

    def funnel(group: list[dict]) -> dict:
        n = len(group)
        resp = sum(1 for r in group if r["status"] in RESPONDED or r["interview_stage"])
        inter = sum(1 for r in group if r["status"] in {"interview", "offer", "accepted"} or r["interview_stage"])
        return {"submitted": n, "responses": resp, "interviews": inter, "response_rate": round(resp / n, 2) if n else None}

    groups = {}
    for dim in ("source", "match_class", "cv_version", "arrangement"):
        buckets = defaultdict(list)
        for r in submitted:
            buckets[r[dim] or "(blank)"].append(r)
        groups[dim] = {k: funnel(v) for k, v in sorted(buckets.items())}
    return {"by_status": dict(by_status), "overall": funnel(submitted), "groups": groups,
            "sample_warning": "fewer than 10 submissions - treat rates as anecdotes, not evidence" if len(submitted) < 10 else ""}
