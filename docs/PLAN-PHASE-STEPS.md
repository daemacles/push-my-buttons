# PLAN-1 to PLAN-5: the steps

**Status:** approved by Jim on 2026-11-27, with his addition of `README.md`. Every step is built, as of 2026-11-27. What is left is the proof on real work, `test-projects/turtle-2`. It replaces `docs/PLANNING-LOOP-DRAFT.md` as the plan; that draft's evaluation of Kata is taken over in step 4a.

**Order**, set by Jim: PLAN-4, PLAN-1, PLAN-2, PLAN-3, PLAN-5.

**Method.** The present set-up keeps working throughout. Each step adds one thing beside what exists, proves it with a scripted test in `tests/`, and only then takes over from the hand-kept piece it replaces. A step is done when its test passes, the existing tests still pass, the doc gate passes, Appendix A is updated, and `README.md` says how to use what the step added. Nothing is removed in the step that adds its replacement.

## What exists now and what takes its place

| Kept by hand today | Where | Replaced by | In step |
| --- | --- | --- | --- |
| Which task is ready, running, passed, waiting | `WORK_QUEUE.md`; the "Wave" column of `MILESTONES.md`; outcome files | Task state behind one interface, in files or in Kata; `lw ready`, `lw queue` | 0, 4b, 4c |
| Order between tasks | Prose: "a wave starts after the previous one is merged" | `needs` in the task file, enforced by `lw run` | 0 |
| Requirement IDs | Section numbers of `SPEC.md`, typed into tables | An ID map checked against the spec text | 1a |
| Milestones and exit criteria | A table in `MILESTONES.md` | `.lw/milestones.toml`, with the table generated from it | 1b |
| "Every requirement has a task and a test" | Not checked | `lw trace` | 2 |
| A finding becomes a task or an amendment | The orchestrator's memory and `DECISIONS.md` | `lw triage` | 3 |
| Gates, rules, limits of a new project | Edited by hand after `lw init` | `lw init --template`, `lw doctor` | 5 |

`MEASUREMENTS.md`, `DECISIONS.md` as prose, the review log and the attempt records stay as they are.

## The README (Jim's addition)

`README.md` at the top level says how to do the usual things, so that Jim can see progress without asking. Each step adds its part:

| Step | The README gains |
| --- | --- |
| 0 | Which tasks are in flight and queued (`lw queue`, `lw ready`), and the commands that existed already: watching a worker, status, reviews, yield, the servers. Done. |
| 4a, 4b | How to inspect Kata for a project's tickets, written once the commands have been run on a bound project. |
| 1 to 3 | Checking a plan, tracing a milestone, triaging a finding. |
| 5 | Setting PushMyButtons up for any repository, outside this one. |
| After 5 | Using it inside an agentic workflow: the orchestrator's loop from plan to merge, command by command. |

## Steps

**0. The seam. Built 2026-11-27.** It differs from the proposal in two things. `lw queue` was built here and not in step 4c, because seeing the queue is the first thing Jim asked of the README; step 4c is left with generating the task part of `WORK_QUEUE.md`. And a need counts as met only when the needed task's accepted work is merged into the commit new work starts from, since a worker starts from a commit. The proposal as it stood: A module `lw/tracker.py` with the six things the loop needs of task state: add a task, name what it needs, list what is ready, claim, close with evidence, mark as needing review. Its first backend reads what exists: task files and outcome files. A task file may state `needs`, `milestone` and `serves`. `lw ready` lists the tasks whose needs have passed and been reviewed; `lw run` refuses one that is not ready.
*Test:* three scripted tasks with two dependencies come ready in the right order; a task whose need failed stays hidden. No behaviour changes for a task file without the new entries.

**4a. Evaluate Kata (PLAN-4). Done 2026-11-27:** every check held; the block is in `MEASUREMENTS.md`. It changes one thing in 4b: a ticket is closed when the work is merged, not when it passes, because Kata frees a blocked ticket as soon as its blocker is closed. The step as planned: On a throwaway project, with `KATA_HOME` at `/mnt/win_f/llms/kata`, which SAFE-1 and SAFE-3 already allow: the five checks of the old draft, among them that `kata ready` hides a blocked issue and that state survives a supervisor killed in mid-task.
*Result:* a dated block in `MEASUREMENTS.md` with what held and what did not, and a recommendation.

**4b. Kata as a second backend. Built 2026-11-27** by a Sonnet subagent, reviewed and merged by the orchestrator; 11 tests in `tests/test_tracker_kata.py`. As built, the files stay the record and Kata is brought in line with them by `lw sync`; a ticket is closed at the merge. The step as planned: `tracker = "files"` or `"kata"` in `project.toml`. The task file stays the task's definition, fixed in writing with its digest (CHK-1); Kata holds only state. The supervisor claims at the start, closes with the acceptance command as evidence on a pass, and labels the issue for review on a hand-off.
*Test:* the scenarios of step 0 and the kill of 4a run against both backends from one parametrised test; the Kata half is skipped where Kata is not installed.

**4c. The queue from the tracker. Built 2026-11-27** as `lw queue --write FILE`, which writes the queue into a marked region of a file. `WORK_QUEUE.md` gets its markers when `test-projects/turtle-2` starts. The step as planned: `lw queue` prints what is in progress, ready and waiting. `WORK_QUEUE.md` keeps a hand-written part for what is not a task.
*Test:* the printed queue of a scripted project in three states.

**1a and 1b. Built 2026-11-27,** scripted only. The proof on a copy of turtle was not made: Jim froze `test-projects/turtle-1` that day, so the first real plan files will be those of `test-projects/turtle-2`. The steps as planned:

