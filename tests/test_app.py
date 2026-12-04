#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""app.js 동작 검증 (quickjs + 최소 DOM 스텁) — 렌더 결과와 수치를 확인한다."""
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
    "\n  window.__test = { start: start, render: render, filtered: filtered, state: state, openById: openById };\n})();",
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
out.searchHtml = __els['tbl-body'].innerHTML;

// 정렬: 증감률
__test.state.q = '';
__test.state.sort = 'growth-desc';
__test.render();
out.rowsGrowth = (__els['tbl-body'].innerHTML.match(/<tr class="row"/g) || []).length;
out.firstGrowth = (__els['tbl-body'].innerHTML.match(/data-id="([^"]+)"/) || [])[1];

// 상세 시트
__test.openById('C0305');
out.sheetTitle = (__els['sheet-body'].innerHTML.match(/<h3 id="sheet-title">([^<]+)<\/h3>/) || [])[1];
out.sheetFileLinks = (__els['sheet-body'].innerHTML.match(/class="file-link"/g) || []).length;
out.sheetHasXlsx = __els['sheet-body'].innerHTML.indexOf('기부내역') > -1;
out.sheetHasVol = __els['sheet-body'].innerHTML.indexOf('봉사실적') > -1;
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

print("app.js 렌더 검증")
check("요약 카드: 공기업 30개사", res["statInst"] == "30개사", res["statInst"])
check("요약 카드: 3년 합계 5,923억", "5,923억" in res["statTotal"], res["statTotal"])
check("요약 카드: 공시 수집 90/90", res["statCovered"] == "90/90", res["statCovered"])
check("요약 카드: 엑셀 파싱 90/90", res["statParsed"] == "90/90", res["statParsed"])
check("추이 그래프 3개 연도", res["trendCols"] == 3, res["trendCols"])
check("표 30행", res["rowsAll"] == 30, res["rowsAll"])
check("카드 30개", res["cardsAll"] == 30, res["cardsAll"])
check("3년 비교 헤더", "3년 합계" in res["headAll"] and "2023" in res["headAll"])
check("시장형 필터 = 14", res["rowsMarket"] == 14 and res["cardsMarket"] == 14, (res["rowsMarket"], res["cardsMarket"]))
check("준시장형 필터 = 16", res["rowsQuasi"] == 16, res["rowsQuasi"])
check("단일 연도 헤더", "2024 기부금액" in res["headSingle"])
check("검색 '한국전력' = 2건", res["rowsSearch"] == 2, res["rowsSearch"])
check("증감률 정렬 30행", res["rowsGrowth"] == 30)
check("상세 시트 제목", res["sheetTitle"] == "한전KPS(주)", res["sheetTitle"])
check("상세 파일 링크 7개(원문1+3년×2)", res["sheetFileLinks"] == 7, res["sheetFileLinks"])
check("상세 링크: 기부내역/봉사실적", res["sheetHasXlsx"] and res["sheetHasVol"])
check("결과 카운트 문구", res["resultCount"] == "30개 기관", res["resultCount"])

print("\n검증 결과:", "전체 통과" if ok else "실패 있음")
sys.exit(0 if ok else 1)
