# Hand-off: build the turtle project with the local-worker system

Written 2026-11-22 for a new orchestrator chat with no earlier context.

## Your job

Build the project specified in `TURTLE_SPEC.md` in a new `turtle` subdirectory of this repository (`~/programming/push-my-buttons`). It is a Rust terminal engine for 2D grid worlds scripted in embedded Lua, with three sample worlds and automated tests.

This is the first real project run on the local-worker system (OI-3 of `SPEC-local-worker.md`). So the work has two results: the turtle project itself, and the first measurements of how well local workers do on real tasks. You are the orchestrator: you plan, write tasks and acceptance tests, review, and take over what workers fail. Local workers do the routine coding through the supervisor.

## Read first, in this order

1. `SPEC-local-worker.md` (draft 8). It governs how you work. Section 0, the roles, and the SAFE, SEP and CHK rules all apply. Its Appendix A describes the architecture as built, with a diagram and how the supervisor runs a task. Jim reads that appendix to understand the system, so whenever you change the system or pass a milestone, update the appendix and its "last updated" line in the same piece of work.
2. `TURTLE_SPEC.md`. The requirements for the project.
3. `AGENTS.md` and `docs/COMMENTING.md`. The commenting standard covers Rust and Lua and applies to everything in `turtle`, including what workers write.
4. `REPORT-2026-11-22.md`, only if you need the measurements behind the choices below.

## Rules that are easy to miss

- **Plan first.** Section 0 of the spec applies in full: present a plan and wait for Jim's go-ahead before building. It was waived once, for one night run, and that waiver is over.
- **No commit without Jim.** Nothing in this repository is committed yet, and Jim has not asked for a commit. Nothing lands on a `main` branch without his approval (SAFE-7).
- **No `sudo` without asking** (SAFE-6).
- **Keep your own session on Anthropic** (SEP-1). The supervisor sets local endpoints only in a worker's subprocess. Never export `ANTHROPIC_BASE_URL` yourself.
- **Do not read `TURTLE_P3V1_ABI.md`.** Jim has put it off limits for this chat: it belongs to a later step, and the engine must be designed from `TURTLE_SPEC.md` alone. Do not open it, search it, quote it or summarise it, with any tool, and do not let a subagent do so. Workers can read the whole file system, so every task you write must name this file as off limits too, and a worker transcript that shows it was read is a failed attempt to report to Jim.
- **Explain as you go** (HOW-3 to HOW-5): define terms, give exact steps for Kubuntu, and keep measured figures apart from estimates.

## Decisions Jim has made

| Item | Decision |
| --- | --- |
| OI-1 serving layout | Layout B. Fast model on the RTX 4090 is the first route; the large model on the two Ada cards is the second. |
| OI-3 first project | The `TURTLE_SPEC.md` project, in `turtle/`. |
| OI-4 other large models | Not now. Take it up after the turtle project is complete. |
| OI-6 Claude worker on the subscription | Works: a Sonnet worker ran headless on the subscription sign-in. Its cost against plan limits is not measured, so use Claude routes sparingly and record when you do. |
| Swap | Jim enlarged the swap file to 32 GB after the night run. With both models loaded and idle, 9 GB of it was in use and 108 GB of RAM was reported available. |

## Supervisor work still owed

- **Escalation notes do not yet meet DOC-3.** The note the supervisor writes for the `jim` route gives the goal and the failed attempts. DOC-3 also wants, in order: the decision or action needed from Jim, the part of Appendix A where the problem sits, what was tried and ruled out, and the files to open first. Appendix A.5 has the mapping from a failed check to a part and its files. Propose this change in your plan, with a scripted test that forces an escalation and checks the four items. Your own escalations to Jim in chat must follow DOC-3 from the start.

## Questions to put to Jim in your plan

