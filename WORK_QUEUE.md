# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 22:01 PST

## In progress

- Nothing is running. Turtle's six milestones are on its `main` at `54515dc`; milestone 6's report is the last block of `MEASUREMENTS.md`.

## Queued, in this order

1. PLAN-1 to PLAN-5 are built, every step of `docs/PLAN-PHASE-STEPS.md`, by Sonnet subagents under the orchestrator's briefs and review; 249 tests pass. They are proved by scripted tests and by hand on throwaway projects, and by nothing else yet. Next in the order Jim set: the review of routing and models (item 3), then `test-projects/turtle-2`.
2. turtle task t28: a good reload deletes the last-good copy of the script. Decided by Jim on 2026-11-27: the back-up is the user's business and the toy stays simple. Not started; it needs a task file, tests, a line in `test-projects/turtle-1/DECISIONS.md` and a change to step 2's note in `test-projects/turtle-1/MILESTONES.md`.
3. The review of routing and the choice of models (spec OI-11), after the PLAN work. It is to try the llama.cpp build Unsloth's model pages use, which also answers for Strata's loop recovery that never fired. Figures: the block of milestone 6 in `MEASUREMENTS.md`.
4. The `test-projects/turtle-2` rerun with Kata, after the routing review. It needs Jim's ruling on a write path for Kata's database, which defaults to `~/.kata`.

## Waiting or blocked


4. Both servers run at temperature 0.6 since 2026-11-27, by Jim's instruction; turtle's routes require it. To measure on the first task that runs on `fast`: where a worker compacts now that the server holds 122,880 tokens and workers are told 112,000, and how fast long turns are.
2. Whole-PC power from the smart plug (spec OI-10): low priority by Jim's word of 2026-11-27. Bring it up when he asks what to do next and nothing presses. It waits for the energy and power sensors in Home Assistant.
3. `HANDOFF.md` says no merge to `main` without Jim's approval; SAFE-7 is relaxed since draft 28. To be corrected at its next rewrite.
5. Proposal for Jim, not built: `_run_gate` should check that a sandbox starts before it takes a command's exit status as the command's, and `baseline` should refuse to record a failing command with no failing line. It is the likely cause, not proved, of the empty baseline of 2026-11-27 (`MEASUREMENTS.md`). `lw doctor` already reports that state.
