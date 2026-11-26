# Retrospective: the local-worker system and the turtle project

Written 2026-11-25 by the orchestrator (Claude, on the Fable model), at the end of the chat that built milestones 1 to 3 of turtle. It covers 2026-11-22 to 2026-11-25.

Jim: this is written for you to come back to. It is a synthesis and a set of judgements, not a ledger. Where I give a number, the record behind it is in `MEASUREMENTS.md`. Where I give an opinion, I say so. I did not see the design chat that came before 2026-11-22; what I say about it comes from the spec that was distilled from it.

## The one-page version

**What you set out to do.** Spend your own time on requirements, design and validation. Let a capable Claude model plan and review. Let a model running on your own T7920 do the routine coding, cheaply, and have the system notice by itself when the local model is out of its depth.

**What exists now.**
- A *supervisor*, the command `bin/lw`. It is an ordinary Python program with no model in it. It gives one written task to one worker in an isolated copy of the project, stops the worker at fixed limits, runs fixed checks, and passes a failed task to the next more capable route.
- Two local models, served at once. The *fast model* (Qwen 3.6 35B at 4-bit) is on the RTX 4090. The *large model* (Qwen 3.8 Flash-Next at 8-bit) is on the two Ada cards plus RAM. Sonnet is the third route, then the orchestrator, then you.
- The first real project, *turtle*: a Rust terminal engine for grid worlds scripted in Lua. Three of six milestones are on its `main`. You played the puzzle room on 2026-11-25 and approved milestone 3.

**The result in three sentences.**
1. It works: 18 tasks are done, 15 of them by a local model, one by Sonnet, two finished by me from the large model's last attempt. Electricity per attempt is cents.
2. The local models' work is not trustworthy without review: 10 of 17 reviewed tasks had a defect that passed every automated check.
3. The largest avoidable cost so far was not the models. It was my own mistakes in the settings and tests I gave them.

**What is next.** Milestone 4 of turtle: hot reload and the error overlay.

## How the four days went

**Before 2026-11-22: design.** A long design conversation was distilled into `SPEC-local-worker.md`. The spec fixed the roles, the safety rules and five deliverables, and left the mechanisms to the orchestrator.

**2026-11-22, the night run.** An earlier orchestrator chat did all five deliverables unattended in one night, with the plan-first rule waived by you for that run. It measured the machine, built the supervisor, and recommended the two-model layout. Next morning you chose that layout (called *layout B*), chose turtle as the first project, and enlarged the swap file, which had filled up with two models loaded. That chat wrote a hand-off, and this chat started from it.

**2026-11-22 to 23, milestone 1.** Eight Rust modules with no Lua and no terminal code. All eight passed on local models, seven on the fast model, in 2 to 9 minutes each. It looked easy. Review still found defects in two of the eight. I made thirteen proposals from what I had seen and you approved each: among them a way to hide files from workers, project-wide gates, a rules file given to every worker, and a command to record review verdicts.

**2026-11-23, milestone 2.** Five tasks that embed Lua. This was the hard day: 18 attempts for five tasks. The large model failed eight times in a row. Two tasks fell through to Sonnet, and one came to me. Most of that was my doing, not the models':
- I had carried over a rule that stopped a worker after 15 turns without a file change. Workers that were still reading the Lua library's source were stopped as "stalled".
- One of my acceptance tests failed the project's own lint, and a worker is not allowed to edit a supplied test.

The same day brought the most useful discoveries of the project:
- **Temperature.** I captured what a worker actually sends to the server. It sends no sampling values at all, so every run so far had used the model's default temperature of 1.0, which is high for coding. You set 0.1 on both servers.
- **Library documentation.** I had the supervisor build plain-text documentation of the project's libraries and tell every worker where it is. Before that, workers spent 47 to 73 turns reading library source.
- **A better stall rule.** Reading a file for the first time now counts as progress.

Rerunning the two hardest tasks with all three changes, both local models passed them at the first attempt.

**2026-11-24, other models.** You asked for GLM 5.3 Flash and DeepSeek V4.1 Flash. Each needs the whole machine (*layout A*). Both can do the two benchmark tasks, but slowly: 46 minutes to 4 hours per task. I added a power log so that every attempt has an electricity cost.

