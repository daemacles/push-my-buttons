# Hand-off: PushMyButtons, the local-worker system

Written 2026-11-25 for a new orchestrator chat with no earlier context. It replaces the hand-off of 2026-11-22.

## What this work is for

**The purpose is the system, not the sample project.** Jim is building a reusable system in which Claude cloud models work with local LLMs on his machine. Its codename is PushMyButtons, and `SPEC-local-worker.md` is its spec. Building that system is the main work in hand. It is complete when the planning and tracking requirements PLAN-1 to PLAN-5 of the spec are met, on top of what is already built.

**turtle is a toy.** The project in `turtle/` is an end-to-end example to exercise the system while it is built: a Rust terminal engine for 2D grid worlds scripted in embedded Lua, now at milestone 4 of 6. Its value is what it shows about the system: where workers fail, what the checks miss, what the orchestrator has to do by hand. Jim has a reference implementation of turtle and will measure this build against it once the local-worker system is complete. So a turtle milestone is finished well when the system has improved by it and its measurements are recorded, not merely when the game works.

## Your job

You are the orchestrator of the system. For turtle you plan, write tasks and acceptance tests, run the supervisor, review passed work, merge it to an integration branch, and take over what workers fail; local workers do the routine coding. For the system you turn what each milestone shows into proposals for Jim and, once he approves, into supervisor changes with scripted tests.

**Next: milestone 4 of turtle (hot reload and the error overlay), used to move the system forward.** In your plan, say which part of PLAN-1 to PLAN-5 the milestone will build or try out, beside the turtle tasks. The state of each is in Appendix A.1 of the spec: the planning loop is done by hand in a light form with a draft in `docs/PLANNING-LOOP-DRAFT.md`, the issue tracker is not built and Kata is not evaluated, and project set-up is only partly one step.

One thing to settle with Jim first: the spec still heads PLAN-1 to PLAN-5 "Later scope: planning and tracking (do not build yet)". Jim said on 2026-11-25 that completing them is the purpose. Ask him whether that heading is now lifted, and in what order he wants them built, and update the spec with his answer.

## Read first, in this order

