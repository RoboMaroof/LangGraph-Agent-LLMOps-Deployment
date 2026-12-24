# Exterior trim retrieval experiment

PX21 and RX42 are fictional. Each has Base and Sport variants and revisions A, B and C. C is current. Seven requirements per document yield 84 passages. This development set and its labels were authored together. Reserve independently written queries for final validation.

From backend with BGE already cached, run

    poetry run python -m pytest tests/test_trim_retrieval.py -q
    poetry run python -m evaluation.trim_retrieval --out /tmp/trim-v2-baseline.json

Use a fresh output name for each run. The script uses the existing ingestion and CPU embedding modules. It searches all passages by cosine similarity with contextual text, query prefix and ID tie breaking. It does not use the FT17 database, metadata filters, a generator or a reranker.

The JSON saves the 20 highest scoring IDs and scores per question. For a paired comparison, rerank only these same candidates using the question and passage text. Keep evaluation labels and expected actions out of model inputs.

Scores average over 20 answerable questions. Recall@5 is the fraction of required IDs in the first five. rr5 averages to MRR@5, which rewards the rank of the first relevant passage. complete5 is the proportion of questions with every required ID in the first five. Recall@20 bounds the Recall@5 achievable by reordering the saved candidates. Five absent-answer questions are logged with empty metrics for later abstention testing. No answer quality is measured here.

The older FT17 run used different questions, filtering and cutoffs. Compare reranking against this baseline on the same corpus.
