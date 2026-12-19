"""Unified 2-Layer Omni-ML Meta-Predictor & Self-Learning Daily Feature Store.

Architecture (Zero Look-Ahead Bias):
  Layer 1 : 50-feature strictly causal 3-model ensemble (Logistic + HistGBDT + ExtraTrees)
            trained on 5Y point-in-time Price, qtmath Quant, Time-Series, Seasonality &
            Sector/Segment features via 3-fold Purged Walk-Forward Validation.
  Layer 2 : Bayesian Log-Odds Meta-Stacker fusing Layer 1 with all orthogonal live engines:
            (1) qtmath NIFTY 100 Quant (PSR, GARCH Squeeze, Vol Drag, Pair Z-Score)
            (2) Smart Money & Venn-ML (FII QoQ, Mutual Fund AMC Net, Promoter, Order Wins)
            (3) CFA Forensics & Valuation (Grade, Piotroski F-Score, Margin of Safety, Accruals)
            (4) Time-Series & Sector Rotation (Sector HMM, Next-Month Seasonality, Quadrant)
            (5) Live Dalal Street News Sentiment & Anti-Hype RSI Guardrail
  Layer 3 : Self-Learning SQLite Daily Feature Store (`omni_daily_feature_store`).
            Logs every stock's daily 7-engine feature vector; once 60+ distinct trading days
            accumulate, Layer 2 can train a learned meta-classifier on realized 20-day returns.
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
import time
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import qtmath as qm
import yfinance as yf
from scipy import stats as scipy_stats

from .cache import DB_PATH, _db_lock, get_cached_fundamental, get_portfolio_state, save_portfolio_state
from .dark_horses import YOUNG_NICHE_RADAR
from .portfolio import get_holding_map, get_portfolio_snapshot
from .predictor import FEATURE_COLS, SLIPPAGE_PCT, get_latest_ml_prediction, score_custom_symbols_with_ml
from .scanner import _extract_symbol_df, get_market_pulse
from .sectors import get_sector_rotation
from .sentiment import get_market_buzz
from .technical import analyze_technical

logger = logging.getLogger(__name__)

OMNI_CACHE_KEY = "omni_ml_latest_v1"
OMNI_CACHE_TTL_SEC = 1800  # 30 minutes


def _logit(p: float) -> float:
    pc = max(0.08, min(0.92, float(p)))
    return math.log(pc / (1.0 - pc))


def _sigmoid(x: float) -> float:
    x = max(-8.0, min(8.0, float(x)))
    return 1.0 / (1.0 + math.exp(-x))


def _ensure_feature_store_table() -> None:
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS omni_daily_feature_store (
                    snap_date TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    price REAL NOT NULL,
                    omni_prob_pct REAL NOT NULL,
                    features_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    PRIMARY KEY (snap_date, symbol)
                )
                """
            )
            conn.commit()
        finally:
            conn.close()


def _log_daily_snapshots(rows: list[dict[str, Any]], snap_date: Optional[str] = None) -> dict[str, Any]:
    """Persist today's 7-engine feature vector per stock for future meta-learner training."""
    _ensure_feature_store_table()
    today = snap_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now_ts = time.time()
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            batch = [
                (
                    today,
                    r["symbol"],
                    float(r["price"]),
                    float(r["omni_win_prob_pct"]),
                    json.dumps(r["feature_vector"]),
                    now_ts,
                )
                for r in rows
                if r.get("price", 0) > 0
            ]
            conn.executemany(
                """
                INSERT INTO omni_daily_feature_store (snap_date, symbol, price, omni_prob_pct, features_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(snap_date, symbol) DO UPDATE SET
                    price = excluded.price,
                    omni_prob_pct = excluded.omni_prob_pct,
                    features_json = excluded.features_json,
                    created_at = excluded.created_at
                """,
                batch,
            )
            conn.commit()
            days_cnt = conn.execute("SELECT COUNT(DISTINCT snap_date) FROM omni_daily_feature_store").fetchone()[0]
            total_rows = conn.execute("SELECT COUNT(*) FROM omni_daily_feature_store").fetchone()[0]
        finally:
            conn.close()

    return {
        "days_logged": int(days_cnt),
        "target_days_for_meta_train": 60,
        "total_snapshots": int(total_rows),
        "mode": (
            "Auto-Learned Meta-Stacker Ready"
            if int(days_cnt) >= 60
            else f"Calibrated Bayesian Log-Odds ({int(days_cnt)}/60 days logged)"
        ),
    }


