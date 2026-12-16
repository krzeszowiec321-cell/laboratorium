// Testy wspólnego silnika mapy (docs/mapa/silnik.js). Czysty Node, bez bibliotek: node mapa/test_silnik.mjs
import fs from 'fs';
import * as S from '../docs/mapa/silnik.js';

let bledy = 0, testy = 0;
const ok = (warunek, opis) => { testy++; if (!warunek) { bledy++; console.log('BŁĄD:', opis); } };
const blisko = (a, b, tol = 1e-9) => Math.abs(a - b) <= tol * Math.max(1, Math.abs(a), Math.abs(b));
const T0 = Date.UTC(2024, 0, 1), GODZ = 3600000, KW = 900000;
const zrob = (sw, tfms = GODZ, t0 = T0) => S.bary(sw.map(([o, h, l, c], i) => [t0 + i * tfms, o, h, l, c, 10, 5]));
function losowe(n, ziarno = 7, tfms = 4 * GODZ) {
  let s = ziarno, p = 10000;
  const rnd = () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
  const w = [];
  for (let i = 0; i < n; i++) {
    const o = p, c = o * Math.exp((rnd() - 0.5) * 0.03), h = Math.max(o, c) * (1 + rnd() * 0.01), l = Math.min(o, c) * (1 - rnd() * 0.01), v = 50 + rnd() * 100;
    w.push([T0 + i * tfms, o, h, l, c, v, v * rnd()]);
    p = c;
  }
  return S.bary(w);
}
const plaskie = n => Array.from({ length: n }, () => [100, 101, 99, 100]);

// ATR i RSI
{
  const B = zrob(plaskie(30)), A = S.atr(B);
  ok(Number.isNaN(A[12]) && blisko(A[13], 2) && blisko(A[29], 2), 'ATR stałego zakresu = 2 od świecy 14');
  const w = [[100, 105, 98, 103], [103, 104, 99, 100], [100, 108, 100, 107]];
  const B2 = zrob([...w, ...plaskie(15)]), A2 = S.atr(B2);
  const tr = [7, 5, 8, ...Array(15).fill(0)].map((x, i) => i < 3 ? x : i === 3 ? Math.max(2, Math.abs(101 - 107), Math.abs(99 - 107)) : 2);
  const ref13 = tr.slice(0, 14).reduce((s, x) => s + x, 0) / 14;
  ok(blisko(A2[13], ref13) && blisko(A2[14], (ref13 * 13 + tr[14]) / 14), 'ATR: średnia z 14 TR, potem średnia Wildera');
  const rosn = Float64Array.from({ length: 20 }, (_, i) => 100 + i), mal = Float64Array.from({ length: 20 }, (_, i) => 100 - i);
  const nap = Float64Array.from({ length: 20 }, (_, i) => 100 + (i % 2));
  ok(Number.isNaN(S.rsi(rosn)[13]) && S.rsi(rosn)[14] === 100 && S.rsi(mal)[14] === 0, 'RSI: same wzrosty 100, same spadki 0');
  ok(blisko(S.rsi(nap)[14], 50), 'RSI: na przemian +1/−1 → 50');
}

// FVG
{
  const sw = [...plaskie(20), [100, 101, 99, 100], [100, 110, 100, 109], [109, 112, 104, 111], [111, 113, 108, 112], [112, 112, 103, 105], [105, 106, 100, 101]];
  const B = zrob(sw), f = S.fvgi(B, S.atr(B)).find(z => z.kier === 1);
  ok(f && f.i === 22 && f.gora === 104 && f.dol === 101 && f.dotk === 24 && f.koniec === 25, 'FVG wzrostowe: strefa 101–104, dotknięcie na 24, wypełnienie na 25');
}

