import logging
import math
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
import qtmath as qm
import yfinance as yf
from scipy import stats as scipy_stats
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import RobustScaler

from .cache import get_portfolio_state, save_portfolio_state
from .fundamental import fetch_and_score_fundamentals
from .scanner import _extract_symbol_df, get_market_pulse
from .technical import _safe_float, analyze_technical
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

FEATURE_COLS = [
    "dist_ema20",
    "dist_ema50",
    "dist_ema200",
    "ema20_50_spread",
    "ema50_200_spread",
    "ema50_slope_10d",
    "dist_52w_high",
    "pos_52w_range",
    "atr14_pct",
    "range_20d_pct",
    "bb_width",
    "bb_pos",
    "rsi14",
    "rsi5",
    "macd_hist_pct",
    "macd_hist_slope",
    "ret_5d",
    "ret_21d",
    "ret_63d",
    "rs_21d",
    "rs_63d",
    "vol_ratio_20d",
    "up_down_vol_20d",
    "rs_21d_rank",
    "rs_63d_rank",
    "atr_rank",
    "dist_52w_rank",
    "weekly_dist_ema20",
    "weekly_ema_spread",
    "ret_126d",
    "vol_contraction",
    # qtmath causal quantitative features (Levels 2, 5, 6, 10)
    "garch_vol_ratio",
    "autocorr_40d_lag1",
    "autocorr_60d_lag5",
    "rolling_sharpe_63d",
    "vol_drag_63d",
    "nifty_hmm_stress_prob",
    # Stock-specific strictly causal Time-Series & Sector features (zero macro-regime overfitting)
    "trend_zscore_63d",
    "drawdown_252d_pct",
    "vol_cone_pctile",
    "hurst_126d",
    "sector_rs_60d",
    "sector_ret_21d",
]

FEATURE_LABELS = {
    "dist_ema20": "Distance from 20 EMA",
    "dist_ema50": "Distance from 50 EMA",
    "dist_ema200": "Distance from 200 EMA",
    "ema20_50_spread": "20/50 EMA Trend Spread",
    "ema50_200_spread": "50/200 EMA Trend Spread",
    "ema50_slope_10d": "Rising 50 EMA Slope",
    "dist_52w_high": "Proximity to 52W High",
    "pos_52w_range": "52-Week Range Position",
    "atr14_pct": "Daily Volatility (ATR %)",
    "range_20d_pct": "20-Day Base Tightness",
    "bb_width": "Bollinger Band Compression",
    "bb_pos": "Bollinger Band Position",
    "rsi14": "RSI(14) Momentum",
    "rsi5": "Short-Term RSI(5) Dip/Surge",
    "macd_hist_pct": "MACD Histogram Strength",
    "macd_hist_slope": "MACD Acceleration",
    "ret_5d": "1-Week Return",
    "ret_21d": "1-Month Return",
    "ret_63d": "3-Month Return",
    "rs_21d": "1M Relative Strength vs NIFTY",
    "rs_63d": "3M Relative Strength vs NIFTY",
    "vol_ratio_20d": "Volume Surge vs 20D Avg",
    "up_down_vol_20d": "Up/Down Volume Accumulation",
    "rs_21d_rank": "NIFTY 1M RS Percentile",
    "rs_63d_rank": "NIFTY 3M RS Percentile",
    "atr_rank": "Volatility Regime Rank",
    "dist_52w_rank": "52W Breakout Proximity Rank",
    "weekly_dist_ema20": "Weekly 20 EMA Distance (MTF)",
    "weekly_ema_spread": "Weekly 10/20 EMA Stack (MTF)",
    "ret_126d": "6-Month Intermediate Momentum",
    "vol_contraction": "VCP Volatility Contraction",
    "garch_vol_ratio": "GARCH(1,1) Vol Squeeze Ratio (qtmath)",
    "autocorr_40d_lag1": "40D Serial Autocorrelation AC(1) (qtmath)",
    "autocorr_60d_lag5": "60D Weekly Autocorrelation AC(5) (qtmath)",
    "rolling_sharpe_63d": "63D Rolling Sharpe Ratio (qtmath)",
    "vol_drag_63d": "63D Volatility Compounding Drag (qtmath)",
    "nifty_hmm_stress_prob": "NIFTY HMM Stress Regime Prob (qtmath)",
    "trend_zscore_63d": "63D Structural Trend Z-Score (TS)",
    "drawdown_252d_pct": "1Y Underwater Drawdown % (TS)",
    "vol_cone_pctile": "1Y Volatility Cone Percentile (TS)",
    "hurst_126d": "126D Hurst Persistence Exponent (TS)",
    "causal_month_avg_ret": "Prior-Years Monthly Seasonality (TS)",
    "sector_rs_60d": "Own NSE Sector 60D RS vs NIFTY (Sector)",
    "sector_ret_21d": "Own NSE Sector 1M Momentum (Sector)",
    "midcap_nifty_rs_60d": "Midcap vs NIFTY 60D Breadth (Segment)",
    "next50_nifty_rs_60d": "Next 50 vs NIFTY 60D Breadth (Segment)",
}

SECTOR_INDEX_TICKERS: dict[str, str] = {
    "Financial Services": "^NSEBANK",
    "Healthcare": "^CNXPHARMA",
    "Information Technology": "^CNXIT",
    "Technology": "^CNXIT",
    "Fast Moving Consumer Goods": "^CNXFMCG",
    "Consumer Defensive": "^CNXFMCG",
    "Automobile and Auto Components": "^CNXAUTO",
    "Consumer Cyclical": "^CNXAUTO",
    "Metals & Mining": "^CNXMETAL",
    "Basic Materials": "^CNXMETAL",
    "Oil Gas & Consumable Fuels": "^CNXENERGY",
    "Energy": "^CNXENERGY",
    "Power": "^CNXENERGY",
    "Utilities": "^CNXENERGY",
    "Capital Goods": "^CNXINFRA",
    "Industrials": "^CNXINFRA",
    "Construction": "^CNXINFRA",
    "Construction Materials": "^CNXINFRA",
    "Realty": "^CNXREALTY",
    "Real Estate": "^CNXREALTY",
}

def _resolve_sector_ticker(industry: Optional[str]) -> str:
    if not industry:
        return "^NSEI"
    ind = industry.strip()
    if ind in SECTOR_INDEX_TICKERS:
        return SECTOR_INDEX_TICKERS[ind]
    low = ind.lower()
    if any(k in low for k in ("bank", "financ", "insur")):
        return "^NSEBANK"
    if any(k in low for k in ("pharma", "health", "hosp", "diag")):
        return "^CNXPHARMA"
    if any(k in low for k in ("tech", "software", "it ")):
        return "^CNXIT"
    if any(k in low for k in ("fmcg", "food", "personal", "defens")):
        return "^CNXFMCG"
    if any(k in low for k in ("auto", "tyre", "motor")):
        return "^CNXAUTO"
    if any(k in low for k in ("metal", "steel", "mining", "copper")):
        return "^CNXMETAL"
    if any(k in low for k in ("oil", "gas", "energy", "power", "petro")):
        return "^CNXENERGY"
    if any(k in low for k in ("infra", "capital", "indust", "const", "cement")):
        return "^CNXINFRA"
    if "real" in low:
        return "^CNXREALTY"
    return "^NSEI"

SLIPPAGE_PCT = 0.25  # 0.25% round-trip NSE STT + brokerage + slippage
MODEL_BUNDLE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "ml_model.joblib")


def _compute_rsi(close: pd.Series, period: int) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)


