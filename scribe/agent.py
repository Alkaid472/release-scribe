"""The OpenMinion part: one tool-using, typed-output Agent session per release."""
from __future__ import annotations

import json, re
import time
from dataclasses import dataclass

from openminion import Agent, AgentOutputValidationError, ProviderError, TurnTimeoutError, tool

from .gitlog import Commit, model_pages, read_range
from .schema import ReleaseDraft

INSTRUCTIONS = """You are Release Scribe, a release-notes writer for a software project.
1. Call read_release_commits with the from_ref and to_ref you are given and page=1.
   If the result says "more pages", call it again with the next page number until you have read the last page.
2. From those results, write the release headline, 3 to 6 highlights and any upgrade notes.
Rules:
- Every highlight and upgrade note must cite the 8-character commit ids it is based on, copied exactly from read_release_commits.
- Group related commits (same issue number like #913, same area) into one highlight.
- Prefer user-visible changes (features, fixes users would notice, security, removals) over tests and refactors.
- Add an upgrade note only for a change an existing user must act on (removed feature, changed default, breaking change).
- Do not invent features, numbers or commit ids. Plain, factual language; no marketing adjectives.
Your final reply must be only this JSON object, with no markdown and no other text: {"headline": str, "highlights": [{"title": str, "summary": str, "shas": [str]}], "upgrade_notes": [{"note": str, "shas": [str]}]}"""


@dataclass
class DraftResult:
    draft: ReleaseDraft
    session_id: str
    seconds: float
    tool_calls: int
    repaired: bool = False


REPAIR = ("Your last reply was not the required JSON object. Rewrite the same release notes as only the JSON "
          "object described in your instructions (headline, highlights with shas, upgrade_notes). No markdown.\n"
          "Your last reply was:\n")


def _strip_label(text: str) -> str:
    # OpenMinion 0.1.25 can prefix the reply body with the agent label ("openminion: ...").
    head, sep, rest = text.partition(": ")
    return rest if sep and head.isidentifier() and len(head) < 40 else text


_SHA = re.compile(r"`([0-9a-f]{7,40})`")
_BARE_SHA = re.compile(r"(?<![0-9A-Za-z])([0-9a-f]{8})(?![0-9A-Za-z])")


def _line_shas(line: str) -> list[str]:
    # Backticked ids first; small models also write bare ids like **(518f73e8, f71eb0e3)**.
    return _SHA.findall(line) or _BARE_SHA.findall(line)


def parse_json_draft(text: str) -> ReleaseDraft | None:
    """Recover a ReleaseDraft from a reply that wraps a JSON object in prose, or uses
    {"text": ...} highlights instead of {"title", "summary"}."""
    text = _strip_label(text)
    start = text.find("{")
    while start != -1:
        try:
            obj, _ = json.JSONDecoder().raw_decode(text[start:])
        except ValueError:
            start = text.find("{", start + 1)
            continue
        if isinstance(obj, dict) and "highlights" in obj:
            hl = []
            for h in obj.get("highlights") or []:
                if not isinstance(h, dict):
                    continue
                body = h.get("summary") or h.get("text") or ""
                title = h.get("title")
                if not title:
                    title, _, rest = body.partition(": ")
                    body = rest or body
                hl.append({"title": title.strip(), "summary": body.strip(), "shas": h.get("shas") or []})
            notes = [{"note": n.get("note") or n.get("text") or "", "shas": n.get("shas") or []}
                     for n in obj.get("upgrade_notes") or [] if isinstance(n, dict)]
            if hl:
                return ReleaseDraft.model_validate({"headline": obj.get("headline") or "Release notes",
                                                    "highlights": hl, "upgrade_notes": notes})
        start = text.find("{", start + 1)
    return None
_BULLET = re.compile(r"^\s*[-*]\s+\*\*(?P<title>[^*]+?)[:.]?\*\*\s*[:\u2014-]*\s*(?P<rest>.+)$")


