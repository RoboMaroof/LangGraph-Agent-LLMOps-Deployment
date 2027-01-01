#!/usr/bin/env bash
# Run from a stopped pilot. Leave the services available for manual UI checks.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
cd "$root"
reports="$HOME/LangGraph-Experiments/docker"
mkdir -p "$reports"
out="$(mktemp -d "$reports/ft17-XXXXXXXX")"
echo "Reports: $out"
pilot() { bash "$here/run.sh" "$@"; }
compose() { docker compose --project-name ft17local -f "$here/compose.yaml" "$@"; }
diagnose() { pilot ps || true; compose logs --tail 30 || true; }
trap 'diagnose' ERR

if [[ -n "$(compose ps -q)" ]]; then
    echo "Pilot already running. Stop it with bash deploy/ft17/run.sh down before this check."
    exit 1
fi
docker image inspect ft17-local-api:v1 ft17-local-ui:v1 --format '{{.Id}} {{.Size}}' | tee "$out/images.txt"
for run in first second; do
    pilot up
    ready=0
    for attempt in {1..60}; do
        if curl --noproxy '*' -fs --max-time 3 http://127.0.0.1:8000/health > "$out/$run-health.json" &&
           curl --noproxy '*' -fs --max-time 3 http://127.0.0.1:8501/ >/dev/null; then
            ready=1
            break
        fi
        sleep 1
    done
    [[ "$ready" == 1 ]] || { echo "Startup timed out"; diagnose; exit 1; }
    pilot ps
    id="$(compose ps -q api)"
    [[ -n "$id" ]]
    docker logs "$id" > "$out/$run-api.log" 2>&1
    marker="$(grep -E '^(Indexed|Reusing) ft17_[[:xdigit:]]+' "$out/$run-api.log" | tail -1 || true)"
    echo "$run $id $marker" | tee -a "$out/starts.txt"
    [[ -n "$marker" ]] || { echo "Missing startup marker"; diagnose; exit 1; }
    if [[ "$run" == first ]]; then
        previous="$id"
        collection="${marker#* }"
    elif [[ "$id" == "$previous" || "$marker" != "Reusing $collection" ]]; then
        echo "New API container did not demonstrate reuse of the same collection"
        exit 1
    fi
    (cd backend && poetry run python -m evaluation.ft17_quality --out "$out/$run.json")
    python3 - "$out/$run.json" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    data = json.load(f)
if data["passed"] != 14 or data["total"] != 14:
    raise SystemExit("Expected 14/14 on FT17 quality v1")
PY
    if [[ "$run" == first ]]; then
        pilot down
    fi
done
echo "PASS: 14/14 twice, same index reused in a new API container. UI available on http://127.0.0.1:8501"
