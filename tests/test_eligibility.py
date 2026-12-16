import unittest

from _helpers import EGYPT, make_cfg
from jsa import geo
from jsa.eligibility import classify

EG = make_cfg(**EGYPT)


def st(location="", desc="", arrangement="", restrictions=None, cfg=EG, title="Engineer"):
    return classify(location, title, desc, arrangement, restrictions, cfg)


class GeoTests(unittest.TestCase):
    def test_find_countries_cities_and_aliases(self):
        self.assertEqual(geo.find_countries("Dubai, UAE"), ["AE"])
        self.assertEqual(geo.find_countries("Remote - Latin America"), [])
        self.assertEqual(geo.find_countries("Bengaluru"), ["IN"])
        self.assertEqual(geo.find_countries("Indiana"), [])           # not India
        self.assertIn("US", geo.find_countries("Remote (US only)"))
        self.assertEqual(geo.find_countries("Remote (us)"), [])       # lowercase 'us' is a word, not a country

    def test_regions(self):
        self.assertEqual(geo.find_regions("Remote - EMEA"), ["EMEA"])
        self.assertIn("MENA", geo.find_regions("Middle East and North Africa"))
        self.assertEqual(geo.resolve_place("GCC"), {"SA", "AE", "QA", "KW", "BH", "OM"})


class EgyptCandidate(unittest.TestCase):
    """Initial test case from the brief: Egypt-based, open to KSA/UAE relocation and remote."""

    def test_home_country_onsite(self):
        self.assertEqual(st("Cairo, Egypt", arrangement="onsite").status, "eligible")

    def test_remote_worldwide(self):
        self.assertEqual(st("Worldwide", arrangement="remote").status, "eligible")

    def test_remote_excluding_country(self):           # scenario 6
        e = st("Remote - United States", arrangement="remote")
        self.assertEqual((e.status, e.category), ("ineligible", "authorization"))

    def test_remote_without_policy_is_unknown_not_eligible(self):
        self.assertEqual(st("Remote", arrangement="remote").status, "unknown")

    def test_remote_mena_is_eligible_broad_emea_is_conditional(self):
        self.assertEqual(st("Remote - MENA", arrangement="remote").status, "eligible")
        self.assertEqual(st("Remote (EMEA)", arrangement="remote").status, "conditional")

    def test_gcc_onsite_sponsorship_paths(self):
        self.assertEqual(st("Riyadh, Saudi Arabia", "Visa sponsorship provided.").status, "eligible")
        self.assertEqual(st("Riyadh, Saudi Arabia", "Great team.").status, "conditional")
        self.assertEqual(st("Dubai, UAE", "We are unable to offer visa sponsorship.").status, "ineligible")

    def test_onsite_outside_preferences(self):
        e = st("Berlin, Germany", arrangement="onsite")
        self.assertEqual((e.status, e.category), ("ineligible", "preference"))

    def test_gcc_country_not_in_preferences(self):
        self.assertEqual(st("Doha, Qatar").status, "ineligible")

    def test_nationalisation_quota(self):
        self.assertEqual(st("Riyadh", "This role is for Saudi nationals only.").status, "ineligible")

    def test_requires_existing_work_authorization(self):
        e = st("Remote", "Candidates must be authorized to work in the United States.", "remote")
        self.assertEqual(e.status, "ineligible")

    def test_must_reside(self):
        self.assertEqual(st("Remote", "You must reside in Canada.", "remote").status, "ineligible")

    def test_feed_restrictions(self):
        self.assertEqual(st("", arrangement="remote", restrictions=["Egypt", "Pakistan"]).status, "eligible")
        self.assertEqual(st("", arrangement="remote", restrictions=["Germany", "Poland"]).status, "ineligible")
        self.assertEqual(st("", arrangement="remote", restrictions=["EMEA"]).status, "eligible")

    def test_language_gap_flag(self):
        e = st("Cairo", "Fluent English is required. Arabic is a plus.")
        self.assertTrue(any("English" in f for f in e.flags))

    def test_location_list_is_not_language_requirement(self):
        e = st("", arrangement="remote", restrictions=["French Polynesia", "Egypt"])
        self.assertFalse(any("French" in f for f in e.flags))

    def test_unconfigured_candidate(self):
        self.assertEqual(classify("Cairo", cfg=make_cfg()).status, "unknown")


class OtherCandidates(unittest.TestCase):
    """The classifier is not Egypt-specific."""

    def test_german_candidate_remote_eu(self):
        de = make_cfg(candidate={"home_country": "DE", "work_authorizations": ["EU"]})
        self.assertEqual(st("Remote - EU", arrangement="remote", cfg=de).status, "conditional")   # broad region
        self.assertEqual(st("Amsterdam, Netherlands", arrangement="onsite", cfg=de).status, "ineligible")  # not in relocation prefs
        de2 = make_cfg(candidate={"home_country": "DE", "work_authorizations": ["EU"], "willing_to_relocate_to": ["NL"]})
        self.assertEqual(st("Amsterdam, Netherlands", arrangement="onsite", cfg=de2).status, "eligible")

    def test_us_citizen_requirement_for_us_candidate(self):
        us = make_cfg(candidate={"home_country": "US"})
        self.assertEqual(st("Austin, TX", "US citizens only due to clearance-free contract.", cfg=us).status, "eligible")

    def test_brazil_latam_remote(self):
        br = make_cfg(candidate={"home_country": "BR"})
        self.assertEqual(st("Remote - LATAM", arrangement="remote", cfg=br).status, "eligible")

    def test_uk_nurse_onsite(self):
        gb = make_cfg(candidate={"home_country": "GB", "home_city": "London"})
        self.assertEqual(st("London, UK", "Band 5 Registered Nurse", "onsite", cfg=gb).status, "eligible")

    def test_city_relocation_preference(self):
        gb = make_cfg(candidate={"home_country": "GB", "home_city": "London", "relocate_within_country": False})
        e = st("Manchester, UK", arrangement="onsite", cfg=gb)
        self.assertEqual((e.status, e.category), ("conditional", "preference"))


if __name__ == "__main__":
    unittest.main()
