"""sieve cache: shared logic for the PreToolUse cache (precache.py) and the
PostToolUse writer (hook.py).

Trust rules, in order of importance:
1. A stale result served as fresh is worse than any waste — the key covers the
   FULL repository state (HEAD, staged+unstaged diff, untracked files by
   size/mtime). Any change anywhere -> miss -> the command really runs.
2. Only known test commands are ever cached (allowlist), only inside git
   repositories (no git = no reliable invalidation = no cache), only for a
   short TTL.
3. A cache hit always announces itself as a cache hit, with age and a bypass.
"""
import hashlib
import json
import os
import re
import subprocess
import time

TTL_SECONDS = 600   # ponytail: fixed 10min TTL; make configurable if users ask
CACHE_KEEP = 50     # newest entries kept on disk

# The WHOLE command must be a single test invocation. A compound command
# (pytest -q && deploy) must never match: on a cache hit PreToolUse denies the
# entire Bash call, so anything besides the test itself would silently not run.
CACHEABLE = re.compile(
    r"^\s*(?:"
    r"(?:python3?|py) -m pytest|pytest"
    r"|go test"
    r"|cargo test"
    r"|(?:npx|pnpm|yarn) +(?:jest|vitest|mocha)"
    r"|(?:npm|pnpm|yarn) +(?:run +)?test"
    r")(?:[ \t][^;&|<>`$\n]*)?$"
)


def _git(args, cwd):
    p = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, timeout=15
    )
    if p.returncode != 0:
        raise RuntimeError("git failed")
    return p.stdout


def repo_state(cwd) -> str:
    """Fingerprint of everything that could change a test result and is
    visible to git. Raises in non-git dirs — caller must treat that as
    'never cache'."""
    h = hashlib.sha1()
    h.update(_git(["rev-parse", "HEAD"], cwd))
    h.update(_git(["diff", "HEAD"], cwd))          # staged + unstaged content
    # -uall lists untracked files individually; without it an untracked DIR is
    # one "?? dir/" entry whose stat misses edits to nested file contents.
    porcelain = _git(["status", "--porcelain", "-z", "-uall"], cwd)
    h.update(porcelain)
    for entry in porcelain.decode("utf-8", "replace").split("\0"):
        if entry.startswith("?? "):                # untracked: content proxy
            path = os.path.join(cwd, entry[3:])
            try:
                st = os.stat(path)
                h.update(f"{entry}:{st.st_size}:{st.st_mtime_ns}".encode())
            except OSError:
                pass
    return h.hexdigest()


def cache_key(command: str, cwd: str) -> str:
    state = repo_state(cwd)
    return hashlib.sha1(
        f"{command}\n{cwd}\n{state}".encode("utf-8", "replace")
    ).hexdigest()


def _cache_dir(data_dir: str) -> str:
    return os.path.join(data_dir, "cache")


def load(data_dir: str, key: str):
    path = os.path.join(_cache_dir(data_dir), key + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(rec, dict) or time.time() - rec.get("ts", 0) > TTL_SECONDS:
        return None
    return rec


def store(data_dir: str, key: str, command: str, result: str) -> None:
    d = _cache_dir(data_dir)
    os.makedirs(d, exist_ok=True)
    rec = {"ts": time.time(), "command": command, "result": result}
    with open(os.path.join(d, key + ".json"), "w", encoding="utf-8") as f:
        json.dump(rec, f)
    try:
        entries = sorted(
            (os.path.join(d, n) for n in os.listdir(d)),
            key=os.path.getmtime,
        )
        for old in entries[:-CACHE_KEEP]:
            os.remove(old)
    except OSError:
        pass
