// Symulator transakcji na barach bazowych (5m) z cenami bid/ask.
// Jedna pozycja naraz. Sygnały liczone na zamknięciu baru interwału strategii są przekazywane
// na pierwszy bar bazowy po tym zamknięciu (indeks i) i wykonywane na otwarciu baru i.
// Kolejność w barze i:
//   1) wyjścia na otwarciu: sygnał wyjścia (xl/xs), limit czasu, odwrócenie,
//   2) wejście rynkowe na otwarciu (sig) albo ustawienie zleceń oczekujących (pl/ps, stop lub limit),
//   3) aktualizacja stopu podążającego w punktach tfu (dane do baru i-1),
//   4) wejście ze zlecenia oczekującego (jeśli cena je dotknie w barze i),
//   5) SL przed TP (konserwatywnie), potem BE i ekstremum od wejścia.
// Long: wejście po ask, wyjście po bid. Short odwrotnie. Koszty: prowizja (ułamek ceny) na stronę,
// poślizg (ułamek ceny) na wejściach rynkowych/stop i wyjściach rynkowych/stop; TP jako limit bez poślizgu.
#include <math.h>
#include <stdint.h>

typedef struct {
    int32_t ei, xi, side, why;   // why: 1 SL, 2 TP, 3 sygnał, 4 czas, 5 odwrócenie, 6 koniec danych
    double ep, xp, risk, R, sl0, mfe, mae; // mfe/mae w R (bez kosztów), liczone na barach bazowych
} Trade;

