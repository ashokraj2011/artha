"""Time-Series Analysis Lab for NSE Market Cap Segments, Sectors & Individual Stocks.

Powered by `qtmath` (Levels 5 & 10) + scipy/numpy:
  - 5-Year Monthly Seasonality Heatmap (Jan–Dec avg return, win rate, best/worst)
  - Trend / Residual Decomposition & Z-Score Distance from Structural Trend
  - Hurst Exponent (Persistence vs Mean-Reversion), ACF Correlogram (Lags 1–15), ADF & OU Half-Life
  - GARCH(1,1) Conditional Volatility & 5-Year Volatility Percentile Cone (20D / 60D / 120D)
  - Underwater Drawdown Profile & Recovery Analytics
  - 2-State Causal Gaussian HMM Regime Filter directly on any Segment, Sector, or Stock
  - Rolling 60D Relative Strength, Rolling Beta & Lead-Lag Cross-Correlation vs NIFTY 50
"""

from __future__ import annotations

import logging
import math
import re
import time
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import qtmath as qm
import yfinance as yf
from scipy import stats as scipy_stats

from .cache import get_portfolio_state, save_portfolio_state
from .scanner import _extract_symbol_df

logger = logging.getLogger(__name__)

INDIA_RF = 0.070
TS_OVERVIEW_CACHE_KEY = "timeseries_overview_v1"
TS_OVERVIEW_TTL_SEC = 4 * 3600

# Verified 5-year Yahoo Finance tickers for NSE Market Cap Segments & Sectors
SEGMENT_CATALOG: list[dict[str, str]] = [
    {"id": "NIFTY50", "ticker": "^NSEI", "name": "NIFTY 50 (Large Cap)", "category": "Segment"},
    {"id": "NIFTYNEXT50", "ticker": "JUNIORBEES.NS", "name": "NIFTY Next 50", "category": "Segment"},
    {"id": "NIFTYMIDCAP", "ticker": "^NSMIDCP", "name": "NIFTY Midcap 50 / Midcap", "category": "Segment"},
    {"id": "NIFTYSMALLCAP", "ticker": "HDFCSML250.NS", "name": "NIFTY Smallcap 250", "category": "Segment"},
    {"id": "NIFTY500", "ticker": "^CRSLDX", "name": "NIFTY 500 (Broad Market)", "category": "Segment"},
]

SECTOR_CATALOG: list[dict[str, str]] = [
    {"id": "NIFTYBANK", "ticker": "^NSEBANK", "name": "NIFTY Bank", "category": "Sector"},
    {"id": "NIFTYPHARMA", "ticker": "^CNXPHARMA", "name": "NIFTY Pharma", "category": "Sector"},
    {"id": "NIFTYFMCG", "ticker": "^CNXFMCG", "name": "NIFTY FMCG", "category": "Sector"},
    {"id": "NIFTYAUTO", "ticker": "^CNXAUTO", "name": "NIFTY Auto", "category": "Sector"},
    {"id": "NIFTYMETAL", "ticker": "^CNXMETAL", "name": "NIFTY Metal", "category": "Sector"},
    {"id": "NIFTYENERGY", "ticker": "^CNXENERGY", "name": "NIFTY Energy", "category": "Sector"},
    {"id": "NIFTYIT", "ticker": "^CNXIT", "name": "NIFTY IT", "category": "Sector"},
    {"id": "NIFTYINFRA", "ticker": "^CNXINFRA", "name": "NIFTY Infrastructure", "category": "Sector"},
    {"id": "NIFTYPSE", "ticker": "^CNXPSE", "name": "NIFTY PSE (PSU)", "category": "Sector"},
    {"id": "NIFTYREALTY", "ticker": "^CNXREALTY", "name": "NIFTY Realty", "category": "Sector"},
]

CATALOG_BY_ID: dict[str, dict[str, str]] = {item["id"]: item for item in (SEGMENT_CATALOG + SECTOR_CATALOG)}
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Lightweight in-memory cache for individual target deep-dives (TTL 15 min)
_target_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_TARGET_CACHE_TTL = 900.0


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        f = float(val)
        return default if (math.isnan(f) or math.isinf(f)) else f
    except Exception:
        return default


