"""Quantitative Trading Math Engine powered by `qtmath` (Levels 1–10).

Integrates exact institutional formulas from https://github.com/51bodila/quant-trading-math:
  L1 Probability       : Bayes' Theorem posterior win-rate updates
  L2 Statistics        : Sharpe t-stat, p-value, multiple-testing false discovery risk
  L3 Linear Algebra    : Ledoit-Wolf covariance shrinkage, condition number, PCA factors
  L4 Optimization      : Minimum-variance weights, volatility-drag geometric growth
  L5 Time Series       : Autocorrelation regime, ADF cointegration, OU half-life, GARCH(1,1)
  L6 Stochastic Calc   : Volatility drag, Gambler's Ruin survival probability
  L7 Derivatives       : Black-Scholes NIFTY protective put pricing, Greeks & breakeven move
  L8 Risk Management   : Kelly Criterion position sizing (Full / Half / Quarter-Kelly)
  L9 Microstructure    : Square-root market impact (NSE execution slippage in bps & ₹)
  L10 Quant Research   : 2-state Gaussian HMM regime filter, PSR & Deflated Sharpe Ratio (DSR)
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import qtmath as qm
import yfinance as yf
from scipy import stats

from .cache import get_cached_fundamental, get_portfolio_state, save_portfolio_state
from .portfolio import get_portfolio_snapshot
from .predictor import get_latest_ml_prediction
from .scanner import _extract_symbol_df
from .technical import analyze_technical
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

INDIA_RF = 0.070  # 10Y India G-Sec / 91D T-Bill proxy (~7.0%)
NIFTY_LOT_SIZE = 75  # Current NSE standard NIFTY 50 option contract lot size
QUANT_CACHE_KEY = "portfolio_quant_lab_v1"
NIFTY100_QUANT_CACHE_KEY = "nifty100_quant_lab_v1"
QUANT_CACHE_TTL_SEC = 6 * 3600  # 6 hours

# Natural sector / business pairs checked inside the user's live portfolio
PORTFOLIO_PAIR_CANDIDATES: list[tuple[str, str, str]] = [
    ("IOC", "BPCL", "PSU Oil Refining"),
    ("PNB", "BANKBARODA", "PSU Large Banks"),
    ("SBIN", "PNB", "PSU Banking Leaders"),
    ("ICICIBANK", "HDFCBANK", "Private Banking Leaders"),
    ("FEDERALBNK", "SOUTHBANK", "Kerala Private Banks"),
    ("VOLTAS", "BLUESTARCO", "Room AC & Cooling"),
    ("ADANIPORTS", "ADANIENSOL", "Adani Infrastructure"),
    ("WELCORP", "MANINDS", "SAW Steel Pipes"),
    ("HAL", "DATAPATTNS", "Aerospace & Defence"),
    ("HBLENGINE", "TARIL", "Power & Rail Electrification"),
    ("SHYAMMETL", "JSWSTEEL", "Metals & Steel"),
    ("TATAPOWER", "NTPC", "Power Utilities"),
]


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except Exception:
        return default


def _extract_close_series(batch_df: pd.DataFrame, ticker: str, single: bool = False) -> Optional[pd.Series]:
    try:
        if single:
            s = batch_df["Close"] if "Close" in batch_df.columns else None
        elif isinstance(batch_df.columns, pd.MultiIndex):
            if ticker in batch_df.columns.get_level_values(0):
                sub = batch_df[ticker]
                s = sub["Close"] if "Close" in sub.columns else None
            elif "Close" in batch_df.columns.get_level_values(0):
                sub = batch_df["Close"]
                s = sub[ticker] if ticker in sub.columns else None
            else:
                s = None
        else:
            s = batch_df["Close"] if "Close" in batch_df.columns else None
        if s is None:
            return None
        if isinstance(s, pd.DataFrame):
            s = s.iloc[:, 0]
        s = pd.to_numeric(s, errors="coerce").dropna()
        s = s[s > 0]
        return s if len(s) >= 40 else None
    except Exception:
        return None


def _project_long_only_min_var(cov: np.ndarray, max_weight: float = 0.14) -> np.ndarray:
    """Compute long-only capped minimum-variance weights using projected gradient descent on Ledoit-Wolf Σ."""
    n = cov.shape[0]
    if n == 0:
        return np.array([])
    # Start from qtmath unconstrained analytical min-variance weights projected to simplex
    try:
        w = np.asarray(qm.linear_algebra.min_variance_weights(cov), dtype=float)
    except Exception:
        w = np.ones(n) / n

    def _project_capped_simplex(v: np.ndarray, cap: float) -> np.ndarray:
        # Bisection on Lagrange multiplier tau so sum(clip(v - tau, 0, cap)) == 1
        lo = float(np.min(v) - cap - 1.0)
        hi = float(np.max(v) + 1.0)
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            s = float(np.clip(v - mid, 0.0, cap).sum())
            if s > 1.0:
                lo = mid
            else:
                hi = mid
        out = np.clip(v - 0.5 * (lo + hi), 0.0, cap)
        tot = out.sum()
        return out / tot if tot > 0 else np.ones_like(v) / len(v)

    w = _project_capped_simplex(w, max_weight)
    # Spectral norm for safe step size
    eig_max = float(np.max(np.linalg.eigvalsh(cov)))
    lr = 0.5 / max(eig_max, 1e-8)
    for _ in range(300):
        grad = 2.0 * (cov @ w)
        w_new = _project_capped_simplex(w - lr * grad, max_weight)
        if np.linalg.norm(w_new - w, ord=1) < 1e-7:
            w = w_new
            break
        w = w_new
    return w


# =============================================================================
# 1. PER-STOCK QUANT MATH (Levels 1, 4, 5, 6, 8, 9) — runs in ~5ms per stock
# =============================================================================

def compute_stock_quant_math(
    symbol: str,
    df: pd.DataFrame,
    tech: dict[str, Any],
    fund: dict[str, Any],
    cfa: Optional[dict[str, Any]] = None,
    ai_prob: Optional[float] = None,
) -> Optional[dict[str, Any]]:
    """Compute per-stock institutional quant metrics using qtmath."""
    try:
        if df is None or len(df) < 40 or "Close" not in df.columns:
            return None
        close = pd.to_numeric(df["Close"], errors="coerce").dropna()
        close = close[close > 0]
        if len(close) < 40:
            return None

        log_prices = np.log(close.to_numpy(dtype=float))
        log_ret = np.diff(log_prices)
        if len(log_ret) < 30:
            return None

        price = float(close.iloc[-1])
        daily_sigma = float(np.std(log_ret, ddof=1))
        annual_vol = daily_sigma * math.sqrt(252.0)
        realized_20d_vol = float(np.std(log_ret[-20:], ddof=1)) * math.sqrt(252.0) if len(log_ret) >= 21 else annual_vol
        annual_mean = float(np.mean(log_ret)) * 252.0

        # --- Level 1: Bayesian Posterior Swing Win Probability ---
        base_prior = float(ai_prob) if (ai_prob is not None and 0.10 <= ai_prob <= 0.85) else 0.42
        posterior = base_prior
        evidence: list[dict[str, Any]] = []

        if tech.get("weekly_trend") == "Bullish":
            posterior = float(qm.probability.bayes_posterior(posterior, 0.68, 0.44))
            evidence.append({"signal": "Weekly Uptrend Aligned", "impact": "+Positive"})
        elif tech.get("weekly_trend") == "Bearish":
            posterior = float(qm.probability.bayes_posterior(posterior, 0.34, 0.56))
            evidence.append({"signal": "Weekly Downtrend Headwind", "impact": "-Negative"})

        cfa_grade = (cfa or {}).get("cfa_grade")
        if cfa_grade in ("A+", "A"):
            posterior = float(qm.probability.bayes_posterior(posterior, 0.64, 0.46))
            evidence.append({"signal": f"CFA Grade {cfa_grade} Quality", "impact": "+Positive"})
        elif cfa_grade == "C":
            posterior = float(qm.probability.bayes_posterior(posterior, 0.36, 0.54))
            evidence.append({"signal": "CFA Grade C Forensic Caution", "impact": "-Negative"})

        rs_3m = _safe_float(tech.get("rs_3m"), 0.0)
        if rs_3m >= 4.0:
            posterior = float(qm.probability.bayes_posterior(posterior, 0.62, 0.45))
            evidence.append({"signal": f"Outperforming NIFTY (+{rs_3m:.1f}% 3M RS)", "impact": "+Positive"})
        elif rs_3m <= -8.0:
            posterior = float(qm.probability.bayes_posterior(posterior, 0.38, 0.55))
            evidence.append({"signal": f"Lagging NIFTY ({rs_3m:.1f}% 3M RS)", "impact": "-Negative"})

        posterior = float(np.clip(posterior, 0.15, 0.82))

        # --- Level 8: Kelly Criterion Position Sizing & Level 6: Gambler's Ruin ---
        rr = max(0.5, _safe_float(tech.get("risk_reward"), 1.5))
        raw_kelly = _safe_float(qm.risk.kelly_bet_fraction(posterior, rr), 0.0)
        full_kelly = float(np.clip(raw_kelly, 0.0, 0.50))
        half_kelly = full_kelly * 0.5
        quarter_kelly = full_kelly * 0.25
        # Institutional cap: never suggest >15% of capital in a single swing stock
        practical_alloc_pct = round(min(half_kelly * 100.0, 15.0), 1)
        suggested_rs_per_1l = round(100000.0 * (practical_alloc_pct / 100.0), 0)
        suggested_qty_per_1l = int(suggested_rs_per_1l // price) if price > 0 else 0

        # Probability of reaching +3R before -3R drawdown given Bayesian win prob p
        # (with discrete 1R step approximation)
        p_step = float(np.clip(posterior, 0.05, 0.95))
        if abs(p_step - 0.5) < 1e-4:
            p_reach_target = 0.50
        else:
            p_reach_target = _safe_float(qm.stochastic.gamblers_ruin_unfair(3, 6, p_step), 0.5)
        ruin_prob = max(0.0, min(1.0, 1.0 - p_reach_target))

        if full_kelly <= 0.01:
            kelly_verdict = "No Positive Edge — Skip or Wait"
        elif practical_alloc_pct >= 10.0:
            kelly_verdict = "Strong Edge — Half-Kelly Capped at Institutional Limit"
        elif practical_alloc_pct >= 5.0:
            kelly_verdict = "Moderate Positive Edge — Standard Swing Size"
        else:
            kelly_verdict = "Thin Edge — Small Starter Position Only"

        # --- Level 5: Time-Series Autocorrelation, ADF Stationarity, Half-Life & GARCH(1,1) ---
        ac_lag1 = _safe_float(qm.time_series.autocorrelation(log_ret, lag=1), 0.0)
        ac_lag5 = _safe_float(qm.time_series.autocorrelation(log_ret, lag=5), 0.0)
        if ac_lag1 >= 0.045:
            ts_regime = "Trending / Momentum"
            ts_hint = "Breakouts and trend-following entries work better than fading moves."
        elif ac_lag1 <= -0.045:
            ts_regime = "Mean-Reverting"
            ts_hint = "Pullbacks to EMA/support snap back; avoid chasing vertical spikes."
        else:
            ts_regime = "Random Walk / Balanced"
            ts_hint = "No strong serial bias; rely on fundamentals, RS & key chart levels."

        adf = qm.time_series.adf_test(log_prices, lags=1)
        adf_stat = _safe_float(adf.get("stat"), 0.0)
        adf_stationary = bool(adf.get("stationary_5pct", False))

        try:
            hl_raw = float(qm.time_series.half_life_from_series(log_prices))
            half_life_days = round(hl_raw, 1) if (math.isfinite(hl_raw) and 0.5 <= hl_raw <= 300.0) else None
        except Exception:
            half_life_days = None

        # Standard equity GARCH(1,1): omega=1e-6, alpha=0.07, beta=0.90 (persistence=0.97)
        garch_vars = qm.time_series.garch_variance_path(log_ret, omega=1e-6, alpha=0.07, beta=0.90)
        garch_next_var = float(garch_vars[-1]) if len(garch_vars) > 0 else (daily_sigma ** 2)
        garch_annual_vol = math.sqrt(max(garch_next_var, 1e-10) * 252.0)
        vol_ratio = garch_annual_vol / max(annual_vol, 1e-4)
        if vol_ratio >= 1.12:
            vol_regime = "Expanding Risk"
        elif vol_ratio <= 0.88:
            vol_regime = "Vol Compressing (Squeeze)"
        else:
            vol_regime = "Normal Vol"

        # --- Level 4 & 6: Volatility Drag (Arithmetic vs Geometric Compounding) ---
        drag_ann = _safe_float(qm.stochastic.volatility_drag(annual_vol), 0.0)
        geo_growth = _safe_float(qm.optimization.volatility_drag_growth(annual_mean, annual_vol), 0.0)

        # --- Level 9: Microstructure Square-Root Market Impact (NSE Liquidity Slippage) ---
        avg_turnover_cr = _safe_float(tech.get("avg_turnover_cr"), 0.0)
        if avg_turnover_cr <= 0 and "Volume" in df.columns:
            vol_20 = pd.to_numeric(df["Volume"], errors="coerce").dropna().tail(20).mean()
            avg_turnover_cr = (float(vol_20) * price) / 1e7 if vol_20 > 0 else 5.0
        avg_turnover_rs = max(avg_turnover_cr * 1e7, 1e6)  # Floor at ₹10L to avoid div-by-zero

        impact_1l_frac = _safe_float(qm.microstructure.sqrt_impact(daily_sigma, 100_000.0, avg_turnover_rs, y=0.8), 0.0)
        impact_5l_frac = _safe_float(qm.microstructure.sqrt_impact(daily_sigma, 500_000.0, avg_turnover_rs, y=0.8), 0.0)
        impact_25l_frac = _safe_float(qm.microstructure.sqrt_impact(daily_sigma, 2_500_000.0, avg_turnover_rs, y=0.8), 0.0)

        impact_1l_bps = round(impact_1l_frac * 10000.0, 1)
        impact_5l_bps = round(impact_5l_frac * 10000.0, 1)
        impact_25l_bps = round(impact_25l_frac * 10000.0, 1)

        if impact_5l_bps <= 15.0:
            liq_verdict = "Deep Institutional Liquidity"
        elif impact_5l_bps <= 45.0:
            liq_verdict = "Retail Friendly — Limit Orders Preferred"
        else:
            liq_verdict = "Thin Book — Split Tranches & Use Limit Only"

        return {
            "symbol": symbol,
            "bayes": {
                "prior_win_pct": round(base_prior * 100.0, 1),
                "posterior_win_pct": round(posterior * 100.0, 1),
                "evidence": evidence,
            },
            "kelly": {
                "payoff_rr": round(rr, 2),
                "full_kelly_pct": round(full_kelly * 100.0, 1),
                "half_kelly_pct": round(half_kelly * 100.0, 1),
                "quarter_kelly_pct": round(quarter_kelly * 100.0, 1),
                "practical_alloc_pct": practical_alloc_pct,
                "suggested_rs_per_1l": int(suggested_rs_per_1l),
                "suggested_qty_per_1l": suggested_qty_per_1l,
                "ruin_3r_prob_pct": round(ruin_prob * 100.0, 1),
                "verdict": kelly_verdict,
            },
            "time_series": {
                "autocorr_lag1": round(ac_lag1, 3),
                "autocorr_lag5": round(ac_lag5, 3),
                "regime": ts_regime,
                "hint": ts_hint,
                "adf_stat": round(adf_stat, 2),
                "adf_stationary": adf_stationary,
                "half_life_days": half_life_days,
            },
            "volatility": {
                "annual_vol_pct": round(annual_vol * 100.0, 1),
                "realized_20d_vol_pct": round(realized_20d_vol * 100.0, 1),
                "garch_forecast_vol_pct": round(garch_annual_vol * 100.0, 1),
                "vol_regime": vol_regime,
                "vol_drag_pct_yr": round(drag_ann * 100.0, 2),
                "arithmetic_cagr_pct": round(annual_mean * 100.0, 1),
                "geometric_cagr_pct": round(geo_growth * 100.0, 1),
            },
            "microstructure": {
                "avg_daily_turnover_cr": round(avg_turnover_cr, 1),
                "impact_1l_bps": impact_1l_bps,
                "impact_1l_rs": round(100_000.0 * impact_1l_frac, 0),
                "impact_5l_bps": impact_5l_bps,
                "impact_5l_rs": round(500_000.0 * impact_5l_frac, 0),
                "impact_25l_bps": impact_25l_bps,
                "impact_25l_rs": round(2_500_000.0 * impact_25l_frac, 0),
                "liquidity_verdict": liq_verdict,
            },
        }
    except Exception as exc:
        logger.warning("compute_stock_quant_math failed for %s: %s", symbol, exc)
        return None


# =============================================================================
# 2. INTERACTIVE BLACK-SCHOLES NIFTY PROTECTIVE PUT HEDGER (Level 7)
# =============================================================================

def price_option_hedge(
    spot: float,
    vix_pct: float,
    strike_offset_pct: float = -4.0,
    days_to_expiry: int = 30,
    portfolio_equity_value: float = 15_000_000.0,
    portfolio_beta: float = 0.95,
    hedge_coverage_pct: float = 100.0,
    rf_pct: float = 7.0,
) -> dict[str, Any]:
    """Price an NSE NIFTY 50 protective put & call with exact Black-Scholes Greeks via qtmath."""
    S = max(1000.0, float(spot))
    sigma = max(0.05, min(1.0, float(vix_pct) / 100.0))
    r = max(0.01, min(0.15, float(rf_pct) / 100.0))
    days = max(1, min(180, int(days_to_expiry)))
    T = days / 365.0

    raw_strike = S * (1.0 + float(strike_offset_pct) / 100.0)
    # Round strike to nearest 50 NIFTY points (NSE standard strike interval)
    K = float(round(raw_strike / 50.0) * 50)

    put_px = _safe_float(qm.derivatives.black_scholes_put(S, K, r, sigma, T), 0.0)
    call_px = _safe_float(qm.derivatives.black_scholes_call(S, K, r, sigma, T), 0.0)
    put_delta = _safe_float(qm.derivatives.delta(S, K, r, sigma, T, kind="put"), 0.0)
    gamma_val = _safe_float(qm.derivatives.gamma(S, K, r, sigma, T), 0.0)
    vega_per_1pct = _safe_float(qm.derivatives.vega(S, K, r, sigma, T), 0.0) / 100.0
    theta_per_day = _safe_float(qm.derivatives.theta(S, K, r, sigma, T, kind="put"), 0.0) / 365.0
    daily_be_pts = _safe_float(qm.derivatives.breakeven_move(sigma, S, 1.0 / 252.0), 0.0)

    cov_frac = max(0.1, min(1.0, float(hedge_coverage_pct) / 100.0))
    beta_adjusted_notional = float(portfolio_equity_value) * float(portfolio_beta) * cov_frac
    notional_per_lot = S * NIFTY_LOT_SIZE
    lots_notional = max(1, int(round(beta_adjusted_notional / max(notional_per_lot, 1.0))))

    cost_per_lot = put_px * NIFTY_LOT_SIZE
    total_hedge_cost = cost_per_lot * lots_notional
    cost_pct_of_equity = (total_hedge_cost / max(portfolio_equity_value, 1.0)) * 100.0
    annualized_drag_pct = cost_pct_of_equity * (365.0 / days)
    daily_theta_total_rs = theta_per_day * NIFTY_LOT_SIZE * lots_notional

    # Stress-test payoff at expiry under -5%, -10%, -15% NIFTY crash
    scenarios: list[dict[str, Any]] = []
    for drop_pct in (-5.0, -10.0, -15.0):
        s_crash = S * (1.0 + drop_pct / 100.0)
        unhedged_loss = float(portfolio_equity_value) * (drop_pct / 100.0) * float(portfolio_beta)
        put_intrinsic = max(0.0, K - s_crash)
        option_net_pnl = (put_intrinsic - put_px) * NIFTY_LOT_SIZE * lots_notional
        net_portfolio_pnl = unhedged_loss + option_net_pnl
        scenarios.append(
            {
                "nifty_drop_pct": drop_pct,
                "nifty_level": round(s_crash, 0),
                "unhedged_loss_rs": round(unhedged_loss, 0),
                "put_payoff_net_rs": round(option_net_pnl, 0),
                "hedged_net_rs": round(net_portfolio_pnl, 0),
                "loss_saved_rs": round(max(0.0, option_net_pnl), 0),
            }
        )

    return {
        "spot": round(S, 1),
        "strike": int(K),
        "strike_offset_pct": round(((K - S) / S) * 100.0, 2),
        "days_to_expiry": days,
        "vix_pct": round(sigma * 100.0, 2),
        "rf_pct": round(r * 100.0, 2),
        "lot_size": NIFTY_LOT_SIZE,
        "put_premium": round(put_px, 2),
        "call_premium": round(call_px, 2),
        "cost_per_lot_rs": round(cost_per_lot, 0),
        "lots_required": lots_notional,
        "hedge_coverage_pct": round(cov_frac * 100.0, 0),
        "total_hedge_cost_rs": round(total_hedge_cost, 0),
        "cost_pct_of_equity": round(cost_pct_of_equity, 2),
        "annualized_cost_pct": round(annualized_drag_pct, 1),
        "greeks": {
            "delta": round(put_delta, 3),
            "gamma": round(gamma_val, 6),
            "vega_per_1pct_iv": round(vega_per_1pct, 2),
            "theta_per_day_unit": round(theta_per_day, 2),
            "theta_per_day_total_rs": round(daily_theta_total_rs, 0),
            "daily_breakeven_pts": round(daily_be_pts, 1),
            "daily_breakeven_pct": round((daily_be_pts / S) * 100.0, 2),
        },
        "crash_scenarios": scenarios,
    }


# =============================================================================
# 3. PORTFOLIO-LEVEL QUANT MATH LAB (Levels 2, 3, 4, 5, 7, 10)
# =============================================================================

def compute_portfolio_quant_lab(force_refresh: bool = False) -> dict[str, Any]:
    """Compute the full 10-Level Quant Math Lab analytics on the user's live portfolio & NIFTY 50."""
    if not force_refresh:
        cached = get_portfolio_state(QUANT_CACHE_KEY)
        if isinstance(cached, dict) and (time.time() - cached.get("_cached_ts", 0)) < QUANT_CACHE_TTL_SEC:
            return cached

    t0 = time.time()
    snap = get_portfolio_snapshot()
    holdings = (snap.get("job") or {}).get("items", []) or snap.get("holdings", [])
    equity_holdings = [
        h for h in holdings
        if h.get("asset_type", "Equity") == "Equity" and _safe_float(h.get("cur_val"), 0.0) > 1000.0
    ]
    equity_holdings.sort(key=lambda x: _safe_float(x.get("cur_val"), 0.0), reverse=True)
    total_equity_val = sum(_safe_float(h.get("cur_val"), 0.0) for h in equity_holdings) or 15_000_000.0

    # Top 25 equity holdings for covariance / PCA / Min-Var + any symbols needed for portfolio pairs
    top_holdings = equity_holdings[:25]
    top_syms = [h["symbol"] for h in top_holdings]
    held_sym_set = {h["symbol"] for h in equity_holdings}

    # Include extra pair symbols if held in portfolio (even outside top 25)
    pair_syms: set[str] = set()
    active_pairs: list[tuple[str, str, str]] = []
    for a, b, sector in PORTFOLIO_PAIR_CANDIDATES:
        if a in held_sym_set and b in held_sym_set:
            active_pairs.append((a, b, sector))
            pair_syms.add(a)
            pair_syms.add(b)

    download_syms = sorted(set(top_syms) | pair_syms)
    yf_tickers = [f"{s}.NS" for s in download_syms]

    # 1. Download NIFTY 50 (2Y for HMM), India VIX (3M), and portfolio stocks (1Y)
    nifty_df = yf.download("^NSEI", period="2y", auto_adjust=True, progress=False)
    nifty_close = _extract_close_series(nifty_df, "^NSEI", single=True)
    if nifty_close is None or len(nifty_close) < 100:
        raise RuntimeError("Could not download NIFTY 50 history for Quant Math Lab.")

    vix_df = yf.download("^INDIAVIX", period="3mo", auto_adjust=True, progress=False)
    vix_close = _extract_close_series(vix_df, "^INDIAVIX", single=True)
    live_vix = float(vix_close.iloc[-1]) if (vix_close is not None and len(vix_close) > 0) else 14.5
    live_nifty = float(nifty_close.iloc[-1])

    stock_batch = yf.download(
        tickers=yf_tickers,
        period="1y",
        group_by="ticker",
        auto_adjust=True,
        threads=True,
        progress=False,
    )

    series_map: dict[str, pd.Series] = {}
    for sym in download_syms:
        s = _extract_close_series(stock_batch, f"{sym}.NS", single=(len(yf_tickers) == 1))
        if s is not None and len(s) >= 120:
            series_map[sym] = s

    # =========================================================================
    # A. LEVEL 10: 2-STATE GAUSSIAN HMM MARKET REGIME DETECTOR (NIFTY 50)
    # =========================================================================
    nifty_log_ret = np.log(nifty_close / nifty_close.shift(1)).dropna()
    n_ret_arr = nifty_log_ret.to_numpy(dtype=float)
    n_dates = [d.strftime("%Y-%m-%d") for d in nifty_log_ret.index]

    # Fit strictly on first 75% to avoid look-ahead, filter causally on entire sample
    split_idx = max(120, int(len(n_ret_arr) * 0.75))
    P_hmm, mu_hmm, sd_hmm, ll_hmm = qm.research.fit_gaussian_hmm(
        n_ret_arr[:split_idx], n_states=2, n_iter=80, seed=42
    )
    filtered_probs = qm.research.hmm_filter(n_ret_arr, P_hmm, mu_hmm, sd_hmm)
    stat_dist = qm.research.stationary_distribution(P_hmm)

    # Identify which state is Stress (higher volatility) vs Calm Bull (lower volatility)
    # Note: qtmath sorts states by mean (lowest first), so usually state 0 is Stress/Bear, state 1 is Bull.
    if sd_hmm[0] >= sd_hmm[1]:
        stress_idx, bull_idx = 0, 1
    else:
        stress_idx, bull_idx = 1, 0

    curr_bull_prob = float(filtered_probs[-1, bull_idx])
    curr_stress_prob = float(filtered_probs[-1, stress_idx])
    current_regime = "Low-Vol Calm Regime" if curr_bull_prob >= 0.55 else (
        "High-Vol Stress Regime" if curr_stress_prob >= 0.55 else "Transition / Uncertain"
    )
    regime_action = (
        "Low volatility favors normal swing sizing, clean stop-losses, and cheap protective puts."
        if current_regime == "Low-Vol Calm Regime"
        else (
            "Cut swing position sizes by 30-50%, widen stops for noise, and monitor tail-risk hedges."
            if current_regime == "High-Vol Stress Regime"
            else "Mixed regime transition — stick to Half-Kelly and high CFA-grade leaders."
        )
    )

    hmm_states = [
        {
            "name": "Low-Vol Calm State",
            "ann_return_pct": round(float(mu_hmm[bull_idx]) * 252.0 * 100.0, 1),
            "ann_vol_pct": round(float(sd_hmm[bull_idx]) * math.sqrt(252.0) * 100.0, 1),
            "persistence_pct": round(float(P_hmm[bull_idx, bull_idx]) * 100.0, 1),
            "avg_duration_days": round(1.0 / max(1.0 - float(P_hmm[bull_idx, bull_idx]), 0.01), 1),
            "stationary_pct": round(float(stat_dist[bull_idx]) * 100.0, 1),
            "current_prob_pct": round(curr_bull_prob * 100.0, 1),
        },
        {
            "name": "High-Vol Stress State",
            "ann_return_pct": round(float(mu_hmm[stress_idx]) * 252.0 * 100.0, 1),
            "ann_vol_pct": round(float(sd_hmm[stress_idx]) * math.sqrt(252.0) * 100.0, 1),
            "persistence_pct": round(float(P_hmm[stress_idx, stress_idx]) * 100.0, 1),
            "avg_duration_days": round(1.0 / max(1.0 - float(P_hmm[stress_idx, stress_idx]), 0.01), 1),
            "stationary_pct": round(float(stat_dist[stress_idx]) * 100.0, 1),
            "current_prob_pct": round(curr_stress_prob * 100.0, 1),
        },
    ]

    # Last 60 trading days regime probability timeline
    timeline_len = min(60, len(n_dates))
    hmm_timeline = [
        {
            "date": n_dates[-timeline_len + i],
            "nifty": round(float(nifty_close.iloc[-timeline_len + i]), 1),
            "bull_prob_pct": round(float(filtered_probs[-timeline_len + i, bull_idx]) * 100.0, 1),
            "stress_prob_pct": round(float(filtered_probs[-timeline_len + i, stress_idx]) * 100.0, 1),
        }
        for i in range(timeline_len)
    ]

    # =========================================================================
    # B. LEVEL 3 & 4: LEDOIT-WOLF COVARIANCE, PCA FACTORS & MIN-VAR OPTIMIZER
    # =========================================================================
    valid_top = [h for h in top_holdings if h["symbol"] in series_map]
    price_df = pd.DataFrame({h["symbol"]: series_map[h["symbol"]] for h in valid_top}).ffill().dropna()
    ret_df = np.log(price_df / price_df.shift(1)).dropna()
    used_syms = list(ret_df.columns)
    n_obs = len(ret_df)

    # Current portfolio weights (normalized across top N equity holdings)
    val_map = {h["symbol"]: _safe_float(h.get("cur_val"), 0.0) for h in valid_top}
    total_top_val = sum(val_map[s] for s in used_syms) or 1.0
    curr_w = np.array([val_map[s] / total_top_val for s in used_syms], dtype=float)

    R_mat = ret_df.to_numpy(dtype=float)
    cov_raw = np.cov(R_mat, rowvar=False, ddof=1)
    cov_lw, shrinkage_delta = qm.linear_algebra.ledoit_wolf_covariance(R_mat)

    cond_raw = _safe_float(qm.linear_algebra.condition_number(cov_raw), 0.0)
    cond_lw = _safe_float(qm.linear_algebra.condition_number(cov_lw), 0.0)
    pca_ratios = np.asarray(qm.linear_algebra.pca_explained_variance(cov_lw), dtype=float)

    # Effective number of independent risk factors (inverse Herfindahl of PCA shares)
    eff_factors = float(1.0 / max(float(np.sum(pca_ratios ** 2)), 1e-6))

    pca_top = []
    cum = 0.0
    factor_labels = [
        "PC1 (Broad Indian Market / NIFTY Beta)",
        "PC2 (Domestic Capex / PSU vs Private Style)",
        "PC3 (Mid/Small-Cap Liquidity & Momentum)",
        "PC4 (Rate-Sensitive Banks vs Metals/Energy)",
        "PC5 (Defence / Industrial Orderbook Theme)",
        "PC6 (Idiosyncratic Sector Rotation)",
    ]
    for idx in range(min(6, len(pca_ratios))):
        share_pct = float(pca_ratios[idx]) * 100.0
        cum += share_pct
        pca_top.append(
            {
                "component": f"PC{idx + 1}",
                "label": factor_labels[idx] if idx < len(factor_labels) else f"PC{idx + 1}",
                "variance_pct": round(share_pct, 1),
                "cumulative_pct": round(cum, 1),
            }
        )

    # Long-only capped minimum-variance portfolio vs current portfolio
    opt_w = _project_long_only_min_var(cov_lw, max_weight=0.12)
    curr_ann_vol = math.sqrt(max(float(curr_w @ cov_lw @ curr_w), 1e-10) * 252.0)
    opt_ann_vol = math.sqrt(max(float(opt_w @ cov_lw @ opt_w), 1e-10) * 252.0)
    vol_reduction_pct = ((curr_ann_vol - opt_ann_vol) / max(curr_ann_vol, 1e-6)) * 100.0

    # Individual stock annualized vols for table context
    stock_ann_vols = np.sqrt(np.maximum(np.diag(cov_lw), 1e-10) * 252.0) * 100.0
    rebalance_rows = []
    for i, sym in enumerate(used_syms):
        cw_pct = float(curr_w[i]) * 100.0
        ow_pct = float(opt_w[i]) * 100.0
        diff_pct = ow_pct - cw_pct
        if diff_pct <= -2.0:
            action = "Trim Overweight"
        elif diff_pct >= 2.0:
            action = "Add Stabilizer"
        else:
            action = "Balanced"
        rebalance_rows.append(
            {
                "symbol": sym,
                "current_value_rs": round(val_map[sym], 0),
                "current_weight_pct": round(cw_pct, 1),
                "min_var_weight_pct": round(ow_pct, 1),
                "delta_pct": round(diff_pct, 1),
                "ann_vol_pct": round(float(stock_ann_vols[i]), 1),
                "action": action,
            }
        )
    rebalance_rows.sort(key=lambda x: abs(x["delta_pct"]), reverse=True)

    # =========================================================================
    # C. LEVEL 2 & 10: SHARPE SIGNIFICANCE, PSR & DEFLATED SHARPE AUDIT
    # =========================================================================
    port_daily_ret = R_mat @ curr_w
    port_dates = ret_df.index
    nifty_aligned = nifty_log_ret.reindex(port_dates).dropna()
    common_idx = ret_df.index.intersection(nifty_aligned.index)
    p_ret_common = pd.Series(port_daily_ret, index=ret_df.index).loc[common_idx].to_numpy(dtype=float)
    n_ret_common = nifty_aligned.loc[common_idx].to_numpy(dtype=float)

    # Live portfolio beta vs NIFTY 50
    if len(p_ret_common) >= 30 and np.var(n_ret_common) > 1e-10:
        port_beta = float(np.cov(p_ret_common, n_ret_common)[0, 1] / np.var(n_ret_common))
    else:
        port_beta = 0.95
    port_beta = float(np.clip(port_beta, 0.4, 1.8))

    rf_daily = INDIA_RF / 252.0

    def _audit_return_series(r_arr: np.ndarray, label: str, n_trials: int = 1, sr_std_daily: float = 0.03) -> dict[str, Any]:
        n = len(r_arr)
        years = max(n / 252.0, 0.25)
        excess = r_arr - rf_daily
        mu_d = float(np.mean(excess))
        sd_d = max(float(np.std(excess, ddof=1)), 1e-6)
        sr_daily = mu_d / sd_d
        sr_ann = sr_daily * math.sqrt(252.0)
        ann_ret = float(np.mean(r_arr)) * 252.0
        ann_vol = float(np.std(r_arr, ddof=1)) * math.sqrt(252.0)
        vol_drag = _safe_float(qm.stochastic.volatility_drag(ann_vol), 0.0)
        skew = _safe_float(stats.skew(r_arr), 0.0)
        kurt = _safe_float(stats.kurtosis(r_arr, fisher=False), 3.0)

        t_stat = _safe_float(qm.statistics.sharpe_t_stat(sr_ann, years), 0.0)
        p_val = _safe_float(qm.statistics.sharpe_p_value(sr_ann, years, two_sided=True), 1.0)
        psr = _safe_float(qm.research.probabilistic_sharpe_ratio(sr_daily, 0.0, n, skew=skew, kurtosis=kurt), 0.5)
        dsr = _safe_float(
            qm.research.deflated_sharpe_ratio(sr_daily, n_trials, sr_std_daily, n, skew=skew, kurtosis=kurt), 0.5
        )
        sr0_ann = _safe_float(qm.research.expected_max_sharpe(n_trials, sr_std_daily), 0.0) * math.sqrt(252.0)
        false_win_prob = _safe_float(qm.statistics.prob_at_least_one_false_win(n_trials, alpha=0.05), 0.05)

        if dsr >= 0.85 and p_val <= 0.10:
            verdict = "Statistically Robust Skill"
        elif psr >= 0.75:
            verdict = "Promising Edge (Needs Longer Track Record)"
        else:
            verdict = "Indistinguishable from Luck Yet"

        return {
            "label": label,
            "n_obs_days": n,
            "ann_return_pct": round(ann_ret * 100.0, 1),
            "ann_vol_pct": round(ann_vol * 100.0, 1),
            "vol_drag_pct": round(vol_drag * 100.0, 2),
            "sharpe_ann": round(sr_ann, 2),
            "t_stat": round(t_stat, 2),
            "p_value": round(p_val, 4),
            "skew": round(skew, 2),
            "kurtosis": round(kurt, 2),
            "psr_pct": round(psr * 100.0, 1),
            "n_trials_tested": n_trials,
            "expected_luck_sharpe": round(sr0_ann, 2),
            "dsr_pct": round(dsr * 100.0, 1),
            "false_discovery_risk_pct": round(false_win_prob * 100.0, 1),
            "verdict": verdict,
        }

    portfolio_audit = _audit_return_series(p_ret_common, "Your Top-25 Equity Portfolio (1Y)", n_trials=5, sr_std_daily=0.03)
    nifty_audit = _audit_return_series(n_ret_common, "NIFTY 50 Benchmark (1Y)", n_trials=1, sr_std_daily=0.03)

    # Also evaluate multiple-testing discipline for a 12-strategy ML/scanner grid search
    ml_trials = 12
    ml_false_win_pct = round(
        _safe_float(qm.statistics.prob_at_least_one_false_win(ml_trials, alpha=0.05), 0.46) * 100.0, 1
    )
    ml_sr0_ann = round(_safe_float(qm.research.expected_max_sharpe(ml_trials, 0.035), 0.05) * math.sqrt(252.0), 2)

    # =========================================================================
    # D. LEVEL 5: COINTEGRATED PORTFOLIO PAIRS & OU HALF-LIFE SCANNER
    # =========================================================================
    pairs_results: list[dict[str, Any]] = []
    for sym_a, sym_b, sector in active_pairs:
        if sym_a not in series_map or sym_b not in series_map:
            continue
        pair_df = pd.DataFrame({"a": series_map[sym_a], "b": series_map[sym_b]}).dropna()
        if len(pair_df) < 100:
            continue
        log_a = np.log(pair_df["a"].to_numpy(dtype=float))
        log_b = np.log(pair_df["b"].to_numpy(dtype=float))
        corr = float(np.corrcoef(np.diff(log_a), np.diff(log_b))[0, 1])

        beta_h, alpha_h = qm.time_series.hedge_ratio(log_a, log_b)
        spread = log_a - float(beta_h) * log_b - float(alpha_h)
        adf_res = qm.time_series.adf_test(spread, lags=1)
        adf_stat = _safe_float(adf_res.get("stat"), 0.0)
        is_coint = bool(adf_res.get("stationary_5pct", False))

        try:
            hl = float(qm.time_series.half_life_from_series(spread))
            hl_days = round(hl, 1) if (math.isfinite(hl) and 0.5 <= hl <= 250.0) else None
        except Exception:
            hl_days = None

        sp_std = float(np.std(spread, ddof=1))
        z_score = float((spread[-1] - float(np.mean(spread))) / sp_std) if sp_std > 1e-8 else 0.0

        if z_score >= 1.5:
            signal = f"{sym_a} Rich vs {sym_b} — Favor {sym_b} / Trim {sym_a}"
        elif z_score <= -1.5:
            signal = f"{sym_a} Cheap vs {sym_b} — Favor {sym_a} / Trim {sym_b}"
        else:
            signal = "Spread Fairly Valued (Neutral)"

        pairs_results.append(
            {
                "stock_a": sym_a,
                "stock_b": sym_b,
                "sector": sector,
                "correlation": round(corr, 2),
                "hedge_ratio": round(float(beta_h), 2),
                "adf_stat": round(adf_stat, 2),
                "adf_crit_5pct": -2.86,
                "cointegrated": is_coint,
                "half_life_days": hl_days,
                "current_zscore": round(z_score, 2),
                "signal": signal,
            }
        )

    pairs_results.sort(key=lambda x: (0 if x["cointegrated"] else 1, -abs(x["current_zscore"])))

    # =========================================================================
    # E. LEVEL 7: BLACK-SCHOLES NIFTY PROTECTIVE PUT HEDGE MATRIX
    # =========================================================================
    hedge_matrix = [
        price_option_hedge(
            spot=live_nifty,
            vix_pct=live_vix,
            strike_offset_pct=offset,
            days_to_expiry=30,
            portfolio_equity_value=total_equity_val,
            portfolio_beta=port_beta,
            hedge_coverage_pct=100.0,
            rf_pct=INDIA_RF * 100.0,
        )
        for offset in (0.0, -2.0, -4.0, -6.0)
    ]

    result = {
        "_cached_ts": time.time(),
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "compute_sec": round(time.time() - t0, 2),
        "library": "qtmath (10 Levels · 50 Formulas · MIT)",
        "market_inputs": {
            "nifty_spot": round(live_nifty, 1),
            "india_vix": round(live_vix, 2),
            "risk_free_pct": round(INDIA_RF * 100.0, 1),
            "equity_portfolio_value_rs": round(total_equity_val, 0),
            "portfolio_beta": round(port_beta, 2),
            "top_stocks_analyzed": len(used_syms),
            "total_equity_stocks": len(equity_holdings),
            "nifty_lot_size": NIFTY_LOT_SIZE,
        },
        "hmm_regime": {
            "current_regime": current_regime,
            "bull_prob_pct": round(curr_bull_prob * 100.0, 1),
            "stress_prob_pct": round(curr_stress_prob * 100.0, 1),
            "action_guidance": regime_action,
            "states": hmm_states,
            "timeline": hmm_timeline,
            "train_days": split_idx,
            "total_days": len(n_ret_arr),
        },
        "statistical_audit": {
            "portfolio": portfolio_audit,
            "nifty": nifty_audit,
            "ml_multiple_testing": {
                "trials_assumed": ml_trials,
                "false_win_prob_pct": ml_false_win_pct,
                "luck_sharpe_hurdle": ml_sr0_ann,
                "note": (
                    f"Testing {ml_trials} strategy variants at α=5% carries a {ml_false_win_pct:.1f}% chance of ≥1 false winner "
                    f"and requires Sharpe > {ml_sr0_ann:.2f} just to beat selection luck."
                ),
            },
        },
        "covariance_pca": {
            "n_assets": len(used_syms),
            "n_obs_days": n_obs,
            "shrinkage_intensity_pct": round(float(shrinkage_delta) * 100.0, 1),
            "raw_condition_number": round(cond_raw, 1),
            "shrunk_condition_number": round(cond_lw, 1),
            "effective_independent_bets": round(eff_factors, 1),
            "pc1_share_pct": pca_top[0]["variance_pct"] if pca_top else 0.0,
            "top3_cumulative_pct": pca_top[2]["cumulative_pct"] if len(pca_top) >= 3 else 0.0,
            "factors": pca_top,
        },
        "min_variance": {
            "current_ann_vol_pct": round(curr_ann_vol * 100.0, 1),
            "min_var_ann_vol_pct": round(opt_ann_vol * 100.0, 1),
            "vol_reduction_pct": round(vol_reduction_pct, 1),
            "rebalance_table": rebalance_rows,
        },
        "cointegrated_pairs": pairs_results,
        "hedging": {
            "default_quote": hedge_matrix[2],  # 4% OTM 30D put
            "matrix": hedge_matrix,
        },
    }

    save_portfolio_state(QUANT_CACHE_KEY, result)
    return result


