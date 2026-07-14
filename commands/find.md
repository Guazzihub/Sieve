---
description: Search Sieve's saved raw outputs for a pattern, recovering filtered details without re-running commands
argument-hint: <regex>
allowed-tools: Bash
---

Search the saved raw outputs for the user's pattern and summarize what you
find, citing file and line numbers from the output:

```
python "${CLAUDE_PLUGIN_ROOT}/sieve/find.py" "$ARGUMENTS" --data "${CLAUDE_PLUGIN_DATA}"
```

The search is a case-insensitive regex over the newest raw files, and its
output is capped at 80 lines. To see more of a specific raw file, Read the
path printed in the results.

If `python` is not found, try `python3`. If the `${...}` variables appear
unexpanded, use the paths from the `[sieve]` session banner instead.
