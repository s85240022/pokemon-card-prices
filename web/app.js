'use strict';
const $ = s => document.querySelector(s);
const nf = new Intl.NumberFormat('zh-TW');
const STORE = 'pkm-price-v1';
const DEF = { cur: 'twd', region: 'jp', psaRate: 35, fee: 1100, collection: [] };

const REG = {
  tw: { label: '繁中版', short: '繁中', cur: 'TWD', sym: 'NT$' },
  jp: { label: '日版', short: '日版', cur: 'JPY', sym: '¥' },
  en: { label: '美版', short: '美版', cur: 'USD', sym: 'US$' },
};
const RK = ['tw', 'jp', 'en'];
const GRADES = [['raw', '裸卡'], ['psa10', 'PSA 10'], ['psa9', 'PSA 9'], ['bgs95', 'BGS 9.5']];
const GL = Object.fromEntries(GRADES);
const PAGE = 60;

let CARDS = [], byId = {}, META = { rates: { JPY: 0.21, USD: 32 } };
const UI = { sel: null, cg: 'raw', range: 90, shown: PAGE, img: null, hist: {} };

/* ---------- 本機儲存 ---------- */
function load() {
  try { return Object.assign({}, DEF, JSON.parse(localStorage.getItem(STORE) || '{}')); }
  catch (e) { return Object.assign({}, DEF); }
}
function save() { try { localStorage.setItem(STORE, JSON.stringify(S)); } catch (e) { } }
let S = load();
if (!Array.isArray(S.collection)) S.collection = [];

