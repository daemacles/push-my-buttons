# PushMyButtons

A system in which a Claude Code session, the *orchestrator*, plans and reviews software work, and models served on your own machine do the routine coding as *workers*. A program with no model in it, the *supervisor* (`bin/lw`), gives each written task to a worker in an isolated copy of the project, checks the result with fixed commands, and passes a failed task to a more capable route.

This file says how to do the usual things. It grows with the system: each step of `docs/PLAN-PHASE-STEPS.md` adds its commands here. What the system must do is in `SPEC-local-worker.md`; how it is built is that file's Appendix A.

A *project* below is a git repository that has a `.lw/` directory, such as `turtle/`. Run the `lw` commands from the project's directory, or from anywhere with `bin/lw --project DIR ...`.

## See what is going on

**Which tasks are in flight and which are queued**

```bash
cd ~/programming/push-my-buttons/turtle
```

```bash
../bin/lw queue
```

It lists the project's tasks by state, each with what it waits on, and counts the merged ones:

| State | Meaning |
| --- | --- |
| Running | A supervisor run holds the task now: a worker is on it or its checks are running. |
| Ready | It has never run and every task it needs is merged. It can be started. |
| Blocked | A task it needs is not merged yet. The line says which, and that task's state. |
| In review | It passed its checks and waits for the orchestrator's review. |
| Accepted | The review accepted it; it is not yet merged into the checked-out branch. |
| Handed off | No route passed it. It waits for the orchestrator or for you; the line names the last failed check. |
| Interrupted | Its run was stopped by hand. |
| Rejected | The review rejected the work. |

Measurement runs and review tasks are left out and counted in the last line; `../bin/lw queue --all` lists them too. `../bin/lw ready` prints only the names of the tasks that can start, one per line.

A task is queued behind another by a `needs` entry in its task file, `.lw/tasks/<task>.toml`. `lw run` refuses a task whose needs are not merged.

Work that is not a task of a project, such as a decision that waits for you, is in `WORK_QUEUE.md` at the top of this repository. The orchestrator keeps it by hand.

**Watch a worker think**

```bash
python3 ~/programming/push-my-buttons/bin/lw_follow.py ~/programming/push-my-buttons/turtle --task TASK
```

It prints the worker's thinking, tool calls and results as they are written, with the speed of each turn. It only reads.

**What happened to each task**

```bash
../bin/lw status
```

One line per task that has run: its state, who it waits on, and the result of every attempt by route.

**What the reviews found**

```bash
../bin/lw reviews
```

The review log as a table, then how many reviewed tasks had a defect that every check passed, and the defects by kind.

**How each route has done**

```bash
../bin/lw query --purpose project
```

Attempts, passes, first-pass yield, time and tokens per route and kind of task, as JSON. `--route` and `--kind` narrow it.

**Whether the model servers are up**

```bash
curl -s localhost:8082/v1/models
```

```bash
curl -s localhost:8080/v1/models
```

Port 8082 is the fast model and 8080 the large one. A loaded model shows `"status": {"value": "loaded"}`. `curl -s localhost:PORT/settings` shows the sampling settings. Starting and stopping a server: `SPEC-local-worker.md`, section 2.

**Inspect Kata for the project's tickets**

Not yet. No project is bound to Kata today, so it holds no ticket of this system. Step 4a of the plan evaluates Kata and step 4b lets a project keep its task state there; the commands to list and open tickets are written here in that step, once they have been run.

## Run a task

The orchestrator does this; you can too.

```bash
../bin/lw run TASK
```

It exits 0 only when the task passed. Passed work is on the branch `lw/TASK-aN` and is not merged. `../bin/lw review TASK accept --note "..." --defect "KIND: TEXT"` records the review; the kinds are wrong behaviour, wrong interface, comment, unneeded code and task gap.

## Where things are

| To find | Open |
| --- | --- |
| What the system must do, and how it is built | `SPEC-local-worker.md` |
| The steps that are being built now | `docs/PLAN-PHASE-STEPS.md` |
| Every measurement, with date and conditions | `MEASUREMENTS.md` |
| What the orchestrator has queued and waits on | `WORK_QUEUE.md` |
| A project's tasks, outcomes, records and transcripts | `<project>/.lw/` |
| The supervisor's behaviour, case by case | `tests/test_supervisor.py` |

## Not written yet

- **Setting PushMyButtons up for any repository**, outside this one: comes with step 5 of the plan (`lw init --template`, `lw doctor`).
- **Using it inside an agentic workflow:** how an orchestrator session plans, traces, runs, reviews and triages with these commands. It comes after steps 1 to 3, when those commands exist.
