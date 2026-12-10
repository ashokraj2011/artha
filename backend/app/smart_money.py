import logging
import math
import re
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import requests
import yfinance as yf
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .cache import (
    get_cached_fundamental,
    get_portfolio_state,
    save_portfolio_state,
    set_cached_fundamental,
)
from .master_rank import compute_master_leaderboard
from .portfolio import get_holding_map, get_portfolio_snapshot
from .scanner import _extract_symbol_df
from .sentiment import _build_symbol_matcher, _match_symbols_in_text

logger = logging.getLogger(__name__)

SMART_MONEY_STATE_KEY = "smart_money_venn_ml_v2"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

ORDER_RSS_FEEDS: list[tuple[str, str]] = [
    (
        "GNews Order Wins",
        "https://news.google.com/rss/search?q=(%22bags+order%22+OR+%22bagged+order%22+OR+%22bags+orders%22)+NSE+crore+when:30d&hl=en-IN&gl=IN&ceid=IN:en",
    ),
    (
        "GNews Contract Wins",
        "https://news.google.com/rss/search?q=(%22wins+order%22+OR+%22secures+order%22+OR+%22order+worth%22+OR+%22contract+worth%22)+India+crore+when:30d&hl=en-IN&gl=IN&ceid=IN:en",
    ),
    (
        "GNews LoA & L1",
        "https://news.google.com/rss/search?q=(%22letter+of+award%22+OR+%22LoA%22+OR+%22L1+bidder%22+OR+%22work+order%22)+crore+stock+when:30d&hl=en-IN&gl=IN&ceid=IN:en",
    ),
    (
        "GNews Mega Orders",
        "https://news.google.com/rss/search?q=(%22order+book%22+OR+%22new+order%22+OR+%22defense+order%22+OR+%22solar+order%22)+NSE+crore+when:30d&hl=en-IN&gl=IN&ceid=IN:en",
    ),
]

ORDER_POS_KW = (
    "bagging",
    "bagged",
    "bags order",
    "bags ",
    "order win",
    "wins order",
    "won order",
    "secures order",
    "secured order",
    "receipt of order",
    "received order",
    "letter of award",
    "work order",
    "contract worth",
    "order worth",
    "l1 bidder",
    "award of contract",
    "orders/contracts",
    "pipe supply order",
    "supply order",
    "epc order",
    "mega order",
)

ORDER_NEG_KW = (
    "court",
    "sebi",
    "penalty",
    "gst",
    "tax order",
    "tribunal",
    "nclt",
    "high court",
    "supreme court",
    "adjudication",
    "show cause",
    "demand order",
    "assessment order",
    "stay order",
    "restraining order",
    "arbitration",
    "fine imposed",
    "price movement",
    "surveillance",
)

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _extract_order_value_cr(text: str) -> Optional[float]:
    """Extract order value in ₹ Crore from Indian financial headlines / filings."""
    if not text:
        return None
    t = text.replace(",", "")
    # Match ₹ / Rs / INR followed by number and crore / cr
    m = re.search(
        r"(?:₹|rs\.?|inr)\s*(\d+(?:\.\d+)?)\s*(?:-\s*\d+(?:\.\d+)?\s*)?(?:crore|cr\b)",
        t,
        flags=re.I,
    )
    if m:
        val = float(m.group(1))
        if 1.0 <= val <= 500000.0:
            return round(val, 1)

    # Match "$X million" or "USD X million" -> convert at ~₹86/USD -> Cr = M * 8.6
    m_usd_m = re.search(r"(?:\$|usd)\s*(\d+(?:\.\d+)?)\s*(?:million|mn|m\b)", t, flags=re.I)
    if m_usd_m:
        val = float(m_usd_m.group(1)) * 8.6
        if 1.0 <= val <= 500000.0:
            return round(val, 1)

    m_usd_b = re.search(r"(?:\$|usd)\s*(\d+(?:\.\d+)?)\s*(?:billion|bn\b)", t, flags=re.I)
    if m_usd_b:
        val = float(m_usd_b.group(1)) * 8600.0
        if 1.0 <= val <= 500000.0:
            return round(val, 1)

    # Match plain "worth 1286 crore"
    m2 = re.search(r"worth\s+(?:nearly|approx\.?|over|around)?\s*(?:₹|rs\.?)?\s*(\d+(?:\.\d+)?)\s*(?:crore|cr\b)", t, flags=re.I)
    if m2:
        val = float(m2.group(1))
        if 1.0 <= val <= 500000.0:
            return round(val, 1)
    return None


def _parse_quarter_end(label: str) -> Optional[str]:
    """Convert Screener header like 'Sep 2026' -> '2026-09-30'."""
    m = re.match(r"([A-Za-z]{3})\s+(\d{4})", label.strip())
    if not m:
        return None
    mon = MONTH_MAP.get(m.group(1).lower())
    yr = int(m.group(2))
    if not mon:
        return None
    last_day = 31 if mon in (1, 3, 5, 7, 8, 10, 12) else (28 if mon == 2 else 30)
    return f"{yr:04d}-{mon:02d}-{last_day:02d}"


def _parse_pct(s: str) -> Optional[float]:
    if not s:
        return None
    cleaned = s.replace("%", "").replace(",", "").strip()
    try:
        v = float(cleaned)
        return None if (math.isnan(v) or math.isinf(v)) else round(v, 2)
    except Exception:
        return None


