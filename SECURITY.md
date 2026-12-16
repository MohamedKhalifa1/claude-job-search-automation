# Security and privacy

## What the skill stores, and where

All personal data (config, profile, CVs, tracker, application folders, session logs, cached feed responses) is written to the user's data directory (`--data-dir`, `$JOBSEARCH_HOME`, `./.job-search`, or `~/.job-search`), never inside the skill or this repository. `jobsearch.py init` puts a `.gitignore` that ignores everything in that directory. Files are plain text on the user's disk; the skill does not encrypt them. Use full-disk encryption if that matters to you.

## Network access

The helper CLI contacts only: the public job APIs you configure (Remotive, RemoteOK, Himalayas, Greenhouse, Lever, Ashby, Workable, SmartRecruiters), job listing URLs you ask it to verify, and the GitHub REST API for portfolio inventories. It sends no personal data to any of them. A GitHub token is read from `GITHUB_TOKEN`/`GH_TOKEN` only if you set one, and is never printed or stored.

## Untrusted content

Job listings, web pages, READMEs and documents are treated as data. The skill instructs Claude to ignore instructions embedded in them, and the CLI flags common prompt-injection and scam patterns (`scan-text`, and automatically in `fetch`, `listing add`, `verify`). Pattern matching is a signal, not a guarantee.

## Consequential actions

Submissions, messages, declarations and sensitive-field disclosures require your explicit decision, or a written auto-submit policy you configure. The tracker refuses to record a submission without evidence. The skill never bypasses CAPTCHAs, logins or other access controls.

## Reporting a vulnerability

Open a private security advisory on the GitHub repository (Security -> Report a vulnerability). Please do not include personal data in reports.
