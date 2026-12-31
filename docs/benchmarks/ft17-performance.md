# Local assistant performance and cost

30–31 December 2026 · Development measurements on one Linux laptop

For an interactive demo, allow about half a second for a warm two-pass
note review. Most other routes completed in under 10 ms at the median.
An FT17 lookup took about 35 ms. These are local HTTP timings. Browser
rendering and human review take additional time.

## Sequential requests

The client sent eight fictional cases once, then repeated each 20 times in
shuffled order. All 168 requests passed with distinct trace IDs and no retries.
The table excludes the first pass. With 20 samples, tail estimates are
sensitive to a few observations.

| Case | Warm p50 (ms) | Warm p95 (ms) |
|---|---:|---:|
| FT17 lookup | 35.08 | 38.53 |
| Revision comparison | 6.21 | 7.82 |
| Source evidence | 7.99 | 9.97 |
| Clarification | 4.93 | 6.52 |
| Unsupported request | 4.50 | 5.69 |
| Review with candidate | 455.87 | 463.02 |
| Review withholding candidate | 454.76 | 469.47 |
| Review escalated by screening | 7.50 | 8.49 |

The first candidate review took 2.35 s. Model residency was uncontrolled,
so that observation cannot predict cold starts. Screening can escalate a
case before calling Qwen. The fast escalation row measures this path.
For lookup, median embedding took 23.94 ms and retrieval 1.93 ms.
The sequential run lacks a verified image-to-commit mapping. Treat these
figures as a historical baseline.

## What changes under load?

A [separate concurrency run](ft17-assist-concurrency.md) measured 1,056
requests after eight warm-ups. It used one API worker, local HTTP clients
and both directional fallback and guided review enabled. Each client waited
for its response before sending the next request.

| Workload | Clients | Passed requests/s | p95 (ms) |
|---|---:|---:|---:|
| Lookup | 1 | 31.42 | 35.96 |
| Lookup | 8 | 28.91 | 306.38 |
| Rule-based actions | 1 | 186.63 | 7.00 |
| Rule-based actions | 8 | 175.28 | 87.95 |
| Qwen review | 2 | 3.34 | 737.30 |
| Qwen review | 4 | 4.32 | 1,253.74 |
| Qwen review | 8 | 4.53 | 1,972.11 |

For a review workload, start with two clients for interactive testing.
Going from four to eight clients added 0.21 reviews/s while increasing p95
by 718 ms. Each setting had only 24 reviews. Repeat under the intended
workload before setting a latency target.

At eight lookup clients, lock waiting accounted for 82.05% of summed client
time. In the subsequent [lock trial](ft17-lock-trial.md), splitting locks
did not consistently improve results. Keep the global lock by default.
These short tests do not establish sustained capacity or generalisation
beyond the fixture.

## Resource use and cost

The concurrency run observed the following across the host. Other programs
contributed to these readings. They cannot establish minimum requirements.

| Resource | Observed value | Measurement scope |
|---|---:|---|
| CPU busy | 7.73–56.79% | Whole host across blocks |
| RAM used | 8,392.9–8,672.5 MiB | Whole host at block boundaries |
| GPU utilisation | 75% peak | Device-wide, 59 samples |
| GPU memory used | 2,687 MiB peak | Device-wide, 59 samples |

Short peaks can fall between samples. BGE runs on CPU and Qwen runs through
host Ollama. A container-only memory reading would omit host inference.

The local path incurs no hosted inference API fee. Electricity, hardware,
storage and setup bandwidth still matter. Colab adapter experiments have
a separate budget and are outside the serving path.

To estimate incremental electricity cost, measure wall energy for a timed
workload and an equally long idle period on the same host. Subtract idle
kWh from workload kWh, multiply by the local tariff per kWh and divide by
successful requests. Report failures and the mix of routes alongside this
estimate. No wall-energy measurement was collected, so monetary cost per
request remains unknown.

## Reproduction boundary

At commit `0b3135f`, a fresh remote checkout verified all ten BGE files.
The uncached Docker build took 665.1 seconds. Two isolated API containers
passed the same 14 cases, first creating and then reusing the index.
Streamlit passed its health check. This exercise tested setup and persistence.
It did not repeat the latency measurements or the full UI review workflow.

For a new run, follow the [startup and acceptance guide](../../deploy/ft17/README.md).
Record the checkout, image IDs, feature flags, model tags, host load and
warm-up policy. Keep the same route mix and concurrency when comparing runs.
