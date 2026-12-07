"""release-scribe: draft audited release notes from git history with an OpenMinion agent."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from . import agent as ag
from .audit import audit
from .gitlog import read_range
from .render import render
from .schema import ReleaseDraft

STATE = Path(os.environ.get("RELEASE_SCRIBE_STATE", Path.home() / ".release-scribe" / "state.json"))


def _say(msg: str) -> None:
    print(f"\033[36m▸\033[0m {msg}", flush=True)


def _load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def _save_state(st: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=2))


def _approve(path: Path, md: str, assume: str | None) -> bool:
    print("\n" + "─" * 72 + "\n" + md[:2500] + ("\n…" if len(md) > 2500 else "") + "\n" + "─" * 72)
    if assume == "yes":
        _say(f"approval: --yes given, writing {path}")
        return True
    if assume == "no" or not sys.stdin.isatty():
        _say("approval: not granted (use --yes in non-interactive runs); nothing written")
        return False
    return input(f"Write {path}? [y/N] ").strip().lower() in ("y", "yes")


def _finish(args, key: str, st: dict, commits, result: ag.DraftResult, model_label: str) -> int:
    draft, rep = audit(result.draft, commits)
    _say(f"audit: {rep.kept_highlights} highlights kept, {len(rep.dropped_highlights)} dropped, "
         f"{len(rep.unknown_shas)} invented commit ids removed, {len(rep.breaking_without_note)} breaking commits without a note")
    md = render(getattr(args, "title", None) or args.to_ref, draft, commits, rep, args.repo_url, model_label)
    st[key].update(session_id=result.session_id, draft=draft.model_dump(), audit=rep.__dict__)
    _save_state(st)
    out = Path(args.out)
    if _approve(out, md, "yes" if args.yes else ("no" if args.no else None)):
        out.write_text(md)
        _say(f"wrote {out} ({len(md.splitlines())} lines)")
    return 0


def cmd_draft(args) -> int:
    repo = os.path.abspath(args.repo)
    commits = read_range(repo, args.from_ref, args.to_ref)
    _say(f"git: {len(commits)} non-merge commits in {args.from_ref}..{args.to_ref}")
    key = hashlib.sha1(f"{repo}|{args.from_ref}|{args.to_ref}".encode()).hexdigest()[:12]
    st = _load_state()
    st[key] = {"repo": repo, "from_ref": args.from_ref, "to_ref": args.to_ref, "repo_url": args.repo_url, "out": args.out,
               "title": args.title}
    st["last"] = key
    session_id = f"release-scribe-{key}"
    _say(f"agent: OpenMinion session {session_id} (tool read_release_commits, typed ReleaseDraft output)")
    try:
        res = ag.draft_notes(repo, args.from_ref, args.to_ref, session_id, agent_id=args.agent)
    except ag.ProviderError as exc:
        _say(f"provider failed: {exc.code}: {exc.message}")
        return 1
    except ag.AgentOutputValidationError as exc:
        _say("model output failed validation against ReleaseDraft; raw reply:")
        print(getattr(exc, "raw_text", str(exc))[:2000])
        return 2
    _say(f"agent: done in {res.seconds:.0f}s, read_release_commits calls: {res.tool_calls}"
         + (" (reply was not JSON; recovered the draft from it)" if res.repaired else ""))
    return _finish(args, key, st, commits, res, args.model_label)


def cmd_revise(args) -> int:
    st = _load_state()
    key = st.get("last")
    if not key:
        _say("no previous draft; run `release-scribe draft` first")
        return 1
    run = st[key]
    for k in ("repo_url", "out"):
        if getattr(args, k) is None:
            setattr(args, k, run.get(k))
    args.to_ref, args.title = run["to_ref"], run.get("title")
    commits = read_range(run["repo"], run["from_ref"], run["to_ref"])
    _say(f"agent: continuing OpenMinion session {run['session_id']} with: {args.request!r}")
    prev = ReleaseDraft.model_validate(run["draft"])
    try:
        res = ag.revise_notes(prev, args.request, run["session_id"], agent_id=args.agent)
    except ag.ProviderError as exc:
        _say(f"provider failed: {exc.code}: {exc.message}")
        return 1
    _say(f"agent: revised in {res.seconds:.0f}s")
    return _finish(args, key, st, commits, res, args.model_label)


def cmd_selftest(args) -> int:
    """Offline: no model, no network. Exercises git parsing, audit and rendering."""
    from .selftest import run
    return run()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="release-scribe", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--agent", default=None, help="OpenMinion agent profile id")
    common.add_argument("--repo-url", default=None, help="https URL used to link commits")
    common.add_argument("--out", default=None, help="file to write (default RELEASE_NOTES.md)")
    common.add_argument("--model-label", default=os.environ.get("RELEASE_SCRIBE_MODEL_LABEL", ""))
    g = common.add_mutually_exclusive_group()
    g.add_argument("--yes", action="store_true", help="approve writing without a prompt")
    g.add_argument("--no", action="store_true", help="preview only, never write")
    d = sub.add_parser("draft", parents=[common], help="draft notes for a git range")
    d.add_argument("--repo", default=".")
    d.add_argument("--from", dest="from_ref", required=True)
    d.add_argument("--to", dest="to_ref", default="HEAD")
    d.add_argument("--title", default=None, help="heading for the notes (default: the --to ref)")
    d.set_defaults(fn=cmd_draft)
    r = sub.add_parser("revise", parents=[common], help="revise the last draft in the same session")
    r.add_argument("request")
    r.set_defaults(fn=cmd_revise)
    s = sub.add_parser("selftest", help="offline checks, no model")
    s.set_defaults(fn=cmd_selftest)
    args = p.parse_args(argv)
    if getattr(args, "out", "x") is None and args.cmd == "draft":
        args.out = "RELEASE_NOTES.md"
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
