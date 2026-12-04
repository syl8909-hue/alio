# 공기업 사회공헌 5개년 비교 (ALIO)

ALIO(공공기관 경영정보 공개시스템)의 **「24. 사회공헌 활동」** 정기공시에서
**공기업군(시장형 14 + 준시장형 16 = 30개사)** 의 **2021~2025년** 기부금액과
봉사활동 실적을 수집해 비교하는 정적 웹앱입니다. 기부내역 엑셀 150건의 개별 기부처 행을
모아 **기부처 통합 통계**(5년 누적·연도별 금액, 건수, 참여 공기업 수, 분야별 비중)도 함께 제공합니다.
빌드 도구 없이 GitHub Pages에 바로 올릴 수 있습니다.

- 공시 기준: 2026년 2분기 정기공시 (기준일 2025-12-31) — 2021·2022년 수치는 같은 공시 본문의 소급 표기값
- 데이터 출처: <https://www.alio.go.kr> — 항목별 공시 `reportFormRootNo=21502`
- 웹앱: <https://syl8909-hue.github.io/alio/>

## 통계 기간 선택

**기관별 현황**과 **주요 기부처 통계** 두 탭 모두에서 같은 7개 기간을 고를 수 있습니다.

| 기간 | 값 | 적용 |
|---|---|---|
| 2021~2025 (5년) | `2021-2025` | 요약 카드·추이·표/카드·상세 시트·CSV |
| 2023~2025 (3년) | `2023-2025` | 〃 |
| 2025·2024·2023·2022·2021년 | `2025` … `2021` | 〃 |

- 요약 카드(기간 합계, 공시 수집 n/30×연수, 엑셀 파싱), 연도별 추이 그래프, 분야별 비중 막대,
  순위 표·모바일 카드, 기관/기부처 상세 시트가 모두 선택 기간으로 다시 계산됩니다.
- CSV 버튼은 **클릭 시점의 선택 기간**으로 파일을 만들어 내려받습니다(예: `alio_social_public_corp_2024.csv`).
- 두 탭의 기간 선택은 서로 동기화됩니다.

## 구성

```
alio-social-tracker/
├── index.html                     # 화면 (탭: 기관별 현황 / 주요 기부처 통계)
├── styles.css                     # 모바일 우선, 라이트/다크 자동
├── app.js                         # 데이터 로딩·기간 필터·정렬·상세 시트·CSV (외부 라이브러리 없음)
├── .nojekyll                      # GitHub Pages에서 data/ 폴더 그대로 서빙
├── data/
│   ├── social_data.json           # 앱이 읽는 구조화 데이터 (기부처 통합 통계 포함, 약 2.8MB)
│   ├── alio_social_public_corp_5yr.csv  # 기관×연도 150행 CSV (UTF-8 BOM)
│   └── alio_recipients_5yr.csv    # 기부처 통합 통계 7,559행 CSV (UTF-8 BOM)
├── scripts/collect_alio.py        # 수집·파싱·기부처 집계 (로그인 불필요)
├── scripts/github-actions-collect.yml  # GitHub Actions 워크플로 정의(수동 배치용)
├── requirements.txt
├── tests/test_app.py              # app.js 렌더 검증 (quickjs + DOM 스텁)
├── tests/test_data.py             # 데이터·CSV·HTML/CSS·ES2017 검증
└── .cache/details/                # 재실행용 상세행 캐시 (git 제외)
```

## 수집 방식 (로그인 없이 동작)

| 단계 | 엔드포인트 | 얻는 것 |
|---|---|---|
| 1 | `POST /item/itemOrganListJung.json` | 355개 기관의 `apbaId`, 기관명, 기관유형, 주무부처, 최신 `disclosureNo`, 첨부파일 목록 |
| 2 | `GET /item/itemReportTerm.do?apbaId=..&reportFormRootNo=21502&disclosureNo=..` → `/upload/disclosure/.../doc.html` | 공시 본문의 요약표: **2021~2025년** 연도별 **기부금액**, **봉사활동 횟수**, 기준일·제출일 |
| 3 | `GET /download/file.json?f={fileNo}&d={disclosureNo}` | 기부내역·봉사실적 원본(.xlsx/.xls/.pdf/.hwp/.hwpx/.zip) |

첨부 엑셀(기부내역)은 헤더 행을 찾아 `날짜·수령인·기부금액` 열을 인식하고,
`계/합계` 행과 라벨 없는 총액 행을 제외한 뒤 합계를 계산합니다. 한 파일에 레이아웃이 다른
시트(상세내역 + 사업실적 요약)가 있으면 공시 금액과 가장 잘 맞는 레이아웃만 쓰고,
같은 레이아웃의 지점별 시트는 합쳐 셉니다. 공시 본문 금액과 첨부 합계가 다르면
`matchOfficial: false` 와 `note`(차액)를 남깁니다.

### 2021·2022년 파싱 정합성

