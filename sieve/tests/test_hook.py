import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "hook.py"
FIXTURES = Path(__file__).parent / "fixtures"


def run_hook(stdin_text: str, cwd, extra_args=()) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HOOK), *extra_args],
        input=stdin_text, capture_output=True, encoding="utf-8", timeout=30, cwd=str(cwd),
    )


def payload(output: str, cwd) -> str:
    # Synthetic payload. MUST mirror the shape observed in payload_bash.json.
    # ensure_ascii=False: Node's JSON.stringify (the real caller) emits raw UTF-8
    # bytes for non-ASCII, not \uXXXX escapes. Escaping here would hide the
    # cp1252 mojibake bug instead of reproducing it.
    return json.dumps({
        "tool_name": "Bash",
        "cwd": str(cwd),
        "tool_response": {"stdout": output, "stderr": ""},
    }, ensure_ascii=False)


def get_updated(proc):
    body = json.loads(proc.stdout)
    upd = body["hookSpecificOutput"]["updatedToolOutput"]
    # Must match the Bash tool's output schema (object with stdout/stderr/
    # interrupted), or Claude Code rejects the replacement and the original
    # output enters the context untouched.
    assert isinstance(upd, dict)
    assert isinstance(upd["stdout"], str)
    assert isinstance(upd["stderr"], str)
    assert isinstance(upd["interrupted"], bool)
    return upd["stdout"] or upd["stderr"]


# --- robustness: every failure mode exits 0 with empty stdout ---

def test_empty_stdin_is_silent(tmp_path):
    p = run_hook("", tmp_path)
    assert p.returncode == 0 and p.stdout == ""


def test_malformed_json_is_silent(tmp_path):
    p = run_hook("{not json", tmp_path)
    assert p.returncode == 0 and p.stdout == ""


def test_non_bash_tool_is_silent(tmp_path):
    p = run_hook(json.dumps({"tool_name": "Read", "tool_response": "x" * 9000}), tmp_path)
    assert p.returncode == 0 and p.stdout == ""


def test_binary_garbage_output_is_silent_or_valid(tmp_path):
    p = run_hook(payload("\x00\xff\x00garbage" * 1000, tmp_path), tmp_path)
    assert p.returncode == 0
    if p.stdout:
        json.loads(p.stdout)  # if it says anything, it must be valid JSON


# --- behavior ---

def test_small_clean_output_untouched(tmp_path):
    p = run_hook(payload("ok\n", tmp_path), tmp_path)
    assert p.returncode == 0 and p.stdout == ""  # nothing to change: stay silent


def test_small_dirty_output_sanitized_only(tmp_path):
    p = run_hook(payload("\x1b[32mok\x1b[0m\n", tmp_path), tmp_path)
    assert get_updated(p) == "ok\n"


def test_unrecognized_large_output_passes_sanitized(tmp_path):
    # distinct lines (so layer 1.5 can't collapse them), dirty enough to gain
    body = "".join(f"\x1b[33mline {i} of some unknown tool format\x1b[0m     \n" for i in range(100))
    out = get_updated(run_hook(payload(body, tmp_path), tmp_path))
    # recognize-or-pass: every content line survives
    assert out.count("of some unknown tool format") == 100


def test_never_emits_larger_than_original(tmp_path):
    # large, unrecognized, already clean, all lines DISTINCT (nothing for any
    # layer to gain): footer would only ADD size -> silence
    body = "".join(f"clean distinct line {i} with no junk\n" for i in range(60))
    p = run_hook(payload(body, tmp_path), tmp_path)
    assert p.returncode == 0 and p.stdout == ""
    assert not list((tmp_path / ".sieve" / "raw").glob("*.txt"))  # no stray raw


def test_repeated_line_spam_collapses(tmp_path):
    # layer 1.5 live: log spam collapses with an exact count, footer present
    body = "prologue\n" + "WARNING: connection pool exhausted, retrying\n" * 200 + "epilogue\n"
    out = get_updated(run_hook(payload(body, tmp_path), tmp_path))
    assert out.splitlines().count("WARNING: connection pool exhausted, retrying") == 1
    assert "[sieve: previous line repeated 199 more times]" in out
    assert "prologue" in out and "epilogue" in out


