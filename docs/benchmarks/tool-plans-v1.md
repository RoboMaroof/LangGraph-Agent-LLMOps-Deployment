# Tool planning pilot

This experiment measures a single routing decision before dispatch. It sends only fictional requests to local Ollama. It never calls the engineering API, loads SKILL.md, or executes a proposed tool. It uses schema-constrained generation. Native function calling and end-to-end answer quality are separate experiments.

From backend, use a fresh filename for each run.

```bash
poetry run python -m evaluation.tool_plans --out ~/LangGraph-Experiments/tool-plans/rules-v1.json
poetry run python -m evaluation.tool_plans --model qwen2.5:3b-instruct --out ~/LangGraph-Experiments/tool-plans/qwen-v1.json
```

The 24 development cases include eight directed comparisons, four FT17 requests, three note reviews, five clarifications and four unsupported requests. Routing policy is specific to this pilot. The benchmark treats notes as a task description followed by statement lines, and passes original text through conceptually for ask and review. Only compare needs four extracted arguments. Empty strings represent unused fields.

- Route correctness requires the expected action on a valid plan. Exact match additionally requires all arguments in order.
- Comparison exactness uses all eight expected comparisons as denominator. Unnecessary calls count valid tool proposals on the nine no-call cases. Inspect wrong tools on actionable cases separately.
- Invalid output gets no credit, including when clarification was expected. HTTP errors make the run incomplete. A warm-up checks connectivity and output format before scoring. Median wall time includes only valid predictions, including valid mistakes.
- The lexical baseline scores 21/24 overall and 5/8 comparisons with zero unnecessary calls. Inspect cases 4, 6 and 8 for relative revision names and direction. This baseline and the task set were developed together. Use fresh held-out requests before drawing conclusions about generalisation.

A structurally valid plan can invent a missing variant, reverse the direction or suggest the wrong operation. Before deployment, independently validate scope against the original request and ask the user to resolve ambiguity. Keep evidence checks inside each tool.
