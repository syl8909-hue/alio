#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""app.js 동작 검증 (quickjs + 최소 DOM 스텁)
- 5개년(2021~2025) 기관별 현황·기부처 통계
- 기간 선택(2021~2025 / 2023~2025 / 단일 연도) 연동
- 상세 시트, 기간별 CSV 생성
"""
import json
import sys

import quickjs

ROOT = "."
data = json.load(open(ROOT + "/data/social_data.json", encoding="utf-8"))
src = open(ROOT + "/app.js", encoding="utf-8").read()

# 테스트용으로 내부 함수 노출 (배포 파일은 그대로 둔다)
marker = "\n})();"
assert marker in src
src = src.replace(
    marker,
    "\n  window.__test = { start: start, render: render, renderAll: renderAll,"
    " filtered: filtered, state: state, openById: openById,"
    " renderRecipients: renderRecipients, renderRecipientSummary: renderRecipientSummary,"
    " renderFieldBars: renderFieldBars, openRecipient: openRecipient,"
    " buildCorpCsv: buildCorpCsv, buildRecipientCsv: buildRecipientCsv,"
    " setPeriod: setPeriod, periodCategories: periodCategories };"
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
T.start(__DATA__);
var out = {};

function rows(id) { return (__els[id].innerHTML.match(/<tr class="row"/g) || []).length; }
function cards(id) { return (__els[id].innerHTML.match(/<article class="card"/g) || []).length; }
function count(html, re) { return (html.match(re) || []).length; }
function firstRec() { return (__els['rtbl-body'].innerHTML.match(/data-rname="([^"]+)"/) || [])[1]; }

/* ---------- 기본: 2021~2025 (5개년) ---------- */
out.period = T.state.period;
out.statTotal = __els['stat-total'].innerHTML;
out.statTotalSub = __els['stat-total-sub'].textContent;
out.statTotalLabel = __els['stat-total-label'].textContent;
out.statInst = __els['stat-inst'].textContent;
out.statCovered = __els['stat-covered'].textContent;
out.statCoveredSub = __els['stat-covered-sub'].textContent;
out.statParsed = __els['stat-parsed'].textContent;
out.trendCols = count(__els['trend'].innerHTML, /trend-col/g);
out.rowsAll = rows('tbl-body');
out.cardsAll = cards('card-list');
out.resultCount = __els['result-count'].textContent;
out.headAll = __els['tbl-head'].innerHTML;
out.firstCardRows = count(__els['card-list'].innerHTML.split('</article>')[0], /class="year-row"/g);

/* 필터 */
T.state.type = '시장형';
T.render();
out.rowsMarket = rows('tbl-body');
out.cardsMarket = cards('card-list');
T.state.type = '준시장형';
T.render();
out.rowsQuasi = rows('tbl-body');

/* 검색 */
T.state.type = '전체';
T.state.q = '한국전력';
T.render();
out.rowsSearch = rows('tbl-body');

/* 정렬 */
T.state.q = '';
T.state.sort = 'growth-desc';
T.render();
out.rowsGrowth = rows('tbl-body');

/* 기관 상세 시트 (5개년) */
T.openById('C0305');
out.sheetTitle = (__els['sheet-body'].innerHTML.match(/<h3 id="sheet-title">([^<]+)<\/h3>/) || [])[1];
out.sheetFileLinks = count(__els['sheet-body'].innerHTML, /class="file-link"/g);
out.sheetHasXlsx = __els['sheet-body'].innerHTML.indexOf('기부내역') > -1;
out.sheetHasVol = __els['sheet-body'].innerHTML.indexOf('봉사실적') > -1;
out.sheetCells = count(__els['sheet-body'].innerHTML, /class="s-cell"/g);
out.sheetHas5yr = __els['sheet-body'].innerHTML.indexOf('5년 합계') > -1;

/* ---------- 기부처 통계 기본 (5개년) ---------- */
out.rStatCount = __els['r-stat-count'].textContent;
out.rStatCountLabel = __els['r-stat-count-label'].textContent;
out.rStatTop1 = __els['r-stat-top1'].textContent;
out.rStatTop1Sub = __els['r-stat-top1-sub'].textContent;
out.rStatTop1Label = __els['r-stat-top1-label'].textContent;
out.rStatConc = __els['r-stat-conc'].textContent;
out.rStatAmount = __els['r-stat-amount'].innerHTML;
out.fieldBars = count(__els['field-bars'].innerHTML, /class="field-row"/g);
out.fieldSub = __els['field-sub'].textContent;
out.recRowsAll = rows('rtbl-body');
out.recCardsAll = cards('rcard-list');
out.rMoreHidden = __els['r-more'].hidden;
out.rMoreText = __els['r-more'].textContent;
out.recHeadAll = __els['rtbl-head'].innerHTML;
out.recResultAll = __els['r-result-count'].textContent;
out.firstRec = firstRec();
out.firstCardRowsRec = count(__els['rcard-list'].innerHTML.split('</article>')[0], /class="year-row"/g);

T.state.rlimit = 400;
T.renderRecipients();
out.recRowsExpanded = rows('rtbl-body');
out.rMoreHiddenExpanded = __els['r-more'].hidden;
T.state.rlimit = 200;
T.renderRecipients();

/* 공기업 수 정렬 */
T.state.rsort = 'corp-desc';
T.renderRecipients();
out.firstRecCorp = firstRec();
T.state.rsort = 'amount-desc';

/* 검색 */
T.state.rq = '한국철도공사';
T.renderRecipients();
out.recSearchRows = rows('rtbl-body');
out.recSearchHasHongik = __els['rtbl-body'].innerHTML.indexOf('홍익회') > -1;
T.state.rq = '';
T.renderRecipients();

/* 기부처 상세 시트 (5개년) */
T.openRecipient('홍익회');
out.rSheetTitle = (__els['sheet-body'].innerHTML.match(/<h3 id="sheet-title">([^<]+)<\/h3>/) || [])[1];
out.rSheetHasCorp = __els['sheet-body'].innerHTML.indexOf('한국철도공사') > -1;
out.rSheetHasRaw = __els['sheet-body'].innerHTML.indexOf('재단법인 홍익회') > -1;
out.rSheetHasAmount = __els['sheet-body'].innerHTML.indexOf('164,838,776,630') > -1;
out.rSheetCorpRows = count(__els['sheet-body'].innerHTML, /<tr><td title=/g);
out.rSheetCells = count(__els['sheet-body'].innerHTML, /class="s-cell"/g);

T.openRecipient('사회복지공동모금회(사랑의열매)');
out.rSheetDetails = __els['sheet-body'].innerHTML.indexOf('<details class="raw-more">') > -1;
out.rSheetCorpCount = count(__els['sheet-body'].innerHTML, /<tr><td title=/g);

/* ---------- 기간 전환: 2025년 ---------- */
T.setPeriod('2025');
out.p2025total = __els['stat-total'].innerHTML;
out.p2025totalLabel = __els['stat-total-label'].textContent;
out.p2025covered = __els['stat-covered'].textContent;
out.p2025trend = count(__els['trend'].innerHTML, /trend-col/g);
out.p2025head = __els['tbl-head'].innerHTML;
out.p2025rows = rows('tbl-body');
out.p2025cardRows = count(__els['card-list'].innerHTML.split('</article>')[0], /class="year-row"/g);
out.p2025recHead = __els['rtbl-head'].innerHTML;
out.p2025recCount = __els['r-stat-count'].textContent;
out.p2025recTop1 = __els['r-stat-top1'].textContent;
out.p2025recTop1Sub = __els['r-stat-top1-sub'].textContent;
out.p2025recTop1Label = __els['r-stat-top1-label'].textContent;
out.p2025fieldSub = __els['field-sub'].textContent;
out.p2025recResultSub = __els['r-result-sub'].textContent;

T.openById('C0305');
out.p2025sheetCells = count(__els['sheet-body'].innerHTML, /class="s-cell"/g);
out.p2025sheetLinks = count(__els['sheet-body'].innerHTML, /class="file-link"/g);
out.p2025sheetTotalLabel = __els['sheet-body'].innerHTML.indexOf('2025년') > -1;

/* ---------- 기간 전환: 2023~2025 (3년) ---------- */
T.setPeriod('2023-2025');
out.p3total = __els['stat-total'].innerHTML;
out.p3covered = __els['stat-covered'].textContent;
out.p3trend = count(__els['trend'].innerHTML, /trend-col/g);
out.p3head = __els['tbl-head'].innerHTML;
out.p3recCount = __els['r-stat-count'].textContent;
out.p3recTop1Sub = __els['r-stat-top1-sub'].textContent;
out.p3recRows = rows('rtbl-body');
out.p3recHead = __els['rtbl-head'].innerHTML;

/* ---------- 기간 전환: 2021, 2022 ---------- */
T.setPeriod('2021');
out.p2021total = __els['stat-total'].innerHTML;
out.p2021recCount = __els['r-stat-count'].textContent;
T.setPeriod('2022');
out.p2022total = __els['stat-total'].innerHTML;
out.p2022recCount = __els['r-stat-count'].textContent;

/* ---------- CSV (기간 연동) ---------- */
T.setPeriod('2021-2025');
var corpCsv = T.buildCorpCsv().split('\r\n');
var recCsv = T.buildRecipientCsv().split('\r\n');
out.corpCsvHeader = corpCsv[0];
out.corpCsvRows = corpCsv.length;
out.recCsvHeader = recCsv[0];
out.recCsvRows = recCsv.length;
T.setPeriod('2024');
var corpCsv1 = T.buildCorpCsv().split('\r\n');
out.corpCsvSingleRows = corpCsv1.length;
out.corpCsvSingleHeaderYear = corpCsv1[1].split(',')[4];
out.recCsvSingleHeader = T.buildRecipientCsv().split('\r\n')[0];

/* ---------- 탭 전환 ---------- */
T.state.switchTab('recipients');
out.tabRecipientsHidden = __els['view-recipients'].hidden;
out.tabInstHidden = __els['view-inst'].hidden;
T.state.switchTab('inst');
out.tabBackHidden = __els['view-recipients'].hidden;

JSON.stringify(out);
"""

