# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-27 14:12 PST

## In progress

- Nothing is running. Milestones 4 and 5 of turtle are on its `main` since 2026-11-27. `HANDOFF.md` is rewritten for a new chat.

## Queued, in this order

- Milestone 6 of turtle, acceptance and measurements: a new chat starts it with a plan for Jim.
- Spec section 2: say that milestones 4 and 5 are on turtle's `main`; show Jim the diff first.

## Waiting or blocked

- Jim's ticks in turtle's SPEC.md section 6 A, B (first two boxes) and D: he runs all of section 6 in milestone 6. The steps are in `turtle/MILESTONES.md` under "M5 exit test: the steps".
- Routing and the choice of models (spec OI-11): to be looked at in depth after turtle's milestones, by Jim's decision of 2026-11-26. Milestone 5 adds: the fast model looped to the thinking cap four times in one attempt, 71 minutes.
- Whole-PC power from the smart plug: waiting for Jim to enable the energy and power sensors in Home Assistant.
- Jim to decide, still open from 2026-11-25: should a good reload delete the last-good copy of a script?
- Proposal, Jim to decide: raise the point where workers compact; it fires near 55,000 tokens on a 98,304-token server.
- Known gap in turtle's tests: a hash that mixes the seed in last makes seeds six apart the same map moved by 42 tiles, and the test tries moves up to 24. The merged world does not have the fault.
- Strata's loop recovery never fired in the 0.6 test: blocked, it needs a run with Strata's debug output or a question to Strata's author.
- The 36 full re-reads on plain continuations of the fast server: blocked, the cause needs the request bodies and no log keeps them.
