import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recognizers import recognize_cargo, recognize_pytest, recognize_jest, recognize_overflow, RECOGNIZERS

FIXTURES = Path(__file__).parent / "fixtures"


def test_pytest_keeps_every_failure():
    out = recognize_pytest((FIXTURES / "pytest_failures.txt").read_text())
    assert out is not None
    assert "test_login_rejects_bad_token" in out
    assert "test_profile_page" in out
    assert "tests/test_views.py:31" in out
    assert "tests/test_views.py:88" in out
    assert "assert 200 == 401" in out
    assert "KeyError: 'email'" in out
    assert "2 failed, 42 passed" in out


def test_pytest_drops_noise():
    out = recognize_pytest((FIXTURES / "pytest_failures.txt").read_text())
    assert "platform win32" not in out
    assert "DeprecationWarning" not in out
    assert "[ 22%]" not in out


def test_pytest_reduction_is_real():
    text = (FIXTURES / "pytest_failures.txt").read_text()
    # pad with passing-file lines to simulate a big real run
    pad = "tests/test_bulk.py ..................................       [ 50%]\n" * 200
    padded = text.replace("collected 44 items\n", "collected 44 items\n" + pad)
    out = recognize_pytest(padded)
    assert len(out) < len(padded) * 0.2


def test_pytest_declines_foreign_failures_banner():
    # recognize-or-pass: an equals-banner alone must not claim the output
    fake = "build step 1 ok\n==== FAILURES ====\n" + "debug line that must survive\n" * 40
    assert recognize_pytest(fake) is None


def test_pytest_declines_non_pytest_output():
    assert recognize_pytest("npm ERR! code ELIFECYCLE\nnpm ERR! errno 1\n" * 50) is None


def test_pytest_all_passed_distills_to_summary():
    # v1.1: all-green runs distill to collected + summary (was: pass through)
    ok = "===== test session starts =====\ncollected 3 items\n\ntests/a.py ...  [100%]\n\n===== 3 passed in 0.1s ====="
    out = recognize_pytest(ok)
    assert out is not None and "3 passed" in out and "collected 3 items" in out


def test_jest_keeps_failures_and_summary():
    out = recognize_jest((FIXTURES / "jest_failures.txt").read_text(encoding="utf-8"))
    assert out is not None
    assert "FAIL src/components/Login.test.tsx" in out
    assert "✕ submits credentials" in out
    assert "✕ shows error on 401" in out
    assert "● Login › submits credentials" in out
    assert 'Expected: {"password": "s3cret", "user": "ana"}' in out
    assert "Tests:       2 failed, 38 passed, 40 total" in out


def test_jest_drops_noise():
    out = recognize_jest((FIXTURES / "jest_failures.txt").read_text(encoding="utf-8"))
    assert "PASS src/utils/format.test.ts" not in out
    assert "processTicksAndRejections" not in out
    assert "✓ refreshes token on expiry" not in out


def test_jest_reduction_is_real():
    text = (FIXTURES / "jest_failures.txt").read_text(encoding="utf-8")
    pad = "PASS src/bulk/case.test.ts\n    ✓ handles input (3 ms)\n" * 150
    out = recognize_jest(pad + text)
    assert len(out) < len(pad + text) * 0.2


def test_jest_declines_non_jest_output():
    assert recognize_jest("error TS2345: Argument of type 'string'...\n" * 100) is None


def test_jest_summary_keeps_duration_line():
    text = (FIXTURES / "jest_failures.txt").read_text(encoding="utf-8") + "Duration: 2.28 s\n"
    out = recognize_jest(text)
    assert "Duration: 2.28 s" in out


def test_jest_declines_quoted_summary_line():
    # a doc/log quoting one summary line must not be claimed
    fake = (
        "guide to reading CI output\n"
        "Test Suites: 1 failed, 2 passed, 3 total\n"
        + "regular doc line that must survive\n" * 60
    )
    assert recognize_jest(fake) is None


def test_overflow_declines_below_limit():
    assert recognize_overflow("x" * 19999) is None


def test_overflow_keeps_head_and_tail():
    lines = [f"line {i}" for i in range(3000)]
    text = "\n".join(lines)
    out = recognize_overflow(text)
    assert out is not None
    assert "line 0" in out            # head preserved
    assert "line 2999" in out         # tail preserved (errors live at the end)
    assert "elided" in out            # spec: lossy cut MUST announce itself
    assert len(out) < len(text) / 2


