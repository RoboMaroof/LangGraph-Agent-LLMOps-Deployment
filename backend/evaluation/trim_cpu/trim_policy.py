"""Offline development replay. Run from backend."""
import argparse
import hashlib
import json
import math
import re
import statistics
from pathlib import Path
from .trim_depth import audit, timing, require, metrics, summarize, RANKER

def wide(question):
    return bool(re.search(r'\b(compare|both|between|versus|vs|variants|revert|change[ds]?|differences?|across|from .+ to)\b|\b[A-Z],\s*[A-Z] and [A-Z]\b',question,re.I))

def replay(raw, depth):
    data=json.loads(raw)
    require(depth['source_sha256']==hashlib.sha256(raw).hexdigest(), 'Wrong source report')
    require(depth['digest']==data['digest'] and depth['ranker']==RANKER,'Wrong fixture or ranker')
    _,rows=audit(data)
    runs=depth['results']
    for k in (5,10,20):
        for r,x in zip(rows,runs[str(k)],strict=True):
            order,scores=x['order'],x['scores']
            require(r['id']==x['id'] and len(order)==len(scores)==k and
                    set(order)==set(r['base'][:k]) and math.isfinite(x['ms']) and x['ms']>=0 and
                    all(map(math.isfinite,scores)) and scores==sorted(scores,reverse=True),
                    'Invalid sweep row '+r['id'])
            require(metrics(order+r['base'][k:],r['evidence'])==x['metrics'],'Metrics mismatch')
    flags=[wide(r['question']) for r in rows]
    output={'wide_queries':[r['id'] for r,w in zip(rows,flags) if w],
            'source_sha256':depth['source_sha256'],'policies':{}}
    for name in ('fixed5','fixed10','fixed20','adaptive5_10','fixed6_replay','adaptive5_6_replay'):
        results=[]
        for i,r in enumerate(rows):
            k={'fixed5':5,'fixed10':10,'fixed20':20,'adaptive5_10':10 if flags[i] else 5,
               'fixed6_replay':6,'adaptive5_6_replay':6 if flags[i] else 5}[name]
            x=runs[str(10 if k==6 else k)][i]
            order=[rid for rid in x['order'] if rid in r['base'][:k]]+r['base'][k:]
            results.append(dict(id=r['id'],depth=k,metrics=metrics(order,r['evidence']),
                                ranks={rid:order.index(rid)+1 if rid in order else None for rid in r['evidence']},
                                ms=None if k==6 else x['ms']))
        stats=summarize(results,'metrics')
        stats['pairs']=sum(x['depth'] for x in results)
        for n in (3,5):
            stats[f'misses_at_{n}']=[x['id'] for x in results if not x['metrics'][f'complete{n}']]
        if all(x['ms'] is not None for x in results):
            values=[x['ms'] for x in results]
            stats['saved_rerank_ms']=dict(**timing(values),mean=round(statistics.mean(values),2))
        output['policies'][name]=dict(summary=stats,rows=results)
    return output

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline',type=Path)
    p.add_argument('sweep',type=Path)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    result=replay(args.baseline.read_bytes(),json.loads(args.sweep.read_text()))
    print('Wide queries',result['wide_queries'])
    for name,item in result['policies'].items():
        print(name,item['summary'])
    print('Times replay saved reranking samples only. Depth six filters depth-ten rankings and has no measured latency.')
    if args.out:
        with args.out.open('x') as f:
            json.dump(result,f,indent=2)