1. **How `turtle` relates to git.** The supervisor needs a git repository with at least one commit, and it makes a git worktree (a second checkout of the same repository) for every attempt. The outer repository has one commit and everything else untracked. Two ways:
   - Make `turtle` its own git repository inside this one, and list `turtle/` in the outer `.gitignore`. Tasks, branches and the first commit stay inside `turtle`. I recommend this; it needs Jim's consent to the first commit there.
   - Commit the outer repository and run the supervisor at its root with tasks limited to `turtle/**`. Every worktree then carries the whole repository.
2. **Milestones.** `TURTLE_SPEC.md` leaves the Lua API and the libraries to the implementer. Those are design decisions, so they are yours to propose and Jim's to approve before workers start (ROLE-3). `docs/PLANNING-LOOP-DRAFT.md` is an unapproved draft of a planning loop; you may propose using it in a light form (milestones with exit criteria, tasks that name the requirement they serve).

## Servers (layout B)

Both were started on 2026-11-22 after the swap change. Check each with `curl -s localhost:PORT/v1/models`; a loaded model shows `"status": {"value": "loaded"}`.

| Port | Model id | Cards | Config |
| --- | --- | --- | --- |
| 8082 | `qwen3.6-35b-a3b-ud-q4_k_xl` | RTX 4090 | `/mnt/win_f/llms/Strata/terminal/strata-qwen36-ud-q4_k_xl.json` |
| 8080 | `qwen3.8-flash-next-unsloth-q8_0` | the two Ada cards plus RAM | `~/programming/push-my-buttons/serving/strata-q8-ada.json` |

To start one, from `/mnt/win_f/llms/Strata/terminal`:

```bash
.venv/bin/python serve/server.py --engine strata --config <config> --port <port>
```

- The fast model loads in about 1 minute. The large model took about 3 minutes during the night run and between 5 and 10 minutes on 2026-11-22 when its file was no longer in the disk cache; the server prints "still starting" until it is ready.
- Stop a server by sending SIGTERM to its `serve/server.py` process and to the `engine/strata` process beside it. Do not use `pkill -f` with a pattern that also matches your own command line.
- Strata writes per-request speeds to the `log` path in its config, not to standard output.
- Do not run `./setup.sh` in the Strata directory to start a server; it now knows two models and may pick either.

## The supervisor

```bash
cd <project>                                       # a git repository with at least one commit
~/programming/push-my-buttons/bin/lw init          # writes .lw/project.toml, records the regression baseline
# write .lw/tasks/<id>.toml and, for tests you supply, .lw/tasks/<id>.files/<path>
~/programming/push-my-buttons/bin/lw run <id> ...  # exit 0 only if every task passed
~/programming/push-my-buttons/bin/lw status
~/programming/push-my-buttons/bin/lw query --route fast --kind feature
```

- A task file needs `goal`, `allowed` (glob patterns) and `acceptance` (commands). `kind` and `routes` are optional. Files under `<id>.files/` are copied into the working copy and the worker may not change them; put the acceptance tests there. Examples: `~/programming/lw-sample-tally-b/.lw/tasks/`.
- For layout B, `.lw/project.toml` needs the block below and `routes = ["fast", "local", "sonnet", "orchestrator", "jim"]`. `~/programming/lw-sample-tally-b/.lw/project.toml` shows it.

  ```toml
  [models.fast]
  base_url = "http://localhost:8082"
  model = "qwen3.6-35b-a3b-ud-q4_k_xl"
  ```

- Passing work lands on branch `lw/<task>-a<N>` and waits for your review against the goal. The outcome file says `review: close` for one task in five. You merge reviewed work into an integration branch, never `main`.
- Failed attempts leave a patch and gate logs in `.lw/runs/<task>/`. Hand-offs to you are notes in `.lw/inbox/orchestrator/`.
- The supervisor's own tests: `python3 -m pytest -q tests`. Its docstring gate: `/mnt/win_f/llms/build-bench/target/release/ruff check .`

## What is new about a Rust project

