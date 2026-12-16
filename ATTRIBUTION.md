# Attribution

This project is an original implementation. No source code or documentation text was copied from other projects. The following MIT-licensed projects were studied as design references (see [docs/RESEARCH.md](docs/RESEARCH.md) for what was learned from each):

- **proficiently-claude-skills** by Proficiently - https://github.com/proficientlyjobs/proficiently-claude-skills (MIT). Ideas adapted: data directory outside the skill, one folder per application, reusable form answers, explicit confirmation before submit, plugin/marketplace packaging.
- **claude-job-skill** by Mayank Joshi - https://github.com/mayankjoshii/claude-job-skill (MIT). Ideas adapted: unattended-run behaviour, email-based outcome tracking when authorised, link-liveness and truthfulness rules.

Job data sources used by the helper CLI are accessed through their public APIs under their own terms: Remotive, RemoteOK and Himalayas ask for attribution and a link back to the original listing (preserved in every record), and Remotive asks for no more than a few requests per day (enforced by a 6-hour cache). Greenhouse, Lever, Ashby, Workable and SmartRecruiters job-board endpoints are the employers' public posting APIs.
