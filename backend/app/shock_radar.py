"""Artha Live Shock & Catalyst Radar — closes the quant blind spot between yesterday's model scores
and today's live tape + breaking real-world news.

What it does:
  1. Batch-scans all user equity holdings + all Committee/CIO Buy/Add More recommendations + NSE sector
     indices using live intraday OHLCV (~3 seconds).
  2. Flags:
       - Model-vs-Tape Conflicts ("Blind-Spot Vetoes"): models recommend Buy / Add More / Accumulate,
         yet live price is down >= 2.5% or below swing stop-loss.
       - Down Shocks (<= -3.0%, or <= -2.0% on >= 2.0x RVOL) & Up Surges (>= +4.0%, or >= +2.5% on >= 2.2x RVOL).
  3. Peer & Sector Contagion Check: compares each stock's move against its NSE sector index & NIFTY 50
     to instantly distinguish Stock-Specific Shock vs Sector-Wide Move vs Broad Market Selloff.
  4. Live Catalyst Pull: fetches stock-specific Google News India RSS (last 72h) + Yahoo ticker news +
     cached Market Buzz headlines.
  5. AI Catalyst Classifier (GPT-5.4-mini via app.llm, with deterministic fallback):
     classifies into Structural / Fundamental Shock, Policy / One-Time Event, Sector / Global Contagion,
     Positive Catalyst, or Unexplained / Technical Flush — and outputs a plain-English reason, playbook,
     and Buy Veto flag wired straight into the Central Brain (CIO) & Artha Atlas.
  6. Shock Memory Ledger: logs every detected shock in SQLite (`shock_memory_ledger_v1`) so Artha's
     Self-Learning Beast can measure which shock types bounce vs bleed over +5D/+10D.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import requests
import yfinance as yf

from .cache import get_cached_fundamental, get_portfolio_state, save_portfolio_state
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

SHOCK_CACHE_KEY = "live_shock_radar_v1"
SHOCK_LEDGER_KEY = "shock_memory_ledger_v1"
SHOCK_TTL_SEC = 600  # 10 min intraday cache
IST = timezone(timedelta(hours=5, minutes=30))

SECTOR_BENCHMARKS: dict[str, tuple[str, str]] = {
    "Financial Services": ("^NSEBANK", "Bank NIFTY"),
    "Banks": ("^NSEBANK", "Bank NIFTY"),
    "PSU Banks": ("^CNXPSUBANK", "PSU Banks"),
    "Healthcare": ("^CNXPHARMA", "Pharma"),
    "Pharma": ("^CNXPHARMA", "Pharma"),
    "Technology": ("^CNXIT", "IT"),
    "IT": ("^CNXIT", "IT"),
    "Consumer Cyclical": ("^CNXAUTO", "Auto"),
    "Auto": ("^CNXAUTO", "Auto"),
    "Basic Materials": ("^CNXMETAL", "Metals"),
    "Metals": ("^CNXMETAL", "Metals"),
    "Energy": ("^CNXENERGY", "Energy"),
    "Consumer Defensive": ("^CNXFMCG", "FMCG"),
    "Real Estate": ("^CNXREALTY", "Realty"),
    "Industrials": ("^CNXINFRA", "Infra"),
    "Communication Services": ("^CNXMEDIA", "Media"),
    "Utilities": ("^CNXENERGY", "Energy"),
}

PSU_BANK_SYMBOLS = {
    "SBIN", "BANKBARODA", "PNB", "CANBK", "UNIONBANK", "INDIANB",
    "MAHABANK", "IOB", "UCOBANK", "CENTRALBK", "BANKINDIA", "PSB",
}

CATALYST_SYSTEM_PROMPT = """You are Artha's Senior Equity Desk Catalyst Analyst for Indian NSE stocks.
Given a stock's live intraday shock data (price move, volume surge, sector peer move, 50DMA/200DMA, Artha's prior quant model verdict) and the latest 72-hour Indian financial news headlines, explain concisely WHY the stock is moving today and whether to VETO a model's Buy/Add More recommendation.