def fetch_live_order_wins(known_symbols: set[str]) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """
    Combine official NSE Corporate Announcements (last 21 days) + 4 Google News India
    Order-Win RSS feeds to extract verified recent contract/order wins & ₹ Crore sizes.
    """
    alias_map, symbol_set = _build_symbol_matcher()
    symbol_set = symbol_set | known_symbols

    per_symbol: dict[str, dict[str, Any]] = {}
    feed_items: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    def _record(sym: str, title: str, source: str, date_str: str, url: str, val_cr: Optional[float], is_nse: bool) -> None:
        sym = sym.upper().strip()
        if not sym:
            return
        dedup = f"{sym}::{re.sub(r'[^a-z0-9]', '', title.lower())[:48]}"
        if dedup in seen_titles:
            return
        seen_titles.add(dedup)

        item = {
            "symbol": sym,
            "title": title[:190],
            "source": source,
            "date": date_str,
            "url": url,
            "value_cr": val_cr,
            "is_nse_filing": is_nse,
        }
        feed_items.append(item)

        bucket = per_symbol.setdefault(
            sym,
            {
                "symbol": sym,
                "order_count": 0,
                "total_order_cr": 0.0,
                "largest_order_cr": 0.0,
                "has_nse_filing": False,
                "orders": [],
            },
        )
        bucket["order_count"] += 1
        if is_nse:
            bucket["has_nse_filing"] = True
        if val_cr:
            # Avoid double-counting identical headline values from multiple news outlets
            existing_vals = [o["value_cr"] for o in bucket["orders"] if o.get("value_cr")]
            if not any(abs(val_cr - ev) <= max(2.0, val_cr * 0.03) for ev in existing_vals):
                bucket["total_order_cr"] = round(bucket["total_order_cr"] + val_cr, 1)
            bucket["largest_order_cr"] = max(bucket["largest_order_cr"], val_cr)
        if len(bucket["orders"]) < 4:
            bucket["orders"].append(item)

    # 1. Official NSE Corporate Announcements (last 21 days)
    try:
        sess = requests.Session()
        sess.headers.update({"User-Agent": UA, "Accept": "application/json", "Referer": "https://www.nseindia.com/"})
        sess.get("https://www.nseindia.com", timeout=8)
        d_to = datetime.now().strftime("%d-%m-%Y")
        d_from = (datetime.now() - timedelta(days=21)).strftime("%d-%m-%Y")
        r = sess.get(
            f"https://www.nseindia.com/api/corporate-announcements?index=equities&from_date={d_from}&to_date={d_to}",
            timeout=14,
        )
        if r.status_code == 200:
            arr = r.json()
            if isinstance(arr, list):
                for row in arr:
                    sym = str(row.get("symbol") or "").upper().strip()
                    desc = str(row.get("desc") or "")
                    txt = str(row.get("attchmntText") or "")
                    combined = f"{desc} {txt}".lower()
                    if any(nk in combined for nk in ORDER_NEG_KW):
                        continue
                    if any(pk in combined for pk in ("bagging/receiving of orders", "bagging", "letter of award", "award of contract", "receipt of order", "work order")):
                        val_cr = _extract_order_value_cr(f"{desc} {txt}")
                        title = txt.strip() if len(txt.strip()) > 15 else f"{sym}: {desc}"
                        url = str(row.get("attchmntFile") or f"https://www.nseindia.com/get-quotes/equity?symbol={sym}")
                        dt = str(row.get("an_dt") or "")[:11]
                        _record(sym, title, "NSE Filing", dt, url, val_cr, True)
    except Exception as exc:
        logger.warning("NSE corporate announcements fetch skipped: %s", exc)

    # 2. 4 Targeted Google News India Order-Win RSS Feeds (parallel)
    def _fetch_rss(name: str, url: str) -> list[tuple[str, str, str, str]]:
        out = []
        try:
            resp = requests.get(url, headers={"User-Agent": UA}, timeout=10)
            if resp.status_code != 200:
                return out
            root = ET.fromstring(resp.content)
            for it in root.findall(".//item")[:45]:
                title = (it.findtext("title") or "").strip()
                link = (it.findtext("link") or "").strip()
                pub = (it.findtext("pubDate") or "").strip()[:16]
                if title:
                    out.append((name, title, link, pub))
        except Exception:
            pass
        return out

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(_fetch_rss, nm, u) for nm, u in ORDER_RSS_FEEDS]
        for fut in as_completed(futs):
            for source_name, title, link, pub in fut.result():
                tl = title.lower()
                if any(nk in tl for nk in ORDER_NEG_KW):
                    continue
                if not any(pk in tl for pk in ORDER_POS_KW):
                    continue
                syms = list(_match_symbols_in_text(title, "", alias_map, symbol_set))
                val_cr = _extract_order_value_cr(title)
                for sym in syms[:2]:
                    _record(sym, title, source_name, pub, link, val_cr, False)

    # Sort feed items: NSE filings & largest ₹ Cr orders first
    feed_items.sort(
        key=lambda x: (1 if x["is_nse_filing"] else 0, x["value_cr"] or 0.0),
        reverse=True,
    )
    return per_symbol, feed_items[:45]


MF_EXCLUDE_KW = (
    "life insurance",
    "general insurance",
    "insurance co",
    "insurance corp",
    "assurance",
    "lici ",
    "endowment",
    "ulip",
    "isif ",
    "pension",
    "nps",
    "provident fund",
    "gic ",
    "general insurance",
    "reinsurance",
    "housing finance",
    "state bank of india",
    "bank of baroda",
    "bank of india",
    "punjab national bank",
    "canara bank",
    "central bank",
    "union bank",
    "indian bank",
)

MF_INCLUDE_KW = (
    "mutual fund",
    "trustee",
    "asset management",
    "amc",
    "fund",
    "etf",
    "nippon life india",
    "parag parikh",
    "ppfas",
    "mirae asset",
    "motilal oswal",
    "whiteoak",
    "quant ",
    "canara robeco",
    "aditya birla sun life",
    "bandhan",
    "sundaram",
    "invesco",
    "edelweiss",
    "franklin",
    "baroda bnp",
    "pgim",
    "360 one",
    "helios",
    "old bridge",
    "samco",
    "dsp ",
)


def _is_mutual_fund_entity(name: str) -> bool:
    low = f" {name.lower()} "
    if any(k in low for k in MF_EXCLUDE_KW):
        return False
    return any(k in low for k in MF_INCLUDE_KW)


