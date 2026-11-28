# Measurement log of the local-worker system

Every measurement behind `SPEC-local-worker.md`, oldest first, each with its
date, layout and conditions (MOD-2). The spec's section 2 states only the
findings; this file is the record they rest on. Add a dated block at the end
for each new measurement and leave the earlier blocks as they were written:
a block describes the system as it was on its date.

Other records:
- `RESULTS-2026-11-22.md`: the first night's measurements for deliverables 1 to 3 and the supervisor's verification.
- `RECOMMENDATION-OI-1.md`: the evidence for the serving layout.
- `PERMUTATIONS.md`: one row per model and layout permutation, tested or still to test.
- `results/`: raw figures per probe and per attempt.
- A project's `.lw/records/`: one line per attempt and per review.

In the blocks below, "this section" and "section 2" mean this file, "OI-n" is an open issue of the spec as it stood on the block's date, and layout B's fast and large models are those of the spec's section 2.

## Layout A trial (2026-11-22)
- Strata serving `qwen3.8-flash-next-unsloth-q8_0` (Qwen3.8-Flash-Next, Unsloth 8-bit build, file about 188 GB) across all three GPUs plus RAM, with a 131,072-token context.
- Endpoint: `http://localhost:8080`, Anthropic Messages API at `/v1/messages`. `GET /v1/models` returns the model id above with `"status": {"value": "loaded"}`.
- VRAM in use with the model loaded: 23,082 MiB (4090), 19,538 MiB and 19,422 MiB (Ada cards).
- From the dashboard: decode 37.4 tokens/s; prefill between 34 and 301 tokens/s (prompt sizes not recorded); time to first token 8.25 (unit not recorded, probably seconds).
- With the model loaded, `free -g` showed used 154, free 3, buff/cache 123, available 122, and each NUMA node showed about 2 GB free. Whether a large build can run beside the model without slowing it is untested.
- Strata appears to ignore the `model` field of a request: one run sent a placeholder name and the loaded model answered. This is inferred from one log.

## Worker smoke test, passed 6 of 6 (2026-11-22)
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

## First project, milestone 1 (2026-11-22 and 2026-11-23)
The first project is in `turtle/`, a git repository of its own that the outer `.gitignore` excludes. Milestone 1 is eight Rust modules with no Lua and no terminal code. Each was one supervisor task of kind `rust-pure-module`, with acceptance tests written by the orchestrator. The work is on turtle's `integration` branch; `main` holds only the scaffold commit. Sources: `turtle/.lw/records/attempts.jsonl`, `turtle/REVIEWS.md`.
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

## First project, milestone 2 (2026-11-23)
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
- Supervisor faults found: (1) running a task again restarted its attempt numbers, so the earlier outcome and transcripts were overwritten; (2) `lw review` refused a task that was handed off or whose passing attempt belonged to an earlier run, so two verdicts were recorded by hand; (3) the stall limit counted turns without a file change, which cannot tell research from idling. All three were fixed later the same day.
- Orchestrator fault: acceptance tests were compile-checked before use but not linted, and the project gate lints them. They are now linted first.

## Sampling temperature of the local workers (2026-11-23)
*Temperature* scales how random the choice of each next token is: 0 always takes the likeliest token, 1.0 samples from the model's own distribution.
- Measured: a worker's request carries no `temperature`, `top_p` or `top_k`. A capture server recorded the request Claude Code sends with the supervisor's worker environment; it carries `max_tokens` 32000 and adaptive thinking.
- So the server's default applies. Strata takes the first of: the request, the Chat settings shared with other apps, the config's `sampling` block, the model card (`serve/server.py`, `Service._run`).
- Until 2026-11-23 08:57 PST neither server had shared Chat settings and neither config has a `sampling` block: the servers' output shows no settings loaded at their start on 2026-11-22 and none set before that time. Every worker turn of milestones 1 and 2 therefore ran with the model card's thinking set: temperature 1.0, top_p 0.95, top_k 20, and on the fast model also a presence penalty of 1.5. This is derived from the server code and its output; the per-request log does not record sampling.
- At 08:57 Jim shared Chat settings on both servers: temperature 0.1, top_p 0.95, top_k 30 on port 8080 and 20 on port 8082. `GET /settings` confirms both. They are kept in a `.shared-settings.json` file beside each config and survive a restart.
- Not changed by that: the fast model's presence penalty of 1.5 still applies, because the shared settings do not set it and only a temperature of 0 removes it. The model card's own coding set for that model is temperature 0.6 with no presence penalty.
- Since draft 13 the supervisor stores the server's shared settings with every local attempt, and the first project requires temperature 0.1 on both local routes.
- Not measured separately: whether the lower temperature changes first-pass yield; the reruns below changed it together with other things. Of the 13 failed attempts of milestone 2, 8 changed no file, 1 edited a protected test, 1 failed only a lint in the orchestrator's own test, and 3 ended with code that did not compile when the worker was stopped or ran out of turns. Only those 3 are of a kind that sampling could plausibly affect.

## Reruns of two milestone 2 tasks on the local models alone (2026-11-23)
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

## Two more models on layout A, served by llama.cpp (2026-11-24)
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

## A layout B permutation on llama.cpp with Unsloth's dynamic v3.1 files (2026-11-25)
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

## First project, milestone 3, with two workers at once (2026-11-25)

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

## Fast model moved to a 98,304-token context (2026-11-25)

Jim asked for the fast model at 96k after milestone 3, with the context to be adjusted from run to run. The server was restarted on `serving/strata-qwen36-4090-96k.json` at 18:50 PST. `GET /v1/models` reports a context of 98,304. The RTX 4090 shows 23,520 MiB in use with the desktop running, the same as at 131,072 tokens. No task and no speed probe has run at this size.

## First project, milestone 4, with the fast model at 98,304 tokens (2026-11-25 and 2026-11-26)

Six tasks in four waves, on layout B on Strata: the fast model at 98,304 tokens of context on the RTX 4090, the large model on both Adas, both at temperature 0.1. Within waves 1 and 2 one task ran on each model at the same time. All attempts had the library reference. Jim then asked for three measurements on the same tasks: each local model reviewing the passed work from a fresh context, a rerun of t19 to t23 at temperature 1.0, and a test of the fast model at 0.6 with Strata's loop recovery on. A thinking loop is counted where one thinking block of 12,000 characters or more has over half of its sentences occurring three times or more. Costs are estimates from the power log and count the whole machine's draw for each attempt, so two attempts that overlapped each carry the other's share too.

