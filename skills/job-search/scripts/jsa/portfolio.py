"""GitHub portfolio inventory: cheap, factual signals for triage before Claude reads any code.

Uses the public GitHub REST API. A token is used only if the user put one in GITHUB_TOKEN / GH_TOKEN, and private
repositories are included only with include_private=True (explicit user authorisation). Nothing is written to
GitHub. The inventory never judges quality; it records observable facts (tests present? CI? last push?) so the
deeper review in reference/portfolio-review.md starts from evidence, and README claims can be checked against files.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from datetime import date, datetime

API = "https://api.github.com"
POLITE_DELAY_S = 0.3     # unauthenticated limit is 60 requests/hour; keep bursts small
TEST_DIR = re.compile(r"(^|/)(tests?|__tests__|spec)(/|$)|(^|/)test_[^/]+\.py$|_test\.(py|go)$|\.(test|spec)\.(js|ts|tsx|jsx)$", re.I)
CI = re.compile(r"^\.github/workflows/.+\.ya?ml$|^\.gitlab-ci\.yml$|^\.circleci/|^azure-pipelines\.yml$|^Jenkinsfile$", re.I)
DEPLOY = re.compile(r"(^|/)(Dockerfile|docker-compose\.ya?ml|compose\.ya?ml|Procfile|vercel\.json|netlify\.toml|fly\.toml|app\.yaml|"
                    r"render\.yaml|serverless\.ya?ml|.*\.tf|k8s/|helm/|chart\.yaml)", re.I)
DEPS = re.compile(r"(^|/)(requirements[^/]*\.txt|pyproject\.toml|setup\.py|Pipfile|environment\.ya?ml|package\.json|go\.mod|"
                  r"Cargo\.toml|pom\.xml|build\.gradle|Gemfile|composer\.json)$", re.I)
LOCK = re.compile(r"(^|/)(poetry\.lock|uv\.lock|Pipfile\.lock|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|go\.sum|Cargo\.lock)$", re.I)
VENDORED = re.compile(r"(^|/)(site-packages|node_modules|venv|\.venv|env/lib|vendor|dist-packages|bower_components|Lib/site-packages)/", re.I)
SECRETS = re.compile(r"(^|/)(\.env|.*\.pem|id_rsa|credentials\.json|secrets?\.(json|ya?ml))$", re.I)


def _token() -> str:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""


def _get(path: str):
    """GET from the GitHub API. Falls back to the `gh` CLI when Python cannot reach the API directly
    (e.g. TLS inspection by a proxy/antivirus that only the OS certificate store trusts)."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "job-search-skill", "X-GitHub-Api-Version": "2022-11-28"}
    if _token():
        headers["Authorization"] = f"Bearer {_token()}"
    time.sleep(POLITE_DELAY_S)
    req = urllib.request.Request(API + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8")), r.headers.get("X-RateLimit-Remaining")
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, OSError) as exc:
        gh = shutil.which("gh")
        if not gh:
            raise ConnectionError(f"cannot reach api.github.com ({exc}); install/log in to the GitHub CLI (`gh`) "
                                  "or fix Python's certificate store, or paste repo links/READMEs instead") from exc
        p = subprocess.run([gh, "api", path.lstrip("/")], capture_output=True, text=True, encoding="utf-8")
        if p.returncode != 0:
            if "404" in p.stderr or "Not Found" in p.stderr:
                raise urllib.error.HTTPError(API + path, 404, "Not Found", {}, None) from exc
            raise ConnectionError(f"gh api failed: {p.stderr.strip()[:200]}") from exc
        return json.loads(p.stdout), "n/a (via gh CLI)"


