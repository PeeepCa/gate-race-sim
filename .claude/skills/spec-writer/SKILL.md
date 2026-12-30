---
name: spec-writer
description: Turn a rough idea into a testable spec in specs/<slug>.md. Use when the user brings a new idea or feature before any planning.
---

# Spec Writer

Write `specs/<slug>.md` with these sections, nothing more:

- **Goal**: one sentence.
- **Constraints**: dependencies, language, hardware or runtime limits. If any are missing, do not guess: before writing the spec, ask for them in one message together with every other open question, and wait.
- **Acceptance**: a list of checks, each an exact command with an expected result. A check that cannot pass or fail is not a check.
- **Out of scope**: what this spec deliberately does not cover.

The spec needs no approval of its own: go on with the plan-tasks skill, and the human approves spec and plan together. Stop here only if just a spec was asked for.
