// Statystyki Mapy BTC (lata 2017–2024): skuteczność elementów, trafność wyroczni, model werdyktu, biblioteka wzorców dla strony.
// Użycie: node mapa/statystyki.mjs <katalog z 15m.f64, 1h.f64, 4h.f64, 1d.f64 (+ opcjonalnie perp_<tf>.f64: kontrakty wieczyste Binance)>
// Wszystko liczy wspólny silnik docs/mapa/silnik.js — ten sam, którego używa strona. Danych od 2025 nie używamy.
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import * as S from '../docs/mapa/silnik.js';

const KAT = process.argv[2] || 'hist';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUT = process.env.MAPA_OUT || path.join(ROOT, 'docs/data/mapa');
const T_VALID = Date.UTC(2021, 0, 1), T_KONIEC = Date.UTC(2025, 0, 1);
const TFS = (process.argv[3] || '1d,4h,1h,15m').split(',');           // opcjonalnie: tylko wybrane interwały (do prób)
const WZNOW = process.env.MAPA_WZNOW || '';                           // katalog wyników pośrednich (wznowienie po przerwaniu)
const KROK_BIB = { '15m': 10, '1h': 3, '4h': 1, '1d': 1 };   // gęstość biblioteki wzorców (strona)
const KROK_WAL = { '15m': 16, '1h': 4, '4h': 1, '1d': 1 };   // co która świeca VALID jest pytaniem do wyroczni
const KROK_MOD = { '15m': 8, '1h': 2, '4h': 1, '1d': 1 };    // co która świeca idzie do modelu werdyktu
const KROK_MAG = 16;                                          // magnes: okna 16 świec bez nakładania
const ROZGRZEWKA = 200;                                       // pierwsze świece (wskaźniki się stabilizują)
const { L, H } = S.P;
const BARIERA_MAX = 48;
const KOSZT = 2 * 0.0004 + 2 * 0.00005;                       // MEXC: 0,04% od zlecenia rynkowego + poślizg, wejście i wyjście

const r4 = x => (x == null || !Number.isFinite(x)) ? null : Math.round(x * 1e4) / 1e4;
const okres = t => (t < T_VALID ? 'train' : 'valid');
const iso = t => new Date(t).toISOString().slice(0, 16) + 'Z';
const czas0 = Date.now();
const log = (...a) => console.log(`[${((Date.now() - czas0) / 1000).toFixed(0)} s]`, ...a);

function czytajF64(plik) {
  const buf = fs.readFileSync(plik);
  return S.zPlaskich(new Float64Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength)));
}
function wczytaj(tf) {
  let B = czytajF64(path.join(KAT, `${tf}.f64`)), n = B.n;
  while (n > 0 && B.t[n - 1] >= T_KONIEC) n--;
  if (n < B.n) B = S.wytnij(B, 0, n);
  const plikP = path.join(KAT, `perp_${tf}.f64`);
  B.kontrakty = null;
  if (fs.existsSync(plikP)) {                                    // kontrakty wieczyste Binance (od 2019-09), wyrównane po czasie
    S.dolaczKontraktyB(B, czytajF64(plikP));
    let ile = 0, od = null, doo = null;
    for (let i = 0; i < B.n; i++) if (Number.isFinite(B.pv[i])) { ile++; if (od == null) od = B.t[i]; doo = B.t[i]; }
    B.kontrakty = ile ? { swiec: ile, od: iso(od), do: iso(doo) } : null;
  }
  return B;
}
function pierwszyOd(B, t) { let i = 0; while (i < B.n && B.t[i] < t) i++; return i; }

// ---------- test bariery: która strona (±1 ATR od zamknięcia) pęknie pierwsza ----------
function bariery(B, A) {
  const out = new Int8Array(B.n);
  for (let j = 0; j < B.n; j++) {
    const a = A[j];
    if (!(a > 0)) continue;
    const up = B.c[j] + a, dn = B.c[j] - a;
    for (let m = j + 1; m <= Math.min(B.n - 1, j + BARIERA_MAX); m++) {
      if (B.c[m] >= up) { out[j] = 1; break; }
      if (B.c[m] <= dn) { out[j] = -1; break; }
    }
  }
  return out;
}
function bazaBariery(B, bar) {                       // bezwarunkowe P(wzrost pierwszy) i P(spadek pierwszy) w okresie
  const z = { train: [0, 0], valid: [0, 0] };
  for (let j = ROZGRZEWKA; j < B.n; j++) {
    if (!bar[j]) continue;
    const p = okres(B.t[j]);
    z[p][0]++; if (bar[j] === 1) z[p][1]++;
  }
  const w = {};
  for (const p of ['train', 'valid']) { const up = z[p][1] / z[p][0]; w[p] = { '1': up, '-1': 1 - up, n: z[p][0] }; }
  return w;
}

