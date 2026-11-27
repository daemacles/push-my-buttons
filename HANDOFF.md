# Hand-off: PushMyButtons, the local-worker system

Written 2026-11-27 for a new orchestrator chat with no earlier context. It replaces the hand-off of 2026-11-25.

## What this work is for

**The purpose is the system, not the sample project.** Jim is building a reusable system in which Claude cloud models work with local LLMs on his machine. Its codename is PushMyButtons, and `SPEC-local-worker.md` is its spec. It is complete when the planning and tracking requirements PLAN-1 to PLAN-5 of the spec are met, on top of what is already built.

**turtle is a toy.** The project in `turtle/` is an end-to-end example to exercise the system while it is built: a Rust terminal engine for 2D grid worlds scripted in embedded Lua, with milestones 1 to 5 of 6 built and on its `main`. Its value is what it shows about the system: where workers fail, what the checks miss, what the orchestrator has to do by hand. Jim has a reference implementation of turtle and will measure this build against it once the local-worker system is complete.

**The order of work.** First turtle's milestone 6. Then the review of routing and models that Jim asked for (spec OI-11), and PLAN-1 to PLAN-5, which are the next phase. Do not put any PLAN work into the plan of a turtle milestone; the spec says "do not build yet" and means after turtle. Until then you do the planning by hand in the light form turtle already uses: `MILESTONES.md`, `DECISIONS.md` and task files.

## Your job

You are the orchestrator of the system. For turtle you plan, write tasks and acceptance tests, run the supervisor, review passed work, merge it to an integration branch, and take over what workers fail; local workers do the routine coding. What a milestone shows about the system you record (`MEASUREMENTS.md`, the review log) and report to Jim with proposals (META-1). A supervisor change he approves is made with a scripted test.

**Next: milestone 6 of turtle, acceptance and measurements.**

**Jim's budget for this model is limited by the week.** Spend it on the core of the system. Keep turns short, do not start work he has not asked for, and say in one line what else you could do, then wait for his yes.

## Read first, in this order