def parse_markdown_draft(text: str) -> ReleaseDraft | None:
    """Recover a ReleaseDraft from a markdown reply ("- **Title** - summary (`sha`)").

    Small models often answer in markdown even when told to return JSON. The
    commit ids are what matter, and the audit verifies every one afterwards.
    """
    text = _strip_label(text)
    headline, highlights, notes, section = "", [], [], "highlights"
    for line in text.splitlines():
        low = line.strip().lower()
        if low.startswith("#"):
            section = "upgrade" if "upgrade" in low else ("highlights" if "highlight" in low else section)
            if not headline and low.startswith("# "):
                headline = line.strip("# ").strip()
            continue
        shas = _line_shas(line)
        m = _BULLET.match(line)
        if section == "upgrade" and line.strip().startswith(("-", "*")) and shas:
            notes.append({"note": _BARE_SHA.sub("", _SHA.sub("", line.strip("-* "))).strip(" ()*,"), "shas": shas})
        elif m and shas:
            summary = re.split(r"\s*\*\*Commits?:\*\*|\s*\(`|\s*\*\*\(", m.group("rest"))[0].strip(" ;")
            highlights.append({"title": m.group("title").strip(), "summary": summary, "shas": shas})
    if not highlights:
        return None
    return ReleaseDraft.model_validate({"headline": headline or "Release notes", "highlights": highlights,
                                        "upgrade_notes": notes})


def _repair(raw: str, session_id: str, agent_id: str | None, timeout: float) -> ReleaseDraft:
    with Agent(name="release-scribe", agent_id=agent_id, instructions=INSTRUCTIONS, tools=[],
               output_type=ReleaseDraft, session_id=session_id) as agent:
        try:
            res = agent.run(REPAIR + _strip_label(raw)[:6000], timeout_seconds=timeout)
        except AgentOutputValidationError as exc:
            parsed = parse_json_draft(exc.raw_text) or parse_markdown_draft(exc.raw_text)
            if parsed is None:
                raise
            return parsed
    return res.output


def make_read_release_commits_tool(repo: str, calls: list[tuple[str, str]]):
    @tool(min_scope="READ_ONLY", idempotent=True)
    def read_release_commits(from_ref: str, to_ref: str, page: int = 1) -> str:
        """Read one page of the user-visible commits between two git refs, grouped by section, as 'sha scope: description' lines."""
        calls.append((from_ref, to_ref))
        commits = read_range(repo, from_ref, to_ref)
        pages = model_pages(commits)
        page = max(1, min(int(page or 1), len(pages)))
        more = f"more pages: call again with page={page + 1}" if page < len(pages) else "last page"
        head = f"{len(commits)} commits in {from_ref}..{to_ref}; page {page} of {len(pages)} ({more})"
        return head + "\n" + pages[page - 1]

    return read_release_commits


def draft_notes(repo: str, from_ref: str, to_ref: str, session_id: str, *, agent_id: str | None = None,
                timeout: float = 900) -> DraftResult:
    calls: list[tuple[str, str]] = []
    read_release_commits = make_read_release_commits_tool(repo, calls)
    t0 = time.monotonic()
    with Agent(name="release-scribe", agent_id=agent_id, instructions=INSTRUCTIONS, tools=[read_release_commits],
               forced_tools=["read_release_commits"], output_type=ReleaseDraft, session_id=session_id) as agent:
        try:
            res = agent.run(f"Draft release notes for {to_ref}. from_ref={from_ref} to_ref={to_ref}",
                            timeout_seconds=timeout)
            draft, sid, repaired = res.output, res.session_id or session_id, False
        except AgentOutputValidationError as exc:
            if "turn time limit reached" in exc.raw_text:
                raise
            parsed = parse_json_draft(exc.raw_text) or parse_markdown_draft(exc.raw_text)
            if parsed is not None:
                draft, sid, repaired = parsed, session_id, True
            else:
                # One repair turn in the same OpenMinion session instead of failing the run.
                draft, sid, repaired = _repair(exc.raw_text, session_id, agent_id, timeout / 2), session_id, True
    return DraftResult(draft, sid, time.monotonic() - t0, len(calls), repaired)


def revise_notes(previous: ReleaseDraft, request: str, session_id: str, *, agent_id: str | None = None,
                 timeout: float = 400) -> DraftResult:
    t0 = time.monotonic()
    with Agent(name="release-scribe", agent_id=agent_id, instructions=INSTRUCTIONS, tools=[],
               output_type=ReleaseDraft, session_id=session_id) as agent:
        res = agent.run(
            "Revise the release notes you drafted earlier in this session. Keep citing only commit ids "
            f"you saw from read_release_commits. Change requested by the maintainer: {request}\n"
            f"Current draft JSON: {previous.model_dump_json()}",
            timeout_seconds=timeout)
    return DraftResult(res.output, res.session_id or session_id, time.monotonic() - t0, 0)


__all__ = ["draft_notes", "revise_notes", "DraftResult", "ProviderError", "TurnTimeoutError",
           "AgentOutputValidationError", "Commit"]
