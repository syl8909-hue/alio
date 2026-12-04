#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ALIO(공공기관 경영정보 공개시스템) '24. 사회공헌 활동' 수집기
================================================================
공기업군(시장형 공기업 + 준시장형 공기업)의 최근 5개년(2021~2025)
사회공헌 활동 공시를 수집한다.

수집 경로(로그인 없이 접근 가능한 ALIO 내부 JSON/HTML 엔드포인트)
----------------------------------------------------------------
1) 기관 목록
   POST https://www.alio.go.kr/item/itemOrganListJung.json
        {"apbaType":[], "jidtDptm":[], "area":[], "apbaId":"",
         "reportFormRootNo":"21502", "quart":""}
   -> 355개 전체 기관의 apbaId / 기관명 / 기관유형 / 주무부처 /
      최신 공시번호(disclosureNo) / 첨부파일 목록("fileNo@파일명|...")을 한 번에 반환.

2) 공시 본문 요약표
   GET https://www.alio.go.kr/item/itemReportTerm.do?apbaId=..&reportFormRootNo=21502&disclosureNo=..
   -> 응답 HTML 안의 "/upload/disclosure/...../doc.html" 경로를 추출해 본문을 받는다.
      본문에는 24-1. 봉사활동 실적(연도별 횟수), 24-2. 기부활동(연도별 기부금액),
      기준일/제출일 표가 들어 있어 연도별 공식 수치를 그대로 얻을 수 있다.

3) 첨부파일
   GET https://www.alio.go.kr/download/file.json?f={fileNo}&d={disclosureNo}
   -> 기부실적/기부내역/봉사활동 실적 파일 원본(.xlsx/.xls/.pdf/.hwp/.hwpx/.zip).
      기부 엑셀은 상세 내역(건별 날짜·수령인·금액)을 파싱해 건수·기부처·기간을 요약한다.

출력
----
- data/social_data.json                 : 앱이 읽는 구조화 데이터(+ 기부처 통합 통계)
- data/alio_social_public_corp_5yr.csv  : UTF-8 BOM CSV (엑셀에서 바로 열림)
- data/alio_recipients_5yr.csv          : 기부처 통합 통계 CSV (UTF-8 BOM)

기부처 통합 통계
----------------
150건의 기부내역 엑셀에서 개별 기부처 행을 모두 모아, 표기 변형(모금회·사랑의 열매·지회,
적십자사·지사, 어린이재단·초록우산 등)을 대표 기부처로 묶어 5년 누적 금액·연도별 금액·
건수·기부한 공기업 수·공기업별 내역을 집계한다. 기부 분야는 기부처 이름의 키워드로
자동 분류한 참고값이다.

사용법
------
  python3 scripts/collect_alio.py                # 전체 수집 (30개 공기업)
  python3 scripts/collect_alio.py --limit 3      # 앞 3개 기관만 (테스트)
  python3 scripts/collect_alio.py --no-parse     # 첨부파일 다운로드/파싱 생략
  python3 scripts/collect_alio.py --refresh      # 상세행 캐시 무시하고 다시 내려받기
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import logging
import os
import re
import sys
import time
import unicodedata
from collections import Counter, OrderedDict

import requests

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover
    BeautifulSoup = None

LOG = logging.getLogger("alio")

BASE = "https://www.alio.go.kr"
REPORT_FORM_ROOT_NO = "21502"          # 24. 사회공헌 활동
REPORT_NAME = "24. 사회공헌 활동"
TARGET_YEARS = [2021, 2022, 2023, 2024, 2025]
CORP_TYPES = ("공기업(시장형)", "공기업(준시장형)")
TYPE_LABEL = {"공기업(시장형)": "시장형 공기업", "공기업(준시장형)": "준시장형 공기업"}

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
DETAIL_CACHE_DIR = os.path.join(ROOT, ".cache", "details")
CACHE_VERSION = 2

# 수집한 개별 기부 행: (apbaId, 연도) -> [{"date", "amount", "recipient"}, ...]
DETAIL_STORE = {}
REFRESH_DETAILS = False

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": UA,
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    "Referer": BASE + "/",
})

POLITE_DELAY = 0.25   # 요청 간 간격(초) — 서버 부담 최소화


# --------------------------------------------------------------------------- #
# HTTP helper
# --------------------------------------------------------------------------- #
def http(method, url, *, retries=3, timeout=60, **kwargs):
    last = None
    for attempt in range(1, retries + 1):
        try:
            r = SESSION.request(method, url, timeout=timeout, **kwargs)
            if r.status_code == 200:
                return r
            last = RuntimeError("HTTP %s for %s" % (r.status_code, url))
        except requests.RequestException as exc:      # network hiccup
            last = exc
        if attempt < retries:
            time.sleep(1.5 * attempt)
    raise last  # type: ignore[misc]


def sleep():
    time.sleep(POLITE_DELAY)


# --------------------------------------------------------------------------- #
# 1) 기관 목록
# --------------------------------------------------------------------------- #
def fetch_organ_list():
    payload = {
        "apbaType": [], "jidtDptm": [], "area": [], "apbaId": "",
        "reportFormRootNo": REPORT_FORM_ROOT_NO, "quart": "",
    }
    r = http("POST", BASE + "/item/itemOrganListJung.json", json=payload,
             headers={"X-Requested-With": "XMLHttpRequest",
                      "Content-Type": "application/json;charset=UTF-8"})
    js = r.json()
    if js.get("status") != "success" or not js.get("data"):
        raise RuntimeError("기관 목록 응답 오류: %s" % js.get("message"))
    data = js["data"]
    organs = data.get("organList") or []
    LOG.info("ALIO 전체 항목 공시 기관 %s개 (totalCnt=%s) 수신", len(organs), data.get("totalCnt"))
    return organs