**2026-11-25, more permutations, then milestone 3.**
- You asked for one more arrangement: Qwen 3.8 Flash-Next on the RTX 4090 and Qwen 3.8 27B on the Ada cards, at the highest reasoning effort. I set a one-hour limit on the 27B model before measuring anything, and four runs were cut off while still thinking. You stopped the test and we agreed a rule: an unmeasured route starts with a 4-hour limit and one attempt.
- We went back to layout B, with the fast model's context raised from 64k to 128k tokens.
- You asked for two workers at once, a viewer to watch a worker think, and a table of permutations you can edit. All three were built that day.
- Milestone 3, the interactive terminal mode, ran as five tasks with one worker on each model at the same time. The parallel running worked. The fast model at 128k turned out to be very slow once a conversation got long, and failed one task twice. Two more of my own mistakes cost three attempts.
- You validated the puzzle room, milestone 3 was merged, and you asked for the spec to be cleaned up. It is now draft 21.

## What worked well

- **Checks decide, not the worker.** A worker saying "done" counts for nothing. Work is accepted only when the acceptance tests I wrote pass, nothing that passed before fails, and nothing outside the task's files changed. This held up without exception. Several workers that were stopped at a limit had in fact finished, and their work passed.
- **The escalation ladder.** Fast model, large model, Sonnet, me, you. A failed task moves up by itself with its failure output attached. You were never asked to relay anything between tools.
- **Isolation.** Every attempt gets its own copy of the project and runs in a sandbox that can write only there. Dozens of failed and runaway attempts were thrown away with no harm. No unattended work ever landed on a `main` branch.
- **Small tasks with a fixed interface.** One file per task, with the public interface given in the task text and tests that compile against it. This is what let two workers run side by side without colliding.
- **Review of every passed task.** Tedious, and the only thing that caught the 10 defective tasks.
- **Recording everything.** Every attempt has a record, a transcript and a cost. Almost every lesson below came from reading those records afterwards, not from watching live.
- **The feedback report (META-1).** At each milestone I report what in the rules or tools held the work back and propose a change, and you approve or decline. Most improvements to the supervisor came through this, and it kept me from quietly changing my own rules.

## What did not work, and what we changed

| What went wrong | What it cost | What we changed |
| --- | --- | --- |
| Workers ran at temperature 1.0 for two milestones and nobody knew | Unknown; possibly some of the milestone 2 failures | Captured the real request; you set 0.1; the supervisor now records the server's settings with every attempt and refuses to run if they differ from what the project expects |
| Stall rule counted only file changes | 6 attempts | Reading something new counts as progress |
| My acceptance test did not pass the lint | 1 attempt and a hand-off to me | Tests are linted before use |
| A time limit set before any measurement | 4 hours of runs on Qwen 3.8 27B that tell us nothing | New routes start at 4 hours and one attempt |
| Workers on the fast route were told they had 120k tokens while the server held 64k | Five attempts ran right up to the server's limit | A route now states its context size |
| Fast model at 128k context is slow in long conversations | 2 attempts, 80 minutes | Moved to 96k; to be tuned run by run |
| One of my acceptance checks could not be met by any correct program | 2 attempts, 90 minutes | New rule CHK-10: a check must be meetable, judged against the best solution I can state |
| My task text left out an existing test the task affected | 1 attempt | CHK-10: search existing tests first and name them |
| Running a task again overwrote the first run's records | Two reviews recorded by hand | Attempt numbers continue across runs |
| A run stopped by hand left no record | One task has no review record | The supervisor now writes an outcome when interrupted |
| A formatter run over the whole project rewrote protected test files (a Sonnet worker did it once, I did it once) | 1 attempt; one commit to revert | A rule in every worker's prompt; I format single files only |
| The spec grew into a diary of measurements | Hard to read | Draft 20: the spec holds present facts and open issues; the dated record is `MEASUREMENTS.md` |

