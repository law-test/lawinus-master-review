#!/usr/bin/env python3
"""법령 조문 확인면을 만든다.

scripts/law-pages.json 에 적어 둔 조문(공식 법령정보 누리집에서 확인한 글자 그대로)을
A4 한 면짜리 PDF로 옮긴다. 공식 화면을 흉내 내지 않고, 옮겨 적은 면임을 면 위에 밝힌다.
쓰기: python3 scripts/make_law_pages.py --out <폴더>
"""
import argparse, html, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument('--out', required=True)
ap.add_argument('--html2pdf', default=str(HERE / 'law2pdf.mjs'))
args = ap.parse_args()
OUT = Path(args.out); OUT.mkdir(parents=True, exist_ok=True)
FONT = {'ko': '"Noto Serif CJK KR"', 'ja': '"Noto Serif CJK JP"', 'zh-Hant': '"Noto Serif CJK TC"', 'en': '"Noto Serif", "DejaVu Serif", serif'}
CSS = '''
@page { size: A4; margin: 22mm 20mm 20mm 20mm; }
* { box-sizing: border-box; }
body { margin: 0; color: #111; font-family: "Noto Sans CJK KR", sans-serif; font-size: 10.5pt; line-height: 1.75; }
.tag { font-size: 8.5pt; letter-spacing: .08em; color: #444; border: 1px solid #777; display: inline-block; padding: 1px 8px; }
h1 { font-size: 15pt; line-height: 1.45; margin: 10px 0 4px; font-weight: 700; }
.meta { font-size: 9pt; color: #333; line-height: 1.6; margin: 0; }
.meta b { font-weight: 600; }
hr { border: 0; border-top: 1px solid #111; margin: 12px 0 14px; }
h2 { font-size: 11.5pt; margin: 16px 0 6px; font-weight: 700; }
.law p { margin: 0 0 6px; text-align: left; word-break: keep-all; overflow-wrap: anywhere; }
.law p.sub { padding-left: 1.4em; }
.law p.sub2 { padding-left: 2.8em; }
.law:lang(ja) p, .law:lang(zh-Hant) p, .law:lang(en) p { word-break: normal; }
.note { margin-top: 18px; padding-top: 8px; border-top: 1px solid #999; font-size: 8.5pt; color: #444; line-height: 1.6; }
'''
def cls(line, lang):
    s = line.lstrip()
    if lang == 'ko':
        if s[:2] in ('가.', '나.', '다.', '라.', '마.', '바.'): return 'sub2'
        if len(s) > 1 and s[0].isdigit() and s[1] == '.': return 'sub'
    return ''
made = []
for law in json.loads((HERE / 'law-pages.json').read_text(encoding='utf-8')):
    lang = law['lang']
    body = []
    for a in law['articles']:
        body.append(f'<h2>{html.escape(a["heading"])}</h2>')
        for line in a['lines']:
            c = cls(line, lang)
            body.append(f'<p class="{c}">{html.escape(line)}</p>' if c else f'<p>{html.escape(line)}</p>')
    omitted = f' {html.escape(law["omitted"])}' if law.get('omitted') else ''
    doc = f'''<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>{html.escape(law["name"])}</title><style>{CSS}
.law {{ font-family: {FONT[lang]}, "Noto Serif CJK KR", serif; font-size: 11pt; }}
h1 {{ font-family: {FONT[lang]}, "Noto Serif CJK KR", serif; }}</style>
<body><span class="tag">법령 조문 옮김</span>
<h1 lang="{lang}">{html.escape(law["name"])}</h1>
<p class="meta"><b>판본</b> <span lang="{lang}">{html.escape(law["version"])}</span></p>
<p class="meta"><b>논문이 인용한 곳</b> {html.escape(law["cited"])}</p>
<p class="meta"><b>확인한 곳</b> <span lang="{lang}">{html.escape(law["source"])}</span> · {html.escape(law["url"])}</p>
<p class="meta"><b>확인한 날</b> {html.escape(law["checked"])}</p>
<hr>
<div class="law" lang="{lang}">{''.join(body)}</div>
<p class="note">이 면은 위 공식 법령정보 누리집에 실린 조문의 글자를 그대로 옮겨 적은 확인용 면이며, 공식 화면을 찍은 그림이 아닙니다.{omitted} 공식 화면은 위 주소에서 볼 수 있습니다.</p>
</body></html>'''
    h = OUT / f'{law["key"]}.html'; h.write_text(doc, encoding='utf-8')
    pdf = OUT / f'{law["key"]}.pdf'
    subprocess.run(['node', args.html2pdf, str(h), str(pdf)], check=True)
    made.append(str(pdf))
print('\n'.join(made))