**1a. Stable requirement IDs (PLAN-1).** `.lw/requirements.toml` gives each requirement an ID and the words of the spec it stands for. `lw plan check` fails when an ID is used twice or its words are no longer in the spec. The spec file itself is not edited, so a spec that is a copy of someone else's, as `test-projects/turtle-1/SPEC.md` is, can be traced as well as one we write.
**1b. Milestones as data.** `.lw/milestones.toml`: order, exit criteria, the requirement IDs of each. `lw plan check` also fails on a milestone with no exit criterion or an unknown ID, and on a project with no decisions record in git. The table in `MILESTONES.md` is generated between two markers; its prose stays.
*Test:* a scripted project with each of those faults. *Proof on real work:* the files written for a copy of turtle, with its 14 boxes of section 6 and its six milestones.

**2 and 3. Built 2026-11-27,** scripted only, and run by hand on a throwaway project. Added to the plan as it stood: a requirement can be marked as checked by hand, which needs a task and no test; a defect becomes a draft task that cannot run until the orchestrator finishes it; amendments are kept as data in `.lw/amendments.toml` beside the prose in the decisions file. The steps as planned:

**2. Trace (PLAN-2).** `lw trace` for the current milestone: every requirement in it is served by at least one task and named by at least one test file of a task; a gap ends it with a failure, and `lw run` asks for a passing trace. Task files for a later milestone are reported.
*Test:* a scripted milestone with a requirement no task serves, and one no test names. *Proof:* milestone 5 of the turtle copy traces clean.

**3. Triage (PLAN-3).** `lw triage defect` opens a task linked to the task it was found in. `lw triage amendment` writes a proposed amendment into `DECISIONS.md`; one marked as changing scope puts a note in `.lw/inbox/jim/` and holds back the tasks that serve the requirement until Jim answers. A review that records a defect of the kind `task gap` proposes an amendment by itself.
*Test:* both paths scripted, with the held-back task staying out of `lw ready`.

**5, as changed by Jim on 2026-11-27: set-up by `lw sync`, which can be run again. Built 2026-11-27** as designed below. His words: "change `init` to `sync`, so that refinements to this system can be updated where it's being used. First sync requires a template and later ones default to what the first sync called? Use that unless you see problematic failure modes, in which case go with an option of your choosing." The orchestrator's design, with what it changes of that and why:

- `lw sync --template NAME` on a directory sets it up; `lw sync` later brings it up to date with the template the first one used. A first sync without a template is refused with the list of templates. `lw init` goes.
- A later sync must not rewrite `.lw/project.toml`: that file holds what was set for this project by hand, such as limits taken from measured runs, and Python has no writer for TOML that keeps comments. So a sync copies the system's template into the project as `.lw/template.toml` and its rules as `.lw/rules.template.md`, files nobody edits by hand, and the project's own `project.toml` and rules file hold only what differs. Settings are the template's with the project's laid over them, table by table. A refinement of a template reaches a project when someone runs `lw sync` there and not before, and git shows what it changed.
- A sync also keeps `.lw/.gitignore` and the directories right and records the baseline, as `lw init` did, and prints what it changed.
- A project set up before templates existed has no `.lw/template.toml` and loads as it always did.
- The name `lw sync` was taken in step 4b by the command that brings Kata's tickets in line. That command becomes `lw tickets`; `lw ready` still does it by itself.
- `lw doctor` as first planned.

The step as first planned: **5. One-step set-up (PLAN-5).** `lw init --template rust` writes the settings of Appendix A.6, the rules file and the tracker choice, and records the baseline with its failing tests, as now. `lw doctor` runs every gate once, opens the sandbox and asks the servers, and says what is missing.
*Test:* `lw init` on a new repository and on one with a failing test, each followed by a clean `lw doctor` and a scripted task that passes.

**Verification of the phase.** Section 6 of the spec gets one line per PLAN requirement, naming the test above. The proof on real work is `test-projects/turtle-2`: set up in one step, traced, tracked in Kata and triaged with these commands.

## Decisions, approved by Jim on 2026-11-27 with the plan

0. **Changed by Jim on 2026-11-27, after decision 1 met a limit:** no local worker builds these steps. A worker's sandbox cannot start a sandbox, so most of the supervisor's tests fail inside it (`MEASUREMENTS.md`). The orchestrator writes each step's brief and reviews the result, and a Sonnet subagent of its session does the coding in a working copy of its own. Local workers come back with `test-projects/turtle-2`. Decision 1 below is kept as the record of what was first approved.
1. **Who writes these steps.** Recommended: the orchestrator writes step 0; from 4b on the steps are tasks for the local workers, with this repository set up as a project of its own by `lw init`. It is scenario S2, an existing repository, on real work, and it spends local time in place of the Fable budget. The cost: acceptance tests for each step are still the orchestrator's to write, and a worker changes the program that checks it, so the run uses the supervisor of the last merged commit.
2. **Kata's database** at `/mnt/win_f/llms/kata` through `KATA_HOME`, not `~/.kata`.
3. **Task files stay the definition and Kata holds state**, not the other way round.
4. **Requirement IDs in a map file**, not written into the spec.
5. **A correction to spec draft 28.** Its section 7 says the PLAN work keeps task state in plain files and that `test-projects/turtle-2` is the evaluation of Kata. With PLAN-4 first, Kata is evaluated in step 4a and `test-projects/turtle-2` is its first real use. To be reworded on your go-ahead.
