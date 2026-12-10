import logging
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Optional

import requests

from .cache import get_portfolio_state, save_portfolio_state
from .portfolio import get_holding_map
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

FREE_RSS_FEEDS: list[dict[str, str]] = [
    {
        "id": "et_stocks",
        "name": "ET Stocks",
        "category": "news",
        "url": "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
    },
    {
        "id": "et_recos",
        "name": "ET Broker Calls",
        "category": "broker",
        "url": "https://economictimes.indiatimes.com/markets/stocks/recos/rssfeeds/3053611.cms",
    },
    {
        "id": "et_earnings",
        "name": "ET Earnings",
        "category": "earnings",
        "url": "https://economictimes.indiatimes.com/markets/stocks/earnings/rssfeeds/2146843.cms",
    },
    {
        "id": "livemint",
        "name": "LiveMint Markets",
        "category": "news",
        "url": "https://www.livemint.com/rss/markets",
    },
    {
        "id": "mc_buzz",
        "name": "Moneycontrol Buzz",
        "category": "buzz",
        "url": "https://www.moneycontrol.com/rss/buzzingstocks.xml",
    },
    {
        "id": "gnews_nse",
        "name": "Google News NSE",
        "category": "news",
        "url": "https://news.google.com/rss/search?q=NSE+stock+OR+NIFTY+breakout+OR+order+win+India+when:2d&hl=en-IN&gl=IN&ceid=IN:en",
    },
]

# Finance-specific Indian equity catalyst & sentiment lexicons
BULLISH_RULES: list[tuple[str, float, str]] = [
    (r"\b(buy call|buy rating|strong buy|accumulate|outperform|overweight|top pick|target price|upside)\b", 22.0, "Broker Buy Call"),
    (r"\b(bags? order|order win|wins? contract|wins? order|loa|letter of award|deal win|mega order|new contract)\b", 26.0, "Order Win"),
    (r"\b(profit jumps?|profit surges?|profit rises?|pat up|beats? estimates?|strong q[1-4]|record revenue|margin expansion)\b", 24.0, "Strong Results"),
    (r"\b(usfda approval|gets? approval|nod for|launches?|capacity expansion|joint venture|strategic partnership|acquisition)\b", 18.0, "Growth Catalyst"),
    (r"\b(buyback|bonus issue|dividend|promoter buys?|stake hike|block deal|bulk deal|fii buying)\b", 15.0, "Corporate Action"),
    (r"\b(surges?|rallies?|jumps?|soars?|zooms?|breakout|52-week high|all-time high|gains? \d+%)\b", 14.0, "Momentum Buzz"),
    (r"\b(upgrade[ds]?|raises? target|hikes? target|bullish)\b", 18.0, "Upgrade"),
]

BEARISH_RULES: list[tuple[str, float, str]] = [
    (r"\b(sell call|sell rating|downgrade[ds]?|underperform|underweight|reduce rating|cuts? target|bearish)\b", -22.0, "Downgrade / Sell"),
    (r"\b(sebi|penalty|raid|probe|investigation|fraud|default|insolvency|resigns?|auditor exit|pledge)\b", -30.0, "Regulatory / Gov Risk"),
    (r"\b(usfda warning|import alert|form 483|plant shutdown|recall|accident|fire at)\b", -26.0, "Operational Risk"),
    (r"\b(profit falls?|profit drops?|profit plunges?|net loss|misses? estimates?|weak guidance|margin pressure|revenue drops?)\b", -24.0, "Weak Results"),
    (r"\b(slumps?|tumbles?|plunges?|crashes?|tanks?|sinks?|52-week low|falls? \d+%)\b", -14.0, "Selloff Pressure"),
    (r"\b(promoter sells?|stake sale|ofs at discount|block deal discount)\b", -12.0, "Supply Overhang"),
]

# Short / common English tickers that must ONLY match via full company name or explicit NSE/stock context
AMBIGUOUS_SHORT_SYMBOLS = {
    "LT", "BEL", "HAL", "ITC", "TCS", "BSE", "SRF", "PNB", "IOC", "GAIL", "BPCL",
    "ONGC", "NTPC", "NMDC", "SAIL", "BHEL", "DLF", "ABB", "ACI", "IRB", "KEC",
    "M&M", "VEDL", "PFC", "REC", "IDEA", "OIL", "FACT", "STAR", "PAGE", "RAIN",
    "CASTROL", "SOLAR", "METRO", "TRENT", "TITAN", "APOLLO", "FEDERAL", "UNION",
    "CANARA", "INDIAN", "POWER", "FORCE", "DELTA", "VIP", "RAYMOND", "ORIENT",
}

