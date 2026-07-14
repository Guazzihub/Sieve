import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cachelib

PRECACHE = Path(__file__).resolve().parents[1] / "precache.py"
HOOK = Path(__file__).resolve().parents[1] / "hook.py"
FIXTURES = Path(__file__).parent / "fixtures"


def make_repo(path):
    path.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    (path / "app.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"],
        cwd=path, check=True,
    )
    return path


def pay(cmd, cwd, output=""):
    return json.dumps({
        "tool_name": "Bash", "cwd": str(cwd),
        "tool_input": {"command": cmd},
        "tool_response": {"stdout": output, "stderr": ""},
    }, ensure_ascii=False)


def run_precache(stdin_text, data_dir):
    return subprocess.run(
        [sys.executable, str(PRECACHE), "--data", str(data_dir)],
        input=stdin_text, capture_output=True, encoding="utf-8", timeout=30,
    )


# --- allowlist sanity ---

def test_cacheable_matches_test_commands():
    for cmd in ["pytest -q", "python -m pytest tests/", "go test ./...",
                "npm test", "npx vitest run", 'pytest -k "not slow"',
                "cargo test", "cargo test --lib"]:
        assert cachelib.CACHEABLE.search(cmd), cmd


def test_cacheable_rejects_lookalikes():
    for cmd in ["echo pytest is great", "cat pytest.ini", "pip install pytest"]:
        assert not cachelib.CACHEABLE.search(cmd), cmd


def test_cacheable_rejects_compound_commands():
    # On a hit, PreToolUse denies the WHOLE Bash call: if anything besides the
    # test itself is in the command, a hit would silently skip it. Never match.
    for cmd in ["pytest -q; echo DEPLOY", "echo PREP && pytest -q",
                "pytest -q && deploy-production", "cd api && pytest",
                "pytest -q > results.txt", "pytest -q | tee log",
                "pytest $(cat args)", "pytest `cat args`",
                "pytest -q\necho DEPLOY"]:
        assert not cachelib.CACHEABLE.search(cmd), cmd


# --- precache behavior ---

def test_hit_serves_cached_result_with_trust_banner(tmp_path):
    repo = make_repo(tmp_path / "repo")
    data = tmp_path / "data"
    key = cachelib.cache_key("pytest -q", str(repo))
    cachelib.store(str(data), key, "pytest -q", "2 failed, 42 passed (distilled)")
    p = run_precache(pay("pytest -q", repo), data)
    assert p.returncode == 0
    body = json.loads(p.stdout)
    out = body["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny"
    assert "2 failed, 42 passed (distilled)" in out["permissionDecisionReason"]
    assert "NOT re-executed" in out["permissionDecisionReason"]   # announces itself
    assert "SIEVE_NOCACHE" in out["permissionDecisionReason"]     # and the bypass


def test_any_file_change_means_miss(tmp_path):
    repo = make_repo(tmp_path / "repo")
    data = tmp_path / "data"
    key = cachelib.cache_key("pytest -q", str(repo))
    cachelib.store(str(data), key, "pytest -q", "stale result")
    (repo / "app.py").write_text("x = 2\n")            # ANY change invalidates
    p = run_precache(pay("pytest -q", repo), data)
    assert p.returncode == 0 and p.stdout == ""


def test_new_untracked_file_means_miss(tmp_path):
    repo = make_repo(tmp_path / "repo")
    data = tmp_path / "data"
    key = cachelib.cache_key("pytest -q", str(repo))
    cachelib.store(str(data), key, "pytest -q", "stale result")
    (repo / "new_file.py").write_text("y = 1\n")
    p = run_precache(pay("pytest -q", repo), data)
    assert p.stdout == ""


def test_untracked_dir_nested_change_means_miss(tmp_path):
    # a file INSIDE an untracked dir: -uall lists it individually, so editing
    # it must invalidate (without -uall git shows one "?? dir/" entry whose
    # stat can miss nested content changes)
    repo = make_repo(tmp_path / "repo")
    sub = repo / "newdir"
    sub.mkdir()
    (sub / "mod.py").write_text("z = 1\n")
    data = tmp_path / "data"
    key = cachelib.cache_key("pytest -q", str(repo))
    cachelib.store(str(data), key, "pytest -q", "stale result")
    time.sleep(0.02)
    (sub / "mod.py").write_text("z = 2\n")             # same size, new mtime
    p = run_precache(pay("pytest -q", repo), data)
    assert p.stdout == ""


def test_expired_entry_means_miss(tmp_path):
    repo = make_repo(tmp_path / "repo")
    data = tmp_path / "data"
    key = cachelib.cache_key("pytest -q", str(repo))
    cachedir = data / "cache"
    cachedir.mkdir(parents=True)
    (cachedir / f"{key}.json").write_text(json.dumps(
        {"ts": time.time() - cachelib.TTL_SECONDS - 60, "command": "pytest -q", "result": "old"}
    ))
    p = run_precache(pay("pytest -q", repo), data)
    assert p.stdout == ""


def test_non_git_dir_never_caches(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    p = run_precache(pay("pytest -q", plain), tmp_path / "data")
    assert p.returncode == 0 and p.stdout == ""


def test_non_cacheable_command_ignored(tmp_path):
    repo = make_repo(tmp_path / "repo")
    p = run_precache(pay("ls -la", repo), tmp_path / "data")
    assert p.stdout == ""


def test_nocache_prefix_bypasses(tmp_path):
    repo = make_repo(tmp_path / "repo")
    data = tmp_path / "data"
    key = cachelib.cache_key("pytest -q", str(repo))
    cachelib.store(str(data), key, "pytest -q", "cached")
    p = run_precache(pay("SIEVE_NOCACHE=1 pytest -q", repo), data)
    assert p.stdout == ""


# --- write side: hook.py stores distilled test results ---

def test_hook_stores_then_precache_serves(tmp_path):
    repo = make_repo(tmp_path / "repo")
    data = tmp_path / "data"
    text = (FIXTURES / "pytest_failures.txt").read_text()
    padd = "tests/test_bulk.py ......                                 [ 50%]\n" * 100
    padded = text.replace("collected 44 items\n", "collected 44 items\n" + padd)
    p1 = subprocess.run(
        [sys.executable, str(HOOK), "--data", str(data)],
        input=pay("python -m pytest -q", repo, output=padded),
        capture_output=True, encoding="utf-8", timeout=30, cwd=str(repo),
    )
    emitted = json.loads(p1.stdout)["hookSpecificOutput"]["updatedToolOutput"]["stdout"]
    assert list((data / "cache").glob("*.json"))       # entry written
    p2 = run_precache(pay("python -m pytest -q", repo), data)
    reason = json.loads(p2.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    assert emitted in reason                           # serves exactly what was shown


def test_hook_does_not_cache_non_test_output(tmp_path):
    repo = make_repo(tmp_path / "repo")
    data = tmp_path / "data"
    body = "".join(f"\x1b[33mline {i} unknown format\x1b[0m   \n" for i in range(100))
    subprocess.run(
        [sys.executable, str(HOOK), "--data", str(data)],
        input=pay("pytest -q", repo, output=body),     # cacheable cmd, but no recognizer
        capture_output=True, encoding="utf-8", timeout=30, cwd=str(repo),
    )
    assert not list((data / "cache").glob("*.json"))
