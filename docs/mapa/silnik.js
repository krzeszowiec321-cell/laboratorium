// Silnik mapy BTC: jeden kod dla strony (przeglądarka) i statystyk (Node). Bez DOM.
// Wejście: świece zamknięte B = {n, t, o, h, l, c, v, tb} (Float64Array; t = otwarcie w ms UTC, tb = wolumen kupujących).
// Każdy element ma indeks „znany” (świeca, po której zamknięciu już o nim wiemy), więc statystyki nie zaglądają w przyszłość.

export const TF = {
  '15m': { ms: 900000, htf: '1h', nazwa: '15 min', binance: '15m' },
  '1h': { ms: 3600000, htf: '4h', nazwa: '1 godz.', binance: '1h' },
  '4h': { ms: 14400000, htf: '1d', nazwa: '4 godz.', binance: '4h' },
  '1d': { ms: 86400000, htf: '1w', nazwa: '1 dzień', binance: '1d' },
};
export const P = {
  atr: 14, rsi: 14, k: 5,
  fibOkno: 120, fibMinAtr: 3,
  fvgMinAtr: 0.1, fvgWiek: 200,
  obWiek: 300,
  eqOkno: 150, eqTol: 0.1, eqMax: 2,
  dywMin: 5, dywMax: 60, dywSwieze: 8,
  profilOkno: 200, profilKosze: 40,
  L: 32, H: 16, K: 50,
  crtLimitHtf: 3, crtMinRyzyko: 0.2,
  zzProg: 2, przeplywOkno: 16,
};
export const FIB = [0, 0.236, 0.382, 0.5, 0.618, 0.65, 0.705, 0.786, 1];
export const STREFY_FIB = { gp: [0.618, 0.65], ote: [0.62, 0.79], slodki: 0.705 };
export const CECHY = ['analogi', 'dyw_rsi', 'dyw_cvd', 'fibo_ote', 'fibo_gp', 'fvg', 'ob', 'crt', 'rsi', 'ped', 'plynnosc', 'wolumen',
  'elliott', 'przeplyw_spot', 'przeplyw_perp', 'spot_vs_perp'];
export const Z80 = 1.2815516, Z50 = 0.6744898;
const DZIEN = 86400000, HTF_MS = { '1h': 3600000, '4h': 14400000, '1d': 86400000 };
const KOL = ['t', 'o', 'h', 'l', 'c', 'v', 'tb'];

// ---------- dane ----------
export function bary(wiersze) {
  const n = wiersze.length, B = { n };
  for (const k of KOL) B[k] = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const w = wiersze[i];
    for (let j = 0; j < 7; j++) B[KOL[j]][i] = j === 6 ? (w[6] ?? NaN) : w[j];
  }
  return B;
}
export function zPlaskich(f64, kol = 7) {           // wiersze [t,o,h,l,c,v,tb] jedna po drugiej
  const n = (f64.length / kol) | 0, B = { n };
  for (const k of KOL) B[k] = new Float64Array(n);
  for (let i = 0; i < n; i++) for (let j = 0; j < 7; j++) B[KOL[j]][i] = j < kol ? f64[i * kol + j] : NaN;
  return B;
}
export function wytnij(B, od, doo) {                 // [od, doo) — widoki bez kopiowania
  const R = { n: doo - od };
  for (const k of KOL) R[k] = B[k].subarray(od, doo);
  for (const k of ['pv', 'ptb']) if (B[k]) R[k] = B[k].subarray(od, doo);
  return R;
}

// ---------- kontrakty wieczyste (przepływ spot vs kontrakty) ----------
export function dolaczKontraktyB(B, Bp) {            // Bp: świece kontraktów w formacie B (np. z zPlaskich)
  const idx = new Map();
  for (let j = 0; j < Bp.n; j++) idx.set(Bp.t[j], j);
  B.pv = new Float64Array(B.n).fill(NaN); B.ptb = new Float64Array(B.n).fill(NaN);
  for (let i = 0; i < B.n; i++) {
    const j = idx.get(B.t[i]);
    if (j !== undefined) { B.pv[i] = Bp.v[j]; B.ptb[i] = Bp.tb[j]; }
  }
  return B;
}
export function dolaczKontrakty(B, wierszePerp) { return dolaczKontraktyB(B, bary(wierszePerp || [])); }
export function cvdKontrakty(B) {                    // skumulowana delta kontraktów; zera, gdy brak danych
  const out = new Float64Array(B.n);
  if (!B.pv) return out;
  let s = 0;
  for (let i = 0; i < B.n; i++) { const v = B.pv[i], tb = B.ptb[i]; if (Number.isFinite(v) && Number.isFinite(tb)) s += 2 * tb - v; out[i] = s; }
  return out;
}
export function przeplyw(B, e, okno = P.przeplywOkno) {
  // nierównowaga zleceń rynkowych: Σ(kupujący − sprzedający) / Σ wolumen z ostatnich okno świec, w [−1, 1]
  const nier = (vA, tbA) => {
    if (!vA || !tbA || e < okno - 1) return null;
    let s = 0, sv = 0, ok = 0;
    for (let j = e - okno + 1; j <= e; j++) {
      const v = vA[j], tb = tbA[j];
      if (Number.isFinite(v) && Number.isFinite(tb)) { s += 2 * tb - v; sv += v; ok++; }
    }
    return ok >= okno / 2 && sv > 0 ? Math.max(-1, Math.min(1, s / sv)) : null;
  };
  const spot = nier(B.v, B.tb), perp = nier(B.pv, B.ptb);
  return { spot, perp, roznica: spot != null && perp != null ? spot - perp : null };
}

