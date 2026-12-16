# Matching and ranking (Workflow D)

Goal: a consistent, explainable assessment per listing, where the number comes from a fixed rubric and the judgments behind it are visible.

## Steps per listing

1. Read the full listing (posting.md or the page). Split requirements into **required** (must, required, minimum, "you have") and **preferred** (nice to have, bonus, plus, preferred). When the listing does not separate them, treat the first/core list as required and say so.
2. Judge each requirement against `profile.md` and the portfolio review:
   - `met` - direct evidence (role, project, certificate, repo) - quote it.
   - `partial` - related or shorter/smaller-scale evidence.
   - `unverified` - plausible but not evidenced; becomes a question for the user.
   - `missing` - no evidence.
   Be literal: a skill listed in a CV skills section without use in any role/project is at most `partial`.
3. Write the analysis JSON and score it: `JS score --file analysis.json --id <tracker id>` (updates the tracker; ineligible/unsuitable rows become `skipped` with the reason).

```json
{
  "summary": "one line: why this role, why this candidate",
  "required":  [{"req": "3+ years Python", "status": "met", "evidence": "ML Engineer 07/2024-present, FastAPI services"}],
  "preferred": [{"req": "Kubernetes", "status": "missing"}],
  "experience": {"min_years": 3, "max_years": null, "relevance": "direct | adjacent | transferable | none"},
  "evidence_strength": "strong | some | weak | none",
  "seniority_fit": "match | stretch | over | under",
  "preferences": {"arrangement_ok": true, "employment_type_ok": true, "industry": "prefer | neutral | avoid"},
  "salary": {"min": null, "max": 60000, "currency": "EUR", "period": "year"},
  "region_kind": "home | relocation | remote",
  "eligibility": {"status": "eligible", "reasons": ["remote open to MENA"]},
  "listing": {"verification": "open | closed | unverified | suspicious"},
  "scam_signals": [],
  "dealbreakers_hit": [],
  "application_effort": "quick | standard | long | assessment"
}
```

`eligibility` comes from `JS eligibility` (or the fetch output), refined by anything the listing says. `dealbreakers_hit` lists the user's configured dealbreakers that the listing triggers.

## The rubric (scripts/jsa/scoring.py is the source of truth)

Default weights (override with `scoring_weights` in config): required 35, experience 20, evidence 15, preferred 10, seniority 8, compensation 6, preferences 6 = 100.

| Component | Credit |
|---|---|
| required / preferred | share of items: met 1, partial 0.5, unverified 0, missing 0 (none extracted -> 0.5 and a note) |
| experience | years vs minimum (meets 1, <=1 short 0.7, <=2 short 0.4, more 0.1) x relevance (direct 1, adjacent 0.8, transferable 0.6, none 0.3) |
| evidence | strong 1, some 0.6, weak 0.3, none 0 |
| seniority | match 1, over 0.6, stretch 0.55, under 0.3 |
| compensation | meets floor 1, not stated / not convertible 0.6, below floor 0 |
| preferences | mean of arrangement ok, employment type ok, industry (prefer 1, neutral 0.7, avoid 0) |

Caps (score cannot exceed): 2+ required missing -> 54; 1 missing -> 72; 2+ required unverified -> 74; role below the candidate's level (`over`) -> 74; role well above it (`under`) -> 60; experience gap > 2 years -> 60; pay below floor -> 65.

**Gate (separate from the score)**: eligibility `ineligible` -> class *ineligible*; dealbreaker, closed listing, or suspicious listing -> *unsuitable*. Otherwise: score >= 75 -> *strong* (only if eligibility is `eligible` and the listing is verified `open`; otherwise *potential* until confirmed); 55-74 -> *potential*; < 55 -> *weak*.

Preferred qualifications never reject on their own. A missing required item lowers the class; it does not hide the listing - the user may still choose to apply.

## Presenting a match

For each listing: class and score, the 2-3 strongest pieces of supporting evidence, required items met / missing / unverified, likely recruiter concerns (gaps, level mismatch, location, notice period, language), eligibility and how to resolve it, effort estimate (labelled as an estimate), and the recommended next action from the scorer. Rank by class, then score, then location preference (`location_rank`), then freshness.

Scores summarise evidence against stated requirements. They are not interview probabilities; say so when the user treats them that way.
