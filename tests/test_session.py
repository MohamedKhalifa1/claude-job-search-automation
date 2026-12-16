import unittest
from datetime import date, datetime, timedelta, timezone

from _helpers import EGYPT, DataDirTest, make_cfg
from jsa import session, tracker

T0 = datetime(2026, 12, 16, 17, 0, tzinfo=timezone.utc)    # 19:00 in Cairo (UTC+2 in December)


class PlanTests(DataDirTest):
    def test_allocation_sums_to_budget(self):
        p = session.plan(make_cfg(mode="prepare_review"), 60, rows=[])
        self.assertAlmostEqual(sum(x["minutes"] for x in p["phases"]), 60, delta=0.5)
        self.assertGreaterEqual(p["caps"]["applications_to_prepare"], 1)

    def test_search_only_has_no_preparation(self):
        p = session.plan(make_cfg(mode="search_only"), 60, rows=[])
        self.assertEqual(next(x for x in p["phases"] if x["phase"] == "prepare")["minutes"], 0)
        self.assertEqual(p["caps"]["applications_to_prepare"], 0)

    def test_session_cap_respects_config(self):
        cfg = make_cfg(mode="prepare_review", limits={"max_applications_prepared_per_session": 1})
        self.assertEqual(session.plan(cfg, 240, rows=[])["caps"]["applications_to_prepare"], 1)

    def test_short_session_note(self):
        p = session.plan(make_cfg(mode="prepare_review"), 15, rows=[])
        self.assertTrue(any("short session" in n for n in p["notes"]))


class LimitTests(DataDirTest):
    def _submitted(self, n, day):
        for i in range(n):
            r, _ = tracker.add({"company": f"C{day}{i}", "title": "T", "url": f"https://x.com/{day}/{i}"})
            tracker.update(r["id"], {"status": "submitted", "submission_evidence": "confirmation page", "submitted_date": day})

    def test_submit_refused_outside_authorized_mode(self):
        r = session.check_action(make_cfg(mode="prepare_review"), "submit")
        self.assertFalse(r["allowed"])

    def test_daily_and_weekly_limits(self):
        cfg = make_cfg(mode="authorized_apply", limits={"max_submissions_per_day": 2, "max_submissions_per_week": 3,
                                                         "week_starts_on": "mon"})
        today = date.today().isoformat()
        self._submitted(2, today)
        r = session.check_action(cfg, "submit")
        self.assertFalse(r["allowed"])
        self.assertIn("limit", r["reason"])

    def test_submit_needs_confirmation_by_default(self):
        r = session.check_action(make_cfg(mode="authorized_apply"), "submit", rows=[])
        self.assertTrue(r["allowed"])
        self.assertTrue(r["requires_user_confirmation"])

    def test_week_start(self):
        self.assertEqual(session.week_start(date(2026, 12, 16), "sun"), date(2026, 12, 13))
        self.assertEqual(session.week_start(date(2026, 12, 16), "mon"), date(2026, 12, 14))


