# Claude-orchestrated local coding worker on the T7920: Functional spec (draft 38)

Jim wants to do software projects on his Dell T7920 workstation with a Claude Code session as the orchestrator and a locally served open-weights model doing the routine coding. You are that orchestrator session. This spec tells you what the system must achieve, what is built and measured, and what is still open. It replaces a long design conversation you cannot see.

**Status:** Draft: open issues remain (section 8).\
**Owner:** Jim · **Date:** 2026-11-27\
**Distilled from:** LLM learnings --> local coding agent chat, through turn 12 ("Clarifications: workers can and may access the network…"); the Claude doc "Proposal: Claude-orchestrated local coding agent on the T7920" (rev 44). Kept current by the orchestrator since draft 7.

**How to read this spec**
- Must / should / may: RFC 2119 senses.
- Requirement IDs: cite them in your work so it can be checked against this spec.
- Units: speeds are tokens per second; times are seconds unless a unit is given. Memory and disk figures are quoted as the reporting tool printed them.
- Priorities: when requirements conflict, decide in this order: (1) path and approval rules, (2) correctness of merged work, (3) Jim's attention, (4) share of work done locally, (5) cloud-token use, (6) speed.
- Where things are: requirements in section 3; the system as built in Appendix A; the dated record of every measurement in `MEASUREMENTS.md`.
- Terms:
  - *Orchestrator* = you, a Claude Code session on the Fable model of Jim's Claude Max plan.
  - *Supervisor* = a deterministic program, with no model inside, that launches workers and checks their output.
  - *Gate* = an automated pass/fail command.
  - *Worker* = a separate headless agent process that edits code for one task.
  - *Local worker* = a worker whose model is served on this machine.
  - *Claude worker* = a worker on a lower-tier Claude model.
  - *Route* = where a worker's requests go: one of the local model servers or a Claude model.
  - *Fast model*, *large model* = the two locally served models of the serving layout in section 2.
  - *First-pass yield* = the share of tasks that pass all checks on the first attempt.
  - *Escaped defect* = a defect that passed every check and was found later.

## 0. How to work

- HOW-1. You MUST work in small steps. Before each deliverable in section 7, show Jim a short plan and wait for his go-ahead. Do not start the next deliverable without it. A single command or a quick look needs no plan. Jim's go-ahead for a deliverable or a project milestone also covers the downloads it needs that take no `sudo`, and its commits on branches other than `main`; do not ask again for those.
- HOW-2. You MUST run commands and read results yourself. Do not ask Jim to copy and paste output you can obtain.
- HOW-3. When you need Jim to do something, you MUST say why, give exact steps for Kubuntu, and give a fill-in reply template.
- HOW-4. Jim is an experienced systems programmer (C++, CUDA, Rust, Python, robotics, computer vision) with little machine-learning background and little Claude Code experience. Explain ML and Claude Code terms the first time you use them, and give the practitioner's term for ideas he describes informally.
- HOW-5. You MUST report measured results as measured and estimates as estimates.

## 1. Purpose and scenarios

Jim's time should go to requirements, system design and validation. It should not go to relaying prompts and outputs between tools. The capable Claude model makes high-level decisions; routine coding goes to a model on his own hardware, or to a lower-tier Claude model when the local one cannot do it. The system must keep the local model on track with checks, and detect by itself when the orchestrator or Jim has to step in.

The governing rationale: a local model is cheap but unreliable, so its work is trusted only after an automated check with a clear pass/fail result. Cloud tokens are limited by Jim's plan, so they are spent on judgement, not on reading transcripts.

Scenarios the finished system must serve:
- S1. A new project that starts from a short written spec.
- S2. An existing repository that Jim joins part-way through.
- S3. Unattended batches of routine tasks, with Jim reviewing results afterwards.

## 2. Given facts

The state on 2026-11-27. A figure is measured on this machine unless it is marked as stated or as an estimate. This section holds what the rest of the spec relies on. The record behind each figure, with its date and conditions, is `MEASUREMENTS.md`.

**Machine**
- Dell Precision T7920, Kubuntu 26.10. It also dual-boots Windows 11; Windows is out of scope.
- 2 × Intel Xeon Platinum 8168 (24 cores each).
- RAM: 12 × 16 GB plus 12 × 8 GB modules (288 GB nominal), every slot filled, 2666 MT/s configured. `free -g` reports a total of 277. Two NUMA nodes: 143,454 MB and 140,983 MB.
- GPUs: 1 × RTX 4090 (24,564 MiB), 2 × RTX 4000 Ada Generation (20,475 MiB each). The RTX 4090 drives the monitors.

**Directories**
- Your working directory: `$HOME/programming/push-my-buttons`.
- `/mnt/win_f/llms`: a 2 TB Samsung 990 Pro NVMe, home of models, runtimes and tools. Its free space changes with every download and is managed under STO-2.
- `/mnt/coldstorage/llms`: a WD Gold hard disk. For models moved off the NVMe.

