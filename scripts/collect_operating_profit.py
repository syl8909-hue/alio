#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ALIO(공공기관 경영정보 공개시스템) '34. 요약 손익계산서(또는 요약 포괄손익계산서)' 수집기
=====================================================================================
공기업군(시장형 14 + 준시장형 16) 30개사의 2021~2025년 영업이익을 수집한다.

수집 경로(로그인 없이 접근 가능한 ALIO 내부 JSON/HTML 엔드포인트)
----------------------------------------------------------------
1) 기관 목록
   POST https://www.alio.go.kr/item/itemOrganListJung.json
        {"apbaType":[], "jidtDptm":[], "area":[], "apbaId":"",
         "reportFormRootNo":"31301", "quart":""}
   -> 356개 전체 기관의 apbaId / 기관명 / 기관유형 / 최신 공시번호(disclosureNo).
      31301 = 34. 요약 손익계산서(또는 요약 포괄손익계산서).

2) 공시 본문(doc.html)
   GET https://www.alio.go.kr/item/itemReportTerm.do?apbaId=..&reportFormRootNo=31301&disclosureNo=..
   -> 응답 HTML 안의 "/upload/disclosure/...../doc.html" 을 받아 표를 파싱한다.
      본문에는 '요약 연결포괄손익계산서' / '요약 별도포괄손익계산서' 표가 있고,
      연도 열이 '2021년 결산' ~ '2025년 결산'(반기·분기 열 포함)으로 5개년이 모두 들어 있다.
      단위는 표 머리글의 '(단위: 백만원)' 등에서 읽는다.

처리 규칙
--------
- 연도 열은 '20XX년 결산'(또는 기말·연간)만 쓰고 반기·분기 열은 버린다.
- 표가 여러 개면 '연결' 표를 먼저 쓰고, 없으면 '별도' 표를 쓴다(기준을 데이터에 기록).
- 영업이익 행은 '영업이익·영업손익·영업이익(손실)'을 인식하고, 매출액(수익(매출액)·매출액·
  영업수익·사업수익)과 당기순이익(귀속분 제외)도 함께 담아 영업이익률·기부금 대비를 계산할 수 있게 한다.
- 금액은 모두 '원'으로 환산해 저장한다(백만원·천원·원 단위 자동 환산).
- 음수(영업손실)는 음수 그대로 둔다.

출력
----
- data/operating_profit_data.json   : 앱이 읽는 구조화 데이터
- data/alio_operating_profit_5yr.csv: UTF-8 BOM CSV (엑셀에서 바로 열림)

사용법
------
  python3 scripts/collect_operating_profit.py             # 30개 공기업 전체
  python3 scripts/collect_operating_profit.py --limit 3   # 앞 3개 기관만 (테스트)
  python3 scripts/collect_operating_profit.py --refresh   # 본문 캐시 무시
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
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

LOG = logging.getLogger("alio-op")

BASE = "https://www.alio.go.kr"
REPORT_FORM_ROOT_NO = "31301"          # 34. 요약 손익계산서(또는 요약 포괄손익계산서)
REPORT_NAME = "34. 요약 손익계산서(또는 요약 포괄손익계산서)"
TARGET_YEARS = [2021, 2022, 2023, 2024, 2025]
CORP_TYPES = ("공기업(시장형)", "공기업(준시장형)")
TYPE_LABEL = {"공기업(시장형)": "시장형 공기업", "공기업(준시장형)": "준시장형 공기업"}

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
CACHE_DIR = os.path.join(ROOT, ".cache", "income")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": UA,
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    "Referer": BASE + "/",
})
POLITE_DELAY = 0.25


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def http(method, url, *, retries=3, timeout=60, **kwargs):
    last = None
    for attempt in range(1, retries + 1):
        try:
            r = SESSION.request(method, url, timeout=timeout, **kwargs)
            if r.status_code == 200:
                return r
            last = RuntimeError("HTTP %s for %s" % (r.status_code, url))
        except requests.RequestException as exc:
            last = exc
        if attempt < retries:
            time.sleep(1.5 * attempt)
    raise last  # type: ignore[misc]


