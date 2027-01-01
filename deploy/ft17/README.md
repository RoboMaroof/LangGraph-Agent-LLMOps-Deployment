# FT17 local Docker pilot

- [Architecture, routing and failure handling](../../docs/ft17-assistant-architecture.md)
- [Performance, hardware use and cost](../../docs/benchmarks/ft17-performance.md)
- [Limitations and failure handling](../../docs/ft17-limitations.md)

For a guided demo, see the [three-minute walkthrough](WALKTHROUGH.md).

Run from the repository root on Linux with Docker Engine and Compose v2.
Use the wrapper for builds. It constructs temporary contexts from selected
source files and the cached BGE model. A direct compose build lacks these inputs.
The original Compose stack is independent. No AWS account or API keys are needed.

## First run on a Linux workstation

Use Git, Bash, Python 3.10 and Docker Engine with Compose v2. Run these commands
from a trusted checkout. To obtain the current development branch, start with

```bash
git clone --branch feature/local-runtime --single-branch https://github.com/RoboMaroof/LangGraph-Agent-LLMOps-Deployment.git
cd LangGraph-Agent-LLMOps-Deployment
git rev-parse HEAD
docker compose version
python3.10 --version
python3 --version
```

The wrapper calls `python3`. Use Python 3.10 for both commands to match the
tested setup. From the repository root, prepare the model and run offline tests.

```bash
export HF_HUB_CACHE="$HOME/.cache/ft17/bge-5c38ec7/hub"
python3.10 deploy/ft17/bge_setup.py --fetch "$HF_HUB_CACHE" &&
python3.10 deploy/ft17/bge_setup.py --verify "$HF_HUB_CACHE" &&
python3.10 -m unittest discover -s deploy/ft17 -p test_bge_setup.py -v &&
bash deploy/ft17/run.sh check
```

On a fresh workstation, build once with the same export. This replaces local
FT17 v1 tags. Skip the build when checking an existing image.

```bash
bash deploy/ft17/run.sh build
```

## Check the API image without Poetry or Ollama

```bash
reports=$(mktemp -d)
echo "$reports"
python3.10 deploy/ft17/check_image.py --out "$reports/quality.json"
```

Expect 14/14 twice. The first API builds a fresh index. The second must reuse
the same collection. The checker resolves the local image ID, runs two sequential
containers with external networking disabled and removes the temporary volume.
It sends the checkout's evaluator and fixtures through standard input, checks
the fixtures against the image and uses its Python dependencies. It needs
enough RAM for one additional API while another deployment is running.
This tests the image and /ask endpoint. It does not rebuild from source,
test the UI, or exercise real model inference through Ollama.

## Local startup

Before the first check or build, [prepare the pinned BGE model](BGE.md).
Keep `HF_HUB_CACHE` set in the shell that runs the build. The wrapper checks
all ten staged files against `bge-lock.json` without downloading weights.

Stop the native Uvicorn and Streamlit processes first. Leave Ollama running
on 127.0.0.1:11434 with qwen2.5:3b-instruct installed for note review.

    bash deploy/ft17/run.sh up
    bash deploy/ft17/run.sh ps

The build needs internet for the Python image and packages. Set HF_HUB_CACHE
to your Hugging Face hub directory if you relocated it. The staging script
requires the locked revision, copies only specified model files and prints
the revision. The build tests a CPU embedding offline. Record that revision
and the image IDs with any benchmark. Direct packages are pinned. The base
image tag and transitive dependencies can change between builds.

Both services use Linux host networking to reuse existing loopback addresses.
This reduces network isolation and is intended only for a trusted local machine.
Do not use this Compose file as a public EC2 deployment. Only the API needs
the local model cache in its image. Ollama runs on the host and retains GPU
access. The API runs one worker against its own named Qdrant volume.
The volume survives down. Rebuild whenever application code or inputs change.
When changing to a different embedding model revision, use a fresh index volume
because the existing collection name does not include the weight revision.

## Acceptance checklist

    curl -fsS http://127.0.0.1:8000/health
    docker image ls --filter 'reference=ft17-local-*'
    docker exec -i ft17local-ui-1 python - < deploy/ft17/check_assistant.py

The UI check requires the running API and local Qwen service. It also exercises
review, comparison, evidence, clarification and unsupported requests. To check
the running API's 14 cases with an existing backend Poetry environment, use

    (cd backend && poetry run python -m evaluation.ft17_quality)

Expect 14/14 on the fixed fixture. Test the browser on http://127.0.0.1:8501.
Check Base revision A to B, both note examples and the Qwen order details.
A healthy API alone cannot verify Ollama. To check persistence, run down,
then up again and look for Reusing in the logs. Run the quality check again.

    bash deploy/ft17/run.sh logs
    bash deploy/ft17/run.sh down

The wrapper leaves the original host database and model cache unchanged.
The temporary build context is removed automatically. Keep the original
workflow and deployment history intact when committing this separate pilot.

## Historical CI reference

The successful PR job and the JUnit totals are separate observations.
To check the original artifact while it is retained, use an authenticated GitHub CLI.

    report_dir=$(mktemp -d)
    gh run download 51805693879 -n ft17-junit -D "$report_dir"
    python3 deploy/ft17/verify_ci.py "$report_dir/ft17-junit.xml"

This verifier expects the initial 137-case inventory only. It is independent
of the Docker build. If the report is unavailable, inspect the original test log.
