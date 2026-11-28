# Agent context strategies after the LOCA-bench test

Read on 2026-11-28, after the LOCA-bench agent test (`docs/agent-test.md`) and the retrieval pilot that followed it (`docs/experiments.md`). The question was what the literature and current agent harnesses do with large tool outputs that an agent must compute over. Numbers are labeled measured (by the cited authors) or documented.

## LOCA-bench's own strategy comparison

Zeng, Huang and He, *LOCA-bench: Benchmarking Language Agents Under Controllable and Extreme Context Growth*, arXiv 2602.07962 (ICML 2026). Read in full from the arXiv HTML.

The authors implemented each strategy themselves, since frontier vendors do not publish theirs (section 4.1). Measured accuracy at 128K, 75 samples per length, no variance reported (Table 2):

| method | DeepSeek-V3.2-Thinking | Gemini-3-Flash | GPT-5.2-Medium | Claude-4.5-Opus |
|---|---|---|---|---|
| baseline | 10.7 | 21.3 | 38.7 | 34.0 |
| tool-result clearing (drops 50% of past tool calls and outputs at the trigger) | 12.0 | 24.0 | 40.0 | not run |
| thinking-block clearing | 12.0 | 28.0 | 37.3 | not run |
| context compaction (model-written summary replaces history) | 13.3 | 24.0 | 36.0 | not run |
| context awareness (remaining capacity reported after each tool call) | 4.0 | 33.3 | 41.3 | not run |
| memory tool (create, read, update, delete memory files) | 8.0 | 30.7 | 44.0 | not run |
| programmatic tool calling | 24.0 | 30.7 | 49.3 | 40.0 |

- One task is about 1.3 points, so differences of a few points are within noise.
- **Programmatic tool calling** was the only method that helped every model, and it also shortened trajectories (for example DeepSeek 191K to 103K tokens). The model writes code that calls the other tools, the code consumes the intermediate results, and only the code's final output returns to the context (section 4.1, Figure 8: a WooCommerce low-stock workflow with pagination in code).
- Deletion-based methods (clearing, compaction) gained little. Memory and awareness tools helped the frontier models and hurt DeepSeek.
- The Claude Agent SDK scored 26.7 against a 34.0 baseline at 128K (Table 3).
- Per-strategy results exist only at 128K. At 64K the paper reports baselines only (Claude 65.3, GPT-5.2 52.0, DeepSeek 45.3, Gemini 36.0).
- Failure modes it describes: repeated tool calls after truncation (section 3.2), stopping after the first page of results, values recorded differently from what was retrieved, wrong CSV column names (section 3.3).

## Harnesses: large outputs go to files

- **LangChain Deep Agents** (blog, 2026-01-28, documented): a tool result over 20,000 tokens is written to the agent's filesystem and replaced by its path and a 10-line preview. The agent reads or searches the file with its file tools. At 85% of the window, old write and edit arguments are replaced by file pointers, then history is summarized with the full messages kept on disk. No benchmark numbers are given.
- **Strands ContextOffloader, TrueFoundry** (documented): the same pattern, previews in context and full results in files the agent's shell and code tools can open. Both note the tradeoff that a preview can hide what the agent needs.
- **Anthropic, code execution with MCP** (engineering post, documented): agents write code that calls tools, so intermediate results stay in the execution environment. Its token reductions are the vendor's figures and were not checked here.

## What this means for Stratavell

In the study, Stratavell externalized large outputs into its own database. The agent could read them back only through memory tools, page by page, into its context. In the first retrieval pilot, `memory_query` made reading cheaper, but the NHL task needs a computation over all 1,200 schedule rows, which the agent's Python cannot do on data that only its context holds. The agent searched the disk for Stratavell's archive files and wrote rows into files by hand, and 18 of its 75 replies stopped at the output-token cap.

Changes and candidates, in order of the evidence for them:

1. **Export externalized outputs to files the agent can read** (`retrieval.export_dir`). This is the Deep Agents and Strands pattern, and the nearest Stratavell can come to programmatic tool calling without running code itself: the host's code tool reads the file. Implemented. In an unscored pilot (`docs/experiments.md`), the agent read the exported schedule in Python and passed NhlB2bAnalysis in 3 of 3 runs, a state every strategy failed in the study; on three other states it cut memory calls from 134 to 26 but did not change the outcome.
2. **Programmatic access from the host's sandbox.** A host whose sandbox can reach the Stratavell server can call `memory_query` from code through the Python or TypeScript client, so query results land in the code environment rather than the context. This needs no engine change, only host wiring and a line in the tool description; it is untested.
3. **Context awareness.** Stratavell knows the remaining budget at every assembly and could state it in the context. The paper's mixed results (better for two models, much worse for DeepSeek) argue for an option that is off by default, measured per model.
4. **Clearing and compaction** are what Stratavell's masking and summaries already do. The paper's small gains for them agree with the study, where Stratavell's budget control was its clearest positive result, but did not raise success.

Not adopted: per-call rolling clearing (it breaks prompt caching; see the `G-rolling-mask` ablation in `docs/benchmarks.md`).
