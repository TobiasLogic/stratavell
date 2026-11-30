# Agent test v3 on LOCA-bench: frozen protocol

Status: frozen on 2026-11-30 (UTC+7), before the first v3 scored run. It is a new study, not an amendment of v2. Its results are reported on their own and not pooled with v1.2 or v2.

## Question

In v2 (`docs/agent-test-v2.md`), trim + files passed 3 of 15 states and Stratavell + export passed 2, an inconclusive difference. Plain trim passed SetConfCrDdl and CourseAssistant and Stratavell failed both. Both losses were traced to compaction at about 60% of the budget: the summaries kept counts but dropped the list of items the agent was working through.

Release v0.2.0 changed three things that bear on that:
- **Thresholds:** compaction starts later (soft 0.75, aggressive 0.85, emergency 0.92, target 0.55, from 0.55, 0.70, 0.85 and 0.40).
- **Summaries:** the summary prompt (`stratavell-summary-v2`) keeps work lists entry by entry.
- **Reasoning:** the model's reasoning can be carried over between requests, as LOCA's own strategies already do.

Unscored pilots (`docs/experiments.md`) were too small to show an effect on success. v2 also ran each state once, so it could not separate a real difference from run-to-run noise.

v3 asks:
1. With v0.2.0's defaults, does Stratavell + export succeed more or less often than trim + files, the strongest simple baseline in v2, when each state is run three times?
2. On SetConfCrDdl and CourseAssistant, where v2 traced the loss to compaction, does Stratavell now do at least as well?
3. What does it cost in prompt tokens, and does it stay within budget?

## What is the same as v2

Everything below is v2's, with its numbers:
- **Benchmark:** LOCA-bench commit 8b6fac4 with `bench/loca/loca.patch` and `bench/loca/loca-v2.patch`, preinstalled MCP environments, the shared 100-call tool cap, the 1,800-second request timeout and the 6-hour limit per run.
- **States:** the 15 states of `bench/loca/config-v1-64k.json` (seed 42, 64K).
- **Model and provider:** `nvidia/nemotron-3-ultra-550b-a55b` on NVIDIA's free API, through `freeproxy.py`, which never switches provider. No other model is substituted at any point.
- **Budget:** 57,000 provider prompt tokens per request, with the per-state limits in `bench/loca/budget-v1.1.json`. Output cap 16,384 tokens. Temperature 1.0.
- **trim + files:** as in v2, apart from the per-run directory below.
- **Validity rules, contamination flag, void handling and the scheduler's waits and reruns:** as in `protocol-agent-loca-v1.2.md`. A void with no model reply does not count toward the two reruns, and a run slot with three counted voids is excluded.

## What is new

**Strategies** (common flags `-s react --max-tool-uses 100 --max-tokens 16384`):
1. **trim + files** (`trim_files`)
2. **stratavell + export + reasoning** (`stratavell_reasoning`)

trim and compact are not repeated; v2 measured them once each.

**Stratavell:**
- **Build:** built from this protocol's commit. Its engine, server and clients are release v0.2.0 (18c28bb) unchanged; the commit adds only benchmark files.
- **Policy:** the default, with no `STRATAVELL_POLICY`, plus the window and the export directory as in v2.
- **Reasoning:** `STRATAVELL_REASONING=reasoning`.
- **Server:** one per lane (below), each with a fresh database, its summarizer the agent model through that lane's proxy. Each run is its own session.

**Reasoning in the LOCA bridge:** `bench/loca/pilot-reasoning.patch` (sha256 starting 86ce1f1a319fa1c9) is applied on top of the two v2 patches. It changes only `inference/stratavell_ctx.py`, which trim + files does not load:
- the model's reasoning goes to Stratavell as thinking parts
- assemble is asked to send it back in the `reasoning` field

This removes the v2 confound, in which only the Stratavell runs lost the model's earlier reasoning.

**LOCA copy:** both strategies run on a copy of the v2 study's LOCA working copy with that patch applied.
- The sandbox binds the copy over the upstream directory through `LOCA_UPSTREAM`, and binds this commit's `clients/python` over the installed client through `STRATAVELL_PY_CLIENT`.
- `bench/loca/study-v3.sh` checks the copy against these sha256 values before it starts:
  - `inference/stratavell_ctx.py`: 166b1fd09452aaa6
  - `inference/run_react.py`: bb08d2386f416b2d
  - `gem/tools/mcp_server/config_loader.py`: 0188f9351652d0c8
- The v2 working copy is not changed.

**Repeats:** every state runs three times with each strategy, so there are 90 scored runs.
- Run names are `v3-<state>-<strategy>-n<k>` for k = 1, 2, 3.
- A rerun after a counted void adds `-r1` or `-r2`. A void with no model reply adds `-z<k>` and is not counted.

**Per-run directories:** in v2, two runs of one state would have shared one file-offload directory (`work/offload/<state>-s0`). In v3, each run's files go under its own name: `work/offload/<run>/` for trim + files and `work/exports/<run>/<session>/` for Stratavell.

