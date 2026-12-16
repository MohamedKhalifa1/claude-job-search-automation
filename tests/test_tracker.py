import unittest
from datetime import date

from _helpers import DataDirTest
from jsa import tracker


class UrlTests(unittest.TestCase):
    def test_normalize_strips_tracking(self):
        a = tracker.normalize_url("https://www.example.com/jobs/123/?utm_source=x&ref=y")
        b = tracker.normalize_url("http://example.com/jobs/123")
        self.assertEqual(a, b)

    def test_keeps_identifying_params(self):
        self.assertIn("gh_jid=42", tracker.normalize_url("https://acme.com/careers?gh_jid=42&utm_medium=z"))

    def test_linkedin_variants(self):
        a = tracker.normalize_url("https://www.linkedin.com/jobs/view/ai-engineer-at-acme-3812345678/?trk=abc")
        b = tracker.normalize_url("https://linkedin.com/jobs/view/3812345678")
        self.assertEqual(a, b)

    def test_listing_ids(self):
        self.assertEqual(tracker.listing_id("https://boards.greenhouse.io/acme/jobs/4455"), "greenhouse:4455")
        self.assertEqual(tracker.listing_id("https://jobs.lever.co/acme/0f2c7a1e-1111-2222-3333-444455556666"),
                         "lever:0f2c7a1e-1111-2222-3333-444455556666")

    def test_dedupe_key_ignores_location_suffix_and_legal_form(self):
        self.assertEqual(tracker.dedupe_key("Acme Technologies LLC", "AI Engineer - Cairo"),
                         tracker.dedupe_key("acme", "AI Engineer (Remote)"))


class TrackerTests(DataDirTest):
    def add(self, **kw):
        base = {"company": "Acme", "title": "AI Engineer", "url": "https://acme.com/jobs/1", "source": "web"}
        base.update(kw)
        return tracker.add(base)

    def test_duplicate_across_sources(self):    # scenario 13
        row, _ = self.add()
        self.assertEqual(row["id"], "J0001")
        again, dups = self.add(url="https://www.linkedin.com/jobs/view/999", source="linkedin")
        self.assertIsNone(again)
        self.assertIn("same company + title", dups[0][1])
        same_url, dups = self.add(company="Other", title="Other", url="https://acme.com/jobs/1?utm_source=x")
        self.assertIsNone(same_url)
        self.assertEqual(dups[0][1], "same URL")

    def test_submitted_requires_evidence(self):  # scenario 10
        row, _ = self.add()
        with self.assertRaises(ValueError):
            tracker.update(row["id"], {"status": "submitted"})
        self.assertEqual(tracker.load()[0]["status"], "discovered")   # rolled back, file unchanged
        r = tracker.update(row["id"], {"status": "submitted", "submission_evidence": "Greenhouse: 'Application submitted' page"},
                           today=date(2026, 12, 1))
        self.assertEqual(r["submitted_date"], "2026-12-01")
        self.assertEqual(r["follow_up"], "2026-12-08")

    def test_skipped_requires_reason_and_revisit(self):
        row, _ = self.add(content_hash="aaa", prefs_hash="p1")
        with self.assertRaises(ValueError):
            tracker.update(row["id"], {"status": "skipped"})
        r = tracker.update(row["id"], {"status": "skipped", "status_reason": "remote restricted to US"})
        self.assertEqual(tracker.should_revisit(r, "aaa", "p1"), "")
        self.assertIn("preferences changed", tracker.should_revisit(r, "aaa", "p2"))
        self.assertIn("listing text changed", tracker.should_revisit(r, "bbb", "p1"))

    def test_invalid_status_and_date(self):
        with self.assertRaises(ValueError):
            self.add(status="applied-ish")
        with self.assertRaises(ValueError):
            self.add(company="B", title="C", url="https://b.com/1", deadline="next week")

    def test_annotate_warnings(self):
        row, _ = self.add(deadline="2026-12-03", last_verified="2026-11-01")
        w = tracker.annotate(tracker.load(), date(2026, 12, 1))[0]["warnings"]
        self.assertIn("deadline in 2d", w)
        self.assertIn("re-verify", w)

    def test_counts_and_stats(self):
        r1, _ = self.add()
        tracker.update(r1["id"], {"status": "submitted", "submission_evidence": "email", "submitted_date": "2026-12-01"})
        r2, _ = self.add(company="B", title="ML Engineer", url="https://b.com/2")
        tracker.update(r2["id"], {"status": "submitted", "submission_evidence": "email", "submitted_date": "2026-12-02"})
        rows = tracker.load()
        self.assertEqual(tracker.counts_in_window(rows, "submitted_date", date(2026, 12, 2), date(2026, 12, 2)), 1)
        st = tracker.stats(rows)
        self.assertEqual(st["overall"]["submitted"], 2)
        self.assertTrue(st["sample_warning"])

    def test_unknown_columns_preserved_in_notes(self):   # scenario 16 (existing tracker edited by hand)
        self.add()
        p = tracker.tracker_path()
        text = p.read_text(encoding="utf-8-sig").splitlines()
        text[0] += ",recruiter_phone"
        text[1] += ",+1 555"
        p.write_text("\n".join(text) + "\n", encoding="utf-8")
        self.assertIn("recruiter_phone=+1 555", tracker.load()[0]["notes"])


if __name__ == "__main__":
    unittest.main()