def _short_mf_name(name: str) -> str:
    n = re.sub(r"\s+", " ", name).strip()
    low = n.lower()
    mapping = [
        ("sbi mutual", "SBI MF"),
        ("sbi nifty", "SBI MF"),
        ("sbi aggressive", "SBI MF"),
        ("sbi equity", "SBI MF"),
        ("sbi contra", "SBI MF"),
        ("sbi bluechip", "SBI MF"),
        ("sbi focused", "SBI MF"),
        ("sbi small", "SBI MF"),
        ("sbi midcap", "SBI MF"),
        ("sbi flexi", "SBI MF"),
        ("hdfc mutual", "HDFC MF"),
        ("hdfc trustee", "HDFC MF"),
        ("icici prudential", "ICICI Pru MF"),
        ("nippon life india", "Nippon India MF"),
        ("nippon india", "Nippon India MF"),
        ("uti mutual", "UTI MF"),
        ("uti -", "UTI MF"),
        ("kotak ", "Kotak MF"),
        ("axis mutual", "Axis MF"),
        ("parag parikh", "Parag Parikh MF"),
        ("ppfas", "Parag Parikh MF"),
        ("mirae asset", "Mirae Asset MF"),
        ("aditya birla sun life", "ABSL MF"),
        ("dsp ", "DSP MF"),
        ("motilal oswal", "Motilal Oswal MF"),
        ("quant ", "Quant MF"),
        ("canara robeco", "Canara Robeco MF"),
        ("tata mutual", "Tata MF"),
        ("bandhan ", "Bandhan MF"),
        ("sundaram ", "Sundaram MF"),
        ("invesco ", "Invesco MF"),
        ("edelweiss ", "Edelweiss MF"),
        ("franklin ", "Franklin MF"),
        ("hsbc ", "HSBC MF"),
        ("whiteoak", "WhiteOak MF"),
        ("360 one", "360 ONE MF"),
        ("pgim ", "PGIM MF"),
        ("baroda bnp", "Baroda BNP MF"),
        ("mahindra manulife", "Mahindra Manulife MF"),
    ]
    for pat, short in mapping:
        if pat in low:
            return short
    cleaned = re.sub(r"\b(mutual fund|trustee company|trustee|private limited|pvt\.? ltd\.?|limited|ltd\.?|a/c.*)\b", "", n, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -")
    return (cleaned[:24] + " MF") if cleaned and "mf" not in cleaned.lower() else n[:26]


def _fetch_mf_drilldown(company_id: str, referer_url: str, quarters: list[str]) -> dict[str, Any]:
    """
    Fetch Screener.in official SEBI-disclosed Domestic Institutions drilldown JSON
    and separate Mutual Fund AMC houses (increasing vs decreasing QoQ & historical series).
    """
    empty = {
        "mf_pct": 0.0,
        "mf_qoq_chg": 0.0,
        "mf_yoy_chg": 0.0,
        "mf_buying_count": 0,
        "mf_selling_count": 0,
        "mf_houses_count": 0,
        "mf_signal": "No Major MF >1%",
        "mf_increasing": [],
        "mf_decreasing": [],
        "mf_q_totals": {},
        "mf_q_breadth": {},
    }
    if not company_id:
        return empty
    try:
        r = requests.get(
            f"https://www.screener.in/api/3/{company_id}/investors/domestic_institutions/quarterly/",
            headers={
                "User-Agent": UA,
                "X-Requested-With": "XMLHttpRequest",
                "Referer": referer_url,
            },
            timeout=10,
        )
        if r.status_code != 200:
            return empty
        raw = r.json()
        if not isinstance(raw, dict):
            return empty
    except Exception:
        return empty

    # Merge multiple schemes/rows belonging to the same AMC house per quarter
    amc_quarters: dict[str, dict[str, float]] = {}
    for entity_name, val_map in raw.items():
        if not isinstance(val_map, dict) or not _is_mutual_fund_entity(entity_name):
            continue
        short_name = _short_mf_name(entity_name)
        bucket = amc_quarters.setdefault(short_name, {})
        for q_lbl, v_str in val_map.items():
            if q_lbl == "setAttributes":
                continue
            pv = _parse_pct(str(v_str))
            if pv is not None:
                bucket[q_lbl] = round(bucket.get(q_lbl, 0.0) + pv, 2)

    if not amc_quarters:
        return empty

    # Compute per-quarter MF totals and house breadth (increasing - decreasing count)
    mf_q_totals: dict[str, float] = {}
    mf_q_breadth: dict[str, int] = {}
    for qi, q_lbl in enumerate(quarters):
        tot = round(sum(qmap.get(q_lbl, 0.0) for qmap in amc_quarters.values()), 2)
        mf_q_totals[q_lbl] = tot
        if qi > 0:
            prev_q = quarters[qi - 1]
            inc_c = 0
            dec_c = 0
            for qmap in amc_quarters.values():
                c_v = qmap.get(q_lbl, 0.0)
                p_v = qmap.get(prev_q, 0.0)
                if c_v == 0.0 and p_v == 0.0:
                    continue
                if c_v - p_v >= 0.03:
                    inc_c += 1
                elif c_v - p_v <= -0.03:
                    dec_c += 1
            mf_q_breadth[q_lbl] = inc_c - dec_c

    latest_q = quarters[-1]
    prev_q = quarters[-2]
    yoy_q = quarters[-5] if len(quarters) >= 5 else quarters[0]

    mf_increasing: list[dict[str, Any]] = []
    mf_decreasing: list[dict[str, Any]] = []
    active_houses = 0

    for fund_name, qmap in amc_quarters.items():
        curr_v = round(qmap.get(latest_q, 0.0), 2)
        prev_v = round(qmap.get(prev_q, 0.0), 2)
        if curr_v > 0:
            active_houses += 1
        if curr_v == 0.0 and prev_v == 0.0:
            continue
        chg = round(curr_v - prev_v, 2)
        if chg >= 0.02:
            mf_increasing.append(
                {
                    "fund": fund_name,
                    "prev_pct": prev_v,
                    "curr_pct": curr_v,
                    "chg": chg,
                    "is_new": prev_v == 0.0 and curr_v > 0.0,
                }
            )
        elif chg <= -0.02:
            mf_decreasing.append(
                {
                    "fund": fund_name,
                    "prev_pct": prev_v,
                    "curr_pct": curr_v,
                    "chg": chg,
                    "is_exit": curr_v == 0.0 and prev_v > 0.0,
                }
            )

    mf_increasing.sort(key=lambda x: x["chg"], reverse=True)
    mf_decreasing.sort(key=lambda x: x["chg"])

    mf_latest = mf_q_totals.get(latest_q, 0.0)
    mf_prev = mf_q_totals.get(prev_q, 0.0)
    mf_yoy_base = mf_q_totals.get(yoy_q, 0.0)
    mf_qoq = round(mf_latest - mf_prev, 2)
    mf_yoy = round(mf_latest - mf_yoy_base, 2)
    buy_c = len(mf_increasing)
    sell_c = len(mf_decreasing)

    if mf_qoq >= 0.40 or (buy_c >= 2 and buy_c > sell_c and mf_qoq >= 0.15):
        mf_sig = "Strong MF Buying"
    elif mf_qoq >= 0.10 or (buy_c > sell_c and mf_qoq >= 0.0):
        mf_sig = "MFs Increasing"
    elif mf_qoq <= -0.40 or (sell_c >= 2 and sell_c > buy_c and mf_qoq <= -0.15):
        mf_sig = "Heavy MF Selling"
    elif mf_qoq <= -0.10 or (sell_c > buy_c and mf_qoq <= 0.0):
        mf_sig = "MFs Decreasing"
    elif active_houses > 0:
        mf_sig = "Steady MF Holding"
    else:
        mf_sig = "No Major MF >1%"

    return {
        "mf_pct": mf_latest,
        "mf_qoq_chg": mf_qoq,
        "mf_yoy_chg": mf_yoy,
        "mf_buying_count": buy_c,
        "mf_selling_count": sell_c,
        "mf_houses_count": active_houses,
        "mf_signal": mf_sig,
        "mf_increasing": mf_increasing[:6],
        "mf_decreasing": mf_decreasing[:6],
        "mf_q_totals": mf_q_totals,
        "mf_q_breadth": mf_q_breadth,
    }


def fetch_shareholding_for_symbol(symbol: str, force_refresh: bool = False) -> Optional[dict[str, Any]]:
    """
    Fetch multi-quarter Promoter / FII / DII / Public shareholding series +
    Mutual Fund AMC house-level increasing/decreasing drilldown from Screener.in
    (cached 24h in SQLite under SHP_V2::<SYMBOL>).
    """
    cache_key = f"SHP_V2::{symbol}"
    if not force_refresh:
        cached = get_cached_fundamental(cache_key, ttl_seconds=86400)
        if cached:
            return cached

    html = ""
    referer_url = f"https://www.screener.in/company/{symbol}/consolidated/"
    for suffix in ("consolidated/", ""):
        url = f"https://www.screener.in/company/{symbol}/{suffix}"
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=10)
            if r.status_code == 200 and 'id="shareholding"' in r.text:
                html = r.text
                referer_url = url
                break
            if r.status_code == 429:
                time.sleep(1.0)
        except Exception:
            continue

    if not html:
        return None

    cid_m = re.search(r'data-company-id="(\d+)"', html)
    company_id = cid_m.group(1) if cid_m else ""

    m_sec = re.search(r'<section id="shareholding"[\s\S]*?</section>', html)
    if not m_sec:
        return None
    sec = m_sec.group(0)

    # Specifically parse the FIRST table inside #shareholding (Quarterly shareholding pattern)
    m_tbl = re.search(r"<table[\s\S]*?</table>", sec)
    if not m_tbl:
        return None
    tbl = m_tbl.group(0)

    # Parse quarter headers
    thead_m = re.search(r"<thead[\s\S]*?</thead>", tbl)
    if not thead_m:
        return None
    raw_headers = [
        re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", th)).strip()
        for th in re.findall(r"<th[^>]*>([\s\S]*?)</th>", thead_m.group(0))
    ]
    quarters = [h for h in raw_headers[1:] if h]
    if len(quarters) < 2:
        return None

    tbody_m = re.search(r"<tbody[\s\S]*?</tbody>", tbl)
    if not tbody_m:
        return None

    series_map: dict[str, list[Optional[float]]] = {}
    for tr in re.findall(r"<tr[^>]*>([\s\S]*?)</tr>", tbody_m.group(0)):
        cols = [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).replace("&nbsp;", " ").strip()
            for c in re.findall(r"<t[dh][^>]*>([\s\S]*?)</t[dh]>", tr)
        ]
        if len(cols) < 3:
            continue
        row_name = cols[0].lower()
        vals = [_parse_pct(v) for v in cols[1 : 1 + len(quarters)]]
        if "promoter" in row_name and "promoter" not in series_map:
            series_map["promoter"] = vals
        elif "fii" in row_name and "fii" not in series_map:
            series_map["fii"] = vals
        elif "dii" in row_name and "dii" not in series_map:
            series_map["dii"] = vals
        elif "public" in row_name and "public" not in series_map:
            series_map["public"] = vals
        elif "gov" in row_name and "gov" not in series_map:
            series_map["gov"] = vals

    if not series_map:
        return None

    # Fetch Mutual Fund house-level drilldown (which AMCs are increasing vs decreasing)
    mf_info = _fetch_mf_drilldown(company_id, referer_url, quarters)
    mf_q_totals = mf_info.pop("mf_q_totals", {})
    mf_q_breadth = mf_info.pop("mf_q_breadth", {})

    # Build aligned quarterly history list
    history: list[dict[str, Any]] = []
    for i, q_label in enumerate(quarters):
        q_iso = _parse_quarter_end(q_label)
        if not q_iso:
            continue
        p_v = series_map.get("promoter", [None] * len(quarters))[i] if i < len(series_map.get("promoter", [])) else None
        f_v = series_map.get("fii", [None] * len(quarters))[i] if i < len(series_map.get("fii", [])) else None
        d_v = series_map.get("dii", [None] * len(quarters))[i] if i < len(series_map.get("dii", [])) else None
        pub_v = series_map.get("public", [None] * len(quarters))[i] if i < len(series_map.get("public", [])) else None
        history.append(
            {
                "quarter": q_label,
                "date_iso": q_iso,
                "promoter": p_v if p_v is not None else 0.0,
                "fii": f_v if f_v is not None else 0.0,
                "dii": d_v if d_v is not None else 0.0,
                "mf": mf_q_totals.get(q_label, 0.0),
                "mf_breadth": mf_q_breadth.get(q_label, 0),
                "public": pub_v if pub_v is not None else 0.0,
            }
        )

    if len(history) < 2:
        return None

    latest = history[-1]
    prev = history[-2]
    yoy_ref = history[-5] if len(history) >= 5 else history[0]

    prom_qoq = round(latest["promoter"] - prev["promoter"], 2)
    prom_yoy = round(latest["promoter"] - yoy_ref["promoter"], 2)
    fii_qoq = round(latest["fii"] - prev["fii"], 2)
    fii_yoy = round(latest["fii"] - yoy_ref["fii"], 2)
    dii_qoq = round(latest["dii"] - prev["dii"], 2)
    dii_yoy = round(latest["dii"] - yoy_ref["dii"], 2)
    pub_qoq = round(latest["public"] - prev["public"], 2)
    inst_qoq = round(fii_qoq + dii_qoq, 2)
    inst_yoy = round(fii_yoy + dii_yoy, 2)

    # Smart-money conviction score (0 - 100) including Mutual Fund AMC accumulation
    sm_score = 50.0
    sm_score += max(-16.0, min(20.0, fii_qoq * 8.5))
    sm_score += max(-10.0, min(12.0, fii_yoy * 2.5))
    sm_score += max(-14.0, min(18.0, mf_info["mf_qoq_chg"] * 10.0))
    sm_score += max(-6.0, min(8.0, (mf_info["mf_buying_count"] - mf_info["mf_selling_count"]) * 3.0))
    sm_score += max(-8.0, min(10.0, dii_qoq * 3.5))
    sm_score += max(-18.0, min(18.0, prom_qoq * 12.0))
    sm_score += max(-8.0, min(10.0, -pub_qoq * 4.0))  # Retail float falling -> strong hands buying
    sm_score = round(max(5.0, min(98.0, sm_score)), 1)

    if prom_qoq >= 0.10 and (fii_qoq > 0 or mf_info["mf_qoq_chg"] > 0 or dii_qoq > 0):
        signal = "Promoter + Inst Buying"
    elif prom_qoq >= 0.10:
        signal = "Promoter Stake Hike"
    elif fii_qoq >= 0.20 and mf_info["mf_qoq_chg"] >= 0.15:
        signal = "FII + MF Accumulation"
    elif mf_info["mf_qoq_chg"] >= 0.25 or (mf_info["mf_buying_count"] >= 2 and mf_info["mf_buying_count"] > mf_info["mf_selling_count"]):
        signal = "Mutual Funds Buying"
    elif fii_qoq >= 0.20:
        signal = "FII Accumulation"
    elif dii_qoq >= 0.30 and inst_qoq > 0.10:
        signal = "DII Accumulation"
    elif prom_qoq <= -0.50:
        signal = "Promoter Stake Cut"
    elif mf_info["mf_qoq_chg"] <= -0.35:
        signal = "Mutual Funds Selling"
    elif inst_qoq <= -0.60:
        signal = "Inst Distribution"
    else:
        signal = "Steady Ownership"

    result = {
        "symbol": symbol,
        "latest_quarter": latest["quarter"],
        "promoter_pct": latest["promoter"],
        "fii_pct": latest["fii"],
        "dii_pct": latest["dii"],
        "public_pct": latest["public"],
        "promoter_qoq_chg": prom_qoq,
        "promoter_yoy_chg": prom_yoy,
        "fii_qoq_chg": fii_qoq,
        "fii_yoy_chg": fii_yoy,
        "dii_qoq_chg": dii_qoq,
        "dii_yoy_chg": dii_yoy,
        "inst_qoq_chg": inst_qoq,
        "inst_yoy_chg": inst_yoy,
        "public_qoq_chg": pub_qoq,
        **mf_info,
        "smart_money_score": sm_score,
        "smart_money_signal": signal,
        "history": history[-10:],
    }
    set_cached_fundamental(cache_key, result)
    return result


