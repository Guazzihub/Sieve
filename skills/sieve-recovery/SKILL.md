---
name: sieve-recovery
description: Use when a "[sieve:...]" footer or "[sieve: N middle lines elided]" marker appears in a Bash output and the filtered view lacks a detail you need — recover it from the saved raw file instead of re-running the command.
---

# Recovering full output filtered by sieve

Sieve replaces noisy Bash output with a distilled view. **The complete original
always exists on disk** — recovering it is cheaper than re-running the command,
and re-running may not even reproduce the same output.

## Where the data is

The session banner injected by sieve (look for a line starting with `[sieve]`)
names the raw directory and the exact `find.py` path for this installation.
Every filtered output's footer also names its own raw file:

```
[sieve:pytest] ~4,300 tokens saved (est.) | raw: <absolute path>
```

## How to recover, in order of cost

1. **Search across recent raws** (cheapest — a few lines back, not the flood):

   ```
   python "<plugin>/sieve/find.py" "<regex>"
   ```

   Case-insensitive regex, newest raws first, output capped at 80 lines.

2. **Read the one raw file** named in the footer when you need a whole section
   (e.g. a full stack trace or captured stdout beyond the kept snippet).

3. **Re-run the command** only if the raw no longer exists — raws rotate
   (newest 200 kept) and the user may delete them.

## Rules

- An elision marker (`[sieve: N middle lines elided ...]`) means the middle of
  a very large output was cut from context — it is NOT evidence that nothing
  relevant was there. If the answer should be in that output and isn't, check
  the raw before concluding anything.
- Never assume a missing detail means it didn't happen. Check the raw first.