ctx = quickjs.Context()
ctx.eval(DOM_STUB)
ctx.eval("var __DATA__ = " + json.dumps(data, ensure_ascii=False) + ";")
ctx.eval(src)
res = json.loads(ctx.eval(HARNESS))

ok = True


def check(label, cond, extra=""):
    global ok
    print(("  PASS  " if cond else "  FAIL  ") + label + (" " + str(extra) if extra else ""))
    if not cond:
        ok = False


stats = data["recipientStats"]
years = data["years"]
per = data["summary"]["perYear"]
Y = [2021, 2022, 2023, 2024, 2025]


def period_rollup(period_years):
    """앱과 같은 규칙(선택 기간 양수 금액 기부처)으로 기대값 계산."""
    idx = [Y.index(y) for y in period_years]
    rows = []
    for r in stats["recipients"]:
        amt = sum(r["years"][i] for i in idx)
        if amt > 0:
            rows.append((amt, sum(r["counts"][i] for i in idx), r["name"]))
    rows.sort(key=lambda x: (-x[0], -x[1], x[2]))
    total = sum(x[0] for x in rows)
    return {
        "count": len(rows),
        "top1": rows[0][2],
        "top1_amount": rows[0][0],
        "top10_share": sum(x[0] for x in rows[:10]) / total * 100 if total else 0,
    }


