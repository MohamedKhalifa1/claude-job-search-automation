# Onboarding (Workflow A)

Goal: a validated `config.json` and an evidence-backed `profile.md` in the data directory, built from what the user already has, with the fewest possible questions.

## Steps

1. **Data directory.** If none exists, run `JS init` (creates `config.json`, folders, and a `.gitignore` that ignores everything). If the working folder looks temporary (e.g. a sandbox path), tell the user files will not persist and offer the tracker/config as downloads at the end.
2. **Collect evidence before asking.** Read everything provided: CV (PDF/DOCX/text; `JS extract-docx` for .docx), job descriptions, GitHub username or repo URLs, portfolio/LinkedIn text the user pastes. A LinkedIn profile URL alone is not readable without login; ask for an export or pasted text instead.
3. **Draft `profile.md`** from [templates/profile.template.md](../templates/profile.template.md). Copy facts as stated; record where each came from. Compute experience from dates (state the method). Put every metric in the *Metrics and claims* table with its source. Mark anything the user might want kept confidential (current employer projects, client names) under *Confidentiality notes*.
4. **Fill `config.json`** from the evidence and the request. Mapping:

| User says | Config |
|---|---|
| "I live in Cairo" | `candidate.home_country: "EG"`, `home_city: "Cairo"`, `timezone: "Africa/Cairo"` |
| "open to Saudi/UAE", "anywhere in the Gulf" | `willing_to_relocate_to: ["SA","AE"]` / `["GCC"]` (order = preference) |
| "I have an EU Blue Card / US green card" | `work_authorizations: ["DE"]` / `["US"]` (region codes like `EU` allowed) |
| "I need a visa for other countries" | `needs_sponsorship_elsewhere: true` |
| target roles, seniority | `targets.titles`, `targets.seniority`, `title_exclude` for levels to skip |
| "no night shifts", "no gambling companies" | `targets.dealbreakers`, `industries_avoid` |
| minimum pay | `compensation.currency` + `monthly_floor.{home,relocation,remote}`; add `fx_to_target` rates the user accepts (dated in a note) |
| "just find jobs" / "prepare, I'll review" / "apply for me" | `mode: search_only` / `prepare_review` / `authorized_apply` (see [applying.md](applying.md) before setting the last; auto-submit additionally needs `authorization_policy.granted` with the date and the user's own words) |
| "45 minutes every weekday at 7pm" | `session.minutes`, `schedule.{enabled,frequency,days,start,minutes,timezone}` |
| "max 3 applications a session / 10 a week" | `limits.*` |

   Use ISO-2 country codes and region codes (`GCC`, `MENA`, `EU`, `EMEA`, `LATAM`, `APAC`, `NORTH_AMERICA`...). Exclude the user's current employer via `companies_avoid` when they are job-searching discreetly.
5. **Ask only what materially changes results**, in one batch, each with a sensible default the user can accept. Typical material gaps: country/time zone if absent from the CV; relocation and sponsorship; target roles if the CV supports several directions; mode; salary floor only if they want salary filtering. Work authorization and citizenship are asked only when the search reaches countries where they matter.
6. **Validate**: `JS config validate` until no errors; show warnings to the user.
7. **Confirm back** in a short summary: who the search is for (role, level, location rules), mode, limits, schedule, and what is still unverified. Done when the user has seen the summary and `config validate` passes.

## Returning users

Load `config.json`, `profile.md` and the tracker; ask only about changes ("Anything new since <last session date>: roles, location, availability?"). If preferences change, edit config; `JS config validate` prints a new `preferences_hash`, and previously skipped listings become eligible for re-review automatically.

## Users with partial input

- **Only a job description**: run Match for that listing; the CV-dependent parts become a checklist of questions.
- **No GitHub**: skip portfolio steps; evidence comes from the CV and user answers (portfolios are optional in most professions).
- **Incomplete CV** (missing dates, vague bullets): keep what is there, list the gaps in `profile.md`, and ask targeted questions only for gaps that block the current task.
- **Existing tracker** (CSV from a spreadsheet): `JS track import --file <csv>`; then `JS track list` to confirm with the user.
