// 법령 조문 확인면 HTML을 A4 PDF로 바꾼다(바깥 요청·스크립트 없음). make_law_pages.py가 부른다(Playwright 필요).
import {createRequire} from 'node:module';
const {chromium} = createRequire(process.env.PW_MODULES || "/opt/npm-tools/node_modules/")('playwright');
const [input, output] = process.argv.slice(2);
const browser = await chromium.launch();
const context = await browser.newContext({javaScriptEnabled: false, offline: true});
const page = await context.newPage();
await page.route('**/*', route => route.request().url().startsWith('file://') ? route.continue() : route.abort());
await page.goto('file://' + input, {waitUntil: 'load'});
await page.pdf({path: output, format: 'A4', printBackground: true, preferCSSPageSize: true});
await browser.close();