// ---------- wskaźniki ----------
export function atr(B, len = P.atr) {
  const { h, l, c, n } = B, out = new Float64Array(n).fill(NaN);
  let s = 0;
  for (let i = 0; i < n; i++) {
    const tr = i === 0 ? h[0] - l[0] : Math.max(h[i] - l[i], Math.abs(h[i] - c[i - 1]), Math.abs(l[i] - c[i - 1]));
    if (i < len) { s += tr; if (i === len - 1) out[i] = s / len; } else out[i] = (out[i - 1] * (len - 1) + tr) / len;
  }
  return out;
}
export function rsi(c, len = P.rsi) {
  const n = c.length, out = new Float64Array(n).fill(NaN);
  let ag = 0, al = 0;
  for (let i = 1; i < n; i++) {
    const d = c[i] - c[i - 1], up = d > 0 ? d : 0, dn = d < 0 ? -d : 0;
    if (i <= len) { ag += up; al += dn; if (i < len) continue; ag /= len; al /= len; } else { ag = (ag * (len - 1) + up) / len; al = (al * (len - 1) + dn) / len; }
    out[i] = al === 0 ? 100 : 100 - 100 / (1 + ag / al);
  }
  return out;
}
export function cvd(B) {                              // skumulowana różnica: kupujący − sprzedający
  const out = new Float64Array(B.n);
  let s = 0;
  for (let i = 0; i < B.n; i++) { const tb = B.tb[i]; if (Number.isFinite(tb)) s += 2 * tb - B.v[i]; out[i] = s; }
  return out;
}
export function sdOkna(c, e, L = P.L) {               // odchylenie log-zwrotów z ostatnich L świec
  if (e < L) return NaN;
  let m = 0, q = 0;
  for (let j = e - L + 1; j <= e; j++) { const r = Math.log(c[j] / c[j - 1]); m += r; q += r * r; }
  m /= L;
  return Math.sqrt(Math.max(q / L - m * m, 0));
}
export function pivoty(B, k = P.k) {                  // pivot i jest znany po zamknięciu świecy i + k
  const { h, l, n } = B, hi = [], lo = [];
  for (let i = k; i < n - k; i++) {
    let ph = true, pl = true;
    for (let j = i - k; j < i && (ph || pl); j++) { if (h[j] >= h[i]) ph = false; if (l[j] <= l[i]) pl = false; }
    for (let j = i + 1; j <= i + k && (ph || pl); j++) { if (h[j] > h[i]) ph = false; if (l[j] < l[i]) pl = false; }
    if (ph) hi.push(i);
    if (pl) lo.push(i);
  }
  return { hi, lo, k };
}
function tablica(arr, fn) {                           // zapytania o max/min w przedziale w O(1)
  const n = arr.length, tab = [arr];
  for (let j = 1; (1 << j) <= n; j++) {
    const prev = tab[j - 1], half = 1 << (j - 1), cur = new Float64Array(n - (1 << j) + 1);
    for (let i = 0; i < cur.length; i++) cur[i] = fn(prev[i], prev[i + half]);
    tab.push(cur);
  }
  return (a, b) => { if (b < a) return fn === Math.max ? -Infinity : Infinity; const j = 31 - Math.clz32(b - a + 1); return fn(tab[j][a], tab[j][b - (1 << j) + 1]); };
}

// ---------- Fibonacci (golden pocket, OTE) ----------
export function fibo(B, e, A, okno = P.fibOkno, minAtr = P.fibMinAtr) {
  if (e < 1) return null;
  const od = Math.max(0, e - okno + 1);
  let iH = od, iL = od;
  for (let i = od + 1; i <= e; i++) { if (B.h[i] > B.h[iH]) iH = i; if (B.l[i] < B.l[iL]) iL = i; }
  const H = B.h[iH], L = B.l[iL], R = H - L;
  if (!(R >= minAtr * A[e])) return null;
  const kier = iL < iH ? 1 : -1;                     // 1: ruch w górę, zniesienia liczone od szczytu w dół
  const cena = r => (kier === 1 ? H - r * R : L + r * R);
  const strefa = ([a, b]) => { const x = cena(a), y = cena(b); return [Math.min(x, y), Math.max(x, y)]; };
  return {
    kier, iStart: kier === 1 ? iL : iH, iKoniec: kier === 1 ? iH : iL, H, L, R,
    poziomy: FIB.map(r => ({ r, cena: cena(r) })),
    gp: strefa(STREFY_FIB.gp), ote: strefa(STREFY_FIB.ote), slodki: cena(STREFY_FIB.slodki),
    zniesienie: p => (kier === 1 ? (H - p) / R : (p - L) / R),
  };
}

// ---------- FVG ----------
export function fvgi(B, A, minAtr = P.fvgMinAtr, wiek = P.fvgWiek) {
  const { h, l, n } = B, out = [];
  for (let i = 2; i < n; i++) {
    const a = A[i];
    if (!(a > 0)) continue;
    let z = null;
    if (l[i] > h[i - 2] && l[i] - h[i - 2] >= minAtr * a) z = { kier: 1, i, gora: l[i], dol: h[i - 2] };
    else if (h[i] < l[i - 2] && l[i - 2] - h[i] >= minAtr * a) z = { kier: -1, i, gora: l[i - 2], dol: h[i] };
    if (!z) continue;
    z.znany = i; z.wygasa = i + wiek; z.dotk = -1; z.koniec = -1;
    for (let j = i + 1; j <= Math.min(n - 1, z.wygasa); j++) {
      if (z.kier === 1) { if (z.dotk < 0 && l[j] <= z.gora) z.dotk = j; if (l[j] <= z.dol) { z.koniec = j; break; } }
      else { if (z.dotk < 0 && h[j] >= z.dol) z.dotk = j; if (h[j] >= z.gora) { z.koniec = j; break; } }
    }
    out.push(z);
  }
  return out;
}