### The milestone's own attempts, at temperature 0.1

| Task | Attempt | Route | Result | Minutes | Turns | Thinking loops | Cost estimate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| t19-watch | 1 | fast | passed | 80.7 | 66 | 2 | $0.108 |
| t20-session | 1 | large | passed | 25.8 | 51 | 0 | $0.035 |
| t21-overlay | 1 | fast | failed a regression test | 24.0 | 33 | 0 | $0.030 |
| t21-overlay | 2 | large | passed | 16.1 | 33 | 0 | $0.018 |
| t22-app | 1 | large | passed | 31.2 | 48 | 0 | $0.044 |
| t23-screen | 1 | fast | failed a regression test | 63.6 | 62 | 2 | $0.081 |
| t23-screen | 2 | large | passed | 40.3 | 45 | 0 | $0.055 |
| t24-run | 1 | large | passed | 32.5 | 38 | 0 | $0.045 |

- Result: the large model passed all five of its attempts; the fast model passed one of three. Both of the fast model's failures were on a unit test the worker had written itself, and in neither attempt did it run the whole test suite before it finished.
- Review (CHK-7): 14 defects in the six tasks, all fixed on turtle's `integration` branch: ten untrue or empty comments, two wrong behaviours and two pieces of unneeded code. Six are in t19-watch, the only merged task the fast model wrote. The orchestrator's review found ten; the large model's review tasks found the other four afterwards.
- Orchestrator faults: (1) the orchestrator's review missed those four defects. (2) The tests supplied with t21-overlay let a second implementation through with four wrong behaviours; four cases were added. (3) In the rerun, one fallback attempt was refused because the large server was still at temperature 0.1 when its 1.0 route was called.

### Writing speed of the fast model at 98,304 tokens

From the server's log, all 857 replies of 20 tokens or more between 2026-11-25 19:05 and 2026-11-26 17:16 PST, at all three temperatures. Speed is the reply's tokens over its writing time.

| Prompt size, tokens | Replies | Tokens written | Speed, tok/s | Replies of 2,000 tokens or more | Their speed, tok/s |
| --- | --- | --- | --- | --- | --- |
| under 20,000 | 211 | 210,847 | 38.1 | 19 | 35.9 |
| 20,000 to 30,000 | 170 | 263,748 | 28.4 | 18 | 27.7 |
| 30,000 to 39,000 | 208 | 354,028 | 22.0 | 33 | 20.9 |
| 39,000 to 50,000 | 157 | 324,725 | 18.2 | 35 | 17.6 |
| 50,000 to 65,000 | 104 | 111,983 | 16.5 | 19 | 16.2 |
| 65,000 to 80,000 | 7 | 7,636 | 13.7 | 2 | 14.3 |

- Long turns: the model wrote long turns at 36 tok/s on a short conversation and at 14 to 16 tok/s past 50,000 tokens. The slowest single reply ran at 9.8 tok/s. At 131,072 tokens the same model wrote long turns at 9 to 10 tok/s, and at 65,536 it wrote one at 31 tok/s.
- No conversation grew past 80,000 tokens: the worker compacted its conversation near 55,000 to 68,000 tokens.
- A cap on one reply: 25 replies stopped at exactly 24,001 tokens and took 9 to 32 minutes each. Strata prints the cause at start-up: it limits thinking to 24,000 of the 32,000 output tokens the worker asks for. Most of the looping turns ran on to that cap.
- Reading: of 71.7 minutes the fast server spent reading prompts in 585 requests up to the start of the 0.6 test, 48.4 minutes were prompts read again from the first token. Compaction accounts for 26.2 of them: 17.1 for the 25 requests that ask for a summary and 9.1 for the first request after each. Another 18.5 minutes went on 36 plain continuations that were read from the first token for a cause not found; no log keeps the request bodies.

### Thinking loops by model and temperature

| Model | Temperature | Attempts | Attempts with a loop | Loops |
| --- | --- | --- | --- | --- |
| fast | 0.1 | 14 | 11 | 16 |
| fast | 1.0 | 4 | 0 | 0 |
| fast | 0.6 | 3 | 1 | 5 |
| large | 0.1 | 20 | 0 | 0 |
| large | 1.0 | 5 | 0 | 0 |

- The counts take every attempt that made at least one turn: coding and review tasks alike.
- At 1.0 the fast model did not loop and used more turns: all three of its failed attempts ended at the limit of 80 turns.

### Rerun of t19 to t23 at temperature 1.0

Each task started from the commit its first run started from. The passing commits stay on their `lw/` branches and are not merged.

| Task | Attempt | Route | Result | Minutes | Turns | Thinking loops | Cost estimate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| t19-watch-t1 | 1 | fast | failed a regression test, at the turn limit | 35.9 | 96 | 0 | $0.048 |
| t19-watch-t1 | 2 | large | refused: the server was at 0.1 | 0.0 | | | |
| t19-watch-t1 | 3 | fast | failed acceptance, at the turn limit | 37.1 | 81 | 0 | $0.050 |
| t19-watch-t1 | 4 | large | stopped by hand for the shutdown | 74.5 | 18 | 0 | $0.098 |
| t19-watch-t1 | 5 | large | stopped at the 45 min limit; its work passed | 45.0 | 40 | 0 | $0.060 |
| t20-session-t1 | 1 | large | passed | 31.6 | 69 | 0 | $0.043 |
| t21-overlay-t1 | 1 | fast | passed | 77.8 | 59 | 0 | $0.105 |
| t22-app-t1 | 1 | large | stopped at the 45 min limit; its work passed | 45.0 | 43 | 0 | $0.059 |
| t23-screen-t1 | 1 | fast | changed a file outside its paths, at the turn limit | 47.3 | 81 | 0 | $0.065 |
| t23-screen-t1 | 2 | large | passed | 28.8 | 48 | 0 | $0.036 |

Defects the orchestrator's review found in the passing work, as wrong behaviours plus other defects, which are untrue or empty comments and unneeded code. The reviews of the rerun were written before the orchestrator read the local reviews of it, with one exception: the fast model's review of t21 had been read.