1. `SPEC-local-worker.md` (draft 25). It governs how you work. Section 0 and the SAFE, SEP, CHK and DOC rules all apply. Section 2 has the serving layout with the commands to start, check and stop a model server. Appendix A is the system as built; A.4 is how the supervisor runs a task and A.6 the settings a Rust project needs.
2. `docs/RETROSPECTIVE.md`, what was tried in the first three milestones and the lessons, and `docs/TESTING.md`, how the acceptance tests are made, every defect that passed them in milestones 4 and 5, and what changed as a result. `WORK_QUEUE.md` lists what is open.
3. `turtle/SPEC.md` (the project's requirements; the same text as `TURTLE_SPEC.md`), `turtle/MILESTONES.md` and `turtle/DECISIONS.md`.
4. `AGENTS.md` and `docs/COMMENTING.md`. The commenting standard applies to everything, including what workers write and this repository's Python.
5. `turtle/.lw/project.toml` and `turtle/.lw/rules.md`: the supervisor settings and the rules every worker is given. A recent task such as `turtle/.lw/tasks/t27-world-play.toml` with its `.files/` directory shows the form of a task.

This file does not repeat the architecture; Jim wants it kept in Appendix A alone.

## Rules that are easy to miss

- **Review corrects, it does not improve.** At review, change a worker's code only where it breaks a stated point of the task. Looks and taste are Jim's to judge in his own test, and a point the task left under-defined is not the worker's defect: tell Jim, or fix the task text. He said so on 2026-11-27 after the orchestrator restyled passing work unasked.
- **Keep `WORK_QUEUE.md` current**, with the time from `date`: one line per open task, nothing finished.
- **Plan first** (HOW-1). Show Jim a short plan for the milestone and wait for his go-ahead. His go-ahead covers the milestone's downloads that need no `sudo` and its commits on branches other than `main`.
- **Nothing lands on a `main` branch without Jim's approval** (SAFE-7). Work is merged to `integration`. Jim approves each milestone's merge.
- **No `sudo` without asking** (SAFE-6).
- **Keep your own session on Anthropic** (SEP-1). Never export `ANTHROPIC_BASE_URL` yourself; the supervisor sets it only for a worker's process.
- **Do not read `TURTLE_P3V1_ABI.md`.** Jim has put it off limits: it belongs to a later step, and the engine must be designed from `TURTLE_SPEC.md` alone. Do not open it, search it, quote it or summarise it, with any tool, and do not let a subagent do so. Do not look for or read any other turtle specification file, on this machine or elsewhere. Workers can read the whole file system and the rule is enforced by words only, so every task must name this file as off limits (the rules file does), and a worker transcript that shows it was read is a failed attempt to report to Jim. After each milestone, search the tool inputs of its transcripts for the file's name. Search only the tool inputs: a tool result could contain the file.
- **Write only where SAFE-1 allows.** Check free space before any download and move unused models to cold storage first (STO-2). Downloads go one at a time.
- **Explain as you go** (HOW-3 to HOW-5): define terms, give exact steps for Kubuntu when Jim must do something, and keep measured figures apart from estimates. Jim uses the written documents as his record, so put anything that matters in a file, not only in the chat.
- **Use Claude worker routes sparingly and record each use.** What they cost against the plan is not measured (OI-6).
- **Report on working conditions at each milestone** (META-1), and never change a rule yourself.
- **Keep the spec clean** (DOC-0). The spec holds present facts, requirements and open issues. A new measurement is a dated block at the end of `MEASUREMENTS.md`; a new or tested model permutation is a row in `PERMUTATIONS.md`. A change to the system updates Appendix A and its "Last updated" line, with the time taken from `date`.
- **This file is rewritten only when Jim says he is moving to a new chat.** `docs/RETROSPECTIVE.md` is Jim's record to re-read; ask him before changing what it says, and offer an addition at each milestone.
- **Commit messages** end with the `Co-Authored-By` line the session gives you.
- **Process hygiene.** Do not use `pkill -f` or `pgrep -f` with a pattern that matches your own command line; use explicit process ids, `pgrep -x` or `ss -ltnp`. The shell is zsh.

## State on 2026-11-27

- **Model servers:** both running. Fast model on port 8082 with a 98,304-token context, large model on port 8080, both at temperature 0.1. Check with `curl -s localhost:PORT/v1/models`. Details and commands: spec section 2.
- **turtle:** milestones 1 to 5 are on `main`, merged on 2026-11-27 with Jim's approval; `integration` is level with it. 378 tests and `sh scripts/gate.sh` pass. `cargo run --locked` plays the default world `world.lua`; `examples/life.lua` and `examples/simple_room.lua` are the other two; `--steps N` runs without a terminal.
- **One stale fact in the spec:** section 2 still says milestones 4 and 5 are on `integration` and wait for approval. Correct it with the next update of facts, and show Jim the diff before you commit it, as for every change to section 2 and Appendix A.1.
- **Jim has not ticked** `turtle/SPEC.md` section 6 A, the first two boxes of B, or D. The steps for B and D are in `turtle/MILESTONES.md` under "M4 exit test" and "M5 exit test". Milestone 6 is where he runs all of section 6.
- **Outer repository:** on branch `integration`, clean. Its `main` is far behind; Jim has not been asked to merge it.
- **Supervisor:** 45 tests pass with `python3 -m pytest -q tests`. Its doc gate is `/mnt/win_f/llms/build-bench/target/release/ruff check .`. New on 2026-11-27: a worker whose thinking reaches the server's cap in two replies in a row is stopped (`thinking_cap_tokens` in a project's `[bounds]`), and a stopped attempt keeps its token counts.
- **Routes in `turtle/.lw/project.toml`:** `fast`; `local`, the large model with a 60-minute limit, for coding; `local-review`, the same model with a two-hour limit, for review tasks under ROLE-5. A review task run on `local` ends with no report.
- **Records:** 127 attempts and 33 reviews, 24 of them with a defect that passed every check. `MEASUREMENTS.md` has one dated block per milestone.
- **Power log:** `bin/powerlog.py` is running and writes `runs/power/2026-11-26.csv`. It may no longer be running when you start; start one for the day before a run: `python3 bin/powerlog.py runs/power/<date>.csv 2`, in the background. Cost per attempt: `python3 bin/power_cost.py runs/power/<date>.csv turtle/.lw/records/attempts.jsonl <date>`.
- **Scratch files** of milestone 5, git-ignored and kept: `runs/m5-scratch/`, with the orchestrator's reference worlds, the wrong-solution lists, `make_review_task.py`, `loops.py` and `input_search.py`. Workers must not be pointed at it.
- **Lua 5.4** is installed at `/usr/bin/lua5.4` since 2026-11-27, for workers that want to try Lua outside the engine.

## Milestone 6

Exit criteria, from `turtle/MILESTONES.md`: Jim runs all of `SPEC.md` section 6. A report gives first-pass yield by route and kind of task, and the defects found after a task passed. Jim approves the merge to `main`.

It is mostly a report, and most of its figures exist already:
- `lw reviews` prints every review with its defects. `turtle/.lw/records/attempts.jsonl` has every attempt with route, kind, result, time and tokens. `MEASUREMENTS.md` has the per-milestone blocks.
- First-pass yield by route and kind of task is not yet computed in one table. Leave out the measurement runs of milestone 4, whose task names end in `-t06` or `-t1`, and the review tasks, whose names begin with `rz`, or show them apart.
- For Jim's run of section 6, put the steps for every box in one place. Sections B and D have steps already. Section F is his own judgement; offer facts for it, not opinions.

