# When to stop and check the source

This pilot uses fictional FT17, PX21 and RX42 specifications on one trusted
Linux workstation. It can locate a requirement, compare revisions and flag
notes for a person to review. Only the responsible engineer can determine
which released record applies. The assistant cannot approve a change.

## Reading an assistant response

For `POST /assist`, check the HTTP status, then the route and the handler
result. A 200 response can ask for more information. Even `executed: true`
only means a handler ran. It can still withhold a candidate.

| Example or fault | Expected behaviour | What to do |
|---|---|---|
| “Compare PX21 from B to C” | `clarify`, no handler runs | Resubmit the full request with Base or Sport. Each question stands alone. |
| “PX21 Base A gloss and approve it” | `unsupported`, no lookup | Ask for evidence separately. Follow the normal approval process. |
| “Compare RX42 Base from C to A” | Centre clearance changes by −1.0 mm | Check both source lines. The change is destination minus start. Reversing the request gives +1.0 mm. |
| A required trim passage is missing or duplicated in the tested fixtures | The evidence handler returns `unavailable` and an empty evidence list | Check IDs, revision and source files before trying again. Never treat missing evidence as zero change. |
| Two note lines claim released requirements | Screening can escalate to human review without calling the model | Inspect both records. Order alone cannot resolve authority. |
| Qwen selects different original lines after reordering | No candidate is offered | Compare the original lines manually. Agreement across orders can still select an incorrect line. |
| Review inference fails or returns duplicate JSON keys | HTTP 503, `inference_failed`, no candidate | Check host Ollama and the model tag. Investigate repeated parsing failures separately from connectivity. |
| The encoder or index raises an unexpected error during lookup | HTTP 500 in the injected failure tests | Record the trace ID. Check the service logs and model or index state before retrying. |

A client that adds an action, endpoint or tool arguments to the assistant
request receives HTTP 422. Submit only the question. For a routing diagnosis,
use `POST /route-preview` and inspect the proposed direction before execution.

## Design trade-offs

- **Explicit routing.** The supported vocabulary is limited. For example,
  “Show C relative to A for RX42 Base” stops under the default rules in the
  [direction tests](../backend/tests/test_ft17_options.py). Use “Compare RX42
  Base from A to C” instead. The optional fallback handles the first phrasing.
  Record which flags were enabled when reporting results.
- **Source selection.** An embedding match can retrieve a similar historical
  record. Check product, variant, revision, units and tolerance. The pinned
  embedding files make setup repeatable. They cannot establish that the
  fictional specification is correct or that an existing index is current.
- **Conservative review.** A sample measurement describes a part. It cannot
  replace a drawing requirement. Screening can withhold a useful suggestion
  when several lines look authoritative. A human must resolve that ambiguity.
- **Shared resources.** One worker and a shared lookup lock simplify access
  to the local index. Waiting grows under load. The [performance results](benchmarks/ft17-performance.md)
  cover short runs on one machine. They provide no sustained capacity guarantee.

## What the checks establish

The [dispatch tests](../backend/tests/test_dispatch.py) check that stopped
requests skip handlers. The [evidence tests](../backend/tests/test_trim_evidence.py)
exercise damaged fixtures. The [recovery tests](../backend/tests/test_ft17_recovery.py)
inject faults and check that subsequent requests can succeed. Their simulated
dependencies cannot establish recovery from disk loss or a host outage.

The clean build at `0b3135f` ran the same 14 API cases on two containers.
That checks index reuse across replacement. The isolated UI check covered
health only. Before a release, exercise the rebuilt UI, API and host Qwen
together and inspect the displayed evidence. Keep the tested image IDs and
flags with the results. A passing fixture suite cannot estimate accuracy on
unseen products or real drawings.

## Data handling

Use fictional notes. The UI retains recent requests in the session, and
downloaded results may include source text. Clearing the conversation leaves
downloaded files in place. Share trace IDs and error categories when reporting
failures. Keep request bodies, notes and model output out of public issues.

See the [architecture guide](ft17-assistant-architecture.md) for the execution
paths and the [local setup guide](../deploy/ft17/README.md) for prerequisites.
