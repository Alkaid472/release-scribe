"""Markdown rendering. Sections come from commit metadata, never from the model."""
from __future__ import annotations

from .audit import AuditReport
from .gitlog import SECTION_ORDER, Commit
from .schema import ReleaseDraft


def _link(sha: str, repo_url: str | None) -> str:
    return f"[`{sha}`]({repo_url.rstrip('/')}/commit/{sha})" if repo_url else f"`{sha}`"


def render(version: str, draft: ReleaseDraft | None, commits: list[Commit], rep: AuditReport | None,
           repo_url: str | None = None, model_label: str = "") -> str:
    out = [f"# {version}", ""]
    if draft:
        out += [draft.headline, "", "## Highlights", ""]
        for h in draft.highlights:
            refs = ", ".join(_link(s, repo_url) for s in h.shas)
            out.append(f"- **{h.title}** — {h.summary} ({refs})")
        out.append("")
        if draft.upgrade_notes:
            out += ["## Upgrade notes", ""]
            for n in draft.upgrade_notes:
                out.append(f"- {n.note} ({', '.join(_link(s, repo_url) for s in n.shas)})")
            out.append("")
    if rep and rep.breaking_without_note:
        out += ["> **Review needed:** breaking commits without an upgrade note: "
                + ", ".join(f"`{s}`" for s in rep.breaking_without_note), ""]
    out += ["## All changes", ""]
    for sec in SECTION_ORDER:
        items = [c for c in commits if c.section == sec]
        if not items:
            continue
        out += [f"### {sec} ({len(items)})", ""]
        for c in items:
            out.append(f"- {c.subject} ({_link(c.short, repo_url)})")
        out.append("")
    foot = f"_{len(commits)} commits. Highlights drafted by an OpenMinion agent{(' on ' + model_label) if model_label else ''}; "
    foot += "every highlight cites commits that were verified against `git log`._"
    if rep and not rep.clean:
        foot += f"\n_Audit: dropped {len(rep.dropped_highlights)} highlight(s) and {len(rep.unknown_shas)} unknown commit id(s) the model invented._"
    out.append(foot)
    return "\n".join(out) + "\n"
