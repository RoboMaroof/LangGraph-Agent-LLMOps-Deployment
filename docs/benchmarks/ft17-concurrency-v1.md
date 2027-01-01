# FT17 | Concurrency and lock contention

24 December 2026 · Local HTTP benchmark · Last reported repository commit `2e1f759`

**All 1,500 measured requests passed.** Moving from one to four clients reduced successful throughput by 11.4% and raised client p95 by a factor of 3.85. Requests that only needed clarification or review spent most of their time waiting behind other work.

## Results

| Clients | Passed | Duration (s) | Passed/s | Client p50 (ms) | p95 (ms) | p99 (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 500/500 | 10.47 | 47.74 | 24.87 | 34.41 | 37.17 |
| 2 | 500/500 | 11.50 | 43.48 | 40.25 | 69.77 | 75.48 |
| 4 | 500/500 | 11.83 | 42.28 | 98.01 | 132.33 | 139.60 |

### Where the extra time went

Means in milliseconds use paired measurements on each request. Other time includes HTTP transport, framework work and scheduling outside the measured lock and graph durations.

| Clients | Client | Lock wait | Graph | Other | Lock share of client time |
|---:|---:|---:|---:|---:|---:|
| 1 | 20.78 | 0.002 | 16.95 | 3.83 | <0.1% |
| 2 | 45.74 | 16.21 | 21.43 | 8.10 | 35.4% |
| 4 | 94.08 | 60.85 | 23.38 | 9.85 | 64.7% |

Of the 73.30 ms increase in mean client time from one to four clients, 60.85 ms (83.0%) came from increased measured lock wait. Graph execution also slowed. Among 350 requests with retrieval per configuration, median embedding duration rose from 17.49 to 27.67 ms. CPU usage, clock speed and temperature were not sampled, so the cause of that change remains open.

### Requests grouped by whether the graph accessed the store

| Clients | No search p95 | No search mean lock wait | Search p95 | Search mean lock wait |
|---:|---:|---:|---:|---:|
| 1 | 5.86 | 0.002 | 35.30 | 0.002 |
| 2 | 37.33 | 17.69 | 71.41 | 15.58 |
| 4 | 107.44 | 68.07 | 134.58 | 57.75 |

All values are milliseconds. Each level includes 150 clarification or review requests and 350 requests using retrieval. At four clients, the former averaged 80.24 ms overall, including 68.07 ms waiting and just 1.79 ms in the graph. The current API locks the whole graph before it determines whether the request needs the shared store.

## Decision and follow-up

Evaluate an opt-in path that lets clarification and review run without acquiring the store lock. Preserve exclusive access for retrieval. The primary measure is four-client p95 for requests without search. Check retrieval p95, throughput and regressions at every level. With a closed-loop workload, faster clarifications could increase pressure on searches.

Repeat baseline and candidate in alternating order under the same power conditions before adopting the change. Monitor CPU utilisation and thread counts if embedding latency remains elevated. Avoid inferring a capacity limit from a single short run per level.

## Method and verification

One local Uvicorn process, FastAPI, LangGraph, CPU BGE and embedded Qdrant. Ubuntu laptop with i7-11800H and 16 GB RAM. The deterministic FT17 endpoint uses six fictional requirements. The benchmark excludes browser rendering and LLM generation.

A shared HTTPX client and thread pool sent the same seeded sequence at each level. Each worker started another request when its previous request completed. Client latency measures individual HTTP calls and excludes time waiting in the benchmark executor. Throughput covers the whole measured batch. Each level used ten warm-ups followed by 50 rounds of ten distinct regression cases. Warm-ups and the separate smoke run were excluded from reported performance.

The uploaded JSON contained 1,530 unique trace IDs including warm-ups. All records showed HTTP 200 and no check failures. Recomputed nearest-rank percentiles and passed requests per second matched the summaries. Repeated prompts establish regression consistency on this workload. Broader accuracy and sustained concurrent capacity remain untested.

To reproduce with the original traced service running on port 8000, execute from backend using a fresh destination.

```bash
poetry run python -m evaluation.ft17_concurrency --rounds 50 --out /tmp/ft17-concurrency-repeat.json
```
