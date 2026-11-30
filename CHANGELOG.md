# Changelog

All notable changes are listed here. The project follows [Semantic Versioning](https://semver.org/). Until 1.0, minor releases may change the Go API, the HTTP API, the MCP tool set or the database schema; every such change is listed here with migration steps.

## Unreleased

### Fixed

- **A search without matches returns an empty list.** The HTTP API sent `"hits": null`, so a client that looped over the hits failed. It now sends `"hits": []`. A search made right after an append can still find nothing on a busy machine, because it waits at most 250 ms for background indexing; this is how the TypeScript example failed once in CI.

## v0.2.1, 2026-11-30

A patch release with one fix. Nothing else changes from v0.2.0.

### Fixed

- **Search finds words outside ASCII.** Query terms were cut out with an ASCII-only pattern, while the index stores words in any script.
  - A search in Arabic, Cyrillic, Greek, Han, Devanagari, Hangul or kana found nothing.
  - An accented Latin word was split at the accent, so "château" became "ch" and "teau".
  - Query terms now keep Unicode letters, numbers and combining marks, the characters the index already treats as parts of words. The table of common words used to prune queries counts these words too.
  - The index and the database schema are unchanged, so existing databases need no migration.
  - Reported, with a reproduction and the same fix, by Massimiliano Brighindi.

## v0.2.0, 2026-11-30

Changes from the two LOCA-bench agent tests (`docs/agent-test.md`, `docs/agent-test-v2.md`). In the first, Stratavell's agent spent 291 of its 325 memory calls reading archived outputs page by page, and 17 of its artifact lookups failed. In the second, early compaction removed the list an agent was working through. The MCP tool set and several defaults change, so this is a minor release. Behavior changes are listed with the setting that restores the old behavior where there is one. The database schema is unchanged.

### Retrieval

- **Retrieval results stay visible.** In the test, 247 of the 351 memory-tool results were over the 6,000-token observation limit, so Stratavell replaced the page the agent had just asked for with a short preview.
  - Results of memory tools are no longer externalized.
  - `memory_get_event` pages are sized in tokens (`max_result_tokens`, 6,000), not bytes. The old 18,000-byte page of dense JSON came to about 7,700 tokens.
  - A page ends at a line break when one is near the end.
- **`memory_get_event` takes `max_tokens`,** up to 4 times `max_result_tokens`, limited by the room left under the aggressive threshold. The reply says when the limit applied.
- **New tool `memory_query`** selects records from one archived output instead of paging through it:
  - JSON: it finds the largest list of records, or the one named by `path`. A list of rows with a header row, as spreadsheet APIs return it, becomes records keyed by the header. JSON inside a Python-style wrapper such as `result='...'` is read too.
  - CSV, TSV and Markdown tables
  - plain text, by line, with `grep` and `context`
  - `where` with `value`, `~part`, `>n`, `>=n`, `<n`, `<=n` or `!=v` on dotted field names; `fields`; `sort` (`-field` for descending); `offset` and `limit`.
  - It returns as many records as fit in `max_result_tokens`, and `max_tokens` asks for more, as for `memory_get_event`. Rows of a table, and any query with `fields`, come back as CSV under one header line; other records as compact JSON, one per line.
  - With only an id, it lists the fields and the first records.
- **Export to files.** With `retrieval.export_dir` set (for example per session, in the session's policy), each externalized output is also written to that directory, and its preview names the file. An agent with a code or file tool can then process the whole output itself. In a LOCA pilot on a 1,200-row schedule, the agent searched the disk for Stratavell's archive files, wrote schedule rows into a file by hand, and 18 of its 75 replies stopped at the output-token cap. JSON inside a Python-style wrapper is written as plain JSON. Deleting the session or purging the events removes the files. The Python client's `session()` takes a `policy`.
  - In an unscored pilot with the export on, the agent passed that NHL task in 3 of 3 runs, which every strategy failed in the study. On three other states, memory calls fell sharply but the outcome did not change (`docs/experiments.md`).
- **Structure hints.** Previews and masked notes of large structured outputs state their shape, for example "JSON, 120 records; fields: id, name, sku, ...", and point to `memory_query`.
- **Hash prefixes resolve.** Event pages and notes show `sha256` and 12 hex characters, but `memory_get_artifact` matched only full blob hashes, and the hash in an event header was never a blob hash. Every such lookup in the test failed.
  - `memory_get_artifact`, `memory_get_event` and `memory_query` now accept a full hash or a prefix of at least 8 hex characters, with or without `sha256:`.
  - A prefix is matched only against outputs the caller can see. When it matches outputs with different content, the reply asks for a longer prefix.
- **New option to show new outputs once in full.** With `masking.fresh_full_fraction` above 0, an oversized output the model has not answered yet goes into the next context in full, if the new outputs together fit in that share of the capacity and the context stays under the aggressive threshold. After the model's next message it is previewed.
  - It is off by default. Turning a full message into a preview on the next turn breaks the prompt cache: at 0.20, G's cost in the 64k suite rose by about 18% on seeds 1 and 2, with the same probe results. Keeping such outputs in full until the next mask epoch cost 25 to 33% more.
  - It is meant for real agents, where seeing an output once may save retrieval calls. That has not been measured yet.
- **Repeated requests.**
  - The repeat check compares parsed arguments, so `{"id": x}` and `{"id": x, "offset": 0}` count as the same request.
  - A repeat is refused only while the earlier result is still in the context in full. Before, it was refused for six turns even after masking had removed the result, which told the agent it still had data it no longer saw.
  - Asking `memory_get_event` for an output that the last context included in full returns a short notice instead of a second copy.
- **Numbers sent as strings are accepted.** `"limit": "1200"` failed with a JSON type error, as did `offset`, `length` and `max_tokens`. `fields` may also be a comma-separated string.

### Reasoning models over OpenAI-compatible APIs

- **Reasoning can be sent back.** The OpenAI adapter dropped the reasoning of OpenAI-compatible reasoning models, so after every turn the model saw its earlier tool calls without the reasoning behind them. LOCA-bench's own strategies send it back, so in both LOCA-bench studies Stratavell's runs also differed from the others in this.
  - `openai.Parse` keeps `reasoning_content` or `reasoning` as a thinking part with provider `openai`.
  - `assemble` takes `reasoning_field` (`reasoning_content` or `reasoning`) with `format: "openai"`; `openai.Options.Reasoning` in Go. Without it, nothing changes.
  - Kept reasoning follows the rule for Anthropic thinking: unchanged assistant messages since the last compaction.

### Compaction thresholds and summaries

- **Background summaries start later.** The default thresholds are now soft 0.75, aggressive 0.85, emergency 0.92 and target 0.55, up from 0.55, 0.70, 0.85 and 0.40. In the LOCA-bench agent test v2 (`docs/agent-test-v2.md`), Stratavell summarized at about 60% of the budget the list an agent was working through, and the agent then acted on the wrong items, on two of the states trim passed.
  - In the deterministic suites, Stratavell's simulated cost fell by 14.2% at 64k and 9.1% at 200k, with the same recall. More input tokens are sent, and more of them are cache hits (`docs/benchmarks.md`).
  - Strategies that summarize without masking (E and F in the benchmarks) cost up to 5.6% more at 64k.
  - In an unscored LOCA-bench pilot of 9 runs, requests stayed under the budget and there were far fewer summaries, but success was not clearly different from the old thresholds (`docs/experiments.md`).
  - To restore the old behavior, set all four in `thresholds`: `{"soft": 0.55, "aggressive": 0.70, "emergency": 0.85, "target": 0.40}`. Sessions created before the upgrade keep the policy stored with them.
- **Partial threshold settings stay valid.** A config that sets some thresholds but not others could break the required order under the new defaults, for example `soft: 0.5` with the default `target: 0.55`. Unset thresholds are now moved only as far as needed to keep the order, and an unset `target` follows a changed `soft` at the default gap of 0.20. A config that sets all four is used as written.
- **Summaries keep work lists.** The summary prompt (`stratavell-summary-v2`) keeps every entry of a list the agent built or is working through, and marks which entries are done. In v2, a summary replaced 32 conference names and deadlines with "32 unique conferences".
- **Summarizer latency is timed around the call only.** Background jobs also counted the database write that marks a job as running. On a slow disk that inflated `summarize_ms` and the latency the early-start prediction uses, so summaries could start earlier than needed. Found when that write took over a second on a Windows CI runner.
- **Data race fixed.** After queueing a leaf summary job, the agent copied the job while a worker could already be updating its retry time. The copy is now taken before the job is queued. Found by the race detector in CI.
- **The benchmark tool takes threshold sweeps:** `-strategies G-th:0.75/0.85/0.92/0.55` runs G with those thresholds.

### Background summaries

- **Agents that never assemble are not summarized.** A host that keeps its own context and only archives into Stratavell never shows a summary to its model, yet in the test such runs made 136 summary requests. They are now skipped. `compaction.passive_summaries: true` restores them.
- **Closing a session cancels its jobs.** `POST /v1/sessions/{sid}/close`, `Engine.CloseSession`, `Session.close()` in Python and `closeSession()` in TypeScript cancel the session's queued and running summary jobs, record them as `cancelled` and unload the session. Its data stays, and the next request reopens it. `DeleteSession` cancels the session's jobs first, too.
- **Summary requests are tagged.** The OpenAI, Anthropic and Ollama adapters send `X-Stratavell-Job` and `X-Stratavell-Attempt` with each summary request. `SummarizeInput` carries `JobID` and `Attempt`, and `engine.JobTagFrom(ctx)` reads them in a custom summarizer.
- **Summary use is counted.** `memory_stats` and `Agent.Stats` report how many summaries were shown in an assembled context, expanded, or returned by search since the agent was loaded.

### Tool definitions

- **`include_memory_tools` sends six core tools:** `memory_search`, `memory_query`, `memory_get_event`, `memory_get_artifact`, `memory_expand` and `memory_update_task`.
  - `memory_get_task_state`, `memory_get_summary_lineage` and `memory_stats` are still answered and listed over MCP. `all_memory_tools` (`AssembleRequest.AllMemoryTools`) sends them too.
  - No agent in the LOCA test called them, and the task state is already in the context.
- **Shorter descriptions and schemas.** Arguments that the schemas no longer list, such as search's `roles` and `seq_from`, are still accepted.
- **Measured with the engine's estimator,** the memory tools and the engine notice take 1,167 tokens per request by default, down from 1,335, including the new tool. With all tools, 1,339.

## v0.1.3, 2026-11-28

Security patch release. No API, MCP tool set, database schema or configuration changes.

### Security

- **`memory_get_summary_lineage` checked access only for event ids.** v0.1.2 and earlier are affected, through the Go SDK, HTTP, the Unix socket and MCP.
  - Given a summary id from another session, or from a sibling agent in the same session, it returned that summary's structure: kind, level, sequence range, number of source events, and the ids of related summaries.
  - It returned no summary text and no event content.
  - It now gives the same "not found" reply as for a summary that does not exist. Its child and covering-summary lists leave out summaries the agent cannot see.
  - Found by a cross-session probe during the LOCA-bench agent test.
- **`memory_expand` refused such a summary with a different message** than a summary that does not exist, so the reply showed that the id exists. Both now get the same reply. It also leaves out child summaries and events the agent cannot see.
- Regression tests cover the engine, the HTTP API and the MCP server.

### Benchmark

- **Fixed standing-rule visibility keys.** The three standing rules were detected by short keys (`vendor/`, `package store`, `go vet`) that also match ordinary session text: the vendor file listing, the first line of Go files in package `store`, and the `go vet ./...` command.
  - A strategy that had lost a rule could therefore still be counted as showing it, and the reader test then skipped retrieval.
  - Each rule is now detected by its own sentence. The graded answers are unchanged.
  - The deterministic suites were rerun. Only rule-visibility fields changed: standing-rule retention, and probe visibility, grounding and recoverability for those rules. Every token, cache and cost field is identical.
  - `bench/testdata/smoke-golden.json` was regenerated for this change.
- **Reader test options.** `-reader-only strategy@turn:fact,...` asks only the listed questions. `-reader-dry-run` runs the reader test with no model and records what each question would see.
- **Reader evidence corrected.** The reader tables show evidence as recorded and with the corrected keys. The only reader question whose input the key fix changes (F at turn 151, the public-API rule) was asked again under protocol v4.2.
- The reader's strict grade is now labeled "strict correct" instead of "grounded answer": it checks for the expected value and no hedging, not cited evidence.

## v0.1.2, 2026-11-26

Packaging release. The engine is unchanged from v0.1.1.

- Docker image `ghcr.io/tobiaslogic/stratavell`, for linux/amd64 and linux/arm64. It is static, runs as a non-root user and is about 25 MB. Its default command is the MCP server over stdio, with the archive in the `/data` volume.
- MCP Registry entry `io.github.TobiasLogic/stratavell` (`server.json`), published from GitHub Actions with OIDC.
- Python client `stratavell` (`clients/python`), standard library only, for Python 3.9 or newer, over TCP or a Unix socket.
- TypeScript client `stratavell` (`clients/typescript`), with no runtime dependencies and with type definitions. It uses the global `fetch` and works in Node 18 or newer, Deno, Bun or browsers. It no longer assumes `process` exists.
- The Python and TypeScript examples use these clients instead of their own copies.
- CI checks that the Go, Python, npm and `server.json` versions agree. It builds and smoke-tests both packages against a live server, builds the image and runs an MCP handshake inside it.
- `docs/releasing.md` describes the release and the one-time registry setup.

## v0.1.1, 2026-11-26

Patch release: search latency. No API, database schema or configuration changes.

### Search

- Fixed term pruning. Before, a query with one or two rare words was refilled with the rarest remaining words even when those appeared in most chunks, so full-text search scored up to 75% of the corpus.
- Two-letter words such as `go` are now counted as common words when they are.
- A query that is a single file path uses the exact path index and skips full-text search when that index has hits.
- The stale-read check runs as one `EXISTS` query per search instead of one or two queries per candidate.
- `Engine.Vacuum`, and so `stratavell vacuum`, merges FTS5 index segments first, so it takes slightly longer.
- Measured on one generated 1,200-turn session with eight queries, with v0.1.0 and v0.1.1 on the same machine in the same session:
  - p95 at 13.2k chunks: 35.8 ms to 6.5 ms, an 81.8% reduction (v0.1.0's documentation reported 33.7 ms from an earlier run)
  - p95 at 3.4k chunks: 10.6 ms to 3.1 ms
  - p95 at 13.2k chunks on a freshly reopened database (new engine and connections): 76.5 ms to 14.6 ms
- Still pure Go, with no new dependencies.

### Behavior change: common-term fallback

- **Before:** when a query's rare words matched nothing, the full-text fallback still searched its common words. `value_42 compute` returned chunks that merely contained "value" or "compute".
- **Now:** words in more than 20% of chunks are dropped whenever a rarer word is present, so a query whose rare words match nothing returns no full-text hits.
- **Unchanged:** a query made only of common words still searches its one or two rarest words. Exact path, symbol and id lookups are unaffected.

### Verification

- Seed 1 of the 64k main, component-matched and ablation suites (26 strategy runs) is identical to the published results in every deterministic field, and `TestDeterministicSmoke` is unchanged.
- New regression tests fail on v0.1.0 and pass on v0.1.1.

## v0.1.0 (Research Preview), 2026-11-26

First public release. The project was developed under the working name palimpsest and renamed to Stratavell for this release.

### Engine

- Append-only SQLite journal (WAL, fsync on every commit) with a SHA-256 per event and content-addressed blob storage.
- The context sent to the model is rebuilt each turn as a view of the journal. Every committed event stays exactly retrievable.
- Zero-model reductions:
  - oversized tool outputs are externalized at ingestion as previews with a log digest
  - duplicate outputs and unchanged re-reads become references
  - old observations are masked in batches (epochs)
- Background progressive compaction into a summary DAG whose leaves point at exact event ranges. Summaries are validated before use, with a pointer node as the fallback. Publication uses a generation compare-and-swap between requests.
- Standing user instructions are pinned verbatim. Provenance-aware task state is versioned with supersession.
- Cache-aware assembly: a stable prefix, a task-state snapshot plus a per-turn delta, and breakpoints placed for Anthropic prompt caching.
- Hybrid retrieval: FTS5 BM25 plus symbol, path and exact-id lookup, fused with reciprocal rank fusion. Retrieval outputs carry event ids, file paths and a data-not-instructions label.
- Deterministic emergency ladder that fits a request without any model call, or fails with `ErrProtectedOverflow` instead of dropping protected instructions.
- Multi-agent sessions: spawn, handoff, completion and grants, with per-agent isolation and a fair scheduler.

### Interfaces

- Go SDK (`engine`, `msg`, `summarize`), HTTP API v1 over TCP and Unix sockets (`docs/openapi.yaml`), MCP server over stdio (full and passive modes) and the `stratavell` CLI.
- Adapters for the Anthropic Messages API, OpenAI-compatible chat APIs and the Ollama native API.
- Examples in Go, Python, TypeScript and Rust.

### Safety and operations

- Without a bearer token the HTTP server answers only requests addressed to a loopback host, and refuses cross-origin browser requests. This protects against DNS rebinding and cross-site requests. A token is required to listen on a non-loopback address.
- The Unix socket is created with mode 0600. An existing path is replaced only if it is a stale socket: a regular file, or a socket another process is listening on, is never removed.
- Read-only CLI commands (`stats`, `inspect`, `search`, `show`, `verify`, `vacuum`, `delete-session`) refuse to create a missing database, session or agent.
- `stratavell verify` checks event hashes, summary lineage and SQLite and FTS5 integrity.
- The minimum Go version is 1.26.11. Earlier 1.26 releases have standard-library vulnerabilities (`net/http`, `crypto/x509`, `crypto/tls`) that the HTTP server can reach, according to `govulncheck`.

### Migrating from palimpsest

- The module path is now `github.com/TobiasLogic/stratavell`. Replace `github.com/TobiasLogic/palimpsest` in imports.
- The CLI is now `stratavell`, and the benchmark tool is `stratavell-bench` (formerly `palbench`).
- Environment variables are now `STRATAVELL_*`. The old `PALIMPSEST_*` names are still read, print a deprecation warning, and will be removed in a later release.
- The default database file is now `stratavell.db`. If only `palimpsest.db` exists in the working directory, it is used with a warning. `stratavell migrate` copies it to the new name, verifies the copy and leaves the original untouched. See `docs/operations.md`.
- MCP hosts should change the configured command from `palimpsest mcp` to `stratavell mcp`. The server now reports itself as `stratavell`.
- The database schema is unchanged. Databases created by palimpsest builds open without conversion.

### Benchmarks

- Results in `bench/results/2026-11-26/` were produced by build 314ff5d, before the rename, and are kept unchanged.
- A seed-1 rerun of the main, component-matched and ablation suites on the release build reproduced every deterministic field exactly. Only timing fields differ. See `docs/benchmarks.md`.
- `TestDeterministicSmoke` pins a short deterministic run in `bench/testdata/smoke-golden.json`, so behavior changes show up in CI.
- Known limits: the workloads are generated with fixed trajectories, the baselines are reconstructions, cache costs are simulated, and real autonomous coding-task success has not been evaluated. See `docs/limitations.md`.
