// Przepływ zleceń na żywo z wielu giełd (jak aggr.trade): transakcje, likwidacje i delta na każdym rynku.
// Każda giełda ma własne połączenie WebSocket; błąd jednej nie psuje pozostałych. Komunikaty trafiają do kolejki,
// a kolejkę opróżniamy raz na klatkę (requestAnimationFrame), żeby strumień setek transakcji na sekundę nie blokował strony.

export const RYNKI = {
  bn_s: { gielda: 'Binance', skrot: 'BN', rynek: 'spot', kolor: '#f0b90b', nazwa: 'Binance spot' },
  cb_s: { gielda: 'Coinbase', skrot: 'CB', rynek: 'spot', kolor: '#60a5fa', nazwa: 'Coinbase' },
  by_s: { gielda: 'Bybit', skrot: 'BY', rynek: 'spot', kolor: '#fb923c', nazwa: 'Bybit spot' },
  ok_s: { gielda: 'OKX', skrot: 'OK', rynek: 'spot', kolor: '#e5e7eb', nazwa: 'OKX spot' },
  bf_s: { gielda: 'Bitfinex', skrot: 'BF', rynek: 'spot', kolor: '#4ade80', nazwa: 'Bitfinex' },
  bn_p: { gielda: 'Binance', skrot: 'BN', rynek: 'perp', kolor: '#f0b90b', nazwa: 'Binance kontrakty' },
  by_p: { gielda: 'Bybit', skrot: 'BY', rynek: 'perp', kolor: '#fb923c', nazwa: 'Bybit kontrakty' },
  ok_p: { gielda: 'OKX', skrot: 'OK', rynek: 'perp', kolor: '#e5e7eb', nazwa: 'OKX kontrakty' },
  hl_p: { gielda: 'Hyperliquid', skrot: 'HL', rynek: 'perp', kolor: '#5eead4', nazwa: 'Hyperliquid' },
};
export const KOLEJNOSC = ['bn_s', 'cb_s', 'by_s', 'ok_s', 'bf_s', 'bn_p', 'by_p', 'ok_p', 'hl_p'];

const OKX_KONTRAKT = 0.01;                             // BTC-USDT-SWAP: 1 kontrakt = 0,01 BTC
const tr = (r, t, p, q, s) => ({ r, t: +t, p: +p, q: +q, s });
const lik = (r, t, p, q, s) => ({ r, t: +t, p: +p, q: +q, s, lik: true });   // s = strona zlecenia: −1 likwidacja longa (wymuszona sprzedaż)

