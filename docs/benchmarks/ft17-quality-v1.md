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

## Local result on 25 December 2026

The selected seven test files passed 45/45 in 8.19 seconds with FT17_LIVE=1
on Python 3.10.17. A separate HTTP run passed 14/14 known cases. Routing
passed 14/14. Scope, provenance, supported text and comparison data each
passed 10/10. The four non-answer cases passed 4/4. These checks overlap.
They do not represent independent queries or a held-out accuracy estimate.
The live quality command evaluates /ask. It does not exercise Qwen.

## Broader offline regression suite

From backend, use pytest 8.3.5 and the versioned list of test files.

    poetry run python -m pytest -q -rs @ci/ft17-tests.txt

For CI, install ci/ft17-requirements.txt in a clean environment. It pins the
direct dependencies only. The workflow runs on pull requests or manual
dispatch and uploads JUnit XML for seven days. A branch push alone does
not trigger this workflow. Check any separate deployment workflow before
publishing a branch. Add new test modules to the list deliberately.

Two tests need the cached BGE model and the existing FT17 index. They skip
in CI. A temporary local Qdrant test still checks persistence and filtering.
To exercise the two live tests, stop the service that owns the local database
and prefix the pytest command with FT17_LIVE=1. Restart it before HTTP checks.
