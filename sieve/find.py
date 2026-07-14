"""sieve find: search the saved raw outputs without loading them whole.

Usage: python find.py PATTERN [--data DIR]

Searches the newest raw files (and prints file + line number per hit) so the
model can recover one detail from a 100k-char raw for the cost of a few lines.
Output is capped: a recovery tool must not become the flood it exists to stop.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook import data_dir

MAX_LINES = 80   # total matched lines printed
MAX_FILES = 50   # newest raws searched


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    args = list(argv[1:])
    if "--data" in args:
        i = args.index("--data")
        del args[i:i + 2]
    if not args:
        print('usage: python find.py PATTERN [--data DIR]')
        return
    try:
        pat = re.compile(args[0], re.I)
    except re.error as e:
        print(f"sieve find: invalid regex: {e}")
        return
    rawdir = os.path.join(data_dir(argv, os.getcwd()), "raw")
    if not os.path.isdir(rawdir):
        print(f"sieve find: no raw files yet at {rawdir}")
        return
    names = sorted(os.listdir(rawdir), reverse=True)[:MAX_FILES]  # newest first
    shown = 0
    for name in names:
        path = os.path.join(rawdir, name)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        hits = [(n + 1, l) for n, l in enumerate(lines) if pat.search(l)]
        if not hits:
            continue
        print(f"== {path}")
        for lineno, line in hits:
            if shown >= MAX_LINES:
                print(f"[sieve find: capped at {MAX_LINES} lines — Read the files above for more]")
                return
            print(f"{lineno}: {line.rstrip()}")
            shown += 1
    if shown == 0:
        print(f"sieve find: no matches in {len(names)} raw files")


if __name__ == "__main__":
    try:
        main(sys.argv)
    except Exception:
        pass
    sys.exit(0)
