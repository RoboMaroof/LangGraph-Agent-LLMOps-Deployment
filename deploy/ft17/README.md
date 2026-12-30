# FT17 local Docker pilot

Run from the repository root on Linux with Docker Engine and Compose v2.
Use the wrapper for builds. It constructs temporary contexts from selected
source files and the cached BGE model. A direct compose build lacks these inputs.
The original Compose stack is independent. No AWS account or API keys are needed.

## First hosted run

The successful PR job and the JUnit totals are separate observations.
To check the original artifact while it is retained, use an authenticated GitHub CLI.

    report_dir=$(mktemp -d)
    gh run download 51805693879 -n ft17-junit -D "$report_dir"
    python3 deploy/ft17/verify_ci.py "$report_dir/ft17-junit.xml"

This verifier expects the initial 137-case inventory only. It is independent
of the Docker build. If the report is unavailable, inspect the original test log.

## Local startup

Before the first check or build, [prepare the pinned BGE model](BGE.md).
Keep `HF_HUB_CACHE` set in the shell that runs the build. The wrapper checks
all ten staged files against `bge-lock.json` without downloading weights.

Stop the native Uvicorn and Streamlit processes first. Leave Ollama running
on 127.0.0.1:11434 with qwen2.5:3b-instruct installed for note review.

    bash deploy/ft17/run.sh check
    bash deploy/ft17/run.sh build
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
