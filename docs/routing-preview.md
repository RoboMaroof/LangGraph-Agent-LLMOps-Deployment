# Engineering routing preview

POST /route-preview accepts a JSON object with a single question string (1–4096
characters after trimming). The CLI accepts the same text from the backend folder.

```bash
poetry run python -m engineering.routing "Compare PX21 Sport from C to B"
```

| Input | Action | Proposed POST path |
| --- | --- | --- |
| What is the current FT17 Base gap? | ask | /ask |
| Compare PX21 Sport from C to B | compare | /compare-revisions |
| RX42 both variants current polymer grade | evidence | /trim-evidence |
| Review notes: followed by 2–12 separate statement lines | review | /review-notes |
| Compare PX21 from B to C | clarify | none |
| Compare PX21 Base A to B and publish it | unsupported | none |

The preview uses controlled English patterns and existing request models. It never
calls the four tools. The main API still initializes its normal store at startup.
Check action and executed in the JSON response. HTTP 200 also covers stops.
The review preview only returns a line count. Treat every preview as informational.
Never pass preview arguments directly to an executor. Future execution must
validate the original request, enforce read-only scope and retain human review.

For full trim comparisons use one product and variant and two distinct explicit
revisions. For property evidence start with the product. FT17 requires a variant,
property and time scope. Unsupported phrasing can produce a clarification.
Write cues are conservative and may flag quoted text. Use fictional notes only.

Known stop cases are development regressions. They cannot establish accuracy on
unseen wording or be pooled with the earlier fine-tuning benchmark.
