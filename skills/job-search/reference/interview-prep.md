# Interview preparation

Goal: preparation specific to this job and this candidate's real experience, plus practice with honest feedback.

## Build the pack (`interview-prep.md` in the application folder - the tracker row's `materials_dir`)

1. **Inputs**: posting.md, the Match analysis (strengths, gaps, recruiter concerns), the tailored CV, portfolio review, any interview details the user shares (stage, format, interviewers' public roles).
2. **Question bank** (8-15 total, weighted to the stage):
   - Role/technical: derived from the listing's required skills; for technical roles include fundamentals, system/architecture design at the right seniority, and debugging/trade-off questions; for non-technical roles, the field's practical scenarios (clinical cases, campaign plans, case studies).
   - Project deep-dives: "walk me through X" for each project on the CV - with the follow-ups an interviewer will ask (why this design, what failed, what you'd change, how you measured it).
   - Behavioural: 4-6 prompts mapped to the role's competencies; for each, the user's best real story from `profile.md` in STAR form, flagging where the story lacks a result.
   - Gap questions: the likely concerns from matching, with an honest framing for each.
   - Practical exercise suggestions where the process includes one (take-home, live coding, presentation).
3. **Knowledge gaps**: topics to review, ordered by likelihood x weakness, each with a concrete resource or exercise and a time estimate.
4. **Questions for them**: 4-6 specific ones (team, success metrics, the role's first 90 days, the gap areas).

Done when every required skill in the listing and every project on the tailored CV has at least one question, each behavioural prompt has a real story (or is marked "no story yet"), and `JS track update --id <id> --interview-stage "<stage>"` reflects the upcoming round.

## Mock interview

Ask one question at a time; wait for the answer. Evaluate each on: directness, structure, evidence (specific actions and results), technical accuracy, and length. Give one strength, one concrete improvement, and (if useful) a tightened version that uses only facts the user stated. Escalate follow-ups like a real interviewer. End with the top three things to practise.

Never script answers that claim experience the user does not have; for gaps, coach an honest "here is how I would approach it / what I have done that is closest".