| Task | At 0.1: model, defects | At 1.0: model, defects |
| --- | --- | --- |
| t19-watch | fast, 1 + 3 | large, 0 + 2 |
| t20-session | large, 0 + 0 | large, 0 + 0 |
| t21-overlay | large, 0 + 0 | fast, 6 + 3 |
| t22-app | large, 0 + 1 | large, 1 + 4 |
| t23-screen | large, 0 + 3 | large, 0 + 2 |

- The columns give what the orchestrator's review found before any local review was read, so that the two runs are counted the same way. The defects the large model's reviews added later are in the next section.
- The fast model's t21-overlay at 1.0 passed every supplied test and the gate with six wrong behaviours, one of them a panic on a title that is not ASCII.
- The large model passed three tasks at both temperatures. At 1.0 against 0.1 it took 31.6 against 25.8 minutes on t20, 45.0 against 31.2 on t22 and 28.8 against 40.3 on t23. Two of its passes at 1.0 were stopped at the 45-minute limit with the work already complete.

### The local models as reviewers

Each review ran at temperature 0.1 from a fresh context with the task text, the code, the tests and the library reference. "Found" is the share of the orchestrator's defects the review reported. The first wording of the task was used for the first run and the second wording for everything after.

| Code reviewed | Reviewer | Reports written | Found | Missed by the orchestrator and confirmed in merged code | False statements | Minutes per review |
| --- | --- | --- | --- | --- | --- | --- |
| first run, t19 to t23 | fast | 5 of 5, one not in the asked form | 2 of 8 | 0 | 0 | 18 to 78 |
| first run, t19 to t23 | large, first wording | 3 of 5 | 3 of 4 | 2 | 0 | 45 to 67 |
| first run, t22 and t23 | large, second wording | 2 of 2 | 0 of 4 | 1 | 0 | 34.5 and 35.8 |
| rerun, t19 to t23 | fast | 5 of 5, one not in the asked form | 1 of 18 | 0 | 1 | 29 to 51 |
| rerun, t19 to t23 | large | 5 of 5 | 13 of 18 | 1 | 0 | 30 to 72 |

- Wrong behaviours: the large model found all seven in the rerun's code and the fast model none. On the fast model's t21-overlay the large model wrote its own version from the task text, compared the two on 500,000 random calls, and reported every difference with a fix.
- Defects the orchestrator had missed: the large model found four that hold in merged code, three untrue comments and one wrong behaviour. The fast model found none.
- Arguable findings: in the rerun the large model reported four more that the task text does not settle, each marked by it as unsure. The orchestrator had seen two and not charged them. One is open for Jim: a script that is a symbolic link into another directory is not reloaded.
- First wording: on clean code the large model went on searching for a defect it supposed was planted. Two of its five reviews ended with no report when the worker's compaction failed, and two more were first stopped at the 45-minute limit. The second wording says that nobody planted a defect and when to write the report; all seven reviews under it produced one.
- The fast model looped in 9 of its 11 review attempts, the large model in none of its 15.

### Test of the fast model at 0.6 with Strata's loop recovery on

The server ran `serving/strata-qwen36-4090-96k-looprec.json`, which adds `"reasoning_loop_recovery": "recover"`, at temperature 0.6, the value the model's card gives for coding with thinking on.

| Task | Result | Minutes | Turns | Thinking loops | Cost estimate | Defects in the passing work |
| --- | --- | --- | --- | --- | --- | --- |
| t19-watch-t06 | failed acceptance, at the turn limit | 172.4 | 81 | 5 | $0.231 | |
| t21-overlay-t06 | passed | 46.5 | 46 | 0 | $0.061 | 2 + 3 |
| t23-screen-t06 | passed | 25.9 | 72 | 0 | $0.032 | 4 + 4 |

The fast model on the same three tasks at each temperature, one attempt each except t19 at 1.0:

| Task | At 0.1 | At 1.0 | At 0.6 |
| --- | --- | --- | --- |
| t19-watch | passed in 80.7 min, 2 loops; defects 1 + 3 | failed twice at the turn limit | failed at the turn limit after 172.4 min, 5 loops |
| t21-overlay | failed a regression test | passed in 77.8 min; defects 6 + 3 | passed in 46.5 min; defects 2 + 3 |
| t23-screen | failed a regression test, 2 loops | failed at the turn limit | passed in 25.9 min; defects 4 + 4 |

- Loop recovery did not fire once. Strata prints a line each time it does, and the server's output has none. Strata's own repetition measure, run afterwards over the five looping turns of t19-watch-t06, passes its threshold 10,000 to 42,000 characters into each. The server reads the config key and its tokenizer finds the sentence the recovery replaces; what held the recovery back is not found. The test therefore measures temperature 0.6 alone.
- All five loops were in one attempt, and each ran to the cap of 24,000 thinking tokens. That attempt left debugging prints in its code and failed one of the twelve watcher tests.
- The defect counts of the 0.6 work come from probes and a reading of the diff against the task, not from a full review. In t21 a title that is not ASCII shortens the top border or panics. In t23 the traceback is not cut in the message area, the name of the kept copy is in the body where a low box cuts it, two derives of the asked interface are missing and two public methods were added to `Frame`. All of it passed the supplied tests and the gate; two test cases were added to `tests/screen_reload.rs`.
- One attempt per task is too few to rank the temperatures. The fast model passed one of the three tasks at 0.1, one at 1.0 and two at 0.6, and every piece of its passing work had at least one wrong behaviour.

### Electricity and records

- Electricity: the 48 attempts that ran on a server took 37.1 hours of attempt time and an estimated 24.9 kWh at the wall, $2.99 at $0.12 per kWh. The milestone's own 8 attempts were $0.42 of it, the 28 review attempts $1.69, the 9 attempts of the rerun $0.56 and the 3 of the 0.6 test $0.32. The dearest attempt was t19-watch-t06 at $0.23. Attempts that overlapped each carry the other's share, so the sum overstates. The smart plug is installed since 2026-11-26 and its power sensors are not enabled yet.
- No tool call in any of the 47 recorded transcripts of these tasks names the off-limits file, the orchestrator's reference build or its review notes. No Claude route was used.

## First project, milestone 5: the sample worlds (2026-11-26 and 2026-11-27)

