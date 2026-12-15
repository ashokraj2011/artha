"""Living Exchange Engine — models the entire NSE as a living circulatory organism over time.

Heart    : NIFTY 50 (^NSEI) — level, trend, health score, regime
Pulse    : India VIX (^INDIAVIX) — heartbeat BPM (calm vs stressed)
Organs   : 11 NSE Sector Indices (Banks, PSU Banks, IT, Pharma, Auto, Metals,
           Energy, Infra, FMCG, Realty, Media)
Blood    : Relative Strength (JdK RS-Ratio), RS-Momentum, Volume/Range Energy,
           and Net Capital Flux flowing from draining organs through the Heart
           into thriving/awakening organs across every trading session (~1 year).
Overlay  : Maps the user's real equity holdings onto each sector organ so they
           can watch whether market lifeblood is flowing INTO or OUT OF their money.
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

from .cache import get_portfolio_state, save_portfolio_state

logger = logging.getLogger(__name__)

LIVING_CACHE_KEY = "living_exchange_v1"
LIVING_TTL_SEC = 1800  # 30 minutes

# (id, yahoo_ticker, short_name, full_name, base_color, mapped_yf_sectors)
ORGANS: list[tuple[str, str, str, str, str, list[str]]] = [
    ("NIFTYBANK", "^NSEBANK", "Banks", "Banking & Financials", "#38bdf8", ["Financial Services"]),
    ("NIFTYPSUBANK", "^CNXPSUBANK", "PSU Banks", "Public Sector Banks", "#2dd4bf", []),
    ("NIFTYPHARMA", "^CNXPHARMA", "Pharma", "Pharma & Healthcare", "#34d399", ["Healthcare"]),
    ("NIFTYAUTO", "^CNXAUTO", "Auto", "Auto & Components", "#a3e635", ["Consumer Cyclical"]),
    ("NIFTYINFRA", "^CNXINFRA", "Infra", "Infra & Industrials", "#fbbf24", ["Industrials", "Utilities"]),
    ("NIFTYENERGY", "^CNXENERGY", "Energy", "Energy & Oil/Gas", "#fb923c", ["Energy"]),
    ("NIFTYMETAL", "^CNXMETAL", "Metals", "Metals & Basic Materials", "#f472b6", ["Basic Materials"]),
    ("NIFTYIT", "^CNXIT", "IT", "IT Services & Tech", "#818cf8", ["Technology"]),
    ("NIFTYFMCG", "^CNXFMCG", "FMCG", "FMCG & Staples", "#c084fc", ["Consumer Defensive"]),
    ("NIFTYMEDIA", "^CNXMEDIA", "Media", "Media & Telecom", "#f43f5e", ["Communication Services"]),
    ("NIFTYREALTY", "^CNXREALTY", "Realty", "Real Estate", "#94a3b8", ["Real Estate"]),
]

PSU_BANK_SYMS = {"SBIN", "PNB", "MAHABANK", "BANKBARODA", "CANBK", "UNIONBANK", "CENTRALBK", "INDIANB", "BANKINDIA", "IOB", "UCOBANK"}


def _extract_ohlcv(raw: pd.DataFrame, ticker: str) -> Optional[pd.DataFrame]:
    try:
        if isinstance(raw.columns, pd.MultiIndex):
            if ticker in raw.columns.get_level_values(0):
                df = raw[ticker].copy()
            elif ticker in raw.columns.get_level_values(1):
                df = raw.xs(ticker, axis=1, level=1).copy()
            else:
                return None
        else:
            df = raw.copy()
        if "Close" not in df.columns:
            return None
        df = df.copy()
        for col in ("Open", "High", "Low", "Close", "Volume"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        df = df.dropna(subset=["Close"])
        df = df[df["Close"] > 0]
        return df if len(df) >= 60 else None
    except Exception:
        return None


def _build_portfolio_organ_map() -> dict[str, dict[str, Any]]:
    """Map user's real equity holdings to each of the 11 NSE sector organs."""
    holdings = get_portfolio_state("holdings") or []
    omni_items = (get_portfolio_state("omni_ml_latest_v1") or {}).get("items") or []
    sec_by_sym = {x["symbol"]: x.get("sector") or "" for x in omni_items}
    # Also fallback to latest_analysis items for sector strings
    la = get_portfolio_state("latest_analysis") or {}
    for x in (la.get("items") or []):
        if x.get("symbol") and x.get("sector") and not sec_by_sym.get(x["symbol"]):
            sec_by_sym[x["symbol"]] = x["sector"]

    eq_holdings = [h for h in holdings if isinstance(h, dict) and h.get("asset_type") == "Equity" and h.get("symbol")]
    eq_total = sum(float(h.get("cur_val") or 0) for h in eq_holdings) or 1.0

    # Reverse lookup from yfinance sector -> organ_id
    sec_to_organ: dict[str, str] = {}
    for oid, _, _, _, _, ysecs in ORGANS:
        for ys in ysecs:
            sec_to_organ[ys] = oid

    out: dict[str, dict[str, Any]] = {
        oid: {"weight_pct": 0.0, "value_inr": 0.0, "count": 0, "stocks": []}
        for oid, *_ in ORGANS
    }

    for h in sorted(eq_holdings, key=lambda r: -float(r.get("cur_val") or 0)):
        sym = h["symbol"]
        val = float(h.get("cur_val") or 0)
        pnl_pct = float(h.get("net_chg_pct") or 0)
        if sym in PSU_BANK_SYMS:
            oid = "NIFTYPSUBANK"
        else:
            ys = sec_by_sym.get(sym, "")
            oid = sec_to_organ.get(ys, "NIFTYINFRA")
        bucket = out[oid]
        bucket["value_inr"] += val
        bucket["count"] += 1
        bucket["stocks"].append({
            "symbol": sym,
            "value_inr": round(val, 0),
            "weight_pct": round(val / eq_total * 100.0, 2),
            "pnl_pct": round(pnl_pct, 1),
        })

    for oid, b in out.items():
        b["value_inr"] = round(b["value_inr"], 0)
        b["weight_pct"] = round(b["value_inr"] / eq_total * 100.0, 2)
        b["stocks"] = b["stocks"][:8]
    return out


