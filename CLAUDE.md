# Agent Directives

- Read docs/ARCHITECTURE.md and docs/TASKS.md before any change. Work on one task at a time, in order.
- For any non-trivial change, state the plan in 2-3 bullets with files affected. Wait for approval if anything is ambiguous.
- State assumptions and tradeoffs before coding. Do not hide confusion.
- Surgical edits only. Never rewrite working code, adjacent lines, or existing comments.
- Implement the absolute minimum code to satisfy the current task.
- No speculative abstractions or defensive helper functions.
- Always create or run a failing test before applying a bug fix. Never guess fixes.
- A task is done only when its verify command passes and `wt-done.sh` has merged it; the script ticks it.
- To work through the task list, follow docs/PROGRAM.md. It starts the agents in .claude/agents/; this file asks you to use them.

## Commands
- Run: `uv run gate-race --track easy`
- Test: `uv run --extra dev pytest -q`

## Project Constraints
- Python 3.10+, managed with `uv`; Linux, macOS, Windows.
- No competition names, assets or tracks; no pilot, detector or model.
- NED world, forward-right-down body, m, rad, s.
- Git 2.5+ (worktrees).
- Task IDs are `T<n>`; branches are `task/T<n>`; worktrees live in `../wt/<repo>/`.
- Task lines read `- [ ] T<n>: <task> | files: <paths> | verify: `<cmd>` -> <expected>`; `wt-done.sh` finds them by `T<n>:`.
- Git `user.name` and `user.email` must be set (`wt-done.sh` makes a merge commit).
- Tasks whose `files:` lists overlap never run in parallel.
- docs/TASKS.md is edited only on main.
- Implementers never edit verify commands or their tests unless the task says so.
