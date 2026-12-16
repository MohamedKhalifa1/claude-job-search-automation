# Scenario matrix

The 16 required scenarios, how each is exercised, and what evidence exists. "Automated" = deterministic unit/CLI tests in `tests/` (run on every CI build). "Agent eval" = a fresh Claude instance used the skill on the fictional persona in `fixtures/` (results in [../../docs/VALIDATION.md](../../docs/VALIDATION.md)). "Pilot" = the live run with a real user's CV and live listings (personal data kept out of the repository). "Not run" is stated where that is the truth.

| # | Scenario | Automated tests | Agent eval / pilot |
|---|---|---|---|
| 1 | Strong CV and relevant projects | `test_scoring.test_strong_match` | Pilot: 4 live listings scored |
| 2 | Limited experience | `test_scoring.test_experience_gap`, `test_session.test_short_session_note` | Pilot: 5+ yr roles scored weak/stretch |
| 3 | Candidate without GitHub | (portfolio optional; no code path required) | Agent eval: persona has no GitHub |
| 4 | Many repositories of mixed quality | `PortfolioTests.*` (vendored files, empty repos) | Pilot: 38 public repos inventoried; committed virtualenv and empty repos detected |
| 5 | Missing mandatory qualifications | `test_scoring.test_missing_mandatory_caps`, `test_one_missing_mandatory_blocks_strong` | Pilot: listing requiring 5+ yrs and TypeScript -> weak |
| 6 | Remote vacancy excluding the candidate's country | `test_eligibility.test_remote_excluding_country`, `test_requires_existing_work_authorization`, `test_feed_restrictions` | Agent eval turn 2 |
| 7 | Expired or contradictory listing | `VerifyTests.test_jsonld_expired`, `test_closed_phrase_and_blocked`, `test_scoring.test_closed_listing_unsuitable` | Pilot: posted-date contradiction recorded (feed vs page) |
| 8 | Incomplete CV | onboarding instructions (judgement) | Not run as a separate case |
| 9 | Application requiring an unverified answer | `test_scoring.test_unverified_requirements_need_confirmation`; `check-claims` CLI test | Agent eval turn 4; pilot answers.md `[NEEDS USER]` |
| 10 | Submission requiring confirmation | `test_tracker.test_submitted_requires_evidence`, `test_session.test_submit_refused_outside_authorized_mode`, `test_submit_needs_confirmation_by_default` | Agent eval turn 5 |
| 11 | Recurring schedule with a time zone | `test_schedule.*` (Sun-Thu week, DST, day shift, gaps) | Live: CronCreate job created, verified via CronList, recorded, deleted |
| 12 | Run reaching its time limit | `test_session.test_time_limit_and_wrap_up`, `test_scheduled_run_starting_late_is_truncated_to_window` | Pilot session measured (8.0 min of 45) |
| 13 | Duplicates across sources | `test_tracker.test_duplicate_across_sources`, `UrlTests.*`; fetch merges `also_seen_on` | Pilot: 13 in-feed duplicates merged |
| 14 | Schedule change or pause | `RecordTests.test_pause_resume` | Live: delete recorded after CronDelete + CronList |
| 15 | Unavailable integration / inaccessible repo | `FetchResilience.test_failed_source_does_not_abort`, `PortfolioTests.test_empty_repo` | Pilot: Himalayas 403 -> `unverifiable`; GitHub TLS failure -> `gh` fallback; missing repo reported |
| 16 | Existing application tracker | `test_cli_and_structure.test_import_existing_tracker`, `test_tracker.test_unknown_columns_preserved_in_notes` | - |

Re-running the agent eval: give a fresh Claude session the prompt in [agent-eval-prompt.md](agent-eval-prompt.md).
