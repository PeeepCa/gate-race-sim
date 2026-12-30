# Program

The loop an agent runs unattended. On anything ambiguous, stop and ask.

You are the orchestrator: hand each step to its agent in `.claude/agents/`. Only you talk to the human: an agent returns its questions to you.

Before the loop:

- New input goes through the triage skill. Collect every open question. The researcher answers what the code or the web can answer; ask the human the rest in one message, each question with a proposed answer, and wait. With no questions, go on.
- The spec-writer skill writes the spec and the architect (plan-tasks skill) fills docs/TASKS.md, without a stop in between. If the architect returns questions instead of a plan, ask them in one message too.
- Show the spec, the tasks, the decisions and the assumptions together and ask for one approval. Once the human gives it, add the line `Approved: T<n> to T<m> (<date>)` to docs/TASKS.md on main and commit. The loop builds only tasks that such a line covers; if none does, ask first.

The loop:

1. On a clean main, read docs/ARCHITECTURE.md and docs/TASKS.md. Pick the first approved, unticked task whose `files:` overlap no task in flight.
2. State the plan (2-3 bullets, files affected) and your assumptions. Unattended: put them in the commit message.
3. `bash scripts/wt-new.sh T<n>`. The tester commits the failing test, if the task needs one. As the implementer, work only inside `../wt/<repo>/T<n>` (`<repo>` is the name of the checkout's folder); commit when the task's verify command passes. The qa agent then uses the app through CLAUDE.md's `Run:` command; failures go back to the implementer. The documenter then updates the docs in `files:`.
4. As the reviewer, read `git diff main...task/T<n>`. On reject, fix and re-review, at most 3 rounds; then `bash scripts/wt-drop.sh T<n>` and stop the loop.
5. `bash scripts/wt-done.sh T<n>` runs verify and the `Test:` command, merges and removes the worktree. It refuses off main, with uncommitted files in the worktree, or with a changed file not in `files:`. If the task truly needs that file, add it to `files:` on main, commit, and run wt-done.sh again. If a command fails, fix it in the worktree or drop it.
6. wt-done.sh has already ticked the task and moved it to docs/TASKS-DONE.md in the same merge. A task done without a worktree (a deploy) is still ticked by hand on main. Repeat from 1.

Every wt-done and wt-drop appends `epoch<TAB>id<TAB>pass|fail|drop` to `attempts.tsv` (gitignored). Read it before retrying a task.

Proposed task lines from qa or the reviewer, and failures that are not this task's, become new tasks on main through triage. They wait for the next approval: list them in the final report, do not build them in this loop.

Models: implementer, tester, documenter and qa run on sonnet (`model:` in their files). Architect, researcher, reviewer and deployer are pinned to `model: opus`, because the plan sets the cost of everything after it and a weak review or deploy is the costliest mistake.

A deploy task goes to the deployer, on main, only after a human go-ahead of its own. The approval of the plan is not one. When the earlier tasks are merged, show the human the exact command and ask; then give the deployer that command and the answer, word for word.

Stop when no approved task remains, or after 3 drops in a row, and report `attempts.tsv`.

Never edit verify commands or their tests unless the task says so.

## Running in a Claude project thread

- Start each role with the Agent tool, `subagent_type` set to the agent's name. Give it the task id, the worktree path and the task line.
- Agents cannot start agents; you start every one of them.
- Run the loop on a local main. Push only to the thread's branch (`git push -u origin main:<thread branch>`), never to origin main, after every wt-done.sh, because the container can disappear; open one PR for the batch at the end. The PR merge is the second human gate.
- Post the plan and wait for the approval before the loop; post the PR link after it.