class SessionLifecycle(DataDirTest):
    def test_time_limit_and_wrap_up(self):   # scenario 12
        cfg = make_cfg(mode="prepare_review")
        s = session.start(cfg, 45, now=T0)
        c = session.check(s, now=T0 + timedelta(minutes=5))
        self.assertEqual((c["instruction"], c["planned_phase_by_clock"], c["current_phase"]), ("continue", "discover", "discover"))
        c = session.check(s, now=T0 + timedelta(minutes=40))
        self.assertTrue(c["wrap_up"])
        self.assertIn("WRAP UP", c["instruction"])
        c = session.check(s, now=T0 + timedelta(minutes=46))
        self.assertTrue(c["over_time"])
        session.log(s, "phase_done", "discover", now=T0 + timedelta(minutes=9))
        session.log(s, "prepared", "J0001", now=T0 + timedelta(minutes=30))
        done = session.end(s, now=T0 + timedelta(minutes=47))
        self.assertEqual(done["outcome"], "time_limit")
        self.assertEqual(done["summary"]["measured_phase_minutes"], {"discover": 9.0})

    def test_prepare_refused_when_too_little_time(self):
        cfg = make_cfg(mode="prepare_review")
        s = session.start(cfg, 45, now=T0)
        s["deadline"] = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
        self.assertFalse(session.check_action(cfg, "prepare", s)["allowed"])

    def test_interrupted_session_detected(self):   # interrupted sessions
        cfg = make_cfg()
        s1 = session.start(cfg, 30, now=T0)
        session.log(s1, "reviewed", "J0003", now=T0 + timedelta(minutes=3))
        s2 = session.start(cfg, 30, now=T0 + timedelta(hours=1))
        self.assertEqual(s2["previous_interrupted"]["id"], s1["id"])
        self.assertEqual(session.load_session(s1["id"])["outcome"], "interrupted")

    def test_scheduled_run_starting_late_is_truncated_to_window(self):   # scenario 11 + 12
        cfg = make_cfg(**EGYPT, schedule={"enabled": True, "timezone": "Africa/Cairo", "start": "19:00", "minutes": 45})
        s = session.start(cfg, 45, trigger="scheduled", now=T0 + timedelta(minutes=20))
        self.assertAlmostEqual(s["plan"]["minutes"], 25, delta=0.1)
        late = session.start(cfg, 45, trigger="scheduled", now=T0 + timedelta(minutes=50))
        self.assertTrue(any("window already over" in n for n in late["plan"]["notes"]))


if __name__ == "__main__":
    unittest.main()


class AuthorizationPolicyTests(DataDirTest):
    """Review finding: the auto-submit policy and one-off approvals must be enforced in code."""

    POLICY = {"submit_requires_per_application_approval": False, "auto_submit_allowed": True,
              "auto_submit_portals": ["greenhouse"], "auto_submit_min_class": "strong",
              "granted": {"date": "2026-12-16", "words": "auto-submit strong Greenhouse matches"}}

    def test_auto_submit_only_when_every_condition_holds(self):
        cfg = make_cfg(mode="authorized_apply", authorization_policy=self.POLICY)
        row = {"match_class": "strong", "eligibility": "eligible"}
        ok = session.check_action(cfg, "submit", rows=[], row=row, portal="greenhouse")
        self.assertFalse(ok["requires_user_confirmation"])
        for bad_row, portal in [({"match_class": "potential", "eligibility": "eligible"}, "greenhouse"),
                                ({"match_class": "strong", "eligibility": "conditional"}, "greenhouse"),
                                (row, "workday")]:
            r = session.check_action(cfg, "submit", rows=[], row=bad_row, portal=portal)
            self.assertTrue(r["requires_user_confirmation"])
            self.assertTrue(r["auto_submit_unmet"])

    def test_policy_without_grant_is_invalid(self):
        from jsa import config as cfgmod
        pol = {k: v for k, v in self.POLICY.items() if k != "granted"}
        errors, _ = cfgmod.validate(make_cfg(mode="authorized_apply", authorization_policy=pol))
        self.assertTrue(any("granted" in e for e in errors))

    def test_one_off_approval_in_lower_mode(self):
        cfg = make_cfg(mode="prepare_review")
        s = session.start(cfg, 30, now=T0)
        r = session.check_action(cfg, "submit", s, rows=[], one_off="Yes, submit J0003")
        self.assertTrue(r["allowed"])
        self.assertTrue(r["requires_user_confirmation"])
        self.assertEqual(session.load_session(s["id"])["events"][-1]["kind"], "one_off_approval")

    def test_session_submission_cap(self):
        cfg = make_cfg(mode="authorized_apply", limits={"max_submissions_per_day": 0, "max_submissions_per_week": 0})
        s = session.start(cfg, 30, now=T0)
        self.assertFalse(session.check_action(cfg, "submit", s, rows=[])["allowed"])