// ---------- Order blocki (ostatnia przeciwna świeca przed wybiciem szczytu/dołka) ----------
export function obs(B, piv, wiek = P.obWiek) {
  const { o, c, h, l, n } = B, k = piv.k, out = [];
  let a = 0, b = 0, refH = -1, refL = -1;
  const sledz = z => {
    z.znany = z.bos; z.wygasa = z.bos + wiek; z.dotk = -1; z.koniec = -1;
    for (let m = z.bos + 1; m <= Math.min(n - 1, z.wygasa); m++) {
      if (z.kier === 1) { if (z.dotk < 0 && l[m] <= z.gora) z.dotk = m; if (c[m] < z.dol) { z.koniec = m; break; } }
      else { if (z.dotk < 0 && h[m] >= z.dol) z.dotk = m; if (c[m] > z.gora) { z.koniec = m; break; } }
    }
    out.push(z);
  };
  for (let j = 0; j < n; j++) {
    while (a < piv.hi.length && piv.hi[a] + k <= j - 1) refH = piv.hi[a++];
    while (b < piv.lo.length && piv.lo[b] + k <= j - 1) refL = piv.lo[b++];
    if (refH >= 0 && c[j] > h[refH]) {
      let ob = -1;
      for (let m = j - 1; m >= refH; m--) if (c[m] < o[m]) { ob = m; break; }
      if (ob < 0) { ob = refH; for (let m = refH; m < j; m++) if (l[m] < l[ob]) ob = m; }
      sledz({ kier: 1, i: ob, bos: j, gora: h[ob], dol: l[ob], poziomBos: h[refH] });
      refH = -1;
    }
    if (refL >= 0 && c[j] < l[refL]) {
      let ob = -1;
      for (let m = j - 1; m >= refL; m--) if (c[m] > o[m]) { ob = m; break; }
      if (ob < 0) { ob = refL; for (let m = refL; m < j; m++) if (h[m] > h[ob]) ob = m; }
      sledz({ kier: -1, i: ob, bos: j, gora: h[ob], dol: l[ob], poziomBos: l[refL] });
      refL = -1;
    }
  }
  return out;
}

// ---------- świece wyższego interwału i CRT ----------
export function kubel(t, htf) { return htf === '1w' ? Math.floor((t / DZIEN + 3) / 7) : Math.floor(t / HTF_MS[htf]); }
export function koniecKubla(k, htf) { return htf === '1w' ? ((k + 1) * 7 - 3) * DZIEN : (k + 1) * HTF_MS[htf]; }
export function swieceHtf(B, tfms, htf) {
  const out = [];
  let cur = null;
  for (let i = 0; i < B.n; i++) {
    const k = kubel(B.t[i], htf);
    if (!cur || cur.k !== k) {
      if (cur) out.push(cur);
      cur = { k, i0: i, i1: i, t: koniecKubla(k - 1, htf), o: B.o[i], h: B.h[i], l: B.l[i], c: B.c[i] };
    } else { cur.i1 = i; cur.h = Math.max(cur.h, B.h[i]); cur.l = Math.min(cur.l, B.l[i]); cur.c = B.c[i]; }
  }
  if (cur) out.push(cur);
  for (const s of out) s.pelna = B.t[s.i1] + tfms === koniecKubla(s.k, htf);
  return out;
}
export function crty(B, tfms, htf, atrArr = null) {        // atrArr (ATR): pomija układy z ryzykiem < crtMinRyzyko·ATR
  const S = swieceHtf(B, tfms, htf), out = [];
  const limit = Math.max(4, Math.round(P.crtLimitHtf * (koniecKubla(1, htf) - koniecKubla(0, htf)) / tfms));
  for (let b = 1; b < S.length; b++) {
    const A = S[b - 1], C = S[b];
    if (!A.pelna || !C.pelna || C.k !== A.k + 1) continue;
    const gora = C.h > A.h, dol = C.l < A.l, wSrodku = C.c < A.h && C.c > A.l;
    if (!wSrodku || gora === dol) continue;          // jedno wybicie i zamknięcie z powrotem w zakresie
    const kier = dol ? 1 : -1;
    const z = { kier, znany: C.i1, tA: A.t, tC: C.t, tKoniec: koniecKubla(C.k, htf), zakresH: A.h, zakresL: A.l,
      wejscie: B.c[C.i1], cel: kier === 1 ? A.h : A.l, stop: kier === 1 ? C.l : C.h, wynik: 0, koniec: -1, wygasa: C.i1 + limit };
    if (atrArr && !(Math.abs(z.wejscie - z.stop) >= P.crtMinRyzyko * atrArr[C.i1])) continue;
    for (let m = C.i1 + 1; m <= Math.min(B.n - 1, z.wygasa); m++) {
      const st = kier === 1 ? B.l[m] <= z.stop : B.h[m] >= z.stop;
      const ce = kier === 1 ? B.h[m] >= z.cel : B.l[m] <= z.cel;
      if (st || ce) { z.koniec = m; z.wynik = st ? -1 : 1; break; }
    }
    out.push(z);
  }
  return out;
}

