"""Run from backend with Poetry. Default is offline audit."""
import argparse
import hashlib
import json
import math
import random
import statistics
import time
from pathlib import Path
from .check import cases, MODEL, RANKER, metrics, rerank, summarize


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def timing(values):
    return dict(median=round(statistics.median(values), 2),
                p95=round(sorted(values)[math.ceil(.95*len(values))-1], 2))


def audit(data):
    texts, labels = cases()
    digest = hashlib.sha256(json.dumps([texts, labels], sort_keys=True).encode()).hexdigest()
    require((data['digest'], data['encoder'], data['ranker']) == (digest, MODEL, RANKER),
            'Corpus, labels or models changed')
    rows = data['rows']
    for label, r in zip(labels, rows, strict=True):
        require(all(r[k] == v for k, v in label.items()), 'Label change '+label['id'])
        a, b = r['base'], r['reranked']
        require(len(a) == len(set(a)) == 20 and set(a) <= texts.keys()
                and len(b) == 20 and set(a[:5]) == set(b[:5]) and a[5:] == b[5:], r['id'])
        for key, order in [('before', a), ('after', b)]:
            require(metrics(order, r['evidence']) == r[key], 'Metric mismatch '+r['id'])
        require(all(math.isfinite(r[k]) and r[k] >= 0 for k in ('search_ms','extra_ms')), r['id'])
    scored = [r for r in rows if r['evidence']]
    for key in ('before','after'):
        require(summarize(scored, key) == data['summary'][key], 'Summary mismatch')
    for r in scored:
        if not r['before']['complete3'] or not r['after']['complete3']:
            print(r['id'], r['question'])
            for rid in r['evidence']:
                ranks = [r[k].index(rid)+1 if rid in r[k] else '>20' for k in ('base','reranked')]
                print(' ', rid, *ranks, '(BGE, MiniLM)')
    print('Combined warm retrieval ms', timing([r['search_ms']+r['extra_ms'] for r in scored]))
    for k in (5,10,20):
        print('Complete evidence available at', k,
              sum(set(r['evidence']) <= set(r['base'][:k]) for r in scored), '/', len(scored))
    return texts, scored


def sweep(texts, rows, predict):
    depths = [5,10,20]
    results = {k: [] for k in depths}
    def rank(r, k):
        ids = r['base'][:k]
        start = time.perf_counter()
        ranked, scores = rerank(dict(question=r['question'], candidates=ids), texts, predict)
        ms = (time.perf_counter()-start)*1000
        return dict(id=r['id'], order=ranked, scores=scores, ms=ms,
                    metrics=metrics(ranked+r['base'][k:], r['evidence']))
    for k in depths:
        rank(rows[0], k)
    rng = random.Random(17)
    for r in rows:
        for k in rng.sample(depths, len(depths)):
            results[k].append(rank(r,k))
    summary = {}
    for k, out in results.items():
        stats = summarize(out, 'metrics')
        stats['rerank_ms'] = timing([x['ms'] for x in out])
        for m in ('complete3','complete5'):
            for name, delta in [('gains',1),('losses',-1)]:
                stats[m+'_'+name+'_vs_live5'] = [x['id'] for x,y in zip(out,results[5])
                                                  if x['metrics'][m]-y['metrics'][m] == delta]
        summary[k] = stats
    return dict(summary=summary, results=results,
                changed_top5_vs_original=[r['id'] for r,x in zip(rows,results[5])
                                          if r['reranked'][:5] != x['order']])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('report', type=Path)
    p.add_argument('--out', type=Path, help='Also run fresh CPU reranking at 5, 10 and 20')
    args = p.parse_args()
    raw = args.report.read_bytes()
    data = json.loads(raw)
    texts, rows = audit(data)
    if args.out:
        if args.out.exists():
            p.error('Choose a new output path')
        import torch
        from sentence_transformers import CrossEncoder
        model = CrossEncoder(RANKER, device='cpu', local_files_only=True)
        result = sweep(texts, rows, lambda pairs: model.predict(
            pairs, batch_size=len(pairs), show_progress_bar=False))
        result.update(source_sha256=hashlib.sha256(raw).hexdigest(), ranker=RANKER,
                      threads=torch.get_num_threads(), digest=data['digest'])
        with args.out.open('x') as f:
            json.dump(result,f,indent=2)
        print(json.dumps({k:v for k,v in result.items() if k!='results'},indent=2))
