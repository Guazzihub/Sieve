# Changelog

All notable changes to Sieve. Versions follow [semver](https://semver.org); users receive updates when the version in `plugin.json` is bumped.

## 1.4.1 - 2026-07-14

Response to the first full scripted live test ([report](docs/2026-07-14-teste-ao-vivo-v1.4.md)): every claim exercised against the real harness, by the model itself.

### Fixed
- **No more phantom stats at the harness ceiling.** The harness truncates inline output at 30,000 chars, persists the full version and discards any hook replacement; Sieve was still emitting and logging the "savings". The hook now detects the ceiling (or a `persistedOutputPath`/`rawOutputPath` field) and stays fully silent: no footer, no raw, no stats.
- **Overflow elision cuts on whole lines.** The head/tail boundaries snapped mid-line, which read as corruption; both now end/start at line breaks.
- **The footer discounts its own cost.** Declared savings ran ~10% above what `/sieve:report` summed because the footer's own length was not subtracted; the two numbers now agree.

### Documented (harness limits found live, not fixable from a plugin)
- Commands that exit non-zero are never filtered: `PostToolUse` only fires on success, and the failure-side event cannot replace output. Breaking test runs arrive raw: zero savings, full fidelity.
- The overflow distiller's useful zone is ~20,000 to ~30,000 chars (the harness owns everything above).
- README "Real results" now leads with the live session numbers: ~22,430 estimated tokens saved across 10 real outputs.

## 1.4.0 - 2026-07-14

### Added
- **cargo test recognizer**, built against real captured fixtures (rustc 1.97.0, actually executed via a portable toolchain). Keeps every `test ... FAILED` line, the full `---- name stdout ----` panic blocks (assertion, left/right values, custom messages), the failures list, `test result:` summaries, and rustc `warning:` headlines with their `-->` location; drops `Compiling`/`Finished`/`Running` headers, `test ... ok` walls, and warning detail bodies. Two independent signals required (`running N tests` + `test result:` line), like every recognizer.
- `cargo test` added to the cache allowlist (same anchored single-invocation rule).

Still waiting on real fixtures (house standard): gradle/maven, dotnet, PHPUnit, RSpec.

## 1.3.1 - 2026-07-13

### Fixed
- **`updatedToolOutput` now matches the Bash output schema.** The hook emitted a plain string, but Claude Code validates the replacement against the tool's output schema (an object with `stdout`/`stderr`/`interrupted`) and silently keeps the original on mismatch: the filter was being ignored while stats recorded savings that never happened. Verified against the v2.1.206 binary. Content that arrived via stderr goes back in `stderr`; all other original fields are preserved.
- **The cache never matches compound commands.** `pytest -q && deploy` or `pytest -q; echo DONE` could hit the cache, and the PreToolUse deny would silently skip everything besides the test. The allowlist now requires the whole command to be a single test invocation (no `;`, `&&`, `|`, redirects, or substitutions). Rejecting more is the safe direction: a miss just means the command really runs.
- **Untracked directories invalidate per file.** `git status --porcelain` collapses an untracked dir into one `?? dir/` entry whose stat can miss nested edits; `-uall` lists every file individually, so the cache key really covers what the README claims.
- Invalid `\ ` escape sequences in two tests (SyntaxWarning on import, SyntaxError under `-W error`).
- **Stats and cache are written only after the emission is on stdout.** They previously ran before `emit()`, so an emission failure could record savings that never reached the model: the exact failure mode this release exists to kill, in miniature.
- **`isImage` outputs are never touched.** Filtering image data would corrupt it and any claimed saving would be phantom; the hook now stays silent for them.
- `emit()` always sends the Bash object shape, even for unexpected `tool_response` types (the hook only handles Bash, whose schema is always the object).

### Added
- GitHub Actions CI: Python 3.10 and 3.13 on Ubuntu and Windows, with `-W error::SyntaxWarning`.

## 1.3.0 - 2026-07-13

### Added
- Recognizers for go test (`-v`), mocha, and tsc (`--pretty`), all built against real captured fixtures (Go 1.26.5, mocha 11, TypeScript 6).
- Test-result cache (`PreToolUse`): serves the distilled result of an identical test command when the repository state is byte-for-byte unchanged. Allowlisted commands only, git repositories only, 10-minute TTL, full-repo-state key, every hit labeled as cached with a `SIEVE_NOCACHE=1` bypass.
- `/sieve:report` and `/sieve:find <regex>` slash commands.
- `scripts/measure.py`: reproduces the README's per-recognizer compression table from the committed fixtures.

### Decided against
- ESLint recognizer: its output is dense signal; cutting it would violate the trust rule.
- cargo/gradle/dotnet/PHPUnit/RSpec: waiting on real fixtures (house standard).

## 1.2.0 - 2026-07-13

### Added
- Recovery loop: `SessionStart` banner re-injected after every compaction (the raw pointer survives summaries by construction), `find.py` capped raw search, `sieve-recovery` skill.
- Overflow rescue: up to 20 error-like lines recovered from the elided middle of very large outputs.
- `errors.log` (capped) in the data directory, so a silently inert plugin is discoverable.
- Raw retention: newest 200 files kept, older pruned automatically.
- Provenance marker `--- stderr ---` when both streams are present.
- pytest keeps up to 10 lines of Captured stdout per failure; jest keeps the first stack frame per failure block.

### Changed
- Below 1,500 chars only SGR color codes are removed; everything else stays byte-identical (closed the only lossy-without-raw path, the external audit's top finding).
- README rewritten around an exact, zone-by-zone loss policy.

## 1.1.0 - 2026-07-13

### Added
- Layer 1.5: consecutive duplicate-line collapse with exact-count markers.
- vitest recognizer (real 4.1.10 fixtures); pytest all-green runs distill to summary; npm and pip install recognizers.

### Fixed
- pip resolver-conflict continuation lines survive distillation; npm clean installs with `found 0 vulnerabilities` are claimed; vitest requires the `RUN v` banner as a third signal.

## 1.0.0 - 2026-07-13

Initial release: PostToolUse hook for Bash, lossless sanitizer, pytest/jest recognizers, overflow truncator, raw safety net, stats and report, exit-0 failure contract, UTF-8 stdio on Windows.