// ---------- liczniki zdarzeń ----------
const licznik = () => ({ train: { n: 0, s: 0, b: 0, v: 0 }, valid: { n: 0, s: 0, b: 0, v: 0 } });
function dodaj(lic, per, sukces, p) { const x = lic[per]; x.n++; x.s += sukces; x.b += p; x.v += p * (1 - p); }
function podsumuj(nazwa, typ, lic) {
  const T = lic.train, V = lic.valid, n = T.n + V.n;
  const blok = x => ({ n: x.n, trafnosc: x.n ? r4(x.s / x.n) : null, baza: x.n ? r4(x.b / x.n) : null });
  const z = n && T.v + V.v > 0 ? (T.s + V.s - T.b - V.b) / Math.sqrt(T.v + V.v) : 0;
  const dT = T.n ? T.s / T.n - T.b / T.n : 0, dV = V.n ? V.s / V.n - V.b / V.n : 0;
  const ocena = z >= 2 && dT > 0 && dV > 0 ? 'pomaga' : z <= -2 && dT < 0 && dV < 0 ? 'szkodzi' : 'bez przewagi';
  return { nazwa, typ, train: blok(T), valid: blok(V), razem: { n, trafnosc: n ? r4((T.s + V.s) / n) : null, baza: n ? r4((T.b + V.b) / n) : null, z: r4(z) }, ocena };
}