- 30개 기관 × 2개년(60건) 모두 공시 본문 금액과 교차검증했고, **55건은 오차 0.1% 이내로 일치**합니다.
- **한국석유공사 5개년(2021~2025)** 만 첨부파일에 `기능통화 환율 차액`이 별도 표기되어
  공시 금액과 1~2% 차이가 납니다(2021 −2,409,132원, 2022 −54,542,927원 등). 앱은 공시 금액을 기준으로
  표시하고 상세 시트에 차이를 표시합니다.
- 연도 없이 `1월18일`·`1월 29일`처럼 월·일만 적은 엑셀(그랜드코리아레저, 에스알)은 공시 연도를 붙여
  날짜를 복원했습니다. 150건 전부 기부 기간이 확보됩니다.

### 기부처 통합 통계

- 150개 기부내역 엑셀의 개별 기부처 행(**35,430건, 9,572억 원**)을 대표 기부처 기준으로 집계합니다.
- 표기 통일: 법인 표기 제거(`(재)`·`재단법인`·`사회복지법인` 등), 공백·전각 문자 정리,
  `사회복지공동모금회`/`사랑의 열매`/지회, `대한적십자사`/지사, `초록우산어린이재단`/`어린이재단`,
  `굿네이버스`·`월드비전`·`세이브더칠드런` 지역본부, `한국에너지공과대학(교)`, 행정기관 `도청/시청` 등.
  상세 시트에는 원본 표기가 그대로 남습니다.
- 기부 분야는 기부처 **이름의 키워드**로 6개 분야(사회복지·취약계층, 재해·구호·의료, 아동·청소년,
  교육·장학, 지역사회·문화·환경, 기타)에 자동 배정한 참고값입니다(수동 보정 없음).
- `social_data.json`은 정적 로딩 부담을 줄이기 위해 공백 없는 JSON으로 쓰며 약 **2.8MB**입니다.

## 실행

```bash
pip install -r requirements.txt
python3 scripts/collect_alio.py            # 30개사 × 5개년 (상세행 캐시 사용, 1~5분)
python3 scripts/collect_alio.py --limit 3  # 테스트
python3 scripts/collect_alio.py --no-parse # 첨부 다운로드/파싱 생략 (빠름)
python3 scripts/collect_alio.py --refresh  # 상세행 캐시 무시하고 다시 내려받기
```

결과는 `data/social_data.json`, `data/alio_social_public_corp_5yr.csv`,
`data/alio_recipients_5yr.csv` 에 저장됩니다.

## 주요 결과 (2026년 2분기 공시 기준)

| 연도 | 기부금액(원) | 봉사활동(회) | 엑셀 파싱 | 첨부파일 |
|---|---:|---:|---:|---:|
| 2021 | 179,964,439,715 | 18,027 | 30/30 | 60 |
| 2022 | 185,008,457,090 | 17,585 | 30/30 | 60 |
| 2023 | 188,726,532,189 | 17,535 | 30/30 | 60 |
| 2024 | 204,115,610,430 | 18,355 | 30/30 | 60 |
| 2025 | 199,448,468,482 | 20,736 | 30/30 | 60 |
| **합계** | **957,263,507,906** | **92,238** | **150/150** | **300** |

5년 Top 10 기부처 (누적, 원):

| # | 기부처 | 5년 합계 | 건수 | 공기업 |
|---:|---|---:|---:|---:|
| 1 | 홍익회 | 164,838,776,630 | 62 | 1 |
| 2 | 사회복지공동모금회(사랑의열매) | 99,640,328,892 | 5,195 | 30 |
| 3 | 한국에너지공과대학교 | 70,872,000,000 | 12 | 3 |
| 4 | 강원랜드사회공헌재단 | 48,300,000,000 | 4 | 1 |
| 5 | 초록우산어린이재단 | 23,427,664,904 | 2,015 | 28 |
| 6 | 밀알복지재단 | 17,843,363,660 | 110 | 18 |
| 7 | 인천하늘교육재단 | 15,500,000,000 | 6 | 1 |
| 8 | 한국에너지재단 | 15,014,178,185 | 24 | 11 |
| 9 | 충청남도 | 14,820,735,720 | 49 | 3 |
| 10 | 제주특별자치도 | 14,663,546,120 | 10 | 3 |

분야별 비중(이름 키워드 자동 분류): 기타 37.32%, 사회복지·취약계층 23.84%,
지역사회·문화·환경 16.29%, 교육·장학 12.78%, 아동·청소년 7.77%, 재해·구호·의료 2.00%.
상위 10개 기부처 집중도 50.66%.

## 데이터 구조 (`social_data.json`)