def test_overflow_cuts_on_line_boundaries():
    # live-test finding: a cut mid-line reads as corruption; both the end of
    # the kept head and the start of the kept tail must be whole lines
    lines = [f"line {i:05d} padded with enough text to matter here" for i in range(600)]
    text = "\n".join(lines)
    out = recognize_overflow(text)
    assert out is not None
    head_part = out.split("\n\n[sieve:")[0]
    for l in head_part.splitlines():
        assert l in lines, f"partial head line: {l!r}"
    tail_part = out.rsplit("]\n\n", 1)[-1]
    for l in tail_part.splitlines():
        assert l in lines, f"partial tail line: {l!r}"


def test_overflow_is_last_recognizer():
    assert RECOGNIZERS[-1][0] == "overflow"


# --- vitest ---

from recognizers import recognize_vitest


def test_vitest_keeps_failures_and_summary():
    out = recognize_vitest((FIXTURES / "vitest_failures.txt").read_text(encoding="utf-8"))
    assert out is not None
    assert "× subtracts wrong on purpose" in out
    assert "× divides wrong on purpose" in out
    assert "FAIL  src/math.test.js > math > subtracts wrong on purpose" in out
    assert "AssertionError: expected 3 to be 4" in out
    assert "❯ src/math.test.js:6:58" in out
    assert "Test Files  1 failed | 1 passed (2)" in out
    assert "Duration" in out


def test_vitest_keeps_assertion_diff_bodies():
    out = recognize_vitest((FIXTURES / "vitest_failures.txt").read_text(encoding="utf-8"))
    assert '"value": 3,' in out  # object diff content must survive


def test_vitest_drops_noise():
    out = recognize_vitest((FIXTURES / "vitest_failures.txt").read_text(encoding="utf-8"))
    assert "✓ src/str.test.js" not in out
    assert "Start at" not in out
    assert "6|" not in out          # numbered code frames
    assert "[1/2]" not in out       # block separators


def test_vitest_green_distills_to_summary():
    out = recognize_vitest((FIXTURES / "vitest_green.txt").read_text(encoding="utf-8"))
    assert out is not None
    assert "Test Files  1 passed (1)" in out
    assert "Tests  2 passed (2)" in out
    assert "✓ src/str.test.js" not in out


def test_vitest_declines_single_signal():
    fake = "docs about output\n Test Files  1 failed (2)\n" + "doc line\n" * 50
    assert recognize_vitest(fake) is None


def test_vitest_reduction_is_real():
    text = (FIXTURES / "vitest_failures.txt").read_text(encoding="utf-8")
    pad = " ✓ src/bulk.test.js (12 tests) 9ms\n" * 150
    out = recognize_vitest(pad + text)
    assert len(out) < len(pad + text) * 0.2


# --- pytest all-green ---

def test_pytest_green_distills_to_summary():
    out = recognize_pytest((FIXTURES / "pytest_green.txt").read_text())
    assert out is not None
    assert "44 passed" in out
    assert "collected 44 items" in out
    assert "PASSED" not in out


def test_pytest_summary_with_failures_but_no_section_declines():
    # truncated/odd output: summary says failed but no FAILURES section -> pass through
    odd = (
        "===== test session starts =====\ncollected 3 items\n\n"
        + "noise\n" * 60
        + "===== 1 failed, 2 passed in 0.1s =====\n"
    )
    assert recognize_pytest(odd) is None


# --- npm install ---

from recognizers import recognize_npm


def test_npm_keeps_warnings_summary_and_vulnerabilities():
    out = recognize_npm((FIXTURES / "npm_install.txt").read_text())
    assert out is not None
    assert "npm warn deprecated request@2.88.2" in out
    assert "added 47 packages, and audited 48 packages in 1s" in out
    assert "5 vulnerabilities (3 moderate, 2 critical)" in out


def test_npm_drops_prose():
    out = recognize_npm((FIXTURES / "npm_install.txt").read_text())
    assert "npm fund" not in out
    assert "Some issues need review" not in out
    assert "Run `npm audit` for details" not in out


def test_npm_declines_without_second_signal():
    # bare "added N packages in Ns" (no audit/warn/vulnerabilities) must not claim
    fake = "added 44 packages in 6s\n" + "unrelated build output\n" * 80
    assert recognize_npm(fake) is None


# --- pip install ---

from recognizers import recognize_pip


def test_pip_keeps_success_line_only():
    out = recognize_pip((FIXTURES / "pip_install.txt").read_text())
    assert out is not None
    assert "Successfully installed certifi-2026.6.17" in out
    assert "Using cached" not in out
    assert "Collecting" not in out


def test_pip_keeps_errors_and_warnings():
    text = (FIXTURES / "pip_install.txt").read_text()
    text = text.replace(
        "Installing collected packages:",
        "WARNING: pip is being invoked by an old script wrapper.\nInstalling collected packages:",
    )
    out = recognize_pip(text)
    assert "WARNING: pip is being invoked" in out


