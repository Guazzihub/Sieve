# Changelog

All notable changes to Sieve. Versions follow [semver](https://semver.org); users receive updates when the version in `plugin.json` is bumped.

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
