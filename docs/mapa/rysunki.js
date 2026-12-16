// Rysunki na wykresie (prymitywy Lightweight Charts): strefy, poziomy, etykiety, stożek wyroczni, profil wolumenu.
// Dane podaje app.js w cenach i czasach (ms UTC); tu zamieniamy je na piksele przy każdym przerysowaniu.

const FONT = "'Signika Variable', Signika, 'Segoe UI', Roboto, sans-serif";

export function rgba(hex, a) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
}

function kreska(ctx, styl, r) {
  if (styl === 2) ctx.setLineDash([6 * r, 4 * r]);
  else if (styl === 1) ctx.setLineDash([1.5 * r, 3 * r]);
  else ctx.setLineDash([]);
}

function rozsun(lista, odstep, gora, dol) {          // etykiety jedna pod drugą, bez nachodzenia
  lista.sort((a, b) => a.y - b.y);
  for (const e of lista) e.yy = e.y;
  for (let i = 1; i < lista.length; i++) if (lista[i].yy < lista[i - 1].yy + odstep) lista[i].yy = lista[i - 1].yy + odstep;
  const nadmiar = lista.length ? lista[lista.length - 1].yy - dol : 0;
  if (nadmiar > 0) {
    lista[lista.length - 1].yy -= nadmiar;
    for (let i = lista.length - 2; i >= 0; i--) if (lista[i].yy > lista[i + 1].yy - odstep) lista[i].yy = lista[i + 1].yy - odstep;
  }
  if (lista.length && lista[0].yy < gora) {
    lista[0].yy = gora;
    for (let i = 1; i < lista.length; i++) if (lista[i].yy < lista[i - 1].yy + odstep) lista[i].yy = lista[i - 1].yy + odstep;
  }
  return lista;
}

// tytuł panelu: zwykły tekst albo lista kawałków [{tekst, kolor}]
function rysujTytul(ctx, tytul) {
  const czesci = Array.isArray(tytul) ? tytul : [{ tekst: tytul }];
  ctx.font = `400 11px ${FONT}`;
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  let w = 0;
  for (const c of czesci) w += ctx.measureText(c.tekst).width;
  ctx.fillStyle = 'rgba(31, 33, 38, 0.84)';
  ctx.fillRect(4, 3, w + 9, 16);
  let x = 8;
  for (const c of czesci) { ctx.fillStyle = c.kolor || '#9095a1'; ctx.fillText(c.tekst, x, 11); x += ctx.measureText(c.tekst).width; }
}

class Widok {
  constructor(w, z, rodzaj) { this.w = w; this.z = z; this.r = new Renderer(w, rodzaj); }
  zOrder() { return this.z; }
  renderer() { return this.r; }
}

class Renderer {
  constructor(w, rodzaj) { this.w = w; this.rodzaj = rodzaj; }
  draw(target) {
    const g = this.w._geo;
    if (!g) return;
    if (this.rodzaj === 'tlo') this._tlo(target, g);
    else if (this.rodzaj === 'linie') this._linie(target, g);
    else this._etykiety(target, g);
  }