def sleep():
    time.sleep(POLITE_DELAY)


def fetch_organ_list():
    payload = {"apbaType": [], "jidtDptm": [], "area": [], "apbaId": "",
               "reportFormRootNo": REPORT_FORM_ROOT_NO, "quart": ""}
    r = http("POST", BASE + "/item/itemOrganListJung.json", json=payload,
             headers={"X-Requested-With": "XMLHttpRequest",
                      "Content-Type": "application/json;charset=UTF-8"})
    js = r.json()
    if js.get("status") != "success" or not js.get("data"):
        raise RuntimeError("기관 목록 응답 오류: %s" % js.get("message"))
    organs = js["data"].get("organList") or []
    LOG.info("ALIO 요약손익계산서 공시 기관 %s개 수신", len(organs))
    return organs


def filter_corps(organs):
    corps = [o for o in organs if (o.get("typeNa") or "") in CORP_TYPES]
    corps.sort(key=lambda o: (0 if o["typeNa"] == "공기업(시장형)" else 1, o.get("apbaNa") or ""))
    return corps


# --------------------------------------------------------------------------- #
# 값 파싱
# --------------------------------------------------------------------------- #
def norm(text):
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    return re.sub(r"\s+", "", text)


UNITS = [
    ("조원", 1_0000_0000_0000),
    ("억원", 1_0000_0000),
    ("백만원", 1_000_000),
    ("천원", 1_000),
    ("만원", 10_000),
    ("원", 1),
]


def parse_unit(text):
    """'(단위: 백만원)' -> ('백만원', 1000000)"""
    t = norm(text)
    for name, mult in UNITS:
        if name in t:
            return name, mult
    return None, None