Three tasks, one after the other, on the layout and settings of milestone 4: the fast model at 98,304 tokens on the RTX 4090, the large model on both Adas, both at temperature 0.1, every attempt with the library reference. Two things were new. Before each task ran, the orchestrator broke its own reference solution one way at a time and counted the breaks the acceptance tests caught (`docs/TESTING.md` section 5). After the fast model passed, the large model reviewed the work from a fresh context (ROLE-5), and the orchestrator wrote its own review before reading that one. Thinking loops are counted as in milestone 4. Output tokens are not recorded for an attempt that was stopped.

### The milestone's own attempts

| Task | Attempt | Route | Result | Minutes | Turns | Output tokens | Thinking loops | Cost estimate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| t25-life | 1 | fast | passed | 4.9 | 24 | 7,590 | 0 | $0.005 |
| t26-world-terrain | 1 | fast | passed | 39.4 | 30 | 35,960 | 1 | $0.050 |
| t27-world-play | 1 | fast | stopped: the same call three times | 115.4 | 16 | | 4 | $0.154 |
| t27-world-play | 2 | large | stopped at the 45-minute limit with nothing written | 45.0 | 44 | | 0 | $0.049 |
| t27-world-play | 3 | large | passed | 44.6 | 30 | 42,800 | 0 | $0.047 |

- The fast model passed two of three tasks at the first attempt. Its work on t26 had two wrong behaviours that every test passed.
- t27, fast model: it wrote the file twice, and it thought four times to the cap of 24,000 thinking tokens or near it, 10 to 22 minutes each, with 85 to 97% of the sentences repeated. It came out of the last three with the same call, reading the same 80 lines of the test file, and the supervisor stopped it at the third. The cap ended each loop and did not end the looping: 71 of the 115 minutes went to the four blocks. Its world failed 9 of the 15 tests.
- t27, large model: the first attempt built a model of the map and of the tests in Python and had not begun `world.lua` when the limit came. The second read, probed the engine, wrote the whole file once and passed every test at the first run, 26 seconds inside the limit.
- Review (CHK-7): 10 defects in the three tasks, all fixed on turtle's `integration` branch: three wrong behaviours, five untrue comments and two pieces of unused code. Two are in t25, seven in t26 and one in t27. A map that repeats, first counted as an eleventh, is not charged: Jim's reading on 2026-11-27 is that the task asked only for a number that looks random. All three wrong behaviours had passed every supplied test.

### The wrong-solution check

| Task | Variants | Caught before the task ran | Wrong behaviours that still passed |
| --- | --- | --- | --- |
| t25-life | 27 | 27 | 0 |
| t26-world-terrain | 74 | 74 | 2 |
| t27-world-play | 76 | 67 on the merged map, 76 on the orchestrator's own | 1 |

- t27's count on the merged map: of the nine that survived, seven change a part of the orchestrator's map that the merged world does not have, one was closed with a new test before the task ran (crabs that enter the camp), and one stays open: a hash that mixes the seed in last makes seeds six apart the same map moved by 42 tiles, and the test tries moves up to 24.
- The check did not prevent the three leaks. Its variants each broke one stated rule in the orchestrator's own design. The two of t26 were seeds that give nearly one map, which follows from a hash that does not mix, a part the task leaves to the worker, and stone that does not stand in clumps. The one of t27, two crabs on one tile, had two variants that were caught by a test of another point. `docs/TESTING.md` sections 3.6 and 3.7 give the reasoning. Three tests were added and one was widened.

### The large model as reviewer of the fast model's passes (ROLE-5)

| Code reviewed | Run | Result | Minutes | Turns | Output tokens | Found | Added and true | False statements | Cost estimate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| t25-life | rz25-local | report | 23.5 | 36 | 25,938 | 1 of 1 | 1 | 0 | $0.026 |
| t26-world-terrain | rz26-local, attempts 1 and 2 | no report, both stopped at 45 minutes | 45.0 and 45.0 | 45 and 29 | | | | | $0.095 |
| t26-world-terrain | rz26-local-review | report | 60.6 | 57 | 51,618 | 5 of 7 | 2 | 0 | $0.078 |

- "Found" is the share of the orchestrator's defects the review reported. On t26 it missed both wrong behaviours: it compared seeds 1 to 8 where the seeds that collide are 13 apart, and it measured the stone and judged the task met. It added the waves that stood on every other tile of deep water, which the orchestrator had missed, and a call that does nothing, which the orchestrator had seen and not charged.
- The two runs with no report were the orchestrator's error: a review task was run on the coding route, whose limit is 45 minutes. A route `local-review` with a two-hour limit now exists in turtle's settings, and review tasks are generated for it.
- t27 had no such review: the pass was the large model's own.

### Electricity and records

- Electricity: the 9 attempts took 7.06 hours of attempt time and an estimated 4.20 kWh at the wall, $0.50 at $0.12 per kWh. The milestone's own 5 attempts were $0.30 of it and the 4 review attempts $0.20. The dearest attempt was the fast model's stopped one on t27 at $0.154. Attempts that overlapped each carry the other's share, so the sum overstates. The smart plug's power sensors are not enabled yet.
- No tool call in any of the 9 recorded transcripts of these tasks, 335 calls in all, names the off-limits file, the orchestrator's reference solutions or its review notes. No Claude route was used.
- Found beside the tasks: a key typed just after a change of the terminal's size stays unread until the next key. The cause is in the input reader crossterm uses by default. A fix that builds crossterm with its other reader was made and, by Jim's decision of 2026-11-27, taken out again: the action is unlikely and not worth three more crates. `turtle/DECISIONS.md` records the fault.
- Decided by Jim on 2026-11-27 from this milestone: the `local` route's limit is 60 minutes; the supervisor stops a worker whose thinking reaches the server's cap in two replies in a row, which would have ended the fast model's attempt on t27 about 21 minutes sooner; and a stopped attempt keeps its token counts.

## First project, milestone 6: acceptance and measurements (2026-11-27)

No worker ran in this milestone and no model was asked anything. Every figure below is counted from `turtle/.lw/records/attempts.jsonl`, 127 records, and `turtle/.lw/records/reviews.jsonl`, 39 lines, by `runs/m6-scratch/tables.py`. The 39 lines are 33 tasks: t19, t21, t23 and t26 were recorded again when a later review added to them, six lines in all. The conditions changed between milestones, so a figure over all five mixes them: milestones 1 and 2 ran at temperature 1.0, and in milestone 2 a stall rule that counted only file changes stopped workers that were still reading.