def test_pytest_output_is_distilled_with_footer(tmp_path):
    text = (FIXTURES / "pytest_failures.txt").read_text()
    pad = "tests/test_bulk.py ................                       [ 50%]\n" * 100
    padded = text.replace("collected 44 items\n", "collected 44 items\n" + pad)
    out = get_updated(run_hook(payload(padded, tmp_path), tmp_path))
    assert "2 failed, 42 passed" in out
    assert "[sieve:pytest]" in out
    assert "(est.)" in out
    assert ".sieve" in out  # footer points at the raw file
    raw_files = list((tmp_path / ".sieve" / "raw").glob("*.txt"))
    assert len(raw_files) == 1
    assert raw_files[0].read_text(encoding="utf-8") == padded  # raw is the ORIGINAL


def test_stats_line_written(tmp_path):
    text = (FIXTURES / "pytest_failures.txt").read_text()
    pad = "tests/test_bulk.py ......                                 [ 50%]\n" * 100
    padded = text.replace("collected 44 items\n", "collected 44 items\n" + pad)
    run_hook(payload(padded, tmp_path), tmp_path)
    lines = (tmp_path / ".sieve" / "stats.jsonl").read_text().strip().splitlines()
    rec = json.loads(lines[-1])
    assert rec["recognizer"] == "pytest"
    assert rec["chars_in"] > rec["chars_out"] > 0
    assert "ts" in rec


def test_real_captured_payload_is_handled(tmp_path):
    """The Task-1 fixture: the hook must at minimum not crash on the real thing."""
    real = (FIXTURES / "payload_bash.json").read_text(encoding="utf-8")
    p = run_hook(real, tmp_path)
    assert p.returncode == 0
    if p.stdout:
        json.loads(p.stdout)


def test_utf8_content_round_trips(tmp_path):
    # Claude Code pipes UTF-8; accented/unicode content must survive byte-exact
    body = "\x1b[32mcafé ünïcödé ✓ acentuação preservada\x1b[0m\n" * 60  # >1500 chars, ANSI to strip
    out = get_updated(run_hook(payload(body, tmp_path), tmp_path))
    assert "café ünïcödé ✓ acentuação preservada" in out
    assert "cafÃ©" not in out


def test_data_flag_redirects_artifacts(tmp_path):
    # plugin mode: --data "${CLAUDE_PLUGIN_DATA}" keeps the project clean
    data = tmp_path / "plugin-data"
    text = (FIXTURES / "pytest_failures.txt").read_text()
    pad = "tests/test_bulk.py ......                                 [ 50%]\n" * 100
    padded = text.replace("collected 44 items\n", "collected 44 items\n" + pad)
    p = run_hook(payload(padded, tmp_path), tmp_path, extra_args=("--data", str(data)))
    out = get_updated(p)
    assert "[sieve:pytest]" in out
    assert list((data / "raw").glob("*.txt"))            # raw went to the data dir
    assert (data / "stats.jsonl").exists()               # stats too
    assert not (tmp_path / ".sieve").exists()            # nothing in the project
    rec = json.loads((data / "stats.jsonl").read_text().strip().splitlines()[-1])
    assert rec["cwd"] == str(tmp_path)                   # provenance preserved


def test_unexpanded_data_var_falls_back(tmp_path):
    # if the harness didn't substitute ${CLAUDE_PLUGIN_DATA}, use <cwd>/.sieve
    text = (FIXTURES / "pytest_failures.txt").read_text()
    pad = "tests/test_bulk.py ......                                 [ 50%]\n" * 100
    padded = text.replace("collected 44 items\n", "collected 44 items\n" + pad)
    p = run_hook(payload(padded, tmp_path), tmp_path,
                 extra_args=("--data", "${CLAUDE_PLUGIN_DATA}"))
    assert "[sieve:pytest]" in get_updated(p)
    assert (tmp_path / ".sieve" / "stats.jsonl").exists()


# --- audit-response round (v1.2) ---

def test_small_output_only_sgr_stripped(tmp_path):
    # below threshold nothing irreversible: OSC hyperlink + trailing spaces stay
    body = "See \x1b[32mok\x1b[0m \x1b]8;;https://example.com\x07link\x1b]8;;\x1b\\ trail  \n"
    out = get_updated(run_hook(payload(body, tmp_path), tmp_path))
    assert "https://example.com" in out              # OSC hyperlink survives
    assert "trail  " in out                          # trailing spaces survive
    assert "\x1b[32m" not in out                     # only colors removed