def compute_living_exchange(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(LIVING_CACHE_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < LIVING_TTL_SEC:
            return cached

    t0 = time.time()
    tickers = ["^NSEI", "^INDIAVIX"] + [o[1] for o in ORGANS]
    raw = yf.download(
        tickers=tickers,
        period="15mo",
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )

    nifty_df = _extract_ohlcv(raw, "^NSEI")
    if nifty_df is None or len(nifty_df) < 80:
        raise RuntimeError("Could not fetch NIFTY 50 history for Living Exchange")

    vix_df = _extract_ohlcv(raw, "^INDIAVIX")
    n_close = nifty_df["Close"].astype(float)
    n_dates = n_close.index

    vix_ser = (
        vix_df["Close"].astype(float).reindex(n_dates).ffill().bfill()
        if vix_df is not None
        else pd.Series(15.0, index=n_dates)
    )

    n_ret1 = n_close.pct_change(1).fillna(0.0) * 100.0
    n_ret5 = n_close.pct_change(5).fillna(0.0) * 100.0
    n_ret20 = n_close.pct_change(20).fillna(0.0) * 100.0
    n_sma50 = n_close.rolling(50).mean().bfill()
    n_vs50 = (n_close / n_sma50 - 1.0) * 100.0

    # Compute per-organ aligned series
    active_organs: list[dict[str, Any]] = []
    organ_frames: dict[str, pd.DataFrame] = {}

    for oid, yf_sym, short_name, full_name, color, _ in ORGANS:
        df = _extract_ohlcv(raw, yf_sym)
        if df is None:
            continue
        c = df["Close"].astype(float).reindex(n_dates).ffill().bfill()
        h = df["High"].astype(float).reindex(n_dates).ffill().bfill() if "High" in df.columns else c
        l = df["Low"].astype(float).reindex(n_dates).ffill().bfill() if "Low" in df.columns else c
        v = df["Volume"].astype(float).reindex(n_dates).fillna(0.0) if "Volume" in df.columns else pd.Series(0.0, index=n_dates)

        r1 = c.pct_change(1).fillna(0.0) * 100.0
        r5 = c.pct_change(5).fillna(0.0) * 100.0
        r20 = c.pct_change(20).fillna(0.0) * 100.0
        alpha5 = r5 - n_ret5
        alpha20 = r20 - n_ret20

        # JdK-inspired Relative Strength Ratio & Momentum (centered around 100)
        rel = (c / n_close).replace([np.inf, -np.inf], np.nan).ffill().bfill()
        rs_s = rel.rolling(10).mean().bfill()
        rs_mean = rs_s.rolling(60).mean().bfill()
        rs_std = rs_s.rolling(60).std().replace(0, np.nan).bfill().fillna(0.01)
        rs_ratio = (100.0 + ((rs_s - rs_mean) / rs_std).clip(-3.5, 3.5) * 3.2).rolling(3).mean().bfill()

        rs_roc = rs_ratio.pct_change(8).fillna(0.0) * 100.0
        roc_std = rs_roc.rolling(60).std().replace(0, np.nan).bfill().fillna(0.5)
        rs_mom = (100.0 + (rs_roc / roc_std).clip(-3.5, 3.5) * 3.2).rolling(3).mean().bfill()

        # Energy / Volume Pressure (use volume surge if valid, else intraday range expansion)
        has_vol = float(v.tail(40).median()) > 0
        if has_vol:
            v_med = v.rolling(20).median().replace(0, np.nan)
            energy = (v.rolling(3).mean() / v_med).fillna(1.0).clip(0.4, 2.8)
        else:
            rng = ((h - l) / c.replace(0, np.nan)).fillna(0.01)
            rng_med = rng.rolling(20).median().replace(0, np.nan)
            energy = (rng.rolling(3).mean() / rng_med).fillna(1.0).clip(0.5, 2.5)

        # Vitality score (0..100) & signed capital flow (-10..+10)
        flow = (alpha5 * 0.45 + alpha20 * 0.30 + (rs_mom - 100.0) * 0.65).clip(-12.0, 12.0)
        vitality = (50.0 + flow * 4.2 + (rs_ratio - 100.0) * 1.8).clip(5.0, 98.0)

        organ_frames[oid] = pd.DataFrame({
            "close": c,
            "ret_1d": r1,
            "ret_5d": r5,
            "ret_20d": r20,
            "alpha_5d": alpha5,
            "alpha_20d": alpha20,
            "rs_ratio": rs_ratio,
            "rs_mom": rs_mom,
            "energy": energy,
            "flow": flow,
            "vitality": vitality,
        }, index=n_dates)

        active_organs.append({
            "id": oid,
            "ticker": yf_sym,
            "short_name": short_name,
            "name": full_name,
            "color": color,
        })

    if not active_organs:
        raise RuntimeError("No sector indices could be loaded for Living Exchange")

    # Keep the newest ~250 trading days (~1 full calendar year) after warmup
    start_idx = max(62, len(n_dates) - 250)
    slice_dates = n_dates[start_idx:]

    portfolio_map = _build_portfolio_organ_map()
    for o in active_organs:
        pm = portfolio_map.get(o["id"]) or {"weight_pct": 0.0, "value_inr": 0.0, "count": 0, "stocks": []}
        o["portfolio"] = pm

    # Build compact daily frames list for smooth 60fps frontend playback
    frames: list[dict[str, Any]] = []
    for dt in slice_dates:
        d_str = str(dt.date())
        nc = float(n_close.loc[dt])
        nr1 = float(n_ret1.loc[dt])
        nr5 = float(n_ret5.loc[dt])
        nr20 = float(n_ret20.loc[dt])
        nvs50 = float(n_vs50.loc[dt])
        vix_val = float(vix_ser.loc[dt])

        # Heartbeat BPM scales with VIX (calm 12 -> 58 bpm, stressed 24 -> 112 bpm)
        bpm = int(round(max(50, min(125, 52 + (vix_val - 10.5) * 4.5))))
        health = round(max(10.0, min(95.0, 52.0 + nr20 * 3.8 + nvs50 * 2.2 - max(0.0, vix_val - 15.0) * 2.5)), 1)
        if vix_val >= 19.5 or nr20 <= -4.0:
            regime = "Stress / Contraction"
        elif nr20 >= 2.0 and nvs50 >= 0.5 and vix_val <= 16.5:
            regime = "Thriving Expansion"
        elif nvs50 >= 0:
            regime = "Steady Pulse"
        else:
            regime = "Cautious Drift"

        org_snap: dict[str, dict[str, Any]] = {}
        thriving_n = 0
        for o in active_organs:
            oid = o["id"]
            row = organ_frames[oid].loc[dt]
            rs = float(row["rs_ratio"])
            rm = float(row["rs_mom"])
            if rs >= 100.0 and rm >= 100.0:
                phase = "Thriving"
                thriving_n += 1
            elif rs < 100.0 and rm >= 100.0:
                phase = "Awakening"
            elif rs >= 100.0 and rm < 100.0:
                phase = "Fatiguing"
            else:
                phase = "Draining"

            org_snap[oid] = {
                "c": round(float(row["close"]), 1),
                "r1": round(float(row["ret_1d"]), 2),
                "r5": round(float(row["ret_5d"]), 2),
                "r20": round(float(row["ret_20d"]), 2),
                "a20": round(float(row["alpha_20d"]), 2),
                "rs": round(rs, 2),
                "rm": round(rm, 2),
                "en": round(float(row["energy"]), 2),
                "fl": round(float(row["flow"]), 2),
                "vit": round(float(row["vitality"]), 1),
                "ph": phase,
            }

        # Top inflow & outflow organs today
        ranked = sorted(org_snap.items(), key=lambda kv: kv[1]["fl"], reverse=True)
        inflow_top = [k for k, v in ranked[:3] if v["fl"] > 0.3]
        outflow_top = [k for k, v in ranked[-3:][::-1] if v["fl"] < -0.3]

        # Portfolio alignment score on this day: weighted average vitality of user's holdings!
        tot_w = sum(o["portfolio"]["weight_pct"] for o in active_organs) or 1.0
        pf_vit = sum(o["portfolio"]["weight_pct"] * org_snap[o["id"]]["vit"] for o in active_organs) / tot_w

        frames.append({
            "date": d_str,
            "heart": {
                "close": round(nc, 1),
                "r1": round(nr1, 2),
                "r5": round(nr5, 2),
                "r20": round(nr20, 2),
                "vs50": round(nvs50, 2),
                "vix": round(vix_val, 2),
                "bpm": bpm,
                "health": health,
                "regime": regime,
                "breadth_thriving": thriving_n,
                "portfolio_vitality": round(pf_vit, 1),
            },
            "inflow": inflow_top,
            "outflow": outflow_top,
            "organs": org_snap,
        })

    # Auto-detect key timeline events for 1-click chapter jumps
    closes_arr = [f["heart"]["close"] for f in frames]
    vix_arr = [f["heart"]["vix"] for f in frames]
    idx_low = int(np.argmin(closes_arr))
    idx_high = int(np.argmax(closes_arr))
    idx_vix = int(np.argmax(vix_arr))
    # Largest rotation dispersion day (max std of sector flow)
    disp_arr = [float(np.std([v["fl"] for v in f["organs"].values()])) for f in frames]
    idx_rot = int(np.argmax(disp_arr))

    events = [
        {"idx": idx_low, "date": frames[idx_low]["date"], "label": f"1Y Low ({closes_arr[idx_low]:,.0f})", "kind": "low"},
        {"idx": idx_vix, "date": frames[idx_vix]["date"], "label": f"Peak VIX ({vix_arr[idx_vix]:.1f})", "kind": "vix"},
        {"idx": idx_rot, "date": frames[idx_rot]["date"], "label": "Max Sector Rotation", "kind": "rotation"},
        {"idx": idx_high, "date": frames[idx_high]["date"], "label": f"1Y High ({closes_arr[idx_high]:,.0f})", "kind": "high"},
        {"idx": len(frames) - 1, "date": frames[-1]["date"], "label": "Latest Close", "kind": "today"},
    ]
    # Deduplicate same idx while preserving order
    seen_i: set[int] = set()
    uniq_events = []
    for e in sorted(events, key=lambda x: x["idx"]):
        if e["idx"] not in seen_i:
            seen_i.add(e["idx"])
            uniq_events.append(e)

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 2),
        "sessions": len(frames),
        "start_date": frames[0]["date"],
        "end_date": frames[-1]["date"],
        "organs": active_organs,
        "events": uniq_events,
        "frames": frames,
    }
    save_portfolio_state(LIVING_CACHE_KEY, result)
    return result
