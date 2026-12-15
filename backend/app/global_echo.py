"""Global Overnight Echo Engine — what last night's US session and this morning's Asian session imply
for today's NSE open.

Timing (no look-ahead):
  * NSE session P closes at 15:30 IST. US cash sessions dated P run ~19:00–02:30 IST, i.e. AFTER
    India has closed. Commodities / FX daily bars also settle overnight.
  * For each consecutive NSE session pair (P -> N), a global driver's overnight move is
        move_g = Close_g(last driver session dated < N) / Close_g(last driver session dated < P) - 1
  * Asia pre-open: Japan, Korea, Taiwan, Australia, Hong Kong and Shanghai open 04:30–07:15 IST.
    For session N we use only HOURLY bars that have fully closed by 09:00 IST on day N
        asia_g = Close(last hourly bar ending <= 09:00 IST on N) / previous Asian close - 1
    so the feature is genuinely known before the 09:15 open.
  * Targets per NSE stock:  gap = Open_N / Close_P - 1;  intraday = Close_N / Open_N - 1.

Models (per stock, ridge on standardized drivers, first 70% train / newest 30% test, then refit):
  * US-only         — used in the evening and overnight (Asia not open yet).
  * US + Asia       — used on trading mornings once Asian hourly bars have closed (from ~08:35 IST).
Out-of-sample quality is reported for both so the added value of Asia is visible, not assumed.
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import yfinance as yf

from .cache import get_portfolio_state, save_portfolio_state
from .lead_lag import _build_universe_meta
from .model_feedback import fetch_daily_bars

logger = logging.getLogger(__name__)

ECHO_CACHE_KEY = "global_echo_v1"
ECHO_TTL_SEC = 1800
IST = timezone(timedelta(hours=5, minutes=30))

DRIVERS: list[tuple[str, str, str]] = [
    ("INDA", "iShares MSCI India ETF (US)", "India Proxy"),
    ("^IXIC", "Nasdaq Composite", "US Equity"),
    ("^GSPC", "S&P 500", "US Equity"),
    ("^SOX", "Philadelphia Semiconductor", "US Equity"),
    ("^VIX", "CBOE VIX", "Risk"),
    ("^TNX", "US 10Y Treasury Yield", "Rates"),
    ("DX-Y.NYB", "US Dollar Index", "FX"),
    ("BZ=F", "Brent Crude", "Commodity"),
    ("HG=F", "COMEX Copper", "Commodity"),
    ("GC=F", "Gold", "Commodity"),
    ("SI=F", "Silver", "Commodity"),
    ("ALI=F", "Aluminium", "Commodity"),
    ("NG=F", "Natural Gas", "Commodity"),
    ("INFY", "Infosys ADR", "Indian ADR"),
    ("WIT", "Wipro ADR", "Indian ADR"),
    ("HDB", "HDFC Bank ADR", "Indian ADR"),
    ("IBN", "ICICI Bank ADR", "Indian ADR"),
    ("RDY", "Dr Reddy's ADR", "Indian ADR"),
    ("BE", "Bloom Energy", "US Stock"),
    ("NVDA", "Nvidia", "US Stock"),
    ("TSM", "TSMC ADR", "US Stock"),
    ("XLE", "US Energy Sector ETF", "US Sector"),
    ("XLF", "US Financials ETF", "US Sector"),
    ("XBI", "US Biotech ETF", "US Sector"),
    ("XLI", "US Industrials ETF", "US Sector"),
]
ASIA_MARKETS: list[tuple[str, str]] = [
    ("^N225", "Nikkei 225 (Japan)"),
    ("^KS11", "KOSPI (Korea)"),
    ("^TWII", "Taiwan Weighted"),
    ("^AXJO", "ASX 200 (Australia)"),
    ("^HSI", "Hang Seng (Hong Kong)"),
    ("000001.SS", "Shanghai Composite"),
]
DRIVER_META = {d[0]: {"name": d[1], "group": d[2]} for d in DRIVERS}
RIDGE_LAMBDA = 8.0
PREOPEN_CUTOFF = (9, 0)  # IST


def _ridge(X: np.ndarray, y: np.ndarray, lam: float) -> np.ndarray:
    k = X.shape[1]
    return np.linalg.solve(X.T @ X + lam * np.eye(k), X.T @ y)


def _asia_preopen() -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    """Historical 'Asia so far at 09:00 IST' per NSE date + today's live values."""
    now = datetime.now(IST)
    today = pd.Timestamp(now.date())
    cutoff_today = pd.Timestamp(now.date()).tz_localize("Asia/Kolkata") + pd.Timedelta(hours=PREOPEN_CUTOFF[0], minutes=PREOPEN_CUTOFF[1])
    hist: dict[str, pd.Series] = {}
    live: dict[str, dict[str, Any]] = {}
    for tick, name in ASIA_MARKETS:
        try:
            h = yf.Ticker(tick).history(period="730d", interval="1h")
        except Exception as exc:
            logger.warning("Asia hourly download failed for %s: %s", tick, exc)
            continue
        if h is None or h.empty:
            continue
        idx = h.index.tz_convert("Asia/Kolkata")
        h = h.set_axis(idx)
        ends = idx + pd.Timedelta(hours=1)
        day = idx.normalize().tz_localize(None)
        frame = pd.DataFrame({"close": h["Close"].to_numpy(dtype=float), "end": ends, "day": day})
        day_close = frame.groupby("day")["close"].last()
        days = list(day_close.index)
        vals: dict[pd.Timestamp, float] = {}
        for k in range(1, len(days)):
            d = days[k]
            cut = pd.Timestamp(d).tz_localize("Asia/Kolkata") + pd.Timedelta(hours=PREOPEN_CUTOFF[0], minutes=PREOPEN_CUTOFF[1])
            sub = frame[(frame["day"] == d) & (frame["end"] <= cut)]
            if len(sub) and day_close[days[k - 1]] > 0:
                vals[d] = float(sub["close"].iloc[-1] / day_close[days[k - 1]] - 1.0)
        hist[tick] = pd.Series(vals)

        # Live: today's bars closed by min(now, 09:00) vs the previous Asian close
        prev_days = [d for d in days if d < today]
        if prev_days:
            prev_close = float(day_close[prev_days[-1]])
            tod = frame[frame["day"] == today]
            closed_now = tod[tod["end"] <= pd.Timestamp(now)]
            pre = tod[(tod["end"] <= min(cutoff_today, pd.Timestamp(now)))]
            live[tick] = {
                "name": name,
                "prev_close_date": str(prev_days[-1].date()),
                "preopen_move_pct": round((float(pre["close"].iloc[-1]) / prev_close - 1.0) * 100.0, 2) if len(pre) else None,
                "latest_move_pct": round((float(closed_now["close"].iloc[-1]) / prev_close - 1.0) * 100.0, 2) if len(closed_now) else None,
                "last_bar_close_ist": str(closed_now["end"].iloc[-1])[11:16] if len(closed_now) else None,
            }
    return pd.DataFrame(hist), live