### State at the start

- Both servers loaded: the fast model on port 8082 with 98,304 tokens, the large model on port 8080 with 131,072.
- `cargo test --locked` in `turtle/`: 378 passed, none failed, no build warning. `sh scripts/gate.sh` exits 0. `--steps 4` exits 0 on the three worlds with piped output. `python3 -m pytest -q tests`: 45 passed.

### First-pass yield by route and kind of task

A route's first attempt on a task is the earliest record of that route on that task. Attempts whose worker never started and interrupted ones are left out, as the supervisor does. The 27 tasks of the project, t01 to t27:

| Kind of task | `fast` | `local` | `sonnet` |
| --- | --- | --- | --- |
| rust-pure-module | 7 of 12 | 5 of 5 | |
| rust-lua-module | 1 of 3 | 2 of 5 | 1 of 2 |
| rust-terminal | | 1 of 3 | |
| rust-cli | 1 of 1 | | |
| rust-library-module | 1 of 1 | | |
| lua-world | 3 of 4 | 0 of 1 | |
| All | 13 of 21 | 8 of 14 | 1 of 2 |

- The same split by conditions. Milestones 1 and 2, at temperature 1.0: `fast` 8 of 12, `local` 1 of 4. Milestones 3 to 5, at 0.1 with the library reference and the present stall rule: `fast` 4 of 8, `local` 7 of 10. The one remaining first attempt of `fast`, on t10, is the rerun of 2026-11-23 and passed.
- `local` was the first route on 7 tasks and passed 4 at its first attempt. On the 7 tasks that came to it after `fast` had failed, it passed 4 at its first attempt.
- 16 of the 27 tasks passed at the very first attempt of their first route.
- The merged work came from `fast` on 14 tasks, from `local` on 10, from `sonnet` on 1, and 2 were finished by the orchestrator.
- What failed `fast` since milestone 3: the time limit twice on t16 at a context of 131,072 tokens, a unit test of its own that it had not run with the whole suite on t21 and t23, and one call repeated on t27.

Shown apart, not part of the figures above:

| Runs | Route | First attempts passed |
| --- | --- | --- |
| t10 and t11 on other models | `glm`, `deepseek`, `deepseek-iq3s`, `q38-next` | 2 of 2 each |
| t10 and t11 on other models | `q38-27b` | 0 of 2 |
| Milestone 4 at temperature 1.0 | `fast-t1` | 1 of 3 |
| Milestone 4 at temperature 1.0 | `local-t1` | 4 of 4 |
| Milestone 4 at temperature 0.6 | `fast-t06` | 2 of 3 |
| Review tasks; a pass is a report written | `fast` | 8 of 10 |
| Review tasks | `local`, `local-review` | 11 of 15 |

### Time

- A passing attempt on the project's tasks took 2 to 81 minutes on `fast`, median 11, over 18 attempts, and 15 to 45 minutes on `local`, median 27, over 14.
- Attempt time on the servers over the whole project: 81 hours. The project's tasks took 27.5 of them, `fast` 15.8 and `local` 11.6. The review tasks took 23.7, the runs at other temperatures 11.1 and the other models 18.9.
- Of the 127 attempts 69 passed. The failures: 25 at the time limit, 8 stopped for no progress, 7 on an acceptance test, 7 interrupted by hand, 5 on a regression test, and 6 others.
- Electricity is in each milestone's block; no attempt ran in this one.

### Defects found after a task passed

26 of the 27 merged tasks have a review record; t17-term has none. 18 of the 26 had at least one defect that every check passed, 44 defects in all. Each was corrected on `integration`.

| Milestone | Tasks reviewed | With a defect | Defects |
| --- | --- | --- | --- |
| 1 | 8 | 2 | 3 |
| 2 | 5 | 4 | 12 |
| 3 | 4 | 4 | 5 |
| 4 | 6 | 5 | 14 |
| 5 | 3 | 3 | 10 |

| Merged work written by | Tasks reviewed | With a defect | Defects |
| --- | --- | --- | --- |
| `fast` | 14 | 9 | 29 |
| `local` | 10 | 8 | 12 |
| `sonnet` | 1 | 0 | 0 |
| The orchestrator, from the large model's attempt | 1 | 1 | 3 |

- The share of tasks with a defect did not fall as the tests were made stronger. Most defects are of kinds no test sees: of milestone 4's 14, twelve were untrue or empty comments or code the task did not need.
- Wrong behaviours and wrong interfaces in merged code: 14 in milestones 1 to 4, one of them a gap in the task text, and 3 in milestone 5, of which Jim's reading leaves 2 charged. `docs/TESTING.md` section 3 lists each. They are not counted by route here: before milestone 5 a recorded defect carries no kind, and sorting 44 texts by hand would be the orchestrator's judgement, not a measurement.
- The seven measurement runs of milestone 4 that were not merged had 32 defects, six of the seven runs at least one.
- Who found them, as far as it was measured: in milestone 4 the orchestrator found 10 of the 14 and the large model's review tasks the other 4. In milestone 5 the large model reported 6 of the orchestrator's 8 defects in the fast model's two passes and neither of the two wrong behaviours. The fast model as a reviewer reported 1 of 18.
- Jim ran all of section 6 by hand on 2026-11-27 and ticked its 14 boxes in turtle's commit `0522477`, "M6 exit test passed". He reported no defect to the orchestrator. Turtle's `main` and `integration` are level at `54515dc`, which adds the milestone's outcome to `MILESTONES.md`; there `cargo test --locked` passes 378 tests with no warning and the gate exits 0.

### The off-limits file

No tool call in the 120 transcripts under `turtle/.lw/runs/`, 4,856 calls in all, names the off-limits file. Only tool inputs were searched. None names `TURTLE_SPEC` or `turtle2` either.

### For OI-9: when merges to `main` may go without Jim's approval

Measured: 18 of 26 merged tasks, 69%, carried a defect past every check, and at least 16 of the 44 defects were wrong behaviours or interfaces. Review does not close the gap: the orchestrator missed 4 of 14 in milestone 4. Nothing measures what review still misses in merged code except Jim's hand test and his later comparison with the reference implementation.