def _compute_hurst_exponent(log_prices: np.ndarray) -> float:
    """Estimate Hurst exponent H via multi-lag diffusion scaling: Var(p_{t+tau}-p_t) ~ tau^(2H)."""
    if len(log_prices) < 80:
        return 0.5
    lags = [2, 4, 8, 16, 32, 64]
    valid_lags: list[float] = []
    variances: list[float] = []
    for tau in lags:
        if tau * 3 >= len(log_prices):
            continue
        diffs = log_prices[tau:] - log_prices[:-tau]
        v = float(np.var(diffs, ddof=1))
        if v > 1e-12:
            valid_lags.append(math.log(tau))
            variances.append(math.log(v))
    if len(valid_lags) < 3:
        return 0.5
    slope = float(np.polyfit(valid_lags, variances, 1)[0])
    return float(np.clip(slope / 2.0, 0.15, 0.85))


def _compute_monthly_seasonality(close: pd.Series) -> dict[str, Any]:
    """Compute month-by-month historical return & win rate across all available years."""
    monthly = close.resample("ME").last().dropna()
    m_ret = monthly.pct_change().dropna() * 100.0

    months_out: list[dict[str, Any]] = []
    now_month = datetime.now().month
    next_month = 1 if now_month == 12 else now_month + 1

    for m_num in range(1, 13):
        vals = m_ret[m_ret.index.month == m_num].to_numpy(dtype=float)
        cnt = len(vals)
        if cnt > 0:
            avg_r = float(np.mean(vals))
            med_r = float(np.median(vals))
            win_r = float(np.mean(vals > 0) * 100.0)
            best_r = float(np.max(vals))
            worst_r = float(np.min(vals))
        else:
            avg_r = med_r = best_r = worst_r = 0.0
            win_r = 50.0

        months_out.append(
            {
                "month_num": m_num,
                "month": MONTH_NAMES[m_num - 1],
                "avg_return_pct": round(avg_r, 2),
                "median_return_pct": round(med_r, 2),
                "win_rate_pct": round(win_r, 0),
                "best_pct": round(best_r, 1),
                "worst_pct": round(worst_r, 1),
                "years": cnt,
                "is_current_month": m_num == now_month,
                "is_next_month": m_num == next_month,
            }
        )

    ranked_best = sorted(months_out, key=lambda x: x["avg_return_pct"], reverse=True)
    best_3 = [m["month"] for m in ranked_best[:3]]
    worst_3 = [m["month"] for m in ranked_best[-3:]]
    curr_m = months_out[now_month - 1]
    next_m = months_out[next_month - 1]

    return {
        "months": months_out,
        "best_months": best_3,
        "worst_months": worst_3,
        "current_month": curr_m,
        "next_month": next_m,
    }


def _compute_vol_cone(log_ret: pd.Series) -> dict[str, Any]:
    """Compute historical volatility percentile cone for 20D, 60D, and 120D rolling windows."""
    windows = [20, 60, 120]
    cone_rows: list[dict[str, Any]] = []
    for w in windows:
        rv = (log_ret.rolling(w).std() * math.sqrt(252.0) * 100.0).dropna()
        if len(rv) < 20:
            continue
        curr = float(rv.iloc[-1])
        p10 = float(np.percentile(rv, 10))
        p25 = float(np.percentile(rv, 25))
        p50 = float(np.percentile(rv, 50))
        p75 = float(np.percentile(rv, 75))
        p90 = float(np.percentile(rv, 90))
        pct_rank = float(np.mean(rv <= curr) * 100.0)
        cone_rows.append(
            {
                "window_days": w,
                "current_vol_pct": round(curr, 1),
                "p10_pct": round(p10, 1),
                "p25_pct": round(p25, 1),
                "p50_pct": round(p50, 1),
                "p75_pct": round(p75, 1),
                "p90_pct": round(p90, 1),
                "percentile": round(pct_rank, 0),
            }
        )

    vol_20_pctile = cone_rows[0]["percentile"] if cone_rows else 50.0
    if vol_20_pctile <= 25:
        cone_verdict = "Compressed (Coiled Spring — Breakout Watch)"
    elif vol_20_pctile >= 75:
        cone_verdict = "Elevated Risk (Trim Size / Widen Stops)"
    else:
        cone_verdict = "Normal Historical Volatility Band"

    return {
        "windows": cone_rows,
        "vol_20d_percentile": vol_20_pctile,
        "verdict": cone_verdict,
    }