def official(period_years):
    return sum(per[str(y)]["donationTotalOfficial"] for y in period_years)


r5 = period_rollup(Y)
r3 = period_rollup([2023, 2024, 2025])
r2025 = period_rollup([2025])
r2024 = period_rollup([2024])
r2021 = period_rollup([2021])
r2022 = period_rollup([2022])

print("app.js 렌더 검증 (5개년 · 기간 선택)")

print("\n[기본 2021~2025]")
check("기본 기간 = 2021-2025", res["period"] == "2021-2025", res["period"])
check("요약 카드: 공기업 30개사", res["statInst"] == "30개사", res["statInst"])
check("요약 카드: 5개년 합계 9,573억", "9,573억" in res["statTotal"], res["statTotal"])
check("요약 카드: 5개년 라벨", "5개년" in res["statTotalLabel"], res["statTotalLabel"])
check("요약 카드: 총액 표기", "{:,}원".format(data["summary"]["grandDonationTotal"]) in res["statTotalSub"],
      res["statTotalSub"])
check("0. 공시 수집 150/150", res["statCovered"] == "150/150", res["statCovered"])
check("0. 파싱 150/150", res["statParsed"] == "150/150", res["statParsed"])
check("추이 그래프 5개 연도", res["trendCols"] == 5, res["trendCols"])
check("표 30행", res["rowsAll"] == 30, res["rowsAll"])
check("카드 30개", res["cardsAll"] == 30, res["cardsAll"])
check("카드 연도행 5개", res["firstCardRows"] == 5, res["firstCardRows"])
check("5개년 표 헤더", all(k in res["headAll"] for k in ("2021", "2025", "5년 합계", "24→25")), res["headAll"])
check("시장형 필터 = 14", res["rowsMarket"] == 14 and res["cardsMarket"] == 14,
      (res["rowsMarket"], res["cardsMarket"]))
