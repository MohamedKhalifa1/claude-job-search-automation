"""Shared test setup: import path, isolated data directory, config builders."""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "job-search"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

from jsa import config as cfgmod  # noqa: E402
from jsa import paths  # noqa: E402


def make_cfg(**overrides) -> dict:
    """DEFAULTS deep-merged with nested overrides, e.g. make_cfg(candidate={"home_country": "EG"})."""
    return cfgmod._merge(copy.deepcopy(cfgmod.DEFAULTS), overrides)


EGYPT = dict(candidate={"home_country": "EG", "home_city": "Cairo", "timezone": "Africa/Cairo",
                        "willing_to_relocate_to": ["SA", "AE"], "languages": {"ar": "native", "en": "conversational"},
                        "career_start": "2024-07"})


class DataDirTest(unittest.TestCase):
    """Each test gets a fresh, empty data directory."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data = Path(self._tmp.name)
        paths.set_override(self.data)
        os.environ["JOBSEARCH_HOME"] = str(self.data)

    def tearDown(self):
        paths.set_override(None)
        os.environ.pop("JOBSEARCH_HOME", None)
        self._tmp.cleanup()
