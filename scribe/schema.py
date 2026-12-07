"""The model's whole output contract."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Highlight(BaseModel):
    title: str = Field(description="Short user-facing headline, max ~10 words")
    summary: str = Field(description="One or two sentences for a release announcement")
    shas: list[str] = Field(description="8-char commit ids from read_release_commits that support this highlight")


class UpgradeNote(BaseModel):
    note: str = Field(description="What an existing user must check or change when upgrading")
    shas: list[str]


class ReleaseDraft(BaseModel):
    headline: str = Field(description="One sentence describing the release as a whole")
    highlights: list[Highlight]
    upgrade_notes: list[UpgradeNote] = Field(default_factory=list)
