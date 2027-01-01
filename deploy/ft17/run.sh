#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
cd "$here"
export COMPOSE_PROJECT_NAME=ft17local
compose() { docker compose --project-name ft17local -f "$here/compose.yaml" "$@"; }
case "${1:-}" in
  build|check)
    tmp="$(mktemp -d)"
    trap 'rm -rf -- "$tmp"' EXIT
    mkdir -p "$tmp/api/src/backend" "$tmp/ui/src"
    cp compose.yaml "$tmp/"
    cp api/{Dockerfile,requirements.txt,start.py} "$tmp/api/"
    cp ui/Dockerfile "$tmp/ui/"
    python3 "$here/stage_model.py" "$tmp/api/model-cache"
    cd "$root"
    for f in backend/{engineering/{__init__,api,contracts,dispatch,routing,note_review,review_api,trim_api,trim_evidence,trim_graph,trim_revision,service,store,workflow}.py,app/{local_api,ft17_evidence}.py,providers/{local_embeddings,ollama_provider}.py,ingestion/{qdrant_pilot,local_specs,compare_embeddings}.py} examples/engineering/docs/FT17-*.txt examples/trim_v2/docs/{PX21,RX42}-{base,sport}-{A,B,C}.txt; do
      test -f "$f"
      cp --parents "$f" "$tmp/api/src/"
    done
    cp frontend/{engineering,assistant_view}.py "$tmp/ui/src/"
    cd "$tmp/api/src/backend"
    for package in app ingestion engineering providers; do touch "$package/__init__.py"; done
    python3 -m compileall -q -b .
    find . -name '*.pyc' -delete
    cd "$tmp"
    docker compose -f compose.yaml config -q
    if [[ "$1" == build ]]; then
      docker compose -f compose.yaml build
    fi
    ;;
  up)
    python3 - <<'PY'
import socket
for port in (8000, 8501):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError as exc:
            raise SystemExit(f"Port {port} unavailable. Stop the previous service first. {exc}")
PY
    compose up -d --no-build
    ;;
  ps|logs|down) compose "$1" ;;
  *) echo "Usage: bash deploy/ft17/run.sh check|build|up|ps|logs|down"; exit 2 ;;
esac
