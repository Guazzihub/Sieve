"""Temporary hook: dump PostToolUse stdin to disk so we can see the real payload shape."""
import json
import os
import sys
import time


def main() -> None:
    data = sys.stdin.read()
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".sieve", "debug")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"payload-{time.strftime('%Y%m%d-%H%M%S')}.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write(data)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
