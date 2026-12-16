# Application materials (Workflow F)

Goal: for one listing, materials that are tailored, ATS-readable and entirely true - with every unconfirmed claim surfaced before the user sees a "final" version.

Work in the application folder: `JS new-application --id <id>` creates it and stores its path in the tracker row (`materials_dir`). The original CV is never modified; each tailored version is a new file.

## Steps

1. **Map** the listing's required/preferred items (from the Match analysis) to evidence in `profile.md`. Decide which roles, projects and skills to lead with.
2. **Tailor the CV** as `cv.md` (Markdown subset: `#` name, `##` sections, `###` role lines, `-` bullets):
   - Keep the user's real employers, titles, dates, education, certifications. Reorder and re-emphasise; never relabel a title or stretch dates.
   - Rewrite bullets as action + scope + result, using only results present in the evidence. Without a metric, describe scope or outcome qualitatively.
   - Mirror the listing's terminology where the user genuinely has the skill (e.g. "LLM applications" vs "generative AI"). A requirement the user lacks stays out of the CV; it goes in the gap notes.
   - ATS-safe: single column, standard section names, no tables/images/text boxes, dates in one consistent format, contact details in body text. Length: market norm (1-2 pages for most; longer academic/medical CVs where customary).
   - Respect *Confidentiality notes* in `profile.md`.
3. **Check claims**: `JS check-claims --tailored cv.md --evidence <original CV> profile.md --listing posting.md`. It flags numbers and durations ("5 years"), capitalised names, and listing words copied into the CV that appear nowhere in the evidence ("dbt", "Looker"). Lines in the evidence marked `unverified`, `unconfirmed` or `[NEEDS USER]` are ignored, so only sourced or confirmed facts count. Every flagged number or term is either (a) confirmed by the user -> add to `profile.md` under *Confirmed facts* as `[confirmed YYYY-MM-DD]` and keep, or (b) removed. Repeat until the verdict is `ok` or the remaining items are listed for the user as "needs your confirmation". Done when nothing unconfirmed is presented as fact.
4. **Render**: `JS render-cv cv.md` -> `cv.docx` (export to PDF from Word/LibreOffice if the portal requires PDF). Record `cv_version` in the tracker (e.g. `J0007-v1`).
5. **Other materials, only where useful:**
   - *Cover letter* (`cover-letter.md`): when the portal asks for one or the application is competitive. 250-400 words: why this company/role (specific, from the listing or company's public material), 2-3 evidence-backed matches, one honest line on a gap if material, close. Same claim check. (Screening answers are controlled by their tags instead; the claim check is for prose.)
   - *Recruiter / hiring-manager message* (`outreach.md`): 60-120 words, one specific hook, one proof point, a clear ask. Drafted only; sending needs the user.
   - *Screening answers* (`answers.md` from the template): answer from the profile and tag each `[from-profile]`, `[confirmed]` or `[NEEDS USER]`. Salary expectations, notice period, sponsorship, relocation, legal declarations, criminal/health questions and any personal commitment are always `[NEEDS USER]`.
   - *Portfolio pointers*: which repos/links to include for this role and why.
6. **Present for review**: summary of what changed vs the original CV, the claim-check result, `[NEEDS USER]` items, and the files. Record it: `JS track update --id <id> --status prepared --cv-version <id>-v1` (or `--status awaiting_approval` if the user intends to submit) and, inside a session, `JS session log --kind prepared --detail <id>`. Done when the user has the files and the open items, and the tracker shows the new status.

## Writing quality

Write like a capable professional in the user's field: specific, plain, varied sentence shape; no clichés ("passionate", "results-driven", "leveraged synergies"). Match the language of the listing (e.g. Arabic, German) when the user is fluent in it; otherwise ask.