# High-value Indian company headline aliases -> exact NSE symbol
EXTRA_ALIASES: dict[str, str] = {
    "reliance industries": "RELIANCE",
    "hdfc bank": "HDFCBANK",
    "icici bank": "ICICIBANK",
    "axis bank": "AXISBANK",
    "kotak mahindra": "KOTAKBANK",
    "state bank of india": "SBIN",
    "sbi ": "SBIN",
    "larsen & toubro": "LT",
    "l&t": "LT",
    "bharti airtel": "BHARTIARTL",
    "airtel": "BHARTIARTL",
    "infosys": "INFY",
    "tata consultancy": "TCS",
    "hcl tech": "HCLTECH",
    "hcltech": "HCLTECH",
    "wipro": "WIPRO",
    "tech mahindra": "TECHM",
    "ltimindtree": "LTM",
    "bajaj finance": "BAJFINANCE",
    "bajaj finserv": "BAJAJFINSV",
    "bajaj auto": "BAJAJ-AUTO",
    "maruti suzuki": "MARUTI",
    "mahindra & mahindra": "M&M",
    "eicher motors": "EICHERMOT",
    "sun pharma": "SUNPHARMA",
    "apollo hospitals": "APOLLOHOSP",
    "dr reddy": "DRREDDY",
    "cipla": "CIPLA",
    "mankind pharma": "MANKIND",
    "hindustan aeronautics": "HAL",
    "bharat electronics": "BEL",
    "adani ports": "ADANIPORTS",
    "adani enterprises": "ADANIENT",
    "adani energy": "ADANIENSOL",
    "adani power": "ADANIPOWER",
    "tata power": "TATAPOWER",
    "tata steel": "TATASTEEL",
    "tata elxsi": "TATAELXSI",
    "tata consumer": "TATACONSUM",
    "tata motors": "TMPV",
    "dixon tech": "DIXON",
    "kaynes tech": "KAYNES",
    "apar industries": "APARINDS",
    "welspun corp": "WELCORP",
    "solar industries": "SOLARINDS",
    "federal bank": "FEDERALBNK",
    "bank of baroda": "BANKBARODA",
    "punjab national bank": "PNB",
    "canara bank": "CANBK",
    "coal india": "COALINDIA",
    "power grid": "POWERGRID",
    "hindustan copper": "HINDCOPPER",
    "hindustan unilever": "HINDUNILVR",
    "asian paints": "ASIANPAINT",
    "titan company": "TITAN",
    "trent ltd": "TRENT",
    "avenue supermarts": "DMART",
    "dmart": "DMART",
    "interglobe aviation": "INDIGO",
    "indigo": "INDIGO",
    "motilal oswal": "MOTILALOFS",
    "jio financial": "JIOFIN",
    "persistent systems": "PERSISTENT",
    "zomato": "ETERNAL",
    "eternal": "ETERNAL",
    "kec international": "KEC",
    "genus power": "GENUSPOWER",
    "data patterns": "DATAPATTNS",
    "mazagon dock": "MAZDOCK",
    "bharat heavy electricals": "BHEL",
    "bhel": "BHEL",
    "oil and natural gas": "ONGC",
    "bharat petroleum": "BPCL",
    "indian oil": "IOC",
    "gail india": "GAIL",
    "sagility": "SAGILITY",
    "zensar": "ZENSARTECH",
    "amara raja": "ARE&M",
    "pi industries": "PIIND",
    "blue star": "BLUESTARCO",
    "voltas": "VOLTAS",
    "cdsl": "CDSL",
    "bse ltd": "BSE",
    "lic ": "LICI",
    "shriram finance": "SHRIRAMFIN",
    "chola finance": "CHOLAFIN",
    "varun beverages": "VBL",
    "suzlon": "SUZLON",
    "vodafone idea": "IDEA",
    "itc ltd": "ITC",
    "itc ": "ITC",
    "ntpc": "NTPC",
    "nmdc": "NMDC",
    "hfcl": "HFCL",
    "nalco": "NATIONALUM",
    "national aluminium": "NATIONALUM",
}

_buzz_cache: dict[str, Any] = {"data": None, "ts": 0.0}
_buzz_lock = threading.Lock()


