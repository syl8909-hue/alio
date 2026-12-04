#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""데이터·CSV·HTML/CSS·ES2017 문법 통합 검증."""
import csv
import json
import os
import re
import sys

import esprima

ROOT = "."
ok = True


def check(label, cond, extra=""):
    global ok
    print(("  PASS  " if cond else "  FAIL  ") + label + (" " + str(extra) if extra else ""))
    if not cond:
        ok = False


data_path = os.path.join(ROOT, "data", "social_data.json")
data = json.load(open(data_path, encoding="utf-8"))
stats = data.get("recipientStats") or {}
recs = stats.get("recipients") or []
years = data["years"]
html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
css = open(os.path.join(ROOT, "styles.css"), encoding="utf-8").read()
js = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()

print("1) app.js ES2017 문법 검사")
try:
    esprima.parseScript(js)
    parsed = True
    err = ""
except Exception as exc:  # pragma: no cover
    parsed = False
    err = str(exc)
check("esprima(ES2017) 파싱", parsed, err)
post2017 = [p for p in ("?.", "??", "...", "**=") if p in js]
check("ES2018+ 문법 미사용", not post2017, post2017)

print("\n2) HTML id ↔ app.js 참조 일치")
html_ids = set(re.findall(r'id="([^"]+)"', html))
js_ids = set(re.findall(r"\$\('([^']+)'\)", js))
missing_ids = sorted(js_ids - html_ids)
check("app.js가 쓰는 id가 모두 HTML에 존재", not missing_ids, missing_ids)
check("탭·뷰 요소 존재",
      {"tab-inst", "tab-recipients", "view-inst", "view-recipients"} <= html_ids)
check("기부처 통계 요소 존재",
      {"rtbl", "rtbl-head", "rtbl-body", "rcard-list", "r-empty", "rq", "r-sort",
       "r-year-chips", "field-bars", "field-note", "r-stat-count", "r-stat-top1",
       "r-stat-conc", "r-stat-amount"} <= html_ids)
check("CSV 다운로드 링크 파일 존재",
      os.path.exists(os.path.join(ROOT, "data", "alio_social_public_corp_3yr.csv")) and
      os.path.exists(os.path.join(ROOT, "data", "alio_recipients_3yr.csv")))

print("\n3) CSS 클래스 일치")
classes = set()
for m in re.findall(r'class="([^"]*)"', js):
    if '+' in m:
        continue
    classes.update(m.split())
missing_cls = sorted(c for c in classes if c and ("." + c) not in css)
check("HTML/JS 클래스가 CSS에 정의", not missing_cls, missing_cls)
check("분야별 색상 클래스 6종",
      all((".field-bar." + k) in css for k in ("relief", "child", "edu", "local", "welfare", "etc")))

print("\n4) social_data.json 구조·용량")
size = os.path.getsize(data_path)
check("JSON 1~2MB 이내", 1024 * 1024 <= size <= 2 * 1024 * 1024, "%.2f MB" % (size / 1024 / 1024))
check("기관 30개사", data["summary"]["institutionCount"] == 30)
check("기부처 통계 존재", bool(recs) and stats.get("recipientCount") == len(recs),
      (stats.get("recipientCount"), len(recs)))
check("기부처 정렬(금액 내림차순)",
      all(recs[i]["amount"] >= recs[i + 1]["amount"] for i in range(len(recs) - 1)))
check("연도 배열 길이 3", all(len(r["years"]) == 3 for r in recs))
check("기부처 연도합 = 누적",
      all(sum(r["years"]) == r["amount"] for r in recs))
check("공기업별 연도합 = 기부처 연도합",
      all(sum(c["years"][i] for c in r["corps"]) == r["years"][i]
          for r in recs for i in range(3)))
check("원본 표기 합 = 누적",
      all(sum(v["amount"] for v in r["raws"]) == r["amount"] for r in recs))
check("공기업 수 = 내역 수", all(r["corpCount"] == len(r["corps"]) for r in recs))
check("기부처 누적 합 = 귀속 금액",
      sum(r["amount"] for r in recs) == stats["attributedAmount"],
      (sum(r["amount"] for r in recs), stats["attributedAmount"]))
share = sum(c["share"] for c in stats["categories"])
check("분야 비중 합 100%", abs(share - 100) < 0.2, "%.2f" % share)
check("top10 집중도 재계산 일치",
      abs(stats["top10Share"] - sum(r["amount"] for r in recs[:10]) / stats["attributedAmount"] * 100) < 0.01,
      stats["top10Share"])
check("공시 합계 대비 귀속 99% 이상", stats["coveragePct"] >= 99, stats["coveragePct"])
check("표기 통합 사례 포함",
      any(m["canonical"] == "사회복지공동모금회(사랑의열매)" and len(m["variants"]) > 3
          for m in stats["merges"]))

print("\n5) 기부처 CSV 검증")
p = os.path.join(ROOT, "data", "alio_recipients_3yr.csv")
bom = open(p, "rb").read(3)
check("UTF-8 BOM", bom == b"\xef\xbb\xbf", bom)
with open(p, encoding="utf-8-sig", newline="") as fh:
    rows = list(csv.reader(fh))
header, body = rows[0], rows[1:]
check("헤더 11열", len(header) == 11 and header[0] == "순위" and header[-1] == "원본표기", header)
check("행 수 = 기부처 수", len(body) == len(recs), (len(body), len(recs)))
check("순위 1..N", [int(r[0]) for r in body] == list(range(1, len(body) + 1)))
bad = []
for r in body:
    if len(r) != 11:
        bad.append(("cols", r[0]))
        continue
    y = [int(r[3]), int(r[4]), int(r[5])]
    if sum(y) != int(r[6]) or int(r[8]) != len(r[9].split(" | ")) or int(r[7]) < 1:
        bad.append(("calc", r[0]))
check("연도합·공기업 수 일치", not bad, bad[:5])
check("CSV 합계 = JSON 귀속액", sum(int(r[6]) for r in body) == stats["attributedAmount"])
check("1위 행 = 홍익회", body[0][1] == "홍익회" and body[0][6] == str(recs[0]["amount"]))

pc = os.path.join(ROOT, "data", "alio_social_public_corp_3yr.csv")
check("공기업 CSV BOM", open(pc, "rb").read(3) == b"\xef\xbb\xbf")
with open(pc, encoding="utf-8-sig", newline="") as fh:
    corp_rows = list(csv.reader(fh))
check("공기업 CSV 90행", len(corp_rows) - 1 == 90, len(corp_rows) - 1)
check("공기업 CSV 기부금액 합 = 공시 합계",
      sum(int(r[5]) for r in corp_rows[1:] if r[5]) == data["summary"]["grandDonationTotal3yr"])

print("\n검증 결과:", "전체 통과" if ok else "실패 있음")
sys.exit(0 if ok else 1)
