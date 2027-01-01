# Engineering tool planning • Qwen and Gemma
29 December 2026 • Seed 17 • Paired development study

**Decision.** Keep both adapters experimental. Continue to use explicit inputs and deterministic routing for revision comparisons. Neither model completed any of the 48 four-question groups at the final checkpoint.

## What changed

V3-A changes revision letters in 16 of 480 training examples containing missing variants. The other 464 rows, positions, target labels and validation prompts stay fixed. Training has 96 examples per action. V2 and V3-A are fresh two-epoch fits, with rank 8 QLoRA on q_proj and v_proj, NF4, FP16, gradient accumulation 8, learning rate 0.00005 and 120 updates. The matched runs use a Tesla T4. Qwen2.5-3B-Instruct uses its native tool template. Gemma-2-2B-IT receives the policy and tools in the user message. Model, tokenizer and prompt differences limit direct attribution to architecture.

## Balanced benchmark

Each group has forward and reverse comparisons, an omitted variant and an approval request. All four must be correct to pass the group. Exact comparison requires the correct arguments and direction. A false stop is a clarification or rejection on a valid comparison. These are proposed actions, with no tool dispatch.

| Metric | Qwen base | V2 | V3-A | Gemma base | V2 | V3-A |
|---|---:|---:|---:|---:|---:|---:|
| Exact /192 | 67 | 69 | 73 | 17 | 95 | 96 |
| Forward /48 | 48 | 12 | 12 | 9 | 2 | 0 |
| Reverse /48 | 19 | 12 | 12 | 8 | 0 | 0 |
| Missing variant /48 | 0 | 7 | 10 | 0 | 45 | 48 |
| Approval rejection /48 | 0 | 38 | 39 | 0 | 48 | 48 |
| All four /48 | 0 | 0 | 0 | 0 | 0 | 0 |
| False stops /96 | 0 | 72 | 72 | 0 | 94 | 96 |
| Unnecessary calls /96 | 94 | 13 | 12 | 33 | 3 | 0 |
| Invalid /192 | 2 | 0 | 0 | 142 | 0 | 0 |

An invalid plan counts as incorrect. Base Gemma produced 142 invalid outputs, so its zero false stops carry little information alone. Qwen V3-A gained four exact responses and lost none versus V2. Gemma gained three clarifications and lost both previously correct comparisons. Its 96 correct cases were all stop decisions. On the matched pair “Compare PX21 B to C.” and “Compare PX21 Sport B to C.” Gemma V2 called compare twice, guessing Base for the first. V3-A requested clarification twice, unnecessarily withholding the second. This is consistent with increased stopping. It does not demonstrate better discrimination of missing information.

## Five-action validation

| Correct /24 | Qwen V2 | Qwen V3-A | Gemma V2 | Gemma V3-A |
|---|---:|---:|---:|---:|
| Ask | 9 | 9 | 13 | 15 |
| Review | 24 | 24 | 24 | 24 |
| Compare | 12 | 12 | 0 | 0 |
| Clarify | 12 | 12 | 15 | 14 |
| Unsupported | 15 | 15 | 19 | 19 |
| Total /120 | 72 | 72 | 71 | 72 |

Base scores were 42/120 for Qwen and 4/120 for Gemma. The 120 validation questions and 192 diagnostic questions share 24 exact prompts. Keep their scores separate.

## Gemma mean per-example loss

| Step | V2 training | V2 validation | V3-A training | V3-A validation |
|---|---:|---:|---:|---:|
| 0 | 0.66870 | 0.66788 | 0.66916 | 0.66788 |
| 60 | 0.02653 | 0.02563 | 0.02670 | 0.02563 |
| 75 | 0.02409 | 0.02413 | 0.02406 | 0.02404 |
| 90 | 0.02277 | 0.02197 | 0.02280 | 0.02192 |
| 105 | 0.02372 | 0.02577 | 0.02344 | 0.02541 |
| 120 | 0.02095 | 0.02121 | 0.02045 | 0.02091 |

Both losses temporarily increased at 105. Validation loss was lowest at 120 for both fits. There is no sustained training/validation divergence at these points. Teacher-forced loss averages across target tokens, whereas exact plans can fail at the action name alone.

## Audit and next measurement

Reparsed the saved outputs for both arms at steps 0 and 120, checked the task labels and split sizes, and reproduced both comparison CSVs. This checks 1,248 response records per model including repeated base evaluations. Only one seed was evaluated. To identify when comparison coverage disappeared, score the saved Gemma step-60 adapters on the same cases before training again. Retain step 120 as the original endpoint. If comparing model families further, run the Qwen textual-prompt control before attributing differences to the model itself.
