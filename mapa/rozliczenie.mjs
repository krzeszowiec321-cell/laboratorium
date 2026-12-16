// Rozliczenie wyroczni na żywo (co 30 min w cyklu laboratorium). Zawsze kończy się kodem 0.
// 1) pobiera zamknięte świece BTCUSDT (Binance) dla 15m/1h/4h/1d i zapisuje je dla strony (zapas, gdy przeglądarka nie dosięgnie Binance),
// 2) zapisuje prognozę wyroczni i werdyktu dla ostatniej zamkniętej świecy,
// 3) rozlicza prognozy, których 16 świec już minęło.
// Próba bez sieci: node mapa/rozliczenie.mjs --lokalnie <katalog z .f64> --teraz 2024-06-01T00:00:00Z --wyjscie /tmp/x
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import * as S from '../docs/mapa/silnik.js';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const arg = k => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : null; };
const LOKALNIE = arg('--lokalnie'), TERAZ = arg('--teraz') ? Date.parse(arg('--teraz')) : Date.now();
const WYJ = arg('--wyjscie') || ROOT;
const DANE_REPO = path.join(ROOT, 'docs/data/mapa');           // biblioteka i model (zawsze z repo)
const DANE = path.join(WYJ, 'docs/data/mapa'), PROG = path.join(WYJ, 'results/mapa_prognozy.jsonl');
const TFS = ['15m', '1h', '4h', '1d'], H = S.P.H, LIMIT = 1000;
const ZRODLA = [
  ['data-api.binance.vision', tf => `https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=${tf}&limit=${LIMIT}`],
  ['api.binance.us', tf => `https://api.binance.us/api/v3/klines?symbol=BTCUSDT&interval=${tf}&limit=${LIMIT}`],
];
const r = (x, d = 2) => (x == null || !Number.isFinite(x)) ? null : Math.round(x * 10 ** d) / 10 ** d;

async function pobierz(tf) {
  if (LOKALNIE) {
    const buf = fs.readFileSync(path.join(LOKALNIE, `${tf}.f64`));
    const f = new Float64Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength)), w = [];
    for (let i = 0; i < f.length / 7; i++) if (f[i * 7] + S.TF[tf].ms <= TERAZ) w.push(Array.from(f.subarray(i * 7, i * 7 + 7)));
    return { zrodlo: 'lokalnie', swiece: w.slice(-LIMIT) };
  }
  for (const [zrodlo, url] of ZRODLA) {
    try {
      const ctl = new AbortController(), tm = setTimeout(() => ctl.abort(), 8000);
      const odp = await fetch(url(tf), { signal: ctl.signal });
      clearTimeout(tm);
      if (!odp.ok) throw new Error(`HTTP ${odp.status}`);
      const j = await odp.json();
      if (!Array.isArray(j) || !j.length) throw new Error('pusta odpowiedź');
      const swiece = j.filter(k => k[6] < TERAZ).map(k => [k[0], +k[1], +k[2], +k[3], +k[4], +k[5], +k[9]]);
      return { zrodlo, swiece };
    } catch (e) { console.log(`${tf}: ${zrodlo} nie odpowiada (${e.message})`); }
  }
  return null;
}

// kontrakty wieczyste Binance (przepływ spot vs kontrakty); z GitHuba fapi bywa zablokowane (HTTP 451) — wtedy werdykt bez przepływu
async function pobierzKontrakty(tf) {
  if (LOKALNIE) {
    const plik = path.join(LOKALNIE, `perp_${tf}.f64`);
    if (!fs.existsSync(plik)) return null;
    const buf = fs.readFileSync(plik);
    const f = new Float64Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength)), w = [];
    for (let i = 0; i < f.length / 7; i++) if (f[i * 7] + S.TF[tf].ms <= TERAZ) w.push(Array.from(f.subarray(i * 7, i * 7 + 7)));
    return w.slice(-LIMIT);
  }
  try {
    const ctl = new AbortController(), tm = setTimeout(() => ctl.abort(), 8000);
    const odp = await fetch(`https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT&interval=${tf}&limit=${LIMIT}`, { signal: ctl.signal });
    clearTimeout(tm);
    if (!odp.ok) throw new Error(`HTTP ${odp.status}`);
    const j = await odp.json();
    if (!Array.isArray(j) || !j.length) throw new Error('pusta odpowiedź');
    return j.filter(k => k[6] < TERAZ).map(k => [k[0], +k[1], +k[2], +k[3], +k[4], +k[5], +k[9]]);
  } catch (e) { console.log(`${tf}: kontrakty niedostępne (${e.message}) — werdykt bez przepływu`); return null; }
}

function wczytajModel() {
  try {
    const st = JSON.parse(fs.readFileSync(path.join(DANE_REPO, 'statystyki.json'), 'utf8'));
    const model = JSON.parse(fs.readFileSync(path.join(DANE_REPO, 'model.json'), 'utf8'));
    return { st, model };
  } catch { return { st: null, model: null }; }
}
function wczytajBiblioteke(st, tf) {
  try {
    const m = st.tf[tf].biblioteka, buf = fs.readFileSync(path.join(DANE_REPO, m.plik));
    return S.biblioteka(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength), m.n, m.L, m.H);
  } catch { return null; }
}
function wczytajPrognozy() {
  if (!fs.existsSync(PROG)) return [];
  return fs.readFileSync(PROG, 'utf8').split('\n').filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean);
}

