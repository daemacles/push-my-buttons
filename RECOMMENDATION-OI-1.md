# OI-1 serving layout: recommendation

**Date:** 2026-11-22 · **Status:** for Jim's decision · **Evidence:** `RESULTS-2026-11-22.md`

## Recommendation

Adopt option (b) in this form:

| Card | Model | Runtime | Port | Role |
| --- | --- | --- | --- | --- |
| RTX 4090 | Qwen3.6-35B-A3B, 4-bit (`UD-Q4_K_XL`) | Strata | 8082 | First route for routine tasks |
| 2 × RTX 4000 Ada + RAM | Qwen3.8-Flash-Next, 8-bit (`Q8_0`) | Strata | 8080 | Second route, takes what the first fails |

Qwen3.8-27B, the design-work candidate for the 4090, is not recommended.

## Why

1. **The large model loses nothing by giving up the 4090.** Decode 40.7 tokens/s on the Ada cards against 41.3 on all three; cold prefill at 20.7k tokens 967 to 995 against 825 to 832. Its d1 result was 3/3 on the Ada cards. So the 4090 is free capacity.
2. **Qwen3.6-35B-A3B makes small tasks about 3 times faster.** The ten-task batch took 4 min 14 s against 13 min 07 s, both 10/10 on the first attempt. Idle decode is 125 tokens/s against 41.
3. **It is less reliable on harder work, and the system is built for that.** On the 20k-token task it passed 7 of 12 runs; the large model passed 9 of 9. Its failures were runs that were stopped without a fix, which the supervisor detects and passes to the next route. None was wrong work that passed the checks.
4. **Qwen3.8-27B gives no speed gain.** Decode 41 to 45 tokens/s, the same as the large model, and 5 of 6 on the 20k-token task. Only its prefill is faster (about 2,850 tokens/s).

## What this rests on, and what it does not

- Samples are small: 3 to 12 runs per cell, one synthetic harder task, ten toy tasks. The first-pass yield that matters (CHK-9) is the one on your own projects, which the supervisor now records per route and kind of task. The routing rule will stop sending a kind of task to the fast model if it keeps failing there.
- The fast model runs at 4-bit, which is against the preference in MOD-1. The 8-bit file is 37.8 GB and the 6-bit 32.6 GB; the 4090 has about 19 GB free. Strata keeps what does not fit in system RAM, so a higher-precision build may still run, more slowly. I did not test it.
- With both models loaded the 8 GB swap file was full, with 104 GB of RAM still reported available. A 96-job build beside both models cost the large model about 7% of its decode speed (37.9 against 40.7 tokens/s) and swapped 130 MB back in; beside the large model alone the same build cost nothing. It is the first thing I would watch. Enlarging the swap file or lowering swappiness needs `sudo`, so it is yours to decide.
- Both models were loaded together for all layout-B figures, but only one was working at a time. Two workers running at once, one on each model, is not measured.

## Alternatives

- **(a) Stay with one large model on all three cards.** Simplest, and the most reliable single model measured. Costs about 3 times the wall time on small tasks and leaves the 4090's speed unused.
- **(b) with a different small model.** Worth a look only if Qwen3.6-35B-A3B's yield on real tasks turns out poor. A higher-precision build of the same model is the first thing I would try.
- **Moving the monitors to an Ada card (OI-5).** Would free about 4.7 GB on the 4090 for the fast model and take the same from the large one. Not needed for the recommendation; I would leave it.

## If you accept

- Start both servers with the commands in `RESULTS-2026-11-22.md`. Both are running now, left up from the night run.
- In a project's `.lw/project.toml`, add the fast model under `[models.fast]` and set `routes = ["fast", "local", "sonnet", "orchestrator", "jim"]`.
- Note that Strata's installer now knows two models. `./setup.sh` in the Strata directory may start the newer one; `run-unsloth-q8_0.sh` and `run-qwen36-ud-q4_k_xl.sh` in `Strata/terminal` each start one by name.
