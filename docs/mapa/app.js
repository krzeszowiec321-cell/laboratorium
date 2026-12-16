// Mapa BTC: wykres na żywo (Lightweight Charts) + analiza z silnik.js + rysunki z rysunki.js.
// Dane: Binance (REST na start, WebSocket na żywo), w razie blokady plik zapasowy z ../data/mapa/.
import * as S from './silnik.js';
import { Warstwa, rgba } from './rysunki.js';

const DANE = '../data/mapa/';
const REST = ['https://api.binance.com', 'https://data-api.binance.vision'];
const WS = ['wss://stream.binance.com:9443/ws/', 'wss://data-stream.binance.vision/ws/'];
const MAX_SWIEC = 1500, DZIEN = 86400000, TZ = 'Europe/Warsaw';
const FONT = "'Signika Variable', Signika, 'Segoe UI', Roboto, sans-serif";
const K = {
  wzrost: '#2dd4bf', spadek: '#f87171', tekst: '#eceef2', tekst2: '#b9bdc7', tekst3: '#9095a1',
  linia: '#3a3e48', linia2: '#2d3037', tlo: '#1f2126', siatka: '#25282e',
  gp: '#facc15', ote: '#a78bfa', fvgB: '#2dd4bf', fvgN: '#f472b6', obB: '#60a5fa', obN: '#fb923c',
  pd: '#22d3ee', pw: '#818cf8', eq: '#fbbf24', crt: '#4ade80', poc: '#a5b4fc', rsi: '#a78bfa', cvd: '#22d3ee',
  dywB: '#4ade80', dywN: '#f87171',
};
const WARSTWY = [
  { id: 'wyr', nazwa: 'Wyrocznia', kolor: '#93c5fd' },
  { id: 'fibo', nazwa: 'Fibonacci', kolor: K.gp },
  { id: 'fvg', nazwa: 'FVG', kolor: K.fvgB },
  { id: 'ob', nazwa: 'Order blocki', kolor: K.obN },
  { id: 'crt', nazwa: 'CRT', kolor: K.crt },
  { id: 'plyn', nazwa: 'Płynność', kolor: K.pd },
  { id: 'profil', nazwa: 'Profil wolumenu', kolor: K.poc },
  { id: 'dyw', nazwa: 'Dywergencje', kolor: K.fvgN },
];
const HORYZONT = { '15m': '4 godzin', '1h': '16 godzin', '4h': 'ok. 2,7 dnia', '1d': '16 dni' };