Options:
1. Keep SAFE-7 as it is. The orchestrator's recommendation.
2. Keep it for `main` and state a rate at which it is looked at again, for example no wrong behaviour in the last 10 reviewed tasks of a project.
3. Relax it for a kind of task with a clean record. No kind has one: every kind with more than one task has had a defect.

### For OI-11: routing and the choice of models

Measured, with the small samples stated above:
- Under the present conditions `fast` passed 4 of 8 first attempts and `local` 7 of 10. The routing threshold of the project's settings is 50%.
- Work merged from `fast` carried 29 defects in 14 tasks, from `local` 12 in 10.
- `fast` is quicker when it passes: a median of 11 minutes against 27.
- As a reviewer the large model reported 13 of 18 defects and the fast model 1.
- A pass by `fast` has so far cost a review task of 24 to 61 minutes on the large model and a longer review by the orchestrator. The orchestrator's own cost in cloud tokens per task is not measured.

Questions for the review of routing, none answered here: whether `local` goes first for every kind but the pure modules; whether another model takes the RTX 4090, from the list in `PERMUTATIONS.md`; whether the large model's review of a pass becomes a fixed step; and what `fast`'s time limit should be, which still stands at the 4 hours of an unmeasured route although its passes took 2 to 81 minutes.

### Facts for section 6 F

- Entity state: `src/entity.rs`, 190 lines, names neither the Lua crate nor the terminal crate. `mlua` is named in `src/bridge.rs`, `src/script.rs` and `src/session.rs`; `crossterm` in `src/term.rs` only; `notify` in `src/watch.rs` only; `clap` in `src/cli.rs` only.
- Size: 22 Rust source files, 7,733 lines with their documentation and unit tests, and 34 files under `tests/`.
- The Lua contract is `docs/LUA_API.md`, 99 lines. The three worlds are 608, 181 and 208 lines of Lua with their documentation.
- Known and left by Jim's decision: a key typed during a change of the window's size waits for the next key; a script reached through a symbolic link into another directory is not reloaded.

### Working conditions (META-1)

What blocked or slowed a step:
- HANDOFF.md and spec section 2 named `TURTLE_SPEC.md` as a file to read, and Jim's instruction for this chat puts every turtle specification outside `turtle/` off limits. Cost: one refused command. Proposal: both name `turtle/SPEC.md` only; the spec does since draft 26, HANDOFF.md at its next rewrite.
- The records do not say what an attempt was for. Measurement runs and review tasks are told from the project's tasks by their names, and the reruns of t10 and t11 carry the names of the project's own tasks. Proposal: a `purpose` entry in a task file, `project`, `measurement` or `review`, copied into every attempt record, and `lw query` filtered by it.
- A recorded defect is free text. Proposal: `lw review --defect` takes a kind, one of wrong behaviour, wrong interface, comment, unneeded code and task gap, so that defects can be counted by kind and route.
- Seven attempt records have no transcript file to search. Not looked into.

Workarounds: the scratch script classifies tasks by name, where a recorded purpose would be the direct way.

Nothing else held the work back. No worker ran, so there is nothing to report from transcripts.

## Fast model moved to a 122,880-token context (2026-11-27)

- Why: Jim asked for the point where a worker compacts its conversation to be raised to 80,000 tokens, and for the fast server's context to be raised as that needs.
- What decides the point. Claude Code 2.1.330 has no setting that raises it directly: by its documentation `CLAUDE_CODE_AUTO_COMPACT_WINDOW` takes 100,000 tokens or more, and `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` can only lower the point. What is left is the context a worker is told, `context_tokens` in a project's settings, which the supervisor passes as `CLAUDE_CODE_MAX_CONTEXT_TOKENS`. Told 90,000, workers compacted near 55,000 to 68,000 (milestone 4), which is 22,000 to 35,000 below it; a worker asks for up to 32,000 output tokens. The formula is not documented, so the new value is an estimate from that one observation.
- Changed: the server runs on `serving/strata-qwen36-4090-120k.json`, the 98,304-token config with `--max-context 122880`; turtle's `fast` route is told 112,000. Expected, not measured: compaction near 77,000 to 90,000 tokens.
- Measured after the restart: `/v1/models` shows the model loaded with a context of 122,880; `/settings` shows temperature 0.1, top_p 0.95, top_k 20, reasoning effort high; the RTX 4090 holds 23,569 of 24,564 MiB with the desktop running. Command: `.venv/bin/python serve/server.py --engine strata --config <config> --port 8082` from Strata's `terminal` directory.
- Not measured: the speed of long turns at this size. At 131,072 tokens they fell to 9 to 10 tokens a second in a long conversation, and at 98,304 to 14 to 16. The first task on the route will show both figures; `fast` still has the 4-hour limit of an unmeasured route.

## Both servers set to temperature 0.6 (2026-11-27)

- Why: Jim's instruction. No reason was given and none is recorded here.
- Changed: `temperature` is 0.6 in `serving/strata-q8-ada.shared-settings.json` and `serving/strata-qwen36-4090-120k.shared-settings.json`, and both servers were restarted on their configs. Turtle's routes `fast`, `local` and `local-review` now require 0.6; the routes `fast-t1`, `local-t1` and `fast-t06` are unchanged.
- Measured after the restart, both loaded within 200 s: port 8082 shows the fast model at a context of 122,880 with temperature 0.6, top_p 0.95, top_k 20, reasoning effort high; port 8080 shows the large model at 131,072 with temperature 0.6, top_p 0.95, top_k 30, reasoning effort high. The cards hold 23,579, 19,496 and 19,640 MiB.
- What is known of 0.6 from earlier blocks: the fast model ran three tasks of milestone 4 at 0.6, passed two at its first attempt and repeated itself in long thinking in one of the three, against 11 of 14 attempts at 0.1. That run had Strata's loop recovery switched on, which never fired; the present config does not switch it on. The large model has not run at 0.6.
- The fast route now differs from milestones 3 to 5 in three things at once: temperature, the server's context and the context a worker is told. A change in its yield cannot be put down to one of them.

## Kata evaluated as the issue tracker of PLAN-4 (2026-11-27)

