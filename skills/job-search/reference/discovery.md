# Live job discovery (Workflow C)

Goal: a deduplicated set of genuine, currently open listings the user can actually take, each with its original URL and an honest verification status.

## Sources, in order of reliability

1. **Employer ATS job boards** with public APIs - Greenhouse, Lever, Ashby, Workable, SmartRecruiters. Add companies to `sources.*` in config (board token = the name in the employer's careers URL, e.g. `boards.greenhouse.io/<token>`). `JS fetch` reads them; a 404 means the token is wrong or the board moved.
2. **Remote-job boards with public APIs** - Remotive, RemoteOK, Himalayas (Himalayas filters by the candidate's country). Respect their terms: keep their URLs, credit them as the source, stay within the 6-hour cache.
3. **Web search** for everything else - company career pages, national/regional boards (e.g. Wuzzuf and Bayt in MENA, StepStone in Germany, Seek in Australia, Naukri in India, government job portals), professional networks. Read only public pages; do not script logged-in or anti-bot-protected sites.
4. **The user** - links they paste, alerts they receive, referrals.

Example web queries (adapt titles, places, language):
- `"<title>" jobs <city or country>` and the same in the local language
- `site:boards.greenhouse.io OR site:jobs.lever.co OR site:jobs.ashbyhq.com "<title>" <country or "remote">`
- `"<title>" remote "<home country>" OR "EMEA" OR "worldwide"`
- `<industry> companies hiring <title> <city>` - to find employers, then their careers pages.

## Steps

1. `JS fetch` (configured feeds). It filters by target titles and age, classifies eligibility, flags injection/scam text, removes duplicates within the run, and hides listings already in the tracker unless they should be revisited (`REVISIT` = preferences or listing text changed since it was skipped). Log each source with its count or error: `JS session log --kind source --detail "himalayas:AI engineer: 20 fetched, 15 kept"`.
2. Web search within the session's discovery budget. Log each query (`--kind source --detail "web: <query>: <n> relevant"`). Record every relevant listing with `JS listing add --json '{...}' --track` (fields: company, title, url, source, location, arrangement, posted, deadline, salary, description). It classifies and dedupes against the tracker the same way.
3. **Verify** each listing you will spend time on: `JS verify <url> --id <tracker id>`. Statuses: `open` / `probably_open` / `closed` / `probably_closed` / `unverifiable` (site blocks checks: open it in the browser or ask the user) / `unreachable` / `unknown`. Fetch the page with your web tool as well when the script cannot judge (JavaScript-rendered pages).
4. Capture per listing: title, company, original URL, source, location and arrangement, date discovered, date listed, deadline, salary as stated, required vs preferred qualifications, experience asked, remote eligibility, authorization/relocation/sponsorship terms, verification status, open questions. Once a listing is shortlisted, `JS new-application --id <id>` creates its folder (path in the tracker's `materials_dir`); save the listing text verbatim in its `posting.md` and run `JS scan-text --file <that posting.md>`.

Done when: every listing you mention has a tracker row, a verification status, and an eligibility status; every source you claim to have searched appears in the session record with its result count or error.

## Eligibility (handled by `JS eligibility` / inside `fetch` and `listing add`)

- **Remote is not worldwide.** "Remote" with no location policy is `unknown` until the listing, the company's hiring countries page, or the recruiter confirms the user's country. Broad regions (EMEA, Europe, Americas, APAC) are `conditional`: many employers hire only where they have an entity or an employer-of-record partner.
- On-site abroad: `conditional` until sponsorship is confirmed; `ineligible` if the listing rules out sponsorship, requires existing local residency, citizenship, nationalisation quotas, or security clearance the user lacks.
- Countries outside `willing_to_relocate_to` are `ineligible` with category `preference` (the user can widen preferences).
- Read the `flags`: time-zone overlap demands, language levels above the profile, contract-only arrangements, "locally based preferred".

## Suspicious, stale and contradictory listings

- **Stale**: older than `sources.max_age_days`, past its deadline, or `validThrough` passed -> do not prepare; mark closed or ask the user to confirm.
- **Contradictory** (title says Senior, body says 1 year; remote in title, on-site in body; different salaries on two boards): record both versions, prefer the employer's own page, list the contradiction as an open question.
- **Suspicious**: fees, chat-app-only contact, personal email domains for a corporate role, vague company identity, pay far above market for little work. `scam_signals` in the output catches common patterns; two or more -> do not apply, tell the user why.
- **Duplicates** across boards collapse to one row (canonical URL, ATS listing id, or company + title). Keep the employer's own URL as `url` and others in notes.

Never invent listings, links, salaries, deadlines or requirements. If a search returns nothing useful, report that.