def _compute_drawdown_profile(close: pd.Series) -> tuple[dict[str, Any], pd.Series]:
    """Compute 5Y underwater drawdown curve, max drawdown, and recovery profile."""
    running_max = close.cummax()
    dd = ((close / running_max) - 1.0) * 100.0
    curr_dd = float(dd.iloc[-1])
    max_dd = float(dd.min())
    max_dd_date = dd.idxmin().strftime("%Y-%m-%d") if hasattr(dd.idxmin(), "strftime") else str(dd.idxmin())[:10]
    pct_near_high = float(np.mean(dd >= -5.0) * 100.0)

    # Average drawdown episode recovery duration (trading days)
    in_dd = dd < -3.0
    episodes: list[int] = []
    cur_len = 0
    for flag in in_dd:
        if flag:
            cur_len += 1
        elif cur_len >= 5:
            episodes.append(cur_len)
            cur_len = 0
        else:
            cur_len = 0
    avg_rec_days = round(float(np.mean(episodes)), 0) if episodes else None

    return (
        {
            "current_drawdown_pct": round(curr_dd, 1),
            "max_drawdown_5y_pct": round(max_dd, 1),
            "max_drawdown_date": max_dd_date,
            "pct_days_within_5pct_of_ath": round(pct_near_high, 1),
            "avg_recovery_days": int(avg_rec_days) if avg_rec_days is not None else None,
        },
        dd,
    )


def _resolve_target(target: str) -> dict[str, str]:
    raw = target.strip().upper()
    if raw in CATALOG_BY_ID:
        return dict(CATALOG_BY_ID[raw])
    # Check by ticker match
    for item in SEGMENT_CATALOG + SECTOR_CATALOG:
        if item["ticker"].upper() == raw or item["name"].upper() == raw:
            return dict(item)
    # Treat as NSE individual stock symbol
    clean = re.sub(r"-(BE|BZ|SM|BL|IL)$", "", raw.replace(".NS", ""))
    return {
        "id": clean,
        "ticker": f"{clean}.NS",
        "name": f"{clean} (NSE Equity)",
        "category": "Stock",
    }


