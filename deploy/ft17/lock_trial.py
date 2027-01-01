"""Closed-loop /assist trial. Run from the repository root after building FT17."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import tempfile
import threading
import time

GAP = 'What is the current FT17 Base gap?'
LOOKUPS = {
    GAP: 'Base revision B: 4.0 mm ± 0.5 mm [FT17-base-B-01]',
    'FT17 Sport finish at revision B': 'Sport revision B: satin grey [FT17-sport-B-02]',
    'Show FT17 Base gap at revision A': 'Base revision A: 3.0 mm ± 0.5 mm [FT17-base-A-01]',
    'Compare FT17 Base gap from A to B': (
        'Base revision A: 3.0 mm ± 0.5 mm [FT17-base-A-01]\n'
        'Base revision B: 4.0 mm ± 0.5 mm [FT17-base-B-01]\n'
        'Gap change +1.0 mm. Tolerance unchanged.'),
    'What is the current FT17 Sport gap?': 'Sport revision B: 5.0 mm ± 0.5 mm [FT17-sport-B-01]',
    'What is the current FT17 Base finish?': 'Base revision B: matte black [FT17-base-B-02]',
}
OTHER = {
    'compare': 'Show C relative to A for RX42 Base.',
    'evidence': 'RX42 both variants current polymer grade',
    'clarify': 'Compare PX21 from B to C',
    'unsupported': 'PX21 Base A gloss and approve it',
    'review': 'Review notes:\nThe released drawing requires a centre gap of 3.9 mm.\nThe gauge measured a centre gap of 3.6 mm.',
}
QUESTIONS = list(LOOKUPS) + list(OTHER.values())
ACTIONS = ['ask'] * len(LOOKUPS) + list(OTHER)
CONTAINER = 'ft17local-api-1'
COMPOSE = ['docker', 'compose', '--project-name', 'ft17local', '-f', 'deploy/ft17/compose.yaml']


def check(ok, message):
    if not ok:
        raise ValueError(message)


def classify(i, body, trace):
    action = ACTIONS[i]
    expected = action not in ('clarify', 'unsupported')
    check(body['trace_id'] == trace and trace and len(trace) == 32, 'trace')
    check(body['action'] == action and body['executed'] is expected and
          body['steps'] == (['route', action] if expected else ['route']), 'route')
    r = body['result']
    if not expected:
        check(r is None, 'unexpected result')
    elif action == 'ask':
        answer = LOOKUPS[QUESTIONS[i]]
        check(r['answer'] == answer and r['trace_id'] == trace, 'lookup answer')
        ids = [e['requirement_id'] for e in r['evidence']]
        check(ids and len(ids) == answer.count('[FT17-') and
              all('[' + rid + ']' in answer for rid in ids), 'lookup sources')
    elif action == 'compare':
        gap = next(x for x in r['items'] if x['property'] == 'Centre clearance')
        check(gap['delta'] == '+1.0' and [gap[s]['requirement_id'] for s in ('before', 'after')]
              == ['RX42-base-A-01', 'RX42-base-C-01'], 'direction')
    elif action == 'evidence':
        check({e['requirement_id'] for e in r['evidence']} ==
              {'RX42-base-C-04', 'RX42-sport-C-04'}, 'evidence')
    elif action == 'review':
        check(r['action'] == 'human_review' and r['candidate']['line'] == 1 and
              [x['order'] for x in r['checks']] == [[1, 2], [2, 1]] and
              [x['source'] for x in r['checks']] == [1, 1], 'review')


def request(i):
    row = dict(case=i, action=ACTIONS[i], ok=False)
    conn = http.client.HTTPConnection('127.0.0.1', 8000, timeout=270)
    start = time.perf_counter()
    try:
        conn.request('POST', '/assist', json.dumps({'question': QUESTIONS[i]}),
                     {'Content-Type': 'application/json'})
        response = conn.getresponse()
        raw = response.read()
        row.update(wall_ms=round(1000*(time.perf_counter()-start), 3),
                   trace=response.getheader('X-Trace-ID'), status=response.status)
        check(response.status == 200, 'status')
        body = json.loads(raw)
        classify(i, body, row['trace'])
        if row['action'] == 'ask':
            row['wait_ms'] = body['result']['lock_wait_ms']
        row['ok'] = True
    except Exception as exc:
        row['error'] = type(exc).__name__
    finally:
        conn.close()
    return row


def block(indices, n, send=request):
    barrier = threading.Barrier(n+1, timeout=30)

    def worker(i):
        barrier.wait()
        return [dict(send(k), worker=i) for k in indices[i::n]]

    with ThreadPoolExecutor(n) as pool:
        futures = [pool.submit(worker, i) for i in range(n)]
        start = time.perf_counter()
        barrier.wait()
        rows = [row for future in futures for row in future.result()]
        elapsed = time.perf_counter()-start
    return dict(workers=n, seconds=elapsed, rows=rows)


def stats(rows):
    out = {'n': len(rows), 'passed': sum(r['ok'] for r in rows)}
    for field in ('wall_ms', 'wait_ms', 'api_ms'):
        xs = sorted(r[field] for r in rows if r['ok'] and field in r)
        if xs:
            out[field] = [round(statistics.median(xs), 3), xs[math.ceil(.95*len(xs))-1]]
    return out


def join(rows, logs, mode):
    ids = {r['trace']: r for r in rows}
    check(len(ids) == len(rows), 'duplicate trace')
    found = set()
    for line in logs.splitlines():
        pos = line.find('{"event":"ft17.assist"')
        if pos < 0:
            continue
        event = json.loads(line[pos:])
        key = event['trace_id']
        if key not in ids:
            continue
        check(key not in found, 'duplicate event')
        found.add(key)
        row = ids[key]
        check(event['lock_mode'] == mode and row['status'] == event['status'] and
              event['action'] == row['action'], 'backend mismatch')
        row['api_ms'] = event['api_ms']
        if row['action'] == 'ask':
            check(event['lock_wait_ms'] == row['wait_ms'], 'wait mismatch')
            row['nodes'] = [{k: node[k] for k in ('node','ms','wait_ms') if k in node}
                            for node in event['nodes']]
            if mode == 'split':
                check(abs(sum(x.get('wait_ms', 0) for x in row['nodes'])-row['wait_ms']) < .001,
                      'node wait mismatch')
        if row['action'] == 'review':
            check(len(event['model_ms']) == 2, 'model timing')
            row['model_ms'] = event['model_ms']
    check(len(found) == len(rows), f'only {len(found)} of {len(rows)} events matched')


def command(*args):
    return subprocess.check_output(args, text=True, timeout=40).strip()


def restart(mode):
    env = dict(os.environ, FT17_DIRECTION_FALLBACK='1', FT17_GUIDED_REVIEW='1',
               FT17_SPLIT_LOCKS='1' if mode == 'split' else '0')
    subprocess.run(COMPOSE + ['up','-d','--no-deps','--no-build','--force-recreate','api'],
                   env=env, check=True, timeout=180)
    for _ in range(90):
        state = command('docker','inspect','-f','{{.State.Health.Status}}',CONTAINER)
        if state == 'healthy':
            return
        time.sleep(2)
    raise RuntimeError('API health timeout')


def run():
    root = Path.home()/'LangGraph-Experiments'/'docker'
    root.mkdir(exist_ok=True, parents=True)
    path = Path(tempfile.mkdtemp(prefix='locks37-',dir=root))/'locks.json'
    print('Report', path, flush=True)
    image = command('docker','image','inspect','-f','{{.Id}}','ft17-local-api:v1')
    data = dict(complete=False, utc=datetime.now(timezone.utc).isoformat(), runs=[],
                checkout=command('git','rev-parse','HEAD'), image=image,
                diff_sha256=hashlib.sha256(subprocess.check_output(['git','diff','HEAD','--',
                    'backend/engineering','deploy/ft17/compose.yaml'])).hexdigest(),
                script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())

    def save():
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, indent=1, allow_nan=False))
        tmp.replace(path)

    seen = set()
    restored = False
    try:
        for j, mode in enumerate(['global','split','split','global']):
            restart(mode)
            restored = j == 3
            container = command('docker','inspect','-f','{{.Id}}',CONTAINER)
            check(command('docker','inspect','-f','{{.Image}}',container)==image, 'image changed')
            trial = dict(mode=mode, container=container, blocks=[])
            data['runs'].append(trial)
            trial['warm'] = [request(i) for i in range(len(QUESTIONS))]
            rows = trial['warm'][:]
            save()
            check(all(r['ok'] for r in rows), 'warm-up failed')
            rng = random.Random(37 + j//2)
            sizes = [1,2,4,8] if j < 2 else [8,4,2,1]
            for kind, cases in [('lookup',list(range(6))*12), ('mixed',list(range(11))*4)]:
                for n in (sizes if kind == 'lookup' else [4]):
                    rng.shuffle(cases)
                    b = block(cases, n)
                    b['kind'] = kind
                    trial['blocks'].append(b)
                    rows.extend(b['rows'])
                    save()
                    check(all(r['ok'] for r in b['rows']), 'request failure')
            time.sleep(.5)
            logs = subprocess.check_output(['docker','logs',container], stderr=subprocess.STDOUT,
                                           text=True, timeout=40)
            join(rows, logs, mode)
            check(not seen.intersection(r['trace'] for r in rows), 'trace reused')
            seen.update(r['trace'] for r in rows)
            for b in trial['blocks']:
                b['summary'] = stats(b['rows'])
                b['by_action'] = {a: stats([r for r in b['rows'] if r['action']==a])
                                  for a in sorted({r['action'] for r in b['rows']})}
                b['passed_per_s'] = round(b['summary']['passed']/b['seconds'], 3)
                print(j+1, mode, b['kind'], b['workers'], b['passed_per_s'], b['summary'], flush=True)
            save()
        data.update(complete=True, traces=len(seen))
        save()
        print('PASS', len(seen), 'matched traces.', path)
    finally:
        if not restored:
            print('Restoring global lock and both prior option flags.', flush=True)
            restart('global')


if __name__ == '__main__':
    run()