# =============================================================================
# 4. FULL NIFTY 100 MARKET-WIDE QUANT LAB (All 100 Stocks · Levels 1–10)
# =============================================================================

def compute_nifty100_quant_lab(force_refresh: bool = False) -> dict[str, Any]:
    """Run all qtmath institutional quant engines across the entire NIFTY 100 universe."""
    if not force_refresh:
        cached = get_portfolio_state(NIFTY100_QUANT_CACHE_KEY)
        if isinstance(cached, dict) and (time.time() - cached.get("_cached_ts", 0)) < QUANT_CACHE_TTL_SEC:
            return cached

    t0 = time.time()
    universe = get_universe_stocks("nifty100")
    if not universe:
        raise RuntimeError("Could not load NIFTY 100 universe list.")

    # Owned symbols for tagging
    snap = get_portfolio_snapshot()
    held_items = (snap.get("job") or {}).get("items", []) or snap.get("holdings", [])
    owned_set = {str(h.get("symbol", "")).upper() for h in held_items if _safe_float(h.get("cur_val"), 0.0) > 0}

    # Optional ML win probabilities from latest AI predictor run
    ml_prob_map: dict[str, float] = {}
    try:
        latest_ml = get_latest_ml_prediction()
        if latest_ml and latest_ml.get("predictions"):
            for pred in latest_ml["predictions"]:
                sym = pred.get("symbol")
                wp = pred.get("ml_win_prob_pct") if pred.get("ml_win_prob_pct") is not None else pred.get("win_probability")
                if sym and wp is not None:
                    ml_prob_map[str(sym).upper()] = float(wp) / 100.0
    except Exception:
        pass

    # Download NIFTY 50 benchmark (1Y) for Relative Strength
    nifty_df = yf.download("^NSEI", period="1y", auto_adjust=True, progress=False)
    nifty_close = _extract_close_series(nifty_df, "^NSEI", single=True)
    bench_returns = {"ret_1m": 0.0, "ret_3m": 0.0}
    if nifty_close is not None and len(nifty_close) >= 65:
        bench_returns["ret_1m"] = float((nifty_close.iloc[-1] / nifty_close.iloc[-22] - 1.0) * 100.0)
        bench_returns["ret_3m"] = float((nifty_close.iloc[-1] / nifty_close.iloc[-64] - 1.0) * 100.0)

    # Batch download 1Y OHLCV for all 100 NIFTY 100 stocks in 2 fast chunks of 50
    df_map: dict[str, pd.DataFrame] = {}
    close_map: dict[str, pd.Series] = {}
    meta_map: dict[str, dict[str, str]] = {}

    chunk_size = 50
    for start in range(0, len(universe), chunk_size):
        chunk = universe[start : start + chunk_size]
        yf_syms = [s["yf_symbol"] for s in chunk]
        try:
            batch = yf.download(
                tickers=yf_syms if len(yf_syms) > 1 else yf_syms[0],
                period="1y",
                group_by="ticker",
                auto_adjust=True,
                threads=True,
                progress=False,
            )
        except Exception as exc:
            logger.warning("NIFTY 100 quant download chunk error: %s", exc)
            continue

        for s in chunk:
            sym = s["symbol"]
            sub_df = _extract_symbol_df(batch, s["yf_symbol"], single_ticker=(len(yf_syms) == 1))
            if sub_df is not None and len(sub_df) >= 120:
                c = pd.to_numeric(sub_df["Close"], errors="coerce").dropna()
                c = c[c > 0]
                if len(c) >= 120:
                    df_map[sym] = sub_df
                    close_map[sym] = c
                    meta_map[sym] = s

    rf_daily = INDIA_RF / 252.0
    stock_rows: list[dict[str, Any]] = []
    sector_buckets: dict[str, list[str]] = {}

    for sym, sub_df in df_map.items():
        meta = meta_map[sym]
        sector = meta.get("industry") or "Other"
        sector_buckets.setdefault(sector, []).append(sym)

        close = close_map[sym]
        log_p = np.log(close.to_numpy(dtype=float))
        log_ret = np.diff(log_p)
        n_ret = len(log_ret)
        if n_ret < 80:
            continue

        price = float(close.iloc[-1])
        change_1d = float((close.iloc[-1] / close.iloc[-2] - 1.0) * 100.0) if len(close) >= 2 else 0.0

        tech = analyze_technical(sub_df, benchmark_returns=bench_returns, min_swing_pct=5.0)
        if not tech:
            continue

        # Cached fundamental score (zero extra network calls)
        cached_fund = get_cached_fundamental(sym, ttl_seconds=86400 * 30) or {}
        fund_score = _safe_float(cached_fund.get("fundamental_score"), 0.0) or None

        # Level 1: Bayesian Posterior Win Prob
        ai_prior = ml_prob_map.get(sym.upper())
        prior = ai_prior if (ai_prior is not None and 0.12 <= ai_prior <= 0.85) else 0.42
        posterior = prior
        if tech.get("weekly_trend") == "Bullish":
            posterior = float(qm.probability.bayes_posterior(posterior, 0.68, 0.44))
        elif tech.get("weekly_trend") == "Bearish":
            posterior = float(qm.probability.bayes_posterior(posterior, 0.34, 0.56))

        rs_3m = _safe_float(tech.get("rs_3m"), 0.0)
        if rs_3m >= 4.0:
            posterior = float(qm.probability.bayes_posterior(posterior, 0.62, 0.45))
        elif rs_3m <= -8.0:
            posterior = float(qm.probability.bayes_posterior(posterior, 0.38, 0.55))

        if fund_score is not None and fund_score >= 70:
            posterior = float(qm.probability.bayes_posterior(posterior, 0.62, 0.47))
        posterior = float(np.clip(posterior, 0.15, 0.82))

        # Level 8 & 6: Kelly Criterion & Gambler's Ruin
        rr = max(0.5, _safe_float(tech.get("risk_reward"), 1.5))
        full_kelly = float(np.clip(_safe_float(qm.risk.kelly_bet_fraction(posterior, rr), 0.0), 0.0, 0.50))
        half_kelly = full_kelly * 0.5
        capped_alloc_pct = round(min(half_kelly * 100.0, 15.0), 1)
        p_step = float(np.clip(posterior, 0.05, 0.95))
        p_reach = 0.50 if abs(p_step - 0.5) < 1e-4 else _safe_float(qm.stochastic.gamblers_ruin_unfair(3, 6, p_step), 0.5)
        ruin_3r_pct = round(max(0.0, min(1.0, 1.0 - p_reach)) * 100.0, 1)

        # Level 2 & 10: Sharpe, t-Stat, PSR (Skew & Kurtosis Adjusted)
        daily_sigma = float(np.std(log_ret, ddof=1))
        ann_vol = daily_sigma * math.sqrt(252.0)
        ann_ret = float(np.mean(log_ret)) * 252.0
        excess = log_ret - rf_daily
        sd_ex = max(float(np.std(excess, ddof=1)), 1e-6)
        sr_daily = float(np.mean(excess)) / sd_ex
        sr_ann = sr_daily * math.sqrt(252.0)
        years = max(n_ret / 252.0, 0.3)
        t_stat = _safe_float(qm.statistics.sharpe_t_stat(sr_ann, years), 0.0)
        skew = _safe_float(stats.skew(log_ret), 0.0)
        kurt = _safe_float(stats.kurtosis(log_ret, fisher=False), 3.0)
        psr_pct = round(_safe_float(qm.research.probabilistic_sharpe_ratio(sr_daily, 0.0, n_ret, skew, kurt), 0.5) * 100.0, 1)

        # Level 5 & 6: Autocorrelation Regime, ADF, Half-Life, GARCH(1,1) Vol & Drag
        ac1 = _safe_float(qm.time_series.autocorrelation(log_ret, lag=1), 0.0)
        ac5 = _safe_float(qm.time_series.autocorrelation(log_ret, lag=5), 0.0)
        if ac1 >= 0.045:
            ts_regime = "Trending"
        elif ac1 <= -0.045:
            ts_regime = "Mean-Reverting"
        else:
            ts_regime = "Balanced"

        adf = qm.time_series.adf_test(log_p, lags=1)
        adf_stat = _safe_float(adf.get("stat"), 0.0)
        try:
            hl_raw = float(qm.time_series.half_life_from_series(log_p))
            hl_days = round(hl_raw, 1) if (math.isfinite(hl_raw) and 0.5 <= hl_raw <= 250.0) else None
        except Exception:
            hl_days = None

        garch_vars = qm.time_series.garch_variance_path(log_ret, omega=1e-6, alpha=0.07, beta=0.90)
        garch_ann_vol = math.sqrt(max(float(garch_vars[-1]), 1e-10) * 252.0)
        realized_20d = float(np.std(log_ret[-20:], ddof=1)) * math.sqrt(252.0)
        vol_ratio = garch_ann_vol / max(ann_vol, 1e-4)
        if vol_ratio <= 0.88:
            vol_regime = "Vol Squeeze"
        elif vol_ratio >= 1.12:
            vol_regime = "Vol Expanding"
        else:
            vol_regime = "Normal Vol"
        vol_drag_pct = round(_safe_float(qm.stochastic.volatility_drag(ann_vol), 0.0) * 100.0, 2)

        # Level 9: Microstructure Slippage
        avg_turnover_cr = _safe_float(tech.get("avg_turnover_cr"), 0.0)
        if avg_turnover_cr <= 0 and "Volume" in sub_df.columns:
            v20 = pd.to_numeric(sub_df["Volume"], errors="coerce").dropna().tail(20).mean()
            avg_turnover_cr = (float(v20) * price) / 1e7 if v20 > 0 else 25.0
        avg_turnover_rs = max(avg_turnover_cr * 1e7, 1e7)
        slip_5l_bps = round(_safe_float(qm.microstructure.sqrt_impact(daily_sigma, 500_000.0, avg_turnover_rs, y=0.8), 0.0) * 10000.0, 1)
        slip_25l_bps = round(_safe_float(qm.microstructure.sqrt_impact(daily_sigma, 2_500_000.0, avg_turnover_rs, y=0.8), 0.0) * 10000.0, 1)

        # Quant Composite Score (0–100)
        kelly_pts = min(30.0, (capped_alloc_pct / 15.0) * 30.0)
        psr_pts = min(25.0, max(0.0, (psr_pct - 30.0) / 70.0) * 25.0)
        rr_pts = min(14.0, (min(rr, 3.5) / 3.5) * 14.0) + (6.0 if tech.get("weekly_trend") == "Bullish" else 0.0)
        vol_pts = (10.0 if vol_regime == "Vol Squeeze" else (7.0 if vol_regime == "Normal Vol" else 3.0)) + max(0.0, 5.0 - vol_drag_pct)
        liq_pts = 10.0 if slip_5l_bps <= 3.0 else (7.0 if slip_5l_bps <= 10.0 else 4.0)
        quant_score = round(min(99.0, max(10.0, kelly_pts + psr_pts + rr_pts + vol_pts + liq_pts)), 1)

        stock_rows.append(
            {
                "symbol": sym,
                "name": meta.get("name", sym),
                "sector": sector,
                "owned": sym.upper() in owned_set,
                "price": round(price, 2),
                "change_1d_pct": round(change_1d, 2),
                "weekly_trend": tech.get("weekly_trend", "Neutral"),
                "setup_type": tech.get("setup_type", "Range"),
                "expected_swing_pct": round(_safe_float(tech.get("expected_swing_pct"), 0.0), 1),
                "risk_reward": round(rr, 2),
                "quant_score": quant_score,
                "bayes_win_pct": round(posterior * 100.0, 1),
                "has_ai_prior": ai_prior is not None,
                "full_kelly_pct": round(full_kelly * 100.0, 1),
                "half_kelly_pct": round(half_kelly * 100.0, 1),
                "capped_alloc_pct": capped_alloc_pct,
                "ruin_3r_pct": ruin_3r_pct,
                "ann_return_pct": round(ann_ret * 100.0, 1),
                "sharpe_ann": round(sr_ann, 2),
                "t_stat": round(t_stat, 2),
                "psr_pct": psr_pct,
                "autocorr_lag1": round(ac1, 3),
                "autocorr_lag5": round(ac5, 3),
                "ts_regime": ts_regime,
                "adf_stat": round(adf_stat, 2),
                "half_life_days": hl_days,
                "garch_vol_pct": round(garch_ann_vol * 100.0, 1),
                "realized_20d_vol_pct": round(realized_20d * 100.0, 1),
                "vol_regime": vol_regime,
                "vol_drag_pct": vol_drag_pct,
                "avg_turnover_cr": round(avg_turnover_cr, 1),
                "slip_5l_bps": slip_5l_bps,
                "slip_25l_bps": slip_25l_bps,
            }
        )

    stock_rows.sort(key=lambda x: x["quant_score"], reverse=True)

    # =========================================================================
    # FULL NIFTY 100 LEDOIT-WOLF COVARIANCE, PCA & MIN-VARIANCE STABILIZERS
    # =========================================================================
    # Use stocks with full ~1Y history (>=200 days) so newly listed IPOs don't truncate the 1Y covariance window
    full_hist_syms = [s["symbol"] for s in stock_rows if len(close_map[s["symbol"]]) >= 200]
    if len(full_hist_syms) < 20:
        full_hist_syms = [s["symbol"] for s in stock_rows]
    price_df = pd.DataFrame({sym: close_map[sym] for sym in full_hist_syms}).ffill().dropna()
    ret_df = np.log(price_df / price_df.shift(1)).dropna()
    used_syms = list(ret_df.columns)
    R_mat = ret_df.to_numpy(dtype=float)

    cov_raw = np.cov(R_mat, rowvar=False, ddof=1)
    cov_lw, lw_delta = qm.linear_algebra.ledoit_wolf_covariance(R_mat)
    cond_raw = _safe_float(qm.linear_algebra.condition_number(cov_raw), 0.0)
    cond_lw = _safe_float(qm.linear_algebra.condition_number(cov_lw), 0.0)
    pca_ratios = np.asarray(qm.linear_algebra.pca_explained_variance(cov_lw), dtype=float)
    eff_bets = float(1.0 / max(float(np.sum(pca_ratios ** 2)), 1e-6))

    n100_pca_labels = [
        "PC1 (Broad NIFTY Market Beta)",
        "PC2 (Domestic Cyclicals vs Defensives)",
        "PC3 (IT / Export vs Domestic Financials)",
        "PC4 (PSU / Energy vs Private Compounders)",
        "PC5 (Rate-Sensitive Credit vs Commodities)",
        "PC6 (Mid-Tier Large Cap Rotation)",
    ]
    pca_factors = []
    cum = 0.0
    for i in range(min(6, len(pca_ratios))):
        pct = float(pca_ratios[i]) * 100.0
        cum += pct
        pca_factors.append(
            {
                "component": f"PC{i + 1}",
                "label": n100_pca_labels[i] if i < len(n100_pca_labels) else f"PC{i + 1}",
                "variance_pct": round(pct, 1),
                "cumulative_pct": round(cum, 1),
            }
        )

    eq_w = np.ones(len(used_syms), dtype=float) / max(len(used_syms), 1)
    opt_w = _project_long_only_min_var(cov_lw, max_weight=0.06)
    eq_ann_vol = math.sqrt(max(float(eq_w @ cov_lw @ eq_w), 1e-10) * 252.0) * 100.0
    opt_ann_vol = math.sqrt(max(float(opt_w @ cov_lw @ opt_w), 1e-10) * 252.0) * 100.0
    vol_red_pct = ((eq_ann_vol - opt_ann_vol) / max(eq_ann_vol, 1e-6)) * 100.0

    stock_vols = np.sqrt(np.maximum(np.diag(cov_lw), 1e-10) * 252.0) * 100.0
    row_by_sym = {r["symbol"]: r for r in stock_rows}
    min_var_stabilizers = []
    for i, sym in enumerate(used_syms):
        w_pct = float(opt_w[i]) * 100.0
        if w_pct >= 0.8:
            r_info = row_by_sym.get(sym, {})
            min_var_stabilizers.append(
                {
                    "symbol": sym,
                    "sector": r_info.get("sector", "Other"),
                    "owned": bool(r_info.get("owned", False)),
                    "min_var_weight_pct": round(w_pct, 1),
                    "ann_vol_pct": round(float(stock_vols[i]), 1),
                    "sharpe_ann": r_info.get("sharpe_ann", 0.0),
                    "psr_pct": r_info.get("psr_pct", 50.0),
                }
            )
    min_var_stabilizers.sort(key=lambda x: x["min_var_weight_pct"], reverse=True)

    # =========================================================================
    # NIFTY 100 INTRA-SECTOR COINTEGRATED PAIRS & OU HALF-LIFE SCANNER
    # =========================================================================
    n100_pairs: list[dict[str, Any]] = []
    total_pairs_tested = 0
    for sector, syms in sector_buckets.items():
        if len(syms) < 2:
            continue
        for i in range(len(syms)):
            for j in range(i + 1, len(syms)):
                sym_a, sym_b = syms[i], syms[j]
                if sym_a not in close_map or sym_b not in close_map:
                    continue
                total_pairs_tested += 1
                pdf = pd.DataFrame({"a": close_map[sym_a], "b": close_map[sym_b]}).dropna()
                if len(pdf) < 120:
                    continue
                la = np.log(pdf["a"].to_numpy(dtype=float))
                lb = np.log(pdf["b"].to_numpy(dtype=float))
                corr = float(np.corrcoef(np.diff(la), np.diff(lb))[0, 1])
                if not math.isfinite(corr) or corr < 0.42:
                    continue

                beta_h, alpha_h = qm.time_series.hedge_ratio(la, lb)
                spread = la - float(beta_h) * lb - float(alpha_h)
                adf_res = qm.time_series.adf_test(spread, lags=1)
                adf_stat = _safe_float(adf_res.get("stat"), 0.0)
                is_coint = bool(adf_res.get("stationary_5pct", False))

                try:
                    hl = float(qm.time_series.half_life_from_series(spread))
                    hl_days = round(hl, 1) if (math.isfinite(hl) and 1.0 <= hl <= 90.0) else None
                except Exception:
                    hl_days = None

                sp_sd = float(np.std(spread, ddof=1))
                z = float((spread[-1] - float(np.mean(spread))) / sp_sd) if sp_sd > 1e-8 else 0.0

                # Keep cointegrated pairs OR high-correlation pairs with extreme spread divergence
                if not is_coint and abs(z) < 1.8:
                    continue

                if z >= 1.5:
                    sig = f"Favor {sym_b} / Rich {sym_a}"
                elif z <= -1.5:
                    sig = f"Favor {sym_a} / Rich {sym_b}"
                else:
                    sig = "Spread Near Equilibrium"

                n100_pairs.append(
                    {
                        "stock_a": sym_a,
                        "stock_b": sym_b,
                        "sector": sector,
                        "owned_a": sym_a.upper() in owned_set,
                        "owned_b": sym_b.upper() in owned_set,
                        "correlation": round(corr, 2),
                        "hedge_ratio": round(float(beta_h), 2),
                        "adf_stat": round(adf_stat, 2),
                        "cointegrated": is_coint,
                        "half_life_days": hl_days,
                        "current_zscore": round(z, 2),
                        "signal": sig,
                    }
                )

    n100_pairs.sort(key=lambda x: (0 if x["cointegrated"] else 1, -abs(x["current_zscore"])))
    coint_total = sum(1 for p in n100_pairs if p["cointegrated"])

    # Summary regime breakdown
    summary = {
        "stocks_analyzed": len(stock_rows),
        "positive_kelly_count": sum(1 for r in stock_rows if r["capped_alloc_pct"] >= 3.0),
        "high_psr_count": sum(1 for r in stock_rows if r["psr_pct"] >= 80.0),
        "vol_squeeze_count": sum(1 for r in stock_rows if r["vol_regime"] == "Vol Squeeze"),
        "trending_count": sum(1 for r in stock_rows if r["ts_regime"] == "Trending"),
        "mean_reverting_count": sum(1 for r in stock_rows if r["ts_regime"] == "Mean-Reverting"),
        "cointegrated_pairs_found": coint_total,
        "total_sector_pairs_tested": total_pairs_tested,
        "sectors": sorted({r["sector"] for r in stock_rows}),
    }

    result = {
        "_cached_ts": time.time(),
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "compute_sec": round(time.time() - t0, 2),
        "summary": summary,
        "stocks": stock_rows,
        "covariance_pca": {
            "n_assets": len(used_syms),
            "n_obs_days": len(ret_df),
            "shrinkage_intensity_pct": round(float(lw_delta) * 100.0, 1),
            "raw_condition_number": round(cond_raw, 1),
            "shrunk_condition_number": round(cond_lw, 1),
            "effective_independent_bets": round(eff_bets, 1),
            "top3_cumulative_pct": pca_factors[2]["cumulative_pct"] if len(pca_factors) >= 3 else 0.0,
            "factors": pca_factors,
        },
        "min_variance": {
            "equal_weight_vol_pct": round(eq_ann_vol, 1),
            "min_var_vol_pct": round(opt_ann_vol, 1),
            "vol_reduction_pct": round(vol_red_pct, 1),
            "stabilizers": min_var_stabilizers[:18],
        },
        "cointegrated_pairs": n100_pairs[:30],
    }

    save_portfolio_state(NIFTY100_QUANT_CACHE_KEY, result)
    return result
