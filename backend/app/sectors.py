import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import yfinance as yf

from .cache import get_cached_fundamental, get_portfolio_state
from .portfolio import get_holding_map
from .scanner import _extract_symbol_df
from .technical import _safe_float, compute_indicators

logger = logging.getLogger(__name__)

# Curated ~94 NSE Sector Leaders across all 10 major sectors (large-cap bellwethers + high-growth category leaders)
CURATED_SECTOR_LEADERS: dict[str, list[tuple[str, str]]] = {
    "Technology": [
        ("INFY", "Infosys Ltd."),
        ("TCS", "Tata Consultancy Services"),
        ("HCLTECH", "HCL Technologies"),
        ("WIPRO", "Wipro Ltd."),
        ("TECHM", "Tech Mahindra"),
        ("LTM", "LTIMindtree Ltd."),
        ("PERSISTENT", "Persistent Systems"),
        ("COFORGE", "Coforge Ltd."),
        ("KPITTECH", "KPIT Technologies"),
        ("ZENSARTECH", "Zensar Technologies"),
    ],
    "Financial Services": [
        ("HDFCBANK", "HDFC Bank Ltd."),
        ("ICICIBANK", "ICICI Bank Ltd."),
        ("SBIN", "State Bank of India"),
        ("KOTAKBANK", "Kotak Mahindra Bank"),
        ("AXISBANK", "Axis Bank Ltd."),
        ("BAJFINANCE", "Bajaj Finance Ltd."),
        ("SHRIRAMFIN", "Shriram Finance"),
        ("CHOLAFIN", "Cholamandalam Inv."),
        ("BSE", "BSE Ltd."),
        ("MCX", "Multi Commodity Exchange"),
    ],
    "Healthcare": [
        ("SUNPHARMA", "Sun Pharmaceutical"),
        ("CIPLA", "Cipla Ltd."),
        ("DRREDDY", "Dr. Reddy's Labs"),
        ("DIVISLAB", "Divi's Laboratories"),
        ("APOLLOHOSP", "Apollo Hospitals"),
        ("MAXHEALTH", "Max Healthcare"),
        ("LUPIN", "Lupin Ltd."),
        ("TORNTPHARM", "Torrent Pharma"),
        ("AUROPHARMA", "Aurobindo Pharma"),
        ("SAGILITY", "Sagility India"),
    ],
    "Industrials": [
        ("LT", "Larsen & Toubro"),
        ("BEL", "Bharat Electronics"),
        ("HAL", "Hindustan Aeronautics"),
        ("SIEMENS", "Siemens Ltd."),
        ("ABB", "ABB India Ltd."),
        ("CUMMINSIND", "Cummins India"),
        ("POLYCAB", "Polycab India"),
        ("SOLARINDS", "Solar Industries"),
        ("ADANIPORTS", "Adani Ports & SEZ"),
        ("CGPOWER", "CG Power & Industrial"),
    ],
    "Consumer Cyclical": [
        ("M&M", "Mahindra & Mahindra"),
        ("MARUTI", "Maruti Suzuki India"),
        ("BAJAJ-AUTO", "Bajaj Auto Ltd."),
        ("EICHERMOT", "Eicher Motors"),
        ("TVSMOTOR", "TVS Motor Company"),
        ("TRENT", "Trent Ltd."),
        ("TITAN", "Titan Company"),
        ("DIXON", "Dixon Technologies"),
        ("INDHOTEL", "Indian Hotels Co."),
        ("ETERNAL", "Eternal Ltd."),
    ],
    "Energy": [
        ("RELIANCE", "Reliance Industries"),
        ("NTPC", "NTPC Ltd."),
        ("POWERGRID", "Power Grid Corp."),
        ("ONGC", "ONGC Ltd."),
        ("BPCL", "Bharat Petroleum"),
        ("IOC", "Indian Oil Corp."),
        ("GAIL", "GAIL (India) Ltd."),
        ("TATAPOWER", "Tata Power Co."),
        ("ADANIPOWER", "Adani Power Ltd."),
        ("COALINDIA", "Coal India Ltd."),
    ],
    "Basic Materials": [
        ("ULTRACEMCO", "UltraTech Cement"),
        ("JSWSTEEL", "JSW Steel Ltd."),
        ("TATASTEEL", "Tata Steel Ltd."),
        ("HINDALCO", "Hindalco Industries"),
        ("VEDL", "Vedanta Ltd."),
        ("PIDILITIND", "Pidilite Industries"),
        ("SRF", "SRF Ltd."),
        ("PIIND", "PI Industries"),
        ("NATIONALUM", "National Aluminium"),
        ("GRASIM", "Grasim Industries"),
    ],
    "Consumer Defensive": [
        ("ITC", "ITC Ltd."),
        ("HINDUNILVR", "Hindustan Unilever"),
        ("NESTLEIND", "Nestle India"),
        ("VBL", "Varun Beverages"),
        ("TATACONSUM", "Tata Consumer Products"),
        ("BRITANNIA", "Britannia Industries"),
        ("GODREJCP", "Godrej Consumer"),
        ("MARICO", "Marico Ltd."),
        ("COLPAL", "Colgate-Palmolive"),
        ("DABUR", "Dabur India"),
    ],
    "Real Estate": [
        ("DLF", "DLF Ltd."),
        ("GODREJPROP", "Godrej Properties"),
        ("LODHA", "Macrotech Developers"),
        ("OBEROIRLTY", "Oberoi Realty"),
        ("PRESTIGE", "Prestige Estates"),
        ("PHOENIXLTD", "Phoenix Mills"),
        ("BRIGADE", "Brigade Enterprises"),
        ("SOBHA", "Sobha Ltd."),
    ],
    "Communication Services": [
        ("BHARTIARTL", "Bharti Airtel Ltd."),
        ("INDUSTOWER", "Indus Towers"),
        ("NAUKRI", "Info Edge (Naukri)"),
        ("PAYTM", "One 97 Comm (Paytm)"),
        ("POLICYBZR", "PB Fintech"),
        ("INDIGO", "InterGlobe Aviation"),
    ],
}


