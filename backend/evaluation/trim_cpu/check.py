"""Run from backend with the project's Poetry interpreter."""
import argparse, hashlib, json, math, os, statistics
from pathlib import Path
from time import perf_counter

from evaluation.trim_retrieval import load, LocalEmbeddings, MODEL
from evaluation.trim_rerank import metrics, summarize, rerank, RANKER

def cases():
    docs,old=load()
    texts={d.requirement_id:d.embedding_text() for d in docs}
    rows=[]
    seen={r['question'].casefold() for r in old}
    for i,line in enumerate(Path(__file__).with_name('questions.txt').read_text().splitlines(),1):
        labels,q=line.split('|')
        gold=labels.split()
        if not q.strip() or q.casefold() in seen or len(set(gold))!=len(gold) or not set(gold)<=texts.keys():
            raise ValueError(line)
        seen.add(q.casefold())
        rows.append(dict(id=f'R{i:02}',question=q,evidence=gold))
    if len(texts)!=84 or [len(r['evidence']) for r in rows]!=[1]*10+[2]*9+[3]+[0]*5:
        raise ValueError('Unexpected corpus or label counts')
    return texts,rows

def run(texts,rows,encoder,predict):
    ids=list(texts)
    matrix=encoder.encode(list(texts.values()))
    def search(q):
        scores=encoder.encode([q],queries=True)[0] @ matrix.T
        if len(scores)!=len(ids) or not all(map(math.isfinite,scores)):
            raise ValueError('Invalid embedding scores')
        return sorted(ids,key=lambda k:(-float(scores[ids.index(k)]),k))[:20]
    def reorder(q,base):
        top,_=rerank(dict(question=q,candidates=base[:5]),texts,predict)
        return top+base[5:]
    warm='Which fasteners are required?'
    reorder(warm,search(warm))
    for row in rows:
        q=row['question']
        start=perf_counter()
        base=search(q)
        mid=perf_counter()
        new=reorder(q,base)
        end=perf_counter()
        row.update(base=base,reranked=new,before=metrics(base,row['evidence']),
                   after=metrics(new,row['evidence']),search_ms=(mid-start)*1000,
                   extra_ms=(end-mid)*1000)
    scored=rows[:20]
    out={k:summarize(scored,k) for k in ['before','after']}
    for k in ['search_ms','extra_ms']:
        times=sorted(r[k] for r in scored)
        out[k]=dict(median=statistics.median(times),p95=times[18])
    for label,delta in [('gains',1),('losses',-1)]:
        out[label]=[r['id'] for r in scored if r['after']['complete3']-r['before']['complete3']==delta]
    return out

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    texts,rows=cases()
    digest=hashlib.sha256(json.dumps([texts,rows],sort_keys=True).encode()).hexdigest()
    print('Corpus and cases',digest)
    if not args.out:
        for r in rows:
            print(r['id'],r['question'])
            for k in r['evidence']: print(' ',k,texts[k])
        print('Verified 84 passages and 25 distinct prompts. No models loaded.')
    else:
        if args.out.exists(): parser.error('Choose a fresh report name')
        from sentence_transformers import CrossEncoder
        ranker=CrossEncoder(RANKER,device='cpu',local_files_only=True)
        summary=run(texts,rows,LocalEmbeddings(offline=True),
                    lambda pairs:ranker.predict(pairs,batch_size=5,show_progress_bar=False))
        with args.out.open('x') as f:
            json.dump(dict(digest=digest,encoder=MODEL,ranker=RANKER,summary=summary,rows=rows),f,indent=2)
        print(json.dumps(summary,indent=2))
