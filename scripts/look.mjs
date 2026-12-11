// 빌드한 사이트를 헤드리스 크롬으로 열어 주요 조작을 해 보고 화면을 찍는다(Playwright 필요).
// 사용: [BACKEND=live|local] node scripts/look.mjs <dist> <그림 폴더> [폭] [높이]
import {mkdir} from 'node:fs/promises';
import path from 'node:path';
import {open, site} from './harness.mjs';

const [dist, out, w = '1440', h = '900'] = process.argv.slice(2);
await mkdir(out, {recursive: true});
const {browser, page, logs, calls, state, backend} = await open({dist, width: w, height: h});
const shot = async name => { await page.screenshot({path: path.join(out, name + '.png')}); };
const steps = [];
const step = async (name, fn) => { state.current = name; try { const v = await fn(); steps.push({name, ok: true, value: v}); } catch (e) { steps.push({name, ok: false, error: String(e).slice(0, 300)}); } };
const settle = ms => page.waitForTimeout(ms);

await page.goto(site + '/', {waitUntil: 'domcontentloaded'});
await page.waitForSelector('.paper-page img', {timeout: 45000}).catch(() => {});
await settle(2500);
await shot('01-arrival');
await step('header', async () => ({
  title: await page.title(),
  heading: await page.locator('.paper-heading').innerText(),
  nav: await page.locator('.examiner-header nav').innerText(),
  controls: await page.locator('.page-controls').innerText(),
  toolbar: await page.locator('.reference-toolbar').innerText(),
  folio: await page.locator('.folio-jump input').inputValue(),
  textRuns: await page.locator('.paper-page[data-page="12"] .page-text-run').count(),
  links: await page.locator('.paper-page[data-page="12"] .source-link').count(),
  noteButtons: (await page.locator('.note-list button').allInnerTexts()).slice(0, 6),
  options: (await page.locator('.reference-toolbar select option').allInnerTexts()).map(t => t.slice(0, 40)).slice(0, 4),
}));
await step('first-source', async () => {
  await page.waitForSelector('.reference-page .source-image img', {timeout: 45000});
  await settle(1200);
  await shot('02-first-source');
  const img = page.locator('.reference-page .source-image img').first();
  return {h2: (await page.locator('.source-dialog h2').innerText()).slice(0, 90), pages: await page.locator('.reference-page').count(),
    controls: (await page.locator('.reference-page-controls').innerText()).replace(/\s+/g, ' ').slice(0, 80), natural: await img.evaluate(e => [e.naturalWidth, e.naturalHeight])};
});
await step('click-citation', async () => {
  // 인쇄 6쪽(17면)의 「(기영화, 2005; 김예슬, 2018)」에서 기영화(2005)를 누른다.
  await page.locator('.folio-jump input').fill('6');
  await page.locator('.folio-jump button').click();
  await settle(1500);
  const link = page.locator('.paper-page[data-page="17"] .source-link[data-source-id="r003"]').first();
  await link.evaluate(e => e.scrollIntoView({block: 'center'}));     // 아래쪽 높이 조절 띠에 가리지 않게 가운데로
  await settle(600);
  const box = await link.boundingBox();
  await page.mouse.click(box.x + Math.min(20, box.width / 2), box.y + box.height / 2);
  await page.waitForFunction(() => document.querySelector('.source-dialog h2')?.textContent?.startsWith('기영화'), null, {timeout: 20000});
  await page.waitForSelector('.reference-page .source-image img', {timeout: 45000});
  await settle(1200);
  await shot('03-citation-clicked');
  return {h2: (await page.locator('.source-dialog h2').innerText()).slice(0, 60), note: (await page.locator('.source-dialog details').innerText()).replace(/\s+/g, ' ').slice(0, 110)};
});
await step('source-paging', async () => {
  const input = page.locator('.reference-page-controls input').first();
  const before = await input.inputValue();
  await page.getByRole('button', {name: '다음 쪽'}).click();
  await settle(1500);
  const after = await input.inputValue();
  return {before, after, pages: await page.locator('.reference-page').count()};
});
await step('added-source', async () => {
  // 10/24 뒤에 넣은 원전: 인쇄 20쪽 근처의 연보라(2023)
  await page.getByRole('button', {name: '자료 목록'}).click();
  await settle(400);
  const row = page.locator('.source-library > button', {hasText: '연보라(2023)'}).first();
  await row.scrollIntoViewIfNeeded();
  await row.click();
  await page.waitForFunction(() => document.querySelector('.source-dialog h2')?.textContent?.startsWith('연보라'), null, {timeout: 20000});
  await page.waitForSelector('.reference-page .source-image img', {timeout: 45000});
  await settle(1200);
  await shot('04-added-source');
  return {h2: (await page.locator('.source-dialog h2').innerText()).slice(0, 60), controls: (await page.locator('.reference-page-controls').innerText()).replace(/\s+/g, ' ').slice(0, 60)};
});
await step('toc-search', async () => {
  await page.getByRole('button', {name: '목차·검색'}).click();
  await settle(500);
  await shot('05-toc');
  const count = await page.locator('.toc-pane button').count();
  await page.locator('.toc-pane input').fill('가능한 자기');
  await page.waitForFunction(() => document.querySelectorAll('.toc-pane section button').length > 3, null, {timeout: 20000});
  await settle(500);
  await shot('06-search');
  const hits = await page.locator('.toc-pane section').first().locator('button').count();
  const first = (await page.locator('.toc-pane section').first().locator('button').first().innerText()).replace(/\s+/g, ' ').slice(0, 80);
  await page.locator('.toc-pane input').fill('');
  await page.locator('.toc-pane button', {hasText: 'Ⅲ. 연구 방법'}).first().click();
  await settle(1500);
  return {entries: count, bodyHits: hits, first, folio: await page.locator('.folio-jump input').inputValue()};
});
await step('toc-page-links', async () => {
  await page.locator('.folio-jump input').fill('v');
  await page.locator('.folio-jump button').click();
  await settle(1500);
  await shot('07-toc-page');
  const links = await page.locator('.paper-page[data-page="8"] .section-link').count();
  await page.locator('.paper-page[data-page="8"] .section-link').nth(6).click({force: true});
  await settle(1500);
  const after = await page.locator('.folio-jump input').inputValue();
  return {sectionLinks: links, afterClick: after, back: await page.locator('.section-back').isVisible()};
});
await step('bibliography', async () => {
  await page.locator('.folio-jump input').fill('120');
  await page.locator('.folio-jump button').click();
  await settle(1800);
  const entry = page.locator('.paper-page[data-page="131"] .source-link').nth(4);
  const box = await entry.boundingBox();
  await page.mouse.click(box.x + 30, box.y + 4);
  await settle(2000);
  await shot('08-bibliography');
  return {h2: (await page.locator('.source-dialog h2').innerText()).slice(0, 60), entries: await page.locator('.paper-page[data-page="131"] .source-link').count()};
});
await step('source-list', async () => {
  await page.getByRole('button', {name: '자료 목록'}).click();
  await settle(400);
  await shot('09-source-list');
  const n = await page.locator('.source-library > button').count();
  await page.getByRole('button', {name: '본문 따라가기'}).click();
  return {sources: n};
});
await step('overview', async () => {
  await page.getByRole('button', {name: '전체보기'}).click();
  await settle(600);
  await shot('10-overview');
  const grid = await page.locator('.prt-grid button').count();
  await page.keyboard.press('Escape');
  return {grid};
});
await step('notes-saved-on-server', async () => {
  const text = '시험 메모 ' + Date.now();
  await page.locator('[data-tool="notes"]').click();
  await page.waitForFunction(() => !document.querySelector('#prt-memo')?.disabled, null, {timeout: 20000});
  await page.locator('#prt-memo').fill(text);
  await page.waitForFunction(() => document.querySelector('.prt-box [data-status]')?.textContent?.includes('저장됨'), null, {timeout: 20000});
  const status = await page.locator('.prt-box [data-status]').innerText();
  await shot('11-notes');
  // 새로 열어도(새 열람 연결) 같은 브라우저의 메모가 서버에서 돌아오는지 본다.
  await page.reload({waitUntil: 'domcontentloaded'});
  await page.waitForSelector('.paper-page img', {timeout: 45000});
  await page.locator('[data-tool="notes"]').click();
  await page.waitForFunction(() => !document.querySelector('#prt-memo')?.disabled, null, {timeout: 20000});
  await settle(800);
  const listed = await page.locator('.prt-saved button').count();
  const memoPage = listed ? await page.locator('.prt-saved button').first().innerText() : '';
  if (listed) await page.locator('.prt-saved button').first().click();
  await settle(700);
  const saved = (await page.locator('#prt-memo').inputValue()) === text;
  // 지운다(빈 글 저장).
  await page.locator('#prt-memo').fill('');
  await page.waitForFunction(() => document.querySelector('.prt-box [data-status]')?.textContent?.includes('저장됨'), null, {timeout: 20000}).catch(() => {});
  await settle(900);
  const left = await page.locator('.prt-saved button').count();
  await page.keyboard.press('Escape');
  return {status, persistedAfterReload: saved, listed, memoPage: memoPage.slice(0, 30), leftAfterClearing: left};
});
await step('menus', async () => {
  await page.locator('.prt-menu-toggle').click();
  await settle(500);
  await shot('12-menus-collapsed');
  await page.locator('.prt-menu-toggle').click();
  return true;
});
console.log(JSON.stringify({backend, viewport: w + 'x' + h, steps, calls, logs: logs.slice(0, 30)}, null, 1));
await browser.close();