```jsonc
{
  "generated_at": "2026-12-04T13:xx:xx+09:00",
  "source": { "reportFormRootNo": "21502", "reportName": "24. 사회공헌 활동", ... },
  "disclosurePeriod": { "critYyyy": "2026", "critQuar": "2", "quartNa": "2분기" },
  "years": [2021, 2022, 2023, 2024, 2025],
  "summary": {
    "institutionCount": 30, "marketTypeCount": 14, "quasiMarketTypeCount": 16,
    "grandDonationTotal": 957263507906,
    "perYear": { "2025": { "donationTotalOfficial": 199448468482, "volunteerTotalOfficial": 20736, ... } }
  },
  "institutions": [
    {
      "apbaId": "C0305", "name": "한전KPS(주)",
      "type": "준시장형 공기업", "typeShort": "준시장형", "ministry": "기후에너지환경부",
      "disclosureNo": "2026070903211713",
      "alioPageUrl": "https://www.alio.go.kr/item/itemReportTerm.do?...",
      "years": {
        "2021": {
          "donationOfficial": 2846463211,   // 공시 본문 기부금액
          "volunteerOfficial": 2741,        // 공시 본문 봉사활동 횟수
          "donationFile": { "fileNo": "106", "name": "2021_알리오 공시(기부실적).xlsx", "type": "XLSX", "url": "..." },
          "volunteerFile": { "fileNo": "101", "name": "2021년 사회공헌(한마음운동) 주요활동.pdf", "type": "PDF", "url": "..." },
          "parsed": {
            "count": 1091, "recipient_count": 431,
            "first_date": "2021-01-04", "last_date": "2021-12-31",
            "top_recipients": [{ "name": "...", "amount": 1200000000 }],
            "matchOfficial": true, "note": null
          }
        }
      }
    }
  ]
}
```

CSV는 `기관 1개 × 연도 1개 = 1행` (30 × 5 = 150행 + 헤더)입니다.

### `recipientStats` (기부처 통합 통계)

```jsonc
"recipientStats": {
  "rowCount": 35430, "rowsWithRecipient": 35430,
  "attributedAmount": 957233370216, "coveragePct": 100.0,
  "recipientCount": 7559, "multiCorpRecipientCount": 1098, "multiRawRecipientCount": 738,
  "top10Amount": 484920594111, "top10Share": 50.66,
  "categories": [{ "key": "welfare", "label": "사회복지·취약계층", "amount": 228159809635, "share": 23.84, ... }],
  "merges": [{ "canonical": "사회복지공동모금회(사랑의열매)", "variants": [{ "name": "사회복지공동모금회", "amount": 10329004610, "count": 781 }] }],
  "recipients": [
    {
      "name": "홍익회", "cat": "etc",
      "years": [31628706380, 32146091840, 32467740160, 33417920250, 35178318000],
      "counts": [12, 13, 13, 12, 12],
      "amount": 164838776630, "count": 62, "corpCount": 1,
      "corps": [{ "corp": "한국철도공사", "years": [...], "counts": [...], "count": 62 }],
      "raws": [{ "name": "(재)홍익회", "amount": 68596238250, "count": 24 }]
    }
  ]
}
```

`data/alio_recipients_5yr.csv`는 기부처 1곳 = 1행으로, 연도별 금액·5년 합계·건수·
참여 공기업 수·공기업별 내역·원본 표기 목록을 담습니다(UTF-8 BOM, 엑셀 호환).

## GitHub에 올려서 앱으로 쓰기

이 폴더는 이미 `main` 브랜치로 커밋되어 있습니다.

```bash
cd alio-social-tracker
git push origin main
```

1. 저장소 **Settings → Pages** 에서 Source를 `Deploy from a branch` → Branch `main` / `/ (root)` 로 지정
2. **Settings → Actions → General** 에서 `Workflow permissions` 를 *Read and write* 로 변경 (자동 커밋용)
3. Actions 탭에서 **ALIO 공기업 사회공헌 수집** → *Run workflow* 로 즉시 갱신 (매월 1일 자동 실행)
4. `https://<사용자명>.github.io/<저장소명>/` 접속

## 검증

```bash
python3 tests/test_app.py    # app.js 렌더 (기관별 현황 + 기부처 통계 + 기간 전환 + 상세 시트 + CSV)
python3 tests/test_data.py   # ES2017 파싱, HTML id/CSS 클래스, JSON 구조, 2021·2022 정합성, CSV
```

`test_app.py`는 quickjs와 최소 DOM 스텁으로 `기관별 현황`(5개년 요약·추이·표·카드·필터·검색·기간 전환·상세 시트)과
`주요 기부처 통계`(기간별 요약 카드·분야 막대·연도/정렬/검색·더 보기·기부처 상세 시트)를 실행해
렌더 결과와 수치를 확인합니다. `test_data.py`는 ES2017 파서(esprima) 검사, HTML id와
app.js 참조 일치, CSS 클래스 존재, JSON 2~3MB·합계 정합성, 150건 공시/엑셀 교차검증,
두 CSV의 BOM·행수·합계를 검증합니다.
