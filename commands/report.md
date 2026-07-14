---
description: Show how many tokens Sieve has saved, from its local stats
allowed-tools: Bash
---

Run this command and present its output to the user as one short paragraph.
Keep the "(est.)" label intact: the numbers are estimates (chars/4), not
billed tokens.

```
python "${CLAUDE_PLUGIN_ROOT}/sieve/report.py" "${CLAUDE_PLUGIN_DATA}"
```

If `python` is not found, try `python3`. If the `${...}` variables above
appear unexpanded, take the report.py path and the data directory from the
`[sieve]` session banner instead.
