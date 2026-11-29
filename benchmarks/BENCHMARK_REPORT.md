> Historical benchmark (21 November 2026). The seven defects below were subsequently fixed; see [current verification](../BENCHMARK_REPORT.md) and [fix report](../BUG_FIX_REPORT.md). Performance was not remeasured for the revised source.

# Financial Research Agent Benchmark Report

Evidence timestamp: 2026-11-20T19:39:08.717893+00:00. User-facing date: 21 November 2026 (Asia/Calcutta).

## Scope and outcome

Production application logic was not modified. Automated result: **53 passed,
0 failed, 0 errors, 7 known-defect expected failures**;
0 other skips. Expected failures are unresolved defects, not passes.
See `evidence/pytest.log` and `evidence/pytest.xml` for exact assertions and traces.
This report covers offline contract/reliability testing and a synthetic-provider
load run. No live Gemini, Tavily or Yahoo request was executed. No production
financial accuracy, real citation validity, or live throughput claim is justified.

## Source-verified architecture

- `backend/app/main.py` registers `/health/`, `/api/v1/research/`,
  `/api/v1/documents/upload`, `/api/v1/documents/reset`, and `/`.
- Research POST accepts `query: str` and optional `company_symbol`. It strips
  queries, rejects fewer than five characters with an HTTP 200 error body, and
  truncates to 500 characters. Pydantic rejects malformed request types with 422.
- The compiled graph is router/planner -> finance -> researcher/analyst ->
  reporter -> END. Rejected routing ends immediately. There is no reflection
  loop in the active graph, despite older README and test descriptions.
- Gemini 2.5 Flash supplies structured routing plus analyst and reporter text.
  Up to six keys rotate on 429; attempts are bounded by three times key count.
  Tavily searches run concurrently; yfinance and RAG calls are synchronous inside
  async nodes and may block the event loop with real providers.
- The Yahoo adapter returns normalized company data. Separate SMA, growth and
  ratio helpers exist but are not invoked by the active research graph.
- RAG uses PyMuPDFLoader, chunks of 1500 characters with 300 overlap,
  all-MiniLM-L6-v2 through HuggingFaceEmbeddings, Chroma persistence, and ticker
  metadata filters. The analyst retrieves local context and propagates sources.
  Real embeddings, PDF ingestion and retrieval relevance were not benchmarked.
- Reporter prompts require six sections and fewer than 800 words. Completion
  is currently inferred by the API from graph return, without report validation.
  Our benchmark independently requires six nonempty sections and API success.
- The API returns one JSON object. `stream_fast_research` is an unused NDJSON
  helper; only helper cancellation/error behavior is tested. HTTP streaming
  interruption and time-to-first-token do not apply to the active endpoint.
- `frontend/app.py` is the current Streamlit client; `backend/frontend.py` and
  alternative service wrappers coexist. Existing smoke scripts include obsolete
  imports and live calls at module import, so they were inspected but excluded.

## Requested metric table

The numeric performance row values below refer to the **10-client mocked-provider
run**, not real LLM latency. Other concurrency levels are shown separately.

| Metric | Measured result |
|---|---|
| Average report generation time | 0.0696 s, synthetic providers |
| p95 latency | 0.0983 s, synthetic providers |
| Completed reports/minute | 7903.12, fixed synthetic reports |
| Concurrent requests tested | 1, 3, 5, 10; in-process ASGI |
| Successful completion rate | 400/400 (100.0%), structural check only |
| Financial accuracy | Untested for generated real reports; sourced YoY arithmetic unit check executed |
| Citation validity | Live reachability/factual support untested; fixture URL propagation tested |
| Report completeness | 400/400 structurally complete synthetic reports; live quality untested |
| Peak memory usage | 571.01 MiB sampled process RSS at concurrency 10 |

## Performance by concurrency

| Clients | Requests | Mean s | Median s | p95 s | p99 s | Completed/min | Success | Sampled RSS MiB | CPU % of one core |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 100 | 0.0499 | 0.0478 | 0.0678 | 0.0793 | 1201.95 | 100.0% | 579.91 | 29.1% |
| 3 | 100 | 0.0517 | 0.0492 | 0.0827 | 0.0853 | 3424.47 | 100.0% | 573.36 | 48.2% |
| 5 | 100 | 0.0563 | 0.0584 | 0.0795 | 0.0921 | 5299.29 | 100.0% | 568.06 | 73.1% |
| 10 | 100 | 0.0696 | 0.0691 | 0.0983 | 0.1096 | 7903.12 | 100.0% | 571.01 | 88.5% |

