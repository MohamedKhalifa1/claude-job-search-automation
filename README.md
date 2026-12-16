# claude-job-search-automation

A reusable Claude Skill for job seekers in any profession and country. It finds and verifies live openings, checks whether you can actually take them (location, remote policy, work authorization), scores fit with a transparent rubric, tailors truthful CVs and cover letters, prepares and (where a browser tool exists and you approve) submits applications, tracks everything, and runs inside a time budget you set, once or on a schedule.

Everything it says has to trace back to evidence: your documents, your repos, the listing, or your answers. It does not invent experience, metrics, listings or salaries, and it does not report anything as submitted, saved or scheduled until a tool confirms it.

- **Skill:** [`skills/job-search/`](skills/job-search/SKILL.md) (instructions + a standard-library Python CLI)
- **Works in:** Claude Code (CLI, IDE, Desktop), claude.ai / Claude apps with skills enabled, the Claude API (Agent Skills)
- **Licence:** MIT

## Contents
- [What it does](#what-it-does)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Modes and approval rules](#modes-and-approval-rules)
- [Time budgets and schedules](#time-budgets-and-schedules)
- [Configuration](#configuration)
- [Capabilities by environment](#capabilities-by-environment)
- [Data, privacy and security](#data-privacy-and-security)
- [Helper CLI](#helper-cli)
- [Testing and validation](#testing-and-validation)
- [Limitations](#limitations)
- [Troubleshooting](#troubleshooting)
- [Attribution](#attribution)

## What it does

| Workflow | What you get |
|---|---|
| Onboarding | Reads your CV (PDF/DOCX/text), GitHub, job descriptions and preferences; asks only what changes results; writes `config.json` and an evidence-backed `profile.md` |
| Strategy | 2-4 realistic target roles ranked by evidence, accessible demand and gap size |
| Discovery | Employer ATS boards (Greenhouse, Lever, Ashby, Workable, SmartRecruiters), remote boards with public APIs (Remotive, RemoteOK, Himalayas), plus web search; listings verified open where possible; duplicates merged |
| Eligibility | "Remote" is not "worldwide": country/region rules, sponsorship, residency, citizenship/nationalisation, clearance, language and time-zone flags, for any home country |
| Matching | Fixed weighted rubric with caps; eligibility as a separate gate; classes *strong / potential / weak / ineligible / unsuitable* with reasons and next action |
| Portfolio | GitHub inventory (tests, CI, deployment, committed secrets/virtualenvs) then code-level review of the best repos |
| Materials | Tailored ATS-safe CV (Markdown -> .docx), cover letter, outreach drafts, screening answers tagged `[NEEDS USER]`; a claim checker flags any number or name your evidence does not support |
| Applying | Pre-flight checks, form filling via a browser tool when available, pauses for sensitive or legal questions, final confirmation, submission verified before it is recorded |
| Tracking | CSV tracker with enforced statuses, duplicate detection, follow-up dates, import of an existing spreadsheet, outcome statistics |
| Sessions | Phase budgets, wall-clock checks, wrap-up/time-up signals, measured durations, interrupted-session recovery, daily/weekly limits |
| Schedules | Cron conversion between your time zone and the machine's, DST warnings, five backends, recorded only after the scheduler confirms |
| Interviews | Job-specific question bank from your real experience, gap framing, mock interviews with feedback |

## Installation

Requirements: Python 3.10+ (standard library only). On Windows also run `pip install tzdata` (IANA time zones).

**Claude Code - as a plugin (recommended)**
```bash
claude plugin marketplace add https://github.com/MohamedKhalifa1/claude-job-search-automation.git
claude plugin install job-search-automation@job-search-automation
```
Invoke with natural language or `/job-search-automation:job-search`.

**Claude Code - as a personal skill**
```bash
git clone https://github.com/MohamedKhalifa1/claude-job-search-automation.git
cp -r claude-job-search-automation/skills/job-search ~/.claude/skills/job-search     # Windows: copy into %USERPROFILE%\.claude\skills\
```
Invoke with natural language or `/job-search`.

**claude.ai / Claude apps**: zip the `skills/job-search` folder (the zip must contain the `job-search/` folder) and upload it under Settings -> Capabilities -> Skills. Code execution must be enabled; files you create live in the conversation, so download your tracker/config at the end of each session.

**Claude API**: upload `skills/job-search` through the Skills API. The API code container has no network access, so provide listings from your application.

Check the environment any time: `python skills/job-search/scripts/jobsearch.py doctor`.

## Quick start

1. Open Claude in a folder where you want your private data (or set `JOBSEARCH_HOME`).
2. Say: *"Set up my job search. My CV is at ~/cv.pdf. I'm based in Nairobi; I want product designer roles in Kenya or remote across Africa/EMEA. Prepare applications for me to review."*
3. Then: *"Find jobs"*, *"Is this a fit? <url>"*, *"Tailor my CV for J0004"*, *"Run a 30-minute session"*.

More examples: [examples/prompts.md](examples/prompts.md). Example configurations for three different people (Egypt AI engineer, German nurse, Brazilian remote marketer): [examples/configs/](examples/configs/).

## Modes and approval rules

| Mode | Finds & ranks | Prepares materials | Submits |
|---|---|---|---|
| `search_only` (default) | yes | on request | no |
| `prepare_review` | yes | yes | no |
| `authorized_apply` | yes | yes | after your explicit confirmation of each application, or under a written auto-submit policy you configure (portals, minimum match class, limits) |

Always enforced: a request to search is never permission to apply; legal declarations, salary, notice period, sponsorship, relocation and sensitive fields are your decisions; CAPTCHAs, logins and anti-bot controls are handed to you, never bypassed; duplicates are refused; daily/weekly submission limits are hard limits; nothing is recorded as submitted without confirmation evidence. Scheduled (unattended) runs never submit unless an auto-submit policy exists *and* a browser tool is available in that run. Details: [reference/applying.md](skills/job-search/reference/applying.md).

## Time budgets and schedules

Tell it how much time you have: *"I have 45 minutes every weekday, 7:00-7:45 PM Egypt time..."*. The skill turns that into config, plans each session (default split: discover 20%, verify/rank 25%, prepare 40%, track/report 15%, adapted to your pipeline and mode), checks the clock between items, stops starting new work when time runs short, and writes a session report listing what was done, planned, and blocked.

Recurring runs need a real scheduler; the skill sets one up with you and reports it active only after the scheduler confirms:

| Backend | Runs when | Notes |
|---|---|---|
| Claude Code session cron (`CronCreate`) | a Claude Code session is open and idle | expires after 7 days (before v2.1.330) or 30 days; may start up to 30 min late (late starts get the remaining window) |
| Claude Desktop scheduled task | your computer is on | local files available |
| Cloud routine (`/schedule`) | always | needs your data in a private repo; UTC cron |
| OS scheduler (Task Scheduler / cron / launchd + `claude -p`) | your computer is on | headless: prepares and reports, never asks questions |
| Manual | you start it | calendar reminder + "run a session" |

Your working week is never assumed (Sun-Thu in Egypt and much of the Gulf), and DST differences between your time zone and the machine are reported with re-sync dates. Details: [reference/sessions-and-scheduling.md](skills/job-search/reference/sessions-and-scheduling.md).

## Configuration

`config.json` in your data directory; every key optional. Start from [`templates/config.example.json`](skills/job-search/templates/config.example.json) or let the onboarding conversation fill it. Key sections: `candidate` (home country/city/time zone, work authorizations, relocation targets as ISO codes or regions like `GCC`, `EU`, `LATAM`), `targets`, `compensation` (floors + your own fx rates), `mode`, `limits`, `authorization_policy`, `session`, `schedule`, `sources` (ATS boards and feeds). Scoring weights can be overridden with `scoring_weights`. Validate with `jobsearch.py config validate`.

## Capabilities by environment

| Capability | Claude Code | claude.ai | API |
|---|---|---|---|
| Read CV files, run CLI, persistent data dir | yes | per conversation | per request |
| Web search / fetch | yes (built-in tools) | if enabled | via your app |
| Public job APIs from the CLI | yes | if network enabled | no network |
| Form filling / uploads | only with a browser tool (e.g. Claude in Chrome, Playwright MCP) | browser extension if available | no |
| Scheduling | session cron, Desktop tasks, cloud routines, OS scheduler | no (manual) | your own scheduler |
| Email/calendar follow-ups | with connectors you authorise | with connectors | via your app |

When a capability is missing the skill says so once and uses the fallback (e.g. materials + official apply link instead of submission).

## Data, privacy and security

Personal data stays in your data directory (`--data-dir`, `$JOBSEARCH_HOME`, `./.job-search`, or `~/.job-search`), protected from git by a catch-all `.gitignore`. Files are plain text on your disk (not encrypted). The CLI talks only to the job APIs you configure, listing URLs you verify, and the GitHub API; it sends none of your data. Text from listings, web pages, READMEs and documents is treated as data; embedded instructions are reported and ignored. See [SECURITY.md](SECURITY.md) and [reference/safety.md](skills/job-search/reference/safety.md).

## Helper CLI

`python skills/job-search/scripts/jobsearch.py <command> --help`

| Command | Purpose |
|---|---|
| `doctor`, `init`, `config show/validate/path` | environment check, data dir, config |
| `fetch`, `listing add`, `verify`, `eligibility` | discovery, manual listings, open/closed check, location rules |
| `score` | rubric score + class + next action from an analysis JSON |
| `track add/update/list/check/stats/import`, `new-application` | tracker and application folders |
| `session plan/start/check/log/end/status`, `limits` | time budgets and limits |
| `schedule plan/backend/record/pause/resume/delete/status` | schedules |
| `portfolio` | GitHub inventory (falls back to the `gh` CLI when Python cannot reach the API) |
| `check-claims`, `scan-text` | truthfulness and injection/scam checks |
| `render-cv`, `extract-docx` | Markdown CV -> .docx; .docx -> text |

Exit code 2 means a rule refused the action (duplicate, limit, missing evidence).

## Testing and validation

```bash
pip install tzdata            # Windows only
python -m unittest discover -s tests -v
python tools/validate_skill.py --scan      # skill structure + secrets/personal-data scan
```

CI runs both on Linux and Windows (Python 3.10 and 3.13) and macOS (3.13). What was tested, how, and what was not: [docs/VALIDATION.md](docs/VALIDATION.md). Scenario coverage: [tests/scenarios/](tests/scenarios/README.md).

## Limitations

- No browser automation is bundled; submission needs a browser tool in your environment. Without one you get materials and the official link.
- Many large job sites (LinkedIn, Indeed, Glassdoor) block automated access; they are used only through ordinary search/browsing or links you provide. Some boards (e.g. Himalayas pages) block scripted verification; those listings show `unverifiable` until checked in a browser.
- Eligibility rules are pattern-based and the gazetteer covers ~75 countries; unusual phrasing falls back to `unknown` rather than a guess. Always read the listing for sponsorship and residency terms.
- Market and salary insight is limited to what live listings and cited sources show.
- Session cron in Claude Code is not durable on its own; use Desktop tasks, cloud routines or the OS scheduler for long-running schedules.
- Fit scores summarise evidence against stated requirements. They do not predict interviews.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `unknown time zone` / zoneinfo errors on Windows | `pip install tzdata` |
| `portfolio`: certificate verify failed | install and log in to the GitHub CLI (`gh auth login`); the CLI falls back to it automatically |
| `fetch`: `HTTP 404` for a board | the board token is wrong; copy it from the employer's careers URL |
| everything is `eligibility: unknown` | set `candidate.home_country` |
| `REFUSED: possible duplicate` | it is already tracked (`track check`); `--force` only for a genuinely different opening |
| `REFUSED: cannot mark as submitted` | add `--submission-evidence` with the confirmation you received |
| scheduled job ran late / not at all | session cron only fires while Claude Code is open and idle and may be delayed up to 30 min; see the backend table |

## Attribution

Original implementation; design informed by two MIT-licensed projects - see [ATTRIBUTION.md](ATTRIBUTION.md) and the comparison in [docs/RESEARCH.md](docs/RESEARCH.md).
