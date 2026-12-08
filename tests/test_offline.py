from scribe.audit import audit
from scribe.gitlog import parse_commit, validate_ref
from scribe.schema import ReleaseDraft
from scribe.selftest import run
import pytest


def test_selftest_passes():
    assert run() == 0


def test_conventional_parsing():
    c = parse_commit("a" * 40, "feat(api)!: drop v1 routes (Refs #12)", "")
    assert (c.type, c.scope, c.breaking, c.refs, c.section) == ("feat", "api", True, ["12"], "Breaking changes")
    assert parse_commit("b" * 40, "fix: x", "BREAKING CHANGE: y").breaking


@pytest.mark.parametrize("ref", ["--output=/tmp/x", "a..b", "v1;rm -rf /", "$(id)"])
def test_unsafe_refs_rejected(ref):
    with pytest.raises(ValueError):
        validate_ref(ref)


def test_short_or_ambiguous_sha_not_accepted():
    commits = [parse_commit("abcdef12" + "0" * 32, "fix: a"), parse_commit("abcdef12" + "1" * 32, "fix: b")]
    d = ReleaseDraft.model_validate({"headline": "h", "highlights": [{"title": "t", "summary": "s", "shas": ["abc", "abcdef12"]}]})
    _, rep = audit(d, commits)
    assert rep.kept_highlights == 0 and rep.unknown_shas == ["abc", "abcdef12"]


def test_model_pages_fit_openminion_tool_result_cap():
    from scribe.gitlog import model_pages
    commits = [parse_commit(f"{i:08x}" + "0" * 32, f"fix(area{i % 7}): change number {i} with a fairly long description text (Refs #{i})") for i in range(120)]
    commits += [parse_commit(f"{i:08x}" + "1" * 32, f"test: internal {i}") for i in range(500, 520)]
    pages = model_pages(commits)
    assert len(pages) > 1 and all(len(p) <= 1150 for p in pages)
    body = "\n".join(pages)
    assert all(c.short in body for c in commits[:120])
    assert "20 tests" in pages[-1] and "internal 5" not in body


def test_markdown_reply_is_recovered():
    from scribe.agent import parse_markdown_draft
    md = """openminion: # Release notes: dev

## Highlights

- **Resume agent runs** — `Agent.run` supports resume. **Commits:** `518f73e8` 【#941】
- **Continue the latest CLI session:** Added `sessions continue --last`. (`f71eb0e3`, `0fe4038b`)
- a bullet without a commit id

## Upgrade notes

- Pyodide was removed from the sandbox registry. (`cc3afcc8`)
"""
    d = parse_markdown_draft(md)
    assert [h.shas for h in d.highlights] == [["518f73e8"], ["f71eb0e3", "0fe4038b"]]
    assert d.highlights[0].title == "Resume agent runs" and d.highlights[0].summary.startswith("`Agent.run`")
    assert d.upgrade_notes[0].shas == ["cc3afcc8"]
    assert parse_markdown_draft("Stopped: turn time limit reached") is None


def test_parse_json_wrapped_in_prose():
    from scribe.agent import parse_json_draft
    raw = ('openminion: I will reformat.{"headline":"H","highlights":[{"text":"Resume runs: resume=True added.",'
           '"shas":["518f73e8"]}],"upgrade_notes":[]}')
    d = parse_json_draft(raw)
    assert d and d.highlights[0].title == "Resume runs" and d.highlights[0].shas == ["518f73e8"]


def test_parse_markdown_bare_shas():
    from scribe.agent import parse_markdown_draft
    md = "# R\n\n## Highlights\n\n- **Continue sessions:** Added --last. **(f71eb0e3, 0fe4038b)**\n"
    d = parse_markdown_draft(md)
    assert d and d.highlights[0].shas == ["f71eb0e3", "0fe4038b"]
    assert d.highlights[0].summary == "Added --last."