// ---------- płynność: poprzedni dzień/tydzień, równe szczyty i dołki ----------
function agregaty(B) {
  const d0 = Math.floor(B.t[0] / DZIEN), w0 = Math.floor((B.t[0] / DZIEN + 3) / 7);
  const nd = Math.floor(B.t[B.n - 1] / DZIEN) - d0 + 2, nw = Math.floor((B.t[B.n - 1] / DZIEN + 3) / 7) - w0 + 2;
  const dh = new Float64Array(nd).fill(-Infinity), dl = new Float64Array(nd).fill(Infinity);
  const wh = new Float64Array(nw).fill(-Infinity), wl = new Float64Array(nw).fill(Infinity);
  for (let i = 0; i < B.n; i++) {
    const d = Math.floor(B.t[i] / DZIEN) - d0, w = Math.floor((B.t[i] / DZIEN + 3) / 7) - w0;
    if (B.h[i] > dh[d]) dh[d] = B.h[i]; if (B.l[i] < dl[d]) dl[d] = B.l[i];
    if (B.h[i] > wh[w]) wh[w] = B.h[i]; if (B.l[i] < wl[w]) wl[w] = B.l[i];
  }
  return { d0, w0, dh, dl, wh, wl };
}
export function plynnosc(ctx, e) {
  const { B, A, piv, agr, maxH, minL } = ctx, tNext = B.t[e] + ctx.tfms;
  const d = Math.floor(tNext / DZIEN) - 1 - agr.d0, w = Math.floor((tNext / DZIEN + 3) / 7) - 1 - agr.w0;
  const ok = (x) => Number.isFinite(x) ? x : null;
  const r = {
    pdh: d >= 0 ? ok(agr.dh[d]) : null, pdl: d >= 0 ? ok(agr.dl[d]) : null,
    pwh: w >= 0 ? ok(agr.wh[w]) : null, pwl: w >= 0 ? ok(agr.wl[w]) : null, eqh: [], eql: [],
  };
  const tol = P.eqTol * A[e], k = piv.k;
  for (const [lista, kier] of [[piv.hi, 1], [piv.lo, -1]]) {
    const cand = [];
    let hiIdx = przedOrRowne(lista, e - k);
    for (let a = hiIdx; a >= 0 && lista[a] >= e - P.eqOkno; a--) cand.push(lista[a]);
    const wyn = [];
    for (let x = 0; x < cand.length && wyn.length < P.eqMax; x++) {
      const p2 = cand[x];
      for (let y = x + 1; y < cand.length; y++) {
        const p1 = cand[y];
        const v1 = kier === 1 ? B.h[p1] : B.l[p1], v2 = kier === 1 ? B.h[p2] : B.l[p2];
        if (Math.abs(v1 - v2) > tol) continue;
        const poziom = kier === 1 ? Math.max(v1, v2) : Math.min(v1, v2);
        const miedzy = kier === 1 ? maxH(p1 + 1, p2 - 1) >= poziom : minL(p1 + 1, p2 - 1) <= poziom;   // wyższy szczyt pomiędzy = to nie są równe szczyty
        const zebrany = miedzy || (kier === 1 ? maxH(p2 + 1, e) >= poziom : minL(p2 + 1, e) <= poziom);
        if (!zebrany && !wyn.some(q => Math.abs(q.cena - poziom) <= tol)) wyn.push({ cena: poziom, p1, p2 });
        break;
      }
    }
    if (kier === 1) r.eqh = wyn; else r.eql = wyn;
  }
  return r;
}
function przedOrRowne(lista, x) {                    // ostatni indeks w posortowanej liście z wartością <= x
  let lo = 0, hi = lista.length - 1, ans = -1;
  while (lo <= hi) { const m = (lo + hi) >> 1; if (lista[m] <= x) { ans = m; lo = m + 1; } else hi = m - 1; }
  return ans;
}

// ---------- dywergencje (RSI albo CVD) ----------
export function dywergencje(B, piv, src) {
  const out = [], k = piv.k;
  for (const [lista, kier] of [[piv.lo, 1], [piv.hi, -1]]) {
    for (let a = 1; a < lista.length; a++) {
      const p2 = lista[a];
      for (let b = a - 1; b >= 0; b--) {
        const p1 = lista[b], d = p2 - p1;
        if (d < P.dywMin) continue;
        if (d > P.dywMax || !Number.isFinite(src[p1]) || !Number.isFinite(src[p2])) break;
        if (kier === 1 && B.l[p2] < B.l[p1] && src[p2] > src[p1]) out.push({ kier, p1, p2, znany: p2 + k });
        if (kier === -1 && B.h[p2] > B.h[p1] && src[p2] < src[p1]) out.push({ kier, p1, p2, znany: p2 + k });
        break;
      }
    }
  }
  return out.sort((x, y) => x.znany - y.znany);
}

