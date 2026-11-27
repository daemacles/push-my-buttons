# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 14:32 PST

## In progress

- Milestone 6 of turtle: the report is the last block of `MEASUREMENTS.md`. No worker is running.

## Queued, in this order


## Waiting or blocked

- Jim runs `turtle/SPEC.md` section 6 by the steps in `turtle/MILESTONES.md` under "M6 exit test", ticks the boxes and approves the merge of turtle's `integration` to `main`. What his test finds goes into the report block.
- Jim to read: the new finding in spec section 2, uncommitted, shown as a diff; and the three proposals under "Working conditions" in the report block.
- Jim to decide from the report: OI-9 and the questions for OI-11.
- The `turtle2` rerun with Kata: after the routing review; needs Jim's ruling on a write path for Kata's database.
- Routing and the choice of models (spec OI-11): to be looked at in depth after turtle's milestones, by Jim's decision of 2026-11-26. Milestone 5 adds: the fast model looped to the thinking cap four times in one attempt, 71 minutes.
- Whole-PC power from the smart plug: waiting for Jim to enable the energy and power sensors in Home Assistant.
- Jim to decide, still open from 2026-11-25: should a good reload delete the last-good copy of a script?
- Proposal, Jim to decide: raise the point where workers compact; it fires near 55,000 tokens on a 98,304-token server.
- Known gap in turtle's tests: a hash that mixes the seed in last makes seeds six apart the same map moved by 42 tiles, and the test tries moves up to 24. The merged world does not have the fault.
- Strata's loop recovery never fired in the 0.6 test: blocked, it needs a run with Strata's debug output or a question to Strata's author.
- The 36 full re-reads on plain continuations of the fast server: blocked, the cause needs the request bodies and no log keeps them.