def filter_corps(organs):
    corps = [o for o in organs if (o.get("typeNa") or "") in CORP_TYPES]
    # 시장형 먼저, 그 다음 준시장형, 같은 유형 내에서는 기관명 가나다순
    corps.sort(key=lambda o: (0 if o["typeNa"] == "공기업(시장형)" else 1, o.get("apbaNa") or ""))
    return corps


def parse_files(raw):
    """'fileNo@파일명|fileNo@파일명' -> [{fileNo, name, ext}]"""
    out = []
    for chunk in (raw or "").split("|"):
        chunk = chunk.strip()
        if not chunk or "@" not in chunk:
            continue
        file_no, name = chunk.split("@", 1)
        name = name.strip()
        ext = os.path.splitext(name)[1].lower().lstrip(".")
        out.append({
            "fileNo": file_no.strip(),
            "name": name,
            "ext": ext,
            "type": ext.upper() if ext else "",
        })
    return out


# --------------------------------------------------------------------------- #
# 2) 공시 본문(doc.html) 요약표
# --------------------------------------------------------------------------- #
def norm(text):
    """공백/전각 문자 제거한 비교용 문자열"""
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    return re.sub(r"\s+", "", text)


def to_int(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(round(value))
    s = str(value).strip()
    if not s or s in {"-", "–", ".", "N/A"}:
        return None
    s = s.replace(",", "").replace("원", "").replace(" ", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        val = int(round(float(m.group(0))))
    except ValueError:
        return None
    return -val if neg else val


def fetch_doc_html(apba_id, disclosure_no):
    url = "%s/item/itemReportTerm.do?apbaId=%s&reportFormRootNo=%s&disclosureNo=%s" % (
        BASE, apba_id, REPORT_FORM_ROOT_NO, disclosure_no)
    r = http("GET", url)
    m = re.search(r'["\'](/upload/disclosure/[^"\']+/doc\.html)["\']', r.text)
    if not m:
        LOG.warning("  ! doc.html 경로를 찾지 못함 (%s)", apba_id)
        return None, None, url
    doc_url = BASE + m.group(1)
    sleep()
    d = http("GET", doc_url)
    return d.text, doc_url, url


def parse_doc_summary(html):
    """
    doc.html의 요약표를 읽어 연도별 공식 수치를 뽑는다.
    반환: {"2023": {"donation": int|None, "volunteer": int|None, "volunteer_label": str}, ...
           "_meta": {"submitted": "2026년 07월 09일", "as_of": "2025년 12월 31일"}}
    """
    out = {"_meta": {}}
    if not html:
        return out
    if BeautifulSoup is None:
        return out
    soup = BeautifulSoup(html, "html.parser")

    for table in soup.find_all("table"):
        trs = table.find_all("tr")
        grid = []
        for tr in trs:
            cells = tr.find_all(["td", "th"])
            grid.append([c.get_text(" ", strip=True) for c in cells])
        if not grid:
            continue

        # 헤더 행: '구분' + '20XX년' 형태의 셀이 있는 행
        header_idx, year_cols = None, {}
        for i, row in enumerate(grid):
            cols = {}
            for j, cell in enumerate(row):
                mm = re.match(r"^(20\d{2})년?$", norm(cell))
                if mm:
                    cols[int(mm.group(1))] = j
            if cols and any("구분" in norm(c) for c in row[:2]):
                header_idx, year_cols = i, cols
                break
        if header_idx is None or not year_cols:
            continue

        for row in grid[header_idx + 1:]:
            if not row:
                continue
            label = row[0] if row else ""
            lab = norm(label)
            if not lab:
                continue
            if "기부" in lab and ("금액" in lab or "실적" in lab or "총액" in lab):
                for year, col in year_cols.items():
                    if col < len(row):
                        val = to_int(row[col])
                        if val is not None:
                            out.setdefault(str(year), {})["donation"] = val
            elif "봉사" in lab:
                for year, col in year_cols.items():
                    if col < len(row):
                        val = to_int(row[col])
                        if val is not None:
                            rec = out.setdefault(str(year), {})
                            rec["volunteer"] = val
                            rec["volunteer_label"] = label

    # 기준일 / 제출일
    rows = [[c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            for tr in soup.find_all("tr")]
    for row in rows:
        for j, cell in enumerate(row):
            key = norm(cell)
            if key in ("기준일", "제출일") and j + 1 < len(row):
                out["_meta"]["as_of" if key == "기준일" else "submitted"] = row[j + 1].strip()
    return out


# --------------------------------------------------------------------------- #
# 3) 기부 엑셀 파싱
# --------------------------------------------------------------------------- #
HEADER_AMOUNT_KEYS = ("기부금액", "기부금", "지원금액", "후원금액", "금액")
HEADER_DATE_KEYS = ("날짜", "일자", "일시", "지급일")
HEADER_RECIPIENT_KEYS = ("수령인", "기부처", "수혜", "대상", "기관명", "단체명", "성명")
SUBTOTAL_KEYS = ("합계", "총계", "소계")
SUBTOTAL_LABELS = {"계", "합계", "총계", "소계", "총액", "합계액"}


def _rows_openpyxl(blob):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(blob), data_only=True, read_only=True)
    for ws in wb.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(list(row))
        yield ws.title, rows


def _rows_xlrd(blob):
    import xlrd
    book = xlrd.open_workbook(file_contents=blob)
    for sh in book.sheets():
        rows = []
        for r in range(sh.nrows):
            vals = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                val = cell.value
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        val = xlrd.xldate.xldate_as_datetime(val, book.datemode)
                    except Exception:
                        pass
                vals.append(val)
            rows.append(vals)
        yield sh.name, rows


def _date_str(value, default_year=None):
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, (int, float)):
        return None
    s = str(value).strip()
    m = re.match(r"^(\d{4})[.\-/년]\s*(\d{1,2})[.\-/월]\s*(\d{1,2})", s)
    if m:
        return "%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    # '1월18일', '1. 18' 처럼 연도가 없는 표기 → 해당 공시 연도로 채운다.
    if default_year:
        m = re.match(r"^(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*일?$", s)
        if m:
            return "%04d-%02d-%02d" % (int(default_year), int(m.group(1)), int(m.group(2)))
    return None


def _find_header(rows):
    """헤더 행 탐색 → (row_index, amount_col, date_col, rec_col) 또는 None"""
    for i, row in enumerate(rows[:30]):
        cells = [norm(c) if c is not None else "" for c in row]
        if not any(cells):
            continue
        amt_col = None
        for j, c in enumerate(cells):
            if any(k in c for k in HEADER_AMOUNT_KEYS) and "건수" not in c:
                amt_col = j
                break
        if amt_col is None:
            continue
        date_col = next((j for j, c in enumerate(cells)
                         if any(k in c for k in HEADER_DATE_KEYS)), None)
        rec_col = next((j for j, c in enumerate(cells)
                        if any(k in c for k in HEADER_RECIPIENT_KEYS)), None)
        if date_col is None and rec_col is None:
            continue
        return i, amt_col, date_col, rec_col
    return None


def _collect_sheet(rows, header, default_year=None):
    """헤더 이후 행을 상세/합계로 나눠 수집"""
    hi, amt_col, date_col, rec_col = header
    details = []
    subtotal = None
    for row in rows[hi + 1:]:
        if row is None or not any(v not in (None, "") for v in row):
            continue
        labels = [norm(v) for v in row if v is not None]
        joined = "".join(labels)[:40]
        if any(lab in SUBTOTAL_LABELS for lab in labels) or any(k in joined for k in SUBTOTAL_KEYS):
            if amt_col < len(row):
                v = to_int(row[amt_col])
                if v is not None and subtotal is None:
                    subtotal = v
            # 합계 행 아래에는 요약 블록(예: 환율차액·연간 계)이 오는 경우가 많아 중단
            break
        if amt_col >= len(row):
            continue
        amount = to_int(row[amt_col])
        if amount is None:
            continue
        date = _date_str(row[date_col], default_year) if (date_col is not None and date_col < len(row)) else None
        recipient = None
        if rec_col is not None and rec_col < len(row) and row[rec_col] not in (None, ""):
            recipient = str(row[rec_col]).strip()
        details.append({"amount": amount, "date": date, "recipient": recipient})
    return details, subtotal


def _sheet_candidates(sheets, default_year=None):
    """워크시트별로 헤더·상세행을 뽑아 후보 목록을 만든다."""
    out = []
    for sheet_name, rows in sheets:
        header = _find_header(rows)
        if not header:
            continue
        details, subtotal = _collect_sheet(rows, header, default_year)
        # 날짜도 수령인도 없는 행은 라벨 없는 합계/총액 행으로 보고 개별 기부에서 제외한다.
        details = [d for d in details if d.get("date") or d.get("recipient")]
        if not details and subtotal is None:
            continue
        out.append({
            "sheet": sheet_name,
            "layout": (header[1], header[2], header[3]),
            "details": details,
            "subtotal": subtotal,
        })
    return out


def _pick_sheet_group(candidates, official_hint=None):
    """
    같은 레이아웃(금액·날짜·수령인 열)의 시트들을 한 묶음으로 보고,
    공시 금액과 가장 잘 맞는 묶음을 고른다.

    - 내용이 완전히 같은 시트(중복 첨부)는 한 번만 센다.
    - 지점별로 나뉜 시트처럼 레이아웃이 같고 내용이 다른 시트는 합쳐 센다.
    - 레이아웃이 다른 시트(예: 상세내역 + 사업실적 요약)는 섞지 않고 하나만 고른다.
    """
    uniq, seen = [], set()
    for c in candidates:
        sig = (c["layout"],
               tuple((d.get("date"), d["amount"], d.get("recipient")) for d in c["details"]))
        if sig in seen:
            continue
        seen.add(sig)
        uniq.append(c)

    groups = OrderedDict()
    for c in uniq:
        groups.setdefault(c["layout"], []).append(c)

    best_key, best = None, None
    for layout, cs in groups.items():
        details = [d for c in cs for d in c["details"]]
        total = sum(d["amount"] for d in details)
        has_rec = 0 if layout[2] is not None else 1
        if official_hint is not None:
            key = (abs(total - official_hint), has_rec, -len(details))
        else:
            key = (-len(details), has_rec, abs(total))
        if best_key is None or key < best_key:
            best_key, best = key, (details, cs)
    return best


def parse_donation_workbook(blob, ext, official_hint=None, default_year=None):
    """
    기부 상세 엑셀을 파싱해 요약 dict 반환. 실패 시 None.

    '계/합계/소계' 행은 합계값으로만 쓰고 더하지 않으며, 라벨 없이 금액만 있는
    마지막 합계 행(날짜·수령인 없음)도 개별 기부에서 제외한다.
    반환값의 details에 개별 기부 행(날짜·금액·기부처)이 그대로 들어 있다.
    """
    try:
        sheets = list(_rows_xlrd(blob) if ext == "xls" else _rows_openpyxl(blob))
    except Exception as exc:
        LOG.warning("    ! 엑셀 열기 실패(%s): %s", ext, exc)
        return None

    candidates = _sheet_candidates(sheets, default_year)
    if not candidates:
        return None

    picked = _pick_sheet_group(candidates, official_hint)
    if not picked:
        return None
    details, used = picked

    subtotal = None
    for c in used:
        if subtotal is None and c["subtotal"] is not None:
            subtotal = c["subtotal"]

    total = sum(r["amount"] for r in details)
    dates = [r["date"] for r in details if r["date"]]
    recipients = Counter()
    for r in details:
        if r["recipient"]:
            recipients[r["recipient"]] += r["amount"]

    top = [{"name": n, "amount": a} for n, a in recipients.most_common(5)]
    return {
        "computed_total": total,
        "official_total": subtotal,
        "count": len(details),
        "first_date": min(dates) if dates else None,
        "last_date": max(dates) if dates else None,
        "recipient_count": len(recipients),
        "top_recipients": top,
        "sheets": [c["sheet"] for c in used],
        "details": details,
    }


def summarize_details(details, official_hint=None, subtotal=None):
    """개별 기부 행 목록을 기존 UI가 쓰는 요약 dict로 만든다."""
    total = sum(r["amount"] for r in details)
    dates = [r["date"] for r in details if r["date"]]
    recipients = Counter()
    canonical = Counter()
    for r in details:
        name = (r.get("recipient") or "").strip()
        if not name:
            continue
        recipients[name] += r["amount"]
        canonical[canonical_recipient(name)] += r["amount"]
    return {
        "computed_total": total,
        "official_total": subtotal,
        "count": len(details),
        "first_date": min(dates) if dates else None,
        "last_date": max(dates) if dates else None,
        "recipient_count": len(canonical),
        "recipient_raw_count": len(recipients),
        "top_recipients": [{"name": n, "amount": a} for n, a in recipients.most_common(5)],
    }


# --------------------------------------------------------------------------- #
# 기부처 표기 통일
# --------------------------------------------------------------------------- #
LEGAL_PREFIX_RE = re.compile(r"^\((?:재|사|주|유|학|의|복|사단법인|재단법인|법인|사단|재단)\)")
LEGAL_PREFIXES = ("재단법인", "사단법인", "사회복지법인", "학교법인", "의료법인",
                  "비영리법인", "주식회사", "유한책임회사", "유한회사", "법인")

# (정규식, 대표 표기) — 위에서부터 먼저 맞는 규칙 적용
ALIAS_RULES = [
    (r"백혈병어린이재단", "한국백혈병어린이재단"),
    (r"사랑의열매|사회복지공동모금회|공동모금회", "사회복지공동모금회(사랑의열매)"),
    (r"적십자", "대한적십자사"),
    (r"초록우산|어린이재단", "초록우산어린이재단"),
    (r"유니세프", "유니세프한국위원회"),
    (r"세이브더칠드런|세이브터칠드런", "세이브더칠드런"),
    (r"월드비전", "월드비전"),
    (r"굿네이버스", "굿네이버스"),
    (r"기아대책", "한국국제기아대책기구"),
    (r"굿피플인터(?:내|네)셔널", "굿피플인터내셔널"),
    (r"해비타트", "한국해비타트"),
    (r"밀알복지", "밀알복지재단"),
    (r"재해구호협회|희망브리지", "희망브리지 전국재해구호협회"),
    (r"에너지공과대학", "한국에너지공과대학교"),
    (r"케이워터나눔복지재단|k-?water나눔복지재단", "K-water나눔복지재단"),
    (r"아이들과미래", "아이들과미래재단"),
]


def clean_recipient(raw):
    """법인 표기·공백·행정기관 '청' 등을 정리한 비교용 이름"""
    s = unicodedata.normalize("NFKC", str(raw or ""))
    s = s.replace("㈜", "").replace("(주)", "")
    s = re.sub(r"\s+", "", s)
    s = s.strip(" .·-_,;:/")
    changed = True
    while changed and len(s) > 2:
        changed = False
        m = LEGAL_PREFIX_RE.match(s)
        if m:
            s = s[m.end():]
            changed = True
            continue
        for p in LEGAL_PREFIXES:
            if s.startswith(p) and len(s) > len(p) + 1:
                s = s[len(p):]
                changed = True
                break
    # 충청남도청 → 충청남도, 인천광역시 연수구청 → 인천광역시연수구
    # (중구청처럼 짧은 이름은 지역 구분이 사라지므로 그대로 둔다)
    if len(s) >= 4:
        s = re.sub(r"(특별자치도|특별자치시|광역시|특별시|도|시|군|구)청$", r"\1", s)
    return s.strip(" .·-_,;:/")


def canonical_recipient(raw):
    s = clean_recipient(raw)
    for pattern, name in ALIAS_RULES:
        if not re.search(pattern, s, re.IGNORECASE):
            continue
        # '대전기아대책이주여성쉼터' 같은 개별 시설은 본부와 합치지 않는다.
        if name == "한국국제기아대책기구" and "쉼터" in s:
            continue
        return name
    return s or str(raw or "").strip()


# --------------------------------------------------------------------------- #
# 기부 분야 키워드 분류 (참고용)
# --------------------------------------------------------------------------- #
CATEGORY_LABELS = OrderedDict([
    ("relief", "재해·구호·의료"),
    ("child", "아동·청소년"),
    ("edu", "교육·장학"),
    ("local", "지역사회·문화·환경"),
    ("welfare", "사회복지·취약계층"),
    ("etc", "기타"),
])

CATEGORY_KEYWORDS = [
    ("relief", ["적십자", "구호", "재해", "재난", "희망브리지", "진폐", "의료",
                "병원", "보건", "건강", "혈액", "장기기증", "생명", "구조",
                "응급", "소방", "치료"]),
    ("child", ["아동", "어린이", "초록우산", "유니세프", "세이브더칠드런", "월드비전",
               "굿네이버스", "기아대책", "컴패션", "청소년", "소년", "소녀", "보육",
               "육아", "아이들", "키즈", "드림스타트", "그룹홈", "위스타트", "꿈나무",
               "백혈병어린이"]),
    ("edu", ["장학", "교육", "학교", "대학", "학술", "인재", "멘토", "도서", "독서",
             "장학회", "진로", "과학", "공부", "아카데미", "에너지공과", "산학"]),
    ("local", ["지역", "마을", "문화", "예술", "체육", "스포츠", "연맹",
               "환경", "기후", "숲", "생태", "녹색", "도시", "관광", "축제", "전통",
               "유산", "농어촌", "농어업", "상생", "사회적경제", "사회경제", "협동조합",
               "봉사", "테크노파크", "창조경제", "커뮤니티", "메세나"]),
    ("welfare", ["복지", "모금회", "사랑의열매", "장애", "노인", "어르신", "독거",
                 "취약", "소외", "나눔", "자활", "쉼터", "보호", "요양", "복지관",
                 "급식", "푸드", "밥상", "한부모", "다문화", "이주", "노숙", "생계",
                 "주거", "돌봄", "희망", "행복", "사랑", "후원", "해비타트", "시니어",
                 "저소득", "수급"]),
]

LOCAL_GOV_RE = re.compile(
    r"(?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|충청|전북|전남|전라|"
    r"경북|경남|경상|제주)[^,]{0,12}(?:특별시|광역시|특별자치시|특별자치도|도|시|군|구)$")


def classify_category(canonical, raw_names=None):
    """기부처 이름의 키워드로 분야를 자동 분류한다(참고용).

    대표 표기의 키워드를 먼저 보고, 걸리는 키워드가 없을 때만 원본 표기를 본다.
    (예: '사회복지공동모금회'의 원본 행에 '아동'이 들어 있어도 대표 표기 기준으로 분류)
    """
    raw_names = [n for n in (raw_names or []) if n]
    for key, words in CATEGORY_KEYWORDS:
        if any(w in canonical for w in words):
            return key
    for key, words in CATEGORY_KEYWORDS:
        for name in raw_names:
            if any(w in name for w in words):
                return key
    if (LOCAL_GOV_RE.search(canonical)
            or canonical.endswith(("도", "시", "군", "구"))
            or re.search(r"(도|시|군|구)청$", canonical)):
        return "local"
    return "etc"


# --------------------------------------------------------------------------- #
# 기부처 통합 통계
# --------------------------------------------------------------------------- #
def build_recipient_stats(insts, store, years):
    """
    개별 기부 행을 대표 기부처 기준으로 묶어 통합 통계를 만든다.

    반환 구조
      corpNames : [공기업명, ...]                     (corps 인덱스)
      recipients: [{name, cat, years:[3], amount, count, corpCount,
                    corps:[{corp, years:[3], count}], raws:[{name, amount, count}]}]
      categories: [{key, label, amount, share, count, recipients}]
      merges    : [{canonical, variants:[{name, amount, count}]}]  (표기 통합 사례)
    """
    corp_names = [i["name"] for i in insts]
    rec = {}
    rows_total = 0
    rows_named = 0
    amount_total = 0
    amount_named = 0

    for inst in insts:
        corp = inst["name"]
        for yi, year in enumerate(years):
            for d in store.get((inst["apbaId"], year), []):
                amount = d["amount"]
                rows_total += 1
                amount_total += amount
                raw = (d.get("recipient") or "").strip()
                if not raw:
                    continue
                rows_named += 1
                amount_named += amount
                key = canonical_recipient(raw)
                b = rec.get(key)
                if b is None:
                    b = rec[key] = {"years": [0] * len(years), "counts": [0] * len(years),
                                    "amount": 0, "count": 0, "corps": {}, "raws": {}}
                b["years"][yi] += amount
                b["counts"][yi] += 1
                b["amount"] += amount
                b["count"] += 1
                cb = b["corps"].get(corp)
                if cb is None:
                    cb = b["corps"][corp] = {"years": [0] * len(years),
                                             "counts": [0] * len(years), "count": 0}
                cb["years"][yi] += amount
                cb["counts"][yi] += 1
                cb["count"] += 1
                rb = b["raws"].get(raw)
                if rb is None:
                    rb = b["raws"][raw] = {"amount": 0, "count": 0}
                rb["amount"] += amount
                rb["count"] += 1

    items = []
    for name, b in rec.items():
        raws = [{"name": n, "amount": v["amount"], "count": v["count"]}
                for n, v in sorted(b["raws"].items(), key=lambda kv: (-kv[1]["amount"], kv[0]))]
        cat = classify_category(name, [r["name"] for r in raws])
        corps = [{"corp": c, "years": v["years"], "counts": v["counts"], "count": v["count"]}
                 for c, v in sorted(b["corps"].items(),
                                    key=lambda kv: (-sum(kv[1]["years"]), kv[0]))]
        items.append({
            "name": name, "cat": cat,
            "years": b["years"], "counts": b["counts"],
            "amount": b["amount"], "count": b["count"],
            "corpCount": len(corps), "corps": corps, "raws": raws,
        })

    items.sort(key=lambda r: (-r["amount"], -r["count"], r["name"]))

    categories = []
    for key, label in CATEGORY_LABELS.items():
        sel = [r for r in items if r["cat"] == key]
        amt = sum(r["amount"] for r in sel)
        categories.append({
            "key": key, "label": label, "amount": amt,
            "share": round(amt / amount_named * 100, 2) if amount_named else 0,
            "count": sum(r["count"] for r in sel), "recipients": len(sel),
        })

    merges = []
    for r in items:
        if len(r["raws"]) > 1:
            merges.append({"canonical": r["name"], "variants": r["raws"][:10]})
        if len(merges) >= 30:
            break

    top10 = sum(r["amount"] for r in items[:10])
    return {
        "note": "기부 분야는 기부처 이름의 키워드로 자동 분류한 참고값입니다.",
        "rowCount": rows_total,
        "rowsWithRecipient": rows_named,
        "attributedAmount": amount_named,
        "rowAmountTotal": amount_total,
        "coveragePct": round(amount_named / amount_total * 100, 2) if amount_total else 0,
        "recipientCount": len(items),
        "multiCorpRecipientCount": sum(1 for r in items if r["corpCount"] > 1),
        "multiRawRecipientCount": sum(1 for r in items if len(r["raws"]) > 1),
        "top10Amount": top10,
        "top10Share": round(top10 / amount_named * 100, 2) if amount_named else 0,
        "categories": categories,
        "merges": merges,
        "corpNames": corp_names,
        "recipients": items,
    }


# --------------------------------------------------------------------------- #
# 연도/파일 분류
# --------------------------------------------------------------------------- #
def detect_year(name):
    m = re.search(r"(20\d{2})", name)
    if m:
        y = int(m.group(1))
        if 2000 <= y <= 2100:
            return y
    m = re.search(r"(?<!\d)(\d{2})\s*년", name)
    if m:
        y = 2000 + int(m.group(1))
        if 2000 <= y <= 2100:
            return y
    return None


def is_donation_name(name):
    return "기부" in name or "후원" in name or "지원금" in name


def is_volunteer_name(name):
    return "봉사" in name or "사회공헌" in name or "나눔" in name


def classify_year_files(files, year):
    """해당 연도의 파일을 기부/봉사/기타로 분류"""
    hits = [f for f in files if detect_year(f["name"]) == year]
    spreadsheets = [f for f in hits if f["ext"] in ("xlsx", "xls")]
    donation = None
    labelled = [f for f in spreadsheets if is_donation_name(f["name"])]
    if labelled:
        donation = labelled[0]
    else:
        non_vol = [f for f in spreadsheets if not is_volunteer_name(f["name"])]
        if non_vol:
            donation = non_vol[0]
        elif len(spreadsheets) == 1:
            donation = spreadsheets[0]

    volunteer = None
    vol_like = [f for f in hits if f is not donation and is_volunteer_name(f["name"])]
    if vol_like:
        volunteer = vol_like[0]
    else:
        rest = [f for f in hits if f is not donation]
        if rest:
            volunteer = rest[0]

    others = [f for f in hits if f is not donation and f is not volunteer]
    return donation, volunteer, others


def file_url(f, disclosure_no):
    return "%s/download/file.json?f=%s&d=%s" % (BASE, f["fileNo"], disclosure_no)


# --------------------------------------------------------------------------- #
# 상세행 캐시 (.cache/details) — 재실행 시 90개 엑셀을 다시 받지 않는다.
# --------------------------------------------------------------------------- #
def _detail_cache_path(apba_id, year):
    return os.path.join(DETAIL_CACHE_DIR, "%s_%d.json" % (apba_id, year))


def _load_cached_details(apba_id, year):
    if REFRESH_DETAILS:
        return None
    path = _detail_cache_path(apba_id, year)
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            cached = json.load(fh)
        if cached.get("version") != CACHE_VERSION:
            return None
        return cached.get("details") or []
    except Exception:
        return None


def _save_cached_details(apba_id, year, file_name, details):
    try:
        os.makedirs(DETAIL_CACHE_DIR, exist_ok=True)
        with open(_detail_cache_path(apba_id, year), "w", encoding="utf-8") as fh:
            json.dump({"version": CACHE_VERSION, "apbaId": apba_id, "year": year,
                       "file": file_name, "details": details}, fh, ensure_ascii=False)
    except Exception as exc:
        LOG.warning("    ! 상세행 캐시 저장 실패 %s %d: %s", apba_id, year, exc)


# --------------------------------------------------------------------------- #
# 기관 1개 처리
# --------------------------------------------------------------------------- #
def process_institution(organ, do_parse=True):
    apba_id = organ["apbaId"]
    name = organ.get("apbaNa") or ""
    disclosure_no = organ.get("disclosureNo")
    files = parse_files(organ.get("files"))

    rec = OrderedDict()
    rec["apbaId"] = apba_id
    rec["name"] = name
    rec["typeRaw"] = organ.get("typeNa") or ""
    rec["type"] = TYPE_LABEL.get(organ.get("typeNa"), organ.get("typeNa") or "")
    rec["typeShort"] = "시장형" if organ.get("typeNa") == "공기업(시장형)" else "준시장형"
    rec["ministry"] = organ.get("jidtNa") or ""
    rec["disclosureNo"] = disclosure_no
    rec["submissionNo"] = organ.get("submissionNo")
    rec["critYyyy"] = organ.get("critYyyy")
    rec["critQuar"] = organ.get("critQuar")
    rec["quartNa"] = organ.get("quartNa")
    rec["hasDisclosure"] = bool(disclosure_no)
    rec["alioPageUrl"] = ("%s/item/itemReportTerm.do?apbaId=%s&reportFormRootNo=%s&disclosureNo=%s"
                          % (BASE, apba_id, REPORT_FORM_ROOT_NO, disclosure_no or ""))
    rec["attachmentCount"] = len(files)
    rec["docUrl"] = None
    rec["submittedDate"] = None
    rec["asOfDate"] = None

    official = {}
    if disclosure_no:
        try:
            html, doc_url, _ = fetch_doc_html(apba_id, disclosure_no)
            rec["docUrl"] = doc_url
            official = parse_doc_summary(html)
            rec["submittedDate"] = official.get("_meta", {}).get("submitted")
            rec["asOfDate"] = official.get("_meta", {}).get("as_of")
        except Exception as exc:
            LOG.warning("  ! 본문 수집 실패 %s: %s", name, exc)
        sleep()

    years = OrderedDict()
    for year in TARGET_YEARS:
        donation_f, volunteer_f, others = classify_year_files(files, year)
        off = official.get(str(year), {})

        y = OrderedDict()
        y["year"] = year
        y["donationOfficial"] = off.get("donation")
        y["volunteerOfficial"] = off.get("volunteer")
        y["volunteerLabel"] = off.get("volunteer_label")
        y["fileCount"] = len([f for f in files if detect_year(f["name"]) == year])
        y["donationFile"] = None
        y["volunteerFile"] = None
        y["otherFiles"] = [
            OrderedDict([("fileNo", f["fileNo"]), ("name", f["name"]),
                         ("type", f["type"]), ("url", file_url(f, disclosure_no))])
            for f in others
        ]
        y["parsed"] = None

        for key, f in (("donationFile", donation_f), ("volunteerFile", volunteer_f)):
            if f:
                y[key] = OrderedDict([("fileNo", f["fileNo"]), ("name", f["name"]),
                                      ("type", f["type"]), ("url", file_url(f, disclosure_no))])

        if do_parse and donation_f and donation_f["ext"] in ("xlsx", "xls"):
            try:
                details = _load_cached_details(apba_id, year)
                if details is None:
                    blob = http("GET", file_url(donation_f, disclosure_no)).content
                    parsed_raw = parse_donation_workbook(blob, donation_f["ext"], y["donationOfficial"], year)
                    sleep()
                    details = (parsed_raw or {}).get("details") or []
                    _save_cached_details(apba_id, year, donation_f["name"], details)
                parsed = summarize_details(details, y["donationOfficial"])
                if details:
                    parsed["fileTotal"] = parsed.get("official_total") or parsed["computed_total"]
                    if y["donationOfficial"] is None:
                        parsed["matchOfficial"] = None
                        parsed["note"] = None
                    else:
                        tol = max(1, round(abs(y["donationOfficial"]) * 0.001))
                        parsed["matchOfficial"] = abs(parsed["fileTotal"] - y["donationOfficial"]) <= tol
                        parsed["note"] = None if parsed["matchOfficial"] else (
                            "첨부파일 합계(%s원)와 공시 금액(%s원)이 %s원 다름"
                            % (format(parsed["fileTotal"], ","), format(y["donationOfficial"], ","),
                               format(parsed["fileTotal"] - y["donationOfficial"], ",")))
                    y["parsed"] = parsed
                    DETAIL_STORE[(apba_id, year)] = details
                    LOG.info("    · %s %d년 기부 %s건 / %s원 (공시 %s원)",
                             name, year, parsed["count"],
                             format(parsed["fileTotal"], ","),
                             format(y["donationOfficial"], ",") if y["donationOfficial"] is not None else "-")
            except Exception as exc:
                LOG.warning("    ! 첨부 파싱 실패 %s %d: %s", name, year, exc)

        years[str(year)] = y

    rec["years"] = years
    return rec


# --------------------------------------------------------------------------- #
# 요약 통계
# --------------------------------------------------------------------------- #
def build_summary(insts, years):
    by_type = Counter(i["type"] for i in insts)
    per_year = OrderedDict()
    for year in years:
        official_vals, vol_vals, parsed_cnt, file_cnt, inst_cnt = [], [], 0, 0, 0
        for inst in insts:
            y = inst["years"][str(year)]
            if y["donationOfficial"] is not None:
                official_vals.append(y["donationOfficial"])
                inst_cnt += 1
            if y["volunteerOfficial"] is not None:
                vol_vals.append(y["volunteerOfficial"])
            if y["parsed"]:
                parsed_cnt += 1
            file_cnt += y["fileCount"]
        per_year[str(year)] = OrderedDict([
            ("institutionsWithData", inst_cnt),
            ("donationTotalOfficial", sum(official_vals) if official_vals else None),
            ("volunteerTotalOfficial", sum(vol_vals) if vol_vals else None),
            ("parsedInstitutions", parsed_cnt),
            ("attachmentCount", file_cnt),
        ])
    grand = sum(v["donationTotalOfficial"] or 0 for v in per_year.values())
    return OrderedDict([
        ("institutionCount", len(insts)),
        ("marketTypeCount", by_type.get("시장형 공기업", 0)),
        ("quasiMarketTypeCount", by_type.get("준시장형 공기업", 0)),
        ("institutionsWithDisclosure", sum(1 for i in insts if i["hasDisclosure"])),
        ("institutionsWithParsedData", sum(1 for i in insts if any(y["parsed"] for y in i["years"].values()))),
        ("grandDonationTotal", grand),
        ("perYear", per_year),
    ])


# --------------------------------------------------------------------------- #
# CSV
# --------------------------------------------------------------------------- #
CSV_HEADER = [
    "기관유형", "기관명", "기관코드", "주무부처", "연도",
    "기부금액(원)", "봉사활동횟수", "기부건수(엑셀)", "기부처수(엑셀)",
    "기부기간", "최다기부처", "기부파일", "봉사파일", "ALIO 공시 링크",
]


def write_csv(insts, years, path):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_HEADER)
        for inst in insts:
            for year in years:
                y = inst["years"][str(year)]
                p = y.get("parsed") or {}
                top = (p.get("top_recipients") or [{}])[0].get("name") if p else ""
                period = ""
                if p and p.get("first_date"):
                    period = "%s ~ %s" % (p["first_date"], p.get("last_date") or "")
                w.writerow([
                    inst["type"], inst["name"], inst["apbaId"], inst["ministry"], year,
                    "" if y["donationOfficial"] is None else y["donationOfficial"],
                    "" if y["volunteerOfficial"] is None else y["volunteerOfficial"],
                    p.get("count", "") if p else "",
                    p.get("recipient_count", "") if p else "",
                    period,
                    top or "",
                    (y["donationFile"] or {}).get("name", ""),
                    (y["volunteerFile"] or {}).get("name", ""),
                    inst["alioPageUrl"],
                ])


