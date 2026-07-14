"""sieve PostToolUse hook. stdin: hook JSON. stdout: updatedToolOutput JSON, or nothing.

Failure contract (spec section 8): ANY error -> print nothing, exit 0.
Claude Code then uses the original output. The worst case is "saved nothing",
never "broke the session".
"""
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

THRESHOLD = 1500  # below this, distilling isn't worth a footer

# The harness truncates inline tool output at this many chars (verified in the
# v2.1.206 binary and live: raw arrives at exactly 30,000), persists the full
# output itself and shows the model a short preview. Our emission is discarded
# there, so filtering would only log savings that never reached the context.
HARNESS_CEILING = 30000


def extract_output(data):
    """Locate the Bash output text inside tool_response.

    Shapes verified against sieve/tests/fixtures/payload_bash.json (Task 1):
    tool_response is a dict with stdout/stderr/interrupted/isImage/noOutputExpected.
    The string and list-of-blocks branches are kept for forward compatibility
    with other plausible payload shapes; unknown shape -> None -> stay silent
    (recognize-or-pass).
    """
    tr = data.get("tool_response")
    if isinstance(tr, str):
        return tr
    if isinstance(tr, dict):
        out, err = tr.get("stdout") or "", tr.get("stderr") or ""
        if out and err:
            # The payload delivers the streams as separate fields, so their
            # original interleaving is already gone before we ever run; the
            # separator at least preserves which stream each part came from.
            return out + "\n--- stderr ---\n" + err
        if out or err:
            return out or err
        if isinstance(tr.get("output"), str):
            return tr["output"]
        return None
    if isinstance(tr, list):
        texts = [
            b.get("text", "") for b in tr
            if isinstance(b, dict) and b.get("type") == "text"
        ]
        return "\n".join(texts) if texts else None
    return None


def emit(text, tool_response):
    """The replacement must match the Bash tool's output schema (an object
    with stdout/stderr/interrupted) or Claude Code rejects it and keeps the
    original (verified against the v2.1.206 binary: updatedToolOutput is
    safeParse'd against the tool's outputSchema before replacing). Mirror the
    original response, putting the filtered text where the content came from.
    """
    updated = dict(tool_response) if isinstance(tool_response, dict) else {}
    if updated.get("stderr") and not updated.get("stdout"):
        updated["stdout"], updated["stderr"] = "", text
    else:
        updated["stdout"], updated["stderr"] = text, ""
    updated.setdefault("interrupted", False)
    json.dump(
        {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": updated}},
        sys.stdout,
    )


def data_dir(argv, cwd):
    """Where raw/ and stats.jsonl live.

    As a plugin, hooks.json passes --data "${CLAUDE_PLUGIN_DATA}" so nothing
    is written inside the user's project. Without it (dev / manual install),
    fall back to <cwd>/.sieve. An unexpanded "${...}" value means the harness
    didn't substitute the variable — treat it as absent.
    """
    if "--data" in argv:
        try:
            d = argv[argv.index("--data") + 1]
        except IndexError:
            d = ""
        if d and "${" not in d:
            return d
    return os.path.join(cwd, ".sieve")


RAW_KEEP = 200  # newest raw files kept; bounds disk use and secret retention


def save_raw(d, raw):
    rawdir = os.path.join(d, "raw")
    os.makedirs(rawdir, exist_ok=True)
    digest = hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:8]
    path = os.path.join(rawdir, f"{time.strftime('%Y%m%d-%H%M%S')}-{digest}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(raw)
    try:
        # Names are timestamp-prefixed, so lexicographic order = age order.
        stale = sorted(os.listdir(rawdir))[:-RAW_KEEP]
        for name in stale:
            os.remove(os.path.join(rawdir, name))
    except OSError:
        pass  # retention is best-effort; never risk the emission over it
    return path


def log_stats(d, cwd, recognizer, chars_in, chars_out):
    try:
        os.makedirs(d, exist_ok=True)
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "cwd": cwd,
            "recognizer": recognizer,
            "chars_in": chars_in,
            "chars_out": chars_out,
        }
        with open(os.path.join(d, "stats.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except Exception:
        pass  # stats are nice-to-have; never block the emission over them


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    from sanitize import sanitize, collapse_repeats, strip_sgr
    from recognizers import RECOGNIZERS

    data = json.load(sys.stdin)
    if data.get("tool_name") != "Bash":
        return
    tr = data.get("tool_response")
    if isinstance(tr, dict):
        if tr.get("isImage"):
            return  # stdout is image data: filtering would corrupt it
        if (
            tr.get("persistedOutputPath") or tr.get("rawOutputPath")
            or len(tr.get("stdout") or "") >= HARNESS_CEILING
            or len(tr.get("stderr") or "") >= HARNESS_CEILING
        ):
            return  # harness already truncated/persisted: emission is discarded
    raw = extract_output(data)
    if not raw:
        return

    if len(raw) < THRESHOLD:
        # No raw file is saved down here, so nothing irreversible is allowed:
        # only SGR color codes (provably presentation-only) may be removed.
        safe = strip_sgr(raw)
        if safe != raw:
            emit(safe, tr)
        return

    clean = collapse_repeats(sanitize(raw))

    name = "sanitize"
    out = clean
    for rec_name, fn in RECOGNIZERS:
        summary = fn(clean)
        if summary is not None:
            name, out = rec_name, summary
            break

    # Safety net first: no saved raw -> no cut. save_raw raising lands in the
    # top-level except, we emit nothing, the original passes untouched.
    cwd = data.get("cwd") or os.getcwd()
    d = data_dir(sys.argv, cwd)
    raw_path = save_raw(d, raw)

    # Two passes so the declared saving discounts the footer's own cost and
    # matches what /sieve:report will sum (live test caught the ~10% gap).
    footer = f"\n---\n[sieve:{name}] ~0 tokens saved (est.) | raw: {raw_path}"
    saved_tokens = max(0, len(raw) - len(out) - len(footer)) // 4
    footer = f"\n---\n[sieve:{name}] ~{saved_tokens} tokens saved (est.) | raw: {raw_path}"
    final = out + footer

    if len(final) >= len(raw):
        # Worst case must be "saved nothing", never "made it bigger":
        # stay silent, let the original pass, drop the unused raw file.
        try:
            os.remove(raw_path)
        except OSError:
            pass
        return

    emit(final, tr)

    # Stats and cache only AFTER the emission is on stdout: neither may ever
    # record a filtering that did not actually reach Claude Code.
    log_stats(d, cwd, name, len(raw), len(final))

    # Cache write (trust rules live in cachelib): only distilled TEST results,
    # only allowlisted commands, only inside git repos. Never blocks emission.
    if name in ("pytest", "jest", "vitest", "mocha", "go", "cargo"):
        try:
            import cachelib
            command = (data.get("tool_input") or {}).get("command") or ""
            if command and "SIEVE_NOCACHE" not in command and cachelib.CACHEABLE.search(command):
                cachelib.store(d, cachelib.cache_key(command, cwd), command, final)
        except Exception:
            pass


def log_error():
    """Best-effort local diagnostics (audit P8): silent failures are safe but
    invisible; this leaves a capped trace so `errors.log` reveals an inert
    plugin. Never touches stdout, never raises."""
    try:
        import traceback
        d = data_dir(sys.argv, os.getcwd())
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "errors.log")
        if os.path.exists(p) and os.path.getsize(p) > 65536:
            return  # capped: stop growing, keep the earliest evidence
        with open(p, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%dT%H:%M:%S\n") + traceback.format_exc() + "\n")
    except Exception:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_error()
    sys.exit(0)