  _tlo(target, g) {
    target.useBitmapCoordinateSpace(({ context: ctx, horizontalPixelRatio: hr, verticalPixelRatio: vr, bitmapSize }) => {
      const W = bitmapSize.width;
      // profil wolumenu przy lewej krawędzi
      if (g.profil) {
        const p = g.profil, maxW = Math.min(150, (W / hr) * 0.2);
        for (const k of p.kosze) {
          const y1 = Math.round(Math.min(k.y1, k.y2) * vr), y2 = Math.round(Math.max(k.y1, k.y2) * vr);
          const dl = Math.round(k.udzial * maxW * hr);
          if (dl < 1) continue;
          ctx.fillStyle = k.poc ? 'rgba(236, 238, 242, 0.34)' : k.va ? 'rgba(185, 189, 199, 0.19)' : 'rgba(185, 189, 199, 0.09)';
          ctx.fillRect(0, y1 + Math.round(vr), dl, Math.max(1, y2 - y1 - Math.round(vr)));
        }
      }
      // strefy
      for (const z of g.strefy) {
        const x1 = Math.round(z.x1 * hr), x2 = z.x2 == null ? W : Math.round(z.x2 * hr);
        if (x2 <= x1) continue;
        const y1 = Math.round(Math.min(z.y1, z.y2) * vr), y2 = Math.max(y1 + 1, Math.round(Math.max(z.y1, z.y2) * vr));
        ctx.fillStyle = rgba(z.kolor, z.alfa);
        ctx.fillRect(x1, y1, x2 - x1, y2 - y1);
        if (z.ramka === 'gd') {
          ctx.fillStyle = rgba(z.kolor, Math.min(0.7, z.alfa * 3.2));
          const lw = Math.max(1, Math.round(vr));
          ctx.fillRect(x1, y1, x2 - x1, lw);
          ctx.fillRect(x1, y2 - lw, x2 - x1, lw);
        } else if (z.ramka === 'lewa') {
          ctx.fillStyle = rgba(z.kolor, 0.85);
          ctx.fillRect(x1, y1, Math.max(2, Math.round(2 * hr)), y2 - y1);
        } else if (z.ramka === 'przerywana') {
          ctx.strokeStyle = rgba(z.kolor, 0.85);
          ctx.lineWidth = Math.max(1, Math.round(vr));
          kreska(ctx, 2, hr);
          ctx.strokeRect(x1 + 0.5, y1 + 0.5, x2 - x1 - 1, y2 - y1 - 1);
          ctx.setLineDash([]);
        }
      }
      // stożek wyroczni: 80% i 50%
      if (g.stozek && g.stozek.length > 1) {
        const pts = g.stozek;
        const wielokat = (gornaK, dolnaK, kolor) => {
          ctx.beginPath();
          pts.forEach((p, i) => { const x = p.x * hr, y = p[gornaK] * vr; if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
          for (let i = pts.length - 1; i >= 0; i--) ctx.lineTo(pts[i].x * hr, pts[i][dolnaK] * vr);
          ctx.closePath();
          ctx.fillStyle = kolor;
          ctx.fill();
        };
        wielokat('hi80', 'lo80', 'rgba(96, 165, 250, 0.10)');
        wielokat('hi50', 'lo50', 'rgba(96, 165, 250, 0.16)');
        ctx.lineWidth = Math.max(1, Math.round(vr));
        ctx.strokeStyle = 'rgba(96, 165, 250, 0.42)';
        kreska(ctx, 2, hr);
        for (const k of ['hi80', 'lo80']) {
          ctx.beginPath();
          pts.forEach((p, i) => { const x = p.x * hr, y = p[k] * vr; if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); });
          ctx.stroke();
        }
        ctx.setLineDash([]);
      }
    });
  }

  _linie(target, g) {
    target.useBitmapCoordinateSpace(({ context: ctx, horizontalPixelRatio: hr, verticalPixelRatio: vr, bitmapSize }) => {
      const W = bitmapSize.width;
      ctx.lineCap = 'butt';
      for (const o of g.odcinki) {
        const lw = Math.max(1, Math.round(o.szer * vr));
        ctx.lineWidth = lw;
        ctx.strokeStyle = rgba(o.kolor, o.alfa);
        kreska(ctx, o.styl, hr);
        const x1 = Math.round(o.x1 * hr), x2 = o.x2 == null ? W : Math.round(o.x2 * hr);
        ctx.beginPath();
        if (o.y1 === o.y2) {
          const y = Math.round(o.y1 * vr) + (lw % 2 ? 0.5 : 0);
          ctx.moveTo(x1, y); ctx.lineTo(x2, y);
        } else {
          ctx.moveTo(x1, o.y1 * vr); ctx.lineTo(x2, o.y2 * vr);
        }
        ctx.stroke();
      }
      ctx.setLineDash([]);
      for (const k of g.kola) {
        const r = k.r * hr;
        ctx.beginPath();
        ctx.arc(k.x * hr, k.y * vr, r, 0, 2 * Math.PI);
        ctx.fillStyle = rgba(k.kolor, k.alfa != null ? k.alfa : 0.28);
        ctx.fill();
        ctx.lineWidth = Math.max(1, Math.round(hr));
        ctx.strokeStyle = rgba(k.kolor, 0.9);
        ctx.stroke();
      }
    });
  }

  _etykiety(target, g) {
    target.useMediaCoordinateSpace(({ context: ctx, mediaSize }) => {
      const W = mediaSize.width, H = mediaSize.height;
      ctx.textBaseline = 'middle';
      if (g.tytul) rysujTytul(ctx, g.tytul);
      // napisy przy poziomach (np. współczynniki Fibonacciego), rozsunięte w pionie
      if (g.napisy.length) {
        ctx.font = `400 10.5px ${FONT}`;
        const grupy = new Map();
        for (const n of g.napisy) {
          const k = Math.round(n.x / 30);
          if (!grupy.has(k)) grupy.set(k, []);
          grupy.get(k).push({ ...n });
        }
        for (const lista of grupy.values()) {
          for (const n of rozsun(lista, 12, 8, H - 8)) {
            if (n.yy < -10 || n.yy > H + 10) continue;
            ctx.textAlign = n.wyrown === 'prawo' ? 'right' : 'left';
            ctx.fillStyle = n.kolor;
            ctx.fillText(n.tekst, n.x + (n.wyrown === 'prawo' ? -4 : 4), n.yy - 6);
          }
        }
      }
      // odznaki fal Elliotta: cyfra albo litera w kółku nad szczytem / pod dołkiem
      if (g.odznaki.length) {
        ctx.font = `600 11px ${FONT}`;
        ctx.textAlign = 'center';
        for (const o of g.odznaki) {
          const r = 8.5, yy = o.y + (o.poz === 'gora' ? -14 : 14);
          if (o.x < -r || o.x > W + r || yy < -r || yy > H + r) continue;
          ctx.beginPath();
          ctx.arc(o.x, yy, r, 0, 2 * Math.PI);
          ctx.fillStyle = 'rgba(31, 33, 38, 0.94)';
          ctx.fill();
          ctx.lineWidth = 1.25;
          ctx.strokeStyle = rgba(o.kolor, o.tymczasowa ? 0.55 : 0.95);
          if (o.tymczasowa) ctx.setLineDash([2.5, 2]);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = o.kolor;
          ctx.fillText(o.tekst, o.x, yy + 0.5);
        }
      }
      // etykiety przy prawej krawędzi (płynność, golden pocket, CRT…)
      const widoczne = g.etykiety.filter(e => e.y > -8 && e.y < H + 8).sort((a, b) => b.prio - a.prio).slice(0, Math.max(3, Math.floor(H / 19)));
      ctx.font = `500 11px ${FONT}`;
      ctx.textAlign = 'right';
      for (const e of rozsun(widoczne.map(e => ({ ...e })), 18, 10, H - 10)) {
        const tw = ctx.measureText(e.tekst).width, x2 = W - 6, x1 = x2 - tw - 12, y = Math.round(e.yy);
        ctx.fillStyle = 'rgba(31, 33, 38, 0.92)';
        ctx.strokeStyle = rgba(e.kolor, 0.6);
        ctx.lineWidth = 1;
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(x1 + 0.5, y - 8 + 0.5, x2 - x1, 16, 3); else ctx.rect(x1 + 0.5, y - 8 + 0.5, x2 - x1, 16);
        ctx.fill();
        ctx.stroke();
        if (Math.abs(e.yy - e.y) > 4) {
          ctx.beginPath();
          ctx.moveTo(x1 - 6, Math.round(e.y) + 0.5);
          ctx.lineTo(x1, y + 0.5);
          ctx.stroke();
        }
        ctx.fillStyle = e.kolor;
        ctx.fillText(e.tekst, x2 - 6, y + 0.5);
      }
    });
  }
}

export class Warstwa {
  constructor(opcje = {}) {
    this.opcje = opcje;
    this.dane = { strefy: [], odcinki: [], etykiety: [], napisy: [], stozek: null, profil: null, kola: [], odznaki: [], tytul: null };
    this._chart = null; this._series = null; this._req = null; this._geo = null;
    this._widoki = [new Widok(this, 'bottom', 'tlo'), new Widok(this, 'normal', 'linie'), new Widok(this, 'top', 'etykiety')];
  }
  attached({ chart, series, requestUpdate }) { this._chart = chart; this._series = series; this._req = requestUpdate; }
  detached() { this._chart = null; this._series = null; this._req = null; }
  ustaw(dane) { Object.assign(this.dane, dane); if (this._req) this._req(); }
  paneViews() { return this._widoki; }
  updateAllViews() { this._geo = this._chart && this._series ? this._licz() : null; }