def _clean_html(text: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", text or "")
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def _fetch_one_rss(feed: dict[str, str]) -> list[dict[str, Any]]:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        )
    }
    out: list[dict[str, Any]] = []
    try:
        resp = requests.get(feed["url"], headers=headers, timeout=8)
        if resp.status_code != 200:
            return out
        root = ET.fromstring(resp.content)
        for item in root.findall(".//item")[:50]:
            title = _clean_html(item.findtext("title") or "")
            desc = _clean_html(item.findtext("description") or "")
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            if not title:
                continue
            out.append(
                {
                    "title": title,
                    "summary": desc[:240],
                    "url": link,
                    "published_at": pub[:22],
                    "source": feed["name"],
                    "category": feed["category"],
                }
            )
    except Exception as exc:
        logger.debug("RSS fetch failed for %s: %s", feed["name"], exc)
    return out


def _fetch_optional_x_tweets(symbols: list[str]) -> list[dict[str, Any]]:
    """Optional sanctioned X/Twitter API v2 search if user configures an official X_BEARER_TOKEN."""
    token = os.environ.get("X_BEARER_TOKEN") or get_portfolio_state("x_bearer_token")
    if not token or not isinstance(token, str) or len(token.strip()) < 20:
        return []
    out: list[dict[str, Any]] = []
    try:
        query_syms = " OR ".join(f"${s}" for s in symbols[:10])
        query = f"({query_syms}) (NSE OR NIFTY OR breakout OR results) -is:retweet lang:en"
        r = requests.get(
            "https://api.twitter.com/2/tweets/search/recent",
            headers={"Authorization": f"Bearer {token.strip()}"},
            params={"query": query, "max_results": 30, "tweet.fields": "created_at,public_metrics"},
            timeout=8,
        )
        if r.status_code == 200:
            for tw in r.json().get("data", []):
                out.append(
                    {
                        "title": _clean_html(tw.get("text") or "")[:200],
                        "summary": "",
                        "url": f"https://x.com/i/web/status/{tw.get('id', '')}",
                        "published_at": (tw.get("created_at") or "")[:16],
                        "source": "X / FinTwit",
                        "category": "social",
                    }
                )
    except Exception as exc:
        logger.debug("Optional X API fetch failed: %s", exc)
    return out


def _score_text(text: str) -> tuple[float, list[str]]:
    """Score headline/summary polarity delta (-60..+60) and detect catalyst tags."""
    low = text.lower()
    delta = 0.0
    tags: list[str] = []

    for pattern, pts, tag in BULLISH_RULES:
        if re.search(pattern, low):
            delta += pts
            if tag not in tags:
                tags.append(tag)

    for pattern, pts, tag in BEARISH_RULES:
        if re.search(pattern, low):
            delta += pts
            if tag not in tags:
                tags.append(tag)

    return max(-50.0, min(50.0, delta)), tags[:3]


def _build_symbol_matcher() -> tuple[dict[str, str], set[str]]:
    """Build phrase->symbol alias map + clean unambiguous NSE ticker set from NIFTY 500 + user portfolio."""
    phrase_to_sym: dict[str, str] = dict(EXTRA_ALIASES)
    clean_tickers: set[str] = set()

    try:
        n500 = get_universe_stocks("nifty500")
        for st in n500:
            sym = st["symbol"].upper()
            if len(sym) >= 4 and sym not in AMBIGUOUS_SHORT_SYMBOLS:
                clean_tickers.add(sym)
            # Clean company name -> alias (e.g. "Pidilite Industries Ltd." -> "pidilite industries")
            nm = re.sub(r"\b(limited|ltd\.?|india|industries|enterprises|corp\.?|company|co\.?)\b", "", st.get("name", ""), flags=re.I)
            nm = re.sub(r"[^a-zA-Z0-9& ]+", " ", nm)
            nm = re.sub(r"\s+", " ", nm).strip().lower()
            if len(nm) >= 6 and nm not in phrase_to_sym:
                phrase_to_sym[nm] = sym
    except Exception:
        pass

    try:
        hmap = get_holding_map()
        for sym in hmap.keys():
            s = sym.upper()
            if len(s) >= 4 and " " not in s and s not in AMBIGUOUS_SHORT_SYMBOLS:
                clean_tickers.add(s)
    except Exception:
        pass

    return phrase_to_sym, clean_tickers


def _match_symbols_in_text(title: str, summary: str, phrase_to_sym: dict[str, str], clean_tickers: set[str]) -> set[str]:
    found: set[str] = set()
    full_low = f" {title} {summary} ".lower()
    title_upper = f" {title} "

    # 1. Alias phrase matches
    for phrase, sym in phrase_to_sym.items():
        if phrase in full_low:
            found.add(sym)

    # 2. Exact uppercase NSE ticker token in headline
    tokens = set(re.findall(r"\b[A-Z][A-Z0-9&-]{3,14}\b", title_upper))
    for tok in tokens:
        if tok in clean_tickers:
            found.add(tok)

    return found


