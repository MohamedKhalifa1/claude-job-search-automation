"""Where user data lives. The skill itself never stores personal data inside its own directory.

Resolution order for the data directory (first match wins):
  1. --data-dir CLI flag (handled by the CLI, passed in as `override`)
  2. JOBSEARCH_HOME environment variable
  3. ./.job-search in the current working directory, if it exists
  4. ~/.job-search
"""
from __future__ import annotations

import os
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
TEMPLATES_DIR = SKILL_DIR / "templates"

_override: Path | None = None


def set_override(path: str | os.PathLike | None) -> None:
    global _override
    _override = Path(path).expanduser().resolve() if path else None


def data_dir() -> Path:
    if _override:
        return _override
    env = os.environ.get("JOBSEARCH_HOME")
    if env:
        return Path(env).expanduser().resolve()
    local = Path.cwd() / ".job-search"
    if local.is_dir():
        return local.resolve()
    return (Path.home() / ".job-search").resolve()


def sub(*parts: str, create: bool = False) -> Path:
    p = data_dir().joinpath(*parts)
    if create:
        (p if not p.suffix else p.parent).mkdir(parents=True, exist_ok=True)
    return p
