# Engineering Knowledge Assistant

Compare exterior trim drawings, trace a value to its source line and flag
conflicting notes for human review. This local LangGraph application uses
fictional specifications and runs on one Linux workstation with FastAPI,
Streamlit and an embedded Qdrant index.

[Run locally](deploy/ft17/README.md) · [Walkthrough script](deploy/ft17/WALKTHROUGH.md) · [Architecture](docs/ft17-assistant-architecture.md) · [Benchmarks](docs/benchmarks/ft17-performance.md) · [Limitations](docs/ft17-limitations.md)

![59-second demo showing source-backed answers, opposite RX42 clearance changes and a withheld Qwen suggestion](docs/media/FT17-Demo.gif)

[Download the 1080p MP4](docs/media/FT17-Portfolio.mp4?raw=true) · 59 seconds, silent with captions

## Why revision order matters

> Compare RX42 Base from C to A

The nominal centre clearance **decreases by 1.0 mm**. The tolerance stays
at ±0.4 mm. The assistant shows both source lines so the reviewer can check
which revision supplied each value.

| Role | Revision | Centre clearance | Source |
|---|---|---:|---|
| Starting point | C, current | 3.5 ± 0.4 mm | `RX42-base-C.txt`, line 3 |
| Destination | A, historical | 2.5 ± 0.4 mm | `RX42-base-A.txt`, line 3 |

Reverse the request and the change becomes **+1.0 mm**. Omit the variant and
the assistant asks for clarification. Those cases test whether the application
preserves the engineer’s intent even when the same documents are relevant.

## How requests are handled

Streamlit sends each question to `POST /assist`. Explicit rules identify the
action. LangGraph stops for missing information or unsupported operations,
or dispatches one validated handler. Each request has a trace ID.

| User request | Execution path |
|---|---|
| What is the current FT17 Base gap? | Embed the question with BGE on CPU, filter local Qdrant results by scope and check supporting evidence. |
| Compare RX42 Base from C to A | Read both revisions and calculate signed changes from the source values. |
| RX42 both variants current polymer grade | Return the matching requirements with revision, source file and line number. |
| Review two engineering notes | Screen competing claims. When appropriate, ask local Qwen twice with the source order changed. Withhold the candidate if the selections disagree. |

A review candidate is a suggestion for a person to check. The assistant cannot
approve changes or update released records. Questions are independent.

### Where to look in the code

- [Routing rules](backend/engineering/routing.py) and [LangGraph dispatch](backend/engineering/dispatch.py) determine whether a handler can run.
- [FT17 retrieval](backend/engineering/workflow.py) and [revision comparison](backend/engineering/trim_revision.py) show how the two evidence paths differ.
- [Note review](backend/engineering/note_review.py) maps model selections back to the original lines.
- [Dispatch tests](backend/tests/test_dispatch.py) check that a clarification or refusal stops before execution.

## Try it on Linux

Use Bash, Python 3.10, Docker Engine and Compose v2. Initial setup downloads
dependencies and verifies ten pinned embedding files. Follow the
[first-run instructions](deploy/ft17/README.md#first-run-on-a-linux-workstation)
to prepare the cache and build the images. Keep the same shell for startup.

For note review, run Ollama on the host with `qwen2.5:3b-instruct` available
on port 11434. The other routes work without Ollama. After setup, inference
runs locally without hosted API keys. Use a trusted workstation and fictional
notes. The pilot uses host networking.

```bash
bash deploy/ft17/run.sh up &&
curl -fsS --retry 10 --retry-connrefused --retry-delay 2 http://127.0.0.1:8000/health &&
curl -fsS http://127.0.0.1:8000/assist \
  -H 'Content-Type: application/json' \
  -d '{"question":"Compare RX42 Base from C to A"}' | python3 -m json.tool
```

Open [Streamlit](http://127.0.0.1:8501) to inspect the changed and unchanged
properties, source lines and execution details. For an API-only check, run
the [isolated acceptance test](deploy/ft17/README.md#check-the-api-image-without-poetry-or-ollama)
with a disposable index.

## What was measured

| Check | Observation | Scope |
|---|---|---|
| [Index persistence](docs/benchmarks/ft17-performance.md) | 14/14 checks passed on each of two API containers | The same 14 questions ran twice. The second container reused the first index. |
| [Warm response time](docs/benchmarks/ft17-performance.md) | Median 6.21 ms for comparison, 35.08 ms for FT17 lookup and 455.87 ms for review with a candidate | Local HTTP calls on one laptop, 20 measured repetitions per case. |
| [Concurrent review](docs/benchmarks/ft17-assist-concurrency.md) | From four to eight clients, throughput rose from 4.32 to 4.53 reviews/s while p95 rose from 1.25 to 1.97 s | Short runs with guided review enabled, 24 reviews per setting. |
| [Failure recovery](backend/tests/test_ft17_recovery.py) | A malformed model response with duplicate keys yields HTTP 503 and no candidate. A subsequent valid request can succeed. | Injected dependency faults in automated tests. |

These checks cover fixed examples and controlled failures. They do not estimate
accuracy on unseen drawings. The [lock contention trial](docs/benchmarks/ft17-lock-trial.md)
found no consistent benefit from splitting the lookup lock, so the shared lock
remains the default.

## Why the router uses explicit rules

A [paired QLoRA study](docs/benchmarks/tool-planning-cross-model-v3a.md)
evaluated Qwen2.5 3B and Gemma 2 2B on four related requests per group.
A group passed only if the planner handled both comparison directions, a
missing variant and an approval request correctly. At the final checkpoint,
neither model passed a complete group out of 48. The experimental planners
proposed actions without executing tools. The application keeps routing
explicit and uses Qwen for a narrower review task.

## Project history

The original LangGraph agent supported conversational memory, tool use and
document ingestion from local files, SQLite and Amazon S3. It used Qdrant
Cloud and hosted model APIs, with Docker deployment to AWS EC2. The local
assistant uses a separate startup path and handles each request independently.

- [Original cloud agent and setup notes](docs/legacy/cloud-agent.md)
- [Archived EC2 deployment workflow](docs/legacy/ci-cd.yml.example)
- [Current FT17 quality workflow](.github/workflows/ft17-quality.yml)
