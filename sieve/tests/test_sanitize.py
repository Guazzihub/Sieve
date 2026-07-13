import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sanitize import sanitize


def test_strips_ansi_colors():
    assert sanitize("\x1b[31mERROR\x1b[0m: bad") == "ERROR: bad"


def test_strips_osc_sequences():
    assert sanitize("\x1b]0;window title\x07real content") == "real content"


def test_carriage_return_keeps_last_segment():
    # progress bar rewriting itself: terminal only shows the last segment
    line = "Progress:  10%\rProgress:  55%\rProgress: 100% done"
    assert sanitize(line) == "Progress: 100% done"


def test_crlf_line_endings_survive():
    assert sanitize("line one\r\nline two\r\n") == "line one\nline two\n"


def test_trailing_whitespace_stripped():
    assert sanitize("keep this   \nand this\t\n") == "keep this\nand this\n"


def test_blank_lines_collapsed():
    assert sanitize("a\n\n\n\n\nb") == "a\n\nb"


def test_two_blank_lines_untouched():
    assert sanitize("a\n\n\nb") == "a\n\n\nb"


def test_no_information_lost_on_plain_text():
    plain = "def foo():\n    return 1\n\nclass Bar:\n    pass\n"
    assert sanitize(plain) == plain


def test_rewrite_ending_blank_yields_blank_line():
    # spinner rewrote the line to whitespace: stale text must NOT survive
    assert sanitize("abc\r   \ndef") == "\ndef"


def test_trailing_lone_cr_treated_as_crlf():
    assert sanitize("abc\r") == "abc"
