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
  var OP_DATA_URL = './data/operating_profit_data.json';
  var OP_CSV_URL = './data/alio_operating_profit_5yr.csv';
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
    rcurrent: null,
    opData: null,
    opq: '',
    opType: '전체',
    opSort: 'op-desc',
    opCurrent: null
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
    el.setAttribute('href', el.id === 'recip-csv-btn' ? RECIPIENT_CSV_URL
      : (el.id === 'op-csv-btn' ? OP_CSV_URL : CSV_URL));
  }

  function updateCsvLinks() {
    var tag = pTag();
    var c = $('csv-btn');
    var r = $('recip-csv-btn');
    var o = $('op-csv-btn');
    if (c) c.setAttribute('download', 'alio_social_public_corp_' + tag + '.csv');
    if (r) r.setAttribute('download', 'alio_recipients_' + tag + '.csv');
    if (o) o.setAttribute('download', 'alio_operating_profit_' + tag + '.csv');
  }

  /* CSV는 클릭 시점에 선택 기간으로 만들어 내려받는다 (매 렌더마다 1MB 문자열을 만들지 않는다). */
  function downloadCorpCsv() {
    triggerDownload($('csv-btn'), buildCorpCsv(), 'alio_social_public_corp_' + pTag() + '.csv');
  }

  function downloadRecipientCsv() {
    triggerDownload($('recip-csv-btn'), buildRecipientCsv(), 'alio_recipients_' + pTag() + '.csv');
  }

  /* ==========================================================================
     영업이익 현황 (34. 요약 손익계산서)
     ========================================================================== */
  function opData() { return state.opData || null; }

  function opInsts() { return (opData() && opData().institutions) || []; }

  function opYear(inst, y) {
    return (inst.years && inst.years[String(y)]) || null;
  }

  function opProfit(inst, y) {
    var r = opYear(inst, y);
    return r ? r.operatingProfit : null;
  }

  function opRevenue(inst, y) {
    var r = opYear(inst, y);
    return r ? r.revenue : null;
  }

  function opNet(inst, y) {
    var r = opYear(inst, y);
    return r ? r.netIncome : null;
  }

  function opSum(inst) {
    var ys = pYears(), t = 0, any = false;
    for (var i = 0; i < ys.length; i++) {
      var v = opProfit(inst, ys[i]);
      if (v !== null && v !== undefined) { t += v; any = true; }
    }
    return any ? t : null;
  }

  function opRevSum(inst) {
    var ys = pYears(), t = 0, any = false;
    for (var i = 0; i < ys.length; i++) {
      var v = opRevenue(inst, ys[i]);
      if (v !== null && v !== undefined) { t += v; any = true; }
    }
    return any ? t : null;
  }

  function opMargin(inst) {
    var op = opSum(inst), rev = opRevSum(inst);
    if (op === null || !rev) return null;
    return op / rev * 100;
  }

  /* 기간 첫해→마지막해(단일 연도는 전년 대비) 증감. 적자 구간은 금액과 전환 여부로 보여준다. */
  function opDelta(inst) {
    var ys = pYears(), base, cur;
    if (ys.length > 1) {
      base = opProfit(inst, ys[0]);
      cur = opProfit(inst, ys[ys.length - 1]);
    } else {
      cur = opProfit(inst, ys[0]);
      base = opProfit(inst, ys[0] - 1);
    }
    if (cur === null || cur === undefined || base === null || base === undefined) return null;
    var diff = cur - base;
    var label;
    if (base <= 0 && cur > 0) label = '흑자전환';
    else if (base > 0 && cur <= 0) label = '적자전환';
    else if (base < 0 && cur < 0) label = diff > 0 ? '적자축소' : '적자확대';
    else {
      var p = base > 0 ? diff / base * 100 : null;
      label = p === null ? (diff >= 0 ? '▲' : '▼') : (p >= 0 ? '▲ ' : '▼ ') + Math.abs(p).toFixed(1) + '%';
    }
    return { diff: diff, label: label };
  }

  /* 원 금액을 '13조4,906억'처럼 줄여 쓴다. */
  function opShort(n) {
    if (n === null || n === undefined || isNaN(n)) return '–';
    n = Number(n);
    var sign = n < 0 ? '-' : '';
    var a = Math.abs(n);
    if (a >= 1e12) {
      var jo = Math.floor(a / 1e12);
      var eok = Math.round((a % 1e12) / 1e8);
      return sign + group(jo) + '조' + (eok ? group(eok) + '억' : '');
    }
    if (a >= 1e8) return sign + group(Math.round(a / 1e8)) + '억';
    if (a >= 1e4) return sign + group(Math.round(a / 1e4)) + '만';
    return sign + group(a);
  }

  function opTag(inst) {
    return '<span class="badge' + (inst.basis === '연결' ? '' : ' q') + '">' + esc(inst.basis || '–') + '</span>';
  }

  function opFiltered() {
    var q = state.opq.trim().toLowerCase();
    var list = opInsts().filter(function (inst) {
      if (state.opType !== '전체' && inst.typeShort !== state.opType) return false;
      if (!q) return true;
      var hay = (inst.name + ' ' + (inst.ministry || '') + ' ' + (inst.apbaId || '')).toLowerCase();
      return hay.indexOf(q) !== -1;
    });

    var sort = state.opSort;
    list.sort(function (a, b) {
      if (sort === 'name') return a.name.localeCompare(b.name, 'ko');
      if (sort === 'revenue-desc') {
        var ar = opRevSum(a), br = opRevSum(b);
        if (ar === null) ar = -1;
        if (br === null) br = -1;
        return br - ar;
      }
      if (sort === 'margin-desc') {
        var am = opMargin(a), bm = opMargin(b);
        if (am === null) am = -99999;
        if (bm === null) bm = -99999;
        return bm - am;
      }
      if (sort === 'growth-desc') {
        var ad = opDelta(a), bd = opDelta(b);
        var av = ad ? ad.diff : -Infinity, bv = bd ? bd.diff : -Infinity;
        return bv - av;
      }
      var aop = opSum(a), bop = opSum(b);
      if (aop === null) aop = -Infinity;
      if (bop === null) bop = -Infinity;
      if (sort === 'op-asc') return aop - bop;
      return bop - aop;
    });
    return list;
  }

  function opTotals() {
    var ys = pYears(), op = 0, rev = 0, pos = 0, neg = 0, zero = 0, counted = 0;
    var best = null, worst = null;
    opInsts().forEach(function (inst) {
      var v = opSum(inst);
      if (v === null) return;
      counted++;
      op += v;
      var r = opRevSum(inst);
      if (r !== null) rev += r;
      if (v > 0) pos++;
      else if (v < 0) neg++;
      else zero++;
      if (!best || v > best.v) best = { inst: inst, v: v };
      if (!worst || v < worst.v) worst = { inst: inst, v: v };
    });
    return { op: op, rev: rev, pos: pos, neg: neg, zero: zero, counted: counted,
             best: best, worst: worst, years: ys };
  }

  function renderOpSummary() {
    if (!opData()) return;
    var t = opTotals();
    $('op-stat-total-label').textContent = pWord() + ' 영업이익 합계';
    $('op-stat-total').innerHTML = (t.op < 0 ? '-' : '') + '<small>' + opShort(Math.abs(t.op)) + '</small>원';
    $('op-stat-total-sub').textContent = won(t.op) + ' · ' + pRange() + ' ' + t.counted + '개사 합계';

    $('op-stat-count').innerHTML = '<small>' + t.pos + '</small> / ' + t.neg;
    $('op-stat-count-sub').textContent = '흑자 ' + t.pos + '개사 · 적자 ' + t.neg + '개사' +
      (t.zero ? ' · 0원 ' + t.zero + '개사' : '') + ' (영업이익 기준)';

    var margin = t.rev ? t.op / t.rev * 100 : null;
    $('op-stat-margin').innerHTML = margin === null ? '–' : margin.toFixed(1) + '<small>%</small>';
    $('op-stat-margin-sub').textContent = '매출액 ' + (t.rev ? opShort(t.rev) + '원' : '–') + ' 대비';

    var useBest = t.worst && t.worst.v < 0 ? false : true;
    var focus = useBest ? t.best : t.worst;
    $('op-stat-worst-label').textContent = useBest ? '최대 흑자 기업' : '최대 적자 기업';
    $('op-stat-worst').textContent = focus ? focus.inst.name : '–';
    $('op-stat-worst-sub').textContent = focus ? won(focus.v) + ' · ' + pSumLabel() : '–';
  }

  function renderOpTrend() {
    if (!opData()) return;
    var per = (opData().summary || {}).perYear || {};
    var ys = pYears();
    var vals = ys.map(function (y) {
      var r = per[String(y)] || {};
      return r.operatingProfitTotal || 0;
    });
    var max = 0;
    vals.forEach(function (v) { if (Math.abs(v) > max) max = Math.abs(v); });
    if (!max) max = 1;

    var html = '';
    for (var i = 0; i < ys.length; i++) {
      var v = vals[i];
      var h = Math.max(6, Math.round(Math.abs(v) / max * 100));
      var delta = i > 0 ? v - vals[i - 1] : null;
      var cls = delta === null ? '' : (delta >= 0 ? 'up' : 'down');
      var arrow = delta === null ? '' : (delta >= 0 ? '▲ ' : '▼ ');
      html += '<div class="trend-col">' +
        '<div class="trend-bar-wrap"><div class="trend-bar' + (v < 0 ? ' neg' : '') + '" style="height:' + h + '%"></div></div>' +
        '<div><div class="trend-year">' + ys[i] + '년</div>' +
        '<div class="trend-val">' + opShort(v) + '원</div>' +
        '<div class="trend-delta ' + cls + '">' +
        (delta === null ? (pIsMulti() ? '기준연도' : '선택 연도') : arrow + opShort(Math.abs(delta)) + '원') +
        '</div></div>' +
        '</div>';
    }
    var trend = $('op-trend');
    trend.innerHTML = html;
    trend.style.gridTemplateColumns = ys.length === 1 ? 'minmax(0, 220px)' : 'repeat(' + ys.length + ', minmax(0, 1fr))';
    trend.className = 'trend' + (ys.length === 1 ? ' is-single' : '') + (ys.length >= 5 ? ' is-five' : '');

    var first = per[String(ys[0])] || {};
    var last = per[String(ys[ys.length - 1])] || {};
    var fc = first.surplusCount === undefined ? '–' : first.surplusCount + '개사 흑자 / ' + first.deficitCount + '개사 적자';
    var lc = last.surplusCount === undefined ? '–' : last.surplusCount + '개사 흑자 / ' + last.deficitCount + '개사 적자';
    $('op-trend-sub').textContent = ys.length > 1
      ? '값: 조·억 단위 · ' + ys[0] + '년 ' + fc + ' → ' + ys[ys.length - 1] + '년 ' + lc
      : '값: 조·억 단위 · ' + ys[0] + '년 ' + fc;
  }

  function opHeadHtml() {
    var ys = pYears();
    var h = '<tr><th class="left" style="width:34px">#</th><th class="left">기관</th>';
    if (ys.length > 1) {
      ys.forEach(function (y) { h += '<th>' + y + '</th>'; });
      h += '<th>' + pSumLabel() + '</th><th>기간 증감</th><th>기준</th><th>공시</th>';
    } else {
      h += '<th>' + ys[0] + ' 영업이익</th><th>영업이익률</th><th>매출액</th><th>전년 대비</th><th>기준</th><th>공시</th>';
    }
    return h + '</tr>';
  }

  function opLinkCell(inst) {
    return '<td><a href="' + esc(inst.alioPageUrl) + '" target="_blank" rel="noopener" onclick="event.stopPropagation()" aria-label="ALIO 손익계산서 원문">↗</a></td>';
  }

  function renderOpTable(list) {
    $('optbl-head').innerHTML = opHeadHtml();
    var ys = pYears();
    var html = '';
    list.forEach(function (inst, idx) {
      var rankCls = idx < 3 ? 'rank top3' : 'rank';
      html += '<tr class="row" data-opid="' + esc(inst.apbaId) + '" tabindex="0" role="button" aria-label="' + esc(inst.name) + ' 영업이익 상세 보기">';
      html += '<td class="left"><span class="' + rankCls + '">' + (idx + 1) + '</span></td>';
      html += '<td class="left"><div class="inst"><span class="inst-name">' + esc(inst.name) + '</span>' +
        '<span class="inst-meta"><span class="badge' + (inst.typeShort === '준시장형' ? ' q' : '') + '">' + esc(inst.typeShort) + '</span>' +
        esc(inst.ministry || '') + '</span></div></td>';
      if (ys.length > 1) {
        ys.forEach(function (y) {
          var v = opProfit(inst, y);
          html += '<td>' + (v === null || v === undefined ? '<span class="amt none">–</span>'
            : '<span class="amt' + (v < 0 ? ' neg' : '') + '">' + num(v) + '</span>') + '</td>';
        });
        var t = opSum(inst);
        html += '<td><span class="amt' + (t !== null && t < 0 ? ' neg' : '') + '">' +
          (t === null ? '–' : num(t)) + '</span></td>';
        var d = opDelta(inst);
        html += '<td><span class="' + (d === null ? '' : (d.diff >= 0 ? 'delta-up' : 'delta-down')) + '">' +
          (d === null ? '–' : d.label) + '</span></td>';
        html += '<td>' + opTag(inst) + '</td>';
      } else {
        var v1 = opProfit(inst, ys[0]);
        var rev1 = opRevenue(inst, ys[0]);
        var m1 = (v1 !== null && rev1) ? v1 / rev1 * 100 : null;
        html += '<td><span class="amt' + (v1 !== null && v1 < 0 ? ' neg' : '') + '">' +
          (v1 === null ? '–' : num(v1)) + '</span></td>';
        html += '<td>' + (m1 === null ? '–' : m1.toFixed(1) + '%') + '</td>';
        html += '<td>' + (rev1 === null ? '–' : num(rev1)) + '</td>';
        var d1 = opDelta(inst);
        html += '<td><span class="' + (d1 === null ? '' : (d1.diff >= 0 ? 'delta-up' : 'delta-down')) + '">' +
          (d1 === null ? '–' : d1.label) + '</span></td>';
        html += '<td>' + opTag(inst) + '</td>';
      }
      html += opLinkCell(inst);
      html += '</tr>';
    });
    $('optbl-body').innerHTML = html;
    var tbl = $('optbl');
    if (tbl) tbl.className = ys.length >= 5 ? 'is-wide' : '';
  }

  function renderOpCards(list) {
    var html = '';
    var ys = pYears();
    list.forEach(function (inst) {
      var max = 0;
      ys.forEach(function (y) {
        var v = opProfit(inst, y);
        if (v !== null && Math.abs(v) > max) max = Math.abs(v);
      });
      var t = opSum(inst);
      html += '<article class="card" data-opid="' + esc(inst.apbaId) + '" role="button" tabindex="0" aria-label="' + esc(inst.name) + ' 영업이익 상세 보기">';
      html += '<div class="card-head"><div><p class="card-title">' + esc(inst.name) + '</p>' +
        '<p class="card-meta"><span class="badge' + (inst.typeShort === '준시장형' ? ' q' : '') + '">' + esc(inst.typeShort) + '</span> ' +
        esc(inst.ministry || '') + '</p></div>' +
        '<div class="card-total"><b class="' + (t !== null && t < 0 ? 'neg' : '') + '">' +
        (t === null ? '–' : opShort(t) + '원') + '</b><span>' + pSumLabel() + ' 영업이익</span></div></div>';
      html += '<div class="year-rows">';
      ys.forEach(function (y) {
        var v = opProfit(inst, y);
        var w = (v !== null && max) ? Math.max(2, Math.round(Math.abs(v) / max * 100)) : 0;
        html += '<div class="year-row"><span class="y">' + y + '</span>' +
          '<span class="bar-track"><span class="bar' + (v !== null && v < 0 ? ' neg' : '') + '" style="width:' + w + '%"></span></span>' +
          '<span class="v">' + (v === null ? '–' : opShort(v) + '원') + '</span></div>';
      });
      html += '</div></article>';
    });
    $('opcard-list').innerHTML = html;
  }

  function renderOp() {
    if (!opData()) return;
    $('op-loading').hidden = true;
    var list = opFiltered();
    $('optbl-wrap').hidden = list.length === 0;
    $('op-empty').hidden = list.length !== 0;
    $('op-result-count').textContent = list.length + '개 기관';
    $('op-result-sub').textContent = (pIsMulti() ? pRange() + ' 누적' : pYears()[0] + '년') + ' 영업이익 기준 · ' +
      ({ 'op-desc': '영업이익 높은순', 'op-asc': '영업이익 낮은순', 'revenue-desc': '매출액순',
         'margin-desc': '영업이익률순', 'growth-desc': '증감순', 'name': '가나다순' }[state.opSort] || '');
    renderOpTable(list);
    renderOpCards(list);
  }

  function donationOf(apbaId, y) {
    var insts = state.insts || [];
    for (var i = 0; i < insts.length; i++) {
      if (insts[i].apbaId !== apbaId) continue;
      var yr = insts[i].years && insts[i].years[String(y)];
      return yr ? yr.donationOfficial : null;
    }
    return null;
  }

  function renderOpSheet(inst) {
    var ys = YEARS_ALL;
    var total = 0, any = false;
    for (var i = 0; i < ys.length; i++) {
      var v = opProfit(inst, ys[i]);
      if (v !== null && v !== undefined) { total += v; any = true; }
    }
    var html = '';
    html += '<h3 id="sheet-title">' + esc(inst.name) + '</h3>';
    html += '<p class="s-meta"><span class="badge' + (inst.typeShort === '준시장형' ? ' q' : '') + '">' + esc(inst.type) + '</span>' +
      esc(inst.ministry || '') + ' · 기관코드 ' + esc(inst.apbaId) + ' · ' + esc(inst.basis || '–') + ' 기준' +
      (inst.asOfDate ? ' · 기준일 ' + esc(inst.asOfDate) : '') + '</p>';

    html += '<div class="s-grid">';
    ys.forEach(function (y) {
      var v = opProfit(inst, y);
      var rev = opRevenue(inst, y);
      var m = (v !== null && rev) ? v / rev * 100 : null;
      html += '<div class="s-cell"><div class="y">' + y + '년</div>' +
        '<div class="a' + (v !== null && v < 0 ? ' neg' : '') + '">' + (v === null ? '–' : opShort(v) + '원') + '</div>' +
        '<div class="v">' + (m === null ? '영업이익률 –' : '영업이익률 ' + m.toFixed(1) + '%') + '</div></div>';
    });
    html += '</div>';

    html += '<p class="muted" style="font-size:12.5px;margin:0">5개년 영업이익 합계 <strong style="color:var(--text)">' +
      (any ? won(total) : '–') + '</strong> · ' + esc(inst.basis || '') + ' 재무제표 기준' +
      (inst.statementTitle ? ' (' + esc(inst.statementTitle) + ')' : '') + '</p>';

    html += '<div class="s-section"><h4>연도별 손익 (공시 원문)</h4><div class="table-scroll">' +
      '<table class="s-table corps"><thead><tr><th>연도</th><th>매출액</th><th>영업이익</th><th>영업이익률</th>' +
      '<th>당기순이익</th><th>기부금</th><th>기부금/영업이익</th></tr></thead><tbody>';
    ys.forEach(function (y) {
      var v = opProfit(inst, y);
      var rev = opRevenue(inst, y);
      var net = opNet(inst, y);
      var don = donationOf(inst.apbaId, y);
      var m = (v !== null && rev) ? v / rev * 100 : null;
      var ratio = (v !== null && v > 0 && don !== null) ? don / v * 100 : null;
      html += '<tr><td>' + y + '</td><td>' + (rev === null ? '–' : num(rev)) + '</td>' +
        '<td class="' + (v !== null && v < 0 ? 'neg' : '') + '">' + (v === null ? '–' : num(v)) + '</td>' +
        '<td>' + (m === null ? '–' : m.toFixed(1) + '%') + '</td>' +
        '<td>' + (net === null ? '–' : num(net)) + '</td>' +
        '<td>' + (don === null ? '–' : num(don)) + '</td>' +
        '<td>' + (ratio === null ? '–' : ratio.toFixed(2) + '%') + '</td></tr>';
    });
    html += '</tbody></table></div></div>';

    if (inst.note) {
      html += '<p class="note">' + esc(inst.note) + '</p>';
    }

    html += '<p class="note">기부금은 같은 해 ALIO 「24. 사회공헌 활동」 공시 금액입니다. 영업이익이 적자인 해에는 기부금 대비 비율을 표시하지 않습니다. 금액은 모두 원 단위로 환산했고, 공시 단위는 ' +
      esc(inst.unit || '–') + '입니다.</p>';

    html += '<div class="s-section"><h4>공시 원문</h4><div class="files">';
    html += '<a class="file-link" href="' + esc(inst.alioPageUrl) + '" target="_blank" rel="noopener">' +
      '<span class="ext">ALIO</span><span class="fname">요약 손익계산서 공시 보기 (' + esc(inst.disclosureNo || '') + ')</span>' +
      '<span class="arrow">↗</span></a>';
    html += '</div></div>';

    $('sheet-body').innerHTML = html;
    $('sheet').hidden = false;
    document.body.style.overflow = 'hidden';
    var btn = document.querySelector('.sheet-close');
    if (btn) btn.focus();
  }

  function openOpById(id) {
    var list = opInsts();
    for (var i = 0; i < list.length; i++) {
      if (list[i].apbaId === id) {
        state.opCurrent = list[i];
        renderOpSheet(list[i]);
        return;
      }
    }
  }

  function buildOpCsv() {
    if (!opData()) return '';
    var ys = pYears();
    var rows = [[
      '기관유형', '기관명', '기관코드', '주무부처', '연도',
      '영업이익(원)', '매출액(원)', '영업이익률(%)', '당기순이익(원)',
      '재무제표기준', '공시단위', 'ALIO 공시 링크'
    ]];
    opInsts().forEach(function (inst) {
      ys.forEach(function (y) {
        var r = opYear(inst, y) || {};
        var op = r.operatingProfit, rev = r.revenue, net = r.netIncome;
        var m = (op !== null && op !== undefined && rev) ? (op / rev * 100).toFixed(2) : '';
        rows.push([
          inst.type, inst.name, inst.apbaId, inst.ministry, y,
          (op === null || op === undefined) ? '' : op,
          (rev === null || rev === undefined) ? '' : rev,
          m,
          (net === null || net === undefined) ? '' : net,
          inst.basis || '', inst.unit || '', inst.alioPageUrl
        ]);
      });
    });
    return csvText(rows);
  }

  function downloadOpCsv() {
    triggerDownload($('op-csv-btn'), buildOpCsv(), 'alio_operating_profit_' + pTag() + '.csv');
  }

  function renderOpAll() {
    if (!opData()) return;
    renderOpSummary();
    renderOpTrend();
    renderOp();
    var src = opData().source || {};
    var per = opData().disclosurePeriod || {};
    var basis = (opData().summary || {}).basisCounts || {};
    $('op-source-line').textContent = '출처: ALIO 「' + (src.reportName || '34. 요약 손익계산서') + '」 ' +
      (per.critYyyy || '') + '년 ' + (per.quartNa || '') + ' 정기공시 · 재무제표 기준 연결 ' +
      (basis['연결'] || 0) + '개사 / 단일 ' + (basis['단일'] || 0) + '개사' +
      (basis['별도'] ? ' / 별도 ' + basis['별도'] + '개사' : '') +
      ' · 영업이익은 각 기관 공시 표의 연도별 결산 값입니다.';
  }

  /* ----------------------------- 기간 컨트롤 ----------------------------- */
  function syncPeriodControls() {
    var p = $('period');
    var r = $('r-period');
    var o = $('op-period');
    if (p) p.value = state.period;
    if (r) r.value = state.period;
    if (o) o.value = state.period;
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
    if (opData()) renderOpAll();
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
    $('op-period').addEventListener('change', function (e) {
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
      $('view-op').hidden = tab !== 'op';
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
      if ((e.key === 'Enter' || e.key === ' ') && document.activeElement && document.activeElement.getAttribute('data-opid')) {
        e.preventDefault();
        openOpById(document.activeElement.getAttribute('data-opid'));
      }
    });

    $('sheet').addEventListener('click', function (e) {
      if (e.target.closest('[data-close]')) closeSheet();
    });

    $('csv-btn').setAttribute('href', CSV_URL);
    $('recip-csv-btn').setAttribute('href', RECIPIENT_CSV_URL);
    $('op-csv-btn').setAttribute('href', OP_CSV_URL);
    $('csv-btn').addEventListener('click', downloadCorpCsv);
    $('recip-csv-btn').addEventListener('click', downloadRecipientCsv);
    $('op-csv-btn').addEventListener('click', downloadOpCsv);

    /* ---------- 영업이익 탭 검색·필터 ---------- */
    var opq = $('opq');
    var opTimer = null;
    opq.addEventListener('input', function () {
      clearTimeout(opTimer);
      opTimer = setTimeout(function () {
        state.opq = opq.value;
        renderOp();
      }, 140);
    });

    $('op-type-chips').addEventListener('click', function (e) {
      var btn = e.target.closest('button[data-type]');
      if (!btn) return;
      state.opType = btn.getAttribute('data-type');
      Array.prototype.forEach.call(this.querySelectorAll('.chip'), function (c) {
        c.classList.toggle('is-on', c === btn);
      });
      renderOp();
    });

    $('op-sort').addEventListener('change', function (e) {
      state.opSort = e.target.value;
      renderOp();
    });

    function delegatedOp(e) {
      var target = e.target.closest('[data-opid]');
      if (!target) return;
      if (e.target.closest('a')) return;
      openOpById(target.getAttribute('data-opid'));
    }
    $('optbl-body').addEventListener('click', delegatedOp);
    $('opcard-list').addEventListener('click', delegatedOp);
  }

  /* ----------------------------- 시작 ----------------------------- */
  function start(data, op) {
    state.data = data;
    state.insts = data.institutions || [];
    state.opData = op || null;
    state.period = periodInfo(DEFAULT_PERIOD).key;
    $('loading').hidden = true;
    $('alio-btn').setAttribute('href', 'https://www.alio.go.kr/item/itemOrganList.do?reportFormRootNo=' +
      ((data.source && data.source.reportFormRootNo) || '21502'));
    bind();
    renderAll();
    if (!recipientStats()) {
      $('tab-recipients').hidden = true;
    }
    if (!opData()) {
      $('tab-op').hidden = true;
      $('op-loading').hidden = true;
      $('op-error').hidden = false;
      $('op-error').textContent = '영업이익 데이터를 불러오지 못했습니다. (data/operating_profit_data.json)';
    }
  }

  function fail(err) {
    $('loading').hidden = true;
    var box = $('error');
    box.hidden = false;
    box.textContent = '데이터를 불러오지 못했습니다. (data/social_data.json) — ' + (err && err.message ? err.message : err);
  }

  function getJson(url) {
    return fetch(url, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error(url + ' HTTP ' + r.status);
      return r.json();
    });
  }

  function load() {
    if (!window.fetch) { fail('이 브라우저는 fetch를 지원하지 않습니다.'); return; }
    var social = getJson(DATA_URL);
    /* 영업이익 데이터가 없어도 기존 두 탭은 그대로 뜨게 한다. */
    var op = getJson(OP_DATA_URL).catch(function () { return null; });
    Promise.all([social, op])
      .then(function (res) { start(res[0], res[1]); })
      .catch(fail);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', load);
  } else {
    load();
  }
})();