def compute_global_echo(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(ECHO_CACHE_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < ECHO_TTL_SEC:
            return cached

    t0 = time.time()
    now_ist = datetime.now(IST)
    meta = _build_universe_meta()
    nse_syms = sorted(meta.keys())

    drv_bars = fetch_daily_bars([d[0] for d in DRIVERS] + ["^NSEI"], period="2y", raw=True)
    stk_bars = fetch_daily_bars(nse_syms, period="2y")
    asia_hist, asia_live = _asia_preopen()

    cal_df = drv_bars.get("^NSEI")
    if cal_df is None or len(cal_df) < 200:
        raise RuntimeError("NIFTY 50 calendar unavailable for overnight alignment")
    cal = cal_df.index
    drivers = [d for d in DRIVERS if d[0] in drv_bars and len(drv_bars[d[0]]) >= 200]
    asia = [a for a in ASIA_MARKETS if a[0] in asia_hist.columns and asia_hist[a[0]].notna().sum() >= 200]
    G, GA = len(drivers), len(asia)

    # ---- US / commodity overnight matrix aligned to NSE session pairs ----
    T = len(cal) - 1
    X = np.full((T, G), np.nan)
    for j, (tick, _, _) in enumerate(drivers):
        df = drv_bars[tick]
        d_idx = df.index.values
        closes = df["Close"].to_numpy(dtype=float)
        pos_n = np.searchsorted(d_idx, cal.values[1:], side="left") - 1
        pos_p = np.searchsorted(d_idx, cal.values[:-1], side="left") - 1
        valid = (pos_n >= 0) & (pos_p >= 0) & (pos_n > pos_p)
        mv = np.full(T, np.nan)
        mv[valid] = closes[pos_n[valid]] / closes[pos_p[valid]] - 1.0
        mv[(pos_n >= 0) & (pos_p >= 0) & (pos_n == pos_p)] = 0.0
        X[:, j] = mv
    row_ok = ~np.isnan(X).any(axis=1)

    # ---- Asia pre-open matrix (holiday / missing -> neutral after standardization) ----
    XA = asia_hist.reindex(cal[1:])[[a[0] for a in asia]].to_numpy(dtype=float) if GA else np.zeros((T, 0))
    asia_ok = (~np.isnan(XA)).sum(axis=1) >= max(1, GA // 2) if GA else np.zeros(T, dtype=bool)

    # ---- Stock targets ----
    stocks = [s for s in nse_syms if s in stk_bars]
    N = len(stocks)
    GAP = np.full((T, N), np.nan)
    INTRA = np.full((T, N), np.nan)
    for k, sym in enumerate(stocks):
        df = stk_bars[sym].reindex(cal)
        o = df["Open"].to_numpy(dtype=float)
        c = df["Close"].to_numpy(dtype=float)
        GAP[:, k] = o[1:] / c[:-1] - 1.0
        INTRA[:, k] = c[1:] / o[1:] - 1.0

    split = int(T * 0.70)
    Xc = np.clip(X, -0.25, 0.25)
    mu = np.nanmean(Xc[:split], axis=0)
    sd = np.nanstd(Xc[:split], axis=0) + 1e-9
    Z = (Xc - mu) / sd
    if GA:
        XAc = np.clip(XA, -0.15, 0.15)
        mua = np.nanmean(XAc[:split], axis=0)
        sda = np.nanstd(XAc[:split], axis=0) + 1e-9
        ZA = np.nan_to_num((XAc - mua) / sda, nan=0.0)
    else:
        mua = sda = np.zeros(0)
        ZA = np.zeros((T, 0))
    ZUA = np.hstack([Z, ZA])

    # ---- Which session are we forecasting, and is Asia already informative? ----
    last_nse = cal[-1]
    today = pd.Timestamp(now_ist.date())
    minutes = now_ist.hour * 60 + now_ist.minute
    forecasting_today = bool(last_nse < today and now_ist.weekday() < 5 and minutes < 15 * 60 + 30)
    live_asia_vals = np.zeros(GA)
    asia_markets_in = 0
    if forecasting_today and GA:
        for j, (tick, _) in enumerate(asia):
            mv = (asia_live.get(tick) or {}).get("preopen_move_pct")
            if mv is not None:
                live_asia_vals[j] = (float(np.clip(mv / 100.0, -0.15, 0.15)) - mua[j]) / sda[j]
                asia_markets_in += 1
    use_asia = forecasting_today and asia_markets_in >= 3
    if forecasting_today:
        target_session = str(today.date())
    else:
        nxt = (last_nse + pd.Timedelta(days=1)).normalize()
        while nxt.weekday() >= 5:
            nxt += pd.Timedelta(days=1)
        target_session = str(nxt.date())
    mode = "US overnight + Asia pre-open" if use_asia else "US overnight only (Asia not open yet)"

    # Live US overnight moves since the last NSE close
    live_moves = {}
    live_z = np.zeros(G)
    for j, (tick, _, _) in enumerate(drivers):
        df = drv_bars[tick]
        d_idx = df.index
        before = df[d_idx < last_nse]
        after = df[d_idx >= last_nse]
        mv = float(after["Close"].iloc[-1] / before["Close"].iloc[-1] - 1.0) if len(before) and len(after) else 0.0
        mv_c = float(np.clip(mv, -0.25, 0.25))
        live_z[j] = (mv_c - mu[j]) / sd[j]
        live_moves[tick] = {"move_pct": round(mv * 100.0, 2), "z": round(float(live_z[j]), 2), "as_of": str(df.index[-1].date()), "last": round(float(df["Close"].iloc[-1]), 4)}
    live_vec = np.concatenate([live_z, live_asia_vals]) if use_asia else live_z

    all_names = [(d[0], d[1], d[2]) for d in drivers] + [(a[0], a[1], "Asia (pre-open)") for a in asia]

    stock_rows: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    q_us = {"hit": [], "corr": []}
    q_ua = {"hit": [], "corr": []}

    def _oos(Zm: np.ndarray, rows_tr: np.ndarray, rows_te: np.ndarray, y: np.ndarray) -> tuple[Optional[float], float]:
        b = _ridge(Zm[rows_tr], y[rows_tr], RIDGE_LAMBDA)
        p = Zm[rows_te] @ b
        a = y[rows_te]
        big = np.abs(p) >= np.percentile(np.abs(p), 60)
        hit = float(np.mean(np.sign(p[big]) == np.sign(a[big]))) * 100.0 if big.sum() >= 10 else None
        corr = float(np.corrcoef(p, a)[0, 1]) if np.std(p) > 0 else 0.0
        return hit, corr

    for k, sym in enumerate(stocks):
        y = GAP[:, k]
        ok = row_ok & ~np.isnan(y)
        if ok.sum() < 220:
            continue
        idx = np.where(ok)[0]
        tr, te = idx[idx < split], idx[idx >= split]
        if len(tr) < 150 or len(te) < 50:
            continue
        hit_u, corr_u = _oos(Z, tr, te, y)
        q_us["corr"].append(corr_u)
        if hit_u is not None:
            q_us["hit"].append(hit_u)

        hit_a = corr_a = None
        if GA:
            ok_a = ok & asia_ok
            ia = np.where(ok_a)[0]
            tra, tea = ia[ia < split], ia[ia >= split]
            if len(tra) >= 150 and len(tea) >= 50:
                hit_a, corr_a = _oos(ZUA, tra, tea, y)
                q_ua["corr"].append(corr_a)
                if hit_a is not None:
                    q_ua["hit"].append(hit_a)

        if use_asia and corr_a is not None:
            rows_all = np.where(ok & asia_ok)[0]
            b_full = _ridge(ZUA[rows_all], y[rows_all], RIDGE_LAMBDA)
            names_used = all_names
            hit_sel, corr_sel = hit_a, corr_a
        else:
            b_full = _ridge(Z[idx], y[idx], RIDGE_LAMBDA)
            names_used = all_names[:G]
            hit_sel, corr_sel = hit_u, corr_u
        vec = live_vec[: len(b_full)]
        pred_live = float(vec @ b_full) * 100.0
        contrib = vec * b_full * 100.0
        top_c = np.argsort(-np.abs(contrib))[:3]
        drivers_explain = [
            {"driver": names_used[j][0], "name": names_used[j][1], "contrib_pct": round(float(contrib[j]), 2)}
            for j in top_c
            if abs(contrib[j]) >= 0.05
        ]

        gaps = y[idx]
        intra = INTRA[idx, k]
        thr = np.nanpercentile(np.abs(gaps), 85)
        up_big, dn_big = gaps >= thr, gaps <= -thr
        cont_up = float(np.nanmean(intra[up_big])) * 100.0 if up_big.sum() >= 8 else None
        cont_dn = float(np.nanmean(intra[dn_big])) * 100.0 if dn_big.sum() >= 8 else None

        # Structural single-driver links (both halves agree), US drivers + Asia pre-open
        for j, (tick, name, grp) in enumerate(all_names):
            if j < G:
                xj = X[idx, j]
                rows_ok = np.ones(len(idx), dtype=bool)
            else:
                xj = XA[idx, j - G]
                rows_ok = ~np.isnan(xj)
            xs, gs = xj[rows_ok], gaps[rows_ok]
            if len(xs) < 150 or np.std(xs) <= 0:
                continue
            r = float(np.corrcoef(xs, gs)[0, 1])
            t_stat = r * math.sqrt(max(len(xs) - 2, 1) / max(1e-9, 1.0 - r * r))
            if abs(t_stat) < 3.0:
                continue
            h = len(xs) // 2
            r1 = float(np.corrcoef(xs[:h], gs[:h])[0, 1])
            r2 = float(np.corrcoef(xs[h:], gs[h:])[0, 1])
            if np.sign(r1) != np.sign(r2) or min(abs(r1), abs(r2)) < 0.08:
                continue
            beta = float(np.cov(xs, gs)[0, 1] / np.var(xs))
            if j < G:
                live_mv = live_moves[tick]["move_pct"]
            else:
                live_mv = (asia_live.get(tick) or {}).get("preopen_move_pct") if forecasting_today else None
            links.append({
                "driver": tick,
                "driver_name": name,
                "driver_group": grp,
                "symbol": sym,
                "sector": meta[sym]["sector"],
                "owned": bool(meta[sym]["owned"]),
                "corr": round(r, 3),
                "t_stat": round(t_stat, 1),
                "beta": round(beta, 3),
                "corr_y1": round(r1, 3),
                "corr_y2": round(r2, 3),
                "live_driver_move_pct": live_mv if live_mv is not None else 0.0,
                "live_implied_gap_pct": round(beta * (live_mv or 0.0), 2),
            })

        stock_rows.append({
            "symbol": sym,
            "name": meta[sym]["name"],
            "sector": meta[sym]["sector"],
            "owned": bool(meta[sym]["owned"]),
            "last_close": round(float(stk_bars[sym]["Close"].iloc[-1]), 2),
            "last_bar_date": str(stk_bars[sym].index[-1].date()),
            "predicted_gap_pct": round(pred_live, 2),
            "drivers_explain": drivers_explain,
            "oos_sign_hit_pct": round(hit_sel, 1) if hit_sel is not None else None,
            "oos_corr": round(corr_sel, 3),
            "oos_corr_us_only": round(corr_u, 3),
            "oos_corr_us_asia": round(corr_a, 3) if corr_a is not None else None,
            "gap_continuation_up_pct": round(cont_up, 2) if cont_up is not None else None,
            "gap_continuation_down_pct": round(cont_dn, 2) if cont_dn is not None else None,
            "avg_abs_gap_pct": round(float(np.nanmean(np.abs(gaps))) * 100.0, 2),
        })

    stock_rows.sort(key=lambda r: r["predicted_gap_pct"])
    links.sort(key=lambda l: -abs(l["corr"]))

    # ---- Universe-wide gap behaviour (fade vs extend) ----
    Gv, Iv = GAP.ravel(), INTRA.ravel()
    m = ~np.isnan(Gv) & ~np.isnan(Iv)
    Gv, Iv = Gv[m], Iv[m]
    gap_behaviour = []
    for lo, hi, lbl in [(-1, -0.02, "Gap down ≥ 2%"), (-0.02, -0.007, "Gap down 0.7–2%"), (-0.007, 0.007, "Flat open"), (0.007, 0.02, "Gap up 0.7–2%"), (0.02, 1, "Gap up ≥ 2%")]:
        sel = (Gv > lo) & (Gv <= hi)
        if sel.sum() >= 50:
            gap_behaviour.append({
                "bucket": lbl,
                "count": int(sel.sum()),
                "avg_open_to_close_pct": round(float(Iv[sel].mean()) * 100.0, 2),
                "close_above_open_pct": round(float((Iv[sel] > 0).mean()) * 100.0, 1),
            })

    # ---- Driver scoreboard (US + Asia) ----
    driver_rows = []
    for (tick, name, grp) in all_names:
        dl = [l for l in links if l["driver"] == tick]
        if tick in live_moves:
            info = live_moves[tick]
        else:
            al = asia_live.get(tick) or {}
            mv = al.get("preopen_move_pct") if forecasting_today else None
            j = [a[0] for a in asia].index(tick)
            z = ((float(np.clip((mv or 0.0) / 100.0, -0.15, 0.15)) - mua[j]) / sda[j]) if mv is not None else 0.0
            info = {
                "move_pct": mv if mv is not None else 0.0,
                "z": round(float(z), 2),
                "as_of": (f"today {al.get('last_bar_close_ist')} IST" if mv is not None else f"not open yet (last close {al.get('prev_close_date', '—')})"),
                "last": 0.0,
            }
        driver_rows.append({"driver": tick, "name": name, "group": grp, **info, "links_count": len(dl), "top_links": dl[:6]})
    driver_rows.sort(key=lambda d: (-abs(d["z"])))

    owned_rows = [r for r in stock_rows if r["owned"]]
    reliable = [r for r in stock_rows if (r["oos_sign_hit_pct"] or 0) >= 58.0 and r["oos_corr"] >= 0.15]

    def _med(v: list[float]) -> Optional[float]:
        return round(float(np.median(v)), 3) if v else None

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 1),
        "last_nse_session": str(last_nse.date()),
        "target_session": target_session,
        "mode": mode,
        "uses_asia": use_asia,
        "asia_markets_in": asia_markets_in,
        "asia_live": [{"driver": a[0], **(asia_live.get(a[0]) or {"name": a[1]})} for a in asia],
        "sessions_modeled": int(row_ok.sum()),
        "drivers_count": G + GA,
        "stocks_modeled": len(stock_rows),
        "model_quality": {
            "median_oos_sign_hit_pct": _med(q_ua["hit"] if use_asia else q_us["hit"]),
            "median_oos_corr": _med(q_ua["corr"] if use_asia else q_us["corr"]),
            "us_only": {"median_sign_hit_pct": _med(q_us["hit"]), "median_corr": _med(q_us["corr"])},
            "us_asia": {"median_sign_hit_pct": _med(q_ua["hit"]), "median_corr": _med(q_ua["corr"])},
            "reliable_stocks": len(reliable),
            "note": "Sign hit-rate measured on the newest 30% of sessions, top-40% largest predicted gaps only. Asia uses only hourly bars closed by 09:00 IST.",
        },
        "gap_behaviour": gap_behaviour,
        "drivers": driver_rows,
        "predicted_gaps_down": stock_rows[:15],
        "predicted_gaps_up": list(reversed(stock_rows[-15:])),
        "portfolio_gaps": sorted(owned_rows, key=lambda r: r["predicted_gap_pct"]),
        "links": links[:100],
        "all_stocks": stock_rows,
    }
    save_portfolio_state(ECHO_CACHE_KEY, result)
    return result
