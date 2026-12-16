"""Turn a schedule preference into concrete, verifiable scheduler configurations.

This module does not create schedules by itself. It produces the exact cron expression / command for the
chosen backend, computes upcoming run times in the user's time zone AND the machine's local time, warns about
daylight-saving shifts, and records what Claude actually created (only after the scheduler confirmed it).
"""
from __future__ import annotations

import json
import shlex
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import DAYS
from .paths import sub

CRON_DOW = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}
BACKENDS = ("claude-code-cron", "desktop", "cloud-routine", "os-scheduler", "manual")


def spec_from_config(cfg: dict) -> dict:
    s = cfg["schedule"]
    tz = s.get("timezone") or cfg["candidate"].get("timezone") or ""
    freq = s.get("frequency", "weekdays")
    # "weekdays" means the user's working week: Mon-Fri by default, but e.g. Sun-Thu in Egypt and much of the
    # Gulf. If `days` is set it wins, so the working week is never assumed.
    days = {"daily": list(DAYS), "weekdays": s.get("days") or ["mon", "tue", "wed", "thu", "fri"]}.get(freq, s.get("days") or ["mon"])
    if freq == "weekly":
        days = (s.get("days") or ["sat"])[:1]
    return {"timezone": tz, "frequency": freq, "days": days, "start": s.get("start", "19:00"),
            "minutes": s.get("minutes") or cfg["session"]["minutes"], "date": s.get("date", "")}


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"unknown time zone {name!r}; use an IANA name such as 'Africa/Cairo' or 'Europe/Berlin'. "
                         f"On Windows, `pip install tzdata` if IANA names are not recognised.") from exc


def cron_in_zone(spec: dict) -> str:
    h, m = (int(x) for x in spec["start"].split(":"))
    if spec["frequency"] == "once":
        d = date.fromisoformat(spec["date"])
        return f"{m} {h} {d.day} {d.month} *"
    dows = sorted(CRON_DOW[d] for d in spec["days"])
    dow = "*" if len(dows) == 7 else ",".join(str(x) for x in dows)
    return f"{m} {h} * * {dow}"


def upcoming(spec: dict, n: int = 5, start: datetime | None = None) -> list[datetime]:
    """Next n run times as aware datetimes in the user's zone. Handles DST gaps (time shifted forward)."""
    tz = _zone(spec["timezone"])
    now = (start or datetime.now(timezone.utc)).astimezone(tz)
    h, m = (int(x) for x in spec["start"].split(":"))
    out, d = [], now.date()
    if spec["frequency"] == "once":
        d = date.fromisoformat(spec["date"])
        return [_localize(d, h, m, tz)]
    wanted = {DAYS.index(x) for x in spec["days"]}
    for _ in range(400):
        if d.weekday() in wanted:
            dt = _localize(d, h, m, tz)
            if dt > now:
                out.append(dt)
                if len(out) == n:
                    break
        d += timedelta(days=1)
    return out


def _localize(d: date, h: int, m: int, tz: ZoneInfo) -> datetime:
    naive = datetime.combine(d, time(h, m))
    dt = naive.replace(tzinfo=tz)
    # Nonexistent local time (spring-forward gap): round-trip through UTC moves it forward.
    round_trip = dt.astimezone(timezone.utc).astimezone(tz)
    return round_trip


