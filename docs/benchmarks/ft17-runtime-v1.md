# FT17 local deployment acceptance and runtime comparison

## Docker acceptance on 25 December 2026

Docker created ft17local_index. API container 0957987c319b indexed
ft17_df7a4cd6ec8f7b83. After Compose recreation, 010c91e0bc68 reported
reuse of the same collection. Both HTTP runs passed all 14 known scenarios.
These were repeated checks of the same questions. Compose reported 16.8 s
and 11.2 s to API health. Two observations cannot establish a startup speedup.

A single docker stats reading showed the API at 334.6 MiB and the UI at
33.23 MiB. Host Ollama later reported Qwen2.5 3B at 100% GPU placement.
nvidia-smi attributed 2646 MiB to the Ollama process at that instant.
These snapshots do not measure peak memory, sustained utilization or model accuracy.

## Procedure

Leave the FT17 API healthy on 8000 and leave 8017 free. Close browser tabs
that could issue requests, keep the laptop on AC power and avoid other workloads.
From backend, run the following with a fresh directory for each experiment.

    poetry run python -m evaluation.ft17_runtime --rounds 50 --out ~/LangGraph-Experiments/docker/runtime-v1

The runner starts a temporary single-worker native API on 8017, writing logs
to native.log. The Docker API stays on 8000. Both processes remain resident,
with only one receiving benchmark traffic at a time. Use the same application
revision for both. The runner closes its native child on exit. Docker stays up.

For each of 1 and 4 closed-loop clients, run native, Docker, Docker, native.
Each block excludes ten warmup calls, then uses the same seeded sequence of
ten /ask cases per round. At 50 rounds this yields 4000 measured calls
plus 80 warmups. The 10-case traffic mix differs from the 14-case quality gate.
Any warmup or measured regression invalidates the comparison. Raw results
are saved per block. Reported rates count passing requests per wall second.

summary.json gives individual block metrics and relative changes calculated
from the two block means per environment. Positive means larger. Lower is
preferable for latency and higher for throughput. The p95 comparison averages
block percentiles and does not pool request samples. RSS comes from the host
/proc view of each API PID after its block. It includes shared pages, excludes
the UI and Ollama, and may be null on restricted hosts. It is not peak memory.

Treat findings as a comparison of two deployments. CPU Torch versus a CUDA
build, dependency versions, log destinations, Docker health probes and thermal
drift may contribute. The /ask path exercises CPU embeddings, retrieval and
routing. It does not benchmark generative inference or browser rendering.

## Observed results on 25 December 2026

Application commit d578191. All 4,000 measured requests passed. The separate
smoke run and 80 full-run warmups are excluded. Each entry averages two blocks
of 500 requests per deployment at the indicated concurrency. Percentages use
the underlying block outputs before rounding the displayed averages.

| Clients | Metric | Native | Docker | Relative change |
| ---: | --- | ---: | ---: | ---: |
| 1 | Passed requests/s | 49.130 | 40.865 | -16.82% |
| 1 | Client p50 ms | 25.25 | 29.72 | +17.71% |
| 1 | Client p95 ms | 32.36 | 38.33 | +18.46% |
| 1 | Embedding p95 ms | 24.05 | 26.34 | +9.51% |
| 1 | API RSS MiB | 816.18 | 546.04 | -33.10% |
| 4 | Passed requests/s | 44.430 | 37.455 | -15.70% |
| 4 | Client p50 ms | 92.64 | 109.88 | +18.62% |
| 4 | Client p95 ms | 126.79 | 147.31 | +16.18% |
| 4 | Embedding p95 ms | 30.45 | 32.50 | +6.75% |
| 4 | API RSS MiB | 826.03 | 549.52 | -33.47% |

Both Docker blocks at each client count showed higher client p95 and lower
throughput than either corresponding native block. The API process used
roughly one third less resident memory. This is one laptop and two blocks per
condition. Keep the packaged deployment for demos and native execution for
development. Recheck before making capacity commitments.

### Inspect timing components without rerunning inference

    poetry run python -m evaluation.ft17_timing ~/LangGraph-Experiments/docker/runtime-v1

Compare mean component times on the same requests. The graph remainder includes
orchestration and rounding. Outside time includes client, HTTP, scheduling and
unmeasured API work. Neither remainder isolates a specific cause. Search calls
and calls without retrieval are separated. Tiny negative residuals may occur
due to rounding. Do not add or subtract independent percentiles to apportion
the tail latency difference.

## Where the time went

Each column averages 1,000 measured requests per deployment. Of these, 700
used retrieval and 300 skipped it. Differences use the original per-request
times before display rounding. All values are milliseconds.

| Mean per request | 1 native | 1 Docker | Difference | 4 native | 4 Docker | Difference |
|---|---:|---:|---:|---:|---:|---:|
| Client total | 20.246 | 24.312 | +4.067 | 89.479 | 106.215 | +16.736 |
| Waiting for the API lock | 0.002 | 0.002 | 0.000 | 57.837 | 68.870 | +11.033 |
| Embedding | 12.890 | 14.902 | +2.012 | 18.416 | 19.970 | +1.553 |
| Retrieval | 1.307 | 1.776 | +0.469 | 1.252 | 1.748 | +0.497 |
| Interpretation | 0.054 | 0.066 | +0.012 | 0.059 | 0.075 | +0.017 |
| Resolution | 0.123 | 0.143 | +0.020 | 0.124 | 0.144 | +0.020 |
| Other graph time | 2.271 | 2.907 | +0.636 | 2.395 | 4.488 | +2.093 |
| Outside graph and lock | 3.597 | 4.516 | +0.919 | 9.396 | 10.919 | +1.523 |

| Clients | Request group | Native mean | Docker mean | Difference | Extra lock wait |
|---:|---|---:|---:|---:|---:|
| 1 | Retrieval | 26.924 | 32.191 | +5.267 | 0.000 |
| 1 | No retrieval | 4.664 | 5.929 | +1.265 | 0.000 |
| 4 | Retrieval | 95.266 | 112.630 | +17.363 | +10.620 |
| 4 | No retrieval | 75.975 | 91.246 | +15.271 | +11.997 |

At one client, embedding accounted for 49.5% of the 4.067 ms gap. At four,
lock wait accounted for 65.9% of the 16.736 ms gap. After subtracting wait,
the mean difference was 5.703 ms. This arithmetic locates elapsed time.
Changing the lock policy also changes scheduling, so it cannot predict
how much time a new policy would save.

No-search calls spent 76.360 of 91.246 ms on average waiting in Docker at
four clients. The default API acquires the lock before graph interpretation.
Even a request that will skip embedding can wait behind a comparison.

**Decision.** Keep the current default for this retrieval-heavy pilot.
In the [separate lock experiment](ft17-abba-v1.md), bypassing the lock
for no-search routes improved their average block p95 from 104.78 to 7.12 ms.
Retrieval p95 rose from 130.01 to 136.00 ms and overall p95 rose from
128.25 to 134.39 ms. Revisit scheduling if clarification latency becomes
a priority. Match package versions, thread settings and logging before
attributing runtime differences to containerisation.
