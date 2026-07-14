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


_PYTEST_GREEN = re.compile(r"^=+ [^=\n]*\d+ passed[^=\n]* =+\s*$", re.M)
_PYTEST_COLLECTED = re.compile(r"^(?:collecting .*?)?collected \d+ items?\b")


_PYTEST_CAPTURED = re.compile(r"^-+ Captured (stdout|stderr|log).* -+$")
_CAPTURED_MAX = 10  # lines kept per captured section; the rest lives in raw


def recognize_pytest(text: str) -> str | None:
    if not _PYTEST_FINGERPRINT.search(text):
        return None  # no pytest session banner: refuse to claim it
    if not _PYTEST_SECTION.search(text):
        # No failures section. All-green runs (the verbose -v case) distill to
        # collected + summary; anything ambiguous (summary mentions failures
        # we can't see, or no clean summary at all) passes through.
        m = _PYTEST_GREEN.search(text)
        if m and "failed" not in m.group(0) and "error" not in m.group(0):
            keep = [
                line for line in text.splitlines()
                if _PYTEST_COLLECTED.match(line) or _PYTEST_GREEN.match(line)
            ]
            return "\n".join(keep) if keep else None
        return None
    keep = []
    in_failures = False
    cap_left = 0  # remaining captured-output lines to keep (audit P5)
    for line in text.splitlines():
        if _PYTEST_SECTION.match(line):
            in_failures = True
            keep.append(line)
            continue
        if _PYTEST_SECTION_END.match(line) or _PYTEST_SUMMARY.match(line):
            in_failures = False
        if in_failures:
            if _PYTEST_FAIL_HEADER.match(line) or _PYTEST_CAPTURED.match(line):
                if cap_left == -1:
                    keep.append("[sieve: captured output truncated — full in raw]")
                cap_left = _CAPTURED_MAX if _PYTEST_CAPTURED.match(line) else 0
                keep.append(line)
                continue
            if cap_left > 0:
                keep.append(line)
                cap_left -= 1
                if cap_left == 0:
                    cap_left = -1  # sentinel: announce truncation if more follows
                continue
            if cap_left == -1 and line.strip():
                keep.append("[sieve: captured output truncated — full in raw]")
                cap_left = 0
            if (
                line.startswith("E ")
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
            kept_frame = False
            keep.append("")
            keep.append(line)
            continue
        if in_block:
            if s.startswith("at "):
                # Audit P5: the first frame usually points at the user's own
                # code — keep it; the rest of the stack stays in the raw file.
                if not kept_frame:
                    keep.append(line)
                    kept_frame = True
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


# vitest default reporter (v1-4): no-colon, space-aligned summary lines.
_VITEST_FILES = re.compile(r"^\s*Test Files\s+\d", re.M)
_VITEST_TESTS = re.compile(r"^\s*Tests\s+\d", re.M)
_VITEST_SUMMARY = re.compile(r"^\s*(Test Files|Tests|Duration)\s+\S")
_VITEST_CODE_FRAME = re.compile(r"^\s*\d+\||^\s+\|")  # "  6| code" and "   |   ^"


_VITEST_RUN = re.compile(r"^\s*RUN\s+v\d", re.M)


def recognize_vitest(text: str) -> str | None:
    # Three independent signals: RUN banner (fingerprint) + both summary lines.
    if not _VITEST_RUN.search(text):
        return None
    if not _VITEST_FILES.search(text) or not _VITEST_TESTS.search(text):
        return None
    keep = []
    in_block = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("FAIL"):
            in_block = True
            keep.append("")
            keep.append(line)
            continue
        if in_block:
            if s.startswith("⎯"):  # block separator ends the failure block
                in_block = False
                continue
            if _VITEST_CODE_FRAME.match(line) or s == "":
                continue  # numbered code frames / spacing: raw has them
            keep.append(line)
            continue
        if "×" in line:  # individual failing test names in the file listing
            keep.append(line)
        elif _VITEST_SUMMARY.match(line) and "Start at" not in line:
            keep.append(line)
    return "\n".join(keep) if keep else None


# mocha default (spec) reporter: tree of ✔/failures, then summary, then
# numbered failure detail blocks. Everything before the summary is the tree —
# redundant with the detail blocks — so we keep from the summary onward.
_MOCHA_PASSING = re.compile(r"^\s*\d+ passing\b", re.M)
_MOCHA_MARKS = re.compile(r"[✔✖]|^\s*\d+\) ", re.M)
_MOCHA_SUMMARY = re.compile(r"^\d+ (passing|pending|failing)\b")


def recognize_mocha(text: str) -> str | None:
    if not _MOCHA_PASSING.search(text) or not _MOCHA_MARKS.search(text):
        return None
    lines = text.splitlines()
    start = next(
        (i for i, l in enumerate(lines) if _MOCHA_SUMMARY.match(l.strip())), None
    )
    if start is None:
        return None
    keep = []
    kept_frame = True  # nothing to keep until a numbered block opens
    for line in lines[start:]:
        s = line.strip()
        if _MOCHA_SUMMARY.match(s):
            keep.append(line)
            continue
        if re.match(r"^\d+\)", s):  # numbered failure detail header
            kept_frame = False
            keep.append("")
            keep.append(line)
            continue
        if s.startswith("at "):
            # first frame usually points at the user's test; rest is noise
            if not kept_frame:
                keep.append(line)
                kept_frame = True
            continue
        if s == "":
            continue
        keep.append(line)
    return "\n".join(keep) if keep else None


# go test -v: logs appear under "=== RUN" BEFORE the "--- FAIL:" verdict, so
# buffer each test's lines and flush the buffer only when the test failed.
_GO_RUN = re.compile(r"^=== RUN\s+\S+", re.M)
_GO_RESULT = re.compile(r"^\s*--- (PASS|FAIL|SKIP): ", re.M)


def recognize_go(text: str) -> str | None:
    if not _GO_RUN.search(text) or not _GO_RESULT.search(text):
        return None
    keep = []
    buf = []
    for line in text.splitlines():
        if line.startswith(("=== RUN", "=== CONT", "=== PAUSE", "=== NAME")):
            buf = []
            continue
        m = re.match(r"^\s*--- (PASS|FAIL|SKIP): ", line)
        if m:
            if m.group(1) == "FAIL":
                keep.extend(buf)
                keep.append(line)
            buf = []
            continue
        if re.match(r"^(ok|FAIL)\s+\S+", line):  # package result lines
            keep.append(line)
            buf = []
            continue
        if re.match(r"^(PASS|FAIL)\s*$", line):  # bare verdict: redundant
            buf = []
            continue
        buf.append(line)
    return "\n".join(keep) if keep else None


# tsc --pretty (the default in most setups): each error carries an echo of the
# source line plus a squiggle underline — reconstructible from file:line, so
# only the error/note lines and the final count survive. The --pretty false
# format is already pure signal and is deliberately NOT claimed (no Found line).
_TSC_ERROR = re.compile(r"^\S.*:\d+:\d+ - error TS\d+:", re.M)
_TSC_FOUND = re.compile(r"^Found \d+ error", re.M)
_TSC_NOTE = re.compile(r"^\s+\S.*:\d+:\d+ - ")


def recognize_tsc(text: str) -> str | None:
    if not _TSC_ERROR.search(text) or not _TSC_FOUND.search(text):
        return None
    keep = [
        l for l in text.splitlines()
        if _TSC_ERROR.match(l) or _TSC_FOUND.match(l) or _TSC_NOTE.match(l)
    ]
    return "\n".join(keep) if keep else None


# npm install: summary line plus at least one independent second signal.
_NPM_SUMMARY = re.compile(r"^(added|removed|changed|up to date)\b.*\d+ package", re.M)
_NPM_SECOND = re.compile(r"^npm (warn|error|ERR!)|^\d+ vulnerabilit|^found \d+ vulnerabilit|looking for funding", re.M | re.I)
_NPM_KEEP = re.compile(r"^npm (warn|error|ERR!)|^\d+ vulnerabilit|^found \d+ vulnerabilit", re.I)


def recognize_npm(text: str) -> str | None:
    if not _NPM_SUMMARY.search(text) or not _NPM_SECOND.search(text):
        return None
    keep = [
        line for line in text.splitlines()
        if _NPM_KEEP.match(line) or _NPM_SUMMARY.match(line)
    ]
    return "\n".join(keep) if keep else None


# pip install: Collecting lines plus a completed-install signal.
_PIP_COLLECTING = re.compile(r"^Collecting \S", re.M)
_PIP_DONE = re.compile(r"^Successfully installed \S|^Installing collected packages:", re.M)
_PIP_KEEP = re.compile(r"^Successfully installed |^ERROR[: ]|^WARNING[: ]|^\S+ \S+ requires ")


def recognize_pip(text: str) -> str | None:
    if not _PIP_COLLECTING.search(text) or not _PIP_DONE.search(text):
        return None
    keep = [line for line in text.splitlines() if _PIP_KEEP.match(line)]
    return "\n".join(keep) if keep else None


# cargo test (libtest): "running N tests" walls of "test path ... ok", panic
# detail under "---- name stdout ----" blocks, then the failures list and the
# "test result:" summary. Two independent signals: the running header AND the
# test result line (a doc quoting one of them alone is never claimed).
_CARGO_RUNNING = re.compile(r"^running \d+ tests?$", re.M)
_CARGO_RESULT = re.compile(r"^test result: (ok|FAILED)\. \d+ passed; \d+ failed;", re.M)
_CARGO_BLOCK = re.compile(r"^---- \S+ (stdout|stderr) ----$")


def recognize_cargo(text: str) -> str | None:
    if not _CARGO_RUNNING.search(text) or not _CARGO_RESULT.search(text):
        return None
    keep = []
    in_block = False   # inside a ---- name stdout ---- panic block
    in_list = False    # inside the indented failures name list
    for line in text.splitlines():
        if _CARGO_BLOCK.match(line):
            in_block, in_list = True, False
            keep.append("")
            keep.append(line)
            continue
        if line.strip() == "failures:":
            in_block, in_list = False, True
            keep.append("")
            keep.append(line)
            continue
        if in_block:
            if line.strip():
                keep.append(line)
            continue
        if in_list:
            if line.startswith("    ") and line.strip():
                keep.append(line)
                continue
            in_list = False
        if (
            re.match(r"^test \S+ \.\.\. FAILED$", line)
            or _CARGO_RUNNING.match(line)
            or _CARGO_RESULT.match(line)
            or line.startswith("error: test failed")
            or line.startswith("warning")       # rustc warning headline
            or re.match(r"^\s*--> ", line)       # its file:line location
        ):
            keep.append(line)
    return "\n".join(keep) if keep else None


_ERRORISH = re.compile(r"\b(error|fail(ed|ure)?|exception|traceback|fatal|panic)\b", re.I)
_RESCUE_MAX = 20


def recognize_overflow(text: str) -> str | None:
    if len(text) <= TRUNCATE_AT:
        return None
    # Snap both boundaries to whole lines: a cut mid-line reads as corruption
    # (live-test finding). No newline nearby -> keep the raw char boundary.
    head = text[:_HEAD]
    nl = head.rfind("\n")
    if nl != -1:
        head = head[:nl + 1]
    tail = text[len(text) - _TAIL:]
    nl = tail.find("\n")
    if nl != -1:
        tail = tail[nl + 1:]
    middle = text[len(head):len(text) - len(tail)]
    elided = middle.count("\n")
    # Audit P3: the model can't ask for what it can't see — rescue error-like
    # lines from the cut so the elided middle at least signals its failures.
    hits = [l for l in middle.splitlines() if _ERRORISH.search(l)]
    rescue = ""
    if hits:
        shown = hits[:_RESCUE_MAX]
        rescue = "\n[sieve: error-like lines from the elided middle:]\n" + "\n".join(shown)
        if len(hits) > _RESCUE_MAX:
            rescue += f"\n[sieve: +{len(hits) - _RESCUE_MAX} more error-like lines — see raw]"
    marker = (
        f"\n\n[sieve: {elided} middle lines elided — "
        f"full output in the raw file named in the footer]{rescue}\n\n"
    )
    return head + marker + tail


RECOGNIZERS: list[tuple[str, callable]] = [
    ("pytest", recognize_pytest),
    ("jest", recognize_jest),
    ("vitest", recognize_vitest),
    ("mocha", recognize_mocha),
    ("go", recognize_go),
    ("cargo", recognize_cargo),
    ("tsc", recognize_tsc),
    ("npm", recognize_npm),
    ("pip", recognize_pip),
    ("overflow", recognize_overflow),
]
