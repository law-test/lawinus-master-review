# -*- coding: utf-8 -*-
"""석사학위논문 심사 열람(master.lawinus.org) 자료 생성기.

논문 PDF 한 개에서 쪽 그림, 글자층, 인쇄 쪽 표, 목차와 목차 링크, 참고문헌 목록,
본문 인용 위치를 뽑는다. 원문 글자는 고치지 않는다.

만드는 것은 두 갈래다.
  - 열람 서버(Supabase 비공개 저장소 master-reader-media)에 올릴 자료: --out 폴더(기본 .dataset/<판본>).
    pages/N.webp, metadata/pages/N.json, metadata/{catalog,citations,search}.json, references/manifests/<문헌>.json
    이 폴더는 저장소에 넣지 않는다(.gitignore).
  - 열람 앱에 묶이는 자료: src/data/*.json (쪽 표, 링크 위치, 인용 위치 등).

사용: python3 -I scripts/build_dataset.py --pdf 논문.pdf --edition master-20261210 --app . [--label 표시이름] [--no-images]
필요: pymupdf, pillow
"""
import argparse, hashlib, io, json, re, sys, unicodedata, difflib
from collections import defaultdict
from pathlib import Path
import pymupdf

ap = argparse.ArgumentParser()
ap.add_argument('--pdf', required=True)
ap.add_argument('--edition', required=True)
ap.add_argument('--app', required=True)
ap.add_argument('--old', default=str(Path(__file__).resolve().parent / 'legacy'), help='옛 검토실의 참고문헌·원전 대응표(citation-data.json, reference-sources.json)가 있는 폴더')
ap.add_argument('--out', default='', help='열람 서버에 올릴 자료를 둘 폴더(기본 <app>/.dataset/<edition>)')
ap.add_argument('--added', default=str(Path(__file__).resolve().parent / 'sources-added.json'), help='10/24 뒤에 확보한 원전의 대응표')
HERE = Path(__file__).resolve().parent
ap.add_argument('--revised', default=str(HERE / 'sources-revised.json'), help='다시 엮은 발췌본과 법령 조문 확인면의 대응표(옛 대응표보다 먼저 본다)')
ap.add_argument('--source-pages', default=str(HERE / 'source-pages.json'), help='원전 자산별 인쇄 쪽번호 표')
ap.add_argument('--cited', default=str(HERE / 'cited-pages.json'), help='인용마다 원전의 어느 쪽에 근거가 있는지 적은 표(인용면)')
ap.add_argument('--aliases', default=str(HERE / 'citation-aliases.json'), help='본문이 참고문헌과 다른 저자 이름으로 인용한 곳의 대응표')
ap.add_argument('--no-images', action='store_true')
ap.add_argument('--label', default='')
args = ap.parse_args()

PDF = Path(args.pdf)
APP = Path(args.app)
OLD = Path(args.old)
EDITION = args.edition
assert re.fullmatch(r'master-[0-9]{8}', EDITION), '판본 이름은 master-YYYYMMDD 꼴이다(열람 서버의 판본 표와 같아야 한다)'
OUT = Path(args.out) if args.out else APP / '.dataset' / EDITION
SRC = APP / 'src' / 'data'
(OUT / 'pages').mkdir(parents=True, exist_ok=True)
(OUT / 'metadata' / 'pages').mkdir(parents=True, exist_ok=True)
(OUT / 'references' / 'manifests').mkdir(parents=True, exist_ok=True)
SRC.mkdir(parents=True, exist_ok=True)
REPORT = {}

sha = hashlib.sha256(PDF.read_bytes()).hexdigest()
doc = pymupdf.open(PDF)
N = len(doc)
R7 = lambda v: round(float(v), 7)
norm = lambda s: re.sub(r'\s+', '', s)
nfkc = lambda s: unicodedata.normalize('NFKC', s)

def write(path, obj, compact=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, separators=(',', ':')) if compact else json.dumps(obj, ensure_ascii=False, indent=1)
    path.write_text(text + '\n', encoding='utf-8')

# ---------------------------------------------------------------- 1. 쪽별 줄·글자
class Line:  # 인쇄된 한 줄(=PDF 블록 하나)
    __slots__ = ('page', 'chars', 'x0', 'y0', 'x1', 'y1', 'size', 'text', 'chunks', 'para', 'heading', 'index', 'folio')

