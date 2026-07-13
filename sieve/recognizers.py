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

_JEST_SUMMARY = re.compile(r"^(Test Suites|Test Files|Tests|Snapshots|Time|Duration):\s")

TRUNCATE_AT = 20000
_HEAD = 2000
_TAIL = 6000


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


def recognize_jest(text: str) -> str | None:
    # Two independent signals, like the pytest gate: a quoted summary line
    # alone must not claim the output (recognize-or-pass).
    if not re.search(r"^(Test Suites|Test Files):\s", text, re.M):
        return None
    if not re.search(r"^Tests:\s", text, re.M):
        return None
    keep = []
    in_block = False
    blanks = 0
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"^(FAIL|PASS)\b", s):
            in_block = False
            if s.startswith("FAIL"):
                keep.append(line)
            continue
        if s.startswith("●"):
            in_block = True
            blanks = 0
            keep.append("")
            keep.append(line)
            continue
        if in_block:
            if s.startswith("at "):  # stack frames: noise, raw file has them
                continue
            if s == "":
                blanks += 1
                if blanks >= 2:
                    in_block = False
                continue
            blanks = 0
            keep.append(line)
            continue
        if "✕" in line or _JEST_SUMMARY.match(s):
            keep.append(line)
    return "\n".join(keep) if keep else None


def recognize_overflow(text: str) -> str | None:
    if len(text) <= TRUNCATE_AT:
        return None
    head, tail = text[:_HEAD], text[-_TAIL:]
    elided = text[_HEAD:-_TAIL].count("\n")
    marker = (
        f"\n\n[sieve: {elided} linhas do meio elididas — "
        f"output completo no arquivo raw indicado no rodapé]\n\n"
    )
    return head + marker + tail


RECOGNIZERS: list[tuple[str, callable]] = [
    ("pytest", recognize_pytest),
    ("jest", recognize_jest),
    ("overflow", recognize_overflow),
]
