# Financial Deep Research Agent

A Python financial research application that combines Gemini, web search, Yahoo Finance data and uploaded PDF context through a four-node LangGraph workflow. FastAPI serves research and document endpoints; Streamlit provides the user interface.

**Verified offline reliability:** 78 passing tests, no failures or expected failures. These results measure automated behavior with mocked providers, not financial accuracy or production reliability. See the [verification report](BENCHMARK_REPORT.md).

## Problem statement

Company research requires reconciling market data, web reporting and financial documents. This project organizes those inputs into a structured research report, while making missing data and provider failures explicit. Reports remain subject to source review and independent financial verification.

## Key features

- Structured finance-query routing, ticker extraction and search planning.
- Concurrent Tavily searches combined with validated Yahoo Finance metrics.
- Local PDF ingestion, embeddings and ticker-filtered retrieval.
- Six-section Markdown reports with collected source references.
- Report structure validation, provider error handling and RAG fallbacks.
- An offline Pytest suite with API, workflow, calculation and reliability regressions.

## System architecture

The Streamlit client calls FastAPI, which invokes a compiled LangGraph once per research request. Gemini handles routing, analysis and report writing. Python nodes call Tavily, yfinance and the local retrieval layer directly.

Primary sources: [graph](backend/app/graph/workflow.py), [state](backend/app/state/research_state.py), [research route](backend/app/api/routes/research.py).

### LangGraph workflow

```mermaid
flowchart TD
    Request[Research request] --> Router[router_planner]
    Router -->|Finance query| Finance[finance]
    Router -->|Rejected or routing failure| End[END]
    Finance --> Analyst[researcher_analyst]
    Analyst --> Reporter[reporter]
    Reporter --> End
    End --> Validation[API report validation]
    Validation -->|Valid report| Success[HTTP 200 JSON]
    Validation -->|Missing, incomplete or failed| Error[HTTP 502 JSON]
```

There is no iterative research or reflection loop in the active graph. Legacy fields such as `iteration_count` and `reflection_output` remain in the state type but do not create additional transitions. State carries the query, explicit/extracted ticker, financial data, search history, findings and final report; several list fields use additive reducers.

### Agent responsibilities

| Node | Responsibility |
|---|---|
| `router_planner` | Classify finance relevance and sector, extract a ticker, and request four search queries using structured Gemini output. The schema does not enforce a four-query count. |
| `finance` | Prefer the explicit company symbol, otherwise use the extracted ticker; fetch and validate financial metrics. Preserve exchange suffixes rather than guessing them. |
| `researcher_analyst` | Retrieve PDF context, execute searches concurrently, collect references and synthesize findings with Gemini. |
| `reporter` | Generate Markdown from findings and deduplicated source references. |

### Report generation

The reporter requests these six headings:

1. Executive Summary
2. Financial Metrics
3. Competitive Position
4. Key Risks
5. Opportunities & Outlook
6. Sources

The prompt requests 3–5 bullets per section and fewer than 800 words. The API checks for each numbered heading with a nonempty body and rejects final steps ending in `failed`. It does not enforce every prompt instruction, verify claims or validate source reachability.

## RAG pipeline

1. Upload a `.pdf` with a ticker through the document endpoint.
2. `PyMuPDFLoader` extracts text; `RecursiveCharacterTextSplitter` creates 1,500-character chunks with 300-character overlap.
3. Chunks retain page metadata and receive uppercase ticker and source filename metadata.
4. `HuggingFaceEmbeddings` uses `all-MiniLM-L6-v2`; documents are inserted into Chroma in batches of 100.
5. Similarity retrieval defaults to five chunks, filtering by ticker when provided. Returned passages include filename/page references.

The collection is `financial_reports`, persisted under `backend/chroma_db/`. Embeddings and vectorstore instances are initialized lazily. Initial model loading may require a download. Temporary uploads are stored relative to the backend working directory and removed after ingestion.

Initialization, retriever creation and query failures return unavailable context with an empty source list. This fallback does not invent citations. There is no OCR pipeline for scanned documents. See [ingestion](backend/app/tools/rag/pdf_parser.py) and [retrieval](backend/app/tools/rag/retriever.py).

