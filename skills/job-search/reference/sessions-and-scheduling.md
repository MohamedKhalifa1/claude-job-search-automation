# Time-boxed sessions and recurring schedules

## Contents
- Translating a request into config
- Running a session (time budget)
- Creating a recurring schedule (per backend)
- Pause, resume, change, stop
- Scheduled-run rules

## Translating a request into config

Example request: "45 minutes every weekday, 7:00-7:45 PM Egypt time. AI Engineer and AI Backend Engineer in Egypt, Saudi Arabia, the UAE, and remote roles open to Egypt. Review my CV and GitHub. Prepare applications for the strongest matches, ask me to approve each, max three prepared per session."

```json
{"candidate": {"home_country": "EG", "timezone": "Africa/Cairo", "willing_to_relocate_to": ["SA", "AE"]},
 "targets": {"titles": ["AI Engineer", "AI Backend Engineer"]},
 "mode": "prepare_review",
 "limits": {"max_applications_prepared_per_session": 3},
 "session": {"minutes": 45},
 "schedule": {"enabled": true, "timezone": "Africa/Cairo", "frequency": "weekdays",
              "days": ["sun", "mon", "tue", "wed", "thu"], "start": "19:00", "minutes": 45}}
```

Ask only what is ambiguous and material - here: "weekday" (Sun-Thu or Mon-Fri?) and which scheduler to use. "Ask me to approve each" keeps `prepare_review` (approval happens when the user decides to submit). The end time is binding: a run that starts late gets only the remaining window.

## Running a session

1. `JS session plan --minutes N` previews the budget; `JS session start` begins it. Default split: discover 20%, verify+rank 25%, prepare 40%, track+report 15% (`session.allocation`), adjusted automatically: search-only mode moves preparation time to discovery/ranking; a verified shortlist already waiting reduces discovery; due follow-ups or pending approvals increase tracking time. Caps derive from the budget and `limits`.
2. Run `JS session check` between items. `WRAP UP`: start nothing new, finish the item in hand, update the tracker, write the report. `TIME UP`: complete only the current atomic step. Approval requirements and verification are never skipped to save time; unfinished items go into the report as *not done*.
3. Log events so durations are measured: `JS session log --kind phase_done --detail discover`, `--kind reviewed|prepared|submitted|blocked --detail <id or reason>`. The end summary reports measured phase minutes; any time you quote without a measurement is labelled an estimate.
4. `JS session end`, then the report ([../templates/session-report.template.md](../templates/session-report.template.md)) saved as `sessions/<session id>-report.md`. A session left without `end` is marked `interrupted` by the next `session start`, which prints its last events so work resumes where it stopped.

## Creating a recurring schedule

1. `JS schedule plan` - cron in the user's zone, the machine-local equivalents, next run times (user zone, machine local, UTC), and DST changes for both zones in the next year. Show the user the next runs in their own time zone.
2. Pick a backend with the user (`JS schedule backend --backend <name>` prints exact steps and caveats):

| Backend | Runs when | Good for | Caveats |
|---|---|---|---|
| `claude-code-cron` (CronCreate) | a Claude Code session in the folder is open and idle | trying it out; users who keep a session open | recurring jobs expire (7 days before v2.1.330, 30 days after); fixed per-job delay of up to 30 min (a late start shortens the session to the remaining window); machine-local time |
| `desktop` (Claude Desktop scheduled task) | machine on, Desktop available | local files, unattended | per-task permissions must allow the script and web tools |
| `cloud-routine` (`/schedule`, RemoteTrigger) | always (cloud) | unattended without a running machine | needs data in a **private** repo; cloud cron is UTC (no DST following); min 1 hour |
| `os-scheduler` (Task Scheduler / cron / launchd running `claude -p`) | machine on | unattended, long-lived | headless: no questions possible, so prepare-and-report only; set allowed tools |
| `manual` | the user starts it | no scheduler available | calendar reminder + `run-session` |

3. Create it with the real tool (e.g. CronCreate with the printed `cron` and `prompt`, `durable: true`; or write wrappers with `--write-wrappers` and run the printed `schtasks`/`crontab` command after the user approves).
4. **Verify with the scheduler itself** (CronList; Desktop task list; RemoteTrigger get; `schtasks /Query`; `crontab -l`). Only then `JS schedule record --backend <b> --ext-id <id> --cron "<expr>" --verified-by "<what you saw>"` and tell the user it is active, quoting the scheduler's next-run time. If creation or verification fails, say so and offer the manual routine.
5. If the user's zone and the machine's zone have different DST rules, `machine_local_crons` returns more than one expression with date ranges: tell the user the re-sync dates, or prefer a backend that supports the user's zone (crontab with `CRON_TZ`).

## Pause, resume, change, stop

- Pause: remove/disable in the backend (CronDelete; `schtasks /Change /DISABLE`; RemoteTrigger update `enabled: false`; comment the crontab line), verify, then `JS schedule pause --ext-id <id> --verified-by "..."`.
- Resume: recreate/enable, verify, `JS schedule resume --ext-id <id> --verified-by "..."`.
- Change time/days: edit `config.schedule`, `JS schedule plan`, replace the backend job, verify, record the new id, mark the old one `delete`.
- Stop: delete in the backend, verify, `JS schedule delete --ext-id <id> --verified-by "..."`.
- `JS schedule status` shows what was recorded; the backend's own list is the truth if they disagree - reconcile and tell the user.

## Scheduled-run rules

A scheduled run (`run-session ... --trigger scheduled`) has no user watching:

1. Load config; if it is missing or invalid, write a short report saying so and stop.
2. `JS session start --trigger scheduled` (the window end applies). If the window has passed, record a missed run and stop.
3. Search new or updated listings, dedupe, verify, rank, respecting caps.
4. Prepare materials only in `prepare_review`/`authorized_apply`; leave every `[NEEDS USER]` item open.
5. Submit only under the auto-submit policy in [applying.md](applying.md) with a working browser tool; otherwise queue as `awaiting_approval`.
6. Update the tracker, write the report, and surface it the way the user chose (report file; an email *draft* if an email connector is authorised - never auto-send unless the user configured that).