check("준시장형 필터 = 16", res["rowsQuasi"] == 16, res["rowsQuasi"])
check("검색 '한국전력' = 2건", res["rowsSearch"] == 2, res["rowsSearch"])
check("증감률 정렬 30행", res["rowsGrowth"] == 30)
check("상세 시트 제목", res["sheetTitle"] == "한전KPS(주)", res["sheetTitle"])
check("상세 파일 링크 11개(원문1+5년×2)", res["sheetFileLinks"] == 11, res["sheetFileLinks"])
check("상세 링크: 기부내역/봉사실적", res["sheetHasXlsx"] and res["sheetHasVol"])
check("상세 시트 5개년 셀", res["sheetCells"] == 5, res["sheetCells"])
check("상세 시트 5개년 합계 라벨", res["sheetHas5yr"])

print("\n[기부처 통계 2021~2025]")
check("기부처 수 카드", res["rStatCount"] == "{:,}곳".format(r5["count"]), res["rStatCount"])
check("기부처 수 라벨에 5개년", "5개년" in res["rStatCountLabel"], res["rStatCountLabel"])
check("1위 기부처 = 홍익회", res["rStatTop1"] == "홍익회", res["rStatTop1"])
check("1위 금액·공기업 수", "{:,}원".format(r5["top1_amount"]) in res["rStatTop1Sub"] and "1개사" in res["rStatTop1Sub"],
      res["rStatTop1Sub"])
check("1위 라벨 5개년 누적", "5개년 누적" in res["rStatTop1Label"], res["rStatTop1Label"])
check("상위 10 집중도", res["rStatConc"] == "{:.1f}%".format(r5["top10_share"]), res["rStatConc"])
check("기부처 귀속 금액 카드", "9,572억" in res["rStatAmount"], res["rStatAmount"])
check("분야별 막대 6개", res["fieldBars"] == 6, res["fieldBars"])
check("분야 라벨 5개년", "5개년 누적" in res["fieldSub"], res["fieldSub"])
check("기부처 표 첫 200행", res["recRowsAll"] == min(200, r5["count"]), res["recRowsAll"])
check("기부처 카드 첫 200개", res["recCardsAll"] == min(200, r5["count"]), res["recCardsAll"])
check("카드 연도행 5개", res["firstCardRowsRec"] == 5, res["firstCardRowsRec"])
check("더 보기 버튼 표시", res["rMoreHidden"] is False and "남음" in res["rMoreText"], res["rMoreText"])
check("더 보기 후 400행", res["recRowsExpanded"] == 400, res["recRowsExpanded"])
check("더 보기 후 버튼 유지", res["rMoreHiddenExpanded"] is False)
check("기부처 표 5개년 헤더", all(k in res["recHeadAll"] for k in ("2021", "2025", "5년 합계", "참여 공기업")),
      res["recHeadAll"])
check("기부처 결과 문구", res["recResultAll"].startswith("{:,}곳".format(r5["count"])), res["recResultAll"])
check("금액순 1위 = 홍익회", res["firstRec"] == "홍익회", res["firstRec"])
check("공기업 수순 1위 = 모금회", res["firstRecCorp"] == "사회복지공동모금회(사랑의열매)", res["firstRecCorp"])
check("공기업명 검색 결과 있음", res["recSearchRows"] > 0, res["recSearchRows"])
check("공기업명 검색에 홍익회 포함", res["recSearchHasHongik"])
check("기부처 시트 제목", res["rSheetTitle"] == "홍익회", res["rSheetTitle"])
check("기부처 시트: 공기업 내역", res["rSheetHasCorp"] and res["rSheetCorpRows"] == 1, res["rSheetCorpRows"])
check("기부처 시트: 원본 표기", res["rSheetHasRaw"])
check("기부처 시트: 5개년 금액", res["rSheetHasAmount"])
check("기부처 시트 5개년 셀", res["rSheetCells"] == 5, res["rSheetCells"])
check("원본 표기 多: 접기(<details>)", res["rSheetDetails"])
check("모금회 시트: 30개 공기업", res["rSheetCorpCount"] == 30, res["rSheetCorpCount"])

