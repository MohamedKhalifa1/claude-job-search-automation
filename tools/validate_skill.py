#!/usr/bin/env python3
"""Structural validation for the skill and a pre-publication secrets/personal-data scan.

    python tools/validate_skill.py            # validate skills/job-search
    python tools/validate_skill.py --scan     # also scan every tracked file for secrets and personal data

Checks follow the Agent Skills spec and authoring guidance: frontmatter fields and limits, body length,
links resolve, every reference file reachable directly from SKILL.md, and portability (only spec fields,
forward-slash paths). Exit code 1 on any error.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "skills" / "job-search"
SPEC_FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}

SECRET_PATTERNS = [
    (r"gh[pousr]_[A-Za-z0-9]{30,}", "GitHub token"),
    (r"sk-(ant-)?[A-Za-z0-9_-]{20,}", "API key"),
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----", "private key"),
    (r"xox[abpr]-[A-Za-z0-9-]{10,}", "Slack token"),
    (r"AIza[0-9A-Za-z_-]{35}", "Google API key"),
]
PERSONAL_PATTERNS = [
    (r"[A-Za-z0-9._%+-]+@(gmail|yahoo|hotmail|outlook|icloud)\.com", "personal email address"),
    (r"\+\d{1,3}[\s-]?\d{2,4}[\s-]?\d{3,4}[\s-]?\d{3,4}", "phone number"),
    (r"linkedin\.com/in/[A-Za-z0-9-]+", "LinkedIn profile URL"),
]
ALLOWLIST_FILES = {"tools/validate_skill.py"}


def parse_frontmatter(text: str) -> tuple[dict, str, list[str]]:
    errors = []
    if not text.startswith("---\n"):
        return {}, text, ["SKILL.md must start with '---' frontmatter on line 1"]
    end = text.find("\n---\n", 4)
    if end < 0:
        return {}, text, ["frontmatter not closed"]
    raw, body = text[4:end], text[end + 5:]
    fm, key = {}, None
    for line in raw.splitlines():
        if not line.strip():
            continue
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if m and not line.startswith(" "):
            key = m.group(1)
            fm[key] = m.group(2).strip()
        elif key and line.startswith(" "):
            fm[key] = (fm[key] + " " + line.strip()).strip() if fm[key] else "{nested}"
        else:
            errors.append(f"cannot parse frontmatter line: {line!r}")
    return fm, body, errors


def validate() -> list[str]:
    errors = []
    skill_md = SKILL / "SKILL.md"
    text = skill_md.read_text(encoding="utf-8").replace("\r\n", "\n")   # tolerate CRLF checkouts
    fm, body, errs = parse_frontmatter(text)
    errors += errs
    name, desc = fm.get("name", ""), fm.get("description", "")
    if not re.fullmatch(r"[a-z0-9-]{1,64}", name):
        errors.append(f"name {name!r}: 1-64 chars, lowercase letters, digits, hyphens")
    if re.search(r"anthropic|claude", name):
        errors.append("name must not contain reserved words 'anthropic' or 'claude'")
    if name != SKILL.name:
        errors.append(f"name {name!r} should match the folder name {SKILL.name!r}")
    if not desc or len(desc) > 1024:
        errors.append(f"description must be 1-1024 chars (is {len(desc)})")
    if re.search(r"<[^>]+>", desc):
        errors.append("description must not contain XML/HTML tags")
    if re.match(r"(I|You)\b", desc):
        errors.append("description should be written in the third person")
    extra = set(fm) - SPEC_FIELDS
    if extra:
        errors.append(f"non-spec frontmatter fields {sorted(extra)} break claude.ai/API uploads")
    if len(fm.get("compatibility", "")) > 500:
        errors.append("compatibility must be <= 500 chars")
    n_body = len(body.splitlines())
    if n_body > 500:
        errors.append(f"SKILL.md body is {n_body} lines (keep under 500)")

    links = re.findall(r"\]\(([^)#]+?)(?:#[^)]*)?\)", body)
    for target in links:
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        if "\\" in target:
            errors.append(f"backslash path in link {target!r}")
        if not (SKILL / target).exists():
            errors.append(f"SKILL.md links to missing file {target!r}")
    linked = {(SKILL / t).resolve() for t in links if not t.startswith("http")}
    for ref in (SKILL / "reference").glob("*.md"):
        if ref.resolve() not in linked:
            errors.append(f"{ref.relative_to(SKILL)} is not linked directly from SKILL.md")
        for t in re.findall(r"\]\(([^)#]+?)(?:#[^)]*)?\)", ref.read_text(encoding="utf-8")):
            if not t.startswith("http") and not (ref.parent / t).exists():
                errors.append(f"{ref.relative_to(SKILL)} links to missing file {t!r}")
    for f in SKILL.rglob("*.md"):
        if f.name != "SKILL.md" and len(f.read_text(encoding="utf-8").splitlines()) > 100:
            head = "\n".join(f.read_text(encoding="utf-8").splitlines()[:15]).lower()
            if "contents" not in head:
                errors.append(f"{f.relative_to(SKILL)} is over 100 lines without a table of contents")
    return errors


def scan() -> list[str]:
    errors = []
    try:
        files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=REPO,
                               capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        files = [str(p.relative_to(REPO)).replace("\\", "/") for p in REPO.rglob("*") if p.is_file() and ".git" not in p.parts]
    for rel in files:
        if rel in ALLOWLIST_FILES:
            continue
        p = REPO / rel
        if rel.startswith(".job-search") or "/.job-search/" in rel:
            errors.append(f"{rel}: personal data directory must never be committed")
        if p.suffix.lower() in {".pdf", ".docx", ".doc"}:
            errors.append(f"{rel}: document files are not expected in the repository (CVs?)")
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for pat, what in SECRET_PATTERNS + PERSONAL_PATTERNS:
            for m in re.finditer(pat, text):
                errors.append(f"{rel}: possible {what}: {m.group(0)[:12]}...")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", action="store_true")
    a = ap.parse_args()
    errors = validate() + (scan() if a.scan else [])
    for e in errors:
        print(f"ERROR: {e}")
    print("OK" if not errors else f"{len(errors)} problem(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