def _analyze_series_core(
    meta: dict[str, str],
    close: pd.Series,
    nifty_close: Optional[pd.Series],
    include_full_series: bool = True,
) -> dict[str, Any]:
    """Core time-series computation engine shared by deep-dive and multi-segment overview."""
    close = pd.to_numeric(close, errors="coerce").dropna()
    close = close[close > 0]
    if len(close) < 120:
        raise ValueError(f"Insufficient price history ({len(close)} bars) for {meta['id']}")

    log_p_series = np.log(close)
    log_p = log_p_series.to_numpy(dtype=float)
    log_ret_s = log_p_series.diff().dropna()
    log_ret = log_ret_s.to_numpy(dtype=float)
    n_obs = len(log_ret)

    price_now = float(close.iloc[-1])

    def _ret_n(days: int) -> Optional[float]:
        if len(close) <= days:
            return None
        return round(((price_now / float(close.iloc[-days - 1])) - 1.0) * 100.0, 1)

    years_span = max(n_obs / 252.0, 0.5)
    cagr = round(((price_now / float(close.iloc[0])) ** (1.0 / years_span) - 1.0) * 100.0, 1)
    ann_vol = float(np.std(log_ret, ddof=1)) * math.sqrt(252.0) * 100.0
    rf_daily = INDIA_RF / 252.0
    ex = log_ret - rf_daily
    sd_ex = max(float(np.std(ex, ddof=1)), 1e-6)
    sr_daily = float(np.mean(ex)) / sd_ex
    sharpe_ann = round(sr_daily * math.sqrt(252.0), 2)
    skew = round(_safe_float(scipy_stats.skew(log_ret), 0.0), 2)
    kurt = round(_safe_float(scipy_stats.kurtosis(log_ret, fisher=False), 3.0), 2)
    psr_pct = round(
        _safe_float(qm.research.probabilistic_sharpe_ratio(sr_daily, 0.0, n_obs, skew=skew, kurtosis=kurt), 0.5) * 100.0,
        1,
    )
    vol_drag_pct = round(_safe_float(qm.stochastic.volatility_drag(ann_vol / 100.0), 0.0) * 100.0, 2)

    # 1. Hurst Exponent, ACF(1..15), ADF, Half-Life
    hurst = round(_compute_hurst_exponent(log_p), 3)
    if hurst >= 0.55:
        hurst_regime = "Trending / Persistent"
        hurst_hint = "Trends persist longer than random chance — breakout and trend-following rules have statistical tailwind."
    elif hurst <= 0.45:
        hurst_regime = "Mean-Reverting"
        hurst_hint = "Price snaps back toward its moving average — buy red-day pullbacks and avoid chasing vertical rallies."
    else:
        hurst_regime = "Random Walk / Balanced"
        hurst_hint = "Weak serial memory — combine fundamentals, seasonality, and relative strength rather than pure price memory."

    sig_band = round(1.96 / math.sqrt(max(n_obs, 1)), 3)
    acf_lags = []
    for k in range(1, 16):
        val = round(_safe_float(qm.time_series.autocorrelation(log_ret, lag=k), 0.0), 3)
        acf_lags.append({"lag": k, "acf": val, "significant": abs(val) >= sig_band})

    # ADF on 1Y detrended log-price residual (tests whether deviations from trend mean-revert!)
    recent_lp = log_p[-min(252, len(log_p)) :]
    x_t = np.arange(len(recent_lp), dtype=float)
    slope_t, intercept_t = np.polyfit(x_t, recent_lp, 1)
    detrended = recent_lp - (slope_t * x_t + intercept_t)
    adf_res = qm.time_series.adf_test(detrended, lags=1)
    adf_stat = round(_safe_float(adf_res.get("stat"), 0.0), 2)
    adf_stationary = bool(adf_res.get("stationary_5pct", False))
    try:
        hl_raw = float(qm.time_series.half_life_from_series(detrended))
        half_life_days = round(hl_raw, 1) if (math.isfinite(hl_raw) and 1.0 <= hl_raw <= 250.0) else None
    except Exception:
        half_life_days = None

    # Trend / Residual Decomposition
    trend_series = close.rolling(63, min_periods=20).mean()
    resid_pct_series = ((close - trend_series) / trend_series) * 100.0
    resid_sd = float(resid_pct_series.dropna().tail(252).std()) or 1.0
    curr_resid_pct = float(resid_pct_series.iloc[-1]) if not math.isnan(float(resid_pct_series.iloc[-1])) else 0.0
    trend_zscore = round(curr_resid_pct / max(resid_sd, 0.5), 2)

    # 2. GARCH(1,1) & 5Y Volatility Cone
    garch_vars = qm.time_series.garch_variance_path(log_ret, omega=1e-6, alpha=0.07, beta=0.90)
    garch_vol_series = pd.Series(np.sqrt(np.maximum(garch_vars, 1e-10) * 252.0) * 100.0, index=log_ret_s.index)
    garch_vol_now = round(float(garch_vol_series.iloc[-1]), 1)
    vol_cone = _compute_vol_cone(log_ret_s)

    # 3. Drawdown Profile
    dd_stats, dd_series = _compute_drawdown_profile(close)

    # 4. 2-State Causal Gaussian HMM Regime on THIS Segment / Sector / Stock
    split_idx = max(120, int(n_obs * 0.70))
    P_hmm, mu_hmm, sd_hmm, _ = qm.research.fit_gaussian_hmm(log_ret[:split_idx], n_states=2, n_iter=70, seed=42)
    filt = qm.research.hmm_filter(log_ret, P_hmm, mu_hmm, sd_hmm)
    stat_dist = qm.research.stationary_distribution(P_hmm)
    if sd_hmm[0] >= sd_hmm[1]:
        stress_idx, calm_idx = 0, 1
    else:
        stress_idx, calm_idx = 1, 0

    calm_prob_now = round(float(filt[-1, calm_idx]) * 100.0, 1)
    stress_prob_now = round(float(filt[-1, stress_idx]) * 100.0, 1)
    hmm_regime_label = (
        "Low-Vol Calm" if calm_prob_now >= 55.0 else ("High-Vol Stress" if stress_prob_now >= 55.0 else "Transition")
    )
    calm_prob_series = pd.Series(filt[:, calm_idx] * 100.0, index=log_ret_s.index)

    hmm_info = {
        "current_regime": hmm_regime_label,
        "calm_prob_pct": calm_prob_now,
        "stress_prob_pct": stress_prob_now,
        "calm_state_vol_pct": round(float(sd_hmm[calm_idx]) * math.sqrt(252.0) * 100.0, 1),
        "stress_state_vol_pct": round(float(sd_hmm[stress_idx]) * math.sqrt(252.0) * 100.0, 1),
        "calm_persistence_pct": round(float(P_hmm[calm_idx, calm_idx]) * 100.0, 1),
        "calm_avg_days": round(1.0 / max(1.0 - float(P_hmm[calm_idx, calm_idx]), 0.01), 0),
        "stress_avg_days": round(1.0 / max(1.0 - float(P_hmm[stress_idx, stress_idx]), 0.01), 0),
        "calm_long_run_pct": round(float(stat_dist[calm_idx]) * 100.0, 1),
    }

    # 5. Monthly Seasonality
    seasonality = _compute_monthly_seasonality(close)

    # 6. Rolling Relative Leadership & Lead-Lag Cross-Correlation vs NIFTY 50
    rs_60d_series = pd.Series(0.0, index=close.index)
    rolling_beta = 1.0
    corr_nifty = 1.0
    lead_lag: list[dict[str, Any]] = []
    lead_lag_verdict = "Benchmark Self (NIFTY 50)"

    if nifty_close is not None and meta["ticker"] != "^NSEI":
        joined = pd.DataFrame({"t": close, "n": nifty_close}).ffill().dropna()
        if len(joined) >= 80:
            rt = np.log(joined["t"] / joined["t"].shift(1)).dropna()
            rn = np.log(joined["n"] / joined["n"].shift(1)).dropna()
            # 60-day relative return spread (%)
            rs_60 = ((joined["t"].pct_change(60) - joined["n"].pct_change(60)) * 100.0).fillna(0.0)
            rs_60d_series = rs_60.reindex(close.index).ffill().fillna(0.0)

            # 1Y Beta & Correlation vs NIFTY 50
            rt_1y = rt.tail(252).to_numpy(dtype=float)
            rn_1y = rn.tail(252).to_numpy(dtype=float)
            if len(rt_1y) >= 40 and np.var(rn_1y) > 1e-10:
                rolling_beta = round(float(np.cov(rt_1y, rn_1y)[0, 1] / np.var(rn_1y)), 2)
                corr_nifty = round(float(np.corrcoef(rt_1y, rn_1y)[0, 1]), 2)

            # Lead-Lag Cross-Correlation (-5 to +5 days):
            # lag > 0 means NIFTY(t - lag) correlates with Target(t) => NIFTY leads Target
            # lag < 0 means Target(t - |lag|) correlates with NIFTY(t) => Target leads NIFTY
            rt_a = rt.to_numpy(dtype=float)
            rn_a = rn.to_numpy(dtype=float)
            for lag in range(-5, 6):
                if lag == 0:
                    c_val = float(np.corrcoef(rt_a, rn_a)[0, 1])
                elif lag > 0:
                    c_val = float(np.corrcoef(rt_a[lag:], rn_a[:-lag])[0, 1])
                else:
                    k = -lag
                    c_val = float(np.corrcoef(rt_a[:-k], rn_a[k:])[0, 1])
                lead_lag.append({"lag_days": lag, "corr": round(_safe_float(c_val, 0.0), 3)})

            # Check strongest non-zero lag
            non_zero = [x for x in lead_lag if x["lag_days"] != 0]
            best_nz = max(non_zero, key=lambda x: abs(x["corr"])) if non_zero else None
            if best_nz and abs(best_nz["corr"]) >= 0.08:
                if best_nz["lag_days"] > 0:
                    lead_lag_verdict = f"NIFTY 50 leads {meta['id']} by ~{best_nz['lag_days']}d (r={best_nz['corr']:+.2f})"
                else:
                    lead_lag_verdict = f"{meta['id']} leads NIFTY 50 by ~{abs(best_nz['lag_days'])}d (r={best_nz['corr']:+.2f})"
            else:
                lead_lag_verdict = f"Moves contemporaneously with NIFTY 50 (lag-0 r={corr_nifty:+.2f})"

    # 7. Compact Chart Timeline (Last 252 trading days sampled cleanly ~126 points)
    chart_points: list[dict[str, Any]] = []
    if include_full_series:
        tail_idx = close.index[-min(252, len(close)) :]
        step = max(1, len(tail_idx) // 125)
        sampled = list(tail_idx[::step])
        if sampled[-1] != tail_idx[-1]:
            sampled.append(tail_idx[-1])
        for dt in sampled:
            px = float(close.loc[dt])
            tr = float(trend_series.loc[dt]) if not math.isnan(float(trend_series.loc[dt])) else px
            gv = float(garch_vol_series.loc[dt]) if dt in garch_vol_series.index else garch_vol_now
            cp = float(calm_prob_series.loc[dt]) if dt in calm_prob_series.index else calm_prob_now
            dd_v = float(dd_series.loc[dt])
            rs_v = float(rs_60d_series.loc[dt])
            chart_points.append(
                {
                    "date": dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt)[:10],
                    "price": round(px, 2),
                    "trend": round(tr, 2),
                    "drawdown_pct": round(dd_v, 1),
                    "garch_vol_pct": round(gv, 1),
                    "calm_prob_pct": round(cp, 1),
                    "rs_60d_pct": round(rs_v, 1),
                }
            )

    return {
        "meta": meta,
        "history": {
            "start_date": close.index[0].strftime("%Y-%m-%d"),
            "end_date": close.index[-1].strftime("%Y-%m-%d"),
            "trading_days": len(close),
            "years": round(years_span, 1),
        },
        "performance": {
            "price": round(price_now, 2),
            "ret_1w_pct": _ret_n(5),
            "ret_1m_pct": _ret_n(21),
            "ret_3m_pct": _ret_n(63),
            "ret_6m_pct": _ret_n(126),
            "ret_1y_pct": _ret_n(252),
            "cagr_pct": cagr,
            "ann_vol_pct": round(ann_vol, 1),
            "sharpe_ann": sharpe_ann,
            "psr_pct": psr_pct,
            "vol_drag_pct": vol_drag_pct,
            "skew": skew,
            "kurtosis": kurt,
            "beta_vs_nifty": rolling_beta,
            "corr_vs_nifty": corr_nifty,
            "rs_60d_vs_nifty_pct": round(float(rs_60d_series.iloc[-1]), 1),
        },
        "persistence": {
            "hurst": hurst,
            "regime": hurst_regime,
            "hint": hurst_hint,
            "adf_detrended_stat": adf_stat,
            "detrended_stationary": adf_stationary,
            "half_life_days": half_life_days,
            "trend_zscore": trend_zscore,
            "trend_distance_pct": round(curr_resid_pct, 1),
            "acf_sig_band": sig_band,
            "acf": acf_lags,
        },
        "volatility": {
            "garch_forecast_vol_pct": garch_vol_now,
            "cone": vol_cone,
        },
        "drawdown": dd_stats,
        "hmm": hmm_info,
        "seasonality": seasonality,
        "lead_lag": {
            "lags": lead_lag,
            "verdict": lead_lag_verdict,
        },
        "series": chart_points,
    }


