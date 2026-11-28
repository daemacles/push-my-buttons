# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 21:33 PST

## In progress

- Nothing is running. Turtle's six milestones are on its `main` at `54515dc`; milestone 6's report is the last block of `MEASUREMENTS.md`.

## Queued, in this order

1. PLAN-1 to PLAN-5 by the steps of `docs/PLAN-PHASE-STEPS.md`, approved by Jim on 2026-11-27. Steps 0 and 4a are done; Kata passed its evaluation (`MEASUREMENTS.md`). Steps 0, 4a, 4b, 4c, 1a and 1b are done. Steps 2 and 3, the trace check and triage, are with a Sonnet subagent. Then step 5 as Jim changed it on 2026-11-27: set-up by `lw sync`, which can be run again to bring a project up to date (`docs/PLAN-PHASE-STEPS.md`). By Jim's decision of 2026-11-27 no local worker is used on this repository; they come back with `test-projects/turtle-2`. The `.lw/` set-up of this repository stays unused.
2. turtle task t28: a good reload deletes the last-good copy of the script. Decided by Jim on 2026-11-27: the back-up is the user's business and the toy stays simple. Not started; it needs a task file, tests, a line in `test-projects/turtle-1/DECISIONS.md` and a change to step 2's note in `test-projects/turtle-1/MILESTONES.md`.
3. The review of routing and the choice of models (spec OI-11), after the PLAN work. It is to try the llama.cpp build Unsloth's model pages use, which also answers for Strata's loop recovery that never fired. Figures: the block of milestone 6 in `MEASUREMENTS.md`.
4. The `test-projects/turtle-2` rerun with Kata, after the routing review. It needs Jim's ruling on a write path for Kata's database, which defaults to `~/.kata`.

## Waiting or blocked


4. Both servers run at temperature 0.6 since 2026-11-27, by Jim's instruction; turtle's routes require it. To measure on the first task that runs on `fast`: where a worker compacts now that the server holds 122,880 tokens and workers are told 112,000, and how fast long turns are.
2. Whole-PC power from the smart plug (spec OI-10): low priority by Jim's word of 2026-11-27. Bring it up when he asks what to do next and nothing presses. It waits for the energy and power sensors in Home Assistant.
3. `HANDOFF.md` says no merge to `main` without Jim's approval; SAFE-7 is relaxed since draft 28. To be corrected at its next rewrite.
5. A fault to look into before a local worker runs on any Python project: `bin/lw init` recorded a baseline with exit status 1 and no failing line where the same command printed 36 `FAILED` lines (`MEASUREMENTS.md`, block of 2026-11-27 on the sandbox).