// ---------- elementy ----------
const STREFY = {
  gp: ['Golden pocket 0,618–0,65', [0.618, 0.65]],
  ote: ['OTE: wejście na 0,705 (strefa 0,62–0,79)', [0.705, 0.79]],
  fib_0382: ['Fibo 0,382 (porównanie)', [0.382, 0.412]],
  fib_05: ['Fibo 0,5 (porównanie)', [0.5, 0.53]],
  fib_0786: ['Fibo 0,786 (porównanie)', [0.786, 0.816]],
};
function elementy(B, ctx, bar, baza) {
  const A = ctx.A, wynik = {};
  const odbicie = (lic, j, kier) => {
    if (j < ROZGRZEWKA || j >= B.n || !bar[j]) return;
    const per = okres(B.t[j]);
    dodaj(lic, per, bar[j] === kier ? 1 : 0, baza[per][String(kier)]);
  };
  // Fibonacci: pierwsze dotknięcie strefy po zakończeniu nogi
  const licF = Object.fromEntries(Object.keys(STREFY).map(k => [k, licznik()]));
  const widziane = new Set();
  for (let j = ROZGRZEWKA; j < B.n; j++) {
    const n = S.fibo(B, j - 1, A);
    if (!n) continue;
    for (const [klucz, [, [r1]]] of Object.entries(STREFY)) {
      let traf;
      if (n.kier === 1) { const kraw = n.H - r1 * n.R; traf = B.l[j] <= kraw && ctx.minL(n.iKoniec + 1, j - 1) > kraw; }
      else { const kraw = n.L + r1 * n.R; traf = B.h[j] >= kraw && ctx.maxH(n.iKoniec + 1, j - 1) < kraw; }
      if (!traf) continue;
      const id = `${klucz}|${n.iStart}|${n.iKoniec}`;
      if (widziane.has(id)) continue;
      widziane.add(id);
      odbicie(licF[klucz], j, n.kier);
    }
  }
  for (const [k, [nazwa]] of Object.entries(STREFY)) wynik[k] = podsumuj(nazwa, 'odbicie', licF[k]);
  // FVG, OB: pierwsze dotknięcie strefy
  for (const [lista, pref, nazwy] of [[ctx.fvg, 'fvg', ['FVG wzrostowe', 'FVG spadkowe']], [ctx.ob, 'ob', ['Order block wzrostowy', 'Order block spadkowy']]]) {
    const lb = licznik(), ln = licznik();
    for (const z of lista) if (z.dotk >= 0) odbicie(z.kier === 1 ? lb : ln, z.dotk, z.kier);
    wynik[`${pref}_byk`] = podsumuj(nazwy[0], 'odbicie', lb);
    wynik[`${pref}_niedzwiedz`] = podsumuj(nazwy[1], 'odbicie', ln);
  }
  // dywergencje
  for (const [lista, pref, nazwy] of [[ctx.dywRsi, 'dyw_rsi', ['Dywergencja RSI wzrostowa', 'Dywergencja RSI spadkowa']], [ctx.dywCvd, 'dyw_cvd', ['Dywergencja CVD wzrostowa', 'Dywergencja CVD spadkowa']]]) {
    const lb = licznik(), ln = licznik();
    for (const z of lista) odbicie(z.kier === 1 ? lb : ln, z.znany, z.kier);
    wynik[`${pref}_byk`] = podsumuj(nazwy[0], 'odbicie', lb);
    wynik[`${pref}_niedzwiedz`] = podsumuj(nazwy[1], 'odbicie', ln);
  }
  // CRT jako transakcja (R po kosztach MEXC)
  const tr = { '1': { train: [], valid: [] }, '-1': { train: [], valid: [] } }, traf = { '1': { train: 0, valid: 0 }, '-1': { train: 0, valid: 0 } };
  for (const z of ctx.crt) {
    if (z.znany < ROZGRZEWKA) continue;
    const ryz = Math.abs(z.wejscie - z.stop);
    let R;
    if (z.koniec >= 0) R = z.wynik === 1 ? Math.abs(z.cel - z.wejscie) / ryz : -1;
    else if (z.wygasa < B.n) R = z.kier * (B.c[z.wygasa] - z.wejscie) / ryz;
    else continue;
    const per = okres(B.t[z.znany]), k = String(z.kier);
    tr[k][per].push([R, R - KOSZT * z.wejscie / ryz]);
    if (z.koniec >= 0 && z.wynik === 1) traf[k][per]++;
  }
  const statR = (a, hit) => {
    const n = a.length;
    if (!n) return { n: 0, trafnosc: null, sredniR: null, sredniR_mexc: null, t: null, baza: 0 };
    let s = 0, sm = 0, q = 0;
    for (const [r, rm] of a) { s += r; sm += rm; q += rm * rm; }
    const m = sm / n, sd = Math.sqrt(Math.max(q / n - m * m, 0) * n / Math.max(n - 1, 1));
    return { n, trafnosc: r4(hit / n), sredniR: r4(s / n), sredniR_mexc: r4(m), t: sd > 0 ? r4(m / (sd / Math.sqrt(n))) : null, baza: 0 };
  };
  for (const [k, nazwa, klucz] of [['1', 'CRT wzrostowe (wybicie dołka i powrót)', 'crt_byk'], ['-1', 'CRT spadkowe (wybicie szczytu i powrót)', 'crt_niedzwiedz']]) {
    const T = statR(tr[k].train, traf[k].train), V = statR(tr[k].valid, traf[k].valid);
    const R = statR([...tr[k].train, ...tr[k].valid], traf[k].train + traf[k].valid);
    const ocena = R.t != null && R.t >= 2 && T.sredniR_mexc > 0 && V.sredniR_mexc > 0 ? 'pomaga'
      : R.t != null && R.t <= -2 && T.sredniR_mexc < 0 && V.sredniR_mexc < 0 ? 'szkodzi' : 'bez przewagi';
    wynik[klucz] = { nazwa, typ: 'transakcja', train: T, valid: V, razem: { ...R, z: R.t }, sredniR_mexc: R.sredniR_mexc, ocena };
  }
  // płynność: czy poziom przyciąga cenę mocniej niż losowy poziom w tej samej odległości
  const zasieg = { up: { train: [], valid: [] }, dn: { train: [], valid: [] } };
  for (let e = ROZGRZEWKA; e + H < B.n; e++) {
    const a = A[e];
    if (!(a > 0)) continue;
    const p = okres(B.t[e]);
    zasieg.up[p].push((ctx.maxH(e + 1, e + H) - B.c[e]) / a);
    zasieg.dn[p].push((B.c[e] - ctx.minL(e + 1, e + H)) / a);
  }
  for (const s of ['up', 'dn']) for (const p of ['train', 'valid']) zasieg[s][p] = Float64Array.from(zasieg[s][p]).sort();
  const przezyje = (arr, d) => { let lo = 0, hi = arr.length; while (lo < hi) { const m = (lo + hi) >> 1; if (arr[m] < d) lo = m + 1; else hi = m; } return (arr.length - lo) / arr.length; };
  const MAG = { pdh: 'Szczyt poprzedniego dnia', pwh: 'Szczyt poprzedniego tygodnia', eqh: 'Równe szczyty', pdl: 'Dołek poprzedniego dnia', pwl: 'Dołek poprzedniego tygodnia', eql: 'Równe dołki' };
  const licM = Object.fromEntries(Object.keys(MAG).map(k => [k, licznik()]));
  for (let e = ROZGRZEWKA; e + H < B.n; e += KROK_MAG) {
    const a = A[e];
    if (!(a > 0)) continue;
    const pl = S.plynnosc(ctx, e), p = okres(B.t[e]), c = B.c[e];
    const maxH = ctx.maxH(e + 1, e + H), minL = ctx.minL(e + 1, e + H);
    const zdarz = (klucz, poziom, gora) => {
      if (poziom == null) return;
      const d = gora ? (poziom - c) / a : (c - poziom) / a;
      if (!(d > 0 && d <= 3)) return;
      const dotk = gora ? maxH >= poziom : minL <= poziom;
      dodaj(licM[klucz], p, dotk ? 1 : 0, przezyje(zasieg[gora ? 'up' : 'dn'][p], d));
    };
    zdarz('pdh', pl.pdh, true); zdarz('pwh', pl.pwh, true); for (const q of pl.eqh) zdarz('eqh', q.cena, true);
    zdarz('pdl', pl.pdl, false); zdarz('pwl', pl.pwl, false); for (const q of pl.eql) zdarz('eql', q.cena, false);
  }
  for (const [k, nazwa] of Object.entries(MAG)) wynik[k] = podsumuj(`${nazwa} (przyciąganie w ${H} świec)`, 'magnes', licM[k]);

  // fale Elliotta i korekta ABC (zdarzenia w chwili potwierdzenia punktu zygzaka — tak jak widzi je strona)
  const zz = ctx.zz, licPo5 = licznik(), licPoC = licznik(), licC5 = licznik(), licCC = licznik(), licC5z = licznik(), licCCz = licznik();
  // druga, surowsza baza dla celów fal: zasięg ruchu tuż po KAŻDYM potwierdzonym zwrocie zygzaka w tym samym kierunku
  // (odsiewa zwykłą kontynuację ruchu po zwrocie, która nie ma nic wspólnego z falami)
  const zasZw = { up: { train: [], valid: [] }, dn: { train: [], valid: [] } };
  for (const p of zz) {
    const e = p.znany;
    if (e < ROZGRZEWKA || e + H >= B.n || !(A[e] > 0)) continue;
    const per = okres(B.t[e]);
    if (p.typ === -1) zasZw.up[per].push((ctx.maxH(e + 1, e + H) - B.c[e]) / A[e]);
    else zasZw.dn[per].push((B.c[e] - ctx.minL(e + 1, e + H)) / A[e]);
  }
  for (const k of ['up', 'dn']) for (const per of ['train', 'valid']) zasZw[k][per] = Float64Array.from(zasZw[k][per]).sort();
  const magnesCel = (lic, licZ, e, zakres, kier) => {     // czy cena dojdzie do bliższej krawędzi celu w H świec
    if (e < ROZGRZEWKA || e + H >= B.n) return;
    const a = A[e];
    if (!(a > 0)) return;
    const c = B.c[e], kraw = kier === 1 ? zakres[0] : zakres[1];
    const d = kier === 1 ? (kraw - c) / a : (c - kraw) / a;
    if (!(d > 0 && d <= 3)) return;
    const p = okres(B.t[e]), k = kier === 1 ? 'up' : 'dn';
    const dotk = kier === 1 ? ctx.maxH(e + 1, e + H) >= kraw : ctx.minL(e + 1, e + H) <= kraw;
    dodaj(lic, p, dotk ? 1 : 0, przezyje(zasieg[k][p], d));
    if (zasZw[k][p].length) dodaj(licZ, p, dotk ? 1 : 0, przezyje(zasZw[k][p], d));
  };
  const zObiema = (nazwa, lic, licZ) => {                 // „pomaga” tylko, gdy przewaga jest wobec obu baz
    const w = podsumuj(nazwa, 'magnes', lic), wz = podsumuj(nazwa, 'magnes', licZ);
    w.baza_po_zwrocie = { train: wz.train, valid: wz.valid, razem: wz.razem, ocena: wz.ocena };
    if (w.ocena === 'pomaga' && wz.ocena !== 'pomaga') w.ocena = 'bez przewagi';
    return w;
  };
  for (let m = 2; m < zz.length; m++) {
    const e = zz[m].znany;
    if (m >= 5) { const q = zz.slice(m - 5, m + 1), k = S.regulyImpulsu(q, true); if (k) odbicie(licPo5, e, -k); }
    if (m >= 3) { const q = zz.slice(m - 3, m + 1), d = S.regulyKorekty(q, true); if (d) odbicie(licPoC, e, -d); }
    if (m >= 4) { const q = zz.slice(m - 4, m + 1), k = S.regulyImpulsu(q, false); if (k) magnesCel(licC5, licC5z, e, S.celPiatej(q), k); }
    { const q = zz.slice(m - 2, m + 1), d = S.regulyKorekty(q, false); if (d) magnesCel(licCC, licCCz, e, S.celC(q), d); }
  }
  wynik.elliott_po5 = podsumuj('Po pełnym impulsie 1–5: ruch w drugą stronę', 'odbicie', licPo5);
  wynik.elliott_cel5 = zObiema(`Cel fali 5 (przyciąganie w ${H} świec)`, licC5, licC5z);
  wynik.abc_celC = zObiema(`Cel fali C (przyciąganie w ${H} świec)`, licCC, licCCz);
  wynik.abc_po_C = podsumuj('Po korekcie ABC: powrót trendu', 'odbicie', licPoC);

  // przepływ: spot kupuje mocniej niż kontrakty (i odwrotnie); progi 90./10. percentyl z TRAIN, zdarzenie = wejście w skrajną strefę
  const roz = new Float64Array(B.n).fill(NaN);
  for (let e = ROZGRZEWKA; e < B.n; e++) { const r = S.przeplyw(B, e).roznica; if (r != null) roz[e] = r; }
  const tren = Array.from(roz).filter((r, e) => Number.isFinite(r) && B.t[e] < T_VALID && B.t[e + H] < T_VALID).sort((a, b) => a - b);
  const licSp = licznik(), licPp = licznik();
  let progi = null;
  if (tren.length >= 200) {                              // kontrakty od 2020-01, więc TRAIN to tylko rok 2020 (na 1D ok. 350 świec)
    const kw = q => tren[Math.min(tren.length - 1, Math.floor(q * tren.length))];
    progi = { spot_vs_perp: { q90: r4(kw(0.9)), q10: r4(kw(0.1)), n_train: tren.length } };
    const g = kw(0.9), d = kw(0.1);
    for (let e = ROZGRZEWKA + 1; e < B.n; e++) {
      const r = roz[e], r0 = roz[e - 1];
      if (!Number.isFinite(r)) continue;
      if (r >= g && !(r0 >= g)) odbicie(licSp, e, 1);
      if (r <= d && !(r0 <= d)) odbicie(licPp, e, -1);
    }
  }
  wynik.spot_przewaga = podsumuj('Spot kupuje mocniej niż kontrakty', 'odbicie', licSp);
  wynik.perp_przewaga = podsumuj('Kontrakty kupują mocniej niż spot', 'odbicie', licPp);
  if (!progi) { wynik.spot_przewaga.uwaga = wynik.perp_przewaga.uwaga = 'Brak historii kontraktów w danych.'; }
  wynik._progi = progi;
  return wynik;
}

