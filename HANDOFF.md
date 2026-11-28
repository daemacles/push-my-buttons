# Hand-off: PushMyButtons, the local-worker system

Written 2026-11-27, late evening, for a new orchestrator chat with no earlier context. It replaces the hand-off written that afternoon.

## What this work is for

**The purpose is the system, not the sample project.** Jim is building a reusable system in which Claude cloud models work with local LLMs on his machine. Its codename is PushMyButtons, and `SPEC-local-worker.md` is its spec. Every requirement of the spec is now built. What is missing is proof on real work, and the decision on which models do the work.

**turtle is a toy.** `test-projects/turtle-1` is the first build of a Rust terminal engine for 2D grid worlds scripted in Lua. Its six milestones are done and on its `main`, and Jim ran its whole acceptance checklist by hand. It is frozen: Jim said on 2026-11-27 that nothing in it is to change for now. Its value is its records: 127 attempts and 33 reviews that say where workers fail and what the checks miss.

**The order of work, set by Jim:**
1. The review of routing and the choice of models, spec OI-11. This is your task.
2. The first project built again as `test-projects/turtle-2`, with everything built since: Kata for task state, the plan files, the trace check, triage, set-up by `lw sync`. It is the proof on real work of PLAN-1 to PLAN-5, and local workers come back with it.
3. Jim's comparison of the build with his reference implementation. That is his to do.

## Your job

You are the orchestrator. Your task is the review of routing and models. Its result is a recommendation Jim can decide from, with the evidence behind each point, before turtle-2 starts.

**Plan first** (HOW-1): show Jim a plan of under one page and wait for his go-ahead.

**Jim's budget for this model is limited by the week.** Keep turns short and tool calls few. Do what the task in hand needs, say in one line what else you could do, and wait for his yes.

## What OI-11 asks

The spec's words are in section 8. The questions:

- **Which model each route serves.** Jim's reading on 2026-11-26: the evidence is weak for keeping Qwen3.6-35B-A3B as the fast model.
- **The order of the routes.** Today `fast`, `local`, `sonnet`, the orchestrator, Jim.
- **Whether the large model's review of a pass becomes a fixed step** (ROLE-5).
- **The fast route's time limit.** It still has the 4 hours of an unmeasured route, though its passes took 2 to 81 minutes.
- **The runtime.** Jim asked on 2026-11-27 for a trial of the llama.cpp build that Unsloth's model pages use, for example https://unsloth.ai/docs/models/inkling-2-mini#run-inkling-2-mini-in-llama-cpp, in place of or beside Strata. It also bears on Strata's loop recovery, which was switched on once and never fired.
- **How reviewing compares with composing.** In milestone 5 the reference solutions and wrong-solution checks cost the orchestrator more than writing the two worlds would have. Jim asked for that balance to be part of this review.

**The evidence there is.** The block "First project, milestone 6" in `MEASUREMENTS.md` has first-pass yield by route and kind of task, time, and escaped defects by route. In short, all small samples:

| | Fast model | Large model |
| --- | --- | --- |
| First attempts passed, all 27 tasks | 13 of 21 | 8 of 14 |
| First attempts passed, milestones 3 to 5 | 4 of 8 | 7 of 10 |
| Defects review found in its merged work | 29 in 14 tasks | 12 in 10 tasks |
| Median time of a passing attempt | 11 minutes | 27 minutes |
| Defects reported as a reviewer, of 18 | 1 | 13 |

`PERMUTATIONS.md` has one row per model and layout tried and the list still to test (OI-8). `docs/RETROSPECTIVE.md` has the earlier orchestrator's reading of each model. `runs/m6-scratch/tables.py` recomputes the tables from turtle-1's records; its path to the records predates the move and needs `test-projects/turtle-1`.

**Three things changed on 2026-11-27 and have never run a task.** Any new figure for the fast route mixes them:
- Both servers run at temperature 0.6, by Jim's instruction. Milestones 3 to 5 ran at 0.1. The large model has not run a task at 0.6; the fast model ran three, with Strata's loop recovery on.
- The fast server holds 122,880 tokens, up from 98,304, and its workers are told 112,000, up from 90,000. Jim wants workers to compact their conversations near 80,000 tokens and not near 55,000. Where they compact now is an estimate, and the speed of long turns at this size is not measured; at 131,072 it fell to 9 to 10 tokens a second.

**Two limits on how you can measure. Put both to Jim in your plan.**
- Jim said on 2026-11-27: no local workers until the new parts are tested on turtle-2. He then asked for this review before turtle-2. So a measurement run on a local model needs his word first.
- turtle-1 is frozen, and a run there writes into its `.lw/`. If he allows runs, say where they would happen: a copy of turtle-1 made for the purpose is the likely answer, with the two benchmark tasks `t10-bridge` and `t11-session` that earlier comparisons used.