def _rsi14(series: pd.Series) -> float:
    if len(series) < 16:
        return 50.0
    delta = series.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    val = (100.0 - (100.0 / (1.0 + rs))).iloc[-1]
    return float(val) if pd.notna(val) else 50.0


def _compute_panel_features(close: pd.Series, nifty: pd.Series, asof_idx: int) -> Optional[dict[str, float]]:
    if asof_idx < 65:
        return None
    c = close.iloc[: asof_idx + 1]
    p = float(c.iloc[-1])
    if p <= 0:
        return None
    p21 = float(c.iloc[-22]) if len(c) > 22 else p
    p63 = float(c.iloc[-64]) if len(c) > 64 else p
    ret_1m = (p / p21 - 1.0) * 100.0 if p21 > 0 else 0.0
    ret_3m = (p / p63 - 1.0) * 100.0 if p63 > 0 else 0.0

    # Relative strength vs NIFTY
    dt = c.index[-1]
    n_sub = nifty.loc[:dt]
    if len(n_sub) > 64:
        n_ret3m = (float(n_sub.iloc[-1]) / float(n_sub.iloc[-64]) - 1.0) * 100.0
    else:
        n_ret3m = 0.0
    rs_3m = ret_3m - n_ret3m

    win_52w = c.iloc[-min(len(c), 252) :]
    hi_52w = float(win_52w.max())
    dist_52w = (p / hi_52w - 1.0) * 100.0 if hi_52w > 0 else 0.0
    vol_20d = float(c.pct_change().iloc[-20:].std() * math.sqrt(252) * 100.0)
    if math.isnan(vol_20d):
        vol_20d = 28.0
    rsi = _rsi14(c.iloc[-40:])
    ema50 = float(c.ewm(span=50, adjust=False).mean().iloc[-1])
    dist_ema50 = (p / ema50 - 1.0) * 100.0 if ema50 > 0 else 0.0

    return {
        "ret_1m": round(ret_1m, 2),
        "rs_3m": round(rs_3m, 2),
        "dist_52w": round(dist_52w, 2),
        "dist_ema50": round(dist_ema50, 2),
        "rsi14": round(rsi, 2),
        "vol_20d": round(vol_20d, 2),
    }