def test_pip_declines_incomplete_install():
    # failed install: Collecting present but never reached success -> pass through
    fake = "Collecting somepkg\n  Downloading somepkg.tar.gz\n" + "  building wheel...\n" * 50 + "error: subprocess-exited-with-error\n"
    assert recognize_pip(fake) is None


# --- review-round fixes ---

def test_vitest_declines_without_run_banner():
    # both summary lines quoted in a doc, but no RUN banner -> not claimed
    fake = (
        "notes about vitest output:\n Test Files  1 passed (1)\n      Tests  2 passed (2)\n"
        + "doc content that must survive\n" * 50
    )
    assert recognize_vitest(fake) is None


def test_npm_clean_install_with_zero_vulns_is_claimed():
    fake = (
        "added 12 packages, and audited 13 packages in 2s\n\n"
        + "found 0 vulnerabilities\n"
        + "verbose resolution detail line\n" * 60
    )
    out = recognize_npm(fake)
    assert out is not None
    assert "added 12 packages" in out
    assert "found 0 vulnerabilities" in out
    assert "verbose resolution detail" not in out


def test_pip_resolver_conflict_lines_survive():
    text = (FIXTURES / "pip_install.txt").read_text().replace(
        "Successfully installed",
        "ERROR: pip's dependency resolver does not currently take into account all the packages that are installed.\n"
        "somepkg 1.0 requires foo<2, but you have foo 3.0 which is incompatible.\n"
        "Successfully installed",
    )
    out = recognize_pip(text)
    assert "dependency resolver" in out
    assert "somepkg 1.0 requires foo<2" in out


# --- audit-response round (v1.2) ---

def test_overflow_rescues_error_lines_from_middle():
    lines = [f"routine line {i}" for i in range(3000)]
    lines[1500] = "ERROR: the one line that matters is here"
    text = "\n".join(lines)
    out = recognize_overflow(text)
    assert "ERROR: the one line that matters is here" in out
    assert "error-like lines from the elided middle" in out


def test_overflow_rescue_is_capped():
    lines = [f"noise {i}" for i in range(3000)]
    for i in range(500, 600):
        lines[i] = f"ERROR: failure number {i}"
    out = recognize_overflow("\n".join(lines))
    assert out.count("ERROR: failure number") <= 20
    assert "more error-like lines — see raw" in out


def test_jest_keeps_first_stack_frame_only():
    out = recognize_jest((FIXTURES / "jest_failures.txt").read_text(encoding="utf-8"))
    assert "at Object.<anonymous> (src/components/Login.test.tsx:46:23)" in out
    assert "processTicksAndRejections" not in out


def test_pytest_keeps_captured_stdout_capped():
    text = (FIXTURES / "pytest_failures.txt").read_text()
    captured = (
        "---------- Captured stdout call ----------\n"
        + "\n".join(f"debug value line {i}" for i in range(15))
        + "\n"
    )
    text = text.replace(
        "tests/test_views.py:31: AssertionError\n",
        "tests/test_views.py:31: AssertionError\n" + captured,
    )
    out = recognize_pytest(text)
    assert "Captured stdout call" in out
    assert "debug value line 0" in out
    assert "debug value line 9" in out
    assert "debug value line 14" not in out          # capped at 10
    assert "captured output truncated" in out        # and announced


# --- multi-language round (v1.3): go, mocha, tsc — all real fixtures ---

from recognizers import recognize_go, recognize_mocha, recognize_tsc
from sanitize import sanitize


def test_go_keeps_failures_with_logs_and_package_lines():
    out = recognize_go((FIXTURES / "go_test_failures.txt").read_text())
    assert out is not None
    assert "--- FAIL: TestSubWrongOnPurpose" in out
    assert "mathx_test.go:13: Sub(5,2) = 3, want 4" in out
    assert "some captured log line" in out            # t.Log inside a failing test
    assert "FAIL\texample.com/fixture/mathx" in out
    assert "=== RUN" not in out
    assert "--- PASS: TestAdd" not in out


def test_go_green_distills_to_package_results():
    out = recognize_go((FIXTURES / "go_test_green.txt").read_text())
    assert out is not None
    assert "ok" in out and "example.com/fixture/mathx" in out
    assert "=== RUN" not in out


def test_go_declines_single_signal():
    fake = "docs mention --- FAIL: TestX lines sometimes\n" + "doc content\n" * 60
    assert recognize_go(fake) is None