## Financial data collection and validation

[Market data](backend/app/tools/finance/market_data.py) normalizes yfinance company information. The active finance node propagates market capitalization, forward/trailing P/E, profit margin, 52-week high/low, dividend yield and revenue growth.

Records must be dictionaries without an `error` key and contain at least one nonmissing required metric. Present metrics must be finite numeric values; booleans and malformed values are rejected. Missing values remain `None`; valid zero and negative values are preserved. Validation checks representation, not financial correctness or fiscal-period alignment.

Explicit tickers take priority and are uppercased; exchange suffixes are preserved. Separate historical-price, financial-statement, moving-average, year-over-year growth and ratio helpers exist, but are not called by the active research graph.

## LLM orchestration and tool calling

The active client is [GeminiLLMClientRotator](backend/app/agents/shared/llm.py), using `gemini-2.5-flash`, temperature 0.2 and a configured maximum of 8,192 output tokens. A successful full graph normally makes three LLM invocations: structured routing, analysis and reporting. Retries may increase provider calls.

Up to six configured keys are tried sequentially. Quota errors mark a key unavailable temporarily; if all are unavailable, the client waits for the earliest reset. Attempts are bounded by three times the key count. Non-quota errors propagate to the calling node.

Tool execution is explicitly implemented in Python, not an autonomous model-selected tool loop. Tavily searches use `asyncio.gather` and retry handling. The `stream_fast_research` service is not wired to an API endpoint; the active API returns a single JSON response. Streamlit progress labels are elapsed-time estimates, not streamed graph events.

## Technology stack

| Area | Implementation |
|---|---|
| API and schemas | FastAPI, Uvicorn, Pydantic, pydantic-settings |
| Workflow and messages | LangGraph, LangChain Core |
| Active LLM | Gemini via langchain-google-genai |
| External data | Tavily, yfinance |
| PDF retrieval | PyMuPDF, LangChain text splitters, HuggingFace embeddings, Chroma |
| Financial calculations | pandas |
| UI | Streamlit, requests |
| Verification | Pytest, HTTPX, unittest.mock, psutil |

Some listed dependencies and alternative service wrappers are not used by the active graph. In particular, installing `langchain-openai` does not mean this workflow uses OpenAI.

## Repository structure

```text
backend/
  app/
    main.py                 FastAPI application
    api/routes/             Health, research and documents
    agents/nodes/           Router, finance and analyst
    agents/reporter/        Report generation
    agents/shared/          Gemini client and key rotation
    graph/                  Graph definition and node registry
    state/                  Active ResearchState
    tools/finance/          Data adapters and calculations
    tools/rag/              PDF ingestion, embeddings and retrieval
    tools/search/           Tavily adapter
    services/               Alternative/legacy helpers
    core/                   Settings
    models/                 Request/response schemas
  requirements.txt
  .env.example
frontend/app.py             Current Streamlit client
benchmarks/                 Offline suite, evaluation dataset and load runner
  evidence/                 Historical benchmark artifacts
  README.md                 Detailed benchmark methodology
evidence/                   Reliability baseline and final logs/XML
BUG_FIX_REPORT.md            Defects, fixes and commit history
BENCHMARK_REPORT.md          Current reliability results
AGENTS.md                   Repository contributor instructions
```

## Installation