def get_sector_leaders_universe() -> list[dict[str, Any]]:
    """Return all ~94 curated Sector-Wise Leaders formatted for the AI Swing Predictor."""
    stocks: list[dict[str, Any]] = []
    seen: set[str] = set()
    for sector_name, pairs in CURATED_SECTOR_LEADERS.items():
        for sym, cname in pairs:
            su = sym.upper().strip()
            if su in seen:
                continue
            seen.add(su)
            stocks.append(
                {
                    "symbol": su,
                    "yf_symbol": f"{su}.NS",
                    "name": cname,
                    "industry": sector_name,
                    "sector": sector_name,
                    "index_tier": "Sector Leader",
                }
            )
    return stocks

SECTOR_INDICES: list[dict[str, str]] = [
    {"symbol": "^CNXIT", "name": "NIFTY IT", "sector_match": "Technology"},
    {"symbol": "^NSEBANK", "name": "NIFTY Bank", "sector_match": "Financial Services"},
    {"symbol": "^CNXPSUBANK", "name": "NIFTY PSU Bank", "sector_match": "Financial Services"},
    {"symbol": "^CNXFIN", "name": "NIFTY Fin Services", "sector_match": "Financial Services"},
    {"symbol": "^CNXPHARMA", "name": "NIFTY Pharma", "sector_match": "Healthcare"},
    {"symbol": "^CNXAUTO", "name": "NIFTY Auto", "sector_match": "Consumer Cyclical"},
    {"symbol": "^CNXMETAL", "name": "NIFTY Metal", "sector_match": "Basic Materials"},
    {"symbol": "^CNXENERGY", "name": "NIFTY Energy", "sector_match": "Energy"},
    {"symbol": "^CNXINFRA", "name": "NIFTY Infra", "sector_match": "Industrials"},
    {"symbol": "^CNXREALTY", "name": "NIFTY Realty", "sector_match": "Real Estate"},
    {"symbol": "^CNXFMCG", "name": "NIFTY FMCG", "sector_match": "Consumer Defensive"},
]

