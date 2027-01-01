# Trim v2 retrieval decision · 24 December 2026

Keep BGE as the default. Evaluate MiniLM over five candidates on new questions before enabling it. The FT17 app uses a separate, scoped retrieval path.

| Method | Single Hit@1 | Complete@3 | Complete@5 | MRR@5 | Macro Recall@5 |
|---|---:|---:|---:|---:|---:|
| BGE | 6/10 | 17/20 | 20/20 | 0.85833 | 1.000 |
| MiniLM over 20 | 10/10 | 18/20 | 19/20 | 0.96000 | 0.975 |
| MiniLM within five, replay | 10/10 | 19/20 | 20/20 | 1.00000 | 1.000 |

Ubuntu CPU run on 84 fictional requirements. Five unsupported queries were excluded from quality scores. The 20-candidate reranker added a warm median of 99.88 ms across all 25 requests. The replay reused its scores and has no live five-candidate timing.

Q19 requires the current PX21 Base and Sport clip counts. Four gap requirements displaced them to ranks 6 and 5. Restricting the ordering to the original five restored ranks 2 and 1. This approach preserves top-five membership by construction and cannot recover anything missing there.

Q15 needs two different locations. In replay the outboard gap ranked first and the centre gap fourth. A first relevant result earns full reciprocal rank even when the second source falls outside the first three.

Reproduce from backend with BGE and MiniLM cached. Choose fresh report paths.

    poetry run python -m evaluation.trim_retrieval --out baseline.json
    poetry run python -m evaluation.trim_rerank baseline.json --out reranked.json
    poetry run python -m evaluation.trim_replay reranked.json --out replay.json

This development set informed the choice of cutoff. Test on independently authored queries and time live inference before deployment. These scores measure evidence ranking only.
