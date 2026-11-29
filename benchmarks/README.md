# Reproducible research-agent verification

Run commands from the repository root. Production source is unchanged.

```powershell
python -m pytest -c benchmarks/pytest.ini benchmarks --tb=short -q --junitxml=benchmarks/evidence/pytest.xml
python -m benchmarks.benchmark_research --mode mocked --requests 100
```

The runner uses real FastAPI routes, LangGraph transitions, nodes, and the
yfinance normalization adapter. Only external LLM/search/Yahoo data and the
vectorstore boundary are mocked. Async provider calls each wait 10 ms; this
chosen delay is a workload parameter, not a measured provider latency.
Four searches run concurrently. Synthetic report text is fixed and reused.
Requests are closed-loop workers at concurrency 1, 3, 5, 10, 100 requests per
level. One warmup request is excluded. Imports and model startup are excluded.
There is no Uvicorn, TCP, TLS, real inference, PDF ingestion, or actual vector
search in this load run. Network connections are blocked during offline tests.
The suite never invokes the document-reset route or opens the existing database.

Install backend requirements plus `benchmarks/requirements-test.txt` in an
isolated environment if needed. The supplied machine had FastAPI 0.115.0 and
incompatible Starlette 1.10.0. For this machine only, the tested compatibility
overlay was installed with:

```powershell
python -m pip install --no-deps --target benchmarks/.deps starlette==0.38.6
```

The harness automatically uses that directory if present. It is gitignored;
global packages were not changed. See `evidence/environment.json` for versions.
Backend requirements omit several imported dependencies (LangChain Chroma,
HuggingFace, community loaders, text splitters, and python-multipart); the test
requirements list these explicitly. The existing backend smoke scripts are
not collected: several make live calls on import or use obsolete module paths.

## Live measurements

Start the real backend in its correctly configured environment, then explicitly
opt in. This makes billable provider calls. The command below is an example,
not part of the executed evidence:

```powershell
python -m benchmarks.benchmark_research --mode live --allow-live --base-url http://127.0.0.1:8001 --requests 1 --interval 10
```

Live mode allows only concurrency 1, at most 3 requests, and at least 10 seconds
between requests. It writes `live_benchmark_results.json`, separately from mock
results. One research request can make multiple LLM/search calls and retries;
request limits are not token or monetary limits. The client deadline cannot
guarantee cancellation of provider work on the remote server. Higher concurrency
live runs require the user's approval and a separately reviewed configuration.
Server CPU/RAM is not inferred from a remote benchmark client's resource usage.

## Quality evaluation

`evaluation_dataset.json` contains 20 questions (10 US, 10 India) with curated
ticker labels. These labels need exchange verification before a live accuracy
claim. Only two Apple historical revenue values have primary-source provenance;
other companies deliberately have no fabricated numeric ground truth.

Run `python -m benchmarks.evaluate_reports observations.json` to evaluate saved
observations. See that module's docstring for the input format. Supply actual
router/company observations, reports, normalized financial metrics with period,
currency and unit, and captured source URLs. The public research endpoint exposes
only the final report, so ticker observations must be captured from graph state
or reviewed separately; do not infer an observed ticker from the expected label.
The current evaluator compares exact company names (not aliases).

Citation syntax and membership in captured sources do not establish URL
reachability, source relevance, or support for a financial claim. Those metrics
remain null until independently checked. Numerical comparisons exclude missing
or mismatched period/unit/currency observations and report their denominator.
Retrieval precision/recall requires annotated relevant document IDs; mocked
retrieval tests establish formatting/filter contracts only. Unsupported claims
and hallucination rates need claim-by-claim evidence review and remain unmeasured.
No LLM judge is used.

## Interpreting evidence

Strict expected failures are known application defects, not passing behavior.
Unexpected fixes produce XPASS failures so the defect list must be updated.
Latency quantiles use linear interpolation over all requests, including failed
ones; success requires HTTP success, API status success, six nonempty required
sections, and fewer than 800 words. This is structural completeness only.
Throughput is successful reports divided by the full batch wall time. Resource
sampling is every 10 ms and may miss short peaks. RSS includes imported libraries
and benchmark overhead; it is not incremental application memory. P99 from 100
requests is descriptive and unstable; this is one local run, not a capacity SLA.