const pamiec = {
  get(k, d) { try { const v = localStorage.getItem('mapa.' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('mapa.' + k, JSON.stringify(v)); } catch { /* tryb prywatny */ } },
};
const TFY = ['15m', '1h', '4h', '1d'];
const st = {
  tf: TFY.includes(pamiec.get('tf')) ? pamiec.get('tf') : '1h',
  warstwy: new Set(Array.isArray(pamiec.get('warstwy')) ? pamiec.get('warstwy') : WARSTWY.map(w => w.id)),
  wiersze: [], biezaca: null, zrodlo: null, aktualizacjaZapasu: null,
  a: null, lib: {}, stat: null, model: null, rozl: null,
  ws: null, wsHost: 0, wsProby: 0, wsTimer: 0, ostatniKomunikat: 0, ostatniZapas: 0, epoka: 0, najechany: false,
};

// ---------- formatowanie ----------
const nf2 = new Intl.NumberFormat('pl-PL', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const nf0 = new Intl.NumberFormat('pl-PL', { maximumFractionDigits: 0 });
const nfWol = new Intl.NumberFormat('pl-PL', { notation: 'compact', maximumFractionDigits: 1 });
const fData = new Intl.DateTimeFormat('pl-PL', { timeZone: TZ, day: 'numeric', month: 'short', year: 'numeric' });
const fDzienGodz = new Intl.DateTimeFormat('pl-PL', { timeZone: TZ, day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const fPelna = new Intl.DateTimeFormat('pl-PL', { timeZone: TZ, day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
const fGodz = new Intl.DateTimeFormat('pl-PL', { timeZone: TZ, hour: '2-digit', minute: '2-digit' });
const fDzien = new Intl.DateTimeFormat('pl-PL', { timeZone: TZ, day: 'numeric', month: 'short' });
const fMies = new Intl.DateTimeFormat('pl-PL', { timeZone: TZ, month: 'short' });
const fRok = new Intl.DateTimeFormat('pl-PL', { timeZone: TZ, year: 'numeric' });
const cena = p => nf2.format(p);
const cena0 = p => nf0.format(p);
const pct = (x, d = 0) => (x * 100).toFixed(d).replace('.', ',') + '%';
const zmianaPct = (x, d = 2) => (x >= 0 ? '+' : '−') + Math.abs(x * 100).toFixed(d).replace('.', ',') + '%';
const liczba = (x, d = 3) => String(+x.toFixed(d)).replace('.', ',');
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function swiecOdmiana(n) {
  const a = Math.abs(n) % 100, b = a % 10;
  if (n === 1) return 'świecę';
  if (b >= 2 && b <= 4 && !(a >= 12 && a <= 14)) return 'świece';
  return 'świec';
}
function czasEtykieta(t) { const d = new Date(t * 1000); return st.tf === '1d' ? fData.format(d) : fDzienGodz.format(d); }
function znacznikCzasu(t, typ) {
  const d = new Date(t * 1000);
  if (typ === 0) return fRok.format(d);
  if (typ === 1) return fMies.format(d);
  if (typ === 2) return fDzien.format(d);
  return fGodz.format(d);
}

// ---------- wykres ----------
let chart, duchy, swiece, wol, sciezka, rsiS, cvdS, warstwa, warstwaRsi, warstwaCvd, znaczniki = null;
function utworzWykres() {
  const LC = window.LightweightCharts;
  chart = LC.createChart($('#wykres'), {
    autoSize: true,
    layout: {
      background: { type: 'solid', color: K.tlo }, textColor: K.tekst3, fontFamily: FONT, fontSize: 12, attributionLogo: true,
      panes: { separatorColor: K.linia2, separatorHoverColor: 'rgba(165, 180, 252, 0.18)', enableResize: true },
    },
    grid: { vertLines: { color: K.siatka }, horzLines: { color: K.siatka } },
    crosshair: {
      mode: LC.CrosshairMode.Normal,
      vertLine: { color: '#646a76', width: 1, style: LC.LineStyle.Dashed, labelBackgroundColor: '#3a3e48' },
      horzLine: { color: '#646a76', width: 1, style: LC.LineStyle.Dashed, labelBackgroundColor: '#3a3e48' },
    },
    rightPriceScale: { borderColor: K.linia, scaleMargins: { top: 0.08, bottom: 0.06 } },
    timeScale: { borderColor: K.linia, timeVisible: true, secondsVisible: false, rightOffset: 22, barSpacing: 7, minBarSpacing: 1.2, tickMarkFormatter: znacznikCzasu },
    localization: { locale: 'pl-PL', timeFormatter: czasEtykieta },
    kineticScroll: { touch: true, mouse: true },
  });
  const formatCeny = { type: 'custom', formatter: p => cena(p), minMove: 0.01 };
  duchy = chart.addSeries(LC.CandlestickSeries, {
    upColor: rgba(K.wzrost, 0.34), downColor: rgba(K.spadek, 0.34), borderUpColor: rgba(K.wzrost, 0.85), borderDownColor: rgba(K.spadek, 0.85),
    wickUpColor: rgba(K.wzrost, 0.7), wickDownColor: rgba(K.spadek, 0.7), priceLineVisible: false, lastValueVisible: false, priceFormat: formatCeny,
  }, 0);
  swiece = chart.addSeries(LC.CandlestickSeries, {
    upColor: K.wzrost, downColor: K.spadek, borderUpColor: K.wzrost, borderDownColor: K.spadek, wickUpColor: K.wzrost, wickDownColor: K.spadek,
    priceLineColor: '#9095a1', priceLineStyle: LC.LineStyle.Dotted, priceFormat: formatCeny,
  }, 0);
  wol = chart.addSeries(LC.HistogramSeries, { priceScaleId: 'wol', priceFormat: { type: 'volume' }, lastValueVisible: false, priceLineVisible: false }, 0);
  wol.priceScale().applyOptions({ scaleMargins: { top: 0.84, bottom: 0 }, visible: false });
  sciezka = chart.addSeries(LC.LineSeries, {
    color: 'rgba(236, 238, 242, 0.85)', lineWidth: 2, lineStyle: LC.LineStyle.Dashed, priceLineVisible: false,
    lastValueVisible: true, crosshairMarkerVisible: false, priceFormat: formatCeny,
  }, 0);
  rsiS = chart.addSeries(LC.LineSeries, {
    color: K.rsi, lineWidth: 1, priceLineVisible: false, lastValueVisible: true, crosshairMarkerRadius: 3,
    priceFormat: { type: 'custom', formatter: v => v.toFixed(0), minMove: 1 },
    autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }),
  }, 1);
  for (const p of [70, 30]) rsiS.createPriceLine({ price: p, color: 'rgba(144, 149, 161, 0.45)', lineWidth: 1, lineStyle: LC.LineStyle.Dotted, axisLabelVisible: false, title: '' });
  cvdS = chart.addSeries(LC.LineSeries, {
    color: K.cvd, lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 3,
    priceFormat: { type: 'custom', formatter: v => nfWol.format(v), minMove: 0.01 },
  }, 2);
  const panes = chart.panes();
  if (panes.length >= 3) { panes[0].setStretchFactor(0.7); panes[1].setStretchFactor(0.15); panes[2].setStretchFactor(0.15); }
  warstwa = new Warstwa(); swiece.attachPrimitive(warstwa);
  warstwaRsi = new Warstwa({ tytul: 'RSI 14' }); rsiS.attachPrimitive(warstwaRsi);
  warstwaCvd = new Warstwa({ tytul: 'CVD: kupujący − sprzedający' }); cvdS.attachPrimitive(warstwaCvd);
  if (typeof LC.createSeriesMarkers === 'function') znaczniki = LC.createSeriesMarkers(swiece, []);
  chart.subscribeCrosshairMove(p => {
    st.najechany = !!(p && p.time != null && p.point && p.point.x >= 0);
    legenda(st.najechany ? p : null);
  });
}
const doLC = w => ({ time: w[0] / 1000, open: w[1], high: w[2], low: w[3], close: w[4] });
const wolLC = w => ({ time: w[0] / 1000, value: w[5], color: w[4] >= w[1] ? rgba(K.wzrost, 0.3) : rgba(K.spadek, 0.3) });

// ---------- dane ----------
async function pobierz(url, ms = 7000, typ = 'json') {
  const ac = new AbortController(), id = setTimeout(() => ac.abort(), ms);
  try {
    const r = await fetch(url, { signal: ac.signal, cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return typ === 'json' ? await r.json() : await r.arrayBuffer();
  } finally { clearTimeout(id); }
}
const zKlines = r => [r[0], +r[1], +r[2], +r[3], +r[4], +r[5], +r[9]];
async function pobierzSwiece(tf, limit = 1000) {
  for (let i = 0; i < REST.length; i++) {
    try {
      const rows = await pobierz(`${REST[i]}/api/v3/klines?symbol=BTCUSDT&interval=${S.TF[tf].binance}&limit=${limit}`);
      if (!Array.isArray(rows) || rows.length < Math.min(limit, 100)) throw new Error('za mało świec');
      const teraz = Date.now(), zam = [];
      let biez = null;
      for (const r of rows) { if (r[6] >= teraz) biez = zKlines(r); else zam.push(zKlines(r)); }
      return { zamkniete: zam, biezaca: biez, zrodlo: i === 0 ? 'binance' : 'binance-vision' };
    } catch { /* następne źródło */ }
  }
  const j = await pobierz(`${DANE}swiece_${tf}.json`, 9000);
  if (!j || !Array.isArray(j.swiece) || !j.swiece.length) throw new Error('brak danych zapasowych');
  return { zamkniete: j.swiece, biezaca: null, zrodlo: 'zapas', aktualizacja: j.aktualizacja || null };
}
async function pobierzJson(nazwa) { try { return await pobierz(DANE + nazwa, 9000); } catch { return null; } }
function biblioteka(tf) {
  if (!(tf in st.lib)) {
    st.lib[tf] = (async () => {
      try {
        const meta = st.stat && st.stat.tf && st.stat.tf[tf] ? st.stat.tf[tf].biblioteka : null;
        const buf = await pobierz(DANE + (meta && meta.plik ? meta.plik : `biblioteka_${tf}.bin`), 25000, 'bin');
        const L = (meta && meta.L) || S.P.L, H = (meta && meta.H) || S.P.H;
        const n = meta && meta.n ? meta.n : Math.floor(buf.byteLength / (L + 3 * H + 4));
        return n > 0 ? S.biblioteka(buf, n, L, H) : null;
      } catch { return null; }
    })();
  }
  return st.lib[tf];
}

// ---------- stan połączenia i nagłówek ----------
function ustawStan(s) {
  const el = $('#stan'), txt = $('#stan-txt');
  el.dataset.s = s;
  const zap = st.aktualizacjaZapasu ? ` z ${fGodz.format(new Date(st.aktualizacjaZapasu))}` : '';
  txt.textContent = s === 'zywo' ? 'na żywo' : s === 'zapas' ? `dane zapasowe${zap}` : s === 'blad' ? 'brak danych' : 'łączenie…';
}
function aktualizujNaglowek() {
  const w = st.biezaca || st.wiersze[st.wiersze.length - 1];
  if (!w) return;
  $('#cena').textContent = cena(w[4]);
  document.title = `${cena0(w[4])} · Mapa BTC`;
  const cel = w[0] + S.TF[st.tf].ms - DZIEN;           // 24 h przed końcem bieżącej świecy (działa też na danych zapasowych)
  let ref = null;
  for (let i = st.wiersze.length - 1; i >= 0; i--) if (st.wiersze[i][0] <= cel) { ref = st.wiersze[i][4]; break; }
  const z = $('#zmiana');
  if (ref) { const x = w[4] / ref - 1; z.textContent = `${zmianaPct(x)} w 24 h`; z.className = 'zmiana ' + (x >= 0 ? 'plus' : 'minus'); }
  else { z.textContent = ''; z.className = 'zmiana'; }
}
function legenda(p) {
  const el = $('#legenda');
  let d = null, duch = false, r = null, v = null;
  if (p) {
    d = p.seriesData.get(swiece); r = p.seriesData.get(rsiS); v = p.seriesData.get(wol);
    if (!d) { d = p.seriesData.get(duchy); duch = !!d; }
  } else {
    const w = st.biezaca || st.wiersze[st.wiersze.length - 1];
    if (w) { d = doLC(w); v = { value: w[5] }; }
    const R = st.a ? st.a.ctx.R : null;
    if (R && R.length) r = { value: R[R.length - 1] };
  }
  if (!d || d.open == null) { el.innerHTML = ''; return; }
  const zm = d.close / d.open - 1, kl = zm >= 0 ? 'plus' : 'minus';
  el.innerHTML = (duch ? '<span class="prognoza">Prognoza wyroczni</span>' : '') +
    `<span><span class="lc">O</span> ${cena(d.open)}</span><span><span class="lc">H</span> ${cena(d.high)}</span>` +
    `<span><span class="lc">L</span> ${cena(d.low)}</span><span><span class="lc">C</span> ${cena(d.close)} <span class="${kl}">${zmianaPct(zm)}</span></span>` +
    (v && v.value != null && !duch ? `<span><span class="lc">wol.</span> ${nfWol.format(v.value)}</span>` : '') +
    (r && Number.isFinite(r.value) && !duch ? `<span><span class="lc">RSI</span> ${r.value.toFixed(0)}</span>` : '');
}

// ---------- świeca w trakcie i na żywo ----------
let rafId = 0, doRysowania = null;
function rysujSwiece(w) {
  doRysowania = w;
  if (rafId) return;
  rafId = requestAnimationFrame(() => {
    rafId = 0;
    const x = doRysowania; doRysowania = null;
    if (!x) return;
    try { swiece.update(doLC(x)); wol.update(wolLC(x)); } catch { /* starsza świeca niż ostatnia na wykresie */ }
    aktualizujNaglowek();
    if (!st.najechany) legenda(null);
  });
}
let analizaTimer = 0;
function planujAnalize() { clearTimeout(analizaTimer); analizaTimer = setTimeout(przelicz, 60); }
function przyjmij(w, zamknieta) {
  const ost = st.wiersze.length ? st.wiersze[st.wiersze.length - 1][0] : -Infinity;
  if (w[0] <= ost) return;
  if (st.biezaca && w[0] > st.biezaca[0]) { st.wiersze.push(st.biezaca); st.biezaca = null; planujAnalize(); }
  if (zamknieta) {
    st.wiersze.push(w); st.biezaca = null;
    if (st.wiersze.length > MAX_SWIEC) st.wiersze.splice(0, st.wiersze.length - MAX_SWIEC);
    planujAnalize();
  } else st.biezaca = w;
  rysujSwiece(w);
}
function rozlacz() {
  clearTimeout(st.wsTimer);
  if (st.ws) { const w = st.ws; st.ws = null; w.onclose = null; w.onmessage = null; try { w.close(); } catch { /* już zamknięty */ } }
}
function polacz() {
  rozlacz();
  const tf = st.tf, epoka = st.epoka, interwal = S.TF[tf].binance;
  let ws;
  try { ws = new WebSocket(WS[st.wsHost % WS.length] + 'btcusdt@kline_' + interwal); } catch { planujPonowne(epoka); return; }
  st.ws = ws;
  ws.onopen = () => { if (epoka !== st.epoka) { ws.close(); return; } st.wsProby = 0; };
  ws.onmessage = ev => {
    if (epoka !== st.epoka) return;
    let m;
    try { m = JSON.parse(ev.data); } catch { return; }
    const k = m && (m.k || (m.data && m.data.k));
    if (!k || k.i !== interwal) return;
    st.ostatniKomunikat = Date.now();
    if ($('#stan').dataset.s !== 'zywo') ustawStan('zywo');
    przyjmij([k.t, +k.o, +k.h, +k.l, +k.c, +k.v, +k.V], !!k.x);
  };
  ws.onclose = () => { if (st.ws === ws) { st.ws = null; planujPonowne(epoka); } };
  ws.onerror = () => { try { ws.close(); } catch { /* nic */ } };
}
function planujPonowne(epoka) {
  if (epoka !== st.epoka) return;
  st.wsProby++; st.wsHost++;
  if (Date.now() - st.ostatniKomunikat > 20000) ustawStan(st.zrodlo === 'zapas' ? 'zapas' : 'laczenie');
  clearTimeout(st.wsTimer);
  st.wsTimer = setTimeout(() => { if (epoka === st.epoka) polacz(); }, Math.min(30000, 1000 * 2 ** Math.min(5, st.wsProby - 1)));
}
async function odswiezRest() {                        // gdy WebSocket milczy: krótkie zapytania REST albo nowszy plik zapasowy
  const epoka = st.epoka, tf = st.tf;
  if (st.zrodlo === 'zapas') {
    if (Date.now() - st.ostatniZapas < 300000) return;
    st.ostatniZapas = Date.now();
    try {
      const d = await pobierzSwiece(tf);
      if (epoka !== st.epoka) return;
      if (d.zrodlo !== 'zapas') { zmienTf(tf); return; }
      const ost = st.wiersze.length ? st.wiersze[st.wiersze.length - 1][0] : -Infinity;
      const nowe = d.zamkniete.filter(w => w[0] > ost);
      if (nowe.length) { st.aktualizacjaZapasu = d.aktualizacja; for (const w of nowe) przyjmij(w, true); ustawStan('zapas'); }
    } catch { /* spróbujemy później */ }
    return;
  }
  for (let i = 0; i < REST.length; i++) {
    try {
      const rows = await pobierz(`${REST[i]}/api/v3/klines?symbol=BTCUSDT&interval=${S.TF[tf].binance}&limit=3`, 5000);
      if (epoka !== st.epoka) return;
      const teraz = Date.now();
      for (const r of rows) przyjmij(zKlines(r), r[6] < teraz);
      st.ostatniKomunikat = teraz - 15000;              // kolejne odpytanie za ok. 10 s, dopóki WebSocket milczy
      if ($('#stan').dataset.s !== 'zywo') ustawStan('zywo');
      return;
    } catch { /* następne źródło */ }
  }
}

// ---------- analiza ----------
async function przelicz() {
  const epoka = st.epoka, tf = st.tf;
  const lib = await biblioteka(tf);
  if (epoka !== st.epoka || st.wiersze.length < 80) return;
  const B = S.bary(st.wiersze);
  const model = st.model && st.model.tf ? st.model.tf[tf] || null : null;
  const a = S.analiza(B, tf, { lib, model });
  st.a = a;
  const R = a.ctx.R, V = a.ctx.V, rs = [], cv = [];
  for (let i = 0; i < B.n; i++) {
    const t = B.t[i] / 1000;
    if (Number.isFinite(R[i])) rs.push({ time: t, value: R[i] });
    cv.push({ time: t, value: V[i] });
  }
  rsiS.setData(rs); cvdS.setData(cv);
  rysuj();
  panel();
  if (!st.najechany) legenda(null);
}

// ---------- warstwy na wykresie ----------
const najblizsze = (lista, c, ile, srodek) => lista.slice().sort((x, y) => Math.abs(srodek(x) - c) - Math.abs(srodek(y) - c)).slice(0, ile);
function rysuj() {
  const a = st.a;
  if (!a || !warstwa) return;
  const { ctx, e, wyr, profil } = a, s = a.st, B = ctx.B, tfms = S.TF[st.tf].ms, on = id => st.warstwy.has(id);
  const c = B.c[e], tE = B.t[e];
  const strefy = [], odcinki = [], etykiety = [], napisy = [], markery = [], rsiO = [], cvdO = [];
  let stozek = null;

  if (on('fibo') && s.fibo) {
    const f = s.fibo, t1 = B.t[f.iStart];
    odcinki.push({ t1, t2: B.t[f.iKoniec], p1: f.kier === 1 ? f.L : f.H, p2: f.kier === 1 ? f.H : f.L, kolor: K.gp, alfa: 0.3, szer: 1, styl: 2 });
    strefy.push({ t1, t2: null, gora: f.ote[1], dol: f.ote[0], kolor: K.ote, alfa: 0.075 });
    strefy.push({ t1, t2: null, gora: f.gp[1], dol: f.gp[0], kolor: K.gp, alfa: 0.17, ramka: 'gd' });
    for (const p of f.poziomy) {
      if (p.r === 0.618 || p.r === 0.65) continue;
      const slodki = p.r === 0.705, kraniec = p.r === 0 || p.r === 1;
      odcinki.push({ t1, t2: null, p1: p.cena, kolor: slodki ? K.ote : kraniec ? K.tekst2 : K.tekst3, alfa: slodki ? 0.9 : kraniec ? 0.5 : 0.38, szer: 1, styl: slodki ? 0 : 2 });
      napisy.push({ t: t1, cena: p.cena, tekst: liczba(p.r), kolor: slodki ? K.ote : K.tekst3, wyrown: 'prawo' });
    }
    napisy.push({ t: t1, cena: (f.gp[0] + f.gp[1]) / 2, tekst: '0,618–0,65', kolor: K.gp, wyrown: 'prawo' });
    etykiety.push({ cena: (f.gp[0] + f.gp[1]) / 2, tekst: 'Golden pocket', kolor: K.gp, prio: 9 });
    etykiety.push({ cena: f.slodki, tekst: 'OTE 0,705', kolor: K.ote, prio: 7 });
  }
  const strefyZon = (lista, ile, kolB, kolN, nazwa, ramka, t1z) => {
    for (const kier of [1, -1]) {
      const wyb = najblizsze(lista.filter(z => z.kier === kier), c, ile, z => (z.gora + z.dol) / 2);
      wyb.forEach((z, i) => {
        const dotk = z.dotk >= 0 && z.dotk <= e, kolor = kier === 1 ? kolB : kolN;
        const daleko = Math.min(Math.abs(z.gora - c), Math.abs(z.dol - c)) > 2 * ctx.A[e] && !(c >= z.dol && c <= z.gora);
        strefy.push({ t1: B.t[t1z(z)], t2: null, gora: z.gora, dol: z.dol, kolor, alfa: (dotk ? 0.07 : 0.15) * (daleko ? 0.55 : 1), ramka });
        if (i === 0) etykiety.push({ cena: (z.gora + z.dol) / 2, tekst: `${nazwa} ${kier === 1 ? '↑' : '↓'}`, kolor, prio: nazwa === 'OB' ? 5 : 4 });
      });
    }
  };
  if (on('fvg')) strefyZon(s.fvg, 4, K.fvgB, K.fvgN, 'FVG', 'lewa', z => Math.max(0, z.i - 1));
  if (on('ob')) strefyZon(s.ob, 3, K.obB, K.obN, 'OB', 'gd', z => z.i);

  if (on('crt')) {
    const z = s.crt || (s.crtOstatni && s.crtOstatni.koniec >= e - 30 && s.crtOstatni.koniec >= 0 ? s.crtOstatni : null);
    if (z) {
      const aktywny = z === s.crt, t2 = aktywny ? null : B.t[Math.min(z.koniec, e)];
      strefy.push({ t1: z.tA, t2: z.tC, gora: z.zakresH, dol: z.zakresL, kolor: K.crt, alfa: 0.05 });
      for (const p of [z.zakresH, z.zakresL]) odcinki.push({ t1: z.tA, t2, p1: p, kolor: K.crt, alfa: 0.75, szer: 1, styl: 0 });
      odcinki.push({ t1: z.tC, t2, p1: z.stop, kolor: K.spadek, alfa: 0.55, szer: 1, styl: 1 });
      if (aktywny) {
        etykiety.push({ cena: z.cel, tekst: 'CRT cel', kolor: K.crt, prio: 8 });
        etykiety.push({ cena: z.stop, tekst: 'CRT stop', kolor: K.spadek, prio: 3 });
      }
      markery.push({ time: B.t[z.znany] / 1000, position: z.kier === 1 ? 'belowBar' : 'aboveBar', shape: z.kier === 1 ? 'arrowUp' : 'arrowDown', color: K.crt, text: 'CRT' });
    }
  }
  if (on('plyn')) {
    const p = s.plyn, tNext = tE + tfms;
    const dStart = (Math.floor(tNext / DZIEN) - 1) * DZIEN, wStart = S.koniecKubla(S.kubel(tNext, '1w') - 2, '1w');
    const linia = (v, t1, kolor, styl, tekst, prio) => {
      if (v == null || !Number.isFinite(v)) return;
      odcinki.push({ t1, t2: null, p1: v, kolor, alfa: 0.72, szer: 1, styl });
      etykiety.push({ cena: v, tekst, kolor, prio });
    };
    linia(p.pdh, dStart, K.pd, 2, 'PDH', 6); linia(p.pdl, dStart, K.pd, 2, 'PDL', 6);
    linia(p.pwh, wStart, K.pw, 2, 'PWH', 5); linia(p.pwl, wStart, K.pw, 2, 'PWL', 5);
    for (const q of p.eqh) linia(q.cena, B.t[q.p1], K.eq, 1, 'EQH', 4);
    for (const q of p.eql) linia(q.cena, B.t[q.p1], K.eq, 1, 'EQL', 4);
  }
  const prof = on('profil') && profil ? profil : null;
  if (prof) {
    const t1 = B.t[prof.od];
    odcinki.push({ t1, t2: null, p1: prof.poc, kolor: K.poc, alfa: 0.75, szer: 1, styl: 0 });
    for (const v of [prof.vah, prof.val]) odcinki.push({ t1, t2: null, p1: v, kolor: K.poc, alfa: 0.32, szer: 1, styl: 1 });
    etykiety.push({ cena: prof.poc, tekst: 'POC', kolor: K.poc, prio: 3 });
  }
  if (on('dyw')) {
    for (const [lista, cel, nazwa, src, styl] of [[ctx.dywRsi, rsiO, 'RSI', ctx.R, 0], [ctx.dywCvd, cvdO, 'CVD', ctx.V, 2]]) {
      for (const d of lista.filter(x => x.znany <= e && x.p1 >= e - 300).slice(-3)) {
        const kolor = d.kier === 1 ? K.dywB : K.dywN;
        const c1 = d.kier === 1 ? B.l[d.p1] : B.h[d.p1], c2 = d.kier === 1 ? B.l[d.p2] : B.h[d.p2];
        odcinki.push({ t1: B.t[d.p1], t2: B.t[d.p2], p1: c1, p2: c2, kolor, alfa: 0.9, szer: 1.5, styl });
        cel.push({ t1: B.t[d.p1], t2: B.t[d.p2], p1: src[d.p1], p2: src[d.p2], kolor, alfa: 0.95, szer: 1.5, styl: 0 });
        markery.push({ time: B.t[d.p2] / 1000, position: d.kier === 1 ? 'belowBar' : 'aboveBar', shape: 'circle', color: kolor, text: nazwa, size: 0.7 });
      }
    }
  }
  if (on('wyr') && wyr) {
    const tt = k => (tE + k * tfms) / 1000;
    duchy.setData(wyr.duchy.map((d, k) => ({ time: tt(k + 1), open: d.o, high: d.h, low: d.l, close: d.c })));
    sciezka.setData(wyr.sciezka.map((v, k) => ({ time: tt(k), value: v })));
    const punkty = wyr.stozek.map(z => ({ t: tE + z.k * tfms, hi80: z.hi80, lo80: z.lo80, hi50: z.hi50, lo50: z.lo50 }));
    stozek = { punkty, t0: tE, t1: tE + S.P.H * tfms, min: Math.min(...punkty.map(p => p.lo80)), max: Math.max(...punkty.map(p => p.hi80)) };
  } else { duchy.setData([]); sciezka.setData([]); }

  warstwa.ustaw({ strefy, odcinki, etykiety, napisy, stozek, profil: prof });
  warstwaRsi.ustaw({ odcinki: rsiO });
  warstwaCvd.ustaw({ odcinki: cvdO });
  if (znaczniki) {
    const uniq = new Map();
    for (const m of markery.sort((x, y) => x.time - y.time)) uniq.set(m.time + m.text + m.position, m);
    znaczniki.setMarkers([...uniq.values()]);
  }
}

// ---------- panel boczny ----------
const statTf = () => (st.stat && st.stat.tf ? st.stat.tf[st.tf] || null : null);
function element(klucz) {
  const s = statTf();
  if (!s || !s.elementy) return null;
  return s.elementy[klucz] || s.elementy['magnes_' + klucz] || null;
}
const OCENA = { pomaga: ['pomaga', 'działa'], 'bez przewagi': ['bez', 'bez przewagi'], szkodzi: ['szkodzi', 'szkodzi'] };
function ocenaHtml(el) {
  if (!el || !el.ocena) return '';
  const [kl, txt] = OCENA[el.ocena] || OCENA['bez przewagi'];
  return `<span class="ocena ${kl}" title="Ocena na latach 2017–2024">${txt}</span>`;
}
function statTekst(el) {
  if (!el || !el.razem) return '';
  const r = el.razem;
  if (el.typ === 'magnes') return `dotknięty w 16 świecach: ${pct(r.trafnosc)} vs ${pct(r.baza)} oczekiwane, n=${r.n}`;
  if (el.typ === 'transakcja') {
    const R = r.sredniR_mexc != null ? r.sredniR_mexc : r.sredniR;
    return `cel przed stopem ${pct(r.trafnosc)}, średnio ${R >= 0 ? '+' : '−'}${Math.abs(R).toFixed(2).replace('.', ',')} R po kosztach, n=${r.n}`;
  }
  return `odbicie ${pct(r.trafnosc)} vs ${pct(r.baza)} losowo, n=${r.n}`;
}
const NAZWY_CECH = {
  analogi: 'Podobne układy z historii', dyw_rsi: 'Dywergencja RSI', dyw_cvd: 'Dywergencja CVD', fibo_ote: 'Cena w strefie OTE',
  fibo_gp: 'Cena w golden pocket', fvg: 'Cena w FVG', ob: 'Cena w order blocku', crt: 'Aktywny układ CRT', rsi: 'Poziom RSI',
  ped: 'Pęd ostatnich 16 świec', plynnosc: 'Najbliższa płynność', wolumen: 'Wolumen ostatniej świecy',
};
function rozlTf() { return st.rozl && st.rozl.tf ? st.rozl.tf[st.tf] || null : null; }
function panelWerdykt() {
  const el = $('#werdykt'), a = st.a, s = statTf(), model = st.model && st.model.tf ? st.model.tf[st.tf] : null;
  if (!a) { el.innerHTML = '<p class="notka">Liczę…</p>'; return; }
  if (a.p == null || !model) { el.innerHTML = '<p class="notka">Model, który łączy wszystkie elementy w jedną liczbę, jeszcze się nie wczytał.</p>'; return; }
  const p = a.p, czynniki = [];
  const nazwy = model.cechy || (st.model && st.model.cechy) || S.CECHY;
  nazwy.forEach((n, i) => { const w = model.w[i] * a.cechy[i]; if (Math.abs(w) >= 0.05) czynniki.push({ n, w }); });
  czynniki.sort((x, y) => Math.abs(y.w) - Math.abs(x.w));
  const w = s && s.werdykt, r = rozlTf();
  const zywo = r && r.n_p ? ` Na żywo: <b>${r.trafny_p} z ${r.n_p}</b> trafionych.` : ' Rozliczanie na żywo właśnie ruszyło: pierwsze wyniki po 16 świecach.';
  el.innerHTML = `<div class="w-glowny"><div class="w-liczba">${Math.round(p * 100)}<small>%</small></div>` +
    `<div class="w-opis">szansy na wzrost w ciągu ${HORYZONT[st.tf]} (16 świec)</div></div>` +
    `<div class="w-pasek" role="img" aria-label="Szansa wzrostu ${Math.round(p * 100)} procent"><span style="width:${(p * 100).toFixed(1)}%"></span></div>` +
    `<div class="w-skala"><span>spadek</span><span>wzrost</span></div>` +
    (czynniki.length ? `<ul class="czynniki">${czynniki.slice(0, 4).map(c => `<li><span>${esc(NAZWY_CECH[c.n] || c.n)}</span><span class="kier ${c.w > 0 ? 'gora' : 'dol'}">${c.w > 0 ? 'w górę' : 'w dół'}</span></li>`).join('')}</ul>` : '') +
    `<p class="notka">${w ? `Trafność na latach 2021–2024: <b>${pct(w.trafnosc, 1)}</b>, rzut monetą daje 50%.` : ''}${zywo}</p>` +
    (w && w.bezpiecznik ? `<p class="notka">${esc(w.bezpiecznik)}</p>` :
      w && w.auc != null && w.auc < 0.52 ? '<p class="notka">Na tym interwale werdykt prawie się nie zmienia: model nie znalazł w danych nic lepszego niż zwykła częstość wzrostów.</p>' : '');
}
function panelWyrocznia() {
  const el = $('#wyrocznia'), a = st.a, s = statTf();
  if (!a) return;
  const w = a.wyr, sw = s && s.wyrocznia, r = rozlTf();
  const trafnosc = sw ? `<p class="notka">Kierunek trafiony w <b>${pct(sw.kierunek, 1)}</b> ± ${pct(sw.kierunek_ci, 1)} prognoz z lat 2021–2024 (n=${sw.kierunek_n}), rzut monetą daje 50%. Zakres 80% obejmował wynik w <b>${pct(sw.stozek80)}</b> przypadków.${r && r.n ? ` Na żywo: kierunek ${r.trafny_wyr} z ${r.n}, w zakresie 80%: ${r.w80} z ${r.n}.` : ''}</p>` : '';
  if (!w) { el.innerHTML = `<p class="notka">Biblioteka podobnych układów dla tego interwału jeszcze się nie wczytała.</p>${trafnosc}`; return; }
  const koniec = w.sciezka[w.sciezka.length - 1], z16 = w.stozek[w.stozek.length - 1];
  el.innerHTML = `<dl class="wiersze">` +
    `<dt>Ścieżka za 16 świec</dt><dd>${cena0(koniec)} <span class="${koniec >= w.c0 ? 'plus' : 'minus'}">${zmianaPct(koniec / w.c0 - 1, 1)}</span></dd>` +
    `<dt>Zakres 50%</dt><dd>${cena0(z16.lo50)} – ${cena0(z16.hi50)}</dd>` +
    `<dt>Zakres 80%</dt><dd>${cena0(z16.lo80)} – ${cena0(z16.hi80)}</dd>` +
    `<dt>Podobne układy w górę</dt><dd>${pct(w.udzialWzrostow)} z ${w.n}</dd>` +
    `<dt>Najbardziej typowy odpowiednik</dt><dd>${(st.tf === '1d' ? fData : fPelna).format(new Date(w.odpowiednik.t))}</dd>` +
    `</dl>${trafnosc}`;
}
function panelPoziomy() {
  const el = $('#poziomy'), a = st.a;
  if (!a) return;
  const s = a.st, B = a.ctx.B, c = B.c[a.e], lista = [];
  const dodaj = (nazwa, kolor, lo, hi, klucz) => { if (lo != null && Number.isFinite(lo)) lista.push({ nazwa, kolor, lo: Math.min(lo, hi), hi: Math.max(lo, hi), klucz }); };
  if (s.fibo) {
    dodaj('Golden pocket', K.gp, s.fibo.gp[0], s.fibo.gp[1], 'gp');
    dodaj('Strefa OTE 0,62–0,79', K.ote, s.fibo.ote[0], s.fibo.ote[1], 'ote');
  }
  for (const [lst, kB, kN, nB, nN, sB, sN] of [[s.fvg, K.fvgB, K.fvgN, 'FVG wzrostowe', 'FVG spadkowe', 'fvg_byk', 'fvg_niedzwiedz'], [s.ob, K.obB, K.obN, 'OB wzrostowy', 'OB spadkowy', 'ob_byk', 'ob_niedzwiedz']]) {
    for (const kier of [1, -1]) {
      const z = najblizsze(lst.filter(q => q.kier === kier), c, 1, q => (q.gora + q.dol) / 2)[0];
      if (z) dodaj(kier === 1 ? nB : nN, kier === 1 ? kB : kN, z.dol, z.gora, kier === 1 ? sB : sN);
    }
  }
  const p = s.plyn;
  dodaj('Szczyt wczoraj (PDH)', K.pd, p.pdh, p.pdh, 'pdh'); dodaj('Dołek wczoraj (PDL)', K.pd, p.pdl, p.pdl, 'pdl');
  dodaj('Szczyt tygodnia (PWH)', K.pw, p.pwh, p.pwh, 'pwh'); dodaj('Dołek tygodnia (PWL)', K.pw, p.pwl, p.pwl, 'pwl');
  for (const q of p.eqh) dodaj('Równe szczyty (EQH)', K.eq, q.cena, q.cena, 'eqh');
  for (const q of p.eql) dodaj('Równe dołki (EQL)', K.eq, q.cena, q.cena, 'eql');
  if (s.crt) dodaj(`Cel CRT ${s.crt.kier === 1 ? 'wzrostowego' : 'spadkowego'}`, K.crt, s.crt.cel, s.crt.cel, s.crt.kier === 1 ? 'crt_byk' : 'crt_niedzwiedz');
  if (a.profil) dodaj('POC: największy wolumen', K.poc, a.profil.poc, a.profil.poc, null);
  const odl = q => (c >= q.lo && c <= q.hi ? 0 : Math.min(Math.abs(c - q.lo), Math.abs(c - q.hi)));
  lista.sort((x, y) => odl(x) - odl(y));
  if (!lista.length) { el.innerHTML = '<p class="notka">Brak aktywnych poziomów w pobliżu ceny.</p>'; return; }
  el.innerHTML = '<ul class="poziomy">' + lista.slice(0, 9).map(q => {
    const d = odl(q), w = d === 0 && q.hi > q.lo, st1 = q.klucz ? element(q.klucz) : null;
    const kier = q.lo > c ? 1 : -1;
    const cenaTxt = q.hi > q.lo ? `${cena0(q.lo)}–${cena0(q.hi)}` : cena0(q.lo);
    let por = '';
    if (q.klucz === 'gp') {
      const inne = [['fib_0382', '0,382'], ['fib_05', '0,5'], ['fib_0786', '0,786']].map(([k, n]) => { const e2 = element(k); return e2 && e2.razem ? `${n}: ${pct(e2.razem.trafnosc)}` : null; }).filter(Boolean);
      if (inne.length) por = `<p class="porownanie">Inne poziomy Fibonacciego, odbicie: ${inne.join(', ')}</p>`;
    }
    return `<li class="poz" style="--k:${q.kolor}"><span class="sw" aria-hidden="true"></span><span class="poz-n">${esc(q.nazwa)}</span>` +
      `<span class="poz-c">${cenaTxt}</span><span class="poz-d${w ? ' w' : ''}">${w ? 'w strefie' : zmianaPct(kier * d / c, 2)}</span>` +
      (st1 ? `<span class="poz-s">${statTekst(st1)}</span>${ocenaHtml(st1)}` : '') + `</li>` + por;
  }).join('') + '</ul>';
}
function panelDyw() {
  const el = $('#dywergencje'), a = st.a;
  if (!a) return;
  const e = a.e, wiersze = [];
  for (const [lista, nazwa, kl] of [[a.ctx.dywRsi, 'RSI', 'rsi'], [a.ctx.dywCvd, 'CVD', 'cvd']]) {
    const d = lista.filter(x => x.znany <= e).slice(-1)[0];
    if (!d || e - d.znany > 150) continue;
    const wiek = e - d.znany, kolor = d.kier === 1 ? K.dywB : K.dywN;
    const el2 = element(`dyw_${kl}_${d.kier === 1 ? 'byk' : 'niedzwiedz'}`);
    wiersze.push(`<li style="--k:${kolor}"><span class="sw" aria-hidden="true"></span><span class="opis"><b>${d.kier === 1 ? 'Wzrostowa' : 'Spadkowa'} dywergencja ${nazwa}</b>` +
      `${wiek <= S.P.dywSwieze ? '<span class="swieza">świeża</span>' : ''}<span class="s">potwierdzona ${wiek === 0 ? 'na ostatniej świecy' : `${wiek} ${swiecOdmiana(wiek)} temu`}${el2 ? ` · ${statTekst(el2)}` : ''}</span></span></li>`);
  }
  el.innerHTML = wiersze.length ? `<ul class="dyw">${wiersze.join('')}</ul>` : '<p class="notka">Brak dywergencji RSI ani CVD w ostatnich 150 świecach.</p>';
}
function panel() {
  try { panelWerdykt(); panelWyrocznia(); panelPoziomy(); panelDyw(); } catch (err) { console.warn('panel', err); }
}

// ---------- interwał i warstwy ----------
function przyciskiTf() { document.querySelectorAll('.tfy button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tf === st.tf))); }
async function zmienTf(tf) {
  st.tf = tf; pamiec.set('tf', tf); st.epoka++; rozlacz(); przyciskiTf();
  const epoka = st.epoka;
  st.a = null;
  ustawStan('laczenie');
  let d;
  try { d = await pobierzSwiece(tf); } catch { if (epoka === st.epoka) ustawStan('blad'); return; }
  if (epoka !== st.epoka) return;
  st.wiersze = d.zamkniete.slice(-MAX_SWIEC); st.biezaca = d.biezaca; st.zrodlo = d.zrodlo; st.aktualizacjaZapasu = d.aktualizacja || null;
  const wsz = st.biezaca ? [...st.wiersze, st.biezaca] : st.wiersze;
  duchy.setData([]); sciezka.setData([]);
  chart.applyOptions({ timeScale: { timeVisible: tf !== '1d' } });
  swiece.setData(wsz.map(doLC)); wol.setData(wsz.map(wolLC));
  aktualizujNaglowek();
  await przelicz();
  if (epoka !== st.epoka) return;
  const n = wsz.length;
  chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - (innerWidth < 700 ? 70 : 150)), to: n + 18 });
  st.ostatniKomunikat = Date.now();
  ustawStan(d.zrodlo === 'zapas' ? 'zapas' : 'laczenie');
  polacz();
}
function chipy() {
  const nav = $('#warstwy');
  nav.innerHTML = WARSTWY.map(w => `<button type="button" class="chip" data-w="${w.id}" aria-pressed="${st.warstwy.has(w.id)}" style="--k:${w.kolor}"><span class="sw" aria-hidden="true"></span>${esc(w.nazwa)}</button>`).join('');
  nav.addEventListener('click', ev => {
    const b = ev.target.closest('button[data-w]');
    if (!b) return;
    const id = b.dataset.w;
    if (st.warstwy.has(id)) st.warstwy.delete(id); else st.warstwy.add(id);
    b.setAttribute('aria-pressed', String(st.warstwy.has(id)));
    pamiec.set('warstwy', [...st.warstwy]);
    rysuj();
  });
}

// ---------- start ----------
async function start() {
  if (!window.LightweightCharts) await new Promise(r => addEventListener('load', r, { once: true }));
  await Promise.race([document.fonts ? document.fonts.ready : Promise.resolve(), new Promise(r => setTimeout(r, 1500))]);
  utworzWykres();
  chipy();
  przyciskiTf();
  document.querySelector('.tfy').addEventListener('click', ev => {
    const b = ev.target.closest('button[data-tf]');
    if (b && b.dataset.tf !== st.tf) zmienTf(b.dataset.tf);
  });
  [st.stat, st.model, st.rozl] = await Promise.all([pobierzJson('statystyki.json'), pobierzJson('model.json'), pobierzJson('rozliczenie.json')]);
  await zmienTf(st.tf);
  setInterval(() => { if (Date.now() - st.ostatniKomunikat > 25000) odswiezRest(); }, 10000);
  setInterval(async () => { const r = await pobierzJson('rozliczenie.json'); if (r) { st.rozl = r; panel(); } }, 600000);
}
start();