A review from the existing records alone is possible and costs nothing on the machine. Say what it can and cannot settle.

**What is not measured and bears on routing:**
- What Claude workers cost against Jim's plan (OI-6). On 2026-11-27 four Sonnet subagents built the planning phase: 735,171 tokens and 37 minutes together, as the session reported them.
- What the orchestrator itself costs per task, for writing tests and for review.

## Read first, in this order

1. `SPEC-local-worker.md` (draft 38). Section 0 and the SAFE, SEP, CHK and DOC rules all apply. Section 2 has the serving layout and the commands to start, check and stop a model server. Section 8 has the open issues. Appendix A is the system as built.
2. `README.md`: how to do the usual things, command by command.
3. `MEASUREMENTS.md`: the block of milestone 6, then the blocks of 2026-11-27 after it. `PERMUTATIONS.md`.
4. `docs/RETROSPECTIVE.md` and `docs/TESTING.md`.
5. `WORK_QUEUE.md`.
6. `AGENTS.md` and `docs/COMMENTING.md`, before you write any code or comment.

This file does not repeat the architecture; Jim wants it kept in Appendix A alone.

## Rules that are easy to miss

- **Off limits.** Do not open, search, quote or summarise `TURTLE_P3V1_ABI.md`, or any turtle specification or implementation outside `test-projects/`, with any tool or subagent. `TURTLE_SPEC.md` at the top level is such a file; `test-projects/turtle-1/SPEC.md` is its working copy and may be read. A worker transcript that shows the first file was read is a failed attempt to report to Jim. After a run, search the tool inputs of its transcripts for the file's name, and only the tool inputs.
- **Merges.** SAFE-7 is relaxed since 2026-11-27: you may merge completed integration work to a `main` branch without asking, and you tell Jim what you merged. Completed means every task passed and was reviewed, the defects are corrected, and the tests and gates pass.
- **The outer repository has `main` checked out.** Jim switched to it. Look at the branch before you commit. So far each commit went to `main` and `integration` was moved to match.
- **Pushing is Jim's.** The remote `origin` is his GitHub repository. `main` was 28 commits ahead of it when this was written. Do not push unless he asks.
- **No `sudo` without asking** (SAFE-6).
- **Flag, do not fix.** A problem in the supervisor, the spec or the rules goes to Jim with a proposed change. Build it when he says yes, with a scripted test.
- **The supervisor's own code is built by Claude alone.** By Jim's decision of 2026-11-27, you write the brief and review, and a Sonnet subagent of your session does the coding in a git worktree of its own. No local worker runs on this repository. The reason is measured: a worker's sandbox cannot start a sandbox, so 36 of the supervisor's tests fail inside it.
- **Review corrects, it does not improve.** Change another's code only where it breaks a stated point. Looks and taste are Jim's to judge, and a point a task left under-defined is not the worker's defect.
- **Keep `WORK_QUEUE.md` current**, with the time from `date`.
- **Keep the README true** (DOC-4): work that adds something a person can use adds it to `README.md` in the same piece of work.
- **Keep the spec clean** (DOC-0). A measurement is a dated block at the end of `MEASUREMENTS.md`; a model permutation is a row in `PERMUTATIONS.md`. A change to the system updates Appendix A and its "Last updated" line.
- **Keep your own session on Anthropic** (SEP-1). Never export `ANTHROPIC_BASE_URL` yourself.
- **Kata needs `KATA_HOME=/mnt/win_f/llms/kata`** on every command. Without it Kata writes `~/.kata`, which is outside SAFE-1. Inside a sandbox it also needs `XDG_RUNTIME_DIR` under `/tmp`.
- **Write only where SAFE-1 allows.** Check free space before any download; the models drive was 96% full on 2026-11-27. Downloads go one at a time, and unused models move to cold storage first (STO-2).
- **Use Claude worker routes and subagents sparingly and record each use** with its token count.
- **Report on working conditions** at each milestone report (META-1), and never change a rule yourself.
- **This file is rewritten only when Jim says he is moving to a new chat.** `docs/RETROSPECTIVE.md` is Jim's record; ask before changing it.
- **Commit messages** end with the `Co-Authored-By` line the session gives you.

## Mistakes the last chat made, so that you do not

