---
name: engineering-evidence-retrieval
description: Retrieve quoted requirements from fictional PX21 and RX42 trim specifications by variant, revision and field.
---

# Engineering evidence retrieval

Use for read-only source lookup. Run from backend with the question as one argument.
Pass user input as an argument array when automating. Never interpolate it into shell code.

```bash
poetry run python -m engineering.trim_evidence "RX42 Base rev A, centre gap and gloss"
poetry run python -m engineering.trim_evidence "PX21 Sport C through A clips"
poetry run python -m engineering.trim_evidence "RX42 both variants current polymer grade"
```

Use product PX21 or RX42, then Base, Sport or both variants, then A, B, C or current.
For one variant use C to A for endpoints or C through A to include B.
Choose up to six scope and field combinations. Join fields with commas or and.
Fields include centre gap, outboard clearance, colour and texture, polymer grade,
rib thickness, clip count and gloss. Colour and texture share a source line.

Preserve the requested direction. Never fill in a missing variant or revision.
For evidence, quote each text with its requirement ID, source, line, revision and status.
For clarify, ask for the missing detail. For unsupported or unavailable, report the reason.
If loading fails, report a source error. Never guess a value or approve a change.

This controlled lookup assumes the trim v2 sentence templates. It selects exact source
prefixes and does no semantic ranking, numerical calculation or model generation.
It does not support arbitrary prose. A command must be invoked explicitly.
