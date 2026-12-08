# OpenMinion dev (unreleased since v0.1.25)

Release notes: v0.1.25 → origin/dev

## Highlights

- **Resume agent runs** — The API now supports `resume=True` for `Agent.run` and `Agent.run_stream`, with matching CLI `--resume` support. ([`518f73e8`](https://github.com/openminion/openminion/commit/518f73e8))
- **Continue the latest session** — Added `sessions continue --last`, with tighter validation. ([`f71eb0e3`](https://github.com/openminion/openminion/commit/f71eb0e3), [`0fe4038b`](https://github.com/openminion/openminion/commit/0fe4038b))
- **Safer security repairs** — Approval now requires code-bearing repairs with aligned tool scope; nested repair delegation is denied, and concurrent repair metadata is preserved. ([`66789611`](https://github.com/openminion/openminion/commit/66789611), [`b87e9771`](https://github.com/openminion/openminion/commit/b87e9771), [`eb31b804`](https://github.com/openminion/openminion/commit/eb31b804), [`af019d75`](https://github.com/openminion/openminion/commit/af019d75))
- **More reliable release recovery** — Recovery checkouts and tags are pinned, recovery versions are derived from canonical release metadata, and publication recovery was improved. ([`31745dbf`](https://github.com/openminion/openminion/commit/31745dbf), [`63917573`](https://github.com/openminion/openminion/commit/63917573), [`c6c83cd5`](https://github.com/openminion/openminion/commit/c6c83cd5), [`c4de95bc`](https://github.com/openminion/openminion/commit/c4de95bc), [`75314fc4`](https://github.com/openminion/openminion/commit/75314fc4))
- **Runtime, memory, and task fixes** — Improved shared-runtime reuse of identical decorated tools, stale supersession errors in the SQLite store, and paused-dispatch reporting when scheduling. ([`f369608a`](https://github.com/openminion/openminion/commit/f369608a), [`6defcee6`](https://github.com/openminion/openminion/commit/6defcee6), [`bbbc68fc`](https://github.com/openminion/openminion/commit/bbbc68fc))

## All changes

### Features (2)

- feat(api): add resume=True to Agent.run/run_stream, CLI --resume parity (Refs #941) ([`518f73e8`](https://github.com/openminion/openminion/commit/518f73e8))
- feat(cli): add sessions continue --last (Refs #947) ([`f71eb0e3`](https://github.com/openminion/openminion/commit/f71eb0e3))

### Fixes (16)

- fix(mcp): preserve outward tool posture (#987) ([`5a6e1417`](https://github.com/openminion/openminion/commit/5a6e1417))
- fix(identity): close fourth-pass correctness gaps ([`8620ed32`](https://github.com/openminion/openminion/commit/8620ed32))
- fix(cli): tighten sessions continue --last validation (Refs #947) ([`0fe4038b`](https://github.com/openminion/openminion/commit/0fe4038b))
- fix(security): align repair tool scope before approval ([`66789611`](https://github.com/openminion/openminion/commit/66789611))
- fix(task): align background task confirmations with scheduler state ([`ddda9ae4`](https://github.com/openminion/openminion/commit/ddda9ae4))
- fix(memory): raise InvalidArgumentError for stale supersession in the sqlite store (Refs #950) ([`6defcee6`](https://github.com/openminion/openminion/commit/6defcee6))
- fix(api): reuse identical decorated tools across shared-runtime runs ([`f369608a`](https://github.com/openminion/openminion/commit/f369608a))
- fix(task): report paused dispatch when scheduling ([`bbbc68fc`](https://github.com/openminion/openminion/commit/bbbc68fc))
- fix(security): require code-bearing repair before approval ([`b87e9771`](https://github.com/openminion/openminion/commit/b87e9771))
- fix(task): preserve concurrent security repair metadata ([`af019d75`](https://github.com/openminion/openminion/commit/af019d75))
- fix(security): deny nested repair delegation before approval ([`eb31b804`](https://github.com/openminion/openminion/commit/eb31b804))
- fix(release): pin recovery checkouts before production publish ([`31745dbf`](https://github.com/openminion/openminion/commit/31745dbf))
- fix(release): derive manifest recovery tag without duplicate version ([`63917573`](https://github.com/openminion/openminion/commit/63917573))
- fix(release): derive recovery version from canonical owner ([`c6c83cd5`](https://github.com/openminion/openminion/commit/c6c83cd5))
- fix(runtime): recover protected 0.1.25 source manifest publication ([`c4de95bc`](https://github.com/openminion/openminion/commit/c4de95bc))
- fix(release): recover 0.1.25 publication from pinned tag ([`75314fc4`](https://github.com/openminion/openminion/commit/75314fc4))

### Refactoring (1)

- refactor(quality): clarify owner-local names and release notes ([`dd2aeda9`](https://github.com/openminion/openminion/commit/dd2aeda9))

### Documentation (4)

- docs(quality): enforce owner conventions in contributor review ([`e000219e`](https://github.com/openminion/openminion/commit/e000219e))
- docs(contributing): require descriptive PR title prefixes ([`92521e4a`](https://github.com/openminion/openminion/commit/92521e4a))
- docs(release): advance pypi stable runtime feed ([`37ec83c0`](https://github.com/openminion/openminion/commit/37ec83c0))
- docs(release): publish pypi runtime source.47033570677.1 ([`5aa8af19`](https://github.com/openminion/openminion/commit/5aa8af19))

### Tests (1)

- test(memory): cover deleted and invalidated supersession refusals (Refs #950) ([`6dcaf8db`](https://github.com/openminion/openminion/commit/6dcaf8db))

### Maintenance (2)

- style(release): format recovery workflow assertion ([`5cdbafdf`](https://github.com/openminion/openminion/commit/5cdbafdf))
- style(release): format recovery contract test ([`5d10ef70`](https://github.com/openminion/openminion/commit/5d10ef70))

### Other changes (1)

- Clarify onboarding readiness and model choice (#995) ([`1ae6864e`](https://github.com/openminion/openminion/commit/1ae6864e))

_27 commits. Highlights drafted by an OpenMinion agent on the Pollinations free OpenAI-compatible endpoint; every highlight cites commits that were verified against `git log`._