/* ---------- 價格工具 ---------- */
const price = (c, r, g) => { const v = c.p && c.p[r] && c.p[r][g]; return (v === undefined || v === null) ? null : v; };
const count = (c, r, g) => (c.n && c.n[r] && c.n[r][g]) || 0;
const isStale = (c, r, g) => r === 'jp' && price(c, r, g) !== null && count(c, r, g) === 0;
const twd = (v, r) => v === null ? null : (r === 'tw' ? v : v * META.rates[REG[r].cur]);
const fmtT = v => v === null ? '—' : 'NT$' + nf.format(Math.round(v));
const fmtO = (v, r) => v === null ? '—' : REG[r].sym + nf.format(r === 'en' ? Math.round(v * 100) / 100 : Math.round(v));
const fmtMain = (v, r) => S.cur === 'twd' ? fmtT(twd(v, r)) : fmtO(v, r);
const fmtSub = (v, r) => (v === null || r === 'tw') ? '' : (S.cur === 'twd' ? fmtO(v, r) : '≈ ' + fmtT(twd(v, r)));
const signT = v => (v >= 0 ? '+' : '−') + 'NT$' + nf.format(Math.abs(Math.round(v)));
const esc = s => String(s ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
function fmtChg(x) {
  if (x === null || x === undefined) return '<span class="chg flat">—</span>';
  if (Math.abs(x) < 0.0005) return '<span class="chg flat">0.0%</span>';
  return `<span class="chg ${x > 0 ? 'up' : 'down'}">${x > 0 ? '▲' : '▼'} ${Math.abs(x * 100).toFixed(1)}%</span>`;
}
const cname = c => c.name.tw || c.name.jp || c.name.en || c.id;
const boxName = c => c.setName.tw || c.setName.jp || c.set;
const setLabel = (c, r) => r === 'en' ? (c.setName.en ? `${c.setName.en} · ${c.enNo}` : '沒有對應的美版')
  : `${(r === 'tw' ? c.setName.tw : c.setName.jp) || c.setName.jp || c.set} · ${c.no}`;
const gridLabel = (c, r) => r === 'en' ? setLabel(c, r) : `${boxName(c)} · ${c.no}`;

function imgFor(c, pref) {
  const order = [pref, 'jp', 'tw', 'en'];
  for (const r of order) if (c.img && c.img[r]) return c.img[r];
  return null;
}
function thumb(c, pref) {
  const src = imgFor(c, pref);
  const fallback = [c.img.jp, c.img.tw, c.img.en].filter(u => u && u !== src);
  return `<div class="thumb">${src ? `<img loading="lazy" decoding="async" alt="${esc(cname(c))} 卡圖" src="${esc(src)}" data-fb="${esc(fallback.join('|'))}">` : ''}<div class="noimg"${src ? ' hidden' : ''}>${esc(cname(c))}<br>暫無卡圖</div></div>`;
}
document.addEventListener('error', e => {
  const img = e.target;
  if (!(img instanceof HTMLImageElement) || !img.dataset) return;
  const fb = (img.dataset.fb || '').split('|').filter(Boolean);
  if (fb.length) { img.src = fb.shift(); img.dataset.fb = fb.join('|'); }
  else { img.hidden = true; const n = img.parentElement.querySelector('.noimg'); if (n) n.hidden = false; }
}, true);

/* ---------- 列表 ---------- */
function filtered() {
  const q = $('#q').value.trim().toLowerCase(), set = $('#setSel').value, rar = $('#rar').value, r = S.region, sort = $('#sort').value;
  let list = CARDS.filter(c => {
    if (set && c.set !== set) return false;
    if (rar && c.rarity !== rar) return false;
    if (!q) return true;
    const hay = [c.name.tw, c.name.jp, c.name.en, c.set, c.no, c.enNo, c.setName.tw, c.setName.jp, c.setName.en].join(' ').toLowerCase();
    return q.split(/\s+/).every(t => hay.includes(t));
  });
  const val = (c, g) => { const v = twd(price(c, r, g), r); return v === null ? -1 : v; };
  const ch = c => (c.chg7 && c.chg7[r] !== null && c.chg7[r] !== undefined) ? c.chg7[r] : null;
  const keys = {
    raw: (a, b) => val(b, 'raw') - val(a, 'raw'),
    psa10: (a, b) => val(b, 'psa10') - val(a, 'psa10'),
    up: (a, b) => (ch(b) ?? -9) - (ch(a) ?? -9),
    down: (a, b) => (ch(a) ?? 9) - (ch(b) ?? 9),
    new: (a, b) => (b.release + b.no).localeCompare(a.release + a.no),
  };
  return list.sort(keys[sort]);
}
function renderGrid() {
  const list = filtered(), r = S.region, q = $('#q').value.trim();
  const shown = list.slice(0, UI.shown);
  $('#grid').innerHTML = shown.length ? shown.map(c => `
  <button type="button" class="tile" data-id="${esc(c.id)}" aria-current="${c.id === UI.sel}">
    ${thumb(c, r)}
    <div style="min-width:0"><div class="t-name">${esc(cname(c))}</div><div class="t-set">${esc(gridLabel(c, r))}${c.rarity ? ' · ' + esc(c.rarity) : ''}</div></div>
    <div class="t-prices">
      <div><span>${REG[r].short} 裸卡</span><b>${fmtMain(price(c, r, 'raw'), r)}</b></div>
      <div><span>PSA 10</span><b>${fmtMain(price(c, r, 'psa10'), r)}</b></div>
    </div>
    <div>${fmtChg(c.chg7 && c.chg7[r])} <span style="font-size:11px;color:var(--muted)">近 7 天</span></div>
  </button>`).join('') : `<div class="empty">${CARDS.length ? `找不到符合「${esc(q)}」的卡。試試別的卡名、日文或英文名稱，或清除系列與稀有度篩選。` : '還沒有卡價資料。抓價程式第一次執行完成後就會出現。'}</div>`;
  $('#more').hidden = list.length <= UI.shown;
  $('#more').textContent = `顯示更多（還有 ${list.length - UI.shown} 張）`;
}

/* ---------- 明細 ---------- */
async function loadHist(id) {
  if (UI.hist[id]) return UI.hist[id];
  try {
    const r = await fetch(`data/history/${encodeURIComponent(id)}.json`, { cache: 'no-cache' });
    UI.hist[id] = r.ok ? await r.json() : {};
  } catch (e) { UI.hist[id] = {}; }
  return UI.hist[id];
}
function cell(c, r, g, best) {
  const v = price(c, r, g), n = count(c, r, g);
  if (v === null) return `<td><span class="m na">—</span><span class="cnt">無資料</span></td>`;
  const kind = r === 'jp' ? '成交' : (r === 'en' && g === 'raw' ? '市場價' : '刊登');
  const cnt = r === 'en' && g === 'raw' ? 'TCGplayer' : (n ? `${kind} ${n} 筆` : '近 30 天無成交');
  return `<td class="${r === best ? 'best' : ''}"><span class="m">${fmtMain(v, r)}${isStale(c, r, g) ? '<span class="stale">舊</span>' : ''}</span><span class="sub">${fmtSub(v, r) || '&nbsp;'}</span><span class="cnt">${cnt}</span></td>`;
}
function renderDetail() {
  const c = byId[UI.sel]; if (!c) return;
  const imgR = UI.img || S.region;
  const bestOf = g => { let b = null, bv = Infinity; RK.forEach(r => { const v = twd(price(c, r, g), r); if (v !== null && v < bv) { bv = v; b = r; } }); return b; };
  const rows = GRADES.map(([g, l]) => { const b = bestOf(g); return `<tr class="${g === 'raw' || g === 'psa10' ? 'hl' : ''}"><td>${l}</td>${RK.map(r => cell(c, r, g, b)).join('')}</tr>`; }).join('');
  const mult = `<tr class="mult"><td>PSA10 ÷ 裸卡</td>${RK.map(r => { const a = price(c, r, 'raw'), b = price(c, r, 'psa10'); return `<td class="num">${a && b ? (b / a).toFixed(1) + ' 倍' : '—'}</td>`; }).join('')}</tr>`;
  const rate = S.psaRate / 100;
  const calc = RK.map(r => {
    const raw = twd(price(c, r, 'raw'), r), p10 = twd(price(c, r, 'psa10'), r), p9 = twd(price(c, r, 'psa9'), r);
    if (raw === null || p10 === null) return `<div class="calc-row"><span><span class="dot ${r}"></span> ${REG[r].short}</span><small>裸卡或 PSA10 價格不足</small><b class="flat">—</b></div>`;
    const ev = rate * p10 + (1 - rate) * (p9 ?? raw) - raw - S.fee;
    return `<div class="calc-row"><span><span class="dot ${r}"></span> ${REG[r].short}</span><small>買裸卡 ${fmtT(raw)} + 鑑定 ${fmtT(S.fee)}${p9 === null ? '（無 PSA9 價，以裸卡價計）' : ''}</small><b class="${ev >= 0 ? 'up' : 'down'}">${signT(ev)}</b></div>`;
  }).join('');
  const sets = RK.map(r => `<div><span class="dot ${r}"></span><b>${REG[r].short}</b><span class="s">${esc(r === 'tw' && !c.name.tw ? '尚未發行或無資料' : setLabel(c, r))}</span></div>`).join('');
  const names = [c.name.jp, c.name.en].filter(Boolean).filter(n => n !== cname(c)).map(esc).join(' · ');
  const defR = price(c, S.region, 'raw') !== null ? S.region : (RK.find(r => price(c, r, 'raw') !== null) || S.region);
  const defCost = Math.round(twd(price(c, defR, 'raw'), defR) || 0);
  const q = encodeURIComponent(`${c.name.tw || c.name.jp} ${c.no}`);
  $('#detail').innerHTML = `
  <div class="d-close"><b>${esc(cname(c))}</b><button class="btn ghost sm" type="button" data-act="close">關閉</button></div>
  <div class="d-body">
    <div class="d-head">
      <div>${thumb(c, imgR)}
        <div class="img-switch" role="group" aria-label="切換卡圖版本">${RK.filter(r => c.img[r]).map(r => `<button type="button" data-img="${r}" aria-pressed="${imgFor(c, imgR) === c.img[r]}">${REG[r].short}</button>`).join('')}</div>
      </div>
      <div style="min-width:0">
        <h2>${esc(cname(c))}</h2>
        <div class="d-alt">${names}</div>
        <div class="d-box"><span>收錄卡盒</span><b>擴充包「${esc(boxName(c))}」</b></div>
        <div class="chips">${c.rarity ? `<span class="chip rar">${esc(c.rarity)}</span>` : ''}<span class="chip">${esc(c.set)} · ${esc(c.release.slice(0, 7))}</span>${c.enNo && !c.enVerified ? '<span class="chip" title="美版對應是用卡名自動比對，可能有誤">美版對應未確認</span>' : ''}</div>
        <div class="sets">${sets}</div>
      </div>
    </div>
    <div>
      <h3>各版本價格 <span style="font-weight:400;letter-spacing:0">${S.cur === 'twd' ? '已換算台幣，小字為原幣' : '原幣，小字為換算台幣'}</span></h3>
      <div class="tbl-wrap"><table class="ptable">
        <thead><tr><th>等級</th>${RK.map(r => `<th><span class="dot ${r}"></span> ${REG[r].short}</th>`).join('')}</tr></thead>
        <tbody>${rows}${mult}</tbody>
      </table></div>
      <p class="note">「最低」是換算台幣後最便宜的版本。價格更新日：${esc(c.upd || '—')}</p>
      <div class="links">
        ${c.snk ? `<a href="https://snkrdunk.com/apparels/${encodeURIComponent(c.snk)}" target="_blank" rel="noopener">SNKRDUNK 日版行情 ↗</a>` : ''}
        <a href="https://www.ruten.com.tw/find/?q=${q}" target="_blank" rel="noopener">露天搜尋 ↗</a>
        ${c.enNo ? `<a href="https://www.tcgplayer.com/search/pokemon/product?q=${encodeURIComponent(c.name.en + ' ' + c.enNo.split('/')[0])}" target="_blank" rel="noopener">TCGplayer ↗</a>` : ''}
      </div>
    </div>
    <div>
      <h3>價格走勢（換算台幣）
        <span style="display:flex;gap:6px;flex-wrap:wrap">
          <span class="seg"><button type="button" data-cg="raw" aria-pressed="${UI.cg === 'raw'}">裸卡</button><button type="button" data-cg="psa10" aria-pressed="${UI.cg === 'psa10'}">PSA 10</button></span>
          <span class="seg">${[[30, '30天'], [90, '90天'], [365, '1年']].map(([d, l]) => `<button type="button" data-range="${d}" aria-pressed="${UI.range === d}">${l}</button>`).join('')}</span>
        </span>
      </h3>
      <div class="chart-wrap" id="chartWrap"><p class="note">載入走勢中…</p></div>
      <div class="legend" id="legend"></div>
    </div>
    <div>
      <h3>送 PSA 鑑定划算嗎？
        <label class="inline-field" for="psaRate" style="letter-spacing:0;font-weight:400">預估拿到 10 分機率 <input id="psaRate" type="number" min="0" max="100" step="5" value="${S.psaRate}"> %</label>
      </h3>
      <div class="calc">${calc}</div>
      <p class="note">期望獲利 = 機率 × PSA10 價 + (1 − 機率) × PSA9 價 − 裸卡價 − 鑑定費。鑑定費可在「設定與資料來源」修改。</p>
    </div>
    <div>
      <h3>加入我的收藏</h3>
      <form class="addform" id="addForm">
        <label for="aR">版本<select id="aR">${RK.map(r => `<option value="${r}" ${r === defR ? 'selected' : ''}>${REG[r].label}</option>`).join('')}</select></label>
        <label for="aG">狀態<select id="aG">${GRADES.map(([g, l]) => `<option value="${g}">${l}</option>`).join('')}</select></label>
        <label for="aQ">數量<input id="aQ" type="number" min="1" step="1" value="1"></label>
        <label for="aC">買入單價（台幣）<input id="aC" type="number" min="0" step="10" value="${defCost}"></label>
        <button class="btn" type="submit">加入收藏</button>
      </form>
    </div>
  </div>`;
  drawChart(c);
}

/* ---------- 走勢圖 ---------- */
function nice(mn, mx, n) {
  const span = (mx - mn) || mx * 0.2 || 1, s0 = span / n, p = Math.pow(10, Math.floor(Math.log10(s0))), f = s0 / p;
  const step = (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p, lo = Math.floor(mn / step) * step, hi = Math.ceil(mx / step) * step, t = [];
  for (let v = lo; v <= hi + step / 2; v += step) t.push(v);
  return t;
}
const kfmt = v => v >= 10000 ? (v / 1000).toFixed(v >= 100000 ? 0 : 1).replace(/\.0$/, '') + 'k' : nf.format(Math.round(v));
const DAY = 86400000;
const dnum = s => Date.parse(s + 'T00:00:00Z') / DAY;
const dstr = n => { const d = new Date(n * DAY); return `${d.getUTCMonth() + 1}/${d.getUTCDate()}`; };
async function drawChart(c) {
  const id = c.id, h = await loadHist(id);
  if (UI.sel !== id) return;
  const wrap = $('#chartWrap'); if (!wrap) return;
  const end = Math.floor(Date.now() / DAY), start = end - UI.range;
  const ser = RK.map(r => {
    const pts = ((h[r] || {})[UI.cg] || []).map(([d, v]) => [dnum(d), twd(v, r)]).filter(p => p[0] >= start && p[1] !== null);
    return { r, pts };
  }).filter(s => s.pts.length);
  const legend = RK.map(r => {
    const s = ser.find(x => x.r === r);
    if (!s) return `<span><span class="dot ${r}"></span>${REG[r].short} <b>—</b></span>`;
    const a = s.pts[0][1], b = s.pts[s.pts.length - 1][1];
    return `<span><span class="dot ${r}"></span>${REG[r].short} <b>${fmtT(b)}</b> ${s.pts.length > 1 ? fmtChg((b - a) / a) : ''}</span>`;
  }).join('');
  $('#legend').innerHTML = legend;
  if (!ser.length) { wrap.innerHTML = `<p class="note">這段期間還沒有${GL[UI.cg]}的價格紀錄。繁中與美版從系統上線後每天累積。</p>`; return; }

  const W = 640, H = 250, L = 52, R = 14, T = 14, B = 28;
  let mn = Infinity, mx = -Infinity, x0 = Infinity;
  ser.forEach(s => s.pts.forEach(([d, v]) => { mn = Math.min(mn, v); mx = Math.max(mx, v); x0 = Math.min(x0, d); }));
  x0 = Math.min(x0, end - 1);
  const tk = nice(mn, mx, 4), y0 = tk[0], y1 = tk[tk.length - 1];
  const X = d => L + (W - L - R) * (d - x0) / (end - x0), Y = v => T + (H - T - B) * (1 - (v - y0) / ((y1 - y0) || 1));
  const grid = tk.map(v => `<line x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${kfmt(v)}</text>`).join('');
  const xs = [0, 1 / 3, 2 / 3, 1].map((f, k) => { const d = Math.round(x0 + (end - x0) * f); return `<text x="${X(d)}" y="${H - 8}" text-anchor="${k === 0 ? 'start' : k === 3 ? 'end' : 'middle'}">${dstr(d)}</text>`; }).join('');
  const lines = ser.map(s => s.pts.length > 1 ? `<path class="ln s-${s.r}" d="${s.pts.map((p, i) => (i ? 'L' : 'M') + X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join('')}"/>` : '').join('');
  const dots = ser.map(s => { const p = s.pts[s.pts.length - 1]; return `<circle class="f-${s.r} ring" cx="${X(p[0])}" cy="${Y(p[1])}" r="4"/>`; }).join('');
  wrap.innerHTML = `<svg viewBox="0 0 ${W} ${H}" id="chart" role="img" aria-label="${esc(cname(c))} ${GL[UI.cg]} 近 ${UI.range} 天價格走勢">
    <g class="ax">${grid}${xs}</g>${lines}${dots}
    <line class="vline" id="vline" x1="0" x2="0" y1="${T}" y2="${H - B}" visibility="hidden"/>
    <rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent" id="hit"/></svg><div class="tip" id="tip" hidden></div>`;
  const svg = $('#chart'), hit = $('#hit'), tip = $('#tip'), vl = $('#vline');
  const at = (s, d) => { let v = null; for (const p of s.pts) { if (p[0] <= d) v = p[1]; else break; } return v; };
  const move = e => {
    const b = svg.getBoundingClientRect(), sx = (e.clientX - b.left) * W / b.width;
    const d = Math.round(x0 + (sx - L) / (W - L - R) * (end - x0));
    const x = X(d); vl.setAttribute('x1', x); vl.setAttribute('x2', x); vl.setAttribute('visibility', 'visible');
    const dt = new Date(d * DAY);
    tip.innerHTML = `<div style="font-family:var(--f-body)">${dt.getUTCFullYear()}/${dt.getUTCMonth() + 1}/${dt.getUTCDate()}</div>` +
      ser.map(s => `<div><span><span class="dot ${s.r}"></span> ${REG[s.r].short}</span><b>${fmtT(at(s, d))}</b></div>`).join('');
    tip.hidden = false;
    const px = x / W * b.width, wb = wrap.clientWidth, tw = tip.offsetWidth;
    tip.style.left = Math.max(tw / 2, Math.min(wb - tw / 2, px)) + 'px';
  };
  const out = () => { tip.hidden = true; vl.setAttribute('visibility', 'hidden'); };
  hit.addEventListener('pointermove', move); hit.addEventListener('pointerdown', move); hit.addEventListener('pointerleave', out);
}

/* ---------- 收藏 ---------- */
function renderCollection() {
  const items = S.collection;
  const backup = `<div class="backup"><button class="btn ghost sm" type="button" data-act="export">複製備份文字</button><button class="btn ghost sm" type="button" data-act="import">貼上備份還原</button><textarea id="bk" hidden rows="4" style="width:100%" aria-label="備份文字"></textarea></div>`;
  if (!items.length) {
    $('#collBody').innerHTML = `<div class="empty">收藏是空的。到<a href="#cards">查價</a>頁點一張卡，在明細最下方按「加入收藏」，這裡就會自動算出市值和損益。</div>${backup}`;
    return;
  }
  let val = 0, cost = 0, qty = 0, missing = 0; const byR = { tw: 0, jp: 0, en: 0 };
  const rows = items.map(it => {
    const c = byId[it.card];
    if (!c) return `<tr><td>${esc(it.card)}（已不在追蹤清單）</td><td></td><td></td><td class="n">${it.qty}</td><td class="n">${fmtT(it.cost)}</td><td class="n">—</td><td class="n">—</td><td class="n">—</td><td><button class="btn ghost sm" type="button" data-del="${it.id}">移除</button></td></tr>`;
    const unit = twd(price(c, it.r, it.g), it.r), k = it.cost * it.qty;
    cost += k; qty += it.qty;
    if (unit === null) missing++;
    const v = unit === null ? null : unit * it.qty, pl = v === null ? null : v - k;
    if (v !== null) { val += v; byR[it.r] += v; }
    return `<tr>
      <td><div class="citem">${thumb(c, it.r)}<div><a data-open="${esc(c.id)}">${esc(cname(c))}</a><div style="font-size:12px;color:var(--muted)">${esc(setLabel(c, it.r))}</div></div></div></td>
      <td><span class="dot ${it.r}"></span> ${REG[it.r].short}</td><td>${GL[it.g]}</td>
      <td class="n">${it.qty}</td><td class="n">${fmtT(it.cost)}</td><td class="n">${fmtT(unit)}</td><td class="n"><b>${fmtT(v)}</b></td>
      <td class="n ${pl === null ? '' : pl >= 0 ? 'up' : 'down'}">${pl === null ? '—' : signT(pl) + `<br><small>${k ? ((pl / k) * 100).toFixed(1) + '%' : ''}</small>`}</td>
      <td><button class="btn ghost sm" type="button" data-del="${it.id}">移除</button></td></tr>`;
  }).join('');
  const pl = val - cost;
  $('#collBody').innerHTML = `
  <div class="sum">
    <div><span>收藏總市值</span><b>${fmtT(val)}</b></div>
    <div><span>買入總成本</span><b>${fmtT(cost)}</b></div>
    <div><span>未實現損益${missing ? `（${missing} 筆無價格未計入）` : ''}</span><b class="${pl >= 0 ? 'up' : 'down'}">${signT(pl)}</b></div>
    <div><span>卡片張數</span><b>${qty} 張</b>
      <div class="share" aria-label="各版本市值占比">${RK.map(r => `<i style="width:${val ? byR[r] / val * 100 : 0}%;background:var(--v-${r})"></i>`).join('')}</div>
      <span>${RK.filter(r => byR[r]).map(r => `${REG[r].short} ${Math.round(byR[r] / val * 100)}%`).join('・')}</span></div>
  </div>
  <div class="panel tbl-wrap"><table class="ctable">
    <thead><tr><th>卡牌</th><th>版本</th><th>狀態</th><th>數量</th><th>買入單價</th><th>現價</th><th>市值</th><th>損益</th><th></th></tr></thead>
    <tbody>${rows}</tbody></table></div>${backup}`;
}

/* ---------- 設定頁 ---------- */
function renderSettings() {
  const u = META.updated ? new Date(META.updated) : null;
  $('#updLine').textContent = u ? `價格最後更新：${u.toLocaleString('zh-TW', { hour12: false })}，共追蹤 ${META.cards} 張卡。` : '尚未取得更新時間。';
  $('#rateList').innerHTML = `<dt>1 日圓</dt><dd>NT$ ${META.rates.JPY}</dd><dt>1 美金</dt><dd>NT$ ${META.rates.USD}</dd>`;
  $('#rFee').value = S.fee;
}

/* ---------- 頁面切換與事件 ---------- */
const VIEWS = ['cards', 'collection', 'settings'];
function setView() {
  let v = (location.hash || '#cards').slice(1); if (!VIEWS.includes(v)) v = 'cards';
  VIEWS.forEach(k => { $('#view-' + k).hidden = k !== v; });
  document.querySelectorAll('.nav a').forEach(a => a.setAttribute('aria-current', a.dataset.view === v ? 'page' : 'false'));
  if (v === 'collection') renderCollection();
  if (v === 'settings') renderSettings();
  if (v !== 'cards') closeSheet();
}
function syncToggles() {
  document.querySelectorAll('#curSeg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.cur === S.cur));
  document.querySelectorAll('#vchips .vchip').forEach(b => b.setAttribute('aria-pressed', b.dataset.r === S.region));
}
function renderAll() { syncToggles(); renderGrid(); if (UI.sel) renderDetail(); if (!$('#view-collection').hidden) renderCollection(); }
let toastT;
function toast(msg) { const t = $('#toast'); t.textContent = msg; t.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => t.hidden = true, 2400); }
const narrow = () => matchMedia('(max-width: 980px)').matches;
function openSheet() { if (narrow()) { $('#detail').classList.add('open'); document.body.style.overflow = 'hidden'; $('#detail').scrollTop = 0; } }
function closeSheet() { $('#detail').classList.remove('open'); document.body.style.overflow = ''; }
function select(id) { UI.sel = id; UI.img = null; document.querySelectorAll('.tile').forEach(x => x.setAttribute('aria-current', x.dataset.id === id)); renderDetail(); openSheet(); }
function keepScroll(fn) { const d = $('#detail'), s = d.scrollTop; fn(); d.scrollTop = s; }

$('#grid').addEventListener('click', e => { const t = e.target.closest('.tile'); if (t) select(t.dataset.id); });
let qT;
$('#q').addEventListener('input', () => { clearTimeout(qT); qT = setTimeout(() => { UI.shown = PAGE; renderGrid(); }, 150); });
['#setSel', '#rar', '#sort'].forEach(s => $(s).addEventListener('change', () => { UI.shown = PAGE; renderGrid(); }));
$('#more').addEventListener('click', () => { UI.shown += PAGE; renderGrid(); });
$('#vchips').addEventListener('click', e => { const b = e.target.closest('.vchip'); if (!b) return; S.region = b.dataset.r; save(); renderAll(); });
$('#curSeg').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; S.cur = b.dataset.cur; save(); renderAll(); });
$('#detail').addEventListener('click', e => {
  const cg = e.target.closest('[data-cg]'), rg = e.target.closest('[data-range]'), im = e.target.closest('[data-img]');
  if (cg) { UI.cg = cg.dataset.cg; keepScroll(renderDetail); }
  else if (rg) { UI.range = +rg.dataset.range; keepScroll(renderDetail); }
  else if (im) { UI.img = im.dataset.img; keepScroll(renderDetail); }
  else if (e.target.closest('[data-act="close"]')) closeSheet();
});
$('#detail').addEventListener('change', e => {
  if (e.target.id === 'psaRate') { S.psaRate = Math.max(0, Math.min(100, +e.target.value || 0)); save(); keepScroll(renderDetail); }
});
$('#detail').addEventListener('submit', e => {
  if (e.target.id !== 'addForm') return; e.preventDefault();
  const c = byId[UI.sel], r = $('#aR').value, g = $('#aG').value;
  const qty = Math.max(1, parseInt($('#aQ').value, 10) || 1), cost = Math.max(0, +$('#aC').value || 0);
  S.collection.push({ id: Date.now(), card: c.id, r, g, qty, cost }); save();
  toast(`已加入收藏：${cname(c)}（${REG[r].short}・${GL[g]}）× ${qty}`);
});
$('#collBody').addEventListener('click', async e => {
  const d = e.target.closest('[data-del]'), o = e.target.closest('[data-open]'), act = e.target.closest('[data-act]');
  if (d) { S.collection = S.collection.filter(i => String(i.id) !== d.dataset.del); save(); renderCollection(); toast('已從收藏移除'); }
  else if (o) { location.hash = 'cards'; select(o.dataset.open); const t = document.querySelector(`.tile[data-id="${CSS.escape(o.dataset.open)}"]`); if (t) t.scrollIntoView({ block: 'center' }); }
  else if (act && act.dataset.act === 'export') {
    const text = JSON.stringify(S.collection);
    try { await navigator.clipboard.writeText(text); toast('已複製備份文字，貼到記事本或傳給自己保存'); }
    catch (err) { const bk = $('#bk'); bk.hidden = false; bk.value = text; bk.select(); toast('請手動複製下方文字'); }
  } else if (act && act.dataset.act === 'import') {
    const bk = $('#bk');
    if (bk.hidden || !bk.value.trim()) { bk.hidden = false; bk.value = ''; bk.placeholder = '把備份文字貼在這裡，再按一次「貼上備份還原」'; bk.focus(); return; }
    try {
      const arr = JSON.parse(bk.value);
      if (!Array.isArray(arr) || !arr.every(i => i && i.card && i.r && i.g)) throw new Error('格式不對');
      S.collection = arr; save(); renderCollection(); toast(`已還原 ${arr.length} 筆收藏`);
    } catch (err) { toast('備份文字格式不正確，請確認是完整複製的內容'); }
  }
});
$('#feeForm').addEventListener('submit', e => { e.preventDefault(); S.fee = Math.max(0, +$('#rFee').value || 0); save(); renderAll(); toast('已儲存鑑定費'); });
window.addEventListener('hashchange', setView);
window.addEventListener('resize', () => { if (!narrow()) closeSheet(); });