The pattern in that table: of the twelve rows, only two are about a model or a worker (the fast model's slowness at 128k, and a worker running a formatter). The other ten are faults in what I set up or in the supervisor. I think that is the most important finding so far, and it is easy to miss, because most of them first showed up looking like "the model failed".

## The models we tried

Every figure here rests on a handful of runs. They show what a model *can* do under one set of conditions. None is a pass rate. The full table, one row per permutation, is `PERMUTATIONS.md`.

The *benchmark* is two turtle tasks from milestone 2, the Lua bridge and the headless session, because they were the two that had given the most trouble.

| Model | Where it runs | Benchmark result | Time per task | My reading |
| --- | --- | --- | --- | --- |
| Qwen 3.6 35B, 4-bit (the fast model) | RTX 4090 | Passed both with library documentation; failed both without | 18 to 27 min; 2 to 9 min on simple modules | The workhorse. Very fast on small, well-specified work. Fragile when it must learn an unfamiliar library or hold a long conversation. |
| Qwen 3.8 Flash-Next, 8-bit (the large model) | Both Ada cards plus RAM | Passed both, with or without documentation | 24 to 30 min | The dependable one. Three times slower to write, but it carried milestone 3: four of the five tasks' merged work came from it. |
| GLM 5.3 Flash, 6-bit | Whole machine | Passed both | 46 to 48 min | Works. Half the speed of the large model and it takes the whole machine, so nothing can run beside it. No sign yet that it is better at anything we need. |
| DeepSeek V4.1 Flash, 8-bit | Whole machine | Passed one; the other was stopped at 4 hours with work that passed | 2.6 to 4 hours | Too slow to be a route. |
| DeepSeek V4.1 Flash, 3-bit weights | Whole machine | Passed both | 2 to 2.7 hours | Faster than its 8-bit sibling, and the lower precision did no visible harm on two tasks. Still too slow. |
| Qwen 3.8 Flash-Next, 5-bit, on llama.cpp | RTX 4090 plus RAM | Passed both | About 1 hour | Not better than the fast model in that seat. But it ran at temperature 1.0 and the highest reasoning effort, so this does not separate the model files from the settings. |
| Qwen 3.8 27B, 8-bit, on llama.cpp | Both Ada cards | Did not finish in 1 hour, four times | (none) | Not judged. The limit was too short, and the same unusual settings applied. |
| Sonnet (Claude worker) | Anthropic | Used on two milestone 2 tasks: 2 of 3 attempts passed, and one failed for running a formatter | About 1 to 2 min | Roughly twenty times faster than a local model, and the one task merged from it had no defect in review. What it costs against your plan is still unmeasured. |

**My evaluation.**
- Layout B is the right arrangement for now. The decisive property is not either model alone. It is that two different models are loaded at once, so a task can move from the fast one to the careful one in seconds, and two tasks can run side by side.
- For this system, the figure that matters is *minutes until a task passes its checks*, not tokens per second. The fast model writes three times faster than the large one and still lost the hard tasks to it.
- The fast model's speed depends heavily on how much context it is given and how full that context is. At 64k it was quick throughout. At 128k it fell from about 93 tokens a second to about 10 in a long conversation. 96k is untested. I would treat context size as a tuning knob per kind of task, as you proposed.
- Nothing we tried on the whole machine (layout A) earns its place. Each such model is slower and blocks parallel work. I would return to them only if a kind of task appears that both layout B models keep failing.
- The two llama.cpp runs of 2026-11-25 are the weakest evidence we have, because the model files, the runtime, the temperature and the reasoning effort all changed at once. The rows still to test in `PERMUTATIONS.md` are there to pull those apart.
- You asked at the start whether lower precision causes more small syntax errors (MOD-1). Nothing so far shows it: the 4-bit fast model's failures were time limits and logic, not syntax, and the 3-bit DeepSeek passed where its 8-bit sibling was slower. This is a hint from a few runs, not an answer.

## Patterns I see emerging

### Model selection and settings

- **The conditions around the model matter more than which model it is.** The same fast model went from failing the benchmark to passing it at the first attempt when three things changed around it: temperature, the stall rule and library documentation. No change of model we tried made as large a difference.
- **Check what is actually sent.** The temperature surprise came from assuming a setting that nothing was setting. The supervisor now records the server's settings for each attempt, and the same habit applies elsewhere: the context a worker is told, the limits it runs under.
- **Give the model what it would otherwise have to dig for.** Built documentation of the libraries cost one command and turned failures into passes. I expect the same of anything a worker has to rediscover on each attempt.
- **Measure before limiting.** Every limit I set from a guess was wrong at least once, in both directions. The limits that held were set from a measured passing run, at about one and a half times its length.
- **Change one thing at a time.** Most of our comparisons changed several things at once, usually because we were in a hurry to get a result. They produced working systems and weak evidence.
- **Kinds of task differ more than models do.** First-pass yield of the fast model is about 70% on pure modules and about 30% on modules that use the Lua library. Routing by kind of task, which the supervisor does, is the right frame.

### Use of specs

- **Outcomes, not mechanisms.** The spec says what must be true ("a task counts as done only when…") and leaves the how to me. That is why I could rework the supervisor five or six times without the requirements changing.
- **Stable requirement numbers.** SAFE-7, CHK-2 and the rest gave us a short, exact way to refer to rules, and let me check my own work against them.
- **Open issues with a default.** An open question that states what happens until it is decided never blocked work.
- **The spec is only as good as its last cleaning.** By draft 19 it had become a diary. The split you asked for (present facts in the spec, dated record in `MEASUREMENTS.md`, only open issues in section 8) makes it something a new chat can read in one pass. I should have proposed that split earlier.
- **A task text is a small spec, and it has the same failure modes.** A gap in my task text shows up as a defect in the worker's code, or as a wasted attempt. Three of the review findings were really gaps in what I had written. The turtle spec leaves the Lua interface to the implementer, so every such choice goes into turtle's `DECISIONS.md`, where a later task or a later chat can find it.

### How we talk

- **Plan, go-ahead, work, report.** A short plan before each piece of work, and your approval before I start. It cost little, and twice it changed what I built (parallel workers; the limits for new routes).
- **Your messages are short and decide things.** A three-line reply from you has several times settled a day's direction. What makes that possible is that my reports end with the decision that is yours, with options, and say plainly what is measured and what is an estimate.
- **Numbered proposals.** Thirteen proposals after milestone 1, each approved separately, worked better than a discussion would have.
- **Explaining terms as they come up.** You asked for this at the start. It also keeps me honest: a term I cannot explain plainly is usually one I am using loosely.
- **You correct the form, not only the content.** Asking for the permutations table, the viewer's figures and the spec clean-up each made the work easier to check. I take from this that anything you will need to look at twice deserves a proper home, not a paragraph in a chat.

### Friction points

- **My own setup errors**, as above. The countermeasure is CHK-10 and a habit: before blaming a model for a failed attempt, check the test, the limit and the settings.
- **Review load.** I review every passed task and fix what I find. That is where most of my effort goes, and it is not measured. If the aim is to save cloud tokens, this is the number we are missing.
- **Long chats.** This chat was summarised several times when it outgrew its context, and detail was lost each time. Anything that matters has to be in a file. That is the practical reason for the spec's Appendix A, `MEASUREMENTS.md`, turtle's `DECISIONS.md`, and this document.
- **One request at a time per server.** A local server answers one worker at a time, so parallelism is limited to one worker per model. Finding out whether more helps is deliverable 6, not started.
- **What a worker may not read is enforced by words only.** One file is off limits to me and to workers. By your choice it is protected by task text, and I search every transcript for its name afterwards. So far no worker has named it. The sandbox can hide files, but that is not switched on for this project.
- **Disk.** The model downloads nearly filled the NVMe. The rule now is to check before each download and move unused models to cold storage first.
- **Interactive behaviour cannot be tested by a worker.** Only you at a terminal can say that the game feels right. Milestone 3 got as close as it could with a test that runs the program in a pseudo-terminal, and your play-through was still the real exit test.

### Towards the project's goals

- **Your time.** Over four days you made decisions, approved proposals, and played one game. You relayed nothing between tools. I think this goal is being met.
- **Share of work done locally.** High: 15 of 18 tasks, and all of milestones 1 and 3.
- **Correctness.** Protected by review, not yet by the checks. More than half the tasks needed a fix after passing. This is why merges to `main` still need your approval, and I would not relax that yet.
- **Cloud tokens.** Unknown. Sonnet was used on one task. My own use as orchestrator and reviewer is the large unmeasured part.
- **Speed.** A milestone of five tasks takes an afternoon. Acceptable for now, and the easiest thing to improve later.

## Lessons, in short

1. A model's failure is a claim about the whole setup. Check the test, the limit and the settings first.
2. Verify what the worker is really sent: sampling, context size, limits.
3. Set limits from a measured passing run, never from a guess.
4. Give workers documentation for anything unfamiliar. It is cheaper than a better model.
5. An acceptance test is code: lint it, and make sure a correct solution can pass it.
6. Before writing a task that changes behaviour, find the existing tests of that behaviour.
7. Passing the checks is not the same as being right. Review everything until the checks have earned more trust.
8. Change one thing per comparison, or accept that the result is a working system and not evidence.
9. Keep two different models loaded. Moving a task to the other model is worth more than tuning one.
10. Judge a model by minutes to a passing task, by kind of task.
11. Put anything that matters in a file. Chats forget.
12. Keep the spec for what is true and required now. Put the history elsewhere.
13. Never run a formatter over files you do not own.
14. Report what held the work back, propose the fix, and let Jim decide.

## What I would look at next

These are suggestions, in the order I would take them. None is started.

1. **Milestone 4 of turtle**, and with it the first real figures for the fast model at 96k.
2. **Wall power through the smart plug and Home Assistant**, so that cost figures stop resting on estimates.
3. **Measure my own cost.** How many cloud tokens the orchestrator spends per task on writing tests and on review. Without it we cannot say whether the system saves what it is meant to save.
4. **Make the checks catch more of what review catches.** Many of the 10 defects were of a few kinds: wrong or invented comments, dead code, unhandled edge values. Some of those can become gates.
5. **The cleaner model comparisons** listed in `PERMUTATIONS.md`.
6. **The turtle2 rerun with Kata**, which you asked for once turtle is finished, to compare planning with and without an issue tracker.

## Where things are

| To find | Open |
| --- | --- |
| What the system must do, and how it is built | `SPEC-local-worker.md`; its Appendix A is the map |
| Every measurement, with date and conditions | `MEASUREMENTS.md` |
| Every model permutation, tested and to test | `PERMUTATIONS.md` |
| What the next chat needs | `HANDOFF.md` |
| The first night's report and results | `REPORT-2026-11-22.md`, `RESULTS-2026-11-22.md`, `RECOMMENDATION-OI-1.md` |
| The turtle project's plan and design choices | `turtle/MILESTONES.md`, `turtle/DECISIONS.md` |
| What each review found | run `../bin/lw reviews` inside `turtle/` |
| One attempt's full story | `turtle/.lw/runs/<task>/` |

## Words used here

- **Orchestrator:** the Claude Code chat that plans, writes tasks and tests, reviews and merges.
- **Worker:** a separate, headless Claude Code process that does one task. Which model answers it depends on its route.
- **Route:** where a worker's requests go: the fast model, the large model, or a Claude model.
- **Supervisor:** the program `bin/lw` that runs workers and checks their work. No model inside.
- **Gate:** an automated command that passes or fails.
- **Attempt:** one worker's try at one task.
- **First-pass yield:** the share of tasks that pass every check at the first attempt.
- **Escaped defect:** a defect that passed every check and was found later.
- **Layout A / layout B:** one model spread over all three graphics cards, or two models, one on the RTX 4090 and one on the two Ada cards.
- **Context:** how much text, in tokens, a model can hold in view at once. A token is roughly three quarters of a word.
- **Temperature:** how random the model's choice of each next token is. 0 always takes the likeliest; 1.0 is the model's own spread.
- **Quantization ("4-bit", "8-bit"):** how coarsely a model's numbers are stored. Fewer bits means a smaller, faster model that may be less exact.
