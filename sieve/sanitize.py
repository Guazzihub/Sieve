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
        # \r rewrites the line in a terminal; only the last segment is visible.
        # rstrip first so CRLF endings don't count as a rewrite.
        line = line.rstrip()
        if "\r" in line:
            line = line.rsplit("\r", 1)[-1].rstrip()
        lines.append(line)
    out = "\n".join(lines)
    out = re.sub(r"\n{4,}", "\n\n", out)  # 3+ blank lines -> 1
    return out
