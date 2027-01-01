# FT17 decision record | Store lock policy

24 December 2026 · Service commit `587ac20` · Four local HTTP clients

**Keep the original lock in engineering.api:app.** Retain engineering.bypass_api:app as an opt-in experiment for workloads prioritising rapid clarification. Both modes passed every measured check. For the engineering demo, retrieval accounts for seven of ten prompts, and the original policy served that majority more consistently.

## Measurements

Each fresh server processed ten warm-ups followed by 500 measured requests. Each round used the same ten deterministic FT17 cases, with seeded shuffling. A locks the graph for every request. B bypasses the lock for clarification and review. Times are client-side milliseconds.

| Run | Passed | Passed/s | No-search p95 | Search p95 | Overall p95 | Over 100 ms |
|---|---:|---:|---:|---:|---:|---:|
| A1 | 500 | 43.13 | 108.37 | 132.72 | 131.01 | 173 |
| B1 | 500 | 44.77 | 6.94 | 135.85 | 133.84 | 348 |
| B2 | 500 | 44.57 | 7.30 | 136.16 | 134.94 | 347 |
| A2 | 500 | 45.15 | 101.19 | 127.30 | 125.50 | 117 |

The mean of the two run-level p95 values for no-search requests fell from 104.78 to 7.12 ms (93.2%). Retrieval p95 rose from 130.01 to 136.00 ms (4.6%). Overall p95 rose from 128.25 to 134.39 ms (4.8%). These averages describe two individual runs per mode. Computing pooled percentiles requires individual samples.

The counts can be pooled directly. A exceeded 100 ms on 290/1,000 requests and B on 695/1,000. That 40.5 percentage-point difference is a diagnostic. The 100 ms threshold was selected after the first experiment and is not a contractual service objective. Mean run throughput rose 1.2% with B, well within the variation between the two A runs.

## Interpretation

The direction of the latency trade-off repeated across both pairs. The original absolute targets for throughput, correctness and both route p95 values were met by B. The summary does not contain lock wait, which the bypass assigns zero by design on skipped paths. The earlier client benchmark recorded that value. The decision prioritises retrieval and overall latency for this workload.

The closed-loop clients issue the next request as soon as one finishes. Faster clarification may increase demand at the retrieval lock. Queue depth was not measured. Two short runs per policy cannot establish a universal capacity limit. The repeat runner suppresses Uvicorn info logs, so compare A and B within this series. No LLM generation, browser rendering or sustained-load claims are supported.

## Reproduction

From backend, stop any service holding the local Qdrant index and run the following using a fresh output directory.

```bash
poetry run python -m evaluation.repeat_locks --rounds 50 --out /tmp/ft17-abba-replication
```

The runner saves four raw run files and summary.json. This analysis used the submitted summary and terminal output. The separate 80-request smoke test is excluded.