def get_market_buzz(force_refresh: bool = False) -> dict[str, Any]:
    """
    Aggregate live free Indian financial news, broker buy/sell recommendations,
    Moneycontrol buzzing stocks, Google News NSE catalysts (+ optional X API)
    and compute stock-level Sentiment Scores (0-100) + Catalyst Tags.
    """
    with _buzz_lock:
        if not force_refresh and _buzz_cache["data"] and (time.time() - _buzz_cache["ts"]) < 900:
            return _buzz_cache["data"]

    articles: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_fetch_one_rss, f) for f in FREE_RSS_FEEDS]
        for fut in as_completed(futs):
            articles.extend(fut.result())

    # Optional sanctioned X API if token saved
    x_token_present = bool(os.environ.get("X_BEARER_TOKEN") or get_portfolio_state("x_bearer_token"))
    if x_token_present:
        articles.extend(_fetch_optional_x_tweets(["NIFTY", "RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS", "AXISBANK"]))

    # Deduplicate by normalized title
    seen_titles: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for a in articles:
        key = re.sub(r"[^a-z0-9]+", "", a["title"].lower())[:65]
        if not key or key in seen_titles:
            continue
        seen_titles.add(key)
        deduped.append(a)

    phrase_to_sym, clean_tickers = _build_symbol_matcher()
    holding_map = get_holding_map()

    by_symbol: dict[str, dict[str, Any]] = {}
    bullish_articles = 0
    bearish_articles = 0
    feed_highlights: list[dict[str, Any]] = []

    for art in deduped:
        text = f"{art['title']}. {art['summary']}"
        delta, tags = _score_text(text)
        # Boost slightly if from ET Broker Calls or Moneycontrol Buzz
        if art["category"] == "broker" and delta > 0:
            delta = min(50.0, delta + 6.0)
        if delta >= 10:
            bullish_articles += 1
        elif delta <= -10:
            bearish_articles += 1

        matched_syms = _match_symbols_in_text(art["title"], art["summary"], phrase_to_sym, clean_tickers)
        art_enriched = {
            **art,
            "sentiment_delta": round(delta, 1),
            "sentiment_label": "Bullish" if delta >= 10 else ("Bearish" if delta <= -10 else "Neutral"),
            "catalysts": tags,
            "symbols": sorted(matched_syms)[:4],
        }
        if matched_syms or tags:
            feed_highlights.append(art_enriched)

        for sym in matched_syms:
            if sym not in by_symbol:
                by_symbol[sym] = {
                    "symbol": sym,
                    "is_owned": sym in holding_map,
                    "mention_count": 0,
                    "deltas": [],
                    "catalysts": [],
                    "sources": set(),
                    "headlines": [],
                }
            rec = by_symbol[sym]
            rec["mention_count"] += 1
            rec["deltas"].append(delta)
            rec["sources"].add(art["source"])
            for t in tags:
                if t not in rec["catalysts"]:
                    rec["catalysts"].append(t)
            if len(rec["headlines"]) < 4:
                rec["headlines"].append(
                    {
                        "title": art["title"],
                        "source": art["source"],
                        "url": art["url"],
                        "published_at": art["published_at"],
                        "sentiment": art_enriched["sentiment_label"],
                    }
                )

    stock_buzz_list: list[dict[str, Any]] = []
    stock_buzz_map: dict[str, dict[str, Any]] = {}

    for sym, rec in by_symbol.items():
        avg_delta = sum(rec["deltas"]) / max(len(rec["deltas"]), 1)
        # Multi-mention conviction boost (capped)
        buzz_boost = min(10.0, (rec["mention_count"] - 1) * 3.5) * (1.0 if avg_delta >= 0 else -1.0)
        score = round(max(5.0, min(98.0, 50.0 + avg_delta + buzz_boost)), 1)
        if score >= 64:
            label = "Bullish"
        elif score >= 54:
            label = "Slightly Bullish"
        elif score <= 36:
            label = "Bearish"
        elif score <= 46:
            label = "Slightly Bearish"
        else:
            label = "Neutral"

        has_risk_flag = any(t in ("Regulatory / Gov Risk", "Operational Risk", "Downgrade / Sell", "Weak Results") for t in rec["catalysts"])
        entry = {
            "symbol": sym,
            "is_owned": rec["is_owned"],
            "mention_count": rec["mention_count"],
            "sentiment_score": score,
            "sentiment_label": label,
            "has_risk_flag": has_risk_flag,
            "catalysts": rec["catalysts"][:4],
            "sources": sorted(rec["sources"]),
            "headlines": rec["headlines"],
        }
        stock_buzz_list.append(entry)
        stock_buzz_map[sym] = entry

    stock_buzz_list.sort(key=lambda x: (-x["mention_count"], -abs(x["sentiment_score"] - 50.0)))

    total_scored = max(bullish_articles + bearish_articles, 1)
    market_mood_score = round((bullish_articles / total_scored) * 100.0, 0)
    market_mood = "Bullish" if market_mood_score >= 60 else ("Bearish" if market_mood_score <= 40 else "Balanced")

    portfolio_buzz = [x for x in stock_buzz_list if x["is_owned"]]
    bullish_catalysts = sorted(
        [x for x in stock_buzz_list if x["sentiment_score"] >= 60],
        key=lambda x: (-x["sentiment_score"], -x["mention_count"]),
    )[:15]
    bearish_alerts = sorted(
        [x for x in stock_buzz_list if x["sentiment_score"] <= 42 or x["has_risk_flag"]],
        key=lambda x: (x["sentiment_score"], -x["mention_count"]),
    )[:12]

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "sources_active": [f["name"] for f in FREE_RSS_FEEDS] + (["X / FinTwit"] if x_token_present else []),
        "x_api_configured": x_token_present,
        "total_articles": len(deduped),
        "stocks_mentioned": len(stock_buzz_list),
        "market_mood_score": market_mood_score,
        "market_mood": market_mood,
        "bullish_articles": bullish_articles,
        "bearish_articles": bearish_articles,
        "portfolio_buzz": portfolio_buzz[:15],
        "bullish_catalysts": bullish_catalysts,
        "bearish_alerts": bearish_alerts,
        "top_headlines": feed_highlights[:25],
        "by_symbol": stock_buzz_map,
    }

    with _buzz_lock:
        _buzz_cache["data"] = result
        _buzz_cache["ts"] = time.time()
    save_portfolio_state("latest_market_buzz", {k: v for k, v in result.items() if k != "by_symbol"})
    return result


