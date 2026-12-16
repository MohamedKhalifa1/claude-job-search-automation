# Applying (Workflow G)

Three modes, set in `config.json` (`mode`) and overridable per request only toward *less* automation:

| Mode | Does | Never does |
|---|---|---|
| `search_only` | find, verify, rank, report | prepare materials (unless asked) or apply |
| `prepare_review` | everything above + tailored materials for review | submit |
| `authorized_apply` | everything above + fill and submit forms where a browser tool is available | submit without confirmation, unless an auto-submit policy covers it |

A request to search, rank or prepare is not permission to submit. When the user explicitly asks to submit one application while the mode is lower, treat it as a **one-off approval**: leave `mode` unchanged and pass their words with `JS limits --action submit --id <id> --one-off "<user's words>"` (logged in the session). Every other rule below still applies, including the final review before clicking submit.

## Authorization policy

Default: each submission needs the user's explicit confirmation of that specific application ("Yes, submit J0007") after seeing the filled form or a field-by-field summary.

Auto-submit is allowed only when **all** hold: mode `authorized_apply`; `auto_submit_allowed: true`; `submit_requires_per_application_approval: false`; `authorization_policy.granted` records the date and the user's own words; the portal is in `auto_submit_portals`; the tracker row's match class is at or above `auto_submit_min_class` and its eligibility is `eligible`; no `[NEEDS USER]` item remains; daily/weekly/session limits allow it. `JS limits --action submit --id <id> --portal <ats> --session latest` checks all of these except the `[NEEDS USER]` items (yours to check) and returns `requires_user_confirmation: false` only when every one holds; `auto_submit_unmet` lists what is missing. Scheduled/headless runs never submit unless this policy exists *and* a browser tool is available in that run.

## Steps for one application

1. **Pre-flight**: tracker row exists (`JS track check --company --title --url`); listing verified open in the last 10 days (`JS verify`); materials `prepared`; `JS limits --action submit --id <id> --portal <ats> --session latest` allowed (it also refuses rows already submitted).
2. **Open the official application URL** (employer page or its ATS). Prefer the employer's ATS over aggregator "easy apply" copies.
3. **Fill** from `profile.md`, `answers.md` and `authorization_policy.allowed_profile_fields`. Upload the approved `cv.docx`/PDF and cover letter.
4. **Pause and ask the user** when any of these appear - state the exact question, the options, and your suggestion if you have one:
   - a required answer that cannot be derived from the profile;
   - a legal declaration, certification, background/consent checkbox;
   - sensitive data not in `allowed_profile_fields` or listed in `never_share` (ID numbers, date of birth, health, religion, current salary, bank details);
   - salary, notice period, relocation, sponsorship, work authorization, start date;
   - a question requiring personal judgement or a commitment;
   - CAPTCHA, login, 2FA, email verification, an assessment or video interview, or any interaction the browser tool cannot perform. Hand control to the user; do not attempt to bypass.
5. **Final review**: show the user every field you filled (or the review page) and the files attached. Wait for explicit confirmation unless the auto-submit policy applies.
6. **Submit once**, then **verify**: a confirmation page, a confirmation email (if an email connector is authorised), or the portal's application list. Only then: `JS track update --id <id> --status submitted --submission-evidence "<what confirmed it>"` and `JS session log --kind submitted`. Without evidence the status stays `awaiting_approval` with a note "submission unconfirmed - check your email/portal".
7. **On failure** (error page, timeout, unclear state): do not resubmit blindly - duplicate submissions harm the candidate. Check the portal or email first; record what happened.

Done when the tracker shows `submitted` with evidence, or `prepared`/`awaiting_approval` with a next action that tells the user exactly what remains.

## When submission is unavailable

No browser tool, a blocked portal, or mode below `authorized_apply`: hand over the materials folder, the official apply URL, the `answers.md` with tagged answers, and a 3-line checklist of what the form will ask. Status `prepared`; next action "user submits; tell me when done (and paste the confirmation) so I can update the tracker".

## Portal notes

- Greenhouse / Lever / Ashby / Workable / SmartRecruiters: single-page or short multi-step forms; custom questions at the end; uploads accept PDF/DOCX.
- Workday / Taleo / SuccessFactors / iCIMS: account creation and multi-page flows; account creation is the user's decision; expect "parse resume" steps that garble fields - review every field after parsing.
- LinkedIn Easy Apply and similar in-platform flows: automated use may breach the platform's terms; prepare answers and let the user click through.
