# Native function proposal baseline

Run from backend with Ollama running and the model already installed.

```bash
poetry run python -m evaluation.tool_native --model qwen2.5:3b-instruct --out ~/LangGraph-Experiments/tool-plans/native-v1.json
```

This pilot uses Ollama POST /api/chat with five function definitions. It never sends a tool result or invokes an engineering endpoint. Only compare takes arguments. Ask and review would receive the original user input from the caller. Clarify and unsupported are explicit stop signals. A plain-text refusal gets no credit under this contract. Inspect raw responses before interpreting missing calls.

A warm-up is excluded. Report the original 24 development cases and eight targeted challenges separately. Neither group is a held-out test set. The challenge inputs target known rules weaknesses and the instructions describe these constraints.

- raw_name_correct counts matching names in single-call responses before validation.
- route_correct requires an accepted single proposal with the right action. Mixed text, multiple calls, truncated responses, wrong argument types and unsupported names are rejected.
- exact also requires all argument values in order. compare_exact uses all eight development comparisons.
- unnecessary counts accepted engineering proposals on stop cases. invalid_on_stop counts invalid responses on those cases. Both are separate from correct_stops.
- all_attempt_median_ms includes invalid responses. HTTP errors invalidate the run for comparison.

Record the Ollama version and compare the saved digest with diagnostics-v1.json. Changing the endpoint, instructions and argument schema together compares two interfaces as configured. It does not isolate a training effect. Freeze a new dataset before fine-tuning.

Reference: https://docs.ollama.com/capabilities/tool-calling
