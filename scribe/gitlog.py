"""Deterministic git reading. The model never runs git; it only sees this output."""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field

_REF = re.compile(r"^[A-Za-z0-9._/@~^-]{1,100}$")
_CONV = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?:\s*(?P<desc>.+)$")
_REFS = re.compile(r"#(\d+)")

SECTION_BY_TYPE = {
    "feat": "Features",
    "fix": "Fixes",
    "perf": "Performance",
    "refactor": "Refactoring",
    "docs": "Documentation",
    "test": "Tests",
    "build": "Build & release",
    "ci": "Build & release",
    "chore": "Maintenance",
    "style": "Maintenance",
}
SECTION_ORDER = ["Breaking changes", "Features", "Fixes", "Performance", "Refactoring",
                 "Documentation", "Tests", "Build & release", "Maintenance", "Other changes"]


@dataclass
class Commit:
    sha: str
    subject: str
    body: str = ""
    type: str = ""
    scope: str = ""
    breaking: bool = False
    refs: list[str] = field(default_factory=list)

    @property
    def short(self) -> str:
        return self.sha[:8]

    @property
    def section(self) -> str:
        if self.breaking:
            return "Breaking changes"
        return SECTION_BY_TYPE.get(self.type, "Other changes")


def parse_commit(sha: str, subject: str, body: str = "") -> Commit:
    c = Commit(sha=sha, subject=subject.strip(), body=body.strip())
    m = _CONV.match(c.subject)
    if m:
        c.type, c.scope = m.group("type"), (m.group("scope") or "")
        c.breaking = bool(m.group("bang"))
    if "BREAKING CHANGE" in c.body or "BREAKING-CHANGE" in c.body:
        c.breaking = True
    c.refs = sorted(set(_REFS.findall(c.subject + " " + c.body)), key=int)
    return c


def validate_ref(ref: str) -> str:
    if not _REF.match(ref) or ref.startswith("-") or ".." in ref:
        raise ValueError(f"unsafe git ref: {ref!r}")
    return ref


def read_range(repo: str, from_ref: str, to_ref: str, limit: int = 400) -> list[Commit]:
    validate_ref(from_ref)
    validate_ref(to_ref)
    fmt = "%H%x1f%s%x1f%b%x1e"
    out = subprocess.run(
        ["git", "-C", repo, "log", "--no-merges", f"--max-count={limit}", f"--format={fmt}", f"{from_ref}..{to_ref}"],
        check=True, capture_output=True, text=True,
    ).stdout
    commits = []
    for rec in out.split("\x1e"):
        rec = rec.strip("\n")
        if not rec.strip():
            continue
        sha, subject, body = (rec.split("\x1f") + ["", ""])[:3]
        commits.append(parse_commit(sha.strip(), subject, body))
    return commits


def compact(commits: list[Commit]) -> str:
    """One line per commit (used by tests and debugging)."""
    lines = [f"{c.short} | {c.section} | {c.subject}" for c in commits]
    return "\n".join(lines)


USER_VISIBLE = ("Breaking changes", "Features", "Fixes", "Performance", "Other changes")
_REFS_TAIL = re.compile(r"\s*\(Refs? (#\d+)\)")


def model_line(c: Commit, width: int = 96) -> str:
    """Short line for the model: sha, scope and description, issue refs kept."""
    m = _CONV.match(c.subject)
    desc = m.group("desc") if m else c.subject
    desc = _REFS_TAIL.sub(r" \1", desc)
    scope = f"{c.scope}: " if c.scope else ""
    return f"{c.short} {scope}{desc}"[:width]


def model_pages(commits: list[Commit], budget: int = 1050) -> list[str]:
    """Split the user-visible commits into pages that fit OpenMinion's tool-result cap.

    OpenMinion 0.1.25 cuts every string inside a tool result to 1200 characters
    (``TOOL_MESSAGE_STRING_LIMIT`` in the brain loop, independent of
    ``agent_loop_tool_result_max_chars``), so a release is served in pages that fit.
    Internal commits (tests, docs, refactors, build, chores) are only counted; they
    still appear in the deterministic "All changes" list of the rendered notes.
    """
    pages: list[list[str]] = [[]]
    size = 0
    for sec in USER_VISIBLE:
        items = [c for c in commits if c.section == sec]
        if not items:
            continue
        block = [f"## {sec}"] + [model_line(c) for c in items]
        for line in block:
            if size + len(line) + 1 > budget and pages[-1]:
                pages.append([f"## {sec} (continued)"] if not line.startswith("## ") else [])
                size = sum(len(x) + 1 for x in pages[-1])
            pages[-1].append(line)
            size += len(line) + 1
    internal = [c for c in commits if c.section not in USER_VISIBLE]
    if internal:
        counts: dict[str, int] = {}
        for c in internal:
            counts[c.section] = counts.get(c.section, 0) + 1
        pages[-1].append("## Internal (not listed): " + ", ".join(f"{n} {k.lower()}" for k, n in counts.items()))
    return ["\n".join(p) for p in pages]
