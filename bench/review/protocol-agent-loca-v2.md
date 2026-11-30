# Agent test v2 on LOCA-bench: frozen protocol

Status: frozen on 2026-11-29 (UTC+7), before the first v2 scored run. It is a new study, not an amendment of v1.2. Its results are reported on their own and not pooled with v1.2.

## Question

The v1.2 study (`docs/agent-test.md`) found that Stratavell kept every prompt under budget but did not raise task success, and that its agent spent most of its memory calls reading archived outputs page by page. The changes merged since (#5, #6) let an agent select records from archived outputs, and export large outputs to files its own code can read. In unscored pilots (`docs/experiments.md`), Stratavell with export passed NhlB2bAnalysis in 3 of 3 runs, a state every v1.2 strategy failed. So did a plain baseline that saves large outputs to files without Stratavell, but with more tokens.

v2 asks:
1. Does Stratavell with export change success and token use compared with LOCA's trim and compact?
2. Is it better than the strongest simple alternative, trim with large outputs saved to files?

## What is the same as v1.2

Everything below is v1.2's, with its numbers:
- **Benchmark:** LOCA-bench commit 8b6fac4 with `bench/loca/loca.patch`, preinstalled MCP environments, the shared 100-call tool cap, the 1,800-second request timeout.
- **States:** the 15 states of `bench/loca/config-v1-64k.json` (seed 42, 64K).
- **Model and provider:** `nvidia/nemotron-3-ultra-550b-a55b` on NVIDIA's free API, through `freeproxy.py`, which never switches provider.
- **Budget:** 57,000 provider prompt tokens per request, with the per-state limits in `bench/loca/budget-v1.1.json`. Output cap 16,384 tokens. Temperature 1.0.
- **Validity rules, contamination flag, void handling, daily-quota rule and the scheduler's waits and reruns:** as in `protocol-agent-loca-v1.2.md`, including its rule that a void with no model reply does not count toward the two reruns.
- **Statistics:** success counts, 2 x 2 paired tables, McNemar's exact test, paired bootstrap intervals, per-request and per-run prompt tokens with paired sign tests. A difference that is not significant is reported as inconclusive, not as parity.

## What is new

**Harness:** `bench/loca/loca-v2.patch` (sha256 starting f06478d1f2b09757), applied on top of `loca.patch`:
- it routes `memory_query` to Stratavell
- with `STRATAVELL_EXPORT_DIR` set, each Stratavell session gets `retrieval.export_dir` = that directory plus the session id
- with `LOCA_OFFLOAD_DIR` set and no Stratavell, any tool output over 6,000 estimated tokens (characters / 3) is written to a file in that directory, and the model sees the path plus the first 40 and last 30 lines, each clipped to 240 characters. This is the same threshold and preview shape as Stratavell's externalization, without its other features.

`sandbox.sh` passes these variables into the sandbox, and `run.sh` records them in each run's manifest.

**Strategies** (common flags `-s react --max-tool-uses 100 --max-tokens 16384`):
1. **trim:** as in v1.2.
2. **trim + files:** trim with `LOCA_OFFLOAD_DIR`. The strongest simple alternative the pilots found.
3. **compact:** as in v1.2.
4. **stratavell + export:** Stratavell mode as in v1.2, with `STRATAVELL_EXPORT_DIR`. Stratavell is built from this protocol's commit, with its default policy plus the window and the export directory. It now sends its six core memory tools.

compact + archive is not repeated; v1.2 measured it.

**Stratavell server:** one `stratavell serve` with a fresh database for every stratavell + export run, its summarizer the agent model through the same proxy, as in v1.2.

**Order:** `bench/loca/order-v2.json`, built like v1's: state by state, with the order of the four strategies rotated by one position from each state to the next. Run names start with `v2-`.

## Expectations

Stated before the first run and reported as met or not met:
- **E1:** stratavell + export succeeds on at least as many states as trim and as compact.
- **E2:** stratavell + export succeeds on at least as many states as trim + files, minus 1. The pilots suggest the two tie on tasks that need a computation over a large output, so this expects no loss, not a win.
- **E3:** stratavell + export uses fewer provider prompt tokens per run than trim + files: the median over states of the paired difference is below zero.
- **E4:** stratavell + export stays within 5% of the 57,000 target on every state, counting its summary requests.
- **E5:** stratavell + export makes fewer memory calls than v1.2's stratavell on the same states, in total.

## Scale

- 15 states x 4 strategies = 60 scored runs, one at a time.
- From v1.2 and the pilots, about 8 to 24 hours and 2,000 to 6,000 requests.
- Cost: $0, free tier only.
- What this is: a second measurement with one model and one run per state. A difference of a few states is within chance.

## Pilot evidence (not results)

From `bench/results/2026-11-28/loca-pilots/runs.jsonl` and the runs it summarizes:

| strategy | NhlB2bAnalysis runs | passed | tool calls | agent prompt tokens |
|---|---|---|---|---|
| trim + files | 3 | 3 | 12, 28, 47 | 0.14M, 0.46M, 1.52M |
| stratavell + export | 3 | 3 | 14, 10, 12 | 0.17M, 0.13M, 0.15M |

On WoocommerceStockAlert, ExcelMarketResearch and CourseAssistant, stratavell + export failed, as every v1.2 strategy did, with far fewer memory calls than v1.2's stratavell.
