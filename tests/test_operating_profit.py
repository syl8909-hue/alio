#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""영업이익 5개년(2021~2025) 데이터·CSV 검증.

- 30개 공기업(시장형 14·준시장형 16) × 5개년 = 150건 수집 여부
- 공시 표 안에서의 계산 정합성(영업이익 = 매출액 − 매출원가 − 판관비)
- 요약·합계 재계산 일치, 기부금 데이터와의 결합 가능성
- 외부에 공개된 실제 수치(한국전력·인천공항·공항공사)와 대조
"""
import csv
import json
import os
import sys

ROOT = "."
YEARS = [2021, 2022, 2023, 2024, 2025]
ok = True


def check(label, cond, extra=""):
    global ok
    print(("  PASS  " if cond else "  FAIL  ") + label + (" " + str(extra) if extra else ""))
    if not cond:
        ok = False


op_path = os.path.join(ROOT, "data", "operating_profit_data.json")
data = json.load(open(op_path, encoding="utf-8"))
social = json.load(open(os.path.join(ROOT, "data", "social_data.json"), encoding="utf-8"))
insts = data["institutions"]
summary = data["summary"]
per = summary["perYear"]
by_id = {i["apbaId"]: i for i in insts}
by_name = {i["name"]: i for i in insts}

print("1) 수집 범위·구조")
check("연도 2021~2025", data["years"] == YEARS, data["years"])
check("기관 30개사", len(insts) == 30, len(insts))
check("시장형 14 · 준시장형 16",
      summary["marketTypeCount"] == 14 and summary["quasiMarketTypeCount"] == 16,
      (summary["marketTypeCount"], summary["quasiMarketTypeCount"]))
check("사회공헌 앱과 같은 비교군(기관코드 30개 일치)",
      sorted(by_id) == sorted(i["apbaId"] for i in social["institutions"]),
      len(set(by_id) ^ {i["apbaId"] for i in social["institutions"]}))
check("기관명도 사회공헌 데이터와 일치",
      {i["apbaId"]: i["name"] for i in insts} ==
      {i["apbaId"]: i["name"] for i in social["institutions"]})
check("공시 항목 = 34. 요약 손익계산서(31301)",
      data["source"]["reportFormRootNo"] == "31301" and "손익계산서" in data["source"]["reportName"])
check("금액 단위 원 환산", data["source"]["unit"] == "원")
check("기준 공시 = 2026년 1분기(2025년 결산)",
      data["disclosurePeriod"]["critYyyy"] == "2026", data["disclosurePeriod"])

print("\n2) 30개사 × 5년 수집")
slots = [(i["name"], y) for i in insts for y in YEARS]
have_op = [(n, y) for (n, y) in slots if by_name[n]["years"][str(y)]["operatingProfit"] is not None]
have_rev = [(n, y) for (n, y) in slots if by_name[n]["years"][str(y)]["revenue"] is not None]
have_net = [(n, y) for (n, y) in slots if by_name[n]["years"][str(y)]["netIncome"] is not None]
check("영업이익 150/150건", len(have_op) == 150, len(have_op))
check("매출액 150/150건", len(have_rev) == 150, len(have_rev))
check("당기순이익 150/150건", len(have_net) == 150, len(have_net))
check("요약 슬롯 수 150", summary["slotsWithData"] == 150, summary["slotsWithData"])
check("기관별 5개년 모두 존재",
      all(len([y for y in YEARS if i["years"][str(y)]["operatingProfit"] is not None]) == 5
          for i in insts))

print("\n3) 재무제표 기준·검증")
basis = summary["basisCounts"]
check("기준 합계 30", sum(basis.values()) == 30, basis)
check("연결 25 · 단일 5 (별도 단독 표기 없음)",
      basis["연결"] == 25 and basis["단일"] == 5 and basis["별도"] == 0, basis)
check("표 내부 계산 검증 불일치 0건", summary["validationMismatches"] == 0,
      summary["validationMismatches"])
check("기관별 계산 검증 4개년 이상",
      all(i["validation"] and i["validation"]["arithChecked"] >= 4 for i in insts),
      [(i["name"], i["validation"]["arithChecked"]) for i in insts
       if not i["validation"] or i["validation"]["arithChecked"] < 4])
check("검증 불일치 연도 없음",
      all(not i["validation"]["arithMismatchYears"] and not i["validation"]["marginMismatchYears"]
          for i in insts))
check("표 제목·공시 링크 보존",
      all(i["statementTitle"] and i["alioPageUrl"].startswith("https://www.alio.go.kr/")
          for i in insts))

print("\n4) 연도별 합계·흑자/적자")
for y in YEARS:
    vals = [i["years"][str(y)]["operatingProfit"] for i in insts]
    got = per[str(y)]
    check("%d년 합계 재계산 일치" % y, sum(vals) == got["operatingProfitTotal"],
          (sum(vals), got["operatingProfitTotal"]))
    check("%d년 흑자+적자 = 수집 기관" % y,
          got["surplusCount"] + got["deficitCount"] == got["institutionsWithData"])
    check("%d년 흑자/적자 수 재계산 일치" % y,
          got["surplusCount"] == sum(1 for v in vals if v > 0) and
          got["deficitCount"] == sum(1 for v in vals if v < 0),
          (got["surplusCount"], sum(1 for v in vals if v > 0)))
    check("%d년 매출액 합계 재계산 일치" % y,
          got["revenueTotal"] == sum(i["years"][str(y)]["revenue"] for i in insts))
check("2022년 공기업 영업손실 합계 -25조 62억",
      per["2022"]["operatingProfitTotal"] == -25_006_264_000_000,
      per["2022"]["operatingProfitTotal"])
check("2025년 공기업 영업이익 합계 25조 4,118억",
      per["2025"]["operatingProfitTotal"] == 25_411_874_000_000,
      per["2025"]["operatingProfitTotal"])
check("5개년 누적 영업이익 18조 5,510억",
      sum(per[str(y)]["operatingProfitTotal"] for y in YEARS) == 18_551_095_000_000)

print("\n5) 외부 공개 수치 대조")
check("한국전력 2025 영업이익 13조 4,906억",
      by_name["한국전력공사"]["years"]["2025"]["operatingProfit"] == 13_490_557_000_000,
      by_name["한국전력공사"]["years"]["2025"]["operatingProfit"])
check("한국전력 2022 영업손실 32조 6,552억",
      by_name["한국전력공사"]["years"]["2022"]["operatingProfit"] == -32_655_153_000_000)
check("한국전력 2024 영업이익 8조 3,647억",
      by_name["한국전력공사"]["years"]["2024"]["operatingProfit"] == 8_364_710_000_000)
check("한국전력 2025 매출액 97조 4,293억",
      by_name["한국전력공사"]["years"]["2025"]["revenue"] == 97_429_346_000_000,
      by_name["한국전력공사"]["years"]["2025"]["revenue"])
check("인천국제공항공사 2025 영업이익 8,811억",
      by_name["인천국제공항공사"]["years"]["2025"]["operatingProfit"] == 881_103_000_000)
check("인천국제공항공사 2025 매출액 3조 672억",
      by_name["인천국제공항공사"]["years"]["2025"]["revenue"] == 3_067_178_000_000,
      by_name["인천국제공항공사"]["years"]["2025"]["revenue"])
check("한국공항공사 2025 영업손실 187억",
      by_name["한국공항공사"]["years"]["2025"]["operatingProfit"] == -18_704_000_000)
check("한국가스공사 5개년 누적 10조 3,610억",
      sum(by_name["한국가스공사"]["years"][str(y)]["operatingProfit"] for y in YEARS)
      == 10_361_054_000_000)

print("\n6) 기부금 결합(기부금 대비 영업이익)")
don = {i["apbaId"]: i for i in social["institutions"]}
pairs = [(i["apbaId"], y) for i in insts for y in YEARS
         if i["years"][str(y)]["operatingProfit"] is not None
         and don[i["apbaId"]]["years"][str(y)]["donationOfficial"] is not None]
check("영업이익·기부금 동시 보유 150건", len(pairs) == 150, len(pairs))
check("영업이익·매출액 부호·규모 이상치 없음",
      all(abs(i["years"][str(y)]["operatingProfit"]) < abs(i["years"][str(y)]["revenue"]) * 10
          for i in insts for y in YEARS
          if i["years"][str(y)]["revenue"]))

print("\n7) CSV")
p = os.path.join(ROOT, "data", "alio_operating_profit_5yr.csv")
check("CSV 존재", os.path.exists(p))
check("UTF-8 BOM", open(p, "rb").read(3) == b"\xef\xbb\xbf")
with open(p, encoding="utf-8-sig", newline="") as fh:
    rows = list(csv.reader(fh))
header, body = rows[0], rows[1:]
check("헤더 12열", len(header) == 12 and header[0] == "기관유형" and header[5] == "영업이익(원)", header)
check("CSV 150행", len(body) == 150, len(body))
check("CSV 연도 2021~2025", sorted({int(r[4]) for r in body}) == YEARS)
check("CSV 영업이익 합 = JSON 연도 합계",
      sum(int(r[5]) for r in body) == sum(per[str(y)]["operatingProfitTotal"] for y in YEARS))
bad = []
for r in body:
    op, rev, margin = int(r[5]), int(r[6]), r[7]
    if rev == 0:
        bad.append((r[1], r[4], "rev0"))
        continue
    calc = "%.2f" % (op / rev * 100)
    if calc != margin:
        bad.append((r[1], r[4], margin, calc))
check("CSV 영업이익률 재계산 일치", not bad, bad[:3])
check("CSV 음수(영업손실) 표기", any(int(r[5]) < 0 for r in body))
check("CSV 기관코드 30종", len({r[2] for r in body}) == 30)

print("\n검증 결과:", "전체 통과" if ok else "실패 있음")
sys.exit(0 if ok else 1)
