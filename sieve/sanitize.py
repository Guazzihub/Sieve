"""Layer 1: lossless cleanup. Safe to apply to ANY output, recognized or not."""
import re

_ANSI = re.compile(
    r"\x1b\[[0-9;?]*[ -/]*[@-~]"          # CSI: colors, cursor movement
    r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"  # OSC: window titles, hyperlinks
    r"|\x1b[@-Z\\^_]"                       # other single-char escapes
)


def sanitize(text: str) -> str:
    text = _ANSI.sub("", text)
    lines = []
    for line in text.split("\n"):
        # A single trailing \r is a CRLF line ending, not a rewrite: drop it
        # before rewrite handling so "abc\r\n" keeps "abc".
        line = line.removesuffix("\r")
        if "\r" in line:
            # \r rewrites the line in a terminal; only the last segment is visible.
            line = line.rsplit("\r", 1)[-1]
        lines.append(line.rstrip())
    out = "\n".join(lines)
    out = re.sub(r"\n{4,}", "\n\n", out)  # 3+ blank lines -> 1
    return out


def collapse_repeats(text: str, min_run: int = 5) -> str:
    """Layer 1.5: collapse runs of consecutive identical lines to one line
    plus an exact-count marker. Semantically lossless: only consecutive,
    never blank lines, and only when the marker is smaller than what it
    replaces (the output can never grow)."""
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        j = i + 1
        while j < len(lines) and lines[j] == line:
            j += 1
        extra = j - i - 1  # repeats beyond the first occurrence
        marker = f"[sieve: previous line repeated {extra} more times]"
        if (j - i) >= min_run and line.strip() and extra * (len(line) + 1) > len(marker):
            out.append(line)
            out.append(marker)
        else:
            out.extend(lines[i:j])
        i = j
    return "\n".join(out)


_SGR = re.compile(r"\x1b\[[0-9;]*m")


def strip_sgr(text: str) -> str:
    """Remove ONLY SGR color/style sequences — provably presentation-only.

    Used below the raw-save threshold, where no raw file backs the change:
    everything except pure color must stay byte-identical there (OSC
    hyperlinks, \r states, trailing spaces, blank runs all survive).
    """
    return _SGR.sub("", text)
