# Engineering Knowledge Assistant

This additive integration requires the existing feature/local-runtime backend through d949d9c, cached BGE and the populated six-point FT17 collection. Keep the original CLI experiments as regression fixtures. No environment variables containing cloud credentials are needed for /ask.

## Verification

Run from backend with the API and other local Qdrant processes stopped. The embedded database supports a single owner.

    poetry run python -m pytest tests/test_engineering.py -v
    FT17_LIVE=1 poetry run python -m pytest tests/test_engineering.py -v
    poetry run python -m engineering "Compare the base gap from revision A to revision B."

The first command skips live integration. The second loads the cached model and checks four questions through FastAPI. If no index exists, run poetry run python -m ingestion.qdrant_pilot first.

## Local demonstration

From backend, start one worker.

    poetry run uvicorn engineering.api:app --host 127.0.0.1 --port 8000

Open /docs and try POST /ask with {"question":"Current base nominal gap?"}. Existing /health and /generate routes are also mounted. Only /generate requires Ollama. Keep this server local.

From the repository root in a second terminal, use the Python environment containing the original frontend dependencies (Streamlit and requests).

    python -m streamlit run frontend/engineering.py --server.address 127.0.0.1

If a separate frontend environment is needed, run these from the repository root.

    python3.10 -m venv ~/.venvs/eka-ui
    ~/.venvs/eka-ui/bin/python -m pip install -r frontend/requirements.txt
    ~/.venvs/eka-ui/bin/python -m streamlit run frontend/engineering.py --server.address 127.0.0.1

## Design and limits

The CLI and API call Assistant.ask. A typed plan identifies the property, variants and periods. One question embedding serves each scoped search. The adapter queries the two highest scoring candidates per target. This covers the two facts in each FT17 specification. It does not guarantee completeness on a larger corpus. The renderer uses Decimal for numerical differences and cites the matched source. Scores are similarities, not probabilities. A missing match describes only evidence retrieved.

The adapter temporarily reuses the previous collection name function and fact extractor. The parser covers a narrow vocabulary and may misunderstand complex queries. Only fictional FT17 is implemented. Do not use this demonstration for engineering decisions.

## Release plan

Keep Streamlit for the first release. Revisit Next.js afterward. Before adding public manuals, record publisher, original URL, license, edition, redistribution terms and section or page IDs. Keep documents locally supplied when redistribution is unclear. Separate product namespaces and split evaluation questions from runtime inputs. Check new wording with live retrieval. Compare reranking on larger candidate pools before changing defaults. Add LangGraph routing and timings around the shared service. Run offline CI separately from manual integration and disconnect the historical EC2 deployment before merging to main.