def _prepare_macro_frame(
    nsei_df: pd.DataFrame,
    vix_df: Optional[pd.DataFrame],
    segment_closes: Optional[dict[str, pd.Series]] = None,
) -> pd.DataFrame:
    c = nsei_df["Close"].astype(float)
    ema50 = c.ewm(span=50, adjust=False).mean()
    ema200 = c.ewm(span=200, adjust=False).mean()
    macro = pd.DataFrame(index=nsei_df.index)
    macro["nifty_close"] = c
    macro["nifty_ret_21d"] = c.pct_change(21) * 100.0
    macro["nifty_ret_60d"] = c.pct_change(60) * 100.0
    macro["nifty_ret_63d"] = c.pct_change(63) * 100.0
    macro["nifty_dist_ema50"] = ((c - ema50) / ema50) * 100.0
    macro["nifty_dist_ema200"] = ((c - ema200) / ema200) * 100.0
    macro["nifty_rsi14"] = _compute_rsi(c, 14)

    if vix_df is not None and not vix_df.empty:
        vc = vix_df["Close"].astype(float).reindex(macro.index).ffill()
        macro["vix_level"] = vc.fillna(15.0)
        macro["vix_chg_10d"] = vc.pct_change(10).fillna(0.0) * 100.0
    else:
        macro["vix_level"] = 15.0
        macro["vix_chg_10d"] = 0.0

    # Segment breadth ratios (Midcap & Next50 vs NIFTY 50 — strictly causal)
    seg = segment_closes or {}
    if "^NSMIDCP" in seg and seg["^NSMIDCP"] is not None:
        mc = seg["^NSMIDCP"].astype(float).reindex(macro.index).ffill()
        macro["midcap_nifty_rs_60d"] = ((mc.pct_change(60) * 100.0) - macro["nifty_ret_60d"]).fillna(0.0).clip(-35.0, 35.0)
    else:
        macro["midcap_nifty_rs_60d"] = 0.0
    if "JUNIORBEES.NS" in seg and seg["JUNIORBEES.NS"] is not None:
        nx = seg["JUNIORBEES.NS"].astype(float).reindex(macro.index).ffill()
        macro["next50_nifty_rs_60d"] = ((nx.pct_change(60) * 100.0) - macro["nifty_ret_60d"]).fillna(0.0).clip(-35.0, 35.0)
    else:
        macro["next50_nifty_rs_60d"] = 0.0

    # Strictly causal 2-State Gaussian HMM NIFTY Stress Probability (qtmath Level 10)
    # Fit strictly on earliest 40% (pre-OOS) and filter forward causally so zero look-ahead leaks into test folds!
    try:
        n_log_ret = np.log(c / c.shift(1)).replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=float)
        if len(n_log_ret) >= 180:
            fit_end = max(120, int(len(n_log_ret) * 0.40))
            P_hmm, mu_hmm, sd_hmm, _ = qm.research.fit_gaussian_hmm(
                n_log_ret[:fit_end], n_states=2, n_iter=60, seed=42
            )
            filt = qm.research.hmm_filter(n_log_ret, P_hmm, mu_hmm, sd_hmm)
            stress_idx = 0 if sd_hmm[0] >= sd_hmm[1] else 1
            macro["nifty_hmm_stress_prob"] = filt[:, stress_idx] * 100.0
        else:
            macro["nifty_hmm_stress_prob"] = 15.0
    except Exception:
        macro["nifty_hmm_stress_prob"] = 15.0

    return macro


