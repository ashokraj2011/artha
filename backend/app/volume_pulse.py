"""3-Day Volume Price Pulse Engine — Volume Microstructure + Short-Horizon T+3 Price Band Predictor.

Honest, zero-leakage architecture:
  * Universe: NIFTY 100 + user equity holdings (~140-170 NSE stocks, 2Y daily OHLCV).
  * 18 strictly causal Volume Microstructure & Short-Horizon features computed at day t close:
      - Order-Flow & Money Flow : CLV(1d), CMF(3d, 5d, 10d), Signed RVOL(1d)
      - Volume Regimes          : log-RVOL(1d, 3d vs 20d median), Volume Dry-Up Pullback (VDU),
                                  OBV 5d slope, Price-Volume Divergence (OBV z - Ret z)
      - Institutional Anchors   : 5d & 20d Rolling VWAP distance (ATR-normalized), Amihud impact shock
      - Short-Term Dynamics     : RSI(2), 1d/3d/5d returns, 5d/20d vol compression, 20d high proximity
  * Targets (strictly forward-looking, purged by 3 sessions between train & OOS test):
      - Next-3-session close return: r_3d = Close[t+3] / Close[t] - 1
      - Volatility-normalized return: z_3d = r_3d / sigma_3d  (where sigma_3d = vol_20d * sqrt(3))
      - Binary directional hit: y_up = 1 if r_3d >= +1.5% else 0
  * Models (70% chronological train / 30% newest unseen OOS test, 3-session purge gap):
      - Direction Ensemble : 60% L2 Logistic Regression + 40% Shallow HistGradientBoostingClassifier
      - 3-Day Price Bands  : 3 Quantile HistGradientBoostingRegressors (q10, q50, q90 on z_3d),
                             mapped back to calibrated rupee range [p10, p50, p90] using live GARCH/realized sigma_3d.
  * Live Fusion (inference only, zero leakage):
      - Adds transparent short-horizon nudge from Global Echo (T+1 gap), Fluid Dynamics (Venturi/Peclet),
        and Lead-Lag active dominoes while keeping the base volume OOS model clearly visible.
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import yfinance as yf
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import RobustScaler

from .cache import get_portfolio_state, save_portfolio_state
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

VOLUME_PULSE_CACHE_KEY = "volume_pulse_3d_v1"
VOLUME_PULSE_TTL_SEC = 1800  # 30 min
HORIZON_DAYS = 3
UP_THRESHOLD_PCT = 1.5

FEATURE_COLS: list[str] = [
    "clv_1d",
    "cmf_3d",
    "cmf_5d",
    "cmf_10d",
    "rvol_1d",
    "rvol_3d",
    "signed_rvol_1d",
    "vdu_pullback",
    "vwap5_dist_atr",
    "vwap20_dist_atr",
    "obv_slope_5d",
    "pv_divergence_5d",
    "amihud_shock",
    "rsi2",
    "ret_1d",
    "ret_3d",
    "ret_5d",
    "vol_ratio_5_20",
]

FEATURE_LABELS: dict[str, str] = {
    "clv_1d": "Close-Location Value (Bar Buy Pressure)",
    "cmf_3d": "3D Chaikin Money Flow",
    "cmf_5d": "5D Chaikin Money Flow",
    "cmf_10d": "10D Chaikin Money Flow",
    "rvol_1d": "1D Relative Volume Surge",
    "rvol_3d": "3D Relative Volume Surge",
    "signed_rvol_1d": "Signed Volume Thrust (Dir × RVOL)",
    "vdu_pullback": "Volume Dry-Up Pullback (VDU)",
    "vwap5_dist_atr": "5D VWAP Distance (ATR)",
    "vwap20_dist_atr": "20D VWAP Distance (ATR)",
    "obv_slope_5d": "5D OBV Accumulation Slope",
    "pv_divergence_5d": "OBV vs Price Divergence (5D)",
    "amihud_shock": "Amihud Liquidity Impact Shock",
    "rsi2": "2-Day RSI (Short-Term Stretch)",
    "ret_1d": "1D Return",
    "ret_3d": "3D Return",
    "ret_5d": "5D Return",
    "vol_ratio_5_20": "5D/20D Volatility Compression",
}


def _extract_ohlcv(raw: pd.DataFrame, yf_sym: str) -> Optional[pd.DataFrame]:
    try:
        if isinstance(raw.columns, pd.MultiIndex):
            if yf_sym in raw.columns.get_level_values(0):
                df = raw[yf_sym].copy()
            elif yf_sym in raw.columns.get_level_values(1):
                df = raw.xs(yf_sym, axis=1, level=1).copy()
            else:
                return None
        else:
            df = raw.copy()
        need = ["Open", "High", "Low", "Close", "Volume"]
        if not all(c in df.columns for c in need):
            return None
        df = df[need].apply(pd.to_numeric, errors="coerce").dropna(subset=["Close", "High", "Low"])
        df["Volume"] = df["Volume"].fillna(0.0)
        df = df[df["Close"] > 0]
        return df if len(df) >= 80 else None
    except Exception:
        return None


def _compute_features(df: pd.DataFrame) -> pd.DataFrame:
    c = df["Close"].astype(float)
    h = df["High"].astype(float)
    l = df["Low"].astype(float)
    o = df["Open"].astype(float)
    v = df["Volume"].astype(float).clip(lower=0.0)

    hl = (h - l).replace(0, np.nan)
    clv = (((c - l) - (h - c)) / hl).fillna(0.0).clip(-1.0, 1.0)

    mf_vol = clv * v
    cmf_3 = (mf_vol.rolling(3).sum() / v.rolling(3).sum().replace(0, np.nan)).fillna(0.0).clip(-1.0, 1.0)
    cmf_5 = (mf_vol.rolling(5).sum() / v.rolling(5).sum().replace(0, np.nan)).fillna(0.0).clip(-1.0, 1.0)
    cmf_10 = (mf_vol.rolling(10).sum() / v.rolling(10).sum().replace(0, np.nan)).fillna(0.0).clip(-1.0, 1.0)

    vol_med20 = v.rolling(20).median().replace(0, np.nan)
    rvol_raw = (v / vol_med20).fillna(1.0).clip(0.05, 10.0)
    rvol_1d = np.log1p(rvol_raw)
    rvol_3d = np.log1p((v.rolling(3).mean() / vol_med20).fillna(1.0).clip(0.05, 10.0))

    ret_1 = c.pct_change(1).fillna(0.0).clip(-0.20, 0.20)
    ret_3 = c.pct_change(3).fillna(0.0).clip(-0.35, 0.35)
    ret_5 = c.pct_change(5).fillna(0.0).clip(-0.45, 0.45)

    signed_rvol = (np.sign(ret_1) * (rvol_raw - 1.0)).clip(-5.0, 5.0)

    # Volume Dry-Up Pullback: positive 5D prior thrust, latest 1D mild dip on light volume
    prev_thrust = c.shift(1).pct_change(4).fillna(0.0)
    vdu = np.where((prev_thrust > 0.02) & (ret_1 < 0) & (ret_1 > -0.03) & (rvol_raw < 0.85), (1.0 - rvol_raw) * 2.0, 0.0)
    vdu_s = pd.Series(vdu, index=c.index).clip(0.0, 2.0)

    # True Range / ATR14
    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr14 = tr.rolling(14).mean().replace(0, np.nan)

    # Rolling 5D & 20D VWAP distance in ATR units
    tp = (h + l + c) / 3.0
    vwap5 = ((tp * v).rolling(5).sum() / v.rolling(5).sum().replace(0, np.nan)).fillna(c)
    vwap20 = ((tp * v).rolling(20).sum() / v.rolling(20).sum().replace(0, np.nan)).fillna(c)
    vwap5_dist = ((c - vwap5) / atr14).fillna(0.0).clip(-4.0, 4.0)
    vwap20_dist = ((c - vwap20) / atr14).fillna(0.0).clip(-5.0, 5.0)

    # OBV 5D normalized slope & Price-Volume divergence
    obv = (np.sign(ret_1) * v).cumsum()
    obv_5d = ((obv - obv.shift(5)) / (vol_med20 * 5.0).replace(0, np.nan)).fillna(0.0).clip(-5.0, 5.0)
    ret5_z = (ret_5 / (ret_1.rolling(20).std() * math.sqrt(5)).replace(0, np.nan)).fillna(0.0).clip(-4.0, 4.0)
    pv_div = (obv_5d - ret5_z).clip(-5.0, 5.0)

    # Amihud price-impact shock: (|ret| / rupee_vol) vs 20D median
    rupee_vol = (c * v).replace(0, np.nan)
    amihud = (ret_1.abs() / rupee_vol).replace([np.inf, -np.inf], np.nan)
    amihud_med = amihud.rolling(20).median().replace(0, np.nan)
    amihud_shock = np.log((amihud / amihud_med).clip(0.1, 10.0)).fillna(0.0)

    # RSI(2) short-term mean reversion
    delta = c.diff()
    up2 = delta.clip(lower=0).rolling(2).mean()
    dn2 = (-delta.clip(upper=0)).rolling(2).mean().replace(0, np.nan)
    rsi2 = (100.0 - 100.0 / (1.0 + up2 / dn2)).fillna(50.0) / 100.0  # scaled 0..1

    # Volatility compression & 3-day sigma
    vol_5 = ret_1.rolling(5).std().replace(0, np.nan)
    vol_20 = ret_1.rolling(20).std().replace(0, np.nan)
    vol_ratio = (vol_5 / vol_20).fillna(1.0).clip(0.3, 2.5)
    sigma_3d = (vol_20 * math.sqrt(HORIZON_DAYS)).fillna(0.03).clip(0.008, 0.18)

    out = pd.DataFrame(
        {
            "clv_1d": clv,
            "cmf_3d": cmf_3,
            "cmf_5d": cmf_5,
            "cmf_10d": cmf_10,
            "rvol_1d": rvol_1d,
            "rvol_3d": rvol_3d,
            "signed_rvol_1d": signed_rvol,
            "vdu_pullback": vdu_s,
            "vwap5_dist_atr": vwap5_dist,
            "vwap20_dist_atr": vwap20_dist,
            "obv_slope_5d": obv_5d,
            "pv_divergence_5d": pv_div,
            "amihud_shock": amihud_shock,
            "rsi2": rsi2,
            "ret_1d": ret_1,
            "ret_3d": ret_3,
            "ret_5d": ret_5,
            "vol_ratio_5_20": vol_ratio,
            "_close": c,
            "_rvol_raw": rvol_raw,
            "_sigma_3d": sigma_3d,
            "_high20_dist": (c / h.rolling(20).max().replace(0, np.nan) - 1.0).fillna(0.0),
            "_fwd_3d": c.shift(-HORIZON_DAYS) / c - 1.0,
        },
        index=df.index,
    )
    return out


def _classify_volume_footprint(row: pd.Series) -> tuple[str, str]:
    rvol = float(row["_rvol_raw"])
    ret1 = float(row["ret_1d"]) * 100.0
    ret3 = float(row["ret_3d"]) * 100.0
    clv = float(row["clv_1d"])
    cmf5 = float(row["cmf_5d"])
    vdu = float(row["vdu_pullback"])
    pv_div = float(row["pv_divergence_5d"])
    h20 = float(row["_high20_dist"]) * 100.0

    if rvol >= 1.45 and ret1 >= 1.0 and clv >= 0.40 and h20 >= -3.5:
        return "Breakout Surge", f"{rvol:.1f}× volume closing near high (CLV {clv:+.2f}) near 20D high"
    if vdu >= 0.30:
        return "Dry-Up Pullback", f"Healthy low-volume dip ({rvol:.1f}× vol) after prior upward thrust"
    if rvol >= 1.85 and ret3 >= 5.5 and clv <= 0.15:
        return "Climax Exhaustion", f"{rvol:.1f}× climax volume after +{ret3:.1f}% 3D run — fade risk"
    if rvol >= 1.45 and ret1 <= -1.0 and clv <= -0.35:
        return "Heavy Distribution", f"{rvol:.1f}× selling volume closing near low (CLV {clv:+.2f})"
    if cmf5 >= 0.14 and pv_div >= 0.45:
        return "Stealth Accumulation", f"Strong 5D money flow (CMF {cmf5:+.2f}) & OBV leading price"
    if cmf5 <= -0.14 and pv_div <= -0.45:
        return "Quiet Distribution", f"Negative 5D money flow (CMF {cmf5:+.2f}) lagging price"
    return "Neutral Flow", f"Balanced {rvol:.1f}× relative volume · CMF(5D) {cmf5:+.2f}"


def compute_volume_pulse(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(VOLUME_PULSE_CACHE_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < VOLUME_PULSE_TTL_SEC:
            return cached

    t0 = time.time()
    # Universe: NIFTY 500 (Large + Mid + Small caps) + user equity holdings + Young Niche radar
    from .model_universe import get_model_universe, turnover_cr_from_df, update_liquidity

    holdings = get_portfolio_state("holdings") or []
    owned_syms = {h["symbol"] for h in holdings if isinstance(h, dict) and h.get("asset_type") == "Equity" and h.get("symbol")}
    meta_map = {sym: {"symbol": sym, "name": m["name"], "sector": m["sector"]} for sym, m in get_model_universe().items()}
    omni_items = (get_portfolio_state("omni_ml_latest_v1") or {}).get("items") or []
    for x in omni_items:
        meta_map.setdefault(x["symbol"], {"symbol": x["symbol"], "name": x.get("company_name") or x["symbol"], "sector": x.get("sector") or ""})

    symbols = sorted(set(meta_map.keys()) | owned_syms)
    yf_map = {s: f"{s}.NS" for s in symbols}

    raw = yf.download(
        list(yf_map.values()),
        period="2y",
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )

    frames: list[pd.DataFrame] = []
    latest_rows: dict[str, pd.Series] = {}
    latest_dates: dict[str, str] = {}
    turnover: dict[str, float | None] = {}

    for sym in symbols:
        df = _extract_ohlcv(raw, yf_map[sym])
        if df is None:
            continue
        turnover[sym] = turnover_cr_from_df(df)
        f = _compute_features(df)
        f = f.iloc[25:]  # drop warmup NaNs
        if len(f) < 40:
            continue
        last_row = f.iloc[-1]
        if not np.isfinite(last_row[FEATURE_COLS].to_numpy(dtype=float)).all():
            continue
        latest_rows[sym] = last_row
        latest_dates[sym] = str(f.index[-1].date())

        # Historical labeled rows (strictly rows where T+3 close already happened)
        hist = f.dropna(subset=FEATURE_COLS + ["_fwd_3d"]).copy()
        if len(hist) >= 30:
            hist["symbol"] = sym
            hist["date"] = hist.index.strftime("%Y-%m-%d")
            frames.append(hist)

    if not frames or not latest_rows:
        raise RuntimeError("Insufficient OHLCV history to compute 3-Day Volume Price Pulse")
    try:
        update_liquidity(turnover)
    except Exception as exc:
        logger.warning("Volume Pulse: liquidity update skipped: %s", exc)

    panel = pd.concat(frames, ignore_index=True)
    panel = panel.sort_values("date").reset_index(drop=True)

    # Strict chronological split (70% train / 30% newest unseen OOS dates, 3-session purge gap!)
    all_dates = sorted(panel["date"].unique())
    cut_idx = int(len(all_dates) * 0.70)
    train_end = all_dates[max(0, cut_idx - HORIZON_DAYS - 1)]
    test_start = all_dates[min(len(all_dates) - 1, cut_idx)]

    tr = panel[panel["date"] <= train_end]
    te = panel[panel["date"] >= test_start]

    X_tr = tr[FEATURE_COLS].to_numpy(dtype=float)
    y_ret_tr = tr["_fwd_3d"].to_numpy(dtype=float)
    sig_tr = tr["_sigma_3d"].to_numpy(dtype=float)
    y_z_tr = np.clip(y_ret_tr / sig_tr, -4.0, 4.0)
    y_up_tr = (y_ret_tr >= UP_THRESHOLD_PCT / 100.0).astype(int)
    y_pos_tr = (y_ret_tr > 0.0).astype(int)

    X_te = te[FEATURE_COLS].to_numpy(dtype=float)
    y_ret_te = te["_fwd_3d"].to_numpy(dtype=float)
    sig_te = te["_sigma_3d"].to_numpy(dtype=float)
    y_up_te = (y_ret_te >= UP_THRESHOLD_PCT / 100.0).astype(int)
    y_pos_te = (y_ret_te > 0.0).astype(int)

    # Direction Ensemble (60% L2 Logistic + 40% Shallow HistGBDT)
    def _make_clf():
        lr = Pipeline([("sc", RobustScaler()), ("clf", LogisticRegression(C=0.04, max_iter=400, random_state=42))])
        gb = HistGradientBoostingClassifier(
            max_iter=90, max_depth=3, learning_rate=0.04, min_samples_leaf=140,
            l2_regularization=5.0, random_state=42,
        )
        return lr, gb

    def _make_qreg(q: float):
        return HistGradientBoostingRegressor(
            loss="quantile", quantile=q, max_iter=85, max_depth=3,
            learning_rate=0.04, min_samples_leaf=160, l2_regularization=5.0, random_state=42,
        )

    # Fit on TRAIN -> evaluate strictly OOS on TEST
    lr_up, gb_up = _make_clf()
    lr_up.fit(X_tr, y_up_tr)
    gb_up.fit(X_tr, y_up_tr)
    p_up_te = 0.60 * lr_up.predict_proba(X_te)[:, 1] + 0.40 * gb_up.predict_proba(X_te)[:, 1]

    lr_pos, gb_pos = _make_clf()
    lr_pos.fit(X_tr, y_pos_tr)
    gb_pos.fit(X_tr, y_pos_tr)
    p_pos_te = 0.60 * lr_pos.predict_proba(X_te)[:, 1] + 0.40 * gb_pos.predict_proba(X_te)[:, 1]

    q10_m, q50_m, q90_m = _make_qreg(0.10), _make_qreg(0.50), _make_qreg(0.90)
    q10_m.fit(X_tr, y_z_tr)
    q50_m.fit(X_tr, y_z_tr)
    q90_m.fit(X_tr, y_z_tr)

    pred_lo_te = q10_m.predict(X_te) * sig_te
    pred_mid_te = q50_m.predict(X_te) * sig_te
    pred_hi_te = q90_m.predict(X_te) * sig_te

    # Honest OOS metrics
    oos_auc_up = round(float(roc_auc_score(y_up_te, p_up_te)), 3)
    oos_auc_pos = round(float(roc_auc_score(y_pos_te, p_pos_te)), 3)
    ic_val, _ = spearmanr(pred_mid_te, y_ret_te)
    oos_ic = round(float(ic_val) if np.isfinite(ic_val) else 0.0, 4)

    q90_cut = np.percentile(p_up_te, 90)
    q10_cut = np.percentile(p_up_te, 10)
    top_dec_ret = round(float(np.mean(y_ret_te[p_up_te >= q90_cut]) * 100.0), 2)
    bot_dec_ret = round(float(np.mean(y_ret_te[p_up_te <= q10_cut]) * 100.0), 2)
    top_dec_hit = round(float(np.mean(y_up_te[p_up_te >= q90_cut]) * 100.0), 1)
    base_up_rate = round(float(np.mean(y_up_te) * 100.0), 1)
    band_cov = round(float(np.mean((y_ret_te >= pred_lo_te) & (y_ret_te <= pred_hi_te)) * 100.0), 1)

    # Top feature drivers from L2 logistic absolute standardized weights
    coefs = lr_up.named_steps["clf"].coef_[0]
    top_feats = sorted(
        [{"feature": f, "label": FEATURE_LABELS[f], "coef": round(float(w), 3)} for f, w in zip(FEATURE_COLS, coefs)],
        key=lambda x: -abs(x["coef"]),
    )[:8]

    # Refit on ALL labeled history for live inference (standard walk-forward production refit)
    X_all = panel[FEATURE_COLS].to_numpy(dtype=float)
    y_ret_all = panel["_fwd_3d"].to_numpy(dtype=float)
    sig_all = panel["_sigma_3d"].to_numpy(dtype=float)
    y_z_all = np.clip(y_ret_all / sig_all, -4.0, 4.0)
    y_up_all = (y_ret_all >= UP_THRESHOLD_PCT / 100.0).astype(int)
    y_pos_all = (y_ret_all > 0.0).astype(int)

    lr_up_f, gb_up_f = _make_clf()
    lr_up_f.fit(X_all, y_up_all)
    gb_up_f.fit(X_all, y_up_all)

    lr_pos_f, gb_pos_f = _make_clf()
    lr_pos_f.fit(X_all, y_pos_all)
    gb_pos_f.fit(X_all, y_pos_all)

    q10_f, q50_f, q90_f = _make_qreg(0.10), _make_qreg(0.50), _make_qreg(0.90)
    q10_f.fit(X_all, y_z_all)
    q50_f.fit(X_all, y_z_all)
    q90_f.fit(X_all, y_z_all)

    # Pull live short-horizon Artha context for transparent fusion
    echo_map = {x["symbol"]: x for x in ((get_portfolio_state("global_echo_v1") or {}).get("all_stocks") or [])}
    fluid_map = {x["symbol"]: x for x in ((get_portfolio_state("fluid_dynamics_v1") or {}).get("stocks") or [])}
    sde_map = {x["symbol"]: x for x in ((get_portfolio_state("sde_lab_v1") or {}).get("stocks") or [])}
    ll_map: dict[str, dict[str, Any]] = {}
    for e in (get_portfolio_state("lead_lag_echo_v1") or {}).get("live_dominoes") or []:
        if e.get("unpriced_now") and e.get("oos_verified") and e["follower"] not in ll_map:
            ll_map[e["follower"]] = e

    # Score every live stock
    live_syms = sorted(latest_rows.keys())
    X_live = np.array([latest_rows[s][FEATURE_COLS].to_numpy(dtype=float) for s in live_syms], dtype=float)
    p_up_live = 0.60 * lr_up_f.predict_proba(X_live)[:, 1] + 0.40 * gb_up_f.predict_proba(X_live)[:, 1]
    p_pos_live = 0.60 * lr_pos_f.predict_proba(X_live)[:, 1] + 0.40 * gb_pos_f.predict_proba(X_live)[:, 1]
    z10_live = q10_f.predict(X_live)
    z50_live = q50_f.predict(X_live)
    z90_live = q90_f.predict(X_live)

    stocks_out: list[dict[str, Any]] = []
    footprint_counts: dict[str, int] = {}

    for i, sym in enumerate(live_syms):
        row = latest_rows[sym]
        px = float(row["_close"])
        # Blend realized 3D sigma with SDE GARCH vol when available
        sig_3d = float(row["_sigma_3d"])
        sde_row = sde_map.get(sym)
        if sde_row and sde_row.get("vol_now_pct"):
            garch_3d = (float(sde_row["vol_now_pct"]) / 100.0) * math.sqrt(HORIZON_DAYS / 252.0)
            sig_3d = 0.5 * sig_3d + 0.5 * garch_3d

        # Ensure monotonic quantiles
        z_lo, z_md, z_hi = sorted([float(z10_live[i]), float(z50_live[i]), float(z90_live[i])])
        base_mid_pct = z_md * sig_3d * 100.0
        base_lo_pct = z_lo * sig_3d * 100.0
        base_hi_pct = z_hi * sig_3d * 100.0

        # Transparent short-horizon fusion nudge (capped +/- 0.8% on median)
        fusion_nudge_pct = 0.0
        fusion_notes: list[str] = []

        ec = echo_map.get(sym)
        if ec and ec.get("predicted_gap_pct") is not None and (ec.get("oos_sign_hit_pct") or 0) >= 55:
            g_pct = float(ec["predicted_gap_pct"])
            # Gap-ups partially mean-revert; moderate cues carry ~35% into 3D close
            nudge = max(-0.45, min(0.45, g_pct * 0.35))
            fusion_nudge_pct += nudge
            if abs(g_pct) >= 0.4:
                fusion_notes.append(f"Global Echo {g_pct:+.1f}%")

        fl = fluid_map.get(sym)
        if fl:
            if fl.get("fluid_verdict") in ("Venturi Breakout", "Laminar Current"):
                fusion_nudge_pct += 0.25
                fusion_notes.append(fl["fluid_verdict"])
            elif fl.get("fluid_verdict") in ("Free-Fall", "Laminar Downtrend"):
                fusion_nudge_pct -= 0.30
                fusion_notes.append(fl["fluid_verdict"])

        ll = ll_map.get(sym)
        if ll:
            fusion_nudge_pct += 0.30
            fusion_notes.append(f"Echo from {ll['leader']}")

        fusion_nudge_pct = max(-0.80, min(0.80, fusion_nudge_pct))

        mid_pct = round(base_mid_pct + fusion_nudge_pct, 2)
        lo_pct = round(base_lo_pct + fusion_nudge_pct * 0.5, 2)
        hi_pct = round(base_hi_pct + fusion_nudge_pct * 0.5, 2)

        pred_lo = round(px * (1.0 + lo_pct / 100.0), 2)
        pred_mid = round(px * (1.0 + mid_pct / 100.0), 2)
        pred_hi = round(px * (1.0 + hi_pct / 100.0), 2)

        # Adjusted P(Up >= 1.5%)
        p_up = float(p_up_live[i]) * 100.0 + fusion_nudge_pct * 4.5
        p_up = round(max(5.0, min(90.0, p_up)), 1)
        p_pos = round(max(10.0, min(92.0, float(p_pos_live[i]) * 100.0 + fusion_nudge_pct * 5.0)), 1)

        footprint, fp_reason = _classify_volume_footprint(row)
        footprint_counts[footprint] = footprint_counts.get(footprint, 0) + 1

        # Actionable 3-day signal tag (calibrated relative to OOS base rate ~30%)
        bull_cutoff = max(33.5, base_up_rate + 3.5)
        if p_up >= bull_cutoff and mid_pct >= 0.35 and footprint not in ("Climax Exhaustion", "Heavy Distribution"):
            signal = "Bullish 3D Pulse"
        elif mid_pct <= -0.35 or p_up <= max(20.0, base_up_rate - 6.0) or footprint in ("Climax Exhaustion", "Heavy Distribution"):
            signal = "Fade / Caution"
        else:
            signal = "Neutral 3D"

        m = meta_map.get(sym) or {}
        stocks_out.append({
            "symbol": sym,
            "name": m.get("name") or sym,
            "sector": m.get("sector") or "",
            "owned": sym in owned_syms,
            "as_of": latest_dates[sym],
            "price": round(px, 2),
            "pred_3d_low": pred_lo,
            "pred_3d_mid": pred_mid,
            "pred_3d_high": pred_hi,
            "pred_3d_low_pct": lo_pct,
            "pred_3d_mid_pct": mid_pct,
            "pred_3d_high_pct": hi_pct,
            "p_up_1_5_pct": p_up,
            "p_positive_pct": p_pos,
            "signal": signal,
            "footprint": footprint,
            "footprint_reason": fp_reason,
            "rvol_1d": round(float(row["_rvol_raw"]), 2),
            "cmf_5d": round(float(row["cmf_5d"]), 2),
            "clv_1d": round(float(row["clv_1d"]), 2),
            "vwap5_dist_atr": round(float(row["vwap5_dist_atr"]), 2),
            "rsi2": round(float(row["rsi2"]) * 100.0, 1),
            "vdu_pullback": round(float(row["vdu_pullback"]), 2),
            "fusion_nudge_pct": round(fusion_nudge_pct, 2),
            "fusion_notes": fusion_notes,
            "stop_3d": round(px * (1.0 - max(0.018, sig_3d * 0.9)), 2),
            "target_3d": round(px * (1.0 + max(0.022, sig_3d * 1.15)), 2),
        })

    stocks_out.sort(key=lambda x: (x["p_up_1_5_pct"] + x["pred_3d_mid_pct"] * 6.0), reverse=True)

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 2),
        "horizon_days": HORIZON_DAYS,
        "up_threshold_pct": UP_THRESHOLD_PCT,
        "stocks_modeled": len(stocks_out),
        "oos_validation": {
            "train_rows": int(len(tr)),
            "test_rows": int(len(te)),
            "train_end": train_end,
            "test_start": test_start,
            "purge_days": HORIZON_DAYS,
            "oos_auc_up_1_5": oos_auc_up,
            "oos_auc_positive": oos_auc_pos,
            "oos_spearman_ic": oos_ic,
            "top_decile_avg_3d_pct": top_dec_ret,
            "bottom_decile_avg_3d_pct": bot_dec_ret,
            "decile_spread_pct": round(top_dec_ret - bot_dec_ret, 2),
            "top_decile_hit_pct": top_dec_hit,
            "base_up_rate_pct": base_up_rate,
            "band_p10_p90_coverage_pct": band_cov,
            "honest_verdict": (
                f"Positive OOS edge: top decile averaged {top_dec_ret:+.2f}% vs bottom {bot_dec_ret:+.2f}% over 3d (spread {top_dec_ret - bot_dec_ret:+.2f}%, IC {oos_ic:+.3f}, {band_cov:.0f}% actual prices inside p10–p90 band)."
                if (top_dec_ret - bot_dec_ret) > 0.15
                else f"Modest OOS edge (spread {top_dec_ret - bot_dec_ret:+.2f}%, IC {oos_ic:+.3f}) — use as a confirmation & timing filter alongside Committee/Omni-ML, not standalone."
            ),
        },
        "top_features": top_feats,
        "footprint_counts": footprint_counts,
        "top_bullish": [s for s in stocks_out if s["signal"] == "Bullish 3D Pulse"][:15],
        "top_caution": sorted([s for s in stocks_out if s["signal"] == "Fade / Caution"], key=lambda x: x["pred_3d_mid_pct"])[:12],
        "holdings_pulse": [s for s in stocks_out if s["owned"]],
        "stocks": stocks_out,
    }
    save_portfolio_state(VOLUME_PULSE_CACHE_KEY, result)
    return result
