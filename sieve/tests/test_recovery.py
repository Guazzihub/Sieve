import json
import subprocess
import sys
from pathlib import Path

FIND = Path(__file__).resolve().parents[1] / "find.py"
ORIENT = Path(__file__).resolve().parents[1] / "orient.py"


def run(script, *args, stdin="", cwd=None):
    return subprocess.run(
        [sys.executable, str(script), *args],
        input=stdin, capture_output=True, encoding="utf-8", timeout=30,
        cwd=str(cwd) if cwd else None,
    )


def make_raws(tmp_path):
    rawdir = tmp_path / "data" / "raw"
    rawdir.mkdir(parents=True)
    (rawdir / "20260101-000001-aaaa.txt").write_text(
        "old file\nERROR: ancient failure\n", encoding="utf-8"
    )
    (rawdir / "20260102-000001-bbbb.txt").write_text(
        "line one\nERROR: recent failure in module X\nline three\n", encoding="utf-8"
    )
    return tmp_path / "data"


# --- find.py ---

def test_find_matches_with_file_and_lineno(tmp_path):
    data = make_raws(tmp_path)
    p = run(FIND, "recent failure", "--data", str(data))
    assert p.returncode == 0
    assert "20260102-000001-bbbb.txt" in p.stdout
    assert "2: ERROR: recent failure in module X" in p.stdout


def test_find_searches_newest_first(tmp_path):
    data = make_raws(tmp_path)
    p = run(FIND, "ERROR", "--data", str(data))
    newest = p.stdout.index("bbbb.txt")
    oldest = p.stdout.index("aaaa.txt")
    assert newest < oldest


def test_find_output_is_capped(tmp_path):
    rawdir = tmp_path / "data" / "raw"
    rawdir.mkdir(parents=True)
    (rawdir / "20260103-000001-cccc.txt").write_text(
        "match line\n" * 500, encoding="utf-8"
    )
    p = run(FIND, "match line", "--data", str(tmp_path / "data"))
    assert p.stdout.count("match line") <= 81
    assert "capped at 80 lines" in p.stdout


def test_find_no_matches_message(tmp_path):
    data = make_raws(tmp_path)
    p = run(FIND, "zzz_nothing_matches_zzz", "--data", str(data))
    assert "no matches" in p.stdout


def test_find_no_raws_yet(tmp_path):
    p = run(FIND, "anything", "--data", str(tmp_path / "empty"))
    assert p.returncode == 0
    assert "no raw files yet" in p.stdout


def test_find_invalid_regex_is_friendly(tmp_path):
    data = make_raws(tmp_path)
    p = run(FIND, "([unclosed", "--data", str(data))
    assert p.returncode == 0
    assert "invalid regex" in p.stdout


# --- orient.py ---

def test_orient_emits_session_context(tmp_path):
    p = run(ORIENT, "--data", str(tmp_path / "data"), stdin='{"source": "compact"}')
    assert p.returncode == 0
    body = json.loads(p.stdout)
    ctx = body["hookSpecificOutput"]["additionalContext"]
    assert body["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert str(tmp_path / "data") in ctx        # points at the raw location
    assert "find.py" in ctx                     # and at the search tool
    assert "do NOT re-run" in ctx


def test_orient_survives_garbage_stdin(tmp_path):
    p = run(ORIENT, "--data", str(tmp_path / "data"), stdin="{broken")
    assert p.returncode == 0
    json.loads(p.stdout)                        # still emits valid context


def test_orient_survives_empty_stdin(tmp_path):
    p = run(ORIENT, "--data", str(tmp_path / "data"))
    assert p.returncode == 0
    json.loads(p.stdout)
