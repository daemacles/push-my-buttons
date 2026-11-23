# Planning loop and issue tracking: draft for discussion

**Status:** proposal, nothing built. Covers PLAN-1 to PLAN-5 of `SPEC-local-worker.md`. Written 2026-11-22 after the supervisor (deliverable 5) existed, so it says how the two would join.

## What exists to build on

- The supervisor takes a task file (goal, allowed paths, acceptance commands, optional test files) and returns an outcome file. It records every attempt and never merges.
- `bin/lw --project DIR init` is the one-step project setup of PLAN-5 in its smallest form: it writes `.lw/project.toml` and records the regression baseline of the current commit.

## Proposed files per project (PLAN-1)

| File | Content | Who writes it |
| --- | --- | --- |
| `SPEC.md` | Requirements with stable IDs | Jim and the orchestrator; Jim approves |
| `MILESTONES.md` | Ordered milestones, each with exit criteria as commands or observable facts | Orchestrator proposes; Jim approves |
| `DECISIONS.md` | One dated entry per design decision: context, choice, alternatives | Orchestrator; Jim for anything in ROLE-3 |
| `.lw/tasks/` | Task files of the current milestone only | Orchestrator |

## The loop (PLAN-2, PLAN-3)

1. **Decompose** the current milestone into tasks. Each task names the requirement IDs it serves. The orchestrator writes each task's acceptance tests before any worker starts. A dependency is added in the milestone that first uses it, by the orchestrator, in a commit made before the tasks start.
2. **Trace check**, done by a small deterministic script: every requirement ID in the milestone appears in at least one task and one test file. A gap stops the loop.
3. **Run** the tasks that have no unfinished dependency through the supervisor.
4. **Review** each passed task against its goal. One in five gets a close reading. Merge passing, reviewed work into an integration branch, never `main`.
5. **Triage** anything unexpected: a defect becomes a new task; a gap or conflict in the spec becomes a proposed amendment in `DECISIONS.md`. An amendment that changes scope waits for Jim.
6. **Milestone exit:** run the exit criteria on the integration branch, write a short report, ask Jim to approve the merge to `main` (SAFE-7).

## Issue tracking (PLAN-4)

Kata v0.23.0 is installed. What I saw from its help text, without creating anything:

- It has what the loop needs: `create` with an idempotency key, parent and related links, `ready` and `next` for work with no open blockers, `claim`, and `close` that demands evidence such as a test command or commit.
- Its database is in `~/.kata` by default, outside the write paths of SAFE-1. `KATA_HOME` moves it. SAFE-3 already allows the tracker's directory as an added write path for the supervisor and the tracker.
- Projects are bound by a `.kata.toml` file found from the working directory.

Evaluation I would run before adopting it:

1. Bind a throwaway project, with `KATA_HOME` under `/mnt/win_f/llms` or with your consent to use `~/.kata`.
2. Mirror the ten sample tasks as issues with two dependencies between them. Check that `kata ready` orders them correctly and that a blocked issue stays hidden.
3. Have the supervisor claim an issue at start and close it with the acceptance command as evidence on pass, or label it `needs-review` with the failed check on hand-off.
4. Kill the supervisor mid-task and check that the state can be recovered.
5. Decide: Kata as the source of task state with task files generated from issues, or task files in git as the source with Kata as a view. Plain files in git stay the fallback.

## Open questions for Jim

- Is `~/.kata` acceptable as a write path for the supervisor, or should the database move?
- Should task files stay in git even if Kata holds the state? I lean yes: CHK-1 wants the task fixed in writing, and a file with a recorded hash does that without depending on the tracker.
- Integration branch per milestone, or one long-lived `integration` branch?
