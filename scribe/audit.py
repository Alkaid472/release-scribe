"""Check the model's draft against the commits it was given. Evidence wins over prose."""
from __future__ import annotations

from dataclasses import dataclass, field

from .gitlog import Commit
from .schema import ReleaseDraft


@dataclass
class AuditReport:
    kept_highlights: int = 0
    dropped_highlights: list[str] = field(default_factory=list)
    unknown_shas: list[str] = field(default_factory=list)
    dropped_upgrade_notes: list[str] = field(default_factory=list)
    breaking_without_note: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not (self.dropped_highlights or self.unknown_shas or self.dropped_upgrade_notes)


def _resolve(sha: str, commits: list[Commit]) -> Commit | None:
    s = sha.strip().strip("`").lower()
    if len(s) < 7:
        return None
    matches = [c for c in commits if c.sha.startswith(s[:8])]
    return matches[0] if len(matches) == 1 else None


def audit(draft: ReleaseDraft, commits: list[Commit]) -> tuple[ReleaseDraft, AuditReport]:
    by_prefix = commits
    rep = AuditReport()
    highlights = []
    for h in draft.highlights:
        good = []
        for s in h.shas:
            c = _resolve(s, by_prefix)
            if c is None:
                rep.unknown_shas.append(s)
            elif c.short not in good:
                good.append(c.short)
        if good:
            highlights.append(h.model_copy(update={"shas": good}))
        else:
            rep.dropped_highlights.append(h.title)
    notes = []
    for n in draft.upgrade_notes:
        good = [c.short for s in n.shas if (c := _resolve(s, by_prefix))]
        if good:
            notes.append(n.model_copy(update={"shas": sorted(set(good))}))
        else:
            rep.dropped_upgrade_notes.append(n.note)
    covered = {s for n in notes for s in n.shas}
    rep.breaking_without_note = [c.short for c in commits if c.breaking and c.short not in covered]
    rep.kept_highlights = len(highlights)
    return draft.model_copy(update={"highlights": highlights, "upgrade_notes": notes}), rep
