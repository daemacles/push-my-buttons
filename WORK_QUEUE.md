# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 00:15 PST

## In progress

- Milestone 5 of turtle, task t26-world-terrain (`world.lua`: land, sea, hero): running on the fast model since 00:14.
- The large server is idle at temperature 0.1.

## Queued, in this order

- Review of t26 by the large model as a review task (ROLE-5) if the fast model passes it; then my own review and the merge to `integration`.
- Task t27-world-play (`world.lua`: crates, gems, crabs): task and tests are written and committed; it starts when t26 is merged, fast model first.
- Add the life world and the archipelago to `tests/pty_check.py`: pan, toggle, pause and step in the first, a push and a reload of a constant in the second.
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
