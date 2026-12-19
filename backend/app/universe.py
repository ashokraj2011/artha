import csv
import io
import logging
from typing import Any

import requests

from .cache import get_cached_universe, set_cached_universe

logger = logging.getLogger(__name__)

UNIVERSE_CONFIG: dict[str, dict[str, str]] = {
    "nifty50": {
        "name": "NIFTY 50",
        "description": "India's top 50 blue-chip large-cap leaders",
        "url": "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv",
        "tier": "NIFTY 50",
    },
    "nifty100": {
        "name": "NIFTY 100",
        "description": "NIFTY 50 + NIFTY Next 50 large-cap universe",
        "url": "https://nsearchives.nseindia.com/content/indices/ind_nifty100list.csv",
        "tier": "NIFTY 100",
    },
    "nifty200": {
        "name": "NIFTY 200",
        "description": "Large & established mid-cap NSE leaders",
        "url": "https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv",
        "tier": "NIFTY 200",
    },
    "nifty500": {
        "name": "NIFTY 500",
        "description": "Broad NSE market across large, mid & small caps",
        "url": "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
        "tier": "NIFTY 500",
    },
    "niftymidcap150": {
        "name": "NIFTY Midcap 150",
        "description": "NSE mid caps (ranks 101-250 by full market cap)",
        "url": "https://nsearchives.nseindia.com/content/indices/ind_niftymidcap150list.csv",
        "tier": "Midcap 150",
    },
    "niftysmallcap250": {
        "name": "NIFTY Smallcap 250",
        "description": "NSE small caps (ranks 251-500 by full market cap)",
        "url": "https://nsearchives.nseindia.com/content/indices/ind_niftysmallcap250list.csv",
        "tier": "Smallcap 250",
    },
}