/* ---------- 啟動 ---------- */
async function boot() {
  setView(); syncToggles();
  try {
    const [cards, meta] = await Promise.all([
      fetch('data/cards.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }),
      fetch('data/meta.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null).catch(() => null),
    ]);
    CARDS = cards; byId = Object.fromEntries(cards.map(c => [c.id, c]));
    if (meta) META = meta;
    const sets = [...new Map(cards.map(c => [c.set, c])).values()].sort((a, b) => b.release.localeCompare(a.release));
    $('#setSel').innerHTML = '<option value="">全部系列</option>' + sets.map(c => `<option value="${esc(c.set)}">${esc(c.set)} ${esc(c.setName.tw || c.setName.jp || '')}</option>`).join('');
    const rars = [...new Set(cards.map(c => c.rarity).filter(Boolean))].sort();
    $('#rar').innerHTML = '<option value="">全部稀有度</option>' + rars.map(r => `<option>${esc(r)}</option>`).join('');
    const u = META.updated ? new Date(META.updated).toLocaleString('zh-TW', { hour12: false }) : '—';
    $('#status').textContent = `共 ${cards.length} 張卡 · 價格更新於 ${u}`;
    if (!narrow() && cards.length) UI.sel = filtered()[0]?.id || null;
    renderAll(); setView();
  } catch (e) {
    $('#status').textContent = '讀不到卡價資料。請確認網路連線後重新整理；如果系統剛建立，要等第一次自動抓價完成。';
    $('#status').classList.add('err');
    renderGrid();
  }
}
boot();
if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => { });
