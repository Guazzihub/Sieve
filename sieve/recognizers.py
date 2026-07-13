"""Layer 2: lossy distillers. Each takes sanitized text, returns a summary or None.
None means "not my format" — the caller then passes the text through untouched.
A recognizer must only claim output it is SURE about (spec section 3).
"""
import re

_PYTEST_FINGERPRINT = re.compile(r"^=+ test session starts =+$|^collected \d+ items?\b", re.M)
_PYTEST_SECTION = re.compile(r"^=+ (FAILURES|ERRORS) =+$", re.M)
_PYTEST_SECTION_END = re.compile(r"^=+ (warnings summary|short test summary info) =+$")
_PYTEST_SUMMARY = re.compile(r"^=+ .*\d+ (failed|error)s?.* =+$")
_PYTEST_FAIL_HEADER = re.compile(r"^_+ .+ _+$")
_PYTEST_LOCATION = re.compile(r"^\S+\.py:\d+")


def recognize_pytest(text: str) -> str | None:
    if not _PYTEST_FINGERPRINT.search(text):
        return None  # no pytest session banner: refuse to claim it
    if not _PYTEST_SECTION.search(text):
        return None  # no failures section: either not pytest or all green — pass through
    keep = []
    in_failures = False
    for line in text.splitlines():
        if _PYTEST_SECTION.match(line):
            in_failures = True
            keep.append(line)
            continue
        if _PYTEST_SECTION_END.match(line) or _PYTEST_SUMMARY.match(line):
            in_failures = False
        if in_failures:
            if (
                _PYTEST_FAIL_HEADER.match(line)
                or line.startswith("E ")
                or line.startswith("> ")
                or _PYTEST_LOCATION.match(line)
            ):
                keep.append(line)
        elif line.startswith(("FAILED ", "ERROR ")) or _PYTEST_SUMMARY.match(line):
            keep.append(line)
    return "\n".join(keep) if keep else None


RECOGNIZERS: list[tuple[str, callable]] = [
    ("pytest", recognize_pytest),
]
