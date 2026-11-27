# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 01:05 PST

## In progress

- Milestone 5 of turtle, task t26-world-terrain (`world.lua`: land, sea, hero): the fast model passed it at its first attempt in 39 minutes. The large model's review (rz26-local, ROLE-5) is running since 00:55.
- My own review of t26 is written: three wrong behaviours that every test passed (the map repeats in a lattice, another seed is the same map moved, stone lies in dotted lines), two pieces of unused code and three untrue comments. A corrected `world.lua` and a new test for repetition are ready in `runs/m5-scratch/`; they go to `integration` when the large model's review is in and scored.

## Queued, in this order

- Merge t26 with the corrections; record the review with what the large model reported.
- Task t27-world-play (`world.lua`: crates, gems, crabs): task and tests are committed; it starts when t26 is merged, fast model first, then the large model's review of it.
- Add `tests/pty_worlds.py` and its Rust test to turtle: both worlds played in a pseudo-terminal. Written and passing on my reference worlds; it needs the finished `world.lua`.
- Add the t26 leak to `docs/TESTING.md`.
- Milestone 5 report: a dated block in `MEASUREMENTS.md`, the facts of spec section 2 and Appendix A.1, the search of the transcripts' tool inputs for the off-limits file, the report on working conditions, and the exact commands for Jim's exit test.

## Waiting or blocked

- Jim's exit test for milestones 4 and 5: SPEC.md section 6 B (first two lines) and 6 D on `world.lua`; waits for `world.lua` to be finished.
- Merge of turtle's `integration` branch to `main`: waiting for Jim's approval.
- Routing and the choice of models (spec OI-11): to be looked at in depth after turtle's milestones, by Jim's decision of 2026-11-26.
- Whole-PC power from the smart plug: waiting for Jim to enable the energy and power sensors in Home Assistant.
- Jim to decide, still open from 2026-11-25: should a good reload delete the last-good copy of a script?
- Proposal, Jim to decide: raise the point where workers compact; it fires near 55,000 tokens on a 98,304-token server. The reply cap stays at 24,000 thinking tokens: the largest thinking that did not loop already reaches it.
- Strata's loop recovery never fired in the 0.6 test: blocked, it needs a run with Strata's debug output or a question to Strata's author.
- The 36 full re-reads on plain continuations of the fast server: blocked, the cause needs the request bodies and no log keeps them.
