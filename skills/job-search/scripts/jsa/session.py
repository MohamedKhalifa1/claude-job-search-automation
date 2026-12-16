"""Time-boxed sessions and application limits.

A session is a JSON file in <data dir>/sessions/. Claude calls `session start` at the beginning,
`session check` between work items (it returns wall-clock elapsed/remaining time and whether to wrap up),
`session log` when a phase or item finishes, and `session end` to close it. Elapsed times are measured from
the system clock, so reports can distinguish measured durations from estimates.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import tracker
from .config import DAYS
from .paths import sub

PHASES = ("discover", "verify_rank", "prepare", "track_report")
PHASE_GOALS = {
    "discover": "search configured sources + web; dedupe against tracker",
    "verify_rank": "verify listings are open, classify eligibility, score and classify matches",
    "prepare": "tailor CV / cover letter / answers for the best matches (or submit if authorised)",
    "track_report": "update tracker, follow-ups, write the session report",
}
MIN_PREPARE_MINUTES = 12    # below this a careful tailored application is not realistic; do not start one


def _now() -> datetime:
    return datetime.now(timezone.utc)


def week_start(today: date, starts_on: str) -> date:
    return today - timedelta(days=(today.weekday() - DAYS.index(starts_on)) % 7)


def limits_status(cfg: dict, rows: list[dict] | None = None, today: date | None = None) -> dict:
    rows = tracker.load() if rows is None else rows
    today = today or date.today()
    lim = cfg["limits"]
    ws = week_start(today, lim.get("week_starts_on", "mon"))
    sub_today = tracker.counts_in_window(rows, "submitted_date", today, today)
    sub_week = tracker.counts_in_window(rows, "submitted_date", ws, today)
    return {
        "submitted_today": sub_today, "submitted_this_week": sub_week,
        "submissions_remaining_today": max(0, lim["max_submissions_per_day"] - sub_today),
        "submissions_remaining_this_week": max(0, lim["max_submissions_per_week"] - sub_week),
        "submissions_allowed_now": max(0, min(lim["max_submissions_per_day"] - sub_today,
                                              lim["max_submissions_per_week"] - sub_week)),
        "week_started": ws.isoformat(),
    }


CLASS_RANK = {"strong": 3, "potential": 2, "weak": 1}


def auto_submit_ok(cfg: dict, row: dict | None, portal: str = "") -> tuple[bool, list[str]]:
    """Every condition of the written auto-submit policy, checked in code. Returns (ok, unmet conditions)."""
    pol = cfg["authorization_policy"]
    unmet = []
    if cfg["mode"] != "authorized_apply":
        unmet.append("mode is not authorized_apply")
    if not pol.get("auto_submit_allowed"):
        unmet.append("auto_submit_allowed is false")
    if pol.get("submit_requires_per_application_approval", True):
        unmet.append("submit_requires_per_application_approval is true")
    if not (pol.get("granted") or {}).get("words"):
        unmet.append("no recorded grant (authorization_policy.granted.date/words)")
    if row is None:
        unmet.append("no tracker row given (--id)")
    else:
        if CLASS_RANK.get(row.get("match_class", ""), 0) < CLASS_RANK.get(pol.get("auto_submit_min_class", "strong"), 3):
            unmet.append(f"match class {row.get('match_class') or 'unscored'} below {pol.get('auto_submit_min_class', 'strong')}")
        if row.get("eligibility") != "eligible":
            unmet.append(f"eligibility is {row.get('eligibility') or 'unknown'}")
    if not portal or portal.lower() not in [p.lower() for p in pol.get("auto_submit_portals", [])]:
        unmet.append(f"portal {portal or '(not given)'} not in auto_submit_portals")
    return (not unmet), unmet


def check_action(cfg: dict, action: str, session: dict | None = None, rows: list[dict] | None = None,
                 row: dict | None = None, portal: str = "", one_off: str = "") -> dict:
    """Is one more `action` (review | prepare | submit) allowed right now? Returns {allowed, reason, ...}.

    `one_off` carries the user's own words approving a single submission while the configured mode is lower
    than authorized_apply; the approval applies to that application only and the mode is left unchanged.
    """
    mode = cfg["mode"]
    if action == "submit":
        if mode != "authorized_apply" and not one_off.strip():
            return {"allowed": False, "reason": f"mode is {mode!r}; submission requires mode 'authorized_apply' "
                                                "or a one-off approval in the user's words (--one-off)"}
        ls = limits_status(cfg, rows)
        if ls["submissions_allowed_now"] <= 0:
            return {"allowed": False, "reason": "daily or weekly submission limit reached", **ls}
        if session and mode == "authorized_apply":
            cap = session["plan"]["caps"].get("submissions_allowed", 0)
            done = sum(1 for e in session.get("events", []) if e.get("kind") == "submitted")
            if done >= cap:
                return {"allowed": False, "reason": f"session submission cap reached ({done}/{cap})", **ls}
        auto, unmet = auto_submit_ok(cfg, row, portal)
        needs = not auto
        res = {"allowed": True, "requires_user_confirmation": needs, **ls,
               "reason": "within limits" + ("; show the user the filled form and get explicit confirmation of this "
                                            "specific submission" if needs else "; auto-submit policy satisfied")}
        if needs and cfg["authorization_policy"].get("auto_submit_allowed"):
            res["auto_submit_unmet"] = unmet
        if one_off.strip() and mode != "authorized_apply":
            res["one_off_approval"] = one_off.strip()
            if session:
                log(session, "one_off_approval", one_off.strip()[:300])
        return res
    if action == "prepare" and mode == "search_only":
        return {"allowed": False, "reason": "mode is 'search_only'; prepare materials only if the user asks explicitly"}
    if session:
        key = {"review": "reviewed", "prepare": "prepared"}.get(action)
        cap = {"review": session["plan"]["caps"]["jobs_to_review"], "prepare": session["plan"]["caps"]["applications_to_prepare"]}.get(action)
        done = sum(1 for e in session.get("events", []) if e.get("kind") == key)
        if cap is not None and done >= cap:
            hard = {"review": cfg["limits"]["max_jobs_reviewed_per_session"],
                    "prepare": cfg["limits"]["max_applications_prepared_per_session"]}[action]
            res = {"allowed": False, "reason": f"session cap reached ({done}/{cap} {key})"}
            if done < hard:
                # The cap came from the time budget, not from the user's configured limit: the user may choose
                # to spend more time. Tell them the cost and continue only on their explicit request.
                res["user_can_override"] = True
                res["reason"] += f"; time-budget cap (your configured limit is {hard}) - ask the user before exceeding it"
            return res
        if action == "prepare":
            rem = remaining_minutes(session)
            if rem < MIN_PREPARE_MINUTES:
                return {"allowed": False, "reason": f"only {rem:.0f} min left; not enough for a careful application (needs ~{MIN_PREPARE_MINUTES})"}
    return {"allowed": True, "reason": "within limits"}


def plan(cfg: dict, minutes: float | None = None, rows: list[dict] | None = None, today: date | None = None) -> dict:
    rows = tracker.load() if rows is None else rows
    total = float(minutes or cfg["session"]["minutes"])
    alloc = dict(cfg["session"].get("allocation") or {})
    alloc = {p: float(alloc.get(p, 0)) for p in PHASES}
    notes = []
    annotated = tracker.annotate(rows, today)
    follow_ups = sum(1 for r in annotated if "follow-up due" in r["warnings"])
    awaiting = sum(1 for r in rows if r["status"] == "awaiting_approval")
    ready = sum(1 for r in rows if r["status"] == "shortlisted" and r["posting_status"] == "open")

    if cfg["mode"] == "search_only":
        alloc["discover"] += alloc["prepare"] * 0.5
        alloc["verify_rank"] += alloc["prepare"] * 0.5
        alloc["prepare"] = 0.0
        notes.append("search-only mode: preparation time moved to discovery and ranking")
    if ready >= cfg["limits"]["max_applications_prepared_per_session"] and cfg["mode"] != "search_only":
        shift = alloc["discover"] * 0.5
        alloc["discover"] -= shift
        alloc["prepare"] += shift
        notes.append(f"{ready} verified shortlisted jobs already waiting: discovery reduced in favour of preparation")
    if follow_ups or awaiting:
        bump = min(0.10, alloc["discover"])
        alloc["discover"] -= bump
        alloc["track_report"] += bump
        notes.append(f"{follow_ups} follow-up(s) due and {awaiting} application(s) awaiting approval: tracking time increased")
    s = sum(alloc.values()) or 1.0
    reserve = min(cfg["session"].get("wrapup_reserve_minutes", 5), total * 0.2)
    usable = total - reserve
    mins = {p: usable * alloc[p] / s for p in PHASES}
    # Preparation is the point of prepare/apply modes: if the proportional share is too small for one careful
    # application but the session can fit one, take the time from discovery first, then from ranking.
    if cfg["mode"] != "search_only" and mins["prepare"] < MIN_PREPARE_MINUTES <= usable - 8:
        need = MIN_PREPARE_MINUTES - mins["prepare"]
        for donor in ("discover", "verify_rank"):
            take = min(need, max(0.0, mins[donor] - 3))
            mins[donor] -= take
            need -= take
        mins["prepare"] = MIN_PREPARE_MINUTES - need
        notes.append(f"short session: preparation raised to {mins['prepare']:.0f} min so one application fits; discovery reduced")
    phases = [{"phase": p, "minutes": round(mins[p], 1), "goal": PHASE_GOALS[p]} for p in PHASES]
    phases[-1]["minutes"] = round(phases[-1]["minutes"] + reserve, 1)

    est = measured_estimates(today)
    prep_minutes = mins["prepare"]
    apps = 0
    if prep_minutes >= MIN_PREPARE_MINUTES - 0.01:
        apps = max(1, min(cfg["limits"]["max_applications_prepared_per_session"], int(prep_minutes // est["per_application"])))
    elif cfg["mode"] != "search_only":
        notes.append(f"session too short for a careful application (needs ~{MIN_PREPARE_MINUTES} min of preparation time)")
    jobs = min(cfg["limits"]["max_jobs_reviewed_per_session"], max(1, int(mins["verify_rank"] // est["per_review"])))
    if total < 20:
        notes.append("short session: expect either a small discovery pass or one application, not both")
    ls = limits_status(cfg, rows, today)
    return {
        "minutes": total, "mode": cfg["mode"], "phases": phases,
        "caps": {"jobs_to_review": jobs, "applications_to_prepare": apps,
                 "submissions_allowed": ls["submissions_allowed_now"] if cfg["mode"] == "authorized_apply" else 0},
        "pipeline": {"follow_ups_due": follow_ups, "awaiting_approval": awaiting, "verified_shortlist": ready},
        "notes": notes,
        "per_item_minutes": est,
        "estimates_note": ("Phase minutes are a budget. Per-item minutes are " +
                           ("measured averages from your past sessions." if est["source"] == "measured" else
                            "defaults until your own sessions have been measured.")),
    }


DEFAULT_PER_REVIEW = 1.5         # verify + eligibility + score one listing (default until measured)
DEFAULT_PER_APPLICATION = 12.0   # tailor CV + claim check + answers for one listing (default until measured)


def measured_estimates(today: date | None = None) -> dict:
    """Average minutes per reviewed listing / prepared application from completed sessions' phase timings.

    Needs at least 3 measured items of a kind; values are clamped to a sane range so one odd session
    cannot distort planning.
    """
    rev_min = rev_n = app_min = app_n = 0.0
    d = sub("sessions")
    if d.is_dir():
        for f in sorted(d.glob("*.json"))[-20:]:
            try:
                s = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            m = (s.get("summary") or {}).get("measured_phase_minutes") or {}
            c = (s.get("summary") or {}).get("counts") or {}
            if m.get("verify_rank") and c.get("reviewed"):
                rev_min, rev_n = rev_min + m["verify_rank"], rev_n + c["reviewed"]
            if m.get("prepare") and c.get("prepared"):
                app_min, app_n = app_min + m["prepare"], app_n + c["prepared"]
    per_review = min(10.0, max(0.5, rev_min / rev_n)) if rev_n >= 3 else DEFAULT_PER_REVIEW
    per_app = min(45.0, max(5.0, app_min / app_n)) if app_n >= 3 else DEFAULT_PER_APPLICATION
    return {"per_review": round(per_review, 1), "per_application": round(per_app, 1),
            "source": "measured" if (rev_n >= 3 or app_n >= 3) else "default"}


def _session_dir() -> Path:
    d = sub("sessions")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _path(session_id: str) -> Path:
    return _session_dir() / f"{session_id}.json"


def latest_id() -> str | None:
    files = sorted(_session_dir().glob("*.json"))
    return files[-1].stem if files else None


def load_session(session_id: str | None = None) -> dict:
    sid = session_id or latest_id()
    if not sid:
        raise FileNotFoundError("no sessions yet - run `session start` first")
    return json.loads(_path(sid).read_text(encoding="utf-8"))


def _save(s: dict) -> None:
    p = _path(s["id"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def start(cfg: dict, minutes: float | None = None, trigger: str = "manual", now: datetime | None = None) -> dict:
    prev = latest_id()
    interrupted = None
    if prev:
        p = load_session(prev)
        if not p.get("ended_at"):
            p["ended_at"], p["outcome"] = (now or _now()).isoformat(), "interrupted"
            _save(p)
            interrupted = {"id": p["id"], "events": p.get("events", [])[-5:]}
    now = now or _now()
    minutes = float(minutes or cfg["session"]["minutes"])
    window = None
    if trigger == "scheduled":
        window = window_for(cfg, now)
        if window:
            left = (window["end"] - now).total_seconds() / 60
            if left <= 0:
                minutes = 0.0
            elif left < minutes:
                minutes = left
    pl = plan(cfg, max(minutes, 0.01))
    if window:
        pl["notes"].append(f"scheduled window {window['start'].strftime('%H:%M')}-{window['end'].strftime('%H:%M')} "
                           f"{window['tz']}: session budget {minutes:.0f} min" +
                           (" - window already over; record a missed run and stop" if minutes <= 0 else ""))
    s = {"id": now.strftime("%Y%m%dT%H%M%SZ"), "trigger": trigger, "started_at": now.isoformat(),
         "deadline": (now + timedelta(minutes=pl["minutes"])).isoformat(), "plan": pl, "events": [],
         "ended_at": None, "outcome": None, "previous_interrupted": interrupted}
    _save(s)
    return s


def elapsed_minutes(s: dict, now: datetime | None = None) -> float:
    return ((now or _now()) - datetime.fromisoformat(s["started_at"])).total_seconds() / 60


def remaining_minutes(s: dict, now: datetime | None = None) -> float:
    return (datetime.fromisoformat(s["deadline"]) - (now or _now())).total_seconds() / 60


def check(s: dict, now: datetime | None = None) -> dict:
    el, rem = elapsed_minutes(s, now), remaining_minutes(s, now)
    reserve = s["plan"]["phases"][-1]["minutes"]
    acc, current = 0.0, PHASES[-1]
    for ph in s["plan"]["phases"]:
        acc += ph["minutes"]
        if el < acc:
            current = ph["phase"]
            break
    counts, done = {}, set()
    for e in s.get("events", []):
        counts[e["kind"]] = counts.get(e["kind"], 0) + 1
        if e["kind"] == "phase_done":
            done.add(e["detail"])
    actual = next((p for p in PHASES if p not in done), PHASES[-1])
    return {"session": s["id"], "elapsed_min": round(el, 1), "remaining_min": round(rem, 1),
            "current_phase": actual, "planned_phase_by_clock": current, "phases_done": [p for p in PHASES if p in done],
            "wrap_up": rem <= reserve, "over_time": rem <= 0,
            "counts": counts, "caps": s["plan"]["caps"],
            "instruction": ("TIME UP: finish only the current atomic step, save work, then write the report"
                            if rem <= 0 else
                            "WRAP UP: do not start new applications; update tracker and write the report"
                            if rem <= reserve else "continue")}


def log(s: dict, kind: str, detail: str = "", now: datetime | None = None) -> dict:
    s.setdefault("events", []).append({"at": (now or _now()).isoformat(), "kind": kind, "detail": detail,
                                       "elapsed_min": round(elapsed_minutes(s, now), 1)})
    _save(s)
    return s


def end(s: dict, outcome: str | None = None, now: datetime | None = None) -> dict:
    now = now or _now()
    el = elapsed_minutes(s, now)
    s["ended_at"] = now.isoformat()
    s["outcome"] = outcome or ("time_limit" if remaining_minutes(s, now) <= 0 else "completed")
    # Measured phase durations from "phase_done" events (detail = phase name).
    measured, last = {}, 0.0
    for e in s.get("events", []):
        if e["kind"] == "phase_done":
            measured[e["detail"]] = round(e["elapsed_min"] - last, 1)
            last = e["elapsed_min"]
    s["summary"] = {"elapsed_min": round(el, 1), "planned_min": s["plan"]["minutes"], "measured_phase_minutes": measured,
                    "counts": check(s, now)["counts"]}
    _save(s)
    return s


def window_for(cfg: dict, now: datetime) -> dict | None:
    """Today's scheduled window (user time zone) if `now` falls on a scheduled day, else None.

    A scheduler may start a run late (jitter, a busy session); the window end still binds, so a 45-minute
    19:00-19:45 slot that starts at 19:20 gets 25 minutes, not 45.
    """
    from .schedule import _zone   # friendly error when IANA data is missing (Windows without tzdata)

    sch = cfg.get("schedule", {})
    tz_name = sch.get("timezone") or cfg["candidate"].get("timezone")
    if not sch.get("enabled") or not tz_name:
        return None
    tz = _zone(tz_name)
    local = now.astimezone(tz)
    h, m = (int(x) for x in sch.get("start", "19:00").split(":"))
    start = local.replace(hour=h, minute=m, second=0, microsecond=0)
    if local < start - timedelta(hours=1):       # before today's slot: maybe yesterday's late-running slot
        start -= timedelta(days=1)
    end = start + timedelta(minutes=float(sch.get("minutes") or cfg["session"]["minutes"]))
    return {"start": start, "end": end, "tz": tz_name}
