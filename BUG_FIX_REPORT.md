# Agent Reliability Bug Fix Report

29 November 2026. Branch: `fix/agent-reliability`.

## Verified results

Baseline: 53 passed, 7 xfailed. Verification with `--runxfail`: 60 passed. Final: **78 passed, 0 failed, 0 xfailed, 0 xpassed, 0 errors, 0 skips**, two dependency deprecation warnings. Existing assertions were retained. Eighteen additional regression cases passed.

## Seven defects

### `test_missing_report_not_success`

- Files/functions under `backend/app/`: api/routes/research.py: trigger_research.
- Root cause: Graph return was assumed successful even without a report.
- Fix: Validate six nonempty report sections and failed-state indicators; return sanitized HTTP 502 on failure.
- Result: existing regression passed without xfail; included in final XML.

### `test_invalid_key_not_reported_as_success`

- Files/functions under `backend/app/`: agents/nodes/router_planner.py; agents/shared/llm.py; agents/reporter/reporter.py; agents/nodes/researcher_analyst.py.
- Root cause: Caught provider exceptions were embedded in reports and logs.
- Fix: Use generic failure text and exception type logging; API validation rejects failed routing results. Regression checks a synthetic credential is absent from both response and logs.
- Result: existing regression passed without xfail; included in final XML.

### `test_market_adapter_retains_financial_metrics`

- Files/functions under `backend/app/`: tools/finance/market_data.py: get_company_info.
- Root cause: Normalization omitted the metrics requested downstream.
- Fix: Preserve forward/trailing PE, margins, 52-week range, dividend yield and revenue growth, with missing values remaining None.
- Result: existing regression passed without xfail; included in final XML.

### `test_zero_margin_is_valid`

- Files/functions under `backend/app/`: tools/finance/ratios.py: extract_key_ratios.
- Root cause: Truthy checks conflated zero with missing values.
- Fix: Use explicit None checks for profit/operating margins and ROE; preserve zero and negative values.
- Result: existing regression passed without xfail; included in final XML.

### `test_finance_error_dictionary_is_preserved`

- Files/functions under `backend/app/`: agents/nodes/finance.py: finance_node.
- Root cause: Any truthy provider dictionary was accepted.
- Fix: Reject error dictionaries, missing metrics, nonnumeric/bool/nonfinite values; return the existing explicit financial error state.
- Result: existing regression passed without xfail; included in final XML.

### `test_rag_initialization_failure_fallback`

- Files/functions under `backend/app/`: tools/rag/retriever.py: retrieve_financial_context.
- Root cause: Initialization and retriever creation were outside try/except.
- Fix: Guard initialization, creation and invocation; failures return unavailable context and an empty citation list.
- Result: existing regression passed without xfail; included in final XML.

### `test_us_it_company_keeps_us_ticker`

- Files/functions under `backend/app/`: agents/nodes/finance.py: finance_node.
- Root cause: Sector and query heuristics guessed Indian suffixes.
- Fix: Remove guessing; preserve supplied or router-resolved symbols including .NS, .BO, .L and share-class identifiers.
- Result: existing regression passed without xfail; included in final XML.

## Scope and reproducibility

No AGENTS.md was found. README, historical reports, test logs/XML and tests were inspected. The defect descriptions matched the repository evidence. The README's iterative graph and ten-section description is stale; the active graph uses four nodes and the reporter requires six sections.

Run from the repository root:

```powershell
python -m pytest -c benchmarks/pytest.ini benchmarks -q --tb=short --junitxml=evidence/final_pytest.xml
```

Evidence: `evidence/baseline_pytest.log`, `evidence/fixes_verification.log`, `evidence/final_pytest.log`, `evidence/final_pytest.xml`. Baseline and final used the same existing benchmark-local Starlette overlay. No packages were installed for these fixes. Initial stalled attempts were stopped; the clean baseline was rerun against original production source before restoring fixes. Production changes were verified with xfail disabled before removing markers. The final run additionally verifies the stricter empty-section and redaction regressions.

The complete automated offline benchmark suite was run. Legacy untracked `backend/test_*.py` smoke scripts were left untouched and not collected: they make live calls, some at import time, and some reference obsolete modules. No live provider tests, PDF corpus evaluation, production load test or financial accuracy assessment was performed. The historical November 21 throughput numbers were not rerun and do not describe this revised source.

Ticker normalization now relies on explicit input or the router's exchange-qualified resolution; it does not independently verify exchange listings. Financial schema checks validate shape/types, not financial truth. A partial report with all six sections can still contain unsupported claims. RAG fallback availability does not establish retrieval quality. A fully passing automated suite is not a guarantee of production reliability or financial accuracy.

## Git history

```text
7b7d7da fix: preserve resolved stock exchange identifiers
6672cb0 fix: recover from vectorstore initialization failures
10e3c0b fix: reject malformed and error financial records
72c6fc6 fix: preserve zero and negative financial ratios
129f587 fix: propagate Yahoo valuation and performance metrics
3761058 fix: redact provider authentication errors from research output
69ddbeb fix: reject missing and incomplete research reports
3c7e83a test: preserve existing reliability benchmark baseline
```

## Publication verification

The complete offline suite was rerun before publication: 78 passed, zero failures/errors/skips/xfails/xpasses, two known warnings, 86.10 seconds in the terminal log. XML suite duration: 86.087 seconds. Current final evidence files contain this run; earlier evidence is preserved in Git history. All original test assertions and eighteen additional regression cases were retained.