_sector_cache: dict[str, Any] = {"data": None, "ts": 0.0}
_sector_lock = threading.Lock()


def get_sector_rotation(force_refresh: bool = False) -> dict[str, Any]:
    """
    Compute 1W / 1M / 3M returns, Relative Strength vs NIFTY 50, EMA trend,
    and RRG Rotation Quadrants (Leading / Improving / Weakening / Lagging)
    across all 11 official NSE NIFTY Sector Indices.
    """
    with _sector_lock:
        if not force_refresh and _sector_cache["data"] and (time.time() - _sector_cache["ts"]) < 900:
            return _sector_cache["data"]

    tickers = ["^NSEI"] + [s["symbol"] for s in SECTOR_INDICES]
    try:
        batch = yf.download(
            tickers=tickers,
            period="1y",
            group_by="ticker",
            auto_adjust=True,
            threads=True,
            progress=False,
        )
    except Exception as exc:
        logger.warning("Sector rotation download failed: %s", exc)
        return {"sectors": [], "leading_count": 0, "improving_count": 0, "updated_at": datetime.now(timezone.utc).isoformat()}

    nsei_df = _extract_symbol_df(batch, "^NSEI", single_ticker=False)
    nsei_1w = nsei_1m = nsei_3m = 0.0
    if nsei_df is not None and len(nsei_df) >= 65:
        nc = nsei_df["Close"].astype(float)
        p0 = float(nc.iloc[-1])
        nsei_1w = _safe_float(((p0 / float(nc.iloc[-6])) - 1.0) * 100.0)
        nsei_1m = _safe_float(((p0 / float(nc.iloc[-22])) - 1.0) * 100.0)
        nsei_3m = _safe_float(((p0 / float(nc.iloc[-64])) - 1.0) * 100.0)

    rows: list[dict[str, Any]] = []
    for meta in SECTOR_INDICES:
        df = _extract_symbol_df(batch, meta["symbol"], single_ticker=False)
        if df is None or len(df) < 65:
            continue
        ind = compute_indicators(df)
        latest = ind.iloc[-1]
        prev = ind.iloc[-2]
        price = _safe_float(latest["Close"])
        prev_c = _safe_float(prev["Close"], price)
        chg_1d = _safe_float(((price - prev_c) / prev_c) * 100.0) if prev_c > 0 else 0.0
        ret_1w = _safe_float(((price / float(ind["Close"].iloc[-6])) - 1.0) * 100.0)
        ret_1m = _safe_float(((price / float(ind["Close"].iloc[-22])) - 1.0) * 100.0)
        ret_3m = _safe_float(((price / float(ind["Close"].iloc[-64])) - 1.0) * 100.0)

        rs_1w = _safe_float(ret_1w - nsei_1w)
        rs_1m = _safe_float(ret_1m - nsei_1m)
        rs_3m = _safe_float(ret_3m - nsei_3m)

        ema20 = _safe_float(latest["EMA20"], price)
        ema50 = _safe_float(latest["EMA50"], price)
        ema200 = _safe_float(latest["EMA200"], price)
        rsi14 = _safe_float(latest["RSI14"], 50.0)

        if rs_1m > 0 and rs_3m > 0:
            quadrant = "Leading"
            q_rank = 1
        elif rs_1m > 0 and rs_3m <= 0:
            quadrant = "Improving"
            q_rank = 2
        elif rs_1m <= 0 and rs_3m > 0:
            quadrant = "Weakening"
            q_rank = 3
        else:
            quadrant = "Lagging"
            q_rank = 4

        # Composite momentum score for sorting rotation leaders
        rot_score = _safe_float(rs_1m * 0.55 + rs_3m * 0.30 + rs_1w * 0.15)

        rows.append(
            {
                "symbol": meta["symbol"],
                "name": meta["name"],
                "sector_match": meta["sector_match"],
                "price": price,
                "change_1d_pct": chg_1d,
                "ret_1w_pct": ret_1w,
                "ret_1m_pct": ret_1m,
                "ret_3m_pct": ret_3m,
                "rs_1w_pct": rs_1w,
                "rs_1m_pct": rs_1m,
                "rs_3m_pct": rs_3m,
                "rsi14": rsi14,
                "above_20ema": price > ema20,
                "above_50ema": price > ema50,
                "above_200ema": price > ema200,
                "quadrant": quadrant,
                "q_rank": q_rank,
                "rotation_score": rot_score,
            }
        )

    rows.sort(key=lambda r: (r["q_rank"], -r["rotation_score"]))

    above_50_cnt = sum(1 for r in rows if r["above_50ema"])
    sector_leaders = compute_sector_leaders(rows, nsei_1m=nsei_1m, nsei_3m=nsei_3m)

    result = {
        "nifty_1w_pct": nsei_1w,
        "nifty_1m_pct": nsei_1m,
        "nifty_3m_pct": nsei_3m,
        "sectors": rows,
        "sector_leaders": sector_leaders,
        "leading_count": sum(1 for r in rows if r["quadrant"] == "Leading"),
        "improving_count": sum(1 for r in rows if r["quadrant"] == "Improving"),
        "weakening_count": sum(1 for r in rows if r["quadrant"] == "Weakening"),
        "lagging_count": sum(1 for r in rows if r["quadrant"] == "Lagging"),
        "breadth_above_50ema_pct": round((above_50_cnt / max(len(rows), 1)) * 100.0, 0),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    with _sector_lock:
        _sector_cache["data"] = result
        _sector_cache["ts"] = time.time()
    return result


def compute_sector_leaders(
    rotation_rows: list[dict[str, Any]],
    nsei_1m: float = 0.0,
    nsei_3m: float = 0.0,
) -> list[dict[str, Any]]:
    """
    Identify Top 4 live Sector-Wise Leaders across all 10 major NSE sectors by combining:
    - Live 1M / 3M price momentum & Relative Strength vs NIFTY 50 (single fast batch download)
    - Latest AI Predictor ML Win Probabilities (if trained)
    - Latest NIFTY Scanner / Cached Fundamental quality scores
    - Portfolio ownership tags
    """
    holding_map = get_holding_map()

    # Load latest AI predictions & latest scanner results from SQLite state for rich enrichment
    ml_map: dict[str, dict[str, Any]] = {}
    ml_state = get_portfolio_state("latest_ml_prediction")
    if isinstance(ml_state, dict):
        for p in ml_state.get("predictions", []):
            ml_map[str(p.get("symbol", "")).upper()] = p

    # Map sector_match -> best RRG quadrant & 1M RS
    quad_map: dict[str, dict[str, Any]] = {}
    for r in rotation_rows:
        sm = r.get("sector_match", "")
        if sm not in quad_map or r["q_rank"] < quad_map[sm]["q_rank"]:
            quad_map[sm] = r

    all_stocks = get_sector_leaders_universe()
    yf_syms = [s["yf_symbol"] for s in all_stocks]

    try:
        batch = yf.download(
            tickers=" ".join(yf_syms),
            period="6mo",
            interval="1d",
            group_by="ticker",
            auto_adjust=True,
            threads=True,
            progress=False,
        )
    except Exception as exc:
        logger.warning("Sector leaders batch download failed: %s", exc)
        batch = pd.DataFrame()

    sector_groups: list[dict[str, Any]] = []
    for sector_name, pairs in CURATED_SECTOR_LEADERS.items():
        leaders: list[dict[str, Any]] = []
        for sym, cname in pairs:
            su = sym.upper()
            df = _extract_symbol_df(batch, f"{su}.NS", single_ticker=False)
            price = 0.0
            chg_1d = ret_1m = ret_3m = rs_1m = rs_3m = rsi14 = 0.0
            above_50 = False
            above_200 = False

            if df is not None and len(df) >= 25:
                c = df["Close"].dropna().astype(float)
                if len(c) >= 25:
                    price = _safe_float(c.iloc[-1])
                    prev_p = _safe_float(c.iloc[-2], price)
                    chg_1d = _safe_float(((price - prev_p) / prev_p) * 100.0) if prev_p > 0 else 0.0
                    p1m = float(c.iloc[-22]) if len(c) >= 22 else float(c.iloc[0])
                    p3m = float(c.iloc[-64]) if len(c) >= 64 else float(c.iloc[0])
                    ret_1m = _safe_float(((price / p1m) - 1.0) * 100.0) if p1m > 0 else 0.0
                    ret_3m = _safe_float(((price / p3m) - 1.0) * 100.0) if p3m > 0 else 0.0
                    rs_1m = _safe_float(ret_1m - nsei_1m)
                    rs_3m = _safe_float(ret_3m - nsei_3m)
                    ema50 = float(c.ewm(span=50, adjust=False).mean().iloc[-1])
                    ema200 = float(c.ewm(span=min(len(c), 120), adjust=False).mean().iloc[-1])
                    above_50 = price > ema50
                    above_200 = price > ema200
                    delta = c.diff()
                    gain = delta.clip(lower=0).rolling(14).mean()
                    loss = (-delta.clip(upper=0)).rolling(14).mean()
                    rs_val = (gain / loss.replace(0, pd.NA)).iloc[-1]
                    if pd.notna(rs_val):
                        rsi14 = _safe_float(100.0 - (100.0 / (1.0 + float(rs_val))), 50.0)

            if price <= 0:
                continue

            ml_it = ml_map.get(su)
            cached_f = get_cached_fundamental(su, ttl_seconds=604800) or {}
            fund_score = float(
                (ml_it.get("fundamental_score") if ml_it else None)
                or cached_f.get("fundamental_score")
                or 65.0
            )
            ml_prob = ml_it.get("ml_win_prob_pct") if ml_it else None
            ml_edge = ml_it.get("ml_edge_pct") if ml_it else None
            setup_type = (ml_it.get("setup_type") if ml_it else None) or (
                "Uptrend Leader" if (above_50 and rs_1m > 0) else ("Base / Pullback" if above_50 else "Consolidating")
            )

            # Leader Composite Score (0 - 100): RS momentum + Trend + Quality + AI ML bonus
            rs_score = max(0.0, min(100.0, 50.0 + rs_1m * 2.2 + rs_3m * 1.1))
            trend_score = (35.0 if above_50 else 10.0) + (25.0 if above_200 else 5.0) + (20.0 if 50 <= rsi14 <= 72 else 8.0)
            ml_component = float(ml_prob) if ml_prob is not None else rs_score
            leader_score = round(
                0.40 * rs_score + 0.25 * min(100.0, trend_score) + 0.20 * fund_score + 0.15 * ml_component,
                1,
            )

            leaders.append(
                {
                    "symbol": su,
                    "company_name": cached_f.get("company_name") or cname,
                    "sector": sector_name,
                    "price": round(price, 2),
                    "change_1d_pct": round(chg_1d, 2),
                    "ret_1m_pct": round(ret_1m, 1),
                    "ret_3m_pct": round(ret_3m, 1),
                    "rs_1m_pct": round(rs_1m, 1),
                    "rs_3m_pct": round(rs_3m, 1),
                    "rsi14": round(rsi14, 1),
                    "above_50ema": above_50,
                    "setup_type": setup_type,
                    "fundamental_score": round(fund_score, 1),
                    "ml_win_prob_pct": ml_prob,
                    "ml_edge_pct": ml_edge,
                    "is_owned": su in holding_map,
                    "leader_score": leader_score,
                }
            )

        leaders.sort(key=lambda x: (x["leader_score"], x["rs_1m_pct"]), reverse=True)
        q_info = quad_map.get(sector_name)
        sector_groups.append(
            {
                "sector": sector_name,
                "index_name": q_info["name"] if q_info else sector_name,
                "quadrant": q_info["quadrant"] if q_info else "Neutral",
                "q_rank": q_info["q_rank"] if q_info else 3,
                "sector_rs_1m_pct": q_info["rs_1m_pct"] if q_info else 0.0,
                "sector_ret_1m_pct": q_info["ret_1m_pct"] if q_info else 0.0,
                "leaders": leaders[:4],
                "total_tracked": len(leaders),
            }
        )

    sector_groups.sort(key=lambda g: (g["q_rank"], -g["sector_rs_1m_pct"]))
    return sector_groups