The supervisor has only run Python tasks so far. Expect to adjust these, and tell Jim what you changed.

- **Cargo cannot fetch crates inside the worker sandbox.** Workers and gate commands may write only to the working copy, `/tmp` and Claude Code's state, and Cargo's default home `~/.cargo` is read-only there. Measured on 2026-11-22: a build that needs a new crate fails with "Read-only file system"; the same build with `CARGO_HOME=/tmp/lw-cargo-home` succeeds. Workers and gates inherit the environment of `lw run`, so set it there:

  ```bash
  CARGO_HOME=/tmp/lw-cargo-home ~/programming/push-my-buttons/bin/lw run <id>
  ```

  `/tmp` is cleared on reboot, so the crates download again afterwards.
- **Every attempt builds from scratch**, because each working copy has its own `target` directory. A vendored Lua build adds a C compile. If gates get slow, `CARGO_TARGET_DIR` under `/tmp` shares one build cache between attempts; that is untested, and two attempts running at once would contend for it.
- **`fail_line` in `project.toml` is a pytest pattern.** For `cargo test`, failing tests print as `test <name> ... FAILED`, so something like `^test .* \.\.\. FAILED$` is needed for the regression comparison. Untested.
- **`max_changed_lines` is 400 and `gate_timeout_s` is 900.** New Rust modules can exceed 400 lines; keep tasks small or raise the limit per project.
- **Warnings count.** `TURTLE_SPEC.md` section 5 wants `cargo build` and `cargo test` free of warnings; make that a gate command.
- **Documentation gates.** `docs/COMMENTING.md` section 8 gives the Rust and Lua linter commands. `lua-language-server` is not installed, so the Lua gate cannot run until it is; installing it without `sudo` needs no approval (SAFE-6).
- **Interactive behaviour cannot be gated.** Raw-mode input, terminal restore and hot reload on a live terminal need Jim at a terminal, using the checklist in section 6 of `TURTLE_SPEC.md`. The smoke mode (`--steps N`) and `cargo test` are what workers can be held to.
- Toolchain: `cargo 1.100.0` at `~/.cargo/bin/cargo`. Kata 0.23.0 is installed for issue tracking but not evaluated; its database defaults to `~/.kata`, which Jim has not approved as a write path.

## What is known about the two local models

Small samples (3 to 12 runs per cell), Python tasks only.

| | Fast model (port 8082) | Large model (port 8080) |
| --- | --- | --- |
| Idle decode | 125 tokens/s | 41 tokens/s |
| Ten small tasks | 10 of 10 in 4 min 14 s | 10 of 10 in 13 min 07 s |
| Harder task with a 20,700-token first request | 7 of 12 | 9 of 9 |

- The fast model's failures were runs stopped without a fix, which the supervisor detects and passes to the next route.
- No real model failure has gone through the escalation yet; only scripted tests have. Watch the first real one closely.
- Both models were loaded together but only one worked at a time. Two workers at once is not measured.

## Things that cost time once

- In Claude Code's stream output one model turn arrives as several `assistant` events. Count turns by message id.
- zsh does not split an unquoted variable into arguments. Use an array.
- A killed worker writes no result line, so its turn and token counts are zero in the records.
- A restrictive tool list made workers thrash after their fix. Give them `Bash`; the sandbox is what confines them.
- A worker once solved a task by diffing against a library copy elsewhere on disk. Workers can read the whole file system, so say in the task what sources are off limits.

## Other state

- Generated sample projects `~/programming/lw-sample-tally`, `-qwen36` and `-b` are examples only and can be deleted once you no longer need them.
- `ruff.toml` exempts test functions from docstring rules; Jim has not yet said whether he accepts that.
- Whether `results/` belongs in git is undecided.

## First step

Read the files above, then give Jim a plan: answers needed on the two questions, proposed milestones for the turtle project with exit criteria, the first milestone's tasks, and the supervisor settings you would change for Rust. Wait for his go-ahead.
