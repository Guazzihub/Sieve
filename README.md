# Sieve

**Cut token waste at the source.** Sieve is a Claude Code plugin that filters noisy Bash tool output *before* it enters the model's context window: the one channel most token-saving tools never touch.

No AI, no API calls, no dependencies. Just deterministic Python (stdlib only) running in a `PostToolUse` hook, at zero token cost.

## The problem

You pay tokens for what enters the context window, not for what executes. A failing `npm test` dumps 400 lines when the model needs 10. A `pip install` spits hundreds of progress-bar rewrites. ANSI color codes, spinners, blank lines: all of it becomes tokens, and becomes tokens *again* every time the context is re-sent. Long, noisy context also degrades model attention ("context rot"), so the noise costs quality too, not just money.

## How it works

Three layers, with one non-negotiable rule underneath them.

**Layer 1: Sanitizer.** Runs on outputs of 1,500+ chars, where a raw file always backs it. Strips terminal noise: ANSI escape codes, `\r`-rewritten progress bars and spinners (keeps only what a terminal would actually display), trailing whitespace, runs of blank lines. Below 1,500 chars no raw file is saved, so nothing irreversible is allowed there: **only SGR color codes** (provably presentation-only) are removed, while OSC hyperlinks, `\r` states, trailing spaces and blank lines all survive byte-identical.

**Layer 1.5: Repeat collapse.** Runs of 5+ consecutive identical lines (log spam, retry loops, warning storms) collapse to one line plus an exact count: `[sieve: previous line repeated 199 more times]`. Only consecutive lines, never blank ones, and only when the marker is smaller than what it replaces.

**Layer 2: Distiller.** Lossy, and only on recognized formats. When the output is *definitely* a known format, Sieve keeps the signal and drops the noise:

| Recognizer | Keeps | Drops |
|---|---|---|
| **pytest** | every failure with file:line, assertion details, final summary; all-green runs distill to `collected N` + summary | dots/`PASSED` lines, platform header, warnings |
| **jest** | `FAIL` suites, every `✕` test, `●` failure blocks with expected/received, run summary | `PASS` suites, `✓` tests, stack-trace frames |
| **vitest** | `FAIL` blocks with assertion + expected/received diff, `×` failing tests, `❯ file:line` locations, summary (`Test Files`, `Tests`, `Duration`) | `✓` files, numbered code frames, `Start at`, block separators |
| **mocha** | numbered failure blocks with assertion + expected/actual diff, first stack frame, run summary (`N passing`/`N failing`) | the ✔ spec tree, remaining stack frames |
| **go test** | every `--- FAIL:` with its `t.Log`/`t.Error` lines, package result lines (`ok`/`FAIL pkg time`) | `=== RUN`/`--- PASS` pairs, bare verdicts |
| **cargo test** | every `test ... FAILED` line, full `---- name stdout ----` panic blocks (assertion, left/right, message), the failures list, `test result:` summaries, rustc `warning:` headlines with their `-->` location | `Compiling`/`Finished`/`Running` headers, `test ... ok` walls, warning detail bodies |
| **tsc** (`--pretty`, the default) | every `file:line:col - error TSxxxx` line, nested notes, `Found N errors` | source-line echoes and `~~~` squiggles (reconstructible from file:line) |
| **npm install** | `added/removed N packages` summary, `npm warn`/`npm error` lines, vulnerabilities count | funding prose, `npm audit` boilerplate |
| **pip install** | `Successfully installed ...`, `ERROR:`/`WARNING:` lines | `Collecting`/`Downloading`/`Using cached` walls |
| **overflow** | first ~2,000 + last ~6,000 chars of any output over 20,000 chars, cut on whole lines (errors live at the end) | the middle, with an explicit `[sieve: N middle lines elided]` marker |

**The rule: recognize-or-pass.** Two independent format signals are required before Sieve claims an output (a quoted `Test Suites:` line in a doc is not enough). If it isn't sure, it passes the output through untouched, minus the generic cleanup. The worst case is "saved nothing", never "cut the line you needed".

**The safety net.** Before anything is cut, the complete raw output is written to disk, and the filtered result ends with a footer pointing at it:

```
---
[sieve:pytest] ~4,300 tokens saved (est.) | raw: /path/to/data/raw/20260713-161047-40118fc9.txt
```

If the model (or you) ever needs the full detail, it's one `Read` away, costing exactly what it would have cost without Sieve.

## The loss policy (exact, verifiable)

"Lossless" is a claim that deserves precision. Sieve's policy, zone by zone:

| Zone | What can change | Raw file? |
|---|---|---|
| < 1,500 chars | only SGR color codes removed; everything else **byte-identical** | not needed: nothing irreversible happens |
| 1,500+ chars, unrecognized | sanitizer + repeat collapse (*semantic compaction*: exact counts in markers, but not byte-reconstructible from context alone) | **yes**, saved before anything is emitted |
| 1,500+ chars, recognized | distillation (*lossy with raw*): noise dropped by format-specific rules | **yes** |
| 20,000+ chars, unrecognized | middle elided, **always**, announced in-text; error-like lines from the cut are rescued into the summary (up to 20) | **yes** |

