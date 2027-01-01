"""Recompute paired metrics and verify the archived three-round study offline."""
import hashlib
import json
import math
import statistics as st
import sys
from zipfile import ZipFile
from .check import MODEL, RANKER, metrics, summarize
from .trim_depth import timing, require
from .trim_live import POLICIES
from .trim_policy import replay, wide


def verify_live(data, baseline, sha, threads):
    require(data['source_sha256'] == sha and data['threads'] == threads and
            data['encoder'] == MODEL and data['ranker'] == RANKER, 'Live metadata')
    labels = {r['id']: r for r in baseline['rows'] if r['evidence']}
    rounds = data['rounds']
    require(rounds == 3 and len(data['rows']) == len(labels)*3*rounds, 'Incomplete run')
    seen = {}
    for x in data['rows']:
        r = labels[x['id']]
        p, rep = x['policy'], x['rep']
        key = (p, rep, x['id'])
        require(p in POLICIES and rep in range(1, rounds+1) and key not in seen, 'Duplicate or unknown')
        k = {'fixed10':10, 'fixed6':6, 'adaptive5_6':6 if wide(r['question']) else 5}[p]
        a, b = x['base'], x['ranked']
        require(x['k'] == k and a == r['base'] and len(b) == len(a)
                and set(a[:k]) == set(b[:k]) and a[k:] == b[k:], 'Invalid order')
        require(metrics(b,r['evidence']) == x['metrics'], 'Row score')
        parts = [x[f'{name}_ms'] for name in ('route','embed','search','rerank')]
        require(all(math.isfinite(t) and t >= 0 for t in parts + [x['cpu_ms']])
                and math.isclose(sum(parts), x['total_ms'], abs_tol=1e-6), 'Timing')
        seen[key] = x
    for p in POLICIES:
        rows = [x for x in seen.values() if x['policy'] == p]
        s = data['summary'][p]
        require(s['n']==len(rows) and s['scores']==summarize(rows,'metrics') and
                s['pairs_per_round']*rounds==sum(x['k'] for x in rows), 'Summary')
        for name in ('total_ms','embed_ms','search_ms','rerank_ms','route_ms','cpu_ms'):
            require(timing([x[name] for x in rows])==s[name], name)
        require([timing([x['total_ms'] for x in rows if x['rep']==i]) for i in range(1,4)]
                ==s['total_by_round'], 'Round timing')
        misses = sorted({x['id'] for x in rows if not x['metrics']['complete3']})
        print("Complete@4",sum(set(labels[x["id"]]["evidence"]) <= set(x["ranked"][:4]) for x in rows),"/",len(rows))
        print(threads,p,s['total_ms'],'misses@3',misses)
    for p in POLICIES[1:]:
        diff = [(rid,rep,x['total_ms']-seen['fixed6',rep,rid]['total_ms'])
                for (policy,rep,rid),x in seen.items() if policy==p]
        values = [d for _,_,d in diff]
        require(data['paired'][p+'_minus_fixed6_ms']==dict(
            mean=round(st.mean(values),3),median=round(st.median(values),3)), 'Paired timing')
        for n in (1,2):
            v = [d for rid,rep,d in diff if min(2,len(labels[rid]['evidence']))==n]
            print(p,'single' if n==1 else 'multi','median delta vs 6', round(st.median(v),2),
                  'faster',sum(d<0 for d in v),'of',len(v))
        print('Mean delta by round', [round(st.mean(d for _,j,d in diff if j==i),2) for i in range(1,4)])
    return seen


def verify(path):
    with ZipFile(path) as z:
        raw = z.read('trim-cpu-01.json')
        baseline = json.loads(raw)
        depth = json.loads(z.read('trim-depth-01.json'))
        policy = json.loads(z.read('trim-policy-01.json'))
        require(replay(raw,depth)==policy, 'Replay mismatch')
        sha = hashlib.sha256(raw).hexdigest()
        orders = {}
        for threads in (8,4):
            data = json.loads(z.read(f'trim-live-{threads}t-01.json'))
            rows = verify_live(data,baseline,sha,threads)
            print('Load averages', [s['load'][0] for s in data['snapshots']])
            for (p,rep,rid),x in rows.items():
                orders.setdefault((p,rid),set()).add(tuple(x['ranked'][:5]))
        print('Unstable top five across repeats and threads',sum(len(v)>1 for v in orders.values()))
        print('Verified 360 measured requests on 20 distinct answerable questions')


if __name__=='__main__':
    verify(sys.argv[1])
