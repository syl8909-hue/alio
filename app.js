/* ==========================================================================
   공기업 사회공헌 5개년 비교 — app.js
   외부 라이브러리 없음 · ES2017 이하 문법만 사용
   통계 기간(2021~2025 / 2023~2025 / 단일 연도)을 두 탭에서 함께 쓴다.
   ========================================================================== */
(function () {
  'use strict';

  var DATA_URL = './data/social_data.json';
  var CSV_URL = './data/alio_social_public_corp_5yr.csv';
  var RECIPIENT_CSV_URL = './data/alio_recipients_5yr.csv';
  var YEARS_ALL = [2021, 2022, 2023, 2024, 2025];

  var PERIODS = [
    { key: '2021-2025', label: '2021~2025 (5년)', years: [2021, 2022, 2023, 2024, 2025] },
    { key: '2023-2025', label: '2023~2025 (3년)', years: [2023, 2024, 2025] },
    { key: '2025', label: '2025년', years: [2025] },
    { key: '2024', label: '2024년', years: [2024] },
    { key: '2023', label: '2023년', years: [2023] },
    { key: '2022', label: '2022년', years: [2022] },
    { key: '2021', label: '2021년', years: [2021] }
  ];
  var DEFAULT_PERIOD = '2021-2025';

  var state = {
    data: null,
    insts: [],
    q: '',
    type: '전체',
    period: DEFAULT_PERIOD,
    sort: 'amount-desc',
    current: null,
    tab: 'inst',
    rq: '',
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
    return (p > 0 ? '+' : '') + p.toFixed(1) + '%';
  }

  /* --------------------------- 기간 도우미 --------------------------- */
  function periodInfo(key) {
    for (var i = 0; i < PERIODS.length; i++) {
      if (PERIODS[i].key === key) return PERIODS[i];
    }
    return PERIODS[0];
  }

  function pYears() { return periodInfo(state.period).years; }

  function pIsMulti() { return pYears().length > 1; }

  function pWord() {
    var n = pYears().length;
    return n > 1 ? n + '개년' : pYears()[0] + '년';
  }

  function pRange() {
    var ys = pYears();
    return ys.length > 1 ? ys[0] + '–' + ys[ys.length - 1] : String(ys[0]);
  }

  function pSumLabel() {
    var n = pYears().length;
    return n > 1 ? n + '년 합계' : pYears()[0] + '년';
  }

  function pTag() {
    var ys = pYears();
    return ys.length > 1 ? ys[0] + '-' + ys[ys.length - 1] : String(ys[0]);
  }

  function yearOf(inst, y) {
    return (inst.years && inst.years[String(y)]) || null;
  }

  function amountOf(inst, y) {
    var yr = yearOf(inst, y);
    return yr ? yr.donationOfficial : null;
  }

  function sumPeriod(inst) {
    var ys = pYears(), t = 0, any = false;
    for (var i = 0; i < ys.length; i++) {
      var v = amountOf(inst, ys[i]);
      if (v !== null && v !== undefined) { t += v; any = true; }
    }
    return any ? t : null;
  }

  function growthOf(inst) {
    var ys = pYears();
    if (ys.length < 2) return null;
    return pct(amountOf(inst, ys[ys.length - 1]), amountOf(inst, ys[ys.length - 2]));
  }

  function sortAmount(inst) {
    return pIsMulti() ? sumPeriod(inst) : amountOf(inst, pYears()[0]);
  }

  function officialTotal() {
    var per = (state.data && state.data.summary && state.data.summary.perYear) || {};
    var ys = pYears(), t = 0;
    for (var i = 0; i < ys.length; i++) {
      t += (per[String(ys[i])] || {}).donationTotalOfficial || 0;
    }
    return t;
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

  function yearIndex(y) {
    for (var i = 0; i < YEARS_ALL.length; i++) {
      if (YEARS_ALL[i] === Number(y)) return i;
    }
    return -1;
  }

  function indexedSum(values) {
    var ys = pYears(), t = 0;
    for (var i = 0; i < ys.length; i++) {
      var idx = yearIndex(ys[i]);
      if (idx !== -1) t += (values && values[idx]) || 0;
    }
    return t;
  }

  function recAmount(r) { return indexedSum(r.years); }

  function recCount(r) { return r.counts ? indexedSum(r.counts) : 0; }

  function recCorpAmount(c) { return indexedSum(c.years); }

  function recCorpCount(c) {
    if (c.counts) return indexedSum(c.counts);
    return 0;
  }

  function recCorpCountOf(r) {
    var n = 0;
    for (var i = 0; i < (r.corps || []).length; i++) {
      if (recCorpAmount(r.corps[i]) > 0) n++;
    }
    return n;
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
      if (recAmount(r) <= 0) return false;
      if (!q) return true;
      return recSearchText(r).indexOf(q) !== -1;
    });

    var sort = state.rsort;
    list.sort(function (a, b) {
      if (sort === 'name') return a.name.localeCompare(b.name, 'ko');
      if (sort === 'corp-desc') {
        var ac = recCorpCountOf(a), bc = recCorpCountOf(b);
        if (bc !== ac) return bc - ac;
        return recAmount(b) - recAmount(a);
      }
      if (sort === 'count-desc') {
        var an = recCount(a), bn = recCount(b);
        if (bn !== an) return bn - an;
        return recAmount(b) - recAmount(a);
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

  /* 선택 기간 기준 분야별 집계 */
  function periodCategories() {
    var stats = recipientStats();
    if (!stats) return [];
    var map = {}, order = [], total = 0;
    (stats.categories || []).forEach(function (c) {
      map[c.key] = { key: c.key, label: c.label, amount: 0, count: 0, recipients: 0 };
      order.push(c.key);
    });
    (stats.recipients || []).forEach(function (r) {
      var a = recAmount(r);
      if (a <= 0) return;
      if (!map[r.cat]) {
        map[r.cat] = { key: r.cat, label: catLabel(r.cat), amount: 0, count: 0, recipients: 0 };
        order.push(r.cat);
      }
      map[r.cat].amount += a;
      map[r.cat].count += recCount(r);
      map[r.cat].recipients += 1;
      total += a;
    });
    return order.map(function (k) {
      var c = map[k];
      c.share = total ? Math.round(c.amount / total * 10000) / 100 : 0;
      return c;
    });
  }

  function attributedAmount() {
    var stats = recipientStats();
    if (!stats) return 0;
    var t = 0;
    (stats.recipients || []).forEach(function (r) { t += recAmount(r); });
    return t;
  }

  function positiveTotal() {
    var stats = recipientStats();
    if (!stats) return 0;
    var t = 0;
    (stats.recipients || []).forEach(function (r) {
      var a = recAmount(r);
      if (a > 0) t += a;
    });
    return t;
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
        var ag = growthOf(a), bg = growthOf(b);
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
    var ys = pYears();
    $('hero-count').textContent = s.institutionCount;
    $('stat-inst').textContent = s.institutionCount + '개사';
    $('stat-inst-sub').textContent = '시장형 ' + s.marketTypeCount + ' · 준시장형 ' + s.quasiMarketTypeCount;

    $('stat-total-label').textContent = pWord() + ' 기부금액 합계';
    var total = officialTotal();
    $('stat-total').innerHTML = '<small>' + compact(total) + '</small>원';
    $('stat-total-sub').textContent = won(total) + ' · ' + pRange() + ' 공시 금액';

    var totalSlots = s.institutionCount * ys.length;
    var covered = 0, parsed = 0;
    for (var i = 0; i < state.insts.length; i++) {
      for (var j = 0; j < ys.length; j++) {
        var y = yearOf(state.insts[i], ys[j]);
        if (y && y.donationOfficial !== null && y.donationOfficial !== undefined) covered++;
        if (y && y.parsed) parsed++;
      }
    }
    $('stat-covered').textContent = covered + '/' + totalSlots;
    $('stat-covered-sub').textContent = '기관 ' + s.institutionCount + '개사 × ' + (ys.length > 1 ? ys.length + '개년' : '1년') + ' 공시';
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
    var ys = pYears();
    var vals = ys.map(function (y) { return (per[String(y)] || {}).donationTotalOfficial || 0; });
    var max = Math.max.apply(null, vals) || 1;

    var html = '';
    for (var i = 0; i < ys.length; i++) {
      var v = vals[i];
      var h = Math.max(6, Math.round((v / max) * 100));
      var delta = i > 0 ? pct(v, vals[i - 1]) : null;
      var cls = delta === null ? '' : (delta >= 0 ? 'up' : 'down');
      var arrow = delta === null ? '' : (delta >= 0 ? '▲ ' : '▼ ');
      html += '<div class="trend-col">' +
        '<div class="trend-bar-wrap"><div class="trend-bar" style="height:' + h + '%"></div></div>' +
        '<div><div class="trend-year">' + ys[i] + '년</div>' +
        '<div class="trend-val">' + compact(v) + '원</div>' +
        '<div class="trend-delta ' + cls + '">' +
        (delta === null ? (pIsMulti() ? '기준연도' : '선택 연도') : arrow + Math.abs(delta).toFixed(1) + '%') +
        '</div></div>' +
        '</div>';
    }
    var trend = $('trend');
    trend.innerHTML = html;
    trend.style.gridTemplateColumns = ys.length === 1 ? 'minmax(0, 220px)' : 'repeat(' + ys.length + ', minmax(0, 1fr))';
    trend.className = 'trend' + (ys.length === 1 ? ' is-single' : '') + (ys.length >= 5 ? ' is-five' : '');

    var volFirst = (per[String(ys[0])] || {}).volunteerTotalOfficial || 0;
    if (ys.length > 1) {
      var volLast = (per[String(ys[ys.length - 1])] || {}).volunteerTotalOfficial || 0;
      $('trend-sub').textContent = '단위: 억원 · 봉사활동 ' + num(volFirst) + '회(' + ys[0] + ') → ' +
        num(volLast) + '회(' + ys[ys.length - 1] + ')';
    } else {
      $('trend-sub').textContent = '단위: 억원 · 봉사활동 ' + num(volFirst) + '회(' + ys[0] + ')';
    }
  }

  /* ---------------------- 렌더: 기부처 요약 ---------------------- */
  function renderRecipientSummary() {
    var stats = recipientStats();
    if (!stats) return;
    var list = [];
    (stats.recipients || []).forEach(function (r) {
      if (recAmount(r) > 0) list.push(r);
    });
    list.sort(function (a, b) {
      var av = recAmount(a), bv = recAmount(b);
      if (av !== bv) return bv - av;
      return a.name.localeCompare(b.name, 'ko');
    });
    var top = list[0];
    var pos = positiveTotal();
    var top10 = 0;
    for (var i = 0; i < Math.min(10, list.length); i++) top10 += recAmount(list[i]);
    var attr = attributedAmount();
    var periodRows = 0;
    list.forEach(function (r) { periodRows += recCount(r); });

    $('r-stat-count-label').textContent = '집계 기부처 (' + pWord() + ')';
    $('r-stat-count').textContent = group(list.length) + '곳';
    $('r-stat-count-sub').textContent = '선택 기간 기부행 ' + group(periodRows) + '건에서 집계 · 표기 통합 ' +
      group(stats.multiRawRecipientCount || 0) + '곳';

    $('r-stat-top1-label').textContent = '1위 기부처 (' + (pIsMulti() ? pWord() + ' 누적' : pWord()) + ')';
    $('r-stat-top1').textContent = top ? top.name : '–';
    $('r-stat-top1-sub').textContent = top
      ? won(recAmount(top)) + ' · 공기업 ' + recCorpCountOf(top) + '개사'
      : '–';

    $('r-stat-conc').textContent = (pos ? (top10 / pos * 100) : 0).toFixed(1) + '%';
    $('r-stat-conc-sub').textContent = '상위 10곳 ' + compact(top10) + '원';

    $('r-stat-amount').innerHTML = '<small>' + compact(attr) + '</small>원';
    $('r-stat-amount-sub').textContent = '공시 합계 대비 ' +
      (officialTotal() ? (attr / officialTotal() * 100) : 0).toFixed(1) + '% · 기부처 기재 ' +
      group(periodRows) + '행';
  }

  function renderFieldBars() {
    if (!recipientStats()) return;
    var cats = periodCategories();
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
    $('field-sub').textContent = '기부처 이름 키워드 자동 분류 · ' + (pIsMulti() ? pWord() + ' 누적' : pWord());
    var etc = null;
    cats.forEach(function (c) { if (c.key === 'etc') etc = c; });
    $('field-note').textContent = (recipientStats().note || '기부 분야는 기부처 이름의 키워드로 자동 분류한 참고값입니다.') +
      (etc ? ' ‘기타’ ' + etc.share.toFixed(1) + '%는 이름만으로 분류하기 어려운 기업 사회공헌재단·법인 등입니다.' : '');
  }

  /* ---------------------- 렌더: 기부처 표/카드 ---------------------- */
  function recHeadHtml() {
    var h = '<tr><th class="left" style="width:40px">#</th><th class="left">기부처</th><th class="left">분야</th>';
    if (pIsMulti()) {
      pYears().forEach(function (y) { h += '<th>' + y + '</th>'; });
      h += '<th>' + pSumLabel() + '</th>';
    } else {
      h += '<th>' + pYears()[0] + ' 금액</th>';
    }
    return h + '<th>건수</th><th>참여 공기업</th></tr>';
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
      if (pIsMulti()) {
        pYears().forEach(function (y) {
          var i = yearIndex(y);
          html += '<td>' + num(r.years[i]) + '</td>';
        });
        html += '<td><span class="r-amount">' + num(recAmount(r)) + '</span></td>';
      } else {
        html += '<td><span class="r-amount">' + num(recAmount(r)) + '</span></td>';
      }
      html += '<td>' + num(recCount(r)) + '<span class="r-sub">건</span></td>';
      html += '<td>' + recCorpCountOf(r) + '<span class="r-sub">개사</span></td>';
      html += '</tr>';
    });
    $('rtbl-body').innerHTML = html;
    var rt = $('rtbl');
    if (rt) rt.className = (pIsMulti() && pYears().length >= 5) ? 'is-wide' : '';
  }

  function renderRecipientCards(list) {
    var html = '';
    list.forEach(function (r) {
      var max = 0;
      pYears().forEach(function (y) {
        var v = r.years[yearIndex(y)] || 0;
        if (v > max) max = v;
      });
      html += '<article class="card" data-rname="' + esc(r.name) + '" role="button" tabindex="0" aria-label="' + esc(r.name) + ' 상세 보기">';
      html += '<div class="card-head"><div><p class="card-title">' + esc(r.name) + '</p>' +
        '<p class="card-meta"><span class="cat ' + esc(r.cat) + '">' + esc(catLabel(r.cat)) + '</span> ' +
        '공기업 ' + recCorpCountOf(r) + '개사 · ' + num(recCount(r)) + '건</p></div>' +
        '<div class="card-total"><b>' + compact(recAmount(r)) + '</b><span>' + pSumLabel() + '</span></div></div>';
      html += '<div class="year-rows">';
      pYears().forEach(function (y) {
        var v = r.years[yearIndex(y)] || 0;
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
    var shown = list.slice(0, state.rlimit);
    $('rtable-wrap').hidden = list.length === 0;
    $('r-empty').hidden = list.length !== 0;
    $('r-result-count').textContent = group(list.length) + '곳' +
      (shown.length < list.length ? ' · ' + group(shown.length) + '곳 표시' : '');
    $('r-result-sub').textContent = (pIsMulti() ? pRange() + ' 누적' : pYears()[0] + '년') + ' 금액 기준 · ' +
      ({ 'amount-desc': '금액순', 'corp-desc': '참여 공기업 수순', 'count-desc': '건수순', 'name': '가나다순' }[state.rsort] || '');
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
      '공기업 ' + recCorpCountOf(r) + '개사 · 기부 ' + num(recCount(r)) + '건 · ' + pSumLabel() +
      ' <strong style="color:var(--text)">' + won(recAmount(r)) + '</strong></p>';

    html += '<div class="s-grid">';
    pYears().forEach(function (y) {
      var v = r.years[yearIndex(y)] || 0;
      html += '<div class="s-cell"><div class="y">' + y + '년</div>' +
        '<div class="a">' + num(v) + '원</div>' +
        '<div class="v">' + compact(v) + '원 · ' + num(r.counts ? r.counts[yearIndex(y)] : 0) + '건</div></div>';
    });
    html += '</div>';

    html += '<div class="s-section"><h4>공기업별 기부 내역</h4><div class="table-scroll">' +
      '<table class="s-table corps"><thead><tr><th>공기업</th>';
    pYears().forEach(function (y) { html += '<th>' + y + '</th>'; });
    html += '<th>합계</th><th>건수</th></tr></thead><tbody>';
    r.corps.forEach(function (c) {
      if (recCorpAmount(c) <= 0) return;
      html += '<tr><td title="' + esc(c.corp) + '">' + esc(c.corp) + '</td>';
      pYears().forEach(function (y) { html += '<td>' + num(c.years[yearIndex(y)] || 0) + '</td>'; });
      html += '<td>' + num(recCorpAmount(c)) + '</td><td>' + num(recCorpCount(c)) + '</td></tr>';
    });
    html += '</tbody><tfoot><tr><td>합계</td>';
    pYears().forEach(function (y) { html += '<td>' + num(r.years[yearIndex(y)] || 0) + '</td>'; });
    html += '<td>' + num(recAmount(r)) + '</td><td>' + num(recCount(r)) + '</td></tr></tfoot></table></div></div>';

    function rawRow(v) {
      return '<div class="raw-item"><span class="raw-name">' + esc(v.name) + '</span>' +
        '<span class="raw-amt">' + num(v.amount) + '원</span>' +
        '<span class="raw-cnt">' + num(v.count) + '건</span></div>';
    }
    var raws = r.raws || [];
    html += '<div class="s-section"><h4>원본 표기 (엑셀 기재 ' + raws.length + '가지 · 전체 5개년)</h4><div class="raw-list">';
    raws.slice(0, 8).forEach(function (v) { html += rawRow(v); });
    html += '</div>';
    if (raws.length > 8) {
      html += '<details class="raw-more"><summary>나머지 ' + (raws.length - 8) + '가지 표기 보기</summary><div class="raw-list">';
      raws.slice(8).forEach(function (v) { html += rawRow(v); });
      html += '</div></details>';
    }
    html += '</div>';

    html += '<p class="note">분야 분류는 기부처 이름의 키워드로 자동 분류한 참고값입니다. 표기 통일은 원본 표기를 대표 기부처로 묶어 합산한 것입니다. 원본 표기별 금액은 전체 5개년 기준입니다.</p>';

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
    if (pIsMulti()) {
      pYears().forEach(function (y) { h += '<th>' + y + '</th>'; });
      var ys = pYears();
      var d = String(ys[ys.length - 2]).slice(2) + '→' + String(ys[ys.length - 1]).slice(2);
      h += '<th>' + pSumLabel() + '</th><th>' + d + '</th><th>공시</th>';
    } else {
      h += '<th>' + pYears()[0] + ' 기부금액</th><th>봉사활동</th><th>기부 건수</th><th>주요 기부처</th><th>공시</th>';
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
    var ys = pYears();
    var maxByYear = {};
    if (pIsMulti()) {
      ys.forEach(function (y) {
        var m = 0;
        list.forEach(function (inst) {
          var v = amountOf(inst, y);
          if (v && v > m) m = v;
        });
        maxByYear[y] = m;
      });
    } else {
      var m1 = 0;
      list.forEach(function (inst) {
        var v = amountOf(inst, ys[0]);
        if (v && v > m1) m1 = v;
      });
      maxByYear[ys[0]] = m1;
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

      if (pIsMulti()) {
        ys.forEach(function (y) { html += cellAmount(inst, y, maxByYear[y], true); });
        var t = sumPeriod(inst);
        html += '<td><span class="amt">' + (t === null ? '–' : num(t)) + '</span></td>';
        var g = growthOf(inst);
        var gcls = g === null ? '' : (g >= 0 ? 'delta-up' : 'delta-down');
        html += '<td><span class="' + gcls + '">' + (g === null ? '–' : (g >= 0 ? '▲' : '▼') + Math.abs(g).toFixed(1) + '%') + '</span></td>';
        html += '<td><a href="' + esc(inst.alioPageUrl) + '" target="_blank" rel="noopener" onclick="event.stopPropagation()" aria-label="ALIO 공시 원문">↗</a></td>';
      } else {
        var yr = yearOf(inst, ys[0]) || {};
        var p = yr.parsed || {};
        html += cellAmount(inst, ys[0], maxByYear[ys[0]], false);
        html += '<td>' + (yr.volunteerOfficial !== null && yr.volunteerOfficial !== undefined
          ? num(yr.volunteerOfficial) + '<span class="sub-val">회</span>' : '–');
        html += (p.matchOfficial === false) ? '<span class="flag" title="공시 금액과 첨부 엑셀 합계가 다릅니다">⚠</span>' : '';
        html += '</td>';
        html += '<td>' + (p.count ? num(p.count) + '<span class="sub-val">건</span>' : '–') + '</td>';
        var top = p.top_recipients && p.top_recipients[0];
        html += '<td class="left" style="max-width:170px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' +
          (top ? esc(top.name) : '–') + '</td>';
        html += '<td><a href="' + esc(inst.alioPageUrl) + '" target="_blank" rel="noopener" onclick="event.stopPropagation()" aria-label="ALIO 공시 원문">↗</a></td>';
      }
      html += '</tr>';
    });
    $('tbl-body').innerHTML = html;
    var tbl = $('tbl');
    if (tbl) tbl.className = pIsMulti() && ys.length >= 5 ? 'is-wide' : '';
  }

  /* ----------------------------- 렌더: 카드 ----------------------------- */
  function renderCards(list) {
    var html = '';
    list.forEach(function (inst) {
      var ys = pYears();
      var max = 0;
      ys.forEach(function (y) {
        var v = amountOf(inst, y);
        if (v && v > max) max = v;
      });
      var total = sumPeriod(inst);
      html += '<article class="card" data-id="' + esc(inst.apbaId) + '" role="button" tabindex="0" aria-label="' + esc(inst.name) + ' 상세 보기">';
      html += '<div class="card-head"><div><p class="card-title">' + esc(inst.name) + '</p>' +
        '<p class="card-meta"><span class="badge' + (inst.typeShort === '준시장형' ? ' q' : '') + '">' + esc(inst.typeShort) + '</span> ' +
        esc(inst.ministry || '') + '</p></div>' +
        '<div class="card-total"><b>' + compact(total) + '</b><span>' + pSumLabel() + '</span></div></div>';
      html += '<div class="year-rows">';
      ys.forEach(function (y) {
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
    var ys = pYears();
    var total = sumPeriod(inst);
    var g = growthOf(inst);
    var html = '';
    html += '<h3 id="sheet-title">' + esc(inst.name) + '</h3>';
    html += '<p class="s-meta"><span class="badge' + (inst.typeShort === '준시장형' ? ' q' : '') + '">' + esc(inst.type) + '</span>' +
      esc(inst.ministry || '') + ' · 기관코드 ' + esc(inst.apbaId) +
      (inst.submittedDate ? ' · 제출 ' + esc(inst.submittedDate) : '') + '</p>';

    html += '<div class="s-grid">';
    ys.forEach(function (y) {
      var yr = yearOf(inst, y) || {};
      html += '<div class="s-cell"><div class="y">' + y + '년</div>' +
        '<div class="a">' + (yr.donationOfficial === null || yr.donationOfficial === undefined ? '–' : num(yr.donationOfficial) + '원') + '</div>' +
        '<div class="v">봉사 ' + (yr.volunteerOfficial === null || yr.volunteerOfficial === undefined ? '–' : num(yr.volunteerOfficial) + '회') + '</div></div>';
    });
    html += '</div>';

    html += '<p class="muted" style="font-size:12.5px;margin:0">' + pSumLabel() + ' <strong style="color:var(--text)">' + won(total) + '</strong>' +
      (g === null ? '' : ' · ' + ys[ys.length - 2] + '→' + ys[ys.length - 1] + ' ' + (g >= 0 ? '▲' : '▼') + Math.abs(g).toFixed(1) + '%') + '</p>';

    /* 연도별 상세 표 */
    html += '<div class="s-section"><h4>기부 상세 (첨부 엑셀 파싱)</h4><table class="s-table"><thead><tr>' +
      '<th>연도</th><th>건수</th><th>기부처</th><th>기간</th><th>공시 일치</th></tr></thead><tbody>';
    ys.forEach(function (y) {
      var yr = yearOf(inst, y) || {};
      var p = yr.parsed;
      var period = (p && p.first_date) ? (p.first_date + '~' + (p.last_date || '')) : '–';
      var ok = !p ? '–' : (p.matchOfficial === true ? '일치' : (p.matchOfficial === false ? '차이' : '–'));
      html += '<tr><td>' + y + '</td><td>' + (p ? num(p.count) : '–') + '</td><td>' + (p ? num(p.recipient_count) : '–') + '</td>' +
        '<td style="font-size:11.5px">' + esc(period) + '</td><td>' + ok + '</td></tr>';
    });
    html += '</tbody></table>';

    var lastY = ys[ys.length - 1];
    var pLast = (yearOf(inst, lastY) || {}).parsed;
    if (pLast && pLast.top_recipients && pLast.top_recipients.length) {
      html += '<div class="s-section"><h4>' + lastY + '년 주요 기부처</h4><div class="top-list">';
      pLast.top_recipients.forEach(function (t) {
        html += '<div class="top-item"><span>' + esc(t.name) + '</span><span>' + num(t.amount) + '원</span></div>';
      });
      html += '</div></div>';
    }

    var notes = [];
    ys.forEach(function (y) {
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
    ys.forEach(function (y) {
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

  /* ----------------------------- CSV 생성 ----------------------------- */
  function csvCell(v) {
    var s = (v === null || v === undefined) ? '' : String(v);
    if (/[",\r\n]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
    return s;
  }

  function csvText(rows) {
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var cells = [];
      for (var j = 0; j < rows[i].length; j++) cells.push(csvCell(rows[i][j]));
      out.push(cells.join(','));
    }
    return out.join('\r\n') + '\r\n';
  }

  function buildCorpCsv() {
    var ys = pYears();
    var rows = [[
      '기관유형', '기관명', '기관코드', '주무부처', '연도',
      '기부금액(원)', '봉사활동횟수', '기부건수(엑셀)', '기부처수(엑셀)',
      '기부기간', '최다기부처', '기부파일', '봉사파일', 'ALIO 공시 링크'
    ]];
    state.insts.forEach(function (inst) {
      ys.forEach(function (y) {
        var yr = yearOf(inst, y) || {};
        var p = yr.parsed || {};
        var top = (p.top_recipients || [{}])[0];
        var period = p.first_date ? (p.first_date + ' ~ ' + (p.last_date || '')) : '';
        rows.push([
          inst.type, inst.name, inst.apbaId, inst.ministry, y,
          yr.donationOfficial === null || yr.donationOfficial === undefined ? '' : yr.donationOfficial,
          yr.volunteerOfficial === null || yr.volunteerOfficial === undefined ? '' : yr.volunteerOfficial,
          p.count || '', p.recipient_count || '', period,
          top.name || '', (yr.donationFile || {}).name || '', (yr.volunteerFile || {}).name || '',
          inst.alioPageUrl
        ]);
      });
    });
    return csvText(rows);
  }

  function buildRecipientCsv() {
    var stats = recipientStats();
    if (!stats) return '';
    var ys = pYears();
    var list = [];
    (stats.recipients || []).forEach(function (r) {
      if (recAmount(r) > 0) list.push(r);
    });
    list.sort(function (a, b) {
      var av = recAmount(a), bv = recAmount(b);
      if (av !== bv) return bv - av;
      return a.name.localeCompare(b.name, 'ko');
    });

    var header = ['순위', '대표기부처', '분야'];
    ys.forEach(function (y) { header.push(y + '년(원)'); });
    header.push('합계(원)', '기부건수', '기부공기업수', '공기업별내역', '원본표기(전체 5개년)');
    var rows = [header];

    list.forEach(function (r, idx) {
      var detail = [];
      (r.corps || []).forEach(function (c) {
        var amt = recCorpAmount(c);
        if (amt <= 0) return;
        var parts = [];
        ys.forEach(function (y) {
          var v = c.years[yearIndex(y)] || 0;
          parts.push(y + ':' + group(v));
        });

        detail.push(c.corp + ' ' + parts.join(' / '));
      });
      var raws = [];
      (r.raws || []).forEach(function (v) {
        raws.push(v.name + '(' + group(v.amount) + '원, ' + v.count + '건)');
      });
      var row = [idx + 1, r.name, catLabel(r.cat)];
      ys.forEach(function (y) { row.push(r.years[yearIndex(y)] || 0); });
      row.push(recAmount(r), recCount(r), recCorpCountOf(r), detail.join(' | '), raws.join('; '));
      rows.push(row);
    });
    return csvText(rows);
  }

  function triggerDownload(el, text, filename) {
    if (!el) return;
    el.setAttribute('download', filename);
    try {
      if (window.Blob && window.URL && window.URL.createObjectURL) {
        if (el.__blobUrl && window.URL.revokeObjectURL) window.URL.revokeObjectURL(el.__blobUrl);
        el.__blobUrl = window.URL.createObjectURL(new Blob(['\ufeff' + text], { type: 'text/csv;charset=utf-8' }));
        el.setAttribute('href', el.__blobUrl);
        return;
      }
    } catch (e) { /* Blob 미지원 시 정적 파일 링크를 그대로 둔다 */ }
    el.setAttribute('href', el.id === 'recip-csv-btn' ? RECIPIENT_CSV_URL : CSV_URL);
  }

  function updateCsvLinks() {
    var tag = pTag();
    var c = $('csv-btn');
    var r = $('recip-csv-btn');
    if (c) c.setAttribute('download', 'alio_social_public_corp_' + tag + '.csv');
    if (r) r.setAttribute('download', 'alio_recipients_' + tag + '.csv');
  }

  /* CSV는 클릭 시점에 선택 기간으로 만들어 내려받는다 (매 렌더마다 1MB 문자열을 만들지 않는다). */
  function downloadCorpCsv() {
    triggerDownload($('csv-btn'), buildCorpCsv(), 'alio_social_public_corp_' + pTag() + '.csv');
  }

  function downloadRecipientCsv() {
    triggerDownload($('recip-csv-btn'), buildRecipientCsv(), 'alio_recipients_' + pTag() + '.csv');
  }

  /* ----------------------------- 기간 컨트롤 ----------------------------- */
  function syncPeriodControls() {
    var p = $('period');
    var r = $('r-period');
    if (p) p.value = state.period;
    if (r) r.value = state.period;
  }

  function renderAll() {
    if (!state.data) return;
    renderSummary();
    renderTrend();
    render();
    if (recipientStats()) {
      renderRecipientSummary();
      renderFieldBars();
      renderRecipients();
    }
    updateCsvLinks();
    syncPeriodControls();
  }

  function setPeriod(key) {
    state.period = periodInfo(key).key;
    state.rlimit = 200;
    renderAll();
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

    $('period').addEventListener('change', function (e) {
      setPeriod(e.target.value);
    });
    $('r-period').addEventListener('change', function (e) {
      setPeriod(e.target.value);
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
    $('recip-csv-btn').setAttribute('href', RECIPIENT_CSV_URL);
    $('csv-btn').addEventListener('click', downloadCorpCsv);
    $('recip-csv-btn').addEventListener('click', downloadRecipientCsv);
  }

  /* ----------------------------- 시작 ----------------------------- */
  function start(data) {
    state.data = data;
    state.insts = data.institutions || [];
    state.period = periodInfo(DEFAULT_PERIOD).key;
    $('loading').hidden = true;
    $('alio-btn').setAttribute('href', 'https://www.alio.go.kr/item/itemOrganList.do?reportFormRootNo=' +
      ((data.source && data.source.reportFormRootNo) || '21502'));
    bind();
    renderAll();
    if (!recipientStats()) {
      $('tab-recipients').hidden = true;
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