async function main() {
  const { st, model } = wczytajModel();
  const [dane, kontr] = await Promise.all([Promise.all(TFS.map(pobierz)), Promise.all(TFS.map(pobierzKontrakty))]);
  if (!dane.some(d => d && d.swiece.length)) { console.log('Brak świeżych danych — nic nie zapisuję.'); return; }
  fs.mkdirSync(DANE, { recursive: true });
  fs.mkdirSync(path.dirname(PROG), { recursive: true });
  const prognozy = wczytajPrognozy(), teraz = new Date(TERAZ).toISOString();
  const zapisane = new Set(prognozy.map(p => `${p.tf}|${p.t}`));
  const ostatnieT = {};
  for (let k = 0; k < TFS.length; k++) {
    const tf = TFS[k], d = dane[k];
    if (!d || d.swiece.length < 300) { console.log(`${tf}: za mało świec, pomijam`); continue; }
    fs.writeFileSync(path.join(DANE, `swiece_${tf}.json`), JSON.stringify({ tf, zrodlo: d.zrodlo, aktualizacja: teraz, swiece: d.swiece }));
    const B = S.bary(d.swiece), e = B.n - 1, tfms = S.TF[tf].ms;
    if (kontr[k]) S.dolaczKontrakty(B, kontr[k]);
    ostatnieT[tf] = { t: B.t[e], zamkniecia: new Map(d.swiece.map(w => [w[0], w[4]])), od: B.t[0] };
    const lib = st ? wczytajBiblioteke(st, tf) : null;
    const an = S.analiza(B, tf, { lib, model: model && model.tf ? model.tf[tf] : null });
    if (an.wyr && !zapisane.has(`${tf}|${B.t[e]}`)) {
      const s = an.wyr.stozek[H];
      prognozy.push({ tf, t: B.t[e], c0: B.c[e], sd: r(an.wyr.sd, 6), p: an.p == null ? null : r(an.p, 4), kier_wyr: Math.sign(an.wyr.sciezka[H] - an.wyr.c0),
        cel_wyr: r(an.wyr.sciezka[H]), lo80: r(s.lo80), hi80: r(s.hi80), lo50: r(s.lo50), hi50: r(s.hi50), zrodlo: d.zrodlo,
        przeplyw: !!(kontr[k] && an.st.przeplyw && an.st.przeplyw.perp != null), zapisano: teraz });
      console.log(`${tf}: prognoza na ${new Date(B.t[e] + (H + 1) * tfms).toISOString()} zapisana (p = ${an.p == null ? '—' : an.p.toFixed(3)})`);
    }
  }
  // rozliczenie dojrzałych prognoz
  let rozl = 0;
  for (const p of prognozy) {
    if (p.c16 != null || p.brak_danych || !ostatnieT[p.tf]) continue;
    const o = ostatnieT[p.tf], tt = p.t + H * S.TF[p.tf].ms;
    if (tt > o.t) continue;
    const c16 = o.zamkniecia.get(tt);
    if (c16 == null) { if (tt < o.od) p.brak_danych = true; continue; }
    p.c16 = c16;
    p.trafny_wyr = p.kier_wyr === 0 ? null : Math.sign(c16 - p.c0) === p.kier_wyr;
    p.trafny_p = p.p == null ? null : (p.p > 0.5) === (c16 > p.c0);
    p.w80 = c16 >= p.lo80 && c16 <= p.hi80;
    p.w50 = c16 >= p.lo50 && c16 <= p.hi50;
    p.rozliczono = teraz;
    rozl++;
  }
  prognozy.sort((a, b) => a.t - b.t || a.tf.localeCompare(b.tf));
  fs.writeFileSync(PROG, prognozy.map(p => JSON.stringify(p)).join('\n') + '\n');
  const wynik = { aktualizacja: teraz, tf: {} };
  for (const tf of TFS) {
    const wszystkie = prognozy.filter(p => p.tf === tf), roz = wszystkie.filter(p => p.c16 != null);
    const udzial = (arr, f) => arr.length ? r(arr.filter(f).length / arr.length, 4) : null;
    const zKier = roz.filter(p => p.trafny_wyr != null), zP = roz.filter(p => p.trafny_p != null);
    wynik.tf[tf] = {
      n: roz.length, czeka: wszystkie.filter(p => p.c16 == null && !p.brak_danych).length, od: wszystkie.length ? new Date(wszystkie[0].t).toISOString() : null,
      trafny_wyr: udzial(zKier, p => p.trafny_wyr), n_wyr: zKier.length, trafny_p: udzial(zP, p => p.trafny_p), n_p: zP.length,
      w80: udzial(roz, p => p.w80), w50: udzial(roz, p => p.w50), ostatnie: wszystkie.slice(-30),
    };
  }
  fs.writeFileSync(path.join(DANE, 'rozliczenie.json'), JSON.stringify(wynik));
  console.log(`Rozliczono ${rozl} prognoz; razem ${prognozy.length} w dzienniku.`);
}

main().catch(e => console.log('Rozliczenie mapy: błąd —', e && e.message)).finally(() => { process.exitCode = 0; });