**Two lanes:** to finish in about a day, two runs go at once, one in each lane. Each lane has its own proxy, proxy log, Stratavell server and database:

| lane | states (positions in the config) | proxy | server | order |
|---|---|---|---|---|
| a | 1, 3, 5, 7, 9, 11, 13, 15 (8 states, 48 runs) | 18081 | 7077 | `order-v3-a.json` |
| b | 2, 4, 6, 8, 10, 12, 14 (7 states, 42 runs) | 18082 | 7094 | `order-v3-b.json` |

Every run of a state is in the same lane, so each comparison is within one lane. Both lanes use the same NVIDIA key and model.

`bench/loca/study-v3.sh a|b` starts a lane. Before it starts anything, it checks:
- the LOCA copy
- that the repository has no uncommitted changes
- that the Stratavell binary is a clean build of the same commit

Then it starts the proxy, the server and the scheduler. It records the build in `work/V3_BUILD-<lane>`, and stops the proxy and the server when the scheduler ends.

**Order:** repetition by repetition, so all first runs come before any second run:
- Within a repetition, a state's two runs are back to back.
- Which strategy goes first alternates from state to state and from one repetition to the next.
- trim + files goes first in 23 of the 45 pairs.

**Cross-run check:** a run is flagged if any tool call argument names another run's directory under `work/runs`, `work/exports` or `work/offload`, or names one of those directories without a run.
- A flagged success counts as a failure, in both the primary and the narrow reading, like the v1.2 contamination flag.
- The agent's sandbox can read the whole LOCA working directory, so this check is the guard against reading another run's files.

**Analysis code:** `bench/loca/analyze_v3.py` is committed with this protocol, before the first run.
- Applied to the v2 trim + files and stratavell + export runs relabeled as v3 runs, it reproduced v2's per-run figures.
- Any change to it after the first scored run is listed in the results as a deviation.

## Outcomes and tests

**Primary outcome:** success out of 45 runs per strategy. A run succeeds when the checker reports accuracy 1.0 and neither the registered contamination flag nor the cross-run check is raised.
- **Test:** an exact stratified permutation test, two-sided.
  - Under the null hypothesis, the strategy labels of a state's runs are exchangeable.
  - The number of Stratavell successes in each state is then hypergeometric.
  - Convolving the per-state distributions gives the exact distribution of the total.
- **Estimate:** the difference in success rate (Stratavell minus trim + files), with a 95% percentile bootstrap interval over states (10,000 resamples, seed 0).
- **By state:** the number of states where Stratavell's success rate is higher, lower or the same, with an exact sign test.

**Secondary:**
- **Narrow reading:** success with the narrow contamination reading of v1.2, plus the cross-run check.
- **Prompt tokens per run:** agent and summary requests, averaged over each state's runs. Reported as the median and mean of the state differences, with an exact sign test and a bootstrap interval for the mean.
- **Agent prompt per request:** each run's mean, compared the same way.
- **Descriptive:** budget, tool calls per request, tool-cap runs, Stratavell summaries per run, memory calls, and how often a state's three runs disagree.

No multiplicity correction is registered, and secondary p-values are descriptive. A difference that is not significant is reported as inconclusive, not as parity.

## Expectations

Stated before the first run and reported as met or not met:
- **E1:** stratavell + export + reasoning succeeds in at least as many runs as trim + files (primary outcome).
- **E2:** on SetConfCrDdl and CourseAssistant together, Stratavell succeeds in at least as many of its 6 runs as trim + files in its 6.
- **E3:** Stratavell uses fewer prompt tokens per run than trim + files: the median state difference is below zero. In v2 this was not met (+407,660).
- **E4:** every Stratavell request, agent or summary, stays within 5% of the 57,000 target (59,850).
- **E5:** Stratavell sends fewer summary requests per run than v2's stratavell + export did (mean over runs; v2: 12.67).

## Scale and stopping

- **Runs:** 90, two at a time.
- **Estimated size:** about 4,400 requests and 130 to 140 million tokens, with a range of 100 to 170 million. That is 14 to 24 hours with both lanes.
- **Cost:** $0, free tier only.
- **No interim analysis:** success is not looked at while the study runs. No stopping rule depends on results.
- **If the model stops answering:** the scheduler waits as in v1.2. If NVIDIA stops serving the model for good, the completed runs are reported as an incomplete study.
- **Power, by simulation of this test with three runs per state and success near 20%:**
  - a difference of 10 percentage points reaches p < 0.05 about 12% of the time
  - 20 points, 45% to 65% of the time
  - 30 points, 80% to 95% of the time

  A difference of a few runs out of 45 is within chance.

## Smoke check (not results)

Before the first scored run, each strategy gets one unscored run of CanvasArrangeExamS2LEnv on a scratch proxy, server and database, with a 4-call tool cap and run names starting `smoke-v3-`:
- It checks that the sandbox, the LOCA copy, the per-run directories, reasoning carryover and the export directory work end to end.
- Its requests are not in the lane logs, and it is not counted in any result.
