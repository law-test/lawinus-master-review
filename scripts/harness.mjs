// 화면 확인 스크립트(look.mjs, overlay.mjs)가 같이 쓰는 준비 과정.
// 사이트 파일은 dist 폴더에서 내주되 주소는 https://master.lawinus.org 로 보이게 한다(열람 서버가 이 출처만 받는다).
// 열람 서버는 두 가지로 고를 수 있다.
//   BACKEND=live   실제 Supabase 함수(master-visit / master-page / master-notes)에 요청한다.
//   BACKEND=local  .dataset/<판본> 폴더의 파일로 흉내 낸다(네트워크 없이 확인할 때. 기본값).
import {createRequire} from 'node:module';
const {chromium} = createRequire(process.env.PW_MODULES || '/opt/npm-tools/node_modules/')('playwright');
import {readFile} from 'node:fs/promises';
import {randomBytes} from 'node:crypto';
import path from 'node:path';

export const site = 'https://master.lawinus.org';
export const api = 'https://cefaekvclooytgjkcqum.supabase.co/functions/v1/';
export const meta = JSON.parse(await readFile(new URL('../src/data/edition-meta.json', import.meta.url), 'utf8'));
const types = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.wasm': 'application/wasm', '.gz': 'application/gzip', '.txt': 'text/plain'};

export async function open({dist, width = 1440, height = 900}) {
  const backend = process.env.BACKEND || 'local';
  const dataset = process.env.DATASET || new URL('../.dataset/' + meta.edition + '/', import.meta.url).pathname;
  const proxy = backend === 'live' && (process.env.HTTPS_PROXY || process.env.https_proxy);
  const browser = await chromium.launch(proxy ? {proxy: {server: proxy}} : {});
  const context = await browser.newContext({viewport: {width: Number(width), height: Number(height)}, deviceScaleFactor: 1});
  const page = await context.newPage();
  const logs = [];
  const calls = {};
  const state = {current: 'arrival'};
  page.on('console', m => { if (['error', 'warning'].includes(m.type())) logs.push('[' + state.current + '] ' + m.type() + ': ' + m.text()); });
  page.on('pageerror', e => logs.push('[' + state.current + '] pageerror: ' + e.message));
  page.on('requestfailed', r => { if (!/ERR_ABORTED/.test(r.failure()?.errorText || '')) logs.push('[' + state.current + '] requestfailed: ' + r.url().slice(0, 120) + ' ' + (r.failure()?.errorText || '')); });
  page.on('response', r => {
    if (!r.url().startsWith(api)) return;
    const u = new URL(r.url());
    const kind = u.pathname.split('/').pop() + (u.searchParams.get('metadata') ? ':' + u.searchParams.get('metadata') : u.searchParams.has('source') ? ':source-image' : u.searchParams.has('page') ? ':page-image' : '') + ' ' + r.request().method() + ' ' + r.status();
    calls[kind] = (calls[kind] || 0) + 1;
  });

  // 사이트 파일
  await context.route(site + '/**', async route => {
    const url = new URL(route.request().url());
    let file = path.join(dist, decodeURIComponent(url.pathname));
    if (url.pathname.endsWith('/')) file = path.join(file, 'index.html');
    if (!path.resolve(file).startsWith(path.resolve(dist))) return route.fulfill({status: 403, body: ''});
    try { await route.fulfill({status: 200, headers: {'Content-Type': types[path.extname(file)] || 'application/octet-stream'}, body: await readFile(file)}); }
    catch { await route.fulfill({status: 404, body: 'not found'}); }
  });

  // 열람 서버 흉내(BACKEND=local)
  if (backend === 'local') {
    const cors = {'Access-Control-Allow-Origin': site, 'Access-Control-Allow-Methods': 'GET,POST,PUT,OPTIONS', 'Access-Control-Allow-Headers': 'authorization,content-type', 'Access-Control-Expose-Headers': 'Retry-After', 'Cache-Control': 'private, no-store'};
    const sessions = new Set();
    const notes = new Map();
    let search;
    const reply = (route, status, body, type = 'application/json') => route.fulfill({status, headers: {...cors, 'Content-Type': type}, body: typeof body === 'string' || Buffer.isBuffer(body) ? body : JSON.stringify(body)});
    await context.route(api + '**', async route => {
      const request = route.request();
      const url = new URL(request.url());
      const name = url.pathname.split('/').pop();
      if (request.method() === 'OPTIONS') return route.fulfill({status: 204, headers: cors});
      if (name === 'master-visit') {
        const token = randomBytes(32).toString('hex'); sessions.add(token);
        return reply(route, 200, {token, expiresAt: new Date(Date.now() + 12 * 3600 * 1000).toISOString()});
      }
      const token = (request.headers()['authorization'] || '').replace(/^Bearer /, '');
      if (!sessions.has(token)) return reply(route, 401, '열람 연결을 새로 시작해 주세요.', 'text/plain; charset=utf-8');
      const q = url.searchParams;
      if (q.get('edition') !== meta.edition) return reply(route, 404, '판본을 찾을 수 없습니다.', 'text/plain; charset=utf-8');
      if (name === 'master-notes') {
        if (request.method() === 'PUT') { const d = JSON.parse(request.postData()); notes.set(d.page, d.body); return reply(route, 200, {ok: true}); }
        return reply(route, 200, {notes: [...notes].filter(([, body]) => body.trim()).sort((a, b) => a[0] - b[0]).map(([page, body]) => ({page, body}))});
      }
      const m = q.get('metadata'), p = q.get('page'), src = q.get('source');
      let file, type = 'application/json';
      if (m === 'search') {
        search ??= JSON.parse(await readFile(path.join(dataset, 'metadata/search.json'), 'utf8'));
        const needle = (q.get('q') || '').replace(/\s+/g, '').toLocaleLowerCase();
        const results = [];
        for (const row of search) {
          const flat = row.text.replace(/\s+/g, '').toLocaleLowerCase();
          if (needle.length < 2 || !flat.includes(needle)) continue;
          results.push({page: row.page, text: row.text.slice(0, 90)});
          if (results.length === 25) break;
        }
        return reply(route, 200, {results});
      }
      if (m === 'catalog' || m === 'citations') file = 'metadata/' + m + '.json';
      else if (m === 'page') file = 'metadata/pages/' + Number(p) + '.json';
      else if (m === 'reference') file = 'references/manifests/' + src.replace(/[^A-Za-z0-9_-]/g, '') + '.json';
      else if (src) { file = 'references/pages/' + src.replace(/[^A-Za-z0-9_-]/g, '') + '/' + Number(p) + '.webp'; type = 'image/webp'; }
      else { file = 'pages/' + Number(p) + '.webp'; type = 'image/webp'; }
      try { return reply(route, 200, await readFile(path.join(dataset, file)), type); }
      catch { return reply(route, 404, '자료를 찾을 수 없습니다.', 'text/plain; charset=utf-8'); }
    });
  }
  return {browser, context, page, logs, calls, state, backend};
}
