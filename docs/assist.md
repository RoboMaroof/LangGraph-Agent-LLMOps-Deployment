# Single-request engineering assistant

POST /assist with a JSON object containing only question. Use the controlled
patterns in routing-preview.md. The preview endpoint remains read-only and never
executes tools. The execution endpoint independently routes the original input.
It accepts no caller-selected tool, arguments, model, URL or path.

Each request runs one LangGraph route node and at most one tool node. There is no
conversation history or automatic retry. For clarify and unsupported, executed is
false and result is null. For tool calls inspect the nested result, since executed
means the handler ran and does not establish that an answer was found.

| Route | Inspect |
| --- | --- |
| ask | result.action, evidence and FT17 retrieval diagnostics |
| compare | result.action, ordered revisions and items |
| evidence | result.status and evidence |
| review | result.reason, sources and candidate. Human verification is required. |

Review requests start with Review notes: on its own line followed by 2–12
statements. Use fictional notes only. The response can contain source text.
Conflicting authority cues can skip inference. Other reviews may call local Ollama.
HTTP 503 indicates review inference failure. HTTP 422 means an invalid request
body. Check the X-Trace-ID header on dispatched requests and the outer steps
and elapsed_ms fields. Direct /ask telemetry remains separate.

Example using a local Docker deployment

```bash
curl -sS http://127.0.0.1:8000/assist -H 'Content-Type: application/json' -d '{"question":"PX21 Sport C through A clips"}'
```
