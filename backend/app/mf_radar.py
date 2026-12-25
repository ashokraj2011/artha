"""Artha Mutual Fund Holdings & Fresh-Buy Radar ("Who Is Buying What New?").

Pulls official SEBI-disclosed Domestic Mutual Fund holdings & quarter-over-quarter changes
(via Screener.in's DII drilldown API) across:
  - All user portfolio equity holdings
  - NIFTY 500 universe (large + mid + small caps)
  - Niche / Dark Horses & top Committee picks
  - Plus instant on-demand lookup for ANY NSE stock!

Key capabilities:
  1. Clean AMC House Rollup + Exact Scheme Drilldown:
     Separates Active Equity Mutual Funds from Arbitrage / Index ETFs, and cleanly excludes
     insurance/NPS/bank entities (LIC endowment, SBI Life, etc.).
  2. Fresh MF Entries ("Who Just Entered What NEW?"):
     Lists every stock where >= 1 Mutual Fund house initiated a brand-new >1% stake
     (prev_pct == 0 -> curr_pct > 0), enriched with Artha Committee verdict, Omni-ML odds,
     and portfolio ownership badge.
  3. Reverse AMC Explorer ("By Mutual Fund House"):
     Pick HDFC MF, SBI MF, Nippon India MF, ICICI Pru MF, Kotak MF, Motilal Oswal MF,
     Quant MF, Parag Parikh MF, Axis MF, Mirae Asset MF, etc. to inspect all their
     Fresh Entries, Stake Hikes, Trims, Full Exits, and Active Holdings.
  4. My Portfolio MF Pulse:
     Highlights which of YOUR holdings MFs are actively piling into vs quietly exiting.
  5. Latest Monthly MF News Digest:
     Pulls fresh monthly "What Mutual Funds Bought & Sold" articles from ET / Mint / MC RSS.
"""

from __future__ import annotations

import logging
import math
import re
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Optional

import requests

from .cache import get_cached_fundamental, get_portfolio_state, save_portfolio_state
from .fii_quality import analyze_fii_holders
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

MF_STORE_KEY = "mf_radar_stocks_v1"
MF_NEWS_KEY = "mf_radar_monthly_news_v1"
STOCK_TTL_SEC = 86400 * 7  # 7 days per stock (SEBI disclosures update quarterly)
NEWS_TTL_SEC = 3600 * 6    # 6 hours for monthly MF news headlines

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

EXCLUDE_KW = (
    "life insurance",
    "general insurance",
    "insurance co",
    "insurance corp",
    "assurance",
    "lic of india",
    "lici ",
    "lici-",
    "endowment",
    "ulip",
    "jeevan",
    "pension",
    "nps trust",
    "provident fund",
    "gic ",
    "reinsurance",
    "housing finance",
    "state bank of india",
    "bank of baroda",
    "bank of india",
    "punjab national bank",
    "canara bank",
    "central bank",
    "union bank of india",
    "indian bank",
    "hdfc bank",
    "icici bank",
    "axis bank",
    "kotak mahindra bank",
    "president of india",
    "governor of ",
    "government of ",
)

INCLUDE_KW = (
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
    "uti ",
    "uti-",
    "sbi ",
    "hdfc ",
    "icici prudential",
    "kotak ",
    "axis ",
    "tata ",
    "hsbc ",
    "mahindra manulife",
    "bajaj finserv",
    "jm ",
    "lic mf",
    "union ",
    "iti ",
)

PASSIVE_OR_ARB_RE = re.compile(
    r"\b(arbitrage|nifty\s*\d*|sensex|index\s+fund|etf|exchange\s+traded|shariah\s+index|equal\s+weight|momentum\s+\d+\s+index|bharat\s+22|cpse)\b",
    re.I,
)

