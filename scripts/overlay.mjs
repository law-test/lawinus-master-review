// 글자층과 링크가 쪽 그림의 글자 위에 제대로 얹히는지 눈으로 보기 위한 겹쳐 찍기(Playwright 필요).
// 사용: [BACKEND=live|local] node scripts/overlay.mjs <dist> <그림 폴더> <인쇄 쪽…>
import {mkdir} from 'node:fs/promises';
import path from 'node:path';
import {open, site} from './harness.mjs';

const [dist, out, ...folios] = process.argv.slice(2);
await mkdir(out, {recursive: true});
const {browser, page} = await open({dist, width: 1500, height: 1250});
await page.goto(site + '/', {waitUntil: 'domcontentloaded'});
await page.waitForSelector('.paper-page img', {timeout: 45000});
await page.addStyleTag({content: '.page-text-run{color:rgba(230,0,0,.62)!important}.page-source-part{background:rgba(0,90,255,.16)!important}.page-link.section-link{background:rgba(0,160,60,.18)!important}'});
for (const folio of folios) {
  await page.locator('.folio-jump input').fill(folio);
  await page.locator('.folio-jump button').click();
  await page.waitForTimeout(2500);
  const sheet = await page.locator('.page-controls').getAttribute('data-current-sheet');
  await page.locator('.paper-page[data-page="' + sheet + '"]').screenshot({path: path.join(out, 'overlay-' + folio + '.png')});
}
await browser.close();
