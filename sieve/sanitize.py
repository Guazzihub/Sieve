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