# Curated fallback list (NIFTY 50 + NIFTY Next 50 + major NIFTY 200 leaders)
# Used only if NSE archive CSV endpoints are temporarily unavailable.
FALLBACK_NIFTY50: list[dict[str, str]] = [
    {"symbol": "RELIANCE", "name": "Reliance Industries Ltd.", "industry": "Oil Gas & Consumable Fuels"},
    {"symbol": "TCS", "name": "Tata Consultancy Services Ltd.", "industry": "Information Technology"},
    {"symbol": "HDFCBANK", "name": "HDFC Bank Ltd.", "industry": "Financial Services"},
    {"symbol": "ICICIBANK", "name": "ICICI Bank Ltd.", "industry": "Financial Services"},
    {"symbol": "INFY", "name": "Infosys Ltd.", "industry": "Information Technology"},
    {"symbol": "BHARTIARTL", "name": "Bharti Airtel Ltd.", "industry": "Telecommunication"},
    {"symbol": "SBIN", "name": "State Bank of India", "industry": "Financial Services"},
    {"symbol": "LT", "name": "Larsen & Toubro Ltd.", "industry": "Construction"},
    {"symbol": "ITC", "name": "ITC Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "HINDUNILVR", "name": "Hindustan Unilever Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "BAJFINANCE", "name": "Bajaj Finance Ltd.", "industry": "Financial Services"},
    {"symbol": "KOTAKBANK", "name": "Kotak Mahindra Bank Ltd.", "industry": "Financial Services"},
    {"symbol": "AXISBANK", "name": "Axis Bank Ltd.", "industry": "Financial Services"},
    {"symbol": "MARUTI", "name": "Maruti Suzuki India Ltd.", "industry": "Automobile and Auto Components"},
    {"symbol": "SUNPHARMA", "name": "Sun Pharmaceutical Industries Ltd.", "industry": "Healthcare"},
    {"symbol": "M&M", "name": "Mahindra & Mahindra Ltd.", "industry": "Automobile and Auto Components"},
    {"symbol": "HCLTECH", "name": "HCL Technologies Ltd.", "industry": "Information Technology"},
    {"symbol": "NTPC", "name": "NTPC Ltd.", "industry": "Power"},
    {"symbol": "TITAN", "name": "Titan Company Ltd.", "industry": "Consumer Durables"},
    {"symbol": "ULTRACEMCO", "name": "UltraTech Cement Ltd.", "industry": "Construction Materials"},
    {"symbol": "TATAMOTORS", "name": "Tata Motors Ltd.", "industry": "Automobile and Auto Components"},
    {"symbol": "ONGC", "name": "Oil & Natural Gas Corporation Ltd.", "industry": "Oil Gas & Consumable Fuels"},
    {"symbol": "POWERGRID", "name": "Power Grid Corporation of India Ltd.", "industry": "Power"},
    {"symbol": "ADANIPORTS", "name": "Adani Ports and Special Economic Zone Ltd.", "industry": "Services"},
    {"symbol": "COALINDIA", "name": "Coal India Ltd.", "industry": "Oil Gas & Consumable Fuels"},
    {"symbol": "BAJAJFINSV", "name": "Bajaj Finserv Ltd.", "industry": "Financial Services"},
    {"symbol": "WIPRO", "name": "Wipro Ltd.", "industry": "Information Technology"},
    {"symbol": "ASIANPAINT", "name": "Asian Paints Ltd.", "industry": "Consumer Durables"},
    {"symbol": "JSWSTEEL", "name": "JSW Steel Ltd.", "industry": "Metals & Mining"},
    {"symbol": "BAJAJ-AUTO", "name": "Bajaj Auto Ltd.", "industry": "Automobile and Auto Components"},
    {"symbol": "TRENT", "name": "Trent Ltd.", "industry": "Consumer Services"},
    {"symbol": "BEL", "name": "Bharat Electronics Ltd.", "industry": "Capital Goods"},
    {"symbol": "TATASTEEL", "name": "Tata Steel Ltd.", "industry": "Metals & Mining"},
    {"symbol": "NESTLEIND", "name": "Nestle India Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "GRASIM", "name": "Grasim Industries Ltd.", "industry": "Construction Materials"},
    {"symbol": "TECHM", "name": "Tech Mahindra Ltd.", "industry": "Information Technology"},
    {"symbol": "HINDALCO", "name": "Hindalco Industries Ltd.", "industry": "Metals & Mining"},
    {"symbol": "EICHERMOT", "name": "Eicher Motors Ltd.", "industry": "Automobile and Auto Components"},
    {"symbol": "SBILIFE", "name": "SBI Life Insurance Company Ltd.", "industry": "Financial Services"},
    {"symbol": "HDFCLIFE", "name": "HDFC Life Insurance Company Ltd.", "industry": "Financial Services"},
    {"symbol": "CIPLA", "name": "Cipla Ltd.", "industry": "Healthcare"},
    {"symbol": "DRREDDY", "name": "Dr. Reddy's Laboratories Ltd.", "industry": "Healthcare"},
    {"symbol": "APOLLOHOSP", "name": "Apollo Hospitals Enterprise Ltd.", "industry": "Healthcare"},
    {"symbol": "SHRIRAMFIN", "name": "Shriram Finance Ltd.", "industry": "Financial Services"},
    {"symbol": "TATACONSUM", "name": "Tata Consumer Products Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "HEROMOTOCO", "name": "Hero MotoCorp Ltd.", "industry": "Automobile and Auto Components"},
    {"symbol": "ADANIENT", "name": "Adani Enterprises Ltd.", "industry": "Metals & Mining"},
    {"symbol": "JIOFIN", "name": "Jio Financial Services Ltd.", "industry": "Financial Services"},
    {"symbol": "INDUSINDBK", "name": "IndusInd Bank Ltd.", "industry": "Financial Services"},
    {"symbol": "ETERNAL", "name": "Eternal Ltd.", "industry": "Consumer Services"},
]

FALLBACK_NEXT50: list[dict[str, str]] = [
    {"symbol": "HAL", "name": "Hindustan Aeronautics Ltd.", "industry": "Capital Goods"},
    {"symbol": "DLF", "name": "DLF Ltd.", "industry": "Realty"},
    {"symbol": "SIEMENS", "name": "Siemens Ltd.", "industry": "Capital Goods"},
    {"symbol": "ABB", "name": "ABB India Ltd.", "industry": "Capital Goods"},
    {"symbol": "PIDILITIND", "name": "Pidilite Industries Ltd.", "industry": "Chemicals"},
    {"symbol": "DIVISLAB", "name": "Divi's Laboratories Ltd.", "industry": "Healthcare"},
    {"symbol": "INDIGO", "name": "InterGlobe Aviation Ltd.", "industry": "Services"},
    {"symbol": "VBL", "name": "Varun Beverages Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "CHOLAFIN", "name": "Cholamandalam Investment and Finance Co. Ltd.", "industry": "Financial Services"},
    {"symbol": "TVSMOTOR", "name": "TVS Motor Company Ltd.", "industry": "Automobile and Auto Components"},
    {"symbol": "HAVELLS", "name": "Havells India Ltd.", "industry": "Consumer Durables"},
    {"symbol": "BAJAJHLDNG", "name": "Bajaj Holdings & Investment Ltd.", "industry": "Financial Services"},
    {"symbol": "IOC", "name": "Indian Oil Corporation Ltd.", "industry": "Oil Gas & Consumable Fuels"},
    {"symbol": "BPCL", "name": "Bharat Petroleum Corporation Ltd.", "industry": "Oil Gas & Consumable Fuels"},
    {"symbol": "GAIL", "name": "GAIL (India) Ltd.", "industry": "Oil Gas & Consumable Fuels"},
    {"symbol": "PFC", "name": "Power Finance Corporation Ltd.", "industry": "Financial Services"},
    {"symbol": "RECLTD", "name": "REC Ltd.", "industry": "Financial Services"},
    {"symbol": "BANKBARODA", "name": "Bank of Baroda", "industry": "Financial Services"},
    {"symbol": "PNB", "name": "Punjab National Bank", "industry": "Financial Services"},
    {"symbol": "CANBK", "name": "Canara Bank", "industry": "Financial Services"},
    {"symbol": "VEDL", "name": "Vedanta Ltd.", "industry": "Metals & Mining"},
    {"symbol": "AMBUJACEM", "name": "Ambuja Cements Ltd.", "industry": "Construction Materials"},
    {"symbol": "SHREECEM", "name": "Shree Cement Ltd.", "industry": "Construction Materials"},
    {"symbol": "GODREJCP", "name": "Godrej Consumer Products Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "DABUR", "name": "Dabur India Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "BRITANNIA", "name": "Britannia Industries Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "MARICO", "name": "Marico Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "COLPAL", "name": "Colgate-Palmolive (India) Ltd.", "industry": "Fast Moving Consumer Goods"},
    {"symbol": "ICICIGI", "name": "ICICI Lombard General Insurance Co. Ltd.", "industry": "Financial Services"},
    {"symbol": "ICICIPRULI", "name": "ICICI Prudential Life Insurance Co. Ltd.", "industry": "Financial Services"},
    {"symbol": "DMART", "name": "Avenue Supermarts Ltd.", "industry": "Consumer Services"},
    {"symbol": "NAUKRI", "name": "Info Edge (India) Ltd.", "industry": "Consumer Services"},
    {"symbol": "LTIM", "name": "LTIMindtree Ltd.", "industry": "Information Technology"},
    {"symbol": "PERSISTENT", "name": "Persistent Systems Ltd.", "industry": "Information Technology"},
    {"symbol": "COFORGE", "name": "Coforge Ltd.", "industry": "Information Technology"},
    {"symbol": "DIXON", "name": "Dixon Technologies (India) Ltd.", "industry": "Consumer Durables"},
    {"symbol": "POLYCAB", "name": "Polycab India Ltd.", "industry": "Capital Goods"},
    {"symbol": "CUMMINSIND", "name": "Cummins India Ltd.", "industry": "Capital Goods"},
    {"symbol": "CGPOWER", "name": "CG Power and Industrial Solutions Ltd.", "industry": "Capital Goods"},
    {"symbol": "TORNTPHARM", "name": "Torrent Pharmaceuticals Ltd.", "industry": "Healthcare"},
    {"symbol": "ZYDUSLIFE", "name": "Zydus Lifesciences Ltd.", "industry": "Healthcare"},
    {"symbol": "LUPIN", "name": "Lupin Ltd.", "industry": "Healthcare"},
    {"symbol": "MAXHEALTH", "name": "Max Healthcare Institute Ltd.", "industry": "Healthcare"},
    {"symbol": "BOSCHLTD", "name": "Bosch Ltd.", "industry": "Automobile and Auto Components"},
    {"symbol": "MOTHERSON", "name": "Samvardhana Motherson International Ltd.", "industry": "Automobile and Auto Components"},
    {"symbol": "TATAPOWER", "name": "Tata Power Company Ltd.", "industry": "Power"},
    {"symbol": "JINDALSTEL", "name": "Jindal Steel & Power Ltd.", "industry": "Metals & Mining"},
    {"symbol": "INDHOTEL", "name": "The Indian Hotels Company Ltd.", "industry": "Consumer Services"},
    {"symbol": "IRCTC", "name": "Indian Railway Catering And Tourism Corp. Ltd.", "industry": "Consumer Services"},
    {"symbol": "SRF", "name": "SRF Ltd.", "industry": "Chemicals"},
]


def _fetch_nse_csv(url: str) -> list[dict[str, str]]:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "Accept": "text/csv,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Referer": "https://www.niftyindices.com/",
    }
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()

    items: list[dict[str, str]] = []
    reader = csv.DictReader(io.StringIO(resp.text))
    seen: set[str] = set()
    for row in reader:
        symbol = (row.get("Symbol") or "").strip().upper()
        name = (row.get("Company Name") or "").strip()
        industry = (row.get("Industry") or "Diversified").strip()
        series = (row.get("Series") or "EQ").strip().upper()

        # Skip placeholder/dummy or invalid symbols
        if not symbol or symbol in seen:
            continue
        if symbol.startswith("DUMMY") or " " in symbol:
            continue
        if series and series not in ("EQ", "BE"):
            continue

        seen.add(symbol)
        items.append(
            {
                "symbol": symbol,
                "yf_symbol": f"{symbol}.NS",
                "name": name or symbol,
                "industry": industry or "Diversified",
            }
        )
    return items


def get_universe_stocks(universe_id: str, force_refresh: bool = False) -> list[dict[str, str]]:
    uid = universe_id.lower()
    if uid not in UNIVERSE_CONFIG:
        uid = "nifty200"

    if not force_refresh:
        cached = get_cached_universe(uid)
        if cached and len(cached) >= 40:
            return cached

    cfg = UNIVERSE_CONFIG[uid]
    try:
        items = _fetch_nse_csv(cfg["url"])
        if len(items) >= 40:
            # Tag tiers accurately using nifty50/nifty100/nifty200 membership when available
            n50_syms = _get_tier_symbols("nifty50") if uid != "nifty50" else {x["symbol"] for x in items}
            n100_syms = _get_tier_symbols("nifty100") if uid in ("nifty200", "nifty500") else set()
            n200_syms = _get_tier_symbols("nifty200") if uid == "nifty500" else set()

            for item in items:
                s = item["symbol"]
                if uid == "nifty50" or s in n50_syms:
                    item["index_tier"] = "NIFTY 50"
                elif uid == "nifty100" or s in n100_syms:
                    item["index_tier"] = "NIFTY 100"
                elif uid == "nifty200" or s in n200_syms:
                    item["index_tier"] = "NIFTY 200"
                else:
                    item["index_tier"] = "NIFTY 500"

            set_cached_universe(uid, items)
            return items
    except Exception as exc:
        logger.warning("Failed to fetch NSE CSV for %s: %s. Using fallback list.", uid, exc)

    # Fallback if NSE is unreachable
    fallback = list(FALLBACK_NIFTY50)
    if uid in ("nifty100", "nifty200", "nifty500"):
        fallback.extend(FALLBACK_NEXT50)
    n50_set = {x["symbol"] for x in FALLBACK_NIFTY50}
    result = []
    for item in fallback:
        result.append(
            {
                "symbol": item["symbol"],
                "yf_symbol": f"{item['symbol']}.NS",
                "name": item["name"],
                "industry": item["industry"],
                "index_tier": "NIFTY 50" if item["symbol"] in n50_set else "NIFTY 100",
            }
        )
    return result


def _get_tier_symbols(tier_uid: str) -> set[str]:
    cached = get_cached_universe(tier_uid)
    if cached:
        return {x["symbol"] for x in cached}
    try:
        items = _fetch_nse_csv(UNIVERSE_CONFIG[tier_uid]["url"])
        if len(items) >= 40:
            for it in items:
                it["index_tier"] = UNIVERSE_CONFIG[tier_uid]["tier"]
            set_cached_universe(tier_uid, items)
            return {x["symbol"] for x in items}
    except Exception:
        pass
    if tier_uid == "nifty50":
        return {x["symbol"] for x in FALLBACK_NIFTY50}
    return {x["symbol"] for x in FALLBACK_NIFTY50} | {x["symbol"] for x in FALLBACK_NEXT50}


def list_universes() -> list[dict[str, Any]]:
    out = []
    for uid, cfg in UNIVERSE_CONFIG.items():
        cached = get_cached_universe(uid)
        out.append(
            {
                "id": uid,
                "name": cfg["name"],
                "description": cfg["description"],
                "cached_count": len(cached) if cached else None,
            }
        )
    return out
