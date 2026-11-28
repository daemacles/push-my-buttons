# PushMyButtons

A system in which a Claude Code session, the *orchestrator*, plans and reviews software work, and models served on your own machine do the routine coding as *workers*. A program with no model in it, the *supervisor* (`bin/lw`), gives each written task to a worker in an isolated copy of the project, checks the result with fixed commands, and passes a failed task to a more capable route.

This file says how to do the usual things. It grows with the system: each step of `docs/PLAN-PHASE-STEPS.md` adds its commands here. What the system must do is in `SPEC-local-worker.md`; how it is built is that file's Appendix A.

A *project* below is a git repository that has a `.lw/` directory, such as `test-projects/turtle-1/`. Run the `lw` commands from the project's directory, or from anywhere with `bin/lw --project DIR ...`.

## See what is going on

**Which tasks are in flight and which are queued**

```bash
cd ~/programming/push-my-buttons/test-projects/turtle-1
```

```bash
../../bin/lw queue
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

Measurement runs and review tasks are left out and counted in the last line; `../../bin/lw queue --all` lists them too. `../../bin/lw ready` prints only the names of the tasks that can start, one per line.

A task is queued behind another by a `needs` entry in its task file, `.lw/tasks/<task>.toml`. `lw run` refuses a task whose needs are not merged.

Work that is not a task of a project, such as a decision that waits for you, is in `WORK_QUEUE.md` at the top of this repository. The orchestrator keeps it by hand.

**Keep the queue in a file**

```bash
../../bin/lw queue --write ../../WORK_QUEUE.md
```

It writes the same list, as Markdown, between two marker lines of the file and leaves everything else in the file alone. The file must already hold the two lines, with the name of the project's directory in them:

```
<!-- lw:queue turtle-2 begin -->
<!-- lw:queue turtle-2 end -->
```

Writing twice changes nothing, and several projects can each have a region in one file. No file has these markers yet; `WORK_QUEUE.md` gets them when `test-projects/turtle-2` starts.

**Watch a worker think**

```bash
python3 ~/programming/push-my-buttons/bin/lw_follow.py ~/programming/push-my-buttons/test-projects/turtle-1 --task TASK
```

It prints the worker's thinking, tool calls and results as they are written, with the speed of each turn. It only reads.

**What happened to each task**

```bash
../../bin/lw status
```

One line per task that has run: its state, who it waits on, and the result of every attempt by route.

**What the reviews found**

```bash
../../bin/lw reviews
```

The review log as a table, then how many reviewed tasks had a defect that every check passed, and the defects by kind.

**How each route has done**

```bash
../../bin/lw query --purpose project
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

**Inspect Kata for a project's tickets**

Kata is an issue tracker with a command line. Its database for this system is at `/mnt/win_f/llms/kata`, not in your home directory, so every shell that uses it needs this first:

```bash
export KATA_HOME=/mnt/win_f/llms/kata
```

Without it Kata reads and writes `~/.kata`, which this system does not use.

A project keeps a ticket per task in Kata when its `.lw/project.toml` says so:

```toml
tracker = "kata"

[kata]
home = "/mnt/win_f/llms/kata"
project = "my-project"
```

Then, from the project's directory:

```bash
../../bin/lw sync
```

It makes one ticket for each task file, links a task to the tasks it needs as blockers, and makes each ticket show its task's state. It prints what it changed, or `nothing to change`. The first run binds the directory to the Kata project: it writes a file `.kata.toml` there and adds a line to `.gitignore`. `../../bin/lw ready` runs the same sync and then prints the tasks that Kata offers as ready.

How a ticket shows a task's state:

| Task | Ticket |
| --- | --- |
| Running | Open, owned by `lw-supervisor` |
| In review | Open, label `passed` |
| Accepted | Open, label `accepted` |
| Handed off, interrupted or rejected | Open, label `needs-review`, with a comment that says what it waits on |
| Merged | Closed, with the merged commit as evidence |
| Ready or blocked | Open, no label; Kata hides a blocked one from `kata ready` |

The task and outcome files stay the record. When Kata is down a run goes on and prints a warning, and the next `lw sync` puts the tickets right.

