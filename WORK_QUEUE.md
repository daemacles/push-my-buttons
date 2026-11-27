# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 02:58 PST

## In progress

- Milestone 5 of turtle, task t27-world-play (`world.lua`: crates, gems, crabs): running on the fast model since 02:42. Its tests were checked first on a reference built on the merged map: one wrong test corrected, one test added.
- The large model's review of t26 (ROLE-5): running again since 02:27 on the route `local-review`, which allows two hours. Its first run was stopped twice at 45 minutes with no report.

## Queued, in this order

- Score the large model's review of t26 against my eight defects.
- t27: the large model's review of the fast model's pass, my own review, merge.
- Add `tests/pty_worlds.py` and its Rust test to turtle: both worlds played in a pseudo-terminal. Written; it needs the finished `world.lua`.
- Milestone 5 report: a dated block in `MEASUREMENTS.md`, the facts of spec section 2 and Appendix A.1, the search of the transcripts' tool inputs for the off-limits file, the report on working conditions, and the exact commands for Jim's exit test. It will name the input fault found and fixed on 2026-11-27: a key typed just after a resize stayed unread until the next key.

## Waiting or blocked

- Jim's exit test for milestones 4 and 5: SPEC.md section 6 B (first two lines) and 6 D on `world.lua`; waits for `world.lua` to be finished.
- Merge of turtle's `integration` branch to `main`: waiting for Jim's approval.
- Routing and the choice of models (spec OI-11): to be looked at in depth after turtle's milestones, by Jim's decision of 2026-11-26.
- Whole-PC power from the smart plug: waiting for Jim to enable the energy and power sensors in Home Assistant.
- Jim to decide, still open from 2026-11-25: should a good reload delete the last-good copy of a script?
- Proposal, Jim to decide: raise the point where workers compact; it fires near 55,000 tokens on a 98,304-token server. The reply cap stays at 24,000 thinking tokens: the largest thinking that did not loop already reaches it.
- Strata's loop recovery never fired in the 0.6 test: blocked, it needs a run with Strata's debug output or a question to Strata's author.
- The 36 full re-reads on plain continuations of the fast server: blocked, the cause needs the request bodies and no log keeps them.