def to_number(value):
    """'1,234' / '-1,234' / '(1,234)' / '1,234.5' -> float | None"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s or s in {"-", "–", ".", "N/A", "해당없음", "해당사항 없음"}:
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(",", "").replace(" ", "").replace("원", "")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        v = float(m.group(0))
    except ValueError:
        return None
    return -v if neg else v


def year_of_header(cell):
    """'2023년 결산' -> 2023 / '2023년 반기' -> None (연간값 아님)"""
    t = norm(cell)
    m = re.search(r"(20\d{2})년", t)
    if not m:
        m = re.search(r"^(20\d{2})$", t)
        if not m:
            return None
    y = int(m.group(1))
    if any(k in t for k in ("반기", "상반기", "분기", "1/4", "3/4", "2/4", "4/4", "중간")):
        return None
    if any(k in t for k in ("결산", "기말", "연간", "12월", "말")):
        return y
    # '2023년'만 있는 열도 연간으로 본다.
    if re.fullmatch(r"20\d{2}년?", t):
        return y
    return None


ROW_KEYS = {
    "op": ("영업이익", "영업손익", "영업이익(손실)", "영업손익(손실)"),
    "net": ("당기순이익", "당기순손익", "당기순이익(손실)"),
    "revenue": ("매출액", "수익(매출액)", "영업수익", "사업수익", "순매출", "매출"),
}


def classify_row(label):
    t = norm(label)
    if not t:
        return None
    if "영업이익률" in t or "영업이익율" in t:
        return None
    if "영업이익" in t or "영업손익" in t:
        return "op"
    if "당기순이익" in t or "당기순손익" in t:
        if "귀속" in t or "지배" in t or "비지배" in t:
            return None
        return "net"
    for k in ("수익(매출액)", "매출액", "영업수익", "사업수익"):
        if k in t:
            return "revenue"
    return None


# --------------------------------------------------------------------------- #
# 본문 파싱
# --------------------------------------------------------------------------- #
def cell_texts(tr):
    return [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]


def table_meta(rows):
    """표 머리글에서 표 제목·단위를 읽는다."""
    title, unit, mult = None, None, None
    for row in rows[:3]:
        joined = " ".join(row)
        if "단위" in joined:
            u, m = parse_unit(joined)
            if u:
                unit, mult = u, m
                head = joined.split("(단위")[0].split("단위")[0].strip()
                if head and not title:
                    title = head
                elif not head:
                    for cell in row:
                        if "단위" not in cell and norm(cell):
                            title = title or cell.strip()
                            break
                break
        if row and not title:
            first = norm(row[0])
            if any(k in first for k in ("손익계산서", "포괄손익", "재정운영표")):
                title = row[0].strip()
    return title, unit, mult


def parse_tables(html):
    """
    doc.html의 표를 순서대로 읽어 손익계산서 후보 표를 만든다.
    반환: [{title, unit, mult, years:{2021: {...}}, basis}]
    """
    if BeautifulSoup is None:
        raise RuntimeError("beautifulsoup4 필요")
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.find_all("table")

    out = []
    last_caption = {"title": None, "unit": None, "mult": None}
    for t in tables:
        trs = t.find_all("tr")
        rows = [cell_texts(tr) for tr in trs]
        rows = [r for r in rows if any(norm(c) for c in r)]
        if not rows:
            continue

        title, unit, mult = table_meta(rows)
        flat = norm(" ".join(" ".join(r) for r in rows))

        # 머리글 표(제목 + 단위만 있는 표)는 캡션으로만 쓴다.
        if ("단위" in " ".join(rows[0]) and len(rows) <= 2
                and not any(k in flat for k in ("영업이익", "매출액"))):
            last_caption = {"title": title or last_caption["title"],
                            "unit": unit or last_caption["unit"],
                            "mult": mult or last_caption["mult"]}
            continue

        if not any(k in flat for k in ("영업이익", "영업손익")):
            continue

        # 연도 열 찾기
        year_cols, header_idx = {}, None
        for i, row in enumerate(rows[:8]):
            cols = {}
            for j, cell in enumerate(row):
                y = year_of_header(cell)
                if y:
                    cols[y] = j
            if len(cols) >= 2:
                year_cols, header_idx = cols, i
                break
        if not year_cols:
            continue

        cap_title = title or last_caption["title"]
        cap_unit = unit or last_caption["unit"]
        cap_mult = mult or last_caption["mult"]
        if cap_mult is None:
            cap_unit, cap_mult = "백만원", 1_000_000   # 요약손익계산서 기본 단위

        years = {}
        for row in rows[header_idx + 1:]:
            if not row:
                continue
            key = classify_row(row[0])
            if key:
                for y, col in year_cols.items():
                    if col < len(row):
                        v = to_number(row[col])
                        if v is None:
                            continue
                        rec = years.setdefault(y, {})
                        if key not in rec:
                            rec[key] = int(round(v * cap_mult))
                continue
            # 검증용: 매출원가·판관비·매출액순이익률
            t = norm(row[0])
            for key2 in ("cogs", "sga", "margin"):
                label = {"cogs": "매출원가", "sga": "판관비", "margin": "매출액순이익률"}[key2]
                if t.startswith(label):
                    for y, col in year_cols.items():
                        if col < len(row):
                            v = to_number(row[col])
                            if v is not None:
                                years.setdefault(y, {})[key2] = v

        if not years:
            continue
        basis = "연결" if "연결" in norm(cap_title or "") else (
            "별도" if "별도" in norm(cap_title or "") else "단일")
        out.append({"title": cap_title, "unit": cap_unit, "mult": cap_mult,
                    "basis": basis, "years": years})
    return out


def validate_years(years, mult):
    """표 안에서 계산이 맞는지 확인한다.
    - 영업이익 = 매출액 − 매출원가 − 판관비
    - 매출액순이익률 = 당기순이익 ÷ 매출액 × 100
    """
    arith_checked, arith_bad = 0, []
    margin_checked, margin_bad = 0, []
    for y in sorted(years):
        r = years[y]
        rev, cogs, op = r.get("revenue"), r.get("cogs"), r.get("op")
        # 금융업 재무제표처럼 판관비가 '-'인 기관은 0으로 본다.
        sga = r.get("sga") or 0
        if None not in (rev, cogs, op):
            arith_checked += 1
            calc = rev - int(round(cogs * mult)) - int(round(sga * mult))
            if abs(calc - op) > max(1, abs(op) * 0.002):
                arith_bad.append(y)
        margin = r.get("margin")
        net = r.get("net")
        if margin is not None and rev and net is not None:
            margin_checked += 1
            calc = net / rev * 100
            if abs(calc - margin) > 0.2:
                margin_bad.append(y)
    return {"arithChecked": arith_checked, "arithMismatchYears": arith_bad,
            "marginChecked": margin_checked, "marginMismatchYears": margin_bad}


def pick_statement(cands):
    """연결 > 별도 > 단일, 같은 기준이면 영업이익 5개년이 가장 많이 찬 표."""
    order = {"연결": 0, "별도": 1, "단일": 2}

    def score(c):
        filled = sum(1 for y in TARGET_YEARS
                     if y in c["years"] and "op" in c["years"][y])
        return (order.get(c["basis"], 2), -filled, 0 if "손익" in norm(c["title"] or "") else 1)

    return sorted(cands, key=score)[0] if cands else None


def fetch_doc(apba_id, disclosure_no):
    term_url = "%s/item/itemReportTerm.do?apbaId=%s&reportFormRootNo=%s&disclosureNo=%s" % (
        BASE, apba_id, REPORT_FORM_ROOT_NO, disclosure_no)
    r = http("GET", term_url)
    m = re.search(r'["\'](/upload/disclosure/[^"\']+/doc\.html)["\']', r.text)
    if not m:
        return None, None, term_url
    doc_url = BASE + m.group(1)
    sleep()
    d = http("GET", doc_url)
    return d.text, doc_url, term_url


def cached_doc(apba_id, disclosure_no, refresh=False):
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = os.path.join(CACHE_DIR, "%s_%s.html" % (apba_id, disclosure_no))
    if not refresh and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    html, doc_url, _ = fetch_doc(apba_id, disclosure_no)
    if html:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html)
    return html


# --------------------------------------------------------------------------- #
# 기관 처리
# --------------------------------------------------------------------------- #
def process(organ, refresh=False):
    apba_id = organ["apbaId"]
    disclosure_no = organ.get("disclosureNo")
    rec = OrderedDict([
        ("apbaId", apba_id),
        ("name", organ.get("apbaNa") or ""),
        ("typeRaw", organ.get("typeNa") or ""),
        ("type", TYPE_LABEL.get(organ.get("typeNa"), organ.get("typeNa") or "")),
        ("typeShort", "시장형" if organ.get("typeNa") == "공기업(시장형)" else "준시장형"),
        ("ministry", organ.get("jidtNa") or ""),
        ("disclosureNo", disclosure_no),
        ("critYyyy", organ.get("critYyyy")),
        ("critQuar", organ.get("critQuar")),
        ("quartNa", organ.get("quartNa")),
        ("alioPageUrl", "%s/item/itemReportTerm.do?apbaId=%s&reportFormRootNo=%s&disclosureNo=%s"
         % (BASE, apba_id, REPORT_FORM_ROOT_NO, disclosure_no or "")),
        ("basis", None),
        ("statementTitle", None),
        ("unit", None),
        ("docUrl", None),
        ("submittedDate", None),
        ("asOfDate", None),
        ("years", OrderedDict()),
        ("validation", None),
        ("note", None),
    ])

    html = None
    if disclosure_no:
        try:
            html = cached_doc(apba_id, disclosure_no, refresh)
        except Exception as exc:
            rec["note"] = "본문 수집 실패: %s" % exc
        sleep()

    cands = parse_tables(html) if html else []
    picked = pick_statement(cands)

    if picked:
        rec["basis"] = picked["basis"]
        rec["statementTitle"] = picked["title"]
        rec["unit"] = picked["unit"]
        rec["validation"] = validate_years(picked["years"], picked["mult"])
        for y in TARGET_YEARS:
            src = picked["years"].get(y, {})
            rec["years"][str(y)] = OrderedDict([
                ("year", y),
                ("revenue", src.get("revenue")),
                ("operatingProfit", src.get("op")),
                ("netIncome", src.get("net")),
            ])
    else:
        for y in TARGET_YEARS:
            rec["years"][str(y)] = OrderedDict([
                ("year", y), ("revenue", None), ("operatingProfit", None), ("netIncome", None)])

    # 문서 메타(기준일/제출일)
    if html and BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        for tr in soup.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            for j, c in enumerate(cells):
                key = norm(c)
                if key in ("기준일", "제출일") and j + 1 < len(cells):
                    rec["asOfDate" if key == "기준일" else "submittedDate"] = cells[j + 1].strip()

    missing = [y for y in TARGET_YEARS
               if not rec["years"][str(y)]["operatingProfit"] is not None]
    if missing:
        rec["note"] = ((rec["note"] + " / ") if rec["note"] else "") + \
            "영업이익 미확인 연도: %s" % ", ".join(map(str, missing))
    return rec


# --------------------------------------------------------------------------- #
# 요약·CSV
# --------------------------------------------------------------------------- #
def build_summary(insts):
    per_year = OrderedDict()
    for y in TARGET_YEARS:
        vals = [i["years"][str(y)]["operatingProfit"] for i in insts]
        got = [v for v in vals if v is not None]
        per_year[str(y)] = OrderedDict([
            ("institutionsWithData", len(got)),
            ("operatingProfitTotal", sum(got) if got else None),
            ("surplusCount", sum(1 for v in got if v > 0)),
            ("deficitCount", sum(1 for v in got if v < 0)),
            ("revenueTotal", sum(i["years"][str(y)]["revenue"] for i in insts
                                 if i["years"][str(y)]["revenue"] is not None) or None),
        ])
    basis = Counter(i["basis"] for i in insts if i["basis"])
    return OrderedDict([
        ("institutionCount", len(insts)),
        ("marketTypeCount", sum(1 for i in insts if i["typeShort"] == "시장형")),
        ("quasiMarketTypeCount", sum(1 for i in insts if i["typeShort"] == "준시장형")),
        ("basisCounts", OrderedDict([
            ("연결", basis.get("연결", 0)),
            ("별도", basis.get("별도", 0)),
            ("단일", basis.get("단일", 0)),
        ])),
        ("validationMismatches", sum(
            len(i["validation"]["arithMismatchYears"]) + len(i["validation"]["marginMismatchYears"])
            for i in insts if i["validation"])),
        ("institutionsWithData", sum(
            1 for i in insts if any(i["years"][str(y)]["operatingProfit"] is not None
                                    for y in TARGET_YEARS))),
        ("slotsWithData", sum(
            1 for i in insts for y in TARGET_YEARS
            if i["years"][str(y)]["operatingProfit"] is not None)),
        ("perYear", per_year),
    ])


CSV_HEADER = [
    "기관유형", "기관명", "기관코드", "주무부처", "연도",
    "영업이익(원)", "매출액(원)", "영업이익률(%)", "당기순이익(원)",
    "재무제표기준", "공시단위", "ALIO 공시 링크",
]


def write_csv(insts, path):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_HEADER)
        for inst in insts:
            for y in TARGET_YEARS:
                r = inst["years"][str(y)]
                op, rev = r["operatingProfit"], r["revenue"]
                margin = ("%.2f" % (op / rev * 100)) if (op is not None and rev) else ""
                w.writerow([
                    inst["type"], inst["name"], inst["apbaId"], inst["ministry"], y,
                    "" if op is None else op,
                    "" if rev is None else rev,
                    margin,
                    "" if r["netIncome"] is None else r["netIncome"],
                    inst["basis"] or "", inst["unit"] or "", inst["alioPageUrl"],
                ])


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description="ALIO 공기업 요약손익계산서 5개년 수집")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--out-dir", default=DATA_DIR)
    args = ap.parse_args(argv)
    os.makedirs(args.out_dir, exist_ok=True)

    organs = fetch_organ_list()
    corps = filter_corps(organs)
    if args.limit:
        corps = corps[:args.limit]
    LOG.info("공기업군 %d개 기관 수집", len(corps))

    insts = []
    for idx, o in enumerate(corps, 1):
        LOG.info("[%d/%d] %s (%s)", idx, len(corps), o.get("apbaNa"), o.get("apbaId"))
        try:
            rec = process(o, refresh=args.refresh)
        except Exception as exc:
            LOG.error("  ! 실패 %s: %s", o.get("apbaNa"), exc)
            rec = None
        if rec:
            insts.append(rec)
            ops = [rec["years"][str(y)]["operatingProfit"] for y in TARGET_YEARS]
            LOG.info("  %s · %s · %s", rec["basis"], rec["unit"],
                     " / ".join("-" if v is None else format(v // 1_000_000, ",") + "백만"
                                for v in ops))
        sleep()

    # 앱 비교군(social_data.json)과 기관 목록 일치 확인
    social_path = os.path.join(ROOT, "data", "social_data.json")
    social_ids, social_names = [], {}
    if os.path.exists(social_path):
        try:
            with open(social_path, encoding="utf-8") as fh:
                sd = json.load(fh)
            social_ids = [i["apbaId"] for i in sd.get("institutions", [])]
            social_names = {i["apbaId"]: i["name"] for i in sd.get("institutions", [])}
        except Exception:
            pass
    ids = [i["apbaId"] for i in insts]
    if social_ids:
        LOG.info("비교군 일치: %s (social_data %d개 / 수집 %d개)",
                 "같음" if sorted(ids) == sorted(social_ids) else "다름",
                 len(social_ids), len(ids))

    summary = build_summary(insts)
    payload = OrderedDict([
        ("generated_at", dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")),
        ("source", OrderedDict([
            ("site", "ALIO 공공기관 경영정보 공개시스템"),
            ("baseUrl", BASE),
            ("listEndpoint", BASE + "/item/itemOrganListJung.json"),
            ("reportFormRootNo", REPORT_FORM_ROOT_NO),
            ("reportName", REPORT_NAME),
            ("institutionTypes", list(CORP_TYPES)),
            ("unit", "원"),
            ("note", "각 기관이 제출한 '34. 요약 손익계산서(또는 요약 포괄손익계산서)' 공시 본문의 "
                     "연도별(결산) 표에서 영업이익·매출액·당기순이익을 읽어 원 단위로 환산했습니다. "
                     "표가 연결·별도로 나뉜 경우 연결을 우선하고 기준을 기관별로 표기합니다. "
                     "반기·분기 열은 제외하고 결산 값만 씁니다."),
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

    json_path = os.path.join(args.out_dir, "operating_profit_data.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    csv_path = os.path.join(args.out_dir, "alio_operating_profit_5yr.csv")
    write_csv(insts, csv_path)

    LOG.info("")
    LOG.info("저장 완료: %s / %s", json_path, csv_path)
    LOG.info("기관 %d개, 영업이익 확보 %d/%d건", len(insts),
             summary["slotsWithData"], len(insts) * len(TARGET_YEARS))
    for y in TARGET_YEARS:
        py = summary["perYear"][str(y)]
        LOG.info("  %d년: %d개 기관, 합계 %s, 흑자 %d / 적자 %d", y,
                 py["institutionsWithData"],
                 "-" if py["operatingProfitTotal"] is None
                 else format(py["operatingProfitTotal"], ","),
                 py["surplusCount"], py["deficitCount"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