Each async provider call waits 0.01 seconds;
this is an artificial fixture delay. There is one excluded warmup, 100 requests
per level, and a closed-loop workload. Latency includes failed requests; quantiles
use linear interpolation. Throughput includes full batch wall time. CPU/RSS cover
both the application and harness in one process; RSS is sampled every 10 ms and
includes dependency imports. No separate server, real provider wait, startup,
model loading, or persistence I/O is represented. The 100-request p99 estimates
are descriptive, with no confidence intervals or capacity/SLA claim.

## Financial and quality evaluation

The dataset includes 20 research questions: 10 US and 10 Indian companies.
Ticker labels are curated expectations, not measured identification results.
Tests verify router ticker propagation and explicit ticker priority, not LLM
entity-recognition accuracy. Company aliases are not normalized by the evaluator.

Historical Apple revenue inputs (USD million) are 391,035 for FY2024 and 383,285
for FY2023, producing 2.02% rounded growth in the actual calculation helper.
Source: [Apple consolidated FY2024 financial statements](https://www.apple.com/newsroom/pdfs/fy2024-q4/FY24_Q4_Consolidated_Financial_Statements.pdf),
published 31 October 2024, Total net sales / twelve months ended columns.
This checks arithmetic using sourced inputs; it does not measure the agent's
ability to retrieve or report those values. No other company financial values
were invented. Synthetic SMA, margin, and growth fixtures are explicitly test data.

`evaluate_reports.py` can score saved observations with aligned units, currency,
metric and fiscal period. Missing references remain unscored. Citation syntax,
captured-source membership and section presence are deterministic checks only.
Source relevance, claim support, hallucination rate, real retrieval precision/
recall, citation reachability, and live company/ticker accuracy are untested.
No LLM judge was used. Do not report the mock fixture's perfect propagation as
real citation or financial accuracy.

## Verified defects and improvement opportunities

The strict expected-failure assertions document:

1. The API reports success for a graph result without a report.
2. Router authentication failures become success responses containing error text.
3. `market_data.get_company_info` drops PE/margin fields required by finance.
4. A zero profit margin becomes `None` in the ratio helper.
5. Truthy financial error dictionaries are mistaken for valid records.
6. Vectorstore initialization failures escape the retrieval fallback.
7. The sector heuristic can append `.NS` to a US IT company's ticker.

Prioritize typed success/error graph outcomes, adapter schema alignment,
exchange-aware ticker resolution, and moving blocking provider calls off the
event loop. Also inspect reporter errors (currently returned as text), missing
provider deadlines, and shared search-history mutation with additive reducers.
These latter opportunities come from source inspection, not new measured SLAs.

## Execution and reproducibility

See `README.md` for exact commands, safe live opt-in, evaluation input format,
and scope. `benchmark_results.json` includes every request, software versions,
system metadata, measurement definitions, and source SHA-256 hashes.
`evidence/requirements-lock.txt` captures the installed package versions.
`evidence/dependency-install*.log` records the local compatibility installation.
The initial environment had FastAPI 0.115.0 paired with incompatible Starlette
1.10.0. Starlette 0.38.6 was installed under gitignored `benchmarks/.deps`, leaving
global packages unchanged. A first network guard also blocked Windows asyncio
socketpair creation; it was narrowed to allow only that internal call path.
The preserved initial failure log is diagnostic evidence, not the final result.

Live benchmarks were not run to avoid unbudgeted provider usage. High-concurrency
live tests require explicit approval. The existing vector database and uploaded
documents were not changed. Persistent vector search quality remains untested
because no annotated real corpus was supplied and the offline suite mocks its
boundary. HTTP stream interruption is not supported by the current API.

## Verified ATS-friendly resume bullet

Built and tested a LangGraph/FastAPI financial research agent with 53 passing automated checks; benchmarked 400 requests at up to 10 concurrent clients using mocked providers, achieving 100% structural report completion and 0.098-second p95 latency at concurrency 10.

Retain “using mocked providers” whenever quoting these numbers. A shorter and
less workload-dependent version is: “Built a LangGraph/FastAPI financial research
agent and automated 53 passing API, workflow, financial-calculation and
reliability checks; load-tested 400 mocked-provider requests at up to 10 concurrent
clients and documented 7 application defects.”