// Order block
{
  const sw = [...plaskie(20)];
  for (const c of [102, 104, 106, 108, 109]) sw.push([sw[sw.length - 1][3], c + 1, sw[sw.length - 1][3] - 1, c]);
  sw.push([109, 112, 108, 110]);
  for (const [o, c] of [[110, 107], [107, 105], [105, 104], [104, 103], [103, 102]]) sw.push([o, o + 0.5, c - 0.5, c]);
  sw.push([102, 104.5, 101.5, 104], [104, 104.5, 102, 103], [103, 113.5, 102.5, 113]);
  const B = zrob(sw), ob = S.obs(B, S.pivoty(B)).filter(z => z.kier === 1);
  ok(ob.length === 1 && ob[0].i === 32 && ob[0].bos === 33 && ob[0].gora === 104.5 && ob[0].dol === 102, 'OB wzrostowy: ostatnia spadkowa świeca (32) przed wybiciem szczytu (33)');
}

// CRT (świece 15 min, zakres 1 godz.)
{
  const sw = [[100, 105, 99, 102], [102, 103, 96, 97], [97, 101, 95, 100], [100, 102, 98, 101],
    [101, 102, 94, 96], [96, 97, 93, 94], [94, 98, 93.5, 97], [97, 99, 96, 98], [98, 106, 97, 105]];
  const B = zrob(sw, KW), c = S.crty(B, KW, '1h');
  ok(c.length === 1 && c[0].kier === 1 && c[0].cel === 105 && c[0].stop === 93 && c[0].wejscie === 98 && c[0].znany === 7 && c[0].wynik === 1 && c[0].koniec === 8,
    'CRT wzrostowe: wybicie dołka godziny i powrót, cel 105 osiągnięty na 8');
  const A = new Float64Array(B.n).fill(30);
  ok(S.crty(B, KW, '1h', A).length === 0, 'CRT: filtr ryzyka < 0,2 ATR');
  ok(S.kubel(Date.UTC(2024, 0, 1), '1w') === S.kubel(Date.UTC(2023, 11, 31), '1w') + 1 && S.koniecKubla(S.kubel(Date.UTC(2024, 0, 3), '1w') - 1, '1w') === Date.UTC(2024, 0, 1),
    'Tydzień zaczyna się w poniedziałek 00:00 UTC');
}

// Fibonacci
{
  const sw = [];
  for (let i = 0; i <= 50; i++) { const c = 100 + i * 2; sw.push([c, c + 0.5, c - 0.5, c]); }
  for (let i = 51; i < 60; i++) { const c = 200 - (i - 50) * 2; sw.push([c, c + 0.5, c - 0.5, c]); }
  const B = zrob(sw), f = S.fibo(B, 59, S.atr(B));
  ok(f && f.kier === 1 && f.iStart === 0 && f.iKoniec === 50 && blisko(f.H, 200.5) && blisko(f.L, 99.5), 'Fibo: noga 99,5 → 200,5');
  ok(f && blisko(f.gp[0], 200.5 - 0.65 * 101) && blisko(f.gp[1], 200.5 - 0.618 * 101) && blisko(f.ote[0], 200.5 - 0.79 * 101) && blisko(f.ote[1], 200.5 - 0.62 * 101) && blisko(f.slodki, 200.5 - 0.705 * 101),
    'Fibo: golden pocket, OTE i 0,705');
}

