# Architecture

## Directory layout
```
CLAUDE.md              agent rules + constraints
docs/ARCHITECTURE.md   system picture (<250 words)
docs/TASKS.md          atomic tasks with files + verify
docs/PROGRAM.md        loop an agent runs unattended
.claude/agents/        agent roles
.claude/skills/        spec-writer, plan-tasks, bugfix-repro
scripts/check.sh       template self-check
scripts/wt-*.sh        task worktree: new, done (verify+merge), drop
scripts/test-wt.sh     offline script tests
scripts/new-product.sh create a product repo from the template
scripts/sync-template.sh  pull template updates into a product
.factory/TEMPLATE      marker; new-project deletes it in products
```

## Core components
- Rules (CLAUDE.md): directives for every agent.
- Task list: the source of truth.
- Agents: narrow roles; several read-only.
- Skills: repeatable procedures.
- Worktree scripts: one task = one worktree = one branch `task/<id>`.

## Data flow
idea -> triage -> researcher -> spec-writer -> plan-tasks (approved) -> wt-new -> tester
-> implementer -> qa -> documenter -> verify -> reviewer -> wt-done -> main -> deployer

## Constraints
- Bash and git only; no other dependencies.
- Git 2.5+ (worktrees).
- Task IDs are `T<n>`; branches are `task/T<n>`; worktrees live in `../wt/`.
- Task lines read `- [ ] T<n>: <task> | files: <paths> | verify: `<cmd>` -> <expected>`; `wt-done.sh` finds them by `T<n>:`.
- Git `user.name` and `user.email` must be set (`wt-done.sh` makes a merge commit).
- Tasks whose `files:` lists overlap never run in parallel.
- docs/TASKS.md is edited only on main.
- Implementers never edit verify commands or their tests unless the task says so.
- Project-specific constraints are added per project, never in the template.
