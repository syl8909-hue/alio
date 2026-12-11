#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""영업이익 현황 탭 동작 검증 (quickjs + 최소 DOM 스텁)

- 5개년/3개년/단일 연도 기간 연동(요약 카드·추이·표·상세·CSV)
- 시장형/준시장형 필터, 검색, 정렬(영업이익·매출액·영업이익률·증감)
- 기관 상세 시트(5개년 손익 + 기부금 대비), 탭 전환, 데이터 없을 때 처리
"""
import json
import sys

import quickjs

ROOT = "."
data = json.load(open(ROOT + "/data/social_data.json", encoding="utf-8"))
opdata = json.load(open(ROOT + "/data/operating_profit_data.json", encoding="utf-8"))
src = open(ROOT + "/app.js", encoding="utf-8").read()

marker = "\n})();"
assert marker in src
src = src.replace(
    marker,
    "\n  window.__test = { start: start, renderAll: renderAll, render: render,"
    " renderOp: renderOp, renderOpAll: renderOpAll, renderOpSummary: renderOpSummary,"
    " renderOpTrend: renderOpTrend, opFiltered: opFiltered, opTotals: opTotals,"
    " opDelta: opDelta, opShort: opShort, openOpById: openOpById,"
    " buildOpCsv: buildOpCsv, setPeriod: setPeriod, donationOf: donationOf,"
    " state: state };"
    "\n})();",
    1,
)

DOM_STUB = r"""
var __els = {};
function makeEl(id) {
  var el = {
    id: id, innerHTML: '', textContent: '', hidden: false, value: '', className: '',
    style: {}, attrs: {}, _listeners: {},
    classList: {
      _s: {},
      toggle: function (c, on) { this._s[c] = (on === undefined ? !this._s[c] : !!on); },
      add: function (c) { this._s[c] = true; },
      remove: function (c) { this._s[c] = false; },
      contains: function (c) { return !!this._s[c]; }
    },
    setAttribute: function (k, v) { this.attrs[k] = v; },
    getAttribute: function (k) { return this.attrs[k]; },
    addEventListener: function (t, f) { (this._listeners[t] = this._listeners[t] || []).push(f); },
    querySelectorAll: function () { return []; },
    querySelector: function () { return null; },
    closest: function () { return null; },
    focus: function () {}
  };
  __els[id] = el;
  return el;
}
var document = {
  readyState: 'complete',
  body: { style: {} },
  activeElement: null,
  getElementById: function (id) { return __els[id] || makeEl(id); },
  querySelector: function () { return { focus: function () {} }; },
  querySelectorAll: function () { return []; },
  addEventListener: function () {},
  createElement: function () { return makeEl('_tmp'); }
};
var window = { fetch: null };
function setTimeout(fn) { fn(); return 1; }
function clearTimeout() {}
"""

HARNESS = r"""
var T = window.__test;
T.start(__DATA__, __OP__);
var out = {};

