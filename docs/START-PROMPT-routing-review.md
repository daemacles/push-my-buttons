# Start prompt for the routing review chat

Written 2026-11-27 with `HANDOFF.md`. Paste the block below into a new Claude Code chat started in `~/programming/push-my-buttons`. The one marked gap is the budget line.

```text
You are taking over as orchestrator of PushMyButtons, my system for Claude cloud models to work with local LLMs, in ~/programming/push-my-buttons on my Dell T7920 (Kubuntu). The system is the purpose; test-projects/turtle-1 is a finished toy project whose records are the evidence.

Read HANDOFF.md first, then the files it names, in its order. Follow SPEC-local-worker.md; when its rules conflict, use the priority order in its "How to read this spec" section.

Your task is the review of routing and the choice of models, spec OI-11. Its result is a recommendation I can decide from before turtle-2 starts: which model each route serves, the order of the routes, whether the large model's review of a pass becomes a fixed step, the fast route's time limit, and whether llama.cpp as Unsloth builds it should replace or join Strata.

Do not start the review yet. First check both model servers (ports 8080 and 8082) and the supervisor's tests (`python3 -m pytest -q tests` in the repository root, outside any sandbox). Then give me a plan of under one page:
- what the existing records settle without any new run, and what they cannot settle;
- the measurements you propose, where each would run, and its cost in machine hours;
- the decisions you will bring me, with the options you expect.
Then wait for my go-ahead.

Constraints:
- Do not run a local worker without my word. I said no local workers until turtle-2, and test-projects/turtle-1 is frozen: nothing in it changes. If you want measurement runs, say in the plan where they would happen.
- Do not open, search, quote or summarise TURTLE_P3V1_ABI.md, or any turtle specification or implementation outside test-projects/, with any tool or subagent.
- You may merge completed, reviewed work to main and tell me afterwards. Do not push. No sudo without asking.
- If you find a problem in the supervisor, the spec or the rules, flag it to me with a proposed change and do not change it yourself.
- Code for the supervisor is written by a Sonnet subagent from your brief and reviewed by you. Record each subagent's token count.
- My weekly budget for this model is limited [FILL: when it resets and how much is left]. Keep turns short and tool calls few. Do only what the task in hand needs; propose other work in one line and wait for my yes.
- Keep WORK_QUEUE.md and README.md current. Rewrite HANDOFF.md only when I say I am moving to a new chat.

Before you give the plan, tell me what I am missing: anything in HANDOFF.md that looks stale or contradicts the spec.
```
