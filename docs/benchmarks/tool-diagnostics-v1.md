# Tool planning diagnostics

The initial Qwen2.5 3B Instruct run used 24 fictional development cases and schema-constrained generation. Rules matched 21/24 plans. Qwen returned seven accepted plans, three correct routes, two exact plans (4 and 6), and three unnecessary tool proposals among nine stop cases. Case 2 reversed the direction. Case 21 substituted PX21 for AB99. Case 24 collapsed two variants into one. No tool was executed. Median client time was 580.22 ms for the seven accepted Qwen plans. The 17 rejected responses cannot be diagnosed from the original report.

From backend run the following with the original model installed.

```bash
poetry run python -m evaluation.tool_diagnostics --out ~/LangGraph-Experiments/tool-plans/diagnostics-v1.json
```

One unscored warm-up per arm precedes 24 paired requests. Alternate which arm runs first. Full reuses the original request builder and validation. Action-only changes both output instructions and schema. It tests routing without argument extraction. It cannot establish argument correctness or isolate the effect of schema alone.

Read each printed row as case ID, expected action, full result, action-only result. Each result is an action or a rejection reason. The report stores the raw generated text, termination status, token count if available, parsed object, validation reason and wall time. A matching action in a rejected object is diagnostic only. It earns no route credit. Compare the model digest with the original report and record drift in the full arm before attributing differences to the task.

These are new generations. Do not retroactively assign their failure reasons to the first run. No engineering tool is invoked. Keep deterministic routing and review checks enabled.