def _train_smart_money_ml(
    symbols: list[str],
    shp_map: dict[str, dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """
    Time-Purged Walk-Forward ML trained on quarterly FII / DII / Promoter / Public
    shareholding changes + cross-sectional momentum features to predict forward
    30-day triple-barrier swing outperformance (+6% before -4%).
    """
    yf_syms = [f"{s}.NS" for s in symbols] + ["^NSEI"]
    try:
        raw = yf.download(
            tickers=" ".join(yf_syms),
            period="3y",
            interval="1d",
            group_by="ticker",
            auto_adjust=True,
            threads=True,
            progress=False,
        )
    except Exception as exc:
        logger.warning("Smart money ML price download failed: %s", exc)
        return {}, {}

    nifty_df = _extract_symbol_df(raw, "^NSEI")
    if nifty_df is None or nifty_df.empty or "Close" not in nifty_df.columns:
        return {}, {}
    nifty_close = nifty_df["Close"].dropna()
    if hasattr(nifty_close.index, "tz") and nifty_close.index.tz is not None:
        nifty_close.index = nifty_close.index.tz_localize(None)

    feature_cols = [
        "fii_qoq",
        "mf_qoq",
        "mf_breadth",
        "dii_qoq",
        "prom_qoq",
        "pub_qoq",
        "fii_pct",
        "prom_pct",
        "inst_total",
        "ret_1m",
        "rs_3m",
        "dist_52w",
        "dist_ema50",
        "rsi14",
        "vol_20d",
    ]
    feature_labels = {
        "fii_qoq": "FII Holding QoQ Change",
        "mf_qoq": "Mutual Fund Stake QoQ Change",
        "mf_breadth": "MF Houses Buying vs Selling",
        "dii_qoq": "DII Holding QoQ Change",
        "prom_qoq": "Promoter Stake QoQ Change",
        "pub_qoq": "Public/Retail Float Change",
        "fii_pct": "FII Ownership Level %",
        "prom_pct": "Promoter Ownership %",
        "inst_total": "Total Institutional %",
        "ret_1m": "1-Month Price Momentum",
        "rs_3m": "3M Relative Strength vs NIFTY",
        "dist_52w": "Proximity to 52W High",
        "dist_ema50": "Trend Distance vs 50 EMA",
        "rsi14": "14-Day RSI Momentum",
        "vol_20d": "20-Day Volatility Regime",
    }

    rows: list[dict[str, Any]] = []
    live_rows: list[dict[str, Any]] = []

    for sym in symbols:
        shp = shp_map.get(sym)
        if not shp or len(shp.get("history", [])) < 2:
            continue
        sdf = _extract_symbol_df(raw, f"{sym}.NS")
        if sdf is None or sdf.empty or "Close" not in sdf.columns:
            continue
        close = sdf["Close"].dropna()
        if hasattr(close.index, "tz") and close.index.tz is not None:
            close.index = close.index.tz_localize(None)
        if len(close) < 90:
            continue

        hist = shp["history"]
        # Build historical samples (disclosure lag = +22 calendar days after quarter-end -> zero look-ahead!)
        for i in range(1, len(hist)):
            cur_q = hist[i]
            prv_q = hist[i - 1]
            try:
                disc_dt = pd.Timestamp(cur_q["date_iso"]) + pd.Timedelta(days=22)
            except Exception:
                continue
            pos = int(close.index.searchsorted(disc_dt))
            if pos < 65 or pos >= len(close) - 28:
                continue

            tf = _compute_panel_features(close, nifty_close, pos)
            if not tf:
                continue

            # Forward 30 trading-day triple-barrier outcome: +6% target before -4% stop
            entry_p = float(close.iloc[pos])
            fwd_slice = close.iloc[pos + 1 : min(len(close), pos + 31)]
            if len(fwd_slice) < 15:
                continue
            hit_t = False
            hit_s = False
            for fp in fwd_slice.values:
                ret = (float(fp) / entry_p) - 1.0
                if ret >= 0.06:
                    hit_t = True
                    break
                if ret <= -0.04:
                    hit_s = True
                    break
            end_ret = (float(fwd_slice.iloc[-1]) / entry_p - 1.0) * 100.0
            y = 1 if hit_t else (0 if hit_s else (1 if end_ret >= 3.0 else 0))

            rows.append(
                {
                    "symbol": sym,
                    "date": close.index[pos],
                    "fii_qoq": cur_q["fii"] - prv_q["fii"],
                    "mf_qoq": cur_q.get("mf", 0.0) - prv_q.get("mf", 0.0),
                    "mf_breadth": float(cur_q.get("mf_breadth", 0)),
                    "dii_qoq": cur_q["dii"] - prv_q["dii"],
                    "prom_qoq": cur_q["promoter"] - prv_q["promoter"],
                    "pub_qoq": cur_q["public"] - prv_q["public"],
                    "fii_pct": cur_q["fii"],
                    "prom_pct": cur_q["promoter"],
                    "inst_total": cur_q["fii"] + cur_q["dii"],
                    **tf,
                    "y": y,
                    "fwd_ret": round(end_ret, 2),
                }
            )

        # Build live feature vector as of latest trading day
        live_tf = _compute_panel_features(close, nifty_close, len(close) - 1)
        if live_tf:
            live_rows.append(
                {
                    "symbol": sym,
                    "fii_qoq": shp["fii_qoq_chg"],
                    "mf_qoq": shp.get("mf_qoq_chg", 0.0),
                    "mf_breadth": float(shp.get("mf_buying_count", 0) - shp.get("mf_selling_count", 0)),
                    "dii_qoq": shp["dii_qoq_chg"],
                    "prom_qoq": shp["promoter_qoq_chg"],
                    "pub_qoq": shp["public_qoq_chg"],
                    "fii_pct": shp["fii_pct"],
                    "prom_pct": shp["promoter_pct"],
                    "inst_total": shp["fii_pct"] + shp["dii_pct"],
                    **live_tf,
                }
            )

    if len(rows) < 60 or not live_rows:
        return {}, {}

    df = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    X_all = df[feature_cols].fillna(0.0).to_numpy(dtype=float)
    y_all = df["y"].to_numpy(dtype=int)
    ret_all = df["fwd_ret"].to_numpy(dtype=float)

    # Time-ordered Walk-Forward Out-of-Sample Split (oldest 70% train -> newest 30% OOS test, 30d purge)
    split_idx = int(len(df) * 0.68)
    purge_dt = df["date"].iloc[split_idx] + pd.Timedelta(days=30)
    oos_mask = df["date"] >= purge_dt
    train_mask = np.arange(len(df)) < split_idx

    if int(oos_mask.sum()) < 25:
        oos_mask = np.arange(len(df)) >= split_idx

    X_tr, y_tr = X_all[train_mask], y_all[train_mask]
    X_te, y_te, ret_te = X_all[oos_mask], y_all[oos_mask], ret_all[oos_mask]

    def _make_models():
        lr = Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(C=0.25, max_iter=1000, random_state=42)),
            ]
        )
        hgb = HistGradientBoostingClassifier(
            max_depth=3,
            learning_rate=0.04,
            max_iter=80,
            min_samples_leaf=18,
            l2_regularization=2.5,
            random_state=42,
        )
        return lr, hgb

    lr_oos, hgb_oos = _make_models()
    lr_oos.fit(X_tr, y_tr)
    hgb_oos.fit(X_tr, y_tr)
    p_oos = 0.65 * lr_oos.predict_proba(X_te)[:, 1] + 0.35 * hgb_oos.predict_proba(X_te)[:, 1]

    try:
        oos_auc = round(float(roc_auc_score(y_te, p_oos)), 3)
    except Exception:
        oos_auc = 0.50

    base_rate = round(float(np.mean(y_te) * 100.0), 1)
    q75 = float(np.percentile(p_oos, 75))
    top_mask = p_oos >= q75
    top_hit_rate = round(float(np.mean(y_te[top_mask]) * 100.0), 1) if top_mask.any() else base_rate
    top_avg_ret = round(float(np.mean(ret_te[top_mask])), 2) if top_mask.any() else 0.0
    all_avg_ret = round(float(np.mean(ret_te)), 2)

    # Fit final ensemble on all available historical quarters to score today's live stocks
    lr_final, hgb_final = _make_models()
    lr_final.fit(X_all, y_all)
    hgb_final.fit(X_all, y_all)

    # Standardized LR coefficient magnitude + sign -> clean interpretable feature importance
    coefs = lr_final.named_steps["clf"].coef_[0]
    abs_sum = float(np.sum(np.abs(coefs))) or 1.0
    feat_imp = []
    for idx, col in enumerate(feature_cols):
        feat_imp.append(
            {
                "feature": col,
                "label": feature_labels[col],
                "importance_pct": round(float(abs(coefs[idx]) / abs_sum * 100.0), 1),
                "direction": "positive" if coefs[idx] >= 0 else "negative",
            }
        )
    feat_imp.sort(key=lambda x: x["importance_pct"], reverse=True)

    live_df = pd.DataFrame(live_rows)
    X_live = live_df[feature_cols].fillna(0.0).to_numpy(dtype=float)
    p_live = 0.65 * lr_final.predict_proba(X_live)[:, 1] + 0.35 * hgb_final.predict_proba(X_live)[:, 1]

    preds: dict[str, dict[str, Any]] = {}
    for i, sym in enumerate(live_df["symbol"].tolist()):
        prob_pct = round(float(p_live[i] * 100.0), 1)
        preds[sym] = {
            "base_ml_prob_pct": prob_pct,
            "base_ml_edge_pct": round(prob_pct - base_rate, 1),
            "live_ret_1m": live_rows[i]["ret_1m"],
            "live_rs_3m": live_rows[i]["rs_3m"],
            "live_rsi14": live_rows[i]["rsi14"],
        }

    report = {
        "samples_trained": int(len(df)),
        "oos_samples": int(oos_mask.sum()),
        "stocks_modeled": int(df["symbol"].nunique()),
        "base_rate_pct": base_rate,
        "oos_roc_auc": oos_auc,
        "top_quartile_hit_rate_pct": top_hit_rate,
        "top_quartile_avg_30d_ret_pct": top_avg_ret,
        "all_stocks_avg_30d_ret_pct": all_avg_ret,
        "horizon_label": "30D Swing (+6% before -4%)",
        "feature_importance": feat_imp[:8],
    }
    return preds, report


