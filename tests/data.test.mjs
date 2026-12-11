// 자료 생성기가 만든 파일들이 서로 맞는지 확인한다. 실행: npm test
// 열람 서버에 올리는 자료(.dataset/<판본>)는 저장소에 없다. 그 폴더가 있을 때만 그 부분을 검사한다.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync, existsSync, readdirSync} from 'node:fs';

const at = path => new URL('../' + path, import.meta.url);
const json = path => JSON.parse(readFileSync(at(path), 'utf8'));
const meta = json('src/data/edition-meta.json');
const root = '.dataset/' + meta.edition + '/';
const dataset = existsSync(at(root + 'metadata/catalog.json'));
const folios = json('src/data/thesis-folios.json').pages;
const spans = json('src/data/citation-source-spans.json');
const bibliography = json('src/data/bibliography-spans.json');
const sections = json('src/data/section-link-data.json');
const separators = json('src/data/line-separators.json');
const references = json('src/data/references.json');
const inside = r => [r.x, r.y, r.w, r.h].every(Number.isFinite) && r.w > 0 && r.h > 0 && r.x >= 0 && r.y >= 0 && r.x + r.w <= 1.001 && r.y + r.h <= 1.001;

test('판본 이름과 쪽 표', () => {
  assert.match(meta.edition, /^master-[0-9]{8}$/);
  assert.equal(folios.length, meta.pages);
  assert.deepEqual(folios.map(f => f.page), Array.from({length: meta.pages}, (_, i) => i + 1));
  assert.equal(new Set(folios.map(f => f.label)).size, folios.length, '인쇄 쪽 표시가 겹치지 않는다');
  assert.equal(folios.at(-1).kind, 'printed');
  assert.equal(folios[meta.bodyStartPage - 1].label, '1');
  assert.equal(Object.keys(separators).length, meta.pages);
});

test('목차 링크와 인용 위치가 쪽 안에 있다', () => {
  for (const [page, targets] of Object.entries(sections)) for (const t of targets) {
    assert.ok(Number(page) >= 1 && Number(page) <= meta.pages && inside(t));
    assert.ok(t.targetPage >= 1 && t.targetPage <= meta.pages && t.targetY >= 0 && t.targetY <= 1);
  }
  const ids = new Set(references.map(r => r.sid));
  assert.equal(ids.size, references.length);
  for (const [page, list] of Object.entries(spans)) for (const span of list) {
    assert.ok(Number(page) >= meta.bodyStartPage && Number(page) <= meta.pages);
    assert.ok(ids.has(span.sourceId), span.sourceId);
    assert.ok(span.rects.length && span.rects.every(inside), page + '쪽 인용 위치');
  }
  const listed = new Set();
  for (const list of Object.values(bibliography)) for (const span of list) {
    assert.ok(ids.has(span.sourceId) && span.rects.every(inside));
    listed.add(span.sourceId);
  }
  assert.equal(listed.size, ids.size, '참고문헌의 모든 항목을 누를 수 있다');
});

test('체크리스트·법학 전용 기능은 없고, 열람 서버는 master 것만 쓴다', () => {
  const files = readdirSync(at('src/')).filter(name => /\.(tsx?|css)$/.test(name));
  for (const name of files) {
    const text = readFileSync(at('src/' + name), 'utf8');
    assert.ok(!/review-history|ReviewChecklist|심사 체크리스트|수정이력|case-pane|law-pane|examiner-(visit|page|notes)/.test(text), name);
  }
  const api = readFileSync(at('src/reader-api.ts'), 'utf8');
  assert.ok(api.includes("'master-visit'") && api.includes("'master-page?'"));
  const tools = readFileSync(at('public/reader-tools.js'), 'utf8');
  assert.ok(!/glossary|examiner-notes/.test(tools) && tools.includes('/functions/v1/master-notes?edition='));
});

test('논문·원전의 내용 파일은 저장소에 두지 않는다', () => {
  assert.ok(!existsSync(at('public/data')), 'public/data');
  assert.ok(!existsSync(at('public/vendor')), 'public/vendor');
  const ignore = readFileSync(at('.gitignore'), 'utf8');
  for (const rule of ['.dataset/', '*.pdf', '*.hwp']) assert.ok(ignore.includes(rule), rule);
});