// ---------- profil wolumenu ----------
export function profil(B, od, e, kosze = P.profilKosze) {
  let lo = Infinity, hi = -Infinity, suma = 0;
  for (let i = od; i <= e; i++) { if (B.l[i] < lo) lo = B.l[i]; if (B.h[i] > hi) hi = B.h[i]; }
  if (!(hi > lo)) return null;
  const w = (hi - lo) / kosze, vol = new Float64Array(kosze), idx = p => Math.min(kosze - 1, Math.max(0, Math.floor((p - lo) / w)));
  for (let i = od; i <= e; i++) {
    const a = B.l[i], b = B.h[i], v = B.v[i];
    suma += v;
    if (!(b > a)) { vol[idx(a)] += v; continue; }
    for (let q = idx(a); q <= idx(b); q++) {
      const ov = Math.min(b, lo + (q + 1) * w) - Math.max(a, lo + q * w);
      if (ov > 0) vol[q] += v * ov / (b - a);
    }
  }
  let poc = 0;
  for (let q = 1; q < kosze; q++) if (vol[q] > vol[poc]) poc = q;
  let L = poc, R = poc, acc = vol[poc];
  while (acc < 0.7 * suma && (L > 0 || R < kosze - 1)) {
    const dol = L > 0 ? vol[L - 1] : -1, gora = R < kosze - 1 ? vol[R + 1] : -1;
    if (gora >= dol) acc += vol[++R]; else acc += vol[--L];
  }
  return { lo, hi, w, vol, max: vol[poc], poc: lo + (poc + 0.5) * w, val: lo + L * w, vah: lo + (R + 1) * w, od, e };
}

// ---------- wyrocznia: podobne układy z historii ----------
export function cechyOkna(c, e, L = P.L) {
  if (e < L) return null;
  const x = new Float64Array(L);
  let m = 0, q = 0;
  for (let j = 0; j < L; j++) { const r = Math.log(c[e - L + 1 + j] / c[e - L + j]); x[j] = r; m += r; q += r * r; }
  m /= L;
  const sd = Math.sqrt(Math.max(q / L - m * m, 0));
  if (!(sd > 0)) return null;
  for (let j = 0; j < L; j++) x[j] /= sd;
  return { x, sd };
}
export const SKALA = { x: 31.75, y: 8 };              // int8: cechy ±4 sd, przyszłość ±15,9 sd (krok 0,125 sd)
export function kodujBiblioteke(B, konce, L = P.L, H = P.H) {
  const w = L + 3 * H, q = new Int8Array(konce.length * w), t = new Uint32Array(konce.length);
  const kw = (v, s) => Math.max(-127, Math.min(127, Math.round(v * s)));
  let n = 0;
  for (const e of konce) {
    if (e + H >= B.n) continue;
    const f = cechyOkna(B.c, e, L);
    if (!f) continue;
    const o = n * w;
    for (let j = 0; j < L; j++) q[o + j] = kw(f.x[j], SKALA.x);
    for (let k = 1; k <= H; k++) {
      q[o + L + k - 1] = kw(Math.log(B.c[e + k] / B.c[e]) / f.sd, SKALA.y);
      q[o + L + H + k - 1] = kw(Math.log(B.h[e + k] / B.c[e]) / f.sd, SKALA.y);
      q[o + L + 2 * H + k - 1] = kw(Math.log(B.l[e + k] / B.c[e]) / f.sd, SKALA.y);
    }
    t[n] = Math.round(B.t[e] / 60000);
    n++;
  }
  const buf = new ArrayBuffer(n * w + n * 4);
  new Int8Array(buf, 0, n * w).set(q.subarray(0, n * w));
  new Uint32Array(buf, n * w, n).set(t.subarray(0, n));
  return { buf, n, L, H };
}
export function biblioteka(buf, n, L = P.L, H = P.H) {
  const w = L + 3 * H, q = new Int8Array(buf, 0, n * w), t = new Uint32Array(buf, n * w, n);
  const X = new Float32Array(n * L), Y = new Float32Array(n * 3 * H);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < L; j++) X[i * L + j] = q[i * w + j] / SKALA.x;
    for (let j = 0; j < 3 * H; j++) Y[i * 3 * H + j] = q[i * w + L + j] / SKALA.y;
  }
  return { n, L, H, X, Y, t };                         // t: minuty od 1970 (koniec wzorca)
}
export function wyrocznia(B, e, lib, opts = {}) {
  const K = opts.K || P.K, wyklucz = opts.wyklucz || null;
  const f = cechyOkna(B.c, e, lib.L);
  if (!f) return null;
  const { x, sd } = f, L = lib.L, H = lib.H, X = lib.X, Y = lib.Y;
  const bd = new Float64Array(K).fill(Infinity), bi = new Int32Array(K).fill(-1);
  for (let i = 0; i < lib.n; i++) {
    if (wyklucz && lib.t[i] >= wyklucz[0] && lib.t[i] <= wyklucz[1]) continue;
    let d = 0;
    const o = i * L, prog = bd[K - 1];
    for (let j = 0; j < L; j++) { const z = x[j] - X[o + j]; d += z * z; if (d >= prog) break; }
    if (d >= prog) continue;
    let p = K - 1;
    while (p > 0 && bd[p - 1] > d) { bd[p] = bd[p - 1]; bi[p] = bi[p - 1]; p--; }
    bd[p] = d; bi[p] = i;
  }
  let m = 0;
  while (m < K && bi[m] >= 0) m++;
  if (m < 5) return null;
  const C = (s, k) => Y[bi[s] * 3 * H + k];           // k = 0..H-1 (zamknięcia)
  const med = new Float64Array(H), tmp = new Float64Array(m);
  let srednia = 0, wzrosty = 0;
  for (let k = 0; k < H; k++) {
    for (let s = 0; s < m; s++) tmp[s] = C(s, k);
    tmp.sort();
    med[k] = m % 2 ? tmp[(m - 1) / 2] : (tmp[m / 2 - 1] + tmp[m / 2]) / 2;
  }
  for (let s = 0; s < m; s++) { srednia += C(s, H - 1); if (C(s, H - 1) > 0) wzrosty++; }
  srednia /= m;
  let medoid = 0, best = Infinity;
  for (let s = 0; s < m; s++) {
    let d = 0;
    for (let k = 0; k < H; k++) { const z = C(s, k) - med[k]; d += z * z; }
    if (d < best) { best = d; medoid = s; }
  }
  const c0 = B.c[e], cena = v => c0 * Math.exp(v * sd), y = bi[medoid] * 3 * H;
  const duchy = [];
  let prev = 0;
  for (let k = 0; k < H; k++) {
    const cc = Y[y + k], hh = Math.max(Y[y + H + k], cc, prev), ll = Math.min(Y[y + 2 * H + k], cc, prev);
    duchy.push({ o: cena(prev), h: cena(hh), l: cena(ll), c: cena(cc) });
    prev = cc;
  }
  const stozek = [];
  for (let k = 0; k <= H; k++) {
    const s = sd * Math.sqrt(k);
    stozek.push({ k, lo80: c0 * Math.exp(-Z80 * s), hi80: c0 * Math.exp(Z80 * s), lo50: c0 * Math.exp(-Z50 * s), hi50: c0 * Math.exp(Z50 * s) });
  }
  return {
    sd, c0, n: m, srednia, udzialWzrostow: wzrosty / m,
    sciezka: [c0, ...Array.from(med, cena)],
    duchy, stozek,
    odpowiednik: { t: lib.t[bi[medoid]] * 60000, odleglosc: Math.sqrt(bd[medoid] / L) },
    najblizszy: { t: lib.t[bi[0]] * 60000, odleglosc: Math.sqrt(bd[0] / L) },
  };
}