int simulate(
    int n,
    const double* ts,
    const double* bo, const double* bh, const double* bl, const double* bc,
    const double* ao, const double* ah, const double* al, const double* ac,
    const int8_t* sig, const double* sl_d, const double* tp_d,
    const double* pl_px, const double* ps_px, const int32_t* p_valid, int pend_kind,
    const int8_t* xl, const int8_t* xs,
    const int8_t* tfu, const double* trail_d,
    int max_hold, double be_r, double be_off,
    double comm, double comm_tp, double slip,
    double fin_long, double fin_short,
    int reverse, int start_i,
    Trade* out, int max_out)
{
    int nt = 0, pos = 0, ei = 0, be_done = 0;
    double ep = 0, epr = 0, sl = 0, tp = NAN, risk = 0, ext = 0, sl0 = 0, mfe = 0, mae = 0;
    // zlecenia oczekujące (OCO long/short)
    int pend = 0, pv = -1; double plp = NAN, psp = NAN, psl = 0, ptp = 0;

#define CLOSE_TRADE(XP, WHY, XI) do { \
        double xp_ = (XP); \
        double days_ = (ts[(XI)] - ts[ei]) / 86400000.0; \
        double fin_ = (pos == 1 ? fin_long : fin_short) * days_ * epr; \
        double r_ = (pos * (xp_ - ep) - fin_) / risk; \
        if (nt < max_out) { Trade* t_ = &out[nt]; t_->ei = ei; t_->xi = (XI); t_->side = pos; t_->why = (WHY); \
            t_->ep = ep; t_->xp = xp_; t_->risk = risk; t_->R = r_; t_->sl0 = sl0; t_->mfe = mfe; t_->mae = mae; } \
        nt++; pos = 0; } while (0)

    for (int i = (start_i > 0 ? start_i : 0); i < n; i++) {
        // 1) wyjścia na otwarciu
        if (pos != 0) {
            int why = 0;
            if ((pos == 1 && xl[i]) || (pos == -1 && xs[i])) why = 3;
            else if (max_hold > 0 && (i - ei) >= max_hold) why = 4;
            else if (reverse && sig[i] == -pos) why = 5;
            if (why) {
                double xp = (pos == 1) ? bo[i] * (1 - slip) * (1 - comm) : ao[i] * (1 + slip) * (1 + comm);
                CLOSE_TRADE(xp, why, i);
            }
        }
        // 2) wejście rynkowe albo zlecenia oczekujące
        if (pos == 0 && sig[i] != 0 && sl_d[i] > 0) {
            pos = sig[i]; ei = i; be_done = 0; pend = 0;
            epr = (pos == 1) ? ao[i] * (1 + slip) : bo[i] * (1 - slip);
            ep = (pos == 1) ? epr * (1 + comm) : epr * (1 - comm);
            sl = epr - pos * sl_d[i]; sl0 = sl;
            tp = (tp_d[i] > 0) ? epr + pos * tp_d[i] : NAN;
            risk = fabs(ep - sl); ext = epr; mfe = 0; mae = 0;
        } else if (pos == 0 && sl_d[i] > 0 && (!isnan(pl_px[i]) || !isnan(ps_px[i]))) {
            pend = 1; plp = pl_px[i]; psp = ps_px[i]; psl = sl_d[i]; ptp = tp_d[i]; pv = p_valid[i];
        }
        if (pend && pos == 0 && i > pv) pend = 0;
        // 3) stop podążający (punkty tfu: zamknął się bar interwału strategii przed barem i)
        if (pos != 0 && tfu[i] && trail_d[i] > 0 && i > ei) {
            if (pos == 1) { double ns = ext - trail_d[i]; if (ns > sl) sl = ns; }
            else { double ns = ext + trail_d[i]; if (ns < sl) sl = ns; }
        }
        // 4) wejście ze zlecenia oczekującego w barze i
        if (pos == 0 && pend) {
            int side = 0; double fill = 0;
            if (pend_kind == 0) { // stop: long gdy ask >= poziom, short gdy bid <= poziom
                int hl = !isnan(plp) && ah[i] >= plp, hs = !isnan(psp) && bl[i] <= psp;
                if (hl && hs) { // oba w jednym barze: wybierz ten bliższy otwarciu
                    if (fabs(ao[i] - plp) <= fabs(bo[i] - psp)) hs = 0; else hl = 0;
                }
                if (hl) { side = 1; fill = (ao[i] > plp ? ao[i] : plp) * (1 + slip); }
                else if (hs) { side = -1; fill = (bo[i] < psp ? bo[i] : psp) * (1 - slip); }
            } else { // limit: long gdy ask <= poziom, short gdy bid >= poziom
                int hl = !isnan(plp) && al[i] <= plp, hs = !isnan(psp) && bh[i] >= psp;
                if (hl && hs) hs = 0;
                if (hl) { side = 1; fill = (ao[i] < plp ? ao[i] : plp); }
                else if (hs) { side = -1; fill = (bo[i] > psp ? bo[i] : psp); }
            }
            if (side) {
                pos = side; ei = i; be_done = 0; pend = 0; epr = fill;
                ep = (pos == 1) ? epr * (1 + comm) : epr * (1 - comm);
                double ref = (pos == 1) ? (isnan(plp) ? fill : plp) : (isnan(psp) ? fill : psp);
                sl = ref - pos * psl; sl0 = sl;
                tp = (ptp > 0) ? ref + pos * ptp : NAN;
                risk = fabs(ep - sl); ext = epr; mfe = 0; mae = 0;
            }
        }
        // 5) SL / TP w barze i
        if (pos == 1) {
            if (bl[i] <= sl) { double xp = (bo[i] < sl ? bo[i] : sl) * (1 - slip) * (1 - comm); CLOSE_TRADE(xp, 1, i); }
            else if (!isnan(tp) && bh[i] >= tp) { double xp = (bo[i] > tp ? bo[i] : tp) * (1 - comm_tp); CLOSE_TRADE(xp, 2, i); }
            else {
                if (bh[i] > ext) ext = bh[i];
                double up = (bh[i] - epr) / risk, dn = (epr - bl[i]) / risk;
                if (up > mfe) mfe = up; if (dn > mae) mae = dn;
                if (be_r > 0 && !be_done && bh[i] >= epr + be_r * (epr - sl0)) { double b = epr + be_off * (epr - sl0); if (b > sl) sl = b; be_done = 1; }
            }
        } else if (pos == -1) {
            if (ah[i] >= sl) { double xp = (ao[i] > sl ? ao[i] : sl) * (1 + slip) * (1 + comm); CLOSE_TRADE(xp, 1, i); }
            else if (!isnan(tp) && al[i] <= tp) { double xp = (ao[i] < tp ? ao[i] : tp) * (1 + comm_tp); CLOSE_TRADE(xp, 2, i); }
            else {
                if (al[i] < ext) ext = al[i];
                double up = (epr - al[i]) / risk, dn = (ah[i] - epr) / risk;
                if (up > mfe) mfe = up; if (dn > mae) mae = dn;
                if (be_r > 0 && !be_done && al[i] <= epr - be_r * (sl0 - epr)) { double b = epr - be_off * (sl0 - epr); if (b < sl) sl = b; be_done = 1; }
            }
        }
    }
    if (pos != 0) { // koniec danych: zamknięcie po ostatnim zamknięciu
        double xp = (pos == 1) ? bc[n - 1] * (1 - comm) : ac[n - 1] * (1 + comm);
        CLOSE_TRADE(xp, 6, n - 1);
    }
    return nt;
}