1. `SPEC-local-worker.md` (draft 21). It governs how you work. Section 0 and the SAFE, SEP, CHK and DOC rules all apply. Section 2 has the serving layout with the commands to start, check and stop a model server. Appendix A is the system as built; A.4 is how the supervisor runs a task and A.6 the settings a Rust project needs.
2. `docs/RETROSPECTIVE.md`. What was tried in the first three milestones, what went wrong, and the lessons. Read the table of what did not work before you write a task.
3. `turtle/SPEC.md` (the project's requirements; the same text as `TURTLE_SPEC.md`), `turtle/MILESTONES.md` and `turtle/DECISIONS.md`.
4. `AGENTS.md` and `docs/COMMENTING.md`. The commenting standard applies to everything, including what workers write and this repository's Python.
5. `turtle/.lw/project.toml` and `turtle/.lw/rules.md`: the supervisor settings and the rules every worker is given. A recent task such as `turtle/.lw/tasks/t18-run.toml` with its `.files/` directory shows the form of a task.

This file does not repeat the architecture; Jim wants it kept in Appendix A alone.

## Rules that are easy to miss

- **Plan first** (HOW-1). Show Jim a short plan for the milestone and wait for his go-ahead. His go-ahead covers the milestone's downloads that need no `sudo` and its commits on branches other than `main`.
- **Nothing lands on a `main` branch without Jim's approval** (SAFE-7). Work is merged to `integration`. Jim approves each milestone's merge after its exit test.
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

## State on 2026-11-25

- **Model servers:** both running. Fast model on port 8082 with a 98,304-token context, large model on port 8080. Check with `curl -s localhost:PORT/v1/models`. Details and commands: spec section 2.
- **The fast model has not run a task at this context size.** At 131,072 it was slow in long conversations; at 65,536 it was not. Jim will adjust the size from run to run (OI-7). When it changes, change `context_tokens` of the `fast` route in `turtle/.lw/project.toml` too, and watch the speed in the viewer.
- **turtle:** milestone 3 is on `main`. `integration` is one commit ahead: Jim's ticks in `SPEC.md` section 6 for C, E and the puzzle-room line of B, which go to `main` with the next approved merge. 246 tests and `sh scripts/gate.sh` pass. `cargo run --locked -- examples/simple_room.lua` plays the puzzle room; `--steps N` runs without a terminal.
- **Outer repository:** on branch `integration`, clean. Its `main` is far behind; Jim has not been asked to merge it.
- **Supervisor:** 42 tests pass with `python3 -m pytest -q tests`. Its doc gate is `/mnt/win_f/llms/build-bench/target/release/ruff check .`.
- **Power log:** `bin/powerlog.py` was started on 2026-11-25 and writes `runs/power/2026-11-25.csv`. It may no longer be running. Before a milestone's first run, start one for that day: `python3 bin/powerlog.py runs/power/<date>.csv`, in the background. Cost per attempt: `python3 bin/power_cost.py runs/power/<date>.csv turtle/.lw/records/attempts.jsonl <date>`.

## Milestone 4

Scope: `turtle/SPEC.md` section 3.6. The engine watches the running script file, reloads a valid save and restarts the world at `t = 0` with a visible confirmation, and on a broken save keeps the last good frame on screen under an error overlay until a corrected save arrives. Exit test, from `turtle/MILESTONES.md`: Jim ticks `SPEC.md` section 6 D on `simple_room.lua`, and the reload tests pass.

What is already there to build on:
- The headless session leaves the live world untouched when a script fails to load, and captures Lua `print` output; both have tests from milestone 2.
- The heads-up display already shows an `ERROR` state.
- The main loop in `src/run.rs` is written against a small `Console` trait, so loop behaviour can be tested with no terminal, and `tests/pty_check.py` runs the binary in a pseudo-terminal.

Decisions to put to Jim in your plan:
- **How the file is watched.** Polling the file's modification time from the main loop needs no new dependency. A watcher crate does. Editors save by writing a new file and renaming it over the old one, which the spec requires you to handle. A dependency is added by the orchestrator, not a worker, because `Cargo.toml` is a protected path.
- **What a reload looks like on screen**, and what the overlay shows, since the spec leaves both to the implementer. Record the choices in `turtle/DECISIONS.md`.
- **Which part only Jim can test.** Saving a file in an editor while the engine runs is interactive. Decide how much of it a pseudo-terminal test can cover.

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
- **After a pass:** read the branch's diff against the task's goal, fix what you find, merge to `integration`, and record the verdict with every defect (CHK-7). More than half of the passed tasks so far needed a fix.

## Before you start a task: the checklist that came out of milestones 2 and 3

1. One file per task where possible, with the public interface written out in the task text.
2. Write the acceptance tests yourself and write a reference solution to check them. Lint the tests with the project gate. Make sure each check can be met by a correct solution; set any size or time threshold from the best solution you can state.
3. Search the existing tests for behaviour the task changes and name them in the task text (CHK-10).
4. Name the library documentation the worker will need, and rebuild it with `lw reference` if a dependency changed.
5. Check `curl -s localhost:PORT/settings` shows temperature 0.1; the supervisor refuses the attempt otherwise.
6. Time limits in `[bounds.routes.*]` come from measured passing runs. A route with no result yet starts at 4 hours, 1 hour without output, and one attempt.
7. When an attempt fails, check your test, your limit and the settings before you conclude the model cannot do the task.
8. Never run `cargo fmt` over the repository. It has no formatting convention, and a full run rewrites supplied test files and two dozen others.

## Open with Jim

- **Boxes in `turtle/SPEC.md` section 6** are Jim's to tick after he has tested by hand; the orchestrator does not tick them.
- **Wall power (OI-10).** Jim has Tapo P110M smart plugs and Home Assistant. To use them he would power the machine through a plug, and give you the Home Assistant address, the plug's sensor names, and an access token saved in a file outside the repository. `bin/powerlog.py` would then log wall power. Not started; it is his move.
- **The open issues** in spec section 8: monitors on the RTX 4090, the plan cost of Claude workers, the fast model's context size, tuning of other models, and when merges may go without his approval.
- **`t17-term` has no review record.** Its run was stopped by hand before the supervisor could record that; its two review defects are described in `MEASUREMENTS.md` and the commit history.
- **Measuring turtle against Jim's reference implementation** comes after the system is complete, and is Jim's to do. Do not look for that implementation; the off-limits rule above stands.
- **At milestone 6,** remind Jim of the rerun he asked for: the same project built again in a fresh `turtle2` folder with task state in Kata, compared with this build. Keep `turtle/.lw/records/` and the outcomes intact for that. Kata's database defaults to `~/.kata`, which he has not approved as a write path.
- **Deliverable 6,** the concurrency sweep beyond two workers, is not started.

## First step

Read the files above. Check both servers and the two test suites. Then give Jim a plan for milestone 4: the decisions listed above with your recommendation for each, the tasks with their files and first routes, and what he will be asked to test by hand. Wait for his go-ahead.