// ---------- wyrocznia: walidacja na VALID z biblioteką z TRAIN ----------
function bibliotekaZ(B, krok, warunek) {
  const konce = [];
  for (let e = L; e + H < B.n; e += krok) if (warunek(e)) konce.push(e);
  const kod = S.kodujBiblioteke(B, konce);
  return { kod, lib: S.biblioteka(kod.buf, kod.n) };
}
function korelacja(x, y) {
  const n = x.length;
  let mx = 0, my = 0;
  for (let i = 0; i < n; i++) { mx += x[i]; my += y[i]; }
  mx /= n; my /= n;
  let sxy = 0, sxx = 0, syy = 0;
  for (let i = 0; i < n; i++) { const a = x[i] - mx, b = y[i] - my; sxy += a * b; sxx += a * a; syy += b * b; }
  return sxx > 0 && syy > 0 ? sxy / Math.sqrt(sxx * syy) : null;
}
function walidujWyrocznie(B, tf, libT) {
  const krok = KROK_WAL[tf], co = Math.max(1, H / krok), q = [];
  for (let e = pierwszyOd(B, T_VALID), i = 0; e + H < B.n; e += krok, i++) {
    const w = S.wyrocznia(B, e, libT);
    if (!w) continue;
    const c16 = B.c[e + H], s16 = w.stozek[H];
    q.push({ i, pred: Math.sign(w.sciezka[H] - w.c0), act: Math.sign(c16 - w.c0), sred: w.srednia, actSd: Math.log(c16 / w.c0) / w.sd,
      w80: c16 >= s16.lo80 && c16 <= s16.hi80, w50: c16 >= s16.lo50 && c16 <= s16.hi50 });
  }
  // kierunek liczony tylko dla prognoz, które go pokazują (mediana ścieżki ≠ cena wejścia); płaskie = „bez kierunku”
  const niez = q.filter(x => x.i % co === 0), zk = niez.filter(x => x.pred !== 0), n = zk.length;
  const p = zk.filter(x => x.pred === x.act).length / n;
  return {
    kierunek: r4(p), kierunek_ci: r4(1.96 * Math.sqrt(p * (1 - p) / n)), kierunek_n: n, bez_kierunku: r4(1 - n / niez.length),
    zawsze_w_gore: r4(niez.filter(x => x.act > 0).length / niez.length),
    korelacja: r4(korelacja(niez.map(x => x.sred), niez.map(x => x.actSd))),
    stozek80: r4(q.filter(x => x.w80).length / q.length), stozek50: r4(q.filter(x => x.w50).length / q.length), stozek_n: q.length,
  };
}