Use an isolated environment. Python 3.12 was used for the saved verification run. From the repository root, in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt -r benchmarks/requirements-test.txt
python -m pip check
```

The test requirements also list runtime imports omitted from the backend manifest: `python-multipart`, `langchain-community`, `langchain-text-splitters`, `langchain-chroma` and `langchain-huggingface`. The local embedding integration also needs its `sentence-transformers` runtime:

```powershell
python -m pip install sentence-transformers
python -m pip check
```

Dependency ranges are not a reproducible lock. A fresh installation was not executed during this documentation update. Resolve conflicts in the isolated environment before starting the application. The saved tests used FastAPI 0.115.0 with a benchmark-local Starlette 0.38.6 overlay, because the shared environment's Starlette version was incompatible. That overlay is used by the test harness, not the live application. See [benchmark setup](benchmarks/README.md) and [recorded package versions](benchmarks/evidence/requirements-lock.txt).

## Environment variable configuration

Create `backend/.env.dev` using [backend/.env.example](backend/.env.example) as a template. Do not overwrite an existing configuration. Replace placeholders locally and remove unused optional key entries; a literal placeholder is still treated as a configured key.

```dotenv
GOOGLE_API_KEY=<your-google-api-key>
TAVILY_API_KEY=<your-tavily-api-key>
# Optional additional keys: GOOGLE_API_KEY_2 through GOOGLE_API_KEY_6
APP_NAME=Financial Deep Research Agent
ENVIRONMENT=development
LOG_LEVEL=info
```

The live application requires at least one Google key and a Tavily key at import/startup. Settings load `.env.dev` relative to the working directory; process environment variables can also supply values. `APP_NAME` changes the API title; `ENVIRONMENT` and `LOG_LEVEL` are settings fields, not a complete deployment or logging configuration. Model name and Chroma location are defined in code rather than environment variables. Never commit real credentials.

## Application startup

Backend terminal, from the repository root with the environment activated:

```powershell
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Frontend terminal, from the repository root with the same environment activated:

```powershell
python -m streamlit run frontend/app.py
```

The current frontend targets `http://127.0.0.1:8001`. API documentation is available at `http://127.0.0.1:8001/docs`; health is at `/health/`. Frontend research requests have a 300-second client timeout; this is not a backend cancellation guarantee.

## API endpoints

| Method | Path | Behavior |
|---|---|---|
| GET | `/` | Welcome message |
| GET | `/health/` | Static health response; does not verify external providers |
| POST | `/api/v1/research/` | Run the graph and validate the report |
| POST | `/api/v1/documents/upload` | Multipart PDF upload with `ticker` and `file` |
| POST | `/api/v1/documents/reset` | Delete/reset the local collection; destructive |

### Research

```powershell
$body = @{ query = 'Analyze Apple financial performance and risks'; company_symbol = 'AAPL' } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8001/api/v1/research/' -ContentType 'application/json' -Body $body
```

`company_symbol` is optional. Queries are stripped, those shorter than five characters return an HTTP 200 error body, and those longer than 500 characters are truncated. Invalid request types or missing required fields return HTTP 422.

Illustrative successful HTTP 200 response (placeholder text, not measured research):

```json
{
  "status": "success",
  "final_report": "## 1. Executive Summary\n- Summary.\n## 2. Financial Metrics\n- Data not available.\n## 3. Competitive Position\n- Analysis.\n## 4. Key Risks\n- Risks.\n## 5. Opportunities & Outlook\n- Outlook.\n## 6. Sources\n- Source references."
}
```

Incomplete or failed reports return HTTP 502:

```json
{"status":"error","error":"Research did not produce a complete report."}
```

An uncaught graph exception instead returns HTTP 502 with `Research provider unavailable.` Non-finance queries terminate at the router but currently also fail API report validation and receive HTTP 502.

