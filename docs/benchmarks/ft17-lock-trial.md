# FT17 lookup locking and trace correlation

30 December 2026 · Local development trial 37

**Decision.** Keep the global lock as the default. Retain split locking as an opt-in experiment. Keep structured request traces. The split policy did not produce a repeatable throughput gain.

## Results

Two runs per policy. Throughput is total passed requests divided by summed block duration. P95 uses the nearest rank of the pooled client latencies. Each lookup row covers 144 requests per policy and the mixed row covers 88 per policy. Warm-ups are excluded.

| Workload | Clients | Global req/s | Split req/s | Global p95 ms | Split p95 ms |
|---|---:|---:|---:|---:|---:|
| Lookup | 1 | 29.69 | 28.96 | 40.32 | 41.28 |
| Lookup | 2 | 26.92 | 26.50 | 85.04 | 88.05 |
| Lookup | 4 | 26.95 | 26.66 | 160.32 | 161.88 |
| Lookup | 8 | 26.91 | 25.10 | 317.09 | 435.60 |
| Mixed | 4 | 25.73 | 25.52 | 697.92 | 546.13 |

### Why keep the global lock?

At eight clients, the first comparison slightly favored split locking (26.82 versus 26.44 requests/s, p95 316 versus 319 ms). In the second comparison split locking fell to 23.59 versus 27.39 requests/s and p95 rose to 463 versus 314 ms. Two paired observations cannot establish a stable effect size.

At eight clients the split policy accumulated 35,690.58 ms of encoder lock wait and 0.23 ms of index lock wait. These are summed waits across concurrent requests. The result is consistent with requests queuing for the single encoder. It does not establish why the second split run was slower. The median encoder node time excluding lock wait was 35.96 ms, compared with 3.96 ms for a retrieval node. Node time already includes resource wait under split locking.

Mixed p95 favored split locking in one pair and global in the other. Only eight mixed review requests were measured per policy. Avoid using the pooled mixed percentile to select a policy. If concurrent lookup throughput becomes a release constraint, first test CPU thread settings with the same encoder, varied queries, repeated blocks and checks for response parity.

## Verification and reproduction

The targeted laptop suite passed 67 tests with one warning. The runner matched 1,372 requests to backend events, including 44 warm-ups. All report rows recorded HTTP 200 and passed the fixture checks. The report contains unique trace IDs and selected timing fields. Raw Docker logs are not included. This verifies the exercised inputs and trace correlation. It does not measure performance overhead of tracing because both policies logged events.

The trial used four API containers from the same image in global, split, split, global order. Each container used one API process. Lookup concurrency was 1, 2, 4, 8 for the first pair and reversed for the second. The final container used global locking. Both earlier application options were enabled. See [trial instructions](../../deploy/ft17/lock_trial.md).

- Base checkout with uncommitted trial changes `fcb6d582361805a694a4b67878fa5a602be0ef5a`.
- API image `sha256:2ceb60180345ae70f862355dda99d72a1726f6f9e9512c85bfcfcea4c1495d97`
- Backend and Compose diff SHA-256 `e349da3700e742c5c033d97ec73c0163f8f1d95573ba7e0043a0c4af37b997db`
- Trial script SHA-256 `a59ea8866660ff3619049464a7a142946fc85ceef6b447fdac1bb10f61fdcd3c`