def test_small_output_without_colors_untouched(tmp_path):
    body = "short \x1b]8;;https://ex.com\x07link\x1b]8;;\x1b\\ output\n"
    p = run_hook(payload(body, tmp_path), tmp_path)
    assert p.returncode == 0 and p.stdout == ""      # byte-identical -> silent


def test_stderr_gets_provenance_separator(tmp_path):
    pay = json.dumps({
        "tool_name": "Bash", "cwd": str(tmp_path),
        "tool_response": {"stdout": "\x1b[33mline out\x1b[0m\n" * 60,
                          "stderr": "boom failed\n"},
    }, ensure_ascii=False)
    out = get_updated(run_hook(pay, tmp_path))
    assert "--- stderr ---" in out
    assert "boom failed" in out


def test_harness_truncated_output_is_ignored(tmp_path):
    # live-test finding: at the harness inline ceiling (30k chars) the harness
    # truncates and persists the output itself and DISCARDS the hook's
    # emission; filtering would only log savings that never happened.
    pay = json.dumps({
        "tool_name": "Bash", "cwd": str(tmp_path),
        "tool_response": {"stdout": "x" * 30000, "stderr": ""},
    })
    p = run_hook(pay, tmp_path)
    assert p.returncode == 0 and p.stdout == ""
    assert not (tmp_path / ".sieve").exists()        # no raw, no phantom stats


def test_persisted_output_is_ignored(tmp_path):
    pay = json.dumps({
        "tool_name": "Bash", "cwd": str(tmp_path),
        "tool_response": {"stdout": "\x1b[33my\x1b[0m" * 500, "stderr": "",
                          "persistedOutputPath": "C:/tool-results/full.txt"},
    })
    p = run_hook(pay, tmp_path)
    assert p.returncode == 0 and p.stdout == ""
    assert not (tmp_path / ".sieve").exists()


def test_image_output_never_touched(tmp_path):
    # isImage: stdout is image data; any filtering would corrupt it and any
    # claimed saving would be phantom. The hook must stay silent.
    pay = json.dumps({
        "tool_name": "Bash", "cwd": str(tmp_path),
        "tool_response": {"stdout": "\x1b[32mAAAA\x1b[0m" * 500, "stderr": "",
                          "isImage": True},
    }, ensure_ascii=False)
    p = run_hook(pay, tmp_path)
    assert p.returncode == 0 and p.stdout == ""
    assert not (tmp_path / ".sieve").exists()            # no raw, no stats


def test_stderr_only_output_replaced_in_stderr(tmp_path):
    # content that arrived via stderr must go back as stderr, not stdout
    pay = json.dumps({
        "tool_name": "Bash", "cwd": str(tmp_path),
        "tool_response": {"stdout": "", "stderr": "\x1b[31merror line\x1b[0m\n" * 60},
    }, ensure_ascii=False)
    p = run_hook(pay, tmp_path)
    upd = json.loads(p.stdout)["hookSpecificOutput"]["updatedToolOutput"]
    assert upd["stdout"] == ""
    assert "error line" in upd["stderr"]


def test_raw_retention_prunes_oldest(tmp_path):
    rawdir = tmp_path / ".sieve" / "raw"
    rawdir.mkdir(parents=True)
    for i in range(205):
        (rawdir / f"20200101-{i:06d}-deadbeef.txt").write_text("old")
    body = "\x1b[31mnew content line\x1b[0m\n" * 80
    run_hook(payload(body, tmp_path), tmp_path)
    files = sorted(rawdir.iterdir())
    assert len(files) == 200
    assert not (rawdir / "20200101-000000-deadbeef.txt").exists()  # oldest gone
    assert files[-1].name.startswith("2026") or files[-1].name > "20200101-000204"


def test_error_log_written_on_failure(tmp_path):
    p = run_hook("{definitely not json", tmp_path)
    assert p.returncode == 0 and p.stdout == ""      # contract unchanged
    log = tmp_path / ".sieve" / "errors.log"
    assert log.exists()
    assert "Traceback" in log.read_text(encoding="utf-8")
