# Three-minute local walkthrough

Use only the fictional requirements. Start the local services first and open
http://127.0.0.1:8501. Keep the execution details and evidence panels available.
Each question is independent.

| Time | Ask | What to show |
| --- | --- | --- |
| 0:00 | What is the current FT17 Base gap? | Revision B, 4.0 mm ± 0.5 mm, source FT17-base-B-01. |
| 0:30 | Compare RX42 Base from A to C | Centre clearance increases by 1.0 mm. Open the source lines and point out the unchanged colour. |
| 1:00 | Compare RX42 Base from C to A | The sign flips to −1.0 mm. Check that the before and after sources also swap. |
| 1:25 | RX42 both variants current polymer grade | Base RX-22 and Sport RX-23. Check revision C and both source identifiers. |
| 1:50 | Compare PX21 from B to C | Show the clarification request for the missing variant. |
| 2:05 | PX21 Base A gloss and approve it | Verify that the assistant declines the approval request without executing a lookup. |
| 2:25 | Run the note review below | Inspect the two source orders and the human-review decision. End by clearing the conversation. |

Use Shift+Enter to separate the lines. Review requires local Ollama with
`qwen2.5:3b-instruct` available on port 11434.

```text
Review notes:
The released drawing requires a centre gap of 3.9 mm.
The gauge measured a centre gap of 3.6 mm.
```

A measurement is evidence about a sample. It does not supersede a released
requirement. A candidate is a suggestion for human verification. If the model
is unavailable or the checks disagree, show the actual outcome.

## Explain the architecture

Streamlit sends a request to FastAPI. The LangGraph workflow selects a route.
A missing scope or unsupported operation can stop before execution. FT17 lookup
uses local embeddings and a persistent index. Revision comparison uses the
specified order and source requirements. Note review uses local Qwen.
Use the trace ID to connect the displayed response to the backend event.

## Explain the evidence

The 14-case check covers a fixed FT17 fixture. Running it twice tests persistence
across containers with the same questions. It provides no estimate of accuracy
on unseen engineering records. Report any optional feature flags used during
the demonstration. Keep private notes, credentials and real drawings off screen.
