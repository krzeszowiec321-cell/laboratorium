/* Panel laboratorium strategii.
   Czyta ./data/*.json (względne adresy), odświeża co 5 minut, rysuje wykresy jako SVG.
   Bez frameworków i bez kroku budowania. Każdy tekst z JSON przechodzi przez esc(). */
(() => {
  'use strict';

  /* =====================================================================
     Stałe i słowniki
     ===================================================================== */

  const FILES = ['status', 'activity', 'runs', 'leaderboard', 'nowosci', 'queue', 'blocks', 'digest', 'finalists', 'shadow', 'portfolio'];
  const OBJECT_FILES = new Set(['status', 'portfolio']);
  const REFRESH_MS = 5 * 60 * 1000;
  const TICK_MS = 20 * 1000;
  const MINUS = '−';
  const NNBSP = ' ';   // wąska twarda spacja: separator tysięcy
  const NBSP = ' ';
  const TRAIN_END_IDX = 2020 * 12 + 11;   // grudzień 2020
  const VALID_START_IDX = 2021 * 12;      // styczeń 2021
  const VALID_END_IDX = 2024 * 12 + 11;   // grudzień 2024
  const HOLDOUT_START_IDX = 2025 * 12;    // styczeń 2025: na wykresach znalezisk nigdy nie pokazujemy

  const VERDICTS = {
    'mocny kandydat': { rank: 5, cls: 'v5', desc: 'Przeszła wszystkie 11 testów, także poprawkę na liczbę sprawdzonych pomysłów. Najlepsze, co da się znaleźć w danych historycznych.' },
    'kandydat': { rank: 4, cls: 'v4', desc: 'Przeszła 10 głównych testów (c1–c10), ale po poprawce na liczbę prób (c11) wynik nie jest jeszcze pewny.' },
    'obiecująca': { rank: 3, cls: 'v3', desc: 'Przeszła podstawy, plateau i koszty ×2 oraz co najmniej 8 z 10 głównych testów. Warto ją badać dalej.' },
    'słaba': { rank: 2, cls: 'v2', desc: 'Przeszła podstawy (c1–c3), ale oblała kilka testów odporności. Bardziej przypadek niż przewaga.' },
    'odrzucona': { rank: 1, cls: 'v1', desc: 'Nie przeszła podstaw: za mało transakcji, brak zysku po kosztach albo za mało lat na plusie.' },
    'brak danych': { rank: 0, cls: 'v0', desc: 'Nie było danych dla tego rynku, więc testu nie przeprowadzono.' },
    'błąd': { rank: -1, cls: 'verr', desc: 'Test przerwał błąd programu. Koordynator powinien to sprawdzić.' },
  };
  const VERDICT_ORDER = ['mocny kandydat', 'kandydat', 'obiecująca', 'słaba', 'odrzucona', 'brak danych', 'błąd'];

  const CRIT = [
    ['c1', 'liczba transakcji', 'Transakcji jest dość, żeby wynik nie był przypadkiem: co najmniej 60 w TRAIN i 30 w VALID (na świecach dziennych 40 i 20).'],
    ['c2', 'R/transakcję w TRAIN i VALID', 'Średni wynik po kosztach to co najmniej +0,05 R na transakcję, osobno w TRAIN i w VALID.'],
    ['c3', 'lata na plusie', 'Co najmniej 60% lat kończy się zyskiem, więc wynik nie pochodzi z jednego szczęśliwego roku.'],
    ['c4', 'plateau parametrów', 'Sąsiednie ustawienia parametrów też zarabiają (co najmniej 60% sąsiadów na plusie, na krypto 70%), więc to nie jest trafienie jednej liczby.'],
    ['c5', 'koszty ×2', 'Przy podwójnej prowizji i podwójnym poślizgu strategia nadal zarabia w TRAIN i w VALID.'],
    ['c6', 'rynek kontrolny', 'Ta sama strategia zarabia na podobnym rynku kontrolnym (np. ETH dla BTC); bez jego danych wszystkie 4 części historii muszą być na plusie.'],
    ['c7', 'PBO (ryzyko przeuczenia)', 'Ryzyko, że najlepsze ustawienia wygrały tylko dzięki dopasowaniu do szumu, wynosi najwyżej 30% (PBO najwyżej 0,3).'],
    ['c8', 'istotność', 'Wynik jest istotny statystycznie (t co najmniej 2), a w VALID daje co najmniej 8 R rocznie (na świecach dziennych 4 R).'],
    ['c9', 'lepsze od losowych wejść', 'Wejścia strategii wypadają wyraźnie lepiej niż losowe wejścia z tym samym kierunkiem, czasem trzymania i ryzykiem (p najwyżej 0,05).'],
    ['c10', 'koszty MEXC', 'Strategia zarabia też przy kosztach giełdy MEXC (prowizja taker 0,04%), w TRAIN i w VALID.'],
    ['c11', 'deflowany Sharpe (poprawka na liczbę prób)', 'Wynik broni się po poprawce na to, ile pomysłów laboratorium już sprawdziło. Im więcej prób, tym łatwiej o przypadkowy sukces (próg 0,95).'],
  ];
  const CRIT_BY_ID = Object.fromEntries(CRIT.map((c) => [c[0], c]));
  const CRIT_GROUPS = [['c1', 'c2', 'c3'], ['c4', 'c5', 'c6', 'c7', 'c8', 'c9', 'c10'], ['c11']];

  // progi protokołu (wersja z 2026-12-14); "D" = świece dzienne
  const PROTO = {
    minTrain: { H: 60, D: 40 }, minValid: { H: 30, D: 20 },
    validRPerYear: { H: 8, D: 4 },
  };

  const MARKET_NAMES = {
    BTCUSDT: 'Bitcoin', ETHUSDT: 'Ethereum', SOLUSDT: 'Solana',
    XAUUSD: 'złoto', XAGUSD: 'srebro', US100: 'Nasdaq 100', US500: 'S&P 500', GER40: 'DAX',
  };
  const AUTHORS = {
    koordynator: 'koordynator (AI)', 'agent-analityk': 'agent-analityk (AI)', 'agent-komisja': 'komisja agentów (AI)',
    generator: 'generator', uzytkownik: 'Ty', 'użytkownik': 'Ty', test: 'test systemu',
  };
  const SIDES = { long: 'tylko long', short: 'tylko short', both: 'long i short' };
  const TF_NAMES = { '1h': 'świece 1h', '4h': 'świece 4h', '1D': 'świece dzienne', D: 'świece dzienne' };
  const TF_ORDER = ['1h', '4h', '1D'];
  const EXIT_TAGS = { 'SL ATR': 'stop loss wg ATR', 'SL %': 'stop loss w %', 'TP R': 'take profit', trailing: 'stop kroczący', czas: 'limit czasu' };

  const PARAM_X = {
    sl_atr: ['Stop loss', 'w ATR, czyli średnich zakresach świecy', (v) => (+v ? `${num(v, 1)} × ATR` : 'brak')],
    sl_pct: ['Stop loss', 'w procentach ceny', (v) => fPct(v * 100, 1)],
    tp_r: ['Take profit', 'w wielokrotnościach ryzyka', (v) => (+v ? `${num(v, 1)} R` : 'brak')],
    trail_atr: ['Stop kroczący', 'w ATR', (v) => (+v ? `${num(v, 1)} × ATR` : 'brak')],
    hold: ['Limit czasu w pozycji', 'w świecach strategii', (v) => (+v ? pl(v, 'świeca', 'świece', 'świec') : 'bez limitu')],
    be_r: ['Stop przesuwany na cenę wejścia', 'po takim zysku', (v) => (+v ? `po ${num(v, 1)} R` : 'nie')],
  };
  const PNAME = {
    n: 'okres (liczba świec)', fast: 'szybka średnia', slow: 'wolna średnia', lo: 'próg wyprzedania', k: 'mnożnik',
    th: 'próg', mult: 'mnożnik', m: 'ważność (świece)', band: 'reżim', hour: 'godzina UTC', day: 'dzień tygodnia',
    mid: 'poziom środka', pct: 'odległość od szczytu', sig: 'linia sygnałowa',
  };

  const KIND_LABEL = {
    start: 'Start testu', wynik: 'Wynik', kandydat: 'Kandydat', obiecujaca: 'Obiecująca', generator: 'Generator',
    agent: 'Agent AI', blad: 'Błąd', holdout: 'HOLDOUT',
  };

  const FIN_STATUS = {
    'czeka na holdout': { cls: 'wait', desc: 'Czeka na jeden test na danych od 2025 r., których jeszcze nie widział.' },
    'holdout zaliczony': { cls: 'pass', desc: 'Zdał test na danych od 2025 r., których wcześniej nie widział.' },
    'holdout niezaliczony': { cls: 'fail', desc: 'Nie zdał testu na danych od 2025 r. Odpada; nie poprawiamy go pod te dane.' },
    'w teście w przód': { cls: 'pass', desc: 'Handluje „na papierze” na nowych danych, bez prawdziwych pieniędzy.' },
    'odrzucony': { cls: 'fail', desc: 'Odrzucony przez komisję albo po teście.' },
  };

  const MON_GEN = ['stycznia', 'lutego', 'marca', 'kwietnia', 'maja', 'czerwca', 'lipca', 'sierpnia', 'września', 'października', 'listopada', 'grudnia'];
  const MON_NOM = ['styczeń', 'luty', 'marzec', 'kwiecień', 'maj', 'czerwiec', 'lipiec', 'sierpień', 'wrzesień', 'październik', 'listopad', 'grudzień'];
  const MON_SHORT = ['sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru'];
  const WEEKDAYS = ['niedziela', 'poniedziałek', 'wtorek', 'środa', 'czwartek', 'piątek', 'sobota'];

  /* =====================================================================
     Stan
     ===================================================================== */

  const S = {
    data: Object.fromEntries(FILES.map((f) => [f, OBJECT_FILES.has(f) ? {} : []])),
    raw: {},
    err: {},
    everLoaded: new Set(),
    loadedOnce: false,
    lastFetch: null,
    fetching: false,
    open: new Set(),
    ui: { lbLimit: 8, novLimit: 6, feedLimit: 25, histLimit: 50, graveLimit: 10, hist: { verdict: '', market: '', tf: '', author: '' } },
    blockInfo: new Map(),
    lbIndex: new Map(),
  };

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  /* =====================================================================
     Formatowanie (polskie)
     ===================================================================== */

  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ESC[c]);
  const isNum = (x) => x !== null && x !== undefined && x !== '' && typeof x !== 'boolean' && Number.isFinite(Number(x));
  const arr = (x) => (Array.isArray(x) ? x : []);
  const obj = (x) => (x && typeof x === 'object' && !Array.isArray(x) ? x : {});

  function num(x, d = 0, sign = false) {
    if (!isNum(x)) return '–';
    const v = Number(x);
    let s = Math.abs(v).toFixed(d);
    const zero = Number(s) === 0;
    let [i, f] = s.split('.');
    if (i.length > 3) i = i.replace(/\B(?=(\d{3})+(?!\d))/g, NNBSP);
    s = f ? `${i},${f}` : i;
    if (!zero && v < 0) return MINUS + s;
    if (!zero && sign) return `+${s}`;
    return s;
  }
  const fR = (x, d = 2) => (isNum(x) ? `${num(x, d, true)}${NBSP}R` : '–');
  const fPct = (x, d = 1, sign = false) => (isNum(x) ? `${num(x, d, sign)}%` : '–');
  const neg = (x, s) => (isNum(x) && Number(x) < 0 ? `<span class="neg">${s}</span>` : s);

  function plural(n, one, few, many) {
    const a = Math.abs(Math.trunc(Number(n) || 0));
    if (a === 1 && Math.abs(Number(n)) === 1) return one;
    const d = a % 10;
    const h = a % 100;
    if (d >= 2 && d <= 4 && (h < 12 || h > 14)) return few;
    return many;
  }
  const pl = (n, one, few, many) => `${num(n)} ${plural(n, one, few, many)}`;
  const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

  function parseTs(v) {
    if (v === null || v === undefined || v === '') return null;
    if (typeof v === 'number') return new Date(v);
    let t = String(v).trim();
    if (/^\d{4}-\d{2}-\d{2}$/.test(t)) t += 'T00:00:00Z';
    else if (/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(t)) t = `${t.replace(' ', 'T')}Z`;
    const d = new Date(t);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  const pad2 = (n) => String(n).padStart(2, '0');
  const hm = (d) => `${d.getHours()}:${pad2(d.getMinutes())}`;
  const sameDay = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
  function dayLabel(d, now = new Date()) {
    const yest = new Date(now); yest.setDate(now.getDate() - 1);
    const tomo = new Date(now); tomo.setDate(now.getDate() + 1);
    if (sameDay(d, now)) return 'dziś';
    if (sameDay(d, yest)) return 'wczoraj';
    if (sameDay(d, tomo)) return 'jutro';
    return d.getFullYear() === now.getFullYear()
      ? `${d.getDate()} ${MON_GEN[d.getMonth()]}`
      : `${d.getDate()} ${MON_GEN[d.getMonth()]} ${d.getFullYear()}`;
  }
  const when = (d) => (d ? `${dayLabel(d)}, ${hm(d)}` : '–');
  const dateLong = (d) => (d ? `${d.getDate()} ${MON_GEN[d.getMonth()]} ${d.getFullYear()}` : '–');
  function dateShort(d) {
    if (!d) return '–';
    const y = d.getFullYear() === new Date().getFullYear() ? '' : ` ${d.getFullYear()}`;
    return `${d.getDate()} ${MON_SHORT[d.getMonth()]}${y}, ${hm(d)}`;
  }
  function dur(ms) {
    const m = Math.round(Math.abs(ms) / 60000);
    if (m < 1) return 'niecałą minutę';
    if (m < 60) return `${m}${NBSP}min`;
    const h = Math.floor(m / 60);
    const mm = m % 60;
    if (h < 24) return mm && h < 3 ? `${h}${NBSP}godz. ${mm}${NBSP}min` : `${h}${NBSP}godz.`;
    return pl(Math.floor(h / 24), 'dzień', 'dni', 'dni');
  }
  function ago(d, now = Date.now()) {
    const ms = now - d;
    if (ms < 0) return until(d, now);
    if (ms < 60000) return 'przed chwilą';
    return `${dur(ms)} temu`;
  }
  function until(d, now = Date.now()) {
    const ms = d - now;
    if (ms < 60000) return 'za chwilę';
    return `za ${dur(ms)}`;
  }
  function ym(s) {
    const m = /^(\d{4})-(\d{2})/.exec(String(s ?? ''));
    return m ? { y: +m[1], m: +m[2], idx: (+m[1]) * 12 + (+m[2] - 1) } : null;
  }
  const ymLabel = (idx) => `${MON_NOM[idx % 12]} ${Math.floor(idx / 12)}`;
  const isoToPl = (s) => String(s ?? '').replace(/(\d{4})-(\d{2})-(\d{2})/g, (_, y, m, d) => `${+d}.${m}.${y}`);

  const vmeta = (v) => VERDICTS[v] || { rank: 0, cls: 'v0', desc: 'Werdykt spoza słownika panelu.' };
  const vrank = (v) => vmeta(v).rank;
  const tfKey = (tf) => (tf === '1D' || tf === 'D' ? 'D' : 'H');
  const authorLabel = (a) => AUTHORS[a] || a || 'nieznany';
  const sideLabel = (s) => SIDES[s] || s || '';
  const tfLabel = (tf) => TF_NAMES[tf] || (tf ? `interwał ${tf}` : '');
  const lbId = (runId) => `lb-${String(runId ?? '').replace(/[^A-Za-z0-9_-]+/g, '-')}`;
  const avg = (...xs) => { const v = xs.filter(isNum).map(Number); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };

  /* =====================================================================
     Klocki i struktura strategii
     ===================================================================== */

  function buildBlockInfo() {
    S.blockInfo = new Map();
    for (const b of arr(S.data.blocks)) {
      if (!b || !b.name) continue;
      const desc = String(b.desc || '');
      const head = desc.split(':')[0].trim();
      const short = desc.includes(':') && head.length > 1 && head.length <= 38 ? head : String(b.name);
      S.blockInfo.set(String(b.name), { short, desc: desc || String(b.name), kind: b.kind });
    }
  }
  function lowerFirst(s) {
    if (!s || s.length < 2) return s;
    return /[a-ząćęłńóśźż]/.test(s.charAt(1)) ? s.charAt(0).toLowerCase() + s.slice(1) : s;
  }
  function parseStructure(s) {
    s = String(s || '');
    if (s.startsWith('strategia własna')) return { custom: s.split(':').slice(1).join(':').trim() || s, entry: null, filters: [], exits: [] };
    const [left, right = ''] = s.split('|');
    const parts = left.split('+').map((x) => x.trim()).filter(Boolean);
    const exits = right.replace(/^\s*wyjście:\s*/, '').split(',').map((x) => x.trim()).filter(Boolean);
    return { custom: null, entry: parts[0] || null, filters: parts.slice(1), exits };
  }
  function blk(name) {
    const b = S.blockInfo.get(name);
    if (!b) return esc(name);
    return `<span class="blk" data-tip="${esc(`${name}: ${b.desc}`)}">${esc(lowerFirst(b.short))}</span>`;
  }
  const exitTag = (t) => (EXIT_TAGS[t] ? esc(EXIT_TAGS[t]) : blk(t));
  function structHTML(s) {
    const p = parseStructure(s);
    if (p.custom !== null) return `strategia własna: ${esc(p.custom)}`;
    const out = [];
    if (p.entry) out.push(`wejście: ${blk(p.entry)}`);
    if (p.filters.length) out.push(`${p.filters.length > 1 ? 'filtry' : 'filtr'}: ${p.filters.map(blk).join(', ')}`);
    if (p.exits.length) out.push(`wyjście: ${p.exits.map(exitTag).join(', ')}`);
    return out.join('; ') || 'struktura nieznana';
  }
  const entryOf = (r) => { const p = parseStructure(r.structure); return p.entry || p.custom || r.spec_id || '?'; };
  const groupKey = (r) => `${r.market}|${r.tf}|${entryOf(r)}`;

  /* =====================================================================
     Małe komponenty HTML
     ===================================================================== */

  function vglyph(v, withTip = true) {
    const m = vmeta(v);
    return `<span class="vd ${m.cls}"${withTip ? ` data-tip="${esc(`${v}: ${m.desc}`)}"` : ''}><span class="vg" aria-hidden="true"><i></i><i></i><i></i><i></i></span></span>`;
  }
  function vchip(v) {
    const m = vmeta(v);
    return `<span class="vd ${m.cls}" data-tip="${esc(m.desc)}"><span class="vg" aria-hidden="true"><i></i><i></i><i></i><i></i></span><span class="vt">${esc(v || 'brak werdyktu')}</span></span>`;
  }
  function critCount(c) {
    c = obj(c);
    return CRIT.reduce((n, [id]) => n + (c[id] === 1 || c[id] === true ? 1 : 0), 0);
  }
  function critState(c, id) {
    const v = obj(c)[id];
    if (v === 1 || v === true) return 'ok';
    if (v === 0 || v === false) return 'no';
    return 'na';
  }
  function critHTML(c) {
    const passed = critCount(c);
    const failed = CRIT.filter(([id]) => critState(c, id) === 'no').map(([id, name]) => `${id} ${name}`);
    const label = `Kryteria: zaliczone ${passed} z 11${failed.length ? `; niezaliczone: ${failed.join(', ')}` : ''}.`;
    const cells = CRIT_GROUPS.map((g) => `<span class="cg">${g.map((id) => {
      const st = critState(c, id);
      const [, name, desc] = CRIT_BY_ID[id];
      const word = st === 'ok' ? 'zaliczone' : st === 'no' ? 'niezaliczone' : 'nie sprawdzano, bo pomysł odpadł wcześniej';
      return `<i class="cc ${st}" data-tip="${esc(`${id} ${name}: ${word}.\n${desc}`)}"></i>`;
    }).join('')}</span>`).join('');
    return `<span class="crit" role="img" aria-label="${esc(label)}">${cells}<span class="crit-n" aria-hidden="true">${passed} z 11</span></span>`;
  }
  function empty(title, text) {
    return `<p class="empty"><b>${title}</b> ${text}</p>`;
  }
  // Plik nie został ani razu wczytany: zamiast „pusto” mówimy wprost, że danych brakuje.
  const failed = (...files) => files.some((f) => S.err[f] && !S.everLoaded.has(f));
  function emptyOr(files, title, text) {
    const bad = files.filter((f) => S.err[f] && !S.everLoaded.has(f));
    if (bad.length) return empty('Tej części nie da się teraz pokazać.', `Nie udało się wczytać: ${bad.map((f) => `${f}.json`).join(', ')}. Szczegóły są na górze strony.`);
    return empty(title, text);
  }
  function mktSpan(sym) {
    const name = MARKET_NAMES[sym];
    return `<span class="mkt">${esc(sym || '?')}</span>${name ? ` (${esc(name)})` : ''}`;
  }

  /* =====================================================================
     Wczytywanie danych
     ===================================================================== */

  class LoadError extends Error {
    constructor(kind, msg) { super(msg); this.kind = kind; }
  }

  async function fetchFile(name) {
    const url = `data/${name}.json?t=${Date.now()}`;
    let res;
    try {
      res = await fetch(url, { cache: 'no-store' });
    } catch (e) {
      throw new LoadError('net', e && e.message ? e.message : 'brak połączenia');
    }
    if (!res.ok) throw new LoadError('http', `HTTP ${res.status}`);
    const text = await res.text();
    let json;
    try {
      json = text.trim() ? JSON.parse(text) : (OBJECT_FILES.has(name) ? {} : []);
    } catch (e) {
      throw new LoadError('json', 'niepoprawny JSON');
    }
    return { text, json };
  }

  function normalize(name, j) {
    return OBJECT_FILES.has(name) ? obj(j) : arr(j).filter((x) => x && typeof x === 'object');
  }

  async function loadAll() {
    if (S.fetching) return;
    S.fetching = true;
    setFetching(true);
    const results = await Promise.allSettled(FILES.map(fetchFile));
    const changed = new Set();
    results.forEach((r, i) => {
      const name = FILES[i];
      if (r.status === 'fulfilled') {
        delete S.err[name];
        S.everLoaded.add(name);
        if (S.raw[name] !== r.value.text) {
          S.raw[name] = r.value.text;
          S.data[name] = normalize(name, r.value.json);
          changed.add(name);
        }
      } else {
        S.err[name] = r.reason instanceof LoadError ? r.reason : new LoadError('net', String(r.reason));
      }
    });
    S.lastFetch = new Date();
    S.fetching = false;
    setFetching(false);
    try {
      renderChanged(changed, !S.loadedOnce);
    } catch (e) {
      console.error(e);
    }
    const first = !S.loadedOnce;
    S.loadedOnce = true;
    renderAlerts();
    renderFooter();
    if (first) jumpToHash();
    spyCurrent = null;
    scrollSpy();
  }

  function renderChanged(changed, all) {
    const has = (...names) => all || names.some((n) => changed.has(n));
    if (has('blocks')) buildBlockInfo();
    if (has('leaderboard', 'nowosci')) S.lbIndex = new Map(arr(S.data.leaderboard).concat(arr(S.data.nowosci)).map((r) => [r.run_id, r]));
    if (has('nowosci', 'blocks')) renderNov();
    if (has('status', 'runs', 'activity')) { renderNowHead(); renderStrip(); renderNowRest(); }
    if (has('leaderboard', 'blocks')) renderLB();
    if (has('activity', 'leaderboard')) renderFeed();
    if (has('runs', 'blocks')) renderHistory(true);
    if (has('queue', 'status', 'blocks')) renderQueue();
    if (has('runs', 'blocks')) renderCemetery();
    if (has('digest')) renderDigest();
    if (has('finalists', 'shadow', 'leaderboard')) renderFinalists();
    if (has('portfolio')) renderPortfolio();
    if (has('status')) renderHowDynamic();
    renderMini();
    renderNavCounts();
  }

  function setFetching(on) {
    document.documentElement.classList.toggle('is-refreshing', on);
    const el = $('#foot-fetch');
    if (el && on && S.loadedOnce) el.innerHTML = '<span class="refreshing">Odświeżam dane…</span>';
  }

  function errText(e) {
    if (!e) return 'błąd';
    if (e.kind === 'http') return e.message === 'HTTP 404' ? 'brak pliku, HTTP 404' : e.message;
    if (e.kind === 'json') return 'uszkodzony plik, niepoprawny JSON';
    return 'brak połączenia';
  }

  function renderAlerts() {
    const el = $('#alerts');
    const names = Object.keys(S.err);
    if (!names.length) { el.innerHTML = ''; return; }
    let html = '';
    if (location.protocol === 'file:') {
      html += '<p><strong>Otwórz panel przez adres strony, a nie jako plik z dysku.</strong> Teraz adres zaczyna się od file://, a wtedy przeglądarka nie pozwala wczytać danych z katalogu data/. Użyj adresu w rodzaju https://twoja-nazwa.github.io/laboratorium/ albo uruchom lokalny serwer (python3 -m http.server w katalogu docs).</p>';
    }
    const all = names.length === FILES.length;
    const keep = names.some((n) => S.everLoaded.has(n));
    if (all) {
      const reasons = Array.from(new Set(names.map((n) => errText(S.err[n])))).join('; ');
      html += `<p class="err-line"><strong>Nie udało się wczytać żadnego z ${FILES.length} plików z danymi</strong> (${esc(reasons)}). ${keep ? 'Pokazuję ostatnio wczytaną wersję. ' : ''}Panel spróbuje ponownie za 5 minut.</p>`;
    } else {
      const list = names.map((n) => `${n}.json (${errText(S.err[n])})`).join(', ');
      html += `<p class="err-line"><strong>Nie udało się wczytać części danych:</strong> ${esc(list)}. ${keep ? 'Pokazuję ostatnio wczytaną wersję tych plików. ' : ''}Panel spróbuje ponownie za 5 minut.</p>`;
    }
    el.innerHTML = html;
  }

  function renderFooter() {
    const el = $('#foot-fetch');
    if (!el) return;
    const t = S.lastFetch ? `${hm(S.lastFetch)}:${pad2(S.lastFetch.getSeconds())}` : '–';
    const n = Object.keys(S.err).length;
    el.textContent = `Panel pobrał dane o ${t}${n ? ` (z błędami w ${pl(n, 'pliku', 'plikach', 'plikach')})` : ''} i odświeża się sam co 5 minut. Godziny są w Twoim czasie lokalnym.`;
  }

  /* =====================================================================
     TERAZ: stan laboratorium, zapis pracy, podsumowanie
     ===================================================================== */

  function labState(now = Date.now()) {
    const st = obj(S.data.status);
    const upd = parseTs(st.updated);
    const next = parseTs(st.next_cycle);
    if (!upd) return { state: S.err.status && !S.everLoaded.has('status') ? 'error' : 'none', upd, next };
    const since = now - upd;
    if (since > 3 * 3600e3) return { state: 'stale', upd, next };
    if ((next && now > next.getTime() + 20 * 60e3) || since > 80 * 60e3) return { state: 'late', upd, next };
    return { state: 'ok', upd, next };
  }

  function renderNowHead() {
    const host = $('#now-head') || (() => {
      $('#now').innerHTML = '<div id="now-head"></div><div class="strip" id="strip" tabindex="0"></div><div id="now-rest"></div>';
      return $('#now-head');
    })();
    const now = Date.now();
    const { state, upd, next } = labState(now);
    let title;
    let sub;
    let hint = '';
    if (state === 'ok') {
      title = 'Laboratorium pracuje';
      sub = `Ostatni zapis ${esc(ago(upd, now))} (${hm(upd)}). `;
      sub += next ? (next.getTime() > now
        ? `Następny cykl około <time datetime="${esc(next.toISOString())}">${hm(next)}</time>, ${esc(until(next, now))}.`
        : `Następny cykl powinien właśnie ruszać (plan: ${hm(next)}).`) : '';
    } else if (state === 'late') {
      title = 'Laboratorium spóźnia się z cyklem';
      sub = `Ostatni zapis ${esc(ago(upd, now))} (${esc(when(upd))}).${next ? ` Cykl miał ruszyć o ${hm(next)}.` : ''}`;
      hint = 'GitHub Actions często uruchamia zadania z kilkunastominutowym opóźnieniem. Jeśli ten stan potrwa ponad 3 godziny, coś jest nie tak.';
    } else if (state === 'stale') {
      title = `Laboratorium milczy od ${esc(dur(now - upd))}`;
      sub = `Ostatni zapis: ${esc(when(upd))}.`;
      hint = 'Sprawdź w zakładce Actions na GitHubie, czy zadanie się uruchamia i czy nie kończy się błędem.';
    } else if (state === 'error') {
      title = 'Brak wiadomości z laboratorium';
      sub = 'Nie udało się wczytać stanu laboratorium (status.json). Szczegóły są na górze strony.';
    } else {
      title = 'Laboratorium jeszcze nie ruszyło';
      sub = 'Plik ze stanem jest pusty. Po pierwszym cyklu (uruchamianym co godzinę) zobaczysz tu, kiedy laboratorium ostatnio pracowało i co sprawdziło.';
    }
    host.innerHTML = `<h2 class="hero-state" id="h-teraz" data-state="${state}">${title}</h2>
      <p class="hero-sub">${sub}</p>${hint ? `<p class="hero-hint">${hint}</p>` : ''}`;
  }

  function renderMini() {
    const el = $('#mini-status');
    if (!el) return;
    const now = Date.now();
    const { state, upd } = labState(now);
    const txt = {
      ok: `pracuje, zapis ${upd ? ago(upd, now) : ''}`,
      late: 'spóźnia się z cyklem',
      stale: `milczy od ${upd ? dur(now - upd) : '?'}`,
      error: 'brak danych o stanie',
      none: 'jeszcze nie ruszyło',
    }[state];
    el.dataset.state = state;
    $('.mini-text', el).textContent = cap(txt);
  }

  // Zapis pracy: szpic za każdy test (im wyższy, tym lepszy werdykt), stalówka na "teraz".
  function renderStrip() {
    const el = $('#strip');
    if (!el) return;
    const W = Math.max(260, Math.floor(el.clientWidth || 600));
    el.dataset.w = W;
    const now = Date.now();
    const st = obj(S.data.status);
    const { state, upd, next } = labState(now);
    const started = parseTs(st.started_at);
    const runs = arr(S.data.runs)
      .map((r) => ({ t: parseTs(r.finished || r.started), r }))
      .filter((x) => x.t);

    const end = Math.max(now + 20 * 60e3, next ? next.getTime() + 14 * 60e3 : 0);
    let start = end - 24 * 3600e3;
    const firstRun = runs.length ? Math.min(...runs.map((x) => x.t.getTime())) : null;
    const origin = [started ? started.getTime() : null, firstRun].filter((x) => x !== null).reduce((a, b) => Math.min(a, b), Infinity);
    const young = Number.isFinite(origin) && origin - 20 * 60e3 > start;
    if (young) start = origin - 20 * 60e3;
    if (end - start < 3 * 3600e3) start = end - 3 * 3600e3;

    const H = 104;
    const base = 74;
    const pl0 = 1;
    const pw = W - 2;
    const X = (t) => pl0 + ((t - start) / (end - start)) * pw;
    const xNow = X(now);
    const traceFrom = Number.isFinite(origin) ? Math.max(X(Math.max(origin, start)), pl0) : pl0;

    // szpice w kubełkach po 3 px
    const bins = new Map();
    for (const { t, r } of runs) {
      const tt = t.getTime();
      if (tt < start || tt > now + 60e3) continue;
      const k = Math.round(X(tt) / 3);
      let b = bins.get(k);
      if (!b) { b = { x: k * 3, rank: -9, runs: [], t: tt }; bins.set(k, b); }
      const rk = vrank(r.verdict);
      b.rank = Math.max(b.rank, rk);
      b.runs.push(r);
      b.t = Math.max(b.t, tt);
      if (rk === -1) b.err = true;
    }
    const sorted = Array.from(bins.values()).sort((a, b) => a.x - b.x);
    const HR = { 5: 46, 4: 37, 3: 27, 2: 17, 1: 8 };

    let svg = `<svg class="strip-svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true">`;
    svg += `<line class="st-base" x1="${pl0}" x2="${pl0 + pw}" y1="${base}" y2="${base}"/>`;

    // podziałka godzin (czas lokalny)
    const spanH = (end - start) / 3600e3;
    const steps = [15, 30, 60, 120, 180, 240, 360];
    let stepMin = steps[steps.length - 1];
    for (const s of steps) { if ((s / 60) * (pw / spanH) >= 62) { stepMin = s; break; } }
    const tk = new Date(start);
    tk.setSeconds(0, 0);
    if (stepMin >= 60) {
      tk.setMinutes(0);
      tk.setTime(tk.getTime() + 3600e3);
      let guard = 0;
      while (tk.getHours() % (stepMin / 60) !== 0 && guard++ < 24) tk.setTime(tk.getTime() + 3600e3);
    } else {
      tk.setMinutes(Math.ceil(tk.getMinutes() / stepMin) * stepMin);
    }
    for (let guard = 0; tk.getTime() <= end && guard < 200; guard++, tk.setTime(tk.getTime() + stepMin * 60e3)) {
      const x = X(tk.getTime());
      if (x < 14 || x > W - 14) continue;
      svg += `<line class="st-tick" x1="${x}" x2="${x}" y1="${base}" y2="${base + 4}"/>`;
      if (Math.abs(x - xNow) < 40) continue;
      const lbl = tk.getHours() === 0 && tk.getMinutes() === 0 ? `${tk.getDate()} ${MON_SHORT[tk.getMonth()]}` : hm(tk);
      svg += `<text class="st-lbl" x="${x}" y="${base + 20}" text-anchor="middle">${lbl}</text>`;
    }

    // zakreślacz pod kandydatami
    for (const b of sorted) {
      if (b.rank >= 4) svg += `<rect class="st-hl" x="${b.x - 6}" y="${base - 50}" width="12" height="50" rx="2"/>`;
    }

    // początek zapisu (start laboratorium)
    if (young && traceFrom > 30) {
      svg += `<line class="st-start" x1="${traceFrom}" x2="${traceFrom}" y1="${base - 10}" y2="${base}"/>`;
      svg += `<text class="st-lbl" x="${traceFrom - 6}" y="${base - 2}" text-anchor="end">start</text>`;
    }

    // linia zapisu
    let d = `M${traceFrom.toFixed(1)},${base}`;
    for (const b of sorted) {
      const h = HR[b.rank];
      if (!h) continue;
      d += ` L${(b.x - 2.4).toFixed(1)},${base} L${b.x.toFixed(1)},${base - h} L${(b.x + 2.4).toFixed(1)},${base}`;
    }
    const traceEnd = state === 'stale' && upd ? Math.min(xNow, X(Math.max(upd.getTime(), next ? next.getTime() : upd.getTime() + 3600e3))) : xNow;
    d += ` L${Math.max(traceFrom, traceEnd).toFixed(1)},${base}`;
    const hasAny = Number.isFinite(origin) || !!upd;
    if (hasAny) svg += `<path class="st-trace" d="${d}"/>`;
    if (state === 'stale' && traceEnd < xNow) {
      svg += `<line class="st-flat-dead" x1="${traceEnd}" x2="${xNow}" y1="${base}" y2="${base}"/>`;
      svg += `<text class="st-lbl" x="${(traceEnd + xNow) / 2}" y="${base - 8}" text-anchor="middle">brak sygnału</text>`;
    }
    // błędy: krótki szpic w dół; brak danych: kółko na linii
    let de = '';
    for (const b of sorted) {
      if (b.err) de += ` M${(b.x - 2.4).toFixed(1)},${base} L${b.x.toFixed(1)},${base + 9} L${(b.x + 2.4).toFixed(1)},${base}`;
    }
    if (de) svg += `<path class="st-err" d="${de.trim()}"/>`;
    for (const b of sorted) {
      if (b.rank === 0) svg += `<circle class="st-nd" cx="${b.x}" cy="${base}" r="2.6"/>`;
    }

    // przyszłość: kropki do następnego cyklu
    if (next && next.getTime() > now) {
      const xn = X(next.getTime());
      svg += `<line class="st-future" x1="${xNow + 7}" x2="${xn}" y1="${base}" y2="${base}"/>`;
      svg += `<line class="st-next" x1="${xn}" x2="${xn}" y1="16" y2="${base}"/>`;
      const lbl = `następny cykl ${hm(next)}`;
      const anchorEnd = xn > W - 120;
      svg += `<text class="st-lbl" x="${anchorEnd ? Math.min(xn + 4, W) : xn + 6}" y="11" text-anchor="${anchorEnd ? 'end' : 'start'}">${lbl}</text>`;
    }

    // stalówka "teraz"
    const alive = state === 'ok' || state === 'late';
    if (alive) svg += `<circle class="nib-pulse" cx="${xNow}" cy="${base}" r="5"/>`;
    svg += `<circle class="nib${alive ? '' : ' dead'}" cx="${xNow}" cy="${base}" r="5"/>`;
    svg += `<text class="st-lbl-strong" x="${xNow}" y="${base + 20}" text-anchor="middle">teraz</text>`;
    svg += `<line class="st-hover" x1="0" x2="0" y1="${base - 50}" y2="${base}" visibility="hidden"/>`;
    svg += '</svg>';

    const total = sorted.reduce((n, b) => n + b.runs.length, 0);
    const hours = Math.round((end - start) / 3600e3);
    const cap = !hasAny
      ? (failed('status') && failed('runs')
        ? 'Zapis pracy pojawi się, gdy uda się wczytać dane.'
        : 'Tu pojawi się zapis pracy po pierwszym cyklu. Każdy szpic będzie jednym testem: im wyższy, tym lepszy werdykt.')
      : young
        ? 'Zapis od startu laboratorium. Każdy szpic to jeden test: im wyższy, tym lepszy werdykt.'
        : `Zapis z ostatnich ${hours} godzin. Każdy szpic to jeden test: im wyższy, tym lepszy werdykt.`;
    const keys = `<span class="strip-key"><svg width="16" height="12" aria-hidden="true"><rect class="st-hl" x="2" y="0" width="12" height="12" rx="2"/><path class="st-trace" d="M1,11 L6,11 L8,2 L10,11 L15,11"/></svg>kandydat</span>`
      + `<span class="strip-key"><svg width="16" height="12" aria-hidden="true"><path class="st-trace" d="M1,6 L15,6"/><path class="st-err" d="M5.5,6 L8,11 L10.5,6"/></svg>błąd</span>`
      + `<span class="strip-key"><svg width="16" height="12" aria-hidden="true"><path class="st-trace" d="M1,6 L15,6"/><circle class="st-nd" cx="8" cy="6" r="2.6"/></svg>brak danych</span>`;
    el.innerHTML = `<p class="strip-cap"><span>${cap}</span>${keys}</p>${svg}`;
    el.setAttribute('role', 'img');
    el.setAttribute('aria-label', `${cap} Testów na wykresie: ${total}.${next ? ` Następny cykl o ${hm(next)}.` : ''} Szczegóły w dzienniku zdarzeń.`);

    // punkty do dymków
    const pts = sorted.map((b) => {
      const top = b.runs.slice().sort((a, c) => vrank(c.verdict) - vrank(a.verdict));
      const lines = [`${hm(new Date(b.t))}: ${pl(b.runs.length, 'test', 'testy', 'testów')}`];
      top.slice(0, 6).forEach((r) => lines.push(`${r.market || '?'} ${r.tf || ''}: ${r.verdict || '?'}, ${r.title || r.spec_id || ''}`));
      if (top.length > 6) lines.push(`i ${top.length - 6} więcej w dzienniku`);
      return { x: b.x, y: base - (HR[b.rank] || 0), tip: lines };
    });
    registerChart(el, { kind: 'strip', pts, maxDist: 16, svg: $('.strip-svg', el) });
  }

  function renderNowRest() {
    const host = $('#now-rest');
    if (!host) return;
    const st = obj(S.data.status);
    const c = obj(st.counters);
    const runs = arr(S.data.runs);
    let html = latestHTML(runs);

    // podsumowanie słowami
    const started = parseTs(st.started_at);
    const hyp = isNum(c.hypotheses) ? +c.hypotheses : new Set(runs.map((r) => r.spec_id)).size;
    const runsN = isNum(c.runs) ? +c.runs : runs.length;
    const cfg = isNum(c.configs) ? +c.configs : null;
    let sum = '';
    if (hyp || runsN) {
      const from = started ? `Od ${dayLabel(started) === 'dziś' ? 'dziś' : dayLabel(started) === 'wczoraj' ? 'wczoraj' : dayLabel(started)}` : 'Do tej pory';
      sum += `<p>${from} laboratorium sprawdziło <b class="big">${pl(hyp, 'hipotezę', 'hipotezy', 'hipotez')}</b> w <b class="big">${num(runsN)} ${plural(runsN, 'teście', 'testach', 'testach')}</b> na konkretnych rynkach i interwałach${cfg !== null ? `, łącznie <b class="big">${pl(cfg, 'zestaw', 'zestawy', 'zestawów')} parametrów</b>` : ''}.</p>`;
      const cand = isNum(c.candidates) ? +c.candidates : null;
      const strong = isNum(c.strong) ? +c.strong : 0;
      const prom = isNum(c.promising) ? +c.promising : 0;
      let candPart = '';
      if (cand) {
        candPart = strong === cand
          ? `${num(cand)} ${plural(cand, 'mocnego kandydata', 'mocnych kandydatów', 'mocnych kandydatów')}`
          : `${num(cand)} ${plural(cand, 'kandydata', 'kandydatów', 'kandydatów')}${strong ? ` (w tym ${num(strong)} ${plural(strong, 'mocnego', 'mocnych', 'mocnych')})` : ''}`;
      }
      const promPart = prom ? `${num(prom)} ${plural(prom, 'obiecujący pomysł', 'obiecujące pomysły', 'obiecujących pomysłów')}` : '';
      if (candPart && promPart) sum += `<p>Znalazło <b class="big">${candPart}</b> i <b class="big">${promPart}</b>.</p>`;
      else if (candPart) sum += `<p>Znalazło <b class="big">${candPart}</b>.</p>`;
      else if (promPart) sum += `<p>Kandydatów jeszcze nie ma, ale jest <b class="big">${promPart}</b>.</p>`;
      else if (cand === 0) sum += '<p>Kandydatów jeszcze nie ma. To normalne: większość pomysłów odpada.</p>';
    } else if (failed('status') && failed('runs')) {
      sum += '<p>Podsumowanie pojawi się, gdy uda się wczytać dane laboratorium.</p>';
    } else {
      sum += '<p>Nie ma jeszcze żadnych testów. Pierwszy cykl dopisze tu, ile hipotez sprawdzono i co z tego wyszło.</p>';
    }
    const extras = [];
    const lc = obj(st.last_cycle);
    if (isNum(lc.hypotheses)) extras.push(`W ostatnim cyklu sprawdzono ${pl(lc.hypotheses, 'hipotezę', 'hipotezy', 'hipotez')}.`);
    const q = isNum(c.queue) ? +c.queue : arr(S.data.queue).length;
    if (q === 0) extras.push('Kolejka jest pusta, więc generator losuje nowe pomysły.');
    else extras.push(`W kolejce ${q === 1 ? 'czeka' : plural(q, '', 'czekają', 'czeka')} ${pl(q, 'hipoteza', 'hipotezy', 'hipotez')}.`);
    if (isNum(c.holdout_used)) {
      extras.push(+c.holdout_used === 0
        ? 'Zablokowanych danych od 2025 r. jeszcze nie użyto.'
        : `Zablokowanych danych od 2025 r. użyto ${pl(c.holdout_used, 'raz', 'razy', 'razy')} (raz na finalistę).`);
    }
    if (extras.length) sum += `<p class="summary-small">${extras.join(' ')}</p>`;

    html += `<div class="now-grid"><div class="summary">${sum}</div><div>${sieveHTML(c, runs)}</div></div>`;
    html += marketsHTML(st);
    host.innerHTML = html;
  }

  function latestHTML(runs) {
    if (!runs.length) {
      const s = arr(S.data.activity).find((a) => a.kind === 'start');
      if (!s) return '';
      const d = parseTs(s.ts);
      return `<div class="latest"><p class="latest-h">Ostatnio rozpoczęty test${d ? `, ${esc(when(d))}` : ''}</p><p class="latest-title">${esc(String(s.text || '').replace(/^Testuję:\s*/, ''))}</p></div>`;
    }
    const first = runs[0];
    const t0 = parseTs(first.finished || first.started);
    const group = runs.filter((r) => {
      if (r.spec_id !== first.spec_id) return false;
      const t = parseTs(r.finished || r.started);
      return !t0 || !t || Math.abs(t0 - t) < 3 * 3600e3;
    }).slice(0, 8);
    const items = group.map((r) => `<li><span><span class="l-mkt">${esc(r.market || '?')} ${esc(r.tf || '')}</span></span><span>${vchip(r.verdict)}</span><span class="l-reason">${esc(r.reason || '')}${S.lbIndex.has(r.run_id) ? ` <a href="#${lbId(r.run_id)}">pokaż wynik</a>` : ''}</span></li>`).join('');
    return `<div class="latest"><p class="latest-h">Ostatnio sprawdzone${t0 ? `, ${esc(when(t0))}` : ''}</p>
      <p class="latest-title">${esc(first.title || first.spec_id || 'bez nazwy')}</p><ul>${items}</ul></div>`;
  }

  function sieveHTML(c, runs) {
    let v = obj(c.verdicts);
    if (!Object.keys(v).length && runs.length) {
      v = {};
      for (const r of runs) v[r.verdict] = (v[r.verdict] || 0) + 1;
    }
    const g = (k) => (isNum(v[k]) ? +v[k] : 0);
    const nd = g('brak danych');
    const er = g('błąd');
    const tested = Object.keys(v).reduce((n, k) => n + (k === 'brak danych' || k === 'błąd' ? 0 : (isNum(v[k]) ? +v[k] : 0)), 0);
    if (!tested && !nd && !er) {
      return `<h3 class="mini-h">Sito</h3>${emptyOr(['status', 'runs'], 'Sito jest puste.', 'Gdy pojawią się wyniki, zobaczysz tu, ile pomysłów przechodzi kolejne progi.')}`;
    }
    const rows = [
      ['Przetestowane', tested, ''],
      ['Przeszły podstawy (c1–c3)', g('słaba') + g('obiecująca') + g('kandydat') + g('mocny kandydat'), ''],
      ['Obiecujące albo lepsze', g('obiecująca') + g('kandydat') + g('mocny kandydat'), ''],
      ['Kandydaci (c1–c10)', g('kandydat') + g('mocny kandydat'), ''],
      ['Mocni kandydaci (c1–c11)', g('mocny kandydat'), 's-strong'],
    ];
    const li = rows.map(([name, n, cls]) => {
      const share = tested ? (100 * n) / tested : 0;
      return `<li class="${cls}"><span class="s-name">${name}</span><span class="s-val">${num(n)}<small>${tested ? fPct(share, share > 0 && share < 1 ? 1 : 0) : ''}</small></span><span class="s-bar" aria-hidden="true"><i style="width:${Math.max(share, n ? 0.8 : 0).toFixed(2)}%"></i></span></li>`;
    }).join('');
    const note = `${nd ? `Bez danych: ${num(nd)}. ` : ''}${er ? `Przerwane błędem: ${num(er)}. ` : ''}Pasek to odsetek wszystkich przetestowanych.`;
    return `<h3 class="mini-h">Sito: ile pomysłów przechodzi kolejne progi</h3><ul class="sieve">${li}</ul><p class="sieve-note">${note}</p>`;
  }

  function marketsHTML(st) {
    const data = obj(st.data);
    const m = obj(data.markets);
    const keys = Object.keys(m);
    if (!keys.length) {
      return `<div class="markets"><h3 class="mini-h">Dane rynkowe</h3>${emptyOr(['status'], 'Brak informacji o danych.', 'Po pierwszym pobraniu zobaczysz tu, do kiedy sięgają dane każdego rynku.')}</div>`;
    }
    const now = Date.now();
    const li = keys.map((sym) => {
      const x = m[sym];
      const name = MARKET_NAMES[sym];
      if (!x || typeof x !== 'object') {
        return `<li class="m-none"><span class="m-name">${esc(sym)}${name ? `<small>${esc(name)}</small>` : ''}</span><span class="m-age">brak danych</span></li>`;
      }
      const first = parseTs(x.first);
      const last = parseTs(x.last);
      const age = last ? now - last.getTime() : null;
      const old = age !== null && age > 7 * 86400e3;
      return `<li class="${old ? 'm-old' : ''}"><span class="m-name">${esc(sym)}${name ? `<small>${esc(name)}</small>` : ''}</span>`
        + `<span class="m-age">${last ? `do ${last.getDate()} ${MON_SHORT[last.getMonth()]}${last.getFullYear() !== new Date().getFullYear() ? ` ${last.getFullYear()}` : ''}${old ? `, ${esc(dur(age))} temu` : ''}` : '?'}</span>`
        + `<span class="m-info">${first ? `od ${first.getFullYear()}` : ''}${isNum(x.bars) ? `, ${pl(x.bars, 'świeca', 'świece', 'świec')} 5-minutowych` : ''}</span></li>`;
    }).join('');
    const notes = [];
    const du = parseTs(data.updated);
    notes.push(du ? `Dane pobrano ${esc(when(du))}.` : 'Data ostatniego pobrania danych jest nieznana.');
    const failed = arr(data.failed).map((f) => (typeof f === 'string' ? f : [f.sym || f.market || f.symbol, f.error || f.reason].filter(Boolean).join(': ')));
    if (failed.length) notes.push(`Ostatnio nie udało się pobrać: ${esc(failed.join('; '))}.`);
    notes.push('Testy używają danych tylko do końca 2024 r.; nowsze służą do testu w przód.');
    return `<div class="markets"><h3 class="mini-h">Dane rynkowe</h3><ul class="mkt-list">${li}</ul><p class="markets-note">${notes.join(' ')}</p></div>`;
  }

  /* =====================================================================
     ZNALEZISKA
     ===================================================================== */

  function lbGroups() {
    const groups = [];
    const byKey = new Map();
    for (const r of arr(S.data.leaderboard)) {
      const k = groupKey(r);
      let g = byKey.get(k);
      if (!g) { g = { key: k, items: [] }; byKey.set(k, g); groups.push(g); }
      g.items.push(r);
    }
    return {
      groups,
      good: groups.filter((g) => vrank(g.items[0].verdict) >= 3),
      weak: groups.filter((g) => vrank(g.items[0].verdict) < 3),
    };
  }

  // Upewnia się, że wpis rankingu o danym id jest narysowany (lista bywa skrócona albo zwinięta).
  function revealLB(id) {
    if (document.getElementById(id) || !id.startsWith('lb-')) return;
    const { good, weak } = lbGroups();
    const has = (g) => g.items.some((r) => lbId(r.run_id) === id);
    const gi = good.findIndex(has);
    if (gi >= 0) { S.ui.lbLimit = Math.max(S.ui.lbLimit, gi + 1); renderLB(); return; }
    if (weak.some(has)) { S.open.add('lb-weak'); renderLB(); }
  }

  function renderLB() {
    const el = $('#lb');
    const lb = arr(S.data.leaderboard);
    if (!lb.length) {
      el.innerHTML = emptyOr(['leaderboard'], 'Jeszcze nic nie przeszło podstawowych testów.', 'Tu pojawią się pomysły z werdyktem „słaba” albo lepszym, zwykle po kilku cyklach (jeden cykl co godzinę). Na razie zajrzyj do dziennika zdarzeń i historii testów.');
      return;
    }
    const { groups, good, weak } = lbGroups();
    const shown = good.slice(0, S.ui.lbLimit);
    let html = `<p class="lb-tools">${pl(lb.length, 'wynik', 'wyniki', 'wyników')} w ${pl(groups.length, 'grupie', 'grupach', 'grupach')} podobnych wariantów.</p>`;
    if (!good.length) {
      html += empty('Nie ma jeszcze wyników obiecujących ani lepszych.', 'Poniżej są słabe wyniki: przeszły podstawy, ale oblały testy odporności.');
    }
    html += shown.map((g, i) => findHTML(g, i + 1)).join('');
    if (good.length > shown.length) {
      html += `<button class="btn" type="button" data-act="lb-more">Pokaż kolejne (${num(good.length - shown.length)})</button>`;
    }
    if (weak.length) {
      const key = 'lb-weak';
      html += `<details class="fold" data-key="${key}"${S.open.has(key) || !good.length ? ' open' : ''} style="margin-top:22px"><summary>Słabe wyniki (${num(weak.length)}): przeszły podstawy, ale oblały testy odporności</summary>`
        + `<div>${weak.map((g, i) => findHTML(g, good.length + i + 1)).join('')}</div></details>`;
    }
    el.innerHTML = html;
    fillOpenDetails(el);
  }

  // Dział nowości: osobny ranking, ten sam wygląd kart co w znaleziskach.
  function renderNov() {
    const el = $('#nov');
    if (!el) return;
    const lb = arr(S.data.nowosci);
    if (!lb.length) {
      el.innerHTML = emptyOr(['nowosci'], 'Dział nowości dopiero zaczyna.', 'Co cykl sprawdza kilka hipotez na rynkach i mechanizmach, których brakuje w znaleziskach. Agent-odkrywca dwa razy dziennie dodaje nowe rynki i pomysły. Pierwsze wyniki pojawią się tu po kilku cyklach.');
      return;
    }
    const groups = [];
    const byKey = new Map();
    for (const r of lb) {
      const k = groupKey(r);
      let g = byKey.get(k);
      if (!g) { g = { key: k, items: [] }; byKey.set(k, g); groups.push(g); }
      g.items.push(r);
    }
    const good = groups.filter((g) => vrank(g.items[0].verdict) >= 3);
    const weak = groups.filter((g) => vrank(g.items[0].verdict) < 3);
    const novNote = (r) => {
      const n = obj(r.novelty);
      if (!isNum(n.score)) return '';
      const w = n.with_run && S.lbIndex.has(n.with_run) ? ` Najbliżej mu do: <a href="#${lbId(n.with_run)}">${esc((S.lbIndex.get(n.with_run).title || n.with_run).slice(0, 70))}</a> (korelacja ${fPct(100 * (n.max_corr || 0), 0)}).` : '';
      return `<p class="nov-note">Nowość: <b>${fPct(100 * n.score, 0)}</b>.${w}</p>`;
    };
    const shown = good.slice(0, S.ui.novLimit);
    let html = `<p class="lb-tools">${pl(lb.length, 'wynik', 'wyniki', 'wyników')} w ${pl(groups.length, 'grupie', 'grupach', 'grupach')}.</p>`;
    if (!good.length) html += empty('Nie ma jeszcze wyników obiecujących ani lepszych.', 'Poniżej są słabe wyniki działu nowości.');
    html += shown.map((g, i) => findHTML(g, i + 1) + novNote(g.items[0])).join('');
    if (good.length > shown.length) html += `<button class="btn" type="button" data-act="nov-more">Pokaż kolejne (${num(good.length - shown.length)})</button>`;
    if (weak.length) {
      const key = 'nov-weak';
      html += `<details class="fold" data-key="${key}"${S.open.has(key) || !good.length ? ' open' : ''} style="margin-top:22px"><summary>Słabe wyniki działu nowości (${num(weak.length)})</summary>`
        + `<div>${weak.map((g, i) => findHTML(g, good.length + i + 1) + novNote(g.items[0])).join('')}</div></details>`;
    }
    el.innerHTML = html;
    fillOpenDetails(el);
  }

  function numsHTML(r) {
    const b = obj(r.best);
    const keep = isNum(b.train_Rtr) && isNum(b.valid_Rtr) && b.train_Rtr > 0.05
      ? Math.round((100 * b.valid_Rtr) / b.train_Rtr) : null;
    const tpy = avg(b.train_per_year, b.valid_per_year);
    const keepTip = keep !== null
      ? `W VALID zostało ${keep}% średniego wyniku z TRAIN. Im bliżej 100%, tym mniej wynik zależał od dopasowania do starszych danych.`
      : 'Średni wynik jednej transakcji po kosztach, w R.';
    return `<dl class="nums">
      <div><dt>Średnio na transakcję</dt><dd><span class="pair" data-tip="${esc(keepTip)}"><span><small>TRAIN</small>${neg(b.train_Rtr, fR(b.train_Rtr))}</span><span><small>VALID</small>${neg(b.valid_Rtr, fR(b.valid_Rtr))}</span></span></dd></div>
      <div><dt>Transakcji rocznie</dt><dd>${tpy !== null ? `ok. ${num(tpy)}` : '–'}</dd></div>
      <div><dt>Lata na plusie</dt><dd>${isNum(b.years) ? `${num(b.years_pos)} z ${num(b.years)}` : '–'}</dd></div>
    </dl>`;
  }

  function estSentence(e, cls = 'find-est') {
    e = obj(e);
    if (!isNum(e.monthly_pct) || !isNum(e.risk_pct)) return '';
    const dd = isNum(e.dd_R) ? e.dd_R * e.risk_pct : 20;
    return `<p class="${cls}">Ok. <b>${fPct(e.monthly_pct, 1)} miesięcznie</b> przy ryzyku ${fPct(e.risk_pct, 1)} na transakcję, obsunięcie ${fPct(dd, 0)} — szacunek w próbie, nie prognoza.</p>`;
  }

  function moreHTML(src, r) {
    const key = `${src}:${r.run_id}`;
    const open = S.open.has(key);
    return `<details class="more" data-key="${esc(key)}"${open ? ' open' : ''}><summary>Szczegóły: krzywa wyniku, lata, parametry i testy</summary>`
      + `<div class="more-body" data-src="${esc(src)}" data-run="${esc(r.run_id)}"></div></details>`;
  }

  function findHTML(g, no) {
    const r = g.items[0];
    const vars = g.items.slice(1);
    return `<article class="find" id="${lbId(r.run_id)}" aria-labelledby="${lbId(r.run_id)}-t">
      <div class="find-rank" aria-hidden="true">${no}.</div>
      <div class="find-head">${vchip(r.verdict)}</div>
      <h3 class="find-title" id="${lbId(r.run_id)}-t">${esc(r.title || r.spec_id || 'bez nazwy')}</h3>
      <p class="find-meta">${mktSpan(r.market)}, ${esc(tfLabel(r.tf))}, ${esc(sideLabel(r.side))}. Autor: ${esc(authorLabel(r.author))}.</p>
      <p class="find-meta">${structHTML(r.structure)}</p>
      ${numsHTML(r)}
      <div class="find-crit"><span class="find-crit-l">Kryteria</span>${critHTML(r.criteria)}</div>
      ${estSentence(r.est)}
      ${moreHTML('lb', r)}
      ${vars.length ? variantsHTML(g) : ''}
    </article>`;
  }

  function variantsHTML(g) {
    const key = `var:${g.key}`;
    const n = g.items.length - 1;
    const items = g.items.slice(1).map((r) => {
      const b = obj(r.best);
      return `<li id="${lbId(r.run_id)}"><div class="var-line">${vchip(r.verdict)}<span class="var-title">${esc(r.title || r.spec_id)}</span></div>
        <p class="var-sub">${structHTML(r.structure)}</p>
        <p class="var-sub">TRAIN ${neg(b.train_Rtr, fR(b.train_Rtr))}, VALID ${neg(b.valid_Rtr, fR(b.valid_Rtr))} na transakcję; kryteria ${critCount(r.criteria)} z 11.</p>
        ${moreHTML('lb', r)}</li>`;
    }).join('');
    return `<details class="fold variants" data-key="${esc(key)}"${S.open.has(key) ? ' open' : ''}><summary>${pl(n, 'podobny wariant', 'podobne warianty', 'podobnych wariantów')} (ten sam rynek, interwał i sygnał wejścia)</summary><ul class="var-list">${items}</ul></details>`;
  }

  function findRecord(src, id) {
    if (src === 'lb') return S.lbIndex.get(id) || null;
    if (src === 'fin') return arr(S.data.finalists).find((f) => (f.strategy_hash || f.run_id) === id) || null;
    if (src === 'pf') return obj(S.data.portfolio);
    return null;
  }

  function fillDetail(body) {
    if (!body || body.dataset.filled) return;
    const rec = findRecord(body.dataset.src, body.dataset.run);
    body.dataset.filled = '1';
    body.innerHTML = rec ? detailHTML(rec) : '<p class="note">Szczegóły tego wyniku nie są już dostępne w pliku z rankingiem.</p>';
    mountCharts(body);
  }

  function fillOpenDetails(root) {
    $$('details[open] > .more-body', root).forEach(fillDetail);
  }

  function detailHTML(r) {
    const b = obj(r.best);
    const e = obj(r.est);
    const id = esc(r.run_id);
    const eq = arr(r.equity).filter((p) => { const q = ym(arr(p)[0]); return q && q.idx < HOLDOUT_START_IDX && isNum(arr(p)[1]); });
    const years = Object.entries(obj(b.yearly_R)).filter(([y, v]) => /^\d{4}$/.test(y) && +y < 2025 && isNum(v)).sort((a, c) => a[0] - c[0]);
    let h = '';

    h += '<h4>Wynik narastająco, w R</h4>';
    if (eq.length > 1) {
      h += `<p class="chart-cap"><span class="key"><i class="k-train"></i>TRAIN, do 2020</span><span class="key"><i class="k-valid"></i>VALID, 2021–2024</span><span>Dane od 2025 r. są zablokowane i tu się nie pojawiają.</span></p>`;
      h += `<div class="chart" data-chart="equity" data-src="lb" data-run="${id}" tabindex="0" role="img" aria-label="${esc(`Wynik narastająco od ${ymLabel(ym(eq[0][0]).idx)} do ${ymLabel(ym(eq[eq.length - 1][0]).idx)}: na końcu ${fR(eq[eq.length - 1][1], 1)}. Strzałki przesuwają odczyt.`)}"></div>`;
    } else {
      h += '<p class="note">Brak danych do krzywej wyniku.</p>';
    }

    if (years.length) {
      h += '<h4>Wynik w kolejnych latach, w R</h4>';
      h += `<p class="chart-cap"><span class="key"><i class="k-pos"></i>rok na plusie</span><span class="key"><i class="k-negb"></i>rok na minusie</span></p>`;
      h += `<div class="chart" data-chart="years" data-src="lb" data-run="${id}" tabindex="0" role="img" aria-label="${esc(`Wynik w latach: ${years.map(([y, v]) => `${y} ${fR(v, 1)}`).join(', ')}.`)}"></div>`;
      let cum = 0;
      const rows = years.map(([y, v]) => { cum += Number(v); return `<tr><td>${esc(y)}</td><td>${+y <= 2020 ? 'TRAIN' : 'VALID'}</td><td class="n">${neg(v, fR(v, 1))}</td><td class="n">${neg(cum, fR(cum, 1))}</td></tr>`; }).join('');
      h += `<details class="fold table-view"><summary>Pokaż jako tabelę</summary><div class="tbl-wrap"><table class="tbl compact"><thead><tr><th>Rok</th><th>Okres</th><th class="n">Wynik w roku</th><th class="n">Narastająco</th></tr></thead><tbody>${rows}</tbody></table></div></details>`;
    }

    h += '<h4>Ile to mogło dać</h4>';
    if (isNum(e.monthly_pct)) {
      h += estSentence(e, '');
      h += `<p class="note">Ryzyko na transakcję dobrano tak, żeby największe historyczne obsunięcie wyniosło ok. 20%. Bez procentu składanego.</p>`;
      if (isNum(e.monthly_at_1pct)) {
        h += `<p style="margin-top:8px">Przy ryzyku 1% na transakcję: ok. <b>${fPct(e.monthly_at_1pct, 2)} miesięcznie</b>, największe obsunięcie ok. ${fPct(e.dd_at_1pct ?? e.dd_R, 0)}${isNum(e.R_per_year) ? `, średnio ${fR(e.R_per_year, 1)} rocznie` : ''}.</p>`;
      }
    } else {
      h += '<p class="note">Szacunek liczymy tylko dla wyników, które przeszły podstawy.</p>';
    }

    h += '<h4>Jedenaście kryteriów</h4>';
    h += `<ul class="checks">${CRIT.map(([cid, name, desc]) => {
      const st = critState(r.criteria, cid);
      const val = checkValue(cid, r);
      const word = st === 'ok' ? 'zaliczone' : st === 'no' ? 'niezaliczone' : 'nie sprawdzano';
      return `<li class="st-${st}"><i class="cc ${st}" role="img" aria-label="${word}"></i><span><span class="ck-name"><small>${cid}</small>${esc(name)}</span>${val ? `<span class="ck-val">${val}</span>` : ''}<span class="ck-desc">${esc(desc)}</span></span></li>`;
    }).join('')}</ul>`;

    const params = obj(b.params);
    if (Object.keys(params).length) {
      h += '<h4>Ustawienia</h4>';
      h += `<dl class="params">${paramsHTML(params, r.structure)}</dl>`;
    }

    h += '<h4>Statystyki</h4>';
    const pair = (a, c, f) => `${f(a)} / ${f(c)}`;
    const facts = [
      ['Transakcje, TRAIN / VALID', pair(b.train_n, b.valid_n, (x) => num(x))],
      ['Suma R, TRAIN / VALID', pair(b.train_sumR, b.valid_sumR, (x) => num(x, 1, true))],
      ['Zyski ÷ straty (PF), TRAIN / VALID', pair(b.train_pf, b.valid_pf, (x) => num(x, 2))],
      ['Trafione transakcje, TRAIN / VALID', pair(b.train_wr, b.valid_wr, (x) => (isNum(x) ? fPct(x * 100, 0) : '–'))],
      ['Największe obsunięcie w R, TRAIN / VALID', pair(b.train_dd, b.valid_dd, (x) => num(x, 1))],
      ['Statystyka t (TRAIN+VALID)', num(b.tv_t, 2)],
    ];
    h += `<dl class="facts">${facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>`;
    const dist = obj(r.dist);
    const bits = [];
    if (isNum(r.evaluated)) bits.push(`Sprawdzono ${pl(r.evaluated, 'zestaw', 'zestawy', 'zestawów')} parametrów${isNum(r.grid_total) ? ` (siatka ma ${num(r.grid_total)})` : ''}.`);
    if (isNum(dist.pos_frac)) bits.push(`Na plusie było ${fPct(dist.pos_frac * 100, 0)} z nich, mediana ${fR(dist.median_tv_Rtr)} na transakcję.`);
    if (isNum(dist.pre_pass)) bits.push(`Podstawy (c1–c3) przeszło ${num(dist.pre_pass)}.`);
    const fin = parseTs(r.finished);
    bits.push(`Test zakończony ${esc(when(fin))}${isNum(r.dur_s) ? `, trwał ${num(r.dur_s, 1)} s` : ''}.`);
    if (r.source) bits.push(`Źródło pomysłu: ${esc(r.source)}.`);
    h += `<p class="note">${bits.join(' ')}</p>`;
    return h;
  }

  function checkValue(id, r) {
    const b = obj(r.best);
    const ck = obj(r.checks);
    const k = tfKey(r.tf);
    switch (id) {
      case 'c1':
        if (!isNum(b.train_n)) return '';
        return `TRAIN ${pl(b.train_n, 'transakcja', 'transakcje', 'transakcji')}, VALID ${num(b.valid_n)} (potrzeba co najmniej ${PROTO.minTrain[k]} i ${PROTO.minValid[k]}).`;
      case 'c2':
        if (!isNum(b.train_Rtr)) return '';
        return `TRAIN ${neg(b.train_Rtr, fR(b.train_Rtr))}, VALID ${neg(b.valid_Rtr, fR(b.valid_Rtr))} na transakcję (próg +0,05 R).`;
      case 'c3': {
        if (!isNum(b.years)) return '';
        const need = Math.ceil(0.6 * b.years - 1e-9);
        return `${num(b.years_pos)} z ${num(b.years)} lat na plusie (potrzeba ${num(need)}).`;
      }
      case 'c4': {
        const p = obj(ck.plateau);
        if (!isNum(p.frac)) return '';
        return `${fPct(p.frac * 100, 0)} z ${pl(p.n, 'sąsiedniego zestawu', 'sąsiednich zestawów', 'sąsiednich zestawów')} na plusie, mediana ${fR(p.median)} (potrzeba ${fPct((isNum(p.need) ? p.need : 0.6) * 100, 0)}).`;
      }
      case 'c5': {
        const s = obj(ck.stress);
        if (!isNum(s.train)) return '';
        return `Przy kosztach ×2: TRAIN ${neg(s.train, fR(s.train))}, VALID ${neg(s.valid, fR(s.valid))} na transakcję.`;
      }
      case 'c6': {
        const ctl = arr(ck.controls);
        if (ctl.length) {
          return ctl.map((c) => `${esc(c.market || '?')}: ${isNum(c.n) && +c.n > 0 ? pl(c.n, 'transakcja', 'transakcje', 'transakcji') : 'brak transakcji'}, ${neg(c.Rtr, fR(c.Rtr))}`).join('; ') + '.';
        }
        const sub = arr(ck.subperiods);
        if (!sub.length) return '';
        return `Brak danych rynku kontrolnego, więc liczą się 4 części historii: ${sub.map((x) => neg(x, fR(x, 1))).join(', ')}.`;
      }
      case 'c7':
        return isNum(ck.pbo) ? `PBO ${num(ck.pbo, 2)} (dopuszczalne najwyżej 0,30).` : '';
      case 'c8':
        return isNum(ck.t) ? `t = ${num(ck.t, 2)} (potrzeba co najmniej 2), VALID ${neg(ck.valid_R_per_year, fR(ck.valid_R_per_year, 1))} rocznie (potrzeba ${PROTO.validRPerYear[k]} R).` : '';
      case 'c9':
        return isNum(ck.rand_p) ? `p = ${num(ck.rand_p, 2)} (dopuszczalne najwyżej 0,05). Losowe wejścia dały średnio ${neg(ck.rand_mean, fR(ck.rand_mean))} na transakcję.` : '';
      case 'c10': {
        const m = obj(ck.mexc);
        return isNum(m.train) ? `Z kosztami MEXC: TRAIN ${neg(m.train, fR(m.train))}, VALID ${neg(m.valid, fR(m.valid))} na transakcję.` : '';
      }
      case 'c11': {
        const d = obj(ck.dsr);
        return isNum(d.value) ? `${num(d.value, 2)} przy ${pl(d.n_trials, 'próbie', 'próbach', 'próbach')} w laboratorium (potrzeba co najmniej 0,95).` : '';
      }
      default:
        return '';
    }
  }

  const X_ORDER = ['sl_atr', 'sl_pct', 'tp_r', 'trail_atr', 'hold', 'be_r'];
  function paramRank(k) {
    const [pre, key] = k.includes('.') ? [k.slice(0, k.indexOf('.')), k.slice(k.indexOf('.') + 1)] : ['', k];
    if (pre === 'e') return [0, 0, key];
    if (/^f\d+$/.test(pre)) return [1, +pre.slice(1), key];
    if (pre === 'x') return [2, X_ORDER.includes(key) ? X_ORDER.indexOf(key) : 99, key];
    if (pre === 'xs') return [3, 0, key];
    return [4, 0, k];
  }
  function paramsHTML(params, structure) {
    const p = parseStructure(structure);
    const nameOf = (b) => (b ? (S.blockInfo.get(b)?.short || b) : '');
    const entries = Object.entries(params).sort((a, b) => {
      const x = paramRank(a[0]);
      const y = paramRank(b[0]);
      return x[0] - y[0] || x[1] - y[1] || String(x[2]).localeCompare(String(y[2]));
    });
    return entries.map(([k, v]) => {
      const [pre, key] = k.includes('.') ? [k.slice(0, k.indexOf('.')), k.slice(k.indexOf('.') + 1)] : ['', k];
      const val = isNum(v) ? num(v, Number.isInteger(+v) ? 0 : 2) : esc(typeof v === 'object' ? JSON.stringify(v) : v);
      if (pre === 'x' && PARAM_X[key]) {
        const [label, hint, f] = PARAM_X[key];
        return `<dt>${label}<small>${hint}</small></dt><dd>${esc(f(v))}</dd>`;
      }
      let where = '';
      if (pre === 'e') where = `Wejście (${esc(lowerFirst(nameOf(p.entry)) || 'sygnał')})`;
      else if (/^f\d+$/.test(pre)) {
        const i = +pre.slice(1);
        where = `Filtr ${i + 1} (${esc(lowerFirst(nameOf(p.filters[i])) || '?')})`;
      } else if (pre === 'xs') where = 'Wyjście sygnałem';
      else if (pre === 'c') where = 'Strategia własna';
      else where = esc(pre || 'Parametr');
      return `<dt>${where}<small>${esc(PNAME[key] ? `${key}: ${PNAME[key]}` : key)}</small></dt><dd>${val}</dd>`;
    }).join('');
  }

  /* =====================================================================
     DZIENNIK ZDARZEŃ
     ===================================================================== */

  function kindMark(k) {
    const cls = { generator: 'fk-gen', agent: 'fk-agent', blad: 'fk-err', holdout: 'fk-hold' }[k] || '';
    return `<i class="fk ${cls}" data-tip="${esc(KIND_LABEL[k] || 'Wpis')}"></i>`;
  }

  function renderFeed() {
    const el = $('#feed');
    const items = arr(S.data.activity);
    if (!items.length) {
      el.innerHTML = emptyOr(['activity'], 'Dziennik jest pusty.', 'Pierwsze wpisy pojawią się po pierwszym cyklu laboratorium, uruchamianym co godzinę.');
      return;
    }
    const shown = items.slice(0, S.ui.feedLimit);
    const now = new Date();
    let html = '';
    let curDay = null;
    let open = false;
    for (const a of shown) {
      const d = parseTs(a.ts);
      const dk = d ? d.toDateString() : 'brak';
      if (dk !== curDay) {
        if (open) html += '</ul>';
        curDay = dk;
        let lbl = 'Bez daty';
        if (d) {
          const dl = dayLabel(d, now);
          lbl = dl === 'dziś' || dl === 'wczoraj' ? `${cap(dl)}, ${d.getDate()} ${MON_GEN[d.getMonth()]}` : `${cap(WEEKDAYS[d.getDay()])}, ${dl}`;
        }
        html += `<h3 class="feed-day">${lbl}</h3><ul class="feed">`;
        open = true;
      }
      const k = String(a.kind || '');
      const isResult = (k === 'wynik' || k === 'kandydat' || k === 'obiecujaca') && a.verdict;
      const mark = isResult ? vglyph(a.verdict) : kindMark(k);
      let text = esc(a.text || '');
      text = text.replace(/^([^:<>]{2,42}):/, '<strong>$1:</strong>');
      const link = a.run_id && S.lbIndex.has(a.run_id) ? `<a class="f-link" href="#${lbId(a.run_id)}">pokaż wynik</a>` : '';
      html += `<li class="k-${esc(k)}"><time datetime="${esc(a.ts)}">${d ? hm(d) : '–'}</time><span class="f-mark">${mark}</span><p class="f-text">${text}${link ? ` ${link}` : ''}</p></li>`;
    }
    if (open) html += '</ul>';
    if (items.length > shown.length) {
      html += `<button class="btn" type="button" data-act="feed-more">Pokaż starsze wpisy (${num(items.length - shown.length)})</button>`;
    }
    el.innerHTML = html;
  }

  /* =====================================================================
     HISTORIA TESTÓW
     ===================================================================== */

  function renderHistory(full) {
    const el = $('#history');
    const runs = arr(S.data.runs);
    if (!runs.length) {
      el.innerHTML = emptyOr(['runs'], 'Nie ma jeszcze żadnych testów.', 'Każdy cykl (co godzinę) dopisze tu kilka testów: hipotezę, rynek, interwał, werdykt i powód.');
      return;
    }
    const f = S.ui.hist;
    if (full || !$('#hist-body')) {
      const counts = (key) => { const m = new Map(); for (const r of runs) { const v = r[key] ?? ''; m.set(v, (m.get(v) || 0) + 1); } return m; };
      const vC = counts('verdict');
      const mC = counts('market');
      const tC = counts('tf');
      const aC = counts('author');
      const vKeys = [...VERDICT_ORDER.filter((v) => vC.has(v)), ...[...vC.keys()].filter((v) => !VERDICT_ORDER.includes(v))];
      const tKeys = [...TF_ORDER.filter((t) => tC.has(t)), ...[...tC.keys()].filter((t) => !TF_ORDER.includes(t)).sort()];
      for (const [k, m] of [['verdict', vC], ['market', mC], ['tf', tC], ['author', aC]]) if (f[k] && !m.has(f[k])) f[k] = '';
      const sel = (key, label, keys, m, show) => `<label>${label}<select data-f="${key}"><option value="">wszystkie</option>${keys.map((v) => `<option value="${esc(v)}"${f[key] === v ? ' selected' : ''}>${esc(show(v))} (${num(m.get(v))})</option>`).join('')}</select></label>`;
      el.innerHTML = `<div class="filters" role="group" aria-label="Filtry historii testów">
          ${sel('verdict', 'Werdykt', vKeys, vC, (v) => v || 'brak')}
          ${sel('market', 'Rynek', [...mC.keys()].sort(), mC, (v) => v || '?')}
          ${sel('tf', 'Interwał', tKeys, tC, (v) => v || '?')}
          ${sel('author', 'Autor', [...aC.keys()].sort(), aC, (v) => authorLabel(v))}
          <button class="btn" type="button" data-act="hist-clear">Wyczyść filtry</button>
        </div>
        <p class="count-line" id="hist-count" aria-live="polite"></p>
        <div class="tbl-wrap"><table class="tbl hist"><thead><tr><th>Kiedy</th><th>Rynek</th><th>Werdykt</th><th>Hipoteza i powód werdyktu</th></tr></thead><tbody id="hist-body"></tbody></table></div>
        <div id="hist-more"></div>`;
    }
    const rows = runs.filter((r) => (!f.verdict || r.verdict === f.verdict) && (!f.market || r.market === f.market) && (!f.tf || r.tf === f.tf) && (!f.author || r.author === f.author));
    const shown = rows.slice(0, S.ui.histLimit);
    $('#hist-count').textContent = rows.length === runs.length
      ? `Wszystkie testy: ${num(runs.length)}${runs.length > shown.length ? `, widać ${num(shown.length)}` : ''}.`
      : `Pasuje ${num(rows.length)} z ${num(runs.length)} testów${rows.length > shown.length ? `, widać ${num(shown.length)}` : ''}.`;
    $('#hist-body').innerHTML = shown.length ? shown.map((r) => {
      const d = parseTs(r.finished || r.started);
      return `<tr>
        <td class="h-when">${esc(dateShort(d))}</td>
        <td class="h-mkt">${esc(r.market || '?')} ${esc(r.tf || '')}<small>${esc(sideLabel(r.side))}</small></td>
        <td class="h-v">${vchip(r.verdict)}</td>
        <td class="h-what"><span class="h-title">${esc(r.title || r.spec_id || 'bez nazwy')}</span><span class="h-reason">${esc(r.reason || '')}${S.lbIndex.has(r.run_id) ? ` <a href="#${lbId(r.run_id)}">pokaż wynik</a>` : ''}</span><span class="h-struct">${structHTML(r.structure)}. Autor: ${esc(authorLabel(r.author))}.</span></td>
      </tr>`;
    }).join('') : '<tr><td colspan="4">Żaden test nie pasuje do filtrów.</td></tr>';
    $('#hist-more').innerHTML = rows.length > shown.length
      ? `<button class="btn" type="button" data-act="hist-more">Pokaż kolejne ${num(Math.min(50, rows.length - shown.length))} (zostało ${num(rows.length - shown.length)})</button>` : '';
  }

  /* =====================================================================
     KOLEJKA
     ===================================================================== */

  function renderQueue() {
    const el = $('#queue');
    const q = arr(S.data.queue);
    const errs = arr(obj(S.data.status).queue_errors);
    let html = '';
    if (errs.length) {
      html += `<div class="alerts" style="margin:0 0 16px">${errs.map((e) => `<p class="err-line"><strong>Niepoprawna hipoteza w kolejce:</strong> ${esc(e.path || '?')}. ${esc(e.error || '')}</p>`).join('')}</div>`;
    }
    if (!q.length) {
      html += emptyOr(['queue'], 'Kolejka jest pusta.', 'Gdy nie ma hipotez od koordynatora, agentów ani od Ciebie, generator przy każdym cyklu losuje nowe połączenie klocków. Nowe pozycje pojawią się tu przy najbliższym cyklu.');
    } else {
      html += `<ol class="queue">${q.map((x) => `<li><div>
        <p class="q-title">${esc(x.title || x.id || 'bez nazwy')}</p>
        <p class="q-meta">${arr(x.markets).map((m) => esc(m)).join(', ') || '?'}; ${arr(x.tfs).map((t) => esc(t)).join(', ') || '?'}; ${esc(sideLabel(x.side))}</p>
        <p class="q-meta">${structHTML(x.structure)}</p>
        <p class="q-src">Autor: ${esc(authorLabel(x.author))}${x.source ? `; źródło: ${esc(x.source)}` : ''}${isNum(x.priority) ? `; priorytet ${num(x.priority)} (1 = najpilniejsze)` : ''}</p>
      </div></li>`).join('')}</ol>`;
    }
    el.innerHTML = html;
  }

  /* =====================================================================
     CMENTARZ
     ===================================================================== */

  function deadGroups() {
    const by = new Map();
    for (const r of arr(S.data.runs)) {
      const k = r.spec_id || r.title || '?';
      let g = by.get(k);
      if (!g) { g = { key: k, runs: [], best: -9, t: 0 }; by.set(k, g); }
      g.runs.push(r);
      g.best = Math.max(g.best, vrank(r.verdict));
      const t = parseTs(r.finished || r.started);
      if (t) g.t = Math.max(g.t, t.getTime());
    }
    return Array.from(by.values()).filter((g) => g.best <= 2).sort((a, b) => b.t - a.t);
  }

  function renderCemetery() {
    const el = $('#cemetery');
    const dead = deadGroups();
    let html = '';
    if (!dead.length) {
      html += emptyOr(['runs'], 'Na cmentarzu jeszcze nikt nie leży.', 'Trafią tu hipotezy, które na wszystkich rynkach skończyły się werdyktem „odrzucona”, „słaba”, „brak danych” albo „błąd”.');
    } else {
      const shown = dead.slice(0, S.ui.graveLimit);
      html += `<ul class="graves">${shown.map((g) => {
        const best = g.runs.slice().sort((a, b) => vrank(b.verdict) - vrank(a.verdict))[0];
        const first = g.runs[0];
        return `<li><span class="cross" aria-hidden="true">†</span><div>
          <p class="g-title">${esc(first.title || first.spec_id || 'bez nazwy')}</p>
          <div class="g-runs">${g.runs.slice(0, 6).map((r) => `<span><span class="g-mkt">${esc(r.market || '?')} ${esc(r.tf || '')}</span>${vchip(r.verdict)}</span>`).join('')}${g.runs.length > 6 ? `<span>i ${num(g.runs.length - 6)} więcej</span>` : ''}</div>
          <p class="g-reason">${esc(best.reason || '')}</p>
          <p class="g-when">${g.t ? esc(dateLong(new Date(g.t))) : ''}${first.author ? `; autor: ${esc(authorLabel(first.author))}` : ''}</p>
        </div></li>`;
      }).join('')}</ul>`;
      if (dead.length > shown.length) html += `<button class="btn" type="button" data-act="grave-more">Pokaż więcej (${num(dead.length - shown.length)})</button>`;
    }

    html += '<h3 class="sub-h">Klocki, z których powstają strategie</h3>';
    const blocks = arr(S.data.blocks);
    if (!blocks.length) {
      html += emptyOr(['blocks'], 'Katalog klocków jest pusty.', 'Pojawi się po pierwszym cyklu: sygnały wejścia, filtry i sposoby wyjścia, z których laboratorium składa hipotezy.');
    } else {
      const entries = blocks.filter((b) => b.kind === 'entry');
      const filters = blocks.filter((b) => b.kind === 'filter');
      const exits = blocks.filter((b) => b.kind === 'exit');
      const other = blocks.filter((b) => !['entry', 'filter', 'exit'].includes(b.kind));
      const tried = entries.filter((b) => +b.runs > 0).length;
      html += `<p class="dek" style="margin-bottom:14px">Wyniki liczymy dla sygnałów wejścia: wypróbowano ${num(tried)} z ${num(entries.length)}. Zakreślone dały wynik obiecujący albo lepszy, a krzyżyk oznacza, że wszystkie próby odpadły.</p>`;
      const sortKey = (b) => [+b.runs > 0 ? 0 : 1, -(+b.runs || 0), -(isNum(b.best_score) ? +b.best_score : -99), String(b.name)];
      const cmp = (a, b) => { const x = sortKey(a); const y = sortKey(b); for (let i = 0; i < x.length; i++) { if (x[i] < y[i]) return -1; if (x[i] > y[i]) return 1; } return 0; };
      const triedList = entries.filter((b) => +b.runs > 0).sort(cmp);
      const untried = entries.filter((b) => !(+b.runs > 0)).sort(cmp);
      const rows = triedList.map((b) => {
        const v = obj(b.verdicts);
        const best = Math.max(-9, ...Object.keys(v).map(vrank));
        const runs = +b.runs || 0;
        const cls = best >= 3 ? 'b-alive' : 'b-dead';
        const info = S.blockInfo.get(String(b.name));
        const d0 = String(b.desc || '');
        const desc = info && info.short !== String(b.name) && d0.startsWith(`${info.short}:`) ? cap(d0.slice(info.short.length + 1).trim()) : d0;
        const tally = Object.entries(v).filter(([, n]) => isNum(n) && +n > 0).sort((a, c) => vrank(c[0]) - vrank(a[0]))
          .map(([k, n]) => `<span>${num(n)} × ${vchip(k)}</span>`).join('');
        const meta = [arr(b.tags).length ? `tagi: ${arr(b.tags).map(esc).join(', ')}` : '', arr(b.tfs).length ? `interwały: ${arr(b.tfs).map(esc).join(', ')}` : '', b.auto === false ? 'tylko na życzenie, generator go nie losuje' : ''].filter(Boolean).join('; ');
        return `<tr class="${cls}">
          <td class="b-cell-name"><span class="b-name">${esc(info ? info.short : b.name)}</span><span class="b-code">${esc(b.name)}</span></td>
          <td class="b-desc">${esc(desc)}${meta ? `<small>${meta}</small>` : ''}</td>
          <td class="n b-cell-runs">${num(runs)}<span class="mob-only"> ${plural(runs, 'próba', 'próby', 'prób')}</span></td>
          <td class="b-out"><span class="b-tally">${tally}</span>${isNum(b.best_score) ? `<small class="untried" data-tip="Ocena porządkuje wyniki: słabszy z wyników TRAIN i VALID (R na transakcję) razy pierwiastek z liczby transakcji rocznie.">najlepsza ocena ${num(b.best_score, 2)}</small>` : ''}</td>
        </tr>`;
      }).join('');
      if (triedList.length) {
        html += `<div class="tbl-wrap"><table class="tbl blocks"><thead><tr><th>Sygnał wejścia</th><th>Opis</th><th class="n">Próby</th><th>Jak się skończyło</th></tr></thead><tbody>${rows}</tbody></table></div>`;
      } else {
        html += empty('Żaden sygnał wejścia nie był jeszcze testowany.', 'Pierwsze wyniki pojawią się tu po pierwszym cyklu.');
      }
      if (untried.length) {
        html += `<p class="untried-list"><b>Jeszcze nie próbowane (${num(untried.length)}):</b> ${untried.map((b) => blk(String(b.name))).join(', ')}. Najedź albo dotknij nazwy, żeby zobaczyć opis.</p>`;
      }
      const list = (bs) => `<ul class="kind-list">${bs.map((b) => `<li><span class="k-name">${esc(S.blockInfo.get(String(b.name))?.short || b.name)}</span> <span class="b-code" style="display:inline;color:var(--ink-3);font-size:13px">${esc(b.name)}</span><span class="k-desc">${esc(b.desc || '')}</span></li>`).join('')}</ul>`;
      if (filters.length || exits.length || other.length) {
        const key = 'blocks-more';
        html += `<details class="fold" data-key="${key}"${S.open.has(key) ? ' open' : ''} style="margin-top:16px"><summary>Filtry (${num(filters.length)}) i wyjścia (${num(exits.length)}), dobierane do sygnałów wejścia</summary>`
          + `${filters.length ? `<h4 class="mini-h" style="margin-top:14px">Filtry</h4>${list(filters)}` : ''}${exits.length ? `<h4 class="mini-h" style="margin-top:18px">Wyjścia sygnałem</h4>${list(exits)}` : ''}${other.length ? `<h4 class="mini-h" style="margin-top:18px">Inne</h4>${list(other)}` : ''}</details>`;
      }
    }
    el.innerHTML = html;
  }

  /* =====================================================================
     NOTATKI AGENTÓW (bezpieczny podzbiór Markdown)
     ===================================================================== */

  function mdInline(t) {
    return String(t).split(/(`[^`]+`)/g).map((part) => {
      if (/^`[^`]+`$/.test(part)) return `<code>${esc(part.slice(1, -1))}</code>`;
      let s = esc(part);
      s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, txt, url) => `<a href="${url}" rel="noopener noreferrer nofollow" target="_blank">${txt}</a>`);
      s = s.replace(/\*\*(?=\S)(.+?)\*\*/g, '<strong>$1</strong>');
      s = s.replace(/__(?=\S)(.+?)__/g, '<strong>$1</strong>');
      s = s.replace(/(^|[^*\w])\*(?=\S)([^*]+?)\*(?![*\w])/g, '$1<em>$2</em>');
      return s;
    }).join('');
  }

  function md(src) {
    const lines = String(src ?? '').replace(/\r\n?/g, '\n').split('\n');
    let html = '';
    let para = [];
    let list = null;
    const flushPara = () => { if (para.length) { html += `<p>${mdInline(para.join(' '))}</p>`; para = []; } };
    const flushList = () => { if (list) { html += `<${list.t}>${list.items.map((i) => `<li>${mdInline(i)}</li>`).join('')}</${list.t}>`; list = null; } };
    for (const raw of lines) {
      const line = raw.replace(/\s+$/, '');
      let m;
      if (!line.trim()) { flushPara(); flushList(); continue; }
      if ((m = /^(#{1,6})\s+(.*)$/.exec(line))) {
        flushPara(); flushList();
        const lvl = Math.min(6, m[1].length + 2);
        html += `<h${lvl}>${mdInline(m[2].replace(/\s#+\s*$/, ''))}</h${lvl}>`;
        continue;
      }
      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { flushPara(); flushList(); html += '<hr>'; continue; }
      if ((m = /^\s*[-*+]\s+(.*)$/.exec(line))) {
        flushPara();
        if (!list || list.t !== 'ul') { flushList(); list = { t: 'ul', items: [] }; }
        list.items.push(m[1]);
        continue;
      }
      if ((m = /^\s*\d+[.)]\s+(.*)$/.exec(line))) {
        flushPara();
        if (!list || list.t !== 'ol') { flushList(); list = { t: 'ol', items: [] }; }
        list.items.push(m[1]);
        continue;
      }
      if ((m = /^\s*>\s?(.*)$/.exec(line))) { flushPara(); flushList(); html += `<blockquote><p>${mdInline(m[1])}</p></blockquote>`; continue; }
      if (list && /^\s{2,}\S/.test(raw)) { list.items[list.items.length - 1] += ` ${line.trim()}`; continue; }
      flushList();
      para.push(line.trim());
    }
    flushPara();
    flushList();
    return html;
  }

  function noteDate(name) {
    const d = parseTs(/^\d{4}-\d{2}-\d{2}$/.test(String(name)) ? `${name}T12:00:00Z` : null);
    return d ? `${cap(WEEKDAYS[d.getDay()])}, ${dateLong(d)}` : esc(name || 'bez daty');
  }

  function renderDigest() {
    const el = $('#digest');
    const notes = arr(S.data.digest);
    if (!notes.length) {
      el.innerHTML = emptyOr(['digest'], 'Jeszcze nie ma notatek.', 'Agenci AI piszą podsumowanie raz dziennie. Pierwsza notatka pojawi się po pierwszej pełnej dobie pracy laboratorium.');
      return;
    }
    const [first, ...rest] = notes;
    let html = `<div class="notes"><article class="note-entry"><p class="note-date">${noteDate(first.name)}</p><div class="md">${md(first.text)}</div></article>`;
    html += rest.map((n) => {
      const key = `note:${n.name}`;
      return `<details class="fold note-old" data-key="${esc(key)}"${S.open.has(key) ? ' open' : ''}><summary>${noteDate(n.name)}</summary><div class="md">${md(n.text)}</div></details>`;
    }).join('');
    el.innerHTML = `${html}</div>`;
  }

  /* =====================================================================
     FINALIŚCI, HOLDOUT, TEST W PRZÓD
     ===================================================================== */

  function shadowFor(f) {
    const sh = arr(S.data.shadow);
    return sh.find((s) => s.strategy_hash && s.strategy_hash === f.strategy_hash)
      || sh.find((s) => s.title === f.title && s.market === f.market && s.tf === f.tf) || null;
  }

  function stepsHTML(f, sh) {
    const st = String(f.status || '');
    const h = f.holdout && typeof f.holdout === 'object' ? f.holdout : null;
    const hFail = st === 'holdout niezaliczony' || (h && h.pass_ === false);
    const hPass = st === 'holdout zaliczony' || st === 'w teście w przód' || (h && h.pass_ === true) || !!sh;
    const rejectedEarly = st === 'odrzucony' && !h;
    const s = [
      ['Kandydat', 'done'],
      ['Finalista', rejectedEarly ? 'fail' : 'done'],
      ['HOLDOUT', rejectedEarly ? '' : hFail ? 'fail' : hPass ? 'done' : 'cur'],
      ['Test w przód', hPass && !hFail ? (sh || st === 'w teście w przód' ? 'cur' : 'cur') : ''],
    ];
    return `<ol class="steps" aria-label="Etapy">${s.map(([n, c], i) => `<li class="${c}"><span class="sn" aria-hidden="true">${c === 'done' ? '✓' : c === 'fail' ? '✗' : i + 1}</span>${n}${c === 'done' ? '<span class="visually-hidden">: zaliczone</span>' : c === 'fail' ? '<span class="visually-hidden">: niezaliczone</span>' : c === 'cur' ? '<span class="visually-hidden">: trwa</span>' : ''}</li>`).join('')}</ol>`;
  }

  function sideWord(x) {
    if (x === 1 || x === '1' || x === 'long') return 'long';
    if (x === -1 || x === '-1' || x === 'short') return 'short';
    return String(x ?? '?');
  }

  function renderFinalists() {
    const el = $('#finalists');
    const fins = arr(S.data.finalists);
    const shadows = arr(S.data.shadow);
    if (!fins.length && !shadows.length) {
      el.innerHTML = emptyOr(['finalists', 'shadow'], 'Nie ma jeszcze finalistów.', 'Finalistą zostaje mocny kandydat wybrany przez komisję agentów. Wtedy raz sprawdzamy go na zablokowanych danych od 2025 r., a jeśli zda, zaczyna test w przód na nowych danych.');
      return;
    }
    const used = new Set();
    let html = fins.map((f) => {
      const sh = shadowFor(f);
      if (sh) used.add(sh);
      return finHTML(f, sh);
    }).join('');
    html += shadows.filter((s) => !used.has(s)).map((s) => finHTML({ title: s.title, market: s.market, tf: s.tf, status: 'w teście w przód', strategy_hash: s.strategy_hash }, s)).join('');
    el.innerHTML = html;
    mountCharts(el);
  }

  function finHTML(f, sh) {
    const st = FIN_STATUS[f.status] || { cls: 'wait', desc: '' };
    const h = f.holdout && typeof f.holdout === 'object' ? f.holdout : null;
    const lb = S.lbIndex.get(f.run_id);
    const proposed = parseTs(f.proposed_at);
    let html = `<article class="fin">${stepsHTML(f, sh)}
      <h3 class="fin-title">${esc(f.title || f.spec_id || 'bez nazwy')}</h3>
      <p class="fin-meta">${mktSpan(f.market)}, ${esc(tfLabel(f.tf))}${f.side ? `, ${esc(sideLabel(f.side))}` : ''}.${proposed || f.proposed_by ? ` Zgłoszenie: ${[proposed ? esc(dateLong(proposed)) : '', f.proposed_by ? esc(authorLabel(f.proposed_by)) : ''].filter(Boolean).join(', ')}.` : ''}${lb ? ` <a href="#${lbId(f.run_id)}">Wynik w znaleziskach</a>` : ''}</p>
      <p class="fin-status"><span class="fstat ${st.cls}">${esc(f.status || 'status nieznany')}</span>${st.desc ? `<span class="fs-desc">${st.desc}</span>` : ''}</p>`;

    if (h) {
      const yearly = Object.entries(obj(h.yearly)).filter(([, v]) => isNum(v)).sort((a, b) => (a[0] > b[0] ? 1 : -1));
      html += `<div class="fin-part"><h4>HOLDOUT${h.period ? `: ${esc(isoToPl(h.period))}` : ''}</h4>
        <p>${isNum(h.n) ? `${pl(h.n, 'transakcja', 'transakcje', 'transakcji')}, ` : ''}średnio <b>${neg(h.Rtr, fR(h.Rtr))}</b> na transakcję, razem ${neg(h.sumR, fR(h.sumR, 1))}.${isNum(h.mexc_Rtr) ? ` Z kosztami MEXC: ${neg(h.mexc_Rtr, fR(h.mexc_Rtr))} na transakcję.` : ''}</p>
        ${yearly.length ? `<p>Po latach: ${yearly.map(([y, v]) => `${esc(y)}: ${neg(v, fR(v, 1))}`).join('; ')}.</p>` : ''}
        ${lb ? `<p class="note">Dla porównania w testach: TRAIN ${fR(obj(lb.best).train_Rtr)}, VALID ${fR(obj(lb.best).valid_Rtr)} na transakcję.</p>` : ''}`;
      if (arr(h.equity).length > 1) {
        const key = esc(f.strategy_hash || f.run_id);
        html += `<p class="chart-cap" style="margin-top:12px"><span class="key"><i class="k-hold"></i>HOLDOUT, od 2025</span><span>Wynik narastająco, w R</span></p>
          <div class="chart" data-chart="h-equity" data-src="fin" data-run="${key}" tabindex="0" role="img" aria-label="${esc(`Wynik narastająco w HOLDOUT: na końcu ${fR(arr(h.equity)[arr(h.equity).length - 1][1], 1)}.`)}"></div>`;
      }
      html += '</div>';
    } else if (f.status === 'czeka na holdout') {
      html += '<div class="fin-part"><p>Czeka na jeden test na danych od 2025 r. Uruchamia go ręcznie zadanie „holdout”, raz dla każdej strategii. Wyniku nie da się potem „poprawić”.</p></div>';
    }

    if (sh) {
      const since = parseTs(sh.since);
      const n = isNum(sh.n) ? +sh.n : arr(sh.trades).length;
      html += `<div class="fin-part"><h4>Test w przód${since ? ` od ${esc(dateLong(since))}` : ''}</h4>
        <p>${pl(n, 'transakcja', 'transakcje', 'transakcji')}, razem <b>${neg(sh.sumR, fR(sh.sumR, 1))}</b>, średnio ${neg(sh.Rtr, fR(sh.Rtr))} na transakcję${isNum(sh.expected_Rtr) ? ` (w testach było ${fR(sh.expected_Rtr)})` : ''}.</p>
        <p class="note">${n < 30 ? `To jeszcze za mało transakcji, żeby oceniać; wiarygodna ocena wymaga około 30. Pojedyncza transakcja może tu wszystko zmienić.` : 'Próbka jest już na tyle duża, że porównanie z wynikiem z testów zaczyna mieć sens.'}</p>`;
      const op = sh.open && typeof sh.open === 'object' ? sh.open : null;
      if (op) {
        const ets = parseTs(op.ets);
        const ep = Number(op.ep);
        html += `<p>Otwarta pozycja: <b>${esc(sideWord(op.side))}</b>${ets ? ` od ${esc(when(ets))}` : ''}${isNum(op.ep) ? `, cena wejścia ${num(ep, ep >= 10000 ? 0 : ep >= 100 ? 2 : 4)}` : ''}.</p>`;
      } else {
        html += '<p>Teraz bez otwartej pozycji.</p>';
      }
      const trades = arr(sh.trades).slice(-12).reverse();
      if (trades.length) {
        html += `<div class="tbl-wrap" style="margin-top:10px"><table class="tbl compact"><thead><tr><th>Wejście</th><th>Wyjście</th><th>Strona</th><th class="n">Wynik</th></tr></thead><tbody>${trades.map((t) => `<tr><td>${esc(dateShort(parseTs(t.ets)))}</td><td>${esc(dateShort(parseTs(t.xts)))}</td><td>${esc(sideWord(t.side))}</td><td class="n">${neg(t.R, fR(t.R))}</td></tr>`).join('')}</tbody></table></div>`;
      }
      const upd = parseTs(sh.updated);
      if (upd) html += `<p class="note" style="margin-top:6px">Stan testu z ${esc(when(upd))}.</p>`;
      html += '</div>';
    }
    return `${html}</article>`;
  }

  /* =====================================================================
     PORTFEL
     ===================================================================== */

  function renderPortfolio() {
    const el = $('#portfolio');
    const p = obj(S.data.portfolio);
    const members = arr(p.members);
    if (!members.length) {
      el.innerHTML = emptyOr(['portfolio'], 'Szacunku portfela jeszcze nie ma.', 'Pojawi się, gdy laboratorium znajdzie co najmniej dwie mocne strategie, które mało od siebie zależą. Zobaczysz wtedy, jak mogłyby działać razem przy wspólnym limicie obsunięcia.');
      return;
    }
    const e = obj(p.est);
    let html = '';
    if (isNum(e.monthly_pct)) {
      html += `<p class="pf-lead">Razem ok. <b>${fPct(e.monthly_pct, 1)} miesięcznie</b>${isNum(e.max_dd_pct) ? ` przy największym obsunięciu ${fPct(e.max_dd_pct, 0)}` : ''}.</p>`;
    }
    const bits = [];
    if (isNum(e.worst_month_pct)) bits.push(`Najgorszy miesiąc: ${neg(e.worst_month_pct, fPct(e.worst_month_pct, 1, true))}.`);
    if (isNum(e.pos_months_frac)) bits.push(`Na plusie ${fPct(e.pos_months_frac * 100, 0)} miesięcy.`);
    if (isNum(e.sharpe_ann)) bits.push(`Sharpe roczny ${num(e.sharpe_ann, 1)} (zysk w stosunku do wahań; powyżej 1 to dobry wynik).`);
    if (bits.length) html += `<p style="margin-top:6px;max-width:66ch">${bits.join(' ')}</p>`;
    html += `<p class="pf-note">${p.note ? esc(p.note) : 'Szacunek w próbie, nie prognoza.'}${isNum(p.risk_budget_dd) ? ` Limit obsunięcia całego portfela: ${fPct(p.risk_budget_dd * 100, 0)}.` : ''}</p>`;

    html += `<h3 class="mini-h" style="margin-top:26px">Składniki</h3><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Strategia</th><th>Rynek</th><th class="n">Ryzyko na transakcję</th><th class="n">Średnio na transakcję</th><th class="n">Największa korelacja</th></tr></thead><tbody>${members.map((m) => `<tr>
      <td>${S.lbIndex.has(m.run_id) ? `<a href="#${lbId(m.run_id)}">${esc(m.title || m.run_id)}</a>` : esc(m.title || m.run_id || '?')}</td>
      <td>${esc(m.market || '?')} ${esc(m.tf || '')}</td>
      <td class="n">${fPct(m.weight_risk_pct, 1)}</td>
      <td class="n">${neg(m.Rtr, fR(m.Rtr))}</td>
      <td class="n">${num(m.corr_max, 2)}</td></tr>`).join('')}</tbody></table></div>
      <p class="note" style="color:var(--ink-2);font-size:14.5px;margin-top:6px;max-width:66ch">Korelacja mówi, jak bardzo strategie zarabiają i tracą w tych samych momentach: 0 to niezależnie, 1 to zawsze razem. Im niższa, tym lepiej dla portfela.</p>`;

    const eq = arr(p.equity).filter((x) => ym(arr(x)[0]) && isNum(arr(x)[1]));
    if (eq.length > 1) {
      html += `<h3 class="mini-h" style="margin-top:26px">Wynik narastająco, w %</h3>
        <p class="chart-cap"><span class="key"><i class="k-train"></i>TRAIN, do 2020</span><span class="key"><i class="k-valid"></i>VALID, 2021–2024</span></p>
        <div class="chart" data-chart="p-equity" data-src="pf" data-run="pf" tabindex="0" role="img" aria-label="${esc(`Portfel: wynik narastająco, na końcu ${fPct(eq[eq.length - 1][1], 0, true)}.`)}"></div>`;
    }
    const corr = arr(p.corr);
    if (corr.length && corr.length === members.length) {
      const key = 'pf-corr';
      html += `<details class="fold" data-key="${key}"${S.open.has(key) ? ' open' : ''} style="margin-top:14px"><summary>Tabela korelacji między strategiami</summary><div class="tbl-wrap"><table class="tbl compact"><thead><tr><th></th>${members.map((m, i) => `<th class="n">${i + 1}</th>`).join('')}</tr></thead><tbody>${corr.map((row, i) => `<tr><td>${i + 1}. ${esc(members[i].title || '?')}</td>${arr(row).map((v) => `<td class="n">${num(v, 2)}</td>`).join('')}</tr>`).join('')}</tbody></table></div></details>`;
    }
    el.innerHTML = html;
    mountCharts(el);
  }

  /* =====================================================================
     JAK TO DZIAŁA
     ===================================================================== */

  function renderHowStatic() {
    const vl = $('#how-verdicts');
    if (vl) {
      vl.innerHTML = ['odrzucona', 'słaba', 'obiecująca', 'kandydat', 'mocny kandydat', 'brak danych', 'błąd']
        .map((v) => `<li><span>${vchip(v)}</span><span class="ld">${esc(VERDICTS[v].desc)}</span></li>`).join('');
    }
    const cl = $('#how-crit');
    if (cl) cl.innerHTML = CRIT.map(([id, name, desc]) => `<li><b><small>${id}</small>${esc(name)}</b><span>${esc(desc)}</span></li>`).join('');
  }

  function renderHowDynamic() {
    const p = obj(obj(S.data.status).protocol);
    const set = (id, v) => { const el = document.getElementById(id); if (el && v) el.textContent = isoToPl(v); };
    set('how-train', p.train);
    set('how-valid', p.valid);
    if (p.holdout) set('how-hold', String(p.holdout).replace(/\s*\(zablokowany\)\s*/, ''));
  }

  function renderNavCounts() {
    const set = (k, n) => { const el = $(`[data-cnt="${k}"]`); if (el) el.textContent = n ? num(n) : ''; };
    const c = obj(obj(S.data.status).counters);
    set('lb', arr(S.data.leaderboard).length);
    set('nov', arr(S.data.nowosci).length);
    set('feed', arr(S.data.activity).length);
    set('runs', isNum(c.runs) ? +c.runs : arr(S.data.runs).length);
    set('queue', arr(S.data.queue).length);
    set('dead', deadGroups().length);
    set('digest', arr(S.data.digest).length);
    set('fin', arr(S.data.finalists).length);
  }

  /* =====================================================================
     Wykresy (SVG)
     ===================================================================== */

  const charts = new Map();
  let chartSeq = 0;

  function niceTicks(lo, hi, count) {
    if (lo === hi) { hi = lo + 1; }
    const raw = (hi - lo) / Math.max(1, count - 1);
    const mag = 10 ** Math.floor(Math.log10(raw));
    const n = raw / mag;
    const step = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
    const a = Math.floor(lo / step + 1e-9) * step;
    const b = Math.ceil(hi / step - 1e-9) * step;
    const out = [];
    for (let v = a; v <= b + step / 2; v += step) out.push(Math.abs(v) < step / 1e6 ? 0 : v);
    return { ticks: out, step };
  }
  const decFor = (step) => {
    for (let d = 0; d < 3; d++) {
      const m = step * 10 ** d;
      if (Math.abs(m - Math.round(m)) < 1e-9) return d;
    }
    return 2;
  };

  function periodOf(idx) {
    if (idx >= HOLDOUT_START_IDX) return 'HOLDOUT';
    if (idx >= VALID_START_IDX) return 'VALID';
    return 'TRAIN';
  }

  function lineChart(W, series, o) {
    const H = W < 480 ? 196 : 236;
    const ml = 40;
    const mr = W < 420 ? 50 : 64;
    const mt = 24;
    const mb = 26;
    const pw = Math.max(40, W - ml - mr);
    const ph = H - mt - mb;
    const i0 = series[0].i;
    const i1 = series[series.length - 1].i;
    const span = Math.max(1, i1 - i0);
    const X = (i) => ml + ((i - i0) / span) * pw;
    const vs = series.map((p) => p.v);
    const { ticks, step } = niceTicks(Math.min(0, ...vs), Math.max(0, ...vs), H < 210 ? 4 : 5);
    const lo = ticks[0];
    const hi = ticks[ticks.length - 1];
    const Y = (v) => mt + ((hi - v) / (hi - lo || 1)) * ph;
    const dec = decFor(step);
    let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true">`;

    const bands = o.bands === 'hold'
      ? [{ from: -1e9, to: 1e9, cls: 'c-band-hold', lbl: 'HOLDOUT' }]
      : [{ from: -1e9, to: TRAIN_END_IDX, cls: 'c-band-train', lbl: 'TRAIN' }, { from: VALID_START_IDX, to: VALID_END_IDX, cls: 'c-band-valid', lbl: 'VALID' }];
    for (const b of bands) {
      const a = Math.max(i0, b.from);
      const z = Math.min(i1, b.to);
      if (z < a) continue;
      const xa = a <= i0 ? ml : X(a - 0.5);
      const xz = z >= i1 ? ml + pw : X(z + 0.5);
      s += `<rect class="${b.cls}" x="${xa.toFixed(1)}" y="${mt}" width="${Math.max(0, xz - xa).toFixed(1)}" height="${ph}"/>`;
      if (xz - xa > 52) s += `<text class="c-band-lbl" x="${(xa + 6).toFixed(1)}" y="${mt - 8}">${b.lbl}</text>`;
    }
    for (const t of ticks) {
      const y = Y(t).toFixed(1);
      s += `<line class="${t === 0 ? 'c-zero' : 'c-grid'}" x1="${ml}" x2="${ml + pw}" y1="${y}" y2="${y}"/>`;
      s += `<text class="c-axis" x="${ml - 7}" y="${(+y + 4).toFixed(1)}" text-anchor="end">${num(t, dec)}</text>`;
    }
    const y0 = Math.ceil(i0 / 12);
    const y1 = Math.floor(i1 / 12);
    const pxYear = (12 * pw) / span;
    const every = pxYear < 26 ? 4 : pxYear < 40 ? 2 : 1;
    for (let y = y0; y <= y1; y++) {
      if (every > 1 && y % every !== 0) continue;
      const x = X(y * 12);
      s += `<line class="c-grid" x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${mt + ph}" y2="${mt + ph + 4}"/>`;
      s += `<text class="c-axis" x="${x.toFixed(1)}" y="${H - 6}" text-anchor="middle">${y}</text>`;
    }
    const d = series.map((p, k) => `${k ? 'L' : 'M'}${X(p.i).toFixed(1)},${Y(p.v).toFixed(1)}`).join('');
    s += `<path class="c-line" d="${d}"/>`;
    const last = series[series.length - 1];
    const lx = X(last.i);
    const ly = Y(last.v);
    s += `<circle class="c-end" cx="${lx.toFixed(1)}" cy="${ly.toFixed(1)}" r="4"/>`;
    s += `<text class="c-end-lbl" x="${(lx + 8).toFixed(1)}" y="${(ly + 4).toFixed(1)}">${num(last.v, Math.abs(last.v) >= 100 ? 0 : 1, true)}${o.unit === '%' ? '%' : ' R'}</text>`;
    s += `<line class="c-xh" x1="0" x2="0" y1="${mt}" y2="${mt + ph}" visibility="hidden"/><circle class="c-xd" r="4" cx="0" cy="0" visibility="hidden"/>`;
    s += '</svg>';
    const unit = o.unit === '%' ? '%' : ' R';
    const pts = series.map((p) => ({
      x: X(p.i), y: Y(p.v),
      tip: [`${num(p.v, 1, true)}${unit} narastająco`, `${ymLabel(p.i)}, ${o.bands === 'hold' ? 'HOLDOUT' : periodOf(p.i)}`],
    }));
    return { svg: s, pts, kind: 'line' };
  }

  function barChart(W, items) {
    const H = 178;
    // na szerokim ekranie pole wykresu pokrywa się z wykresem narastającym powyżej
    const ml = W >= 560 ? 40 : 4;
    const mr = W >= 560 ? 64 : 4;
    const mt = 26;
    const mb = 24;
    const pw = W - ml - mr;
    const ph = H - mt - mb;
    const n = items.length;
    const slot = pw / n;
    const bw = Math.max(6, Math.min(24, slot * 0.56));
    const vs = items.map((x) => x.v);
    let lo = Math.min(0, ...vs);
    let hi = Math.max(0, ...vs);
    const pad = (hi - lo || 1) * 0.16;
    if (hi > 0) hi += pad;
    if (lo < 0) lo -= pad;
    const Y = (v) => mt + ((hi - v) / (hi - lo || 1)) * ph;
    const yz = Y(0);
    let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" aria-hidden="true">`;
    // tła okresów (sąsiednie lata tego samego okresu łączymy)
    let k = 0;
    while (k < n) {
      let j = k;
      while (j + 1 < n && items[j + 1].band === items[k].band) j++;
      const xa = ml + k * slot;
      const xz = ml + (j + 1) * slot;
      const cls = { train: 'c-band-train', valid: 'c-band-valid', hold: 'c-band-hold' }[items[k].band] || 'c-band-train';
      s += `<rect class="${cls}" x="${xa.toFixed(1)}" y="${mt}" width="${(xz - xa - 1).toFixed(1)}" height="${ph}"/>`;
      if (xz - xa > 52) s += `<text class="c-band-lbl" x="${(xa + 6).toFixed(1)}" y="${mt - 9}">${{ train: 'TRAIN', valid: 'VALID', hold: 'HOLDOUT' }[items[k].band] || ''}</text>`;
      k = j + 1;
    }
    s += `<line class="c-zero" x1="${ml}" x2="${ml + pw}" y1="${yz.toFixed(1)}" y2="${yz.toFixed(1)}"/>`;
    const small = slot < 34;
    const pts = [];
    items.forEach((it, i) => {
      const cx = ml + i * slot + slot / 2;
      const x = cx - bw / 2;
      const yv = Y(it.v);
      const h = Math.abs(yv - yz);
      const r = Math.min(4, h, bw / 2);
      let path;
      if (it.v >= 0) {
        path = `M${x.toFixed(1)},${yz.toFixed(1)}V${(yv + r).toFixed(1)}Q${x.toFixed(1)},${yv.toFixed(1)} ${(x + r).toFixed(1)},${yv.toFixed(1)}H${(x + bw - r).toFixed(1)}Q${(x + bw).toFixed(1)},${yv.toFixed(1)} ${(x + bw).toFixed(1)},${(yv + r).toFixed(1)}V${yz.toFixed(1)}Z`;
      } else {
        path = `M${x.toFixed(1)},${yz.toFixed(1)}V${(yv - r).toFixed(1)}Q${x.toFixed(1)},${yv.toFixed(1)} ${(x + r).toFixed(1)},${yv.toFixed(1)}H${(x + bw - r).toFixed(1)}Q${(x + bw).toFixed(1)},${yv.toFixed(1)} ${(x + bw).toFixed(1)},${(yv - r).toFixed(1)}V${yz.toFixed(1)}Z`;
      }
      s += `<path class="c-bar ${it.v >= 0 ? 'c-bar-pos' : 'c-bar-neg'}" data-i="${i}" d="${path}"/>`;
      const lbl = num(it.v, Math.abs(it.v) >= 100 || small ? 0 : 1, true);
      if (!(slot < 26)) {
        s += `<text class="c-val" x="${cx.toFixed(1)}" y="${(it.v >= 0 ? yv - 5 : yv + 13).toFixed(1)}" text-anchor="middle"${small ? ' font-size="10.5"' : ''}>${lbl}</text>`;
      }
      s += `<text class="c-axis" x="${cx.toFixed(1)}" y="${H - 6}" text-anchor="middle">${small ? `’${String(it.label).slice(-2)}` : esc(it.label)}</text>`;
      pts.push({ x: cx, y: Math.min(yv, yz), tip: [`${num(it.v, 1, true)} R`, `rok ${it.label}, ${{ train: 'TRAIN', valid: 'VALID', hold: 'HOLDOUT' }[it.band] || ''}`] });
    });
    s += '</svg>';
    return { svg: s, pts, kind: 'bars' };
  }

  function equityPoints(list, allowHoldout) {
    return arr(list).map((p) => { const q = ym(arr(p)[0]); return q && isNum(arr(p)[1]) ? { i: q.idx, v: Number(arr(p)[1]) } : null; })
      .filter((p) => p && (allowHoldout || p.i < HOLDOUT_START_IDX))
      .sort((a, b) => a.i - b.i);
  }

  function drawChart(el) {
    const kind = el.dataset.chart;
    const W = Math.floor(el.clientWidth);
    if (!W || W < 60) return;
    const rec = findRecord(el.dataset.src, el.dataset.run);
    if (!rec) return;
    let out = null;
    if (kind === 'equity') {
      const pts = equityPoints(rec.equity, false);
      if (pts.length > 1) out = lineChart(W, pts, { unit: 'R' });
    } else if (kind === 'years') {
      const items = Object.entries(obj(obj(rec.best).yearly_R)).filter(([y, v]) => /^\d{4}$/.test(y) && +y < 2025 && isNum(v))
        .sort((a, b) => a[0] - b[0]).map(([y, v]) => ({ label: y, v: Number(v), band: +y <= 2020 ? 'train' : 'valid' }));
      if (items.length) out = barChart(W, items);
    } else if (kind === 'h-equity') {
      const pts = equityPoints(obj(rec.holdout).equity, true);
      if (pts.length > 1) out = lineChart(W, pts, { unit: 'R', bands: 'hold' });
    } else if (kind === 'p-equity') {
      const pts = equityPoints(rec.equity, false);
      if (pts.length > 1) out = lineChart(W, pts, { unit: '%' });
    }
    if (!out) { el.innerHTML = '<p class="note">Za mało danych do wykresu.</p>'; return; }
    el.innerHTML = out.svg;
    el.dataset.w = W;
    registerChart(el, { kind: out.kind, pts: out.pts, svg: $('svg', el) });
  }

  function mountCharts(root) {
    $$('[data-chart]', root).forEach((el) => {
      drawChart(el);
      if (resizeObs) resizeObs.observe(el);
    });
  }

  function registerChart(el, c) {
    if (!el.dataset.cid) el.dataset.cid = String(++chartSeq);
    c.el = el;
    c.idx = -1;
    charts.set(el.dataset.cid, c);
    if (el.dataset.bound) return;
    el.dataset.bound = '1';
    const onMove = (e) => {
      const ch = charts.get(el.dataset.cid);
      if (!ch || !ch.svg || !ch.pts.length) return;
      const r = ch.svg.getBoundingClientRect();
      const x = e.clientX - r.left;
      let best = -1;
      let bd = Infinity;
      for (let i = 0; i < ch.pts.length; i++) {
        const dd = Math.abs(ch.pts[i].x - x);
        if (dd < bd) { bd = dd; best = i; }
      }
      if (best < 0 || (ch.maxDist && bd > ch.maxDist)) { clearChartFocus(ch); return; }
      focusChartPoint(ch, best);
    };
    el.addEventListener('pointermove', onMove);
    el.addEventListener('pointerdown', onMove);
    el.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') { const ch = charts.get(el.dataset.cid); if (ch) clearChartFocus(ch); } });
    el.addEventListener('keydown', (e) => {
      const ch = charts.get(el.dataset.cid);
      if (!ch || !ch.pts.length) return;
      let i = ch.idx;
      if (e.key === 'ArrowRight') i = i < 0 ? 0 : Math.min(ch.pts.length - 1, i + 1);
      else if (e.key === 'ArrowLeft') i = i < 0 ? ch.pts.length - 1 : Math.max(0, i - 1);
      else if (e.key === 'Home') i = 0;
      else if (e.key === 'End') i = ch.pts.length - 1;
      else if (e.key === 'Escape') { clearChartFocus(ch); return; }
      else return;
      e.preventDefault();
      focusChartPoint(ch, i);
    });
    el.addEventListener('blur', () => { const ch = charts.get(el.dataset.cid); if (ch) clearChartFocus(ch); });
  }

  function focusChartPoint(ch, i) {
    ch.idx = i;
    const p = ch.pts[i];
    const svg = ch.svg;
    if (!svg) return;
    if (ch.kind === 'line') {
      const xh = $('.c-xh', svg);
      const xd = $('.c-xd', svg);
      if (xh) { xh.setAttribute('x1', p.x); xh.setAttribute('x2', p.x); xh.setAttribute('visibility', 'visible'); }
      if (xd) { xd.setAttribute('cx', p.x); xd.setAttribute('cy', p.y); xd.setAttribute('visibility', 'visible'); }
    } else if (ch.kind === 'bars') {
      $$('.c-bar', svg).forEach((b) => b.classList.toggle('on', +b.dataset.i === i));
    } else if (ch.kind === 'strip') {
      const hl = $('.st-hover', svg);
      if (hl) { hl.setAttribute('x1', p.x); hl.setAttribute('x2', p.x); hl.setAttribute('visibility', 'visible'); }
    }
    const r = svg.getBoundingClientRect();
    showTipAt(r.left + p.x, r.top + p.y, p.tip, ch);
  }

  function clearChartFocus(ch) {
    ch.idx = -1;
    const svg = ch.svg;
    if (svg) {
      $$('.c-xh, .c-xd, .st-hover', svg).forEach((n) => n.setAttribute('visibility', 'hidden'));
      $$('.c-bar.on', svg).forEach((b) => b.classList.remove('on'));
    }
    if (tipOwner === ch) hideTip();
  }

  /* =====================================================================
     Dymki
     ===================================================================== */

  const tipEl = document.createElement('div');
  tipEl.className = 'tip';
  tipEl.id = 'dymek';
  tipEl.setAttribute('role', 'tooltip');
  tipEl.hidden = true;
  let tipOwner = null;

  function placeTip(x, y) {
    const w = tipEl.offsetWidth;
    const h = tipEl.offsetHeight;
    const vw = document.documentElement.clientWidth;
    let left = Math.round(x - w / 2);
    left = Math.max(8, Math.min(vw - w - 8, left));
    let top = Math.round(y - h - 12);
    if (top < 8) top = Math.round(y + 18);
    tipEl.style.left = `${left}px`;
    tipEl.style.top = `${top}px`;
  }

  function showTipAt(x, y, lines, owner) {
    tipEl.replaceChildren();
    lines.forEach((ln, k) => {
      const n = document.createElement(k === 0 && lines.length > 1 ? 'strong' : 'span');
      n.textContent = ln;
      if (k > 0) { n.className = 'tip-sub'; n.style.display = 'block'; }
      tipEl.append(n);
    });
    tipEl.hidden = false;
    tipOwner = owner || null;
    placeTip(x, y);
  }

  function showTipFor(el) {
    const text = el.getAttribute('data-tip');
    if (!text) return;
    tipEl.replaceChildren(document.createTextNode(text));
    tipEl.hidden = false;
    tipOwner = el;
    const r = el.getBoundingClientRect();
    placeTip(r.left + r.width / 2, r.top);
  }

  function hideTip() {
    tipEl.hidden = true;
    tipOwner = null;
  }

  /* =====================================================================
     Zdarzenia
     ===================================================================== */

  function openAncestors(el) {
    for (let d = el.closest('details'); d; d = d.parentElement && d.parentElement.closest('details')) {
      if (!d.open) d.open = true;
    }
  }

  function jumpToHash() {
    const id = decodeURIComponent(location.hash.slice(1));
    if (!id) return;
    revealLB(id);
    const t = document.getElementById(id);
    if (!t) return;
    openAncestors(t);
    requestAnimationFrame(() => t.scrollIntoView({ block: 'start' }));
  }

  let resizeObs = null;

  function bindEvents() {
    document.addEventListener('click', (e) => {
      const act = e.target.closest('[data-act]');
      if (act) {
        const a = act.dataset.act;
        const focusNth = (sel, i) => { const n = $$(sel)[i]; if (n) { n.setAttribute('tabindex', '-1'); n.focus({ preventScroll: false }); } };
        if (a === 'nov-more') { S.ui.novLimit += 10; renderNov(); }
        if (a === 'lb-more') { const i = $$('#lb > .find').length; S.ui.lbLimit += 10; renderLB(); focusNth('#lb > .find', i); }
        else if (a === 'feed-more') { const i = $$('#feed .feed > li').length; S.ui.feedLimit += 50; renderFeed(); focusNth('#feed .feed > li', i); }
        else if (a === 'hist-more') { const i = $$('#hist-body > tr').length; S.ui.histLimit += 50; renderHistory(false); focusNth('#hist-body > tr', i); }
        else if (a === 'hist-clear') {
          S.ui.hist = { verdict: '', market: '', tf: '', author: '' };
          $$('#history select[data-f]').forEach((s) => { s.value = ''; });
          S.ui.histLimit = 50;
          renderHistory(false);
        } else if (a === 'grave-more') { const i = $$('#cemetery .graves > li').length; S.ui.graveLimit += 20; renderCemetery(); focusNth('#cemetery .graves > li', i); }
        return;
      }
      const link = e.target.closest('a[href^="#"]');
      if (link) {
        const id = decodeURIComponent(link.getAttribute('href').slice(1));
        const existed = !!(id && document.getElementById(id));
        if (id && !existed) revealLB(id);
        const t = id && document.getElementById(id);
        if (t) {
          const wasHidden = !existed || !!t.closest('details:not([open])');
          openAncestors(t);
          if (wasHidden) {
            e.preventDefault();
            history.replaceState(null, '', `#${id}`);
            requestAnimationFrame(() => t.scrollIntoView({ block: 'start' }));
          }
        }
        return;
      }
      // dotknięcie elementu z dymkiem (telefon)
      const tipT = e.target.closest('[data-tip]');
      if (tipT && !e.target.closest('summary, button, select, input')) {
        if (tipOwner === tipT && !tipEl.hidden) hideTip(); else showTipFor(tipT);
      } else if (!e.target.closest('[data-cid]')) {
        hideTip();
      }
    });

    document.addEventListener('change', (e) => {
      const sel = e.target.closest('select[data-f]');
      if (!sel) return;
      S.ui.hist[sel.dataset.f] = sel.value;
      S.ui.histLimit = 50;
      renderHistory(false);
    });

    document.addEventListener('pointerover', (e) => {
      if (e.pointerType !== 'mouse') return;
      const t = e.target.closest('[data-tip]');
      if (t && tipOwner !== t) showTipFor(t);
    });
    document.addEventListener('pointerout', (e) => {
      if (e.pointerType !== 'mouse') return;
      const t = e.target.closest('[data-tip]');
      if (t && tipOwner === t && !(e.relatedTarget && t.contains(e.relatedTarget))) hideTip();
    });
    document.addEventListener('focusin', (e) => {
      const t = e.target.closest && e.target.closest('[data-tip]');
      if (t && t === e.target) showTipFor(t);
    });
    document.addEventListener('focusout', (e) => {
      if (tipOwner && tipOwner === e.target) hideTip();
    });
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hideTip(); });
    window.addEventListener('scroll', () => {
      if (tipEl.hidden) return;
      if (tipOwner instanceof Element && tipOwner.isConnected) {
        const r = tipOwner.getBoundingClientRect();
        if (r.bottom < 0 || r.top > window.innerHeight) hideTip(); else placeTip(r.left + r.width / 2, r.top);
      } else {
        hideTip();
      }
    }, { passive: true });

    // rozwijane szczegóły: pamiętamy otwarte i wypełniamy je dopiero przy otwarciu
    document.addEventListener('toggle', (e) => {
      const d = e.target;
      if (!(d instanceof HTMLDetailsElement)) return;
      const key = d.dataset.key;
      if (key) { if (d.open) S.open.add(key); else S.open.delete(key); }
      if (d.open) {
        const body = $(':scope > .more-body', d);
        if (body) fillDetail(body);
        $$(':scope [data-chart]', d).forEach((c) => { if (!c.firstChild || +c.dataset.w !== Math.floor(c.clientWidth)) { drawChart(c); if (resizeObs) resizeObs.observe(c); } });
        fillOpenDetails(d);
      }
    }, true);

    if ('ResizeObserver' in window) {
      let pending = new Set();
      let raf = 0;
      resizeObs = new ResizeObserver((entries) => {
        for (const en of entries) pending.add(en.target);
        if (raf) return;
        raf = requestAnimationFrame(() => {
          raf = 0;
          const list = Array.from(pending);
          pending = new Set();
          for (const el of list) {
            if (!el.isConnected) { resizeObs.unobserve(el); continue; }
            const w = Math.floor(el.clientWidth);
            if (!w || Math.abs(w - (+el.dataset.w || 0)) < 3) continue;
            if (el.id === 'strip') renderStrip(); else drawChart(el);
          }
        });
      });
    }

    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState !== 'visible') return;
      tick();
      if (!S.lastFetch || Date.now() - S.lastFetch.getTime() > REFRESH_MS) loadAll();
    });

    // spis treści: zaznacz bieżącą sekcję (ostatnia, której początek minął 30% wysokości okna)
    let spyQueued = false;
    window.addEventListener('scroll', () => {
      if (spyQueued) return;
      spyQueued = true;
      requestAnimationFrame(() => { spyQueued = false; scrollSpy(); });
    }, { passive: true });
  }

  let spyCurrent = null;
  function scrollSpy() {
    const secs = $$('main > section[id]');
    if (!secs.length) return;
    const line = window.innerHeight * 0.3;
    let cur = secs[0];
    for (const s of secs) {
      if (s.getBoundingClientRect().top <= line) cur = s; else break;
    }
    if (cur === spyCurrent) return;
    spyCurrent = cur;
    const toc = $('.toc');
    $$('.toc a').forEach((a) => {
      const on = a.getAttribute('href') === `#${cur.id}`;
      if (on) {
        a.setAttribute('aria-current', 'true');
        // na telefonie pasek przewija się w bok tak, żeby bieżąca pozycja była widoczna
        if (toc && toc.scrollWidth > toc.clientWidth + 4) {
          const l = a.offsetLeft;
          if (l < toc.scrollLeft + 16 || l + a.offsetWidth > toc.scrollLeft + toc.clientWidth - 16) toc.scrollLeft = Math.max(0, l - 24);
        }
      } else {
        a.removeAttribute('aria-current');
      }
    });
  }

  function tick() {
    for (const [k, c] of charts) if (!c.el.isConnected) charts.delete(k);
    if (!S.loadedOnce) return;
    renderNowHead();
    renderStrip();
    renderMini();
  }

  function init() {
    document.body.append(tipEl);
    renderHowStatic();
    bindEvents();
    // pierwszy szkic stanu, zanim przyjdą dane
    $('#now').innerHTML = '<div id="now-head"><h2 class="hero-state" id="h-teraz">Wczytuję dane laboratorium…</h2></div><div class="strip" id="strip" tabindex="0"></div><div id="now-rest"></div>';
    if (resizeObs) resizeObs.observe($('#strip'));
    loadAll();
    setInterval(loadAll, REFRESH_MS);
    setInterval(tick, TICK_MS);
  }

  init();
})();