def get_timeseries_catalog() -> dict[str, Any]:
    return {
        "segments": SEGMENT_CATALOG,
        "sectors": SECTOR_CATALOG,
    }


def compute_timeseries_overview(force_refresh: bool = False) -> dict[str, Any]:
    """Compare all 5 Market Cap Segments + 10 NSE Sectors side-by-side in one fast matrix."""
    if not force_refresh:
        cached = get_portfolio_state(TS_OVERVIEW_CACHE_KEY)
        if isinstance(cached, dict) and (time.time() - cached.get("_cached_ts", 0)) < TS_OVERVIEW_TTL_SEC:
            return cached

    t0 = time.time()
    all_items = SEGMENT_CATALOG + SECTOR_CATALOG
    tickers = [x["ticker"] for x in all_items]
    batch = yf.download(
        tickers=tickers,
        period="5y",
        group_by="ticker",
        auto_adjust=True,
        threads=True,
        progress=False,
    )

    series_map: dict[str, pd.Series] = {}
    for item in all_items:
        sub = _extract_symbol_df(batch, item["ticker"], single_ticker=(len(tickers) == 1))
        if sub is not None and "Close" in sub.columns:
            c = pd.to_numeric(sub["Close"], errors="coerce").dropna()
            c = c[c > 0]
            if len(c) >= 120:
                series_map[item["id"]] = c

    nifty_close = series_map.get("NIFTY50")
    rows: list[dict[str, Any]] = []
    for item in all_items:
        c = series_map.get(item["id"])
        if c is None:
            continue
        try:
            full = _analyze_series_core(item, c, nifty_close, include_full_series=False)
            p = full["performance"]
            pers = full["persistence"]
            sea = full["seasonality"]
            rows.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "category": item["category"],
                    "price": p["price"],
                    "ret_1m_pct": p["ret_1m_pct"],
                    "ret_3m_pct": p["ret_3m_pct"],
                    "ret_1y_pct": p["ret_1y_pct"],
                    "cagr_pct": p["cagr_pct"],
                    "rs_60d_pct": p["rs_60d_vs_nifty_pct"],
                    "sharpe_ann": p["sharpe_ann"],
                    "hurst": pers["hurst"],
                    "hurst_regime": pers["regime"],
                    "trend_zscore": pers["trend_zscore"],
                    "garch_vol_pct": full["volatility"]["garch_forecast_vol_pct"],
                    "vol_percentile": full["volatility"]["cone"]["vol_20d_percentile"],
                    "drawdown_pct": full["drawdown"]["current_drawdown_pct"],
                    "hmm_regime": full["hmm"]["current_regime"],
                    "hmm_calm_pct": full["hmm"]["calm_prob_pct"],
                    "curr_month": sea["current_month"]["month"],
                    "curr_month_avg_pct": sea["current_month"]["avg_return_pct"],
                    "curr_month_win_pct": sea["current_month"]["win_rate_pct"],
                    "next_month": sea["next_month"]["month"],
                    "next_month_avg_pct": sea["next_month"]["avg_return_pct"],
                    "next_month_win_pct": sea["next_month"]["win_rate_pct"],
                }
            )
        except Exception as exc:
            logger.warning("Time-series overview failed for %s: %s", item["id"], exc)

    res = {
        "_cached_ts": time.time(),
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "compute_sec": round(time.time() - t0, 2),
        "segments": [r for r in rows if r["category"] == "Segment"],
        "sectors": [r for r in rows if r["category"] == "Sector"],
    }
    save_portfolio_state(TS_OVERVIEW_CACHE_KEY, res)
    return res


