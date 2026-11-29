# Reliability Verification Benchmark

29 November 2026; branch `fix/agent-reliability`.

| Metric | Before | After |
|---|---:|---:|
| Passing tests | 53 | 78 |
| Expected failures | 7 | 0 |
| Unexpected failures/errors | 0 | 0 |
| Unexpected passes | 0 | 0 |
| Skips excluding baseline xfails | 0 | 0 |

All seven original assertions now pass. Eighteen additional regression cases cover failure response status, report contents, credential redaction, financial value semantics, schema validation, RAG fallback and exchange symbol preservation. Latest publication verification duration: 86.10 seconds (XML: 86.087 seconds); two dependency deprecation warnings remain.

See [BUG_FIX_REPORT.md](BUG_FIX_REPORT.md) for root causes, modified functions, commit history, reproduction commands and limitations. Raw evidence is in `evidence/`.

Performance and live financial accuracy were not remeasured. The historical mocked-provider benchmark remains in `benchmarks/BENCHMARK_REPORT.md`; its timings apply only to the original source. Automated test success does not guarantee production reliability or financial accuracy.
