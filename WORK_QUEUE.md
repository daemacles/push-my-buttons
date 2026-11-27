# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 06:35 PST

## In progress

- Nothing is running. Milestone 5 of turtle is built on its `integration` branch and reported.

## Queued, in this order

- Commit the facts of spec section 2 and Appendix A.1 for milestone 5 (draft 25): the diff is in the working copy and waits for Jim to see it.
- Milestone 6 of turtle, acceptance and measurements: starts when Jim says so.

## Waiting or blocked

- Jim's exit test for milestones 4 and 5: SPEC.md section 6 B (first two boxes) and 6 D on `world.lua`. The steps are in `turtle/MILESTONES.md` under "M5 exit test: the steps".
- Merge of turtle's `integration` branch to `main`: waiting for Jim's approval.
- Jim to decide: keep the input fix of 2026-11-27, which builds crossterm with its other input reader and adds three crates to `Cargo.lock`.
- Jim to decide: a time limit for the `local` route. The large model passed t27 with 26 seconds left of its 45 minutes, after one attempt ran out.
- Routing and the choice of models (spec OI-11): to be looked at in depth after turtle's milestones, by Jim's decision of 2026-11-26. Milestone 5 adds: the fast model looped to the thinking cap four times in one attempt, 71 minutes.
- Whole-PC power from the smart plug: waiting for Jim to enable the energy and power sensors in Home Assistant.
- Jim to decide, still open from 2026-11-25: should a good reload delete the last-good copy of a script?
- Proposal, Jim to decide: raise the point where workers compact; it fires near 55,000 tokens on a 98,304-token server.
- Known gap in turtle's tests: a hash that mixes the seed in last makes seeds six apart the same map moved by 42 tiles, and the test tries moves up to 24. The merged world does not have the fault.
- Strata's loop recovery never fired in the 0.6 test: blocked, it needs a run with Strata's debug output or a question to Strata's author.
- The 36 full re-reads on plain continuations of the fast server: blocked, the cause needs the request bodies and no log keeps them.