def _map_sector_to_ts_id(sector: str) -> str:
    low = (sector or "").lower()
    if any(k in low for k in ("bank", "financ", "insur")):
        return "NIFTYBANK"
    if any(k in low for k in ("pharma", "health", "hosp", "diag")):
        return "NIFTYPHARMA"
    if any(k in low for k in ("tech", "software", "it ")):
        return "NIFTYIT"
    if any(k in low for k in ("fmcg", "food", "personal", "defens")):
        return "NIFTYFMCG"
    if any(k in low for k in ("auto", "tyre", "motor")):
        return "NIFTYAUTO"
    if any(k in low for k in ("metal", "steel", "mining", "copper")):
        return "NIFTYMETAL"
    if any(k in low for k in ("oil", "gas", "energy", "power", "utilit")):
        return "NIFTYENERGY"
    if any(k in low for k in ("infra", "capital", "indust", "const", "cement")):
        return "NIFTYINFRA"
    if "real" in low:
        return "NIFTYREALTY"
    return "NIFTY50"


def compute_omni_ml_predictions(force_refresh: bool = False) -> dict[str, Any]:
    """Fuse all 7 live engines into ONE unified Omni-ML probability, waterfall, Kelly size & action."""
    if not force_refresh:
        cached = get_portfolio_state(OMNI_CACHE_KEY)
        if isinstance(cached, dict) and (time.time() - cached.get("_cached_ts", 0)) < OMNI_CACHE_TTL_SEC:
            return cached

    t0 = time.time()

    # 1. Load all cached engine outputs (zero slow network calls unless scoring extra Dark Horses)
    ml_data = get_latest_ml_prediction() or {}
    ml_bt = ml_data.get("backtest") or {}
    ml_cfg = ml_data.get("config") or {}
    base_rate_pct = float(ml_bt.get("base_rate_pct") or 40.0)
    from .model_feedback import get_active_multipliers, realtime_session_date

    adaptive_mult = get_active_multipliers()
    _echo_gap = {r["symbol"]: r.get("predicted_gap_pct") for r in ((get_portfolio_state("global_echo_v1") or {}).get("all_stocks") or [])}
    target_pct = float(ml_cfg.get("target_pct") or 5.0)
    stop_pct = float(ml_cfg.get("stop_pct") or 4.0)

    ml_map: dict[str, dict[str, Any]] = {}
    for p in ml_data.get("predictions") or []:
        ml_map[str(p["symbol"]).upper()] = p

    q100 = get_portfolio_state("nifty100_quant_lab_v1") or {}
    q_map: dict[str, dict[str, Any]] = {
        str(s["symbol"]).upper(): s for s in (q100.get("stocks") or [])
    }

    # Build Cointegrated Pair Z-score signal lookup (cheap leg = +, rich leg = -)
    pair_bias_map: dict[str, tuple[float, str]] = {}
    for pair in q100.get("cointegrated_pairs") or []:
        if not pair.get("cointegrated"):
            continue
        z = float(pair.get("current_zscore") or 0.0)
        if abs(z) < 1.3:
            continue
        sa, sb = str(pair["stock_a"]).upper(), str(pair["stock_b"]).upper()
        if z > 0:
            # A is rich, B is cheap
            if sb not in pair_bias_map or abs(z) > abs(pair_bias_map[sb][0]):
                pair_bias_map[sb] = (abs(z), f"Cheap vs {sa} (Z {z:+.1f}σ)")
            if sa not in pair_bias_map or abs(z) > abs(pair_bias_map[sa][0]):
                pair_bias_map[sa] = (-abs(z), f"Rich vs {sb} (Z {z:+.1f}σ)")
        else:
            # A is cheap, B is rich
            if sa not in pair_bias_map or abs(z) > abs(pair_bias_map[sa][0]):
                pair_bias_map[sa] = (abs(z), f"Cheap vs {sb} (Z {z:+.1f}σ)")
            if sb not in pair_bias_map or abs(z) > abs(pair_bias_map[sb][0]):
                pair_bias_map[sb] = (-abs(z), f"Rich vs {sa} (Z {z:+.1f}σ)")

    # Smart Money & Venn-ML
    sm_data = get_portfolio_state("smart_money_venn_ml_v2") or get_portfolio_state("smart_money_venn_ml_v1") or {}
    sm_map: dict[str, dict[str, Any]] = {}
    for s in sm_data.get("stocks") or sm_data.get("items") or []:
        sm_map[str(s["symbol"]).upper()] = s

    # Dark Horses (adds top under-the-radar non-NIFTY-50 gems!)
    dh_data = get_portfolio_state("dark_horses_report_v1") or {}
    dh_map: dict[str, dict[str, Any]] = {}
    for d in dh_data.get("items") or []:
        dh_map[str(d["symbol"]).upper()] = d

    young_radar_map: dict[str, dict[str, str]] = {
        yr["symbol"].upper(): yr for yr in YOUNG_NICHE_RADAR
    }

    # User's Live Portfolio Equities (so "My Portfolio Only" & "Avoid / Wait" cover EVERY held equity!)
    pf_snap = get_portfolio_snapshot()
    pf_items = (pf_snap.get("job") or {}).get("items") or []
    pf_map: dict[str, dict[str, Any]] = {}
    for ph in pf_items:
        if ph.get("asset_type", "Equity") == "Equity" and float(ph.get("cur_val") or 0) > 0:
            pf_map[str(ph["symbol"]).upper()] = ph

    # Score Dark Horses + Young Niche Radar + Portfolio Equities not already in NIFTY 100 ML list using Layer-1 model
    extra_syms = sorted((set(dh_map.keys()) | set(young_radar_map.keys()) | set(pf_map.keys())) - set(ml_map.keys()))
    extra_ml_scores = score_custom_symbols_with_ml(extra_syms) if extra_syms else {}

    # Batch-download FRESH live 1Y candles for ALL portfolio equities + extra Dark Horses + every ML-scored stock
    # that the NIFTY 100 Quant Lab does not cover (mid & small caps), so the Quant engine scores them too.
    live_candle_syms = sorted(set(pf_map.keys()) | set(extra_syms) | (set(ml_map.keys()) - set(q_map.keys())))
    live_tech_map: dict[str, dict[str, Any]] = {}
    live_quant_map: dict[str, dict[str, Any]] = {}
    live_candle_as_of: Optional[str] = None
    if live_candle_syms:
        pulse_now = get_market_pulse(force_refresh=False)
        bench_ret = {
            "ret_1m": pulse_now.get("nifty_1m_pct", 0.0) or 0.0,
            "ret_3m": pulse_now.get("nifty_3m_pct", 0.0) or 0.0,
        }
        rf_daily = 0.07 / 252.0
        chunk_size = 50
        for start in range(0, len(live_candle_syms), chunk_size):
            chunk = live_candle_syms[start : start + chunk_size]
            yf_syms = [f"{s}.NS" for s in chunk]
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
                logger.warning("Omni-ML live candle batch error: %s", exc)
                continue

            for sym, yfs in zip(chunk, yf_syms):
                sub = _extract_symbol_df(batch, yfs, single_ticker=(len(yf_syms) == 1))
                if sub is None or len(sub) < 60:
                    continue
                if live_candle_as_of is None and hasattr(sub.index[-1], "strftime"):
                    live_candle_as_of = sub.index[-1].strftime("%Y-%m-%d")
                tech_live = analyze_technical(sub, benchmark_returns=bench_ret, min_swing_pct=5.0)
                if tech_live:
                    live_tech_map[sym] = tech_live

                # Fast live qtmath (PSR, GARCH Vol Regime, AC1 Serial Regime, Vol Drag, Slippage)
                try:
                    c = pd.to_numeric(sub["Close"], errors="coerce").dropna()
                    c = c[c > 0]
                    if len(c) >= 80:
                        lr = np.diff(np.log(c.to_numpy(dtype=float)))
                        n_lr = len(lr)
                        sd_d = float(np.std(lr, ddof=1))
                        ann_v = sd_d * math.sqrt(252.0)
                        ex = lr - rf_daily
                        sr_d = float(np.mean(ex)) / max(float(np.std(ex, ddof=1)), 1e-6)
                        sk = float(scipy_stats.skew(lr))
                        kt = float(scipy_stats.kurtosis(lr, fisher=False))
                        psr_v = float(qm.research.probabilistic_sharpe_ratio(sr_d, 0.0, n_lr, skew=sk, kurtosis=kt)) * 100.0
                        ac1_v = float(qm.time_series.autocorrelation(lr, lag=1))
                        ts_r = "Trending" if ac1_v >= 0.045 else ("Mean-Reverting" if ac1_v <= -0.045 else "Balanced")
                        gv = qm.time_series.garch_variance_path(lr, omega=1e-6, alpha=0.07, beta=0.90)
                        g_vol = math.sqrt(max(float(gv[-1]), 1e-10) * 252.0)
                        vr = "Vol Squeeze" if (g_vol / max(ann_v, 1e-4)) <= 0.88 else ("Vol Expanding" if (g_vol / max(ann_v, 1e-4)) >= 1.12 else "Normal Vol")
                        vd = float(qm.stochastic.volatility_drag(ann_v)) * 100.0
                        t_cr = float((tech_live or {}).get("avg_turnover_cr") or 10.0)
                        sl5 = float(qm.microstructure.sqrt_impact(sd_d, 500_000.0, max(t_cr * 1e7, 1e6), y=0.8)) * 10000.0
                        live_quant_map[sym] = {
                            "psr_pct": round(psr_v, 1),
                            "ts_regime": ts_r,
                            "vol_regime": vr,
                            "vol_drag_pct": round(vd, 2),
                            "slip_5l_bps": round(sl5, 1),
                        }
                except Exception:
                    pass

    # Time-Series Overview (Sectors + Cap Segments)
    ts_ov = get_portfolio_state("timeseries_overview_v1") or {}
    ts_sector_map: dict[str, dict[str, Any]] = {}
    for row in (ts_ov.get("sectors") or []) + (ts_ov.get("segments") or []):
        ts_sector_map[str(row["id"]).upper()] = row

    # Sector Rotation + News Buzz + Portfolio Ownership
    sec_rot = get_sector_rotation(force_refresh=False)
    sec_quad_map: dict[str, str] = {}
    for sr in sec_rot.get("sectors") or []:
        if sr.get("sector_match"):
            sec_quad_map[sr["sector_match"]] = sr.get("quadrant") or "Neutral"

    buzz_data = get_market_buzz(force_refresh=False)
    buzz_map = buzz_data.get("by_symbol") or {}
    holding_map = get_holding_map()

    # Unified candidate universe: all NIFTY 100 + Dark Horses + Young Niche Radar + ALL User Portfolio Equities
    all_syms = sorted(set(ml_map.keys()) | set(q_map.keys()) | set(dh_map.keys()) | set(young_radar_map.keys()) | set(pf_map.keys()))

    items: list[dict[str, Any]] = []
    for sym in all_syms:
        m = ml_map.get(sym)
        q = live_quant_map.get(sym) or q_map.get(sym)
        lt = live_tech_map.get(sym)
        dh = dh_map.get(sym)
        pf = pf_map.get(sym)
        sm = sm_map.get(sym)
        ex_ml = extra_ml_scores.get(sym)
        cfa_cached = get_cached_fundamental(f"CFA_V2::{sym}", ttl_seconds=86400 * 30) or {}
        fund_cached = get_cached_fundamental(sym, ttl_seconds=86400 * 30) or {}
        bz = buzz_map.get(sym)

        # Basic metadata & live price (PREFER fresh today's candle lt over stale snapshots!)
        price = float(
            (lt or {}).get("price")
            or (m or {}).get("price")
            or (q or {}).get("price")
            or (dh or {}).get("price")
            or (pf or {}).get("live_price")
            or (pf or {}).get("ltp")
            or 0.0
        )
        if price <= 0:
            continue

        yr_meta = young_radar_map.get(sym)
        company_name = (
            (m or {}).get("company_name")
            or (dh or {}).get("company_name")
            or (q or {}).get("name")
            or (pf or {}).get("company_name")
            or (yr_meta or {}).get("name")
            or fund_cached.get("company_name")
            or sym
        )
        sector = (
            (m or {}).get("sector")
            or (dh or {}).get("sector")
            or (q or {}).get("sector")
            or (pf or {}).get("sector")
            or (yr_meta or {}).get("sector")
            or fund_cached.get("sector")
            or "Diversified"
        )
        index_tier = (
            "Young Niche"
            if (yr_meta is not None and sym not in q_map and pf is None)
            else (
                "Dark Horse"
                if (dh is not None and sym not in q_map)
                else ((m or {}).get("index_tier") or (pf or {}).get("index_tier") or "Portfolio" if pf and sym not in q_map else "NIFTY 100")
            )
        )
        is_owned = (sym in holding_map) or (pf is not None)
        rsi14 = float(
            (lt or {}).get("rsi14")
            or (m or {}).get("rsi14")
            or (dh or {}).get("rsi14")
            or (ex_ml or {}).get("rsi14")
            or (pf or {}).get("rsi14")
            or 52.0
        )
        rr = max(
            0.6,
            float(
                (lt or {}).get("risk_reward")
                or (m or {}).get("risk_reward")
                or (dh or {}).get("risk_reward")
                or (q or {}).get("risk_reward")
                or (pf or {}).get("risk_reward")
                or 1.6
            ),
        )
        expected_swing_pct = float(
            (lt or {}).get("expected_swing_pct")
            or (m or {}).get("expected_swing_pct")
            or (dh or {}).get("expected_swing_pct")
            or (q or {}).get("expected_swing_pct")
            or (pf or {}).get("expected_swing_pct")
            or 6.0
        )
        stop_loss_pct = float(
            (lt or {}).get("stop_loss_pct")
            or (m or {}).get("stop_loss_pct")
            or (dh or {}).get("stop_loss_pct")
            or (pf or {}).get("stop_loss_pct")
            or 4.5
        )
        target_price = float(
            (lt or {}).get("target_1")
            or (m or {}).get("chart_target_1")
            or (dh or {}).get("target_1")
            or (pf or {}).get("target_1")
            or round(price * (1.0 + expected_swing_pct / 100.0), 2)
        )
        stop_loss = float(
            (lt or {}).get("stop_loss")
            or (dh or {}).get("stop_loss")
            or (pf or {}).get("stop_loss")
            or round(price * (1.0 - stop_loss_pct / 100.0), 2)
        )
        setup_type = (
            (lt or {}).get("setup_type")
            or (m or {}).get("setup_type")
            or (dh or {}).get("setup_type")
            or (q or {}).get("setup_type")
            or (pf or {}).get("setup_type")
            or "Neutral"
        )
        change_1d = float(
            (lt or {}).get("change_1d_pct")
            if (lt and lt.get("change_1d_pct") is not None)
            else ((m or {}).get("change_1d_pct") or (q or {}).get("change_1d_pct") or (pf or {}).get("day_chg_pct") or 0.0)
        )

        # =====================================================================
        # LAYER 1 BASELINE: 50-FEATURE CAUSAL PRICE + QTMATH + TS + SECTOR ML
        # =====================================================================
        if m and m.get("ml_win_prob_pct") is not None:
            l1_prob = float(m["ml_win_prob_pct"]) / 100.0
            has_l1 = True
        elif ex_ml and ex_ml.get("ai_rebound_prob_pct") is not None:
            l1_prob = float(ex_ml["ai_rebound_prob_pct"]) / 100.0
            has_l1 = True
        elif dh and dh.get("ai_win_prob_pct") is not None:
            l1_prob = float(dh["ai_win_prob_pct"]) / 100.0
            has_l1 = True
        else:
            l1_prob = base_rate_pct / 100.0
            has_l1 = False

        l1_prob = max(0.16, min(0.78, l1_prob))
        # Self-learning Layer-2: per-engine multipliers learned from realized paper outcomes
        base_logit = _logit(base_rate_pct / 100.0)
        cur_logit = base_logit + adaptive_mult["l1"] * (_logit(l1_prob) - base_logit)
        engines_agreeing = 1 if (l1_prob * 100.0 >= base_rate_pct + 2.0) else 0
        key_signals: list[str] = []

        # Helper to record exact probability-point delta after each log-odds step
        def _apply_step(delta_logit: float) -> float:
            nonlocal cur_logit
            p_before = _sigmoid(cur_logit)
            cur_logit += delta_logit
            p_after = _sigmoid(cur_logit)
            return round((p_after - p_before) * 100.0, 1)

        # =====================================================================
        # ENGINE 2: qtmath QUANT EDGE (PSR, GARCH Vol Squeeze, Vol Drag, Pair Z)
        # =====================================================================
        d_quant = 0.0
        psr_pct = float((q or {}).get("psr_pct")) if (q and q.get("psr_pct") is not None) else None
        vol_regime = (q or {}).get("vol_regime") or (m or {}).get("vol_regime") or "Normal Vol"
        serial_regime = (q or {}).get("ts_regime") or (m or {}).get("serial_regime") or "Balanced"
        vol_drag_pct = float((q or {}).get("vol_drag_pct") or (m or {}).get("vol_drag_pct") or 3.0)
        slip_5l_bps = float((q or {}).get("slip_5l_bps") or 3.0)

        if psr_pct is not None:
            if psr_pct >= 80.0:
                d_quant += 0.24
                key_signals.append(f"PSR {psr_pct:.0f}% (Proven Sharpe)")
            elif psr_pct >= 65.0:
                d_quant += 0.11
            elif psr_pct <= 35.0:
                d_quant -= 0.14

        if vol_regime == "Vol Squeeze":
            d_quant += 0.12
            key_signals.append("GARCH Vol Squeeze")
        elif vol_regime == "Vol Expanding":
            d_quant -= 0.08

        if vol_drag_pct <= 3.0:
            d_quant += 0.05
        elif vol_drag_pct >= 7.5:
            d_quant -= 0.10

        pair_z_info = pair_bias_map.get(sym)
        if pair_z_info:
            z_mag, z_label = pair_z_info
            if z_mag > 0:
                d_quant += 0.12
                key_signals.append(f"Coint Pair: {z_label}")
            else:
                d_quant -= 0.08

        d_quant = max(-0.35, min(0.45, d_quant))
        if d_quant >= 0.12:
            engines_agreeing += 1
        step_quant_pct = _apply_step(d_quant * adaptive_mult["quant"])

        # =====================================================================
        # ENGINE 3: SMART MONEY, FII/MF AMC FLOWS & NSE ORDER WINS
        # =====================================================================
        d_sm = 0.0
        fii_chg = (
            (dh or {}).get("fii_qoq_chg")
            if (dh and dh.get("fii_qoq_chg") is not None)
            else (sm or {}).get("fii_qoq_chg")
        )
        mf_chg = (
            (dh or {}).get("mf_qoq_chg")
            if (dh and dh.get("mf_qoq_chg") is not None)
            else (sm or {}).get("mf_qoq_chg")
        )
        prom_chg = (
            (dh or {}).get("promoter_qoq_chg")
            if (dh and dh.get("promoter_qoq_chg") is not None)
            else (sm or {}).get("promoter_qoq_chg")
        )
        has_order = bool((dh or {}).get("has_order_win") or (sm or {}).get("has_order_win"))
        sm_ml_prob = (sm or {}).get("ml_prob_pct")

        if fii_chg is not None and mf_chg is not None:
            if float(fii_chg) > 0.1 and float(mf_chg) > 0.1:
                d_sm += 0.28
                key_signals.append(f"Twin Buy: FII {float(fii_chg):+.1f}% / MF {float(mf_chg):+.1f}%")
            elif float(fii_chg) > 0.4 or float(mf_chg) > 0.4:
                d_sm += 0.13
                key_signals.append("Institutional Accumulation")
            elif float(fii_chg) < -0.2 and float(mf_chg) < -0.2:
                d_sm -= 0.22
        if prom_chg is not None and float(prom_chg) < -1.0:
            d_sm -= 0.14
        if has_order:
            d_sm += 0.12
            key_signals.append("Recent NSE Order Win")
        if sm_ml_prob is not None and float(sm_ml_prob) >= 62.0:
            d_sm += 0.10

        d_sm = max(-0.35, min(0.45, d_sm))
        if d_sm >= 0.12:
            engines_agreeing += 1
        step_sm_pct = _apply_step(d_sm * adaptive_mult["sm"])

        # =====================================================================
        # ENGINE 4: CFA INSTITUTIONAL FORENSICS & VALUATION
        # =====================================================================
        d_cfa = 0.0
        cfa_grade = (dh or {}).get("cfa_grade") or cfa_cached.get("cfa_grade")
        piotroski = (dh or {}).get("piotroski_score") or (cfa_cached.get("piotroski") or {}).get("score")
        mos_pct = (
            (dh or {}).get("margin_of_safety_pct")
            if (dh and dh.get("margin_of_safety_pct") is not None)
            else (cfa_cached.get("valuation") or {}).get("margin_of_safety_pct")
        )
        sloan = (
            (dh or {}).get("sloan_accrual_pct")
            if (dh and dh.get("sloan_accrual_pct") is not None)
            else (cfa_cached.get("forensics") or {}).get("sloan_accrual_pct")
        )
        fund_score = float(
            (m or {}).get("fundamental_score")
            or (dh or {}).get("fundamental_score")
            or (pf or {}).get("fundamental_score")
            or fund_cached.get("fundamental_score")
            or 62.0
        )

        if cfa_grade == "A+":
            d_cfa += 0.20
            key_signals.append("CFA Grade A+")
        elif cfa_grade == "A":
            d_cfa += 0.14
            key_signals.append("CFA Grade A")
        elif cfa_grade == "B+":
            d_cfa += 0.06
        elif cfa_grade == "C":
            d_cfa -= 0.18
        elif fund_score >= 76.0:
            d_cfa += 0.10
        elif fund_score < 52.0:
            d_cfa -= 0.14

        if piotroski is not None and int(piotroski) >= 8:
            d_cfa += 0.10
            key_signals.append(f"Piotroski {int(piotroski)}/9")
        if mos_pct is not None and float(mos_pct) >= 15.0:
            d_cfa += 0.12
            key_signals.append(f"DCF MoS +{float(mos_pct):.0f}%")
        elif mos_pct is not None and float(mos_pct) <= -200.0:
            d_cfa -= 0.08
        if sloan is not None and float(sloan) >= 8.5:
            d_cfa -= 0.10

        d_cfa = max(-0.30, min(0.38, d_cfa))
        if d_cfa >= 0.10:
            engines_agreeing += 1
        step_cfa_pct = _apply_step(d_cfa * adaptive_mult["cfa"])

        # =====================================================================
        # ENGINE 5: TIME-SERIES SECTOR REGIME, SEASONALITY & ROTATION
        # =====================================================================
        d_ts = 0.0
        ts_sec_id = _map_sector_to_ts_id(sector)
        ts_sec = ts_sector_map.get(ts_sec_id) or {}
        sec_quad = sec_quad_map.get(sector, "Neutral")
        sec_hmm_calm = float(ts_sec.get("hmm_calm_pct") or 75.0)
        sec_next_avg = float(ts_sec.get("next_month_avg_pct") or 0.0)
        sec_next_win = float(ts_sec.get("next_month_win_pct") or 50.0)
        sec_next_name = str(ts_sec.get("next_month") or "Next")

        if sec_quad == "Leading":
            d_ts += 0.12
        elif sec_quad == "Improving":
            d_ts += 0.08
        elif sec_quad == "Lagging":
            d_ts -= 0.10

        if sec_hmm_calm >= 75.0:
            d_ts += 0.06
        elif sec_hmm_calm < 45.0:
            d_ts -= 0.12

        if sec_next_avg >= 1.5 and sec_next_win >= 60.0:
            d_ts += 0.09
            key_signals.append(f"{sec_next_name} Seasonality +{sec_next_avg:.1f}%")
        elif sec_next_avg <= -2.5 and sec_next_win <= 25.0:
            d_ts -= 0.07

        # Chart structure + Weekly trend alignment (prefer today's live candle!)
        weekly_trend_now = (
            (lt or {}).get("weekly_trend")
            or (q or {}).get("weekly_trend")
            or (dh or {}).get("weekly_trend")
            or (pf or {}).get("weekly_trend")
        )
        weekly_ok = weekly_trend_now == "Bullish"
        if weekly_ok and setup_type in ("Breakout Base", "Support Pullback", "Momentum Trend"):
            d_ts += 0.10
            engines_agreeing += 1
        elif setup_type == "Downtrend" or weekly_trend_now == "Bearish":
            d_ts -= 0.28
            key_signals.append("Chart Downtrend" if setup_type == "Downtrend" else "Weekly Bearish")

        d_ts = max(-0.32, min(0.30, d_ts))
        if d_ts >= 0.08:
            engines_agreeing += 1
        step_ts_pct = _apply_step(d_ts * adaptive_mult["ts"])

        # =====================================================================
        # ENGINE 6: LIVE NEWS BUZZ & ANTI-HYPE / OVERBOUGHT GUARDRAIL
        # =====================================================================
        d_buzz = 0.0
        sent_score = float((bz or {}).get("sentiment_score") or 55.0)
        sent_mentions = int((bz or {}).get("mention_count") or 0)
        if sent_mentions > 0:
            if sent_score >= 65.0 and rsi14 < 72.0:
                d_buzz += 0.10
                engines_agreeing += 1
            elif sent_score <= 38.0:
                d_buzz -= 0.14
        if rsi14 >= 74.0:
            d_buzz -= 0.22
            key_signals.append(f"Overbought RSI {rsi14:.0f} (Wait Dip)")

        step_buzz_pct = _apply_step(d_buzz * adaptive_mult["buzz"])

        # =====================================================================
        # FINAL UNIFIED OMNI-ML OUTPUTS
        # =====================================================================
        p_omni = max(0.12, min(0.86, _sigmoid(cur_logit)))
        omni_prob_pct = round(p_omni * 100.0, 1)
        omni_edge_pct = round(omni_prob_pct - base_rate_pct, 1)
        omni_ev_pct = round(
            (p_omni * (target_pct - SLIPPAGE_PCT)) - ((1.0 - p_omni) * (stop_pct + SLIPPAGE_PCT)),
            2,
        )
        full_kelly = float(np.clip(qm.risk.kelly_bet_fraction(p_omni, rr), 0.0, 0.50))
        omni_kelly_pct = round(min(full_kelly * 50.0, 15.0), 1)
        suggested_rs_per_1l = int(round(100_000.0 * (omni_kelly_pct / 100.0), -2))

        # Action & Entry Style Classification
        if setup_type == "Downtrend" or omni_prob_pct < 40.0 or (engines_agreeing <= 1 and omni_prob_pct < 44.0):
            action_verdict = "Avoid / Wait"
            entry_style = "Downtrend — Exit/Trim or Stay Aside" if setup_type == "Downtrend" else "Weak Multi-Engine Edge — Avoid"
            action_rank = 5
        elif rsi14 >= 73.0 and omni_prob_pct >= 52.0:
            action_verdict = "Wait for Dip"
            entry_style = f"Overbought (RSI {rsi14:.0f}) — Buy EMA20 Pullback"
            action_rank = 3
        elif omni_prob_pct >= 58.0 and engines_agreeing >= 4 and rr >= 1.7:
            action_verdict = "Strong Buy" if serial_regime != "Mean-Reverting" else "Buy on Pullback"
            entry_style = (
                "Buy Breakout (Trending)"
                if serial_regime == "Trending"
                else ("Limit Buy on Mild Dip (Mean-Rev)" if serial_regime == "Mean-Reverting" else "Limit Near LTP")
            )
            action_rank = 1 if action_verdict == "Strong Buy" else 2
        elif omni_prob_pct >= 50.0 and engines_agreeing >= 3:
            action_verdict = "Buy on Pullback" if serial_regime == "Mean-Reverting" else "Accumulate"
            entry_style = "Limit Buy on Support Pullback" if serial_regime == "Mean-Reverting" else "Staggered Limit Entry"
            action_rank = 2
        else:
            action_verdict = "Hold / Watch"
            entry_style = "Monitor for Catalyst"
            action_rank = 4

        # Cap engines_agreeing cleanly at 7
        engines_agreeing = min(7, engines_agreeing)

        items.append(
            {
                "symbol": sym,
                "company_name": company_name,
                "sector": sector,
                "index_tier": index_tier,
                "is_owned": is_owned,
                "is_dark_horse": dh is not None,
                "price": round(price, 2),
                "change_1d_pct": round(change_1d, 2),
                "setup_type": setup_type,
                "rsi14": round(rsi14, 1),
                "target_price": round(target_price, 1),
                "expected_swing_pct": round(expected_swing_pct, 1),
                "stop_loss": round(stop_loss, 1),
                "stop_loss_pct": round(stop_loss_pct, 1),
                "risk_reward": round(rr, 2),
                "omni_win_prob_pct": omni_prob_pct,
                "omni_edge_pct": omni_edge_pct,
                "omni_ev_pct": omni_ev_pct,
                "omni_kelly_pct": omni_kelly_pct,
                "suggested_rs_per_1l": suggested_rs_per_1l,
                "engines_agreeing": engines_agreeing,
                "action_verdict": action_verdict,
                "action_rank": action_rank,
                "entry_style": entry_style,
                "serial_regime": serial_regime,
                "vol_regime": vol_regime,
                "cfa_grade": cfa_grade,
                "psr_pct": psr_pct,
                "slip_5l_bps": round(slip_5l_bps, 1),
                "key_signals": key_signals[:4],
                "waterfall": {
                    "layer1_ml_pct": round(l1_prob * 100.0, 1),
                    "has_layer1_ml": has_l1,
                    "quant_delta_pct": step_quant_pct,
                    "smart_money_delta_pct": step_sm_pct,
                    "cfa_delta_pct": step_cfa_pct,
                    "ts_sector_delta_pct": step_ts_pct,
                    "buzz_risk_delta_pct": step_buzz_pct,
                    "final_omni_pct": omni_prob_pct,
                },
                "feature_vector": {
                    "base_rate": round(base_rate_pct / 100.0, 4),
                    "l1_prob": round(l1_prob, 4),
                    "d_quant": round(d_quant, 3),
                    "d_sm": round(d_sm, 3),
                    "d_cfa": round(d_cfa, 3),
                    "d_ts": round(d_ts, 3),
                    "d_buzz": round(d_buzz, 3),
                    "rsi14": round(rsi14, 1),
                    "rr": round(rr, 2),
                    "echo_gap_pct": _echo_gap.get(sym),
                },
            }
        )

    items.sort(key=lambda x: (-x["omni_win_prob_pct"], -x["engines_agreeing"], -x["omni_ev_pct"]))

    # Layer 3: Log daily feature snapshots to SQLite
    store_status = _log_daily_snapshots(items, snap_date=realtime_session_date())

    # Strip internal feature_vector from API payload to keep JSON lightweight
    public_items = [{k: v for k, v in it.items() if k != "feature_vector"} for it in items]

    strong_cnt = sum(1 for x in public_items if x["action_verdict"] == "Strong Buy")
    pullback_cnt = sum(1 for x in public_items if x["action_verdict"] == "Buy on Pullback")
    avoid_cnt = sum(1 for x in public_items if x["action_verdict"] == "Avoid / Wait")
    wait_dip_cnt = sum(1 for x in public_items if x["action_verdict"] == "Wait for Dip")
    owned_cnt = sum(1 for x in public_items if x["is_owned"])
    high_agree_cnt = sum(1 for x in public_items if x["engines_agreeing"] >= 4)

    result = {
        "_cached_ts": time.time(),
        "computed_at": datetime.now(timezone.utc).isoformat(),
        "compute_sec": round(time.time() - t0, 2),
        "architecture": {
            "layer1_name": f"{len(FEATURE_COLS)}-Feature 3-Model Ensemble (Logistic + HistGBDT + ExtraTrees)",
            "layer1_oos_auc": ml_bt.get("roc_auc"),
            "layer1_oos_win_pct": (ml_bt.get("simulation") or {}).get("win_rate_pct"),
            "layer1_profit_factor": (ml_bt.get("simulation") or {}).get("profit_factor"),
            "layer1_base_rate_pct": base_rate_pct,
            "layer1_psr_pct": ((ml_bt.get("simulation") or {}).get("quant_audit") or {}).get("psr_pct"),
            "layer2_name": "7-Engine Bayesian Log-Odds Meta-Stacker",
            "layer2_adaptive_multipliers": adaptive_mult,
            "layer3_feature_store": store_status,
        },
        "summary": {
            "total_scored": len(public_items),
            "strong_buy_count": strong_cnt,
            "pullback_buy_count": pullback_cnt,
            "avoid_count": avoid_cnt,
            "wait_dip_count": wait_dip_cnt,
            "owned_count": owned_cnt,
            "live_candles_synced": len(live_tech_map),
            "live_candle_as_of": live_candle_as_of,
            "high_consensus_count": high_agree_cnt,
            "sectors": sorted({x["sector"] for x in public_items}),
        },
        "items": public_items,
    }

    save_portfolio_state(OMNI_CACHE_KEY, result)
    return result
