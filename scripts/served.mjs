// 열람 서버가 지금 내주는 쪽 그림·쪽 글자가 만든 자료(.dataset/<판본>)와 같은지 확인한다(Playwright 필요).
// 사용: [BACKEND=live|local] node scripts/served.mjs <dist> <면 번호,…> [검색어=기대하는 면|없음 …]
//   예: BACKEND=live node scripts/served.mjs dist 13,21,22 "Carstensen등=13" "Javis=없음"
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {open, site, api, meta} from './harness.mjs';

const [dist, sheetList = '', ...queries] = process.argv.slice(2);
const sheets = sheetList.split(',').filter(Boolean).map(Number);
const dataset = process.env.DATASET || new URL('../.dataset/' + meta.edition + '/', import.meta.url).pathname;
const sha = b => createHash('sha256').update(b).digest('hex');
const {browser, page, logs, state, backend} = await open({dist, width: 1440, height: 900});
const settle = ms => page.waitForTimeout(ms);
const got = {};
page.on('response', async r => {
  if (!r.url().startsWith(api + 'master-page') || r.status() !== 200) return;
  const u = new URL(r.url());
  if (u.searchParams.has('source')) return;
  const p = u.searchParams.get('page'); const m = u.searchParams.get('metadata');
  if (!p || (m && m !== 'page')) return;
  try { got[(m ? 'json:' : 'image:') + p] = sha(await r.body()); } catch {}
});
await page.goto(site + '/', {waitUntil: 'domcontentloaded'});
await page.waitForSelector('.paper-page img', {timeout: 45000});
await settle(1500);
const results = [];
for (const n of sheets) {
  state.current = 'sheet ' + n;
  await page.evaluate(k => window.dispatchEvent(new CustomEvent('examiner:navigate', {detail: {page: k}})), n).catch(() => {});
  const target = page.locator(`.paper-page[data-page="${n}"]`);
  await target.evaluate(e => e.scrollIntoView({block: 'start'})).catch(() => {});
  for (let i = 0; i < 40 && !(got['image:' + n] && got['json:' + n]); i++) await settle(500);
  const image = sha(await readFile(dataset + 'pages/' + n + '.webp'));
  const json = sha(await readFile(dataset + 'metadata/pages/' + n + '.json'));
  results.push({sheet: n, image: got['image:' + n] === image, text: got['json:' + n] === json, served: !!got['image:' + n]});
}
const searches = [];
if (queries.length) {
  await page.getByRole('button', {name: '목차·검색'}).click();
  await settle(500);
  for (const q of queries) {
    const [word, expect] = q.split('=');
    state.current = 'search ' + word;
    await page.locator('.toc-pane input').fill('');
    await settle(300);
    await page.locator('.toc-pane input').fill(word);
    await settle(2500);
    const hits = await page.locator('.toc-pane section').first().locator('button').evaluateAll(b => b.map(x => x.innerText.replace(/\s+/g, ' ').slice(0, 90))).catch(() => []);
    const body = (await page.locator('.toc-pane').innerText()).replace(/\s+/g, ' ');
    searches.push({word, expect, hits: hits.length, first: hits[0] || '', none: /없|0건/.test(body.slice(0, 400)) && !hits.length});
  }
}
await browser.close();
console.log(JSON.stringify({backend, results, searches, logs: logs.filter(l => !/ERR_FILE_NOT_FOUND/.test(l))}, null, 1));
