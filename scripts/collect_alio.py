#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ALIO(공공기관 경영정보 공개시스템) '24. 사회공헌 활동' 수집기
================================================================
공기업군(시장형 공기업 + 준시장형 공기업)의 최근 3개년(2023·2024·2025)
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
- data/social_data.json                 : 앱이 읽는 구조화 데이터
- data/alio_social_public_corp_3yr.csv  : UTF-8 BOM CSV (엑셀에서 바로 열림)

사용법
------
  python3 scripts/collect_alio.py                # 전체 수집 (30개 공기업)
  python3 scripts/collect_alio.py --limit 3      # 앞 3개 기관만 (테스트)
  python3 scripts/collect_alio.py --no-parse     # 첨부파일 다운로드/파싱 생략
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
TARGET_YEARS = [2023, 2024, 2025]
CORP_TYPES = ("공기업(시장형)", "공기업(준시장형)")
TYPE_LABEL = {"공기업(시장형)": "시장형 공기업", "공기업(준시장형)": "준시장형 공기업"}

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")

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


def _date_str(value):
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


def _collect_sheet(rows, header):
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
        date = _date_str(row[date_col]) if (date_col is not None and date_col < len(row)) else None
        recipient = None
        if rec_col is not None and rec_col < len(row) and row[rec_col] not in (None, ""):
            recipient = str(row[rec_col]).strip()
        details.append({"amount": amount, "date": date, "recipient": recipient})
    return details, subtotal


def parse_donation_workbook(blob, ext, official_hint=None):
    """
    기부 상세 엑셀을 파싱해 요약 dict 반환. 실패 시 None.

    - 날짜 열이 있는 시트(상세 내역)를 우선 사용하고, 없으면 수령인 열만 있는 시트를 쓴다.
      (수령인별 집계 시트를 상세 내역과 함께 더해 이중 계산되는 것을 막는다.)
    - '계/합계/소계' 행은 합계값으로만 쓰고 더하지 않는다.
    - 합계 행이 라벨 없이 금액만 있는 경우(예: 마지막 행)를 대비해,
      공시 본문의 공식 금액(official_hint)과 합이 맞지 않으면
      날짜·수령인이 없는 행 중 차액과 같은 금액 한 건을 합계 행으로 보고 제외한다.
    """
    try:
        sheets = list(_rows_xlrd(blob) if ext == "xls" else _rows_openpyxl(blob))
    except Exception as exc:
        LOG.warning("    ! 엑셀 열기 실패(%s): %s", ext, exc)
        return None

    candidates = []
    for sheet_name, rows in sheets:
        header = _find_header(rows)
        if header:
            candidates.append((sheet_name, rows, header))

    if not candidates:
        return None

    with_date = [c for c in candidates if c[2][2] is not None]
    use = with_date if with_date else candidates

    details = []
    subtotal = None
    used_sheets = []
    for sheet_name, rows, header in use:
        d, s = _collect_sheet(rows, header)
        if not d and s is None:
            continue
        details.extend(d)
        used_sheets.append(sheet_name)
        if subtotal is None and s is not None:
            subtotal = s

    if not details and subtotal is None:
        return None

    dropped = None
    total = sum(r["amount"] for r in details)

    # 금액만 있는 합계 행 보정
    if official_hint:
        diff = total - official_hint
        if diff > 0:
            idxs = [i for i, r in enumerate(details)
                    if r["amount"] == diff and not r["date"] and not r["recipient"]]
            if idxs:
                dropped = details.pop(idxs[-1])
                total = sum(r["amount"] for r in details)
                if subtotal is None:
                    subtotal = diff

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
        "sheets": used_sheets,
        "dropped_total_row": dropped,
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
                blob = http("GET", file_url(donation_f, disclosure_no)).content
                parsed = parse_donation_workbook(blob, donation_f["ext"], y["donationOfficial"])
                sleep()
                if parsed:
                    parsed.pop("dropped_total_row", None)
                    file_total = parsed.get("official_total") or parsed["computed_total"]
                    parsed["fileTotal"] = file_total
                    if y["donationOfficial"] is None:
                        parsed["matchOfficial"] = None
                        parsed["note"] = None
                    else:
                        tol = max(1, round(abs(y["donationOfficial"]) * 0.001))
                        parsed["matchOfficial"] = abs(file_total - y["donationOfficial"]) <= tol
                        parsed["note"] = None if parsed["matchOfficial"] else (
                            "첨부파일 합계(%s원)와 공시 금액(%s원)이 %s원 다름"
                            % (format(file_total, ","), format(y["donationOfficial"], ","),
                               format(file_total - y["donationOfficial"], ",")))
                    y["parsed"] = parsed
                    LOG.info("    · %s %d년 기부 %s건 / %s원 (공시 %s원)",
                             name, year, parsed["count"],
                             format(parsed.get("official_total") or parsed["computed_total"], ","),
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
        ("grandDonationTotal3yr", grand),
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
# main
# --------------------------------------------------------------------------- #
def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description="ALIO 공기업 사회공헌 3개년 수집")
    ap.add_argument("--limit", type=int, default=0, help="앞 N개 기관만 수집 (테스트용)")
    ap.add_argument("--no-parse", action="store_true", help="첨부파일 다운로드/파싱 생략")
    ap.add_argument("--out-dir", default=DATA_DIR)
    args = ap.parse_args(argv)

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
    payload = OrderedDict([
        ("generated_at", dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")),
        ("source", OrderedDict([
            ("site", "ALIO 공공기관 경영정보 공개시스템"),
            ("baseUrl", BASE),
            ("listEndpoint", BASE + "/item/itemOrganListJung.json"),
            ("reportFormRootNo", REPORT_FORM_ROOT_NO),
            ("reportName", REPORT_NAME),
            ("institutionTypes", list(CORP_TYPES)),
            ("note", "공시 본문 요약표(기부금액·봉사활동 횟수)와 기부 상세 엑셀 파싱 결과를 함께 제공합니다."),
        ])),
        ("disclosurePeriod", OrderedDict([
            ("critYyyy", insts[0].get("critYyyy") if insts else None),
            ("critQuar", insts[0].get("critQuar") if insts else None),
            ("quartNa", insts[0].get("quartNa") if insts else None),
        ])),
        ("years", TARGET_YEARS),
        ("summary", summary),
        ("institutions", insts),
    ])

    json_path = os.path.join(args.out_dir, "social_data.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)

    csv_path = os.path.join(args.out_dir, "alio_social_public_corp_3yr.csv")
    write_csv(insts, TARGET_YEARS, csv_path)

    LOG.info("")
    LOG.info("저장 완료")
    LOG.info("  · %s", json_path)
    LOG.info("  · %s", csv_path)
    LOG.info("  공기업 %d개 (시장형 %d / 준시장형 %d)",
             summary["institutionCount"], summary["marketTypeCount"], summary["quasiMarketTypeCount"])
    for year in TARGET_YEARS:
        py = summary["perYear"][str(year)]
        LOG.info("  %d년: 공시 수치 %d개 기관, 기부금액 합계 %s원, 엑셀 파싱 %d개 기관, 첨부 %d건",
                 year, py["institutionsWithData"],
                 format(py["donationTotalOfficial"] or 0, ","),
                 py["parsedInstitutions"], py["attachmentCount"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