No real project uses this yet: the first will be `test-projects/turtle-2`. So far it is proved by scripted tests against a real Kata. What you can look at now is the throwaway project of the evaluation, `pmb-kata-eval`, with ten sample tickets. These commands were run on it on 2026-11-27:

```bash
kata list --project pmb-kata-eval
```

```bash
kata ready --project pmb-kata-eval
```

```bash
kata list --project pmb-kata-eval --label needs-review
```

```bash
kata show --project pmb-kata-eval rtda
```

`list` shows the open tickets with owner and labels, and `--status closed` the finished ones. `ready` shows the open tickets that no open ticket blocks. `show` prints one ticket with its comments; `rtda` is a ticket's short name, as `list` prints it. Inside a directory that is bound to a project, which has a `.kata.toml`, the `--project` part is not needed.

Kata also has `kata tui`, a browser in the terminal, and `kata ui`, a web page. Neither has been tried here yet.

The first Kata command starts a small background program, the daemon, which stays until `kata daemon stop`.

## Check a project's plan

A project can keep its plan as two files that are checked: `.lw/requirements.toml`, which gives each requirement an ID and quotes the words of the spec it stands for, and `.lw/milestones.toml`, which lists the milestones in order with their state, exit criteria and requirement IDs. The spec itself is not edited. The form of both files is at the top of `lw/plan.py`.

```bash
../../bin/lw plan check
```

It prints one line per fault and exits 1 when there is any: an ID used twice, words that are no longer in the spec, a milestone with no exit criterion or with an unknown requirement, states out of order, a plan file that git does not track, a milestone table that is out of date. A clean plan prints `plan ok: N requirements, M milestones`.

```bash
../../bin/lw plan render
```

It writes the milestone table into the file that `milestones.toml` names as `document`, between the lines `<!-- lw:milestones begin -->` and `<!-- lw:milestones end -->`.

**Trace the current milestone**

```bash
../../bin/lw trace
```

It checks the milestone whose state is `current`, or the one named with `--milestone ID`: every requirement of it must be served by a task, and named by a test of such a task. A task belongs to a milestone through `milestone = "M1"` in its task file and serves requirements through `serves = ["R-1"]`. A test names a requirement when the ID stands in a file of the task's `.files/` directory. A requirement marked `check = "hand"` in `requirements.toml` is one a person validates: it needs a task and no test. A clean trace prints `trace ok: ...`; otherwise one line per gap and exit status 1. `lw run` refuses a task whose milestone does not trace.

**Triage a finding**

Something unexpected found in testing is either a defect in the work or a gap in the spec.

```bash
../../bin/lw triage defect TASK --title "..." --text "..."
```

It writes a draft task, `TASK-d1`, linked to the task the defect was found in. A draft shows in the queue as `Draft` and cannot run until the orchestrator has given it allowed paths and acceptance commands and removed `draft = true`.

```bash
../../bin/lw triage amendment --title "..." --text "..." --requirement R-1 --scope
```

It records a proposed amendment to the spec in `.lw/amendments.toml` and in the project's decisions file. With `--scope` the change alters what is to be built: a note for you is written to `.lw/inbox/jim/`, and every task that serves a named requirement is held back, shown as `Blocked` in the queue, until you answer:

```bash
../../bin/lw triage answer A-1 approve --note "..."
```

or `decline`. A review that records a defect of the kind `task gap` proposes an amendment by itself.

No real project has these files yet. The commands of this section were run by hand on throwaway projects on 2026-11-27, and `test-projects/turtle-2` will be the first to use them.

## Run a task

The orchestrator does this; you can too.

```bash
../../bin/lw run TASK
```

It exits 0 only when the task passed. Passed work is on the branch `lw/TASK-aN` and is not merged. `../../bin/lw review TASK accept --note "..." --defect "KIND: TEXT"` records the review; the kinds are wrong behaviour, wrong interface, comment, unneeded code and task gap.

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
- **Using it inside an agentic workflow:** how an orchestrator session plans, traces, runs, reviews and triages with these commands. It comes after step 5.
