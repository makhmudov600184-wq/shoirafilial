(function () {
  'use strict';

  var tg = window.Telegram && window.Telegram.WebApp;
  if (tg) {
    try { tg.ready(); tg.expand(); if (/^(tdesktop|macos|weba|webk|web|unknown)$/.test(tg.platform || '') && tg.isVersionAtLeast && tg.isVersionAtLeast('8.0') && !tg.isFullscreen) tg.requestFullscreen(); tg.setHeaderColor('#F3F5F2'); tg.setBackgroundColor('#F3F5F2'); } catch (e) {}
  }
  var INIT = tg ? tg.initData : '';
  var $app = document.getElementById('app');

  var MONTHS = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'];
  var WD = ['Ya', 'Du', 'Se', 'Ch', 'Pa', 'Ju', 'Sh'];
  var QUICK = [50000, 100000, 500000];
  var NOTES = {
    kirim: ['Buket sotuvi', 'Gul, dona', 'Yetkazish haqi', 'Boshqa'],
    chiqim: ['Gul xaridi', 'Yetkazib berish', 'Ijara', 'Boshqa']
  };

  var S = {
    me: null, view: 'home', today: null, days: null, day: null, report: null,
    period: '7d', branchId: null, showAll: false, entry: null, close: null, modal: null, busy: false,
    om: null, omCat: 0, omQ: '', omMove: null, omNew: null, omHist: null
  };

  /* ---------- helpers ---------- */
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function money(n) {
    var neg = n < 0;
    var s = String(Math.abs(Math.round(n))).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
    return (neg ? '−' : '') + s;
  }
  function digits(s) { return String(s || '').replace(/\D/g, ''); }
  function pd(iso) { var p = iso.split('-'); return new Date(+p[0], +p[1] - 1, +p[2]); }
  function dm(iso) { var d = pd(iso); return d.getDate() + '-' + MONTHS[d.getMonth()]; }
  function dmy(iso) { var p = iso.split('-'); return p[2] + '.' + p[1] + '.' + p[0]; }
  function isoLocal(d) {
    return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
  }

  var ICONS = {
    in: '<path d="M17 7 7 17M7 17h8M7 17V9"/>',
    out: '<path d="M7 17 17 7M17 7H9M17 7v8"/>',
    home: '<path d="M4 11.5 12 5l8 6.5V19a1 1 0 0 1-1 1h-4v-5H9v5H5a1 1 0 0 1-1-1z"/>',
    clock: '<circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/>',
    chart: '<path d="M5 20V10M12 20V4M19 20v-7"/>',
    check: '<path d="M5 12.5 10 17.5 19 7"/>',
    back: '<path d="M15 5 8 12l7 7"/>',
    lock: '<path d="M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8v.01"/>',
    warn: '<path d="M12 7v6M12 17v.01"/>',
    box: '<path d="M4 8l8-4 8 4v8l-8 4-8-4z"/><path d="M4 8l8 4 8-4M12 12v8"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    file: '<path d="M14 3H7a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V7z"/><path d="M14 3v4h4"/>'
  };
  function ic(name, size, sw) {
    return '<svg width="' + (size || 20) + '" height="' + (size || 20) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="' + (sw || 2.2) + '" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + ICONS[name] + '</svg>';
  }

  function toast(msg, err) {
    var old = document.querySelector('.toast');
    if (old) old.remove();
    var el = document.createElement('div');
    el.className = 'toast' + (err ? ' err' : '');
    el.setAttribute('role', 'status');
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(function () { el.remove(); }, err ? 4000 : 2200);
  }

  function qs(extra) {
    var p = [];
    if (S.me && S.me.role === 'owner' && S.branchId) p.push('branch_id=' + S.branchId);
    if (extra) p.push(extra);
    return p.length ? '?' + p.join('&') : '';
  }

  function api(path, opts) {
    opts = opts || {};
    return fetch('/api' + path, {
      method: opts.method || 'GET',
      headers: { 'Content-Type': 'application/json', 'X-Init-Data': INIT },
      body: opts.body ? JSON.stringify(opts.body) : undefined
    }).then(function (res) {
      return res.json().catch(function () { return null; }).then(function (data) {
        if (!res.ok) {
          var detail = data && data.detail;
          if (Array.isArray(detail)) detail = 'Ma’lumot noto‘g‘ri kiritilgan';
          var err = new Error(detail || 'Xatolik yuz berdi');
          err.status = res.status;
          throw err;
        }
        return data;
      });
    });
  }

  function guard(promise) {
    return promise.catch(function (e) {
      if (e.status === 401 || e.status === 403) {
        message('Ruxsat yo‘q', e.message);
      } else {
        toast(e.message || 'Xatolik yuz berdi', true);
      }
      throw e;
    });
  }

  /* ---------- data loading ---------- */
  function loadToday() {
    return api('/today' + qs()).then(function (t) { S.today = t; });
  }

  /* ---------- views ---------- */
  function message(title, text) {
    $app.innerHTML = '<div class="center"><h1>' + esc(title) + '</h1><p>' + esc(text) + '</p></div>';
  }

  function tabs(active) {
    var items = [['home', 'Bugun', 'home'], ['ombor', 'Ombor', 'box'], ['history', 'Tarix', 'clock']];
    if (S.me.role === 'owner') items.push(['report', 'Hisobot', 'chart']);
    return '<nav class="tabs" aria-label="Bo‘limlar"><div class="in">' + items.map(function (it) {
      return '<button class="tab' + (it[0] === active ? ' on' : '') + '" data-a="tab" data-v="' + it[0] + '"><span class="pillic">' + ic(it[2], 22) + '</span>' + it[1] + '</button>';
    }).join('') + '</div></nav>';
  }

  function entryRow(e, canVoid) {
    var cls = 'row' + (e.voided ? ' void' : '');
    var title = e.note || (e.kind === 'kirim' ? 'Kirim' : 'Chiqim');
    var meta = e.method + ' · ' + e.time + (e.by ? ' · ' + e.by : '') + (e.voided ? ' · bekor qilingan' : '');
    var inner =
      '<span class="ic ' + (e.kind === 'kirim' ? 'in' : 'out') + '">' + ic(e.kind === 'kirim' ? 'in' : 'out') + '</span>' +
      '<span class="mid"><span class="t">' + esc(title) + '</span><span class="m">' + esc(meta) + '</span></span>' +
      '<span class="amt num ' + (e.kind === 'kirim' ? 'in' : 'out') + '">' + (e.kind === 'kirim' ? '+' : '−') + money(e.amount) + '</span>';
    if (canVoid && !e.voided) {
      return '<button class="' + cls + '" data-a="void" data-id="' + e.id + '" aria-label="Yozuvni bekor qilish">' + inner + '</button>';
    }
    return '<div class="' + cls + '">' + inner + '</div>';
  }

  function diffPill(d) {
    if (d.status !== 'closed') return '<span class="pill in"><i></i>Ochiq</span>';
    if (d.diff === 0) return '<span class="pill in">' + ic('check', 14, 2.6) + 'Farq yo‘q</span>';
    return '<span class="pill out">' + (d.diff > 0 ? '+' : '−') + money(Math.abs(d.diff)) + '</span>';
  }

  function viewHome() {
    var t = S.today, d = t.day, c = t.closed_today, owner = S.me.role === 'owner';
    var pill;
    if (d) pill = '<span class="pill in"><i></i>Ochiq · ' + esc(d.opened_at) + '</span>';
    else if (c) pill = '<span class="pill"><i></i>Yopilgan · ' + esc(c.closed_at) + '</span>';
    else pill = '<span class="pill"><i></i>Hali ochilmagan</span>';
    var h = '<div class="screen"><div class="top"><div class="l"><span class="eyebrow">' + esc(t.branch.name) +
      '</span><h1>' + (d && d.date !== t.today ? dm(d.date) + ' kuni' : 'Bugun, ' + dm(t.today)) + '</h1></div>' + pill + '</div>';

    if (d) {
      var tot = d.totals;
      if (d.date !== t.today) {
        h += '<div class="info">' + ic('info', 18) + '<span>' + dm(d.date) + ' kuni ochilgan. Kun yopilmaguncha davom etadi.</span></div>';
      }
      h += '<div class="hero"><div><div class="lbl">Kassadagi naqd pul (kutilgan)</div><div><span class="big num">' + money(tot.expected_cash) +
        '</span><span class="unit">so‘m</span></div></div><div class="stats"><div><small>Jami kirim</small><b class="k num">+' + money(tot.kirim) +
        '</b></div><div><small>Jami chiqim</small><b class="c num">−' + money(tot.chiqim) + '</b></div></div></div>';
      {
        h += '<div class="actions"><button class="act in" data-a="newEntry" data-k="kirim"><span class="ic">' + ic('in') + '</span>Kirim</button>' +
          '<button class="act out" data-a="newEntry" data-k="chiqim"><span class="ic">' + ic('out') + '</span>Chiqim</button></div>';
      }
      var list = S.showAll ? t.entries : t.entries.slice(0, 4);
      h += '<div class="sec"><div class="sec-h"><span>Bugungi yozuvlar</span>' +
        (t.entries.length > 4 ? '<button class="link" data-a="toggleAll">' + (S.showAll ? 'Yig‘ish' : 'Hammasi · ' + t.entries.length) + '</button>' : '') +
        '</div><div class="card">' +
        (list.length ? list.map(function (e) { return entryRow(e, owner); }).join('') : '<div class="empty">Hali yozuv yo‘q. Birinchi kirim yoki chiqimni kiriting.</div>') +
        '</div>' + (owner && list.length ? '<div class="hint">Yozuvni bekor qilish uchun ustiga bosing</div>' : '') + '</div>';
      h += '<button class="btn ghost grow" data-a="startClose">' + ic('lock', 18) + 'Kunni yopish</button>';
    } else if (c) {
      h += '<div class="card pad"><div class="kv"><span>Jami kirim</span><b class="num">' + money(c.totals.kirim) + '</b></div>' +
        '<div class="kv"><span>Jami chiqim</span><b class="num">' + money(c.totals.chiqim) + '</b></div>' +
        '<div class="kv"><span>Kassada bo‘lishi kerak</span><b class="num">' + money(c.expected_cash) + '</b></div>' +
        '<div class="kv"><span>Haqiqiy naqd</span><b class="num">' + money(c.actual_cash) + '</b></div>' +
        '<div class="kv"><span>Farq</span>' + diffPill(c) + '</div>' +
        (c.diff_note ? '<div class="kv"><span>Sabab</span><b>' + esc(c.diff_note) + '</b></div>' : '') + '</div>' +
        '<div class="info">' + ic('info', 18) + '<span>Bugungi kun yopilgan. Ertaga yangi kun ochiladi.</span></div>' +
        (owner ? '<button class="btn ghost grow" data-a="reopen" data-id="' + c.id + '">Kunni qayta ochish</button>' : '');
    } else {
      h += '<div class="card pad"><div class="empty">Kun hali ochilmagan.<br>Yozuv kiritish uchun avval kunni oching.</div></div>' +
        '<button class="btn grow" data-a="openDay">Kunni ochish</button>';
    }
    return h + '</div>' + tabs('home');
  }

  function entryValid() { return +digits(S.entry.amount) > 0; }
  function entryBtnLabel() {
    var n = +digits(S.entry.amount);
    return 'Saqlash' + (n > 0 ? ' · ' + money(n) + ' so‘m' : '');
  }

  function viewEntry() {
    var e = S.entry, kind = e.kind;
    var h = '<div class="screen no-tab"><div class="backrow"><button class="round" data-a="home" aria-label="Orqaga">' + ic('back', 22) + '</button><h1>Yangi yozuv</h1></div>';
    h += '<div class="seg"><button class="' + (kind === 'kirim' ? 'on in' : '') + '" data-a="kind" data-k="kirim">' + ic('in', 18, 2.4) + 'Kirim</button>' +
      '<button class="' + (kind === 'chiqim' ? 'on out' : '') + '" data-a="kind" data-k="chiqim">' + ic('out', 18, 2.4) + 'Chiqim</button></div>';
    h += '<div class="field"><label for="amount">Summa</label><div class="inline"><input id="amount" data-i="amount" type="text" inputmode="numeric" autocomplete="off" placeholder="0" value="' + esc(e.amount ? money(+digits(e.amount)) : '') + '"><span class="unit">so‘m</span></div>' +
      '<div class="chips">' + QUICK.map(function (q) { return '<button class="chip soft" data-a="quick" data-n="' + q + '">+' + money(q) + '</button>'; }).join('') + '</div></div>';
    h += '<div class="sec"><span class="label">To‘lov usuli</span><div class="methods">' + S.me.methods.map(function (m) {
      return '<button class="' + (e.method === m ? 'on' : '') + '" data-a="method" data-m="' + m + '">' + m + '</button>';
    }).join('') + '</div></div>';
    h += '<div class="sec"><label class="label" for="note">Nima uchun? <small>(ixtiyoriy)</small></label><input id="note" class="text" data-i="note" type="text" maxlength="200" autocomplete="off" value="' + esc(e.note) + '">' +
      '<div class="chips">' + NOTES[kind].map(function (n) { return '<button class="chip' + (e.note === n ? ' on' : '') + '" data-a="note" data-n="' + esc(n) + '">' + esc(n) + '</button>'; }).join('') + '</div></div>';
    h += '<div class="info">' + ic('info', 18) + '<span>Sana, vaqt va kim yozgani avtomatik saqlanadi.</span></div>';
    h += '<div class="grow"><button id="saveBtn" class="btn" data-a="saveEntry"' + (entryValid() ? '' : ' disabled') + '>' + ic('check', 20, 2.4) + '<span id="saveLbl">' + entryBtnLabel() + '</span></button></div></div>';
    return h;
  }

  function closeDiff() {
    var c = S.close, exp = S.today.day.totals.expected_cash;
    if (c.actual === '') return { state: 'idle', diff: null };
    var diff = +digits(c.actual) - exp;
    return { state: diff === 0 ? 'ok' : 'bad', diff: diff };
  }
  function closeDiffHtml() {
    var r = closeDiff();
    if (r.state === 'idle') {
      return '<div class="diff idle"><span class="ic">' + ic('info', 20) + '</span><div><b>Farq hisoblanadi</b><span>Kassadagi naqd pulni sanab yozing.</span></div></div>';
    }
    if (r.state === 'ok') {
      return '<div class="diff ok"><span class="ic">' + ic('check', 20, 2.6) + '</span><div><b>Farq yo‘q</b><span>Hammasi to‘g‘ri.</span></div></div>';
    }
    return '<div class="diff bad"><span class="ic">' + ic('warn', 20, 2.4) + '</span><div><b class="num">Farq: ' + (r.diff > 0 ? '+' : '−') + money(Math.abs(r.diff)) +
      ' so‘m</b><span>' + (r.diff > 0 ? 'Kassada pul ortiqcha.' : 'Kassada pul kam.') + ' Sababini yozing.</span></div></div>';
  }
  function closeValid() {
    var r = closeDiff();
    if (r.state === 'idle') return false;
    return r.state === 'ok' || S.close.note.trim().length > 0;
  }

  function viewClose() {
    var d = S.today.day, t = d.totals;
    var h = '<div class="screen no-tab"><div class="backrow"><button class="round" data-a="home" aria-label="Orqaga">' + ic('back', 22) + '</button><div class="top"><div class="l"><h1>Kunni yopish</h1><span class="eyebrow">' + dm(d.date) + ' · ' + esc(d.opened_at) + ' da ochilgan</span></div></div></div>';
    h += '<div class="card pad"><div class="eyebrow">Kassada bo‘lishi kerak (naqd)</div><div><span class="num" style="font-size:36px;font-weight:800;letter-spacing:-0.03em">' + money(t.expected_cash) +
      '</span> <span class="eyebrow">so‘m</span></div><div class="eyebrow" style="margin-bottom:8px">Naqd kirim ' + money(t.by_method_in.Naqd) + ' − naqd chiqim ' + money(t.by_method_out.Naqd) + '</div>' +
      S.me.methods.map(function (m) { return '<div class="kv"><span>' + m + ' kirim</span><b class="num">' + money(t.by_method_in[m]) + '</b></div>'; }).join('') +
      '<div class="kv"><span>Jami chiqim</span><b class="num">' + money(t.chiqim) + '</b></div></div>';
    h += '<div class="field"><label for="actual">Kassadagi haqiqiy naqd pul</label><div class="inline"><input id="actual" data-i="actual" type="text" inputmode="numeric" autocomplete="off" placeholder="0" value="' + esc(S.close.actual === '' ? '' : money(+digits(S.close.actual))) + '"><span class="unit">so‘m</span></div></div>';
    h += '<div id="diffBox">' + closeDiffHtml() + '</div>';
    h += '<div id="noteBox">' + closeNoteHtml() + '</div>';
    h += '<div class="grow"><div class="hint" style="margin-bottom:10px">Hisobot egasiga Telegram orqali yuboriladi.</div><button id="closeBtn" class="btn" data-a="doClose"' + (closeValid() ? '' : ' disabled') + '>' + ic('lock', 20, 2.4) + 'Kunni yopish</button></div></div>';
    return h;
  }
  function closeNoteHtml() {
    var r = closeDiff();
    if (r.state !== 'bad') return '';
    return '<div class="sec"><label class="label" for="cnote">Farq sababi</label><input id="cnote" class="text" data-i="cnote" type="text" maxlength="300" autocomplete="off" placeholder="Masalan: qaytim xato berilgan" value="' + esc(S.close.note) + '"></div>';
  }

  function viewHistory() {
    var h = '<div class="screen"><div class="top"><h1>Tarix</h1></div>';
    if (!S.days) return h + '<div class="empty">Yuklanmoqda…</div></div>' + tabs('history');
    h += '<div class="card">' + (S.days.length ? S.days.map(function (d) {
      return '<button class="row" data-a="openDayDetail" data-id="' + d.id + '"><span class="mid"><span class="t">' + dm(d.date) + '</span><span class="m num">Kirim ' + money(d.totals.kirim) + ' · Chiqim ' + money(d.totals.chiqim) + '</span></span>' + diffPill(d) + '</button>';
    }).join('') : '<div class="empty">Hozircha kunlar yo‘q.</div>') + '</div></div>';
    return h + tabs('history');
  }

  function viewDay() {
    var d = S.day, owner = S.me.role === 'owner';
    var h = '<div class="screen"><div class="backrow"><button class="round" data-a="tab" data-v="history" aria-label="Orqaga">' + ic('back', 22) + '</button><div class="top"><div class="l"><h1>' + dm(d.date) + '</h1><span class="eyebrow">' + (d.status === 'closed' ? 'Yopilgan · ' + esc(d.closed_at) : 'Ochiq') + '</span></div>' + diffPill(d) + '</div></div>';
    h += '<div class="tiles"><div class="tile in"><small>Kirim</small><b class="num">' + money(d.totals.kirim) + '</b></div><div class="tile out"><small>Chiqim</small><b class="num">' + money(d.totals.chiqim) + '</b></div></div>';
    if (d.status === 'closed') {
      h += '<div class="card pad"><div class="kv"><span>Kutilgan naqd</span><b class="num">' + money(d.expected_cash) + '</b></div><div class="kv"><span>Haqiqiy naqd</span><b class="num">' + money(d.actual_cash) + '</b></div>' +
        (d.diff_note ? '<div class="kv"><span>Farq sababi</span><b>' + esc(d.diff_note) + '</b></div>' : '') + '</div>';
    }
    h += '<div class="card">' + (d.entries.length ? d.entries.map(function (e) { return entryRow(e, owner && d.status === 'open'); }).join('') : '<div class="empty">Yozuv yo‘q.</div>') + '</div>';
    if (owner && d.status === 'closed') h += '<button class="btn ghost" data-a="reopen" data-id="' + d.id + '">Kunni qayta ochish</button>';
    return h + '</div>' + tabs('history');
  }

  function viewReport() {
    var r = S.report;
    var h = '<div class="screen"><div class="top"><h1>Hisobot</h1>';
    if (S.me.branches && S.me.branches.length > 1) {
      h += '<select class="select" data-i="branch" aria-label="Filial">' + S.me.branches.map(function (b) {
        return '<option value="' + b.id + '"' + (b.id === S.branchId ? ' selected' : '') + '>' + esc(b.name) + '</option>';
      }).join('') + '</select>';
    }
    h += '</div><div class="seg">' + [['day', 'Kun'], ['7d', '7 kun'], ['month', 'Oy']].map(function (p) {
      return '<button class="' + (S.period === p[0] ? 'on' : '') + '" data-a="period" data-p="' + p[0] + '">' + p[1] + '</button>';
    }).join('') + '</div>';
    if (!r) return h + '<div class="empty">Yuklanmoqda…</div></div>' + tabs('report');
    var t = r.totals, max = 1;
    r.series.forEach(function (x) { if (x.kirim > max) max = x.kirim; });
    var n = r.series.length;
    h += '<div class="card pad" style="display:flex;flex-direction:column;gap:14px"><div><div class="eyebrow">Sof natija · ' + (r.start === r.end ? dm(r.start) : dm(r.start) + ' – ' + dm(r.end)) + '</div>' +
      '<div><span class="num" style="font-size:36px;font-weight:800;letter-spacing:-0.03em">' + money(t.net) + '</span> <span class="eyebrow">so‘m</span></div></div>';
    if (n > 1) {
      h += '<div class="chart" role="img" aria-label="Kunlik kirim">' + r.series.map(function (x, i) {
        var cur = i === n - 1;
        var label = n <= 7 ? WD[pd(x.date).getDay()] : ((i % 5 === 0 || cur) ? pd(x.date).getDate() : '');
        return '<div class="col' + (cur ? ' cur' : '') + '"><div class="bar" style="height:' + Math.round(x.kirim / max * 100) + 'px"></div><small>' + label + '</small></div>';
      }).join('') + '</div>';
    }
    h += '</div><div class="tiles"><div class="tile in"><small>Kirim</small><b class="num">' + money(t.kirim) + '</b></div><div class="tile out"><small>Chiqim</small><b class="num">' + money(t.chiqim) + '</b></div></div>';
    h += '<div class="sec"><div class="sec-h"><span>To‘lov usullari (kirim)</span></div><div class="card pad">' +
      S.me.methods.map(function (m) { return '<div class="kv"><span>' + m + '</span><b class="num">' + money(t.by_method_in[m]) + '</b></div>'; }).join('') + '</div></div>';
    h += '<div class="sec"><div class="sec-h"><span>Kunlar holati</span></div><div class="card">' + (r.days.length ? r.days.map(function (d) {
      return '<button class="row" data-a="openDayDetail" data-id="' + d.id + '"><span class="mid"><span class="t">' + dm(d.date) + '</span><span class="m num">Kirim ' + money(d.totals.kirim) + '</span></span>' + diffPill(d) + '</button>';
    }).join('') : '<div class="empty">Bu davrda kun yo‘q.</div>') + '</div></div>';
    h += '<button class="btn ghost" data-a="export">' + ic('file', 18) + 'Excel’ni Telegram’ga yuborish</button>';
    return h + '</div>' + tabs('report');
  }


  /* ---------- ombor ---------- */
  function allProducts() {
    var out = [];
    (S.om ? S.om.categories : []).forEach(function (c) {
      c.products.forEach(function (p) { out.push({ id: p.id, name: p.name, unit: p.unit, stock: p.stock, min_stock: p.min_stock, low: p.low, cat: c.name, cat_id: c.id }); });
    });
    return out;
  }
  function findProduct(id) {
    var a = allProducts();
    for (var i = 0; i < a.length; i++) if (a[i].id === id) return a[i];
    return null;
  }

  function viewOmbor() {
    var owner = S.me.role === 'owner';
    var h = '<div class="screen"><div class="top"><div class="l"><span class="eyebrow">' + esc(S.me.branch.name) + '</span><h1>Ombor</h1></div>' +
      '<button class="pill" data-a="omHist">' + ic('clock', 14, 2.4) + 'Harakatlar</button></div>';
    if (!S.om) return h + '<div class="empty">Yuklanmoqda…</div></div>' + tabs('ombor');
    var o = S.om;
    if (o.low.length) {
      h += '<div class="diff bad"><span class="ic">' + ic('warn', 20, 2.4) + '</span><div><b>' + o.low.length + ' ta tovar kam qoldi</b><span>' +
        esc(o.low.slice(0, 3).map(function (p) { return p.name; }).join(', ')) + (o.low.length > 3 ? ' va boshqalar' : '') + '</span></div></div>';
    }
    h += '<div class="chips scroll"><button class="chip' + (S.omCat === 0 ? ' on' : '') + '" data-a="omCat" data-id="0">Hammasi</button>' +
      o.categories.map(function (c) { return '<button class="chip' + (S.omCat === c.id ? ' on' : '') + '" data-a="omCat" data-id="' + c.id + '">' + esc(c.name) + '</button>'; }).join('') + '</div>';
    h += '<input class="text" data-i="omq" type="search" autocomplete="off" placeholder="Tovar qidirish" value="' + esc(S.omQ) + '">';
    h += '<div id="omList">' + omListHtml() + '</div>';
    h += '<button class="btn ghost" data-a="omNewProduct">' + ic('plus', 18, 2.4) + 'Yangi tovar qo‘shish</button>';
    if (owner) {
      h += '<div class="card pad"><label class="kv" style="align-items:center"><span style="flex:1;color:var(--ink)">Xaridni kassaga avtomatik yozish<br><small style="color:var(--muted);font-weight:600">Kirimda narx kiritilsa, “Chiqim” bo‘lib kassaga tushadi</small></span>' +
        '<input type="checkbox" data-i="autokassa" style="width:24px;height:24px"' + (o.auto_kassa ? ' checked' : '') + '></label></div>';
    }
    return h + '</div>' + tabs('ombor');
  }

  function omListHtml() {
    var q = S.omQ.trim().toLowerCase();
    var cats = S.om.categories.filter(function (c) { return S.omCat === 0 || c.id === S.omCat; });
    var html = '', n = 0;
    cats.forEach(function (c) {
      var ps = c.products.filter(function (p) { return !q || p.name.toLowerCase().indexOf(q) >= 0; });
      if (!ps.length) return;
      n += ps.length;
      html += '<div class="sec"><div class="sec-h"><span>' + esc(c.name) + '</span></div><div class="card">' + ps.map(function (p) {
        return '<button class="row" data-a="omOpen" data-id="' + p.id + '"><span class="mid"><span class="t">' + esc(p.name) + '</span>' +
          '<span class="m">' + (p.min_stock ? 'Minimum ' + p.min_stock + ' ' + esc(p.unit) : esc(p.unit)) + '</span></span>' +
          '<span class="amt num ' + (p.low ? 'out' : '') + '">' + money(p.stock) + ' <small style="font-weight:600;color:var(--muted)">' + esc(p.unit) + '</small></span></button>';
      }).join('') + '</div></div>';
    });
    return html || '<div class="card pad"><div class="empty">Tovar topilmadi.<br>Pastdagi tugma bilan yangi tovar qo‘shing.</div></div>';
  }

  function omMoveValid() {
    var m = S.omMove;
    return +digits(m.qty) > 0;
  }
  function omMoveBtn() {
    var m = S.omMove, n = +digits(m.qty);
    return 'Saqlash' + (n > 0 ? ' · ' + money(n) + ' ' + m.product.unit : '');
  }
  function omReasons() { return S.omMove.kind === 'kirim' ? S.om.in_reasons : S.om.out_reasons; }

  function omCostHtml() {
    var m = S.omMove;
    if (!(m.kind === 'kirim' && m.reason === 'Xarid')) return '';
    var h = '<div class="sec"><label class="label" for="omcost">Jami narxi <small>(ixtiyoriy)</small></label><input id="omcost" class="text" data-i="omcost" type="text" inputmode="numeric" autocomplete="off" placeholder="0 so‘m" value="' + esc(m.cost ? money(+digits(m.cost)) : '') + '">';
    if (S.om.auto_kassa) {
      h += '<div class="info">' + ic('info', 18) + '<span>Narx kiritilsa, kassaga “Chiqim” bo‘lib yoziladi. Buning uchun kun ochiq bo‘lishi kerak.</span></div>' +
        '<div class="methods">' + S.me.methods.map(function (x) { return '<button class="' + (m.method === x ? 'on' : '') + '" data-a="omMethod" data-m="' + x + '">' + x + '</button>'; }).join('') + '</div>';
    }
    return h + '</div>';
  }

  function viewOmMove() {
    var m = S.omMove, p = m.product;
    var h = '<div class="screen no-tab"><div class="backrow"><button class="round" data-a="tab" data-v="ombor" aria-label="Orqaga">' + ic('back', 22) + '</button><div class="top"><div class="l"><span class="eyebrow">' + esc(p.cat) + '</span><h1>' + esc(p.name) + '</h1></div></div></div>';
    h += '<div class="card pad"><div class="kv"><span>Hozirgi qoldiq</span><b class="num">' + money(p.stock) + ' ' + esc(p.unit) + '</b></div>' +
      (p.min_stock ? '<div class="kv"><span>Minimal qoldiq</span><b class="num">' + money(p.min_stock) + ' ' + esc(p.unit) + '</b></div>' : '') + '</div>';
    h += '<div class="seg"><button class="' + (m.kind === 'kirim' ? 'on in' : '') + '" data-a="omKind" data-k="kirim">' + ic('in', 18, 2.4) + 'Kirim</button>' +
      '<button class="' + (m.kind === 'chiqim' ? 'on out' : '') + '" data-a="omKind" data-k="chiqim">' + ic('out', 18, 2.4) + 'Chiqim</button></div>';
    h += '<div class="field"><label for="omqty">Soni</label><div class="inline"><input id="omqty" data-i="omqty" type="text" inputmode="numeric" autocomplete="off" placeholder="0" value="' + esc(m.qty ? money(+digits(m.qty)) : '') + '"><span class="unit">' + esc(p.unit) + '</span></div></div>';
    h += '<div class="sec"><span class="label">Sababi</span><div class="chips">' + omReasons().map(function (r) { return '<button class="chip' + (m.reason === r ? ' on' : '') + '" data-a="omReason" data-r="' + esc(r) + '">' + esc(r) + '</button>'; }).join('') + '</div></div>';
    h += '<div id="omCostBox">' + omCostHtml() + '</div>';
    h += '<div class="sec"><label class="label" for="omnote">Izoh <small>(ixtiyoriy)</small></label><input id="omnote" class="text" data-i="omnote" type="text" maxlength="200" autocomplete="off" value="' + esc(m.note) + '"></div>';
    h += '<button class="link" data-a="omCountOpen" style="text-align:left">Qoldiqni sanab to‘g‘rilash</button>';
    h += '<div class="grow"><button id="omSave" class="btn" data-a="omSave"' + (omMoveValid() ? '' : ' disabled') + '>' + ic('check', 20, 2.4) + '<span id="omSaveLbl">' + omMoveBtn() + '</span></button></div></div>';
    return h;
  }

  function viewOmNew() {
    var n = S.omNew;
    var h = '<div class="screen no-tab"><div class="backrow"><button class="round" data-a="tab" data-v="ombor" aria-label="Orqaga">' + ic('back', 22) + '</button><h1>Yangi tovar</h1></div>';
    h += '<div class="sec"><span class="label">Turi</span><div class="chips">' + S.om.categories.map(function (c) { return '<button class="chip' + (n.cat === c.id ? ' on' : '') + '" data-a="omNewCat" data-id="' + c.id + '">' + esc(c.name) + '</button>'; }).join('') + '</div>' +
      (S.me.role === 'owner' ? '<button class="link" data-a="omAddCat" style="text-align:left">+ Yangi tur qo‘shish</button>' : '') + '</div>';
    h += '<div class="sec"><label class="label" for="omnm">Tovar nomi</label><input id="omnm" class="text" data-i="omnm" type="text" maxlength="100" autocomplete="off" placeholder="Masalan: Qizil atirgul" value="' + esc(n.name) + '"></div>';
    h += '<div class="sec"><span class="label">O‘lchov birligi</span><div class="chips">' + S.om.units.map(function (u) { return '<button class="chip' + (n.unit === u ? ' on' : '') + '" data-a="omNewUnit" data-u="' + esc(u) + '">' + esc(u) + '</button>'; }).join('') + '</div></div>';
    h += '<div class="sec"><label class="label" for="omnmin">Minimal qoldiq <small>(shundan kam bo‘lsa ogohlantiradi)</small></label><input id="omnmin" class="text" data-i="omnmin" type="text" inputmode="numeric" autocomplete="off" placeholder="0" value="' + esc(n.min) + '"></div>';
    h += '<div class="grow"><button id="omNewSave" class="btn" data-a="omNewSave"' + (n.cat && n.name.trim() ? '' : ' disabled') + '>' + ic('check', 20, 2.4) + 'Saqlash</button></div></div>';
    return h;
  }

  function viewOmHist() {
    var owner = S.me.role === 'owner';
    var h = '<div class="screen no-tab"><div class="backrow"><button class="round" data-a="tab" data-v="ombor" aria-label="Orqaga">' + ic('back', 22) + '</button><h1>Harakatlar</h1></div>';
    if (!S.omHist) return h + '<div class="empty">Yuklanmoqda…</div></div>';
    h += '<div class="card">' + (S.omHist.length ? S.omHist.map(function (m) {
      var plus = m.qty > 0;
      var inner = '<span class="ic ' + (plus ? 'in' : 'out') + '">' + ic(plus ? 'in' : 'out') + '</span><span class="mid"><span class="t">' + esc(m.product) + '</span><span class="m">' +
        esc(m.reason) + ' · ' + esc(m.time) + (m.by ? ' · ' + esc(m.by) : '') + (m.linked ? ' · kassada' : '') + (m.voided ? ' · bekor qilingan' : '') + '</span></span>' +
        '<span class="amt num ' + (plus ? 'in' : 'out') + '">' + (plus ? '+' : '−') + money(Math.abs(m.qty)) + ' ' + esc(m.unit) + '</span>';
      var cls = 'row' + (m.voided ? ' void' : '');
      if (owner && !m.voided && m.kind !== 'sanash') return '<button class="' + cls + '" data-a="omVoid" data-id="' + m.id + '" aria-label="Harakatni bekor qilish">' + inner + '</button>';
      return '<div class="' + cls + '">' + inner + '</div>';
    }).join('') : '<div class="empty">Hali harakat yo‘q.</div>') + '</div>';
    if (owner && S.omHist.length) h += '<div class="hint">Bekor qilish uchun harakat ustiga bosing</div>';
    return h + '</div>';
  }

  function omCountModal() {
    var c = S.modal.count, p = c.product;
    return '<div class="scrim" data-a="closeModal"><div class="sheet" role="dialog" aria-modal="true" aria-label="Sanash"><h2>Qoldiqni sanash</h2>' +
      '<p class="hint" style="text-align:left;margin:0">' + esc(p.name) + ': tizimda ' + money(p.stock) + ' ' + esc(p.unit) + '. Haqiqatda nechta bor?</p>' +
      '<input id="omcnt" class="text" data-i="omcnt" type="text" inputmode="numeric" autocomplete="off" placeholder="Soni" value="' + esc(c.val) + '">' +
      '<button class="btn" data-a="omCountSave">Saqlash</button><button class="btn ghost" data-a="closeModal">Bekor</button></div></div>';
  }

  function omVoidModal() {
    return '<div class="scrim" data-a="closeModal"><div class="sheet" role="dialog" aria-modal="true" aria-label="Harakatni bekor qilish"><h2>Harakatni bekor qilish</h2>' +
      '<p class="hint" style="text-align:left;margin:0">Ombor qoldig‘i qaytariladi. Kassaga bog‘langan yozuv bo‘lsa, u ham bekor qilinadi.</p>' +
      '<button class="btn" data-a="omVoidConfirm" style="background:var(--out)">Bekor qilish</button><button class="btn ghost" data-a="closeModal">Yo‘q</button></div></div>';
  }

  function omCatModal() {
    return '<div class="scrim" data-a="closeModal"><div class="sheet" role="dialog" aria-modal="true" aria-label="Yangi tur"><h2>Yangi tur</h2>' +
      '<input id="omcat" class="text" data-i="omcat" type="text" maxlength="60" autocomplete="off" placeholder="Masalan: Idishlar" value="' + esc(S.modal.newCat.name) + '">' +
      '<button class="btn" data-a="omCatSave">Saqlash</button><button class="btn ghost" data-a="closeModal">Bekor</button></div></div>';
  }

  function modalHtml() {
    if (!S.modal) return '';
    if (S.modal.count) return omCountModal();
    if (S.modal.voidMove) return omVoidModal();
    if (S.modal.newCat) return omCatModal();
    return '<div class="scrim" data-a="closeModal"><div class="sheet" role="dialog" aria-modal="true" aria-label="Yozuvni bekor qilish"><h2>Yozuvni bekor qilish</h2>' +
      '<p class="hint" style="text-align:left;margin:0">Yozuv o‘chmaydi, belgilanadi va hisobga kirmaydi.</p>' +
      '<input id="vreason" class="text" data-i="vreason" type="text" maxlength="200" placeholder="Sababi (ixtiyoriy)" value="' + esc(S.modal.reason) + '">' +
      '<button class="btn" data-a="confirmVoid" style="background:var(--out)">Bekor qilish</button><button class="btn ghost" data-a="closeModal">Yo‘q</button></div></div>';
  }

  function render() {
    var v = S.view, html;
    if (v === 'entry') html = viewEntry();
    else if (v === 'close') html = viewClose();
    else if (v === 'history') html = viewHistory();
    else if (v === 'day') html = viewDay();
    else if (v === 'report') html = viewReport();
    else if (v === 'ombor') html = viewOmbor();
    else if (v === 'omMove') html = viewOmMove();
    else if (v === 'omNew') html = viewOmNew();
    else if (v === 'omHist') html = viewOmHist();
    else html = viewHome();
    $app.innerHTML = html + modalHtml();
    window.scrollTo(0, 0);
  }

  /* ---------- actions ---------- */
  function go(view) {
    S.view = view;
    S.modal = null;
    if (view === 'home') {
      return loadToday().then(render).catch(function () {});
    }
    if (view === 'history') {
      S.days = null; render();
      return api('/days' + qs('limit=30')).then(function (d) { S.days = d; render(); }).catch(function (e) { toast(e.message, true); });
    }
    if (view === 'ombor') {
      if (!S.om) render();
      return api('/ombor' + qs()).then(function (o) { S.om = o; render(); }).catch(function (e) { toast(e.message, true); });
    }
    if (view === 'omHist') {
      S.omHist = null; render();
      return api('/ombor/moves' + qs('limit=60')).then(function (m) { S.omHist = m; render(); }).catch(function (e) { toast(e.message, true); });
    }
    if (view === 'report') {
      S.report = null; render();
      return api('/report' + qs('period=' + S.period)).then(function (r) { S.report = r; render(); }).catch(function (e) { toast(e.message, true); });
    }
    render();
  }

  function busyRun(fn) {
    if (S.busy) return;
    S.busy = true;
    var p;
    try { p = fn(); } catch (e) { S.busy = false; throw e; }
    p.then(function () { S.busy = false; }, function () { S.busy = false; });
  }

  var actions = {
    tab: function (el) { go(el.dataset.v); },
    home: function () { go('home'); },
    toggleAll: function () { S.showAll = !S.showAll; render(); },
    openDay: function () {
      busyRun(function () {
        return guard(api('/day/open' + qs(), { method: 'POST' })).then(function () { toast('Kun ochildi'); return go('home'); });
      });
    },
    newEntry: function (el) {
      S.entry = { kind: el.dataset.k, method: 'Naqd', amount: '', note: '' };
      S.view = 'entry'; render();
      var i = document.getElementById('amount'); if (i) i.focus();
    },
    kind: function (el) { S.entry.kind = el.dataset.k; S.entry.note = ''; render(); },
    method: function (el) { S.entry.method = el.dataset.m; render(); },
    quick: function (el) {
      S.entry.amount = String(+digits(S.entry.amount) + +el.dataset.n);
      var i = document.getElementById('amount');
      i.value = money(+S.entry.amount); updateEntryUI();
    },
    note: function (el) {
      S.entry.note = S.entry.note === el.dataset.n ? '' : el.dataset.n;
      render();
    },
    saveEntry: function () {
      var e = S.entry;
      busyRun(function () {
        return guard(api('/entries' + qs(), { method: 'POST', body: { kind: e.kind, method: e.method, amount: +digits(e.amount), note: e.note } }))
          .then(function () { toast('Saqlandi'); return go('home'); });
      });
    },
    startClose: function () { S.close = { actual: '', note: '' }; S.view = 'close'; render(); var i = document.getElementById('actual'); if (i) i.focus(); },
    doClose: function () {
      var c = S.close;
      busyRun(function () {
        return guard(api('/day/close' + qs(), { method: 'POST', body: { actual_cash: +digits(c.actual), diff_note: c.note } }))
          .then(function () { toast('Kun yopildi. Hisobot egasiga yuborildi'); return go('home'); });
      });
    },
    void: function (el) { S.modal = { id: +el.dataset.id, reason: '' }; render(); var i = document.getElementById('vreason'); if (i) i.focus(); },
    closeModal: function (el, ev) { if (ev.target === el || el.classList.contains('btn')) { S.modal = null; render(); } },
    confirmVoid: function () {
      var m = S.modal;
      busyRun(function () {
        return guard(api('/entries/' + m.id + '/void', { method: 'POST', body: { reason: m.reason } })).then(function () {
          S.modal = null; toast('Yozuv bekor qilindi');
          if (S.view === 'day') return actions.openDayDetail({ dataset: { id: S.day.id } });
          return go('home');
        });
      });
    },
    reopen: function (el) {
      busyRun(function () {
        return guard(api('/day/' + el.dataset.id + '/reopen', { method: 'POST' })).then(function () { toast('Kun qayta ochildi'); return go('home'); });
      });
    },
    openDayDetail: function (el) {
      return guard(api('/days/' + el.dataset.id)).then(function (d) { S.day = d; S.view = 'day'; render(); });
    },

    omCat: function (el) { S.omCat = +el.dataset.id; render(); },
    omHist: function () { go('omHist'); },
    omOpen: function (el) {
      var p = findProduct(+el.dataset.id);
      if (!p) return;
      S.omMove = { product: p, kind: 'kirim', reason: 'Xarid', qty: '', cost: '', method: 'Naqd', note: '' };
      S.view = 'omMove'; render();
      var i = document.getElementById('omqty'); if (i) i.focus();
    },
    omKind: function (el) {
      var m = S.omMove; m.kind = el.dataset.k; m.reason = m.kind === 'kirim' ? 'Xarid' : 'Sotuv'; m.cost = ''; render();
    },
    omReason: function (el) { S.omMove.reason = el.dataset.r; render(); },
    omMethod: function (el) { S.omMove.method = el.dataset.m; render(); },
    omSave: function () {
      var m = S.omMove, cost = +digits(m.cost);
      var body = { product_id: m.product.id, kind: m.kind, reason: m.reason, qty: +digits(m.qty), note: m.note };
      if (m.kind === 'kirim' && m.reason === 'Xarid' && cost > 0) { body.cost = cost; body.method = m.method; }
      busyRun(function () {
        return guard(api('/ombor/moves' + qs(), { method: 'POST', body: body })).then(function (r) {
          toast(r.linked ? 'Saqlandi va kassaga yozildi' : 'Saqlandi');
          return go('ombor');
        });
      });
    },
    omCountOpen: function () { S.modal = { count: { product: S.omMove.product, val: '' } }; render(); var i = document.getElementById('omcnt'); if (i) i.focus(); },
    omCountSave: function () {
      var c = S.modal.count;
      if (c.val === '') return;
      busyRun(function () {
        return guard(api('/ombor/count' + qs(), { method: 'POST', body: { product_id: c.product.id, counted: +digits(c.val) } })).then(function (r) {
          S.modal = null; toast(r.changed ? 'Qoldiq to‘g‘rilandi' : 'Qoldiq to‘g‘ri'); return go('ombor');
        });
      });
    },
    omNewProduct: function () { S.omNew = { cat: S.omCat || 0, name: '', unit: 'dona', min: '' }; S.view = 'omNew'; render(); },
    omNewCat: function (el) { S.omNew.cat = +el.dataset.id; render(); },
    omNewUnit: function (el) { S.omNew.unit = el.dataset.u; render(); },
    omAddCat: function () { S.modal = { newCat: { name: '' } }; render(); var i = document.getElementById('omcat'); if (i) i.focus(); },
    omCatSave: function () {
      var name = S.modal.newCat.name;
      if (!name.trim()) return;
      busyRun(function () {
        return guard(api('/ombor/categories', { method: 'POST', body: { name: name } })).then(function (r) {
          S.modal = null;
          return api('/ombor' + qs()).then(function (o) { S.om = o; S.omNew.cat = r.id; render(); });
        });
      });
    },
    omNewSave: function () {
      var n = S.omNew;
      busyRun(function () {
        return guard(api('/ombor/products', { method: 'POST', body: { category_id: n.cat, name: n.name, unit: n.unit, min_stock: +digits(n.min) } })).then(function () {
          toast('Tovar qo‘shildi'); S.omCat = n.cat; return go('ombor');
        });
      });
    },
    omVoid: function (el) { S.modal = { voidMove: +el.dataset.id }; render(); },
    omVoidConfirm: function () {
      var id = S.modal.voidMove;
      busyRun(function () {
        return guard(api('/ombor/moves/' + id + '/void', { method: 'POST' })).then(function () {
          S.modal = null; toast('Harakat bekor qilindi'); return go('omHist');
        });
      });
    },
    period: function (el) { S.period = el.dataset.p; go('report'); },
    export: function () {
      var r = S.report;
      busyRun(function () {
        return guard(api('/export', { method: 'POST', body: { start: r.start, end: r.end, branch_id: S.branchId } })).then(function () { toast('Excel fayl Telegram’ga yuborildi'); });
      });
    }
  };

  function updateEntryUI() {
    var b = document.getElementById('saveBtn'), l = document.getElementById('saveLbl');
    if (b) b.disabled = !entryValid();
    if (l) l.textContent = entryBtnLabel();
  }
  function updateCloseUI() {
    var d = document.getElementById('diffBox'), n = document.getElementById('noteBox'), b = document.getElementById('closeBtn');
    if (d) d.innerHTML = closeDiffHtml();
    var had = !!document.getElementById('cnote');
    var need = closeDiff().state === 'bad';
    if (n && had !== need) n.innerHTML = closeNoteHtml();
    if (b) b.disabled = !closeValid();
  }

  document.addEventListener('click', function (ev) {
    var el = ev.target.closest('[data-a]');
    if (!el) return;
    var fn = actions[el.dataset.a];
    if (fn) fn(el, ev);
  });

  document.addEventListener('input', function (ev) {
    var el = ev.target, k = el.dataset && el.dataset.i;
    if (!k) return;
    if (k === 'amount' || k === 'actual') {
      var raw = digits(el.value).slice(0, 10);
      el.value = raw ? money(+raw) : '';
      if (k === 'amount') { S.entry.amount = raw; updateEntryUI(); }
      else { S.close.actual = raw; updateCloseUI(); }
    } else if (k === 'note') {
      S.entry.note = el.value;
      var chips = document.querySelectorAll('.chip[data-a="note"]');
      Array.prototype.forEach.call(chips, function (c) { c.classList.toggle('on', c.dataset.n === el.value); });
    } else if (k === 'cnote') {
      S.close.note = el.value; updateCloseUI();
    } else if (k === 'omq') {
      S.omQ = el.value; var l = document.getElementById('omList'); if (l) l.innerHTML = omListHtml();
    } else if (k === 'omqty') {
      var q = digits(el.value).slice(0, 7); el.value = q ? money(+q) : ''; S.omMove.qty = q;
      var b = document.getElementById('omSave'), lb = document.getElementById('omSaveLbl');
      if (b) b.disabled = !omMoveValid(); if (lb) lb.textContent = omMoveBtn();
    } else if (k === 'omcost') {
      var c2 = digits(el.value).slice(0, 10); el.value = c2 ? money(+c2) : ''; S.omMove.cost = c2;
    } else if (k === 'omnote') {
      S.omMove.note = el.value;
    } else if (k === 'omcnt') {
      var c3 = digits(el.value).slice(0, 7); el.value = c3 ? money(+c3) : ''; S.modal.count.val = c3;
    } else if (k === 'omcat') {
      S.modal.newCat.name = el.value;
    } else if (k === 'omnm') {
      S.omNew.name = el.value; var sb = document.getElementById('omNewSave'); if (sb) sb.disabled = !(S.omNew.cat && S.omNew.name.trim());
    } else if (k === 'omnmin') {
      var c4 = digits(el.value).slice(0, 7); el.value = c4; S.omNew.min = c4;
    } else if (k === 'vreason') {
      S.modal.reason = el.value;
    }
  });

  document.addEventListener('change', function (ev) {
    if (ev.target.dataset && ev.target.dataset.i === 'autokassa') {
      var on = ev.target.checked;
      api('/ombor/settings', { method: 'POST', body: { auto_kassa: on } }).then(function () {
        S.om.auto_kassa = on; toast(on ? 'Xaridlar kassaga yoziladi' : 'Xaridlar kassaga yozilmaydi');
      }).catch(function (e) { ev.target.checked = !on; toast(e.message, true); });
      return;
    }
    if (ev.target.dataset && ev.target.dataset.i === 'branch') {
      S.branchId = +ev.target.value;
      go('report');
    }
  });

  /* ---------- start ---------- */
  function start() {
    if (!INIT) {
      message('Telegram orqali oching', 'Bu dastur faqat Telegram ichida ishlaydi. Botga /start yozib, “Ochish” tugmasini bosing.');
      return;
    }
    api('/me').then(function (me) {
      S.me = me; S.branchId = me.branch.id;
      return go('home');
    }).catch(function (e) {
      if (e.status === 401 || e.status === 403) message('Ruxsat yo‘q', e.message);
      else message('Ulanib bo‘lmadi', 'Internetni tekshirib, qayta oching.');
    });
  }
  start();
})();