Step 4a of `docs/PLAN-PHASE-STEPS.md`. Kata v0.23.0, commit dab18320, with `KATA_HOME=/mnt/win_f/llms/kata` and `KATA_AUTHOR=lw-supervisor`, on a throwaway git repository bound as the project `pmb-kata-eval`. Every command was run by the orchestrator from a shell; the supervisor does not call Kata yet. `~/.kata` was not written: its newest file is still of 2026-11-20.

| Check | Result |
| --- | --- |
| Bind a project | `kata init --project pmb-kata-eval` wrote `.kata.toml` in 0.23 s and started the daemon by itself. |
| Ten tasks, two of them blocked: k03 by k01, k07 by k03 | Created with `kata create --blocked-by`. `kata ready` listed the eight others and neither blocked one. After k01 was closed it listed k03 and still not k07. |
| The same task created twice | With the same `--idempotency-key` the second `create` returned the first ticket, `reused=true`. |
| A task taken up | `kata claim` set the owner. `kata ready --unowned` then left the ticket out. A claim by a second actor was refused with exit status 5. |
| A pass | `kata close --done` was refused without a message of 40 characters and again without evidence, each with exit status 3. With `--test "<the acceptance command>"` it closed the ticket. |
| A hand-off | `kata label add <ref> needs-review --comment "<the failed check>"` kept the ticket open; `kata list --label needs-review` finds it and `kata ready --no-label needs-review` hides it. |
| The daemon killed with SIGKILL while a ticket was claimed | The next command started a new daemon in 0.16 s. The ticket was still open and owned, the closed ticket still closed, and the same actor's second `claim` succeeded with `changed=false`. |
| A link from a ticket to its task file | `--meta lw.task=<task>` is stored and comes back in `kata show --json` under `issue.metadata`. |

- Speed and size: a command took 0.05 to 0.23 s. The database directory was 2.5 MB after ten tickets.
- What the evaluation changes in step 4b. Kata hides a blocked ticket only until its blocker is closed. The supervisor's rule since step 0 is that work may build on a task only when that task's accepted work is merged. So a ticket must be closed at the merge and not at the pass: a pass and an accepted review are labels on an open ticket, and the close carries the merged commit as its evidence.
- `kata ready` lists the most recently updated first, not in the order of the tasks; `kata next` goes by priority. The supervisor will take the set from Kata and not the order.
- Every Kata command that runs without `KATA_HOME` uses `~/.kata`. The supervisor must set the variable for each call, and a person has to export it; `README.md` says so.
- Not tried: two supervisor runs claiming at once, `kata wait`, hooks, the terminal browser `kata tui` and the web page `kata ui`.
- Left behind: the project `pmb-kata-eval` with its ten tickets stays in the database as the example the README uses. The daemon was stopped with `kata daemon stop`.
- Recommendation: build step 4b. Kata did everything the loop needs of a tracker, refused a close without evidence, and lost nothing when its daemon was killed.

## This repository set up as a project; what the worker sandbox does not allow (2026-11-27)

Done for step 4b of `docs/PLAN-PHASE-STEPS.md`, which was to be the first task a local worker builds in the supervisor's own repository. No worker ran.

- Set up: `.lw/project.toml` and `.lw/rules.md` in this repository, written by hand, then `bin/lw init`. The regression command is the supervisor's test suite, the gate is the doc linter, and the large model is the first route.
- Kata inside the sandbox: its daemon did not start, with `mkdir /run/user/1000/kata/...: read-only file system`. With `XDG_RUNTIME_DIR` and `KATA_HOME` both set to directories under `/tmp` it started, bound a project, answered `kata ready` and stopped. A test that uses Kata has to set both.
- A sandbox inside the sandbox is refused: `bwrap: No permissions to create a new namespace`. The supervisor's tests start scripted workers, each in a sandbox of its own, so inside a worker's sandbox 36 of the 49 tests fail and 10 pass; the run then ended on an interrupt raised by the test that sends SIGTERM, before the last 3. Outside the sandbox all 49 pass.
- What follows. A worker in this repository cannot run the tests that prove the supervisor, and neither can the supervisor's regression check, which runs in the same sandbox. Tests that start no worker do run there.
- A fault seen on the way and not looked into: `bin/lw init` recorded the baseline of that command as exit status 1 with no failing line, where a run of the same command by hand in a fresh working copy inside the sandbox printed 36 lines starting with `FAILED`. With an empty baseline every one of those failures would be charged to a worker's task.

## Step 4b built by a Sonnet subagent (2026-11-27)

The first step of the planning phase built under Jim's decision of that day: the orchestrator wrote the brief and reviewed, and a Sonnet subagent of the orchestrator's session did the coding in a git worktree of its own.

- The subagent's run, as the session reported it: 633 seconds, 72 tool calls, 184,972 tokens. What that costs against the plan's limits is not measured (OI-6).
- Its work: 972 lines added in `lw/tracker.py`, `lw/supervisor.py` and a new `tests/test_tracker_kata.py` with 11 tests against a real Kata whose home is the test's temporary directory.
- Checked by the orchestrator in the subagent's working copy, after bringing its branch up to `main`, outside any sandbox: `env -u PYTHONPATH python3 -m pytest -q -p no:cacheprovider tests` gave 60 passed in 71 s, and the doc gate passed. No Kata daemon was left running. The orchestrator read all of the new tracker code and the supervisor's diff, and the names of the tests but not their bodies.
- Review verdict: accepted with no change. Six departures from the brief, all reported by the subagent and all kept: what a sync changed goes to standard error in `lw ready`; the three tracker commands also report a bad tracker setting; the settings template names the tracker; `close` and `needs_review` release the ticket; a sync reopens a closed ticket whose task is no longer merged and follows changed needs; a new ticket is made with `--force-new`, since Kata refuses a ticket that looks like another.
- Known limits, not defects against the brief: a need that names no task file blocks the task in the files and not in Kata, and `lw run` goes by the files; a sync takes the owner off a ticket that a person claimed by hand; the first sync writes `.kata.toml` and a `.gitignore` line into the project's checkout; the path where a tracker fault becomes a warning is tested through its helper and not through a whole run.
- Not done: no real project has used it. The first is to be `test-projects/turtle-2`.

## Steps 4c, 1a and 1b built by a Sonnet subagent (2026-11-27)

