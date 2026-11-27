# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 15:47 PST

## In progress

- Nothing is running. Turtle's six milestones are on its `main` at `54515dc`; milestone 6's report is the last block of `MEASUREMENTS.md`.

## Queued, in this order

1. A plan for PLAN-1 to PLAN-5 (spec section 3), with task state in plain files. Jim's go-ahead on the plan comes first (HOW-1).
2. turtle task t28: a good reload deletes the last-good copy of the script. Decided by Jim on 2026-11-27: the back-up is the user's business and the toy stays simple. Not started; it needs a task file, tests, a line in `turtle/DECISIONS.md` and a change to step 2's note in `turtle/MILESTONES.md`.
3. The review of routing and the choice of models (spec OI-11), after the PLAN work. It is to try the llama.cpp build Unsloth's model pages use, which also answers for Strata's loop recovery that never fired. Figures: the block of milestone 6 in `MEASUREMENTS.md`.
4. The `turtle2` rerun with Kata, after the routing review. It needs Jim's ruling on a write path for Kata's database, which defaults to `~/.kata`.

## Waiting or blocked

1. Jim to decide: how to raise the point where workers compact to 80,000 tokens. A worker asks for up to 32,000 output tokens, and 80,000 plus 32,000 is more than the 98,304 tokens the fast server holds. The orchestrator's question with options is in the chat of 2026-11-27.
2. Whole-PC power from the smart plug (spec OI-10): low priority by Jim's word of 2026-11-27. Bring it up when he asks what to do next and nothing presses. It waits for the energy and power sensors in Home Assistant.
3. `HANDOFF.md` says no merge to `main` without Jim's approval; SAFE-7 is relaxed since draft 28. To be corrected at its next rewrite.
