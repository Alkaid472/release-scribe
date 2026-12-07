"""Offline self-test: builds a throwaway git repo and audits a deliberately bad model draft."""
from __future__ import annotations

import subprocess
import tempfile

from .audit import audit
from .gitlog import read_range
from .render import render
from .schema import ReleaseDraft

SUBJECTS = [
    "feat(cli): add session timeline command (Refs #891)",
    "fix(cli): report timeline outcomes (Refs #891)",
    "fix(runtime)!: remove Pyodide from the sandbox registry",
    "docs(changelog): note the Pyodide removal",
    "test(memory): strip ANSI from CLI usage",
    "Bump version",
]


def _repo() -> str:
    d = tempfile.mkdtemp(prefix="scribe-selftest-")
    git = lambda *a: subprocess.run(["git", "-C", d, *a], check=True, capture_output=True, text=True).stdout
    git("init", "-q")
    git("config", "user.email", "selftest@example.invalid")
    git("config", "user.name", "selftest")
    git("commit", "-q", "--allow-empty", "-m", "chore: initial")
    git("tag", "v0.1.0")
    for s in SUBJECTS:
        git("commit", "-q", "--allow-empty", "-m", s)
    git("tag", "v0.2.0")
    return d


def run() -> int:
    repo = _repo()
    commits = read_range(repo, "v0.1.0", "v0.2.0")
    assert len(commits) == len(SUBJECTS), commits
    by = {c.subject: c.short for c in commits}
    feat, fix, brk = by[SUBJECTS[0]], by[SUBJECTS[1]], by[SUBJECTS[2]]
    bad = ReleaseDraft.model_validate({
        "headline": "Timeline command and a safer sandbox.",
        "highlights": [
            {"title": "Session timeline", "summary": "New command.", "shas": [feat, fix]},
            {"title": "Invented feature", "summary": "Not in git.", "shas": ["deadbeef"]},
        ],
        "upgrade_notes": [],
    })
    draft, rep = audit(bad, commits)
    checks = {
        "real highlight kept": rep.kept_highlights == 1,
        "invented highlight dropped": rep.dropped_highlights == ["Invented feature"],
        "invented sha reported": rep.unknown_shas == ["deadbeef"],
        "breaking commit without note flagged": rep.breaking_without_note == [brk],
        "non-conventional commit kept under Other": any(c.section == "Other changes" for c in commits),
    }
    md = render("v0.2.0", draft, commits, rep)
    checks["every commit rendered"] = all(c.subject in md for c in commits)
    checks["breaking section first"] = md.index("### Breaking changes") < md.index("### Features")
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    print(f"selftest: {sum(checks.values())}/{len(checks)} checks passed")
    return 0 if all(checks.values()) else 1