AMC_RULES: list[tuple[str, str]] = [
    ("sbi ", "SBI MF"),
    ("sbi-", "SBI MF"),
    ("hdfc ", "HDFC MF"),
    ("hdfc-", "HDFC MF"),
    ("icici prudential", "ICICI Pru MF"),
    ("nippon life india", "Nippon India MF"),
    ("nippon india", "Nippon India MF"),
    ("reliance capital trustee", "Nippon India MF"),
    ("kotak ", "Kotak MF"),
    ("kotak-", "Kotak MF"),
    ("axis ", "Axis MF"),
    ("uti ", "UTI MF"),
    ("uti-", "UTI MF"),
    ("parag parikh", "Parag Parikh MF"),
    ("ppfas", "Parag Parikh MF"),
    ("mirae asset", "Mirae Asset MF"),
    ("aditya birla sun life", "ABSL MF"),
    ("birla sun life", "ABSL MF"),
    ("motilal oswal", "Motilal Oswal MF"),
    ("quant ", "Quant MF"),
    ("dsp ", "DSP MF"),
    ("dsp-", "DSP MF"),
    ("canara robeco", "Canara Robeco MF"),
    ("tata ", "Tata MF"),
    ("bandhan ", "Bandhan MF"),
    ("idfc ", "Bandhan MF"),
    ("sundaram ", "Sundaram MF"),
    ("invesco ", "Invesco MF"),
    ("edelweiss ", "Edelweiss MF"),
    ("franklin ", "Franklin MF"),
    ("templeton", "Franklin MF"),
    ("hsbc ", "HSBC MF"),
    ("l&t mutual", "HSBC MF"),
    ("whiteoak", "WhiteOak MF"),
    ("360 one", "360 ONE MF"),
    ("iifl ", "360 ONE MF"),
    ("pgim ", "PGIM MF"),
    ("baroda bnp", "Baroda BNP MF"),
    ("mahindra manulife", "Mahindra Manulife MF"),
    ("bajaj finserv", "Bajaj Finserv MF"),
    ("helios", "Helios MF"),
    ("old bridge", "Old Bridge MF"),
    ("lic mf", "LIC MF"),
    ("lic mutual", "LIC MF"),
    ("union mutual", "Union MF"),
    ("union ", "Union MF"),
    ("jm ", "JM Financial MF"),
    ("iti ", "ITI MF"),
    ("nj ", "NJ MF"),
    ("samco", "Samco MF"),
    ("trust mutual", "Trust MF"),
    ("bank of india mutual", "BOI MF"),
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_pct(s: str) -> Optional[float]:
    if not s:
        return None
    cleaned = str(s).replace("%", "").replace(",", "").strip()
    try:
        v = float(cleaned)
        return None if (math.isnan(v) or math.isinf(v)) else round(v, 2)
    except Exception:
        return None


def _is_mf_entity(name: str) -> bool:
    low = f" {name.lower().strip()} "
    if any(k in low for k in EXCLUDE_KW):
        # Allow explicit "LIC Mutual Fund" / "LIC MF" even though "lic" is excluded for insurance
        if not ("lic mutual" in low or "lic mf" in low or "sbi mutual" in low or "sbi " in low and "fund" in low):
            return False
    return any(k in low for k in INCLUDE_KW)


def _normalize_amc(name: str) -> str:
    n = re.sub(r"\s+", " ", name).strip()
    low = f"{n.lower()} "
    for pat, label in AMC_RULES:
        if pat in low:
            return label
    cleaned = re.sub(
        r"\b(mutual fund|trustee company|trustee|private limited|pvt\.?\s*ltd\.?|limited|ltd\.?|a/c.*)\b",
        "",
        n,
        flags=re.I,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -")
    return (cleaned[:22] + " MF") if cleaned and "mf" not in cleaned.lower() else n[:24]


def _is_passive_or_arb(scheme_name: str) -> bool:
    return bool(PASSIVE_OR_ARB_RE.search(scheme_name or ""))


def _quarter_sort_key(q_lbl: str) -> tuple[int, int]:
    mon_map = {
        "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
        "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    }
    m = re.match(r"([A-Za-z]{3})\s+(\d{4})", (q_lbl or "").strip())
    if not m:
        return (0, 0)
    return (int(m.group(2)), mon_map.get(m.group(1).lower(), 0))


_store_lock = threading.Lock()


def _load_store() -> dict[str, Any]:
    with _store_lock:
        s = get_portfolio_state(MF_STORE_KEY)
        return dict(s) if isinstance(s, dict) else {}


def _save_stock_record(sym: str, rec: dict[str, Any]) -> None:
    with _store_lock:
        s = get_portfolio_state(MF_STORE_KEY)
        store = dict(s) if isinstance(s, dict) else {}
        store[sym] = rec
        save_portfolio_state(MF_STORE_KEY, store)


def _save_store(store: dict[str, Any]) -> None:
    with _store_lock:
        save_portfolio_state(MF_STORE_KEY, store)


def fetch_stock_mf_holdings(symbol: str, force_refresh: bool = False) -> dict[str, Any]:
    """Fetch official SEBI-disclosed Mutual Fund house & scheme holdings + QoQ changes from Screener.in."""
    sym = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
    store = _load_store()
    cached = store.get(sym)
    if not force_refresh and isinstance(cached, dict) and cached.get("fetched_ts") and "fii_quality_grade" in cached:
        if (time.time() - float(cached["fetched_ts"])) < STOCK_TTL_SEC:
            return cached

    html = ""
    page_url = f"https://www.screener.in/company/{sym}/consolidated/"
    try:
        r = None
        for attempt, backoff in enumerate((0.0, 3.0, 8.0, 15.0)):
            if backoff:
                time.sleep(backoff)
            r = requests.get(page_url, headers={"User-Agent": UA}, timeout=12)
            if r.status_code == 429:
                continue
            if r.status_code != 200 or 'id="shareholding"' not in r.text:
                page_url = f"https://www.screener.in/company/{sym}/"
                r = requests.get(page_url, headers={"User-Agent": UA}, timeout=12)
                if r.status_code == 429:
                    continue
            break
        if r.status_code == 429:
            return {"symbol": sym, "error": "Screener rate-limited (429) — retry shortly", "found": False}
        if r.status_code != 200:
            return {"symbol": sym, "error": f"Screener HTTP {r.status_code}", "found": False}
        html = r.text
    except Exception as exc:
        return {"symbol": sym, "error": str(exc), "found": False}

    m_cid = re.search(r'data-company-id="(\d+)"', html)
    cid = m_cid.group(1) if m_cid else None
    m_title = re.search(r"<h1[^>]*>(.*?)</h1>", html, flags=re.S | re.I)
    comp_name = re.sub(r"<[^>]+>", "", m_title.group(1)).strip() if m_title else sym

    if not cid:
        rec = {
            "symbol": sym,
            "name": comp_name,
            "found": True,
            "fetched_ts": time.time(),
            "fetched_at": _now_iso(),
            "latest_quarter": "",
            "prev_quarter": "",
            "mf_total_pct": 0.0,
            "mf_qoq_chg": 0.0,
            "active_mf_total_pct": 0.0,
            "active_mf_qoq_chg": 0.0,
            "houses_count": 0,
            "fresh_entry_count": 0,
            "active_fresh_entry_count": 0,
            "exit_count": 0,
            "houses": [],
            "schemes": [],
        }
        _save_stock_record(sym, rec)
        return rec

    try:
        r2 = requests.get(
            f"https://www.screener.in/api/3/{cid}/investors/domestic_institutions/quarterly/",
            headers={"User-Agent": UA, "X-Requested-With": "XMLHttpRequest", "Referer": page_url},
            timeout=12,
        )
        raw = r2.json() if r2.status_code == 200 else {}
    except Exception:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}

    try:
        r3 = requests.get(
            f"https://www.screener.in/api/3/{cid}/investors/foreign_institutions/quarterly/",
            headers={"User-Agent": UA, "X-Requested-With": "XMLHttpRequest", "Referer": page_url},
            timeout=12,
        )
        raw_fii = r3.json() if r3.status_code == 200 else {}
    except Exception:
        raw_fii = {}
    if not isinstance(raw_fii, dict):
        raw_fii = {}

    if not raw and not raw_fii:
        fii_empty = analyze_fii_holders({}, "", "", active_mf_total_pct=0.0, parse_pct_fn=_parse_pct)
        rec = {
            "symbol": sym,
            "name": comp_name,
            "found": True,
            "fetched_ts": time.time(),
            "fetched_at": _now_iso(),
            "latest_quarter": "",
            "prev_quarter": "",
            "mf_total_pct": 0.0,
            "mf_qoq_chg": 0.0,
            "active_mf_total_pct": 0.0,
            "active_mf_qoq_chg": 0.0,
            "houses_count": 0,
            "fresh_entry_count": 0,
            "active_fresh_entry_count": 0,
            "exit_count": 0,
            "houses": [],
            "schemes": [],
            **fii_empty,
        }
        _save_stock_record(sym, rec)
        return rec

    # Collect all quarter headers across BOTH DII and FII tables
    all_q: set[str] = set()
    for tbl in (raw, raw_fii):
        for val_map in tbl.values():
            if isinstance(val_map, dict):
                for k in val_map.keys():
                    if k != "setAttributes" and _quarter_sort_key(k) != (0, 0):
                        all_q.add(k)
    quarters = sorted(all_q, key=_quarter_sort_key)
    latest_q = quarters[-1] if quarters else ""
    prev_q = quarters[-2] if len(quarters) >= 2 else ""

    # Parse scheme-level AND clean AMC house rollups
    schemes_out: list[dict[str, Any]] = []
    amc_map: dict[str, dict[str, Any]] = {}

    for entity_name, val_map in raw.items():
        if not isinstance(val_map, dict) or not _is_mf_entity(entity_name):
            continue
        amc = _normalize_amc(entity_name)
        passive = _is_passive_or_arb(entity_name)
        curr_v = (_parse_pct(val_map.get(latest_q, "")) or 0.0) if latest_q else 0.0
        prev_v = (_parse_pct(val_map.get(prev_q, "")) or 0.0) if prev_q else 0.0
        if curr_v == 0.0 and prev_v == 0.0:
            continue
        chg = round(curr_v - prev_v, 2)
        is_new = prev_v == 0.0 and curr_v > 0.0
        is_exit = curr_v == 0.0 and prev_v > 0.0

        schemes_out.append({
            "amc": amc,
            "scheme": re.sub(r"\s+", " ", entity_name).strip(),
            "is_passive_or_arb": passive,
            "prev_pct": prev_v,
            "curr_pct": curr_v,
            "chg": chg,
            "is_new": is_new,
            "is_exit": is_exit,
        })

        slot = amc_map.setdefault(
            amc,
            {
                "amc": amc,
                "prev_pct": 0.0,
                "curr_pct": 0.0,
                "active_prev_pct": 0.0,
                "active_curr_pct": 0.0,
                "has_active": False,
                "schemes": [],
            },
        )
        slot["prev_pct"] = round(slot["prev_pct"] + prev_v, 2)
        slot["curr_pct"] = round(slot["curr_pct"] + curr_v, 2)
        if not passive:
            slot["active_prev_pct"] = round(slot["active_prev_pct"] + prev_v, 2)
            slot["active_curr_pct"] = round(slot["active_curr_pct"] + curr_v, 2)
            if curr_v > 0 or prev_v > 0:
                slot["has_active"] = True
        slot["schemes"].append(re.sub(r"\s+", " ", entity_name).strip())

    houses_out: list[dict[str, Any]] = []
    for amc, s in amc_map.items():
        chg = round(s["curr_pct"] - s["prev_pct"], 2)
        is_new = s["prev_pct"] == 0.0 and s["curr_pct"] > 0.0
        is_exit = s["curr_pct"] == 0.0 and s["prev_pct"] > 0.0
        is_active_new = s["active_prev_pct"] == 0.0 and s["active_curr_pct"] > 0.0
        action = (
            "NEW ENTRY" if is_new
            else ("FULL EXIT" if is_exit
            else ("ADDED" if chg >= 0.02
            else ("TRIMMED" if chg <= -0.02 else "STEADY")))
        )
        houses_out.append({
            "amc": amc,
            "prev_pct": s["prev_pct"],
            "curr_pct": s["curr_pct"],
            "chg": chg,
            "is_new": is_new,
            "is_exit": is_exit,
            "is_active_equity": bool(s["has_active"]),
            "is_active_new": is_active_new,
            "action": action,
            "top_scheme": s["schemes"][0] if s["schemes"] else amc,
            "scheme_count": len(s["schemes"]),
        })

    houses_out.sort(key=lambda x: (-int(x["is_new"]), -x["chg"], -x["curr_pct"]))
    schemes_out.sort(key=lambda x: (-int(x["is_new"]), -x["chg"], -x["curr_pct"]))

    mf_tot = round(sum(h["curr_pct"] for h in houses_out), 2)
    mf_prev = round(sum(h["prev_pct"] for h in houses_out), 2)
    act_tot = round(sum(s["curr_pct"] for s in schemes_out if not s["is_passive_or_arb"]), 2)
    act_prev = round(sum(s["prev_pct"] for s in schemes_out if not s["is_passive_or_arb"]), 2)

    fii_info = analyze_fii_holders(
        raw_fii, latest_q, prev_q, active_mf_total_pct=act_tot, parse_pct_fn=_parse_pct
    )

    rec = {
        "symbol": sym,
        "name": comp_name,
        "found": True,
        "fetched_ts": time.time(),
        "fetched_at": _now_iso(),
        "latest_quarter": latest_q,
        "prev_quarter": prev_q,
        "mf_total_pct": mf_tot,
        "mf_qoq_chg": round(mf_tot - mf_prev, 2),
        "active_mf_total_pct": act_tot,
        "active_mf_qoq_chg": round(act_tot - act_prev, 2),
        "houses_count": sum(1 for h in houses_out if h["curr_pct"] > 0),
        "buying_count": sum(1 for h in houses_out if h["chg"] >= 0.02),
        "selling_count": sum(1 for h in houses_out if h["chg"] <= -0.02),
        "fresh_entry_count": sum(1 for h in houses_out if h["is_new"]),
        "active_fresh_entry_count": sum(1 for h in houses_out if h["is_active_new"]),
        "exit_count": sum(1 for h in houses_out if h["is_exit"]),
        "houses": houses_out,
        "schemes": schemes_out[:25],
        **fii_info,
    }
    _save_stock_record(sym, rec)
    return rec


def _seed_from_smart_money_if_empty() -> dict[str, Any]:
    """Bootstrap MF store from existing smart_money_venn_ml_v2 cache so dashboard is rich immediately."""
    store = _load_store()
    if len(store) >= 25:
        return store
    sm = get_portfolio_state("smart_money_venn_ml_v2") or {}
    items = sm.get("items") or []
    changed = False
    for it in items:
        sym = str(it.get("symbol", "")).upper()
        if not sym or sym in store:
            continue
        inc = it.get("mf_increasing") or []
        dec = it.get("mf_decreasing") or []
        if not inc and not dec:
            continue
        # Re-normalize AMC names cleanly
        merged: dict[str, dict[str, Any]] = {}
        for m in list(inc) + list(dec):
            raw_f = str(m.get("fund") or "")
            if not _is_mf_entity(raw_f):
                continue
            amc = _normalize_amc(raw_f)
            passive = _is_passive_or_arb(raw_f)
            prev_v = float(m.get("prev_pct") or 0.0)
            curr_v = float(m.get("curr_pct") or 0.0)
            slot = merged.setdefault(
                amc,
                {
                    "amc": amc,
                    "prev_pct": 0.0,
                    "curr_pct": 0.0,
                    "has_active": False,
                    "top_scheme": raw_f,
                    "scheme_count": 0,
                },
            )
            slot["prev_pct"] = round(slot["prev_pct"] + prev_v, 2)
            slot["curr_pct"] = round(slot["curr_pct"] + curr_v, 2)
            slot["scheme_count"] += 1
            if not passive:
                slot["has_active"] = True
        houses_out = []
        for amc, s in merged.items():
            chg = round(s["curr_pct"] - s["prev_pct"], 2)
            is_new = s["prev_pct"] == 0.0 and s["curr_pct"] > 0.0
            is_exit = s["curr_pct"] == 0.0 and s["prev_pct"] > 0.0
            houses_out.append({
                "amc": amc,
                "prev_pct": s["prev_pct"],
                "curr_pct": s["curr_pct"],
                "chg": chg,
                "is_new": is_new,
                "is_exit": is_exit,
                "is_active_equity": bool(s["has_active"]),
                "is_active_new": bool(is_new and s["has_active"]),
                "action": "NEW ENTRY" if is_new else ("FULL EXIT" if is_exit else ("ADDED" if chg >= 0.02 else ("TRIMMED" if chg <= -0.02 else "STEADY"))),
                "top_scheme": s["top_scheme"],
                "scheme_count": s["scheme_count"],
            })
        houses_out.sort(key=lambda x: (-int(x["is_new"]), -x["chg"], -x["curr_pct"]))
        store[sym] = {
            "symbol": sym,
            "name": it.get("company_name") or sym,
            "found": True,
            "fetched_ts": 0.0,  # Mark as bootstrap so full scan upgrades to scheme-level
            "fetched_at": sm.get("updated_at") or _now_iso(),
            "latest_quarter": it.get("latest_quarter") or "",
            "prev_quarter": "",
            "mf_total_pct": float(it.get("mf_pct") or 0.0),
            "mf_qoq_chg": float(it.get("mf_qoq_chg") or 0.0),
            "active_mf_total_pct": float(it.get("mf_pct") or 0.0),
            "active_mf_qoq_chg": float(it.get("mf_qoq_chg") or 0.0),
            "houses_count": sum(1 for h in houses_out if h["curr_pct"] > 0),
            "buying_count": sum(1 for h in houses_out if h["chg"] >= 0.02),
            "selling_count": sum(1 for h in houses_out if h["chg"] <= -0.02),
            "fresh_entry_count": sum(1 for h in houses_out if h["is_new"]),
            "active_fresh_entry_count": sum(1 for h in houses_out if h["is_active_new"]),
            "exit_count": sum(1 for h in houses_out if h["is_exit"]),
            "houses": houses_out,
            "schemes": [],
        }
        changed = True
    if changed:
        _save_store(store)
    return store


def _fetch_monthly_mf_news() -> list[dict[str, str]]:
    """Fetch recent 'What Mutual Funds Bought & Sold' monthly disclosure articles from Indian RSS feeds."""
    cached = get_portfolio_state(MF_NEWS_KEY)
    if isinstance(cached, dict) and cached.get("ts") and (time.time() - float(cached["ts"])) < NEWS_TTL_SEC:
        return cached.get("items") or []

    feeds = [
        ("ET Mutual Funds", "https://economictimes.indiatimes.com/mf/mf-news/rssfeeds/5575607.cms"),
        ("ET Stocks", "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"),
        ("LiveMint Markets", "https://www.livemint.com/rss/markets"),
    ]
    kw_re = re.compile(
        r"\b(mutual\s+fund|mf\s+house|amc|bought|sold|fresh\s+entry|complete\s+exit|stake\s+in|hdfc\s+mf|sbi\s+mf|quant\s+mf|nippon\s+india|parag\s+parikh|motilal\s+oswal|icici\s+pru|kotak\s+mf)\b",
        re.I,
    )
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for src, url in feeds:
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=7)
            if r.status_code != 200:
                continue
            root = ET.fromstring(r.content)
            for it in root.findall(".//item")[:35]:
                title = (it.findtext("title") or "").strip()
                desc = (it.findtext("description") or "").strip()
                link = (it.findtext("link") or "").strip()
                pub = (it.findtext("pubDate") or "").strip()[:16]
                blob = f"{title} {desc}"
                if not title or not kw_re.search(blob):
                    continue
                if not any(w in blob.lower() for w in ("stock", "share", "bought", "sold", "entry", "exit", "stake", "holding", "portfolio", "crore")):
                    continue
                k = re.sub(r"[^a-z0-9]+", "", title.lower())[:50]
                if k in seen:
                    continue
                seen.add(k)
                items.append({"title": title, "source": src, "url": link, "date": pub})
        except Exception:
            continue
    items = items[:12]
    save_portfolio_state(MF_NEWS_KEY, {"ts": time.time(), "items": items})
    return items


def get_mf_radar_dashboard(include_news: bool = True) -> dict[str, Any]:
    """Assemble the complete Mutual Fund Holdings & Fresh-Buy Radar from cached SEBI data (< 50 ms)."""
    store = _seed_from_smart_money_if_empty()

    holdings = get_portfolio_state("holdings") or []
    hold_map = {
        str(h.get("symbol", "")).upper(): h
        for h in holdings
        if isinstance(h, dict) and h.get("asset_type") == "Equity" and h.get("symbol")
    }
    comm = get_portfolio_state("committee_review_v1") or {}
    comm_map = {
        str(r.get("symbol", "")).upper(): r
        for r in (comm.get("holdings") or []) + (comm.get("new_ideas") or [])
        if r.get("symbol")
    }
    omni = get_portfolio_state("omni_ml_latest_v1") or {}
    omni_map = {str(x.get("symbol", "")).upper(): x for x in (omni.get("items") or []) if x.get("symbol")}

    # Universe metadata for sector lookup
    uni_meta: dict[str, dict[str, str]] = {}
    for u in ("nifty500", "nifty100"):
        try:
            for item in get_universe_stocks(u):
                s = str(item.get("symbol", "")).upper()
                if s and s not in uni_meta:
                    uni_meta[s] = {"name": str(item.get("name") or s), "sector": str(item.get("sector") or "")}
        except Exception:
            pass

    fresh_entries: list[dict[str, Any]] = []
    stock_rows: list[dict[str, Any]] = []
    amc_agg: dict[str, dict[str, Any]] = {}
    fii_house_agg: dict[str, dict[str, Any]] = {}
    fii_fresh_entries: list[dict[str, Any]] = []
    fii_shell_warnings: list[dict[str, Any]] = []
    fii_indexed_count = 0

    for sym, rec in store.items():
        if not isinstance(rec, dict) or not rec.get("found"):
            continue
        h = hold_map.get(sym)
        cr = comm_map.get(sym) or {}
        om = omni_map.get(sym) or {}
        sector = cr.get("sector") or (uni_meta.get(sym) or {}).get("sector") or (get_cached_fundamental(f"{sym}.NS") or {}).get("sector") or ""
        name = rec.get("name") or cr.get("name") or (uni_meta.get(sym) or {}).get("name") or sym
        owned = bool(h)
        price = cr.get("price") or om.get("price") or (h.get("ltp") if h else None)
        verdict = cr.get("verdict") or om.get("omni_verdict")
        omni_prob = om.get("omni_win_prob_pct")
        houses = rec.get("houses") or []

        new_houses = [x for x in houses if x.get("is_new")]
        active_new_houses = [x for x in houses if x.get("is_active_new")]
        exit_houses = [x for x in houses if x.get("is_exit")]
        added_houses = [x for x in houses if not x.get("is_new") and float(x.get("chg") or 0) >= 0.02]
        trimmed_houses = [x for x in houses if not x.get("is_exit") and float(x.get("chg") or 0) <= -0.02]

        stock_obj = {
            "symbol": sym,
            "name": name,
            "sector": sector,
            "owned": owned,
            "pnl_pct": round(float(h.get("net_chg_pct") or 0), 1) if h else None,
            "cur_val_inr": round(float(h.get("cur_val") or 0), 0) if h else None,
            "price": price,
            "latest_quarter": rec.get("latest_quarter") or "",
            "mf_total_pct": float(rec.get("mf_total_pct") or 0.0),
            "mf_qoq_chg": float(rec.get("mf_qoq_chg") or 0.0),
            "active_mf_total_pct": float(rec.get("active_mf_total_pct") or 0.0),
            "active_mf_qoq_chg": float(rec.get("active_mf_qoq_chg") or 0.0),
            "houses_count": int(rec.get("houses_count") or 0),
            "buying_count": int(rec.get("buying_count") or 0),
            "selling_count": int(rec.get("selling_count") or 0),
            "fresh_entry_count": len(new_houses),
            "active_fresh_entry_count": len(active_new_houses),
            "exit_count": len(exit_houses),
            "verdict": verdict,
            "composite": cr.get("composite"),
            "omni_win_prob_pct": omni_prob,
            "new_entrants": [
                {"amc": x["amc"], "curr_pct": x["curr_pct"], "is_active": x.get("is_active_equity", True), "scheme": x.get("top_scheme", x["amc"])}
                for x in new_houses
            ],
            "top_buyers": [
                {"amc": x["amc"], "prev_pct": x["prev_pct"], "curr_pct": x["curr_pct"], "chg": x["chg"], "is_new": x.get("is_new", False)}
                for x in (new_houses + added_houses)[:5]
            ],
            "top_sellers": [
                {"amc": x["amc"], "prev_pct": x["prev_pct"], "curr_pct": x["curr_pct"], "chg": x["chg"], "is_exit": x.get("is_exit", False)}
                for x in (exit_houses + trimmed_houses)[:5]
            ],
            "fii_quality_grade": rec.get("fii_quality_grade") or None,
            "shell_risk_flag": bool(rec.get("shell_risk_flag", False)),
            "shell_risk_reason": rec.get("shell_risk_reason") or "",
            "tier1_fii_pct": float(rec.get("tier1_fii_pct") or 0.0),
            "tier1_fii_qoq": float(rec.get("tier1_fii_qoq") or 0.0),
            "sovereign_fii_pct": float(rec.get("sovereign_fii_pct") or 0.0),
            "passive_fii_pct": float(rec.get("passive_fii_pct") or 0.0),
            "odi_fii_pct": float(rec.get("odi_fii_pct") or 0.0),
            "unverified_fii_pct": float(rec.get("unverified_fii_pct") or 0.0),
            "tier1_fii_fresh_count": int(rec.get("tier1_fii_fresh_count") or 0),
            "top_tier1_fiis": [
                {
                    "house": fh.get("house"),
                    "name": fh.get("name"),
                    "tier": fh.get("tier"),
                    "tier_label": fh.get("tier_label"),
                    "curr_pct": fh.get("curr_pct"),
                    "chg": fh.get("chg"),
                    "is_new": fh.get("is_new", False),
                }
                for fh in (rec.get("fii_holders") or [])
                if fh.get("tier") in ("tier1_sovereign", "tier1_active")
            ][:5],
            "unverified_fiis": [
                {
                    "house": fh.get("house"),
                    "name": fh.get("name"),
                    "curr_pct": fh.get("curr_pct"),
                    "chg": fh.get("chg"),
                    "is_shell_hint": fh.get("is_shell_hint", False),
                }
                for fh in (rec.get("fii_holders") or [])
                if fh.get("tier") == "unverified_offshore" and float(fh.get("curr_pct") or 0) > 0
            ][:5],
        }
        stock_rows.append(stock_obj)

        if "fii_quality_grade" in rec:
            fii_indexed_count += 1
        if stock_obj["tier1_fii_fresh_count"] > 0:
            fii_fresh_entries.append(stock_obj)
        if stock_obj["shell_risk_flag"]:
            fii_shell_warnings.append(stock_obj)

        # Populate Reverse Marquee FII House Explorer (Tier-1 Sovereign & Active only)
        for fh in (rec.get("fii_holders") or []):
            if fh.get("tier") not in ("tier1_sovereign", "tier1_active"):
                continue
            fhouse = str(fh.get("house") or "")
            if not fhouse:
                continue
            fslot = fii_house_agg.setdefault(
                fhouse,
                {
                    "house": fhouse,
                    "tier": fh.get("tier"),
                    "tier_label": fh.get("tier_label"),
                    "stocks_held": 0,
                    "owned_overlap_count": 0,
                    "new_entries": [],
                    "increased": [],
                    "holdings": [],
                },
            )
            fmove = {
                "symbol": sym,
                "name": name,
                "sector": sector,
                "owned": owned,
                "price": price,
                "verdict": verdict,
                "prev_pct": fh.get("prev_pct", 0.0),
                "curr_pct": fh.get("curr_pct", 0.0),
                "chg": fh.get("chg", 0.0),
                "is_new": bool(fh.get("is_new", False)),
                "entity_name": fh.get("name", fhouse),
                "quarter": rec.get("latest_quarter") or "",
            }
            if float(fh.get("curr_pct") or 0) > 0:
                fslot["stocks_held"] += 1
                if owned:
                    fslot["owned_overlap_count"] += 1
                fslot["holdings"].append(fmove)
            if fh.get("is_new"):
                fslot["new_entries"].append(fmove)
            elif float(fh.get("chg") or 0) >= 0.02:
                fslot["increased"].append(fmove)

        if new_houses:
            fresh_entries.append(stock_obj)

        # Populate reverse AMC Fund-House index
        for hs in houses:
            amc = hs["amc"]
            slot = amc_agg.setdefault(
                amc,
                {
                    "amc": amc,
                    "stocks_held": 0,
                    "new_entries": [],
                    "increased": [],
                    "decreased": [],
                    "exits": [],
                    "owned_overlap_count": 0,
                },
            )
            move = {
                "symbol": sym,
                "name": name,
                "sector": sector,
                "owned": owned,
                "price": price,
                "verdict": verdict,
                "omni_win_prob_pct": omni_prob,
                "prev_pct": hs["prev_pct"],
                "curr_pct": hs["curr_pct"],
                "chg": hs["chg"],
                "is_active_equity": hs.get("is_active_equity", True),
                "top_scheme": hs.get("top_scheme", amc),
                "quarter": rec.get("latest_quarter") or "",
            }
            if hs["curr_pct"] > 0:
                slot["stocks_held"] += 1
                if owned:
                    slot["owned_overlap_count"] += 1
            if hs.get("is_new"):
                slot["new_entries"].append(move)
            elif hs.get("is_exit"):
                slot["exits"].append(move)
            elif float(hs.get("chg") or 0) >= 0.02:
                slot["increased"].append(move)
            elif float(hs.get("chg") or 0) <= -0.02:
                slot["decreased"].append(move)

    fresh_entries.sort(
        key=lambda x: (-x["active_fresh_entry_count"], -x["fresh_entry_count"], -x["mf_qoq_chg"], -(x["omni_win_prob_pct"] or 0))
    )
    top_accum = sorted(
        [s for s in stock_rows if s["mf_qoq_chg"] > 0.05 or s["buying_count"] > s["selling_count"]],
        key=lambda x: (-x["mf_qoq_chg"], -x["buying_count"]),
    )[:30]
    top_exits = sorted(
        [s for s in stock_rows if s["exit_count"] > 0 or s["mf_qoq_chg"] < -0.10],
        key=lambda x: (-x["exit_count"], x["mf_qoq_chg"]),
    )[:30]

    portfolio_buying = sorted(
        [s for s in stock_rows if s["owned"] and (s["fresh_entry_count"] > 0 or s["mf_qoq_chg"] >= 0.05 or s["buying_count"] > s["selling_count"])],
        key=lambda x: (-x["fresh_entry_count"], -x["mf_qoq_chg"]),
    )
    portfolio_selling = sorted(
        [s for s in stock_rows if s["owned"] and (s["exit_count"] > 0 or s["mf_qoq_chg"] <= -0.05 or s["selling_count"] > s["buying_count"])],
        key=lambda x: (-x["exit_count"], x["mf_qoq_chg"]),
    )

    amc_list: list[dict[str, Any]] = []
    for amc, s in amc_agg.items():
        s["new_entries"].sort(key=lambda m: (-int(m["is_active_equity"]), -m["curr_pct"]))
        s["increased"].sort(key=lambda m: -m["chg"])
        s["decreased"].sort(key=lambda m: m["chg"])
        s["exits"].sort(key=lambda m: -m["prev_pct"])
        amc_list.append({
            "amc": amc,
            "stocks_held": s["stocks_held"],
            "new_count": len(s["new_entries"]),
            "active_new_count": sum(1 for m in s["new_entries"] if m["is_active_equity"]),
            "increased_count": len(s["increased"]),
            "decreased_count": len(s["decreased"]),
            "exits_count": len(s["exits"]),
            "owned_overlap_count": s["owned_overlap_count"],
            "new_entries": s["new_entries"][:25],
            "increased": s["increased"][:25],
            "decreased": s["decreased"][:20],
            "exits": s["exits"][:20],
        })
    amc_list.sort(key=lambda a: (-(a["active_new_count"] * 4 + a["new_count"] * 2 + a["increased_count"]), -a["stocks_held"]))

    fii_fresh_entries.sort(
        key=lambda x: (-x["tier1_fii_fresh_count"], -x["tier1_fii_qoq"], -x["tier1_fii_pct"])
    )
    fii_marquee_accum = sorted(
        [s for s in stock_rows if s["tier1_fii_pct"] > 0 and not s["shell_risk_flag"]],
        key=lambda x: (-int(x["tier1_fii_qoq"] > 0), -x["tier1_fii_qoq"], -x["tier1_fii_pct"]),
    )[:35]
    fii_shell_warnings.sort(key=lambda x: (-int(x["owned"]), -x["unverified_fii_pct"]))

    fii_house_list: list[dict[str, Any]] = []
    for fhouse, s in fii_house_agg.items():
        s["new_entries"].sort(key=lambda m: -m["curr_pct"])
        s["increased"].sort(key=lambda m: -m["chg"])
        s["holdings"].sort(key=lambda m: (-int(m["is_new"]), -m["curr_pct"]))
        fii_house_list.append({
            "house": fhouse,
            "tier": s["tier"],
            "tier_label": s["tier_label"],
            "stocks_held": s["stocks_held"],
            "new_count": len(s["new_entries"]),
            "increased_count": len(s["increased"]),
            "owned_overlap_count": s["owned_overlap_count"],
            "new_entries": s["new_entries"][:20],
            "increased": s["increased"][:20],
            "holdings": s["holdings"][:30],
        })
    fii_house_list.sort(
        key=lambda a: (-(a["new_count"] * 4 + a["increased_count"] * 2 + a["stocks_held"]), a["house"])
    )

    portfolio_covered = sum(1 for sym in hold_map if sym in store and store[sym].get("fetched_ts", 0) > 0)
    news_items = _fetch_monthly_mf_news() if include_news else []

    return {
        "updated_at": _now_iso(),
        "stocks_indexed": len(stock_rows),
        "stocks_with_mf": sum(1 for s in stock_rows if s["houses_count"] > 0),
        "portfolio_total": len(hold_map),
        "portfolio_scheme_covered": portfolio_covered,
        "fresh_entry_stocks_count": len(fresh_entries),
        "active_fresh_entry_stocks_count": sum(1 for s in fresh_entries if s["active_fresh_entry_count"] > 0),
        "amc_count": len(amc_list),
        "fii_indexed_count": fii_indexed_count,
        "fii_marquee_count": sum(1 for s in stock_rows if s.get("fii_quality_grade") == "Marquee"),
        "fii_shell_risk_count": len(fii_shell_warnings),
        "fresh_entries": fresh_entries[:50],
        "top_accumulations": top_accum,
        "top_exits": top_exits,
        "portfolio_buying": portfolio_buying,
        "portfolio_selling": portfolio_selling,
        "amcs": amc_list[:35],
        "fii_fresh_entries": fii_fresh_entries[:40],
        "fii_marquee_accum": fii_marquee_accum,
        "fii_shell_warnings": fii_shell_warnings[:30],
        "fii_houses": fii_house_list[:35],
        "monthly_news": news_items,
    }


# ---------------------------------------------------------------------------
# Background Full-Universe MF Scanner (Portfolio + NIFTY 100 + Niche)
# ---------------------------------------------------------------------------

class MfRadarScanManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._active_job_id: Optional[str] = None

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            j = self._jobs.get(job_id)
            return dict(j) if j else None

    def latest_job(self) -> Optional[dict[str, Any]]:
        with self._lock:
            if not self._active_job_id:
                return None
            j = self._jobs.get(self._active_job_id)
            return dict(j) if j else None

    def start_scan(self, force_refresh: bool = False) -> dict[str, Any]:
        with self._lock:
            if self._active_job_id:
                cur = self._jobs.get(self._active_job_id)
                if cur and cur.get("status") == "running":
                    return dict(cur)

            job_id = f"mf-{uuid.uuid4().hex[:8]}"
            job = {
                "job_id": job_id,
                "status": "running",
                "started_at": _now_iso(),
                "finished_at": None,
                "total": 0,
                "completed": 0,
                "fetched_live": 0,
                "cached_reused": 0,
                "errors": 0,
                "message": "Collecting portfolio + NIFTY 500 (large, mid & small caps) stock list...",
            }
            self._jobs[job_id] = job
            self._active_job_id = job_id

        threading.Thread(target=self._run, args=(job_id, force_refresh), daemon=True, name="mf-radar-scan").start()
        return dict(job)

    def _run(self, job_id: str, force_refresh: bool) -> None:
        try:
            holdings = get_portfolio_state("holdings") or []
            hold_syms = [
                str(h.get("symbol", "")).upper()
                for h in holdings
                if isinstance(h, dict) and h.get("asset_type") == "Equity" and h.get("symbol")
            ]
            n100_syms = [str(x.get("symbol", "")).upper() for x in get_universe_stocks("nifty500") if x.get("symbol")]
            comm = get_portfolio_state("committee_review_v1") or {}
            comm_syms = [
                str(r.get("symbol", "")).upper()
                for r in (comm.get("new_ideas") or [])[:40]
                if r.get("symbol")
            ]

            # Deduplicated priority order: user's holdings first, then Committee ideas, then NIFTY 100
            ordered = list(dict.fromkeys(hold_syms + comm_syms + n100_syms))
            store = _load_store()
            now_ts = time.time()

            to_fetch = []
            reused = 0
            for sym in ordered:
                c = store.get(sym)
                if not force_refresh and isinstance(c, dict) and float(c.get("fetched_ts") or 0) > 0 and "fii_quality_grade" in c and (now_ts - float(c["fetched_ts"])) < STOCK_TTL_SEC:
                    reused += 1
                else:
                    to_fetch.append(sym)

            with self._lock:
                self._jobs[job_id].update({
                    "total": len(ordered),
                    "completed": reused,
                    "cached_reused": reused,
                    "message": f"Fetching SEBI MF disclosures for {len(to_fetch)} stocks ({reused} fresh in cache)...",
                })

            # Polite parallel fetch (3 workers, slight pacing to stay friendly with Screener.in)
            def _worker(sym: str) -> tuple[str, bool]:
                time.sleep(0.9)
                res = fetch_stock_mf_holdings(sym, force_refresh=True)
                return sym, bool(res.get("found"))

            if to_fetch:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    futs = {pool.submit(_worker, s): s for s in to_fetch}
                    for fut in as_completed(futs):
                        sym = futs[fut]
                        ok = False
                        try:
                            _, ok = fut.result()
                        except Exception:
                            ok = False
                        with self._lock:
                            j = self._jobs[job_id]
                            j["completed"] += 1
                            if ok:
                                j["fetched_live"] += 1
                            else:
                                j["errors"] += 1
                            j["message"] = f"Scanned {j['completed']}/{j['total']} stocks (latest: {sym})..."

            with self._lock:
                j = self._jobs[job_id]
                j["status"] = "completed"
                j["finished_at"] = _now_iso()
                j["message"] = f"Completed SEBI MF scan across {j['total']} stocks ({j['fetched_live']} live, {j['cached_reused']} cached)."
        except Exception as exc:
            logger.exception("MF Radar scan failed: %s", exc)
            with self._lock:
                j = self._jobs[job_id]
                j["status"] = "failed"
                j["finished_at"] = _now_iso()
                j["message"] = str(exc)


mf_radar_manager = MfRadarScanManager()
