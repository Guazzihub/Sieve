"""sieve orient: SessionStart hook.

Injects the recovery pointer into the model's context on startup, resume,
clear AND after every compaction (source=compact) — so even when a summary
drops the footers, the model always knows where the complete raw outputs
live and how to search them. Same failure contract as the main hook:
any error -> silence, exit 0.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    from hook import data_dir
    try:
        json.load(sys.stdin)  # payload unused; drained so the pipe closes clean
    except Exception:
        pass
    here = os.path.dirname(os.path.abspath(__file__))
    d = data_dir(sys.argv, os.getcwd())
    find = os.path.join(here, "find.py")
    ctx = (
        "[sieve] Bash outputs in this session are filtered to save context. "
        "Filtered outputs end with a \"[sieve:...]\" footer naming a raw file that "
        "holds the COMPLETE original output. "
        f"All raws live in: {os.path.join(d, 'raw')} (newest 200 kept). "
        "If a filtered or elided output lacks a detail you need, do NOT re-run the "
        "command — search the raws first: "
        f"python \"{find}\" \"<regex>\" "
        "(searches newest raws, output capped), or Read the exact path from the footer."
    )
    json.dump(
        {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ctx}},
        sys.stdout,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