test('서버에 올리는 자료: 쪽·목차·인용·원전', {skip: !dataset && '.dataset 폴더가 없다(자료를 만든 곳에서만 검사한다)'}, () => {
  const catalog = json(root + 'metadata/catalog.json');
  const notes = json(root + 'metadata/citations.json').notes;
  assert.equal(catalog.edition, meta.edition);
  assert.equal(catalog.pageCount, meta.pages);
  assert.equal(catalog.bodyStartPage, meta.bodyStartPage);
  for (let page = 1; page <= meta.pages; page++) {
    assert.ok(existsSync(at(root + 'pages/' + page + '.webp')), page + '쪽 그림');
    const text = json(root + 'metadata/pages/' + page + '.json');
    assert.equal(text.page, page);
    assert.equal((separators[page] || '').length, text.lines.length, page + '쪽 복사 구분자');
    for (const line of text.lines) assert.ok(inside(line) && typeof line.text === 'string' && line.text.length, page + '쪽 글자 조각');
  }
  const search = json(root + 'metadata/search.json');
  assert.deepEqual(search.map(r => r.page), Array.from({length: meta.pages}, (_, i) => i + 1));
  assert.ok(catalog.toc.length > 20);
  for (const row of catalog.toc) assert.ok(row.page >= 1 && row.page <= meta.pages && row.title && row.level >= 1);

  const sources = new Map(catalog.sources.map(s => [s.id, s]));
  assert.equal(sources.size, catalog.sources.length);
  assert.deepEqual([...sources.keys()].sort(), references.map(r => r.sid).sort());
  const byNumber = new Map(notes.map(n => [n.number, n]));
  assert.deepEqual(notes.map(n => n.number), notes.map((_, i) => i + 1));
  const seen = new Set();
  for (const list of Object.values(spans)) for (const span of list) {
    const note = byNumber.get(span.number);
    assert.ok(note, '인용 ' + span.number);
    assert.ok(note.sources.some(s => s.id === span.sourceId));
    assert.ok(span.noteEnd > span.noteStart && span.noteEnd <= note.text.length, '인용 ' + span.number + ' 문장 안 위치');
    seen.add(span.number);
  }
  assert.equal(seen.size, notes.length, '쪽 위에 위치가 없는 인용이 없다');
  for (const note of notes) {
    assert.ok(note.page >= catalog.bodyStartPage && note.page <= meta.pages && note.text && note.cite && note.sources.length);
    assert.ok(note.text.replace(/\s/g, '').includes(note.cite.replace(/\s/g, '')), '인용 ' + note.number + '의 문장에 인용 표기가 들어 있다');
  }

  const manifests = new Set(readdirSync(at(root + 'references/manifests/')).map(name => name.replace(/\.json$/, '')));
  const rendered = existsSync(at(root + 'references/pages/'));
  for (const source of catalog.sources) {
    assert.equal(Boolean(source.pageCount), manifests.has(source.id), source.id + ' 원전 연결');
    if (!source.pageCount) continue;
    const manifest = json(root + 'references/manifests/' + source.id + '.json');
    assert.equal(manifest.sourceId, source.id);
    assert.ok(!('asset' in manifest) && !('sha256' in manifest), '원본 파일을 가리키는 값은 올리지 않는다');
    assert.ok(manifest.pages.length && manifest.pages.every(p => p.page >= 1 && p.page <= manifest.pageCount && p.width > 0 && p.height > 0));
    assert.ok(manifest.pages.some(p => p.page === (source.startPage || 1)), source.id + ' 첫 화면 쪽');
    if (rendered) for (const p of manifest.pages) assert.ok(existsSync(at(root + 'references/pages/' + source.id + '/' + p.page + '.webp')), source.id + ' ' + p.page + '쪽 그림');
  }
});

test('인용면: 인용마다 정해 둔 근거 쪽이 원전 쪽 그림 안에 있다', {skip: !dataset && '.dataset 폴더가 없다(자료를 만든 곳에서만 검사한다)'}, () => {
  const printed = json('src/data/printed-page-data.json');
  const catalog = json(root + 'metadata/catalog.json');
  const notes = json(root + 'metadata/citations.json').notes;
  const pagesOf = new Map();
  for (const source of catalog.sources) if (source.pageCount) pagesOf.set(source.id, new Set(json(root + 'references/manifests/' + source.id + '.json').pages.map(p => p.page)));
  // 인쇄 쪽 표는 실제로 있는 쪽에만 붙는다.
  for (const [id, ranges] of Object.entries(printed.ranges)) for (const [a, b, first] of ranges) {
    assert.ok(pagesOf.get(id)?.has(a) && pagesOf.get(id).has(b) && a <= b && first >= 1, id + ' 인쇄 쪽 구간');
  }
  for (const [id, labels] of Object.entries(printed.labels)) {
    for (const [page, label] of Object.entries(labels)) assert.ok(pagesOf.get(id)?.has(Number(page)) && String(label).length, id + ' ' + page + '쪽 표시');
    assert.equal(new Set(Object.values(labels)).size, Object.values(labels).length, id + ' 인쇄 쪽 표시가 겹치지 않는다');
  }
  let pairs = 0, decided = 0;
  const without = [];
  for (const note of notes) for (const source of note.sources) {
    if (!source.image) continue;
    pairs++;
    const groups = printed.citations[source.id]?.[String(note.number)];
    if (!source.previewPages) {
      assert.ok(!groups && !('page' in source), '인용 ' + note.number + ': 인용면이 없으면 쪽을 적지 않는다');
      without.push(note.number + '/' + source.id);
      continue;
    }
    decided++;
    assert.ok(groups?.length, '인용 ' + note.number + ' ' + source.id + ' 인용면 구간');
    assert.equal(source.page, source.previewPages[0]);
    for (const [a, b] of groups) for (let p = a; p <= b; p++) assert.ok(pagesOf.get(source.id).has(p), '인용 ' + note.number + ' ' + source.id + ' ' + p + '쪽 그림');
    assert.deepEqual(groups.flatMap(([a, b]) => Array.from({length: b - a + 1}, (_, i) => a + i)).sort((x, y) => x - y), [...source.previewPages].sort((x, y) => x - y));
    const first = Object.values(spans).flat().filter(s => s.number === note.number && s.sourceId === source.id);
    assert.ok(first.length && first.every(s => s.sourcePage === source.page), '인용 ' + note.number + ' 누르면 열리는 쪽');
  }
  // 원전 그림이 있는 인용은 거의 모두 인용면이 있어야 한다. 빠진 것은 보고서(reports/dataset-*.json)에 이름이 남는다.
  assert.ok(decided / pairs >= 0.98, '인용면이 정해진 인용 ' + decided + '/' + pairs + ' · 없는 것 ' + without.join(', '));
});
