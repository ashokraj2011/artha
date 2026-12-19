"""Market Fluid Dynamics Engine — Stochastic Continuum Physics for NSE Equities & Sectors.

Models equity price action and liquidity as a stochastic non-Newtonian fluid:
  1. Reynolds Number (Re)          : Separates smooth Laminar Trends from Turbulent Chop
  2. Péclet Number (Pe)            : Advection (true drift current) vs. Brownian Diffusion (noise)
  3. Venturi Compression Index     : Pipe constriction (volatility squeeze + volume pressure) before breakout
  4. Order-Book Viscosity (μ)      : Amihud illiquidity drag + Non-Newtonian Crash Thickening Ratio
  5. Continuity Capital Flux (∇·v) : Live rupee/momentum rotation across 10 NSE Sector chambers
  6. Fokker-Planck 20D Cone        : Analytical advection-diffusion ±1σ uncertainty band & P(+5%)/P(-5%)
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
from scipy.stats import norm

from .cache import get_portfolio_state, save_portfolio_state
from .dark_horses import YOUNG_NICHE_RADAR
from .portfolio import get_holding_map, get_portfolio_snapshot
from .scanner import _extract_symbol_df
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

FLUID_CACHE_KEY = "fluid_dynamics_v1"
FLUID_CACHE_TTL_SEC = 1800  # 30 minutes

SECTOR_CHAMBERS: list[tuple[str, str, str]] = [
    ("NIFTYBANK", "^NSEBANK", "Banking & Financials"),
    ("NIFTYIT", "^CNXIT", "IT Services"),
    ("NIFTYPHARMA", "^CNXPHARMA", "Pharma & Healthcare"),
    ("NIFTYAUTO", "^CNXAUTO", "Auto & EV"),
    ("NIFTYMETAL", "^CNXMETAL", "Metals & Mining"),
    ("NIFTYFMCG", "^CNXFMCG", "FMCG & Staples"),
    ("NIFTYENERGY", "^CNXENERGY", "Energy & Oil/Gas"),
    ("NIFTYINFRA", "^CNXINFRA", "Infra & Industrials"),
    ("NIFTYREALTY", "^CNXREALTY", "Real Estate"),
    ("NIFTYMEDIA", "^CNXMEDIA", "Media & Entertainment"),
]


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        return v if math.isfinite(v) else default
    except Exception:
        return default


def _compute_reynolds_and_peclet(df: pd.DataFrame) -> Optional[dict[str, Any]]:
    if df is None or len(df) < 75:
        return None

    close = pd.to_numeric(df["Close"], errors="coerce").dropna()
    high = pd.to_numeric(df["High"], errors="coerce").reindex(close.index).ffill()
    low = pd.to_numeric(df["Low"], errors="coerce").reindex(close.index).ffill()
    open_ = pd.to_numeric(df["Open"], errors="coerce").reindex(close.index).ffill()
    vol = pd.to_numeric(df["Volume"], errors="coerce").reindex(close.index).fillna(0.0)

    valid = close > 0
    close, high, low, open_, vol = close[valid], high[valid], low[valid], open_[valid], vol[valid]
    if len(close) < 75:
        return None

    c_arr = close.to_numpy(dtype=float)
    h_arr = high.to_numpy(dtype=float)
    l_arr = low.to_numpy(dtype=float)
    o_arr = open_.to_numpy(dtype=float)
    v_arr = vol.to_numpy(dtype=float)

    lr = np.diff(np.log(c_arr))
    if len(lr) < 65:
        return None

    price = float(c_arr[-1])
    prev_c = float(c_arr[-2])
    chg_1d_pct = (price / max(prev_c, 1e-9) - 1.0) * 100.0
    ret_5d_pct = (price / max(float(c_arr[-6]), 1e-9) - 1.0) * 100.0
    ret_20d_pct = (price / max(float(c_arr[-21]), 1e-9) - 1.0) * 100.0

    # 1. Reynolds Number (Re): Laminar Trend vs Turbulent Chop
    net_disp_20 = abs(c_arr[-1] - c_arr[-21])
    path_len_20 = float(np.sum(np.abs(np.diff(c_arr[-21:]))))
    er_20 = net_disp_20 / max(path_len_20, 1e-9)  # Kaufman Efficiency Ratio [0..1]

    # Intraday wick-to-body chaos ratio (20d)
    ranges_20 = np.maximum(h_arr[-20:] - l_arr[-20:], 1e-9)
    bodies_20 = np.maximum(np.abs(c_arr[-20:] - o_arr[-20:]), 0.0025 * c_arr[-20:])
    wick_ratio = float(np.clip(np.median(ranges_20 / bodies_20), 1.0, 4.5))
    wick_chaos_norm = (wick_ratio - 1.0) / 3.5  # [0..1]

    # Tail shock wave intensity (excess kurtosis of 60d log returns)
    lr60 = lr[-60:]
    mu60 = float(np.mean(lr60))
    sig60 = max(float(np.std(lr60, ddof=1)), 1e-6)
    z60 = (lr60 - mu60) / sig60
    kurt_excess = float(np.clip(np.mean(z60 ** 4) - 3.0, -1.0, 12.0))

    reynolds = int(round(
        1050.0
        + (1.0 - min(er_20 * 1.45, 0.96)) * 1650.0
        + wick_chaos_norm * 650.0
        + max(0.0, kurt_excess - 1.5) * 140.0
    ))

    if reynolds < 2100 and ret_20d_pct >= 0:
        flow_regime = "Laminar Up"
    elif reynolds < 2100 and ret_20d_pct < 0:
        flow_regime = "Laminar Down"
    elif reynolds < 2950:
        flow_regime = "Transitional"
    else:
        flow_regime = "Turbulent Chop"

    # 2. Péclet Number (Pe): Advection (drift current) / Diffusion (stochastic noise) over 60d
    peclet_60 = (mu60 * math.sqrt(60.0)) / sig60
    if peclet_60 >= 0.85:
        peclet_label = "Strong Up Current"
    elif peclet_60 >= 0.30:
        peclet_label = "Mild Up Drift"
    elif peclet_60 <= -0.85:
        peclet_label = "Strong Down Current"
    elif peclet_60 <= -0.30:
        peclet_label = "Mild Down Drift"
    else:
        peclet_label = "Noise / Diffusion"

    # 3. Venturi Compression Index (0..100): Pipe constriction + pressure buildup
    lr10 = lr[-10:]
    lr20 = lr[-20:]
    sig10 = max(float(np.std(lr10, ddof=1)), 1e-6)
    sig20 = max(float(np.std(lr20, ddof=1)), 1e-6)
    vol_squeeze_ratio = sig10 / sig60  # < 0.80 = compressed pipe

    range_10_pct = (float(np.max(h_arr[-10:])) - float(np.min(l_arr[-10:]))) / max(price, 1e-9)
    range_60_pct = (float(np.max(h_arr[-60:])) - float(np.min(l_arr[-60:]))) / max(price, 1e-9)
    range_constriction = range_10_pct / max(range_60_pct, 1e-4)

    avg_vol_10 = float(np.mean(v_arr[-10:]))
    avg_vol_60 = float(np.mean(v_arr[-60:]))
    vol_pressure = (avg_vol_10 / max(avg_vol_60, 1.0)) if avg_vol_60 > 0 else 1.0

    venturi_raw = (
        (1.15 - vol_squeeze_ratio) * 72.0
        + (0.58 - range_constriction) * 65.0
        + np.clip(vol_pressure - 0.85, -0.3, 0.8) * 18.0
    )
    venturi_score = round(float(np.clip(venturi_raw, 0.0, 100.0)), 1)

    # 4. Order-Book Viscosity (μ): Amihud Illiquidity + Non-Newtonian Crash Thickening
    turnover_cr_60 = (c_arr[-60:] * v_arr[-60:]) / 1e7
    median_turn_cr = float(np.median(turnover_cr_60[-20:]))
    abs_r60 = np.abs(lr60)
    valid_turn = turnover_cr_60 > 0.05
    if np.any(valid_turn):
        amihud_series = abs_r60[valid_turn] / turnover_cr_60[valid_turn]
        amihud_mean = float(np.median(amihud_series))
        down_mask = valid_turn & (lr60 < -0.002)
        up_mask = valid_turn & (lr60 > 0.002)
        if np.sum(down_mask) >= 5 and np.sum(up_mask) >= 5:
            amihud_down = float(np.median(abs_r60[down_mask] / turnover_cr_60[down_mask]))
            amihud_up = float(np.median(abs_r60[up_mask] / turnover_cr_60[up_mask]))
            crash_thickening = float(np.clip(amihud_down / max(amihud_up, 1e-9), 0.4, 4.0))
        else:
            crash_thickening = 1.0
    else:
        amihud_mean = 0.005
        crash_thickening = 1.0

    # Map Amihud (bps price impact per Rs 1 Cr traded) to intuitive 0..100 Viscosity Scale
    # Water ~5-22 (mega-cap), Light Oil ~23-48 (mid/large), Syrup ~49-69 (small-cap), Thick Honey ~70-99 (fragile/illiquid)
    amihud_bps_per_cr = amihud_mean * 10000.0
    viscosity_score = round(float(np.clip(24.0 * math.log10(1.0 + amihud_bps_per_cr * 18.0), 3.0, 99.0)), 1)
    if viscosity_score <= 22:
        viscosity_label = "Water (Ultra-Liquid)"
    elif viscosity_score <= 48:
        viscosity_label = "Light Oil (Liquid)"
    elif viscosity_score <= 70:
        viscosity_label = "Syrup (Mid-Drag)"
    else:
        viscosity_label = "Honey (High Impact)"

    # 5. Stagnation / Absorption Wall Detection
    sma50 = float(np.mean(c_arr[-50:]))
    sma200 = float(np.mean(c_arr[-200:])) if len(c_arr) >= 200 else float(np.mean(c_arr))
    low_60 = float(np.min(l_arr[-60:]))
    dist_low60_pct = (price / max(low_60, 1e-9) - 1.0) * 100.0
    dist_sma200_pct = (price / max(sma200, 1e-9) - 1.0) * 100.0
    vol_5_ratio = (float(np.mean(v_arr[-5:])) / max(float(np.mean(v_arr[-20:])), 1.0)) if float(np.mean(v_arr[-20:])) > 0 else 1.0

    if (abs(dist_sma200_pct) <= 4.5 or dist_low60_pct <= 6.0) and vol_5_ratio >= 1.10 and -2.5 <= ret_5d_pct <= 3.5:
        stagnation_status = "Absorption Wall"
    elif venturi_score >= 65 and price >= sma50 and ret_5d_pct >= 0.5:
        stagnation_status = "Nozzle Breakout"
    elif price < sma50 and ret_5d_pct <= -3.0:
        stagnation_status = "Free-Fall Slip"
    else:
        stagnation_status = "Open Channel"

    # 6. Fokker-Planck 20-Day Stochastic Uncertainty Cone
    # Apply Bayesian shrinkage (35% weight on 60d drift + 65% NSE long-run prior ~12% ann)
    # so runaway rallies don't extrapolate unrealistically
    prior_mu_d = 0.12 / 252.0
    mu_shrunk = 0.35 * mu60 + 0.65 * prior_mu_d
    # Blend 20d & 60d volatility for current stochastic diffusion coefficient D = 0.5 * σ²
    sig_blend = 0.55 * sig20 + 0.45 * sig60
    horizon = 20.0
    drift_20 = (mu_shrunk - 0.5 * (sig_blend ** 2)) * horizon
    diff_20 = sig_blend * math.sqrt(horizon)

    fp_expected_20d_pct = round((math.exp(mu_shrunk * horizon) - 1.0) * 100.0, 2)
    fp_band_low_pct = round((math.exp(drift_20 - diff_20) - 1.0) * 100.0, 1)
    fp_band_high_pct = round((math.exp(drift_20 + diff_20) - 1.0) * 100.0, 1)

    z_up5 = (math.log(1.05) - drift_20) / max(diff_20, 1e-6)
    z_dn5 = (math.log(0.95) - drift_20) / max(diff_20, 1e-6)
    fp_prob_up5_pct = round(float(1.0 - norm.cdf(z_up5)) * 100.0, 1)
    fp_prob_dn5_pct = round(float(norm.cdf(z_dn5)) * 100.0, 1)
    fp_asymmetry = round(fp_prob_up5_pct / max(fp_prob_dn5_pct, 1.0), 2)

    # 7. Composite Stochastic Fluid Edge Score (0..100) & Verdict
    score = 50.0
    score += float(np.clip(peclet_60 * 14.0, -20.0, 22.0))
    if flow_regime == "Laminar Up":
        score += 12.0
    elif flow_regime == "Laminar Down":
        score -= 16.0
    elif flow_regime == "Turbulent Chop":
        score -= 8.0
    if venturi_score >= 62 and price >= sma50:
        score += 10.0
    elif venturi_score >= 62:
        score += 3.0
    if stagnation_status == "Absorption Wall":
        score += 7.0
    elif stagnation_status == "Free-Fall Slip":
        score -= 9.0
    if viscosity_score > 72:
        score -= 8.0
    if crash_thickening > 1.45:
        score -= 5.0
    score += float(np.clip((fp_asymmetry - 1.0) * 10.0, -10.0, 12.0))
    fluid_score = round(float(np.clip(score, 5.0, 98.0)), 1)

    if venturi_score >= 62 and price >= sma50 and peclet_60 >= 0.25 and reynolds < 3050:
        verdict = "Venturi Breakout"
    elif flow_regime == "Laminar Up" and peclet_60 >= 0.65 and viscosity_score < 68:
        verdict = "Laminar Current"
    elif stagnation_status == "Absorption Wall" and peclet_60 > -0.6:
        verdict = "Stagnation Support"
    elif flow_regime == "Laminar Down" or (peclet_60 <= -0.8 and price < sma50):
        verdict = "Laminar Downtrend"
    elif viscosity_score >= 75 and crash_thickening >= 1.30:
        verdict = "High-Viscosity Trap"
    elif flow_regime == "Turbulent Chop":
        verdict = "Turbulent Wait"
    else:
        verdict = "Transitional Hold"

    return {
        "price": round(price, 2),
        "chg_1d_pct": round(chg_1d_pct, 2),
        "ret_5d_pct": round(ret_5d_pct, 2),
        "ret_20d_pct": round(ret_20d_pct, 2),
        "reynolds": reynolds,
        "efficiency_ratio": round(er_20, 2),
        "flow_regime": flow_regime,
        "peclet": round(peclet_60, 2),
        "peclet_label": peclet_label,
        "venturi_score": venturi_score,
        "vol_squeeze_ratio": round(vol_squeeze_ratio, 2),
        "viscosity_score": viscosity_score,
        "viscosity_label": viscosity_label,
        "median_turnover_cr": round(median_turn_cr, 1),
        "crash_thickening": round(crash_thickening, 2),
        "stagnation_status": stagnation_status,
        "fp_expected_20d_pct": fp_expected_20d_pct,
        "fp_band_low_pct": fp_band_low_pct,
        "fp_band_high_pct": fp_band_high_pct,
        "fp_prob_up5_pct": fp_prob_up5_pct,
        "fp_prob_dn5_pct": fp_prob_dn5_pct,
        "fp_asymmetry": fp_asymmetry,
        "above_sma50": bool(price >= sma50),
        "above_sma200": bool(price >= sma200),
        "fluid_score": fluid_score,
        "fluid_verdict": verdict,
    }


def compute_fluid_dynamics(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(FLUID_CACHE_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < FLUID_CACHE_TTL_SEC:
            return cached

    t0 = time.time()

    # 1. Macro & Sector Chamber Fluid Download
    macro_tickers = ["^NSEI", "^NSMIDCP", "^INDIAVIX"] + [t[1] for t in SECTOR_CHAMBERS]
    macro_batch = yf.download(
        tickers=macro_tickers,
        period="1y",
        group_by="ticker",
        auto_adjust=True,
        threads=True,
        progress=False,
    )

    nifty_df = _extract_symbol_df(macro_batch, "^NSEI")
    mid_df = _extract_symbol_df(macro_batch, "^NSMIDCP")
    vix_df = _extract_symbol_df(macro_batch, "^INDIAVIX")

    vix_now = 14.5
    if vix_df is not None and not vix_df.empty:
        vc = pd.to_numeric(vix_df["Close"], errors="coerce").dropna()
        if len(vc) > 0:
            vix_now = round(float(vc.iloc[-1]), 2)

    nifty_metrics = _compute_reynolds_and_peclet(nifty_df) or {}
    mid_metrics = _compute_reynolds_and_peclet(mid_df) or {}

    # Market-wide Reynolds adjusted by live India VIX friction
    base_re = int(nifty_metrics.get("reynolds", 2200))
    vix_add = int(max(0.0, (vix_now - 13.5) * 95.0))
    market_re = int(np.clip(base_re + vix_add, 900, 5200))

    if market_re < 2100:
        market_regime = "Laminar Flow"
        playbook = "Smooth streamlines & low friction. Breakouts, momentum leaders, and trailing stops work cleanly."
    elif market_re < 3100:
        market_regime = "Transitional Flow"
        playbook = "Mixed directional eddies. Favor Venturi squeezes and support pullbacks with limit orders; avoid chasing vertical moves."
    else:
        market_regime = "Turbulent Flow"
        playbook = "High-energy whipsaw eddies & stop-hunts. Shrink position size, avoid high-viscosity small-caps, and buy only at Stagnation Support walls."

    # Non-Newtonian Market Shear Stress (down-day vol vs up-day vol + midcap spread)
    shear_ratio = 1.0
    if nifty_df is not None and len(nifty_df) >= 65:
        nc = pd.to_numeric(nifty_df["Close"], errors="coerce").dropna().to_numpy(dtype=float)
        nlr = np.diff(np.log(nc[-61:]))
        dn_v = float(np.std(nlr[nlr < 0], ddof=1)) if np.sum(nlr < 0) >= 5 else 0.01
        up_v = float(np.std(nlr[nlr > 0], ddof=1)) if np.sum(nlr > 0) >= 5 else 0.01
        shear_ratio = round(float(np.clip(dn_v / max(up_v, 1e-5), 0.5, 3.0)), 2)

    if shear_ratio >= 1.30:
        non_newtonian_state = "Shear-Thickening (Sell-Day Stress)"
    elif shear_ratio <= 0.85:
        non_newtonian_state = "Shear-Thinning (Smooth Bid)"
    else:
        non_newtonian_state = "Balanced Viscosity"

    nifty_ret_5d = float(nifty_metrics.get("ret_5d_pct", 0.0))
    nifty_ret_20d = float(nifty_metrics.get("ret_20d_pct", 0.0))

    # 2. Continuity Sector Capital Flux Map (∇·v)
    sector_flux: list[dict[str, Any]] = []
    for sec_id, yf_sym, sec_name in SECTOR_CHAMBERS:
        sdf = _extract_symbol_df(macro_batch, yf_sym)
        sm = _compute_reynolds_and_peclet(sdf)
        if not sm:
            continue
        rel_5d = round(sm["ret_5d_pct"] - nifty_ret_5d, 2)
        rel_20d = round(sm["ret_20d_pct"] - nifty_ret_20d, 2)
        # Net Capital Flux combines relative velocity + Péclet persistence
        flux_index = round(rel_5d * 0.45 + rel_20d * 0.35 + sm["peclet"] * 2.5, 2)
        if flux_index >= 1.8:
            chamber_role = "Liquidity Sink (Inflow)"
        elif flux_index <= -1.8:
            chamber_role = "Liquidity Source (Outflow)"
        else:
            chamber_role = "Neutral Equilibrium"
        sector_flux.append({
            "id": sec_id,
            "sector": sec_name,
            "price": sm["price"],
            "chg_1d_pct": sm["chg_1d_pct"],
            "ret_5d_pct": sm["ret_5d_pct"],
            "ret_20d_pct": sm["ret_20d_pct"],
            "rel_5d_pct": rel_5d,
            "rel_20d_pct": rel_20d,
            "flux_index": flux_index,
            "chamber_role": chamber_role,
            "reynolds": sm["reynolds"],
            "flow_regime": sm["flow_regime"],
            "peclet": sm["peclet"],
            "venturi_score": sm["venturi_score"],
            "fp_expected_20d_pct": sm["fp_expected_20d_pct"],
        })
    sector_flux.sort(key=lambda x: x["flux_index"], reverse=True)

    # 3. Stock Universe: NIFTY 500 (Large + Mid + Small caps) + All Portfolio Equities + Young Niche Radar
    from .model_universe import get_model_universe

    meta_by_sym: dict[str, dict[str, str]] = {}
    for sym, m in get_model_universe(include_holdings=False).items():
        meta_by_sym[sym] = {
            "name": m["name"],
            "sector": m["sector"],
            "tier": m["tier"],
        }

    pf_snap = get_portfolio_snapshot()
    pf_items = (pf_snap.get("job") or {}).get("items") or []
    holding_map = get_holding_map()
    pf_equity_syms: set[str] = set()
    for ph in pf_items:
        if ph.get("asset_type", "Equity") == "Equity" and float(ph.get("cur_val") or 0) > 0:
            sym = str(ph["symbol"]).upper()
            pf_equity_syms.add(sym)
            if sym not in meta_by_sym:
                meta_by_sym[sym] = {
                    "name": ph.get("company_name") or ph.get("instrument") or sym,
                    "sector": ph.get("sector") or "Portfolio",
                    "tier": ph.get("index_tier") or "Portfolio",
                }
            elif ph.get("sector") and ph.get("sector") != "Pending Scan":
                meta_by_sym[sym]["sector"] = ph["sector"]

    all_syms = sorted(meta_by_sym.keys())
    stocks: list[dict[str, Any]] = []
    chunk_size = 65
    for start in range(0, len(all_syms), chunk_size):
        chunk = all_syms[start : start + chunk_size]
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
            logger.warning("Fluid dynamics batch error: %s", exc)
            continue

        for sym, yfs in zip(chunk, yf_syms):
            sub = _extract_symbol_df(batch, yfs, single_ticker=(len(yf_syms) == 1))
            m = _compute_reynolds_and_peclet(sub)
            if not m:
                continue
            meta = meta_by_sym[sym]
            stocks.append({
                "symbol": sym,
                "name": meta["name"],
                "sector": meta["sector"],
                "tier": meta["tier"],
                "owned": (sym in holding_map) or (sym in pf_equity_syms),
                **m,
            })

    stocks.sort(key=lambda x: x["fluid_score"], reverse=True)
    try:
        from .model_universe import cap_bucket, update_liquidity

        update_liquidity({s["symbol"]: s.get("median_turnover_cr") for s in stocks})
        for s in stocks:
            s["cap_bucket"] = cap_bucket(s["symbol"])
    except Exception as exc:
        logger.warning("Fluid: liquidity/cap tagging skipped: %s", exc)

    # Portfolio Fluid Health Summary
    owned_stocks = [s for s in stocks if s["owned"]]
    pf_laminar_up = sum(1 for s in owned_stocks if s["flow_regime"] == "Laminar Up")
    pf_turbulent = sum(1 for s in owned_stocks if s["flow_regime"] == "Turbulent Chop")
    pf_high_visc = sum(1 for s in owned_stocks if s["viscosity_score"] >= 70)
    pf_venturi = sum(1 for s in owned_stocks if s["venturi_score"] >= 62 and s["above_sma50"])
    pf_avg_re = int(round(float(np.mean([s["reynolds"] for s in owned_stocks])))) if owned_stocks else market_re
    pf_avg_visc = round(float(np.mean([s["viscosity_score"] for s in owned_stocks])), 1) if owned_stocks else 0.0

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 1),
        "market_flow": {
            "nifty_spot": nifty_metrics.get("price", 0.0),
            "nifty_chg_1d_pct": nifty_metrics.get("chg_1d_pct", 0.0),
            "india_vix": vix_now,
            "market_reynolds": market_re,
            "market_regime": market_regime,
            "playbook": playbook,
            "nifty_peclet": nifty_metrics.get("peclet", 0.0),
            "nifty_venturi": nifty_metrics.get("venturi_score", 0.0),
            "nifty_fp_low_20d_pct": nifty_metrics.get("fp_band_low_pct", -4.5),
            "nifty_fp_high_20d_pct": nifty_metrics.get("fp_band_high_pct", 5.5),
            "midcap_reynolds": mid_metrics.get("reynolds", market_re),
            "midcap_regime": mid_metrics.get("flow_regime", "Transitional"),
            "shear_stress_ratio": shear_ratio,
            "non_newtonian_state": non_newtonian_state,
        },
        "portfolio_fluid": {
            "owned_analyzed": len(owned_stocks),
            "avg_reynolds": pf_avg_re,
            "avg_viscosity": pf_avg_visc,
            "laminar_up_count": pf_laminar_up,
            "turbulent_count": pf_turbulent,
            "high_viscosity_count": pf_high_visc,
            "venturi_ready_count": pf_venturi,
        },
        "summary": {
            "total_stocks": len(stocks),
            "venturi_breakout_count": sum(1 for s in stocks if s["fluid_verdict"] == "Venturi Breakout"),
            "laminar_current_count": sum(1 for s in stocks if s["fluid_verdict"] == "Laminar Current"),
            "stagnation_support_count": sum(1 for s in stocks if s["fluid_verdict"] == "Stagnation Support"),
            "turbulent_count": sum(1 for s in stocks if s["flow_regime"] == "Turbulent Chop"),
            "high_viscosity_trap_count": sum(1 for s in stocks if s["fluid_verdict"] == "High-Viscosity Trap"),
            "inflow_sectors": [s["sector"] for s in sector_flux if s["chamber_role"].startswith("Liquidity Sink")],
            "outflow_sectors": [s["sector"] for s in sector_flux if s["chamber_role"].startswith("Liquidity Source")],
        },
        "sector_flux": sector_flux,
        "stocks": stocks,
    }

    save_portfolio_state(FLUID_CACHE_KEY, result)
    return result