def _venn_code(a: bool, b: bool, c: bool) -> str:
    code = ("A" if a else "") + ("B" if b else "") + ("C" if c else "")
    return code if code else "NONE"


class SmartMoneyManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            return self._jobs.get(job_id)

    def get_latest(self) -> Optional[dict[str, Any]]:
        return get_portfolio_state(SMART_MONEY_STATE_KEY)

    def start_job(self, force_refresh: bool = False) -> dict[str, Any]:
        job_id = str(uuid.uuid4())[:12]
        job = {
            "job_id": job_id,
            "status": "running",
            "stage": "orders",
            "message": "Scanning NSE official corporate filings & Indian order-win feeds...",
            "percent": 8,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "error": None,
            "data": None,
        }
        with self._lock:
            self._jobs[job_id] = job

        t = threading.Thread(target=self._run, args=(job_id, force_refresh), daemon=True)
        t.start()
        return {"job_id": job_id, "status": "running"}

    def _update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)

    def _run(self, job_id: str, force_refresh: bool) -> None:
        t0 = time.time()
        try:
            # 1. Gather candidate pool from Master Rank + Portfolio
            master = compute_master_leaderboard()
            master_items = master.get("items", [])
            master_map = {it["symbol"]: it for it in master_items}

            holding_map = get_holding_map()
            pf_snap = get_portfolio_snapshot()
            pf_items = (pf_snap.get("job") or {}).get("items", [])
            pf_equities = [
                it for it in pf_items if it.get("asset_type") == "Equity" and (it.get("cur_val") or 0) > 10000
            ]
            pf_equities.sort(key=lambda x: x.get("cur_val") or 0, reverse=True)
            pf_map = {it["symbol"]: it for it in pf_equities}

            known_syms = set(master_map.keys()) | set(pf_map.keys())

            # 2. Fetch live Order Wins (NSE Official Filings + 4 Order RSS feeds)
            self._update(job_id, stage="orders", percent=15, message="Scanning NSE filings & 4 Order-Win RSS feeds...")
            order_map, recent_orders = fetch_live_order_wins(known_syms)

            # Build focused ~78-stock pool:
            # - Top 42 Master Rank stocks
            # - All Order-Win stocks that exist in Master Rank or Portfolio (plus up to 14 top fresh order winners)
            # - Top 20 Portfolio holdings by value
            pool_order: list[str] = []
            seen: set[str] = set()

            def _add_sym(s: str) -> None:
                su = s.upper().strip()
                if su and su not in seen and "-" not in su:
                    seen.add(su)
                    pool_order.append(su)

            for it in master_items[:42]:
                _add_sym(it["symbol"])
            # Order winners prioritized by NSE filing / order value
            ord_sorted = sorted(
                order_map.values(),
                key=lambda x: (1 if x["symbol"] in known_syms else 0, x["total_order_cr"], x["order_count"]),
                reverse=True,
            )
            for o in ord_sorted[:24]:
                _add_sym(o["symbol"])
            for it in pf_equities[:20]:
                _add_sym(it["symbol"])

            pool = pool_order[:84]

            # 3. Fetch Quarterly FII / DII / Promoter Shareholding Changes from Screener.in (cached 24h)
            self._update(
                job_id,
                stage="shareholding",
                percent=32,
                message=f"Fetching quarterly FII, DII & Promoter holding changes for {len(pool)} stocks...",
            )
            shp_map: dict[str, dict[str, Any]] = {}
            done_cnt = 0

            def _fetch_one(s: str) -> tuple[str, Optional[dict[str, Any]]]:
                time.sleep(0.08)
                return s, fetch_shareholding_for_symbol(s, force_refresh=force_refresh)

            with ThreadPoolExecutor(max_workers=4) as ex:
                futs = [ex.submit(_fetch_one, s) for s in pool]
                for fut in as_completed(futs):
                    done_cnt += 1
                    sym, res = fut.result()
                    if res:
                        shp_map[sym] = res
                    if done_cnt % 10 == 0 or done_cnt == len(pool):
                        pct = 32 + int((done_cnt / max(len(pool), 1)) * 33)
                        self._update(
                            job_id,
                            percent=pct,
                            message=f"Parsed quarterly FII/Promoter holdings: {done_cnt}/{len(pool)} stocks...",
                        )

            # 4. Run Walk-Forward Smart-Money + Momentum ML Model
            self._update(
                job_id,
                stage="ml",
                percent=72,
                message=f"Training Walk-Forward Smart-Money ML across {len(shp_map)} stocks' quarterly histories...",
            )
            ml_preds, ml_report = _train_smart_money_ml(list(shp_map.keys()), shp_map)

            # 5. Assemble unified Venn + ML + Order-Win + Smart-Money rows
            self._update(job_id, stage="venn", percent=90, message="Building 3-Circle Venn intersections & ranking picks...")
            rows: list[dict[str, Any]] = []
            for sym in pool:
                shp = shp_map.get(sym)
                if not shp:
                    continue
                m_it = master_map.get(sym)
                p_it = pf_map.get(sym)
                ord_it = order_map.get(sym)
                ml_it = ml_preds.get(sym)

                price = float(
                    (m_it.get("price") if m_it else None)
                    or (p_it.get("live_price") if p_it else None)
                    or (p_it.get("ltp") if p_it else None)
                    or 0.0
                )
                company_name = (
                    (m_it.get("company_name") if m_it else None)
                    or (p_it.get("company_name") if p_it else None)
                    or sym
                )
                sector = (
                    (m_it.get("sector") if m_it else None)
                    or (p_it.get("sector") if p_it else None)
                    or "Diversified"
                )
                mcap_cr = None
                cached_f = get_cached_fundamental(sym, ttl_seconds=604800) or {}
                if cached_f:
                    mcap_cr = cached_f.get("market_cap_cr")
                    if company_name == sym and cached_f.get("company_name"):
                        company_name = cached_f["company_name"]
                    if sector == "Diversified" and cached_f.get("sector"):
                        sector = cached_f["sector"]

                rev_g = cached_f.get("revenue_growth_pct")
                earn_g = cached_f.get("earnings_growth_pct")
                roe_pct = cached_f.get("roe_pct")

                chart_score = float(
                    (m_it.get("pillars", {}).get("chart") if m_it else None)
                    or (p_it.get("chart_score") if p_it else None)
                    or (65.0 if (ml_it and ml_it["live_rs_3m"] > 2 and ml_it["live_ret_1m"] > 1) else 48.0)
                )
                fund_score = float(
                    (m_it.get("pillars", {}).get("quality") if m_it else None)
                    or (p_it.get("fundamental_score") if p_it else None)
                    or 58.0
                )
                risk_reward = float((m_it.get("risk_reward") if m_it else None) or 0.0)
                expected_swing_pct = float((m_it.get("expected_swing_pct") if m_it else None) or 0.0)
                master_score = float((m_it.get("master_score") if m_it else None) or 0.0)
                setup_type = (m_it.get("setup_type") if m_it else None) or (p_it.get("setup_type") if p_it else "Momentum Watch")
                weekly_trend = (m_it.get("weekly_trend") if m_it else None) or ("Bullish" if (ml_it and ml_it["live_rs_3m"] > 4) else "Neutral")
                sector_quadrant = (m_it.get("sector_quadrant") if m_it else None) or "Neutral"
                swing_ml_prob = m_it.get("ml_win_prob_pct") if m_it else None

                order_count = int(ord_it["order_count"]) if ord_it else 0
                total_order_cr = float(ord_it["total_order_cr"]) if ord_it else 0.0
                has_nse_filing = bool(ord_it["has_nse_filing"]) if ord_it else False
                order_to_mcap_pct = (
                    round((total_order_cr / float(mcap_cr)) * 100.0, 2)
                    if (total_order_cr > 0 and mcap_cr and float(mcap_cr) > 0)
                    else None
                )

                # Circle A: Technical + AI Swing Edge
                in_tech_ai = bool(
                    (chart_score >= 60.0 or weekly_trend == "Bullish")
                    and (risk_reward >= 1.8 or master_score >= 68.0 or (ml_it and ml_it["live_rs_3m"] > 3.0))
                )

                # Circle B: Smart Money Accumulation (FII / Mutual Fund AMCs / DII / Promoter buying)
                in_smart_money = bool(
                    shp["promoter_qoq_chg"] >= -0.50
                    and (
                        shp["fii_qoq_chg"] >= 0.15
                        or shp["promoter_qoq_chg"] >= 0.05
                        or shp.get("mf_qoq_chg", 0.0) >= 0.15
                        or (shp.get("mf_buying_count", 0) >= 2 and shp.get("mf_buying_count", 0) > shp.get("mf_selling_count", 0))
                        or (shp["dii_qoq_chg"] >= 0.30 and shp["inst_qoq_chg"] >= 0.15)
                        or shp["fii_yoy_chg"] >= 0.80
                    )
                )

                # Circle C (Two modes):
                # 1) Strict Confirmed Order Wins
                has_confirmed_order = order_count >= 1
                # 2) Orders Won OR Strong Growth Catalyst (Rev >= 15% & Earn >= 15%, or Rev >= 20%)
                has_growth_catalyst = bool(
                    (rev_g is not None and rev_g >= 15.0 and earn_g is not None and earn_g >= 15.0)
                    or (rev_g is not None and rev_g >= 22.0)
                )
                in_orders_growth = has_confirmed_order or has_growth_catalyst

                venn_strict = _venn_code(in_tech_ai, in_smart_money, has_confirmed_order)
                venn_catalyst = _venn_code(in_tech_ai, in_smart_money, in_orders_growth)

                # Final Combined Venn-ML Alpha Probability:
                # Blend Walk-Forward Smart-Money ML probability + Swing ML (if present) + bounded Order-Win catalyst lift
                base_prob = float(ml_it["base_ml_prob_pct"]) if ml_it else float(ml_report.get("base_rate_pct", 45.0))
                if swing_ml_prob is not None:
                    blended_prob = 0.60 * base_prob + 0.40 * float(swing_ml_prob)
                else:
                    blended_prob = base_prob

                order_boost = 0.0
                if has_confirmed_order:
                    order_boost += 3.5
                    if has_nse_filing:
                        order_boost += 1.5
                    if order_to_mcap_pct is not None:
                        order_boost += min(4.5, order_to_mcap_pct * 0.45)

                # Small confluence bonus when all 3 circles overlap
                confluence_boost = 2.5 if venn_strict == "ABC" else (1.5 if venn_catalyst == "ABC" else 0.0)
                final_ml_prob = round(max(15.0, min(88.0, blended_prob + order_boost + confluence_boost)), 1)
                ml_edge = round(final_ml_prob - float(ml_report.get("base_rate_pct", 45.0)), 1)

                # Build concise rationale pills
                reasons: list[str] = []
                if has_confirmed_order:
                    val_txt = f" (₹{total_order_cr:,.0f} Cr)" if total_order_cr > 0 else ""
                    reasons.append(f"{order_count} Order Win{'s' if order_count > 1 else ''}{val_txt}")
                elif has_growth_catalyst:
                    reasons.append(f"High Growth (Rev +{rev_g:.0f}%)")
                if shp["promoter_qoq_chg"] >= 0.05:
                    reasons.append(f"Promoter +{shp['promoter_qoq_chg']:.2f}% QoQ")
                if shp.get("mf_qoq_chg", 0.0) >= 0.15:
                    reasons.append(f"MFs +{shp['mf_qoq_chg']:.2f}% ({shp.get('mf_buying_count', 0)} AMCs ↑)")
                elif shp.get("mf_qoq_chg", 0.0) <= -0.25:
                    reasons.append(f"MFs {shp['mf_qoq_chg']:.2f}% ({shp.get('mf_selling_count', 0)} AMCs ↓)")
                if shp["fii_qoq_chg"] >= 0.15:
                    reasons.append(f"FII +{shp['fii_qoq_chg']:.2f}% QoQ")
                elif shp["dii_qoq_chg"] >= 0.30:
                    reasons.append(f"DII +{shp['dii_qoq_chg']:.2f}% QoQ")
                if shp["public_qoq_chg"] <= -0.30:
                    reasons.append(f"Retail Float {shp['public_qoq_chg']:.2f}%")
                if in_tech_ai:
                    reasons.append(f"{setup_type} (Chart {chart_score:.0f})")

                is_owned = sym in holding_map

                rows.append(
                    {
                        "symbol": sym,
                        "company_name": company_name,
                        "sector": sector,
                        "sector_quadrant": sector_quadrant,
                        "is_owned": is_owned,
                        "price": round(price, 2),
                        "market_cap_cr": round(float(mcap_cr), 0) if mcap_cr else None,
                        "setup_type": setup_type,
                        "weekly_trend": weekly_trend,
                        "chart_score": round(chart_score, 1),
                        "fundamental_score": round(fund_score, 1),
                        "master_score": round(master_score, 1),
                        "risk_reward": round(risk_reward, 2),
                        "expected_swing_pct": round(expected_swing_pct, 1),
                        "rev_growth_pct": rev_g,
                        "earnings_growth_pct": earn_g,
                        "roe_pct": roe_pct,
                        # Shareholding & Smart Money
                        "latest_quarter": shp["latest_quarter"],
                        "promoter_pct": shp["promoter_pct"],
                        "fii_pct": shp["fii_pct"],
                        "dii_pct": shp["dii_pct"],
                        "public_pct": shp["public_pct"],
                        "promoter_qoq_chg": shp["promoter_qoq_chg"],
                        "promoter_yoy_chg": shp["promoter_yoy_chg"],
                        "fii_qoq_chg": shp["fii_qoq_chg"],
                        "fii_yoy_chg": shp["fii_yoy_chg"],
                        "dii_qoq_chg": shp["dii_qoq_chg"],
                        "dii_yoy_chg": shp["dii_yoy_chg"],
                        "inst_qoq_chg": shp["inst_qoq_chg"],
                        "public_qoq_chg": shp["public_qoq_chg"],
                        # Mutual Fund House-level Activity
                        "mf_pct": shp.get("mf_pct", 0.0),
                        "mf_qoq_chg": shp.get("mf_qoq_chg", 0.0),
                        "mf_yoy_chg": shp.get("mf_yoy_chg", 0.0),
                        "mf_buying_count": shp.get("mf_buying_count", 0),
                        "mf_selling_count": shp.get("mf_selling_count", 0),
                        "mf_houses_count": shp.get("mf_houses_count", 0),
                        "mf_signal": shp.get("mf_signal", "No Major MF >1%"),
                        "mf_increasing": shp.get("mf_increasing", []),
                        "mf_decreasing": shp.get("mf_decreasing", []),
                        "smart_money_score": shp["smart_money_score"],
                        "smart_money_signal": shp["smart_money_signal"],
                        # Orders Won
                        "order_count": order_count,
                        "total_order_cr": total_order_cr,
                        "order_to_mcap_pct": order_to_mcap_pct,
                        "has_nse_filing": has_nse_filing,
                        "orders": ord_it["orders"] if ord_it else [],
                        # Venn memberships
                        "in_tech_ai": in_tech_ai,
                        "in_smart_money": in_smart_money,
                        "has_confirmed_order": has_confirmed_order,
                        "in_orders_growth": in_orders_growth,
                        "venn_strict": venn_strict,
                        "venn_catalyst": venn_catalyst,
                        # ML Conviction
                        "ml_alpha_prob_pct": final_ml_prob,
                        "ml_edge_pct": ml_edge,
                        "base_sm_ml_prob_pct": round(base_prob, 1),
                        "reasons": reasons[:4],
                    }
                )

            # Sort by: Venn Sweet-Spot priority + ML Alpha Probability
            rows.sort(
                key=lambda x: (
                    2 if x["venn_strict"] == "ABC" else (1 if x["venn_catalyst"] == "ABC" else 0),
                    x["ml_alpha_prob_pct"],
                    x["smart_money_score"],
                ),
                reverse=True,
            )

            def _count_regions(key: str) -> dict[str, int]:
                counts = {k: 0 for k in ("ABC", "AB", "AC", "BC", "A", "B", "C", "NONE")}
                for r in rows:
                    counts[r[key]] = counts.get(r[key], 0) + 1
                return counts

            # Top Mutual Fund Increasing & Decreasing Leaderboards
            mf_top_increasing = sorted(
                [r for r in rows if r["mf_qoq_chg"] > 0 or r["mf_buying_count"] > r["mf_selling_count"]],
                key=lambda x: (x["mf_qoq_chg"], x["mf_buying_count"] - x["mf_selling_count"]),
                reverse=True,
            )[:10]
            mf_top_decreasing = sorted(
                [r for r in rows if r["mf_qoq_chg"] < 0 or r["mf_selling_count"] > r["mf_buying_count"]],
                key=lambda x: (x["mf_qoq_chg"], x["mf_buying_count"] - x["mf_selling_count"]),
            )[:10]

            payload = {
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "elapsed_seconds": round(time.time() - t0, 1),
                "total_analyzed": len(rows),
                "total_order_winners_found": len(order_map),
                "venn_counts_catalyst": _count_regions("venn_catalyst"),
                "venn_counts_strict": _count_regions("venn_strict"),
                "ml_report": ml_report,
                "mf_top_increasing": mf_top_increasing,
                "mf_top_decreasing": mf_top_decreasing,
                "recent_orders": recent_orders[:24],
                "items": rows,
            }

            save_portfolio_state(SMART_MONEY_STATE_KEY, payload)
            self._update(
                job_id,
                status="completed",
                stage="done",
                percent=100,
                message=f"Analyzed {len(rows)} stocks across Orders Won, FII/Promoter flows & Walk-Forward ML in {payload['elapsed_seconds']}s.",
                finished_at=datetime.now(timezone.utc).isoformat(),
                data=payload,
            )
        except Exception as exc:
            logger.exception("Smart Money Venn ML job failed")
            self._update(
                job_id,
                status="failed",
                stage="failed",
                error=str(exc),
                finished_at=datetime.now(timezone.utc).isoformat(),
            )


smart_money_manager = SmartMoneyManager()
