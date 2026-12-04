/* ==========================================================================
   공기업 사회공헌 3개년 비교 — app.js
   외부 라이브러리 없음 · ES2017 이하 문법만 사용
   ========================================================================== */
(function () {
  'use strict';

  var DATA_URL = './data/social_data.json';
  var CSV_URL = './data/alio_social_public_corp_3yr.csv';
  var YEARS = [2023, 2024, 2025];

  var state = {
    data: null,
    insts: [],
    q: '',
    type: '전체',
    year: 'all',
    sort: 'amount-desc',
    current: null,
    tab: 'inst',
    rq: '',
    ryear: 'all',
    rsort: 'amount-desc',
    rlimit: 200,
    rcurrent: null
  };

  /* ----------------------------- 유틸 ----------------------------- */
  function $(id) { return document.getElementById(id); }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /* 1234567 -> "1,234,567" (Intl 없이 동일 결과) */
  function group(n) {
    var s = String(Math.round(Number(n)));
    return s.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }

  function num(n) {
    if (n === null || n === undefined || isNaN(n)) return '–';
    return group(n);
  }

  function won(n) { return (n === null || n === undefined) ? '–' : num(n) + '원'; }

  /* 592,290,611,101 -> "5,923억" */
  function compact(n) {
    if (n === null || n === undefined || isNaN(n)) return '–';
    n = Number(n);
    if (Math.abs(n) >= 1e12) return (n / 1e12).toFixed(n >= 1e13 ? 0 : 2) + '조';
    if (Math.abs(n) >= 1e8) return group(n / 1e8) + '억';
    if (Math.abs(n) >= 1e4) return group(n / 1e4) + '만';
    return num(n);
  }

  function pct(cur, prev) {
    if (!prev || prev === 0) return null;
    return ((cur - prev) / prev) * 100;
  }

  function fmtPct(p) {
    if (p === null || p === undefined || isNaN(p)) return '–';
    var s = (p > 0 ? '+' : '') + p.toFixed(1) + '%';
    return s;
  }

  function yearOf(inst, y) {
    return (inst.years && inst.years[String(y)]) || null;
  }

  function amountOf(inst, y) {
    var yr = yearOf(inst, y);
    return yr ? yr.donationOfficial : null;
  }

  function sum3(inst) {
    var t = 0, any = false;
    for (var i = 0; i < YEARS.length; i++) {
      var v = amountOf(inst, YEARS[i]);
      if (v !== null && v !== undefined) { t += v; any = true; }
    }
    return any ? t : null;
  }

  function sortAmount(inst) {
    if (state.year === 'all') return sum3(inst);
    return amountOf(inst, Number(state.year));
  }

  /* ---------------------- 기부처 통계 도우미 ---------------------- */
  function recipientStats() {
    return (state.data && state.data.recipientStats) || null;
  }

  function catLabel(key) {
    var cats = (recipientStats() && recipientStats().categories) || [];
    for (var i = 0; i < cats.length; i++) {
      if (cats[i].key === key) return cats[i].label;
    }
    return '기타';
  }

  function recAmount(r) {
    if (state.ryear === 'all') return r.amount;
    var idx = YEARS.indexOf(Number(state.ryear));
    return idx === -1 ? r.amount : r.years[idx];
  }

  function recSearchText(r) {
    var parts = [r.name];
    (r.corps || []).forEach(function (c) { parts.push(c.corp); });
    (r.raws || []).forEach(function (v) { parts.push(v.name); });
    return parts.join(' ').toLowerCase();
  }

  function recipientFiltered() {
    var stats = recipientStats();
    if (!stats) return [];
    var q = state.rq.trim().toLowerCase();
    var list = (stats.recipients || []).filter(function (r) {
      if (!q) return true;
      return recSearchText(r).indexOf(q) !== -1;
    });

    var sort = state.rsort;
    list.sort(function (a, b) {
      if (sort === 'name') return a.name.localeCompare(b.name, 'ko');
      if (sort === 'corp-desc') {
        if (b.corpCount !== a.corpCount) return b.corpCount - a.corpCount;
        return b.amount - a.amount;
      }
      if (sort === 'count-desc') {
        if (b.count !== a.count) return b.count - a.count;
        return b.amount - a.amount;
      }
      var av = recAmount(a), bv = recAmount(b);
      if (av === bv) {
        if (b.amount !== a.amount) return b.amount - a.amount;
        return a.name.localeCompare(b.name, 'ko');
      }
      return bv - av;
    });
    return list;
  }

  /* ----------------------------- 필터/정렬 ----------------------------- */
  function filtered() {
    var q = state.q.trim().toLowerCase();
    var list = state.insts.filter(function (inst) {
      if (state.type !== '전체' && inst.typeShort !== state.type) return false;
      if (!q) return true;
      var hay = (inst.name + ' ' + (inst.ministry || '') + ' ' + (inst.apbaId || '')).toLowerCase();
      return hay.indexOf(q) !== -1;
    });

    var sort = state.sort;
    list.sort(function (a, b) {
      if (sort === 'name') return a.name.localeCompare(b.name, 'ko');
      var av = sortAmount(a), bv = sortAmount(b);
      if (av === null || av === undefined) av = -1;
      if (bv === null || bv === undefined) bv = -1;
      if (sort === 'amount-asc') return av - bv;
      if (sort === 'growth-desc') {
        var ag = pct(amountOf(a, 2025), amountOf(a, 2024));
        var bg = pct(amountOf(b, 2025), amountOf(b, 2024));
        if (ag === null) ag = -9999;
        if (bg === null) bg = -9999;
        return bg - ag;
      }
      return bv - av;
    });
    return list;
  }

  /* ----------------------------- 렌더: 요약 ----------------------------- */
  function renderSummary() {
    var s = state.data.summary;
    $('hero-count').textContent = s.institutionCount;
    $('stat-inst').textContent = s.institutionCount + '개사';
    $('stat-inst-sub').textContent = '시장형 ' + s.marketTypeCount + ' · 준시장형 ' + s.quasiMarketTypeCount;

    $('stat-total').innerHTML = '<small>' + compact(s.grandDonationTotal3yr) + '</small>원';
    $('stat-total-sub').textContent = won(s.grandDonationTotal3yr);

    var totalSlots = s.institutionCount * YEARS.length;
    var covered = 0, parsed = 0;
    for (var i = 0; i < state.insts.length; i++) {
      for (var j = 0; j < YEARS.length; j++) {
        var y = yearOf(state.insts[i], YEARS[j]);
        if (y && y.donationOfficial !== null && y.donationOfficial !== undefined) covered++;
        if (y && y.parsed) parsed++;
      }
    }
    $('stat-covered').textContent = covered + '/' + totalSlots;
    $('stat-covered-sub').textContent = '기관 ' + s.institutionCount + '개사 × 3개년 공시';
    $('stat-parsed').textContent = parsed + '/' + totalSlots;
    $('stat-parsed-sub').textContent = '기부 건수·기부처 상세 확보';

    var p = state.data.disclosurePeriod || {};
    $('disclosure-line').textContent = '공시 기준: ' + (p.critYyyy || '') + '년 ' +
      (p.quartNa || '') + ' 정기공시 · 기준일 ' + (state.insts[0] && state.insts[0].asOfDate ? state.insts[0].asOfDate : '2025-12-31');
    $('generated').textContent = '데이터 생성: ' + (state.data.generated_at || '–');
  }

  /* ----------------------------- 렌더: 추이 ----------------------------- */
  function renderTrend() {
    var per = state.data.summary.perYear;
    var vals = YEARS.map(function (y) { return (per[String(y)] || {}).donationTotalOfficial || 0; });
    var max = Math.max.apply(null, vals) || 1;

    var html = '';
    for (var i = 0; i < YEARS.length; i++) {
      var v = vals[i];
      var h = Math.max(6, Math.round((v / max) * 100));
      var delta = i > 0 ? pct(v, vals[i - 1]) : null;
      var cls = delta === null ? '' : (delta >= 0 ? 'up' : 'down');
      var arrow = delta === null ? '' : (delta >= 0 ? '▲ ' : '▼ ');
      html += '<div class="trend-col">' +
        '<div class="trend-bar-wrap"><div class="trend-bar" style="height:' + h + '%"></div></div>' +
        '<div><div class="trend-year">' + YEARS[i] + '년</div>' +
        '<div class="trend-val">' + compact(v) + '원</div>' +
        '<div class="trend-delta ' + cls + '">' + (delta === null ? '기준연도' : arrow + Math.abs(delta).toFixed(1) + '%') + '</div></div>' +
        '</div>';
    }
    $('trend').innerHTML = html;
    var tot = per['2023'].volunteerTotalOfficial || 0;
    $('trend-sub').textContent = '단위: 억원 · 봉사활동 ' + num(tot) + '회(2023) → ' +
      num(per['2025'].volunteerTotalOfficial || 0) + '회(2025)';
  }

  /* ---------------------- 렌더: 기부처 요약 ---------------------- */
  function renderRecipientSummary() {
    var stats = recipientStats();
    if (!stats) return;
    var top = (stats.recipients || [])[0];

    $('r-stat-count').textContent = group(stats.recipientCount) + '곳';
    $('r-stat-count-sub').textContent = '개별 기부행 ' + group(stats.rowCount) + '건에서 집계 · 표기 통합 ' +
      group(stats.multiRawRecipientCount || 0) + '곳';

    $('r-stat-top1').textContent = top ? top.name : '–';
    $('r-stat-top1-sub').textContent = top
      ? won(top.amount) + ' · 공기업 ' + top.corpCount + '개사'
      : '–';

    $('r-stat-conc').textContent = (stats.top10Share || 0).toFixed(1) + '%';
    $('r-stat-conc-sub').textContent = '상위 10곳 ' + compact(stats.top10Amount) + '원';

    $('r-stat-amount').innerHTML = '<small>' + compact(stats.attributedAmount) + '</small>원';
    $('r-stat-amount-sub').textContent = '공시 합계 대비 ' + (stats.coveragePct || 0).toFixed(1) + '% · 기부처 기재 ' +
      group(stats.rowsWithRecipient) + '행';
  }

  function renderFieldBars() {
    var stats = recipientStats();
    if (!stats) return;
    var cats = (stats.categories || []).slice();
    cats.sort(function (a, b) { return b.amount - a.amount; });
    var max = 0;
    cats.forEach(function (c) { if (c.amount > max) max = c.amount; });

    var html = '';
    cats.forEach(function (c) {
      var w = max ? Math.max(1, Math.round((c.amount / max) * 100)) : 0;
      html += '<div class="field-row">' +
        '<span class="field-name"><span class="field-dot ' + esc(c.key) + '"></span>' + esc(c.label) + '</span>' +
        '<span class="field-track"><span class="field-bar ' + esc(c.key) + '" style="width:' + w + '%"></span></span>' +
        '<span class="field-val">' + (c.share || 0).toFixed(1) + '%<small>' + compact(c.amount) + '원</small></span>' +
        '</div>';
    });
    $('field-bars').innerHTML = html;
    var etc = null;
    cats.forEach(function (c) { if (c.key === 'etc') etc = c; });
    $('field-note').textContent = (stats.note || '기부 분야는 기부처 이름의 키워드로 자동 분류한 참고값입니다.') +
      (etc ? ' ‘기타’ ' + etc.share.toFixed(1) + '%는 이름만으로 분류하기 어려운 기업 사회공헌재단·법인 등입니다.' : '');
  }

  /* ---------------------- 렌더: 기부처 표/카드 ---------------------- */
  function recHeadHtml() {
    var h = '<tr><th class="left" style="width:40px">#</th><th class="left">기부처</th><th class="left">분야</th>';
    if (state.ryear === 'all') {
      h += '<th>2023</th><th>2024</th><th>2025</th>';
    } else {
      h += '<th>' + state.ryear + ' 금액</th>';
    }
    return h + '<th>3년 합계</th><th>건수</th><th>참여 공기업</th></tr>';
  }

  function renderRecipientTable(list) {
    $('rtbl-head').innerHTML = recHeadHtml();
    var html = '';
    list.forEach(function (r, idx) {
      var rankCls = idx < 3 ? 'rank top3' : 'rank';
      html += '<tr class="row" data-rname="' + esc(r.name) + '" tabindex="0" role="button" aria-label="' + esc(r.name) + ' 상세 보기">';
      html += '<td class="left"><span class="' + rankCls + '">' + (idx + 1) + '</span></td>';
      html += '<td class="left"><div class="rec-name"><b>' + esc(r.name) + '</b>' +
        '<span class="rec-meta">' + (r.raws.length > 1 ? '원본 표기 ' + r.raws.length + '가지' : '') + '</span></div></td>';
      html += '<td class="left"><span class="cat ' + esc(r.cat) + '">' + esc(catLabel(r.cat)) + '</span></td>';
      if (state.ryear === 'all') {
        html += '<td>' + num(r.years[0]) + '</td><td>' + num(r.years[1]) + '</td><td>' + num(r.years[2]) + '</td>';
      } else {
        html += '<td><span class="r-amount">' + num(recAmount(r)) + '</span></td>';
      }
      html += '<td><span class="r-amount">' + num(r.amount) + '</span></td>';
      html += '<td>' + num(r.count) + '<span class="r-sub">건</span></td>';
      html += '<td>' + r.corpCount + '<span class="r-sub">개사</span></td>';
      html += '</tr>';
    });
    $('rtbl-body').innerHTML = html;
  }

  function renderRecipientCards(list) {
    var html = '';
    list.forEach(function (r) {
      var max = 0;
      r.years.forEach(function (v) { if (v > max) max = v; });
      html += '<article class="card" data-rname="' + esc(r.name) + '" role="button" tabindex="0" aria-label="' + esc(r.name) + ' 상세 보기">';
      html += '<div class="card-head"><div><p class="card-title">' + esc(r.name) + '</p>' +
        '<p class="card-meta"><span class="cat ' + esc(r.cat) + '">' + esc(catLabel(r.cat)) + '</span> ' +
        '공기업 ' + r.corpCount + '개사 · ' + num(r.count) + '건</p></div>' +
        '<div class="card-total"><b>' + compact(r.amount) + '</b><span>3년 합계</span></div></div>';
      html += '<div class="year-rows">';
      YEARS.forEach(function (y, i) {
        var v = r.years[i];
        var w = max ? Math.max(1, Math.round((v / max) * 100)) : 0;
        html += '<div class="year-row"><span class="y">' + y + '</span>' +
          '<span class="bar-track"><span class="bar" style="width:' + w + '%"></span></span>' +
          '<span class="v">' + compact(v) + '</span></div>';
      });
      html += '</div></article>';
    });
    $('rcard-list').innerHTML = html;
  }

  function renderRecipients() {
    if (!recipientStats()) return;
    var list = recipientFiltered();
    var total = (recipientStats().recipients || []).length;
    var shown = list.slice(0, state.rlimit);
    $('rtable-wrap').hidden = list.length === 0;
    $('r-empty').hidden = list.length !== 0;
    $('r-result-count').textContent = group(list.length) + '곳' +
      (list.length === total ? '' : ' / 전체 ' + group(total) + '곳') +
      (shown.length < list.length ? ' · ' + group(shown.length) + '곳 표시' : '');
    $('r-result-sub').textContent = (state.ryear === 'all' ? '3년 누적 금액' : state.ryear + '년 금액') +
      ' 기준 · ' + ({ 'amount-desc': '금액순', 'corp-desc': '참여 공기업 수순', 'count-desc': '건수순', 'name': '가나다순' }[state.rsort] || '');
    var more = $('r-more');
    more.hidden = shown.length >= list.length;
    if (!more.hidden) more.textContent = '더 보기 (' + group(list.length - shown.length) + '곳 남음)';
    renderRecipientTable(shown);
    renderRecipientCards(shown);
  }

  /* ---------------------- 렌더: 기부처 상세 ---------------------- */
  function renderRecipientSheet(r) {
    var html = '';
    html += '<h3 id="sheet-title">' + esc(r.name) + '</h3>';
    html += '<p class="s-meta"><span class="cat ' + esc(r.cat) + '">' + esc(catLabel(r.cat)) + '</span>' +
      '공기업 ' + r.corpCount + '개사 · 기부 ' + num(r.count) + '건 · 3년 합계 <strong style="color:var(--text)">' +
      won(r.amount) + '</strong></p>';

    html += '<div class="s-grid">';
    YEARS.forEach(function (y, i) {
      html += '<div class="s-cell"><div class="y">' + y + '년</div>' +
        '<div class="a">' + num(r.years[i]) + '원</div>' +
        '<div class="v">' + compact(r.years[i]) + '원</div></div>';
    });
    html += '</div>';

    html += '<div class="s-section"><h4>공기업별 기부 내역</h4><div class="table-scroll">' +
      '<table class="s-table corps"><thead><tr><th>공기업</th><th>2023</th><th>2024</th><th>2025</th><th>합계</th><th>건수</th></tr></thead><tbody>';
    r.corps.forEach(function (c) {
      var t = c.years[0] + c.years[1] + c.years[2];
      html += '<tr><td title="' + esc(c.corp) + '">' + esc(c.corp) + '</td>' +
        '<td>' + num(c.years[0]) + '</td><td>' + num(c.years[1]) + '</td><td>' + num(c.years[2]) + '</td>' +
        '<td>' + num(t) + '</td><td>' + num(c.count) + '</td></tr>';
    });
    html += '</tbody><tfoot><tr><td>합계</td><td>' + num(r.years[0]) + '</td><td>' + num(r.years[1]) + '</td>' +
      '<td>' + num(r.years[2]) + '</td><td>' + num(r.amount) + '</td><td>' + num(r.count) + '</td></tr></tfoot></table></div></div>';

    function rawRow(v) {
      return '<div class="raw-item"><span class="raw-name">' + esc(v.name) + '</span>' +
        '<span class="raw-amt">' + num(v.amount) + '원</span>' +
        '<span class="raw-cnt">' + num(v.count) + '건</span></div>';
    }
    var raws = r.raws || [];
    html += '<div class="s-section"><h4>원본 표기 (엑셀 기재 ' + raws.length + '가지)</h4><div class="raw-list">';
    raws.slice(0, 8).forEach(function (v) { html += rawRow(v); });
    html += '</div>';
    if (raws.length > 8) {
      html += '<details class="raw-more"><summary>나머지 ' + (raws.length - 8) + '가지 표기 보기</summary><div class="raw-list">';
      raws.slice(8).forEach(function (v) { html += rawRow(v); });
      html += '</div></details>';
    }
    html += '</div>';

    html += '<p class="note">분야 분류는 기부처 이름의 키워드로 자동 분류한 참고값입니다. 표기 통일은 원본 표기를 대표 기부처로 묶어 합산한 것입니다.</p>';

    $('sheet-body').innerHTML = html;
    $('sheet').hidden = false;
    document.body.style.overflow = 'hidden';
    var btn = document.querySelector('.sheet-close');
    if (btn) btn.focus();
  }

  function openRecipient(name) {
    var stats = recipientStats();
    if (!stats) return;
    var r = null;
    for (var i = 0; i < stats.recipients.length; i++) {
      if (stats.recipients[i].name === name) { r = stats.recipients[i]; break; }
    }
    if (!r) return;
    state.rcurrent = r;
    renderRecipientSheet(r);
  }

  /* ----------------------------- 렌더: 표 ----------------------------- */
  function headHtml() {
    var h = '<tr><th class="left" style="width:34px">#</th><th class="left">기관</th>';
    if (state.year === 'all') {
      h += '<th>2023</th><th>2024</th><th>2025</th><th>3년 합계</th><th>24→25</th><th>공시</th>';
    } else {
      h += '<th>' + state.year + ' 기부금액</th><th>봉사활동</th><th>기부 건수</th><th>주요 기부처</th><th>공시</th>';
    }
    return h + '</tr>';
  }

  function cellAmount(inst, y, max, showVol) {
    var yr = yearOf(inst, y);
    if (!yr || yr.donationOfficial === null || yr.donationOfficial === undefined) {
      return '<td><span class="amt none">–</span></td>';
    }
    var w = max ? Math.max(2, Math.round((yr.donationOfficial / max) * 100)) : 100;
    var sub = (showVol && yr.volunteerOfficial !== null && yr.volunteerOfficial !== undefined)
      ? '<span class="sub-val">봉사 ' + num(yr.volunteerOfficial) + '회</span>' : '';
    return '<td><span class="amt">' + num(yr.donationOfficial) + '</span>' + sub +
      '<div class="mini-bar" style="width:' + w + '%"></div></td>';
  }

  function renderTable(list) {
    var max = 0;
    if (state.year !== 'all') {
      list.forEach(function (inst) {
        var v = amountOf(inst, Number(state.year));
        if (v && v > max) max = v;
      });
    }

    $('tbl-head').innerHTML = headHtml();
    var html = '';
    list.forEach(function (inst, idx) {
      var rankCls = idx < 3 ? 'rank top3' : 'rank';
      html += '<tr class="row" data-id="' + esc(inst.apbaId) + '" tabindex="0" role="button" aria-label="' + esc(inst.name) + ' 상세 보기">';
      html += '<td class="left"><span class="' + rankCls + '">' + (idx + 1) + '</span></td>';
      html += '<td class="left"><div class="inst"><span class="inst-name">' + esc(inst.name) + '</span>' +
        '<span class="inst-meta"><span class="badge' + (inst.typeShort === '준시장형' ? ' q' : '') + '">' + esc(inst.typeShort) + '</span>' +
        esc(inst.ministry || '') + '</span></div></td>';

      if (state.year === 'all') {
        html += cellAmount(inst, 2023, 0, true);
        html += cellAmount(inst, 2024, 0, true);
        html += cellAmount(inst, 2025, 0, true);
        var t = sum3(inst);
        html += '<td><span class="amt">' + (t === null ? '–' : num(t)) + '</span></td>';
        var g = pct(amountOf(inst, 2025), amountOf(inst, 2024));
        var gcls = g === null ? '' : (g >= 0 ? 'delta-up' : 'delta-down');
        html += '<td><span class="' + gcls + '">' + (g === null ? '–' : (g >= 0 ? '▲' : '▼') + Math.abs(g).toFixed(1) + '%') + '</span></td>';
        html += '<td><a href="' + esc(inst.alioPageUrl) + '" target="_blank" rel="noopener" onclick="event.stopPropagation()" aria-label="ALIO 공시 원문">↗</a></td>';
      } else {
        var yr = yearOf(inst, Number(state.year)) || {};
        var p = yr.parsed || {};
        html += cellAmount(inst, Number(state.year), max, false);
        html += '<td>' + (yr.volunteerOfficial !== null && yr.volunteerOfficial !== undefined
          ? num(yr.volunteerOfficial) + '<span class="sub-val">회</span>' : '–');
        html += (p.matchOfficial === false) ? '<span class="flag" title="공시 금액과 첨부 엑셀 합계가 다릅니다">⚠</span>' : '';
        html += '</td>';
        html += '<td>' + (p.count ? num(p.count) + '<span class="sub-val">건</span>' : '–') + '</td>';
        var top = p.top_recipients && p.top_recipients[0];
        html += '<td class="left" style="max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' +
          (top ? esc(top.name) : '–') + '</td>';
        html += '<td><a href="' + esc(inst.alioPageUrl) + '" target="_blank" rel="noopener" onclick="event.stopPropagation()" aria-label="ALIO 공시 원문">↗</a></td>';
      }
      html += '</tr>';
    });
    $('tbl-body').innerHTML = html;
  }

  /* ----------------------------- 렌더: 카드 ----------------------------- */
  function renderCards(list) {
    var html = '';
    list.forEach(function (inst) {
      var max = 0;
      YEARS.forEach(function (y) {
        var v = amountOf(inst, y);
        if (v && v > max) max = v;
      });
      var total = sum3(inst);
      html += '<article class="card" data-id="' + esc(inst.apbaId) + '" role="button" tabindex="0" aria-label="' + esc(inst.name) + ' 상세 보기">';
      html += '<div class="card-head"><div><p class="card-title">' + esc(inst.name) + '</p>' +
        '<p class="card-meta"><span class="badge' + (inst.typeShort === '준시장형' ? ' q' : '') + '">' + esc(inst.typeShort) + '</span> ' +
        esc(inst.ministry || '') + '</p></div>' +
        '<div class="card-total"><b>' + compact(total) + '</b><span>3년 합계</span></div></div>';
      html += '<div class="year-rows">';
      YEARS.forEach(function (y) {
        var v = amountOf(inst, y);
        var w = (v && max) ? Math.max(2, Math.round((v / max) * 100)) : 0;
        var yr = yearOf(inst, y) || {};
        html += '<div class="year-row"><span class="y">' + y + '</span>' +
          '<span class="bar-track"><span class="bar" style="width:' + w + '%"></span></span>' +
          '<span class="v">' + (v === null || v === undefined ? '–' : compact(v)) +
          (yr.volunteerOfficial !== null && yr.volunteerOfficial !== undefined
            ? '<small>봉사 ' + num(yr.volunteerOfficial) + '회</small>' : '') + '</span></div>';
      });
      html += '</div></article>';
    });
    $('card-list').innerHTML = html;
  }

  /* ----------------------------- 렌더: 상세 ----------------------------- */
  function renderSheet(inst) {
    var total = sum3(inst);
    var g = pct(amountOf(inst, 2025), amountOf(inst, 2024));
    var html = '';
    html += '<h3 id="sheet-title">' + esc(inst.name) + '</h3>';
    html += '<p class="s-meta"><span class="badge' + (inst.typeShort === '준시장형' ? ' q' : '') + '">' + esc(inst.type) + '</span>' +
      esc(inst.ministry || '') + ' · 기관코드 ' + esc(inst.apbaId) +
      (inst.submittedDate ? ' · 제출 ' + esc(inst.submittedDate) : '') + '</p>';

    html += '<div class="s-grid">';
    YEARS.forEach(function (y) {
      var yr = yearOf(inst, y) || {};
      html += '<div class="s-cell"><div class="y">' + y + '년</div>' +
        '<div class="a">' + (yr.donationOfficial === null || yr.donationOfficial === undefined ? '–' : num(yr.donationOfficial) + '원') + '</div>' +
        '<div class="v">봉사 ' + (yr.volunteerOfficial === null || yr.volunteerOfficial === undefined ? '–' : num(yr.volunteerOfficial) + '회') + '</div></div>';
    });
    html += '</div>';

    html += '<p class="muted" style="font-size:12.5px;margin:0">3년 합계 <strong style="color:var(--text)">' + won(total) + '</strong>' +
      (g === null ? '' : ' · 2024→2025 ' + (g >= 0 ? '▲' : '▼') + Math.abs(g).toFixed(1) + '%') + '</p>';

    /* 연도별 상세 표 */
    html += '<div class="s-section"><h4>기부 상세 (첨부 엑셀 파싱)</h4><table class="s-table"><thead><tr>' +
      '<th>연도</th><th>건수</th><th>기부처</th><th>기간</th><th>공시 일치</th></tr></thead><tbody>';
    YEARS.forEach(function (y) {
      var yr = yearOf(inst, y) || {};
      var p = yr.parsed;
      var period = (p && p.first_date) ? (p.first_date + '~' + (p.last_date || '')) : '–';
      var ok = !p ? '–' : (p.matchOfficial === true ? '일치' : (p.matchOfficial === false ? '차이' : '–'));
      html += '<tr><td>' + y + '</td><td>' + (p ? num(p.count) : '–') + '</td><td>' + (p ? num(p.recipient_count) : '–') + '</td>' +
        '<td style="font-size:11.5px">' + esc(period) + '</td><td>' + ok + '</td></tr>';
    });
    html += '</tbody></table>';

    var p25 = (yearOf(inst, 2025) || {}).parsed;
    if (p25 && p25.top_recipients && p25.top_recipients.length) {
      html += '<div class="s-section"><h4>2025년 주요 기부처</h4><div class="top-list">';
      p25.top_recipients.forEach(function (t) {
        html += '<div class="top-item"><span>' + esc(t.name) + '</span><span>' + num(t.amount) + '원</span></div>';
      });
      html += '</div></div>';
    }

    var notes = [];
    YEARS.forEach(function (y) {
      var p = (yearOf(inst, y) || {}).parsed;
      if (p && p.note) notes.push(y + '년 ' + p.note);
    });
    if (notes.length) {
      html += '<p class="note">⚠ ' + esc(notes.join(' / ')) + '. 공시 본문 금액을 기준으로 표시합니다.</p>';
    }

    /* 첨부파일 */
    html += '<div class="s-section"><h4>원문·첨부파일</h4><div class="files">';
    html += '<a class="file-link" href="' + esc(inst.alioPageUrl) + '" target="_blank" rel="noopener">' +
      '<span class="ext">ALIO</span><span class="fname">공시 원문 보기 (사회공헌 활동)</span><span class="arrow">↗</span></a>';
    YEARS.forEach(function (y) {
      var yr = yearOf(inst, y) || {};
      if (yr.donationFile) {
        html += '<a class="file-link" href="' + esc(yr.donationFile.url) + '" target="_blank" rel="noopener">' +
          '<span class="ext">' + esc(yr.donationFile.type || 'XLS') + '</span>' +
          '<span class="fname">' + y + ' 기부내역 · ' + esc(yr.donationFile.name) + '</span><span class="arrow">⬇</span></a>';
      }
      if (yr.volunteerFile) {
        html += '<a class="file-link" href="' + esc(yr.volunteerFile.url) + '" target="_blank" rel="noopener">' +
          '<span class="ext">' + esc(yr.volunteerFile.type || 'PDF') + '</span>' +
          '<span class="fname">' + y + ' 봉사실적 · ' + esc(yr.volunteerFile.name) + '</span><span class="arrow">⬇</span></a>';
      }
    });
    html += '</div></div>';

    $('sheet-body').innerHTML = html;
    $('sheet').hidden = false;
    document.body.style.overflow = 'hidden';
    var btn = document.querySelector('.sheet-close');
    if (btn) btn.focus();
  }

  function closeSheet() {
    $('sheet').hidden = true;
    document.body.style.overflow = '';
    state.current = null;
    state.rcurrent = null;
  }

  function openById(id) {
    var inst = null;
    for (var i = 0; i < state.insts.length; i++) {
      if (state.insts[i].apbaId === id) { inst = state.insts[i]; break; }
    }
    if (!inst) return;
    state.current = inst;
    renderSheet(inst);
  }

  /* ----------------------------- 렌더: 전체 ----------------------------- */
  function render() {
    var list = filtered();
    $('table-wrap').hidden = list.length === 0;
    $('empty').hidden = list.length !== 0;
    $('result-count').textContent = list.length + '개 기관';
    renderTable(list);
    renderCards(list);
  }

  /* ----------------------------- 이벤트 ----------------------------- */
  function bind() {
    var q = $('q');
    var timer = null;
    q.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        state.q = q.value;
        render();
      }, 140);
    });

    $('type-chips').addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-type]');
      if (!btn) return;
      state.type = btn.getAttribute('data-type');
      Array.prototype.forEach.call(this.querySelectorAll('.chip'), function (c) {
        c.classList.toggle('is-on', c === btn);
      });
      render();
    });

    $('year-chips').addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-year]');
      if (!btn) return;
      state.year = btn.getAttribute('data-year');
      Array.prototype.forEach.call(this.querySelectorAll('.chip'), function (c) {
        c.classList.toggle('is-on', c === btn);
      });
      render();
    });

    $('sort').addEventListener('change', function (e) {
      state.sort = e.target.value;
      render();
    });

    function delegatedClick(e) {
      var target = e.target.closest('[data-id]');
      if (!target) return;
      if (e.target.closest('a')) return;
      openById(target.getAttribute('data-id'));
    }
    $('tbl-body').addEventListener('click', delegatedClick);
    $('card-list').addEventListener('click', delegatedClick);

    /* ---------- 탭 전환 ---------- */
    function switchTab(tab) {
      state.tab = tab;
      $('view-inst').hidden = tab !== 'inst';
      $('view-recipients').hidden = tab !== 'recipients';
      Array.prototype.forEach.call(document.querySelectorAll('.tab'), function (b) {
        var on = b.getAttribute('data-tab') === tab;
        b.classList.toggle('is-on', on);
        b.setAttribute('aria-selected', on ? 'true' : 'false');
      });
    }
    Array.prototype.forEach.call(document.querySelectorAll('.tab'), function (b) {
      b.addEventListener('click', function () { switchTab(b.getAttribute('data-tab')); });
    });
    state.switchTab = switchTab;

    /* ---------- 기부처 검색·필터 ---------- */
    var rq = $('rq');
    var rTimer = null;
    rq.addEventListener('input', function () {
      clearTimeout(rTimer);
      rTimer = setTimeout(function () {
        state.rq = rq.value;
        state.rlimit = 200;
        renderRecipients();
      }, 140);
    });

    $('r-year-chips').addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-ryear]');
      if (!btn) return;
      state.ryear = btn.getAttribute('data-ryear');
      state.rlimit = 200;
      Array.prototype.forEach.call(this.querySelectorAll('.chip'), function (c) {
        c.classList.toggle('is-on', c === btn);
      });
      renderRecipients();
    });

    $('r-sort').addEventListener('change', function (e) {
      state.rsort = e.target.value;
      state.rlimit = 200;
      renderRecipients();
    });

    $('r-more').addEventListener('click', function () {
      state.rlimit += 200;
      renderRecipients();
    });

    function delegatedRecipient(e) {
      var target = e.target.closest('[data-rname]');
      if (!target) return;
      if (e.target.closest('a')) return;
      openRecipient(target.getAttribute('data-rname'));
    }
    $('rtbl-body').addEventListener('click', delegatedRecipient);
    $('rcard-list').addEventListener('click', delegatedRecipient);

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !$('sheet').hidden) closeSheet();
      if ((e.key === 'Enter' || e.key === ' ') && document.activeElement && document.activeElement.getAttribute('data-id')) {
        e.preventDefault();
        openById(document.activeElement.getAttribute('data-id'));
      }
      if ((e.key === 'Enter' || e.key === ' ') && document.activeElement && document.activeElement.getAttribute('data-rname')) {
        e.preventDefault();
        openRecipient(document.activeElement.getAttribute('data-rname'));
      }
    });

    $('sheet').addEventListener('click', function (e) {
      if (e.target.closest('[data-close]')) closeSheet();
    });

    $('csv-btn').setAttribute('href', CSV_URL);
  }

  /* ----------------------------- 시작 ----------------------------- */
  function start(data) {
    state.data = data;
    state.insts = data.institutions || [];
    $('loading').hidden = true;
    $('alio-btn').setAttribute('href', 'https://www.alio.go.kr/item/itemOrganList.do?reportFormRootNo=' +
      ((data.source && data.source.reportFormRootNo) || '21502'));
    renderSummary();
    renderTrend();
    bind();
    render();
    if (!recipientStats()) {
      $('tab-recipients').hidden = true;
    } else {
      renderRecipientSummary();
      renderFieldBars();
      renderRecipients();
    }
  }

  function fail(err) {
    $('loading').hidden = true;
    var box = $('error');
    box.hidden = false;
    box.textContent = '데이터를 불러오지 못했습니다. (data/social_data.json) — ' + (err && err.message ? err.message : err);
  }

  function load() {
    if (!window.fetch) { fail('이 브라우저는 fetch를 지원하지 않습니다.'); return; }
    fetch(DATA_URL, { cache: 'no-cache' })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(start)
      .catch(fail);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', load);
  } else {
    load();
  }
})();
