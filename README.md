# 공기업 사회공헌 3개년 비교 (ALIO)

ALIO(공공기관 경영정보 공개시스템)의 **「24. 사회공헌 활동」** 정기공시에서
**공기업군(시장형 14 + 준시장형 16 = 30개사)** 의 **2023·2024·2025년** 기부금액과
봉사활동 실적을 수집해 비교하는 정적 웹앱입니다. 기부내역 엑셀 90건의 개별 기부처 행을
모아 **기부처 통합 통계**(3년 누적·연도별 금액, 건수, 참여 공기업 수, 분야별 비중)도 함께 제공합니다.
빌드 도구 없이 GitHub Pages에 바로 올릴 수 있습니다.

- 공시 기준: 2026년 2분기 정기공시 (기준일 2025-12-31)
- 데이터 출처: <https://www.alio.go.kr> — 항목별 공시 `reportFormRootNo=21502`

## 구성

```
alio-social-tracker/
├── index.html                     # 화면 (탭: 기관별 현황 / 주요 기부처 통계)
├── styles.css                     # 모바일 우선, 라이트/다크 자동
├── app.js                         # 데이터 로딩·필터·정렬·상세 시트 (외부 라이브러리 없음)
├── .nojekyll                      # GitHub Pages에서 data/ 폴더 그대로 서빙
├── data/
│   ├── social_data.json           # 앱이 읽는 구조화 데이터 (기부처 통합 통계 포함)
│   ├── alio_social_public_corp_3yr.csv  # 기관×연도 90행 CSV (UTF-8 BOM)
│   └── alio_recipients_3yr.csv    # 기부처 통합 통계 5,004행 CSV (UTF-8 BOM)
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
| 2 | `GET /item/itemReportTerm.do?apbaId=..&reportFormRootNo=21502&disclosureNo=..` → `/upload/disclosure/.../doc.html` | 공시 본문의 요약표: 연도별 **기부금액**, **봉사활동 횟수**, 기준일·제출일 |
| 3 | `GET /download/file.json?f={fileNo}&d={disclosureNo}` | 기부내역·봉사실적 원본(.xlsx/.xls/.pdf/.hwp/.hwpx/.zip) |

첨부 엑셀(기부내역)은 헤더 행을 찾아 `날짜·수령인·기부금액` 열을 인식하고,
`계/합계` 행과 라벨 없는 총액 행을 제외한 뒤 합계를 계산합니다. 한 파일에 레이아웃이 다른
시트(상세내역 + 사업실적 요약)가 있으면 공시 금액과 가장 잘 맞는 레이아웃만 쓰고,
같은 레이아웃의 지점별 시트는 합쳐 셉니다. 공시 본문 금액과 첨부 합계가 다르면
`matchOfficial: false` 와 `note`(차액)를 남깁니다 — 예: 한국석유공사는 첨부파일에
`기능통화 환율 차액`이 별도 표기되어 공시 금액과 1~2% 차이가 있습니다.

### 기부처 통합 통계

- 90개 기부내역 엑셀의 개별 기부처 행(20,204건, 5,923억 원)을 대표 기부처 기준으로 집계합니다.
- 표기 통일: 법인 표기 제거(`(재)`·`재단법인`·`사회복지법인` 등), 공백·전각 문자 정리,
  `사회복지공동모금회`/`사랑의 열매`/지회, `대한적십자사`/지사, `초록우산어린이재단`/`어린이재단`,
  `굿네이버스`·`월드비전`·`세이브더칠드런` 지역본부, `한국에너지공과대학(교)`, 행정기관 `도청/시청` 등.
  상세 시트에는 원본 표기가 그대로 남습니다.
- 기부 분야는 기부처 **이름의 키워드**로 6개 분야(사회복지·취약계층, 재해·구호·의료, 아동·청소년,
  교육·장학, 지역사회·문화·환경, 기타)에 자동 배정한 참고값입니다(수동 보정 없음).
- `social_data.json`은 정적 로딩 부담을 줄이기 위해 공백 없는 JSON으로 쓰며 약 1.6MB입니다.

## 실행

```bash
pip install -r requirements.txt
python3 scripts/collect_alio.py            # 30개사 전체 (상세행 캐시 사용, 1~3분)
python3 scripts/collect_alio.py --limit 3  # 테스트
python3 scripts/collect_alio.py --no-parse # 첨부 다운로드/파싱 생략 (빠름)
python3 scripts/collect_alio.py --refresh  # 상세행 캐시 무시하고 다시 내려받기
```

결과는 `data/social_data.json`, `data/alio_social_public_corp_3yr.csv`,
`data/alio_recipients_3yr.csv` 에 저장됩니다.

## 데이터 구조 (`social_data.json`)

```jsonc
{
  "generated_at": "2026-12-04T11:21:37+09:00",
  "source": { "reportFormRootNo": "21502", "reportName": "24. 사회공헌 활동", ... },
  "disclosurePeriod": { "critYyyy": "2026", "critQuar": "2", "quartNa": "2분기" },
  "years": [2023, 2024, 2025],
  "summary": {
    "institutionCount": 30, "marketTypeCount": 14, "quasiMarketTypeCount": 16,
    "grandDonationTotal3yr": 592290611101,
    "perYear": { "2025": { "donationTotalOfficial": 199448468482, "volunteerTotalOfficial": 20736, ... } }
  },
  "institutions": [
    {
      "apbaId": "C0305", "name": "한전KPS(주)",
      "type": "준시장형 공기업", "typeShort": "준시장형", "ministry": "기후에너지환경부",
      "disclosureNo": "2026070903211713",
      "alioPageUrl": "https://www.alio.go.kr/item/itemReportTerm.do?...",
      "years": {
        "2024": {
          "donationOfficial": 2591032542,   // 공시 본문 기부금액
          "volunteerOfficial": 2108,        // 공시 본문 봉사활동 횟수
          "donationFile": { "fileNo": "109", "name": "2024_알리오 공시(기부실적).xlsx", "type": "XLSX", "url": "..." },
          "volunteerFile": { "fileNo": "104", "name": "2024년 사회공헌(한마음운동) 주요활동.pdf", "type": "PDF", "url": "..." },
          "parsed": {
            "count": 694, "recipient_count": 431,
            "first_date": "2024-01-02", "last_date": "2024-12-31",
            "top_recipients": [{ "name": "...", "amount": 1200000000 }],
            "matchOfficial": true, "note": null
          }
        }
      }
    }
  ]
}
```

CSV는 `기관 1개 × 연도 1개 = 1행` (30 × 3 = 90행 + 헤더)입니다.

### `recipientStats` (기부처 통합 통계)

```jsonc
"recipientStats": {
  "rowCount": 20204, "rowsWithRecipient": 20204,
  "attributedAmount": 592317425469, "coveragePct": 100.0,
  "recipientCount": 5004, "multiCorpRecipientCount": 684, "multiRawRecipientCount": 458,
  "top10Amount": 325581169842, "top10Share": 54.97,
  "categories": [{ "key": "welfare", "label": "사회복지·취약계층", "amount": 120362468931, "share": 20.32, ... }],
  "merges": [{ "canonical": "사회복지공동모금회(사랑의열매)", "variants": [{ "name": "사회복지공동모금회", "amount": 10329004610, "count": 781 }] }],
  "recipients": [
    {
      "name": "홍익회", "cat": "etc",
      "years": [32467740160, 33417920250, 35178318000],
      "amount": 101063978410, "count": 37, "corpCount": 1,
      "corps": [{ "corp": "한국철도공사", "years": [...], "count": 37 }],
      "raws": [{ "name": "(재)홍익회", "amount": 68596238250, "count": 24 }]
    }
  ]
}
```

`data/alio_recipients_3yr.csv`는 기부처 1곳 = 1행으로, 연도별 금액·3년 합계·건수·
참여 공기업 수·공기업별 내역·원본 표기 목록을 담습니다(UTF-8 BOM, 엑셀 호환).

## GitHub에 올려서 앱으로 쓰기

이 폴더는 이미 `main` 브랜치로 커밋되어 있습니다. GitHub에 빈 저장소를 만든 뒤:

```bash
cd alio-social-tracker
git remote add origin https://github.com/<사용자명>/<저장소명>.git
git push -u origin main
```

1. 저장소 **Settings → Pages** 에서 Source를 `Deploy from a branch` → Branch `main` / `/ (root)` 로 지정
2. **Settings → Actions → General** 에서 `Workflow permissions` 를 *Read and write* 로 변경 (자동 커밋용)
3. Actions 탭에서 **ALIO 공기업 사회공헌 수집** → *Run workflow* 로 즉시 갱신 (매월 1일 자동 실행)
4. `https://<사용자명>.github.io/<저장소명>/` 접속

## 검증

```bash
python3 tests/test_app.py    # app.js 렌더 (기관별 현황 + 기부처 통계 + 상세 시트)
python3 tests/test_data.py   # ES2017 파싱, HTML id/CSS 클래스, JSON 구조, CSV
```

`test_app.py`는 quickjs와 최소 DOM 스텁으로 `기관별 현황`(요약·추이·표·카드·필터·검색·상세 시트)과
`주요 기부처 통계`(요약 카드·분야 막대·연도/정렬/검색·더 보기·기부처 상세 시트)를 실행해
렌더 결과와 수치를 확인합니다. `test_data.py`는 ES2017 파서(esprima) 검사, HTML id와
app.js 참조 일치, CSS 클래스 존재, JSON 1~2MB·합계 정합성, 두 CSV의 BOM·행수·합계를 검증합니다.
