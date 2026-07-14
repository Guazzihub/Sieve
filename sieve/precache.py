"""sieve precache: PreToolUse hook. Serves a cached, distilled test result
instead of re-running the identical command when NOTHING in the repository
changed — same failure contract as everything else: any doubt or any error
means silence, and the command simply runs for real.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    from hook import data_dir
    import cachelib

    data = json.load(sys.stdin)
    if data.get("tool_name") != "Bash":
        return
    command = (data.get("tool_input") or {}).get("command") or ""
    if "SIEVE_NOCACHE" in command:
        return  # explicit bypass: let it run
    if not cachelib.CACHEABLE.search(command):
        return
    cwd = data.get("cwd") or os.getcwd()
    try:
        key = cachelib.cache_key(command, cwd)  # raises outside git repos
    except Exception:
        return
    rec = cachelib.load(data_dir(sys.argv, cwd), key)
    if rec is None:
        return
    age = max(0, int(__import__("time").time() - rec["ts"]))
    reason = (
        f"[sieve:cache] This exact command ran {age}s ago with the repository in an "
        "identical state (HEAD, staged/unstaged diff, and untracked files all "
        "unchanged), so it was NOT re-executed. Cached filtered result:\n\n"
        f"{rec['result']}\n\n"
        "[sieve: served from cache. To force a real run, change any file or "
        "prefix the command with SIEVE_NOCACHE=1 ]"
    )
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        },
        sys.stdout,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
