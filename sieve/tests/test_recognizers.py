import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from recognizers import recognize_pytest, recognize_jest, recognize_overflow, RECOGNIZERS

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


def test_pytest_declines_all_passed():
    ok = "===== test session starts =====\ncollected 3 items\n\ntests/a.py ...  [100%]\n\n===== 3 passed in 0.1s ====="
    assert recognize_pytest(ok) is None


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
    assert "elididas" in out          # spec: lossy cut MUST announce itself
    assert len(out) < len(text) / 2


def test_overflow_is_last_recognizer():
    assert RECOGNIZERS[-1][0] == "overflow"