// Opis połączeń: adresy (kolejne próby idą na kolejny adres), subskrypcja, ping i tłumaczenie komunikatów.
export const GIELDY = [
  {
    id: 'binance', nazwa: 'Binance spot', skrot: 'BN',
    adresy: () => ['wss://stream.binance.com:9443/ws/btcusdt@aggTrade', 'wss://data-stream.binance.vision/ws/btcusdt@aggTrade'],
    tlumacz: m => (m.e === 'aggTrade' ? [tr('bn_s', m.T, m.p, m.q, m.m ? -1 : 1)] : null),
  },
  {
    id: 'binance_f', nazwa: 'Binance kontrakty', skrot: 'BN·P',
    // od 23.04.2026 transakcje, świece i likwidacje kontraktów idą tylko przez ścieżkę /market
    adresy: tf => [
      `wss://fstream.binance.com/market/stream?streams=btcusdt@aggTrade/btcusdt@forceOrder/btcusdt@kline_${tf}`,
      `wss://fstream.binance.com/market/ws/btcusdt@aggTrade/btcusdt@forceOrder/btcusdt@kline_${tf}`,
    ],
    tlumacz: (m, hub) => {
      const d = m && m.data ? m.data : m;
      if (!d || !d.e) return null;
      if (d.e === 'aggTrade') return [tr('bn_p', d.T, d.p, d.q, d.m ? -1 : 1)];
      if (d.e === 'forceOrder' && d.o) { const o = d.o; return [lik('bn_p', o.T, +o.ap || +o.p, +o.z || +o.q, o.S === 'SELL' ? -1 : 1)]; }
      if (d.e === 'kline' && d.k) hub._kline(d.k);
      return null;
    },
  },
  {
    id: 'bybit_f', nazwa: 'Bybit kontrakty', skrot: 'BY·P',
    adresy: () => ['wss://stream.bybit.com/v5/public/linear'],
    sub: { op: 'subscribe', args: ['publicTrade.BTCUSDT', 'allLiquidation.BTCUSDT'] }, ping: { op: 'ping' }, pingMs: 20000,
    tlumacz: m => {
      if (!m.topic || !Array.isArray(m.data)) return null;
      if (m.topic === 'publicTrade.BTCUSDT') return m.data.map(x => tr('by_p', x.T, x.p, x.v, x.S === 'Buy' ? 1 : -1));
      // allLiquidation: S = strona pozycji; „Buy” oznacza zlikwidowanego longa (wymuszona sprzedaż)
      if (m.topic === 'allLiquidation.BTCUSDT') return m.data.map(x => lik('by_p', x.T, x.p, x.v, x.S === 'Buy' ? -1 : 1));
      return null;
    },
  },
  {
    id: 'bybit_s', nazwa: 'Bybit spot', skrot: 'BY',
    adresy: () => ['wss://stream.bybit.com/v5/public/spot'],
    sub: { op: 'subscribe', args: ['publicTrade.BTCUSDT'] }, ping: { op: 'ping' }, pingMs: 20000,
    tlumacz: m => (m.topic === 'publicTrade.BTCUSDT' && Array.isArray(m.data) ? m.data.map(x => tr('by_s', x.T, x.p, x.v, x.S === 'Buy' ? 1 : -1)) : null),
  },
  {
    id: 'okx', nazwa: 'OKX', skrot: 'OK',
    adresy: () => ['wss://ws.okx.com:8443/ws/v5/public', 'wss://wsaws.okx.com:8443/ws/v5/public'],
    sub: { op: 'subscribe', args: [{ channel: 'trades', instId: 'BTC-USDT' }, { channel: 'trades', instId: 'BTC-USDT-SWAP' }, { channel: 'liquidation-orders', instType: 'SWAP' }] },
    ping: 'ping', pingMs: 25000,
    tlumacz: m => {
      if (!m.arg || !Array.isArray(m.data)) return null;
      if (m.arg.channel === 'trades') return m.data.map(x => {
        const perp = x.instId === 'BTC-USDT-SWAP';
        return tr(perp ? 'ok_p' : 'ok_s', x.ts, x.px, +x.sz * (perp ? OKX_KONTRAKT : 1), x.side === 'buy' ? 1 : -1);
      });
      if (m.arg.channel === 'liquidation-orders') {
        const out = [];
        for (const d of m.data) if (d.instId === 'BTC-USDT-SWAP' && Array.isArray(d.details)) for (const x of d.details) out.push(lik('ok_p', x.ts, x.bkPx, +x.sz * OKX_KONTRAKT, x.side === 'buy' ? 1 : -1));
        return out;
      }
      return null;
    },
  },
  {
    id: 'coinbase', nazwa: 'Coinbase', skrot: 'CB',
    adresy: () => ['wss://ws-feed.exchange.coinbase.com'],
    sub: { type: 'subscribe', product_ids: ['BTC-USD'], channels: ['matches'] },
    // „side” w matches to strona zlecenia oczekującego (makera); agresor jest po drugiej stronie
    tlumacz: m => (m.type === 'match' ? [tr('cb_s', Date.parse(m.time), m.price, m.size, m.side === 'sell' ? 1 : -1)] : null),
  },
  {
    id: 'hyperliquid', nazwa: 'Hyperliquid', skrot: 'HL',
    adresy: () => ['wss://api.hyperliquid.xyz/ws'],
    sub: { method: 'subscribe', subscription: { type: 'trades', coin: 'BTC' } }, ping: { method: 'ping' }, pingMs: 45000,
    tlumacz: m => (m.channel === 'trades' && Array.isArray(m.data) ? m.data.filter(x => x.coin === 'BTC').map(x => tr('hl_p', x.time, x.px, x.sz, x.side === 'B' ? 1 : -1)) : null),
  },
  {
    id: 'bitfinex', nazwa: 'Bitfinex', skrot: 'BF',
    adresy: () => ['wss://api-pub.bitfinex.com/ws/2'],
    sub: { event: 'subscribe', channel: 'trades', symbol: 'tBTCUSD' },
    tlumacz: m => {
      if (!Array.isArray(m) || m[1] !== 'te' || !Array.isArray(m[2])) return null;   // pomijamy migawkę na starcie, „tu” i „hb”
      const [, mts, ilosc, cena] = m[2];
      return [tr('bf_s', mts, cena, Math.abs(ilosc), ilosc > 0 ? 1 : -1)];
    },
  },
];

