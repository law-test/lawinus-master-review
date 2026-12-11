# -*- coding: utf-8 -*-
"""원전 PDF의 쪽을 열람 서버에 올릴 쪽 그림(WebP, 가로 1400픽셀)으로 만든다.

무엇을 그릴지는 build_dataset.py가 적어 둔 reports/sources-<판본>.json을 따른다
(문헌 이름 rNNN, PDF 이름 <asset>.pdf, 그릴 쪽 번호). 원전 PDF는 저장소에 넣지 않는다.

사용: python3 -I scripts/render_sources.py --edition master-20261210 --app . --pdf-dir <폴더> [--pdf-dir <폴더> …]
필요: pymupdf, pillow
"""
import argparse, hashlib, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--edition', required=True)
ap.add_argument('--app', required=True)
ap.add_argument('--out', default='')
ap.add_argument('--pdf-dir', action='append', required=True)
ap.add_argument('--width', type=int, default=1400)
ap.add_argument('--quality', type=int, default=78)
ap.add_argument('--workers', type=int, default=2)
ap.add_argument('--changed', default='', help='원전 파일이 바뀌어 쪽 그림을 새로 만들어야 하는 문헌 이름(쉼표로 구분). 표식이 없는 옛 폴더에만 필요하다.')
args = ap.parse_args()

APP = Path(args.app)

OUT = Path(args.out) if args.out else APP / '.dataset' / args.edition
plan = json.loads((APP / 'reports' / f'sources-{args.edition}.json').read_text(encoding='utf-8'))

# 표식(.asset)이 아직 없는 폴더는 이번 판에서 원전 파일이 바뀐 문헌만 비운다(--changed 로 알려 준다).
FORCE_UNMARKED = {name.strip(): True for name in args.changed.split(',') if name.strip()}

def find_pdf(asset):
    for d in args.pdf_dir:
        p = Path(d) / (asset + '.pdf')
        if p.exists():
            return p
    return None

def render(job):
    import pymupdf
    from PIL import Image
    sid, pdf, pages = job
    doc = pymupdf.open(pdf)
    dest = OUT / 'references' / 'pages' / sid
    dest.mkdir(parents=True, exist_ok=True)
    # 문헌의 원전 파일이 바뀌면(발췌본을 다시 엮은 경우 등) 쪽 번호의 뜻이 달라지므로 그림을 모두 새로 만든다.
    mark = dest / '.asset'
    asset = Path(pdf).stem
    known = mark.read_text(encoding='utf-8').strip() if mark.exists() else None
    if known != asset:
        if known is not None or FORCE_UNMARKED.get(sid):
            for old in dest.glob('*.webp'):
                old.unlink()
        mark.write_text(asset + '\n', encoding='utf-8')
    made = 0
    for n in pages:
        target = dest / f'{n}.webp'
        if target.exists() and target.stat().st_size > 0:
            continue
        page = doc[n - 1]
        scale = args.width / page.rect.width
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        tmp = target.with_suffix('.tmp')
        img.save(tmp, 'WEBP', quality=args.quality, method=4)
        tmp.rename(target)
        made += 1
    return sid, len(pages), made

jobs = []
missing = []
for item in plan:
    pdf = find_pdf(item['asset'])
    if pdf is None:
        missing.append(item['id'] + ' ' + item['asset'])
        continue
    if item.get('sha256'):
        h = hashlib.sha256(pdf.read_bytes()).hexdigest()
        assert h == item['sha256'], f"{item['id']}: PDF가 대응표의 해시와 다르다"
    jobs.append((item['id'], str(pdf), item['pages']))
if missing:
    print('PDF를 찾지 못한 문헌:', missing, file=sys.stderr)
    sys.exit(2)
# 긴 것부터 나눠 맡긴다.
jobs.sort(key=lambda j: -len(j[2]))
total = sum(len(j[2]) for j in jobs)
done = 0
with ProcessPoolExecutor(max_workers=args.workers) as pool:
    for sid, n, made in pool.map(render, jobs):
        done += n
        print(f'{sid}: {n}쪽(새로 {made}) · {done}/{total}', flush=True)
print('done', total, flush=True)
