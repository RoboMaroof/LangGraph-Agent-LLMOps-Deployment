# FT17 | Local engineering assistant performance

24 December 2026 · Serial HTTP baseline v1 · Service revision `0a235b4`

**All 500 measured requests passed their regression checks.** The local client received 95% of responses within 34.57 ms. For the 350 requests that searched the specifications, the corresponding figure was 35.06 ms. The baseline supports comparing future changes on this laptop under a fixed workload.

## Scope and protocol

- Ubuntu 20.04.5, Intel Core i7-11800H, 16 GB RAM, Python 3.10.17. Local FastAPI and LangGraph, BGE-small-en-v1.5 on CPU and embedded Qdrant, six fictional FT17 requirements.
- A persistent HTTPX client sent one request at a time to `POST /ask` on loopback. Ten warm-ups passed and were excluded. Each of 50 rounds shuffled the same ten prompts with a seeded generator (17). The separate 20-request smoke run is excluded.
- The client timer covers sending a request through receipt of the response body. Graph time covers graph invocation. Neither includes Streamlit rendering or service startup. The workflow uses deterministic rules for answers and performs no LLM generation or MiniLM reranking.
- Checks cover HTTP status, expected decision, exact answer, ordered evidence IDs, selected comparison fields, node sequence, search count and trace correlation. Exact wording changes can trigger a failure. This is a regression suite with ten distinct questions. It cannot estimate accuracy on unseen requests or generative faithfulness.

## Client round-trip latency

All times are milliseconds. Percentiles use the nearest rank, rounded for display. The runner omits p99 below 100 samples. The overall p99 is the 495th sorted observation. Five slower observations remain.

| Workload | Passed | p50 | p95 | p99 | Max |
|---|---:|---:|---:|---:|---:|
| All | 500/500 | 25.09 | 34.57 | 37.32 | 47.51 |
| With retrieval | 350/350 | 26.95 | 35.06 | 37.96 | 47.51 |
| Without retrieval | 150/150 | 4.69 | 6.39 | 7.42 | 10.90 |

The same 500 requests grouped by expected decision

| Decision | Passed | p50 | p95 | p99 | Max |
|---|---:|---:|---:|---:|---:|
| Abstain | 50/50 | 27.92 | 32.92 | — | 36.82 |
| Answer | 150/150 | 24.66 | 32.02 | 39.99 | 42.25 |
| Clarify | 100/100 | 4.69 | 6.54 | 7.42 | 10.90 |
| Compare | 150/150 | 28.68 | 36.00 | 37.96 | 47.51 |
| Review | 50/50 | 4.69 | 6.24 | — | 6.37 |

The mean of 21.01 ms reflects a mix of two distinct paths. The median was 26.95 ms for requests with retrieval and 4.69 ms for those without it. Keep the mix fixed when comparing runs. Only two measured requests exceeded 40 ms. The slowest was a forward revision comparison at 47.51 ms, including 42.11 ms of graph execution.

## Where time went

| Timing boundary | Requests | p50 | p95 | p99 |
|---|---:|---:|---:|---:|
| Graph invocation | 500 | 21.32 | 29.54 | 31.60 |
| Query embedding | 350 | 17.82 | 23.69 | 26.08 |
| All retrieval calls per request | 350 | 1.64 | 3.29 | 3.65 |
| Interpretation | 500 | 0.056 | 0.078 | 0.091 |
| Resolution | 500 | 0.138 | 0.202 | 0.218 |
| Store lock wait | 500 | 0.002 | 0.003 | 0.003 |
| Client time minus graph time | 500 | 3.76 | 5.34 | 5.94 |

Embedding consumed **79.1% of total graph time on requests with retrieval**, calculated by dividing the sum of embedding times by the sum of graph times for those same requests. Retrieval timings include both searches when comparing two targets. Client minus graph was calculated per request and includes server work outside the graph and local HTTP overhead. Percentiles across rows cannot be added.

## Verification and limits

The JSON contained 500 measured HTTP 200 responses with no reported failures, 50 observations per case and 510 unique trace IDs including warm-ups. Recomputed percentiles agreed with the recorded summaries. The available server log covered requests 224–500. All 277 matched on trace ID, status, expected action, graph time, lock wait and aggregated node timings. The log subset had a server-side p95 of 32.09 ms. The remaining 223 requests have client records only. The report stores check outcomes, not raw answer bodies.

The serial lock wait says little about simultaneous clients. Before tuning embeddings, compare concurrency 1, 2 and 4 with the same case mix. Track throughput, client p95 and lock wait together. If wait time rises while graph duration stays stable, investigate serialization before changing the model. Repeat runs to check variation before setting a latency gate.

## Reproduce

Start the traced service from the backend directory with the BGE cache and FT17 index available. In a second terminal in the same directory, run the benchmark with a fresh destination.

```bash
poetry run uvicorn engineering.api:app --host 127.0.0.1 --port 8000
```

```bash
poetry run python -m evaluation.ft17_benchmark --rounds 50 --out /tmp/ft17-reproduction.json
```

The service commit identifies the application under test. The benchmark runner was added separately. Source records are the local ft17-baseline-v1.json report and the corresponding Uvicorn log excerpt.
