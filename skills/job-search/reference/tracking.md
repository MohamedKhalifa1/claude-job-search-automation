# Tracking and follow-up

The tracker is `tracker.csv` in the data directory (opens in Excel/Sheets). The CLI is the only writer during a session so its rules hold: valid statuses and dates, no `submitted` without `submission_evidence`, no `skipped` without a reason, duplicate detection, atomic writes.

## Statuses

`discovered` -> `shortlisted` -> `preparing` -> `prepared` -> `awaiting_approval` -> `submitted` -> `screening` / `assessment` / `interview` -> `offer` -> `accepted`
Exits: `rejected`, `withdrawn`, `closed` (listing closed before applying), `ghosted` (no reply after follow-up), `skipped` (ineligible/unsuitable; carries `status_reason` and the preferences hash so it is revisited only when the listing or preferences change).

## Commands

- `JS track list` (open pipeline) / `--all` / `--status submitted,interview` / `--attention` (rows with warnings: re-verify, deadline, follow-up due, no response in 21 days, awaiting approval).
- `JS track add ...` (refuses duplicates; `--force` only for a genuinely different opening, e.g. same title in another city).
- `JS track update --id J0007 --status interview --interview-stage "technical 1" --follow-up 2027-01-10 --notes "..."`.
- `JS track import --file old.csv` - imports a user's existing spreadsheet (maps common column names; never overwrites).
- `JS track stats` - funnel by source, match class, CV version, arrangement.

A tracking request is done when every row the user asked about shows its true current status, and each row needing action has a `next_action` (and `follow_up` date where relevant).

## Follow-ups

- On `submitted`, a follow-up date 7 days later is set automatically. When due, draft a short, specific follow-up (role, date applied, one line of value, a question) in the application folder. Sending is the user's action unless an email connector is authorised *and* the user approved that message.
- After an interview: thank-you note draft within 24 hours; record stage, interviewers (as the user provides), feedback, next step.
- With an authorised email connector, search only for messages from companies in the tracker; summarise status changes and ask before updating rows from ambiguous emails.

## Learning from outcomes

Use `JS track stats` once there are enough submissions (the command warns below 10). Compare response rates by match class, source and CV version; look for patterns (e.g. no responses from on-site GCC roles without sponsorship; better rates from direct ATS applications). Propose concrete changes (targets, sources, CV emphasis, filters) and apply them only after the user agrees. Small samples are anecdotes - say so.
