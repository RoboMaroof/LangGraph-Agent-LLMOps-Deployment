"""Reproduce or audit the frozen 20-pair retrieval study."""
import argparse
import hashlib
import json
from pathlib import Path
from evaluation.trim_retrieval import load, MODEL, LocalEmbeddings
from evaluation.trim_rerank import RANKER
from evaluation.trim_cpu.check import cases
from .parser import revised, expanded
from .retrieval import METHODS, run

HERE = Path(__file__).resolve().parent
TAG = "f97a8fdf463ac976341d6a969df344b7a9e1ae0ff940f2b27daef54f75610038"
STYLES = ("explicit", "alternate")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def fixture():
    docs, old = load()
    texts, recent = cases()
    seen = {x["question"].casefold() for x in old + recent}
    used = {frozenset(x["evidence"]) for x in old + recent}
    for name in ("pilot.txt", "development.txt"):
        for line in (HERE/name).read_text(encoding="utf8").splitlines():
            labels, *questions = line.split("|")
            seen.update(q.casefold() for q in questions)
            used.add(frozenset(labels.split()))
    rows = []
    for i,line in enumerate((HERE/"holdout.txt").read_text(encoding="utf8").splitlines(),1):
        labels,a,b = line.split("|")
        ids = labels.split()
        check(1 <= len(ids) <= 3 and len(set(ids)) == len(ids) and set(ids) <= texts.keys()
              and frozenset(ids) not in used, "Label overlap or invalid IDs")
        used.add(frozenset(ids))
        for q in (a,b):
            check(q.strip() and q.casefold() not in seen, "Question overlap")
            seen.add(q.casefold())
        rows.append(dict(id=f"H{i:02}",explicit=a,alternate=b,evidence=ids))
    check(hashlib.sha256(json.dumps([texts,rows],sort_keys=True).encode()).hexdigest()==TAG,
          "Corpus or holdout changed")
    return docs,texts,rows


def score(results, docs, texts, rows):
    check(set(results)==set(METHODS), "Method mismatch")
    summary = {}
    for method,items in results.items():
        check(set(items)=={r["id"] for r in rows}, "Missing or unknown pair")
        m = dict(parse_failures=[], split_requests=0)
        correct = {k:{style:set() for style in STYLES} for k in (3,4,"min")}
        for style in STYLES:
            splits = []
            for row in rows:
                rid = row["id"]
                check(set(items[rid])==set(STYLES), "Missing phrasing")
                x = items[rid][style]
                ranked = x["ranked"]
                n = 1
                if method!="dense6":
                    parser = expanded if method=="split_v3" else revised
                    try:
                        scopes,fields = parser(row[style],docs)
                    except ValueError as exc:
                        check(x==dict(error=str(exc).split(":")[0],queries=0,ranked=[]), "Parse mismatch")
                        m["parse_failures"].append(rid+"-"+style)
                        continue
                    check(all(tuple(i.split("-")[:3]) in scopes for i in ranked), "Wrong scope")
                    if method.startswith("split"):
                        n = max(1,len(scopes)*len(fields))
                check(x["queries"]==n and x["error"] is None and set(ranked)<=texts.keys()
                      and 0<len(ranked)==len(set(ranked))<=6 and (n>1 or len(ranked)==6), "Invalid ranking")
                if n>1:
                    splits.append(rid)
                for k in correct:
                    cutoff = len(row["evidence"]) if k=="min" else k
                    if set(row["evidence"]) <= set(ranked[:cutoff]):
                        correct[k][style].add(rid)
            m[style+"_split_ids"]=splits
            m["split_requests"]+=len(splits)
            m[style+"_minimal_prefix"]=len(correct["min"][style])
            m[style+"_incomplete_top3"]=sorted(set(items)-correct[3][style])
        for k in (3,4):
            a,b = correct[k].values()
            m[f"complete{k}"]=dict(explicit=len(a),alternate=len(b),both=len(a&b),
                                    lost=sorted(a-b),gained=sorted(b-a))
        m["minimal_both"]=len(set.intersection(*correct["min"].values()))
        summary[method]=m
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", type=Path)
    group.add_argument("--out", type=Path)
    args=p.parse_args()
    docs,texts,rows=fixture()
    meta=dict(fixture=TAG,pairs=rows,encoder=MODEL,ranker=RANKER,threads=4,
              manifest=(HERE/"origin.txt").read_text(encoding="utf8"))
    if args.verify:
        data=json.loads(args.verify.read_text(encoding="utf8"))
        check(all(data[k]==v for k,v in meta.items()), "Study metadata changed")
        summary=score(data["results"],docs,texts,rows)
        check(summary==data["summary"], "Summary mismatch")
        print("Verified 200 recorded attempts")
    else:
        if args.out.exists():
            p.error("Choose a new report path")
        import torch
        torch.set_num_threads(4)
        from sentence_transformers import CrossEncoder
        model=CrossEncoder(RANKER,device="cpu",local_files_only=True)
        results=run(docs,texts,rows,LocalEmbeddings(offline=True),
                    lambda batch:model.predict(batch,batch_size=6,show_progress_bar=False))
        summary=score(results,docs,texts,rows)
        with args.out.open("x") as f:
            json.dump(dict(**meta,results=results,summary=summary),f,indent=2)
    for name,m in summary.items():
        print(name,"paired@3",m["complete3"]["both"],"paired@4",m["complete4"]["both"],
              "minimal",m["minimal_both"],"parse errors",m["parse_failures"])


if __name__=="__main__":
    main()
