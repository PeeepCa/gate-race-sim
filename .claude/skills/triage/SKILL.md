---
name: triage
description: Sort incoming work (idea, bug, incident, question) and route it. Use first for any new request, bug report, alert or incident.
---

# Triage

1. Classify the input as one of: idea, bug, incident, question.
2. Look for duplicates in docs/TASKS.md, docs/TASKS-DONE.md, specs/ and docs/DECISIONS.md. If one exists, point to it and stop.
3. Route it:
   - idea: the spec-writer skill.
   - bug: the bugfix-repro skill (a failing test first).
   - incident (an alert, error or outage from a running system): a bug marked urgent, with the log or alert attached.
   - question: the researcher agent.
4. Report the class, the duplicate check and the route in one short message and go on. The one approval comes after the plan (docs/PROGRAM.md).
