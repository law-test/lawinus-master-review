// 인용을 눌렀을 때 원전이 인용면에서 열리는지 확인한다(Playwright 필요).
// 사용: [BACKEND=live|local] node scripts/cited.mjs <dist> [그림 폴더]
import {mkdir} from 'node:fs/promises';
import path from 'node:path';
import {open, site} from './harness.mjs';

const [dist, out = ''] = process.argv.slice(2);
if (out) await mkdir(out, {recursive: true});
const {browser, page, logs, state, backend} = await open({dist, width: 1440, height: 900});
const settle = ms => page.waitForTimeout(ms);
// [논문 면, 문헌 이름, 그 면에서 몇 번째 링크, 기대하는 쪽 표시]
const cases = [
  [17, 'r003', 0, '89'],        // 기영화(2005) 요약
  [21, 'r051', 0, '38'],        // Kolb(1984) 학습의 정의
  [33, 'r069', 1, '22'],        // Yin(2021) 여섯 단계 그림
  [12, 'r074', 0, '1'],         // 평생교육법 제2조
  [13, 'r042', 0, '165'],       // 「Carstensen등(1999)」 초록
  [21, 'r048', 1, '16'],        // (Jarvis, 2006) 불일치 — 문장이 바뀌어 다시 묶은 인용
  [19, 'r031', 0, '41'],        // 한수정 외(2023)
  [18, 'r032', 1, '195'],       // 한정란(2015) 시각·청각
  [45, 'r044', 0, null],        // Creswell·Poth(2021) 인용면 미확보
  [17, 'r077', 0, '1'],         // 대만 노인복리법 1980
];
const results = [];
await page.goto(site + '/', {waitUntil: 'domcontentloaded'});
await page.waitForSelector('.paper-page img', {timeout: 45000});
await settle(2000);
for (const [sheet, sid, nth, expect] of cases) {
  state.current = sheet + '/' + sid;
  try {
    await page.evaluate(n => window.dispatchEvent(new CustomEvent('examiner:navigate', {detail: {page: n}})), sheet).catch(() => {});
    const target = page.locator(`.paper-page[data-page="${sheet}"]`);
    await target.evaluate(e => e.scrollIntoView({block: 'start'}));
    await settle(900);
    const link = target.locator(`.source-link[data-source-id="${sid}"]`).nth(nth);
    await link.waitFor({state: 'attached', timeout: 20000});
    await link.evaluate(e => e.scrollIntoView({block: 'center'}));
    await settle(500);
    const box = await link.boundingBox();
    await page.mouse.click(box.x + Math.min(12, box.width / 2), box.y + box.height / 2);
    await page.waitForSelector('.reference-page .source-image img', {timeout: 45000});
    await settle(1800);
    const controls = page.locator('.reference-page-controls');
    const input = controls.locator('input').first();
    const value = await input.count() ? await input.inputValue() : '';
    const label = await input.count() ? await input.getAttribute('aria-label') : '';
    const text = (await controls.innerText()).replace(/\s+/g, ' ');
    const groups = await controls.locator('.reference-citation-pages button').allInnerTexts();
    const h2 = (await page.locator('.source-dialog h2').innerText()).slice(0, 40);
    const shown = await page.evaluate(() => {
      const root = document.querySelector('.source-dialog'); const box = root.getBoundingClientRect();
      const figs = [...document.querySelectorAll('.reference-page')];
      const top = figs.map(f => [f.dataset.referencePage, f.getBoundingClientRect()]).filter(([, r]) => r.bottom > box.top + 140 && r.top < box.bottom).map(([p]) => p);
      const img = figs.map(f => f.querySelector('img')).find(i => i && i.naturalWidth);
      return {visible: top.slice(0, 3), natural: img ? [img.naturalWidth, img.naturalHeight] : null};
    });
    const ok = expect === null ? /첫 화면으로/.test(text) : value === expect && /인용면 복귀/.test(text);
    results.push({sheet, sid, h2, label, value, expect, groups, back: /인용면 복귀/.test(text) ? '인용면 복귀' : /첫 화면으로/.test(text) ? '첫 화면으로' : '?', visible: shown.visible, natural: shown.natural, ok});
    if (out) await page.screenshot({path: path.join(out, `cited-${sheet}-${sid}.png`)});
  } catch (e) { results.push({sheet, sid, ok: false, error: String(e).slice(0, 200)}); }
}
console.log(JSON.stringify({backend, results, logs: logs.slice(0, 12)}, null, 1));
await browser.close();
process.exit(results.every(r => r.ok) ? 0 : 1);
