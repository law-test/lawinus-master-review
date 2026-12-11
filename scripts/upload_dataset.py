# -*- coding: utf-8 -*-
"""만든 자료(.dataset/<판본>)를 열람 서버의 비공개 저장소(master-reader-media)에 올린다.

올리기는 임시 함수 master-reader-import를 거친다. 이 함수는 올리기 때만 열어 두고 끝나면 닫는다
(닫힌 뒤에는 410을 돌려준다). 토큰은 파일로만 주고 저장소에 넣지 않는다.

사용: python3 -I scripts/upload_dataset.py --edition master-20261210 --app . --token-file <파일> [--only references/pages/]
"""
import argparse, hashlib, json, ssl, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--edition', required=True)
ap.add_argument('--app', required=True)
ap.add_argument('--out', default='')
ap.add_argument('--endpoint', default='https://cefaekvclooytgjkcqum.supabase.co/functions/v1/master-reader-import')
ap.add_argument('--token-file', required=True)
ap.add_argument('--only', default='', help='이 경로로 시작하는 것만 올린다(예: metadata/)')
ap.add_argument('--workers', type=int, default=4)
ap.add_argument('--force', action='store_true')
args = ap.parse_args()

OUT = Path(args.out) if args.out else Path(args.app) / '.dataset' / args.edition
token = Path(args.token_file).read_text().strip()
state_file = OUT / '.uploaded.json'
state = json.loads(state_file.read_text()) if state_file.exists() else {}
context = ssl.create_default_context()

files = sorted(p for p in OUT.rglob('*') if p.is_file() and p.suffix in ('.webp', '.json') and not p.name.startswith('.'))
todo = []
for p in files:
    rel = p.relative_to(OUT).as_posix()
    if args.only and not rel.startswith(args.only):
        continue
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    if not args.force and state.get(rel) == digest:
        continue
    todo.append((rel, p, digest))
print(f'올릴 파일 {len(todo)}개 (전체 {len(files)}개)', flush=True)

def put(job):
    rel, path, digest = job
    body = path.read_bytes()
    url = args.endpoint + '?path=' + urllib.parse.quote(args.edition + '/' + rel, safe='')
    last = ''
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, data=body, method='PUT', headers={'x-import-token': token, 'Content-Type': 'application/octet-stream'})
            with urllib.request.urlopen(req, timeout=120, context=context) as r:
                answer = json.loads(r.read())
            if answer.get('ok') and answer.get('sha256') == digest:
                return rel, digest, len(body), ''
            last = 'answer ' + json.dumps(answer)[:160]
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code} ' + e.read()[:160].decode('utf-8', 'replace')
            if e.code in (400, 401, 405, 413, 415):
                break
        except Exception as e:
            last = type(e).__name__ + ' ' + str(e)[:120]
        time.sleep(2 + attempt * 3)
    return rel, None, len(body), last

sent = failed = size = 0
started = time.time()
with ThreadPoolExecutor(max_workers=args.workers) as pool:
    for rel, digest, n, error in pool.map(put, todo):
        if digest:
            state[rel] = digest; sent += 1; size += n
        else:
            failed += 1
            print('실패', rel, error, flush=True)
        if (sent + failed) % 100 == 0:
            state_file.write_text(json.dumps(state))
            print(f'{sent + failed}/{len(todo)} · {size / 1048576:.1f}MB · {time.time() - started:.0f}초', flush=True)
state_file.write_text(json.dumps(state))
print(f'끝: 올림 {sent}, 실패 {failed}, {size / 1048576:.1f}MB, {time.time() - started:.0f}초', flush=True)
sys.exit(1 if failed else 0)