Return STRICT JSON with exactly these keys:
{
  "category": one of ["Structural / Fundamental Shock", "Policy / One-Time Event", "Sector / Global Contagion", "Positive Catalyst", "Unexplained / Technical Flush"],
  "severity": one of ["critical", "high", "medium", "positive"],
  "veto_buy": boolean (true if the stock is down sharply today on real bad news, policy shock, or unexplained heavy selling so investors should NOT blindly buy today even if yesterday's quant model liked it),
  "action_tag": short 2-4 word badge like "VETO BUY · WAIT", "PAUSE 2-3 DAYS", "WATCH 50DMA", "CHECK STOP GUARD", or "RIDE CATALYST",
  "headline_reason": 1-2 crisp sentences in plain English citing the EXACT real news catalyst from the headlines (never invent news; if headlines don't explain the move, explicitly say no stock-specific headline was found and point to sector/technical flow),
  "playbook": 1 short actionable sentence referencing the key level (50DMA / stop-loss / peer divergence) without panic-selling or knife-catching.
}"""


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


def _company_meta_map() -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for u in ("nifty500", "nifty100"):
        try:
            for item in get_universe_stocks(u):
                sym = str(item.get("symbol", "")).upper()
                if sym and sym not in out:
                    out[sym] = {
                        "name": str(item.get("name") or sym),
                        "sector": str(item.get("sector") or ""),
                    }
        except Exception:
            pass
    return out


def _resolve_sector_benchmark(symbol: str, sector: str) -> tuple[str, str]:
    if symbol in PSU_BANK_SYMBOLS:
        return ("^CNXPSUBANK", "PSU Banks")
    return SECTOR_BENCHMARKS.get(sector, ("^NSEI", "NIFTY 50"))


def _fetch_stock_headlines(symbol: str, company_name: str, buzz_cache: Optional[dict[str, Any]] = None) -> list[dict[str, str]]:
    """Pull fresh 72h headlines from Google News India RSS + cached Market Buzz + Yahoo ticker news."""
    headlines: list[dict[str, str]] = []
    seen_titles: set[str] = set()

    def _add(title: str, source: str, url: str, pub: str) -> None:
        t = _strip_html(title)
        if not t:
            return
        tl = t.lower()
        # Skip generic stock-quote landing pages that aren't real news
        if any(noise in tl for noise in ("share price - live", "stock price & chart", "share price today, live nse", "share price live updates")):
            return
        k = re.sub(r"[^a-z0-9]+", "", tl)[:55]
        if k in seen_titles:
            return
        seen_titles.add(k)
        headlines.append({"title": t, "source": source, "url": url, "published_at": pub})

    # 1. Google News India RSS (live, stock-specific, 3-day window)
    clean_name = re.sub(r"\b(Ltd|Limited|India|Industries|Enterprises|Corp|Corporation)\b\.?", "", company_name or "", flags=re.I).strip()
    if clean_name and clean_name.upper() != symbol:
        q = f'("{clean_name}" OR "{symbol}") (plunge OR fall OR crash OR rally OR surge OR waiver OR OFS OR SEBI OR RBI OR results OR order OR deal OR downgrade) when:3d'
    else:
        q = f'"{symbol}" (NSE OR BSE OR share OR stock) when:3d'

    rss_url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=en-IN&gl=IN&ceid=IN:en"
    try:
        resp = requests.get(
            rss_url,
            timeout=6,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"},
        )
        if resp.status_code == 200 and resp.content:
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item")[:8]:
                title = item.findtext("title") or ""
                link = item.findtext("link") or ""
                pub = item.findtext("pubDate") or ""
                src_el = item.find("source")
                src = (src_el.text if src_el is not None and src_el.text else "Google News").strip()
                # Strip trailing " - Source" from Google News title
                if " - " in title and title.endswith(src):
                    title = title[: -(len(src) + 3)].strip()
                _add(title, src, link, pub)
    except Exception as exc:
        logger.debug("Google News RSS failed for %s: %s", symbol, exc)

    # 2. Cached Market Buzz headlines if any
    if isinstance(buzz_cache, dict):
        for bucket in ("portfolio_buzz", "bullish_catalysts", "bearish_alerts"):
            for item in buzz_cache.get(bucket) or []:
                if str(item.get("symbol", "")).upper() == symbol:
                    for h in (item.get("headlines") or [])[:4]:
                        _add(h.get("title", ""), h.get("source", "Market Buzz"), h.get("url", ""), h.get("published_at", ""))

    # 3. Yahoo Finance news fallback if < 2 headlines found
    if len(headlines) < 2:
        try:
            for n in (yf.Ticker(f"{symbol}.NS").news or [])[:4]:
                c = n.get("content") or n
                title = c.get("title") or ""
                pub = str(c.get("pubDate") or c.get("providerPublishTime") or "")
                link = ((c.get("canonicalUrl") or {}).get("url") or c.get("link") or "")
                src = ((c.get("provider") or {}).get("displayName") or "Yahoo Finance")
                _add(title, src, link, pub)
        except Exception:
            pass

    return headlines[:6]


def _rule_based_classify(shock: dict[str, Any], headlines: list[dict[str, str]]) -> dict[str, Any]:
    """Fast deterministic catalyst classifier used when LLM is unavailable or times out."""
    chg = float(shock["day_chg_pct"])
    scope = shock["scope"]
    ma50 = shock.get("ma50")
    stop = shock.get("model_stop_loss")
    blob = " ".join(h["title"].lower() for h in headlines)

    is_down = chg < 0
    top_hl = headlines[0]["title"] if headlines else ""

    if not is_down:
        cat = "Positive Catalyst" if headlines else "Sector / Global Contagion"
        return {
            "category": cat,
            "severity": "positive",
            "veto_buy": False,
            "action_tag": "RIDE CATALYST" if headlines else "MOMENTUM SURGE",
            "headline_reason": top_hl if top_hl else f"Up {chg:+.1f}% on {shock['rvol']:.1f}× volume ({scope.lower()}) with no major negative overhang.",
            "playbook": "Avoid chasing extended intraday spikes; watch for a clean close above VWAP / high-volume breakout.",
        }

    # Down-move rules (strict word boundaries so "ban" never matches "bank"!)
    structural_re = re.compile(r"\b(fraud|sebi\s+(ban|bar|order|action)|rbi\s+(ban|bar|curb|restriction)|insolvency|default|auditor\s+exit|resigns?|raid|probe|usfda\s+warning|import\s+alert|net\s+loss|profit\s+(plunges?|drops?|falls?)|downgrades?)\b", re.I)
    policy_re = re.compile(r"\b(waiver|relief\s+package|pension|supreme\s+court|ofs|offer\s+for\s+sale|block\s+deal|stake\s+sale|buyback\s+closure|tariff|strike|penalty|tax|qip|ex-dividend|ex-date)\b", re.I)

    if structural_re.search(blob):
        cat = "Structural / Fundamental Shock"
        sev = "critical"
        veto = True
        tag = "VETO BUY · RISK"
        play = f"Do not average down or follow prior Buy models until fundamental clarity emerges; respect hard floor below ₹{ma50 or stop or shock['day_low']}."
    elif policy_re.search(blob):
        cat = "Policy / One-Time Event"
        sev = "high" if abs(chg) >= 5.0 else "medium"
        veto = True
        tag = "PAUSE 2-3 DAYS"
        play = f"Event/policy-driven selloff on {shock['rvol']:.1f}× volume — don't panic-sell into the first flush, and wait 2-3 sessions to see if 50DMA (₹{ma50}) holds before adding." if ma50 else "Wait 2-3 sessions for institutional de-risking to finish before acting."
    elif scope == "Stock-Specific Shock" and headlines:
        cat = "Policy / One-Time Event"
        sev = "high"
        veto = True
        tag = "VETO BUY · CHECK NEWS"
        play = f"Stock-specific drop ({shock['rel_vs_sector_pct']:+.1f}% vs {shock['sector_bench_name']}); pause new buys until selling volume cools near ₹{ma50 or shock['day_low']}."
    elif scope in ("Sector-Wide Move", "Broad Market Move"):
        cat = "Sector / Global Contagion"
        sev = "medium"
        veto = abs(chg) >= 3.5 or bool(shock.get("broke_stop"))
        tag = "WATCH 50DMA SUPPORT"
        play = f"Moved with {shock['sector_bench_name']} ({shock['sector_chg_pct']:+.1f}%) rather than company-specific bad news; watch support near 50DMA (₹{ma50})." if ma50 else f"Dragged by {shock['sector_bench_name']} weakness; wait for sector stabilization."
    else:
        cat = "Unexplained / Technical Flush"
        sev = "high" if abs(chg) >= 4.0 else "medium"
        veto = True
        tag = "CHECK STOP GUARD"
        play = f"No fresh headline found for this {chg:+.1f}% drop on {shock['rvol']:.1f}× volume — treat as institutional distribution/stop-hunt and guard ₹{ma50 or stop or shock['day_low']}."

    reason = (
        f"Live news points to: {top_hl}"
        if top_hl
        else f"Down {chg:+.1f}% ({shock['rel_vs_sector_pct']:+.1f}% vs {shock['sector_bench_name']}) on {shock['rvol']:.1f}× volume; no stock-specific news headline found in the last 72h."
    )
    return {
        "category": cat,
        "severity": sev,
        "veto_buy": veto,
        "action_tag": tag,
        "headline_reason": reason[:280],
        "playbook": play[:240],
    }


def _classify_shock(shock: dict[str, Any], headlines: list[dict[str, str]], use_llm: bool = True) -> dict[str, Any]:
    """Use GPT-5.4-mini (when configured) to synthesize headlines + peer divergence into a crisp diagnosis."""
    fallback = _rule_based_classify(shock, headlines)
    if not use_llm:
        return {**fallback, "ai_powered": False}
    try:
        from .llm import chat_json, llm_status

        if not llm_status().get("configured"):
            return {**fallback, "ai_powered": False}

        payload = {
            "symbol": shock["symbol"],
            "company_name": shock["name"],
            "sector": shock["sector"],
            "live_price": shock["price"],
            "day_change_pct": shock["day_chg_pct"],
            "relative_volume_vs_20d": shock["rvol"],
            "sector_benchmark": shock["sector_bench_name"],
            "sector_change_pct": shock["sector_chg_pct"],
            "divergence_vs_sector_pct": shock["rel_vs_sector_pct"],
            "nifty_change_pct": shock["nifty_chg_pct"],
            "scope_classification": shock["scope"],
            "ma50": shock.get("ma50"),
            "ma200": shock.get("ma200"),
            "artha_prior_verdict": shock.get("model_verdict"),
            "artha_prior_composite": shock.get("model_composite"),
            "artha_stop_loss": shock.get("model_stop_loss"),
            "broke_stop_today": shock.get("broke_stop"),
            "owned": shock.get("owned"),
            "user_pnl_pct": shock.get("pnl_pct"),
            "latest_72h_headlines": [f"[{h['source']}] {h['title']}" for h in headlines],
        }
        out = chat_json(CATALYST_SYSTEM_PROMPT, json.dumps(payload, ensure_ascii=False), max_tokens=450, timeout=18)
        cat = str(out.get("category") or fallback["category"]).strip()
        sev = str(out.get("severity") or fallback["severity"]).strip().lower()
        if sev not in ("critical", "high", "medium", "positive"):
            sev = fallback["severity"]
        return {
            "category": cat,
            "severity": sev,
            "veto_buy": bool(out.get("veto_buy")) if shock["day_chg_pct"] < 0 else False,
            "action_tag": str(out.get("action_tag") or fallback["action_tag"]).strip()[:32],
            "headline_reason": str(out.get("headline_reason") or fallback["headline_reason"]).strip()[:320],
            "playbook": str(out.get("playbook") or fallback["playbook"]).strip()[:260],
            "ai_powered": True,
        }
    except Exception as exc:
        logger.debug("Shock LLM classifier fallback for %s: %s", shock["symbol"], exc)
        return {**fallback, "ai_powered": False}


def _extract_ticker_df(raw: pd.DataFrame, ticker: str, single: bool = False) -> Optional[pd.DataFrame]:
    try:
        df = raw if single else raw[ticker]
        if df is None or df.empty:
            return None
        df = df.dropna(subset=["Close"])
        return df if len(df) >= 2 else None
    except Exception:
        return None


def _compute_metrics(df: pd.DataFrame) -> Optional[dict[str, Any]]:
    if df is None or len(df) < 2:
        return None
    close = df["Close"].astype(float)
    vol = df["Volume"].astype(float) if "Volume" in df.columns else pd.Series([0.0] * len(df))
    last = float(close.iloc[-1])
    prev = float(close.iloc[-2])
    if prev <= 0 or last <= 0:
        return None
    day_chg = (last / prev - 1.0) * 100.0
    v_today = float(vol.iloc[-1]) if len(vol) >= 1 else 0.0
    v_hist = vol.iloc[:-1].tail(20)
    v_avg = float(v_hist[v_hist > 0].mean()) if len(v_hist[v_hist > 0]) > 0 else 0.0
    rvol = round(v_today / v_avg, 2) if v_avg > 0 else 1.0
    ma50 = round(float(close.tail(50).mean()), 2) if len(close) >= 20 else None
    ma200 = round(float(close.tail(200).mean()), 2) if len(close) >= 50 else None
    day_low = round(float(df["Low"].iloc[-1]), 2) if "Low" in df.columns else round(last, 2)
    day_high = round(float(df["High"].iloc[-1]), 2) if "High" in df.columns else round(last, 2)
    vs50 = round((last / ma50 - 1.0) * 100.0, 2) if ma50 and ma50 > 0 else None
    broke_50 = bool(ma50 and prev >= ma50 and last < ma50)
    return {
        "price": round(last, 2),
        "prev_close": round(prev, 2),
        "day_chg_pct": round(day_chg, 2),
        "volume": int(v_today),
        "avg_vol_20d": int(v_avg),
        "rvol": rvol,
        "ma50": ma50,
        "ma200": ma200,
        "vs_50dma_pct": vs50,
        "broke_50dma": broke_50,
        "day_low": day_low,
        "day_high": day_high,
        "bar_date": str(df.index[-1].date()),
    }


def _classify_scope(day_chg: float, sec_chg: float, nifty_chg: float) -> str:
    rel_sec = day_chg - sec_chg
    if abs(rel_sec) >= 3.0 or (abs(day_chg) >= 4.0 and abs(sec_chg) <= 1.5):
        return "Stock-Specific Shock"
    if abs(sec_chg - nifty_chg) >= 1.2:
        return "Sector-Wide Move"
    return "Broad Market Move"


def _log_shocks_to_memory(shocks: list[dict[str, Any]]) -> None:
    """Append newly discovered shocks to SQLite Shock Memory Ledger for Beast self-learning."""
    if not shocks:
        return
    ledger = get_portfolio_state(SHOCK_LEDGER_KEY)
    if not isinstance(ledger, list):
        ledger = []
    today = _today_ist()
    existing_keys = {(str(x.get("date")), str(x.get("symbol"))) for x in ledger}
    added = False
    for s in shocks:
        k = (today, s["symbol"])
        if k in existing_keys:
            continue
        ledger.append({
            "date": today,
            "symbol": s["symbol"],
            "price": s["price"],
            "day_chg_pct": s["day_chg_pct"],
            "rvol": s["rvol"],
            "scope": s["scope"],
            "category": s.get("category"),
            "veto_buy": bool(s.get("veto_buy")),
            "model_conflict": bool(s.get("model_conflict")),
            "ma50": s.get("ma50"),
            "headline_reason": s.get("headline_reason", "")[:220],
        })
        existing_keys.add(k)
        added = True
    if added:
        save_portfolio_state(SHOCK_LEDGER_KEY, ledger[-500:])


def _build_model_context_maps() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    holdings = get_portfolio_state("holdings") or []
    hold_map = {
        str(h.get("symbol", "")).upper(): h
        for h in holdings
        if isinstance(h, dict) and h.get("asset_type") == "Equity" and h.get("symbol")
    }
    comm = get_portfolio_state("committee_review_v1") or {}
    comm_map: dict[str, dict[str, Any]] = {}
    for bucket in ("holdings", "new_ideas"):
        for r in comm.get(bucket) or []:
            sym = str(r.get("symbol", "")).upper()
            if sym:
                comm_map[sym] = r
    omni = get_portfolio_state("omni_ml_latest_v1") or {}
    omni_map = {str(x.get("symbol", "")).upper(): x for x in (omni.get("items") or []) if x.get("symbol")}
    return hold_map, comm_map, omni_map


def scan_live_shocks(force_refresh: bool = False) -> dict[str, Any]:
    """Scan all portfolio holdings + top Committee Buy/Add More picks for live intraday shocks & model conflicts."""
    if not force_refresh:
        cached = get_portfolio_state(SHOCK_CACHE_KEY)
        if isinstance(cached, dict) and cached.get("updated_at"):
            try:
                ts = datetime.fromisoformat(str(cached["updated_at"]).replace("Z", "+00:00")).timestamp()
                if (time.time() - ts) < SHOCK_TTL_SEC:
                    return cached
            except Exception:
                pass

    t0 = time.time()
    meta_map = _company_meta_map()
    hold_map, comm_map, omni_map = _build_model_context_maps()
    buzz_cache = get_portfolio_state("market_buzz_v1")

    # Build target symbol universe: all equity holdings + all positive Committee recs
    target_syms: set[str] = set(hold_map.keys())
    for sym, r in comm_map.items():
        if r.get("verdict") in ("Approve Buy", "Add More", "Starter Position"):
            target_syms.add(sym)

    bench_tickers = sorted({b[0] for b in SECTOR_BENCHMARKS.values()} | {"^NSEI"})
    stock_tickers = sorted(f"{s}.NS" for s in target_syms if s)
    all_tickers = bench_tickers + stock_tickers

    raw = yf.download(
        tickers=all_tickers,
        period="3mo",
        interval="1d",
        group_by="ticker",
        auto_adjust=False,
        progress=False,
        threads=True,
    )

    # Sector & NIFTY benchmark live changes
    bench_chg: dict[str, float] = {}
    for bt in bench_tickers:
        m = _compute_metrics(_extract_ticker_df(raw, bt, single=len(all_tickers) == 1))
        if m:
            bench_chg[bt] = m["day_chg_pct"]
    nifty_chg = bench_chg.get("^NSEI", 0.0)

    candidates: list[dict[str, Any]] = []
    scanned = 0
    for sym in sorted(target_syms):
        df = _extract_ticker_df(raw, f"{sym}.NS", single=len(all_tickers) == 1)
        m = _compute_metrics(df)
        if not m:
            continue
        scanned += 1
        h = hold_map.get(sym)
        cr = comm_map.get(sym) or {}
        om = omni_map.get(sym) or {}
        fund = get_cached_fundamental(f"{sym}.NS") or {}

        name = (cr.get("name") or (meta_map.get(sym) or {}).get("name") or fund.get("company_name") or sym)
        sector = (cr.get("sector") or (meta_map.get(sym) or {}).get("sector") or fund.get("sector") or "")
        bt, bname = _resolve_sector_benchmark(sym, sector)
        sec_chg = bench_chg.get(bt, nifty_chg)
        rel_sec = round(m["day_chg_pct"] - sec_chg, 2)
        scope = _classify_scope(m["day_chg_pct"], sec_chg, nifty_chg)

        verdict = cr.get("verdict") or om.get("omni_verdict")
        composite = cr.get("composite")
        stop_loss = cr.get("stop_loss") or om.get("stop_loss")
        model_bullish = verdict in ("Approve Buy", "Add More", "Starter Position", "Strong Buy", "Accumulate")
        broke_stop = bool(stop_loss and m["price"] < float(stop_loss))

        model_conflict = bool(model_bullish and (m["day_chg_pct"] <= -2.5 or broke_stop))
        down_shock = bool(m["day_chg_pct"] <= -3.0 or (m["day_chg_pct"] <= -2.0 and m["rvol"] >= 2.0))
        up_shock = bool(m["day_chg_pct"] >= 4.0 or (m["day_chg_pct"] >= 2.5 and m["rvol"] >= 2.2))

        if not (model_conflict or down_shock or up_shock):
            continue

        # Compute live unrealized P&L if owned
        pnl_pct = None
        cur_val = None
        if h:
            avg_c = float(h.get("avg_cost") or 0)
            qty = float(h.get("qty") or 0)
            if avg_c > 0:
                pnl_pct = round((m["price"] / avg_c - 1.0) * 100.0, 2)
            if qty > 0:
                cur_val = round(m["price"] * qty, 0)

        priority = (
            abs(m["day_chg_pct"]) * 2.0
            + (12.0 if model_conflict else 0.0)
            + (5.0 if h else 0.0)
            + (4.0 if broke_stop else 0.0)
            + min(8.0, max(0.0, m["rvol"] - 1.0) * 2.0)
        )
        candidates.append({
            "symbol": sym,
            "name": name,
            "sector": sector,
            "owned": bool(h),
            "cur_val_inr": cur_val,
            "pnl_pct": pnl_pct,
            "price": m["price"],
            "prev_close": m["prev_close"],
            "day_chg_pct": m["day_chg_pct"],
            "rvol": m["rvol"],
            "ma50": m["ma50"],
            "ma200": m["ma200"],
            "vs_50dma_pct": m["vs_50dma_pct"],
            "broke_50dma": m["broke_50dma"],
            "day_low": m["day_low"],
            "day_high": m["day_high"],
            "bar_date": m["bar_date"],
            "sector_bench_name": bname,
            "sector_chg_pct": round(sec_chg, 2),
            "nifty_chg_pct": round(nifty_chg, 2),
            "rel_vs_sector_pct": rel_sec,
            "scope": scope,
            "direction": "down" if m["day_chg_pct"] < 0 else "up",
            "model_verdict": verdict,
            "model_composite": composite,
            "model_stop_loss": stop_loss,
            "broke_stop": broke_stop,
            "model_conflict": model_conflict,
            "_priority": priority,
        })

    candidates.sort(key=lambda x: -x["_priority"])
    top_shocks = candidates[:12]

    # Parallel live news pull + AI catalyst classification for top flagged shocks
    def _enrich(item: dict[str, Any], use_llm: bool) -> dict[str, Any]:
        hls = _fetch_stock_headlines(item["symbol"], item["name"], buzz_cache=buzz_cache)
        diag = _classify_shock(item, hls, use_llm=use_llm)
        out = {k: v for k, v in item.items() if not k.startswith("_")}
        out.update(diag)
        out["headlines"] = hls[:4]
        return out

    enriched: list[dict[str, Any]] = []
    if top_shocks:
        with ThreadPoolExecutor(max_workers=6) as pool:
            # Use LLM on top 8 highest-priority shocks for speed + cost discipline
            futs = {pool.submit(_enrich, item, idx < 8): idx for idx, item in enumerate(top_shocks)}
            by_idx: dict[int, dict[str, Any]] = {}
            for fut in as_completed(futs):
                idx = futs[fut]
                try:
                    by_idx[idx] = fut.result()
                except Exception as exc:
                    logger.warning("Shock enrich failed: %s", exc)
            enriched = [by_idx[i] for i in sorted(by_idx.keys())]

    _log_shocks_to_memory(enriched)

    down_list = [s for s in enriched if s["direction"] == "down"]
    up_list = [s for s in enriched if s["direction"] == "up"]
    veto_list = [s for s in enriched if s.get("veto_buy") and (s.get("model_conflict") or s.get("direction") == "down")]

    payload = {
        "updated_at": _now_utc(),
        "elapsed_seconds": round(time.time() - t0, 2),
        "session_date": _today_ist(),
        "nifty_chg_pct": round(nifty_chg, 2),
        "stocks_scanned": scanned,
        "flagged_count": len(enriched),
        "down_shock_count": len(down_list),
        "up_surge_count": len(up_list),
        "model_conflict_count": sum(1 for s in enriched if s.get("model_conflict")),
        "veto_count": len(veto_list),
        "veto_symbols": [s["symbol"] for s in veto_list],
        "shocks": enriched,
    }
    save_portfolio_state(SHOCK_CACHE_KEY, payload)
    return payload


def investigate_stock_shock(symbol: str) -> dict[str, Any]:
    """On-demand deep 'Why Is <SYMBOL> Moving Today?' investigator for ANY NSE stock."""
    sym = symbol.strip().upper().replace(".NS", "").replace(".BO", "")
    t0 = time.time()
    meta_map = _company_meta_map()
    hold_map, comm_map, omni_map = _build_model_context_maps()
    buzz_cache = get_portfolio_state("market_buzz_v1")

    h = hold_map.get(sym)
    cr = comm_map.get(sym) or {}
    om = omni_map.get(sym) or {}
    fund = get_cached_fundamental(f"{sym}.NS") or {}

    name = (cr.get("name") or (meta_map.get(sym) or {}).get("name") or fund.get("company_name") or sym)
    sector = (cr.get("sector") or (meta_map.get(sym) or {}).get("sector") or fund.get("sector") or "")
    bt, bname = _resolve_sector_benchmark(sym, sector)

    tickers = list(dict.fromkeys([f"{sym}.NS", bt, "^NSEI"]))
    raw = yf.download(tickers=tickers, period="3mo", interval="1d", group_by="ticker", auto_adjust=False, progress=False, threads=True)

    m = _compute_metrics(_extract_ticker_df(raw, f"{sym}.NS", single=len(tickers) == 1))
    if not m:
        return {"found": False, "symbol": sym, "error": f"Could not fetch live NSE market data for {sym}."}

    # Try to grab real company longName if we didn't have it in universe
    if name == sym:
        try:
            info_name = (yf.Ticker(f"{sym}.NS").info or {}).get("longName")
            if info_name:
                name = str(info_name)
        except Exception:
            pass

    nifty_m = _compute_metrics(_extract_ticker_df(raw, "^NSEI", single=len(tickers) == 1))
    sec_m = _compute_metrics(_extract_ticker_df(raw, bt, single=len(tickers) == 1))
    nifty_chg = nifty_m["day_chg_pct"] if nifty_m else 0.0
    sec_chg = sec_m["day_chg_pct"] if sec_m else nifty_chg
    rel_sec = round(m["day_chg_pct"] - sec_chg, 2)
    scope = _classify_scope(m["day_chg_pct"], sec_chg, nifty_chg)

    verdict = cr.get("verdict") or om.get("omni_verdict")
    stop_loss = cr.get("stop_loss") or om.get("stop_loss")
    model_bullish = verdict in ("Approve Buy", "Add More", "Starter Position", "Strong Buy", "Accumulate")
    broke_stop = bool(stop_loss and m["price"] < float(stop_loss))
    model_conflict = bool(model_bullish and (m["day_chg_pct"] <= -2.5 or broke_stop))

    pnl_pct = None
    cur_val = None
    if h:
        avg_c = float(h.get("avg_cost") or 0)
        qty = float(h.get("qty") or 0)
        if avg_c > 0:
            pnl_pct = round((m["price"] / avg_c - 1.0) * 100.0, 2)
        if qty > 0:
            cur_val = round(m["price"] * qty, 0)

    item = {
        "found": True,
        "symbol": sym,
        "name": name,
        "sector": sector,
        "owned": bool(h),
        "cur_val_inr": cur_val,
        "pnl_pct": pnl_pct,
        "price": m["price"],
        "prev_close": m["prev_close"],
        "day_chg_pct": m["day_chg_pct"],
        "rvol": m["rvol"],
        "ma50": m["ma50"],
        "ma200": m["ma200"],
        "vs_50dma_pct": m["vs_50dma_pct"],
        "broke_50dma": m["broke_50dma"],
        "day_low": m["day_low"],
        "day_high": m["day_high"],
        "bar_date": m["bar_date"],
        "sector_bench_name": bname,
        "sector_chg_pct": round(sec_chg, 2),
        "nifty_chg_pct": round(nifty_chg, 2),
        "rel_vs_sector_pct": rel_sec,
        "scope": scope,
        "direction": "down" if m["day_chg_pct"] < 0 else "up",
        "model_verdict": verdict,
        "model_composite": cr.get("composite"),
        "model_stop_loss": stop_loss,
        "broke_stop": broke_stop,
        "model_conflict": model_conflict,
    }

    hls = _fetch_stock_headlines(sym, name, buzz_cache=buzz_cache)
    diag = _classify_shock(item, hls, use_llm=True)
    item.update(diag)
    item["headlines"] = hls
    item["elapsed_seconds"] = round(time.time() - t0, 2)
    item["checked_at"] = _now_utc()
    return item


def get_active_shock_veto_map() -> dict[str, dict[str, Any]]:
    """Fast cached lookup (< 5ms) used by CIO Brain & Committee to attach live Shock Vetoes."""
    cached = get_portfolio_state(SHOCK_CACHE_KEY)
    if not isinstance(cached, dict) or cached.get("session_date") != _today_ist():
        return {}
    out: dict[str, dict[str, Any]] = {}
    for s in cached.get("shocks") or []:
        if s.get("veto_buy") or s.get("model_conflict") or (s.get("direction") == "down" and abs(float(s.get("day_chg_pct") or 0)) >= 3.0):
            out[str(s["symbol"]).upper()] = {
                "symbol": s["symbol"],
                "day_chg_pct": s["day_chg_pct"],
                "rvol": s["rvol"],
                "scope": s["scope"],
                "category": s.get("category"),
                "action_tag": s.get("action_tag"),
                "veto_buy": bool(s.get("veto_buy")),
                "headline_reason": s.get("headline_reason"),
                "playbook": s.get("playbook"),
            }
    return out
