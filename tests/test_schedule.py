import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from _helpers import DataDirTest, make_cfg
from jsa import schedule

START = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)


def spec(**kw):
    s = {"timezone": "Africa/Cairo", "frequency": "weekdays", "days": ["sun", "mon", "tue", "wed", "thu"],
         "start": "19:00", "minutes": 45, "date": ""}
    s.update(kw)
    return s


class ScheduleTests(unittest.TestCase):
    def test_egypt_working_week(self):     # scenario 11
        cfg = make_cfg(schedule={"enabled": True, "timezone": "Africa/Cairo", "frequency": "weekdays",
                                 "days": ["sun", "mon", "tue", "wed", "thu"]})
        s = schedule.spec_from_config(cfg)
        self.assertEqual(schedule.cron_in_zone(s), "0 19 * * 0,1,2,3,4")

    def test_default_weekdays(self):
        s = schedule.spec_from_config(make_cfg(candidate={"timezone": "Europe/Berlin"}))
        self.assertEqual(s["days"], ["mon", "tue", "wed", "thu", "fri"])
        self.assertEqual(s["timezone"], "Europe/Berlin")

    def test_upcoming_skips_non_scheduled_days(self):
        runs = schedule.upcoming(spec(), 3, START)   # 2026-12-16 is a Wednesday
        self.assertEqual([r.strftime("%a %H:%M") for r in runs], ["Wed 19:00", "Thu 19:00", "Sun 19:00"])

    def test_dst_shift_against_utc_machine(self):
        """Cairo observes DST from late April; a UTC machine needs a different cron in summer."""
        crons = schedule.machine_local_crons(spec(), START, local_tz=timezone.utc)
        self.assertEqual(crons[0]["cron"], "0 17 * * 0,1,2,3,4")
        self.assertIn("0 16 * * 0,1,2,3,4", [c["cron"] for c in crons])
        rep = schedule.dst_report(spec(), start=START, local_tz=timezone.utc)
        self.assertEqual(len(rep["user_zone_changes"]), 2)
        self.assertEqual(rep["machine_zone_changes"], [])

    def test_day_shift_across_midnight(self):
        s = spec(timezone="Asia/Tokyo", start="07:00", days=["mon"], frequency="custom")
        crons = schedule.machine_local_crons(s, START, local_tz=ZoneInfo("America/New_York"))
        # 07:00 Monday Tokyo = 17:00 (EST) / 18:00 (EDT) Sunday New York
        self.assertTrue(all(c["cron"].endswith(" 0") for c in crons))

    def test_spring_forward_gap(self):
        s = spec(timezone="Europe/Berlin", start="02:30", days=["sun"], frequency="custom")
        runs = schedule.upcoming(s, 30, START)
        march = [r for r in runs if r.month == 3 and r.day == 28 and r.year == 2027]
        self.assertTrue(march and march[0].hour == 3)   # 02:30 does not exist that day

    def test_once(self):
        s = spec(frequency="once", date="2027-01-05")
        self.assertEqual(schedule.cron_in_zone(s), "0 19 5 1 *")

    def test_bad_timezone(self):
        with self.assertRaises(ValueError):
            schedule.upcoming(spec(timezone="Mars/Olympus"), 1, START)

    def test_backend_caveats_are_explicit(self):
        res = schedule.backend_instructions(spec(), "claude-code-cron")
        self.assertTrue(any("expire" in c for c in res["caveats"]))
        self.assertIn("CronList", res["verify_with"])
        osr = schedule.backend_instructions(spec(), "os-scheduler", workdir="/home/u/jobs")
        self.assertIn("schtasks /Create", osr["windows_schtasks"])
        self.assertIn("CRON_TZ=Africa/Cairo", osr["crontab_line"])


class RecordTests(DataDirTest):
    def test_refuses_unverified_record(self):   # recurring automation must be backed by a real scheduler
        with self.assertRaises(ValueError):
            schedule.record("claude-code-cron", "abc123", "0 19 * * 0-4", "", spec())

    def test_pause_resume(self):              # scenario 14
        schedule.record("claude-code-cron", "abc123", "0 19 * * 0-4", "CronList shows abc123", spec())
        self.assertEqual(schedule.set_status("abc123", "paused", "CronDelete ok")["status"], "paused")
        self.assertEqual(schedule.set_status("abc123", "active")["status"], "active")
        with self.assertRaises(KeyError):
            schedule.set_status("nope", "paused")


if __name__ == "__main__":
    unittest.main()
