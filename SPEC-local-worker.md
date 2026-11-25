# Claude-orchestrated local coding worker on the T7920: Functional spec (draft 19)

Jim wants to do software projects on his Dell T7920 workstation with a Claude Code session as the orchestrator and a locally served open-weights model doing the routine coding. You are that orchestrator session. This spec tells you what the system must achieve, what is already measured and working, and what to do next. It replaces a long design conversation you cannot see.

**Status:** Draft: open issues remain.\
**Owner:** Jim · **Date:** 2026-11-23\
**Distilled from:** LLM learnings --> local coding agent chat, through turn 12 ("Clarifications: workers can and may access the network…"); the Claude doc "Proposal: Claude-orchestrated local coding agent on the T7920" (rev 44).

**How to read this spec**
- Must / should / may: RFC 2119 senses.
- Requirement IDs: cite them in your work so it can be checked against this spec.
- Units: speeds are tokens per second; times are seconds. Memory and disk figures are quoted as the reporting tool printed them.
- Priorities: when requirements conflict, decide in this order: (1) path and approval rules, (2) correctness of merged work, (3) Jim's attention, (4) share of work done locally, (5) cloud-token use, (6) speed.
- Terms: 
  - *orchestrator* = you, a Claude Code session on Jim's Claude subscription. 
  - *Supervisor* = a deterministic program, with no model inside, that launches workers and checks their output. 
  - *Gate* = an automated pass/fail command.
  - *Worker* = a separate headless agent process that edits code for one task. 
  - *Local worker* = a worker whose model is served on this machine. 
  - *Claude worker* = a worker on a lower-tier Claude model. 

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

Measured on the machine or stated by Jim on 2026-11-22 unless marked otherwise.

**Machine**
- Dell Precision T7920, Kubuntu 26.10. It also dual-boots Windows 11; Windows is out of scope.
- 2 × Intel Xeon Platinum 8168 (24 cores each).
- RAM: 12 × 16 GB plus 12 × 8 GB modules (288 GB nominal), every slot filled, 2666 MT/s configured. `free -g` reports a total of 277. Two NUMA nodes: 143,454 MB and 140,983 MB.
- GPUs: 1 × RTX 4090 (24,564 MiB), 2 × RTX 4000 Ada Generation (20,475 MiB each). The RTX 4090 drives the monitors.

**Directories**
- Your working directory: `$HOME/programming/push-my-buttons`.
- `/mnt/win_f/llms`: a 2 TB Samsung 990 Pro NVMe, 678 GB free. Home of models and runtimes.
- `/mnt/coldstorage/llms`: a WD Gold hard disk, about 5.2 TB free. For models moved off the NVMe.