pages = []   # [{W,H,lines:[Line]}]
for pno in range(N):
    page = doc[pno]
    W, H = page.rect.width, page.rect.height
    raw = page.get_text('rawdict', flags=pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_PRESERVE_LIGATURES)
    rows = []
    for block in raw['blocks']:
        if block.get('type') != 0:
            continue
        for ln in block['lines']:
            chars = []
            for span in ln['spans']:
                for ch in span['chars']:
                    c = ch['c']
                    if c in ('�', '\x00'):
                        continue
                    x0, y0, x1, y1 = ch['bbox']
                    chars.append({'c': c, 'x0': x0, 'y0': y0, 'x1': x1, 'y1': y1, 'size': span['size'], 'font': span['font']})
            if chars:
                rows.append(chars)
    # 같은 기준선의 조각을 한 줄로 묶는다(Hancom PDF는 대체로 줄마다 블록이 하나다).
    # 조각 안의 글자는 PDF가 적은 순서를 지킨다. 자간을 좁힌 줄은 글자 상자가 겹쳐서 x 순서로 세우면 뒤섞인다.
    rows.sort(key=lambda cs: ((min(c['y0'] for c in cs) + max(c['y1'] for c in cs)) / 2, min(c['x0'] for c in cs)))
    merged = []      # [[조각, 조각…]]
    for cs in rows:
        cy = (min(c['y0'] for c in cs) + max(c['y1'] for c in cs)) / 2
        h = max(c['y1'] for c in cs) - min(c['y0'] for c in cs)
        if merged:
            last = [c for seg in merged[-1] for c in seg]
            ly = (min(c['y0'] for c in last) + max(c['y1'] for c in last)) / 2
            lh = max(c['y1'] for c in last) - min(c['y0'] for c in last)
            if abs(cy - ly) < 0.45 * min(h, lh):
                merged[-1].append(list(cs))
                continue
        merged.append([list(cs)])
    lines = []
    for segs in merged:
        segs.sort(key=lambda seg: min(c['x0'] for c in seg))
        cs = [c for seg in segs for c in seg]
        visible = [c for c in cs if not c['c'].isspace()]
        if not visible:
            continue
        L = Line()
        L.page = pno + 1
        L.chars = cs
        L.x0 = min(c['x0'] for c in visible); L.x1 = max(c['x1'] for c in visible)
        L.y0 = min(c['y0'] for c in visible); L.y1 = max(c['y1'] for c in visible)
        sizes = sorted(c['size'] for c in visible)
        L.size = sizes[len(sizes) // 2]
        L.text = ''.join(c['c'] for c in cs)
        L.folio = False
        lines.append(L)
    pages.append({'W': W, 'H': H, 'lines': lines})

# ---------------------------------------------------------------- 2. 인쇄 쪽
ROMAN = re.compile(r'^[ivxlcdm]+$')
folios = []
for pno, pg in enumerate(pages, 1):
    label = None
    kind = 'unnumbered'
    for L in pg['lines']:
        t = nfkc(L.text).strip().lower()
        if L.y0 > pg['H'] * 0.88 and (ROMAN.match(t) or re.match(r'^\d{1,3}$', t)) and abs((L.x0 + L.x1) / 2 - pg['W'] / 2) < pg['W'] * 0.12:
            label = t
            kind = 'roman' if ROMAN.match(t) else 'printed'
            L.folio = True
            break
    if label is None:
        text = norm(''.join(L.text for L in pg['lines']))
        if pno == 1:
            label = '표지'
        elif '제출함' in text:
            label = '제출지'
        elif '심사를완료함' in text:
            label = '인준지'
        else:
            label = f'면{pno}'
    folios.append({'page': pno, 'label': label, 'kind': kind})
label_to_sheet = {f['label']: f['page'] for f in folios}
assert len(label_to_sheet) == len(folios), '인쇄 쪽 표시가 겹친다'
assert folios[-1]['kind'] == 'printed', '마지막 쪽에 인쇄 쪽번호가 없다'
write(SRC / 'thesis-folios.json', {'pages': folios}, compact=False)
REPORT['folios'] = {'unnumbered': [f for f in folios if f['kind'] == 'unnumbered'],
                    'roman': [f['label'] for f in folios if f['kind'] == 'roman'][:1] + [f['label'] for f in folios if f['kind'] == 'roman'][-1:],
                    'printed': [folios[-1]['label']]}

# ---------------------------------------------------------------- 3. 문단·조각
body_first = next(f['page'] for f in folios if f['kind'] == 'printed')
def page_margin(pg):
    xs = sorted(L.x0 for L in pg['lines'] if not L.folio and L.size < 12.5)
    return xs[0] if xs else 0

ref_start = None
ref_end = None
for pno, pg in enumerate(pages, 1):
    for L in pg['lines']:
        if L.size >= 12.5 and norm(L.text) == '참고문헌' and pno > body_first:
            ref_start = pno
        if ref_start and pno > ref_start and L.size >= 12.5 and norm(L.text).startswith('부록') and ref_end is None:
            ref_end = pno
assert ref_start, '참고문헌 표제를 찾지 못했다'
if ref_end is None:
    ref_end = N + 1
ref_left = min(L.x0 for p in range(ref_start, ref_end) for L in pages[p - 1]['lines'] if not L.folio and L.size < 12.5)

for pno0, pg in enumerate(pages, 1):
    left = page_margin(pg)
    in_refs = ref_start <= pno0 < ref_end
    prev = None
    para = -1
    for i, L in enumerate(pg['lines']):
        L.index = i
        L.heading = L.size >= 12.5
        gap = (L.y0 - prev.y1) if prev else 99
        if in_refs and prev is not None and not (L.folio or prev.folio or L.heading or prev.heading):
            new = L.x0 < ref_left + 6          # 참고문헌은 내어 쓰기: 왼쪽 끝에서 시작하는 줄이 새 항목
        else:
          new = (prev is None or L.folio or prev.folio or L.heading or prev.heading
               or L.x0 > left + 5.5 and abs(L.x0 - prev.x0) > 3   # 들여 쓴 첫 줄
               or gap > max(prev.size, L.size) * 1.25             # 문단 사이 간격
               or abs(L.size - prev.size) > 0.6
               or not prev.text.rstrip().endswith(tuple('.?!…)”’"\'')) and False)
        if new:
            para += 1
        L.para = para
        prev = L
        # 양쪽 맞춤으로 벌어진 곳에서 줄을 조각으로 나눈다.
        chunks = []
        cur = []
        for c in L.chars:
            if cur:
                reach = max(k['x1'] for k in cur)
                if c['x0'] - reach > max(1.2, 0.16 * c['size']):
                    chunks.append(cur); cur = []
            cur.append(c)
        if cur:
            chunks.append(cur)
        L.chunks = [ck for ck in chunks if any(not c['c'].isspace() for c in ck)]

# ---------------------------------------------------------------- 4. 쪽 글자층·복사 구분자·검색
separators = {}
search = []
for pno, pg in enumerate(pages, 1):
    W, H = pg['W'], pg['H']
    runs = []
    seps = []
    prev_line = None
    prev_text = ''
    prev_x1 = 0.0
    for L in pg['lines']:
        for k, ck in enumerate(L.chunks):
            text = ''.join(c['c'] for c in ck)
            vis = [c for c in ck if not c['c'].isspace()]
            x0 = min(c['x0'] for c in vis); x1 = max(c['x1'] for c in vis)
            y0 = min(c['y0'] for c in vis); y1 = max(c['y1'] for c in vis)
            shown = text.strip('\n')
            # 조각 끝의 공백은 폭 계산에서 빼야 글자 위치가 맞는다.
            core = shown.rstrip()
            runs.append({'text': core, 'x': R7(x0 / W), 'y': R7(y0 / H), 'w': R7((x1 - x0) / W), 'h': R7((y1 - y0) / H)})
            if prev_line is None:
                seps.append('N')
            elif k > 0 or (prev_line.para == L.para and prev_line.page == L.page):
                wide = k > 0 and x0 - prev_x1 > 0.9 * L.size     # 표의 칸처럼 넓게 떨어진 조각
                seps.append('S' if (prev_text[-1:].isspace() or text[:1].isspace() or wide) else 'C')
            else:
                seps.append('N')
            prev_text = text
            prev_line = L
            prev_x1 = x1
    separators[str(pno)] = ''.join(seps)
    write(OUT / 'metadata' / 'pages' / f'{pno}.json', {'page': pno, 'lines': runs, 'targets': []})
    # 검색 글: 같은 문단의 줄은 원문의 띄어쓰기대로 잇는다(줄이 낱말 가운데에서 바뀌면 붙인다).
    parts = []
    prev = None
    for L in pg['lines']:
        if L.folio:
            continue
        raw = re.sub(r'\s+', ' ', L.text)
        if prev is None:
            parts.append(raw)
        else:
            before = ''.join(parts)
            if prev.para != L.para or before.endswith(' ') or raw.startswith(' '):
                sep = ' '
            elif re.search(r'[A-Za-z0-9,;:.)]$', before) and re.match(r'[A-Za-z(]', raw) and 'http' not in before.split(' ')[-1]:
                sep = ' '          # 로마자 줄은 줄 끝 띄어쓰기가 빠져 있는 일이 있다
            else:
                sep = ''
            parts.append(sep + raw)
        prev = L
    flat = ''.join(parts)
    search.append({'page': pno, 'text': re.sub(r'\s+', ' ', re.sub(r'[·․]{4,}', ' … ', flat)).strip()})
write(SRC / 'line-separators.json', separators)
write(OUT / 'metadata' / 'search.json', search)

# ---------------------------------------------------------------- 5. 목차
toc_sheets = []
for pno, pg in enumerate(pages, 1):
    head = [norm(L.text) for L in pg['lines'] if L.heading]
    dotted = sum(1 for L in pg['lines'] if re.search(r'[·․]{8,}', L.text))
    if dotted >= 3:
        toc_sheets.append(pno)
REPORT['tocSheets'] = toc_sheets
TOC_LINE = re.compile(r'^(?P<lead>\s*)(?P<title>.*?)\s*[·․]{3,}\s*(?P<page>[0-9]{1,3}|[ivxlcdmⅰ-ⅿⅠ-Ⅿ]{1,6})\s*$', re.I)
BRACKETS = str.maketrans({'〈': '<', '〉': '>', '《': '<', '》': '>', '＜': '<', '＞': '>'})
def headkey(s):
    return norm(nfkc(s).translate(BRACKETS)).lower()
ENUM = re.compile(r'^\s*(\[?\d+(?:\.\d+)*\.?|[가-하]\.|<표\d+>|[ⅰ-ⅿⅠ-Ⅿ]+\.)')
toc = []
section_links = defaultdict(list)
missing = []
def find_heading(sheet, title):
    key = headkey(title)
    best = None
    for L in pages[sheet - 1]['lines']:
        if L.folio:
            continue
        t = headkey(L.text)
        if not t:
            continue
        if t == key:
            return L, True
        if (t.startswith(key) or key.startswith(t)) and len(t) >= max(2, len(key) * 0.6) and best is None:
            best = L
    if best is not None:
        return best, True
    # 목차와 본문의 표제 문구가 다르면 번호가 같은 표제로 잇고, 그 사실을 기록한다.
    m = ENUM.match(headkey(title))
    if m:
        for L in pages[sheet - 1]['lines']:
            if not L.folio and L.heading and headkey(L.text).startswith(m.group(1)):
                return L, False
    return None, False
for sheet in toc_sheets:
    pg = pages[sheet - 1]
    for L in pg['lines']:
        if L.folio or L.heading:
            continue
        m = TOC_LINE.match(L.text)
        if not m:
            continue
        title = re.sub(r'\s+', ' ', m.group('title')).strip()
        if re.fullmatch(r'(?:\S\s)+\S', title) and len(title) <= 9:
            title = title.replace(' ', '')
        label = nfkc(m.group('page')).lower()
        target = label_to_sheet.get(label)
        if not title or target is None:
            missing.append({'sheet': sheet, 'text': L.text.strip(), 'why': '쪽번호 대응 없음'})
            continue
        lead = len(m.group('lead').replace('　', '  '))
        level = 1 + min(3, lead // 5)
        vis = [c for c in L.chars if not c['c'].isspace()]
        rect = {'x': R7(vis[0]['x0'] / pg['W']), 'y': R7(L.y0 / pg['H']), 'w': R7((vis[-1]['x1'] - vis[0]['x0']) / pg['W']), 'h': R7((L.y1 - L.y0) / pg['H'])}
        H, exact = find_heading(target, title)
        # 「초 록」처럼 띄어 쓴 표제와 <표 n> 캡션도 같은 방법으로 찾는다.
        ty = R7(max(0.0, (H.y0 - 6) / pages[target - 1]['H'])) if H else 0.0
        if not H:
            missing.append({'sheet': sheet, 'text': title, 'why': f'{target}면에서 표제를 찾지 못해 쪽 머리로 연결'})
        elif not exact:
            missing.append({'sheet': sheet, 'text': title, 'why': f'{target}면의 표제는 「{H.text.strip()}」로 목차와 문구가 다르다(번호로 연결)'})
        is_table = bool(re.match(r'^[<〈]\s*표', title))
        if not is_table:
            toc.append({'title': title, 'page': target, 'level': level})
        section_links[str(sheet)].append({'kind': 'section', **rect, 'targetPage': target, 'targetY': ty, 'title': title, 'label': title})
REPORT['toc'] = {'entries': len(toc), 'links': sum(len(v) for v in section_links.values()), 'issues': missing}
write(SRC / 'section-link-data.json', section_links)

# ---------------------------------------------------------------- 6. 참고문헌 목록
ref_margin = min(L.x0 for p in range(ref_start, ref_end) for L in pages[p - 1]['lines'] if not L.folio and not L.heading)
entries = []
for p in range(ref_start, ref_end):
    for L in pages[p - 1]['lines']:
        if L.folio or L.heading:
            continue
        if L.x0 < ref_margin + 6:
            entries.append({'lines': []})
        if not entries:
            continue
        entries[-1]['lines'].append(L)
def entry_text(lines):
    out = ''
    for L in lines:
        t = re.sub(r'\s+', ' ', L.text.replace('\n', ' '))
        if out and not out.endswith(' ') and re.search(r'[A-Za-z0-9,;:]$', out) and re.match(r'[A-Za-z(]', t.lstrip()) and 'http' not in out.split(' ')[-1]:
            out += ' '
        out += t.lstrip() if out.endswith(' ') else t
    return re.sub(r'\s+', ' ', out).strip()
YEAR = re.compile(r'\((\d{4}[a-z]?|n\.d\.)([^)]*)\)\.?')
YEAR_HEAD = re.compile(r'\((\d{4}[a-z]?|n\.d\.)[^)]*\)\.')
# 외국 법령은 본문에서 우리말 이름으로 불린다(논문 Ⅱ.1 첫 문단의 표기와 참고문헌 항목을 대조해 적은 대응).
FOREIGN_LAW_ALIASES = {'Older Americans Act': ['미국노인법'], '高齢者虐待': ['고령자학대방지법'], '老人福利法': ['노인복리법']}
references = []
for i, e in enumerate(entries, 1):
    full = entry_text(e['lines'])
    kr_law = re.match(r'^(?:「)?([가-힣 ]{2,30}(?:법|법률|시행령|시행규칙))(?:」)?\.\s*(?:법률|대통령령|[가-힣]{2,12}부령)\s*제\d+호', full)
    foreign_law = re.match(r'^(미국|일본|대만|독일|영국|프랑스|중국)\.\s+(.+?)\.\s', full)
    law = bool(kr_law or (foreign_law and not YEAR_HEAD.search(full[:60])))
    m = YEAR.search(full)
    families, year, title, author_text = [], '', '', ''
    aliases = []
    if kr_law:
        title = kr_law.group(1).strip()
        author_text = title
        families = [title]
        aliases = [title]
        ym = re.search(r'((?:19|20)\d{2})\.\s*\d{1,2}\.\s*\d{1,2}\.\s*시행', full)
        year = ym.group(1) if ym else ''
    elif law:
        title = foreign_law.group(2).strip()
        author_text = foreign_law.group(1)
        families = [title]
        for needle, names in FOREIGN_LAW_ALIASES.items():
            if needle in full:
                aliases = names
        ym = re.search(r'(?:1[89]|20)\d{2}', full)
        year = ym.group(0) if ym else ''
    elif m:
        author_text = full[:m.start()].strip()
        year = m.group(1)
        rest = full[m.end():].strip()
        title = re.split(r'(?<=[.?!])\s+', rest, maxsplit=1)[0].rstrip('.')
        if re.search('[가-힣]', author_text) and not re.search(r'[A-Za-z]{3,},\s*[A-Z]\.', author_text):
            families = [v.strip() for v in re.split(r'\s*[,·]\s*', author_text) if v.strip()]
        else:
            pairs = re.findall(r"([A-Za-zÀ-ž][A-Za-zÀ-ž’'\-]*(?: [A-Za-zÀ-ž][A-Za-zÀ-ž’'\-]*)*),\s*((?:[A-Z]\.\s*-?)+)", author_text)
            # 기관 저자는 첫 쉼표 앞의 기관명으로 인용된다(United Nations, Department of … → United Nations).
            families = [fam for fam, _ in pairs] or [author_text.rstrip('.').split(',')[0].strip()]
    else:
        author_text = full.split('.')[0]
        families = [author_text]
    urls = re.findall(r'https?://[^\s]+', full)
    url = urls[0].rstrip('.,)') if urls else ''
    pg0 = e['lines'][0].page
    if kr_law and not url:
        url = 'https://www.law.go.kr/법령/' + title.replace(' ', '')
    references.append({'id': f'r{i:03}', 'authorText': author_text, 'families': families, 'year': year, 'title': title, 'aliases': aliases,
                       'entry': full, 'kind': 'legislation' if law else 'reference', 'url': url,
                       'page': pg0, 'lines': e['lines']})
REPORT['references'] = {'sheets': [ref_start, ref_end - 1], 'count': len(references),
                        'withoutYear': [r['entry'][:60] for r in references if not r['year']]}

# ---------------------------------------------------------------- 7. 옛 원전 대응
old_cite = json.loads((OLD / 'citation-data.json').read_text(encoding='utf-8'))
old_sources = json.loads((OLD / 'reference-sources.json').read_text(encoding='utf-8'))
old_by_ref = defaultdict(list)
for s in old_sources:
    old_by_ref[s['referenceId']].append(s)
def keyname(s):
    return norm(nfkc(s)).lower().replace('’', "'")
def match_old(ref):
    best, score = None, 0.0
    for o in old_cite['references']:
        if o['year'] != ref['year'] and not (ref['kind'] == 'legislation' and o.get('kind') == 'legislation'):
            continue
        a = keyname(o['authors'][0].split(',')[0]) if o['authors'] else ''
        b = keyname(ref['families'][0]) if ref['families'] else ''
        if not a or not b or not (a == b or a in b or b in a):
            continue
        r = difflib.SequenceMatcher(None, keyname(o['title'])[:60], keyname(ref['title'])[:60]).ratio()
        if r > score:
            best, score = o, r
    return (best, score) if score >= 0.55 else (None, score)
added_sources = json.loads(Path(args.added).read_text(encoding='utf-8')) if Path(args.added).exists() else []
def match_added(ref):
    """10/24 뒤에 확보한 원전(scripts/sources-added.json). 첫 저자·연도·제목이 맞아야 한다."""
    for a in added_sources:
        m = a['match']
        if m['year'] != ref['year'] or not ref['families'] or keyname(m['family']) != keyname(ref['families'][0]):
            continue
        want, have = keyname(m['title']), keyname(ref['title'])
        n = min(len(want), len(have), 60)          # 대응표에는 부제를 뺀 제목을 적는다
        if n >= 12 and difflib.SequenceMatcher(None, want[:n], have[:n]).ratio() >= 0.9:
            return a
    return None
revised_sources = json.loads(Path(args.revised).read_text(encoding='utf-8')) if Path(args.revised).exists() else []
def match_revised(ref):
    """다시 엮은 발췌본·법령 조문 확인면(scripts/sources-revised.json). 참고문헌 항목의 첫머리가 맞아야 한다."""
    hits = [a for a in revised_sources if nfkc(ref['entry']).startswith(nfkc(a['match']['entryPrefix']))]
    assert len(hits) <= 1, ('다시 엮은 자산이 한 항목에 둘 이상 걸린다', ref['entry'][:40])
    return hits[0] if hits else None
sources = []
source_index = {}
unmatched_refs = []
for ref in references:
    o, score = match_old(ref)
    src = old_by_ref.get(o['id']) if o else None
    ref['old'] = o['id'] if o else None
    ref['source'] = None
    a = match_revised(ref)
    if a:
        src = [{k: a[k] for k in ('id', 'sha256', 'pages', 'pageSizes', 'coverage', 'coverageLabel', 'targetPage')}]
        ref['added'] = True
        a['used'] = True
    if not src:
        a = match_added(ref)
        if a:
            src = [{k: a[k] for k in ('id', 'sha256', 'pages', 'pageSizes', 'coverage', 'coverageLabel', 'targetPage')}]
            ref['added'] = True
    if src:
        s = src[0]
        ref['source'] = s['id']
        ref['record'] = s            # 같은 PDF를 나눠 쓰는 편저는 문헌마다 수록 범위가 다르다.
        ref['targetPage'] = int(s.get('targetPage') or 1)
        ref['coverage'] = s.get('coverage', 'full')
        ref['coverageLabel'] = s.get('coverageLabel', '')
        if s['id'] not in source_index:
            source_index[s['id']] = s
    else:
        unmatched_refs.append({'id': ref['id'], 'entry': ref['entry'][:110], 'old': ref['old']})
    ref['sid'] = ref['id']      # 열람 앱의 자료 식별자는 참고문헌 항목마다 하나다(같은 PDF를 나눠 쓰는 편저 포함).
REPORT['sources'] = {'withPdf': sum(1 for r in references if r['source']), 'withoutPdf': unmatched_refs,
                     'revisedUnused': [a['match']['entryPrefix'] for a in revised_sources if not a.get('used')]}

# ---------------------------------------------------------------- 8. 본문 글자 흐름(쪽을 넘어 이어진다)
body_last = ref_start - 1
appendix = list(range(ref_end, N + 1)) if ref_end <= N else []
stream = []      # 공백 아닌 글자: {c,page,line(Line),x0..}
spaced = []      # 띄어쓰기를 살린 글자열과 stream 색인
def feed(sheets):
    global stream, spaced
    for p in sheets:
        for L in pages[p - 1]['lines']:
            if L.folio:
                continue
            if stream and stream[-1]['L'] is not L:
                last = stream[-1]['L']
                same_para = (last.page == L.page and last.para == L.para) or (last.page != L.page and not L.heading and not last.heading and L.x0 <= page_margin(pages[p - 1]) + 5.5 and abs(L.size - last.size) < 0.6)
                if not same_para:
                    spaced.append(('\n', None))
                elif last.text[-1:].isspace() or L.text[:1].isspace():
                    spaced.append((' ', None))
            for c in L.chars:
                if c['c'].isspace():
                    if spaced and spaced[-1][0] not in (' ', '\n'):
                        spaced.append((' ', None))
                    continue
                stream.append({**c, 'L': L})
                spaced.append((c['c'], len(stream) - 1))
feed(range(body_first, body_last + 1))
body_stream_end = len(stream)
feed(appendix)
text = ''.join(c['c'] for c in stream)
sp_text = ''.join(c for c, _ in spaced)
sp_of = {}
for si, (c, k) in enumerate(spaced):
    if k is not None:
        sp_of[k] = si

def rects_for(a, b):
    """stream[a:b]를 쪽·줄별 사각형으로."""
    rows = defaultdict(list)
    order = []
    for k in range(a, b):
        c = stream[k]
        key = (c['L'].page, c['L'].index)
        if key not in rows:
            order.append(key)
        rows[key].append(c)
    out = defaultdict(list)
    for key in order:
        cs = rows[key]
        pg = pages[key[0] - 1]
        x0 = min(c['x0'] for c in cs); x1 = max(c['x1'] for c in cs)
        y0 = min(c['y0'] for c in cs); y1 = max(c['y1'] for c in cs)
        out[key[0]].append({'x': R7(x0 / pg['W']), 'y': R7(y0 / pg['H']), 'w': R7((x1 - x0) / pg['W']), 'h': R7((y1 - y0) / pg['H']), 'line': key[1]})
    return out
def shown(a, b):
    return re.sub(r'\s+', ' ', sp_text[sp_of[a]:sp_of[b - 1] + 1]).strip()

# ---------------------------------------------------------------- 9. 인용 찾기
ref_keys = []
for ref in references:
    fams = [keyname(f) for f in ref['families'] if f.strip()]
    ref_keys.append(fams)
def year_tokens(body):
    return re.findall(r'(?<![0-9])(?:1[6-9]|20)\d{2}[a-z]?(?![0-9])|n\.d\.', body)
def name_at(left, fam):
    """left(공백 없는 글자열) 끝에서 저자 표기를 찾는다. 시작 위치를 돌려준다."""
    cands = []
    first = re.escape(fam[0])
    pats = [first + r'(?:외|등|etal\.?)?']
    if len(fam) > 1:
        pats.append(first + r'(?:,|&|와|과|·|및|and)*' + re.escape(fam[-1]))
        pats.append(first + ''.join(r'(?:,|&|와|과|·|및|and)*' + re.escape(x) for x in fam[1:]))
    for pat in pats:
        m = re.search('(' + pat + r')(?:\[[^\]]{0,20}\])?$', left, re.I)
        if m:
            cands.append(m.start())
    return min(cands) if cands else None

# 본문이 참고문헌의 첫 저자와 다른 이름으로 적은 인용(예: 셋째 저자 이름으로 「Charles 등(1999)」).
alias_rows = json.loads(Path(args.aliases).read_text(encoding='utf-8')) if Path(args.aliases).exists() else []
aliases = []
for row in alias_rows:
    hits = [r for r in references if nfkc(r['entry']).startswith(nfkc(row['entryPrefix']))]
    assert len(hits) == 1, ('이름 대응표의 참고문헌을 찾지 못했다', row)
    aliases.append((hits[0], [keyname(row['name'])], row['year']))
alias_used = []
lower = text.lower().replace('’', "'")
found = []      # {a,b,works:[{ref,a,b}],kind}
unmatched = []
for m in re.finditer(r'\([^()]{0,260}\)', text):
    body = m.group()[1:-1]
    years = year_tokens(body)
    if not years:
        continue
    a, b = m.start(), m.end()
    low = lower[a:b]
    works = []
    narrative = bool(re.match(r'^(?:(?:1[6-9]|20)\d{2}[a-z]?|n\.d\.)', body))
    if not narrative:
        # (저자, 연도; 저자, 연도) — 쌍반점으로 나눈 토막마다 문헌을 찾는다.
        pos = a + 1
        for seg in body.split(';'):
            sa, sb = pos, pos + len(seg)
            pos = sb + 1
            ys = year_tokens(seg)
            segl = lower[sa:sb]
            hit = []
            for ref, fams in zip(references, ref_keys):
                if ref['kind'] == 'legislation' or not fams or ref['year'] not in ys:
                    continue
                at = segl.find(fams[0])
                if at < 0:
                    continue
                # 같은 성의 다른 저자를 가르기 위해 둘째 저자도 본다.
                others = [r2 for r2, f2 in zip(references, ref_keys) if r2 is not ref and f2 and f2[0] == fams[0] and r2['year'] == ref['year'] and r2['kind'] != 'legislation']
                if others and len(fams) > 1 and fams[1] not in segl and not re.search(r'외|etal', segl):
                    continue
                hit.append((at, ref))
            hit.sort(key=lambda t: (t[0], segl.find(t[1]['year'])))
            for _, ref in hit:
                works.append({'ref': ref, 'a': sa, 'b': sb})
        segs = {(w['a'], w['b']) for w in works}
        if len(segs) == 1:
            for w in works:          # 문헌이 하나뿐인 괄호는 괄호까지 누를 수 있게 한다.
                w['a'], w['b'] = a, b
    else:
        cands = [(ref, fams) for ref, fams in zip(references, ref_keys) if ref['kind'] != 'legislation' and fams and ref['year'] in years]
        best = None
        for ref, fams in cands:
            left = lower[max(0, a - 90):a]
            at = name_at(left, fams)
            if at is None:
                continue
            start = max(0, a - 90) + at
            if best is None or start < best[0]:
                best = (start, [ref])
            elif start == best[0]:
                best[1].append(ref)
        if not best:
            for ref, fams, year in aliases:
                left = lower[max(0, a - 90):a]
                at = name_at(left, fams) if year in years else None
                if at is not None:
                    works.append({'ref': ref, 'a': max(0, a - 90) + at, 'b': b})
                    alias_used.append({'page': stream[a]['L'].page, 'text': shown(max(0, a - 90) + at, b), 'reference': ref['entry'][:60]})
                    break
        if best:
            # 같은 저자의 여러 해 「Jarvis(2006, 2009)」
            start = best[0]
            same = [ref for ref, fams in cands if name_at(lower[max(0, a - 90):a], fams) is not None and max(0, a - 90) + name_at(lower[max(0, a - 90):a], fams) == start]
            for ref in sorted(same, key=lambda r: body.find(r['year'])):
                works.append({'ref': ref, 'a': start, 'b': b})
        # 재인용: (1986, Rossiter, 2007에서 재인용)
        if '재인용' in body:
            for ref, fams in zip(references, ref_keys):
                if ref['kind'] != 'legislation' and fams and ref['year'] in years and fams[0] in low and all(w['ref'] is not ref for w in works):
                    works.append({'ref': ref, 'a': a, 'b': b})
    if works:
        found.append({'a': min(a, min(w['a'] for w in works)), 'b': b, 'works': works, 'kind': 'narrative' if narrative else 'parenthetical'})
    elif not re.fullmatch(r'[\d\s.,~–\-년월일]+', body):
        unmatched.append({'page': stream[a]['L'].page, 'text': shown(a, b), 'context': shown(max(0, a - 40), min(len(text), b + 10))})
# 법령: 참고문헌에 실린 법 이름이 낫표로 인용된 곳
for ref, fams in zip(references, ref_keys):
    if ref['kind'] != 'legislation':
        continue
    for alias in ref['aliases']:
        for m in re.finditer('「' + re.escape(norm(alias)) + '」', text):
            same = next((f for f in found if f['kind'] == 'legislation' and f['a'] == m.start()), None)
            if same:   # 한 이름이 두 항목(제정·개정)에 걸친다
                same['works'].append({'ref': ref, 'a': m.start(), 'b': m.end()})
            else:
                found.append({'a': m.start(), 'b': m.end(), 'works': [{'ref': ref, 'a': m.start(), 'b': m.end()}], 'kind': 'legislation'})
found.sort(key=lambda f: (f['a'], f['b']))
# 겹친 것 정리(법령 이름이 괄호 인용 안에 든 경우 등)
clean = []
for f in found:
    if clean and f['a'] < clean[-1]['b'] and f['kind'] == 'legislation':
        continue
    clean.append(f)
found = clean

# 문장 경계
def sentence_bounds(a, b):
    sa = sp_of[a]; sb = sp_of[b - 1] + 1
    start = sa
    depth = 0
    while start > 0:
        ch = sp_text[start - 1]
        if ch == '\n':
            break
        if ch in ')]': depth += 1
        if ch in '([': depth = max(0, depth - 1)
        if ch in '.?!' and depth == 0 and start < len(sp_text) and sp_text[start] == ' ' and not (ch == '.' and start >= 2 and sp_text[start - 2].isdigit() and start + 1 < len(sp_text) and sp_text[start + 1].isdigit()):
            # 「et al.」「p.」 같은 약어 뒤는 문장 끝이 아니다.
            tail = sp_text[max(0, start - 7):start]
            if not re.search(r'(?:et al|pp?|Vol|No|ed|eds|Ed|n\.d)\.$', tail):
                start += 1
                break
        start -= 1
    end = sb
    depth = 0
    while end < len(sp_text):
        ch = sp_text[end]
        if ch == '\n':
            break
        if ch in '([': depth += 1
        if ch in ')]': depth = max(0, depth - 1)
        end += 1
        if ch in '.?!' and depth == 0 and (end >= len(sp_text) or sp_text[end] in ' \n'):
            tail = sp_text[max(0, end - 7):end]
            if not re.search(r'(?:et al|pp?|Vol|No|ed|eds|Ed|n\.d)\.$', tail):
                break
    return start, end

# 인용면: (원전 자산, 인용 문장 지문)마다 근거가 실린 쪽 구간. 첫 구간이 눌렀을 때 열리는 쪽이다.
# 자산이 바뀌거나 문장이 바뀌면 맞지 않으므로 그 인용은 인용면 없이 둔다(보고서에 남긴다).
cited_rows = json.loads(Path(args.cited).read_text(encoding='utf-8')) if Path(args.cited).exists() else []
cited_by = {}
for row in cited_rows:
    cited_by[(row['asset'], row['sentence'])] = [[int(a), int(b)] for a, b in row['pages']]
cited_seen = set()
cited_missing = []
cited_groups = defaultdict(dict)      # 문헌 → {인용 번호: [[시작, 끝], …]}
def cited_pages(ref, sentence, n):
    if not ref['source']:
        return None
    key = (ref['source'], hashlib.sha256(sentence.encode('utf-8')).hexdigest()[:16])
    groups = cited_by.get(key)
    have = {int(z['page']) for z in (ref['record'].get('pageSizes') or [])}
    if groups and all(a in have and b in have and a <= b for a, b in groups):
        cited_seen.add(key)
        cited_groups[ref['sid']][str(n)] = sorted(groups)
        return groups
    cited_missing.append({'number': n, 'page': stream[found[n - 1]['a']]['L'].page, 'reference': ref['entry'][:70]})
    return None
notes = []
spans = defaultdict(list)
for n, f in enumerate(found, 1):
    s0, s1 = sentence_bounds(f['a'], f['b'])
    sentence = sp_text[s0:s1]
    lead = len(sentence) - len(sentence.lstrip())
    s0 += lead
    sentence = re.sub(r'\s+', ' ', sentence.strip())
    page = stream[f['a']]['L'].page
    srcs = []
    seen = set()
    for k, w in enumerate(f['works'], 1):
        ref = w['ref']
        disp = shown(w['a'], w['b'])
        # 문장 안의 글자 위치(공백을 하나로 줄인 문장 기준)
        prefix = re.sub(r'\s+', ' ', sp_text[s0:sp_of[w['a']]])
        ns = len(prefix)
        ne = ns + len(disp)
        if sentence[ns:ne] != disp:
            at = sentence.find(disp)
            ns, ne = (at, at + len(disp)) if at >= 0 else (0, 0)
        by_page = rects_for(w['a'], w['b'])
        gid = f'c{n}-{k}'
        label = disp.strip('()')
        groups = cited_pages(ref, sentence, n) if ref['sid'] not in seen else cited_groups[ref['sid']].get(str(n))
        # 인용면을 정해 둔 인용은 그 쪽에서, 아니면 문헌의 첫 화면(옛 기준 쪽)에서 연다.
        first = groups[0][0] if groups else None
        for p, rects in by_page.items():
            spans[str(p)].append({'number': n, 'id': gid, 'sourceId': ref['sid'], 'sourcePage': first if ref['source'] else None,
                                  'label': ref['entry'], 'cite': label, 'noteStart': ns, 'noteEnd': ne, 'rects': rects})
        if ref['sid'] not in seen:
            seen.add(ref['sid'])
            item = {'id': ref['sid'], 'label': ref['entry']}
            if ref['source']:
                item['image'] = True
                if groups:
                    flat = [p for a, b in groups for p in range(a, b + 1)]
                    item.update({'page': first, 'previewPages': flat})
                # 인용면을 정하지 못한 인용에는 쪽을 적지 않는다(앱이 문헌의 첫 화면에서 열고 「인용면」이라 부르지 않는다).
            if ref['url']:
                item['officialUrl'] = ref['url']
            srcs.append(item)
    notes.append({'number': n, 'page': page, 'text': sentence, 'cite': shown(f['a'], f['b']), 'kind': f['kind'], 'sources': srcs, 'markers': []})
for p in spans:
    for s in spans[p]:
        if s['sourcePage'] is None:
            del s['sourcePage']
write(SRC / 'citation-source-spans.json', spans)
write(OUT / 'metadata' / 'citations.json', {'notes': notes})
cited = {w['ref']['id'] for f in found for w in f['works']}
REPORT['citedPages'] = {'pairsWithSource': sum(len(v) for v in cited_groups.values()) + len(cited_missing),
                        'withCitedPage': sum(len(v) for v in cited_groups.values()),
                        'withoutCitedPage': cited_missing,
                        'unusedRows': sum(1 for k in cited_by if k not in cited_seen)}
REPORT['aliases'] = alias_used
REPORT['citations'] = {'notes': len(notes), 'works': sum(len(f['works']) for f in found),
                       'byKind': {k: sum(1 for f in found if f['kind'] == k) for k in ('parenthetical', 'narrative', 'legislation')},
                       'unmatchedYearParentheses': unmatched,
                       'referencesNeverCited': [{'id': r['id'], 'entry': r['entry'][:90]} for r in references if r['id'] not in cited]}

# ---------------------------------------------------------------- 10. 참고문헌 쪽의 링크
external = defaultdict(list)
ref_targets = defaultdict(list)
for ref in references:
    pg = pages[ref['page'] - 1]
    by_page = defaultdict(list)
    for L in ref['lines']:
        by_page[L.page].append(L)
    for p, Ls in by_page.items():
        P = pages[p - 1]
        rects = [{'x': R7(L.x0 / P['W']), 'y': R7(L.y0 / P['H']), 'w': R7((L.x1 - L.x0) / P['W']), 'h': R7((L.y1 - L.y0) / P['H']), 'line': L.index} for L in Ls]
        ref_targets[str(p)].append({'number': 0, 'id': 'b-' + ref['id'], 'sourceId': ref['sid'], **({'sourcePage': ref['targetPage']} if ref['source'] else {}),
                                    'label': ref['entry'], 'cite': ref['entry'][:40], 'noteStart': 0, 'noteEnd': 0, 'rects': rects})
write(SRC / 'bibliography-spans.json', ref_targets)

# ---------------------------------------------------------------- 11. 목록·원전 색인
catalog_sources = []
used = set()
for ref in references:
    if ref['sid'] in used:
        continue
    used.add(ref['sid'])
    item = {'id': ref['sid'], 'title': ref['entry'], 'kind': '법령' if ref['kind'] == 'legislation' else '문헌'}
    if ref['url']:
        item['url'] = ref['url']
    if ref['source']:
        s = ref['record']
        item['pageCount'] = int(s['pages'])
        item['startPage'] = int(ref.get('targetPage') or 1)
        if ref.get('coverageLabel'):
            item['coverage'] = ref['coverageLabel']
    catalog_sources.append(item)
# 같은 PDF를 두 문헌이 나눠 쓰는 편저는 문헌별로 따로 보이게 한다.
printed = {'ranges': {}, 'labels': {}, 'spreads': {}, 'citations': {}, 'editions': {}, 'extraSources': {}, 'alternateFolios': {}}
source_pages = json.loads(Path(args.source_pages).read_text(encoding='utf-8')) if Path(args.source_pages).exists() else {}
render_plan = []
for ref in references:
    if not ref['source']:
        continue
    s = ref['record']
    sizes = [{'page': int(z['page']), 'width': float(z['width']), 'height': float(z['height'])} for z in (s.get('pageSizes') or [])]
    span = re.search(r'PDF\s*(\d+)[–-](\d+)쪽\s*\(인쇄\s*(\d+)[–-](\d+)쪽\)', s.get('coverageLabel', ''))
    if s.get('coverage') == 'chapter-in-book' and span:
        a, b, pa, pb = map(int, span.groups())
        assert b - a == pb - pa, ref['id']
        sizes = [z for z in sizes if a <= z['page'] <= b]
        printed['ranges'][ref['sid']] = [[a, b, pa]]     # 옛 검토 때 확인해 적어 둔 수록 범위와 인쇄 쪽
    # 원전 자산마다 확인해 둔 인쇄 쪽번호(전문은 구간, 발췌본은 쪽마다).
    table = source_pages.get(ref['source'])
    if table:
        have = {z['page'] for z in sizes}
        ranges = [[a, b, p] for a, b, p in table.get('ranges', []) if a in have and b in have]
        if ranges and ref['sid'] not in printed['ranges']:
            printed['ranges'][ref['sid']] = ranges
        marks = {str(k): v for k, v in table.get('labels', {}).items() if int(k) in have}
        if marks:
            printed['labels'][ref['sid']] = marks
    if cited_groups.get(ref['sid']):
        printed['citations'][ref['sid']] = {k: [[a, b] for a, b in v] for k, v in sorted(cited_groups[ref['sid']].items(), key=lambda t: int(t[0]))}
    manifest = {'sourceId': ref['sid'], 'pageCount': int(s['pages']), 'pages': sizes,
                'availability': 'complete' if s.get('coverage') in ('full', 'chapter-in-book', 'chapter', 'accepted-manuscript', 'prepublication') else 'excerpt',
                'coverageLabel': s.get('coverageLabel', '')}
    write(OUT / 'references' / 'manifests' / f"{ref['sid']}.json", manifest)
    # 원전 쪽 그림을 만들 때 쓰는 표(어느 PDF의 어느 쪽을 어느 문헌 이름으로 그리는가). PDF는 저장소 밖에 둔다.
    render_plan.append({'id': ref['sid'], 'asset': ref['source'], 'sha256': s.get('sha256', ''), 'added': bool(ref.get('added')),
                        'pages': [z['page'] for z in sizes], 'entry': ref['entry'][:80]})
write(SRC / 'printed-page-data.json', printed, compact=False)
title_lines = [L for L in pages[0]['lines']]
meta_title = '노인학습자의 문화예술교육 참여경험에 관한 사례연구'
meta_sub = '시니어 발레단의 가능한 자기 인식을 중심으로'
cover = norm(''.join(L.text for L in pages[0]['lines']))
assert norm(meta_title) in cover and norm(meta_sub) in cover, '표지의 제목이 바뀌었다'
catalog = {'title': meta_title, 'subtitle': meta_sub, 'author': '신현하', 'pageCount': N, 'bodyStartPage': body_first,
           'searchEnabled': True, 'toc': toc, 'sources': catalog_sources, 'edition': EDITION,
           'editionLabel': args.label or EDITION, 'pdfSha256': sha}
write(OUT / 'metadata' / 'catalog.json', catalog)
write(APP / 'reports' / f'sources-{EDITION}.json', render_plan, compact=False)
write(SRC / 'edition-meta.json', {'edition': EDITION, 'pages': N, 'label': args.label or EDITION, 'pdfSha256': sha,
                                  'title': meta_title, 'subtitle': meta_sub, 'author': '신현하',
                                  'bodyStartPage': body_first, 'lastRoman': REPORT['folios']['roman'][-1] if REPORT['folios']['roman'] else '',
                                  'referenceSheets': [ref_start, ref_end - 1]}, compact=False)
write(SRC / 'references.json', [{'id': r['id'], 'sid': r['sid'], 'entry': r['entry'], 'year': r['year'], 'kind': r['kind'], 'url': r['url'], 'hasPdf': bool(r['source']),
                                 'coverageLabel': r.get('coverageLabel', ''), 'page': r['page']} for r in references], compact=False)

# ---------------------------------------------------------------- 12. 쪽 그림
if not args.no_images:
    from PIL import Image
    for pno in range(N):
        page = doc[pno]
        scale = 1320 / page.rect.width
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
        img.save(OUT / 'pages' / f'{pno + 1}.webp', 'WEBP', quality=80, method=4)
    REPORT['images'] = {'count': N, 'width': 1320}

REPORT['pdf'] = {'sha256': sha, 'pages': N, 'bodyFirstSheet': body_first, 'size': [pages[0]['W'], pages[0]['H']]}
write(APP / 'reports' / f'dataset-{EDITION}.json', REPORT, compact=False)
print(json.dumps({k: (v if k not in ('citations', 'sources', 'toc') else None) for k, v in REPORT.items()}, ensure_ascii=False, indent=1))
print('toc', REPORT['toc']['entries'], 'links', REPORT['toc']['links'], 'issues', len(REPORT['toc']['issues']))
print('refs', REPORT['references']['count'], 'withPdf', REPORT['sources']['withPdf'], 'withoutPdf', len(REPORT['sources']['withoutPdf']))
print('citations', {k: v for k, v in REPORT['citations'].items() if k in ('notes', 'works', 'byKind')}, 'unmatched', len(unmatched), 'neverCited', len(REPORT['citations']['referencesNeverCited']))
