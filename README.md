# 신현하 석사학위논문 심사 열람

고려대학교 교육대학원 · 평생교육전공

노인학습자의 문화예술교육 참여경험에 관한 사례연구 — 시니어 발레단의 가능한 자기 인식을 중심으로

- 사이트: https://master.lawinus.org
- 소스: `main` 브랜치 · 배포: `gh-pages` 브랜치 최상위(GitHub Pages, Custom domain `master.lawinus.org`)
- 검색 제외(`noindex`, `robots.txt`)를 유지한다. 링크를 아는 사람이 열람하는 사이트다.

## 2026-12-12 전면 교체

박사학위논문 심사 열람 사이트(https://paper.lawinus.org, 저장소 `law-test/lawinus-paper-review`)의 2026-11-28 판(`e7cbeebb227a7e309e41a5b4e17285d4757d2515`)과 같은 열람 앱, 같은 방식의 열람 서버로 바꾸었다.

- 상단: 로고, 학위·저자·제목, 「전체보기」「포스트잇」「목차·검색」「참고문헌」, 인쇄 쪽 이동
- 왼쪽: 논문 쪽 그림을 이어 보기, 글자 선택·복사, 확대, 손 도구, 메뉴 접기
- 오른쪽: 참고문헌·원전 창(이 쪽의 인용자료 선택, 자료 목록, 원전 쪽 이동, 구절 인식, 도구 숨기기)
- 두 창의 너비·높이 조절, 「화면 높이에 맞춤」, 좁은 화면의 위아래 배치
- 논문 쪽 그림·쪽 글자·목차·인용·검색·원전 쪽 그림은 열람 서버가 한 쪽씩 내려 준다. 원본 파일(PDF·HWP)과 파일 링크는 주지 않는다.
- 포스트잇은 열람 서버에 브라우저별로 저장된다.

paper와 다른 곳은 다음뿐이다.

| 항목 | paper | master | 이유 |
|---|---|---|---|
| 심사 체크리스트·수정이력 추적 | 있음 | 없음 | 요청에 따라 제외 |
| 어학사전 | 법학어학사전 | 없음 | 법학 문헌용 사전이라 이 논문에 맞는 내용이 없다 |
| 조문·판례 창 | 있음 | 없음 | 이 논문은 각주 대신 본문 인용(저자·연도)을 쓰고 판례가 없다. 법령은 참고문헌 항목으로 열리고, 인용된 조문을 옮겨 적은 확인면과 원출처 링크를 보여 준다 |
| 인용의 단위 | 각주 | 본문 인용 | 인용 표기를 누르면 그 문헌이 열리고, 옆 창에 인용이 든 본문 문장을 보여 준다 |
| 본문 검색 | 띄어쓰기까지 견줌 | 띄어쓰기를 빼고 견줌 | 이 논문의 조판은 낱말 가운데에서 줄이 바뀐다 |
| 로고 | 고대법대 | 고려대학교 교육대학원 | |

옛 검토실(2026-10-24, 중간발표본 44쪽·메모·공동 수정·번역 보기)은 브랜치 `backup/before-paper-parity-20261212-main`, `backup/before-paper-parity-20261212-gh-pages`에 남아 있다. Supabase의 `master_review_private` 스키마(메모·수정 이력)와 공개 버킷 `master-review-documents`는 건드리지 않았다. 새 열람 앱은 그 둘을 쓰지 않는다.

## 열람 서버

Supabase 프로젝트 `cefaekvclooytgjkcqum`(paper·ysg 열람 서버와 같은 프로젝트)에 새 이름으로 두었다. paper(`examiner-*`)·ysg(`ysg-*`)의 것은 바꾸지 않았다.

| 종류 | 이름 | 하는 일 |
|---|---|---|
| 함수 | `master-visit` | 브라우저마다 열람 연결(12시간)을 만든다. 같은 주소에서 1분에 30번까지 |
| 함수 | `master-page` | 목차·인용·쪽 글자·검색 결과(JSON)와 논문 쪽·원전 쪽 그림(WebP)을 한 쪽씩 내려 준다. 연결마다 1분에 1200번, 주소마다 1분에 2400번까지 |
| 함수 | `master-notes` | 포스트잇을 읽고 쓴다(브라우저별·판본별·쪽별, 6000자까지) |
| 함수 | `master-reader-import` | 자료를 올릴 때만 여는 임시 문. 평소에는 닫혀 있다(410) |
| 저장소 | `master-reader-media` | 비공개. `image/webp`, `application/json`만 받는다 |
| 표 | `master_reader_private.editions` | 판본과 쪽수 |
| 표 | `master_reader_private.sessions`, `budgets`, `page_notes` | 열람 연결, 요청 수, 포스트잇 |
| DB 함수 | `public.master_reader_visit`, `master_reader_authorize`, `master_reader_notes` | 위 함수들이 `service_role`로만 부른다 |

세 함수는 출처가 `https://master.lawinus.org`인 요청만 받는다. 판본 이름(`master-20261210`)과 쪽수(148)는 함수 소스와 `editions` 표에 적혀 있으므로 판본을 바꾸면 둘 다 고친다. 함수와 마이그레이션의 소스는 이 저장소에 두지 않았다(paper 저장소와 같은 관례).

저장소 안의 배치:

```
master-20261210/pages/N.webp                      논문 N번째 면(가로 1320픽셀)
master-20261210/metadata/pages/N.json             그 면의 글자 조각과 위치
master-20261210/metadata/catalog.json             제목·저자·쪽수·목차·자료 목록
master-20261210/metadata/citations.json           본문 인용(쪽, 인용 표기, 인용이 든 문장, 가리키는 문헌)
master-20261210/metadata/search.json              본문 검색용 쪽별 글
master-20261210/references/manifests/rNNN.json    원전의 쪽 목록과 쪽 크기
master-20261210/references/pages/rNNN/P.webp      원전 P쪽(가로 1400픽셀)
```

## 이 저장소에 있는 것과 없는 것

논문 PDF·HWP, 원전 PDF, 그리고 서버에 올리는 자료(`.dataset/`)는 저장소에 넣지 않는다(`.gitignore`). 저장소에는 열람 앱과, 앱에 묶이는 위치 자료만 있다.

| 위치 | 내용 |
|---|---|
| `src/data/edition-meta.json` | 현재 판본(이름, 쪽수, 논문 PDF의 SHA-256, 표시 이름) |
| `src/data/thesis-folios.json` | 면 ↔ 인쇄 쪽(표지·제출지·인준지, 로마 숫자, 아라비아 숫자) |
| `src/data/section-link-data.json` | 목차·표 목차의 줄에서 본문 표제로 가는 링크 |
| `src/data/citation-source-spans.json` | 쪽 위에서 누를 수 있는 인용 표기의 위치 |
| `src/data/bibliography-spans.json` | 참고문헌 목록에서 누를 수 있는 항목의 위치 |
| `src/data/line-separators.json` | 글자 조각을 복사할 때의 이음(붙임·띄움·줄바꿈) |
| `src/data/printed-page-data.json` | 원전의 인쇄 쪽번호 표와 인용별 인용면(근거가 실린 쪽 구간) |
| `src/data/references.json` | 참고문헌 항목과 원전 연결 여부 |
| `reports/dataset-<판본>.json` | 생성 기록(목차와 본문 표제가 다른 곳, 원전이 없는 문헌, 본문에 인용되지 않은 문헌 등) |
| `reports/sources-<판본>.json` | 원전 쪽 그림을 만든 표(문헌, PDF 이름과 해시, 그린 쪽) |
| `scripts/legacy/` | 옛 검토실(10/24)의 참고문헌·원전 대응표 |
| `scripts/sources-added.json` | 그 뒤에 확보한 원전의 대응표(첫 저자·연도·제목, PDF 해시, 쪽 크기) |
| `scripts/sources-revised.json` | 다시 엮은 발췌본(쪽 순서 정리, 빠진 인용면 보충, 방향 바로잡기)과 법령 조문 확인면의 대응표. 옛 대응표보다 먼저 본다 |
| `scripts/source-pages.json` | 원전 파일별 인쇄 쪽번호 표(전문은 구간, 발췌본은 쪽마다) |
| `scripts/cited-pages.json` | 인용면 표: 원전 파일과 인용 문장의 지문(SHA-256 앞 16자)마다 근거가 실린 쪽 구간. 논문 문장은 싣지 않는다 |
| `scripts/citation-aliases.json` | 본문이 참고문헌의 첫 저자와 다른 이름으로 적은 인용의 대응. 지금은 비어 있다(12/10 검토용 PDF의 「Charles 등(1999)」은 최종심사본에서 「Carstensen등(1999)」으로 고쳐졌다) |
| `scripts/law-pages.json`, `scripts/make_law_pages.py` | 인용된 법령 조문(공식 법령정보 누리집에서 확인한 글자 그대로)과 그것을 확인면 PDF로 만드는 스크립트 |

쪽 그림과 글자층은 한글에서 출력한 논문 PDF에서 뽑은 것이며 원문 글자를 고치지 않았다.

### 판본을 바꿀 때

```
pip install pymupdf pillow
python3 -I scripts/build_dataset.py --pdf <논문.pdf> --edition master-YYYYMMDD --app . --label "<표시 이름>"
python3 -I scripts/render_sources.py --edition master-YYYYMMDD --app . --pdf-dir <원전 PDF 폴더>
npm ci && npm test
```

그다음 열람 서버를 새 판본에 맞춘다: `editions` 표에 판본과 쪽수를 더하고, 세 함수의 `edition`·`pageLimit`을 고쳐 다시 배포하고, `master-reader-import`를 잠깐 열어 `python3 -I scripts/upload_dataset.py --edition master-YYYYMMDD --app . --token-file <토큰 파일>`로 `.dataset/`을 올린 뒤 다시 닫는다. 마지막으로 `npm run build`의 `dist/`를 `gh-pages` 브랜치 최상위에 올린다. 판본 이름과 쪽수는 빌드할 때 `index.html`에 들어간다.

원전 PDF의 파일 이름은 `<대응표의 id>.pdf`다(`reports/sources-<판본>.json`의 `asset`). 옛 것은 공개 버킷 `master-review-documents/master-20261024-attached/assets/`에 그 이름으로 있다.

생성기가 하는 일: 면마다 글자 조각과 위치 추출 → 인쇄 쪽 판독 → 목차·표 목차의 줄을 본문 표제에 연결 → 참고문헌 항목 나누기 → 본문에서 「(저자, 연도)」「저자(연도)」「법 이름」 찾기 → 대응표로 문헌과 원전 잇기. 연도가 든 괄호 가운데 어느 문헌에도 맞지 않는 것, 본문에 한 번도 인용되지 않은 문헌, 인용면을 정하지 못한 인용은 `reports/`에 남긴다. 인용 찾기는 표기 대조다.

## 원전

참고문헌 78건 가운데 72건은 쪽 그림으로 볼 수 있다. 문헌 64건(옛 검토실의 45건 + 2026-12-12에 더한 19건)과 본문에 인용된 법령 8건(조문 확인면)이다. 본문에 인용된 것은 모두 들어 있다. 나머지 6건(본문에 인용되지 않은 문헌 5건과 국민연금법)은 서지와 원출처 링크(있을 때)만 보인다. 더한 것 가운데 웹 기사·웹 지표 3건은 발행처 화면이나 보존 화면을 인쇄한 PDF이고, 1건(Johnson 외 2020)은 보관해 둔 출판사 HTML 전문을 인쇄 화면으로 바꾼 것이다. 어떤 판인지는 원전 창의 제목 아래에 적혀 있다. 목록은 `reports/dataset-<판본>.json`의 `sources.withoutPdf`에 있다. 원전을 더 확보하면 `scripts/sources-added.json`에 항목을 더하고 위 절차를 다시 밟는다.

법령 8건은 공식 법령정보 누리집(국가법령정보센터, 미국 하원 법전, 일본 e-Gov 법령검색, 타이베이시 법규조회시스템의 중앙 역사법규)에서 2026-12-12에 확인한 조문의 글자를 옮겨 적은 확인면이다. 공식 화면을 찍은 그림이 아니며, 면 위에 판본·확인한 곳·확인한 날을 적었다.

원전 쪽번호는 인쇄 쪽번호를 확인해 둔 문헌(전문 39건과 발췌본·편저 수록 장)은 인쇄 쪽으로, 인쇄 쪽번호가 없는 자료(웹 화면 인쇄본, 저자 원고, 전자책 발췌, 법령 확인면 등)는 PDF 쪽으로 이동한다. 단행본 발췌본은 인쇄 쪽 순서로 다시 엮었다.

### 인용면

인용 표기를 누르면 원전이 그 인용의 근거가 실린 쪽(인용면)에서 열리고, 근거가 여러 곳이면 「인용면」 단추로 오갈 수 있다. 2026-12-12에 최종심사본의 인용–문헌 쌍 137개(인용 123곳)를 원전과 하나씩 견주어 정했다(`scripts/cited-pages.json`). 136쌍에 인용면이 있다. 1쌍(Creswell·Poth 2021 번역서의 사례 내·사례 간 분석, 인쇄 141–144쪽)은 그 쪽이 보유 발췌본에 없어 문헌의 첫 화면에서 열리고 「인용면」이라 부르지 않는다. 유기웅 외(2018)의 연구자 성찰 인용 1쌍은 보유 발췌본 안의 관련 쪽(인쇄 264쪽)을 인용면으로 두었고, 더 직접적인 근거 쪽(인쇄 41쪽)은 보유본에 없다.

인용면은 원전 파일과 인용 문장의 지문으로 묶는다. 판본이 바뀌어 문장이 달라지거나 원전 파일을 바꾸면 그 인용은 인용면 없이 열리며 `reports/dataset-<판본>.json`의 `citedPages.withoutCitedPage`에 남는다. 인용면은 근거가 실린 쪽을 가리킬 뿐이고, 인용 문장이 원전의 뜻과 맞는지에 대한 판정은 아니다.

## 개발·검증

Node.js 22.13 이상. `npm ci`, `npm run build`(타입 검사 + 번들), `npm test`(자료 정합성. `.dataset/`이 없으면 서버 자료 묶음은 건너뛴다).

`node scripts/look.mjs dist <그림 폴더> [폭] [높이]`는 빌드한 사이트를 헤드리스 크롬으로 열어 첫 화면, 인용 누르기, 원전 쪽 넘기기, 목차·검색, 인쇄 쪽 이동, 목차 링크, 참고문헌 항목, 자료 목록, 전체보기·포스트잇(서버 저장 확인)·메뉴 접기를 차례로 해 보고 화면을 찍는다(Playwright 필요). `BACKEND=live`면 실제 열람 서버에, 기본값 `BACKEND=local`이면 `.dataset/`의 파일로 흉내 낸 서버에 요청한다. `node scripts/overlay.mjs dist <그림 폴더> <인쇄 쪽…>`은 글자층과 링크가 쪽 그림 위에 맞게 놓였는지 겹쳐 찍는다. `node scripts/cited.mjs dist [그림 폴더]`는 인용을 눌렀을 때 원전이 인용면에서 열리는지 열 곳에서 확인한다. `node scripts/served.mjs dist <면 번호,…> [검색어=기대 …]`는 열람 서버가 지금 내주는 쪽 그림·쪽 글자가 `.dataset/`의 것과 같은지(판을 올린 뒤 바뀐 면이 실제로 바뀌었는지) 해시로 견주고, 검색어가 기대한 대로 찾아지는지 본다.

`public/ocr/`(구절 인식: Tesseract.js와 한국어·영어 모델, Apache-2.0)는 사이트가 직접 제공한다. 실행 중에 부르는 바깥 주소는 열람 서버 하나다.

## 교육대학원 로고 출처

고려대학교 교육대학원 공식 홈페이지 머리글의 로고 원본을 변경 없이 쓴다(2026-10-23 확인).

- 공식 홈페이지: https://edugrad.korea.ac.kr/edugrad/index.do
- 원본 SVG: https://edugrad.korea.ac.kr/_res/edugrad/etc/logo_edugrad.svg
- 저장 위치: `public/brand/korea-education-graduate-logo.svg` (287.277 × 71.212)
- SHA-256: `0dbc2e3c3af92cf2250726027d36fe7b671bd46489166c0ca2ee99aca3e0a908`