function rows(id) { return (__els[id].innerHTML.match(/<tr class="row"/g) || []).length; }
function cards(id) { return (__els[id].innerHTML.match(/<article class="card"/g) || []).length; }
function count(html, re) { return (html.match(re) || []).length; }
function firstOp() { return (__els['optbl-body'].innerHTML.match(/data-opid="([^"]+)"/) || [])[1]; }

/* 기본: 2021~2025 */
out.period = T.state.period;
out.total = __els['op-stat-total'].innerHTML;
out.totalLabel = __els['op-stat-total-label'].textContent;
out.totalSub = __els['op-stat-total-sub'].textContent;
out.countCard = __els['op-stat-count'].innerHTML;
out.countSub = __els['op-stat-count-sub'].textContent;
out.margin = __els['op-stat-margin'].innerHTML;
out.marginSub = __els['op-stat-margin-sub'].textContent;
out.worstLabel = __els['op-stat-worst-label'].textContent;
out.worst = __els['op-stat-worst'].textContent;
out.worstSub = __els['op-stat-worst-sub'].textContent;
out.trendCols = count(__els['op-trend'].innerHTML, /trend-col/g);
out.trendSub = __els['op-trend-sub'].textContent;
out.negBars = count(__els['op-trend'].innerHTML, /trend-bar neg/g);
out.head = __els['optbl-head'].innerHTML;
out.rowsAll = rows('optbl-body');
out.cardsAll = cards('opcard-list');
out.firstCardRows = count(__els['opcard-list'].innerHTML.split('</article>')[0], /class="year-row"/g);
out.resultCount = __els['op-result-count'].textContent;
out.resultSub = __els['op-result-sub'].textContent;
out.firstOp = firstOp();
out.source = __els['op-source-line'].textContent;

/* 필터·검색 */
T.state.opType = '시장형'; T.renderOp();
out.rowsMarket = rows('optbl-body');
out.cardsMarket = cards('opcard-list');
T.state.opType = '준시장형'; T.renderOp();
out.rowsQuasi = rows('optbl-body');
T.state.opType = '전체'; T.state.opq = '한국전력'; T.renderOp();
out.rowsSearch = rows('optbl-body');
T.state.opq = '';

/* 정렬 */
T.state.opSort = 'op-asc'; T.renderOp();
out.firstAsc = firstOp();
T.state.opSort = 'margin-desc'; T.renderOp();
out.firstMargin = firstOp();
T.state.opSort = 'growth-desc'; T.renderOp();
out.firstGrowth = firstOp();
T.state.opSort = 'revenue-desc'; T.renderOp();
out.firstRevenue = firstOp();
T.state.opSort = 'op-desc'; T.renderOp();

/* 상세 시트 */
T.openOpById('C0247');
var sheet = __els['sheet-body'].innerHTML;
out.sheetTitle = (sheet.match(/<h3 id="sheet-title">([^<]+)<\/h3>/) || [])[1];
out.sheetCells = count(sheet, /class="s-cell"/g);
out.sheetRows = count(sheet, /<tr><td>20\d{2}<\/td>/g);
out.sheetHasDonation = sheet.indexOf('기부금</th>') > -1;
out.sheetHasRatio = sheet.indexOf('기부금/영업이익') > -1;
out.sheetHasBasis = sheet.indexOf('연결') > -1;
out.sheetHasLink = sheet.indexOf('요약 손익계산서 공시 보기') > -1;
out.sheetHas2025 = sheet.indexOf('13,490,557,000,000') > -1;
out.sheetHidden = __els['sheet'].hidden;
out.donation2025 = T.donationOf('C0247', 2025);
out.donationMissing = T.donationOf('XXXX', 2025);

/* 단일 연도: 2025 */
T.setPeriod('2025');
out.p25total = __els['op-stat-total'].innerHTML;
out.p25totalSub = __els['op-stat-total-sub'].textContent;
out.p25count = __els['op-stat-count'].innerHTML;
out.p25trend = count(__els['op-trend'].innerHTML, /trend-col/g);
out.p25head = __els['optbl-head'].innerHTML;
out.p25rows = rows('optbl-body');
out.p25first = firstOp();
out.p25sheetCells = 0;
T.openOpById('C0247');
out.p25sheetCells = count(__els['sheet-body'].innerHTML, /class="s-cell"/g);
out.p25sheetRows = count(__els['sheet-body'].innerHTML, /<tr><td>20\d{2}<\/td>/g);
out.p25delta = (__els['optbl-body'].innerHTML.match(/data-opid="C0247"[\s\S]*?delta-(?:up|down)">([^<]+)</) || [])[1];

/* 3개년 */
T.setPeriod('2023-2025');
out.p3total = __els['op-stat-total'].innerHTML;
out.p3trend = count(__els['op-trend'].innerHTML, /trend-col/g);
out.p3head = __els['optbl-head'].innerHTML;
out.p3rows = rows('optbl-body');

/* CSV */
T.setPeriod('2021-2025');
var csv = T.buildOpCsv().split('\r\n');
out.csvHeader = csv[0];
out.csvRows = csv.length;
T.setPeriod('2024');
var csv1 = T.buildOpCsv().split('\r\n');
out.csvSingleRows = csv1.length;
out.csvSingleYear = csv1[1].split(',')[4];

/* 탭 전환 */
T.state.switchTab('op');
out.tabOpHidden = __els['view-op'].hidden;
out.tabInstHidden2 = __els['view-inst'].hidden;
T.state.switchTab('inst');
out.tabBack = __els['view-op'].hidden;

JSON.stringify(out);
"""

ctx = quickjs.Context()
ctx.eval(DOM_STUB)
ctx.eval("var __DATA__ = " + json.dumps(data, ensure_ascii=False) + ";")
ctx.eval("var __OP__ = " + json.dumps(opdata, ensure_ascii=False) + ";")
ctx.eval(src)
res = json.loads(ctx.eval(HARNESS))

ok = True


def check(label, cond, extra=""):
    global ok
    print(("  PASS  " if cond else "  FAIL  ") + label + (" " + str(extra) if extra else ""))
    if not cond:
        ok = False


Y = [2021, 2022, 2023, 2024, 2025]
insts = opdata["institutions"]
by_id = {i["apbaId"]: i for i in insts}


def op_short(n):
    """app.js opShort와 같은 규칙."""
    sign = "-" if n < 0 else ""
    a = abs(n)
    if a >= 1e12:
        jo = a // 1e12
        eok = int(round((a % 1e12) / 1e8))
        return sign + format(int(jo), ",") + "조" + (format(eok, ",") + "억" if eok else "")
    if a >= 1e8:
        return sign + format(int(round(a / 1e8)), ",") + "억"
    return sign + format(int(a), ",")


def period_roll(ys):
    op = sum(sum(i["years"][str(y)]["operatingProfit"] for y in ys) for i in insts)
    rev = sum(sum(i["years"][str(y)]["revenue"] for y in ys) for i in insts)
    sums = [(sum(i["years"][str(y)]["operatingProfit"] for y in ys), i) for i in insts]
    pos = sum(1 for v, i in sums if v > 0)
    neg = sum(1 for v, i in sums if v < 0)
    worst = min(sums, key=lambda t: t[0])
    best = max(sums, key=lambda t: t[0])
    return {"op": op, "rev": rev, "pos": pos, "neg": neg, "worst": worst, "best": best,
            "margin": op / rev * 100}


r5 = period_roll(Y)
r25 = period_roll([2025])
r3 = period_roll([2023, 2024, 2025])


def num_clip(n):
    return format(n, ",")


print("영업이익 현황 탭 렌더 검증")

print("\n[기본 2021~2025]")
check("기본 기간 2021-2025", res["period"] == "2021-2025", res["period"])
check("합계 카드 라벨 5개년", "5개년" in res["totalLabel"], res["totalLabel"])
check("합계 카드 값", res["total"] == "<small>" + op_short(r5["op"]) + "</small>원", res["total"])
check("합계 부제(원 단위·개사)",
      "{:,}원".format(r5["op"]) in res["totalSub"] and "30개사" in res["totalSub"], res["totalSub"])
check("흑자/적자 카드", res["countCard"] == "<small>%d</small> / %d" % (r5["pos"], r5["neg"]),
      res["countCard"])
check("흑자/적자 부제", "흑자 %d개사" % r5["pos"] in res["countSub"], res["countSub"])
check("영업이익률 카드", res["margin"] == "%.1f<small>%%</small>" % r5["margin"], res["margin"])
check("영업이익률 부제(매출액)", op_short(r5["rev"]) + "원" in res["marginSub"], res["marginSub"])
check("최대 적자 카드 라벨", res["worstLabel"] == "최대 적자 기업", res["worstLabel"])
check("최대 적자 기업 = 한국전력공사", res["worst"] == r5["worst"][1]["name"], res["worst"])
check("최대 적자 금액", "{:,}원".format(r5["worst"][0]) in res["worstSub"], res["worstSub"])
check("추이 5개 연도", res["trendCols"] == 5, res["trendCols"])
check("적자 연도 막대 표시(2022·2023)", res["negBars"] == 2, res["negBars"])
check("추이 부제(연도별 흑자/적자)", "2021년 18개사 흑자" in res["trendSub"] and
      "2025년 25개사 흑자" in res["trendSub"], res["trendSub"])
check("표 30행·카드 30개", res["rowsAll"] == 30 and res["cardsAll"] == 30,
      (res["rowsAll"], res["cardsAll"]))
check("카드 연도행 5개", res["firstCardRows"] == 5, res["firstCardRows"])
check("5개년 표 헤더", all(k in res["head"] for k in ("2021", "2025", "5년 합계", "기간 증감", "기준")),
      res["head"])
check("영업이익 높은순 1위 = 한국가스공사", res["firstOp"] == "C0147", res["firstOp"])
check("결과 문구", res["resultCount"] == "30개 기관", res["resultCount"])
check("출처 문구(34. 요약 손익계산서)", "요약 손익계산서" in res["source"] and "31301" not in res["source"],
      res["source"])
check("시장형 필터 14", res["rowsMarket"] == 14 and res["cardsMarket"] == 14,
      (res["rowsMarket"], res["cardsMarket"]))
check("준시장형 필터 16", res["rowsQuasi"] == 16, res["rowsQuasi"])
check("검색 '한국전력' = 2건", res["rowsSearch"] == 2, res["rowsSearch"])
check("영업이익 낮은순 1위 = 한국전력공사", res["firstAsc"] == "C0247", res["firstAsc"])
check("영업이익률순 1위 = 한국석유공사", res["firstMargin"] == "C0214", res["firstMargin"])
check("증감순 1위 = 한국전력공사", res["firstGrowth"] == "C0247", res["firstGrowth"])
check("매출액순 1위 = 한국전력공사", res["firstRevenue"] == "C0247", res["firstRevenue"])

print("\n[기관 상세 시트]")
check("시트 제목", res["sheetTitle"] == "한국전력공사", res["sheetTitle"])
check("시트 5개년 셀", res["sheetCells"] == 5, res["sheetCells"])
check("시트 연도별 5행", res["sheetRows"] == 5, res["sheetRows"])
check("시트 기부금 열", res["sheetHasDonation"] and res["sheetHasRatio"])
check("시트 재무제표 기준 표시", res["sheetHasBasis"])
check("시트 공시 원문 링크", res["sheetHasLink"])
check("시트 2025 영업이익 값", res["sheetHas2025"])
check("시트 열림", res["sheetHidden"] is False)
check("기부금 결합(한국전력 2025)",
      res["donation2025"] == by_id["C0247"] and True or res["donation2025"] ==
      [i for i in data["institutions"] if i["apbaId"] == "C0247"][0]["years"]["2025"]["donationOfficial"],
      res["donation2025"])
check("없는 기관 기부금 = null", res["donationMissing"] is None)

print("\n[기간 선택: 2025년]")
check("2025 합계 카드", res["p25total"] == "<small>" + op_short(r25["op"]) + "</small>원", res["p25total"])
check("2025 합계 부제", "{:,}원".format(r25["op"]) in res["p25totalSub"], res["p25totalSub"])
check("2025 흑자/적자", res["p25count"] == "<small>%d</small> / %d" % (r25["pos"], r25["neg"]),
      res["p25count"])
check("2025 추이 1개", res["p25trend"] == 1, res["p25trend"])
check("2025 단일 연도 헤더", all(k in res["p25head"] for k in
      ("2025 영업이익", "영업이익률", "매출액", "전년 대비")), res["p25head"])
check("2025 표 30행", res["p25rows"] == 30, res["p25rows"])
check("2025 1위 = 한국전력공사", res["p25first"] == "C0247", res["p25first"])
check("2025 상세 시트도 5개년", res["p25sheetCells"] == 5 and res["p25sheetRows"] == 5,
      (res["p25sheetCells"], res["p25sheetRows"]))
check("한국전력 2025 전년 대비 ▲61.3%", res["p25delta"] == "▲ 61.3%", res["p25delta"])

print("\n[기간 선택: 2023~2025]")
check("3개년 합계", res["p3total"] == "<small>" + op_short(r3["op"]) + "</small>원", res["p3total"])
check("3개년 추이 3개", res["p3trend"] == 3, res["p3trend"])
check("3개년 헤더", "3년 합계" in res["p3head"] and "2023" in res["p3head"], res["p3head"])
check("3개년 표 30행", res["p3rows"] == 30, res["p3rows"])

print("\n[CSV 기간 연동]")
check("CSV 헤더 12열", len(res["csvHeader"].split(",")) == 12 and
      res["csvHeader"].startswith("기관유형,기관명,기관코드,주무부처,연도,영업이익(원)"),
      res["csvHeader"])
check("5개년 CSV 150행", res["csvRows"] == 1 + 150 + 1, res["csvRows"])
check("2024년 CSV 30행", res["csvSingleRows"] == 1 + 30 + 1, res["csvSingleRows"])
check("2024년 CSV 연도 열", res["csvSingleYear"] == "2024", res["csvSingleYear"])

print("\n[탭 전환]")
check("영업이익 탭 보임", res["tabOpHidden"] is False and res["tabInstHidden2"] is True)
check("기관 탭 복귀 시 영업이익 숨김", res["tabBack"] is True)

print("\n[영업이익 데이터가 없을 때]")
ctx2 = quickjs.Context()
ctx2.eval(DOM_STUB)
ctx2.eval("var __DATA__ = " + json.dumps(data, ensure_ascii=False) + ";")
ctx2.eval(src)
ctx2.eval("window.__test.start(__DATA__);")
check("데이터 없으면 영업이익 탭 숨김", ctx2.eval("document.getElementById('tab-op').hidden") is True)
check("기존 탭은 그대로", ctx2.eval("document.getElementById('tab-inst').hidden") is False and
      ctx2.eval("document.getElementById('view-inst').hidden") is False)
check("안내 문구 표시",
      ctx2.eval("document.getElementById('op-error').textContent").find("operating_profit_data.json") > -1)

print("\n검증 결과:", "전체 통과" if ok else "실패 있음")
sys.exit(0 if ok else 1)
