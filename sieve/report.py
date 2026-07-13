"""sieve report: sum .sieve/stats.jsonl and print the accumulated savings."""
import json
import os
import sys


def main(root="."):
    path = os.path.join(root, ".sieve", "stats.jsonl")
    if not os.path.exists(path):
        print("sieve: nenhuma estatística ainda — nada foi filtrado neste projeto.")
        return
    n = chars_in = chars_out = 0
    by = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict):
                continue
            n += 1
            ci, co = rec.get("chars_in", 0), rec.get("chars_out", 0)
            chars_in += ci
            chars_out += co
            name = rec.get("recognizer", "?")
            by[name] = by.get(name, 0) + (ci - co)
    saved = max(0, chars_in - chars_out)
    print(f"sieve: {n} outputs filtrados")
    print(f"  {chars_in:,} chars -> {chars_out:,} chars")
    print(f"  ~{saved // 4:,} tokens economizados (est., chars/4)")
    for name, s in sorted(by.items(), key=lambda kv: -kv[1]):
        print(f"    {name}: ~{max(0, s) // 4:,} tokens")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