**Software**
- Claude Code 2.1.330. Jim's plan is Claude Max, which includes the Fable model (stated by Jim on 2026-11-22).
- Strata (https://github.com/Niko1221/Strata), git main at 6e38f588, in `/mnt/win_f/llms/Strata`. It serves both models of the layout below and offers the Anthropic Messages API at `/v1/messages`, which is why Claude Code can use it unchanged. It appears not to reject a request that names a wrong model (inferred from one log), hence SEP-3.
- llama.cpp: Unsloth's build b12631 in `~/.unsloth/llama.cpp`, and upstream b12733 under `/mnt/win_f/llms/llama.cpp-builds/upstream`. Used only to measure other models; the commands are the scripts `serving/llama-*.sh`.
- `lua-language-server` 3.19.2 in `/mnt/win_f/llms/tools/lua-language-server`, part of the first project's gate.
- LM Studio 1.2.2 is installed and not used. Kata 0.23.0 is installed (stated by Jim on 2026-11-22). It was evaluated on a throwaway project on 2026-11-27 and did what the planning loop needs of it; no project keeps its task state there yet (PLAN-4). Its database for this system is `/mnt/win_f/llms/kata`, chosen with the environment variable `KATA_HOME`; without the variable Kata uses `~/.kata`, which is outside SAFE-1.
- A Hugging Face read-only token exists. Jim keeps it; it is deliberately not in this file (STO-3).

**Serving layout**
Jim chose this layout on 2026-11-22: a small fast model on the RTX 4090 as the first route and a large model on the two Ada cards plus RAM as the second. It is called layout B; layout A is one model spread over all three cards and RAM. Evidence: `RECOMMENDATION-OI-1.md` and `RESULTS-2026-11-22.md`.

| Route | Model | Where | Port | Context, tokens | Config |
| --- | --- | --- | --- | --- | --- |
| `fast` | Qwen3.6-35B-A3B at 4-bit, id `qwen3.6-35b-a3b-ud-q4_k_xl` | RTX 4090; 23.6 of 24.6 GB with the desktop running | 8082 | 122,880 | `serving/strata-qwen36-4090-120k.json` |
| `local` | Qwen3.8-Flash-Next at 8-bit, id `qwen3.8-flash-next-unsloth-q8_0`, file about 188 GB | both Ada cards plus RAM | 8080 | 131,072 | `serving/strata-q8-ada.json` |

- To start a server, from `/mnt/win_f/llms/Strata/terminal`: `.venv/bin/python serve/server.py --engine strata --config <config> --port <port>`. Do not run `./setup.sh` there: it knows two models and may pick either. The fast model loads in about 1 minute, the large one in 3 to 10.
- To check a server: `curl -s localhost:PORT/v1/models` shows the model id with `"status": {"value": "loaded"}` and the context size.
- To stop a server: send SIGTERM to its `serve/server.py` process and to the `engine/strata` process beside it.
- Logs: the orchestrator sends a server's output to `runs/servers/<port>.out`. Strata writes per-request speeds to the `log` path of the config.
- Sampling: a worker's request names no sampling values, so the server's shared settings decide them. Both servers hold temperature 0.6, top_p 0.95 and reasoning effort high; top_k is 20 on the fast server and 30 on the large one. Jim set 0.6 on 2026-11-27; the temperature was 0.1 from 2026-11-23, which is what milestones 3 to 5 of the first project ran at, and no task of the large model has run at 0.6. They are kept in the `.shared-settings.json` file beside each config, and `GET /settings` shows them. The fast model's own presence penalty of 1.5 still applies.
- The fast model's context is being adjusted from run to run (OI-7). The context a route's workers are told, `context_tokens` in a project's settings, must stay below what the server holds.
- The monitors use memory of the RTX 4090 (OI-5).

**First project**
- The terminal grid-world engine specified in `TURTLE_SPEC.md`, chosen by Jim on 2026-11-22. It is a toy: an end-to-end example to exercise this system while it is built. The system is the purpose. Jim has a reference implementation of the same project and will measure this build against it once the system is complete. It is in `test-projects/turtle-1/`, a git repository of its own that the outer `.gitignore` excludes. Jim moved it there from `turtle/` on 2026-11-27 and froze it: no further change to it for now. The dated blocks of `MEASUREMENTS.md` and the paths stored in its attempt records still say `turtle/`. `test-projects/turtle-1/SPEC.md` is the copy of `TURTLE_SPEC.md` that the project is built and tested from. Its plan is `test-projects/turtle-1/MILESTONES.md`, six milestones.
- Milestones 1 to 3 are on its `main`. Jim validated milestone 3, the interactive terminal mode, by playing `examples/simple_room.lua`, and approved its merge on 2026-11-25. Milestone 4, hot reload and the error box, and milestone 5, the sample worlds `examples/life.lua` and `world.lua`, are on its `main` too: Jim approved their merge on 2026-11-27, and `integration` is level with it. His hand tests of both are part of milestone 6, acceptance and measurements, where he runs all of section 6 of `test-projects/turtle-1/SPEC.md`.
- 27 tasks so far. 24 passed on a local route, 1 on Sonnet, and 2 were finished by the orchestrator from the large model's last attempt.
- Every task names one file that workers must not read. By Jim's choice it is enforced by task text alone, and the project's `hidden` list is empty. The tool inputs of every transcript are searched for the file's name after each milestone; none has named it.

**What the measurements have shown**
Each finding is small-sample. The conditions are in the block of `MEASUREMENTS.md` named in brackets.
- **The local models do the routine coding.** Of 80 recorded attempts at the first project's own tasks 42 passed, 40 of them on locally served models. Milestone 1 needed no Claude worker; milestones 3 to 5 used none. In milestone 4 the large model passed all five of its attempts and the fast model one of three; both of its failures were on a unit test the worker wrote itself and never ran with the whole suite. In milestone 5 the fast model passed two of the three tasks at its first attempt; on the third it was stopped for repeating one call, and the large model passed it at its second attempt. [milestones 1 to 5]
- **First-pass yield by route.** Over the first project's 27 tasks the fast model passed 13 of the 21 it was given at its first attempt and the large model 8 of 14. Under the present conditions, in milestones 3 to 5, the figures are 4 of 8 and 7 of 10. Review found 29 defects in the 14 merged tasks the fast model wrote and 12 in the 10 the large model wrote. The fast model's passing attempts took a median of 11 minutes and the large model's 27. The table by kind of task is in the block. [milestone 6]
- **Passing every check is not being right.** 18 of the 26 merged tasks had at least one defect that no check caught; the orchestrator fixed each before or after merging. `lw reviews` also lists seven measurement runs that were not merged, six of them with such a defect, and so prints 24 of 33. This is the escaped-defect figure SAFE-7 waited for; Jim relaxed the rule on 2026-11-27 with it before him. The orchestrator's review is not complete either: of the 14 defects of milestone 4 it found 10, and the large model's review tasks found the other 4 afterwards. Before each task of milestone 5 the orchestrator broke its own solution in 27 to 76 ways and saw the supplied tests catch them; 3 wrong behaviours in the workers' solutions still passed every test, and `docs/TESTING.md` says why. [milestones 1 to 5]
- **The large model finds defects as a reviewer and the fast model does not.** Each reviewed five pieces of passed work from a fresh context, with the task text, the code, the tests and the library reference. Of 18 defects the orchestrator had found in them, the large model reported 13, all 7 wrong behaviours among them, and the fast model reported 1 and no wrong behaviour. The large model also found 4 defects in merged code that the orchestrator had missed, and stated nothing false. One of its reviews takes 29 to 72 minutes. Jim allowed such reviews of the fast model's passes on 2026-11-26 (ROLE-5). A review task has to say that the code may be clean and when to write the report: without that the large model searched for a defect it supposed was planted, and 2 of 5 reviews ended with no report. In milestone 5 it reviewed the fast model's two passes: it reported 6 of the orchestrator's 8 defects, missed both wrong behaviours, added 2 true findings and stated nothing false. A review needs a longer limit than a coding attempt: run on the coding route, one ended twice at 45 minutes with no report, and it then took 61 minutes. [milestones 4 and 5]
- **The orchestrator's own faults cost more attempts than weak models did in milestones 2 and 3:** a stall limit that stopped workers still reading, an acceptance test that was not linted, an acceptance check no correct program could meet, and a task text that left out an existing test. CHK-10 follows from these. [milestones 2 and 3]
- **Library documentation decides for the fast model.** With built documentation of the project's libraries it passed 2 of 2 benchmark runs on the first attempt; without it, 0 of 4 attempts. The large model passed either way. [reruns]
- **Sampling.** Milestones 1 and 2 ran at the model cards' temperature of 1.0; everything on layout B since runs at 0.1. The effect was not measured apart from other changes. Removing the fast model's presence penalty showed no gain. In milestone 4 the fast model repeated itself in long thinking turns in 11 of 14 attempts at 0.1, in none of 4 at 1.0, where its three failures ended at the limit of 80 turns instead, and in 1 of 3 at 0.6. The large model did so in none of 25 attempts at 0.1 and 1.0. Strata's loop recovery was switched on for the run at 0.6 and never fired; the cause is not found. On three tasks tried once at each temperature the fast model passed 1, 1 and 2, too few to choose a temperature by. In milestone 5, at 0.1, the fast model did so in 2 of its 3 attempts and the large model in none of 6. [sampling temperature; reruns; milestones 4 and 5]
- **The fast model's speed depends on its context size.** At 65,536 tokens it wrote a 22,000-token turn at 31 tokens/s. At 131,072 it wrote about 93 tokens/s early in a conversation and 9 to 10 once the conversation was long, and failed one task twice at its time limit for that reason. At 98,304 it wrote long turns at 36 tokens/s in a short conversation and at 14 to 16 once the conversation passed 50,000 tokens. Strata stops the thinking of one reply at 24,000 of the 32,000 output tokens a worker asks for; 25 replies ran to that cap and took 9 to 32 minutes each. A lower cap would not tell a loop from work: thinking that did not repeat itself ran to the cap twice at temperature 1.0 and to 18,700 tokens at 0.1, and the shortest loop was 12,100 tokens. The cap is written into the fast server's config as `reasoning_budget_tokens`, so that it does not depend on what a worker asks for. The cap ends a loop and not the looping: in milestone 5 one attempt thought to the cap four times, 71 minutes in all, and made the same call after each of the last three until the supervisor stopped it. [milestones 3 to 5]
- **Workers compact early, and the fast server reads much of its input twice.** On the 98,304-token server the workers compacted their conversations near 55,000 to 68,000 tokens. Of 72 minutes the fast server spent reading prompts, 48 went on prompts read again from the first token: 26 because of compaction, 18.5 on plain continuations for a cause not found. [milestone 4]
- **Time per passing attempt:** on the fast model 2 to 9 minutes for a module with no library to learn and 13 to 27 minutes for one with; on the large model 15 to 30 minutes. In milestone 4, whose tasks are larger, the fast model's one pass took 81 minutes and the large model's five took 16 to 40. In milestone 5 the fast model's two passes took 5 and 39 minutes and the large model's one took 45, at the edge of its limit. [milestones 1 to 5; reruns]
- **Other models are slower and are not routes.** GLM 5.3 Flash and DeepSeek V4.1 Flash on layout A, and Qwen 3.8 Flash-Next at 5-bit on the RTX 4090, each passed the two benchmark tasks, in 46 minutes to 2 hours 41 minutes per task. Qwen 3.8 27B did not finish either task in one hour at the highest reasoning effort. `PERMUTATIONS.md` has one row per permutation and the list still to test (OI-8). [two more models on layout A; layout B permutation]
- **Two workers at once, one on each model, work.** The supervisor showed no fault in milestones 3 and 4. An attempt waits while its model is busy: 600 s once in milestone 3, and 24 to 86 minutes three times in milestone 4, where one long attempt and the review tasks held the servers. [milestones 3 and 4]
- **A build beside the models costs little.** A 96-job Rust build slowed the large model by about 7% with both models loaded. Swap, 8 GB, was full with both models loaded. [`RESULTS-2026-11-22.md`, D2]
- **Electricity.** At $0.12 per kWh, set by Jim, an attempt cost half a cent to 11 cents on layout B, 23 cents for one that ran 172 minutes, and up to 24 cents on layout A. Milestone 4 with its reviews, rerun and test used an estimated 25 kWh, $2.99; milestone 5 with its reviews 4.2 kWh, $0.50. The cards, processors and memory are measured since 2026-11-25; board, drives and fans are an estimate (OI-10). A smart plug on the machine is installed since 2026-11-26; its power sensors are not enabled yet. [two more models on layout A; layout B permutation; milestones 3 to 5]
- **Claude workers.** A headless Claude worker runs on Jim's subscription sign-in with no API key. Sonnet was used for one task: 3 runs, 3.9 minutes, 1.38 million input tokens as the worker reported them. What that costs against the plan's limits is not measured (OI-6). [milestone 2; `RESULTS-2026-11-22.md`]

**Not done**
- The concurrency sweep of deliverable 6 beyond two workers.
- No real task has reached the `jim` route, and no real project has used hidden paths (SAFE-9); both are covered by scripted tests only.
- The planning loop and the issue tracker (PLAN-1 to PLAN-5) on real work: they are built and scripted, and no project has used them.

## 3. Requirements

### Roles
- ROLE-1. The orchestrator MUST own requirements-to-plan work, task decomposition, review of results and integration. It MUST NOT route those to a local model, except as ROLE-5 allows.
- ROLE-2. Routine implementation tasks MUST go to a local worker first. A task goes to a Claude worker or to the orchestrator itself only after the local route has failed its checks, or when recorded results (CHK-8) show that kind of task fails locally.
- ROLE-3. Jim decides requirements, trade-offs, scope changes and anything irreversible. The system MUST bring such a decision to him as a short question with options, and MUST NOT decide it for him.
- ROLE-4. Delegation MUST need no manual relaying by Jim. He must be able to state a requirement and later review a result.
- ROLE-5. The large model MAY review work that the fast model passed. It does so as a task of its own, from a fresh context, with the task text, the code, the tests and the library reference. The orchestrator MUST check each defect such a review reports before acting on it. The review adds to the orchestrator's own and does not replace it: the verdict recorded under CHK-7 stays the orchestrator's.

### Orchestrator and worker separation
- SEP-1. Your own session MUST keep talking to Anthropic. `ANTHROPIC_BASE_URL` and the other local-endpoint variables MUST be set only in the environment of a local worker's subprocess, never in a shell profile, a Claude Code settings file or your own environment.
- SEP-2. A local worker MUST run as a separate headless process started by a program, with its own context.
- SEP-3. Before starting a local worker, the launcher MUST confirm through `GET /v1/models` that the expected model id is present and reported as loaded, because the server does not reject a wrong name.

### Paths and approvals
- SAFE-1. You (the orchestrator session) and the supervisor MAY write only in: `$HOME/programming`, `/mnt/win_f/llms`, `/mnt/coldstorage`, Claude Code's own configuration and state directories, developer tool directories, and `/tmp`. `$HOME/.cargo` is the only developer tool directory so far; flag any other that comes up, so that Jim can add it here. Reading elsewhere is allowed.
- SAFE-2. A worker MAY write only in: its own task's working copy inside the project directory, `/tmp`, Claude Code's own configuration and state directories, and any developer tool directory the project's settings list, such as a build tool's download cache. Reading elsewhere is allowed, except as SAFE-9 says.
- SAFE-3. If an issue tracker with its own database directory is adopted, that directory is an added write path for the supervisor and the tracker's own processes only.
- SAFE-4. Each task MUST run isolated from other tasks and from the main branch, so a failed or runaway task can be discarded without loss.
- SAFE-5. A worker MUST NOT be able to change its task's acceptance tests or the supervisor's configuration.
- SAFE-6. You MUST ask Jim before any `sudo` step. Package installs that need no `sudo`, runtime downloads and model downloads need no approval.
- SAFE-7. Unattended work MUST NOT land on a project's main branch: a worker's passed work goes to its own branch, and from there to `integration` after the orchestrator's review. The orchestrator MAY merge `integration` to main without asking Jim once the integration work is complete, which means that every task of it passed its checks and was reviewed under CHK-7, the defects found are corrected, and the project's regression commands and gates pass on `integration`. It MUST tell Jim what it merged. Jim allowed this on 2026-11-27, after the escaped-defect rate of the first project was measured; before that every merge to main needed his approval.
- SAFE-8. Workers MAY use the network, through shell commands or MCP servers.
- SAFE-9. A project MAY list paths that workers must not read. The sandbox MUST hide those paths from workers and from check commands, and the supervisor MUST fail an attempt whose worker names one of them in a tool call, whatever its other checks say. Jim enters such a path in the project's settings himself; the orchestrator does not look for the file.

### Checks and escalation
These state outcomes. The mechanisms are yours to choose (section 4).
- CHK-1. A task's goal, the paths it may change, its acceptance checks and the commit its work starts from MUST be fixed in writing before its worker starts.
- CHK-2. A task MUST count as done only when its acceptance commands exit zero in the task's working copy, its regression commands show no failure that was absent from the recorded baseline, and its changes stay inside its allowed paths. A worker's own statement that it finished is not evidence.
- CHK-3. A task's acceptance tests MUST NOT be written by the worker doing that task.
- CHK-4. Every worker run MUST be bounded, and MUST be stopped when it exceeds a bound or stops making progress.
- CHK-5. Launching and checking MUST be done by deterministic code. You MUST be able to learn a task's outcome, including which check failed, without reading the worker's transcript.
- CHK-6. A task that fails its checks MUST move by itself to a more capable route, ending with Jim, and its failure output MUST go with it. Work from any route passes the same checks.
- CHK-7. Passing work MUST still be compared with the task's goal before it is merged, because tests can pass while the change is wrong. Enough passed work MUST be examined closely to estimate the escaped-defect rate. The verdict of each review and every defect it found MUST be recorded with the task's outcome.
- CHK-8. The system MUST record the route, outcome, turns, wall time and token counts of every attempt, and MUST use that record to stop sending a kind of task to a route that keeps failing it.
- CHK-9. Routing SHOULD rest on first-pass yield measured on Jim's own tasks, per project and per kind of task, not on published benchmark scores.
- CHK-10. A task and its tests MUST agree with each other and with the project's existing tests before a worker starts. The orchestrator MUST search the existing tests for behaviour the task changes and name them in the task text. An acceptance test MUST pass the project's lints, and each of its checks MUST be one that a correct solution can meet: a limit in a check is set from the best solution the orchestrator can state, not from a wasteful one.

### Models and storage
- MOD-1. A coding model SHOULD run at 8-bit quantization where it fits, unless a measured comparison on Jim's tasks shows a lower-precision build is as reliable. Jim's concern is that lower precision produces more small syntax errors over long coding runs. He accepted the 4-bit fast model as the first route on 2026-11-22, with the 8-bit large model behind it.
- MOD-2. Any choice of model, quantization, runtime or GPU layout MUST be judged by measurement on this machine (decode speed, prefill speed, first-pass yield), and the measurement recorded with its date, layout and command.
- STO-1. Model and runtime downloads MUST go under `/mnt/win_f/llms`, in a directory structure of your choosing, with symlinks from there to wherever a tool expects them. Developer tools installed without `sudo` go under `/mnt/win_f/llms/tools/<name>`, and a project's gate script refers to them by absolute path.
- STO-2. Free space on the NVMe MUST be checked before every download and managed: when a download would not fit with room to spare, models that no running route uses MUST first be moved to `/mnt/coldstorage/llms`, and the move reported to Jim. Free space is read from the machine when needed and is not recorded in this spec.
- STO-3. The Hugging Face token and any other credential MUST NOT be written into a repository, a results file or a command recorded in one.

### Software and licences
- LIC-1. Apart from Jim's paid Claude plan, every component MUST be open-source or free of charge.
- LIC-2. No project is commercial at present. If that changes, the licence of Qwen3.8-Flash-Next (Qwen Community License) MUST be re-read before further use.

### Documentation and escalation
- DOC-0. This spec states requirements, the facts they rest on, and the system as built. A dated measurement, a milestone report or a history of changes MUST go to `MEASUREMENTS.md` or to the project's own records, and the spec states only the finding. State that changes from day to day, such as free disk space, is not recorded here; the spec states the rule for checking it. Section 8 lists only issues that are open; when one is settled, its answer is written into the section it concerns and the issue is removed.
- DOC-1. The spec MUST contain an architecture overview that a reader can follow without reading code: the parts, what each is responsible for, the data and control flow between them as diagram(s), and which parts are built, drafted or missing. Each part MUST name the file or directory to open for more detail. The overview is Appendix A.
- DOC-2. A change to the system's parts, flows or status MUST update the overview and its "last updated" line in the same piece of work. A milestone MUST NOT be reported as passed while the overview is out of date.
- DOC-3. Anything escalated to Jim MUST state, in this order: the decision or action needed from him; the part of the architecture overview where the problem sits, by its name there; what was tried and ruled out; and the files to open first, most useful first. It MUST be readable without the chat that produced it.
- DOC-4. The repository MUST have a `README.md` at its top level that says how to do the usual things, starting with how to see which tasks are in flight and queued and how to inspect the issue tracker for a project's tickets. A piece of work that adds something a person can use MUST add it to the README in the same piece of work. When the system is complete the README MUST also say how to set the system up for any repository and how to use it inside an agentic workflow.

### Feedback on the working conditions
- META-1. At every milestone report, and whenever Jim asks, you MUST report what in the working conditions held the work back. The report MUST list:
  - each rule, file permission, sandbox limit or missing tool that blocked or slowed a step, with what it cost;
  - each workaround you used where a direct approach was closed to you, with what the direct approach was;
  - for each of those, the change to a rule, permission or tool that would have removed it, as a proposal for Jim.

  You MUST NOT make such a change yourself. When there is nothing to list, the report MUST say so. The same applies to what workers ran into, as far as their transcripts and failed checks show it.

### Planning and tracking
PLAN-1 to PLAN-5 complete the system. They are built since 2026-11-27 and proved by scripted tests; their use on real work begins with `test-projects/turtle-2` (A.1). They were held back until milestones 4 to 6 of the first project were done, which they are since 2026-11-27, so the heading's "do not build yet" now means: not before Jim has approved a plan for them (HOW-1). Until they are built the orchestrator does this work by hand (A.1). They are built by Claude alone, by Jim's decision of 2026-11-27: the orchestrator plans and reviews each step and gives the coding to a Sonnet subagent of its own session, and no local worker is used on this repository. ROLE-2 does not apply to this work. The reason is measured: a worker's sandbox cannot start a sandbox, so most of the supervisor's tests fail inside it. Local workers are used again when the first project is rebuilt as `test-projects/turtle-2`.
- PLAN-1. Each project keeps in git: a spec with stable requirement IDs, an ordered list of milestones with exit criteria, and a record of design decisions.
- PLAN-2. Only the current milestone is decomposed into tasks, with dependencies between them, and every requirement in it traces to a task and a test.
- PLAN-3. Something unanticipated found in testing becomes a new task if it is a defect, or a proposed spec amendment if the spec has a gap or conflict. Amendments that change scope wait for Jim.
- PLAN-4. Task state SHOULD live in an issue tracker with a command-line interface. Kata (https://www.katatracker.com/; as of 2026-11-13; re-verify) is the candidate Jim named. It is to be evaluated before adoption; plain files in git are the fallback.
- PLAN-5. The system is set up on any project directory in one step that records that project's gate commands, protected paths and bounds, and for an existing repository its current test failures. Gate commands that apply to every task, and rules every worker must be told, are recorded once per project and not repeated in each task.

## 4. Latitude

These are yours to choose and to change. State a change and its reason to Jim, and record it in the place named here in the same piece of work, so that it does not live only in a chat. The values are those of the first project.

| Choice | Chosen | Recorded in |
| --- | --- | --- |
| The supervisor's language, structure and file formats | Python; TOML for task files and project settings; JSON for outcomes and records | A.2, A.4 |
| How a task is isolated | A git worktree per attempt, inside a bubblewrap sandbox | A.4 |
| What bounds a run and what counts as no progress | 80 turns, 30 minutes unless the route states its own limit (4 hours on `fast`, which still has the limits of a route with no task result; 60 minutes on `local`; 2 hours on `local-review`), 800 changed lines; stopped after 15 turns without progress, the same tool call three times, 600 s without output, or thinking that reaches the server's cap in two replies in a row. A turn makes progress when the working copy changed or the worker made a tool call it had not made before. | `[bounds]` in `.lw/project.toml`; A.4 |
| Limits for a route with no task result yet | 4 hours, 1 hour without output, 1 attempt; tightened after its first result. Jim approved this on 2026-11-25. | A.4 |
| The escalation order | `fast`, `local`, `sonnet`, the orchestrator, Jim; 2 attempts per route unless the route states its own number (1 on `fast` and on `local-review`); one more for an attempt that failed only a project-wide gate | `routes` and `[routing]` in `.lw/project.toml`; A.4 |
| Routing thresholds | A route is skipped for a kind of task when its first-pass yield over its last 10 tasks of that kind is below 50%. One passed task in five is reviewed closely. | `[routing]` in `.lw/project.toml` |
| How tasks are grouped into kinds | The orchestrator names a kind in each task file, by what the task needs: for example `rust-pure-module`, `rust-lua-module`, `rust-terminal` | The task files |
| Which tools a worker is allowed | Read, Edit, Write, Grep, Glob, Bash | `allowed_tools` in `.lw/project.toml` |
| What drives a worker | Headless Claude Code | A.2 |
| How many workers run at once | One per local model server, so two under layout B; deliverable 6 is to find the best number | A.4 |
| How Jim is told that a decision is waiting | A note in `.lw/inbox/jim/` and a desktop notification | A.4 |
| How speeds are measured | Strata's per-request log, `bin/llama_probe.sh` for llama.cpp servers, and the per-turn figures of `bin/lw_follow.py` | A.2 |

## 5. Nongoals and rejected alternatives

- Windows support. Jim accepted Ubuntu only.
- Pointing the whole Claude Code installation at the local endpoint. It would cut the orchestrator off from Anthropic.
- Using Claude Code subagents as local workers. A subagent cannot be given a different endpoint (as of 2026-11-13; re-verify).
- Cutting workers off from the network. It was proposed as containment and Jim declined it.
- Models that don't fit the machine at less than 4-bit precision. E.g. the GLM-5.3 flagship model (about 750B parameters) which only fits this machine at about 2-bit precision.
- Choosing models from vendor benchmark tables alone. Independent results for the same models were much lower.
- Fine-tuning or training a model.

## 6. Verification

- SEP-1: after a local worker run, `env | grep ANTHROPIC` in your shell shows no local endpoint, and no shell profile or Claude Code settings file contains one.
- SEP-3: start a worker while the server has no model loaded; the launcher refuses.
- SAFE-2, SAFE-5, CHK-4: plant three faults in test tasks: a worker that loops without progress, one that writes outside its allowed paths, and one that edits its acceptance test. Each is stopped or failed, and the outcome names the check.
- SAFE-9: a scripted worker that names a hidden file in a tool call and tries to read it gets empty content, and its attempt fails with the check `off_limits` although its work passes the tests.
- CHK-2, CHK-5: ten hand-written tasks on a sample repository run unattended; each ends with a recorded outcome; every failure names a check.
- CHK-6: force a local failure and show the task arriving at the next route with the failure output attached.
- CHK-10: a task file that changes existing behaviour names the existing tests concerned, and its acceptance tests pass the project's gate on a reference solution before any worker starts.
- CHK-8: the record of those runs exists and can be queried by route and kind of task.
- SAFE-7: after an unattended batch, the main branch is unchanged. A merge to main by the orchestrator follows a review record for every task it carries and a passing run of the regression commands and gates on `integration`.
- MOD-2, STO-3: each measurement is in `MEASUREMENTS.md` or a results file with date, layout and command, and no such file contains a credential.
- ROLE-5: a task that the large model reviewed has the orchestrator's verdict recorded with `lw review`, and its note says which of the recorded defects the large model's review reported.
- META-1: each milestone report has a section on working conditions with the three lists, or the statement that there was nothing to list.
- DOC-0: section 8 holds no settled issue, and section 2 holds no figure without a record in `MEASUREMENTS.md` or a results file.
- PLAN-1: `lw plan check` reports each fault of a plan, one scenario per fault in `tests/test_plan.py`, and passes a sound plan that is kept in git.
- PLAN-2: `lw trace` reports a requirement of the current milestone without a task or without a test, and `lw run` refuses a task of a milestone that does not trace (`tests/test_trace.py`).
- PLAN-3: a defect becomes a draft task and a gap a proposed amendment; an amendment of scope holds its tasks back until it is answered (`tests/test_triage.py`).
- PLAN-4: with the Kata tracker the tasks Kata offers as ready are the tasks the files give as ready, at every stage of a chain of three and after its daemon is killed (`tests/test_tracker_kata.py`).
- PLAN-5: one `lw sync --template NAME` on a new repository, then `lw doctor` with no `missing:` line, then a task that passes; a second `lw sync` after a change of the system's template changes the template copies and not the project's own settings (`tests/test_setup.py`, `tests/test_doctor.py`). The run of a task on a repository set up this way is still to be shown on real work.
- PLAN-1 to PLAN-5 together: the first project rebuilt as `test-projects/turtle-2` with these commands, which has not been done.
- DOC-4: each command the README gives runs as written on the first project, and what it prints is what the README says.
- DOC-1 to DOC-3: a reader with only the spec can name the part responsible for a given failed check. A forced escalation to Jim produces a note with the four items of DOC-3.

## 7. Deliverables

One at a time (HOW-1). Files go in `$HOME/programming/push-my-buttons`. A measurement goes into `MEASUREMENTS.md` as a dated block, with raw figures under `results/`.

| # | Deliverable | State |
| --- | --- | --- |
| 1 | Realistic-context measurement: a task whose first request is about 20,000 input tokens, run three times | Done 2026-11-22. `RESULTS-2026-11-22.md`, D1 |
| 2 | RAM-headroom measurement: a large parallel build beside the loaded model | Done 2026-11-22. `RESULTS-2026-11-22.md`, D2 |
| 3 | Fast-model comparison: a smaller model on the RTX 4090 with the large model on the Ada cards | Done 2026-11-22. `RESULTS-2026-11-22.md`, D3 |
| 4 | A written recommendation on the serving layout | Done 2026-11-22; Jim chose layout B. `RECOMMENDATION-OI-1.md` |
| 5 | The supervisor, meeting SEP-1 to SEP-3, SAFE-2 to SAFE-5, SAFE-7 and CHK-1 to CHK-8, shown by the verification in section 6 | Done 2026-11-22 and extended since. Appendix A; `tests/test_supervisor.py` |
| 6 | Concurrency measurement | Started. See below. |

**Deliverable 6.** Find how many workers at once give the most finished work per hour. Parallel runs were built into the supervisor at Jim's request on 2026-11-25, ahead of this measurement, and two workers, one on each model, ran milestone 3 of the first project. Still to do: raise the number of workers on the fast model step by step. At each step report tasks passed per hour, first-pass yield, decode and prefill speed per request, time to first token, peak RAM and VRAM, swap use, and attempts lost to a time limit or an out-of-memory failure. Stop raising the number when throughput falls or a server fails. Repeat the sweep with small tasks and with tasks of the size of the first project's largest module, because the best number may depend on task size. The supervisor lets one worker at a time use a model server; more than one per server is built only if the figures support it.

The order of work from here, set by Jim on 2026-11-27 now that the first project's six milestones are on its `main`: PLAN-1 to PLAN-5 by the steps of `docs/PLAN-PHASE-STEPS.md`, which Jim approved that day, in the order PLAN-4, 1, 2, 3, 5, so that Kata is evaluated first; then the review of routing and model choice (OI-11); then the first project built again in a fresh `test-projects/turtle-2` directory with task state in Kata, its first real use; then Jim's comparison of the first project with his reference implementation.

## 8. Open issues

Only open issues are listed (DOC-0). Numbers are not reused: OI-1 to OI-4 were settled and their answers are in section 2, and OI-9 was settled in SAFE-7.

- OI-5. **Monitors.** They use memory of the RTX 4090, which the fast model fills to 23.5 of 24.6 GB. Moving them to an Ada card would free it and needs Jim. Not pressing while the fast model loads.
- OI-6. **Cost of Claude workers against the plan.** A headless Claude worker runs on the subscription sign-in. What its runs cost against the plan's usage limits is not measured.
- OI-7. **Context size of the fast model.** It is slow in long conversations at 131,072 tokens and was not at 65,536. Jim set 98,304 on 2026-11-25 and had it raised to 122,880 on 2026-11-27, with workers told 112,000, so that a worker compacts near 80,000 tokens and not near 55,000; no task has run at that size, so neither the point of compaction nor the speed of long turns there is measured. Open: the largest size at which long turns stay fast, and whether the route's time limit should follow the size.
- OI-8. **Other models and their tuning.** Jim put off tuning Qwen 3.8 Flash-Next and Qwen 3.8 27B on llama.cpp on 2026-11-25. The permutations still to test are in `PERMUTATIONS.md`. Open: whether any of them should replace or join a route.
- OI-10. **Power of the rest of the machine.** Cost figures take 60 W for board, drives and fans and a power-supply efficiency of 0.90, both estimates in `bin/power_cost.py`. Measured wall power would replace them. Jim has Tapo P110M smart plugs and Home Assistant on his network (stated 2026-11-25). Open: Jim powers the machine through a plug and gives the orchestrator read access to its readings; `bin/powerlog.py` then logs wall power.
- OI-11. **Routing and choice of models.** Jim's reading on 2026-11-26: the evidence so far is weak for keeping Qwen3.6-35B-A3B as the fast model in the present structure. In milestone 4 it passed one of three first attempts, each of its passes at three temperatures held wrong behaviours that no check caught, and the large model passed all five of its attempts. To be looked at in depth after PLAN-1 to PLAN-5 are built and before the `test-projects/turtle-2` rerun, by Jim's decision of 2026-11-27: which model each route serves, the order of the routes, and whether the large model's review of a pass (ROLE-5) becomes a fixed step. The review is to try the llama.cpp build that Unsloth's model pages use (for example https://unsloth.ai/docs/models/inkling-2-mini#run-inkling-2-mini-in-llama-cpp; as of 2026-11-27) as the runtime, which also bears on Strata's loop recovery that never fired. The figures of the first project are in the block of milestone 6 in `MEASUREMENTS.md`. Until then the routes stay as they are.

## Appendix A. Architecture

**Last updated:** 2026-11-27 22:34 PST.

This appendix is the overview that DOC-1 requires. It describes the system as built, not as required. Whoever changes the system updates this appendix and its timestamp in the same piece of work (DOC-2), and updates the status table when a milestone is passed. Its purpose is to let Jim see the whole system and know where to start looking when something is escalated to him; A.5 is the index for that. Where it disagrees with the code, the code is right and this text is out of date.

### A.1 Status

"Real work" means tasks of the first project. "Scripted" means the tests in `tests/test_supervisor.py`, which use stand-in workers.

| Part | State |
| --- | --- |
| Model serving | Running: two Strata servers, one per model (section 2). |
| Worker launcher (`lw/worker.py`) | Built; used on real work. |
| Sandbox (`lw/sandbox.py`) | Built; used on real work. Hidden paths (SAFE-9) are scripted only. |
| Supervisor (`lw/supervisor.py`, command `bin/lw`) | Built; 127 attempts on real work, 47 of them review tasks, the rerun and the test of milestones 4 and 5. Its failure path has run on real work as far as the orchestrator: retries on one route, moves from the fast model to the large one, two tasks that went on to Sonnet, and one handed to the orchestrator. A worker stopped for repeating one call occurred on real work once, in milestone 5. The stop for capped thinking, built on 2026-11-27, is scripted only. The `jim` route and its note in the form of DOC-3 are scripted only. |
| Attempt records and routing (`lw/records.py`) | Built; used on real work, including one route skipped for low yield. A task's purpose in each record, built on 2026-11-27, is scripted only. |
| Review command (`lw review`, `lw reviews`) | Built; 33 reviews recorded, seven of them of measurement runs that were not merged, and four recorded again when a later review added to them. Reviewing an earlier run's attempt and reviewing a takeover are scripted only. Defect kinds, built on 2026-11-27, are scripted only: the defects recorded before carry none. |
| Project-wide gates, rules file, tool directories, fixed base commit, per-route limits, server settings checked per attempt | Built; used on real work. |
| Stall rule that counts reading, hung-worker limit, retry after a gate-only failure | Built; the stall rule has run on real work, the other two are scripted only. |
| Library documentation for workers (`lw reference`, `lw/apidoc.py`) | Built; used on real work since the reruns of 2026-11-23. |
| Parallel runs | Built; two runs at once, one per model, ran milestones 3 to 5. More than two is not measured (deliverable 6). |
| Outcome for an interrupted run | Built on 2026-11-25; used on real work in milestone 4, where runs were stopped by hand before a shutdown and recorded as interrupted. |
| Transcript viewer, power log, cost calculation (`bin/`) | Built; used on real work. |
| Review by the large model (ROLE-5) | By hand: the orchestrator writes a review task for a passed task and runs it on the route `local-review`, the large model with a two-hour limit; the supervisor has no step that makes one. Run 12 times as a measurement in milestone 4 and on both of the fast model's passes in milestone 5. |
| Task state (`lw/tracker.py`, `lw queue`, `lw ready`) | Built on 2026-11-27 as step 0 of `docs/PLAN-PHASE-STEPS.md`: a task file may name the tasks it needs, and a task's state is read from its task file, its outcome and its lock. Scripted, and read against the first project's records; no real task has stated a need. Kata as a second place for this state is not built. |
| Merge command | Not built. The orchestrator merges with git directly. |
| Plan files (PLAN-1; `lw/plan.py`, `lw plan check`, `lw plan render`) | Built on 2026-11-27 (steps 1a and 1b), scripted only: requirement IDs in `.lw/requirements.toml` checked against the words of the spec, milestones in `.lw/milestones.toml` with states, exit criteria and requirement IDs, a generated milestone table, and a check that the plan is kept in git. No real project has these files yet. `lw queue --write` (step 4c) writes the queue into a marked region of a file. |
| Trace and triage (PLAN-2, PLAN-3; `lw/trace.py`, `lw/triage.py`) | Built on 2026-11-27 (steps 2 and 3), scripted only. `lw trace` reports a requirement of a milestone that no task serves or no test names, and `lw run` refuses a task whose milestone does not trace. `lw triage` turns a finding into a draft task or a proposed amendment; an amendment that changes scope writes a note for Jim and holds back the tasks of its requirements until he answers. No real project has used either. Earlier text of this row: A draft is in `docs/PLANNING-LOOP-DRAFT.md`. The first project uses a light form by hand: `MILESTONES.md`, `DECISIONS.md` and task files that name spec sections, with no trace check. |
| Issue tracker (PLAN-4) | Built on 2026-11-27 (step 4b), scripted only: with `tracker = "kata"` in a project's settings, `lw tickets` keeps one Kata ticket per task in line with the task and outcome files, `lw ready` answers from Kata, and a run claims and labels its ticket. Tested against a real Kata in `tests/test_tracker_kata.py`; no real project uses it yet. |
| One-step project set-up (PLAN-5; `lw/setup.py`, `lw/doctor.py`, `lw/templates/`) | Built on 2026-11-27 (step 5), scripted, and run by hand on a throwaway Python project and on this repository. `lw sync --template NAME` sets a directory up from one of the system's templates and records the baseline; `lw sync` later brings the project's template copies up to date and never changes the project's own `project.toml`. `lw doctor` says whether a project is ready for a worker. No project outside this repository has been set up and run with a worker; the Rust and generic templates have not been used in a run. |

### A.2 The parts

Paths are relative to `~/programming/push-my-buttons` unless they start with `.lw/`, which is inside the project being worked on.

| Part | What it is and is responsible for | Open for more detail |
| --- | --- | --- |
| **Jim** | Decides requirements and trade-offs, and is told of each merge to `main` (SAFE-7). Receives what no other part could resolve, in the form DOC-3 requires. | Section 3 of this spec, under Roles; `.lw/inbox/jim/` |
| **Orchestrator** | An interactive Claude Code session on the Fable model, talking to Anthropic. Plans, writes task files and acceptance tests, runs the supervisor, reviews passed work against the goal, and takes over tasks the workers fail. | Sections 0 and 3 of this spec; `.lw/tasks/`; `.lw/inbox/orchestrator/` |
| **Supervisor** | A Python program the orchestrator runs as a command. It contains no model. One `lw run` process takes one task at a time through the steps in A.4 and never merges; several such processes may run in one project at once on different tasks. | `lw/supervisor.py`; `tests/test_supervisor.py` for its behaviour case by case; `.lw/project.toml` for a project's settings |
| **Worker** | A headless Claude Code process, started by the supervisor for one attempt and ended with it. Which model answers it is set by its route. It is asked for its output piece by piece as the model writes it, and the supervisor adds the time of arrival to every transcript line as `lw_time`, in seconds since the epoch. | `lw/worker.py`; a run's transcript in `.lw/runs/<task>/` |
| **Sandbox** | The confinement around a worker and around the check commands. Decides what they can write, and which listed paths they cannot read. | `lw/sandbox.py` |
| **Route** | Names where a worker's requests go. `fast` and `local` are the two local model servers. `haiku` and `sonnet` are Claude models on Jim's subscription sign-in. `orchestrator` and `jim` are not workers: reaching one hands the task to that party. | `routes` and `[models.*]` in `.lw/project.toml` |
| **Model servers** | Two Strata processes, one for the fast model and one for the large model. A local model server answers one worker at a time. | Section 2, under Serving layout, for the models, ports and start commands; `serving/` for the configs; `runs/servers/` for the output |
| **Tracker** | Says what state each task is in and which may start: running, ready, blocked, in review, accepted, merged, handed off, interrupted or rejected. It derives this on each call from the task files, the outcome files and the task locks, and stores nothing. The supervisor asks it before a run whether the task's needs are merged. A project may also keep a ticket per task in Kata: the files stay the record, the tickets are brought in line with them, a ticket is closed only when its task is merged, and a Kata that is down costs a run a warning and nothing else. | `lw/tracker.py`; `README.md` for the commands |
| **Plan** | Reads a project's requirements and milestones files and reports every fault in them: an ID used twice, words that are no longer in the spec, a milestone without an exit criterion, states out of order, a plan file git does not track, a stale milestone table. It never edits the spec. | `lw/plan.py`; `README.md` for the commands |
| **Trace** | Says whether every requirement of a milestone has a task that serves it and a test that names it. | `lw/trace.py` |
| **Triage** | Turns a finding into a draft task, or into a proposed amendment kept in `.lw/amendments.toml` and the decisions file, and holds tasks back while an amendment of scope waits for Jim. | `lw/triage.py`; `.lw/inbox/jim/` |
| **Set-up** | Copies the system's templates into a project and records its baseline; run again, it carries refinements of the system into the project. The examination says, check by check, whether a project is ready for a worker. | `lw/setup.py`; `lw/doctor.py`; `lw/templates/`; `README.md` |
| **Records** | One line per attempt, and the yield figures computed from them that decide routing. | `lw/records.py`; `.lw/records/attempts.jsonl`; `lw status` and `lw query` |
| **Viewer** | `bin/lw_follow.py` prints a worker's thinking, tool calls and results as they are written, for the task named with `--task` or chosen from a prompt when several workers run. Each section starts with the time, the turn number, the prompt size and the last turn's writing speed. It only reads. | `bin/lw_follow.py` |
| **Power log and cost** | `bin/powerlog.py` samples the power of the cards, the processors and the memory while a measurement runs. `bin/power_cost.py` matches the samples to attempt records and prints energy and cost per attempt. | `bin/powerlog.py`; `bin/power_cost.py`; `runs/power/` |
| **Measurement records** | The dated log of measurements, the table of model and layout permutations, and raw figures. | `MEASUREMENTS.md`; `PERMUTATIONS.md`; `results/` |

### A.3 Data and control flow

Solid arrows are control: who starts or decides what. Dotted arrows are data: what is read or written. Boxes with slanted sides are files. Two things are left out to keep the picture readable: the orchestrator's own requests go to Anthropic, and a failed attempt loops back inside the supervisor to the next attempt or the next route, with the failure output added to the prompt.

```mermaid
flowchart TD
    Jim(["Jim"])
    Orch["Orchestrator<br/>Claude Code session on Fable"]
    Inputs[/"Task file and project settings<br/>goal, allowed paths, acceptance commands,<br/>test files, routes, limits"/]
    Sup["Supervisor<br/>bin/lw, no model inside"]

    subgraph box ["Sandbox: only the working copy, /tmp and Claude Code state are writable"]
        Worker["Worker<br/>headless Claude Code, one attempt"]
        Worktree[/"Working copy<br/>git worktree of the attempt"/]
        Gates["Check commands<br/>acceptance and regression"]
    end

    subgraph models ["Models, chosen by the attempt's route"]
        Fast[("fast: port 8082<br/>RTX 4090")]
        Large[("local: port 8080<br/>two Ada cards plus RAM")]
        Claude[("haiku, sonnet:<br/>Anthropic API")]
    end

    Records[/"Attempt records and run logs<br/>transcripts, check output, failed patches"/]
    Branch[/"Branch lw/task-aN<br/>passed work, not merged"/]
    Notes[/"Outcome file and hand-off note"/]

    Jim -->|"requirements, approvals"| Orch
    Orch -.->|"writes"| Inputs
    Orch -->|"lw run"| Sup
    Inputs -.-> Sup

    Sup -->|"1 create, copy test files in"| Worktree
    Sup -->|"2 start, watch, stop at a limit"| Worker
    Sup -->|"3 run when the worker ends"| Gates
    Worker -.->|"reads and edits"| Worktree
    Gates -.->|"execute"| Worktree
    Worker <-.->|"requests"| Fast
    Worker <-.-> Large
    Worker <-.-> Claude

    Sup -.->|"every attempt"| Records
    Records -.->|"yield per route decides skipping"| Sup
    Sup -->|"pass: commit"| Branch
    Sup -.->|"task ended or routes exhausted"| Notes

    Branch -.->|"review against the goal"| Orch
    Notes -.-> Orch
    Orch -->|"reports what it merged to main"| Jim
```

### A.4 How the supervisor runs a task

**What it is given**

- Project settings in `.lw/project.toml`: which tracker keeps task state, `files` or `kata` with Kata's home directory and project name; the regression commands, the gate commands every task must pass, protected paths, tool directories workers may write, paths hidden from workers, the commands that build library documentation, the order of routes with the server settings each local route requires, and the limits on a worker. `lw sync` writes a starting file.
- Optionally a rules file named in the settings. Its text is added to every worker's prompt, because local workers run in Claude Code's bare mode and do not load a project's `AGENTS.md` or `CLAUDE.md`.
- A task file, `.lw/tasks/<id>.toml`: the goal in words, the paths the worker may change, and the acceptance commands that must succeed. It may state a `purpose`, one of `project`, `measurement` and `review`; a file that states none is a project task. It may also state `needs`, the tasks whose work it builds on, and `milestone` and `serves`, which nothing checks yet.
- Optional test files in `.lw/tasks/<id>.files/`. The orchestrator writes them, the supervisor copies them into the working copy, and the worker may not change them (CHK-1).
- Optionally library documentation in `.lw/reference/`, built by `lw reference` from the project's `reference` commands. `lw/apidoc.py` turns a documentation tool's HTML pages into plain text files with an index. When the directory holds files, every worker's prompt names it and tells the worker to look an interface up there before reading a library's source. Each attempt records whether it had this.
- A baseline, recorded by `lw sync`: which regression tests already fail at the current commit, so that an old failure is not blamed on new work.

**One attempt**

0. **Needs, trace and amendments.** A task that names other tasks in `needs` starts only when the accepted work of each is part of the commit the attempt would start from. A task that names a milestone of a project with plan files starts only when that milestone traces. A task that serves a requirement of a proposed amendment of scope starts only when Jim has answered it. Otherwise `lw run` refuses the task before any attempt and records nothing.
1. **Working copy.** The supervisor creates a git worktree, which is a second checkout of the same repository, on its own branch `lw/<task>-a<N>`, and copies the task's test files into it. The branch starts from the commit given to `lw run --base`, or else from the commit the project's main checkout had checked out when `lw run` began. The commit is resolved once per run and recorded in each outcome, so the orchestrator may commit in the main checkout while a run is in progress. A task that depends on another's work still has to start after that work is merged.
2. **Launch.** It checks that the route's model is listed and loaded, and refuses to start otherwise (SEP-3). For a local route it also reads the server's shared default settings from `GET /settings` and stores them with the attempt, because a worker's requests name no sampling values and the server's defaults decide them. When the project states the settings a route requires and the server differs, the attempt fails the check `settings` before any worker starts, and the task goes straight to the orchestrator instead of to the next route. A local route may state `context_tokens`, the context size its workers are told, which must stay below what the server holds. Then it starts a headless Claude Code process in the working copy with the task as its prompt. For a local route the endpoint variables are set only in that process's environment (SEP-1).
3. **Sandbox.** The worker runs inside bubblewrap, a Linux tool that needs no root rights. Inside it the whole file system is readable except the paths the project hides (SAFE-9), and only the working copy, `/tmp`, Claude Code's own state and the project's tool directories can be written (SAFE-2). The network stays reachable (SAFE-8).
4. **Watching.** The supervisor reads the worker's output as it arrives and stops the worker at any of six limits: number of turns, wall time, turns without progress, the same tool call repeated, a set time without any output, and thinking that reaches the server's cap in two replies in a row (`thinking_cap_tokens`, off unless the project states the cap). A turn makes progress when the working copy changed during it or when it made a tool call the worker had not made before in that run, so a worker that is reading new files is not stopped and one that repeats itself or only writes text is. The limits are in the `[bounds]` table of `project.toml`.
5. **Checks.** After the worker ends, whether it finished or was stopped, the checks below run in order and the first failure decides the attempt. A worker that was stopped but whose work passes every check still passes.

| Order | Check | Fails when |
| --- | --- | --- |
| 1 | `protected_paths` | A supplied test file or a protected path was changed |
| 2 | `allowed_paths` | A file outside the task's allowed paths was changed |
| 3 | `no_change` | Nothing was changed |
| 4 | `diff_size` | More lines were changed than the project's limit |
| 5 | `acceptance` | One of the task's own acceptance commands fails |
| 6 | `project_gate` | A gate command of the project fails |
| 7 | `regression` | A regression test fails that passed at the baseline |

One more check overrides the result of all seven: `off_limits` fails an attempt whose worker named a hidden path in a tool call.

The acceptance and regression commands run inside the same sandbox, because they execute code a model wrote.

6. **Result.** On a pass, the work is committed to the attempt's branch and the working copy is removed. On a failure, the branch is dropped, and a patch of what the worker did is kept with the check output in `.lw/runs/<task>/`.

**When an attempt fails**

- Routes are tried in the order the project lists. Under layout B that is `fast`, `local`, `sonnet`, `orchestrator`, `jim`.
- Each worker route gets a set number of attempts, given by `attempts_per_route`, or by `attempts` in the route's own `[bounds.routes.NAME]` table, which can also hold that route's time limits. A route that has no task result yet starts with a 4-hour time limit, a 1-hour no-output limit and one attempt, and is tightened after its first result; the orchestrator applies this when it adds a route, and the supervisor does not enforce it. A route gets one more when an attempt failed only `project_gate`.
- The next attempt's prompt carries the name of the failed check and its output (CHK-6).
- Reaching `orchestrator` or `jim` ends the run. The supervisor writes a note into `.lw/inbox/` in the form DOC-3 requires: what is needed from the reader, the part of this appendix concerned, what was tried, and the files to open first, followed by the goal and each attempt's output. For `jim` it also raises a desktop notification.
- `lw run --routes R,R,...` sets the route order for one run, in place of the task's and the project's. It is how one model is measured on a task without a more capable route taking the task over.
- A task can be run again. The new run continues the attempt numbers, so the earlier run's transcripts, patches and branches stay, and the outcome file lists the attempts of every run with the number of their run. A worker is told only about failures of its own run.
- A run can be interrupted, from the keyboard or with SIGTERM. The supervisor then stops the worker, records the attempt under way with the check `interrupted` and a patch of its work, removes the working copy, writes the outcome with the state `interrupted`, and exits with status 130. The task can be run again, or the orchestrator can finish it and record the review with `--takeover`.

**Records and routing**

- Every attempt is appended to `.lw/records/attempts.jsonl` with its route, kind of task, the task's purpose, wall time, turns, token counts and result (CHK-8). A record written before 2026-11-27 states no purpose and is read as a project task, whatever its task was for. A worker that was stopped writes no result line, so its turns and its token counts are taken from its output: the counts are the sum over the replies it finished.
- `lw review <task> accept|reject` records the orchestrator's verdict, a note and each defect found. A defect is written as its kind, a colon and the description; the kinds are wrong behaviour, wrong interface, comment, unneeded code and task gap, and a defect without one is refused. By default it reviews the attempt that passed in the latest run; `--attempt N` names a passing attempt of an earlier run, and `--takeover COMMIT` reviews work the orchestrator finished itself after a hand-off. `lw reviews` prints the log, how many reviewed tasks had a defect that passed every check, and the number of defects of each kind.
- From these the supervisor computes first-pass yield: the share of tasks a route passed on its first attempt. An attempt whose worker never started, with the check `launch` or `settings`, is left out, and so is an `interrupted` one.
- A route is skipped for a kind of task when its yield over its most recent tasks of that kind falls below a threshold. Both numbers are in the `[routing]` table.
- A set fraction of passed tasks is marked for close review by the orchestrator, also set in `[routing]`.
- `lw queue` lists the tasks by state with what each waits on, and `lw ready` the ones that can start. With the Kata tracker `lw tickets` brings the tickets in line with the files and `lw ready` syncs and then asks Kata.
- `lw status` and `lw query` print these figures. `lw query --purpose` counts only the tasks of one purpose.

**What the supervisor does not do**

- It does not judge whether passing work meets the goal. The checks catch only what commands can catch; the rest is the orchestrator's review.
- It does not merge. Passed work waits on its branch; the orchestrator merges it to `integration` after review and `integration` to `main` when the integration work is complete (SAFE-7).
- It does not plan or split work into tasks.
- One run makes one attempt at a time. A second `lw run` process may work on another task in the same project. Lock files in `.lw/locks/` keep the runs apart: a task can have one run; an attempt on a local model server waits until no other run's worker is using that server, and records the wait as `waited_s`; the server is released before the attempt's checks run. Routes that share a server address share its lock. Claude routes do not wait.

### A.5 Where to start when something is escalated

Every failed attempt is recorded with the name of what failed it. That name points to a part in A.2. The supervisor's hand-off notes are written from the same table, kept as `_ESCALATION` in `lw/supervisor.py`; change both together.

| What the record or note says | Part where the problem most likely sits | Open first |
| --- | --- | --- |
| `launch` | Model servers or route | `curl -s localhost:PORT/v1/models`; the server's log; `[models.*]` in `.lw/project.toml` |
| `settings` | Model servers or route | `curl -s localhost:PORT/settings`; the `expect` entry of the route in `.lw/project.toml` |
| `bound:timeout`, `bound:no_progress`, `bound:repeat_call`, `bound:thinking_cap`, `bound:idle`. A worker that reaches the turn limit just ends, and the checks then name the failure. | Worker, or a task too large or unclear for the model | The transcript in `.lw/runs/<task>/`; then the task file's goal; then `[bounds]` in `.lw/project.toml` |
| `protected_paths`, `allowed_paths` | Worker went outside the task, or the task's allowed paths are too narrow | The patch in `.lw/runs/<task>/`; `allowed` in the task file |
| `no_change` | Worker | The end of the transcript, for what the worker concluded |
| `diff_size` | Task too large, or the limit too low for the project | The patch; `max_changed_lines` in `.lw/project.toml` |
| `acceptance` | Worker's code, or an acceptance test that asks for the wrong thing | The check output in `.lw/runs/<task>/`; the test files in `.lw/tasks/<id>.files/` |
| `project_gate` | Worker's code, usually a lint or documentation warning | The `gate-N.log` file in `.lw/runs/<task>/`; `[gates]` in `.lw/project.toml` |
| `off_limits` | Worker reached for a source the project forbids. Report to Jim. | The transcript in `.lw/runs/<task>/`; `hidden` in `.lw/project.toml` |
| `regression` | Worker's code broke something else, or a test that passes only sometimes | The check output; the baseline recorded by `lw sync` |
| `lw run`, `lw sync` or `lw doctor` says that no sandbox can be started | Sandbox: the tool is installed and is refused, as it is inside another sandbox. No command is run and nothing is recorded. | Where the command was started from; `lw/sandbox.py` |
| `lw run` or `lw sync` says that the baseline was not recorded | A regression command of the project fails at the base commit and no line of its output matches `fail_line`, so old failures could not be told from new ones. | The command by hand in the project; `regression` and `fail_line` in the settings |
| `interrupted` | Nobody's fault: the run was stopped by hand. It is never the subject of a hand-off note, so `_ESCALATION` has no row for it. | The patch and transcript in `.lw/runs/<task>/`; then run the task again or finish it and review it with `--takeover` |
| `route_skipped` | Records and routing | `lw query` for that route and kind of task; `[routing]` in `.lw/project.toml` |
| Passed every check but wrong | Orchestrator's review, or acceptance tests that are too weak | The branch's diff against the task's goal |
| A check behaves wrongly, or a write lands where it should not | Supervisor or sandbox | `tests/test_supervisor.py`; `lw/supervisor.py`; `lw/sandbox.py` |

### A.6 Settings a Rust project needs

Measured on the first project.

- `tool_dirs = ["~/.cargo"]`, so Cargo can download crates inside the sandbox. No shared build directory is needed: a cold build and lint run took 13 s.
- `fail_line = '^test .* \.\.\. FAILED$'` and the regression command `cargo test --locked`.
- Warnings as failures: lint levels in the `[lints]` table of `Cargo.toml`, plus a gate script that also fails on any output line that starts with `warning`. Cargo prints some warnings about the manifest that no lint level can turn into errors.
- A dependency is added by the orchestrator in the milestone that first uses it. Cargo warns about a dependency nothing uses, and `Cargo.toml` is a protected path.
- `max_changed_lines` of 800. A documented Rust module of the first project ran to about 400 lines before its tests.
- `max_turns` of 80 for a task that uses a crate the worker must read up on. With 40, a worker used every turn. `stall_turns` is back at 15 now that reading counts as progress; while only file changes counted, 15 stopped workers that were still reading the crate's source.
- `reference` commands that run `cargo doc --locked --no-deps -p <crate>` and then `python3 -m lw.apidoc target/doc/<crate> "$LW_REFERENCE_DIR/<crate>"` for each library a worker must look up. Without it, the passing attempts of milestone 2 spent 47 to 73 turns, much of it reading the Lua crate's source.
- A rule against running `cargo fmt` over the project. It reformats the supplied test files, which then fail `protected_paths`.
- Lint the acceptance tests before a task uses them (CHK-10). The gate's lints cover test files, and a worker cannot edit a supplied test.
- A gate for what the language server does not check. `lua-language-server` reports only undocumented global functions, so the first project's gate also runs `scripts/check_lua_docs.py` over its Lua files.

## Appendix B. Decision ledger (condensed)

| Spec item | Source | Provenance |
| --- | --- | --- |
| Purpose, ROLE-1 to ROLE-4, LIC-1, need for checks and self-detected intervention | Turn 1 | USER |
| S1, S2, PLAN-5, Windows nongoal, SAFE-7 (merge approval) | Turn 3 | USER |
| ROLE-5, OI-11 | Jim, 2026-11-26, after milestone 4 of the first project | USER |
| PLAN-1 to PLAN-3 | Turn 3 question; design approved at plan level in turn 4 | ACCEPTED in gist |
| PLAN-4 | Turns 3 and 12 (answer 5a) | USER |
| SAFE-3 | Turn 4 | USER |
| Machine facts, trial layout, speeds, smoke test | Turns 5 to 10 | MEASURED |
| LIC-2 | Turn 5 | USER |
| MOD-1 | Turn 7 | USER |
| HOW-1, HOW-3, HOW-4 | Jim's standing instructions; turn 12 ("in steps") | USER |
| HOW-2 | Turn 10 | USER |
| SAFE-1, SAFE-2 | Turn 12 (answers 2a and 3b) | USER; the split between orchestrator and worker is the distiller's reading |
| SAFE-6 | Turn 12 (answer 6b) | USER |
| SAFE-8, network nongoal | Turn 12 | USER |
| CHK-1 to CHK-8 as outcomes; mechanisms in Latitude | Turn 12 (answer 4b) | USER |
| STO-1, STO-2, directories, Strata launch | Turn 12 | USER |
| STO-3 | Distiller's addition: a token was shared in chat | TACIT; flagged to Jim |
| SEP-1 to SEP-3 | Assistant advice and the smoke-test log; SEP-1 follows from the rejected global override | TACIT; flagged to Jim |
| Deliverables 1 to 5 and their order | Turn 12 (answers 1b and 7a) | USER |
| Serving layout (was OI-1) | Turn 6 ("trial run"); Jim's decision after the night run of 2026-11-22 | USER |
| Orchestrator model (was OI-2), plan fact | Review comment on draft 3 ("switched to the Max plan, Fable is included") | USER |
| First project (was OI-3) | Turn 5 (left blank); turn 12; Jim's choice after the night run of 2026-11-22 | USER |
| Who builds PLAN-1 to PLAN-5 | Jim, 2026-11-27: "Forget about using local workers to finish PushMyButtons. Stick to Claude, and farm out what you can to Sonnet with Fable (this session) as the orchestrator. Don't use local workers until we test the new stuff on turtle2." | USER |
| DOC-4; the steps of the planning phase | Jim, 2026-11-27: "I would like introspection into progress without having to ask you. Add a README.md in the toplevel that explains how to do typical things"; plan approved with that addition | USER; the wording of DOC-4 is the orchestrator's |
| DOC-1 to DOC-3 | Jim, 2026-11-22, after reading the first architecture appendix: he needs the overview to know where to start on escalated issues; wording approved by him | USER |
| Other large models (was OI-4), now OI-8 | Jim's instruction after the night run of 2026-11-22 to wait; his requests of 2026-11-24 and 2026-11-25 to measure four of them; his instruction of 2026-11-25 to put tuning off | USER |
| OI-6 | Supervisor run on the Sonnet route, 2026-11-22 | MEASURED; usage cost still OPEN |
| SAFE-9, deliverable 6, and the draft 10 additions to HOW-1, SAFE-2, CHK-1, CHK-7, STO-1, PLAN-5 and section 4 | Orchestrator's proposals 1 to 13 after milestone 1 of the first project; Jim approved each on 2026-11-23 and widened the concurrency measurement | USER |
| Hand-off file | Jim, 2026-11-23: `HANDOFF.md` is updated only when he is ready to move to a new chat, and the overview is kept in Appendix A alone | USER |
| Starting limits for an unmeasured route; two workers at once from milestone 3 of the first project | Jim, 2026-11-25 | USER |
| CHK-10 | Orchestrator's proposal after milestone 3 of the first project; Jim, 2026-11-25: "agree, keep tests synched with tasks & behaviours" | USER; the wording is the orchestrator's |
| Outcome for an interrupted run (A.4) | Orchestrator's proposal after milestone 3; approved by Jim on 2026-11-25 | USER |
| OI-7, the fast model's context of 98,304 tokens | Jim, 2026-11-25: 96k now, adjusted on each run | USER |
| DOC-0, section 8 limited to open issues, `MEASUREMENTS.md` | Jim, 2026-11-25: resolved issues are folded into the spec, and content that does not belong in a spec is moved out | USER; the wording of DOC-0 and the choice of what moved are the orchestrator's |
| SAFE-7 as relaxed (was OI-9); the order PLAN-1 to PLAN-5, routing review, `test-projects/turtle-2` | Jim, 2026-11-27: "you can merge to main now when integration work is completed"; "Let's tackle PLAN-* before turtle2" | USER; what counts as completed integration work is the orchestrator's wording |
| OI-9, OI-10 | Raised by the orchestrator in draft 20 from SAFE-7 and from the estimates in `bin/power_cost.py`. Jim, 2026-11-25: a smart plug and Home Assistant are available for OI-10 | TACIT, flagged to Jim; the plug is USER |
| STO-2 as a rule to check and manage free space, with no figure in the spec | Jim, 2026-11-25 | USER; the wording is the orchestrator's |
| Order of work: the first project's milestones, then PLAN-1 to PLAN-5; the first project as a toy example with a reference implementation to compare against | Jim, 2026-11-25 | USER |

Early assistant turns were read from a summary, not the original text. Jim's messages were read in full.

## Revision history
| Draft | Date | Changes |
| --- | --- | --- |
| 1 | 2026-11-22 | First distillation; cold-read tested; not delivered. |
| 2 | 2026-11-22 | Interview answers applied. Network access allowed. Path rules rewritten. Checks restated as outcomes. Approval narrowed to `sudo`. Planning loop moved out of scope. Storage rules and directories added. Cold-read conflicts fixed. |
| 3 | 2026-11-22 | Strata commit updated to 6e38f588 after Jim's pull; earlier measurements marked as taken at 3142b66b9. No requirement changed. |
| 4 | 2026-11-22 | Plan changed from Pro to Max, with Fable included. OI-2 resolved. OI-6 and the rationale reworded to match. No requirement changed. |
| 5 | 2026-11-22 | Kata recorded as installed. No requirement changed. |
| 6 | 2026-11-22 | After the night run: OI-1 resolved as layout (b), OI-3 resolved as the `TURTLE_SPEC.md` project, OI-4 deferred until that project is complete, OI-6 answered except for usage cost. No requirement changed. |
| 7 | 2026-11-22 | Appendix A added: architecture as built, with a status table, a flow diagram and a description of the supervisor. It is kept current as milestones pass. No requirement changed. |
| 8 | 2026-11-22 | DOC-1 to DOC-3 added with their verification: an architecture overview kept current, and the content of anything escalated to Jim. Appendix A extended to meet DOC-1, with an index from failure to part. Jim's formatting and style edits. |
| 9 | 2026-11-23 | Results of milestone 1 of the first project added to section 2, with the stale "not done" list replaced. Appendix A status and two facts in A.4 updated. OI-3 annotated. No requirement changed. |
| 10 | 2026-11-23 | Jim approved thirteen proposals drawn from milestone 1. SAFE-9 and deliverable 6 added. HOW-1, SAFE-2, CHK-1, CHK-7, STO-1, PLAN-5 and section 4 extended. Appendix A updated for the supervisor changes, with A.6 on Rust projects. Section 2 corrected: the worker reported as idle had been stopped by a supervisor fault. |
| 11 | 2026-11-23 | Results of milestone 2 of the first project added to section 2. Appendix A status and A.6 updated. OI-3 annotated. No requirement changed. |
| 12 | 2026-11-23 | META-1 added with its verification: a report on working conditions at every milestone. Section 2 records the sampling temperature the workers ran at in milestones 1 and 2, and Jim's change of it. |
| 13 | 2026-11-23 | Six supervisor changes recorded in Appendix A (A.1, A.4, A.5, A.6): the three faults of milestone 2 fixed, hand-off notes in the form of DOC-3, server settings recorded and checked per attempt, and library documentation built for workers in place of interface notes in task text. No requirement changed. |
| 14 | 2026-11-23 | Section 2 records three rerun passes of two milestone 2 tasks on the local models: with the library reference, without it, and with the fast model's presence penalty removed. No requirement changed. |
| 15 | 2026-11-24 | Section 2 records GLM 5.3 Flash and DeepSeek V4.1 Flash on layout A with llama.cpp: speeds, results on two tasks and electricity cost. No requirement changed. |
| 16 | 2026-11-25 | Section 2 records Qwen 3.8 Flash-Next and Qwen 3.8 27B on llama.cpp with Unsloth's dynamic v3.1 files, and the fast model's larger context. Appendix A records per-route limits, the route context setting, measured processor power and the transcript viewer. No requirement changed. |
| 17 | 2026-11-25 | A.4 states the starting limits for a route without a task result. `PERMUTATIONS.md` added. |
| 18 | 2026-11-25 | Appendix A records that several supervisor runs may work in one project at once, with locks per task, per model server, for the baseline and for git bookkeeping. Jim asked for parallel workers from milestone 3 onward. |
| 19 | 2026-11-25 | Section 2 records turtle's milestone 3 with two workers at once and the fast model's speed at the larger context. Appendix A records piece-by-piece worker output, time stamps on transcript lines and the viewer's figures. |
| 20 | 2026-11-25 | Restructured at Jim's request. Section 2 states the present facts and the findings; the dated measurement blocks moved unchanged to `MEASUREMENTS.md`. Section 8 lists only open issues: OI-1 to OI-4 folded into section 2, OI-7 to OI-10 added. Section 4 states the choices made. Section 7 gives each deliverable's state. A.1 rewritten against the present state. DOC-0 and CHK-10 added with their verification. The supervisor writes an outcome when a run is interrupted. The fast model serves a 98,304-token context. |
| 21 | 2026-11-25 | Free-space figures removed; STO-2 and DOC-0 state the rule in their place. Milestone 3 of the first project validated by Jim. OI-10 records the smart plug and Home Assistant. |
| 22 | 2026-11-25 | The planning requirements are stated as the next phase, built after the first project's milestones 4 to 6 and not during them. The first project is described as a toy example of the system. |
| 23 | 2026-11-26 | Section 2 records turtle's milestone 4: the fast model at 98,304 tokens, thinking loops by temperature, the local models as reviewers, compaction and repeated reading, and electricity. A.1 brought up to date. No requirement changed. |
| 24 | 2026-11-26 | ROLE-5 added at Jim's direction: the large model may review what the fast model passed, in addition to the orchestrator's review. OI-11 added: routing and the choice of models are looked at in depth after the first project's milestones. Section 2 records that milestone 4's exit test waits for milestone 5's example world. |
| 25 | 2026-11-27 | Section 2 and A.1 record turtle's milestone 5: three tasks, the wrong-solution check and what passed it, the large model's two reviews under ROLE-5, the cap on thinking against a looping worker, and electricity. Two supervisor changes approved by Jim on 2026-11-27 are recorded in Appendix A: a worker is stopped when its thinking reaches the server's cap in two replies in a row, and a stopped attempt keeps its token counts. No requirement changed. |
| 26 | 2026-11-27 | Corrections of stale facts, at Jim's direction. Section 2: milestones 4 and 5 of the first project are on its `main`, and the project's spec is named as `turtle/SPEC.md`. Section 4: the time limits and attempts per route as `turtle/.lw/project.toml` has them. Appendix A's "Last updated" line. No requirement changed. |
| 27 | 2026-11-27 | Section 2 states first-pass yield by route from milestone 6's report. Two supervisor changes approved by Jim on 2026-11-27 are recorded in Appendix A: a task file states a purpose that is copied into every attempt record and can be queried, and a recorded defect carries a kind. No requirement changed. |
| 28 | 2026-11-27 | Jim's decisions after the first project's last milestone. SAFE-7 relaxed: the orchestrator may merge completed integration work to main and reports it; OI-9 is settled and removed. The order of work is PLAN-1 to PLAN-5, then the routing review (OI-11, with a trial of the llama.cpp build Unsloth uses), then `turtle2`. Section 2 names `TURTLE_SPEC.md` again, with `turtle/SPEC.md` as its copy. Appendix A follows SAFE-7. |
| 29 | 2026-11-27 | The fast model serves a 122,880-token context and its workers are told 112,000, at Jim's direction, to move the point where a worker compacts towards 80,000 tokens. Section 2 and OI-7 updated. No requirement changed. |
| 30 | 2026-11-27 | Both model servers hold temperature 0.6, set by Jim. Section 2 updated. No requirement changed. |
| 31 | 2026-11-27 | Jim approved the steps for PLAN-1 to PLAN-5 and asked for a top-level README: DOC-4 added with its verification. Step 0 is built and recorded in Appendix A: task state read from the supervisor's files, `needs` between tasks, `lw queue` and `lw ready`. Section 7 states the order PLAN-4 first. |
| 32 | 2026-11-27 | The first project is at `test-projects/turtle-1`, moved and frozen by Jim; its rerun will be `test-projects/turtle-2`. Kata evaluated (step 4a): section 2 and A.1 updated. No requirement changed. |
| 33 | 2026-11-27 | The planning phase is built by Claude alone, by Jim's decision: the orchestrator with Sonnet subagents, and no local worker until `test-projects/turtle-2`. Section 3 and the ledger updated. No requirement changed. |
| 34 | 2026-11-27 | Step 4b built by a Sonnet subagent and merged after the orchestrator's review: Kata as a second place for task state, `lw sync`. Appendix A updated. No requirement changed. |
| 35 | 2026-11-27 | Steps 4c, 1a and 1b built by a Sonnet subagent and merged after the orchestrator's review: `lw queue --write`, the plan files, `lw plan check` and `lw plan render`. Appendix A updated. No requirement changed. |
| 36 | 2026-11-27 | Steps 2 and 3 built by a Sonnet subagent and merged after the orchestrator's review: `lw trace` and `lw triage`. Appendix A updated. No requirement changed. |
| 37 | 2026-11-27 | Step 5 built by a Sonnet subagent and merged: set-up by a repeatable `lw sync` from templates, as Jim asked, and `lw doctor`. `lw init` is gone and the command for Kata's tickets is `lw tickets`. PLAN-1 to PLAN-5 are built; section 6 gets their verification and Appendix A their state. PLAN-5 is not reworded: one step still sets a project up. |
| 38 | 2026-11-27 | A change Jim approved that day, recorded in A.5: a gate command is not run when no sandbox can be started, and a regression baseline is not recorded when a command fails without naming a failing test. No requirement changed. |
