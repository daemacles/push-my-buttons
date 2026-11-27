# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 15:11 PST

## In progress

- Milestone 6 of turtle: the report is the last block of `MEASUREMENTS.md`. No worker is running.

## Queued, in this order


## Waiting or blocked

- Jim's run of `turtle/SPEC.md` section 6: turtle's `main` and `integration` are level at `0d52690` since 14:56. What his test found, if anything, is still to go into the report block of `MEASUREMENTS.md`.
- Jim to say: do the two lines his commit `0d52690` changed in turtle's `world.lua` stay, and may `turtle/MILESTONES.md` get its outcome line for milestone 6?
- `HANDOFF.md` names `TURTLE_SPEC.md`; it is to name `turtle/SPEC.md` at its next rewrite (approved 2026-11-27).
- Jim to decide from the report: OI-9 and the questions for OI-11.
- The `turtle2` rerun with Kata: after the routing review; needs Jim's ruling on a write path for Kata's database.
- Routing and the choice of models (spec OI-11): to be looked at in depth after turtle's milestones, by Jim's decision of 2026-11-26. Milestone 5 adds: the fast model looped to the thinking cap four times in one attempt, 71 minutes.
- Whole-PC power from the smart plug: waiting for Jim to enable the energy and power sensors in Home Assistant.
- Jim to decide, still open from 2026-11-25: should a good reload delete the last-good copy of a script?
- Proposal, Jim to decide: raise the point where workers compact; it fires near 55,000 tokens on a 98,304-token server.
- Known gap in turtle's tests: a hash that mixes the seed in last makes seeds six apart the same map moved by 42 tiles, and the test tries moves up to 24. The merged world does not have the fault.
- Strata's loop recovery never fired in the 0.6 test: blocked, it needs a run with Strata's debug output or a question to Strata's author.
- The 36 full re-reads on plain continuations of the fast server: blocked, the cause needs the request bodies and no log keeps them.
