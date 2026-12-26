# Engineering Knowledge Assistant

A trim engineer comparing two drawings needs the right variant, revision,
dimension and tolerance. This local pilot answers questions about six fictional
FT17 requirements and shows the source line behind each claim.

**Try it.** Ask “How did the base gap change from revision A to revision B?”
The nominal gap increased from 3.0 to 4.0 mm. The tolerance stayed at ±0.5 mm.
Check [revision A, line 3](examples/engineering/docs/FT17-base-A.txt#L3) and
[revision B, line 3](examples/engineering/docs/FT17-base-B.txt#L3).
Sport revision B specifies 5.0 mm and falls outside this comparison.

## Run locally

Use one of the two setups below. Both use ports 8000 and 8501. The pilot
requires no cloud credentials. Use fictional data only. Keep services on
loopback and verify real decisions against authoritative released records.

### Linux Docker pilot

Follow the [Docker guide](deploy/ft17/README.md). The build stages a cached
BAAI/bge-small-en-v1.5 snapshot. If the cache is empty, use the native
download command below first. The build requires network access.
Run these commands from the repository root with native services stopped.

```bash
bash deploy/ft17/run.sh check
bash deploy/ft17/run.sh build
bash deploy/ft17/run.sh up
bash deploy/ft17/run.sh ps
```

Open [Streamlit](http://127.0.0.1:8501) or [FastAPI docs](http://127.0.0.1:8000/docs).
Use `bash deploy/ft17/run.sh down` to stop the project and keep its volume.
The [acceptance script](deploy/ft17/accept.sh) starts from a stopped pilot,
recreates the containers and leaves the second stack running.

### Native development

Use Python 3.10 and the existing Poetry environment in backend. Install
backend dependencies first if needed. Run the download command once, then
build the index while no native process owns it.

```bash
cd backend
poetry run python -m ingestion.compare_embeddings --download
poetry run python -m ingestion.qdrant_pilot
poetry run uvicorn engineering.api:app --host 127.0.0.1 --port 8000
```

In another terminal at the repository root, use a Python environment with
Streamlit and requests. The Docker UI pins Streamlit 1.45.1 and requests 2.32.5.

```bash
python -m streamlit run frontend/engineering.py --server.address 127.0.0.1
```

For note review, run Ollama on the host at 127.0.0.1:11434 with
`qwen2.5:3b-instruct` installed. Specification queries work independently
of Ollama. The API still requires a valid FT17 store at startup.

## Architecture

```mermaid
flowchart TD
    UI[Streamlit] --> API[FastAPI]
    API -->|POST /ask| Plan[Interpret question]
    Plan -->|Missing or unsupported scope| Resolve[Validate and render]
    Plan -->|One or two targets| Embed[BGE on CPU]
    Embed --> Search[Scoped Qdrant retrieval]
    Search -->|Next target| Search
    Search -->|Complete| Resolve
    Resolve --> Result[Answer, compare, clarify, abstain or review]
    API -->|POST /review-notes| Screen[Screen release wording]
    Screen -->|Multiple flagged lines| Human[Human review]
    Screen -->|Otherwise| Model[Qwen via host Ollama]
    Model --> Orders[Compare original source IDs across orders]
    Orders --> Human
```

### Check specifications

The [LangGraph workflow](backend/engineering/workflow.py) interprets the
property, variant and period. It embeds a scoped question once, then retrieves
up to two candidates per target from [local Qdrant](backend/engineering/store.py).
Current queries filter by status. Historical comparisons query each revision
separately. Each FT17 document has just two requirements, so this setup does
not establish retrieval completeness on larger collections.

The [resolver](backend/engineering/service.py) works from captured search
results, extracts the requested property and uses decimal arithmetic for
signed changes. It renders a source-backed answer without generative inference.
Unknown or ambiguous scope can bypass search. Missing evidence prompts
abstention. Conflicting matches require review. The trace shows node timings,
searches and lock wait. A single worker owns the embedded store.

### Review notes

Supply 2–12 independent statements from one snapshot, one per line. The
[review graph](backend/engineering/review_api.py) escalates multiple lines
with release wording without invoking Qwen. Otherwise the model checks the
original and rotated order. Agreement on a nonzero source highlights the
original text for a person to verify. Disagreement or two abstentions leave
all lines unhighlighted. Failed inference returns HTTP 503. The review writes
nothing to the specification index. Reordering a timeline could change its
meaning, so timelines are outside the supported scope.

The separate `POST /generate` route is a local Gemma experiment. The
`GET /health` endpoint reports API liveness only. Linux host networking lets
the containers reach host loopback services and reduces network isolation.
Public deployment needs a separate design.

## Evidence and limits

| Question | Evidence |
|---|---|
| Do values, sources and comparisons agree? | [14 known HTTP cases](docs/benchmarks/ft17-quality-v1.md) |
| Does the index survive recreation? | [Docker build](docs/benchmarks/ft17-docker-build-v1.md) and [runtime results](docs/benchmarks/ft17-runtime-v1.md) |
| Why serialize specification requests? | [Lock policy experiment](docs/benchmarks/ft17-abba-v1.md) |
| Why retain human review? | [Qwen evaluation](docs/benchmarks/trim-notes-qwen-v1.md) |
| Does reranking help? | [Separate 84-requirement benchmark](examples/trim_v2/RESULTS.md) |

The larger retrieval benchmark is independent of the six-record UI pilot.
The [CI workflow](.github/workflows/ft17-quality.yml) exercises the offline
suite. Run these from backend. Stop the native API before the live suite.
The final HTTP command requires a running API, either native or Docker.

```bash
FT17_LIVE=0 poetry run python -m pytest -q -rs @ci/ft17-tests.txt
FT17_LIVE=1 poetry run python -m pytest -q -rs @ci/ft17-tests.txt
```

```bash
poetry run python -m evaluation.ft17_quality
```

## Future extensions

Keep Streamlit for the first release and reconsider Next.js after feedback.
Before adding public manuals, record the publisher, original URL, license,
edition, redistribution terms and stable section or page IDs. Keep restricted
documents local. Separate product namespaces and keep evaluation labels
outside runtime inputs. Validate new vocabulary on independent questions.
The [legacy EC2 workflow](docs/legacy/ci-cd.yml.example) is archived for
reference. A future cloud deployment should use a separate network design.
