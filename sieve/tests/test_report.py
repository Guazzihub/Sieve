import json
import subprocess
import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "report.py"


def run_report(root) -> str:
    p = subprocess.run(
        [sys.executable, str(REPORT), str(root)],
        capture_output=True, text=True, timeout=30,
    )
    assert p.returncode == 0
    return p.stdout


def test_no_stats_yet(tmp_path):
    assert "no stats yet" in run_report(tmp_path).lower()


def test_sums_and_labels_estimate(tmp_path):
    d = tmp_path / ".sieve"
    d.mkdir()
    rows = [
        {"ts": "t", "recognizer": "pytest", "chars_in": 10000, "chars_out": 1000},
        {"ts": "t", "recognizer": "pytest", "chars_in": 6000, "chars_out": 600},
        {"ts": "t", "recognizer": "overflow", "chars_in": 50000, "chars_out": 8000},
    ]
    (d / "stats.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    out = run_report(tmp_path)
    assert "3" in out                    # invocations
    assert "(est." in out                # labeled as estimate
    # total saved: (10000-1000)+(6000-600)+(50000-8000) = 56400 chars -> ~14100 tokens
    assert "14,100" in out or "14100" in out


def test_corrupt_lines_skipped(tmp_path):
    d = tmp_path / ".sieve"
    d.mkdir()
    (d / "stats.jsonl").write_text(
        '{"ts":"t","recognizer":"jest","chars_in":4000,"chars_out":400}\n'
        "GARBAGE NOT JSON\n"
    )
    out = run_report(tmp_path)
    assert "jest" in out


def test_valid_json_non_object_lines_skipped(tmp_path):
    d = tmp_path / ".sieve"
    d.mkdir()
    (d / "stats.jsonl").write_text(
        '{"ts":"t","recognizer":"jest","chars_in":4000,"chars_out":400}\n'
        "5\n"
        "null\n"
        "[1,2]\n"
    )
    out = run_report(tmp_path)
    assert "jest" in out


def test_accepts_data_dir_directly(tmp_path):
    # plugin mode: stats.jsonl lives at the top of the data dir, no .sieve/
    (tmp_path / "stats.jsonl").write_text(
        '{"ts":"t","recognizer":"pytest","chars_in":8000,"chars_out":800}\n'
    )
    out = run_report(tmp_path)
    assert "pytest" in out and "(est." in out