class Polaczenie {
  constructor(spec, hub) { this.spec = spec; this.hub = hub; this.ws = null; this.proby = 0; this.timer = 0; this.ping = 0; this.ostatni = 0; this.zyje = false; }
  otworz() {
    this.zamknij(true);
    this.zyje = true;
    const adresy = this.spec.adresy(this.hub.tf), url = adresy[this.proby % adresy.length];
    this.hub._stan(this.spec.id, 'laczenie');
    let ws;
    try { ws = new WebSocket(url); } catch { this._ponow(); return; }
    this.ws = ws;
    ws.onopen = () => {
      if (this.ws !== ws) return;
      try { if (this.spec.sub) ws.send(JSON.stringify(this.spec.sub)); } catch { /* zamknie się samo */ }
      if (this.spec.ping) {
        const msg = typeof this.spec.ping === 'string' ? this.spec.ping : JSON.stringify(this.spec.ping);
        this.ping = setInterval(() => { try { ws.send(msg); } catch { /* nic */ } }, this.spec.pingMs || 25000);
      }
    };
    ws.onmessage = ev => {
      if (this.ws !== ws || typeof ev.data !== 'string') return;
      this.ostatni = Date.now();
      if (ev.data === 'pong') return;
      let m;
      try { m = JSON.parse(ev.data); } catch { return; }
      let evs = null;
      try { evs = this.spec.tlumacz(m, this.hub); } catch { evs = null; }
      if (this.proby && evs) this.proby = 0;
      this.hub._stan(this.spec.id, 'ok');
      if (evs && evs.length) this.hub._przyjmij(evs);
    };
    ws.onclose = () => { if (this.ws === ws) { this.ws = null; clearInterval(this.ping); this.hub._stan(this.spec.id, 'blad'); this._ponow(); } };
    ws.onerror = () => { try { ws.close(); } catch { /* nic */ } };
  }
  _ponow() {
    if (!this.zyje) return;
    this.proby++;
    clearTimeout(this.timer);
    const ms = Math.min(60000, 1000 * 2 ** Math.min(6, this.proby - 1)) + Math.random() * 600;
    this.timer = setTimeout(() => { if (this.zyje) this.otworz(); }, ms);
  }
  zamknij(cicho = false) {
    clearTimeout(this.timer); clearInterval(this.ping);
    if (!cicho) this.zyje = false;
    const ws = this.ws;
    this.ws = null;
    if (ws) { ws.onclose = null; ws.onmessage = null; ws.onerror = null; try { ws.close(); } catch { /* nic */ } }
  }
}

