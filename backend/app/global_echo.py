"""Global Overnight Echo Engine — what last night's world markets imply for today's NSE open.

Timing (no look-ahead):
  * NSE session P closes at 15:30 IST. US cash sessions dated P run ~19:00–02:30 IST, i.e. AFTER
    India has closed. Commodities / FX daily bars also settle overnight.
  * For each consecutive NSE session pair (P -> N), a global driver's overnight move is
        move_g = Close_g(last driver session dated < N) / Close_g(last driver session dated < P) - 1
    which only contains information published before NSE session N opens.
  * Targets per NSE stock:  gap = Open_N / Close_P - 1   (what the open prices in)
                            intraday = Close_N / Open_N - 1 (does the gap extend or fade?)

Model:
  * Per stock, a ridge regression of the gap on all standardized driver moves, trained on the
    first 70% of history and tested on the newest 30% (OOS sign hit-rate & correlation reported
    honestly), then refit on everything for the live forecast.
  * Structural links: driver -> stock pairs with |t| >= 3 overall AND the same sign in both halves.
  * Live: tonight's driver moves since the last NSE close -> predicted gap for every stock,
    plus the stock's historical gap-continuation tendency on big-gap days.
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from .cache import get_portfolio_state, save_portfolio_state
from .lead_lag import _build_universe_meta
from .model_feedback import fetch_daily_bars

logger = logging.getLogger(__name__)

ECHO_CACHE_KEY = "global_echo_v1"
ECHO_TTL_SEC = 1800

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
DRIVER_META = {d[0]: {"name": d[1], "group": d[2]} for d in DRIVERS}
RIDGE_LAMBDA = 8.0


def _ridge(X: np.ndarray, y: np.ndarray, lam: float) -> np.ndarray:
    k = X.shape[1]
    return np.linalg.solve(X.T @ X + lam * np.eye(k), X.T @ y)


def compute_global_echo(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(ECHO_CACHE_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < ECHO_TTL_SEC:
            return cached

    t0 = time.time()
    meta = _build_universe_meta()
    nse_syms = sorted(meta.keys())

    drv_bars = fetch_daily_bars([d[0] for d in DRIVERS] + ["^NSEI"], period="2y", raw=True)
    stk_bars = fetch_daily_bars(nse_syms, period="2y")

    cal_df = drv_bars.get("^NSEI")
    if cal_df is None or len(cal_df) < 200:
        raise RuntimeError("NIFTY 50 calendar unavailable for overnight alignment")
    cal = cal_df.index
    drivers = [d for d in DRIVERS if d[0] in drv_bars and len(drv_bars[d[0]]) >= 200]
    G = len(drivers)

    # Driver overnight moves aligned to NSE session pairs (P = cal[i-1], N = cal[i])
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
        # Sessions with no new driver print = genuinely zero overnight information
        mv[(pos_n >= 0) & (pos_p >= 0) & (pos_n == pos_p)] = 0.0
        X[:, j] = mv

    row_ok = ~np.isnan(X).any(axis=1)

    # Stock targets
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

    # Standardize drivers (train-window stats) — winsorize extreme prints (e.g. negative crude 2020-style)
    Xc = np.clip(X, -0.25, 0.25)
    split = int(T * 0.70)
    mu = np.nanmean(Xc[:split], axis=0)
    sd = np.nanstd(Xc[:split], axis=0) + 1e-9
    Z = (Xc - mu) / sd

    # Live overnight moves since the last NSE close
    last_nse = cal[-1]
    live_moves = {}
    live_z = np.zeros(G)
    for j, (tick, _, _) in enumerate(drivers):
        df = drv_bars[tick]
        d_idx = df.index
        before = df[d_idx < last_nse]
        after = df[d_idx >= last_nse]
        if len(before) == 0:
            mv = 0.0
        elif len(after) == 0:
            mv = 0.0
        else:
            mv = float(after["Close"].iloc[-1] / before["Close"].iloc[-1] - 1.0)
        mv_c = float(np.clip(mv, -0.25, 0.25))
        live_z[j] = (mv_c - mu[j]) / sd[j]
        live_moves[tick] = {
            "move_pct": round(mv * 100.0, 2),
            "z": round(float(live_z[j]), 2),
            "as_of": str(df.index[-1].date()),
            "last": round(float(df["Close"].iloc[-1]), 4),
        }

    # Per-stock ridge forecasts + OOS evaluation + structural links
    stock_rows: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    oos_hits_all: list[float] = []
    oos_corrs: list[float] = []

    for k, sym in enumerate(stocks):
        y = GAP[:, k]
        ok = row_ok & ~np.isnan(y)
        if ok.sum() < 220:
            continue
        idx = np.where(ok)[0]
        tr = idx[idx < split]
        te = idx[idx >= split]
        if len(tr) < 150 or len(te) < 50:
            continue

        b_tr = _ridge(Z[tr], y[tr], RIDGE_LAMBDA)
        pred_te = Z[te] @ b_tr
        act_te = y[te]
        big = np.abs(pred_te) >= np.percentile(np.abs(pred_te), 60)
        hit = float(np.mean(np.sign(pred_te[big]) == np.sign(act_te[big]))) * 100.0 if big.sum() >= 10 else None
        corr_oos = float(np.corrcoef(pred_te, act_te)[0, 1]) if np.std(pred_te) > 0 else 0.0
        if hit is not None:
            oos_hits_all.append(hit)
        oos_corrs.append(corr_oos)

        b_full = _ridge(Z[idx], y[idx], RIDGE_LAMBDA)
        pred_live = float(live_z @ b_full) * 100.0
        contrib = live_z * b_full * 100.0
        top_c = np.argsort(-np.abs(contrib))[:3]
        drivers_explain = [
            {"driver": drivers[j][0], "name": drivers[j][1], "contrib_pct": round(float(contrib[j]), 2)}
            for j in top_c
            if abs(contrib[j]) >= 0.05
        ]

        # Gap continuation: on historically big gaps, does the session extend or fade?
        gaps = y[idx]
        intra = INTRA[idx, k]
        thr = np.nanpercentile(np.abs(gaps), 85)
        up_big = gaps >= thr
        dn_big = gaps <= -thr
        cont_up = float(np.nanmean(intra[up_big])) * 100.0 if up_big.sum() >= 8 else None
        cont_dn = float(np.nanmean(intra[dn_big])) * 100.0 if dn_big.sum() >= 8 else None

        # Structural single-driver links (both halves agree)
        for j, (tick, name, grp) in enumerate(drivers):
            xj = X[idx, j]
            if np.std(xj) <= 0:
                continue
            r = float(np.corrcoef(xj, gaps)[0, 1])
            n_obs = len(idx)
            t_stat = r * math.sqrt(max(n_obs - 2, 1) / max(1e-9, 1.0 - r * r))
            if abs(t_stat) < 3.0:
                continue
            h = len(idx) // 2
            r1 = float(np.corrcoef(xj[:h], gaps[:h])[0, 1])
            r2 = float(np.corrcoef(xj[h:], gaps[h:])[0, 1])
            if np.sign(r1) != np.sign(r2) or min(abs(r1), abs(r2)) < 0.08:
                continue
            beta = float(np.cov(xj, gaps)[0, 1] / np.var(xj))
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
                "gap_per_1pct": round(beta, 3),
                "live_driver_move_pct": live_moves[tick]["move_pct"],
                "live_implied_gap_pct": round(beta * live_moves[tick]["move_pct"], 2),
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
            "oos_sign_hit_pct": round(hit, 1) if hit is not None else None,
            "oos_corr": round(corr_oos, 3),
            "gap_continuation_up_pct": round(cont_up, 2) if cont_up is not None else None,
            "gap_continuation_down_pct": round(cont_dn, 2) if cont_dn is not None else None,
            "avg_abs_gap_pct": round(float(np.nanmean(np.abs(gaps))) * 100.0, 2),
        })

    stock_rows.sort(key=lambda r: r["predicted_gap_pct"])
    links.sort(key=lambda l: -abs(l["corr"]))

    # Per-driver top links summary
    driver_rows = []
    for j, (tick, name, grp) in enumerate(drivers):
        dl = [l for l in links if l["driver"] == tick]
        driver_rows.append({
            "driver": tick,
            "name": name,
            "group": grp,
            **live_moves[tick],
            "links_count": len(dl),
            "top_links": dl[:6],
        })
    driver_rows.sort(key=lambda d: -abs(d["z"]))

    owned_rows = [r for r in stock_rows if r["owned"]]
    reliable = [r for r in stock_rows if (r["oos_sign_hit_pct"] or 0) >= 58.0 and r["oos_corr"] >= 0.15]

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 1),
        "last_nse_session": str(last_nse.date()),
        "sessions_modeled": int(row_ok.sum()),
        "drivers_count": G,
        "stocks_modeled": len(stock_rows),
        "model_quality": {
            "median_oos_sign_hit_pct": round(float(np.median(oos_hits_all)), 1) if oos_hits_all else None,
            "median_oos_corr": round(float(np.median(oos_corrs)), 3) if oos_corrs else None,
            "reliable_stocks": len(reliable),
            "note": "Sign hit-rate measured on the newest 30% of sessions, top-40% largest predicted gaps only.",
        },
        "drivers": driver_rows,
        "predicted_gaps_down": stock_rows[:15],
        "predicted_gaps_up": list(reversed(stock_rows[-15:])),
        "portfolio_gaps": sorted(owned_rows, key=lambda r: r["predicted_gap_pct"]),
        "links": links[:80],
        "all_stocks": stock_rows,
    }
    save_portfolio_state(ECHO_CACHE_KEY, result)
    return result