def test_go_reduction_is_real():
    text = (FIXTURES / "go_test_failures.txt").read_text()
    pad = "".join(f"=== RUN   TestBulk{i}\n--- PASS: TestBulk{i} (0.00s)\n" for i in range(200))
    padded = pad + text
    out = recognize_go(padded)
    assert len(out) < len(padded) * 0.2


def test_cargo_keeps_failures_panics_and_summary():
    out = recognize_cargo((FIXTURES / "cargo_failures.txt").read_text())
    assert out is not None
    assert "test tests::compares_wrong ... FAILED" in out
    assert "test tests::multiplies_wrong ... FAILED" in out
    assert "---- tests::compares_wrong stdout ----" in out
    assert "panicked at src\\lib.rs:23:9" in out
    assert "vector should have grown to 4" in out      # assert message survives
    assert "left: 3" in out and "right: 4" in out
    assert "test result: FAILED. 4 passed; 2 failed" in out
    assert "error: test failed" in out


def test_cargo_drops_noise():
    out = recognize_cargo((FIXTURES / "cargo_failures.txt").read_text())
    assert "Compiling demo" not in out
    assert "Finished `test` profile" not in out
    assert "test tests::adds ... ok" not in out


def test_cargo_green_distills_to_summary_keeping_warnings():
    out = recognize_cargo((FIXTURES / "cargo_green.txt").read_text())
    assert out is not None
    assert "test result: ok. 6 passed; 0 failed" in out
    assert "warning: unused variable: `unused`" in out  # rustc warning survives
    assert "--> src\\lib.rs:27:24" in out               # with its location
    assert "test tests::adds ... ok" not in out


def test_cargo_declines_single_signal():
    fake = "the doc says cargo prints running 3 tests\n" + "filler line\n" * 60
    assert recognize_cargo(fake) is None
    fake2 = "test result: ok. 5 passed; 0 failed; quoted in a blog post\n" + "filler\n" * 60
    assert recognize_cargo(fake2) is None


def test_cargo_reduction_is_real():
    text = (FIXTURES / "cargo_failures.txt").read_text()
    pad = "".join(f"test tests::bulk_case_{i} ... ok\n" for i in range(300))
    padded = text.replace("running 6 tests\n", "running 306 tests\n" + pad)
    out = recognize_cargo(padded)
    assert len(out) < len(padded) * 0.2


def test_mocha_keeps_failure_details_and_summary():
    out = recognize_mocha((FIXTURES / "mocha_failures.txt").read_text(encoding="utf-8"))
    assert out is not None
    assert "3 passing" in out
    assert "2 failing" in out
    assert "subtracts badly on purpose:" in out
    assert "AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:" in out
    assert "at Context.<anonymous> (calc.spec.js:5:49)" in out   # first frame kept
    assert "processImmediate" not in out                          # rest dropped


def test_mocha_drops_spec_tree():
    out = recognize_mocha((FIXTURES / "mocha_failures.txt").read_text(encoding="utf-8"))
    assert "✔ adds" not in out
    assert "✔ trims" not in out


def test_mocha_green_distills_to_summary():
    out = recognize_mocha((FIXTURES / "mocha_green.txt").read_text(encoding="utf-8"))
    assert out is not None
    assert "3 passing" in out
    assert "✔" not in out


def test_mocha_declines_single_signal():
    fake = "release notes: now shows '12 passing' at the end\n" + "notes line\n" * 60
    assert recognize_mocha(fake) is None


def test_tsc_keeps_errors_and_found_line():
    out = recognize_tsc(sanitize((FIXTURES / "tsc_pretty_errors.txt").read_text(encoding="utf-8")))
    assert out is not None
    assert "bad.ts:2:32 - error TS2322: Type 'string' is not assignable to type 'number'." in out
    assert "bad.ts:3:48 - error TS2339:" in out
    assert "The expected type comes from property 'age'" in out   # nested note survives
    assert "Found 3 errors" in out


def test_tsc_drops_code_frames():
    out = recognize_tsc(sanitize((FIXTURES / "tsc_pretty_errors.txt").read_text(encoding="utf-8")))
    assert 'const u: User = { name: "ana", age: "thirty" };' not in out
    assert "~~~" not in out


def test_tsc_declines_plain_format_without_found_line():
    # --pretty false output is already pure signal: two-signal gate must decline
    plain = "bad.ts(2,32): error TS2322: Type 'string' is not assignable.\n" * 40
    assert recognize_tsc(plain) is None


def test_registry_final_order():
    names = [n for n, _ in RECOGNIZERS]
    assert names == ["pytest", "jest", "vitest", "mocha", "go", "cargo", "tsc", "npm", "pip", "overflow"]