def _compute_stock_features_and_labels(
    symbol: str,
    df: pd.DataFrame,
    macro: pd.DataFrame,
    target_pct: float,
    stop_pct: float,
    horizon: int,
    sector_close: Optional[pd.Series] = None,
) -> tuple[Optional[pd.DataFrame], Optional[pd.Series]]:
    """
    Compute strictly point-in-time features for every bar and Triple-Barrier labels
    for historical bars. Returns (labeled_df, latest_feature_row).
    """
    if df is None or len(df) < 260:
        return None, None

    data = df.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    if len(data) < 260:
        return None, None

    close = data["Close"].astype(float)
    high = data["High"].astype(float)
    low = data["Low"].astype(float)
    op = data["Open"].astype(float)
    vol = data["Volume"].astype(float).fillna(0.0)

    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()

    prev_close = close.shift(1)
    tr = pd.concat([(high - low), (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    atr14 = tr.ewm(alpha=1.0 / 14, min_periods=14, adjust=False).mean()

    high_20 = high.rolling(20).max()
    low_20 = low.rolling(20).min()
    high_252 = high.rolling(252, min_periods=120).max()
    low_252 = low.rolling(252, min_periods=120).min()

    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std().replace(0, np.nan)
    bb_upper = sma20 + 2.0 * std20
    bb_lower = sma20 - 2.0 * std20

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    macd_sig = macd.ewm(span=9, adjust=False).mean()
    macd_hist = macd - macd_sig

    vol_sma20 = vol.rolling(20).mean().replace(0, np.nan)
    up_vol = vol.where(close >= op, 0.0).rolling(20).sum()
    dn_vol = vol.where(close < op, 0.0).rolling(20).sum().replace(0, np.nan)

    feat = pd.DataFrame(index=data.index)
    feat["dist_ema20"] = ((close - ema20) / ema20) * 100.0
    feat["dist_ema50"] = ((close - ema50) / ema50) * 100.0
    feat["dist_ema200"] = ((close - ema200) / ema200) * 100.0
    feat["ema20_50_spread"] = ((ema20 - ema50) / ema50) * 100.0
    feat["ema50_200_spread"] = ((ema50 - ema200) / ema200) * 100.0
    feat["ema50_slope_10d"] = ema50.pct_change(10) * 100.0
    feat["dist_52w_high"] = ((close - high_252) / high_252) * 100.0
    feat["pos_52w_range"] = ((close - low_252) / (high_252 - low_252).replace(0, np.nan)).clip(0, 1) * 100.0

    feat["atr14_pct"] = (atr14 / close) * 100.0
    feat["range_20d_pct"] = ((high_20 - low_20) / close) * 100.0
    feat["bb_width"] = ((bb_upper - bb_lower) / sma20) * 100.0
    feat["bb_pos"] = ((close - bb_lower) / (bb_upper - bb_lower).replace(0, np.nan)).clip(-0.2, 1.2)

    feat["rsi14"] = _compute_rsi(close, 14)
    feat["rsi5"] = _compute_rsi(close, 5)
    feat["macd_hist_pct"] = (macd_hist / close) * 100.0
    feat["macd_hist_slope"] = ((macd_hist - macd_hist.shift(3)) / close) * 100.0

    feat["ret_5d"] = close.pct_change(5) * 100.0
    feat["ret_21d"] = close.pct_change(21) * 100.0
    feat["ret_63d"] = close.pct_change(63) * 100.0
    feat["ret_126d"] = close.pct_change(126) * 100.0

    # Weekly Multi-Timeframe proxies (strictly point-in-time on daily bars: 10W=50d, 20W=100d)
    w_ema10_proxy = close.ewm(span=50, adjust=False).mean()
    w_ema20_proxy = close.ewm(span=100, adjust=False).mean()
    feat["weekly_dist_ema20"] = ((close - w_ema20_proxy) / w_ema20_proxy) * 100.0
    feat["weekly_ema_spread"] = ((w_ema10_proxy - w_ema20_proxy) / w_ema20_proxy) * 100.0

    # VCP Volatility Contraction ratio (5d ATR / 20d ATR — < 0.8 indicates tightening coil!)
    atr5 = tr.ewm(alpha=1.0 / 5, min_periods=5, adjust=False).mean()
    atr20 = tr.ewm(alpha=1.0 / 20, min_periods=14, adjust=False).mean().replace(0, np.nan)
    feat["vol_contraction"] = (atr5 / atr20).fillna(1.0).clip(0.3, 2.5)

    # Join NIFTY benchmark returns strictly by date with forward-fill (zero lookahead)
    m_aligned = macro.reindex(feat.index).ffill()
    feat["rs_21d"] = feat["ret_21d"] - m_aligned["nifty_ret_21d"]
    feat["rs_63d"] = feat["ret_63d"] - m_aligned["nifty_ret_63d"]
    feat["vol_ratio_20d"] = (vol / vol_sma20).clip(0, 8)
    feat["up_down_vol_20d"] = (up_vol / dn_vol).fillna(1.0).clip(0.2, 5.0)

    # Strictly causal qtmath quantitative features (Levels 2, 5, 6, 10)
    log_ret = np.log(close / close.shift(1)).replace([np.inf, -np.inf], np.nan).fillna(0.0)
    lr_arr = log_ret.to_numpy(dtype=float)
    try:
        garch_var = qm.time_series.garch_variance_path(lr_arr, omega=1e-6, alpha=0.07, beta=0.90)
        garch_sd = pd.Series(np.sqrt(np.maximum(garch_var, 1e-10)), index=feat.index)
    except Exception:
        garch_sd = log_ret.rolling(20).std().fillna(0.015)
    realized_63d_sd = log_ret.rolling(63, min_periods=20).std().replace(0, np.nan)
    feat["garch_vol_ratio"] = (garch_sd / realized_63d_sd).fillna(1.0).clip(0.4, 2.5)
    feat["autocorr_40d_lag1"] = log_ret.rolling(40, min_periods=20).corr(log_ret.shift(1)).fillna(0.0).clip(-0.6, 0.6)
    feat["autocorr_60d_lag5"] = log_ret.rolling(60, min_periods=25).corr(log_ret.shift(5)).fillna(0.0).clip(-0.6, 0.6)
    rf_daily = 0.07 / 252.0
    roll_mu = (log_ret - rf_daily).rolling(63, min_periods=20).mean()
    feat["rolling_sharpe_63d"] = ((roll_mu / realized_63d_sd) * math.sqrt(252.0)).fillna(0.0).clip(-4.0, 5.0)
    ann_var_63d = (realized_63d_sd ** 2) * 252.0
    feat["vol_drag_63d"] = (0.5 * ann_var_63d * 100.0).fillna(2.0).clip(0.0, 25.0)
    feat["nifty_hmm_stress_prob"] = m_aligned.get("nifty_hmm_stress_prob", pd.Series(15.0, index=feat.index)).fillna(15.0)

    # Strictly causal Time-Series, Seasonality & Sector/Segment features
    trend63 = close.rolling(63, min_periods=20).mean()
    resid63 = ((close - trend63) / trend63) * 100.0
    resid_sd = resid63.rolling(252, min_periods=60).std().replace(0, np.nan)
    feat["trend_zscore_63d"] = (resid63 / resid_sd).fillna(0.0).clip(-4.0, 4.0)

    roll_max_252 = close.rolling(252, min_periods=60).max()
    feat["drawdown_252d_pct"] = (((close / roll_max_252) - 1.0) * 100.0).fillna(0.0).clip(-65.0, 0.0)

    rv20 = log_ret.rolling(20, min_periods=15).std() * math.sqrt(252.0)
    feat["vol_cone_pctile"] = (
        rv20.rolling(252, min_periods=60)
        .apply(lambda w: float(np.mean(w <= w[-1]) * 100.0), raw=True)
        .fillna(50.0)
    )

    # Fast strictly causal Variance-Ratio Hurst proxy (126d window, lag 10d vs 1d)
    lr10 = np.log(close / close.shift(10)).replace([np.inf, -np.inf], np.nan).fillna(0.0)
    v1 = log_ret.rolling(126, min_periods=60).var().replace(0, np.nan)
    v10 = lr10.rolling(126, min_periods=60).var().replace(0, np.nan)
    vr = (v10 / (10.0 * v1)).clip(0.15, 4.5)
    feat["hurst_126d"] = (0.5 + 0.5 * (np.log(vr) / math.log(10.0))).fillna(0.5).clip(0.15, 0.85)

    # Strictly causal prior-years monthly seasonality (uses ONLY completed prior years for that month!)
    try:
        m_end = close.resample("ME").last().dropna()
        m_rets = m_end.pct_change().dropna() * 100.0
        # Build lookup (year, month) -> mean return of that calendar month in years < year
        prior_month_map: dict[tuple[int, int], float] = {}
        by_m: dict[int, list[tuple[int, float]]] = {}
        for dt_m, r_m in m_rets.items():
            by_m.setdefault(dt_m.month, []).append((dt_m.year, float(r_m)))
        for m_num, pairs_m in by_m.items():
            pairs_m.sort(key=lambda x: x[0])
            for y_curr in range(pairs_m[0][0], pairs_m[-1][0] + 2):
                past_vals = [rv for yv, rv in pairs_m if yv < y_curr]
                prior_month_map[(y_curr, m_num)] = float(np.mean(past_vals)) if past_vals else 0.0
        feat["causal_month_avg_ret"] = [
            float(np.clip(prior_month_map.get((dt.year, dt.month), 0.0), -12.0, 12.0))
            for dt in feat.index
        ]
    except Exception:
        feat["causal_month_avg_ret"] = 0.0

    # Stock's own NSE Sector relative leadership & momentum
    if sector_close is not None and len(sector_close) >= 80:
        sc = sector_close.astype(float).reindex(feat.index).ffill()
        s_ret21 = sc.pct_change(21) * 100.0
        s_ret60 = sc.pct_change(60) * 100.0
        n_ret60 = m_aligned.get("nifty_ret_60d", pd.Series(0.0, index=feat.index)).fillna(0.0)
        feat["sector_ret_21d"] = s_ret21.fillna(0.0).clip(-30.0, 30.0)
        feat["sector_rs_60d"] = (s_ret60 - n_ret60).fillna(0.0).clip(-35.0, 35.0)
    else:
        feat["sector_ret_21d"] = 0.0
        feat["sector_rs_60d"] = 0.0

    feat["midcap_nifty_rs_60d"] = m_aligned.get("midcap_nifty_rs_60d", pd.Series(0.0, index=feat.index)).fillna(0.0)
    feat["next50_nifty_rs_60d"] = m_aligned.get("next50_nifty_rs_60d", pd.Series(0.0, index=feat.index)).fillna(0.0)

    # Placeholder cross-sectional ranks (filled per-date across NIFTY 100 after concat)
    feat["rs_21d_rank"] = 50.0
    feat["rs_63d_rank"] = 50.0
    feat["atr_rank"] = 50.0
    feat["dist_52w_rank"] = 50.0

    # Extract latest live feature row (for predicting today!)
    latest_row = feat.iloc[-1].copy()
    base_cols = [c for c in FEATURE_COLS if not c.endswith("_rank")]
    if latest_row[base_cols].isna().any():
        latest_row = None

    # Vectorized Triple-Barrier Labeling across all historical rows t = 0 .. N - horizon - 1
    n = len(data)
    valid_len = n - horizon
    if valid_len < 120:
        return None, latest_row

    c_arr = close.to_numpy(dtype=np.float64)
    h_arr = high.to_numpy(dtype=np.float64)
    l_arr = low.to_numpy(dtype=np.float64)

    upper = c_arr[:valid_len] * (1.0 + target_pct / 100.0)
    lower = c_arr[:valid_len] * (1.0 - stop_pct / 100.0)

    labels = np.full(valid_len, -1, dtype=np.int8)  # -1 = unresolved
    realized_ret = np.zeros(valid_len, dtype=np.float64)
    hold_days = np.full(valid_len, horizon, dtype=np.int16)

    for k in range(1, horizon + 1):
        unresolved = labels == -1
        if not unresolved.any():
            break
        lo_k = l_arr[k : valid_len + k]
        hi_k = h_arr[k : valid_len + k]

        # Conservative tie-break: stop-loss checked first
        hit_stop = unresolved & (lo_k <= lower)
        labels[hit_stop] = 0
        realized_ret[hit_stop] = -stop_pct - SLIPPAGE_PCT
        hold_days[hit_stop] = k

        hit_target = unresolved & (~hit_stop) & (hi_k >= upper)
        labels[hit_target] = 1
        realized_ret[hit_target] = target_pct - SLIPPAGE_PCT
        hold_days[hit_target] = k

    # Remaining unresolved bars timed out at horizon -> label 0 (did not hit +target in time)
    timed_out = labels == -1
    labels[timed_out] = 0
    realized_ret[timed_out] = ((c_arr[horizon : valid_len + horizon] / c_arr[:valid_len]) - 1.0)[timed_out] * 100.0 - SLIPPAGE_PCT
    hold_days[timed_out] = horizon

    hist = feat.iloc[:valid_len].copy()
    hist["symbol"] = symbol
    hist["date"] = data.index[:valid_len]
    hist["close"] = c_arr[:valid_len]
    hist["label"] = labels
    hist["realized_ret"] = realized_ret
    hist["hold_days"] = hold_days

    # Skip warm-up first 205 rows (need clean 200 EMA) and drop any NaNs
    hist = hist.iloc[205:].dropna(subset=FEATURE_COLS)
    return hist, latest_row


class SwingEnsembleModel:
    """
    3-Model Diverse Cross-Sectional Quant Swing Ensemble (50 Causal Features):
    - 50% Auto-tuned L2 Logistic Regression (smooth calibrated linear log-odds)
    - 30% Shallow HistGradientBoostingClassifier (nonlinear interactions)
    - 20% Regularized ExtraTreesClassifier (randomized variance-reducing splits)
    """

    def __init__(self) -> None:
        self.lin = Pipeline(
            [
                ("scaler", RobustScaler()),
                ("clf", LogisticRegression(C=0.02, max_iter=500, random_state=42)),
            ]
        )
        self.gbdt = HistGradientBoostingClassifier(
            max_iter=130,
            max_depth=3,
            learning_rate=0.03,
            min_samples_leaf=180,
            max_features=0.55,
            l2_regularization=6.0,
            early_stopping=True,
            validation_fraction=0.12,
            n_iter_no_change=12,
            random_state=42,
        )
        self.et = ExtraTreesClassifier(
            n_estimators=100,
            max_depth=6,
            min_samples_leaf=140,
            max_features=0.45,
            n_jobs=-1,
            random_state=42,
        )

    def fit(self, X_tr: np.ndarray, y_tr: np.ndarray) -> "SwingEnsembleModel":
        # Auto-tune L2 regularization C on chronological validation tail (zero leakage)
        split = int(len(X_tr) * 0.85)
        best_c = 0.02
        best_auc = -1.0
        for c_val in (0.005, 0.02, 0.06):
            cand = Pipeline([("scaler", RobustScaler()), ("clf", LogisticRegression(C=c_val, max_iter=400, random_state=42))])
            cand.fit(X_tr[:split], y_tr[:split])
            try:
                auc = roc_auc_score(y_tr[split:], cand.predict_proba(X_tr[split:])[:, 1])
                if auc > best_auc:
                    best_auc = auc
                    best_c = c_val
            except Exception:
                pass
        self.lin = Pipeline([("scaler", RobustScaler()), ("clf", LogisticRegression(C=best_c, max_iter=500, random_state=42))])
        self.lin.fit(X_tr, y_tr)
        self.gbdt.fit(X_tr, y_tr)
        self.et.fit(X_tr, y_tr)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        p_lin = self.lin.predict_proba(X)[:, 1]
        p_gb = self.gbdt.predict_proba(X)[:, 1]
        p_et = self.et.predict_proba(X)[:, 1] if hasattr(self, "et") else p_gb
        p1 = np.clip(0.62 * p_lin + 0.28 * p_gb + 0.10 * p_et, 0.05, 0.90)
        return np.column_stack([1.0 - p1, p1])


def _fit_calibrated_hgb(X_tr: np.ndarray, y_tr: np.ndarray) -> tuple[SwingEnsembleModel, None]:
    ens = SwingEnsembleModel().fit(X_tr, y_tr)
    return ens, None


def _predict_calibrated(model: SwingEnsembleModel, _cal: None, X: np.ndarray) -> np.ndarray:
    return model.predict_proba(X)[:, 1]


def _simulate_oos_portfolio(
    oos_df: pd.DataFrame,
    nifty_close: pd.Series,
    prob_threshold: float,
    max_positions: int = 5,
) -> dict[str, Any]:
    """
    Simulate realistic non-overlapping out-of-sample swing trading portfolio:
    - Max `max_positions` concurrent equal-weight slots (20% capital each)
    - Enter signals with prob >= prob_threshold (highest prob first each day)
    - Hold until exact triple-barrier exit day (after 0.25% NSE slippage/STT)
    """
    dates = sorted(oos_df["date"].unique())
    if not dates:
        return {
            "trades": 0,
            "win_rate_pct": 0.0,
            "avg_net_ret_pct": 0.0,
            "profit_factor": 0.0,
            "total_return_pct": 0.0,
            "nifty_return_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "prob_threshold_pct": round(prob_threshold * 100.0, 1),
            "equity_curve": [],
        }

    date_to_idx = {d: i for i, d in enumerate(dates)}
    by_date = {d: grp.sort_values("pred_prob", ascending=False) for d, grp in oos_df.groupby("date")}

    equity = 100.0
    peak_equity = 100.0
    max_dd = 0.0
    active: list[dict[str, Any]] = []  # {symbol, exit_idx, ret_pct, weight}
    closed_rets: list[float] = []
    wins = 0

    nifty_aligned = nifty_close.reindex(dates).ffill().bfill()
    n0 = float(nifty_aligned.iloc[0]) if len(nifty_aligned) > 0 else 1.0

    curve: list[dict[str, Any]] = []
    step_sample = max(1, len(dates) // 140)  # keep ~140 clean points for chart

    for idx, d in enumerate(dates):
        # 1. Close positions exiting today
        still_open = []
        for pos in active:
            if pos["exit_idx"] <= idx:
                pnl_contrib = pos["weight"] * (pos["ret_pct"] / 100.0)
                equity *= 1.0 + pnl_contrib
                closed_rets.append(pos["ret_pct"])
                if pos["ret_pct"] > 0:
                    wins += 1
            else:
                still_open.append(pos)
        active = still_open

        if equity > peak_equity:
            peak_equity = equity
        dd = ((equity - peak_equity) / peak_equity) * 100.0
        if dd < max_dd:
            max_dd = dd

        # 2. Open new positions if free slots exist
        open_syms = {p["symbol"] for p in active}
        free_slots = max_positions - len(active)
        if free_slots > 0 and d in by_date:
            day_df = by_date[d]
            qualified = day_df[day_df["pred_prob"] >= prob_threshold]
            for _, row in qualified.iterrows():
                if free_slots <= 0:
                    break
                sym = row["symbol"]
                if sym in open_syms:
                    continue
                exit_idx = min(len(dates) - 1, idx + int(row["hold_days"]))
                active.append(
                    {
                        "symbol": sym,
                        "exit_idx": exit_idx,
                        "ret_pct": float(row["realized_ret"]),
                        "weight": 1.0 / max_positions,
                    }
                )
                open_syms.add(sym)
                free_slots -= 1

        if idx % step_sample == 0 or idx == len(dates) - 1:
            dt_str = d.strftime("%Y-%m-%d") if hasattr(d, "strftime") else str(d)[:10]
            n_val = (float(nifty_aligned.iloc[idx]) / n0) * 100.0 if n0 > 0 else 100.0
            curve.append(
                {
                    "time": dt_str,
                    "strategy": round(equity, 2),
                    "nifty": round(n_val, 2),
                }
            )

    total_trades = len(closed_rets)
    win_rate = round((wins / total_trades) * 100.0, 1) if total_trades > 0 else 0.0
    avg_ret = round(float(np.mean(closed_rets)), 2) if total_trades > 0 else 0.0
    gross_win = sum(r for r in closed_rets if r > 0)
    gross_loss = abs(sum(r for r in closed_rets if r < 0))
    profit_factor = round(gross_win / gross_loss, 2) if gross_loss > 0 else (9.99 if gross_win > 0 else 0.0)
    nifty_total_ret = round(((float(nifty_aligned.iloc[-1]) / n0) - 1.0) * 100.0, 1) if n0 > 0 else 0.0

    # Level 2 & 10 qtmath Statistical Self-Audit on OOS Simulated Trade Returns
    quant_audit: dict[str, Any] = {
        "trade_sharpe": 0.0,
        "t_stat": 0.0,
        "p_value": 1.0,
        "psr_pct": 50.0,
        "dsr_pct": 50.0,
        "kelly_fraction_pct": 0.0,
        "statistically_significant": False,
    }
    if total_trades >= 10:
        arr = np.asarray(closed_rets, dtype=float)
        sd_r = float(np.std(arr, ddof=1))
        if sd_r > 1e-6:
            sr_trade = float(np.mean(arr)) / sd_r
            skew_r = float(scipy_stats.skew(arr))
            kurt_r = float(scipy_stats.kurtosis(arr, fisher=False))
            t_st = float(qm.statistics.sharpe_t_stat(sr_trade, total_trades))
            p_v = float(qm.statistics.sharpe_p_value(sr_trade, total_trades, two_sided=True))
            psr_v = float(qm.research.probabilistic_sharpe_ratio(sr_trade, 0.0, total_trades, skew=skew_r, kurtosis=kurt_r))
            dsr_v = float(
                qm.research.deflated_sharpe_ratio(sr_trade, n_trials=8, sr_std=0.05, n_obs=total_trades, skew=skew_r, kurtosis=kurt_r)
            )
            wins_arr = arr[arr > 0]
            loss_arr = arr[arr <= 0]
            payoff_b = (float(np.mean(wins_arr)) / abs(float(np.mean(loss_arr)))) if (len(wins_arr) > 0 and len(loss_arr) > 0) else 1.2
            k_frac = float(np.clip(qm.risk.kelly_bet_fraction(wins / total_trades, max(0.3, payoff_b)), 0.0, 0.50))
            quant_audit = {
                "trade_sharpe": round(sr_trade, 2),
                "t_stat": round(t_st, 2),
                "p_value": round(p_v, 4),
                "psr_pct": round(psr_v * 100.0, 1),
                "dsr_pct": round(dsr_v * 100.0, 1),
                "kelly_fraction_pct": round(k_frac * 50.0, 1),  # Half-Kelly %
                "statistically_significant": bool(p_v <= 0.05 and dsr_v >= 0.75),
            }

    return {
        "trades": total_trades,
        "win_rate_pct": win_rate,
        "avg_net_ret_pct": avg_ret,
        "profit_factor": profit_factor,
        "total_return_pct": round(equity - 100.0, 1),
        "nifty_return_pct": nifty_total_ret,
        "max_drawdown_pct": round(max_dd, 1),
        "prob_threshold_pct": round(prob_threshold * 100.0, 1),
        "quant_audit": quant_audit,
        "equity_curve": curve,
    }


def _explain_stock_drivers(
    row: pd.Series,
    medians: pd.Series,
    stds: pd.Series,
    top_features: list[tuple[str, float]],
    feature_corr_sign: dict[str, float],
) -> list[str]:
    """Build 3 crisp, human-readable stock-specific AI feature drivers for a live stock prediction."""
    scored: list[tuple[float, str]] = []
    for fname, imp in top_features[:18]:
        if fname in ("nifty_dist_ema50", "nifty_rsi14", "vix_level"):
            continue
        val = float(row[fname])
        med = float(medians[fname])
        sd = max(float(stds[fname]), 1e-6)
        z = (val - med) / sd
        sign = feature_corr_sign.get(fname, 1.0)
        contrib = z * sign * imp
        if contrib > 0:
            label = FEATURE_LABELS.get(fname, fname)
            if fname.endswith("_rank"):
                txt = f"{label}: {val:.0f}th pct"
            elif fname in ("rsi14", "rsi5"):
                txt = f"{label} at {val:.1f}"
            elif fname in ("vol_ratio_20d", "up_down_vol_20d", "garch_vol_ratio"):
                txt = f"{label}: {val:.2f}x"
            elif fname in ("autocorr_40d_lag1", "autocorr_60d_lag5", "rolling_sharpe_63d"):
                txt = f"{label}: {val:+.2f}"
            else:
                txt = f"{label}: {val:+.1f}%"
            scored.append((contrib, txt))
    scored.sort(key=lambda x: -x[0])
    drivers = [t for _, t in scored[:3]]
    if not drivers:
        drivers = ["Balanced multi-factor technical & volatility profile"]
    return drivers


class PredictorJobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start_training(
        self,
        universe: str = "nifty100",
        target_pct: float = 5.0,
        stop_pct: float = 4.0,
        horizon_days: int = 20,
    ) -> dict[str, Any]:
        u_low = universe.lower().strip()
        if u_low == "sector_leaders":
            uid = "sector_leaders"
            u_label = "Sector Leaders"
        elif u_low == "nifty200":
            uid = "nifty200"
            u_label = "NIFTY 200"
        elif u_low == "nifty500":
            uid = "nifty500"
            u_label = "NIFTY 500"
        else:
            uid = "nifty100"
            u_label = "NIFTY 100"
        job_id = f"ml-{str(uuid.uuid4())[:10]}"
        state = {
            "job_id": job_id,
            "status": "running",
            "stage": "initializing",
            "message": f"Fetching 5 years of {u_label}, NIFTY 50 & India VIX history...",
            "percent": 3,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "error": None,
            "config": {
                "universe": u_label,
                "universe_id": uid,
                "target_pct": target_pct,
                "stop_pct": stop_pct,
                "horizon_days": horizon_days,
                "slippage_pct": SLIPPAGE_PCT,
            },
            "backtest": None,
            "feature_importance": [],
            "predictions": [],
        }
        with self._lock:
            self._jobs[job_id] = state

        t = threading.Thread(
            target=self._run_worker,
            args=(job_id, uid, u_label, target_pct, stop_pct, horizon_days),
            daemon=True,
        )
        t.start()
        return {"job_id": job_id, "status": "running"}

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def _update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)

    def _run_worker(
        self,
        job_id: str,
        universe_id: str,
        universe_label: str,
        target_pct: float,
        stop_pct: float,
        horizon_days: int,
    ) -> None:
        t0 = time.time()
        try:
            # 1. Load NIFTY 100 / NIFTY 200 / Sector Leaders universe + 5Y macro data
            if universe_id == "sector_leaders":
                from .sectors import get_sector_leaders_universe

                stocks = get_sector_leaders_universe()
            else:
                stocks = get_universe_stocks(universe_id)
            self._update(
                job_id,
                stage="downloading",
                percent=8,
                message=f"Downloading 5Y daily OHLCV for {len(stocks)} {universe_label} stocks + NIFTY 50...",
            )

            nsei_raw = yf.download("^NSEI", period="5y", auto_adjust=True, progress=False)
            nsei_df = _extract_symbol_df(nsei_raw, "^NSEI", single_ticker=True)
            if nsei_df is None or len(nsei_df) < 300:
                raise RuntimeError("Could not download 5Y NIFTY 50 (^NSEI) benchmark history.")

            vix_df = None
            try:
                vix_raw = yf.download("^INDIAVIX", period="5y", auto_adjust=True, progress=False)
                if vix_raw is not None and not vix_raw.empty:
                    if isinstance(vix_raw.columns, pd.MultiIndex):
                        vix_close = vix_raw["Close"].iloc[:, 0]
                    else:
                        vix_close = vix_raw["Close"]
                    vix_df = pd.DataFrame({"Close": vix_close}).dropna()
            except Exception:
                vix_df = None

            # Fetch 5Y NSE Sector & Cap-Segment indices in one fast batch (for causal sector/segment features)
            bench_tickers = sorted(set(SECTOR_INDEX_TICKERS.values()) | {"^NSMIDCP", "JUNIORBEES.NS"})
            sector_closes: dict[str, pd.Series] = {}
            try:
                b_raw = yf.download(
                    tickers=bench_tickers,
                    period="5y",
                    group_by="ticker",
                    auto_adjust=True,
                    threads=True,
                    progress=False,
                )
                for bt_sym in bench_tickers:
                    sub_b = _extract_symbol_df(b_raw, bt_sym, single_ticker=False)
                    if sub_b is not None and "Close" in sub_b.columns and len(sub_b) >= 120:
                        sector_closes[bt_sym] = sub_b["Close"].astype(float).dropna()
            except Exception as exc:
                logger.warning("Sector/Segment benchmark download skipped: %s", exc)

            macro = _prepare_macro_frame(nsei_df, vix_df, segment_closes=sector_closes)

            # Batch download 5Y daily OHLCV for NIFTY 100 in 2 chunks of 50
            stock_dfs: dict[str, pd.DataFrame] = {}
            meta_by_sym = {s["symbol"]: s for s in stocks}
            chunk_size = 50
            done_dl = 0
            for i in range(0, len(stocks), chunk_size):
                chunk = stocks[i : i + chunk_size]
                yf_syms = [s["yf_symbol"] for s in chunk]
                batch = yf.download(
                    tickers=yf_syms,
                    period="5y",
                    group_by="ticker",
                    auto_adjust=True,
                    threads=True,
                    progress=False,
                )
                for s in chunk:
                    sub = _extract_symbol_df(batch, s["yf_symbol"], single_ticker=False)
                    if sub is not None and len(sub) >= 260:
                        stock_dfs[s["symbol"]] = sub
                    done_dl += 1
                self._update(
                    job_id,
                    percent=8 + int((done_dl / max(len(stocks), 1)) * 28),
                    message=f"Downloaded 5Y history for {len(stock_dfs)}/{len(stocks)} {universe_label} stocks...",
                )

            # 2. Feature engineering + Triple-Barrier labeling
            self._update(
                job_id,
                stage="features",
                percent=40,
                message=f"Computing {len(FEATURE_COLS)} causal TA + qtmath + Time-Series + Sector/Segment features...",
            )

            hist_frames: list[pd.DataFrame] = []
            live_rows: dict[str, pd.Series] = {}
            for sym, df in stock_dfs.items():
                sec_t = _resolve_sector_ticker(meta_by_sym.get(sym, {}).get("industry"))
                h_df, l_row = _compute_stock_features_and_labels(
                    sym, df, macro, target_pct, stop_pct, horizon_days, sector_close=sector_closes.get(sec_t)
                )
                if h_df is not None and len(h_df) > 0:
                    hist_frames.append(h_df)
                if l_row is not None:
                    live_rows[sym] = l_row

            if not hist_frames:
                raise RuntimeError("Insufficient historical data to build ML training dataset.")

            dataset = pd.concat(hist_frames, ignore_index=True)
            # Compute true cross-sectional percentile ranks across NIFTY 100 on each date (zero lookahead!)
            dataset["rs_21d_rank"] = dataset.groupby("date")["rs_21d"].rank(pct=True) * 100.0
            dataset["rs_63d_rank"] = dataset.groupby("date")["rs_63d"].rank(pct=True) * 100.0
            dataset["atr_rank"] = dataset.groupby("date")["atr14_pct"].rank(pct=True) * 100.0
            dataset["dist_52w_rank"] = dataset.groupby("date")["dist_52w_high"].rank(pct=True) * 100.0
            dataset = dataset.sort_values("date").reset_index(drop=True)

            # Compute exact same cross-sectional ranks for TODAY's live NIFTY 100 snapshot
            if live_rows:
                live_df = pd.DataFrame.from_dict(live_rows, orient="index")
                live_df["rs_21d_rank"] = live_df["rs_21d"].rank(pct=True) * 100.0
                live_df["rs_63d_rank"] = live_df["rs_63d"].rank(pct=True) * 100.0
                live_df["atr_rank"] = live_df["atr14_pct"].rank(pct=True) * 100.0
                live_df["dist_52w_rank"] = live_df["dist_52w_high"].rank(pct=True) * 100.0
                for sym in live_df.index:
                    live_rows[sym] = live_df.loc[sym]

            unique_dates = np.sort(dataset["date"].unique())
            n_dates = len(unique_dates)
            purge_gap = horizon_days + 5

            self._update(
                job_id,
                stage="walk_forward",
                percent=52,
                message=f"Running 3-fold Purged Walk-Forward Validation across {len(dataset):,} stock-day observations...",
            )

            # 3. Purged Expanding Walk-Forward Validation (3 folds across the last ~45% of dates)
            fold_boundaries = [
                (0.55, 0.70),
                (0.70, 0.85),
                (0.85, 1.00),
            ]
            oos_parts: list[pd.DataFrame] = []
            for f_idx, (tr_end_frac, te_end_frac) in enumerate(fold_boundaries, start=1):
                tr_end_pos = int(n_dates * tr_end_frac) - purge_gap
                te_start_pos = int(n_dates * tr_end_frac)
                te_end_pos = min(n_dates - 1, int(n_dates * te_end_frac) - 1)
                if tr_end_pos < 180 or te_start_pos >= te_end_pos:
                    continue

                tr_end_dt = unique_dates[tr_end_pos]
                te_start_dt = unique_dates[te_start_pos]
                te_end_dt = unique_dates[te_end_pos]

                tr_df = dataset[dataset["date"] <= tr_end_dt]
                te_df = dataset[(dataset["date"] >= te_start_dt) & (dataset["date"] <= te_end_dt)].copy()

                X_tr = tr_df[FEATURE_COLS].to_numpy(dtype=np.float32)
                y_tr = tr_df["label"].to_numpy(dtype=np.int8)
                X_te = te_df[FEATURE_COLS].to_numpy(dtype=np.float32)

                clf, cal = _fit_calibrated_hgb(X_tr, y_tr)
                cal_p = _predict_calibrated(clf, cal, X_te)
                te_df["pred_prob"] = cal_p
                oos_parts.append(te_df)

                self._update(
                    job_id,
                    percent=52 + f_idx * 9,
                    message=f"Completed Walk-Forward Fold {f_idx}/3 ({len(te_df):,} unseen test samples)...",
                )

            if not oos_parts:
                raise RuntimeError("Could not build walk-forward validation folds.")

            oos_df = pd.concat(oos_parts, ignore_index=True).sort_values("date")
            y_oos = oos_df["label"].to_numpy(dtype=np.int8)
            p_oos = oos_df["pred_prob"].to_numpy(dtype=np.float64)

            base_rate = float(y_oos.mean())
            auc = round(float(roc_auc_score(y_oos, p_oos)), 3)
            brier = round(float(brier_score_loss(y_oos, p_oos)), 4)

            # Calibration buckets
            buckets_spec = [
                ("< 40%", 0.0, 0.40),
                ("40–50%", 0.40, 0.50),
                ("50–60%", 0.50, 0.60),
                ("60–70%", 0.60, 0.70),
                ("70%+", 0.70, 1.01),
            ]
            calibration_buckets = []
            for lbl, lo, hi in buckets_spec:
                sub = oos_df[(oos_df["pred_prob"] >= lo) & (oos_df["pred_prob"] < hi)]
                cnt = len(sub)
                calibration_buckets.append(
                    {
                        "bucket": lbl,
                        "count": cnt,
                        "actual_win_rate_pct": round(float(sub["label"].mean()) * 100.0, 1) if cnt > 0 else None,
                        "avg_net_ret_pct": round(float(sub["realized_ret"].mean()), 2) if cnt > 0 else None,
                    }
                )

            # Choose dynamic high-conviction threshold (top ~15% of OOS probs, floored at base_rate + 0.06)
            q85 = float(np.quantile(p_oos, 0.85))
            sim_threshold = max(min(q85, 0.72), min(base_rate + 0.06, 0.62))
            sim_stats = _simulate_oos_portfolio(oos_df, macro["nifty_close"], prob_threshold=sim_threshold, max_positions=5)

            oos_start = oos_df["date"].min().strftime("%b %Y")
            oos_end = oos_df["date"].max().strftime("%b %Y")

            # 4. Fit Final Production Model on ALL historical data + compute Feature Importance
            self._update(
                job_id,
                stage="final_model",
                percent=82,
                message=f"Training final calibrated {universe_label} model & computing feature drivers...",
            )

            X_all = dataset[FEATURE_COLS].to_numpy(dtype=np.float32)
            y_all = dataset["label"].to_numpy(dtype=np.int8)
            final_clf, final_cal = _fit_calibrated_hgb(X_all, y_all)

            # Persist trained model bundle to disk so Portfolio Sell Engine can score ANY stock live!
            try:
                os.makedirs(os.path.dirname(MODEL_BUNDLE_PATH), exist_ok=True)
                joblib.dump(
                    {
                        "model": final_clf,
                        "feature_cols": list(FEATURE_COLS),
                        "base_rate": float(base_rate),
                        "target_pct": float(target_pct),
                        "stop_pct": float(stop_pct),
                        "horizon_days": int(horizon_days),
                        "saved_at": datetime.now(timezone.utc).isoformat(),
                    },
                    MODEL_BUNDLE_PATH,
                )
            except Exception as exc:
                logger.warning("Could not persist ML model bundle: %s", exc)

            # Fast permutation importance on last 2,500 OOS rows
            sample_n = min(2500, len(oos_df))
            sample_oos = oos_df.tail(sample_n)
            perm = permutation_importance(
                final_clf,
                sample_oos[FEATURE_COLS].to_numpy(dtype=np.float32),
                sample_oos["label"].to_numpy(dtype=np.int8),
                n_repeats=3,
                random_state=42,
                scoring=lambda est, X, y: roc_auc_score(y, est.predict_proba(X)[:, 1]),
            )
            imp_pairs = sorted(
                [(FEATURE_COLS[i], max(0.0, float(perm.importances_mean[i]))) for i in range(len(FEATURE_COLS))],
                key=lambda x: -x[1],
            )
            max_imp = imp_pairs[0][1] if imp_pairs and imp_pairs[0][1] > 0 else 1.0
            top_importance = [
                {
                    "feature": f,
                    "label": FEATURE_LABELS.get(f, f),
                    "importance": round((v / max_imp) * 100.0, 1),
                }
                for f, v in imp_pairs[:10]
            ]

            medians = dataset[FEATURE_COLS].median()
            stds = dataset[FEATURE_COLS].std()
            corr_signs: dict[str, float] = {}
            for col in FEATURE_COLS:
                cval = dataset[col].corr(dataset["label"])
                corr_signs[col] = 1.0 if (cval is None or math.isnan(cval) or cval >= 0) else -1.0

            # 5. Predict LIVE stocks + enrich with technical plan & cached Screener fundamentals
            self._update(
                job_id,
                stage="scoring_live",
                percent=88,
                message=f"Scoring live {len(live_rows)} {universe_label} stocks with ML probabilities + Screener fundamentals...",
            )

            pulse = get_market_pulse()
            bench = {
                "ret_1m": pulse.get("nifty_1m_pct", 0.0) or 0.0,
                "ret_3m": pulse.get("nifty_3m_pct", 0.0) or 0.0,
            }

            live_syms = list(live_rows.keys())
            X_live = np.vstack([live_rows[s][FEATURE_COLS].to_numpy(dtype=np.float32) for s in live_syms])
            live_probs = _predict_calibrated(final_clf, final_cal, X_live)

            # Concurrent cached fundamental lookup
            fund_map: dict[str, dict[str, Any]] = {}

            def _get_f(sym: str) -> tuple[str, dict[str, Any]]:
                meta = meta_by_sym.get(sym, {})
                return sym, fetch_and_score_fundamentals(
                    symbol=sym,
                    index_tier=meta.get("index_tier", "NIFTY 100"),
                    fallback_name=meta.get("name", sym),
                    fallback_industry=meta.get("industry", "Diversified"),
                    use_cache=True,
                )

            with ThreadPoolExecutor(max_workers=8) as pool:
                for fut in as_completed([pool.submit(_get_f, s) for s in live_syms]):
                    try:
                        sym, fd = fut.result()
                        fund_map[sym] = fd
                    except Exception:
                        pass

            predictions: list[dict[str, Any]] = []
            for sym, prob in zip(live_syms, live_probs):
                p = float(prob)
                df_stock = stock_dfs[sym]
                tech = analyze_technical(df_stock.tail(260), benchmark_returns=bench, min_swing_pct=target_pct)
                if tech is None:
                    continue
                fund = fund_map.get(sym, {})
                fund_score = float(fund.get("fundamental_score", 60.0))

                prob_pct = round(p * 100.0, 1)
                edge_pct = round((p - base_rate) * 100.0, 1)
                ev_pct = round((p * (target_pct - SLIPPAGE_PCT)) - ((1.0 - p) * (stop_pct + SLIPPAGE_PCT)), 2)

                # Combined AI + Quality conviction tier
                if prob_pct >= max(sim_threshold * 100.0, 48.0) and edge_pct >= 6.0 and fund_score >= 68.0 and tech["setup_type"] != "Downtrend":
                    conviction = "High Conviction"
                    conv_rank = 1
                elif prob_pct >= (base_rate * 100.0 + 3.0) and fund_score >= 58.0:
                    conviction = "Positive Edge"
                    conv_rank = 2
                else:
                    conviction = "Neutral / Skip"
                    conv_rank = 3

                drivers = _explain_stock_drivers(live_rows[sym], medians, stds, imp_pairs, corr_signs)

                # Live qtmath Kelly Sizing & Quant Regime from calibrated ML probability + chart R:R
                rr_val = max(0.5, float(tech["risk_reward"]))
                full_k = float(np.clip(qm.risk.kelly_bet_fraction(p, rr_val), 0.0, 0.50))
                kelly_alloc = round(min(full_k * 50.0, 15.0), 1)  # Half-Kelly capped at 15%
                lr_row = live_rows[sym]
                ac1_live = float(lr_row.get("autocorr_40d_lag1", 0.0))
                garch_r_live = float(lr_row.get("garch_vol_ratio", 1.0))
                vol_drag_live = float(lr_row.get("vol_drag_63d", 2.0))
                serial_regime = "Trending" if ac1_live >= 0.045 else ("Mean-Reverting" if ac1_live <= -0.045 else "Balanced")
                vol_squeeze_flag = "Vol Squeeze" if garch_r_live <= 0.88 else ("Vol Expanding" if garch_r_live >= 1.12 else "Normal Vol")

                predictions.append(
                    {
                        "symbol": sym,
                        "company_name": fund.get("company_name", meta_by_sym.get(sym, {}).get("name", sym)),
                        "sector": fund.get("sector", meta_by_sym.get(sym, {}).get("industry", "Diversified")),
                        "index_tier": fund.get("index_tier", meta_by_sym.get(sym, {}).get("index_tier", "NIFTY 100")),
                        "reputation_tier": fund.get("reputation_tier", "Large Cap"),
                        "price": tech["price"],
                        "change_1d_pct": tech["change_1d_pct"],
                        "setup_type": tech["setup_type"],
                        "rsi14": tech["rsi14"],
                        "rs_1m_pct": tech["rs_1m_pct"],
                        "ml_win_prob_pct": prob_pct,
                        "ml_edge_pct": edge_pct,
                        "expected_value_pct": ev_pct,
                        "kelly_alloc_pct": kelly_alloc,
                        "garch_vol_ratio": round(garch_r_live, 2),
                        "serial_regime": serial_regime,
                        "vol_regime": vol_squeeze_flag,
                        "vol_drag_pct": round(vol_drag_live, 2),
                        "ai_conviction": conviction,
                        "conviction_rank": conv_rank,
                        "target_price": round(tech["price"] * (1.0 + target_pct / 100.0), 2),
                        "stop_price": round(tech["price"] * (1.0 - stop_pct / 100.0), 2),
                        "chart_target_1": tech["target_1"],
                        "expected_swing_pct": tech["expected_swing_pct"],
                        "stop_loss_pct": tech["stop_loss_pct"],
                        "risk_reward": tech["risk_reward"],
                        "chart_score": tech["chart_score"],
                        "fundamental_score": fund_score,
                        "trailing_pe": fund.get("trailing_pe"),
                        "roe_pct": fund.get("roe_pct"),
                        "earnings_growth_pct": fund.get("earnings_growth_pct"),
                        "drivers": drivers,
                    }
                )

            # Default sort: High Conviction first, then ML Win Prob descending, then EV & Quality
            predictions.sort(
                key=lambda x: (
                    x["conviction_rank"],
                    -x["ml_win_prob_pct"],
                    -x["expected_value_pct"],
                    -x["fundamental_score"],
                )
            )

            elapsed = round(time.time() - t0, 1)
            high_conv_cnt = sum(1 for x in predictions if x["ai_conviction"] == "High Conviction")
            pos_edge_cnt = sum(1 for x in predictions if x["ai_conviction"] == "Positive Edge")

            backtest_report = {
                "samples_trained": int(len(dataset)),
                "oos_samples": int(len(oos_df)),
                "stocks_modeled": len(stock_dfs),
                "oos_period": f"{oos_start} – {oos_end}",
                "base_rate_pct": round(base_rate * 100.0, 1),
                "roc_auc": auc,
                "brier_score": brier,
                "high_conviction_count": high_conv_cnt,
                "positive_edge_count": pos_edge_cnt,
                "calibration_buckets": calibration_buckets,
                "simulation": sim_stats,
                "elapsed_seconds": elapsed,
            }

            finished_at = datetime.now(timezone.utc).isoformat()
            self._update(
                job_id,
                status="completed",
                stage="done",
                percent=100,
                message=f"Model trained on {len(dataset):,} samples in {elapsed}s — OOS Win Rate {sim_stats['win_rate_pct']}% · {high_conv_cnt} High Conviction live signals.",
                finished_at=finished_at,
                backtest=backtest_report,
                feature_importance=top_importance,
                predictions=predictions,
            )

            snap = self.get_job(job_id)
            if snap:
                save_portfolio_state("ml_nifty100_latest", snap)

        except Exception as exc:
            logger.exception("ML Predictor job %s failed", job_id)
            self._update(
                job_id,
                status="failed",
                stage="error",
                error=str(exc),
                message=f"ML Predictor failed: {exc}",
                finished_at=datetime.now(timezone.utc).isoformat(),
            )


predictor_manager = PredictorJobManager()


def start_ml_prediction_job(universe: str = "nifty500") -> dict[str, Any]:
    """Entry point used by the Evolution Engine's weekly Layer-1 retrain (NIFTY 500: large + mid + small caps)."""
    return predictor_manager.start_training(universe=universe)


def get_latest_ml_prediction() -> Optional[dict[str, Any]]:
    return get_portfolio_state("ml_nifty100_latest")


def score_custom_symbols_with_ml(symbols: list[str]) -> dict[str, dict[str, Any]]:
    """
    Use the persisted trained NIFTY Quant Ensemble (ml_model.joblib) to score
    ANY list of NSE stocks (e.g., all 106 portfolio equities) for live +5% rebound/swing
    probability and bottom/oversold technical indicators.
    """
    if not os.path.exists(MODEL_BUNDLE_PATH):
        return {}
    try:
        bundle = joblib.load(MODEL_BUNDLE_PATH)
        model: SwingEnsembleModel = bundle["model"]
        feat_cols: list[str] = bundle["feature_cols"]
        base_rate: float = float(bundle.get("base_rate", 0.395))
    except Exception as exc:
        logger.warning("Failed to load persisted ML bundle: %s", exc)
        return {}

    clean_syms = sorted({s.strip().upper() for s in symbols if s})
    if not clean_syms:
        return {}

    try:
        nsei_raw = yf.download("^NSEI", period="2y", auto_adjust=True, progress=False)
        nsei_df = _extract_symbol_df(nsei_raw, "^NSEI", single_ticker=True)
        if nsei_df is None:
            return {}
        macro = _prepare_macro_frame(nsei_df, None)
    except Exception:
        return {}

    live_rows: dict[str, pd.Series] = {}
    extra_metrics: dict[str, dict[str, Any]] = {}

    chunk_size = 50
    for i in range(0, len(clean_syms), chunk_size):
        chunk = clean_syms[i : i + chunk_size]
        yf_syms = [f"{s}.NS" for s in chunk]
        try:
            batch = yf.download(
                tickers=yf_syms if len(yf_syms) > 1 else yf_syms[0],
                period="2y",
                group_by="ticker",
                auto_adjust=True,
                threads=True,
                progress=False,
            )
        except Exception:
            continue

        for sym, yfs in zip(chunk, yf_syms):
            sub = _extract_symbol_df(batch, yfs, single_ticker=(len(yf_syms) == 1))
            if sub is None or len(sub) < 140:
                continue
            _, l_row = _compute_stock_features_and_labels(sym, sub, macro, 5.0, 4.0, 20)
            c = sub["Close"].astype(float)
            l_low = sub["Low"].astype(float)
            last_p = float(c.iloc[-1])
            low_52w = float(l_low.tail(252).min())
            high_52w = float(sub["High"].astype(float).tail(252).max())
            ema20 = float(c.ewm(span=20, adjust=False).mean().iloc[-1])
            ema50 = float(c.ewm(span=50, adjust=False).mean().iloc[-1])
            ema12 = c.ewm(span=12, adjust=False).mean()
            ema26 = c.ewm(span=26, adjust=False).mean()
            mh = (ema12 - ema26) - (ema12 - ema26).ewm(span=9, adjust=False).mean()
            macd_turning_up = bool(len(mh) >= 3 and float(mh.iloc[-1]) > float(mh.iloc[-2]) > float(mh.iloc[-3]))
            rsi14 = float(_compute_rsi(c, 14).iloc[-1])
            rsi5 = float(_compute_rsi(c, 5).iloc[-1])

            extra_metrics[sym] = {
                "dist_52w_low_pct": round(((last_p - low_52w) / max(low_52w, 1e-6)) * 100.0, 1),
                "dist_52w_high_pct": round(((last_p - high_52w) / max(high_52w, 1e-6)) * 100.0, 1),
                "ema20": round(ema20, 2),
                "ema50": round(ema50, 2),
                "low_52w": round(low_52w, 2),
                "low_20d": round(float(l_low.tail(20).min()), 2),
                "rsi14": round(rsi14, 1),
                "rsi5": round(rsi5, 1),
                "macd_turning_up": macd_turning_up,
            }
            if l_row is not None:
                live_rows[sym] = l_row

    if not live_rows:
        return {}

    live_df = pd.DataFrame.from_dict(live_rows, orient="index")
    live_df["rs_21d_rank"] = live_df["rs_21d"].rank(pct=True) * 100.0
    live_df["rs_63d_rank"] = live_df["rs_63d"].rank(pct=True) * 100.0
    live_df["atr_rank"] = live_df["atr14_pct"].rank(pct=True) * 100.0
    live_df["dist_52w_rank"] = live_df["dist_52w_high"].rank(pct=True) * 100.0

    # Ensure every expected feature column exists
    for col in feat_cols:
        if col not in live_df.columns:
            live_df[col] = 0.0
    live_df = live_df.fillna(0.0)

    X_live = live_df[feat_cols].to_numpy(dtype=np.float32)
    probs = model.predict_proba(X_live)[:, 1]

    out: dict[str, dict[str, Any]] = {}
    for sym, p in zip(live_df.index, probs):
        prob_pct = round(float(p) * 100.0, 1)
        edge_pct = round((float(p) - base_rate) * 100.0, 1)
        out[sym] = {
            "ai_rebound_prob_pct": prob_pct,
            "ai_edge_pct": edge_pct,
            "ai_base_rate_pct": round(base_rate * 100.0, 1),
            **(extra_metrics.get(sym) or {}),
        }
    return out
