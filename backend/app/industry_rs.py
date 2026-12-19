"""Artha 30-Industry Relative Strength (RS) Percentile Trend Engine.

Builds WealthLab / IBD-style Industry Relative Strength Percentile (1..100) timelines across
30 granular Indian NSE micro-industries (~220 constituent stocks) vs NIFTY 50 over 1Y:
  - Equal-weighted daily return composite per industry
  - Weighted multi-horizon Relative Strength vs NIFTY 50 (40% 1M + 30% 3M + 20% 6M + 10% 9M)
  - Light 5-day EMA smoothing for clean rotation curves
  - Cross-sectional daily RS Percentile (1.0 .. 100.0) across all 30 industries
  - Full constituent leaderboard + user portfolio overlap per industry
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf

from .cache import get_portfolio_state, save_portfolio_state

logger = logging.getLogger(__name__)

INDUSTRY_RS_CACHE_KEY = "industry_rs_trend_v1"
INDUSTRY_RS_TTL_SEC = 3600 * 6  # 6-hour cache

# 30 distinct Indian NSE industries with vibrant distinct chart colors
INDUSTRY_GROUPS: list[dict[str, Any]] = [
    {"id": "defence", "name": "DEFENCE & AEROSPACE", "color": "#22c55e", "stocks": ["HAL", "BEL", "BDL", "DATAPATTNS", "MAZDOCK", "COCHINSHIP", "SOLARINDS", "MTARTECH", "AZAD", "PARAS"]},
    {"id": "exchanges", "name": "EXCHANGES & CAPITAL MKTS", "color": "#a855f7", "stocks": ["BSE", "CDSL", "MCX", "ANGELONE", "HDFCAMC", "NAM-INDIA", "KFINTECH", "CAMS"]},
    {"id": "pharma_form", "name": "PHARMA: FORMULATIONS", "color": "#f59e0b", "stocks": ["SUNPHARMA", "CIPLA", "DRREDDY", "LUPIN", "TORNTPHARM", "ZYDUSLIFE", "AUROPHARMA", "ALKEM", "AJANTPHARM"]},
    {"id": "pharma_api", "name": "PHARMA: API & CDMO", "color": "#8b5cf6", "stocks": ["DIVISLAB", "LAURUSLABS", "BLUEJET", "ACUTAAS", "GRANULES", "GLAND", "JUBLPHARMA", "NATCOPHARM"]},
    {"id": "diagnostics", "name": "DIAGNOSTICS & HOSPITALS", "color": "#06b6d4", "stocks": ["LALPATHLAB", "APOLLOHOSP", "MAXHEALTH", "FORTIS", "MEDANTA", "KIMS", "METROPOLIS", "NH"]},
    {"id": "precision", "name": "PRECISION ENGG & FORGINGS", "color": "#ec4899", "stocks": ["HAPPYFORGE", "BHARATFORG", "ROLEXRINGS", "RACLGEAR", "SCHAEFFLER", "SKFINDIA", "TIMKEN", "UNOMINDA"]},
    {"id": "power_equip", "name": "POWER EQUIP & TRANSFORMERS", "color": "#3b82f6", "stocks": ["BHEL", "VOLTAMP", "CGPOWER", "ABB", "SIEMENS", "TRITURBINE", "SKIPPER", "APARINDS", "POWERINDIA"]},
    {"id": "pipes_water", "name": "PIPES & WATER INFRA", "color": "#14b8a6", "stocks": ["WELCORP", "APLAPOLLO", "ASTRAL", "SUPREMEIND", "FINPIPE", "WABAG", "JINDALSAW"]},
    {"id": "ems", "name": "EMS & ELECTRONICS", "color": "#f97316", "stocks": ["DIXON", "KAYNES", "AMBER", "SYRMA", "PGEL", "CYIENTDLM"]},
    {"id": "chemicals", "name": "SPECIALTY CHEMICALS", "color": "#84cc16", "stocks": ["NAVINFLUOR", "SRF", "DEEPAKNTR", "PIIND", "TATACHEM", "FLUOROCHEM", "ATUL", "CLEAN"]},
    {"id": "psu_banks", "name": "PSU BANKS", "color": "#ef4444", "stocks": ["SBIN", "BANKBARODA", "PNB", "CANBK", "UNIONBANK", "INDIANB", "MAHABANK", "BANKINDIA"]},
    {"id": "pvt_banks", "name": "PRIVATE BANKS", "color": "#0ea5e9", "stocks": ["HDFCBANK", "ICICIBANK", "KOTAKBANK", "AXISBANK", "FEDERALBNK", "INDUSINDBK", "IDFCFIRSTB", "SOUTHBANK"]},
    {"id": "nbfc", "name": "NBFC & CONSUMER FINANCE", "color": "#eab308", "stocks": ["BAJFINANCE", "CHOLAFIN", "SHRIRAMFIN", "MUTHOOTFIN", "M&MFIN", "SBICARD", "LTF", "POONAWALLA"]},
    {"id": "sfb_mfi", "name": "SMALL FINANCE & MFI", "color": "#f43f5e", "stocks": ["AUBANK", "UJJIVANSFB", "EQUITASBNK", "CREDITACC", "BANDHANBNK", "DCBBANK"]},
    {"id": "insurance", "name": "INSURANCE", "color": "#6366f1", "stocks": ["LICI", "SBILIFE", "HDFCLIFE", "ICICIPRULI", "ICICIGI", "STARHEALTH", "GICRE"]},
    {"id": "auto_oem", "name": "AUTO OEMs", "color": "#10b981", "stocks": ["M&M", "MARUTI", "BAJAJ-AUTO", "EICHERMOT", "TVSMOTOR", "HEROMOTOCO", "ASHOKLEY", "TATAMOTORS"]},
    {"id": "auto_tyres", "name": "TYRES & AUTO ANCILLARIES", "color": "#fb923c", "stocks": ["APOLLOTYRE", "MRF", "BALKRISIND", "CEATLTD", "JKTYRE", "MOTHERSON", "SONACOMS", "EXIDEIND"]},
    {"id": "it_services", "name": "IT SERVICES", "color": "#38bdf8", "stocks": ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "PERSISTENT", "COFORGE", "KPITTECH", "MPHASIS"]},
    {"id": "metals", "name": "METALS, STEEL & MINING", "color": "#d946ef", "stocks": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "JINDALSTEL", "NMDC", "NATIONALUM", "COALINDIA", "GRAVITA"]},
    {"id": "oil_gas", "name": "OIL, GAS & REFINING", "color": "#facc15", "stocks": ["RELIANCE", "ONGC", "GAIL", "IOC", "BPCL", "HPCL", "PETRONET", "IGL"]},
    {"id": "power_util", "name": "POWER UTILITIES & GREEN", "color": "#4ade80", "stocks": ["NTPC", "POWERGRID", "TATAPOWER", "ADANIPOWER", "JSWENERGY", "TORNTPOWER", "NHPC", "KPIGREEN"]},
    {"id": "telecom_dig", "name": "TELECOM & NEW-AGE TECH", "color": "#c084fc", "stocks": ["BHARTIARTL", "INDUSTOWER", "TATACOMM", "HFCL", "PAYTM", "POLICYBZR", "NAUKRI"]},
    {"id": "logistics", "name": "PORTS, SHIPPING & LOGISTICS", "color": "#2dd4bf", "stocks": ["ADANIPORTS", "CONCOR", "GESHIP", "DELHIVERY", "BLUEDART", "TCI", "SCI"]},
    {"id": "cables_epc", "name": "CABLES, ENGINES & EPC", "color": "#fb7185", "stocks": ["POLYCAB", "KEI", "LT", "CUMMINSIND", "KIRLPNU", "GENUSPOWER", "HBLENGINE", "KPIL"]},
    {"id": "cement", "name": "CEMENT & BUILDING MAT", "color": "#94a3b8", "stocks": ["ULTRACEMCO", "AMBUJACEM", "SHREECEM", "GRASIM", "DALBHARAT", "JKCEMENT", "PIDILITIND", "ASIANPAINT"]},
    {"id": "realty", "name": "REAL ESTATE", "color": "#f472b6", "stocks": ["DLF", "GODREJPROP", "OBEROIRLTY", "LODHA", "PHOENIXLTD", "PRESTIGE", "SOBHA", "BRIGADE"]},
    {"id": "fmcg", "name": "FMCG & STAPLES", "color": "#60a5fa", "stocks": ["HINDUNILVR", "ITC", "NESTLEIND", "BRITANNIA", "TATACONSUM", "MARICO", "DABUR", "GODREJCP", "VBL"]},
    {"id": "retail", "name": "RETAIL & JEWELLERY", "color": "#e879f9", "stocks": ["TITAN", "TRENT", "DMART", "KALYANKJIL", "PAGEIND", "METROBRAND", "NYKAA"]},
    {"id": "hotels_media", "name": "HOTELS, AVIATION & MEDIA", "color": "#fbbf24", "stocks": ["INDHOTEL", "INDIGO", "PVRINOX", "IRCTC", "EIHOTEL", "LEMONTREE", "TIPSMUSIC", "SUNTV"]},
    {"id": "agro_fert", "name": "AGROCHEM & FERTILISERS", "color": "#a3e635", "stocks": ["UPL", "COROMANDEL", "CHAMBLFERT", "FACT", "BAYERCROP", "RALLIS", "BALRAMCHIN", "EIDPARRY"]},
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_industry_rs_trend(force_refresh: bool = False) -> dict[str, Any]:
    """Compute 1Y daily RS Percentile (1..100) curves across 30 Indian NSE Industries vs NIFTY 50."""
    if not force_refresh:
        cached = get_portfolio_state(INDUSTRY_RS_CACHE_KEY)
        if isinstance(cached, dict) and cached.get("updated_at"):
            try:
                ts = datetime.fromisoformat(str(cached["updated_at"]).replace("Z", "+00:00")).timestamp()
                if (time.time() - ts) < INDUSTRY_RS_TTL_SEC:
                    return cached
            except Exception:
                pass

    t0 = time.time()
    holdings = get_portfolio_state("holdings") or []
    owned_set = {
        str(h.get("symbol", "")).upper()
        for h in holdings
        if isinstance(h, dict) and h.get("asset_type") == "Equity" and h.get("symbol")
    }

    all_syms = sorted({s for g in INDUSTRY_GROUPS for s in g["stocks"]})
    tickers = ["^NSEI"] + [f"{s}.NS" for s in all_syms]

    raw = yf.download(
        tickers=tickers,
        period="2y",
        interval="1d",
        group_by="ticker",
        auto_adjust=False,
        progress=False,
        threads=True,
    )

    lvl0 = set(raw.columns.get_level_values(0))
    if "^NSEI" not in lvl0:
        raise RuntimeError("Could not download NIFTY 50 benchmark for Industry RS Trend.")

    nifty_close = raw["^NSEI"]["Close"].dropna().astype(float)
    dates = nifty_close.index
    if len(dates) < 200:
        raise RuntimeError("Insufficient history for 1Y Industry RS Trend.")

    # Build Close matrix aligned to NIFTY dates
    close_map: dict[str, pd.Series] = {}
    for s in all_syms:
        tk = f"{s}.NS"
        if tk not in lvl0:
            continue
        ser = raw[tk]["Close"].astype(float).reindex(dates).ffill()
        if ser.notna().sum() >= 150:
            close_map[s] = ser

    # Construct equal-weighted daily composite index & weighted RS score for each industry
    ind_indices: dict[str, pd.Series] = {}
    ind_rs_raw: dict[str, pd.Series] = {}
    ind_valid_syms: dict[str, list[str]] = {}

    for grp in INDUSTRY_GROUPS:
        valid = [s for s in grp["stocks"] if s in close_map]
        if len(valid) < 2:
            continue
        ind_valid_syms[grp["id"]] = valid
        df_sub = pd.DataFrame({s: close_map[s] for s in valid})
        daily_ret = df_sub.pct_change().clip(-0.20, 0.20).mean(axis=1).fillna(0.0)
        comp_idx = (1.0 + daily_ret).cumprod() * 100.0
        ind_indices[grp["id"]] = comp_idx

        # Relative Strength Ratio vs NIFTY 50
        rs_ratio = comp_idx / nifty_close
        # Multi-horizon IBD-style weighted RS momentum (captures both recent acceleration & sustained Stage-2 leadership)
        r21 = rs_ratio.pct_change(21)
        r63 = rs_ratio.pct_change(63)
        r126 = rs_ratio.pct_change(126)
        r189 = rs_ratio.pct_change(189)
        rs_score = (
            0.40 * r21.fillna(0.0)
            + 0.30 * r63.fillna(0.0)
            + 0.20 * r126.fillna(0.0)
            + 0.10 * r189.fillna(0.0)
        )
        # Smooth 5-day EMA for clean WealthLab-style curves
        ind_rs_raw[grp["id"]] = rs_score.ewm(span=5, adjust=False).mean()

    rs_df = pd.DataFrame(ind_rs_raw)
    # Keep the latest ~252 trading sessions (1 full year) for display
    rs_1y = rs_df.tail(252)
    idx_1y = pd.DataFrame(ind_indices).reindex(rs_1y.index)
    nifty_1y = nifty_close.reindex(rs_1y.index)

    # Cross-sectional RS Percentile (1.0 .. 100.0) across all active industries on every day t
    n_ind = rs_1y.shape[1]
    ranks_df = rs_1y.rank(axis=1, method="average", ascending=True)
    pct_df = ((ranks_df - 1.0) / max(n_ind - 1, 1) * 99.0 + 1.0).round(1)

    # Downsample to ~85 evenly spaced points (every 3 trading days + exact latest day) for ultra-smooth SVG curves & fast payload
    all_idx = list(range(len(pct_df)))
    sample_pos = sorted(set(list(range(0, len(pct_df), 3)) + [len(pct_df) - 1]))
    sample_dates = [str(pct_df.index[i].date()) for i in sample_pos]

    # Sort industries by latest RS Percentile descending (Rank #1 .. #30)
    latest_row = pct_df.iloc[-1]
    ordered_ids = sorted(list(pct_df.columns), key=lambda gid: (-float(latest_row[gid]), -float(rs_1y[gid].iloc[-1])))
    grp_meta = {g["id"]: g for g in INDUSTRY_GROUPS}

    industries_out: list[dict[str, Any]] = []
    for rank_idx, gid in enumerate(ordered_ids, start=1):
        meta = grp_meta[gid]
        full_pct = pct_df[gid]
        full_idx = idx_1y[gid]
        now_p = round(float(full_pct.iloc[-1]), 1)
        p_1m = round(float(full_pct.iloc[max(0, len(full_pct) - 22)]), 1)
        p_3m = round(float(full_pct.iloc[max(0, len(full_pct) - 64)]), 1)
        p_6m = round(float(full_pct.iloc[max(0, len(full_pct) - 127)]), 1)

        ret_1m = round((float(full_idx.iloc[-1]) / max(float(full_idx.iloc[max(0, len(full_idx) - 22)]), 1e-6) - 1.0) * 100.0, 2)
        ret_3m = round((float(full_idx.iloc[-1]) / max(float(full_idx.iloc[max(0, len(full_idx) - 64)]), 1e-6) - 1.0) * 100.0, 2)
        ret_1y = round((float(full_idx.iloc[-1]) / max(float(full_idx.iloc[0]), 1e-6) - 1.0) * 100.0, 2)
        nifty_3m = (float(nifty_1y.iloc[-1]) / max(float(nifty_1y.iloc[max(0, len(nifty_1y) - 64)]), 1e-6) - 1.0) * 100.0

        # Constituent stock breakdown sorted by 3M return
        c_rows: list[dict[str, Any]] = []
        for s in ind_valid_syms[gid]:
            ser = close_map[s].reindex(rs_1y.index).ffill()
            px = round(float(ser.iloc[-1]), 2)
            s_1m = round((float(ser.iloc[-1]) / max(float(ser.iloc[max(0, len(ser) - 22)]), 1e-6) - 1.0) * 100.0, 1)
            s_3m = round((float(ser.iloc[-1]) / max(float(ser.iloc[max(0, len(ser) - 64)]), 1e-6) - 1.0) * 100.0, 1)
            c_rows.append({
                "symbol": s,
                "price": px,
                "ret_1m_pct": s_1m,
                "ret_3m_pct": s_3m,
                "rs_vs_nifty_3m": round(s_3m - nifty_3m, 1),
                "owned": s in owned_set,
            })
        c_rows.sort(key=lambda x: -x["ret_3m_pct"])

        industries_out.append({
            "id": gid,
            "rank": rank_idx,
            "name": meta["name"],
            "color": meta["color"],
            "rs_now": now_p,
            "rs_1m_ago": p_1m,
            "rs_3m_ago": p_3m,
            "rs_6m_ago": p_6m,
            "delta_1m": round(now_p - p_1m, 1),
            "delta_3m": round(now_p - p_3m, 1),
            "ret_1m_pct": ret_1m,
            "ret_3m_pct": ret_3m,
            "ret_1y_pct": ret_1y,
            "stock_count": len(c_rows),
            "owned_count": sum(1 for x in c_rows if x["owned"]),
            "series": [round(float(full_pct.iloc[i]), 1) for i in sample_pos],
            "stocks": c_rows,
        })

    # Biggest 1M rising stars (climbing fastest in RS Percentile)
    rising_stars = sorted(industries_out, key=lambda x: -x["delta_1m"])[:5]

    payload = {
        "updated_at": _now_iso(),
        "elapsed_seconds": round(time.time() - t0, 2),
        "as_of": sample_dates[-1],
        "start_date": sample_dates[0],
        "industry_count": len(industries_out),
        "stocks_tracked": len(close_map),
        "dates": sample_dates,
        "industries": industries_out,
        "rising_stars": [{"id": x["id"], "name": x["name"], "rank": x["rank"], "rs_now": x["rs_now"], "delta_1m": x["delta_1m"]} for x in rising_stars],
    }
    save_portfolio_state(INDUSTRY_RS_CACHE_KEY, payload)
    return payload