export class Przeplyw {
  constructor({ naKline = null, prog = 100000, minTasma = 5000 } = {}) {
    this.naKline = naKline; this.prog = prog; this.minTasma = minTasma;
    this.tf = '1h';
    this.stany = {};
    this.start = Date.now();
    this.rynki = {};
    for (const r of KOLEJNOSC) this.rynki[r] = { delta: 0, deltaUsd: 0, wol: 0, n: 0 };
    this.likw = [];                                     // {t, usd, s, r} od otwarcia strony
    this.sumaLikw = { longi: 0, shorty: 0 };
    this.duze = [];                                     // duże transakcje {t, p, usd, s, r}
    this.doTasmy = [];                                  // wiersze czekające na wpisanie do taśmy
    this.kolejka = [];
    this._raf = 0;
    this.sek = new Uint32Array(60); this.sekNr = new Float64Array(60).fill(-1);
    this.wersja = 0;                                    // rośnie po każdej porcji danych
    this.pol = GIELDY.map(g => new Polaczenie(g, this));
    this._straznik = 0;
  }
  uruchom(tf, pelny = true) {
    this.tf = tf;
    this.pelny = pelny;
    for (const p of this.pol) if (pelny || p.spec.id === 'binance_f') p.otworz(); else this._stan(p.spec.id, 'wstrzymane');
    clearInterval(this._straznik);
    this._straznik = setInterval(() => {               // połączenie, które milczy ponad minutę, otwieramy od nowa
      const teraz = Date.now();
      for (const p of this.pol) if (p.ws && p.ostatni && teraz - p.ostatni > 60000) { p.ostatni = 0; p.proby++; p.otworz(); }
    }, 15000);
  }
  ustawTf(tf) {
    if (tf === this.tf) return;
    this.tf = tf;
    const p = this.pol.find(x => x.spec.id === 'binance_f');
    if (p) { p.proby = 0; p.otworz(); }
  }
  zatrzymaj() { clearInterval(this._straznik); for (const p of this.pol) p.zamknij(); }
  // pełny strumień albo tylko kontrakty Binance (świece kontraktów są potrzebne werdyktowi zawsze)
  tryb(pelny) {
    if (this.pelny === pelny) return;
    this.pelny = pelny;
    for (const p of this.pol) {
      if (p.spec.id === 'binance_f') continue;
      if (pelny && !p.zyje) { p.proby = 0; p.otworz(); }
      else if (!pelny && p.zyje) { p.zamknij(); this._stan(p.spec.id, 'wstrzymane'); }
    }
  }
  transakcjeNaMinute() {
    const nr = Math.floor(Date.now() / 1000);
    let s = 0;
    for (let i = 0; i < 60; i++) if (nr - this.sekNr[i] < 60) s += this.sek[i];
    return s;
  }
  // likwidacje zsumowane w świece interwału (czas otwarcia świecy w ms)
  likwidacjeNaSwiece(tfms) {
    const m = new Map();
    for (const x of this.likw) {
      const t = Math.floor(x.t / tfms) * tfms;
      let b = m.get(t);
      if (!b) { b = { longi: 0, shorty: 0 }; m.set(t, b); }
      if (x.s < 0) b.longi += x.usd; else b.shorty += x.usd;
    }
    return m;
  }
  _kline(k) { if (this.naKline) this.naKline(k); }
  _stan(id, s) { if (this.stany[id] !== s) { this.stany[id] = s; this.wersja++; } }
  _przyjmij(evs) {
    for (const e of evs) this.kolejka.push(e);
    if (!this._raf) this._raf = (typeof requestAnimationFrame === 'function' ? requestAnimationFrame : f => setTimeout(f, 16))(() => this._oproznij());
  }
  _oproznij() {
    this._raf = 0;
    const q = this.kolejka;
    if (!q.length) return;
    this.kolejka = [];
    const grupy = new Map();
    for (const e of q) {
      if (!(e.p > 0) || !(e.q > 0) || !Number.isFinite(e.t)) continue;
      const usd = e.p * e.q;
      if (e.lik) {
        this.likw.push({ t: e.t, usd, s: e.s, r: e.r });
        if (e.s < 0) this.sumaLikw.longi += usd; else this.sumaLikw.shorty += usd;
      } else {
        const m = this.rynki[e.r];
        if (m) { m.delta += e.s * e.q; m.deltaUsd += e.s * usd; m.wol += e.q; m.n++; }
        const nr = Math.floor(Date.now() / 1000), i = nr % 60;
        if (this.sekNr[i] !== nr) { this.sekNr[i] = nr; this.sek[i] = 0; }
        this.sek[i]++;
      }
      const k = e.r + (e.s > 0 ? '+' : '-') + e.t + (e.lik ? 'L' : '');   // łączymy transakcje z tej samej giełdy, strony i milisekundy
      const g = grupy.get(k);
      if (g) { g.q += e.q; g.usd += usd; g.pq += e.p * e.q; }
      else grupy.set(k, { r: e.r, s: e.s, t: e.t, q: e.q, usd, pq: e.p * e.q, lik: !!e.lik });
    }
    for (const g of grupy.values()) {
      g.p = g.pq / g.q;
      if (!g.lik && g.usd >= this.prog) this.duze.push({ t: g.t, p: g.p, usd: g.usd, s: g.s, r: g.r });
      if (g.lik ? g.usd >= 500 : g.usd >= this.minTasma) this.doTasmy.push(g);
    }
    if (this.likw.length > 30000) this.likw.splice(0, this.likw.length - 30000);
    if (this.duze.length > 600) this.duze.splice(0, this.duze.length - 600);
    if (this.doTasmy.length > 240) this.doTasmy.splice(0, this.doTasmy.length - 240);
    this.wersja++;
  }
}