def dst_report(spec: dict, days: int = 370, start: datetime | None = None, local_tz=None) -> dict:
    """UTC-offset changes for the user's zone and for this machine's local zone over the next `days`."""
    tz = _zone(spec["timezone"])
    t0 = (start or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    changes_user, changes_local = [], []
    prev_u = prev_l = None
    for i in range(days * 24 // 6):
        t = t0 + timedelta(hours=6 * i)
        ou, ol = t.astimezone(tz).utcoffset(), t.astimezone(local_tz).utcoffset()
        if prev_u is not None and ou != prev_u:
            changes_user.append({"around": t.astimezone(tz).date().isoformat(), "new_utc_offset": _fmt(ou)})
        if prev_l is not None and ol != prev_l:
            changes_local.append({"around": t.astimezone(local_tz).date().isoformat(), "new_utc_offset": _fmt(ol)})
        prev_u, prev_l = ou, ol
    return {"user_zone_changes": changes_user, "machine_zone_changes": changes_local}


def _fmt(td: timedelta) -> str:
    mins = int(td.total_seconds() // 60)
    sign = "+" if mins >= 0 else "-"
    return f"UTC{sign}{abs(mins) // 60:02d}:{abs(mins) % 60:02d}"


def machine_local_crons(spec: dict, start: datetime | None = None, local_tz=None) -> list[dict]:
    """Cron expressions in the machine's local time that reproduce the user-zone schedule.

    Claude Code's CronCreate and OS schedulers use machine-local time. If the user's zone and the machine's
    zone have different DST rules, one expression cannot be correct all year; each distinct mapping is
    returned with the date range it is valid for, so the schedule can be re-synced at the boundary.
    """
    if spec["frequency"] == "once":
        dt = upcoming(spec, 1, start)[0].astimezone(local_tz)
        return [{"cron": f"{dt.minute} {dt.hour} {dt.day} {dt.month} *", "valid_from": dt.date().isoformat(), "valid_until": dt.date().isoformat()}]
    runs = upcoming(spec, 400, start)
    segments: list[dict] = []
    for r in runs:
        loc = r.astimezone(local_tz)
        day_shift = (loc.date() - r.date()).days
        key = (loc.hour, loc.minute, day_shift)
        if not segments or segments[-1]["key"] != key:
            segments.append({"key": key, "valid_from": r.date().isoformat(), "valid_until": r.date().isoformat()})
        else:
            segments[-1]["valid_until"] = r.date().isoformat()
    out = []
    for seg in segments:
        h, m, shift = seg["key"]
        dows = sorted((CRON_DOW[d] + shift) % 7 for d in spec["days"])
        dow = "*" if len(set(dows)) == 7 else ",".join(str(x) for x in sorted(set(dows)))
        out.append({"cron": f"{m} {h} * * {dow}", "valid_from": seg["valid_from"], "valid_until": seg["valid_until"]})
    return out


def run_prompt(invocation: str, minutes: float) -> str:
    return (f"{invocation} run-session --minutes {int(minutes)} --trigger scheduled. "
            "Unattended run: follow the skill's scheduled-run rules (load saved config, respect limits, "
            "never submit without the configured authorization, write the session report).")


def backend_instructions(spec: dict, backend: str, invocation: str = "/job-search", workdir: str = "") -> dict:
    prompt = run_prompt(invocation, spec["minutes"])
    local = machine_local_crons(spec)
    wd = workdir or str(Path.cwd())
    if backend == "claude-code-cron":
        return {
            "backend": backend,
            "tool_call": {"tool": "CronCreate", "cron": local[0]["cron"], "prompt": prompt,
                          "recurring": spec["frequency"] != "once", "durable": True},
            "verify_with": "CronList - confirm the job id and the reported next run time before telling the user it is active",
            "caveats": [
                "Fires only while a Claude Code session in this folder is open and idle; missed runs are not caught up.",
                "Recurring jobs expire automatically (7 days on Claude Code before v2.1.330, 30 days on later versions); "
                "re-create before expiry or use an OS/desktop/cloud scheduler for long-running schedules.",
                "The scheduler adds a fixed per-job delay: daily jobs may start up to 30 minutes late (observed: a 19:00 job reported next run 19:30). Late starts shrink the session to the remaining window; if the window must be exact, use the desktop or os-scheduler backend. Report the next-run time CronList shows.",
                "Cron is interpreted in the machine's local time zone; the expression above was converted from "
                f"{spec['timezone']}.",
            ] + (["DST rules differ between your zone and this machine: re-create the job on "
                  + ", ".join(x["valid_from"] for x in local[1:]) + f" using {[x['cron'] for x in local[1:]]}"] if len(local) > 1 else []),
            "pause": "CronDelete <id> (keep the config); resume = CronCreate again",
        }
    if backend == "desktop":
        return {"backend": backend, "steps": [
            "Open Claude Desktop -> Code -> Scheduled tasks (or ask Claude in a Desktop session to create a scheduled task).",
            f"Working folder: {wd}", f"Schedule: {', '.join(spec['days'])} at {spec['start']} ({spec['timezone']}).",
            f"Prompt: {prompt}", "Permission mode: allow Read/Write/Edit, WebSearch/WebFetch and Bash for the skill script only.",
        ], "verify_with": "the Desktop scheduled-task list shows the task and its next run", "caveats": [
            "Runs on this machine; the computer must be on and Claude Desktop available."]}
    if backend == "cloud-routine":
        return {"backend": backend, "steps": [
            "Use /schedule (cloud routines) in Claude Code, pointing at a PRIVATE GitHub repository that holds your "
            "config.json, tracker.csv and profile (cloud runs start from a fresh clone and cannot see local files).",
            f"Cron (UTC): {_utc_cron(spec)}", f"Prompt: {prompt} Commit tracker/report changes back to the private repo.",
        ], "verify_with": "RemoteTrigger list/get shows the routine enabled with the expected next_run_at",
            "caveats": ["Your personal data will be stored in that private repository and processed in the cloud - only "
                        "do this if you accept that.", "Minimum interval is 1 hour.", "Cloud cron is UTC: DST changes in your zone are "
                        "not followed automatically" + (f" (offset changes around {', '.join(x['around'] for x in dst_report(spec)['user_zone_changes'])})"
                                                        if dst_report(spec)['user_zone_changes'] else "") + "."]}
    if backend == "os-scheduler":
        tools = "Read Write Edit Glob Grep WebSearch WebFetch Bash(python *) Bash(python3 *) Bash(py *)"
        log_file = sub("sessions", "scheduler.log")
        win_wrapper = sub("scheduler", "run-session.cmd")
        sh_wrapper = sub("scheduler", "run-session.sh")
        win_body = (f'@echo off\r\ncd /d "{wd}"\r\nclaude -p "{prompt}" --permission-mode dontAsk '
                    f'--allowedTools "{tools}" >> "{log_file}" 2>&1\r\n')
        sh_body = (f"#!/bin/sh\ncd {shlex.quote(wd)} || exit 1\nclaude -p {shlex.quote(prompt)} --permission-mode dontAsk "
                   f"--allowedTools {shlex.quote(tools)} >> {shlex.quote(str(log_file))} 2>&1\n")
        lm, lh, _, _, ldow = local[0]["cron"].split()
        rev = {v: k for k, v in CRON_DOW.items()}
        win_days = "MON,TUE,WED,THU,FRI,SAT,SUN" if ldow == "*" else ",".join(rev[int(x)].upper() for x in ldow.split(","))
        h, m = spec["start"].split(":")
        return {"backend": backend,
                "wrappers": {str(win_wrapper): win_body, str(sh_wrapper): sh_body},
                "windows_schtasks": (f'schtasks /Create /TN "JobSearchSession" /SC WEEKLY /D {win_days} '
                                     f'/ST {int(lh):02d}:{int(lm):02d} /TR "\\"{win_wrapper}\\""'),
                "crontab_line": f"CRON_TZ={spec['timezone']}\n{int(m)} {int(h)} * * {cron_in_zone(spec).split()[-1]} {shlex.quote(str(sh_wrapper))}",
                "verify_with": "Windows: schtasks /Query /TN JobSearchSession /V /FO LIST ; Linux/macOS: crontab -l",
                "caveats": ["Headless runs cannot ask questions: the skill prepares and reports only, and will not submit unless "
                            "an explicit auto-submit policy exists AND a browser integration is available.",
                            "Windows schtasks uses machine-local time; re-check after DST changes listed in `schedule plan`.",
                            "CRON_TZ is honoured by cronie/systemd-cron; on other crons convert to machine-local time.",
                            "--permission-mode dontAsk denies any tool not in --allowedTools instead of prompting."],
                "pause": "schtasks /Change /TN JobSearchSession /DISABLE (resume: /ENABLE); crontab: comment the line out"}
    return {"backend": "manual", "steps": [
        f"At {spec['start']} {spec['timezone']} on {', '.join(spec['days'])}: open Claude in your job-search folder and run "
        f"`{invocation} run-session --minutes {int(spec['minutes'])}`.",
        "Optionally add a calendar reminder; the skill keeps state in the data directory between sessions."]}


def _utc_cron(spec: dict) -> str:
    r = upcoming(spec, 1)[0].astimezone(timezone.utc)
    shift = (r.date() - upcoming(spec, 1)[0].date()).days
    if spec["frequency"] == "once":
        return f"{r.minute} {r.hour} {r.day} {r.month} *"
    dows = sorted({(CRON_DOW[d] + shift) % 7 for d in spec["days"]})
    return f"{r.minute} {r.hour} * * {'*' if len(dows) == 7 else ','.join(map(str, dows))}"


def plan(cfg: dict, n: int = 5, start: datetime | None = None) -> dict:
    spec = spec_from_config(cfg)
    if not spec["timezone"]:
        raise ValueError("no time zone configured (schedule.timezone or candidate.timezone)")
    runs = upcoming(spec, n, start)
    machine_tz = datetime.now().astimezone().tzname()
    return {
        "spec": spec, "cron_in_user_zone": cron_in_zone(spec),
        "machine_local_crons": machine_local_crons(spec, start),
        "machine_time_zone": machine_tz,
        "next_runs": [{"user_zone": r.isoformat(), "machine_local": r.astimezone().isoformat(timespec="minutes"),
                       "utc": r.astimezone(timezone.utc).isoformat(timespec="minutes")} for r in runs],
        "dst": dst_report(spec, start=start),
    }


# ---- record of what was actually created -----------------------------------------------------------

def state_path() -> Path:
    return sub("schedule-state.json")


def load_state() -> dict:
    p = state_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"schedules": []}


def save_state(st: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, indent=2), encoding="utf-8")


def record(backend: str, external_id: str, cron: str, verified_by: str, spec: dict, note: str = "") -> dict:
    """Record a schedule that the scheduler confirmed. `verified_by` must describe that confirmation."""
    if backend not in BACKENDS:
        raise ValueError(f"backend must be one of {BACKENDS}")
    if not verified_by.strip():
        raise ValueError("refusing to record an unverified schedule: pass --verified-by with the scheduler's confirmation")
    st = load_state()
    entry = {"backend": backend, "id": external_id, "cron": cron, "spec": spec, "status": "active",
             "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "verified_by": verified_by, "note": note}
    st["schedules"] = [s for s in st["schedules"] if s["id"] != external_id] + [entry]
    save_state(st)
    return entry


def set_status(external_id: str, status: str, verified_by: str = "") -> dict:
    st = load_state()
    for s in st["schedules"]:
        if s["id"] == external_id:
            s["status"] = status
            s[f"{status}_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            if verified_by:
                s[f"{status}_verified_by"] = verified_by
            save_state(st)
            return s
    raise KeyError(f"no recorded schedule with id {external_id}")