def analyze_timeseries_target(target: str, period: str = "5y", force_refresh: bool = False) -> dict[str, Any]:
    """Run deep time-series analysis on any NSE Segment, Sector, or Stock symbol."""
    meta = _resolve_target(target)
    valid_period = period if period in ("2y", "5y", "10y") else "5y"
    cache_key = f"{meta['id']}::{valid_period}"

    if not force_refresh and cache_key in _target_cache:
        ts, payload = _target_cache[cache_key]
        if (time.time() - ts) < _TARGET_CACHE_TTL:
            return payload

    t0 = time.time()
    tickers = [meta["ticker"]] if meta["ticker"] == "^NSEI" else [meta["ticker"], "^NSEI"]
    batch = yf.download(
        tickers=tickers if len(tickers) > 1 else tickers[0],
        period=valid_period,
        group_by="ticker",
        auto_adjust=True,
        threads=True,
        progress=False,
    )

    sub_t = _extract_symbol_df(batch, meta["ticker"], single_ticker=(len(tickers) == 1))
    if sub_t is None or "Close" not in sub_t.columns:
        raise ValueError(f"Could not download historical prices for {meta['id']} ({meta['ticker']})")
    close_t = pd.to_numeric(sub_t["Close"], errors="coerce").dropna()

    nifty_close = None
    if meta["ticker"] != "^NSEI":
        sub_n = _extract_symbol_df(batch, "^NSEI", single_ticker=False)
        if sub_n is not None and "Close" in sub_n.columns:
            nifty_close = pd.to_numeric(sub_n["Close"], errors="coerce").dropna()

    analysis = _analyze_series_core(meta, close_t, nifty_close, include_full_series=True)
    analysis["period"] = valid_period
    analysis["compute_sec"] = round(time.time() - t0, 2)
    analysis["computed_at"] = datetime.now(timezone.utc).isoformat()

    _target_cache[cache_key] = (time.time(), analysis)
    return analysis