// ---------- zygzak, fale Elliotta i korekta ABC ----------
// Zygzak: zwrot potwierdzony, gdy cena odejdzie od ekstremum o ≥ prog·ATR (szczyty z h, dołki z l).
// Na świecy, która ustanawia nowe ekstremum, zwrotu nie sprawdzamy (kolejność w środku świecy nieznana).
// Do tablicy dołączone są provI/provTyp: śledzone (niepotwierdzone) ekstremum na stan każdej świecy.
export function zigzag(B, A, prog = P.zzProg) {
  const { h, l, n } = B, out = [];
  const provI = new Int32Array(n).fill(-1), provTyp = new Int8Array(n);
  out.provI = provI; out.provTyp = provTyp;
  let i0 = 0;
  while (i0 < n && !(A[i0] > 0)) i0++;
  if (i0 >= n) return out;
  const argmaxH = (a, b) => { let m = a; for (let j = a + 1; j <= b; j++) if (h[j] > h[m]) m = j; return m; };
  const argminL = (a, b) => { let m = a; for (let j = a + 1; j <= b; j++) if (l[j] < l[m]) m = j; return m; };
  let dir = 0, iMax = i0, iMin = i0;
  for (let i = i0; i < n; i++) {
    const a = A[i];
    if (dir === 0) {
      if (h[i] > h[iMax]) iMax = i;
      if (l[i] < l[iMin]) iMin = i;
      const wzrost = i > iMin && h[i] - l[iMin] >= prog * a;   // od dołka w górę → dołek potwierdzony
      const spadek = i > iMax && h[iMax] - l[i] >= prog * a;   // od szczytu w dół → szczyt potwierdzony
      if (wzrost || spadek) {
        const dolek = wzrost && spadek ? iMin < iMax : wzrost;
        if (dolek) { out.push({ i: iMin, cena: l[iMin], typ: -1, znany: i }); dir = 1; iMax = argmaxH(iMin + 1, i); }
        else { out.push({ i: iMax, cena: h[iMax], typ: 1, znany: i }); dir = -1; iMin = argminL(iMax + 1, i); }
      }
    } else if (dir === 1) {
      if (h[i] > h[iMax]) iMax = i;
      else if (h[iMax] - l[i] >= prog * a) { out.push({ i: iMax, cena: h[iMax], typ: 1, znany: i }); dir = -1; iMin = argminL(iMax + 1, i); }
    } else {
      if (l[i] < l[iMin]) iMin = i;
      else if (h[i] - l[iMin] >= prog * a) { out.push({ i: iMin, cena: l[iMin], typ: -1, znany: i }); dir = 1; iMax = argmaxH(iMin + 1, i); }
    }
    provI[i] = dir === 1 ? iMax : dir === -1 ? iMin : -1;
    provTyp[i] = dir;
  }
  return out;
}
// Reguły impulsu (q: 6 punktów zygzaka = pełny, 5 = fale 1–4). Zwraca kierunek (1/−1) albo 0.
// Lustro: dla spadków liczymy na −cena, więc reguły są te same.
// Pełny: fala 2 nie poniżej początku 1, fala 3 za końcem 1, fala 4 nie na terytorium 1, fala 5 za końcem 3,
// fala 3 nie najkrótsza z 1/3/5. Fale 1–4: te same reguły bez fali 5.
export function regulyImpulsu(q, pelny) {
  if (q.length < (pelny ? 6 : 5)) return 0;
  const kier = q[0].typ === -1 ? 1 : -1, v = q.map(p => kier * p.cena);
  const w1 = v[1] - v[0], w3 = v[3] - v[2];
  if (!(w1 > 0) || !(v[2] > v[0]) || !(v[3] > v[1]) || !(v[4] > v[1])) return 0;
  if (pelny) {
    const w5 = v[5] - v[4];
    if (!(v[5] > v[3]) || (w3 < w1 && w3 < w5)) return 0;
  }
  return kier;
}
// Cel fali 5 (fale 1–4 potwierdzone): [p4 + w1, p4 + 0,618·(p3 − p0)]; gdy fala 3 krótsza od 1, fala 5 musi być
// krótsza od 3, więc cel = [p4 + 0,618·w3, p4 + w3].
export function celPiatej(q) {
  const kier = q[0].typ === -1 ? 1 : -1, v = q.map(p => kier * p.cena);
  const w1 = v[1] - v[0], w3 = v[3] - v[2];
  const [a, b] = w3 < w1 ? [v[4] + 0.618 * w3, v[4] + w3] : [v[4] + w1, v[4] + 0.618 * (v[3] - v[0])];
  const x = kier * a, y = kier * b;
  return [Math.min(x, y), Math.max(x, y)];
}
// Korekta zygzak ABC (q: 4 punkty = pełna, 3 = A i B potwierdzone). Zwraca kierunek ruchu korekty (−1 = w dół) albo 0.
// B znosi 38,2–88,6% fali A; (pełna) C wychodzi poza koniec A.
export function regulyKorekty(q, pelna) {
  if (q.length < (pelna ? 4 : 3)) return 0;
  const d = q[0].typ === 1 ? -1 : 1;
  const A = d * (q[1].cena - q[0].cena);
  if (!(A > 0)) return 0;
  const ret = -d * (q[2].cena - q[1].cena) / A;
  if (!(ret >= 0.382 && ret <= 0.886)) return 0;
  if (pelna && !(d * (q[3].cena - q[1].cena) > 0)) return 0;
  return d;
}
export function celC(q) {                            // C = A albo 1,618·A od końca B
  const d = q[0].typ === 1 ? -1 : 1, A = Math.abs(q[1].cena - q[0].cena);
  const x = q[2].cena + d * A, y = q[2].cena + d * 1.618 * A;
  return [Math.min(x, y), Math.max(x, y)];
}
// Stan fal na świecy e (tylko punkty zygzaka znane do e + śledzone ekstremum „w trakcie”).
// Pierwszeństwo: struktura w trakcie (fala 5 / fala C trwa), potem pełna z najświeższym końcem.
export function elliott(ctx, e) {
  const zz = ctx.zz, B = ctx.B;
  const k = przedOrRowneZnany(zz, e);
  if (k < 0) return { impuls: null, korekta: null };
  const pi = zz.provI[e];
  const X = pi > zz[k].i ? { i: pi, cena: zz.provTyp[e] === 1 ? B.h[pi] : B.l[pi], typ: zz.provTyp[e], wTrakcie: true } : null;
  const pkt = (p, et) => ({ i: p.i, cena: p.cena, etykieta: et });
  let impuls = null, korekta = null;
  if (X && k >= 4) {
    const q = zz.slice(k - 4, k + 1), kier = regulyImpulsu(q, false);
    if (kier) impuls = { kier, punkty: [...q.map((p, j) => pkt(p, String(j))), { i: X.i, cena: X.cena, etykieta: '5', wTrakcie: true }],
      pelny: false, cel5: celPiatej(q), znany: q[4].znany };
  }
  for (let m = k; !impuls && m >= Math.max(5, k - 4); m--) {     // pełny impuls widoczny także w trakcie korekty ABC po nim
    const q = zz.slice(m - 5, m + 1), kier = regulyImpulsu(q, true);
    if (kier) impuls = { kier, punkty: q.map((p, j) => pkt(p, String(j))), pelny: true, cel5: null, znany: q[5].znany };
  }
  if (X && k >= 2) {
    const q = zz.slice(k - 2, k + 1), kier = regulyKorekty(q, false);
    if (kier) korekta = { kier, punkty: [pkt(q[0], '0'), pkt(q[1], 'A'), pkt(q[2], 'B'), { i: X.i, cena: X.cena, etykieta: 'C', wTrakcie: true }],
      pelna: false, celC: celC(q), znany: q[2].znany };
  }
  for (let m = k; !korekta && m >= Math.max(3, k - 2); m--) {
    const q = zz.slice(m - 3, m + 1), kier = regulyKorekty(q, true);
    if (kier) korekta = { kier, punkty: [pkt(q[0], '0'), pkt(q[1], 'A'), pkt(q[2], 'B'), pkt(q[3], 'C')], pelna: true, celC: celC(q), znany: q[3].znany };
  }
  return { impuls, korekta };
}