// ---------- werdykt: regresja logistyczna (L2, Newton) ----------
function rozwiaz(M, b) {
  const n = b.length, a = M.map((r, i) => [...r, b[i]]);
  for (let c = 0; c < n; c++) {
    let p = c;
    for (let r = c + 1; r < n; r++) if (Math.abs(a[r][c]) > Math.abs(a[p][c])) p = r;
    [a[c], a[p]] = [a[p], a[c]];
    for (let r = 0; r < n; r++) {
      if (r === c) continue;
      const f = a[r][c] / a[c][c];
      for (let k = c; k <= n; k++) a[r][k] -= f * a[c][k];
    }
  }
  return a.map((r, i) => r[n] / r[i]);
}
function logit(X, y, lambda = 1) {
  const d = X[0].length + 1;
  let w = new Array(d).fill(0);
  for (let it = 0; it < 30; it++) {
    const g = new Array(d).fill(0), Hs = Array.from({ length: d }, () => new Array(d).fill(0));
    for (let i = 0; i < y.length; i++) {
      const x = X[i];
      let z = w[0];
      for (let k = 1; k < d; k++) z += w[k] * x[k - 1];
      const p = 1 / (1 + Math.exp(-z)), r = p * (1 - p), e = p - y[i];
      g[0] += e; Hs[0][0] += r;
      for (let k = 1; k < d; k++) {
        const xk = x[k - 1];
        g[k] += e * xk; Hs[0][k] += r * xk;
        for (let l = k; l < d; l++) Hs[k][l] += r * xk * x[l - 1];
      }
    }
    for (let k = 0; k < d; k++) for (let l = 0; l < k; l++) Hs[k][l] = Hs[l][k];
    for (let k = 1; k < d; k++) { g[k] += lambda * w[k]; Hs[k][k] += lambda; }
    const dw = rozwiaz(Hs, g);
    let mx = 0;
    for (let k = 0; k < d; k++) { w[k] -= dw[k]; mx = Math.max(mx, Math.abs(dw[k])); }
    if (mx < 1e-9) break;
  }
  return { w0: w[0], w: w.slice(1) };
}
const sigm = (m, x) => { let z = m.w0; for (let k = 0; k < x.length; k++) z += m.w[k] * x[k]; return 1 / (1 + Math.exp(-z)); };
const LAMBDY = [1, 10, 100, 1000, 10000, 100000];
function straty(m, rows) {
  return rows.map(r => { const p = Math.min(1 - 1e-9, Math.max(1e-9, sigm(m, r.x))); return r.y ? -Math.log(p) : -Math.log(1 - p); });
}
// Siła regularyzacji z podziału w czasie wewnątrz TRAIN (70% / 30%, przerwa = horyzont), reguła jednego błędu standardowego:
// najsilniejsza regularyzacja, której strata mieści się w szumie najlepszej (chroni przed przeuczeniem na małych próbach, np. 1D).
function wybierzLambda(tr, krok) {
  const cut = Math.floor(tr.length * 0.7), a = tr.slice(0, cut), b = tr.slice(cut + Math.ceil(H / krok));
  const wyn = LAMBDY.map(lam => { const l = straty(logit(a.map(r => r.x), a.map(r => r.y), lam), b); const m = l.reduce((x, y) => x + y, 0) / l.length; return { lam, m, se: Math.sqrt(l.reduce((x, y) => x + (y - m) ** 2, 0) / (l.length - 1) / l.length) }; });
  const best = wyn.reduce((x, y) => (y.m < x.m ? y : x));
  return Math.max(...wyn.filter(w => w.m <= best.m + best.se).map(w => w.lam));
}
function auc(p, y) {
  const idx = p.map((v, i) => i).sort((a, b) => p[a] - p[b]);
  let rank = 0, sumPos = 0, nPos = 0;
  for (let i = 0; i < idx.length;) {
    let j = i;
    while (j + 1 < idx.length && p[idx[j + 1]] === p[idx[i]]) j++;
    const r = (i + j) / 2 + 1;
    for (let k = i; k <= j; k++) if (y[idx[k]] === 1) { sumPos += r; nPos++; }
    i = j + 1; rank = j + 1;
  }
  const nNeg = idx.length - nPos;
  return nPos && nNeg ? (sumPos - nPos * (nPos + 1) / 2) / (nPos * nNeg) : null;
}
function wiersze(B, ctx, tf, lib, wykluczWszedzie) {
  const krok = KROK_MOD[tf], pad = (L + H) * S.TF[tf].ms / 60000, out = [];
  for (let e = ROZGRZEWKA, i = 0; e + H < B.n; e += krok, i++) {
    const per = okres(B.t[e]), tm = Math.round(B.t[e] / 60000);
    if (per === 'train' && B.t[e + H] >= T_VALID) continue;            // cel TRAIN nie może sięgać do 2021
    const st = S.stan(ctx, e);
    const wyr = S.wyrocznia(B, e, lib, wykluczWszedzie || per === 'train' ? { wyklucz: [tm - pad, tm + pad] } : {});
    out.push({ i, per, x: Array.from(S.cechy(ctx, e, st, wyr)), y: B.c[e + H] > B.c[e] ? 1 : 0 });
  }
  return out;
}
function ocenWerdykt(B, ctx, tf, libT, libE) {
  const rw = wiersze(B, ctx, tf, libT, false);
  const tr = rw.filter(r => r.per === 'train'), va = rw.filter(r => r.per === 'valid');
  const lam = wybierzLambda(tr, KROK_MOD[tf]);
  const m = logit(tr.map(r => r.x), tr.map(r => r.y), lam);
  const p0 = tr.reduce((s, r) => s + r.y, 0) / tr.length;
  const p = va.map(r => sigm(m, r.x)), y = va.map(r => r.y);
  const traf = p.filter((v, i) => (v > 0.5) === (y[i] === 1)).length / p.length;
  const co = Math.max(1, H / KROK_MOD[tf]), niez = va.map((r, k) => k).filter(k => va[k].i % co === 0);
  const tn = niez.filter(k => (p[k] > 0.5) === (y[k] === 1)).length / niez.length;
  const brier = p.reduce((s, v, i) => s + (v - y[i]) ** 2, 0) / p.length, brier0 = y.reduce((s, v) => s + (p0 - v) ** 2, 0) / y.length;
  const ord = p.map((v, i) => i).sort((a, b) => p[a] - p[b]), kal = [];
  for (let b = 0; b < 10; b++) {
    const part = ord.slice(Math.floor(b * ord.length / 10), Math.floor((b + 1) * ord.length / 10));
    if (part.length) kal.push([r4(part.reduce((s, k) => s + p[k], 0) / part.length), r4(part.reduce((s, k) => s + y[k], 0) / part.length), part.length]);
  }
  const wynik = {
    n_train: tr.length, n_valid: va.length, wzrosty_train: r4(p0), wzrosty_valid: r4(y.reduce((s, v) => s + v, 0) / y.length),
    lambda: lam, trafnosc: r4(traf), trafnosc_niezal: r4(tn), trafnosc_niezal_ci: r4(1.96 * Math.sqrt(tn * (1 - tn) / niez.length)), n_niezal: niez.length,
    auc: r4(auc(p, y)), brier: r4(brier), brier_bazowy: r4(brier0), kalibracja: kal,
    wagi_train: Object.fromEntries(S.CECHY.map((c, k) => [c, r4(m.w[k])])), w0_train: r4(m.w0),
  };
  // bezpiecznik: model gorszy od stałej w sprawdzianie 2021–2024 → strona dostaje model zerowy (tylko częstość wzrostów)
  const lamE = brier > brier0 ? LAMBDY[LAMBDY.length - 1] : lam;
  if (lamE !== lam) wynik.bezpiecznik = 'Na 2021–2024 model był gorszy od stałej, więc strona pokazuje tylko częstość wzrostów.';
  // model dla strony: ponowne dopasowanie na 2017–2024 z biblioteką eksportową (wykluczone okna wokół każdej świecy)
  const rwE = wiersze(B, ctx, tf, libE, true);
  const mE = logit(rwE.map(r => r.x), rwE.map(r => r.y), lamE);
  return { wynik, model: { w0: mE.w0, w: mE.w, n: rwE.length, lambda: lamE } };
}

