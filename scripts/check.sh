#!/usr/bin/env bash
set -eu
cd "$(git rev-parse --show-toplevel)"
words=$(wc -w < docs/ARCHITECTURE.md)
[ "$words" -lt 250 ] || { echo "ARCHITECTURE.md has $words words (limit 249)" >&2; exit 1; }
bad=$(grep -E '^- \[' docs/TASKS.md | grep -vE 'files:.*verify:' || true)
[ -z "$bad" ] || { echo "tasks missing files: or verify:" >&2; echo "$bad" >&2; exit 1; }
# an id names one task, across TASKS.md and TASKS-DONE.md (which may be missing)
bad=$(LC_ALL=C sed -n 's/^- \[.\] \(T[0-9]*\):.*/\1/p' docs/TASKS.md docs/TASKS-DONE.md 2>/dev/null | sort | uniq -d)
[ -z "$bad" ] || { echo "task ids used twice in docs/TASKS.md and docs/TASKS-DONE.md:" >&2; echo "$bad" >&2; exit 1; }
# open tasks: wt-done.sh takes the command from plain backticks and reads only its exit code
open=$(grep '^- \[ \]' docs/TASKS.md || true)
[ -n "$open" ] || exit 0
bad=$(echo "$open" | grep -vE '^- \[ \] T[0-9]+: .+ \| files: *[^ |][^|]* \| verify: `[^`]*[^`\]` -> *[^ ]' || true)
[ -z "$bad" ] || { echo 'open tasks not in the form "- [ ] T<n>: <text> | files: <list> | verify: `<command>` -> <result>":' >&2; echo "$bad" >&2; exit 1; }
bad=$(echo "$open" | grep -E ' -> *`?[0-9]+`? *$' || true)
[ -z "$bad" ] || { echo 'wt-done.sh reads only the exit code, so the command must fail by itself (`! grep -q x file`, not `grep -c x file` -> 0):' >&2; echo "$bad" >&2; exit 1; }