// ---------- kontekst i stan na świecy e ----------
export function kontekst(B, tf) {
  const tfms = TF[tf].ms, A = atr(B), R = rsi(B.c), V = cvd(B), piv = pivoty(B);
  return {
    B, tf, tfms, A, R, V, piv,
    fvg: fvgi(B, A), ob: obs(B, piv), crt: crty(B, tfms, TF[tf].htf, A),
    dywRsi: dywergencje(B, piv, R), dywCvd: dywergencje(B, piv, V),
    agr: agregaty(B), maxH: tablica(B.h, Math.max), minL: tablica(B.l, Math.min),
    zz: zigzag(B, A), Vp: cvdKontrakty(B),
  };
}
function aktywne(lista, e, okno) {                   // elementy znane do e, jeszcze nie zakończone, nie starsze niż okno
  const out = [];
  for (let a = przedOrRowneZnany(lista, e); a >= 0; a--) {
    const z = lista[a];
    if (z.znany < e - okno) break;
    if ((z.koniec < 0 || z.koniec > e) && e <= z.wygasa) out.push(z);
  }
  return out;
}
function przedOrRowneZnany(lista, e) {
  let lo = 0, hi = lista.length - 1, ans = -1;
  while (lo <= hi) { const m = (lo + hi) >> 1; if (lista[m].znany <= e) { ans = m; lo = m + 1; } else hi = m - 1; }
  return ans;
}
function swiezaDyw(lista, e) {
  const a = przedOrRowneZnany(lista, e);
  return a >= 0 && lista[a].znany >= e - P.dywSwieze ? lista[a] : null;
}
export function stan(ctx, e) {
  const { B, A } = ctx;
  const fvg = aktywne(ctx.fvg, e, P.fvgWiek), ob = aktywne(ctx.ob, e, P.obWiek);
  const crtA = aktywne(ctx.crt, e, 400);
  const crtOst = ctx.crt[przedOrRowneZnany(ctx.crt, e)] || null;
  return {
    e, fibo: fibo(B, e, A), fvg, ob, crt: crtA[0] || null, crtOstatni: crtOst,
    plyn: plynnosc(ctx, e), dywRsi: swiezaDyw(ctx.dywRsi, e), dywCvd: swiezaDyw(ctx.dywCvd, e),
    elliott: elliott(ctx, e), przeplyw: przeplyw(B, e),
  };
}
export function cechy(ctx, e, st, wyr) {
  const { B, A, R } = ctx, c = B.c[e], f = new Float64Array(CECHY.length);
  const sd = sdOkna(B.c, e), cl = (v, a) => Math.max(-a, Math.min(a, v));
  f[0] = wyr ? cl(wyr.srednia / 4, 2) : 0;
  f[1] = st.dywRsi ? st.dywRsi.kier : 0;
  f[2] = st.dywCvd ? st.dywCvd.kier : 0;
  if (st.fibo) {
    if (c >= st.fibo.ote[0] && c <= st.fibo.ote[1]) f[3] = st.fibo.kier;
    if (c >= st.fibo.gp[0] && c <= st.fibo.gp[1]) f[4] = st.fibo.kier;
  }
  for (const z of st.fvg) if (c >= z.dol && c <= z.gora) f[5] += z.kier;
  for (const z of st.ob) if (c >= z.dol && c <= z.gora) f[6] += z.kier;
  f[5] = Math.sign(f[5]); f[6] = Math.sign(f[6]);
  f[7] = st.crt ? st.crt.kier : 0;
  f[8] = Number.isFinite(R[e]) ? (R[e] - 50) / 50 : 0;
  f[9] = e >= P.H && sd > 0 ? cl(Math.log(c / B.c[e - P.H]) / (sd * Math.sqrt(P.H)), 3) / 3 : 0;
  let najbl = null, dmin = 2 * A[e];
  const pl = st.plyn;
  for (const p of [pl.pdh, pl.pdl, pl.pwh, pl.pwl, ...pl.eqh.map(q => q.cena), ...pl.eql.map(q => q.cena)]) {
    if (p == null) continue;
    const d = Math.abs(p - c);
    if (d <= dmin && d > 0) { dmin = d; najbl = p; }
  }
  f[10] = najbl == null ? 0 : Math.sign(najbl - c);
  if (e >= 20) {
    let m = 0, q = 0;
    for (let j = e - 19; j <= e; j++) { m += B.v[j]; q += B.v[j] * B.v[j]; }
    m /= 20;
    const s = Math.sqrt(Math.max(q / 20 - m * m, 0));
    f[11] = s > 0 ? cl((B.v[e] - m) / s, 3) / 3 * Math.sign(c - B.o[e]) : 0;
  }
  const el = st.elliott;
  if (el) {
    let ev = 0;
    if (el.korekta && el.korekta.pelna && el.korekta.znany >= e - P.dywSwieze) ev -= el.korekta.kier;  // korekta w dół za nami → +1
    if (el.impuls && !el.impuls.pelny) ev += el.impuls.kier;                                          // fale 1–4 w górę → fala 5 w górę
    f[12] = Math.sign(ev);
  }
  const pr = st.przeplyw;
  if (pr) { f[13] = pr.spot ?? 0; f[14] = pr.perp ?? 0; f[15] = pr.roznica ?? 0; }
  return f;
}
export function werdykt(f, model) {
  if (!model) return null;
  let z = model.w0;
  const n = Math.min(model.w.length, f.length);       // stary model (12 wag): brakujące wagi = 0
  for (let i = 0; i < n; i++) z += model.w[i] * f[i];
  return 1 / (1 + Math.exp(-z));
}

// ---------- pełna analiza ostatniej zamkniętej świecy (dla strony) ----------
export function analiza(B, tf, { lib = null, model = null } = {}) {
  const ctx = kontekst(B, tf), e = B.n - 1, st = stan(ctx, e);
  const wyr = lib ? wyrocznia(B, e, lib) : null;
  const f = cechy(ctx, e, st, wyr);
  return {
    ctx, e, st, wyr, cechy: f, p: werdykt(f, model),
    profil: profil(B, Math.max(0, e - P.profilOkno + 1), e),
  };
}
