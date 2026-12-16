# Research notes: reference implementations and platform constraints

Reviewed 2026-12-16. Sources: the two repositories below (default branches at commits `9bc1f6f` and `f0d29e4`), the Agent Skills authoring guide (platform.claude.com), the Claude Code skills and scheduled-tasks documentation (code.claude.com), and the CLI/tool behaviour observed in this environment (Claude Code 2.1.119 on Windows 11).

## 1. proficientlyjobs/proficiently-claude-skills

**What it provides.** A Claude Code / Cowork plugin with seven skills: `setup` (resume upload, preferences, LinkedIn contacts import, work-history interview), `job-search` (browser-driven search with network matching), `tailor-resume`, `cover-letter`, `network-scan` (contacts' companies' career pages), `apply` (Greenhouse/Lever/Workday form filling via Claude in Chrome), and `jobsearch-telegram` (a `/loop`-driven Telegram bot). Shared references: fit scoring, data-directory resolution, prerequisites, ATS navigation patterns, instruction priority. User data in `~/.proficiently/` with one folder per job (posting, resume, cover letter, applied log). Licence: MIT (declared in `plugin.json`/README; no LICENSE file in the tree).

**Worth adopting.** Data directory outside the plugin; per-job folders that keep the posting with the materials; a single "application data" file of reusable form answers; explicit confirmation before clicking Submit; ATS-specific navigation notes; plugin + marketplace packaging.

**Gaps.** Fit rating is qualitative (High/Medium/Low/Skip) without fixed weights, so results are not comparable across runs. No location/work-authorization model ("remote" is not distinguished from "remote, US only"). No time budget, application limits, or deduplication beyond folder names. Scheduling relies on an open session (`/loop`). Requires Chrome + extension for search itself. US-centric defaults (EEO answers, "Authorized to work in the US: Yes" in the sample data). No tests.

## 2. mayankjoshii/claude-job-skill

**What it provides.** A single 559-line `SKILL.md` for Indian job seekers: four commands (`help`, `search`, `automate`, `status`), search across Naukri/LinkedIn/Instahyre and others, a tailored resume + cover letter for *every* match, internal ATS keyword score target (>= 70%), an `.xlsx` tracker, Gmail-based outcome detection, nightly automation via a trigger tool, and "auto-improvement" from rejection patterns. Licence: "MIT" stated in the README; no LICENSE file.

**Worth adopting.** Unattended-run detection (no questions when nobody is watching); outcome tracking from email when a connector is authorised; "never lie on the resume" and link-liveness rules; human-sounding writing guidance.

**Gaps.** Instructions describe capabilities the runtime may not have (searching 12 platforms, many of which block automated access or need login) without a capability check or fallback. Generating materials for every match optimises volume over quality. The keyword score drives rewriting toward 70% coverage, which pushes toward keyword stuffing. Hard-coded India assumptions (CTC, notice period, GATE). One monolithic file (exceeds the recommended < 500-line body). No deterministic components or tests; claims such as "verifies every link is live" have no mechanism.

## 3. Platform constraints that shaped this design

| Constraint (source) | Consequence |
|---|---|
| Spec frontmatter: `name` <= 64 chars, lowercase/digits/hyphens, no "claude"/"anthropic"; `description` <= 1024 chars, third person; claude.ai and the API reject non-spec fields (`argument-hint`, `disable-model-invocation`...) | name `job-search`; only spec fields (`name`, `description`, `license`, `compatibility`, `metadata`) so one folder works in Claude Code, claude.ai and the API; validated by `tools/validate_skill.py` |
| Body < 500 lines; references one level deep; ToC for files > 100 lines | SKILL.md is a router (~100 lines) pointing at one reference file per workflow |
| Scripts run without loading into context; prefer scripts for deterministic, fragile operations | Python CLI for eligibility, scoring, dedupe, tracker rules, limits, time budget, schedules, claim checks |
| API code container has no network; claude.ai network depends on settings | discovery degrades to user-supplied listings; capabilities file documents each product |
| Claude Code session cron (CronCreate): fires only while the session is open and idle; recurring jobs expire (7 days before v2.1.330, 30 days after); up to 30 min jitter; machine-local time | schedule module converts zones, warns about DST mismatches, truncates late runs to the user's window, and the skill records a schedule only after CronList-style verification |
| Durable alternatives: Desktop scheduled tasks (machine on), cloud routines (no local files; UTC; >= 1 h), OS scheduler with `claude -p` (headless: no questions) | per-backend instructions and caveats; headless runs never submit without an explicit auto-submit policy |
| Many job sites forbid scraping or require login (LinkedIn, Indeed, Glassdoor) | only documented public APIs are fetched by code; other sites via ordinary search/browsing within terms or user-supplied links |

Observed while testing on this machine: Windows' "Egypt Standard Time" begins DST on 2027-04-23, while the IANA database (tzdata 2023.3) gives 2027-04-30. `schedule plan` surfaces this as two machine-local cron expressions with date ranges - exactly the kind of silent drift the module exists to expose.

## 4. What this implementation adds

1. A capability check with explicit fallbacks, separating guidance, session tools, integrations and persistent execution.
2. A location/work-authorization model (`eligibility.py`) that works for any home country and treats eligibility as a gate, not a score component.
3. A fixed, documented scoring rubric with caps, classes and next actions (`scoring.py`).
4. Truthfulness enforcement: `check-claims` flags numbers and names in tailored material that the evidence lacks; the tracker refuses `submitted` without evidence.
5. Time budgets: per-session phase plans, measured durations, wrap-up/time-up signals, interrupted-session recovery, daily/weekly limits, and scheduled-window truncation.
6. Schedules that are verified, recorded, pausable and DST-aware across five backends.
7. Prompt-injection and scam-pattern detection on listing and page text.
8. Deduplication by canonical URL, ATS listing id and normalised company + title, with automatic revisit when preferences or listing text change.
9. 100+ automated tests and CI on Linux/macOS/Windows.

No code or prose was copied from either repository; both are MIT-licensed and credited in [ATTRIBUTION.md](../ATTRIBUTION.md) as design references.
