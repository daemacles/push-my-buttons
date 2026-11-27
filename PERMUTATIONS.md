# Model and layout permutations: tested and to test

Jim and the orchestrator both edit this file. Add a row under "To test" for
anything worth trying; the orchestrator moves it to "Tested" with its figures
once it has run. Conditions and sources for every tested row are in
`MEASUREMENTS.md`.

**How to read the figures**
- *Benchmark*: the two tasks `t10-bridge` and `t11-session` of the turtle
  project, each started from the commit its first run started from, with only
  the one route in the route list.
- *Passed / attempts*: attempts that passed every gate, over attempts made, on
  both tasks together. This is the sample size. One to eight attempts is a
  small sample; none of these is a settled rate.
- *Time per pass*: wall time of the passing attempts, in minutes.
- *Reading / writing*: tokens per second from a short probe on the idle
  server. Writing during a task is slower at long context.
- Layout A: one model over all three cards and RAM. Layout B: one model on the
  RTX 4090 and another on the two RTX 4000 Ada cards.
- Empty cell: not recorded.

## Tested

| # | Date | Model and quant | Runtime | Layout, cards | Context | Sampling and conditions | Reading | Writing | Passed / attempts | Time per pass, min | Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 11-23 | Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | 64k | temp 1.0, presence penalty 1.5, old stall rule, no reference | | 125 | 0 / 2 | | session only |
| 2 | 11-23 | Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | 64k | temp 0.1, presence penalty 1.5, reference | | 125 | 2 / 2 | 18 to 27 | workers were told 120k of context |
| 3 | 11-23 | Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | 64k | as 2, no reference | | 125 | 0 / 4 | | |
| 4 | 11-23 | Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | 64k | as 2, presence penalty 0 | | | 2 / 6 | 18 to 27 | failures all at the 30 min limit |
| 5 | 11-23 | Qwen 3.8 Flash-Next Q8_0 | Strata | B, both Adas and RAM | 128k | temp 1.0, old stall rule, no reference | | 41 | 0 / 6 | | |
| 6 | 11-23 | Qwen 3.8 Flash-Next Q8_0 | Strata | B, both Adas and RAM | 128k | temp 0.1, reference | | 41 | 2 / 2 | 27 to 30 | |
| 7 | 11-23 | Qwen 3.8 Flash-Next Q8_0 | Strata | B, both Adas and RAM | 128k | as 6, no reference | | 41 | 2 / 3 | 24 to 30 | |
| 8 | 11-24 | GLM 5.3 Flash UD-Q6_K_XL | llama.cpp b12631 (Unsloth) | A | 128k | temp 0.1, reasoning high, reference, 4 h limit | 17 | 6.7 to 7.7 | 2 / 2 | 46 to 48 | |
| 9 | 11-24 | DeepSeek V4.1 Flash UD-Q8_K_XL, MXFP8 engram | llama.cpp b12631 (Unsloth) | A | 128k | as 8 | 9 | 6 | 2 / 2 | 159 to 240 | session stopped at the limit; its committed work passed |
| 10 | 11-24 | DeepSeek V4.1 Flash UD-IQ3_S, Q5_K engram | llama.cpp b12631 (Unsloth) | A | 128k | as 8 | 21.5 | 7.0 | 2 / 2 | 118 to 161 | |
| 11 | 11-25 | Qwen 3.8 Flash-Next UD-Q5_K_XL (dynamic v3.1), Q8_0 engram, MTP Q4_K_M | llama.cpp b12631 (Unsloth) | B, RTX 4090 and RAM | 128k | temp 1.0, reasoning xhigh, reference, 4 h limit | 62 to 65 | 17 to 19 | 2 / 2 | 58 to 61 | weights read into RAM |
| 12 | 11-25 | Qwen 3.8 27B UD-Q8_K_XL (dynamic v3.1), MTP Q4_0 | llama.cpp b12733 (upstream) | B, both Adas | 128k | temp 1.0, reasoning xhigh, reference, 1 h limit | 320 | 16 to 19 (11 in the task) | 0 / 4 | | limit too short to judge; a 4 h run was stopped unfinished at 1 h 45 min |
| 13 | 11-25 | Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | 128k | temp 0.1, presence penalty 1.5, reasoning high, reference; M3 tasks, not the benchmark | | 93 at the start of a conversation, 10 once it is long | 1 / 3 | 4 | Passed t14-layout; t16-screen stopped twice at its 40 min limit, in single turns of 22,000 and 12,000 tokens written at 9 to 10 tok/s. At 64k the same model wrote a 22,000-token turn at 31 tok/s. The engine uses about 11 processor threads at this context size |
| 14 | 11-25 | Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | 96k | temp 0.1, presence penalty 1.5, reasoning high, reference, 4 h limit; M4 tasks, not the benchmark | | 36 in long turns of a short conversation, 14 to 16 past 50,000 tokens | 1 / 3 | 81 | Both failures were on a unit test the worker wrote and never ran with the whole suite. Thinking loops in 11 of 14 attempts, review tasks included. One reply's thinking stops at 24,000 tokens |
| 15 | 11-25 | Qwen 3.8 Flash-Next Q8_0 | Strata | B, both Adas and RAM | 128k | temp 0.1, reasoning high, reference; M4 tasks | | | 5 / 5 | 16 to 40 | No thinking loop in 20 attempts, review tasks included |
| 16 | 11-26 | Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | 96k | as 14, temp 1.0; M4 tasks t19, t21, t23 | | | 1 / 4 | 78 | No thinking loop; all three failures ended at the limit of 80 turns. The passing work had six wrong behaviours that no check caught |
| 17 | 11-26 | Qwen 3.8 Flash-Next Q8_0 | Strata | B, both Adas and RAM | 128k | as 15, temp 1.0; M4 tasks t19 to t23 | | | 4 / 4 | 29 to 45 | Two passes were stopped at the 45 min limit with the work complete. One more attempt was stopped by hand and one refused, neither counted. No thinking loop |
| 18 | 11-26 | Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | 96k | as 14, temp 0.6, `reasoning_loop_recovery` set to recover; M4 tasks t19, t21, t23 | | | 2 / 3 | 26 to 47 | Loop recovery never fired, cause not found. The failed attempt looped five times in 172 minutes. Both passes had wrong behaviours that no check caught |

## To test

| Model and quant | Runtime | Layout, cards | Context | Sampling and conditions | Why |
| --- | --- | --- | --- | --- | --- |
| Qwen 3.8 27B UD-Q8_K_XL | llama.cpp | B, both Adas | 128k | lower reasoning effort or temp 0.1; 4 h limit | row 12 could not finish in 1 h |
| Qwen 3.8 Flash-Next UD-Q5_K_XL | llama.cpp | B, RTX 4090 and RAM | 128k | temp 0.1, reasoning high | separates the files from the sampling in row 11 |
| Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | sizes other than 96k | as row 14 | finds where between 64k and 128k the writing speed falls (rows 13 and 14). Serving at 96k since 2026-11-25; Jim adjusts the size from run to run |
| Qwen 3.6 35B-A3B UD-Q4_K_XL | Strata | B, RTX 4090 | 96k | as row 18, once loop recovery is seen to fire | row 18 could not test loop recovery: it never fired |
| DeepSeek V4.1 Flash UD-Q4_K_XL, Q5_K engram | llama.cpp | A | 128k | as row 8 | downloaded, skipped when row 10 passed |
| | | | | | |
