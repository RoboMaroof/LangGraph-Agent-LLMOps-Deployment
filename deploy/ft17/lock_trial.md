# Lookup contention and trace verification

Run from the checkout root with the FT17 local trial already running and host Ollama serving qwen2.5:3b-instruct. Keep other traffic low. The trial rebuilds the image via the existing build command and recreates only the API container during measurement. The UI may temporarily lose connectivity. Neither the Docker index volume nor Ollama is reset.

    bash deploy/ft17/run.sh build
    python3.10 deploy/ft17/lock_trial.py

The probe explicitly enables FT17_DIRECTION_FALLBACK and FT17_GUIDED_REVIEW for the previously tested application profile. It uses a single API worker with one encoder and a read-only local index. FT17_SPLIT_LOCKS defaults to 0. The global mode serializes the whole lookup graph. Split mode serializes encoder calls and index calls separately. No resource lock is held while acquiring the other. Each graph invocation keeps its own state. Do not use this trial with a mutable index or concurrent ingestion.

Each fresh API process gets 11 warm-up cases, 72 varied lookup requests at each of 1, 2, 4 and 8 clients, and 44 mixed requests at 4 clients. The second pair of runs reverses client order. Global, split, split, global gives two matched comparisons. The mixed workload includes local Qwen so its throughput should be interpreted separately. There are 1,372 requests including 44 warm-ups.

The output path is printed before the run. Preserve partial reports on failure. Every successful block summary includes median and nearest-rank p95 in that order. Each trace must join exactly once with a backend log event from its own container. The script reads Docker logs locally and retains selected timing fields only. The new application event excludes note text, queries, answers, vectors and exception messages. HTTP validation errors receive a correlation header. Avoid exporting raw container logs.

Global graph time excludes the outer lock wait. In split mode the node time includes the wait for that resource, and lock_wait_ms sums those waits. Compare wall time and throughput across modes. Do not add lock wait to split node times. Inspect lock wait per call, especially for lookups with two searches. Decide on adoption only after checking correctness, repeated gains, single-client performance and mixed traffic.

The last run leaves global mode active with the two earlier options enabled. The script also attempts this on failure. After a forced interruption, restore that profile from the repository root with the following command.

    FT17_DIRECTION_FALLBACK=1 FT17_GUIDED_REVIEW=1 FT17_SPLIT_LOCKS=0 docker compose --project-name ft17local -f deploy/ft17/compose.yaml up -d --no-deps --no-build --force-recreate api
