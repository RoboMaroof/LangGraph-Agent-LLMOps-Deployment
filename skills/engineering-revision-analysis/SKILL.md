---
name: engineering-revision-analysis
description: Compare two revisions of one PX21 or RX42 exterior trim variant, report cited property changes and identify incomplete evidence. Use for fictional trim_v2 engineering change questions.
---

# Engineering revision analysis

Ask for the product (PX21 or RX42), variant (base or sport), and ordered pair of distinct revisions (A, B, C) if ambiguous. C is current in this fixture. Keep FT17 requests in the existing specification workflow. Decline cross-product and cross-variant comparisons here.

Run the read-only tool from the repository root. Substitute only the validated choices in the four argument positions.

```bash
cd backend
poetry run python -m engineering.trim_revision PX21 base B C
```

1. Verify the returned scope and direction. Exit 1 means evidence needs review. Quote the reason and withhold the comparison. Exit 2 means the inputs need correction. Treat other failures as unavailable.
2. Require action `compare` and eight properties. Summarise changed and unchanged counts. Report the previous and new values with units, signed nominal deltas, and tolerance changes. Keep centre and outboard clearances separate.
3. Cite both requirement IDs, filenames and line numbers for each reported change. Colour and texture share a source. Do not infer design rationale or release approval.
4. Include unchanged rows if requested. If the user asks for verification, quote the exact source text. These fictional examples cannot approve an engineering release.

For PX21 base B to C expect four changes. Outboard clearance rises by 0.5 mm, colour becomes graphite, polymer grade becomes PX-12 and gloss decreases by 1 GU. Centre clearance stays at 3.0 ± 0.4 mm.
