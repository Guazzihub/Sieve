import sys, os
sys.stdout.reconfigure(encoding="utf-8")
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(root, "sieve"))
from sanitize import sanitize, collapse_repeats
from recognizers import RECOGNIZERS

FX = os.path.join(root, "sieve", "tests", "fixtures")
cases = [
    ("pytest (2 failures / 44 tests)", "pytest_failures.txt"),
    ("pytest (all green, -v, 44 tests)", "pytest_green.txt"),
    ("jest (2 failures / 40 tests)", "jest_failures.txt"),
    ("vitest (2 failures / 6 tests)", "vitest_failures.txt"),
    ("vitest (all green)", "vitest_green.txt"),
    ("mocha (2 failures / 5 tests)", "mocha_failures.txt"),
    ("mocha (all green)", "mocha_green.txt"),
    ("go test -v (2 failures / 3 tests)", "go_test_failures.txt"),
    ("go test -v (all green)", "go_test_green.txt"),
    ("cargo test (2 failures / 6 tests)", "cargo_failures.txt"),
    ("cargo test (all green, 1 warning)", "cargo_green.txt"),
    ("tsc --pretty (3 errors)", "tsc_pretty_errors.txt"),
    ("npm install (3 deprecations, 5 vulns)", "npm_install.txt"),
    ("pip install (5 packages)", "pip_install.txt"),
]
recs = dict(RECOGNIZERS)
print("| Real fixture | chars in | chars out | kept |")
print("|---|---:|---:|---:|")
for label, fname in cases:
    raw = open(os.path.join(FX, fname), encoding="utf-8").read()
    clean = collapse_repeats(sanitize(raw))
    out = None
    which = None
    for name, fn in RECOGNIZERS:
        r = fn(clean)
        if r is not None:
            out, which = r, name
            break
    if out is None:
        out, which = clean, "passthrough"
    pct = 100 * len(out) / len(raw)
    print(f"| {label} | {len(raw):,} | {len(out):,} | {pct:.0f}% |")
