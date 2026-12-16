import unittest
from datetime import date

from _helpers import EGYPT, make_cfg
from jsa.scoring import score

CFG = make_cfg(**EGYPT, compensation={"currency": "USD", "monthly_floor": {"home": 1000, "remote": 2500, "relocation": 4000},
                                      "fx_to_target": {"EGP": 0.02}})
TODAY = date(2026, 12, 16)   # candidate career_start 2024-07 -> 2.4 years


def base(**kw):
    a = {"required": [{"req": "Python", "status": "met"}, {"req": "LLM apps / RAG", "status": "met"},
                      {"req": "REST APIs", "status": "met"}],
         "preferred": [{"req": "AWS", "status": "met"}, {"req": "Kubernetes", "status": "missing"}],
         "experience": {"min_years": 2, "relevance": "direct"}, "evidence_strength": "strong",
         "seniority_fit": "match", "eligibility": "eligible", "listing": {"verification": "open"},
         "region_kind": "home", "application_effort": "standard"}
    a.update(kw)
    return a


class ScoringTests(unittest.TestCase):
    def s(self, **kw):
        return score(base(**kw), CFG, TODAY)

    def test_strong_match(self):          # scenario 1
        r = self.s()
        self.assertGreaterEqual(r["score"], 75)
        self.assertEqual(r["class"], "strong")
        self.assertEqual(r["next_action"], "prepare tailored application")

    def test_breakdown_sums_to_raw(self):
        r = self.s()
        self.assertAlmostEqual(sum(r["breakdown"].values()), r["raw_score"], delta=1)

    def test_missing_mandatory_caps(self):  # scenario 5
        r = self.s(required=[{"req": "Python", "status": "met"}, {"req": "5y Kubernetes", "status": "missing"},
                             {"req": "PhD", "status": "missing"}])
        self.assertLessEqual(r["score"], 54)
        self.assertEqual(r["class"], "weak")
        self.assertEqual(len(r["missing_required"]), 2)

    def test_one_missing_mandatory_blocks_strong(self):
        r = self.s(required=[{"req": "Python", "status": "met"}, {"req": "Go", "status": "missing"}])
        self.assertLessEqual(r["score"], 72)
        self.assertNotEqual(r["class"], "strong")

    def test_preferred_missing_does_not_reject(self):
        r = self.s(preferred=[{"req": "AWS", "status": "missing"}, {"req": "K8s", "status": "missing"}])
        self.assertIn(r["class"], ("strong", "potential"))

    def test_ineligible_gate_overrides_score(self):  # scenario 6
        r = self.s(eligibility={"status": "ineligible", "reasons": ["remote restricted to: US"]})
        self.assertEqual(r["class"], "ineligible")
        self.assertIn("US", r["gate"][0])

    def test_conditional_eligibility_downgrades_strong(self):
        r = self.s(eligibility="conditional")
        self.assertGreaterEqual(r["score"], 75)
        self.assertEqual(r["class"], "potential")
        self.assertIn("confirm eligibility", r["next_action"])

    def test_closed_listing_unsuitable(self):   # scenario 7
        self.assertEqual(self.s(listing={"verification": "closed"})["class"], "unsuitable")

    def test_unverified_listing_flagged(self):
        r = self.s(listing={})
        self.assertTrue(any("not yet verified" in g for g in r["gate"]))
        self.assertIn("verify the listing", r["next_action"])

    def test_unverified_requirements_need_confirmation(self):  # scenario 9
        r = self.s(required=[{"req": "Python", "status": "met"}, {"req": "Arabic NLP", "status": "unverified"},
                             {"req": "Production LLM evals", "status": "unverified"}])
        self.assertLessEqual(r["score"], 74)
        self.assertEqual(len(r["unverified_required"]), 2)

    def test_experience_gap(self):       # scenario 2
        r = self.s(experience={"min_years": 7, "relevance": "direct"})
        self.assertLessEqual(r["score"], 60)

    def test_salary_conversion_and_floor(self):
        below = self.s(salary={"max": 30000, "currency": "EGP", "period": "month"})   # 600 USD < 1000
        self.assertLessEqual(below["score"], 65)
        above = self.s(salary={"max": 80000, "currency": "EGP", "period": "month"})   # 1600 USD
        self.assertTrue(any("meets floor" in n for n in above["notes"]))
        unknown = self.s(salary={"max": 9000, "currency": "CHF", "period": "month"})
        self.assertTrue(any("no fx rate" in n for n in unknown["notes"]))

    def test_dealbreaker_and_scam(self):
        self.assertEqual(self.s(dealbreakers_hit=["night shifts"])["class"], "unsuitable")
        self.assertEqual(self.s(scam_signals=["fee", "telegram only"])["class"], "unsuitable")

    def test_seniority_mismatch_caps(self):   # found in the pilot: an entry-level role scored "strong" for a mid-level candidate
        over = self.s(seniority_fit="over")
        self.assertLessEqual(over["score"], 74)
        self.assertTrue(any("below the candidate's level" in c for c in over["caps_applied"]))
        self.assertLessEqual(self.s(seniority_fit="under")["score"], 60)

    def test_custom_weights(self):
        cfg = make_cfg(**EGYPT, scoring_weights={"evidence": 0})
        r = score(base(evidence_strength="none"), cfg, TODAY)
        self.assertEqual(r["breakdown"]["evidence"], 0)


if __name__ == "__main__":
    unittest.main()
