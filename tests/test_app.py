#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""app.js 동작 검증 (quickjs + 최소 DOM 스텁) — 기관별 현황·기부처 통계·상세 시트를 확인한다."""
import json
import re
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
    "\n  window.__test = { start: start, render: render, filtered: filtered, state: state, openById: openById,"
    " renderRecipients: renderRecipients, openRecipient: openRecipient };\n})();",
    1,
)

DOM_STUB = r"""
var __els = {};
function makeEl(id) {
  var el = {
    id: id, innerHTML: '', textContent: '', hidden: false, value: '',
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
var __test = window.__test;
__test.start(__DATA__);
var out = {};
out.statTotal = __els['stat-total'].innerHTML;
out.statInst = __els['stat-inst'].textContent;
out.statCovered = __els['stat-covered'].textContent;
out.statParsed = __els['stat-parsed'].textContent;
out.trendCols = (__els['trend'].innerHTML.match(/trend-col/g) || []).length;
out.rowsAll = (__els['tbl-body'].innerHTML.match(/<tr class="row"/g) || []).length;
out.cardsAll = (__els['card-list'].innerHTML.match(/<article class="card"/g) || []).length;
out.resultCount = __els['result-count'].textContent;
out.headAll = __els['tbl-head'].innerHTML;

// 시장형 필터
__test.state.type = '시장형';
__test.render();
out.rowsMarket = (__els['tbl-body'].innerHTML.match(/<tr class="row"/g) || []).length;
out.cardsMarket = (__els['card-list'].innerHTML.match(/<article class="card"/g) || []).length;

// 준시장형 + 2024년 단일 연도
__test.state.type = '준시장형';
__test.state.year = '2024';
__test.render();
out.rowsQuasi = (__els['tbl-body'].innerHTML.match(/<tr class="row"/g) || []).length;
out.headSingle = __els['tbl-head'].innerHTML;

// 검색
__test.state.year = 'all';
__test.state.type = '전체';
__test.state.q = '한국전력';
__test.render();
out.rowsSearch = (__els['tbl-body'].innerHTML.match(/<tr class="row"/g) || []).length;

// 정렬: 증감률
__test.state.q = '';
__test.state.sort = 'growth-desc';
__test.render();
out.rowsGrowth = (__els['tbl-body'].innerHTML.match(/<tr class="row"/g) || []).length;

// 기관 상세 시트
__test.openById('C0305');
out.sheetTitle = (__els['sheet-body'].innerHTML.match(/<h3 id="sheet-title">([^<]+)<\/h3>/) || [])[1];
out.sheetFileLinks = (__els['sheet-body'].innerHTML.match(/class="file-link"/g) || []).length;
out.sheetHasXlsx = __els['sheet-body'].innerHTML.indexOf('기부내역') > -1;
out.sheetHasVol = __els['sheet-body'].innerHTML.indexOf('봉사실적') > -1;

// ---------- 기부처 통계 ----------
out.rStatCount = __els['r-stat-count'].textContent;
out.rStatTop1 = __els['r-stat-top1'].textContent;
out.rStatTop1Sub = __els['r-stat-top1-sub'].textContent;
out.rStatConc = __els['r-stat-conc'].textContent;
out.rStatAmount = __els['r-stat-amount'].innerHTML;
out.fieldBars = (__els['field-bars'].innerHTML.match(/class="field-row"/g) || []).length;
out.recRowsAll = (__els['rtbl-body'].innerHTML.match(/<tr class="row"/g) || []).length;
out.recCardsAll = (__els['rcard-list'].innerHTML.match(/<article class="card"/g) || []).length;
out.rMoreHidden = __els['r-more'].hidden;
out.rMoreText = __els['r-more'].textContent;
out.recHeadAll = __els['rtbl-head'].innerHTML;
out.recResultAll = __els['r-result-count'].textContent;
out.firstRec = (__els['rtbl-body'].innerHTML.match(/data-rname="([^"]+)"/) || [])[1];
__test.state.rlimit = 100000;
__test.renderRecipients();
out.recRowsExpanded = (__els['rtbl-body'].innerHTML.match(/<tr class="row"/g) || []).length;
out.rMoreHiddenExpanded = __els['r-more'].hidden;
out.recResultExpanded = __els['r-result-count'].textContent;

// 연도 필터 + 공기업 수 정렬
__test.state.ryear = '2025';
__test.state.rsort = 'corp-desc';
__test.renderRecipients();
out.recHeadYear = __els['rtbl-head'].innerHTML;
out.firstRecCorp = (__els['rtbl-body'].innerHTML.match(/data-rname="([^"]+)"/) || [])[1];
out.recResultYear = __els['r-result-count'].textContent;
out.recResultSub = __els['r-result-sub'].textContent;

// 검색 (공기업명으로 기부처 찾기)
__test.state.rq = '한국철도공사';
__test.state.rsort = 'amount-desc';
__test.state.ryear = 'all';
__test.renderRecipients();
out.recSearchRows = (__els['rtbl-body'].innerHTML.match(/<tr class="row"/g) || []).length;
out.recSearchHasHongik = __els['rtbl-body'].innerHTML.indexOf('홍익회') > -1;

// 기부처 상세 시트
__test.openRecipient('홍익회');
out.rSheetTitle = (__els['sheet-body'].innerHTML.match(/<h3 id="sheet-title">([^<]+)<\/h3>/) || [])[1];
out.rSheetHasCorp = __els['sheet-body'].innerHTML.indexOf('한국철도공사') > -1;
out.rSheetHasRaw = __els['sheet-body'].innerHTML.indexOf('재단법인 홍익회') > -1;
out.rSheetHasAmount = __els['sheet-body'].innerHTML.indexOf('101,063,978,410') > -1;
out.rSheetCorpRows = (__els['sheet-body'].innerHTML.match(/<tr><td title=/g) || []).length;

// 표기 통합이 많은 기부처: 원본 표기 접기
__test.openRecipient('사회복지공동모금회(사랑의열매)');
out.rSheetDetails = __els['sheet-body'].innerHTML.indexOf('<details class="raw-more">') > -1;
out.rSheetCorpCount = (__els['sheet-body'].innerHTML.match(/<tr><td title=/g) || []).length;

// 탭 전환
__test.state.switchTab('recipients');
out.tabRecipientsHidden = __els['view-recipients'].hidden;
out.tabInstHidden = __els['view-inst'].hidden;
__test.state.switchTab('inst');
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
print("app.js 렌더 검증")
check("요약 카드: 공기업 30개사", res["statInst"] == "30개사", res["statInst"])
check("요약 카드: 3년 합계 5,923억", "5,923억" in res["statTotal"], res["statTotal"])
check("요약 카드: 공시 수집 90/90", res["statCovered"] == "90/90", res["statCovered"])
check("요약 카드: 엑셀 파싱 90/90", res["statParsed"] == "90/90", res["statParsed"])
check("추이 그래프 3개 연도", res["trendCols"] == 3, res["trendCols"])
check("표 30행", res["rowsAll"] == 30, res["rowsAll"])
check("카드 30개", res["cardsAll"] == 30, res["cardsAll"])
check("3년 비교 헤더", "3년 합계" in res["headAll"] and "2023" in res["headAll"])
check("시장형 필터 = 14", res["rowsMarket"] == 14 and res["cardsMarket"] == 14,
      (res["rowsMarket"], res["cardsMarket"]))
check("준시장형 필터 = 16", res["rowsQuasi"] == 16, res["rowsQuasi"])
check("단일 연도 헤더", "2024 기부금액" in res["headSingle"])
check("검색 '한국전력' = 2건", res["rowsSearch"] == 2, res["rowsSearch"])
check("증감률 정렬 30행", res["rowsGrowth"] == 30)
check("상세 시트 제목", res["sheetTitle"] == "한전KPS(주)", res["sheetTitle"])
check("상세 파일 링크 7개(원문1+3년×2)", res["sheetFileLinks"] == 7, res["sheetFileLinks"])
check("상세 링크: 기부내역/봉사실적", res["sheetHasXlsx"] and res["sheetHasVol"])
check("결과 카운트 문구", res["resultCount"] == "30개 기관", res["resultCount"])

print("\n기부처 통계 검증")
check("기부처 수 카드", res["rStatCount"] == "{:,}곳".format(stats["recipientCount"]), res["rStatCount"])
check("1위 기부처 = 홍익회", res["rStatTop1"] == "홍익회", res["rStatTop1"])
check("1위 기부처 금액·공기업 수", "101,063,978,410원" in res["rStatTop1Sub"] and "1개사" in res["rStatTop1Sub"],
      res["rStatTop1Sub"])
check("상위 10 집중도", res["rStatConc"] == "{:.1f}%".format(stats["top10Share"]), res["rStatConc"])
check("기부처 귀속 금액 카드", "5,923억" in res["rStatAmount"], res["rStatAmount"])
check("분야별 막대 6개", res["fieldBars"] == 6, res["fieldBars"])
check("기부처 표 첫 200행 표시", res["recRowsAll"] == min(200, stats["recipientCount"]), res["recRowsAll"])
check("기부처 카드 첫 200개 표시", res["recCardsAll"] == min(200, stats["recipientCount"]), res["recCardsAll"])
check("더 보기 버튼 표시", res["rMoreHidden"] is False and "남음" in res["rMoreText"], res["rMoreText"])
check("더 보기 후 전체 {}행".format(stats["recipientCount"]),
      res["recRowsExpanded"] == stats["recipientCount"], res["recRowsExpanded"])
check("더 보기 후 버튼 숨김", res["rMoreHiddenExpanded"] is True)
check("기부처 표 헤더(3년)", "2023" in res["recHeadAll"] and "참여 공기업" in res["recHeadAll"])
check("기부처 결과 문구", res["recResultAll"].startswith("{:,}곳".format(stats["recipientCount"])), res["recResultAll"])
check("금액순 1위 = 홍익회", res["firstRec"] == "홍익회", res["firstRec"])
check("연도 필터 헤더", "2025 금액" in res["recHeadYear"])
check("공기업 수순 1위 = 모금회", res["firstRecCorp"] == "사회복지공동모금회(사랑의열매)", res["firstRecCorp"])
check("연도 필터 결과 문구", "2025년 금액" in res["recResultSub"], res["recResultSub"])
check("공기업명 검색 결과 있음", res["recSearchRows"] > 0, res["recSearchRows"])
check("공기업명 검색에 홍익회 포함", res["recSearchHasHongik"])
check("기부처 시트 제목", res["rSheetTitle"] == "홍익회", res["rSheetTitle"])
check("기부처 시트: 공기업 내역", res["rSheetHasCorp"] and res["rSheetCorpRows"] == 1, res["rSheetCorpRows"])
check("기부처 시트: 원본 표기", res["rSheetHasRaw"])
check("기부처 시트: 정확한 금액", res["rSheetHasAmount"])
check("원본 표기 多: 접기(<details>)", res["rSheetDetails"])
check("모금회 시트: 30개 공기업", res["rSheetCorpCount"] == 30, res["rSheetCorpCount"])
check("탭 전환: 기부처 보임/기관 숨김", res["tabRecipientsHidden"] is False and res["tabInstHidden"] is True)
check("탭 복귀", res["tabBackHidden"] is True)

print("\n검증 결과:", "전체 통과" if ok else "실패 있음")
sys.exit(0 if ok else 1)
