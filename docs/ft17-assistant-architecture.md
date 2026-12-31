# Engineering assistant architecture

The local assistant answers questions about fictional exterior trim specifications.
It can compare released values and suggest a line for human review. It cannot
approve a change, update a drawing or turn a measurement into a requirement.

[Run locally](../deploy/ft17/README.md) · [Three-minute walkthrough](../deploy/ft17/WALKTHROUGH.md)

## Runtime on one Linux host

```mermaid
flowchart TD
    Browser["Browser"] --> UI["Streamlit · 8501"]
    UI --> API["FastAPI · 8000"]
    API --> Ask["FT17 lookup"]
    API --> Trim["PX21 and RX42 handlers"]
    API --> Review["Note review"]
    Ask --> Encoder["BGE on CPU"]
    Encoder --> Index["Local Qdrant index"]
    Trim --> Sources["Revision source files"]
    Review -->|When needed| Ollama["Host Ollama · 11434"]
```

The UI and API are separate containers using Linux host networking. The API
runs a single worker. It opens Qdrant in local mode against the index volume.
There is no separate Qdrant server in this pilot. The UI sends a complete
request each time. Visible conversation history does not resolve missing scope.

The API image contains the pinned embedding files. The optional local Qwen
service runs on the host. A network connection is needed to acquire dependencies
and model files during setup. Runtime inference uses local services. Keep the
pilot on a trusted workstation and use fictional data.

## One request through the assistant

```mermaid
flowchart TD
    Entry["POST /assist"] --> Route["Interpret request"]
    Route -->|Missing scope| Clarify["Ask for clarification"]
    Route -->|Unsupported operation| Stop["Decline request"]
    Route -->|Executable action| Validate["Validate typed arguments"]
    Validate --> Ask["ask"]
    Validate --> Compare["compare"]
    Validate --> Evidence["evidence"]
    Validate --> Review["review"]
```

[Routing](../backend/engineering/routing.py) uses explicit rules. The
[LangGraph dispatcher](../backend/engineering/dispatch.py) runs at most one
handler. The branches in the diagram are alternatives. A handler can itself
run several graph nodes. The assistant invokes Python handlers in process.
The dedicated HTTP endpoints below expose the corresponding capabilities.

| Action | Dedicated endpoint | Behaviour |
| --- | --- | --- |
| ask | `POST /ask` | Interpret FT17 scope and retrieve evidence if needed. |
| compare | `POST /compare-revisions` | Compare a specified variant in the requested revision order. |
| evidence | `POST /trim-evidence` | Return source text, requirement IDs, scope and source lines. |
| review | `POST /review-notes` | Screen claims, then escalate or check consistency across two orders. |
| clarify | None | Return the missing-scope reason without execution. |
| unsupported | None | Stop before executing an unsupported request. |

Use `POST /route-preview` to inspect a decision without executing it. For an
executed request inspect `action`, `executed`, `steps`, `result` and `trace_id`.
A successful HTTP response can be a clarification. Check the action before
displaying a result.

### Example: direction and missing information

“Compare RX42 Base from C to A” asks for the destination minus the starting
value. Centre clearance changes from 3.5 to 2.5 mm, so the signed change is
−1.0 mm. Reversing direction gives +1.0 mm. “Compare PX21 from B to C” omits
the variant. Ask the user to supply it. Choosing Base by default would make a
well-formed comparison answer the wrong question.

## Evidence paths

The [FT17 graph](../backend/engineering/workflow.py) can pass directly from
interpretation to resolution when a search is unnecessary. Otherwise it embeds
the question once. The [store](../backend/engineering/store.py) filters by
product and variant, plus current status or an explicit revision. Each target
returns up to two candidates. Resolution checks the evidence before rendering.

The [trim evidence graph](../backend/engineering/trim_graph.py) first determines
the scope and requested fields. Retrieval runs only for a ready request.
[Revision comparison](../backend/engineering/trim_revision.py) keeps the
before and after records attached to the values. For an evidence check, inspect
the revision and source line even when the displayed values happen to agree.

## Review and failure handling

```mermaid
flowchart TD
    Input["Independent note lines"] --> Screen["Screen release wording"]
    Screen -->|Two or more flagged lines| Escalate["Human review without candidate"]
    Screen -->|Otherwise| Check["Check original and rotated order"]
    Check -->|Same nonzero source| Quote["Quote source for human review"]
    Check -->|Disagreement or both withheld| Escalate
    Check -->|Inference or parsing failure| Fail["HTTP 503 without candidate"]
```

[Review orchestration](../backend/engineering/review_api.py) calls
`qwen2.5:3b-instruct` only when screening permits. The
[review parser](../backend/engineering/note_review.py) rejects duplicate JSON
keys and maps each selected position back to its original line. For two notes,
choosing position 1 then position 2 can identify the same source. Even agreement
is a suggestion. A human remains responsible for interpreting the notes.

## Operations and verification

The [API middleware](../backend/engineering/api.py) correlates `/ask` and
`/assist` responses using `X-Trace-ID`. Structured events include timings
and route-specific fields. The dispatcher excludes note text, arguments and
evidence from these events. Responses and downloaded results can still contain
source text. Inspect the trace ID and error type before investigating a failure.

| Compose flag | Default | Purpose |
| --- | --- | --- |
| `FT17_DIRECTION_FALLBACK` | 0 | Try additional directional phrasing after a clarification decision. |
| `FT17_GUIDED_REVIEW` | 0 | Add guidance to the two-line review prompt. |
| `FT17_SPLIT_LOCKS` | 0 | Experiment with separate embedding and retrieval locks. |

The default lock protects the shared FT17 lookup path. A trial with both
directional fallback and guided review enabled does not establish default-mode
performance. Record the flags alongside the image ID and source commit.

1. [Verify the BGE lock](../deploy/ft17/BGE.md). Rebuild the index separately
   if the embedding revision changes. Its name alone cannot verify the weights.
2. [Check the API image](../deploy/ft17/check_image.py) on a disposable volume.
   The same 14 cases run twice to check reuse across container replacement.
3. Check the UI and local model together using the walkthrough. A health
   response alone cannot verify the model or the complete user journey.

## Experimental boundary

The Gemma 4 E2B adapter study evaluates proposed tool plans separately. Its five
actions omit the dedicated evidence route. The deployed router does not use the
adapter to select actions. A valid model call can invent a missing variant, so
any future integration must independently verify scope before execution.