Decisions to put to Jim in your plan:
- **Whether milestone 6 needs any worker task at all.** No code is known to be missing. A known gap in turtle's tests and a known input fault are listed in `WORK_QUEUE.md` and `turtle/DECISIONS.md`; both were left by his decision or with his knowledge.
- **What the report should let him decide.** The open questions it feeds are OI-9, when merges may go without his approval, and OI-11, routing and the choice of models. His reading so far: the evidence is weak for keeping the present fast model.
- **The `turtle2` rerun with Kata.** He asked on 2026-11-23 to be reminded at milestone 6: the same project built again in a fresh `turtle2` folder with task state in Kata, compared with this build. Kata's database defaults to `~/.kata`, which he has not approved as a write path. Keep `turtle/.lw/records/` and the outcomes intact for it.

What milestone 5 showed, in short, so that the report does not have to rediscover it:
- The fast model passed two of three tasks at the first attempt and looped on the third; the large model passed that one at its second attempt.
- Three wrong behaviours passed every supplied test although each task's tests had first caught 27 to 76 deliberately wrong solutions. `docs/TESTING.md` sections 3.6, 3.7, 4 and 5 give the reasons.
- The reference solutions and wrong-solution checks cost the orchestrator more than writing the two worlds itself would have. Jim asked how reviewing compares with composing; that balance belongs in the routing review.

## Running the supervisor

From `turtle/`:

```bash
../bin/lw run <task>            # one task; exit 0 only if it passed
../bin/lw status                # one line per task
../bin/lw reviews               # the review log and the escaped-defect count
../bin/lw review <task> accept --defect "..." --note "..."
../bin/lw reference             # rebuild the library documentation after a dependency changes
```

- **Two workers at once.** Jim wants one task on each local model at the same time. Start two `lw run` processes, each with its own task, as background commands; give each task a `routes` order that starts on a different model. An attempt waits by itself when its server is busy.
- **Watching a worker:** `python3 bin/lw_follow.py turtle --task <task>` prints its thinking and tool calls as they are written, with the speed of each turn. Jim runs this in his own terminal.
- **Stopping a run by hand** now leaves an outcome with the state `interrupted`; finish the work yourself if you choose and record it with `lw review <task> accept --takeover <commit>`.
- **After the fast model passes:** generate a review task for the large model from `turtle/`, `python3 ../runs/m5-scratch/make_review_task.py rz local-review <TASK> <FILES> <TESTS>`, and run it with `--base` at the passing commit. Write your own review before you read its `REVIEW.md`, and check each defect it reports.
- **After a pass:** read the branch's diff against the task's goal, fix what breaks a stated point, merge to `integration`, and record the verdict with every defect (CHK-7), with a note of which ones the large model's review reported. More than half of the passed tasks so far needed a fix.

## Before you start a task: the checklist that came out of milestones 2 to 5

1. One file per task where possible, with the public interface written out in the task text.
2. Write the acceptance tests yourself and write a reference solution to check them. Lint the tests with the project gate. Make sure each check can be met by a correct solution; set any size or time threshold from the best solution you can state.
3. Search the existing tests for behaviour the task changes and name them in the task text (CHK-10).
4. Name the library documentation the worker will need, and rebuild it with `lw reference` if a dependency changed.
5. Check `curl -s localhost:PORT/settings` shows temperature 0.1; the supervisor refuses the attempt otherwise.
6. Time limits in `[bounds.routes.*]` come from measured passing runs. A route with no result yet starts at 4 hours, 1 hour without output, and one attempt.
7. When an attempt fails, check your test, your limit and the settings before you conclude the model cannot do the task.
8. Break your reference one way at a time and see a test of that same point fail, as `docs/TESTING.md` section 5 describes. Build the reference for a later task on the merged code.
9. Never run `cargo fmt` over the repository. It has no formatting convention, and a full run rewrites supplied test files and two dozen others.

## Open with Jim

- **Boxes in `turtle/SPEC.md` section 6** are Jim's to tick after he has tested by hand; the orchestrator does not tick them.
- **Wall power (OI-10).** A smart plug is on the machine since 2026-11-26. Its energy and power sensors in Home Assistant are not enabled; do not pursue it until Jim says they are.
- **The open issues** in spec section 8, among them when merges may go without his approval (OI-9) and routing and the choice of models (OI-11), which he wants looked at in depth after turtle's milestones.
- **Two proposals he has not answered:** whether a good reload deletes the last-good copy of a script, and raising the point where workers compact their conversations.
- **`t17-term` has no review record.** Its run was stopped by hand before the supervisor could record that; its two review defects are described in `MEASUREMENTS.md` and the commit history.
- **Measuring turtle against Jim's reference implementation** comes after the system is complete, and is Jim's to do. Do not look for that implementation; the off-limits rule above stands.
- **Deliverable 6,** the concurrency sweep beyond two workers, is not started.

## First step

Read the files above. Check both servers and the two test suites. Then give Jim a short plan for milestone 6: the decisions listed above with your recommendation for each, what the report will contain, and the steps he will run by hand. Wait for his go-ahead.