  autoscaleInfo(start, end) {
    const s = this.dane.stozek;
    if (!s || !this._chart) return null;
    const ts = this._chart.timeScale();
    const i0 = ts.timeToIndex(s.t0 / 1000, true), i1 = ts.timeToIndex(s.t1 / 1000, true);
    if (i0 == null || i1 == null || i1 < start || i0 > end) return null;
    return { priceRange: { minValue: s.min, maxValue: s.max } };
  }

  _x(t) {
    const ts = this._chart.timeScale();
    let x = ts.timeToCoordinate(t / 1000);
    if (x === null) {
      const i = ts.timeToIndex(t / 1000, true);
      if (i !== null) x = ts.logicalToCoordinate(i);
    }
    return x;
  }

  _licz() {
    const s = this._series, d = this.dane;
    const y = p => (p == null ? null : s.priceToCoordinate(p));
    const g = { strefy: [], odcinki: [], etykiety: [], napisy: [], stozek: null, profil: null, kola: [], odznaki: [], tytul: d.tytul || this.opcje.tytul || null };
    if (d.kola.length) {
      const bs = this._chart.timeScale().options().barSpacing || 6;
      for (const k of d.kola) {
        const x = this._x(k.t), yy = y(k.cena);
        if (x == null || yy == null) continue;
        g.kola.push({ ...k, x: x + ((k.frac == null ? 0.5 : k.frac) - 0.5) * bs, y: yy });
      }
    }
    for (const o of d.odznaki) { const x = this._x(o.t), yy = y(o.cena); if (x != null && yy != null) g.odznaki.push({ ...o, x, y: yy }); }
    for (const z of d.strefy) {
      const x1 = z.t1 == null ? 0 : this._x(z.t1), x2 = z.t2 == null ? null : this._x(z.t2);
      const y1 = y(z.gora), y2 = y(z.dol);
      if (x1 == null || y1 == null || y2 == null) continue;
      g.strefy.push({ ...z, x1, x2, y1, y2 });
    }
    for (const o of d.odcinki) {
      const x1 = o.t1 == null ? 0 : this._x(o.t1), x2 = o.t2 == null ? null : this._x(o.t2);
      const y1 = y(o.p1), y2 = y(o.p2 == null ? o.p1 : o.p2);
      if (x1 == null || y1 == null || y2 == null) continue;
      g.odcinki.push({ ...o, x1, x2, y1, y2: o.p2 == null ? y1 : y2 });
    }
    for (const e of d.etykiety) { const yy = y(e.cena); if (yy != null) g.etykiety.push({ ...e, y: yy, prio: e.prio || 0 }); }
    for (const n of d.napisy) {
      const x = n.t == null ? 0 : this._x(n.t), yy = y(n.cena);
      if (x != null && yy != null) g.napisy.push({ ...n, x, y: yy });
    }
    if (d.stozek) {
      const pts = [];
      for (const p of d.stozek.punkty) {
        const x = this._x(p.t);
        if (x == null) continue;
        pts.push({ x, hi80: y(p.hi80), lo80: y(p.lo80), hi50: y(p.hi50), lo50: y(p.lo50) });
      }
      g.stozek = pts.every(p => p.hi80 != null && p.lo80 != null) ? pts : null;
    }
    if (d.profil) {
      const p = d.profil, kosze = [];
      for (let q = 0; q < p.vol.length; q++) {
        const lo = p.lo + q * p.w, hi = lo + p.w;
        const y1 = y(hi), y2 = y(lo);
        if (y1 == null || y2 == null) continue;
        const srodek = lo + p.w / 2;
        kosze.push({ y1, y2, udzial: p.max > 0 ? p.vol[q] / p.max : 0, poc: Math.abs(srodek - p.poc) < p.w / 2, va: srodek >= p.val && srodek <= p.vah });
      }
      g.profil = { kosze };
    }
    return g;
  }
}

// Delta na świecę: para słupków (lewy: spot, prawy: kontrakty), każda seria w swojej skali.
// Prymityw wisi na niewidocznej serii pomocniczej w osobnym panelu.
class RendererDelty {
  constructor(p) { this.p = p; }
  draw(target) {
    const g = this.p._geo;
    if (!g) return;
    target.useBitmapCoordinateSpace(({ context: ctx, horizontalPixelRatio: hr, verticalPixelRatio: vr, bitmapSize }) => {
      const H = bitmapSize.height, srodek = Math.round(H / 2), wys = H / 2 - Math.round(20 * vr) / 2 - 3 * vr;
      ctx.fillStyle = 'rgba(144, 149, 161, 0.28)';
      ctx.fillRect(0, srodek, bitmapSize.width, Math.max(1, Math.round(vr)));
      const bw = Math.max(1, Math.round(g.bs * 0.36 * hr));
      for (const q of g.punkty) {
        const x = Math.round(q.x * hr);
        for (const [v, max, dx, plus, minus] of [[q.spot, g.maxS, -bw - 1, g.k.spotPlus, g.k.spotMinus], [q.perp, g.maxP, 1, g.k.perpPlus, g.k.perpMinus]]) {
          if (v == null || !(max > 0)) continue;
          const h = Math.max(1, Math.round(Math.abs(v) / max * wys));
          ctx.fillStyle = v >= 0 ? plus : minus;
          if (v >= 0) ctx.fillRect(x + dx, srodek - h, bw, h); else ctx.fillRect(x + dx, srodek + 1, bw, h);
        }
      }
    });
    target.useMediaCoordinateSpace(({ context: ctx }) => { if (g.tytul) rysujTytul(ctx, g.tytul); });
  }
}
export class PanelDelty {
  constructor(kolory) { this.k = kolory; this.dane = { punkty: [], tytul: null }; this._chart = null; this._req = null; this._geo = null; this._w = [{ zOrder: () => 'normal', renderer: () => this._r }]; this._r = new RendererDelty(this); }
  attached({ chart, requestUpdate }) { this._chart = chart; this._req = requestUpdate; }
  detached() { this._chart = null; this._req = null; }
  ustaw(dane) { Object.assign(this.dane, dane); if (this._req) this._req(); }
  paneViews() { return this._w; }
  updateAllViews() {
    if (!this._chart) { this._geo = null; return; }
    const ts = this._chart.timeScale(), W = ts.width(), bs = ts.options().barSpacing || 6, punkty = [];
    let maxS = 0, maxP = 0;
    for (const q of this.dane.punkty) {
      const x = ts.timeToCoordinate(q.t / 1000);
      if (x == null || x < -bs || x > W + bs) continue;
      punkty.push({ x, spot: q.spot, perp: q.perp });
      if (q.spot != null) maxS = Math.max(maxS, Math.abs(q.spot));
      if (q.perp != null) maxP = Math.max(maxP, Math.abs(q.perp));
    }
    this._geo = { punkty, maxS, maxP, bs, k: this.k, tytul: this.dane.tytul };
  }
}
