# Release Scribe

Audited release notes from git history, drafted by an **OpenMinion 0.1** agent.

Release Scribe reads the commits between two git refs, has an OpenMinion agent write
the headline, highlights and upgrade notes, and then **checks every commit id the model
cites against `git log`** before anything is written. Invented commit ids and highlights
with no real evidence are dropped, breaking commits without an upgrade note are flagged,
and the full change list is generated deterministically from commit metadata. Nothing is
written to disk until a maintainer approves it.

Built for [Cortensor Hackathon #5](https://dorahacks.io/hackathon/2418/detail) (release assistant idea).

- Demo video: see [Demo](#demo)
- Bug found in OpenMinion while building this: [openminion#1035](https://github.com/openminion/openminion/issues/1035), fix PR [openminion#1036](https://github.com/openminion/openminion/pull/1036)
- License: MIT

## Why

Release notes are a repeatable chore every Cortensor/OpenMinion builder has. An LLM is good
at grouping 30-100 commits into a few readable highlights, but it is also happy to invent a
feature or a commit id. Release Scribe keeps the model for the writing and keeps git as the
source of truth:

| Part | Who does it |
| --- | --- |
| Reading git, parsing Conventional Commits, breaking-change detection | deterministic Python (`scribe/gitlog.py`) |
| Headline, 3-6 grouped highlights, upgrade notes | OpenMinion agent (`scribe/agent.py`) |
| Verifying every cited commit id, dropping unsupported claims | deterministic audit (`scribe/audit.py`) |
| "All changes" list grouped by section | deterministic renderer (`scribe/render.py`) |
| Writing the file | only after approval (`--yes` or an interactive y/N) |

## The OpenMinion SDK workflow

```
release-scribe draft --repo . --from v0.1.25 --to HEAD
        │
        ├─ gitlog.read_range()            git log --no-merges v0.1.25..HEAD  (refs validated, no shell)
        │
        ├─ openminion.Agent(              one SDK session per release range
        │     instructions=...,           "cite 8-char commit ids copied from the tool"
        │     tools=[read_release_commits],   @openminion.tool(min_scope="READ_ONLY", idempotent=True)
        │     forced_tools=["read_release_commits"],
        │     output_type=ReleaseDraft,   pydantic model: headline / highlights[shas] / upgrade_notes[shas]
        │     session_id="release-scribe-<hash of repo+range>")
        │   .run("Draft release notes for HEAD. from_ref=v0.1.25 to_ref=HEAD")
        │        └─ the model calls read_release_commits(page=1..n) and answers
        │
        ├─ audit()                        every sha must resolve to exactly one commit in the range
        ├─ render()                       Markdown with commit links
        └─ approval gate                  preview, then write only with --yes / "y"

release-scribe revise "shorter, mention the security fixes first"
        └─ same session_id, new Agent turn with the previous draft → audited again
```

The tool the model gets is paged (`read_release_commits(from_ref, to_ref, page)`), lists only
user-visible commits (breaking, features, fixes, performance, other) grouped by section, and
counts internal commits (tests, docs, refactors, build, chores). Every page fits inside
OpenMinion's 1,200-character tool-result string cap (see findings below).

If the model answers in Markdown instead of the requested JSON (common with small models),
Release Scribe recovers the bullets and their commit ids from the reply, and the audit still
verifies every id. If nothing can be recovered it does one repair turn in the same session.

## Setup

Requirements: Python 3.11+, git, and an OpenAI-compatible model endpoint (any OpenMinion
provider works; the demo used a free public endpoint).

```bash
git clone https://github.com/Alkaid472/release-scribe && cd release-scribe
python -m venv .venv && . .venv/bin/activate
pip install -e ".[test]"          # installs openminion>=0.1.24,<0.2

# offline checks, no model and no network
release-scribe selftest           # 7/7 checks
pytest -q                         # 9 passed
```

Configure an OpenMinion model once (`openminion setup`), or use the example config in
[`examples/agents.json`](examples/agents.json), which points OpenMinion's
`custom-openai-compatible` connection at `http://127.0.0.1:8787`:

```bash
export OPENMINION_HOME=$PWD/.om OPENMINION_DATA_ROOT=$PWD/.om/data
mkdir -p .om/.openminion && cp examples/agents.json .om/.openminion/agents.json
export OPENAI_COMPATIBLE_API_KEY=anonymous      # or your real key
```

### Free, rate-limited endpoints: the pacer

OpenMinion retries transport errors but does not wait out a free tier's quota. Release Scribe
ships a tiny local proxy that spaces requests and retries HTTP 402/429 after the wait the
upstream asks for:

```bash
release-scribe-pacer --upstream https://text.pollinations.ai/openai --interval 46 &
```

With a normal API key you do not need it: point `base_url` straight at your provider.

#### Optional fallback upstream: Kilo AI Gateway (free models)

If the Pollinations free tier is out of quota, the same pacer can front the
[Kilo AI Gateway](https://kilo.ai), which serves a few `:free` models anonymously
(no key, roughly 200 requests/hour per IP at the time of writing). Nothing changes in
Release Scribe; only the pacer's upstream and model name:

```bash
release-scribe-pacer --upstream https://ai-gateway.kilo.ai/api/v1 \
  --model nvidia/nemotron-3-ultra-550b-a55b:free --interval 20 &
```

Notes from a recorded run (2026-12-08, `examples/live_run_kilo.log`):

* `nvidia/nemotron-3-ultra-550b-a55b:free` does tool calls; 10 calls, 403 s, 6 highlights kept,
  0 dropped, 0 invented commit ids. Output:
  [`examples/RELEASE_NOTES_openminion_dev_kilo.md`](examples/RELEASE_NOTES_openminion_dev_kilo.md).
  The model answered in Markdown, so the draft was recovered from the reply and audited; the highlight
  titles and commit ids survived, the one-line descriptions came back empty.
* Single calls take up to ~70 s, so raise the provider's `timeout_seconds` in `agents.json`
  (60 → 240); with 60 s OpenMinion drops the connection before the answer arrives.
* `nvidia/nemotron-3.5-lightning:free` is fast (1–18 s per call) but in our run its highlights carried no
  valid commit ids, so the audit dropped all of them. The audit is what makes a weak free model safe to try.
* These are reasoning models: do not cap `max_tokens` low, or the visible answer is empty.
* Free routes may log prompts. Release Scribe only sends commit subjects of the repo you point it at;
  do not use a free route for private repositories.

## Run

```bash
# draft notes for everything on dev since the last tag, preview, then write on approval
release-scribe draft --repo ~/src/openminion --from v0.1.25 --to origin/dev \
  --title "OpenMinion dev (unreleased since v0.1.25)" \
  --repo-url https://github.com/openminion/openminion --out RELEASE_NOTES.md

# non-interactive (CI): --yes writes, --no previews only
release-scribe draft --from v1.2.0 --to HEAD --yes

# ask for changes in the same OpenMinion session; the result is audited again
release-scribe revise "lead with the security fixes"
```

Exit codes: `0` ok, `1` provider error, `2` model output could not be validated or recovered.

## Working example

The demo target is OpenMinion itself: the 27 commits on `dev` after `v0.1.25`. Output of the
recorded live run (2026-12-08, 9 real model calls, 384 s, 5 highlights kept, 0 dropped, 0 invented
ids): [`examples/RELEASE_NOTES_openminion_dev.md`](examples/RELEASE_NOTES_openminion_dev.md).
The terminal log and the pacer log of that run are in
[`examples/live_run_openminion_dev.log`](examples/live_run_openminion_dev.log) and
[`examples/live_run_pacer.log`](examples/live_run_pacer.log). In that run the model first answered in
Markdown with bare commit ids and the repair turn wrapped the JSON in prose; Release Scribe recovered
the draft from the reply and then audited it like any other draft.

## Demo

Demo video (99 s): [`docs/release-scribe-demo.mp4`](docs/release-scribe-demo.mp4), built from the
live run's own terminal and pacer logs (the 45 s waits between calls are cut; timestamps are real).

## Building Blocks Tested

OpenMinion 0.1.25 from PyPI, Python 3.12, Linux, OpenAI-compatible provider
(`tool_call_strategy: hybrid`). Portal and Gemma4 were not used (no access).

| Building block | How Release Scribe uses it | Result |
| --- | --- | --- |
| `Agent` + `run()` | one agent per release range, `timeout_seconds` per run | Works. One `run()` makes many provider calls (see below). |
| `@tool` decorator | `read_release_commits(from_ref, to_ref, page)` with `min_scope="READ_ONLY"`, `idempotent=True` | Works after renaming. The first name, `git_log`, was silently rewritten to the built-in `git.log` and rejected: **bug [#1035](https://github.com/openminion/openminion/issues/1035), fix PR [#1036](https://github.com/openminion/openminion/pull/1036)**. |
| `forced_tools` | forces the commit-reading tool before answering | Works; the model always read the commits first. |
| Multi-step tool loop | the model pages through `page=1..n` on its own | Works; the model followed "more pages: call again with page=2". |
| `output_type` (pydantic) | `ReleaseDraft` | Partly. Validation is post-hoc only; the schema is not sent to the model, which often answered in Markdown → `AgentOutputValidationError`. Release Scribe recovers the draft from Markdown. |
| `AgentOutputValidationError.raw_text` | recovery and repair input | Works, very useful. |
| Sessions (`session_id`) | stable id per repo+range; `revise` continues the same session | Implemented; the demo shows `draft`. |
| Provider config (`custom-openai-compatible`) | free OpenAI-compatible endpoint behind the pacer | Works. |
| Diagnostics | per-call request/response dumps from the pacer (`--dump`) | Needed to understand the tool-result truncation and the turn timeout; OpenMinion itself gave little visibility from the SDK. |
| Permissions / action policy | READ_ONLY tool, `allow_read_only_without_prompt` | Works; no approval prompt for the read-only tool. The write approval is Release Scribe's own gate. |

## What We Learned

Actionable feedback for OpenMinion, in order of how much time each cost:

1. **SDK tool names can be shadowed by built-ins ([#1035](https://github.com/openminion/openminion/issues/1035)).**
   A `@tool` named `git_log` is resolved to the built-in `git.log`, and the turn ends with
   `act_loop_adaptive does not expose tool 'git.log'`. The error names a tool the user never
   registered. Fix PR [#1036](https://github.com/openminion/openminion/pull/1036): return an
   exactly allowed name before canonicalization. Until it lands, avoid names like `git_log`,
   `memory_search`, `plan_set`.
2. **Tool results are cut to 1,200 characters per string, regardless of
   `agent_loop_tool_result_max_chars`.** `TOOL_MESSAGE_STRING_LIMIT = 1200` in the brain loop
   truncates the tool output the model sees (with `...[truncated]` and a truncation fact), while
   the documented knob defaults to 4000 and is clamped at 4000. A 97-commit release became the
   first ~15 commits, and the model correctly refused to write notes. Suggestion: make the
   per-string cap follow the config (or document it next to it), and surface the truncation to
   the SDK caller, not only to the model. Workaround here: a paged tool.
3. **`output_type` is not enforced at generation time.** The pydantic schema is only used to
   validate the final text. Passing it as `response_format` / JSON schema (or adding the schema to
   the prompt automatically), plus an opt-in repair turn, would make typed output reliable on
   small models.
4. **One `Agent.run()` is 6-10 provider calls.** Besides the act loop, a turn runs task
   extraction, a freshness classifier, a closure judge and a satisfaction check (about 9 calls in the dev-range run), each a full
   provider call with a ~5-11k character system prompt. On a 1-request-per-45-seconds free tier
   that is 7-10 minutes per turn. Suggestion: document the call budget per turn and allow
   turning the auxiliary classifiers off for SDK agents with a fixed tool and output type.
5. **A turn that hits `brain_turn_timeout_seconds` (default 300 s) loses the answer.** In one
   run the model had already written good notes and the closure judge had them as
   `final_answer`, but the SDK reply was `Stopped: turn time limit reached (300s/300s)`.
   Returning the best completed answer with a timeout flag would be better.
6. **No client-side pacing for rate-limited providers.** Free endpoints answer HTTP 402 with
   "retry after N s"; OpenMinion fails the turn. The included pacer proxy fixes this outside the
   SDK; a `min_request_interval_seconds` provider option would remove the need.
7. **Prompt size matters on free tiers.** OpenMinion's own system prompt is ~10.5k characters;
   the free endpoint used here caps a request at 16k characters, which leaves little room for
   tool results. A compact prompt profile for SDK agents would help hosted/free models.
8. Minor: reply bodies sometimes start with the agent label (`openminion: ...`), which breaks
   strict JSON parsing; the SDK's own JSON-object recovery hides this, but `raw_text` keeps it.

What worked well: the `@tool` decorator and `forced_tools` are pleasant, the model handled a
paged tool without extra prompting, `AgentOutputValidationError.raw_text` made recovery easy,
and sessions made the `revise` flow a few lines of code.

## Project layout

```
scribe/agent.py     OpenMinion Agent, the paged read_release_commits tool, Markdown recovery
scribe/gitlog.py    git reading, Conventional Commit parsing, model pages
scribe/audit.py     commit-id verification
scribe/render.py    Markdown output
scribe/cli.py       draft / revise / selftest, approval gate, state
scribe/pacer.py     pacing proxy for rate-limited free endpoints
scribe/selftest.py  offline end-to-end check with a deliberately bad draft
tests/              pytest (offline)
examples/           OpenMinion config and a real output
```

## License

MIT, see [LICENSE](LICENSE). OpenMinion is Apache-2.0 and is used as a dependency.