print("\n[기간 선택: 2025년]")
check("2025년 합계 1,994억", "1,994억" in res["p2025total"], res["p2025total"])
check("2025년 라벨", "2025년" in res["p2025totalLabel"], res["p2025totalLabel"])
check("2025년 공시 수집 30/30", res["p2025covered"] == "30/30", res["p2025covered"])
check("2025년 추이 1개", res["p2025trend"] == 1, res["p2025trend"])
check("2025년 단일 표 헤더", "2025 기부금액" in res["p2025head"], res["p2025head"])
check("2025년 카드 연도행 1개", res["p2025cardRows"] == 1, res["p2025cardRows"])
check("2025년 기부처 표 헤더", "2025 금액" in res["p2025recHead"], res["p2025recHead"])
check("2025년 기부처 수", res["p2025recCount"] == "{:,}곳".format(r2025["count"]), res["p2025recCount"])
check("2025년 1위 기부처", res["p2025recTop1"] == r2025["top1"], res["p2025recTop1"])
check("2025년 1위 금액", "{:,}원".format(r2025["top1_amount"]) in res["p2025recTop1Sub"], res["p2025recTop1Sub"])
check("2025년 1위 라벨", "2025년" in res["p2025recTop1Label"], res["p2025recTop1Label"])
check("2025년 분야 라벨", "2025년" in res["p2025fieldSub"], res["p2025fieldSub"])
check("2025년 결과 문구", "2025년 금액" in res["p2025recResultSub"], res["p2025recResultSub"])
check("2025년 상세 시트 1개년", res["p2025sheetCells"] == 1, res["p2025sheetCells"])
check("2025년 상세 파일 링크 3개", res["p2025sheetLinks"] == 3, res["p2025sheetLinks"])
check("2025년 상세 라벨", res["p2025sheetTotalLabel"])

print("\n[기간 선택: 2023~2025 (3년)]")
check("3개년 합계 5,923억", "5,923억" in res["p3total"], res["p3total"])
check("3개년 공시 수집 90/90", res["p3covered"] == "90/90", res["p3covered"])
check("3개년 추이 3개", res["p3trend"] == 3, res["p3trend"])
check("3개년 표 헤더", "3년 합계" in res["p3head"] and "2023" in res["p3head"], res["p3head"])
check("3개년 기부처 수", res["p3recCount"] == "{:,}곳".format(r3["count"]), res["p3recCount"])
check("3개년 1위 금액", "{:,}원".format(r3["top1_amount"]) in res["p3recTop1Sub"], res["p3recTop1Sub"])
check("3개년 기부처 표 헤더", "3년 합계" in res["p3recHead"], res["p3recHead"])

print("\n[기간 선택: 2021·2022년]")
check("2021년 합계 1,800억", "1,800억" in res["p2021total"], res["p2021total"])
check("2021년 기부처 수", res["p2021recCount"] == "{:,}곳".format(r2021["count"]), res["p2021recCount"])
check("2022년 합계 1,850억", "1,850억" in res["p2022total"], res["p2022total"])
check("2022년 기부처 수", res["p2022recCount"] == "{:,}곳".format(r2022["count"]), res["p2022recCount"])

print("\n[CSV 기간 연동]")
check("공기업 CSV 헤더 14열", len(res["corpCsvHeader"].split(",")) == 14, res["corpCsvHeader"])
check("공기업 CSV 5개년 150행", res["corpCsvRows"] == 1 + 150 + 1, res["corpCsvRows"])
check("기부처 CSV 헤더 13열", len(res["recCsvHeader"].split(",")) == 13 and res["recCsvHeader"].startswith("순위,대표기부처,분야,"), res["recCsvHeader"])
check("기부처 CSV 5개년 {:,}행".format(r5["count"]), res["recCsvRows"] == 1 + r5["count"] + 1, res["recCsvRows"])
check("공기업 CSV 2024년 30행", res["corpCsvSingleRows"] == 1 + 30 + 1, res["corpCsvSingleRows"])
check("공기업 CSV 2024년 연도 열", res["corpCsvSingleHeaderYear"] == "2024", res["corpCsvSingleHeaderYear"])
check("기부처 CSV 2024년 헤더", "2024년(원)" in res["recCsvSingleHeader"] and "2024년(원),2024년(원)" not in res["recCsvSingleHeader"],
      res["recCsvSingleHeader"])

print("\n[탭 전환]")
check("탭 전환: 기부처 보임/기관 숨김", res["tabRecipientsHidden"] is False and res["tabInstHidden"] is True)
check("탭 복귀", res["tabBackHidden"] is True)

print("\n검증 결과:", "전체 통과" if ok else "실패 있음")
sys.exit(0 if ok else 1)