Two hard rules cut across every zone: raw is written **before** anything is cut (a failed write means the original passes untouched), and the emitted result is **never larger** than the original (when filtering wouldn't pay for its own footer, Sieve stays silent).

## The cache: identical command, identical repo, no re-run

Re-running `pytest` when *nothing changed* wastes tokens **and** minutes. A `PreToolUse` hook serves the cached, distilled result instead, under rules built for trust, because a stale result served as fresh would be worse than any waste:

- **Only known test commands** (pytest, go test, cargo test, jest/vitest/mocha, npm test): an allowlist, not a heuristic.
- **Only inside git repositories.** No git means no reliable invalidation, which means no cache, ever.
- **The key covers the full repository state**: HEAD, staged+unstaged diff, and untracked files (by size/mtime). Change one byte anywhere git can see, and the command really runs.
- **10-minute TTL**, guarding against what git can't see (a `pip install` into a gitignored venv, wall-clock-dependent tests).
- **Every hit announces itself**: the result is labeled as cached, with its age and the bypass (`SIEVE_NOCACHE=1 <cmd>`, or just change a file).

The miss direction is always safe: too-eager invalidation only means the command runs for real.

Habit note from live testing: the whole command must be a single test invocation, so `cd repo && pytest` never matches (on a hit the deny would swallow the `cd` too). Run the test from the repo root to benefit from the cache.

## Recovery: the model always knows where to look

Saving a raw file only helps if the model actually goes there. Sieve closes that loop three ways:

1. **A session banner, re-injected after every compaction.** A `SessionStart` hook (firing on startup, resume, clear and, crucially, `compact`) injects a short pointer into the model's context: where the raws live, and how to search them. Conversation summaries can drop footers; the banner comes back fresh *after* every summary, so the pointer survives compaction by construction.
2. **`/sieve:find` searches the raws without paying for them.** It greps the newest raw files (case-insensitive regex, newest first, output capped at 80 lines). Recovering one detail from a 100k-char raw costs a few lines, not 100k chars.
3. **The `sieve-recovery` skill** teaches the recovery discipline: footer present + detail missing means search the raw; an elision marker means the middle was cut, not absent; re-run the command only if the raw is gone.

What this does and doesn't guarantee: while a raw exists, its content is reachable and cheap to reach, and every cut announces itself in-text. The residual limits are honest ones: raws rotate (newest 200), and no tool can force a model to notice an absence it has no marker for.

## Install

```
/plugin marketplace add Guazzihub/Sieve
/plugin install sieve@sieve
```

Requires Python 3.10+ available as `python3` or `python` on PATH. That's it: Sieve starts filtering Bash output in every project, in every new session.

## Commands

| Command | What it does |
|---|---|
| `/sieve:report` | Shows the accumulated token savings (total and per recognizer), always labeled as an estimate. |
| `/sieve:find <regex>` | Searches the saved raw outputs for a pattern, recovering filtered details without re-running anything. |

Both also work from any terminal: `python "<plugin>/sieve/report.py" "<data dir>"` and `python "<plugin>/sieve/find.py" "<regex>" --data "<data dir>"`.

## Real results (measured, not promised)

Sieve logs every intervention, so the numbers below come from its own stats. Check yours anytime with `/sieve:report`:

```
sieve: 11 outputs filtered
  130,529 chars -> 127,551 chars
  ~744 tokens saved (est., chars/4)
```

**Measured on the real fixtures in this repo.** Every row is genuine captured tool output, and you can reproduce the table yourself with `python scripts/measure.py`:

| Real fixture | chars in | chars out | kept |
|---|---:|---:|---:|
| pytest (2 failures / 44 tests) | 1,496 | 700 | 47% |
| pytest (all green, `-v`, 44 tests) | 3,920 | 113 | **3%** |
| jest (2 failures / 40 tests) | 1,088 | 790 | 73% |
| vitest (2 failures / 6 tests) | 1,531 | 592 | 39% |
| vitest (all green) | 232 | 139 | 60% |
| mocha (2 failures / 5 tests) | 838 | 552 | 66% |
| mocha (all green) | 81 | 17 | 21% |
| go test `-v` (2 failures / 3 tests) | 357 | 243 | 68% |
| go test `-v` (all green) | 87 | 37 | 43% |
| cargo test (2 failures / 6 tests) | 1,052 | 745 | 71% |
| cargo test (all green, 1 warning) | 1,059 | 386 | 36% |
| tsc `--pretty` (3 errors) | 1,005 | 386 | 38% |
| npm install (3 deprecations, 5 vulns) | 674 | 501 | 74% |
| pip install (5 packages) | 1,018 | 105 | **10%** |

Read this table honestly, in both directions:

- **The failure rows understate real-world savings.** These fixtures are tiny suites, so the failure details (which Sieve keeps, on purpose) dominate. In a real project the noise scales with suite size while the failure content doesn't: the same pytest distiller on a padded 244-test run keeps **under 20%**, a property enforced by the test suite, not a marketing number.
- **The green rows are the everyday win**: a verbose all-green run keeps 3%, a pip install keeps 10%, and those happen dozens of times per session.
- **Live baseline:** a scripted live session against v1.4 (pytest, cargo, vitest, pip, overflow and a cache hit, all real commands) saved **~22,430 estimated tokens across 10 outputs** (109,819 chars -> 20,098 chars), with every raw verified intact and one full re-run avoided by the cache. The complete protocol, per-command table and honest findings live in [`docs/2026-07-14-teste-ao-vivo-v1.4.md`](docs/2026-07-14-teste-ao-vivo-v1.4.md). Savings compound: filtered output is re-sent with the context on every following turn.
- **Token figures are estimates** (`chars / 4`) and labeled as such everywhere. Sieve does not pretend to know your tokenizer.
- Note: outputs under 1,500 chars are never distilled live (byte-safe zone), so the table measures the distillers directly, which is what matters at scale.

## What you lose (trade-offs, stated plainly)

- **Commands that exit non-zero are never filtered.** Claude Code only runs `PostToolUse` when the tool succeeds, and the failure-side event does not support output replacement. So a breaking test run (often the largest output of the session) arrives raw: zero savings, but also perfect fidelity exactly where fidelity matters most. Found in live testing; a harness limitation, not a switch Sieve can flip.
- **Outputs above ~30,000 chars never reach the model through Sieve.** The harness truncates inline output at 30,000 chars, persists the full version itself and shows a short preview; any hook replacement is discarded there. Sieve detects this and stays silent (no footer, no stats), so the overflow distiller's useful zone is ~20,000 to ~30,000 chars.
- **pytest "Captured stdout" is capped at 10 lines per failure** (with an explicit truncation marker). The full capture lives in the raw file.
- **Only the first stack frame survives** in jest `●` blocks (it usually points at your code); vitest numbered code frames are dropped. Assertion, expected/received, and file:line always survive; full traces are in the raw file.
- **npm/pip install detail is reduced to outcomes**: the per-package `Collecting`/`Downloading` walls and npm funding prose go; the installed-versions summary, every warning, every error, and resolver-conflict lines stay.
- **Outputs over 20,000 chars always lose their middle in-context**, announced in the text, with up to 20 error-like lines rescued from the cut. If the critical line is in the middle and doesn't look like an error, the model may not know to open the raw file. This is the trade-off's sharpest edge; the raw always has everything.
- **stdout and stderr arrive as separate fields** (Claude Code delivers them that way; their original interleaving is lost before Sieve runs). Sieve joins them with a `--- stderr ---` marker to preserve provenance.
- **Raw files are plain text and may contain secrets** your commands printed (tokens, URLs, env values). Sieve keeps only the newest 200 raw files (older ones are pruned automatically) and they're safe to delete anytime; deleting them removes recoverability for those outputs.
- **A footer is appended** to filtered output (~25 tokens). Sieve guarantees the net result is never larger than the original: when cleanup gains less than the footer costs, it stays silent and the original passes untouched.
- **Estimated savings are not billed savings.** `chars/4` measures what left the context, not your invoice. Prompt caching, context re-sends, and your model's real tokenizer all move the billed number. Treat the report as a trend, not an audit.

## Failure contract

A filter that breaks your session is worse than no filter. Sieve's hook:

- exits `0` **always**: any internal error means silence, and Claude Code uses the original output;
- never emits a summary whose raw file wasn't saved first;
- never emits output larger than the original;
- forces UTF-8 on stdin/stdout (Windows cp1252 would otherwise silently corrupt accented text; found and fixed during development, on a live Windows machine);
- on any internal failure, appends a capped trace to `errors.log` in the data directory, so a silently inert plugin is discoverable, without ever touching the session.

If Python is missing entirely, the hook errors, Claude Code keeps the original output, and your session works exactly as before: Sieve is simply inert.

## Development

```bash
python -m pytest sieve/tests/ -v   # 120 tests, also run in CI (Python 3.10/3.13, Ubuntu + Windows)
```

Every recognizer fixture is real captured output (pytest 9, vitest 4.1.10, mocha 11, go 1.26, cargo/rustc 1.97, tsc 6, npm 11, pip 26: actually executed, not typed from memory), and the stdin payload fixture was captured from a live Claude Code session. The suite includes lossless-property tests, false-positive ("recognize-or-pass") decline tests for every recognizer, and robustness tests (empty stdin, malformed JSON, binary garbage: always exit 0, always silent).

Not yet covered (waiting on real fixtures, the house standard): gradle/maven, dotnet, PHPUnit, RSpec. ESLint was evaluated and deliberately skipped: its output is dense signal, and cutting signal is how trust dies. Unrecognized formats always pass through with generic cleanup only.

Adding a recognizer = adding one function `(sanitized_text) -> summary | None` to `sieve/recognizers.py` and registering it before `overflow`. It must refuse anything it isn't sure about; two independent format signals is the house standard.

Design history lives in [`docs/superpowers/specs/`](docs/superpowers/specs/) and [`docs/superpowers/plans/`](docs/superpowers/plans/). Changes per release are in the [CHANGELOG](CHANGELOG.md).

## License

[MIT](LICENSE)
