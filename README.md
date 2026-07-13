# Sieve

**Cut token waste at the source.** Sieve is a Claude Code plugin that filters noisy Bash tool output *before* it enters the model's context window — the one channel most token-saving tools never touch.

No AI, no API calls, no dependencies. Just deterministic Python (stdlib only) running in a `PostToolUse` hook, at zero token cost.

## The problem

You pay tokens for what enters the context window, not for what executes. A failing `npm test` dumps 400 lines when the model needs 10. A `pip install` spits hundreds of progress-bar rewrites. ANSI color codes, spinners, blank lines — all of it becomes tokens, and becomes tokens *again* every time the context is re-sent. Long, noisy context also degrades model attention ("context rot"), so the noise costs quality too, not just money.

## How it works

Three layers, with one non-negotiable rule underneath them:

**Layer 1 — Sanitizer (lossless, runs on everything).** Strips what provably carries no information: ANSI escape codes, `\r`-rewritten progress bars and spinners (keeps only what a terminal would actually display), trailing whitespace, runs of blank lines. Safe on any output, recognized or not.

**Layer 2 — Distiller (lossy, only on recognized formats).** When the output is *definitely* a known format, Sieve keeps the signal and drops the noise:

| Recognizer | Keeps | Drops |
|---|---|---|
| **pytest** | every failure with file:line, assertion details, final summary; all-green runs distill to `collected N` + summary | dots/`PASSED` lines, platform header, warnings |
| **jest** | `FAIL` suites, every `✕` test, `●` failure blocks with expected/received, run summary | `PASS` suites, `✓` tests, stack-trace frames |
| **vitest** | `FAIL` blocks with assertion + expected/received diff, `×` failing tests, `❯ file:line` locations, summary (`Test Files`, `Tests`, `Duration`) | `✓` files, numbered code frames, `Start at`, block separators |
| **npm install** | `added/removed N packages…` summary, `npm warn`/`npm error` lines, vulnerabilities count | funding prose, `npm audit` boilerplate |
| **pip install** | `Successfully installed …`, `ERROR:`/`WARNING:` lines | `Collecting`/`Downloading`/`Using cached` walls |
| **overflow** | first 2,000 + last 6,000 chars of any output over 20,000 chars (errors live at the end) | the middle — with an explicit `[sieve: N middle lines elided …]` marker |

**The rule: recognize-or-pass.** Two independent format signals are required before Sieve claims an output (e.g. a quoted `Test Suites:` line in a doc is not enough). If it isn't sure, it passes the output through untouched (minus the lossless cleanup). The worst case is "saved nothing" — never "cut the line you needed."

**The safety net.** Before anything is cut, the complete raw output is written to disk, and the filtered result ends with a footer pointing at it:

```
---
[sieve:pytest] ~4,300 tokens saved (est.) | raw: /path/to/data/raw/20260713-161047-40118fc9.txt
```

If the model (or you) ever needs the full detail, it's one `Read` away — costing exactly what it would have cost without Sieve. Nothing is ever truly lost.

## Install

```
/plugin marketplace add Guazzihub/Sieve
/plugin install sieve@sieve
```

Requires Python 3.10+ available as `python3` or `python` on PATH. That's it — Sieve starts filtering Bash output in every project, in every new session.

## Real results (measured, not promised)

Sieve logs every intervention, so the numbers below come from its own stats — and you can check yours anytime:

```
python "<plugin dir>/sieve/report.py" "<plugin data dir>"

sieve: 11 outputs filtered
  130,529 chars -> 127,551 chars
  ~744 tokens saved (est., chars/4)
```

What we measured during development:

- **The strong case — failing test suites:** a real pytest run with 2 failures in 44 tests distills to **under 20% of its original size** (enforced by Sieve's own test suite; typical padded runs compress 80–95%). Same for jest. If your workflow is red-green TDD loops, this is where Sieve earns its keep, on every single failing run.
- **The honest baseline — ordinary sessions:** a live session of mixed commands saved ~744 estimated tokens across 11 outputs from lossless cleanup alone. Modest — but free, risk-free, and it compounds: cleaned output is re-sent with the context on every subsequent turn, so each saved character is saved many times.
- **Token figures are estimates** (`chars / 4`) and labeled as such. Sieve does not pretend to know your tokenizer.

## What you lose (trade-offs, stated plainly)

- **pytest "Captured stdout" sections are dropped** from distilled summaries. If a failing test's `print()` output is your main debugging tool, it lives only in the raw file (one `Read` away).
- **Jest stack-trace frames (`at …`) and vitest code frames are dropped** from failure blocks. The assertion, expected/received, and file:line survive; full traces are in the raw file.
- **npm/pip install detail is reduced to outcomes**: the per-package `Collecting`/`Downloading` walls and npm funding prose go; the installed-versions summary, every warning, and every error stay.
- **Raw files accumulate** in the plugin data directory. They're the safety net, and they're safe to delete anytime (`raw/` next to `stats.jsonl`).
- **A footer is appended** to filtered output (~25 tokens). Sieve guarantees the net result is never larger than the original — when cleanup gains less than the footer costs, it stays silent and the original passes untouched.

## Failure contract

A filter that breaks your session is worse than no filter. Sieve's hook:

- exits `0` **always** — any internal error means silence, and Claude Code uses the original output;
- never emits a summary whose raw file wasn't saved first;
- never emits output larger than the original;
- forces UTF-8 on stdin/stdout (Windows cp1252 would otherwise silently corrupt accented text — found and fixed during development, on a live Windows machine).

If Python is missing entirely, the hook errors, Claude Code keeps the original output, and your session works exactly as before — Sieve is simply inert.

## Development

```bash
python -m pytest sieve/tests/ -v   # 65 tests
```

Every recognizer fixture is real captured output (vitest 4.1.10, npm 11, pip 26, pytest 9 — actually executed, not typed from memory), and the stdin payload fixture was captured from a live Claude Code session. The suite includes lossless-property tests, false-positive ("recognize-or-pass") decline tests for every recognizer, and robustness tests (empty stdin, malformed JSON, binary garbage → always exit 0, always silent).

Adding a recognizer = adding one function `(sanitized_text) -> summary | None` to `sieve/recognizers.py` and registering it before `overflow`. It must refuse anything it isn't sure about — two independent format signals is the house standard.

Design history lives in [`docs/superpowers/specs/`](docs/superpowers/specs/) and [`docs/superpowers/plans/`](docs/superpowers/plans/).

## License

[MIT](LICENSE)
