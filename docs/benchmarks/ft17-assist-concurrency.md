# FT17 local assistant concurrency

30 December 2026 · Local FastAPI and LangGraph application · Development benchmark

## Findings

All 1,056 measured requests and eight warm-ups passed the client checks with HTTP 200 and distinct trace IDs. There were no retries. Repeated fictional cases exercise routing, evidence, signed comparisons, stops and review consistency. This is a short load test with eight distinct inputs. It does not establish accuracy on unseen requests or sustained capacity.

| Workload | Clients | Requests | Passed/s | Median ms | P95 ms |
|---|---:|---:|---:|---:|---:|
| Lookup | 1 | 80 | 31.42 | 30.99 | 35.96 |
| Lookup | 2 | 80 | 29.28 | 68.15 | 75.85 |
| Lookup | 4 | 80 | 28.31 | 133.95 | 176.27 |
| Lookup | 8 | 80 | 28.91 | 271.72 | 306.38 |
| Rules | 1 | 160 | 186.63 | 4.93 | 7.00 |
| Rules | 2 | 160 | 189.06 | 10.18 | 14.75 |
| Rules | 4 | 160 | 174.82 | 21.22 | 34.26 |
| Rules | 8 | 160 | 175.28 | 38.60 | 87.95 |
| Qwen review | 1 | 24 | 2.21 | 450.09 | 467.74 |
| Qwen review | 2 | 24 | 3.34 | 582.61 | 737.30 |
| Qwen review | 4 | 24 | 4.32 | 870.27 | 1253.74 |
| Qwen review | 8 | 24 | 4.53 | 1656.01 | 1972.11 |

## Interpretation

- Lookup median lock wait grew from 0.001 ms to 224.599 ms. At eight clients, summed wait divided by summed client latency was 82.05%. Median embedding and retrieval took 26.93 and 1.76 ms respectively. The application serializes the lookup graph under a shared lock. Investigate a narrower critical section while preserving safe access to the encoder and local index.
- Deterministic routes combine comparison, evidence, clarification, refusal and immediate escalation. Two clients produced the highest observed throughput. The small gain over one client needs replication.
- Four review clients delivered 95.3% of the highest observed review throughput. Moving to eight increased throughput by 5.0% and p95 by 57.3%. For interactive testing, start at two clients when subsecond p95 matters. Test four when throughput matters more. These settings describe client concurrency, not Uvicorn process counts.
- Of 59 GPU samples, peak observed utilization was 75% and peak observed device memory was 2,687 MiB. Host busy CPU ranged from 7.73% to 56.79% across blocks. Host RAM at block boundaries ranged from 8,392.9 to 8,672.5 MiB. These readings include unrelated processes. Sampling can miss short peaks.

## Protocol and limits

The standard-library client issued closed-loop POST requests to the loopback /assist endpoint, with a fresh HTTP connection per request. After one pass of eight cases it ran lookup, rules and Qwen blocks separately. Each block used 1, 2, 4 or 8 client threads in ascending order, shuffled with seed 36. Each Qwen review made two model calls in different source orders. The p95 uses nearest rank. With 24 reviews per setting this is the second slowest observation. Test order, caches, host activity and the small sample can affect results. No mixed-load run, controlled cold start, backend span audit or endurance test was performed.

The monitor recorded the same clean checkout and API image before and after the run. The checkout alone cannot prove image provenance. Both FT17_DIRECTION_FALLBACK and FT17_GUIDED_REVIEW were enabled.

- Checkout `fcb6d582361805a694a4b67878fa5a602be0ef5a`
- API image `sha256:e31a3c8668c208167d21d4d0e31ae6012c162e26d3079798e23c884097ed3069`
- Probe SHA-256 `4792fe67850e306e81f582614ef8749f04b9f10243093f7836d9dd93ec4eed76`
- Report SHA-256 `da81aa1ad0e3a7da23b1e269768b834aaff3048fd9a005277c0935a30dc760b4`

## Reproduction

With the opt-in FT17 application and local Qwen running, invoke the probe from the repository root using an unused report path. The original report and probe were stored outside the repository.

```bash
K="$HOME/LangGraph-Experiments/performance35"
python3.10 "$K/ft17_load36.py" --out "$K/concurrency-36-repeat.json"
```

Before changing defaults, repeat with reversed block order, varied lookup questions and a mixed workload. Compare response content and trace integrity as well as latency.