// Biblioteka i wyrocznia
{
  const B = losowe(800), konce = [];
  for (let e = 40; e < 600; e++) konce.push(e);
  const kod = S.kodujBiblioteke(B, konce), lib = S.biblioteka(kod.buf, kod.n);
  ok(kod.n === konce.length && lib.n === kod.n && kod.buf.byteLength === kod.n * (S.P.L + 3 * S.P.H + 4), 'Biblioteka: liczba okien i rozmiar');
  let maxX = 0, maxY = 0;
  for (let i = 0; i < 50; i++) {
    const e = konce[i], f = S.cechyOkna(B.c, e);
    for (let j = 0; j < S.P.L; j++) if (Math.abs(f.x[j]) < 4) maxX = Math.max(maxX, Math.abs(lib.X[i * S.P.L + j] - f.x[j]));
    for (let k = 1; k <= S.P.H; k++) { const y = Math.log(B.c[e + k] / B.c[e]) / f.sd; if (Math.abs(y) < 15) maxY = Math.max(maxY, Math.abs(lib.Y[i * 3 * S.P.H + k - 1] - y)); }
    if (lib.t[i] !== Math.round(B.t[e] / 60000)) maxX = 99;
  }
  ok(maxX <= 0.5 / S.SKALA.x + 1e-6 && maxY <= 0.5 / S.SKALA.y + 1e-6, `Biblioteka: kodowanie odwracalne (błąd X ${maxX.toFixed(4)}, Y ${maxY.toFixed(4)})`);
  const w = S.wyrocznia(B, 700, lib), H = S.P.H;
  ok(w && w.n === S.P.K && w.sciezka.length === H + 1 && w.sciezka[0] === B.c[700] && w.duchy.length === H && w.stozek.length === H + 1, 'Wyrocznia: kształt wyniku');
  ok(w && w.duchy.every(d => d.h >= Math.max(d.o, d.c) - 1e-9 && d.l <= Math.min(d.o, d.c) + 1e-9), 'Wyrocznia: świece-duchy mają poprawne knoty');
  const s = w && w.stozek[H];
  ok(s && s.lo80 < s.lo50 && s.lo50 < w.c0 && w.c0 < s.hi50 && s.hi50 < s.hi80, 'Wyrocznia: stożek 80% szerszy niż 50%');
  const wx = S.wyrocznia(B, 700, lib, { wyklucz: [0, 4e9] });
  ok(wx === null, 'Wyrocznia: wykluczenie wszystkich okien → brak prognozy');
  ok(blisko(S.werdykt(new Float64Array(S.CECHY.length), { w0: 0, w: Array(S.CECHY.length).fill(0) }), 0.5) && blisko(S.werdykt(new Float64Array(S.CECHY.length), { w0: 1, w: Array(S.CECHY.length).fill(0) }), 1 / (1 + Math.exp(-1))), 'Werdykt: funkcja logistyczna');
}

// Brak podglądania przyszłości: stan i cechy na świecy e są takie same, gdy dane kończą się na e
{
  let B, tf = '4h';
  if (fs.existsSync('/tmp/mapa_hist/4h.f64')) {
    const buf = fs.readFileSync('/tmp/mapa_hist/4h.f64');
    B = S.zPlaskich(new Float64Array(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength)));
    console.log('test przyszłości: dane BTC 4h,', B.n, 'świec');
  } else { B = losowe(3000); console.log('test przyszłości: dane syntetyczne,', B.n, 'świec'); }
  const konce = [];
  for (let e = 40; e < Math.min(B.n - 20, 2000); e += 2) konce.push(e);
  const kod = S.kodujBiblioteke(B, konce), lib = S.biblioteka(kod.buf, kod.n);
  const pelny = S.kontekst(B, tf);
  let rozne = 0, spr = 0;
  for (let q = 0; q < 40; q++) {
    const e = 250 + Math.floor((B.n - 260) * q / 39);
    const sub = S.wytnij(B, 0, e + 1), ctx = S.kontekst(sub, tf);
    const s1 = S.stan(pelny, e), s2 = S.stan(ctx, e);
    const f1 = S.cechy(pelny, e, s1, S.wyrocznia(B, e, lib)), f2 = S.cechy(ctx, e, s2, S.wyrocznia(sub, e, lib));
    const klucz = s => JSON.stringify({
      fibo: s.fibo && [s.fibo.kier, s.fibo.iStart, s.fibo.iKoniec], fvg: s.fvg.map(z => z.i), ob: s.ob.map(z => [z.i, z.bos]),
      crt: s.crt && [s.crt.kier, s.crt.znany], plyn: s.plyn, dr: s.dywRsi && s.dywRsi.znany, dc: s.dywCvd && s.dywCvd.znany,
    });
    spr++;
    if (klucz(s1) !== klucz(s2) || f1.some((v, i) => !blisko(v, f2[i], 1e-12))) { rozne++; if (rozne <= 3) console.log('różnica na e =', e, Array.from(f1), Array.from(f2)); }
  }
  ok(rozne === 0, `Brak podglądania przyszłości (${spr} świec sprawdzonych, różnic: ${rozne})`);
}

console.log(`${testy - bledy}/${testy} testów OK`);
process.exit(bledy ? 1 : 0);