def list_repos(user: str, include_private: bool = False, include_forks: bool = False) -> tuple[list[dict], list[str]]:
    notes = []
    if include_private and _token():
        data, _ = _get("/user/repos?per_page=100&affiliation=owner&sort=pushed")
        data = [r for r in data if r["owner"]["login"].lower() == user.lower()]
    else:
        if include_private:
            notes.append("private repos requested but no GITHUB_TOKEN/GH_TOKEN set: public repos only")
        data, _ = _get(f"/users/{user}/repos?per_page=100&type=owner&sort=pushed")
    repos = []
    for r in data:
        if r.get("fork") and not include_forks:
            continue
        repos.append({"name": r["name"], "private": r["private"], "fork": r["fork"], "archived": r.get("archived", False),
                      "description": r.get("description") or "", "language": r.get("language") or "",
                      "topics": r.get("topics", []), "stars": r.get("stargazers_count", 0), "forks": r.get("forks_count", 0),
                      "pushed_at": (r.get("pushed_at") or "")[:10], "created_at": (r.get("created_at") or "")[:10],
                      "homepage": r.get("homepage") or "", "default_branch": r.get("default_branch") or "main",
                      "license": (r.get("license") or {}).get("spdx_id", ""), "size_kb": r.get("size", 0),
                      "url": r["html_url"]})
    return repos, notes


def inspect(user: str, repo: dict, today: date | None = None) -> dict:
    """File-tree facts for one repo (1-2 API calls)."""
    today = today or date.today()
    facts = dict(repo)
    try:
        tree, remaining = _get(f"/repos/{user}/{repo['name']}/git/trees/{repo['default_branch']}?recursive=1")
    except urllib.error.HTTPError as e:
        facts["error"] = "empty repository (no commits)" if e.code == 409 else f"tree unavailable: HTTP {e.code}"
        return facts
    all_paths = [t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"]
    # Committed virtualenvs / node_modules would otherwise count as the author's code and tests.
    vendored = [p for p in all_paths if VENDORED.search(p)]
    paths = [p for p in all_paths if not VENDORED.search(p)]
    facts["vendored_files_committed"] = len(vendored)
    if vendored:
        roots = sorted({VENDORED.search(p).group(0).strip("/") for p in vendored})[:5]
        facts["vendored_dirs"] = roots
    exts = {}
    for p in paths:
        ext = p.rsplit(".", 1)[-1].lower() if "." in p.split("/")[-1] else ""
        exts[ext] = exts.get(ext, 0) + 1
    readme = next((p for p in paths if re.fullmatch(r"readme(\.\w+)?", p, re.I)), "")
    readme_size = next((t.get("size", 0) for t in tree.get("tree", []) if t.get("path") == readme), 0)
    code_files = sum(v for k, v in exts.items() if k in {"py", "js", "ts", "tsx", "jsx", "go", "rs", "java", "kt", "cs", "cpp", "c", "rb", "php", "swift", "r", "scala", "dart"})
    facts.update({
        "files": len(paths), "truncated_tree": tree.get("truncated", False),
        "code_files": code_files, "notebooks": exts.get("ipynb", 0),
        "notebook_only": exts.get("ipynb", 0) > 0 and code_files == 0,
        "has_readme": bool(readme), "readme_bytes": readme_size,
        "test_files": sum(1 for p in paths if TEST_DIR.search(p)),
        "ci_files": [p for p in paths if CI.search(p)][:5],
        "deploy_files": [p for p in paths if DEPLOY.search(p)][:8],
        "dependency_files": [p for p in paths if DEPS.search(p)][:5],
        "lockfile": any(LOCK.search(p) for p in paths),
        "possible_committed_secrets": [p for p in paths if SECRETS.search(p) and not p.endswith((".example", ".sample", ".template"))][:5],
        "days_since_push": (today - datetime.fromisoformat(repo["pushed_at"]).date()).days if repo.get("pushed_at") else None,
        "api_calls_remaining": remaining,
    })
    return facts


def triage_score(f: dict) -> int:
    """Rough ordering for which repos to read first. Not a quality score and never shown as one."""
    s = 0
    s += 3 if f.get("has_readme") and f.get("readme_bytes", 0) > 1500 else 1 if f.get("has_readme") else 0
    s += 3 if f.get("test_files") else 0
    s += 2 if f.get("ci_files") else 0
    s += 2 if f.get("deploy_files") else 0
    s += 1 if f.get("dependency_files") else 0
    s += 2 if f.get("code_files", 0) >= 10 else 1 if f.get("code_files") else 0
    s -= 2 if f.get("notebook_only") else 0
    s -= 1 if f.get("archived") else 0
    s -= 1 if f.get("vendored_files_committed") else 0
    s += 1 if f.get("days_since_push") is not None and f["days_since_push"] < 365 else 0
    return s