# --------------------------------------------------------------------------- #
# 기부처 통계 CSV
# --------------------------------------------------------------------------- #
def recipient_csv_header(years):
    return (["순위", "대표기부처", "분야"] +
            ["%d년(원)" % y for y in years] +
            ["%d년합계(원)" % len(years), "기부건수", "기부공기업수",
             "공기업별내역", "원본표기"])


def write_recipient_csv(stats, years, path):
    corps = stats.get("corpNames") or []
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(recipient_csv_header(years))
        for idx, r in enumerate(stats.get("recipients") or [], 1):
            detail = " | ".join(
                "%s %s" % (c["corp"], " / ".join(
                    "%d:%s" % (y, format(c["years"][i], ",")) for i, y in enumerate(years)))
                for c in r["corps"])
            raws = "; ".join(
                "%s(%s원, %d건)" % (v["name"], format(v["amount"], ","), v["count"])
                for v in r["raws"])
            w.writerow([
                idx, r["name"], CATEGORY_LABELS.get(r["cat"], r["cat"]),
            ] + list(r["years"]) + [
                r["amount"], r["count"], r["corpCount"], detail, raws,
            ])


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description="ALIO 공기업 사회공헌 5개년 수집")
    ap.add_argument("--limit", type=int, default=0, help="앞 N개 기관만 수집 (테스트용)")
    ap.add_argument("--no-parse", action="store_true", help="첨부파일 다운로드/파싱 생략")
    ap.add_argument("--refresh", action="store_true", help="상세행 캐시를 무시하고 다시 내려받기")
    ap.add_argument("--out-dir", default=DATA_DIR)
    args = ap.parse_args(argv)

    global REFRESH_DETAILS
    REFRESH_DETAILS = args.refresh
    DETAIL_STORE.clear()

    os.makedirs(args.out_dir, exist_ok=True)

    organs = fetch_organ_list()
    corps = filter_corps(organs)
    LOG.info("공기업군(시장형+준시장형) %d개 기관 확인", len(corps))
    if args.limit:
        corps = corps[:args.limit]
        LOG.info("--limit %d 적용", args.limit)

    insts = []
    for idx, organ in enumerate(corps, 1):
        LOG.info("[%d/%d] %s (%s, %s)", idx, len(corps), organ.get("apbaNa"),
                 organ.get("apbaId"), TYPE_LABEL.get(organ.get("typeNa"), organ.get("typeNa")))
        try:
            insts.append(process_institution(organ, do_parse=not args.no_parse))
        except Exception as exc:
            LOG.error("  ! 기관 처리 실패 %s: %s", organ.get("apbaNa"), exc)
            insts.append(OrderedDict([
                ("apbaId", organ.get("apbaId")), ("name", organ.get("apbaNa")),
                ("typeRaw", organ.get("typeNa")),
                ("type", TYPE_LABEL.get(organ.get("typeNa"), organ.get("typeNa"))),
                ("typeShort", "시장형" if organ.get("typeNa") == "공기업(시장형)" else "준시장형"),
                ("ministry", organ.get("jidtNa")), ("disclosureNo", organ.get("disclosureNo")),
                ("hasDisclosure", bool(organ.get("disclosureNo"))),
                ("alioPageUrl", "%s/item/itemOrganList.do?reportFormRootNo=%s"
                 % (BASE, REPORT_FORM_ROOT_NO)),
                ("years", OrderedDict((str(y), OrderedDict([
                    ("year", y), ("donationOfficial", None), ("volunteerOfficial", None),
                    ("volunteerLabel", None), ("fileCount", 0), ("donationFile", None),
                    ("volunteerFile", None), ("otherFiles", []), ("parsed", None)]))
                    for y in TARGET_YEARS)),
            ]))
        sleep()

    summary = build_summary(insts, TARGET_YEARS)
    recipient_stats = build_recipient_stats(insts, DETAIL_STORE, TARGET_YEARS)
    payload = OrderedDict([
        ("generated_at", dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")),
        ("source", OrderedDict([
            ("site", "ALIO 공공기관 경영정보 공개시스템"),
            ("baseUrl", BASE),
            ("listEndpoint", BASE + "/item/itemOrganListJung.json"),
            ("reportFormRootNo", REPORT_FORM_ROOT_NO),
            ("reportName", REPORT_NAME),
            ("institutionTypes", list(CORP_TYPES)),
            ("note", "공시 본문 요약표(기부금액·봉사활동 횟수)와 기부 상세 엑셀 파싱 결과를 함께 제공합니다. recipientStats는 기부내역 엑셀의 개별 기부처 행을 대표 표기로 묶어 집계한 값입니다."),
        ])),
        ("disclosurePeriod", OrderedDict([
            ("critYyyy", insts[0].get("critYyyy") if insts else None),
            ("critQuar", insts[0].get("critQuar") if insts else None),
            ("quartNa", insts[0].get("quartNa") if insts else None),
        ])),
        ("years", TARGET_YEARS),
        ("summary", summary),
        ("recipientStats", recipient_stats),
        ("institutions", insts),
    ])

    json_path = os.path.join(args.out_dir, "social_data.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))

    csv_path = os.path.join(args.out_dir, "alio_social_public_corp_5yr.csv")
    write_csv(insts, TARGET_YEARS, csv_path)

    recip_csv_path = os.path.join(args.out_dir, "alio_recipients_5yr.csv")
    write_recipient_csv(recipient_stats, TARGET_YEARS, recip_csv_path)

    LOG.info("")
    LOG.info("저장 완료")
    LOG.info("  · %s", json_path)
    LOG.info("  · %s", csv_path)
    LOG.info("  · %s", recip_csv_path)
    LOG.info("  공기업 %d개 (시장형 %d / 준시장형 %d)",
             summary["institutionCount"], summary["marketTypeCount"], summary["quasiMarketTypeCount"])
    for year in TARGET_YEARS:
        py = summary["perYear"][str(year)]
        LOG.info("  %d년: 공시 수치 %d개 기관, 기부금액 합계 %s원, 엑셀 파싱 %d개 기관, 첨부 %d건",
                 year, py["institutionsWithData"],
                 format(py["donationTotalOfficial"] or 0, ","),
                 py["parsedInstitutions"], py["attachmentCount"])
    LOG.info("  기부처 통합: %d곳, 개별 기부행 %d건 중 기부처 기재 %d건 (%s원, %s%%)",
             recipient_stats["recipientCount"], recipient_stats["rowCount"],
             recipient_stats["rowsWithRecipient"],
             format(recipient_stats["attributedAmount"], ","), recipient_stats["coveragePct"])
    for idx, r in enumerate(recipient_stats["recipients"][:10], 1):
        LOG.info("   %2d. %s — %s원 (공기업 %d개사, %d건)",
                 idx, r["name"], format(r["amount"], ","), r["corpCount"], r["count"])
    size = os.path.getsize(json_path)
    LOG.info("  social_data.json %.1f KB", size / 1024.0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
