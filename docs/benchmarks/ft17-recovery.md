# FT17 failure and recovery checks

Run from the backend directory with `poetry run python -m pytest tests/test_ft17_recovery.py -q`. These tests run in process with synthetic dependencies. They require no running Ollama instance or persistent index.

| Fault | Cases | Required behaviour |
| --- | ---: | --- |
| Model service or malformed reply during either source order | 24 | Return 503 without a candidate. Preserve a trace and accept the next valid review. |
| Embedding or search failure under either locking policy | 4 | Allow an unrelated comparison to complete while the lookup is blocked. Return 500 for the failed lookup and recover on the next request. |
| Store unavailable during startup | 1 | Fail startup and allow a fresh application lifespan with a working store. |

## Duplicate fields

A decoder that keeps the last value can turn contradictory line numbers into apparently consistent evidence when the source order is reversed. Reject duplicate keys while decoding both the service envelope and the model response. Schema validation happens too late to detect keys already discarded by the decoder.

Four duplicate-field cases failed before this change. All 29 recovery cases passed after the change in an isolated development snapshot. The suite checks application behaviour under injected faults. Real network timeout duration, process restart, persistent index repair and deployment rollback require separate checks.
