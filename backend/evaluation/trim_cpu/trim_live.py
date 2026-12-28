"""Warm CPU retrieval and reranking on the 20 parallel28 development questions."""
import argparse
import hashlib
import json
import math
import os
import random
import statistics
from pathlib import Path
from time import perf_counter as clock, process_time
from .check import LocalEmbeddings, MODEL, RANKER, metrics, rerank, summarize
from .trim_depth import audit, timing
from .trim_policy import wide

POLICIES = ('fixed6', 'adaptive5_6', 'fixed10')


def snapshot():
    root = Path('/sys')
    values = {'load': os.getloadavg() if hasattr(os,'getloadavg') else None}
    for pattern in ('class/power_supply/*/online','class/thermal/thermal_zone*/temp',
                    'devices/system/cpu/cpu0/cpufreq/scaling_governor',
                    'devices/system/cpu/cpu0/cpufreq/scaling_cur_freq',
                    'firmware/acpi/platform_profile'):
        for f in root.glob(pattern):
            try:
                values[str(f)] = f.read_text().strip()
            except OSError:
                pass
    return values


def bench(texts, rows, encoder, predict, rounds):
    ids = list(texts)
    vectors = encoder.encode(list(texts.values()))

    def request(question, policy):
        cpu = process_time()
        start = clock()
        k = 10 if policy == 'fixed10' else (5 if policy == 'adaptive5_6' and not wide(question) else 6)
        t = clock()
        query = encoder.encode([question], queries=True)[0]
        u = clock()
        scores = query @ vectors.T
        if len(scores)!=len(ids) or not all(map(math.isfinite,scores)):
            raise ValueError('Invalid search scores')
        order = sorted(range(len(ids)), key=lambda i: (-float(scores[i]),ids[i]))
        base = [ids[i] for i in order[:20]]
        v = clock()
        ranked,_ = rerank(dict(question=question,candidates=base[:k]),texts,predict)
        result = ranked + base[k:]
        end = clock()
        return dict(policy=policy,k=k,base=base,ranked=result,total_ms=(end-start)*1000,
                    route_ms=(t-start)*1000,embed_ms=(u-t)*1000,search_ms=(v-u)*1000,
                    rerank_ms=(end-v)*1000,cpu_ms=(process_time()-cpu)*1000)

    for i in range(2):
        for p in POLICIES:
            request(rows[i]['question'],p)
    results = []
    snapshots = [snapshot()]
    for rep in range(rounds):
        batch = list(enumerate(rows))
        random.Random(17+rep).shuffle(batch)
        for idx,row in batch:
            offset = (idx+rep)%3
            for p in POLICIES[offset:]+POLICIES[:offset]:
                x = request(row['question'],p)
                x.update(id=row['id'],rep=rep+1,metrics=metrics(x['ranked'],row['evidence']),
                         base_changed=x['base']!=row['base'])
                results.append(x)
        snapshots.append(snapshot())
        print('Completed round',rep+1,flush=True)

    summary = {}
    for p in POLICIES:
        subset = [x for x in results if x['policy']==p]
        per_case = {r['id']:[x for x in subset if x['id']==r['id']] for r in rows}
        summary[p] = dict(n=len(subset),pairs_per_round=sum(xs[0]['k'] for xs in per_case.values()),
                          scores=summarize(subset,'metrics'),
                          misses5=[i for i,xs in per_case.items() if any(not x['metrics']['complete5'] for x in xs)],
                          changed_base=sum(x['base_changed'] for x in subset),
                          unstable_top5=[i for i,xs in per_case.items() if len({tuple(x['ranked'][:5]) for x in xs})>1],
                          total_by_round=[timing([x['total_ms'] for x in subset if x['rep']==n+1]) for n in range(rounds)],
                          **{m:timing([x[m] for x in subset]) for m in
                             ('total_ms','route_ms','embed_ms','search_ms','rerank_ms','cpu_ms')})
    paired = {(x['id'],x['rep'],x['policy']):x for x in results}
    deltas = {}
    for p in ('adaptive5_6','fixed10'):
        differences = [x['total_ms']-paired[x['id'],x['rep'],'fixed6']['total_ms']
                       for x in results if x['policy']==p]
        deltas[p+'_minus_fixed6_ms'] = dict(median=round(statistics.median(differences),3),
                                            mean=round(statistics.mean(differences),3))
    return dict(summary=summary,paired=deltas,snapshots=snapshots,rows=results)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline',type=Path)
    parser.add_argument('--threads',type=int,choices=[1,2,4,8],required=True)
    parser.add_argument('--rounds',type=int,choices=[3,6,9],default=3)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():
        parser.error('Choose a new output path')
    raw=args.baseline.read_bytes()
    texts,rows=audit(json.loads(raw))
    import torch
    torch.set_num_threads(args.threads)
    from sentence_transformers import CrossEncoder
    ranker=CrossEncoder(RANKER,device='cpu',local_files_only=True)
    report=bench(texts,rows,LocalEmbeddings(offline=True),
                 lambda pairs:ranker.predict(pairs,batch_size=len(pairs),show_progress_bar=False),args.rounds)
    report.update(threads=torch.get_num_threads(),torch_version=str(torch.__version__),
                  rounds=args.rounds,source_sha256=hashlib.sha256(raw).hexdigest(),
                  encoder=MODEL,ranker=RANKER)
    with args.out.open('x') as f:
        json.dump(report,f,indent=2)
    print('Torch threads',report['threads'])
    for policy,stats in report['summary'].items():
        print(policy,stats)
    print('Paired differences',report['paired'])
