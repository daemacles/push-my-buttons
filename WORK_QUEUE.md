# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 22:35 PST

## In progress

- Nothing is running. `HANDOFF.md` is rewritten for a new chat, and `docs/START-PROMPT-routing-review.md` holds the prompt to start it with.

## Queued, in this order

1. The review of routing and the choice of models (spec OI-11): a new chat starts it with a plan for Jim. It is to try the llama.cpp build Unsloth's model pages use. Figures: the block of milestone 6 in `MEASUREMENTS.md`. A measurement run on a local model needs Jim's word first, and `test-projects/turtle-1` is frozen.
2. `test-projects/turtle-2`: the first project built again with Kata, the plan files, trace, triage and `lw sync`, after the routing review and on Jim's word. It is the first use on real work of everything built on 2026-11-27, and local workers come back with it. `WORK_QUEUE.md` gets its queue markers then.

## Waiting or blocked

1. To measure on the first task that runs on `fast`: where a worker compacts now that the server holds 122,880 tokens and workers are told 112,000, and how fast long turns are. Both servers run at temperature 0.6 since 2026-11-27.
2. Whole-PC power from the smart plug (spec OI-10): low priority by Jim's word of 2026-11-27. Bring it up when he asks what to do next and nothing presses. It waits for the energy and power sensors in Home Assistant.
3. Decided by Jim and to be built into turtle-2, since turtle-1 is frozen: a good reload deletes the last-good copy of a script.
4. Jim may want `.claude/worktrees/` in `.gitignore`: four subagent working copies are there, untracked.