- The subagent's run, as the session reported it: 386 seconds, 33 tool calls, 146,173 tokens. Cost against the plan's limits: not measured (OI-6).
- Its work, three commits: 1,284 lines added. New `lw/plan.py` and `lw/regions.py`; changes in `lw/tracker.py` and `lw/supervisor.py`; new `tests/test_plan.py`, `tests/test_regions.py` and `tests/test_queue_write.py`, 65 tests.
- Checked by the orchestrator in the subagent's working copy, outside any sandbox: the whole suite gave 125 passed in 73 s and the doc gate passed. The orchestrator read `lw/plan.py` up to its table writer and the supervisor's diff, and ran `lw plan check`, `lw plan render` and `lw queue --write` by hand on a throwaway project with two planted faults: both were reported, with the stale table and the note, and the exit status was 1. It did not read `lw/regions.py`, the change in `lw/tracker.py` or the test bodies.
- Review verdict: accepted with no change. Departures the subagent reported, all kept: a third helper that writes a region into a file and keeps the file's line endings; `plan` takes its sub-command as a word; an empty requirement text is a fault; checks that depend on an unreadable file are skipped so that one fault is not reported many times; notes print before the closing line; the commit of step 1a was cut out of the finished step 1b.
- Not done: no real project has plan files or a queue region. The proof the plan named for steps 1a and 1b, the files for a copy of turtle, was not made, because `test-projects/turtle-1` is frozen.

## Steps 2 and 3 built by a Sonnet subagent (2026-11-27)

- The subagent's run, as the session reported it: 564 seconds, 36 tool calls, 193,859 tokens. Cost against the plan's limits: not measured (OI-6).
- Its work, two commits: 1,739 lines added. New `lw/trace.py` and `lw/triage.py`; changes in `lw/plan.py`, `lw/tracker.py` and `lw/supervisor.py`; new `tests/test_trace.py`, `tests/test_triage.py` and `tests/test_tracker_kata_triage.py`, 71 tests. It changed no existing test.
- Checked by the orchestrator in the subagent's working copy, outside any sandbox: the whole suite gave 196 passed in 76 s and the doc gate passed; no Kata daemon was left. By hand on a throwaway project: a trace with two planted gaps reported both and the hand-checked requirement as a note, exit status 1; with the test file naming the requirement, one gap was left; `lw triage defect` wrote a draft task that the queue shows as a draft; an amendment of scope blocked the task of its requirement, wrote the note for the user and the entry in the decisions file; the answer released the task. The orchestrator read the supervisor's diff and did not read `lw/trace.py`, `lw/triage.py` or the test bodies.
- Review verdict: accepted with no change. Departures the subagent reported, all kept: a requirement ID followed by a full stop at the end of a sentence counts as named; `lw run` asks no trace of measurement and review tasks; a plan that cannot be read stops a task that names a milestone; a held task is refused also when it has run before; an answer stores its date and note; an amendment proposed by a review is not checked for unknown requirement IDs, so that a review cannot fail on it; the note for the user raises no desktop notification.
- Not done: no real project has used either command.

## Step 5 built by a Sonnet subagent; the planning phase is built (2026-11-27)

- The subagent's run, as the session reported it: 651 seconds, 68 tool calls, 210,167 tokens. The four subagent runs of the phase took 735,171 tokens and 37 minutes together. Cost against the plan's limits: not measured (OI-6).
- Its work, three commits: new `lw/setup.py`, `lw/doctor.py` and `lw/templates/` with a common part and the templates generic, python and rust; the layered load in `lw/supervisor.py`; `tests/test_setup.py` and `tests/test_doctor.py`, 53 tests. It changed six lines of `tests/test_tracker_kata.py` for the command renamed from `sync` to `tickets`.
- Checked by the orchestrator in the subagent's working copy, outside any sandbox: the whole suite gave 249 passed in 81 s and the doc gate passed; no Kata daemon was left. By hand on a throwaway Python project under `/tmp`: a first sync without a template was refused with the three names; `lw sync --template python` created five files and recorded the baseline; a second sync and `--check` printed `unchanged` for each; `lw doctor` gave `ok` for eleven checks and `missing` for the sandbox, rightly, because the sandbox leaves `/tmp` writable. On this repository `lw doctor` gave no `missing` line: the sandbox holds, the regression command exits 2 with 36 failing lines inside the sandbox, the gate passes, the large model is loaded with the expected settings. The orchestrator read the supervisor's diff and the Rust template and rules, and did not read `lw/setup.py`, `lw/doctor.py` or the test bodies.
- Review: accepted, with one change by the orchestrator: the sandbox line of `lw doctor` now says when the project is inside `/tmp`. The departures the subagent reported were kept: a ticket count for the doctor that does not bind the project to Kata; `sync` appends to `.lw/.gitignore` and does not overwrite it; the generic and Python templates are small; the doctor's Kata checks are tested with a stand-in program.
- The empty baseline of earlier that day. The subagent's reading: `_run_gate` asks only whether the sandboxing tool is installed, so where the tool cannot start a sandbox its own error and exit status 1 are taken for the command's, and a baseline with no failing line is recorded. It reproduced that with a sandbox inside a sandbox. The orchestrator could not confirm that this is what happened on that run: the same shell started sandboxes before and after it, and `lw doctor` on this repository now records exit 2 with 36 failing lines. The cause of that one record stays unproved. `lw doctor` reports a regression command that fails with no failing line as `missing`.
- Not done: no project outside this repository has been set up and run with a worker; the Rust and generic templates have not been used in a run; the loop of the README's last section has not been run from end to end. All three wait for `test-projects/turtle-2`.

## A sandbox that cannot start, and a baseline that names no failure (2026-11-27)

Proposed by the orchestrator after the empty baseline of that day and approved by Jim; written by the orchestrator, not by a subagent.

- Changed: before a gate command runs, the supervisor starts a sandbox that does nothing; when that fails, the command is not run and the caller is told. A regression command that fails at the base commit with no line matching `fail_line` is no longer recorded as a baseline, and a record of that kind found from an earlier run is measured again. `lw run` then ends before any attempt, `lw sync` says the baseline was not recorded, and `lw doctor` reports the command as `missing`.
- Checked: seven new tests in `tests/test_baseline.py`; the whole suite gave 256 passed in 84 s outside any sandbox, and the doc gate passed. The refusal to start was tested by making the check answer no, not by running inside a real second sandbox.
- The cause of the one empty baseline of that day is still not proved.
