# FT17 answer checks

The 25 December 2026 manual review covered four UI flows. The drawing example
selected source 2 in 2006.44 ms and withheld in 221.16 ms after rotation.
The competing requirements triggered the wording screen without inference.
The Base A to B comparison gave +1.0 mm and cited both requirements.
The underspecified gap question asked for the variant with zero searches.
These observations establish integration behavior only.

## Automated regression gate

Run from backend with the local API already serving on port 8000.

    poetry run python -m evaluation.ft17_quality --out /tmp/ft17-quality.json

Use a fresh filename each time. Any failed case returns exit code 1.
Ten questions reuse the HTTP benchmark. Four add finish and clearance coverage.
Only the question goes to /ask. All cases are known development examples.

| Check | Denominator | Rule |
| --- | ---: | --- |
| route | 14 | Expected action |
| scope | 10 | Citations match the required IDs in order |
| provenance | 10 | Cited IDs match returned evidence and every source field matches the fixture |
| supported_text | 10 | Reconstruct exact claims from the cited files, including signed deltas and tolerances |
| comparison_data | 10 | Check structured UI data against the same sources, including null for single answers |
| non_answer | 4 | Expected clarification, abstention or review text and no evidence or comparison |

A Sport value can have perfect source support while failing a Base request.
A correct Base ID can accompany an invented value. Report each check separately.
A case passes only if all applicable checks pass. HTTP errors stay in the denominator.
These strict checks measure relevance through scope and faithfulness through
template agreement for this fixture. They reject even harmless wording changes.
They do not score arbitrary prose, note review quality or unseen questions.

## Continuous integration

The pull request and manual GitHub Actions workflow uses a small Python 3.10
test environment. The in-memory store supplies every in-scope row. The real
FastAPI and LangGraph paths execute. Model calls in review tests are simulated.
Run the loopback command separately to exercise BGE and Qdrant. The workflow
has no deployment step. A passing run does not enforce merge protection by itself.