// ---------- całość ----------
function main() {
  fs.mkdirSync(OUT, { recursive: true });
  const st = {
    wygenerowano: new Date().toISOString(),
    okres: { train: '2017-08-17 – 2020-12-31', valid: '2021-01-01 – 2024-12-31' },
    probkowanie: {
      biblioteka_krok: KROK_BIB, wyrocznia_walidacja_krok: KROK_WAL, werdykt_krok: KROK_MOD,
      magnes: `co ${KROK_MAG}. świeca (okna ${H} świec się nie nakładają); baza = dokładne P(dotknięcia) dla tej samej odległości w ATR z wszystkich świec okresu`,
      odbicie: `bariera ±1 ATR od zamknięcia świecy zdarzenia, do ${BARIERA_MAX} świec; baza = to samo na wszystkich świecach okresu`,
      rozgrzewka: ROZGRZEWKA,
      elliott: `zygzak ${S.P.zzProg}·ATR; zdarzenia w chwili potwierdzenia punktu zygzaka (fale 1–4 → cel fali 5, A i B → cel C, pełny impuls / pełna korekta → odbicie); cele fal mają drugą bazę: zasięg ruchu tuż po każdym zwrocie zygzaka (baza_po_zwrocie), „pomaga” tylko przy przewadze wobec obu`,
      przeplyw: `nierównowaga zleceń rynkowych z ${S.P.przeplywOkno} świec, spot vs kontrakty wieczyste Binance (archiwum od 2020-01); wcześniej cechy kontraktów = 0, progi z roku 2020`,
      koszt_crt: 'MEXC 0,04% + 0,005% poślizgu na stronę',
    },
    tf: {},
  };
  const model = { cechy: S.CECHY, tf: {} };
  if (WZNOW) fs.mkdirSync(WZNOW, { recursive: true });
  for (const tf of TFS) {
    const plikW = WZNOW && path.join(WZNOW, `${tf}.json`);
    if (plikW && fs.existsSync(plikW) && fs.existsSync(path.join(OUT, `biblioteka_${tf}.bin`))) {
      const zap = JSON.parse(fs.readFileSync(plikW, 'utf8'));
      st.tf[tf] = zap.stat; model.tf[tf] = zap.model;
      log(tf, 'wczytano z', plikW);
      continue;
    }
    const B = wczytaj(tf);
    log(tf, 'świec', B.n, iso(B.t[0]), '→', iso(B.t[B.n - 1]));
    const ctx = S.kontekst(B, tf);
    // biblioteka dla strony (2017–2024)
    const exp = bibliotekaZ(B, KROK_BIB[tf], () => true);
    const plik = `biblioteka_${tf}.bin`;
    fs.writeFileSync(path.join(OUT, plik), Buffer.from(exp.kod.buf));
    const tl = Array.from(exp.lib.t);
    const bib = { plik, n: exp.kod.n, L, H, krok: KROK_BIB[tf], bajty: exp.kod.buf.byteLength, od: iso(tl[0] * 60000), do: iso(tl[tl.length - 1] * 60000) };
    log(tf, 'biblioteka', bib.n, 'okien', (bib.bajty / 1e6).toFixed(2), 'MB');
    // walidacja wyroczni
    const tr = bibliotekaZ(B, KROK_BIB[tf], e => B.t[e + H] < T_VALID);
    const wyr = walidujWyrocznie(B, tf, tr.lib);
    log(tf, 'wyrocznia', JSON.stringify(wyr));
    // elementy
    const bar = bariery(B, ctx.A), baza = bazaBariery(B, bar);
    const el = elementy(B, ctx, bar, baza);
    const progi = el._progi; delete el._progi;
    log(tf, 'elementy gotowe', JSON.stringify(Object.fromEntries(['elliott_po5', 'elliott_cel5', 'abc_celC', 'abc_po_C', 'spot_przewaga', 'perp_przewaga'].map(k => [k, [el[k].razem.n, el[k].razem.trafnosc, el[k].razem.baza, el[k].razem.z, el[k].ocena]]))));
    // werdykt
    const wd = ocenWerdykt(B, ctx, tf, tr.lib, exp.lib);
    log(tf, 'werdykt', JSON.stringify({ lambda: wd.wynik.lambda, trafnosc: wd.wynik.trafnosc, niezal: wd.wynik.trafnosc_niezal, auc: wd.wynik.auc, brier: wd.wynik.brier, brier0: wd.wynik.brier_bazowy }));
    st.tf[tf] = { biblioteka: bib, kontrakty: B.kontrakty, progi, bariera_baza: { train: r4(baza.train['1']), valid: r4(baza.valid['1']) }, wyrocznia: wyr, werdykt: wd.wynik, elementy: el };
    model.tf[tf] = { w0: r4(wd.model.w0), w: wd.model.w.map(r4), n: wd.model.n, lambda: wd.model.lambda };
    if (plikW) fs.writeFileSync(plikW, JSON.stringify({ stat: st.tf[tf], model: model.tf[tf] }));
  }
  st.tf = Object.fromEntries(['15m', '1h', '4h', '1d'].filter(k => st.tf[k]).map(k => [k, st.tf[k]]));
  model.tf = Object.fromEntries(['15m', '1h', '4h', '1d'].filter(k => model.tf[k]).map(k => [k, model.tf[k]]));
  fs.writeFileSync(path.join(OUT, 'statystyki.json'), JSON.stringify(st, null, 1));
  fs.writeFileSync(path.join(OUT, 'model.json'), JSON.stringify(model, null, 1));
  log('zapisano', path.relative(ROOT, OUT));
}
main();
