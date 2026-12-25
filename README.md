# claude-factory-template

A starting point for building software with Claude Code in a repeatable loop. Work is cut into small tasks, each task has a command that passes or fails, each task is built in its own git worktree, and a task only reaches `main` when its command passes.

It is plain files and bash. There is no framework and nothing to install beyond git and Claude Code.

## What you get

- **Rules** (`CLAUDE.md`): plan before non-trivial changes, state assumptions, surgical edits, minimum code, failing test before any bug fix.
- **Task list** (`docs/TASKS.md`): atomic tasks, each with the files it touches and a verify command.
- **Worktree scripts** (`scripts/`): one task = one worktree = one branch, merged only if verify passes.
- **Agents** (`.claude/agents/`): researcher, architect, tester, implementer, qa, documenter, reviewer and deployer. The researcher, qa, reviewer and deployer cannot edit.
- **Skills** (`.claude/skills/`): `triage`, `spec-writer`, `plan-tasks`, `bugfix-repro`.
- **Decisions and terms** (`docs/DECISIONS.md`, `docs/GLOSSARY.md`): the architect logs each decision and project term.
- **Driver** (`docs/PROGRAM.md`): the loop an agent follows to work through the task list unattended.
- **Attempt log** (`attempts.tsv`, gitignored): every pass, fail and drop.

## Requirements

- bash and git 2.5 or newer
- git `user.name` and `user.email` set (`wt-done.sh` makes a merge commit)
- Claude Code
- `gh` (GitHub CLI), only for `scripts/new-product.sh`

## How to use

### 1. Start a project

The quickest way: in a Claude thread, describe the product and use the `new-project` skill. It runs `bash scripts/new-product.sh <name>`, which creates the private repo `PeeepCa/<name>` from this template (or an empty repo plus a copy of the template files, if generating is refused), clones it, and can be rerun after the repo is attached to the thread. The skill then writes the three anchor files and deletes `.factory/TEMPLATE`. That marker means "still the template, not scaffolded yet".

By hand: on GitHub press **Use this template**, then clone your new repo. The template must be marked as a template repository in its settings for that button to appear.

`docs/ARCHITECTURE.md` and `docs/TASKS.md` describe the template itself. Replace them with your project's:

- `docs/ARCHITECTURE.md`: layout, components, data flow, constraints. Keep it under 250 words (`bash scripts/check.sh` enforces this).
- `docs/TASKS.md`: your tasks, in the format below.
- `CLAUDE.md`: keep the directives. Under **Project Constraints** keep the template's process lines and add yours. The constraints in `CLAUDE.md` and `docs/ARCHITECTURE.md` must stay identical.

For an existing codebase, copy `scripts/`, `.claude/` and `docs/PROGRAM.md` into it, add `attempts.tsv` to its `.gitignore`, and derive the three anchor files from the code.

### 2. Write a spec, then a plan

Ask Claude to use the `spec-writer` skill on your idea. It writes `specs/<slug>.md` with a goal, constraints, acceptance checks (each an exact command) and what is out of scope. Approve it.

Then use `plan-tasks`. It appends tasks to `docs/TASKS.md`, one line each:

```
- [ ] T3: <atomic task> | files: <every file it touches> | verify: `<exact command>` -> <expected result>
```

Rules for tasks: a task without a pass/fail command is not a task; the skeleton and test harness come first; tasks whose `files:` lists overlap run in sequence, disjoint ones may run in parallel.

### 3. Run the loop

Tell Claude: **"Follow docs/PROGRAM.md."** It picks the next unticked task, plans, builds it in a worktree, has the reviewer check the diff, merges through verify, ticks the task and repeats. It stops when nothing is left or after 3 drops in a row, and reports `attempts.tsv`.

### 4. Or run the steps yourself

Run these from the main checkout, on `main`, with a clean working tree:

```
bash scripts/wt-new.sh T3     # creates ../wt/T3 on branch task/T3
# ...work inside ../wt/T3 and commit when the task's verify command passes...
bash scripts/wt-done.sh T3    # runs verify in the worktree, merges only on pass, removes the worktree
bash scripts/wt-drop.sh T3    # or: throw the attempt away (worktree and branch, unmerged)
```

After `wt-done.sh` or `wt-drop.sh` the worktree directory is gone. If your shell was inside it, `cd` back to the main checkout before the next command.

Then tick the task (`- [x]`) in `docs/TASKS.md` on `main` and commit. Only `main` edits that file, so parallel branches never conflict on it.

Fixing a bug: use the `bugfix-repro` skill. It requires a failing test first, then the smallest fix.

### 5. Keep products up to date with the template

A repo made from a template has no link back to it. `bash scripts/sync-template.sh` (on a clean `main` of a product) fetches the template and copies its `scripts/`, `.claude/` and `docs/PROGRAM.md` onto a branch `template-sync/<sha>`, or prints `up to date`. Local edits to those files are overwritten and files removed from the template stay, so review the branch before merging.

`.github/workflows/template-sync.yml` does this every Monday and opens a PR. It skips the template repo and products that still have `.factory/TEMPLATE`. Enable **Settings → Actions → General → Allow GitHub Actions to create and approve pull requests** in each product repo.

## Layout

```
CLAUDE.md              agent rules + constraints
docs/ARCHITECTURE.md   system picture (<250 words)
docs/TASKS.md          atomic tasks, each with files + verify command
docs/PROGRAM.md        loop an agent runs unattended
docs/DECISIONS.md      architecture decision log
docs/GLOSSARY.md       project terms
.claude/agents/        researcher, architect, tester, implementer, qa, documenter, reviewer, deployer
.claude/skills/        triage, spec-writer, plan-tasks, bugfix-repro
scripts/check.sh       template self-check
scripts/wt-new.sh      create worktree + branch for a task
scripts/wt-done.sh     verify, merge, remove worktree
scripts/wt-drop.sh     discard a failed task worktree
scripts/test-wt.sh     offline tests for the scripts
scripts/new-product.sh create a product repo from the template
scripts/sync-template.sh  pull template updates into a product
.factory/TEMPLATE      marker: still the template; new-project deletes it
.github/workflows/     template-sync: weekly sync PR in products
```

## Checking the template itself

```
bash scripts/check.sh                       # architecture under 250 words, every task has files: and verify:
bash scripts/test-wt.sh new|done|drop|log|product|sync   # scripts, in throwaway repos
```

## Limits

- Verify commands must run where the agent runs. Hardware-in-the-loop checks (a board on a bench, a drone) need their own gate, such as a simulator or a manual task marked as such.
- `wt-done.sh` finds a task by the line starting `- [ ] T<n>:` in `docs/TASKS.md`. Other task formats need that line added.
- No time budget per task yet.
- The attempt log is local to each checkout; it is not committed.

## Background

The rules and the loop borrow from Andrej Karpathy's coding-agent guidelines ([andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills)) and from the program.md and keep-only-what-passes loop in [autoresearch](https://github.com/karpathy/autoresearch).