def get_stock_live_sentiment(symbol: str, company_name: str = "") -> dict[str, Any]:
    """Fetch targeted live Google News India RSS + cached market buzz for a single stock drawer."""
    clean_sym = symbol.strip().upper()
    buzz = get_market_buzz(force_refresh=False)
    existing = (buzz.get("by_symbol") or {}).get(clean_sym)

    # Also pull targeted 7-day Google News India RSS for this specific stock
    q_term = company_name.replace("Limited", "").replace("Ltd.", "").strip() if company_name else clean_sym
    q_str = requests.utils.quote(f'"{q_term}" OR "{clean_sym}" NSE stock India when:7d')
    url = f"https://news.google.com/rss/search?q={q_str}&hl=en-IN&gl=IN&ceid=IN:en"
    targeted = _fetch_one_rss({"id": "gnews_stock", "name": "Google News India", "category": "news", "url": url})[:6]

    headlines = list(existing["headlines"]) if existing else []
    seen = {re.sub(r"[^a-z0-9]+", "", h["title"].lower())[:50] for h in headlines}
    deltas = []
    catalysts = list(existing["catalysts"]) if existing else []

    if existing:
        deltas.append(existing["sentiment_score"] - 50.0)

    for art in targeted:
        key = re.sub(r"[^a-z0-9]+", "", art["title"].lower())[:50]
        if key in seen:
            continue
        seen.add(key)
        delta, tags = _score_text(f"{art['title']}. {art['summary']}")
        deltas.append(delta)
        for t in tags:
            if t not in catalysts:
                catalysts.append(t)
        headlines.append(
            {
                "title": art["title"],
                "source": art["source"],
                "url": art["url"],
                "published_at": art["published_at"],
                "sentiment": "Bullish" if delta >= 10 else ("Bearish" if delta <= -10 else "Neutral"),
            }
        )

    avg_d = sum(deltas) / len(deltas) if deltas else 0.0
    score = round(max(10.0, min(95.0, 50.0 + avg_d)), 1)
    label = "Bullish" if score >= 62 else ("Bearish" if score <= 38 else "Neutral")

    return {
        "sentiment_score": score,
        "sentiment_label": label,
        "mention_count": len(headlines),
        "catalysts": catalysts[:4],
        "headlines": headlines[:6],
    }


def save_x_bearer_token(token: str) -> dict[str, Any]:
    clean = token.strip()
    save_portfolio_state("x_bearer_token", clean if clean else None)
    with _buzz_lock:
        _buzz_cache["data"] = None
        _buzz_cache["ts"] = 0.0
    return {"x_api_configured": bool(clean)}