### Health and documents

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8001/health/'
# Replace this path with a real PDF; curl.exe is the Windows curl executable.
curl.exe -X POST 'http://127.0.0.1:8001/api/v1/documents/upload' -F 'ticker=AAPL' -F 'file=@C:/path/to/report.pdf'
```

Health returns `{"status":"ok","message":"Service is healthy"}`. Upload success returns `status`, `filename`, uppercase `ticker`, `chunks_processed`, `time_taken` and `message`; counts and timings depend on the file. A non-`.pdf` filename returns HTTP 400 with `{"detail":"Only PDF files are supported."}`. Ingestion failures return HTTP 500. Zero extracted chunks may still produce an upload success response.

Reset takes no body and returns `{"status":"success","message":"Vector DB reset complete"}` on success. It can remove all locally ingested documents; no automatic reset is needed for tests.

## Testing instructions

Run from the repository root:

```powershell
python -m pytest -c benchmarks/pytest.ini benchmarks -q --tb=short
# Optional new XML evidence, preserving the recorded final run:
python -m pytest -c benchmarks/pytest.ini benchmarks -q --junitxml=evidence/local_pytest.xml
```

The suite exercises real routes, graph transitions and nodes while mocking external providers and vectorstore access. It blocks application network connections and does not modify the existing vector database. Legacy `backend/test_*.py` files include live smoke scripts and obsolete imports; do not use unscoped root-level collection as the offline test command.

Optional synthetic-provider load measurement:

```powershell
python -m benchmarks.benchmark_research --mode mocked --requests 100 --output evidence/local_mock_benchmark.json
```

This runs in-process ASGI at 1, 3, 5 and 10 concurrent clients. It does not measure live LLM throughput. Live mode requires explicit opt-in; consult [benchmark instructions](benchmarks/README.md) before using billable providers. High-concurrency live testing requires approval.

## Reliability benchmark results

Recorded after the reliability fixes on 29 November 2026:

| Metric | Before | After |
|---|---:|---:|
| Passing tests | 53 | 78 |
| Expected failures | 7 | 0 |
| Unexpected failures | 0 | 0 |
| Errors | 0 | 0 |
| Additional regression cases | 0 | 18 |

**Offline automated test pass rate: 100% (78/78).** No final skips or unexpected passes were recorded. The latest publication verification log reports **86.10 seconds**; its XML suite duration is **86.087 seconds** (before rounding). The earlier reliability run reported 117.58 seconds; that earlier evidence remains in Git history. These are test-suite durations, not research latency measurements.

Evidence: [baseline log](evidence/baseline_pytest.log), [final log](evidence/final_pytest.log), [final XML](evidence/final_pytest.xml), [current benchmark report](BENCHMARK_REPORT.md), [bug fix report](BUG_FIX_REPORT.md).

The [historical mocked-provider benchmark](benchmarks/BENCHMARK_REPORT.md) predates the fixes. Its throughput and latency are not results for the revised implementation. Live-provider performance, financial accuracy, citation factual validity and real retrieval quality were not measured by the final offline run.

## Reliability improvements

1. Reject missing or structurally incomplete reports instead of reporting false success.
2. Handle provider authentication failures without successful research responses; redact provider error details in the updated LLM/research paths.
3. Propagate previously dropped financial metrics.
4. Preserve zero and negative ratio values while retaining missing values as `None`.
5. Reject error dictionaries and malformed financial metrics.
6. Recover from vectorstore initialization and retrieval failures without invented sources.
7. Preserve resolved exchange suffixes rather than assigning `.NS` from sector heuristics.

Exact regression names, modified functions and commits are documented in [BUG_FIX_REPORT.md](BUG_FIX_REPORT.md).

## Known limitations

- Structural report validation does not verify factual accuracy, citation support or compliance with every prompt instruction. Reports are not guaranteed hallucination-free.
- Analyst failures are represented as findings text and may still reach the reporter; financial and search failures can produce partial-data research.
- Finance uses the explicit ticker when present, while RAG currently uses the router-extracted ticker. These can differ; `NONE` can also become a retrieval filter.
- Synchronous yfinance/RAG calls run inside async nodes. Real concurrency and provider deadlines need further evaluation.
- The API has no application authentication and uses permissive CORS. Upload paths, error disclosure in other adapters/routes and reset semantics need review before untrusted deployment. Credential-redaction tests do not constitute a repository-wide security audit.
- Two warnings remain in the saved run: Starlette imports deprecated `multipart` instead of `python_multipart`; `PyMuPDFLoader` is imported from the deprecated `langchain-community` package.
- Runtime dependency manifests are incomplete and not fully pinned. Local model downloads and provider availability affect startup and operation.
- A 100% offline test pass rate does not guarantee production reliability or financial accuracy.

## Future improvements

- Align explicit, resolved and retrieval tickers with independently verified exchange identifiers.
- Introduce typed partial/failure outcomes and a distinct non-finance rejection response.
- Consolidate and lock runtime dependencies; migrate deprecated imports.
- Move blocking I/O off the event loop and add bounded provider deadlines/cancellation.
- Harden upload handling, authentication, error disclosure and database-reset behavior.
- Evaluate live reports against dated financial references and an annotated retrieval corpus.
- Add budget-controlled live performance measurements and claim-level source verification.