**Software**
- Claude Code 2.1.330. LM Studio 1.2.2 is installed and idle.
- Strata (https://github.com/Niko1221/Strata), git main at 6e38f588 (pulled 2026-11-22), in `/mnt/win_f/llms/Strata`. Every Strata measurement below was taken at the earlier commit 3142b66b9 and has not been repeated since the pull. Running `./setup.sh` in that directory starts the server and loads `qwen3.8-flash-next-unsloth-q8_0` automatically. **The server is currently stopped.** Strata has a web dashboard that shows decode and prefill speeds.
- A Hugging Face read-only token exists. Jim keeps it; it is deliberately not in this file. Ask him to store it on the machine with the Hugging Face command-line login before the first gated download.
- Jim's plan is Claude Max, which includes the Fable model (stated by Jim on 2026-11-22).

**Trial layout measured so far (a trial, not a decision)**
- Strata serving `qwen3.8-flash-next-unsloth-q8_0` (Qwen3.8-Flash-Next, Unsloth 8-bit build, file about 188 GB) across all three GPUs plus RAM, with a 131,072-token context.
- Endpoint: `http://localhost:8080`, Anthropic Messages API at `/v1/messages`. `GET /v1/models` returns the model id above with `"status": {"value": "loaded"}`.
- VRAM in use with the model loaded: 23,082 MiB (4090), 19,538 MiB and 19,422 MiB (Ada cards).
- From the dashboard: decode 37.4 tokens/s; prefill between 34 and 301 tokens/s (prompt sizes not recorded); time to first token 8.25 (unit not recorded, probably seconds).
- With the model loaded, `free -g` showed used 154, free 3, buff/cache 123, available 122, and each NUMA node showed about 2 GB free. Whether a large build can run beside the model without slowing it is untested.
- Strata appears to ignore the `model` field of a request: one run sent a placeholder name and the loaded model answered. This is inferred from one log.

**Worker smoke test (passed 6 of 6)**
Task: fix a one-line bug in `/tmp/lw-smoke/calc.py` so `python3 -m pytest -q` passes. Each run took 29 to 37 s and 7 to 9 turns, with no error and no permission denial. Claude Code prints `[claude-code:unrecognized_model]` on each run; it did not affect the result. This command is evidence that the route works. It is not a template: its tool list and turn limit fit only this toy task.

```bash
M=qwen3.8-flash-next-unsloth-q8_0
( export ANTHROPIC_BASE_URL=http://localhost:8080 ANTHROPIC_API_KEY=local ANTHROPIC_AUTH_TOKEN=local
  export ANTHROPIC_DEFAULT_HAIKU_MODEL=$M CLAUDE_CODE_MAX_CONTEXT_TOKENS=120000
  export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS=1 CLAUDE_CODE_ATTRIBUTION_HEADER=0
  claude --bare -p "<task text>" \
    --model $M --permission-mode acceptEdits --allowedTools "Bash(python3 -m pytest:*)" Read Edit \
    --max-turns 15 --output-format stream-json --verbose > run.jsonl )
```

The last line of `run.jsonl` is a JSON result object with `is_error`, `num_turns`, `permission_denials`, `usage` and `result`. Its `total_cost_usd` is a notional figure, not a charge.

**First project, milestone 1 (measured 2026-11-22 and 2026-11-23)**
The first project (OI-3) is in `turtle/`, a git repository of its own that the outer `.gitignore` excludes. Milestone 1 is eight Rust modules with no Lua and no terminal code. Each was one supervisor task of kind `rust-pure-module`, with acceptance tests written by the orchestrator. The work is on turtle's `integration` branch; `main` holds only the scaffold commit. Sources: `turtle/.lw/records/attempts.jsonl`, `turtle/REVIEWS.md`.
- Outcome: 8 of 8 tasks passed without a Claude worker and without the orchestrator taking a task over. 7 passed on the fast model and 1 on the large model. 11 attempts in all, 3 of them failed.
- First-pass yield of the fast model: 6 of 8.
- The three failures: `regression` (the worker's own unit tests failed), `bound:timeout` (ran 1800 s and left a 662-line patch), and `acceptance` (one clippy lint). The last two were the same task, which the large model then passed in 953 s. This is the first escalation between routes caused by a real model.
- Wall time per passing attempt on the fast model: 108 to 518 s. The five independent tasks of the first wave took about 24 minutes one after another.
- One fast-model worker was stopped for no progress while it was still verifying finished work, and its work passed. The cause was a supervisor fault: the progress check compared line counts, so an edit that replaced one line with another did not count as a change. Fixed on 2026-11-23, along with the turn count of a stopped worker, which was recorded as zero. An earlier version of this section said two workers sat idle; the transcripts show that neither did.
- Review against the goal (CHK-7): 2 of the 8 passed tasks had defects no check caught. One printed implementer notes in `--help`. One panicked on an id of zero and compared stores by arrival order. A third finding, integer overflow at the limits of the coordinate type, was a gap in the orchestrator's task text. The orchestrator fixed all three and added tests.
- Off-limits file: every task named one file the workers must not read. A search of every transcript found no tool call that opened it or looked for it.
- On `integration`: `cargo build`, `cargo clippy` and `cargo doc` print no warning, and 116 tests pass.
- Rust settings used: `fail_line = '^test .* \.\.\. FAILED$'`, `max_changed_lines = 800`, regression command `cargo test --locked`, and `CARGO_HOME=/tmp/lw-cargo-home` in the environment of every `lw run`. A cold build and lint run took 13 s, so no shared build directory was needed. Since 2026-11-23 the project lists `~/.cargo` as a tool directory instead; a fetch and the full gate were measured to work inside the sandbox that way.
- `lua-language-server` 3.19.2 is installed in `/mnt/win_f/llms/tools/lua-language-server`. Since milestone 2 it runs inside the sandbox as part of the project gate.

**First project, milestone 2 (measured 2026-11-23)**
Milestone 2 is five tasks that embed Lua: a script loader, the bridge between Lua and the engine, a headless session, the smoke mode with the program entry point, and a sample world written in Lua. It is on turtle's `integration` branch and waits for Jim's approval to merge. Sources as for milestone 1.
- Outcome: 5 of 5 tasks done in 18 attempts. 3 passed on the fast model at the first attempt of their final run. 1 was taken from a Sonnet worker. 1 was handed to the orchestrator, who merged the large model's last attempt after correcting a fault in its own test file.
- Attempts by route: fast model 3 passed of 7, large model 0 passed of 8, Sonnet 2 passed of 3. Worker wall time: fast 110 min, large 143 min, Sonnet 3.9 min.
- 6 of the 15 local attempts measured an orchestrator setting, not the models. A stall limit of 15 turns, carried over from milestone 1, stopped workers that were still reading the Lua crate's source. The limit is now 30 turns and the turn limit 80.
- Large model: after the limits were loosened it failed 4 more times. Three attempts wrote nothing usable in up to 30 minutes, at 32 to 64 s a turn. The fourth passed the acceptance tests and failed the project gate on a lint in a test file the orchestrator wrote, which a worker may not edit.
- Fast model on tasks that need API research: the passing attempts took 47 to 73 turns and 13 to 26 minutes, against 2 to 9 minutes for milestone 1's modules.
- Sonnet: the first Claude worker use on a real project, 3 runs, 3.9 min, 1.38 million input tokens and 22,000 output tokens as the worker reported them. What that cost against the plan's usage limits is not measured (OI-6). One Sonnet attempt failed `protected_paths` because it ran `cargo fmt`, which reformatted the orchestrator's test file; the rules file now forbids running a formatter over the project.
- Review against the goal (CHK-7): 4 of the 5 tasks had defects no check caught, 12 defects in all; the Sonnet task had none. Examples: a report that printed a seed of zero when the script declared none, a helper that was written and never called, a wrong-typed field that silently took its default. The orchestrator fixed each and added one test. Over both milestones, 6 of 13 reviewed tasks had such defects.
- Off-limits file: no tool call in any milestone 2 transcript names it.
- The language server reports only undocumented global functions, and a world script declares its functions as locals. `turtle/scripts/check_lua_docs.py` covers the gap in the project gate.
- On `integration`: the gate prints no warning and 185 tests pass. `turtle --steps 4 examples/simple_room.lua | cat` exits 0.
- Supervisor faults found: (1) running a task again restarted its attempt numbers, so the earlier outcome and transcripts were overwritten; (2) `lw review` refused a task that was handed off or whose passing attempt belonged to an earlier run, so two verdicts were recorded by hand; (3) the stall limit counted turns without a file change, which cannot tell research from idling. All three were fixed later the same day (Appendix A.1).
- Orchestrator fault: acceptance tests were compile-checked before use but not linted, and the project gate lints them. They are now linted first.

**Sampling temperature of the local workers (found 2026-11-23)**
*Temperature* scales how random the choice of each next token is: 0 always takes the likeliest token, 1.0 samples from the model's own distribution.
- Measured: a worker's request carries no `temperature`, `top_p` or `top_k`. A capture server recorded the request Claude Code sends with the supervisor's worker environment; it carries `max_tokens` 32000 and adaptive thinking.
- So the server's default applies. Strata takes the first of: the request, the Chat settings shared with other apps, the config's `sampling` block, the model card (`serve/server.py`, `Service._run`).
- Until 2026-11-23 08:57 PST neither server had shared Chat settings and neither config has a `sampling` block: the servers' output shows no settings loaded at their start on 2026-11-22 and none set before that time. Every worker turn of milestones 1 and 2 therefore ran with the model card's thinking set: temperature 1.0, top_p 0.95, top_k 20, and on the fast model also a presence penalty of 1.5. This is derived from the server code and its output; the per-request log does not record sampling.
- At 08:57 Jim shared Chat settings on both servers: temperature 0.1, top_p 0.95, top_k 30 on port 8080 and 20 on port 8082. `GET /settings` confirms both. They are kept in a `.shared-settings.json` file beside each config and survive a restart.
- Not changed by that: the fast model's presence penalty of 1.5 still applies, because the shared settings do not set it and only a temperature of 0 removes it. The model card's own coding set for that model is temperature 0.6 with no presence penalty.
- Since draft 13 the supervisor stores the server's shared settings with every local attempt, and the first project requires temperature 0.1 on both local routes.
- Not measured separately: whether the lower temperature changes first-pass yield; the reruns below changed it together with other things. Of the 13 failed attempts of milestone 2, 8 changed no file, 1 edited a protected test, 1 failed only a lint in the orchestrator's own test, and 3 ended with code that did not compile when the worker was stopped or ran out of turns. Only those 3 are of a kind that sampling could plausibly affect.

**Reruns of two milestone 2 tasks on the local models alone (measured 2026-11-23)**
The bridge and session tasks of the first project were run again from the commits their first runs started from, with only one local route in the route list. A *pass* here means the task passed all gates on a route; attempts are given where a task needed more than one.

| Pass | Conditions | Fast model | Large model |
| --- | --- | --- | --- |
| Milestone 2 | temperature 1.0, old stall rule, no reference | session failed, 2 attempts; bridge not tried | bridge failed, 4 attempts; session failed, 2 attempts |
| 1 | temperature 0.1, stall rule that counts reading, library reference | bridge and session passed on the first attempt | bridge and session passed on the first attempt |
| 2 | as pass 1, without the reference | bridge and session failed, 2 attempts each | bridge passed on the first attempt, session on the second |
| 3 | as pass 1, fast server's presence penalty 0 in place of 1.5, each task run twice | bridge: passed first attempt, then failed 2 attempts. Session: passed on the second attempt; its second run did not start | not run |

- Every failed attempt of passes 2 and 3 but one ended at the 30-minute time limit; the other finished with a failing test.
- Pass 3's second session run did not start: the fast route's first-pass yield for that kind of task had fallen below `min_yield`, so the supervisor skipped the route. A measurement run is subject to the routing rule like any other run.
- The session test was also corrected between milestone 2 and pass 1; one milestone 2 failure was due only to a lint in that test.
- No tool call in any transcript of the three passes names the off-limits file.
- Reading: with the fast model, the reference separated two passes from two failures, at one run per task. Removing the presence penalty showed no improvement: 1 of 3 runs passed on the first attempt, against 2 of 2 with the penalty. Both are small samples, and neither is a settled rate. The large model passed with and without the reference.
- The fast server was restarted on `serving/strata-qwen36-pp0.json` for pass 3 and afterwards on its usual config; `/props` reported presence penalty 0.0 during the pass and 1.5 after it.

**Two more models on layout A, served by llama.cpp (measured 2026-11-24)**
Jim asked for GLM 5.3 Flash and DeepSeek V4.1 Flash as further routes, tried on the same two tasks under pass 1's conditions. *Layout A* here means one model spread over all three cards and system RAM. Each task was run once with a single attempt, a 4-hour time limit and a 1-hour no-output limit, because these models are slow. Both layout B servers were stopped for the runs.

| Model and files | Cards used, GB of 24 / 20 / 20 | Reading, tokens/s | Writing, tokens/s | Bridge | Session |
| --- | --- | --- | --- | --- | --- |
| GLM 5.3 Flash, UD-Q6_K_XL, 292 GB | not recorded | 17 | 6.7 to 7.7 | passed, 46 min, 27 turns, $0.042 | passed, 48 min, 23 turns, $0.043 |
| DeepSeek V4.1 Flash, UD-Q8_K_XL with its own MXFP8 engram table, 508 GB | 22 / 14 / 19 | 9 | 6 | passed, 2 h 39 min, 45 turns, $0.154 | stopped at the 4-hour limit; the committed work passed the gates; $0.239 |
| DeepSeek V4.1 Flash, UD-IQ3_S weights with the Q5_K engram table, 397 GB | 22 / 19 / 19 | 21.5 | 7.0 | passed, 1 h 58 min, 47 turns, $0.117 | passed, 2 h 41 min, 30 turns, $0.154 |

- Runtime: the llama.cpp build b12631 that Unsloth's tool installed in `~/.unsloth/llama.cpp`, used unchanged, with the CUDA 13 libraries of Strata's Python environment. The commands are the scripts `serving/llama-*.sh`. Sampling: temperature 0.1, top_p 0.95, top_k 20, reasoning high, context 131,072 tokens.
- Cost is electricity at $0.12 per kWh, set by Jim. The cards' energy is measured with `nvidia-smi` every 2 seconds (`bin/powerlog.py`); they drew about 170 to 176 W together on average. The rest of the machine is an estimate from the processors' load with the constants in `bin/power_cost.py`, because processor power cannot be read without root. The estimate is about two thirds of each figure. Per-attempt figures are in `results/layout-a-attempts-2026-11-24.jsonl`. The layout B passes of 2026-11-23 were not logged for power, so no cost exists for them.
- GLM settings: memory-mapped weights gave 4 tokens/s for both reading and writing; reading the weights into RAM (`--load-mode none`) and drafting two tokens with the model's own draft head gave the figures above. The card-side expert cache needs one card with about 16 GB to spare and could not be used. The seven probes are in `results/llama-probes.jsonl`.
- DeepSeek settings: the guide's `--override-tensor "per_layer_token_embd.weight=CPU"` stops this build's automatic fit, and the load then fails for lack of card memory. Without it the fit places the model itself and reads the engram table's rows from the NVMe drive on demand. The server disables one fused DeepSeek operation when layers are split over cards.
- The engram notes in Unsloth's repository say that builds from b12233 read MXFP8 tables wrongly without an error unless they contain a particular fix. Whether this build contains it was not established. The 8-bit variant answered test questions correctly and passed the bridge task, which does not settle it.
- The 8-bit DeepSeek session attempt re-read its prompt from the start several times, by the server log. The worker's small side requests share the server's single prompt cache with the main conversation.
- UD-Q4_K_XL weights with the Q5_K table were downloaded and not run: Jim made that run conditional on UD-IQ3_S failing.
- No tool call in any of the six transcripts names the off-limits file. All six attempts had the library reference. No Claude route was used.
- These are one run per task and model. They show that each variant can do these two tasks, not a pass rate.
- Files: the DeepSeek UD-IQ3_S weights and the Q5_K table are on the NVMe drive under `/mnt/win_f/llms/models/unsloth`; GLM, DeepSeek UD-Q8_K_XL and the UD-Q4_K_XL weights are on cold storage under `/mnt/coldstorage/llms/models/unsloth`.

**A layout B permutation on llama.cpp with Unsloth's dynamic v3.1 files (measured 2026-11-25)**
Jim asked for one more arrangement of layout B: Qwen 3.8 Flash-Next on the RTX 4090 and Qwen 3.8 27B on the two Ada cards, both with a 131,072-token context, their draft heads on, and Unsloth's recommended thinking-mode sampling at the highest reasoning effort. Jim stopped the test before the last runs ended and asked for the original layout B back; tuning of these models is put off.

| Model and files | Where | Reading, tokens/s | Writing, tokens/s | Bridge | Session |
| --- | --- | --- | --- | --- | --- |
| Qwen 3.8 Flash-Next, UD-Q5_K_XL with its Q8_0 engram table, shared draft head at Q4_K_M, 158 GB | RTX 4090 and RAM, port 8092 | 62 to 65 | 17 to 19 | passed, 61 min, 67 turns, $0.062 | passed, 58 min, 54 turns, $0.058 |
| Qwen 3.8 27B, UD-Q8_K_XL, draft head at Q4_0, 31.5 GB | both Ada cards, 19.1 / 18.3 GB, port 8091 | about 320 | 16 to 19 in the probe, 11.4 over the task runs | stopped at 1 hour twice, no file changed, $0.066 and $0.065 | stopped at 1 hour twice; the second attempt's code failed to compile on one lint error; $0.063 and $0.059 |

- Sampling for both: temperature 1.0, top_p 0.95, top_k 20, min_p 0, no presence penalty, `reasoning_effort` `xhigh`. This is not the temperature of 0.1 used in every other run since 2026-11-23, so these results differ from the others in more than the model files.
- Runtime: Flash-Next ran on Unsloth's llama.cpp build b12631, because the upstream build cannot load its shared draft head. The 27B model ran on upstream llama.cpp b12733, built on 2026-11-25 with the CUDA 13.3 toolkit under `/mnt/win_f/llms/llama.cpp-builds/upstream`. The commands are `serving/llama-qwen38-next-4090.sh` and `serving/llama-qwen38-27b-ada.sh`.
- Flash-Next loading variants, reading / writing in tokens per second: memory-mapped 32 to 38 / 17 to 20; weights read into RAM 62 to 65 / 17 to 19; RAM with the card-side expert cache 60 / 5; memory-mapped with that cache 27 / 2 to 3. The cache had about 4.5 GB of the card. The task runs used weights in RAM. The probes are in `results/llama-probes.jsonl`.
- Limits: the 27B runs had a 1-hour time limit and two attempts, which the orchestrator had set before any task measurement. All four attempts were still reading and thinking when stopped; the server generated for 94% of the four hours. Flash-Next ran afterwards with a 4-hour limit and one attempt and needed about one hour per task. A second 27B bridge run with the 4-hour limit was stopped by Jim after 1 h 45 min, unfinished; it has no attempt record.
- The 27B result therefore shows that this model at this reasoning effort does not finish these tasks in one hour. It does not show whether it can do them.
- Cost: the processors' and the memory's power is now measured from the kernel's energy counters, which Jim made readable on 2026-11-25. Only board, drives and fans remain an estimate, 60 W in `bin/power_cost.py`. Figures before this date estimated everything but the cards and are not directly comparable. Per-attempt figures are in `results/layout-b2-attempts-2026-11-25.jsonl`.
- No tool call in the six recorded transcripts names the off-limits file. All attempts had the library reference. No Claude route was used. The branches `lw/t10-bridge-a19` and `lw/t11-session-a18` are measurements and are not merged.
- Afterwards the original layout B was started again on Strata, with one change Jim asked for: the fast model's context is 131,072 tokens in place of 65,536 (`serving/strata-qwen36-4090-128k.json`). It loads in 23.5 GB of the RTX 4090's 24.6 GB with the desktop running. No task has run on it yet.
- Fast route context: until this date the supervisor told every local worker it had 120,000 tokens while the fast server held 65,536, and five fast attempts of 2026-11-23 reached 62,000 to 64,000 prompt tokens. A route can now state its server's context size.

**Milestone 3 of turtle with two workers at once (measured 2026-11-25)**

Five tasks in three waves, on layout B on Strata: the fast model at 131,072 tokens of context on the RTX 4090, the large model on both Adas. Within waves 1 and 2 one task ran on each model at the same time, each in its own `lw run`. All attempts had the library reference. Costs are estimates from the power log and count the whole machine's draw for each attempt, so two attempts that overlapped each carry the other's share too.

| Task | Attempt | Route | Result | Minutes | Turns | Cost estimate |
| --- | --- | --- | --- | --- | --- | --- |
| t14-layout | 1 | fast | passed | 4.3 | 17 | $0.005 |
| t15-app | 1 | large | passed | 14.9 | 45 | $0.017 |
| t16-screen | 1 | fast | stopped at the 40 min limit | 40.0 | 9 | $0.057 |
| t16-screen | 2 | fast | stopped at the 40 min limit | 40.0 | 11 | $0.058 |
| t16-screen | 3 | large | passed | 22.8 | 30 | $0.032 |
| t17-term | 1 | large | stopped at the 45 min limit | 45.0 | 25 | $0.064 |
| t17-term | 2 | large | stopped at the 45 min limit; its work was merged | 45.0 | 32 | $0.062 |
| t18-run | 1 | large | failed a regression test | 13.8 | 55 | $0.015 |
| t18-run | 2 | large | passed | 18.0 | 60 | $0.020 |

- Parallel runs: no fault of the supervisor showed. No attempt waited for a server in wave 1. In wave 2 the third attempt of t16-screen waited 600 s for the large model, which t17-term was using.
- Fast model at 131,072 tokens: it wrote about 93 tok/s at the start of a conversation and 9 to 10 tok/s once the conversation was long. Both failed attempts of t16-screen ended inside one turn of 12,000 and 22,000 tokens at that speed. At 65,536 tokens the same model had written a 22,000-token turn at 31 tok/s. Where between the two sizes the speed falls is not measured.
- Orchestrator faults: (1) one acceptance check of t17-term could not be met by a correct renderer, which cost both of its attempts; the check was corrected and the second attempt's work then passed every check unchanged. A third attempt, on the fast model, was stopped by hand and has no record. (2) The text of t18-run did not mention an older test of the binary that the task changes the ground for, which cost its first attempt.
- Review (CHK-7): seven defects found in five tasks and fixed before merging; t17-term has no review record because its run was stopped by hand.
- No tool call in any recorded transcript of these tasks names the off-limits file. No Claude route was used.

**Not available / not done**
- What Claude worker runs cost against the plan's usage limits is still unmeasured (OI-6).
- More than one worker at a time is built for separate tasks since 2026-11-25 and not yet measured (deliverable 6). Jim asked on that date for two workers at once, one on each model, from milestone 3 of the first project onward.
- Kata is installed (stated by Jim on 2026-11-22). Its version and database directory are not recorded here, and it has not been evaluated or set up for any project.

## 3. Requirements

### Roles
- ROLE-1. The orchestrator MUST own requirements-to-plan work, task decomposition, review of results and integration. It MUST NOT route those to a local model.
- ROLE-2. Routine implementation tasks MUST go to a local worker first. A task goes to a Claude worker or to the orchestrator itself only after the local route has failed its checks, or when recorded results (CHK-8) show that kind of task fails locally.
- ROLE-3. Jim decides requirements, trade-offs, scope changes and anything irreversible. The system MUST bring such a decision to him as a short question with options, and MUST NOT decide it for him.
- ROLE-4. Delegation MUST need no manual relaying by Jim. He must be able to state a requirement and later review a result.

### Orchestrator and worker separation
- SEP-1. Your own session MUST keep talking to Anthropic. `ANTHROPIC_BASE_URL` and the other local-endpoint variables MUST be set only in the environment of a local worker's subprocess, never in a shell profile, a Claude Code settings file or your own environment.
- SEP-2. A local worker MUST run as a separate headless process started by a program, with its own context.
- SEP-3. Before starting a local worker, the launcher MUST confirm through `GET /v1/models` that the expected model id is present and reported as loaded, because the server does not reject a wrong name.

### Paths and approvals
- SAFE-1. You (the orchestrator session) and the supervisor MAY write only in: `$HOME/programming`, `/mnt/win_f/llms`, `/mnt/coldstorage`, Claude Code's own configuration and state directories, dev tool directories [`$HOME/.cargo`,] (flag others that come up to be added here) and `/tmp`. Reading elsewhere is allowed.
- SAFE-2. A worker MAY write only in: its own task's working copy inside the project directory, `/tmp`, and Claude Code's own configuration and state directories, and any dev tool directory the project's settings list, such as a build tool's download cache. Reading elsewhere is allowed, except as SAFE-9 says.
- SAFE-3. If an issue tracker with its own database directory is adopted, that directory is an added write path for the supervisor and the tracker's own processes only.
- SAFE-4. Each task MUST run isolated from other tasks and from the main branch, so a failed or runaway task can be discarded without loss.
- SAFE-5. A worker MUST NOT be able to change its task's acceptance tests or the supervisor's configuration.
- SAFE-6. You MUST ask Jim before any `sudo` step. Package installs that need no `sudo`, runtime downloads and model downloads need no approval.
- SAFE-7. Unattended work MUST NOT land on a project's main branch. A merge to main MUST have Jim's approval until the escaped-defect rate has been measured and he relaxes the rule. (*Escaped defect*: a defect that passed every check and was found later.)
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
- CHK-9. Routing SHOULD rest on first-pass yield measured on Jim's own tasks, per project and per kind of task, not on published benchmark scores. (*First-pass yield*: the share of tasks that pass all checks on the first attempt.)

### Models and storage
- MOD-1. A coding model SHOULD run at 8-bit quantization where it fits, unless a measured comparison on Jim's tasks shows a lower-precision build is as reliable. Jim's concern is that lower precision produces more small syntax errors over long coding runs.
- MOD-2. Any choice of model, quantization, runtime or GPU layout MUST be judged by measurement on this machine (decode speed, prefill speed, first-pass yield), and the measurement recorded with its date, layout and command.
- STO-1. Model and runtime downloads MUST go under `/mnt/win_f/llms`, in a directory structure of your choosing, with symlinks from there to wherever a tool expects them. Developer tools installed without `sudo` go under `/mnt/win_f/llms/tools/<name>`, and a project's gate script refers to them by absolute path.
- STO-2. When the NVMe runs short, models MAY be moved to `/mnt/coldstorage/llms`. Check free space before a download.
- STO-3. The Hugging Face token and any other credential MUST NOT be written into a repository, a results file or a command recorded in one.

### Software and licences
- LIC-1. Apart from Jim's paid Claude plan, every component MUST be open-source or free of charge.
- LIC-2. No project is commercial at present. If that changes, the licence of Qwen3.8-Flash-Next (Qwen Community License) MUST be re-read before further use.

### Overview and escalation
- DOC-1. The spec MUST contain an architecture overview that a reader can follow without reading code: the parts, what each is responsible for, the data and control flow between them as diagram(s), and which parts are built, drafted or missing. Each part MUST name the file or directory to open for more detail. The overview is Appendix A.
- DOC-2. A change to the system's parts, flows or status MUST update the overview and its "last updated" line in the same piece of work. A milestone MUST NOT be reported as passed while the overview is out of date.
- DOC-3. Anything escalated to Jim MUST state, in this order: the decision or action needed from him; the part of the architecture overview where the problem sits, by its name there; what was tried and ruled out; and the files to open first, most useful first. It MUST be readable without the chat that produced it.

### Feedback on the working conditions
- META-1. At every milestone report, and whenever Jim asks, you MUST report what in the working conditions held the work back. The report MUST list:
  - each rule, file permission, sandbox limit or missing tool that blocked or slowed a step, with what it cost;
  - each workaround you used where a direct approach was closed to you, with what the direct approach was;
  - for each of those, the change to a rule, permission or tool that would have removed it, as a proposal for Jim.

  You MUST NOT make such a change yourself. When there is nothing to list, the report MUST say so. The same applies to what workers ran into, as far as their transcripts and failed checks show it.

### Later scope: planning and tracking (do not build yet)
Keep these in mind so the supervisor does not rule them out.
- PLAN-1. Each project keeps in git: a spec with stable requirement IDs, an ordered list of milestones with exit criteria, and a record of design decisions.
- PLAN-2. Only the current milestone is decomposed into tasks, with dependencies between them, and every requirement in it traces to a task and a test.
- PLAN-3. Something unanticipated found in testing becomes a new task if it is a defect, or a proposed spec amendment if the spec has a gap or conflict. Amendments that change scope wait for Jim.
- PLAN-4. Task state SHOULD live in an issue tracker with a command-line interface. Kata (https://www.katatracker.com/; as of 2026-11-13; re-verify) is the candidate Jim named. It is to be evaluated before adoption; plain files in git are the fallback.
- PLAN-5. The system is set up on any project directory in one step that records that project's gate commands, protected paths and bounds, and for an existing repository its current test failures. Gate commands that apply to every task, and rules every worker must be told, are recorded once per project and not repeated in each task.

## 4. Latitude

Your choice; state it and the reason, and fold these into the overview so it can't be lost in an ephemeral chat session.
- The supervisor's language and structure, and the formats of its task and outcome files.
- How isolation is done. A git worktree per task was the design intent.
- What bounds a run and what "no progress" means. Design-work starting values: 2 attempts per route, 40 turns, 30 minutes and 400 changed lines per attempt; no change to the diff for 8 turns or the same tool call three times counts as no progress. Added after the first project: no output at all for 600 s counts as a hung worker.
- The escalation order. Design intent: retry on the same local model, then a larger local model if one is running, then a Claude worker (Sonnet; Haiku for trivial tasks), then you, then Jim. Added after the first project: an attempt that passes the task's own acceptance commands and fails only a project-wide gate earns one more attempt on the same route.
- Routing thresholds. Design-work starting values: stop sending a kind of task to a route when its first-pass yield falls below 50% over its last ten tasks; examine one passed task in five closely.
- How tasks are grouped into kinds.
- Which tools a worker is allowed, per project.
- Whether a worker is driven by headless Claude Code, which is known to work, or by another open-source agent harness.
- How many workers run at once.
- How Jim is told that a decision is waiting.
- How you measure speeds. Strata's web dashboard is what Jim used.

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
- CHK-8: the record of those runs exists and can be queried by route and kind of task.
- SAFE-7: after an unattended batch, the main branch is unchanged.
- MOD-2, STO-3: each measurement is in the results file with date, layout and command, and the file contains no credential.
- META-1: each milestone report has a section on working conditions with the three lists, or the statement that there was nothing to list.
- DOC-1 to DOC-3: a reader with only the spec can name the part responsible for a given failed check. A forced escalation to Jim produces a note with the four items of DOC-3.

## 7. Deliverables

In this order, one at a time (HOW-1). Files go in `$HOME/programming/push-my-buttons`. Measurements go in one dated results file there.

1. **Realistic-context measurement.** Start Strata. Build a task whose first request is about 20,000 input tokens as the server counts them, and run it three times. Report wall time, turns, pass rate, and prefill speed with the prompt size beside each figure.
2. **RAM-headroom measurement.** Run a large parallel build beside the loaded model. Report decode speed during the build against the same session's idle figure, and whether the machine swapped.
3. **Fast-model comparison.** Jim approved testing a smaller model on the RTX 4090 with a large model on the two Ada cards plus RAM. Qwen3.8-27B was the design-work candidate for the 4090; verify the repository and file names yourself. Determine whether Strata can be confined to the Ada cards. Run the smoke test and the deliverable-1 task on each model in that layout. Other models and runtimes are yours to try if the results suggest it.
4. **A written recommendation on OI-1**, with the measurements that support it. Jim decides.
5. **The supervisor**, meeting SEP-1 to SEP-3, SAFE-2 to SAFE-5, SAFE-7 and CHK-1 to CHK-8, shown by the verification in section 6.
6. **Concurrency measurement.** Find how many workers at once give the most finished work per hour. Start with two, one on each model, then raise the number of workers on the fast model step by step. At each step report tasks passed per hour, first-pass yield, decode and prefill speed per request, time to first token, peak RAM and VRAM, swap use, and attempts lost to a time limit or an out-of-memory failure. Stop raising the number when throughput falls or a server fails. Repeat the sweep with small tasks and with tasks of the size of the first project's largest module, because the best number may depend on task size. Parallel runs are built into the supervisor only if the figures support it. Not started.

## 8. Open issues

- OI-1. (Resolved in draft 6.) **Serving layout.** Jim chose (b) on 2026-11-22: Qwen3.6-35B-A3B at 4-bit on the RTX 4090 as the first route, and Qwen3.8-Flash-Next at 8-bit on the two Ada cards plus RAM as the second. Evidence: `RECOMMENDATION-OI-1.md`. The options were: (a) One large model on all three GPUs, as measured. (b) A smaller fast model on the RTX 4090 and a large model on the two Ada cards plus RAM, escalating from the first to the second. (c) Something else the measurements suggest. Default until deliverable 4: (a).
- OI-2. (Resolved in draft 4.) **Orchestrator model.** Fable, which Jim's Max plan includes.
- OI-3. (Resolved in draft 6.) **First project.** The terminal grid-world engine specified in `TURTLE_SPEC.md`, built in a `turtle` subdirectory of `push-my-buttons`. Milestone 1 of 6 is merged to its `main`. Milestone 2 is complete on its `integration` branch and waits for Jim's approval to merge (section 2).
- OI-4. **Other large models.** GLM-5.3-Flash (under the Maya runtime, https://github.com/mw00/project-maya) and DeepSeek-V4.1-Flash (under Strata) were candidates. Default: test them only if the current model leaves a gap. Jim, 2026-11-22: take this up after the first project (OI-3) is complete.
- OI-5. **Monitors.** They use VRAM on the RTX 4090. Moving them to an Ada card matters only under layout (b), and needs Jim.
- OI-6. **Claude worker on a subscription plan.** Whether headless Claude Code can run on subscription sign-in from a supervisor, and what it costs in usage limits, was unverified. Answered in part on 2026-11-22: a headless Claude worker started by the supervisor ran on the subscription sign-in, with no API key, and passed a task on the Sonnet route (`REPORT-2026-11-22.md`). Still open: what such runs cost against the plan's usage limits, which is not measured.

## Appendix A. Architecture

**Last updated:** 2026-11-25 12:45 PST. Draft 19: section 2 gained the measurements of turtle's milestone 3, run with two workers at once. Workers now emit their output piece by piece and every transcript line carries its time of arrival. `bin/lw_follow.py` prints that output as it is written, for the task given with `--task` or chosen from a prompt when several workers run; each section starts with the time, the turn number, the prompt size and the last turn's writing speed, and each turn ends with its own figures. Layout B is serving on Strata, the fast model with a 131,072-token context, at which it is slow in long conversations. `PERMUTATIONS.md` lists every model and layout permutation tested or still to test.

This appendix is the overview that DOC-1 requires. It describes the system as built, not as required. Whoever changes the system updates this appendix and its timestamp in the same piece of work (DOC-2), and updates the status table when a milestone is passed. Its purpose is to let Jim see the whole system and know where to start looking when something is escalated to him; A.5 is the index for that. Where it disagrees with the code, the code is right and this text is out of date.

### A.1 Status

| Part | State on the date above |
| --- | --- |
| Model serving, layout (b) | Running. Two Strata servers, one per model. |
| Worker launcher (`lw/worker.py`) | Built. Used for every measurement in `RESULTS-2026-11-22.md`. |
| Sandbox (`lw/sandbox.py`) | Built. |
| Supervisor (`lw/supervisor.py`, command `bin/lw`) | Built. 33 real tasks passed on local models and three on Sonnet. Its failure path has run on real work as far as the orchestrator route: retries on one route, moves from the fast model to the large one, two tasks that fell through to Sonnet, and one handed to the orchestrator. The Jim route has been reached only by scripted stand-in workers. Since 2026-11-23 a second run of a task keeps the first run's attempts, transcripts and branches; that has run only in scripted tests. |
| Attempt records and routing (`lw/records.py`) | Built. |
| Planning loop (PLAN-1 to PLAN-3) | Not built. A draft is in `docs/PLANNING-LOOP-DRAFT.md`. The orchestrator does this work by hand. The first project uses a light form: `MILESTONES.md`, `DECISIONS.md` and task files that name spec sections, with no trace check. |
| Issue tracker (PLAN-4) | Not built. Kata is installed and not evaluated. |
| Review command (`lw review`, `lw reviews`) | Built on 2026-11-23. Records a verdict and the defects found with the task's outcome, and prints the review log with the escaped-defect count. `--attempt N` reviews a passing attempt of an earlier run and `--takeover COMMIT` reviews work the orchestrator finished itself; both were added after two of the first project's thirteen reviews had to be recorded by hand, and have run only in scripted tests. |
| Merge command | Not built. The orchestrator merges with git directly. |
| Project-wide gates, rules file, tool directories, hidden paths, fixed base commit, hung-worker limit, gate-only retry | Built on 2026-11-23, each covered by a scripted test. The tool directory, rules file, project-wide gate and fixed base commit have run on real work; the others have not. |
| Parallel workers | Built 2026-11-25: several `lw run` processes may work in one project at once, each on a different task. Tested with stand-in workers only. Not measured on real work (deliverable 6). |
| Escalation notes in the form of DOC-3 | Built on 2026-11-23, covered by a scripted test. The note gives, in order, the decision needed, the part of this appendix concerned, what was tried, and the files to open first. No real task has reached Jim yet. |
| Stall rule that counts reading as progress | Built on 2026-11-23, covered by scripted tests. Not yet run on real work. |
| Server settings recorded and checked per attempt | Built on 2026-11-23, covered by scripted tests and read from both live servers. A project may state the settings it expects; the first project expects temperature 0.1 on both local routes. |
| Library documentation for workers (`lw reference`, `lw/apidoc.py`) | Built on 2026-11-23, covered by scripted tests. Built for the first project: 218 text pages for its two crates. No worker has used it yet. |
| First real project (OI-3) | Milestone 1 of 6 merged to `turtle`'s `main`. Milestone 2 complete on its `integration` branch, not merged to `main`. |

### A.2 The parts

Paths are relative to `~/programming/push-my-buttons` unless they start with `.lw/`, which is inside the project being worked on.

| Part | What it is and is responsible for | Open for more detail |
| --- | --- | --- |
| **Jim** | Decides requirements, trade-offs and merges to `main`. Receives what no other part could resolve, in the form DOC-3 requires. | Section 3 of this spec, under Roles; `.lw/inbox/jim/` |
| **Orchestrator** | An interactive Claude Code session on the Fable model, talking to Anthropic. Plans, writes task files and acceptance tests, runs the supervisor, reviews passed work against the goal, and takes over tasks the workers fail. | `HANDOFF.md`; `.lw/tasks/`; `.lw/inbox/orchestrator/` |
| **Supervisor** | A Python program the orchestrator runs as a command. It contains no model. One `lw run` process takes one task at a time through the steps in A.4 and never merges; several such processes may run in one project at once on different tasks. | `lw/supervisor.py`; `tests/test_supervisor.py` for its behaviour case by case; `.lw/project.toml` for a project's settings |
| **Worker** | A headless Claude Code process, started by the supervisor for one attempt and ended with it. Which model answers it is set by its route. It is asked for its output piece by piece as the model writes it, and the supervisor adds the time of arrival to every transcript line as `lw_time`, in seconds since the epoch. | `lw/worker.py`; a run's transcript in `.lw/runs/<task>/` |
| **Sandbox** | The confinement around a worker and around the check commands. Decides what they can write, and which listed paths they cannot read. | `lw/sandbox.py` |
| **Route** | Names where a worker's requests go. `fast` and `local` are the two local model servers. `haiku` and `sonnet` are Claude models on Jim's subscription sign-in. `orchestrator` and `jim` are not workers: reaching one hands the task to that party. | `routes` and `[models.*]` in `.lw/project.toml` |
| **Model servers** | Two Strata processes. The fast model, Qwen3.6-35B-A3B at 4-bit, is on the RTX 4090 at port 8082. The large model, Qwen3.8-Flash-Next at 8-bit, is on the two Ada cards plus RAM at port 8080. Both offer the Anthropic Messages API, which is why Claude Code can use them unchanged. | `HANDOFF.md` for the start commands; `serving/` and `/mnt/win_f/llms/Strata/terminal/` for the configs and logs |
| **Records** | One line per attempt, and the yield figures computed from them that decide routing. | `lw/records.py`; `.lw/records/attempts.jsonl`; `lw status` and `lw query` |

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
    Orch -->|"asks approval to merge to main"| Jim
```

### A.4 How the supervisor runs a task

**What it is given**

- Project settings in `.lw/project.toml`: the regression commands, the gate commands every task must pass, protected paths, tool directories workers may write, paths hidden from workers, the commands that build library documentation, the order of routes with the server settings each local route requires, and the limits on a worker. `lw init` writes a starting file.
- Optionally a rules file named in the settings. Its text is added to every worker's prompt, because local workers run in Claude Code's bare mode and do not load a project's `AGENTS.md` or `CLAUDE.md`.
- A task file, `.lw/tasks/<id>.toml`: the goal in words, the paths the worker may change, and the acceptance commands that must succeed.
- Optional test files in `.lw/tasks/<id>.files/`. The orchestrator writes them, the supervisor copies them into the working copy, and the worker may not change them (CHK-1).
- Optionally library documentation in `.lw/reference/`, built by `lw reference` from the project's `reference` commands. `lw/apidoc.py` turns a documentation tool's HTML pages into plain text files with an index. When the directory holds files, every worker's prompt names it and tells the worker to look an interface up there before reading a library's source. Each attempt records whether it had this.
- A baseline, recorded by `lw init`: which regression tests already fail at the current commit, so that an old failure is not blamed on new work.

**One attempt**

1. **Working copy.** The supervisor creates a git worktree, which is a second checkout of the same repository, on its own branch `lw/<task>-a<N>`, and copies the task's test files into it. The branch starts from the commit given to `lw run --base`, or else from the commit the project's main checkout had checked out when `lw run` began. The commit is resolved once per run and recorded in each outcome, so the orchestrator may commit in the main checkout while a run is in progress. A task that depends on another's work still has to start after that work is merged.
2. **Launch.** It checks that the route's model is listed and loaded, and refuses to start otherwise (SEP-3). For a local route it also reads the server's shared default settings from `GET /settings` and stores them with the attempt, because a worker's requests name no sampling values and the server's defaults decide them. When the project states the settings a route requires and the server differs, the attempt fails the check `settings` before any worker starts, and the task goes straight to the orchestrator instead of to the next route. Then it starts a headless Claude Code process in the working copy with the task as its prompt. For a local route the endpoint variables are set only in that process's environment (SEP-1).
3. **Sandbox.** The worker runs inside bubblewrap, a Linux tool that needs no root rights. Inside it the whole file system is readable except the paths the project hides (SAFE-9), and only the working copy, `/tmp`, Claude Code's own state and the project's tool directories can be written (SAFE-2). The network stays reachable (SAFE-8).
4. **Watching.** The supervisor reads the worker's output as it arrives and stops the worker at any of five limits: number of turns, wall time, turns without progress, the same tool call repeated, and a set time without any output. A turn makes progress when the working copy changed during it or when it made a tool call the worker had not made before in that run, so a worker that is reading new files is not stopped and one that repeats itself or only writes text is. The limits are in the `[bounds]` table of `project.toml`.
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

- Routes are tried in the order the project lists. Under layout (b) that is `fast`, `local`, `sonnet`, `orchestrator`, `jim`.
- Each worker route gets a set number of attempts, given by `attempts_per_route`, or by `attempts` in the route's own `[bounds.routes.NAME]` table, which can also hold that route's time limits. A route that has no task result yet starts with a 4-hour time limit, a 1-hour no-output limit and one attempt, and is tightened after its first result (approved by Jim on 2026-11-25, after a 1-hour limit set in advance made four runs on a new model useless). The orchestrator applies this when it adds a route; the supervisor does not enforce it. A route gets one more when an attempt failed only `project_gate`.
- The next attempt's prompt carries the name of the failed check and its output (CHK-6).
- Reaching `orchestrator` or `jim` ends the run. The supervisor writes a note into `.lw/inbox/` in the form DOC-3 requires: what is needed from the reader, the part of this appendix concerned, what was tried, and the files to open first, followed by the goal and each attempt's output. For `jim` it also raises a desktop notification.
- `lw run --routes R,R,...` sets the route order for one run, in place of the task's and the project's. It is how one model is measured on a task without a more capable route taking the task over.
- A task can be run again. The new run continues the attempt numbers, so the earlier run's transcripts, patches and branches stay, and the outcome file lists the attempts of every run with the number of their run. A worker is told only about failures of its own run.

**Records and routing**

- Every attempt is appended to `.lw/records/attempts.jsonl` with its route, kind of task, wall time, turns, token counts and result (CHK-8). A worker that was stopped writes no result line, so its turns are counted from its output and its token counts are recorded as zero.
- `lw review <task> accept|reject` records the orchestrator's verdict, a note and each defect found. By default it reviews the attempt that passed in the latest run; `--attempt N` names a passing attempt of an earlier run, and `--takeover COMMIT` reviews work the orchestrator finished itself after a hand-off. `lw reviews` prints the log and how many reviewed tasks had a defect that passed every check.
- From these the supervisor computes first-pass yield: the share of tasks a route passed on its first attempt. An attempt whose worker never started, with the check `launch` or `settings`, is left out.
- A route is skipped for a kind of task when its yield over its most recent tasks of that kind falls below a threshold. Both numbers are in the `[routing]` table.
- A set fraction of passed tasks is marked for close review by the orchestrator, also set in `[routing]`.
- `lw status` and `lw query` print these figures.

**What the supervisor does not do**

- It does not judge whether passing work meets the goal. The checks catch only what commands can catch; the rest is the orchestrator's review.
- It does not merge. Passed work waits on its branch, and `main` moves only with Jim's approval (SAFE-7).
- It does not plan or split work into tasks.
- One run makes one attempt at a time. A second `lw run` process may work on another task in the same project. Lock files in `.lw/locks/` keep the runs apart: a task can have one run; an attempt on a local model server waits until no other run's worker is using that server, and records the wait as `waited_s`; the server is released before the attempt's checks run. Routes that share a server address share its lock. Claude routes do not wait. Not measured: how two workers at once affect speed and yield.

### A.5 Where to start when something is escalated

Every failed attempt is recorded with the name of what failed it. That name points to a part in A.2. The supervisor's hand-off notes are written from the same table, kept as `_ESCALATION` in `lw/supervisor.py`; change both together.

| What the record or note says | Part where the problem most likely sits | Open first |
| --- | --- | --- |
| `launch` | Model servers or route | `curl -s localhost:PORT/v1/models`; the server's log; `[models.*]` in `.lw/project.toml` |
| `settings` | Model servers or route | `curl -s localhost:PORT/settings`; the `expect` entry of the route in `.lw/project.toml` |
| `bound:timeout`, `bound:no_progress`, `bound:repeat_call`, `bound:idle`. A worker that reaches the turn limit just ends, and the checks then name the failure. | Worker, or a task too large or unclear for the model | The transcript in `.lw/runs/<task>/`; then the task file's goal; then `[bounds]` in `.lw/project.toml` |
| `protected_paths`, `allowed_paths` | Worker went outside the task, or the task's allowed paths are too narrow | The patch in `.lw/runs/<task>/`; `allowed` in the task file |
| `no_change` | Worker | The end of the transcript, for what the worker concluded |
| `diff_size` | Task too large, or the limit too low for the project | The patch; `max_changed_lines` in `.lw/project.toml` |
| `acceptance` | Worker's code, or an acceptance test that asks for the wrong thing | The check output in `.lw/runs/<task>/`; the test files in `.lw/tasks/<id>.files/` |
| `project_gate` | Worker's code, usually a lint or documentation warning | The `gate-N.log` file in `.lw/runs/<task>/`; `[gates]` in `.lw/project.toml` |
| `off_limits` | Worker reached for a source the project forbids. Report to Jim. | The transcript in `.lw/runs/<task>/`; `hidden` in `.lw/project.toml` |
| `regression` | Worker's code broke something else, or a test that passes only sometimes | The check output; the baseline recorded by `lw init` |
| `route_skipped` | Records and routing | `lw query` for that route and kind of task; `[routing]` in `.lw/project.toml` |
| Passed every check but wrong | Orchestrator's review, or acceptance tests that are too weak | The branch's diff against the task's goal |
| A check behaves wrongly, or a write lands where it should not | Supervisor or sandbox | `tests/test_supervisor.py`; `lw/supervisor.py`; `lw/sandbox.py` |
### A.6 Settings a Rust project needs

Measured on the first project.

- `tool_dirs = ["~/.cargo"]`, so Cargo can download crates inside the sandbox.
- `fail_line = '^test .* \.\.\. FAILED$'` and the regression command `cargo test --locked`.
- Warnings as failures: lint levels in the `[lints]` table of `Cargo.toml`, plus a gate script that also fails on any output line that starts with `warning`. Cargo prints some warnings about the manifest that no lint level can turn into errors.
- A dependency is added by the orchestrator in the milestone that first uses it. Cargo warns about a dependency nothing uses, and `Cargo.toml` is a protected path.
- `max_changed_lines` of 800. A documented Rust module of the first project ran to about 400 lines before its tests.
- `max_turns` of 80 for a task that uses a crate the worker must read up on. With 40, a worker used every turn. `stall_turns` is back at 15 now that reading counts as progress; while only file changes counted, 15 stopped workers that were still reading the crate's source.
- `reference` commands that run `cargo doc --locked --no-deps -p <crate>` and then `python3 -m lw.apidoc target/doc/<crate> "$LW_REFERENCE_DIR/<crate>"` for each library a worker must look up. Without it, the passing attempts of milestone 2 spent 47 to 73 turns, much of it reading the Lua crate's source.
- A rule against running `cargo fmt` over the project. It reformats the supplied test files, which then fail `protected_paths`.
- Lint the acceptance tests before a task uses them. The gate's lints cover test files, and a worker cannot edit a supplied test.

## Appendix B. Decision ledger (condensed)

| Spec item | Source | Provenance |
| --- | --- | --- |
| Purpose, ROLE-1 to ROLE-4, LIC-1, need for checks and self-detected intervention | Turn 1 | USER |
| S1, S2, PLAN-5, Windows nongoal, SAFE-7 (merge approval) | Turn 3 | USER |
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
| OI-1 | Turn 6 ("trial run"); Jim's decision after the night run of 2026-11-22 | USER |
| OI-2, plan fact | Review comment on draft 3 ("switched to the Max plan, Fable is included") | USER |
| OI-3 | Turn 5 (left blank); turn 12; Jim's choice after the night run of 2026-11-22 | USER |
| DOC-1 to DOC-3 | Jim, 2026-11-22, after reading the first architecture appendix: he needs the overview to know where to start on escalated issues; wording approved by him | USER |
| OI-4 timing | Jim's instruction after the night run of 2026-11-22 | USER |
| OI-6 | Supervisor run on the Sonnet route, 2026-11-22 | MEASURED; usage cost still OPEN |
| SAFE-9, deliverable 6, and the draft 10 additions to HOW-1, SAFE-2, CHK-1, CHK-7, STO-1, PLAN-5 and section 4 | Orchestrator's proposals 1 to 13 after milestone 1 of the first project; Jim approved each on 2026-11-23 and widened the concurrency measurement | USER |
| Hand-off file | Jim, 2026-11-23: `HANDOFF.md` is updated only when he is ready to move to a new chat, and the overview is kept in Appendix A alone | USER |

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
