# Work queue

A snapshot of what the orchestrator is doing, has queued and is waiting on. One line per task. Finished work is removed, not kept.

Last updated: 2026-11-26 17:21 PST

## In progress

- Nothing is running. Both servers are idle at temperature 0.1: the fast model on port 8082 with `serving/strata-qwen36-4090-96k.json`, the large model on port 8080.

## Queued, in this order

- Commit the fact updates to spec section 2 and Appendix A.1 once Jim has seen the diff.

## Waiting or blocked

- Spec diff for section 2 and Appendix A.1: waiting for Jim to read it; it is in the working copy, not committed.
- Jim to decide: record reviews with `lw review` for the 25 passed measurement tasks (7 coding runs at 1.0 and 0.6, 18 review tasks)? They show as waiting on review. `lw reviews` would count them into the escaped-defect figure, which now covers the 23 merged tasks.
- Whole-PC power from the smart plug: waiting for Jim to enable the energy and power sensors in Home Assistant.
- Exit test of `turtle/SPEC.md` section 6 D: waiting for Jim to run it with neovim (steps in `turtle/MILESTONES.md`) and tick the boxes.
- Merge of turtle's `integration` branch to `main`: waiting for Jim's approval.
- Jim to decide: should a script that is a symbolic link into another directory hot-reload? Today a save written through the link is not noticed; the watcher's contract now says so. Found by the large model's review.
- Proposal, Jim to decide: add "run `cargo test --locked` before you finish" to `turtle/.lw/rules.md`; every fast-model failure of milestone 4 at 0.1 skipped it.
- Proposal, Jim to decide: raise the point where workers compact (it fires near 55,000 tokens on a 98,304-token server) and cap a single reply well below 24,001 tokens.
- Proposal, Jim to decide: say in the spec whether a local model may review (ROLE-1 forbids it; the local reviews here are measurements, mine is the review of record). The large model found 13 of my 18 defects in the rerun and four I had missed in merged code; the fast model found 1 of 18.
- Proposal, Jim to decide: workers can read `/tmp` and `runs/`, where my reference build lies.
- Proposal, Jim to decide: fix the comment "All five members" on `World` in `turtle/src/session.rs`; it has six fields and predates milestone 4.
- Strata's loop recovery never fired in the 0.6 test, though Strata's own repetition measure passes its threshold on all five looping turns: blocked, the gate that held it back is not found by reading the server; it needs a run with Strata's debug output or a question to Strata's author.
- Proposal, Jim to decide: the fast model's passing work had wrong behaviours at every temperature tried (0.1, 0.6, 1.0) and the large model's review found all of them at 1.0; route coding to the large model first, or have the large model review what the fast model passes.
- The 36 full re-reads on plain continuations of the fast server (18.5 minutes): blocked, the cause needs the request bodies and no log keeps them.
