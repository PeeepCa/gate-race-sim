---
name: plan-tasks
description: Turn a spec into atomic tasks in docs/TASKS.md with files and verify commands. Use after a spec in specs/ is written.
---

# Plan Tasks

Append tasks to `docs/TASKS.md` on main, one line each:

```
- [ ] T<n>: <atomic task> | files: <every file it touches> | verify: `<exact command>` -> <expected result>
```

- First have the architect grill the plan against the code; decisions go in docs/DECISIONS.md, terms in docs/GLOSSARY.md.
- A new id is one higher than the highest in docs/TASKS.md and docs/TASKS-DONE.md; ids are never reused.
- Each task fits one focused change. Skeleton and test harness come first.
- A task without a pass/fail verify command is not a task; rewrite it.
- `wt-done.sh` reads only the exit code, so join checks with `&&` (a `;` hides a failure) and never expect a bare number.
- Mark tasks with disjoint `files:` lists as parallel-safe; tasks sharing any file run in sequence.
- Run `bash scripts/check.sh` to confirm every task has `files:` and `verify:`.
- The main thread then shows spec and plan together and asks for the one approval. No implementation before it.
