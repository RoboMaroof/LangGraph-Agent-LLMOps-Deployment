# Tool planning replay and decision

## Qwen2.5 3B Instruct diagnostics

The 24 paired development cases produced 7 valid full plans, 3 valid correct routes and 2 exact plans. The other 17 responses were parseable. Eleven omitted required values and six populated fields that should have been empty. Ten rejected plans had the expected action, so raw action agreement was 13/24. Credit for executable plans must still require validation. These reasons describe the replay only.

Action-only produced 24 valid outputs and 11 correct actions. It proposed tools on 8/9 stop cases, missing all five clarification opportunities. Median time across attempts fell from 553.00 ms to 146.23 ms. Both output instructions and schema changed, so the difference cannot be attributed to schema alone.

## Offline replay

From backend with both prior patches applied, run this command.

```bash
poetry run python -m evaluation.tool_guard ~/LangGraph-Experiments/tool-plans/diagnostics-v1.json --out ~/LangGraph-Experiments/tool-plans/guard-v1.json
```

The replay checks the protocol, case IDs, questions, expected plans and stored validation against raw generations. Only scoring uses the expected plans. It never calls Ollama or an engineering tool. Keep the original report for repeatability.

The candidate guard preserves every rules stop. For a proposed tool it requires the same action from the action-only model, using only rule-derived arguments. Disagreement defers the request and gets no credit. A correct tool requires the entire expected plan. Incorrect tools include wrong arguments and unnecessary calls. Missed tools count actionable requests receiving no tool proposal.

Using the printed action sequence from the laptop, rules got 21/24 exact (12/15 actionable, 9/9 stops). The guard got 17/24 (8/15 actionable, 9/9 stops). Cases 1, 9, 11 and 12 lost correct proposals. Cases 4, 6 and 8 remained rule misses. No new actionable request can be recovered by a veto alone. Keep this policy experimental.

## Counterexamples

Eight deliberately difficult inputs challenge the frozen v1 lexical baseline separately. These target compound requests involving approval or publication, ambiguity, unsupported revisions and whitespace-only notes. All eight miss their expected action, six by proposing a tool. This is a selected set of failure examples, not an estimate of deployment accuracy. There are no Qwen predictions for these additional cases.

Preserve the reference baseline. Develop stricter scope checks separately and test on new requests before enabling any model-driven tool calls.
