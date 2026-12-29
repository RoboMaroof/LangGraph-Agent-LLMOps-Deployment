"""Six candidate pairs at most per prompt. Interleave per-scope rankings."""
import math
from itertools import zip_longest
import random
from .parser import expanded, revised

METHODS = ("dense6","scope_bge","scope_mini","split_v2","split_v3")

def interleave(lists):
    return list(dict.fromkeys(x for group in zip_longest(*lists) for x in group if x is not None))


def retrieve(q, policy, docs, texts, vectors, encoder, score, parse):
    def scope(d):
        return (d.product,d.variant,d.revision)
    if policy in ('dense','dense6'):
        tasks = [(q,None)]
    else:
        scopes,fields = parse(q,docs)
        tasks = [(q,scopes)]
        if policy=='split6' and (len(scopes)>1 or len(fields)>1):
            tasks = [(f'{p} {v} revision {r} {f}',[(p,v,r)])
                     for p,v,r in scopes for f in fields] or tasks
    if len(tasks)>6:
        raise ValueError('Split exceeds pair budget')
    matrix = encoder.encode([t[0] for t in tasks],queries=True) @ vectors.T
    pools = []
    for j,(_,allowed) in enumerate(tasks):
        ids = [i for i,d in enumerate(docs) if allowed is None or scope(d) in allowed]
        if not all(math.isfinite(matrix[j,i]) for i in ids):
            raise ValueError('Invalid embedding score')
        ids.sort(key=lambda i:(-float(matrix[j,i]),docs[i].requirement_id))
        n = 6//len(tasks) + int(j < 6%len(tasks))
        pools.append([docs[i].requirement_id for i in ids[:n]])
    if policy != 'dense':
        pairs = [(t[0],texts[r]) for t,pool in zip(tasks,pools) for r in pool]
        values = list(map(float, score(pairs)))
        if len(values)!=len(pairs) or not all(map(math.isfinite,values)):
            raise ValueError('Invalid reranker scores')
        it = iter(values)
        pools = [[r for r,s in sorted([(r,next(it)) for r in pool],key=lambda x:-x[1])]
                 for pool in pools]
    return interleave(pools),len(tasks)

def run(docs,texts,rows,encoder,score):
    matrix=encoder.encode(list(texts.values()))
    tasks=[(r,style) for r in rows for style in ('explicit','alternate')]
    random.Random(29).shuffle(tasks)
    results={p:{} for p in METHODS}
    for i,(r,style) in enumerate(tasks):
        for p in METHODS[i%5:]+METHODS[:i%5]:
            mode='dense6' if p=='dense6' else ('scope6' if p.startswith('scope') else 'split6')
            parse=expanded if p=='split_v3' else revised
            predict=(lambda pairs:range(len(pairs),0,-1)) if p=='scope_bge' else score
            q=r[style]
            error=None
            try:
                ranked,n=retrieve(q,mode,docs,texts,matrix,encoder,predict,parse)
            except ValueError as exc:
                if not str(exc).startswith(('Unresolved scope:', 'No matching specification','Split exceeds pair budget')):
                    raise
                error=str(exc).split(':')[0]
                ranked,n=[],0
            results[p].setdefault(r['id'],{})[style]=dict(ranked=ranked,queries=n,error=error)
    return results
