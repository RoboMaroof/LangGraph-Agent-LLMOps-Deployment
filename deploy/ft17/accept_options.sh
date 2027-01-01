#!/usr/bin/env bash
# Explicit local trial. Rebuild before restarting the existing FT17 pilot.
set -euo pipefail
cd "$(dirname "$0")/../.."
export FT17_DIRECTION_FALLBACK=1 FT17_GUIDED_REVIEW=1
bash deploy/ft17/run.sh build
bash deploy/ft17/run.sh down
bash deploy/ft17/accept.sh
docker exec ft17local-api-1 python -c 'import os
for key in ("FT17_DIRECTION_FALLBACK", "FT17_GUIDED_REVIEW"):
    if os.environ.get(key) != "1":
        raise SystemExit(key + " is disabled")'
docker exec -i ft17local-ui-1 python - < deploy/ft17/check_assistant.py
reports="$HOME/LangGraph-Experiments/docker"
mkdir -p "$reports"
out="$(mktemp -d "$reports/options-XXXXXXXX")/options.json"
echo "Application report: $out"
python3.10 deploy/ft17/check_options.py "$out"