- **A script emptied two files.** `open(p, 'w').write(f(open(p).read()))` truncates the file before it is read. Read first, check the length, then write.
- **`pgrep -f` matched its own shell.** Use `pgrep -x NAME` or an explicit process id. Never `pkill -f`.
- **zsh ate a variable.** `$B:lw/x.py` applies a modifier; write `${B}:lw/x.py`. `git rev-parse --short A B` fails; ask for one revision at a time.
- **A commit went to the wrong branch** because the checkout had changed. Look first.
- **A required file was not read** before writing comments. `docs/COMMENTING.md` comes first.
- **A subagent's worktree started from an old commit.** Tell each one to run `git merge --ff-only main` first.

## State on 2026-11-27, 22:35 PST

- **Model servers:** both loaded, both at temperature 0.6, top_p 0.95, reasoning effort high.
  - Fast model on port 8082: context 122,880, top_k 20, config `serving/strata-qwen36-4090-120k.json`.
  - Large model on port 8080: context 131,072, top_k 30, config `serving/strata-q8-ada.json`.
  - Each was started detached from Strata's `terminal` directory; output goes to `runs/servers/PORT.out`. Check with `curl -s localhost:PORT/v1/models` and `curl -s localhost:PORT/settings`.
- **The supervisor:** 256 tests pass with `python3 -m pytest -q tests`, run outside any sandbox; about 85 seconds. The doc gate is `/mnt/win_f/llms/build-bench/target/release/ruff check .`.
- **Built on 2026-11-27,** all scripted and tried by hand on throwaway projects, none used on real work:
  - a task's purpose in every attempt record, and a kind on every recorded defect;
  - task state read from the supervisor's files, `needs` between tasks, `lw queue`, `lw ready`;
  - Kata as a second place for task state, `lw tickets`;
  - plan files with `lw plan check` and `lw plan render`; `lw trace`; `lw triage`;
  - set-up by `lw sync --template NAME`, which can be run again to bring a project up to date, and `lw doctor`;
  - a gate is not run when no sandbox starts, and a baseline that names no failing test is not recorded.
- **Outer repository:** `main` and `integration` level; spec draft 38. Untracked: `.claude/worktrees/`, four subagent working copies that can be removed with `git worktree remove`.
- **`test-projects/turtle-1`:** frozen, `main` and `integration` level at `9ada5c0`, 378 tests. Its routes require temperature 0.6 and its fast route is told 112,000 tokens. Its `.lw/` has no template files, which is fine: it loads as before.
- **This repository's own `.lw/`:** set up as a project on 2026-11-27 and not used. No task is in it.
- **Kata:** database at `/mnt/win_f/llms/kata`. It holds one throwaway project, `pmb-kata-eval`, with ten sample tickets that the README uses as its example. No daemon was left running.
- **Power log:** `bin/powerlog.py` is running and writes `runs/power/2026-11-26.csv`. Start one for the day before a measurement run: `python3 bin/powerlog.py runs/power/<date>.csv 2`, detached.
- **Records of turtle-1:** `test-projects/turtle-1/.lw/records/`. The transcript paths inside the attempt records still say `turtle/`.

## For turtle-2, when Jim says so

Not your task now; noted so that the routing review can serve it.

- It goes in `test-projects/turtle-2`, set up with `lw sync --template rust`, with `tracker = "kata"`, plan files, a traced first milestone and the loop of the README's last section. It is that loop's first run from end to end.
- Local workers return there. Before the first run: `lw doctor`.
- Decided by Jim for the toy: a good reload deletes the last-good copy of a script; world "quality" does not matter; symbolic links are out of scope; a key typed during a resize is left as it is.
- The first task on the fast route will show where workers compact and how fast long turns are at the new context.
- `WORK_QUEUE.md` gets its queue markers then, and `lw queue --write` fills them.

## Open with Jim

- **OI-11**, your task.
- **Whole-PC power (OI-10):** low priority by his word. Bring it up when he asks what to do next and nothing presses. It waits for the energy and power sensors in Home Assistant.
- **Other open issues** in spec section 8: the monitors on the RTX 4090 (OI-5), the cost of Claude workers (OI-6), the fast model's context (OI-7), other models (OI-8).
- **`t17-term` of turtle-1 has no review record,** so `lw queue` there lists it as ready. It was finished by an earlier orchestrator and is merged.
- **The cause of one empty baseline on 2026-11-27 is not proved.** The supervisor now refuses the state it led to (`MEASUREMENTS.md`).
- **Deliverable 6,** the concurrency sweep beyond two workers, is not started.

## First step

Read the files above. Check both servers and the supervisor's tests. Then give Jim a plan of under one page for the review of routing and models: what the records can settle without a run, which measurements you propose and where they would run, what each would cost in machine hours, and the decisions you will bring him. Wait for his go-ahead.
