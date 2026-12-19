"""Shared model universe for every Artha engine: NIFTY 500 (Large + Mid + Small caps) + holdings + niche radar.

Cap buckets (official NSE index membership):
  Large  = NIFTY 100
  Mid    = NIFTY Midcap 150
  Small  = NIFTY Smallcap 250
  Micro  = anything else (holdings / niche radar outside NIFTY 500)

Liquidity & costs:
  * Every engine still SCORES every stock.
  * A stock only gets Buy signals / paper trades if its median 20-day traded value is >= LIQ_FLOOR_CR (Rs 10 Cr).
  * Round-trip trading cost rises with smaller caps (impact + wider spreads).
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Optional

from .cache import get_portfolio_state, save_portfolio_state
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

LIQ_FLOOR_CR = 10.0
LIQUIDITY_KEY = "liquidity_turnover_v1"
COST_ROUND_TRIP: dict[str, float] = {"Large": 0.0025, "Mid": 0.0030, "Small": 0.0040, "Micro": 0.0050}
BUCKET_ORDER = ["Large", "Mid", "Small", "Micro"]

_mem: dict[str, Any] = {}
_lock = threading.Lock()
_TTL = 3600.0


def get_cap_bucket_map() -> dict[str, str]:
    with _lock:
        if _mem.get("buckets") and time.time() - _mem.get("buckets_ts", 0) < _TTL:
            return _mem["buckets"]
    out: dict[str, str] = {}
    try:
        for s in get_universe_stocks("niftysmallcap250"):
            out[s["symbol"].upper()] = "Small"
    except Exception as exc:
        logger.warning("Smallcap 250 list unavailable: %s", exc)
    try:
        for s in get_universe_stocks("niftymidcap150"):
            out[s["symbol"].upper()] = "Mid"
    except Exception as exc:
        logger.warning("Midcap 150 list unavailable: %s", exc)
    for s in get_universe_stocks("nifty100"):
        out[s["symbol"].upper()] = "Large"
    # NIFTY 500 names not matched above (list drift): infer from tier tag
    for s in get_universe_stocks("nifty500"):
        sym = s["symbol"].upper()
        if sym not in out:
            tier = s.get("index_tier") or ""
            out[sym] = "Large" if tier in ("NIFTY 50", "NIFTY 100") else ("Mid" if tier == "NIFTY 200" else "Small")
    with _lock:
        _mem["buckets"] = out
        _mem["buckets_ts"] = time.time()
    return out


def cap_bucket(symbol: str) -> str:
    return get_cap_bucket_map().get(str(symbol).upper(), "Micro")


def cost_round_trip(symbol: str) -> float:
    return COST_ROUND_TRIP.get(cap_bucket(symbol), COST_ROUND_TRIP["Micro"])


def cost_per_side(symbol: str) -> float:
    return cost_round_trip(symbol) / 2.0


def get_model_universe(include_holdings: bool = True, include_niche: bool = True) -> dict[str, dict[str, Any]]:
    """symbol -> {symbol, name, sector, tier, cap_bucket, owned} for NIFTY 500 + holdings + Young Niche radar."""
    buckets = get_cap_bucket_map()
    meta: dict[str, dict[str, Any]] = {}
    for s in get_universe_stocks("nifty500"):
        sym = s["symbol"].upper()
        meta[sym] = {
            "symbol": sym,
            "name": s.get("name") or s.get("company_name") or sym,
            "sector": s.get("industry") or "NSE",
            "tier": s.get("index_tier") or "NIFTY 500",
            "cap_bucket": buckets.get(sym, "Small"),
            "owned": False,
        }
    if include_niche:
        try:
            from .dark_horses import YOUNG_NICHE_RADAR

            for yr in YOUNG_NICHE_RADAR:
                sym = yr["symbol"].upper()
                meta.setdefault(sym, {
                    "symbol": sym, "name": yr.get("name") or sym, "sector": yr.get("sector") or "Niche",
                    "tier": "Young Niche", "cap_bucket": buckets.get(sym, "Micro"), "owned": False,
                })
        except Exception:
            pass
    if include_holdings:
        for h in get_portfolio_state("holdings") or []:
            if not (isinstance(h, dict) and h.get("asset_type") == "Equity" and h.get("symbol")):
                continue
            sym = str(h["symbol"]).upper()
            if sym in meta:
                meta[sym]["owned"] = True
            else:
                meta[sym] = {
                    "symbol": sym, "name": h.get("instrument") or sym, "sector": h.get("sector") or "Portfolio",
                    "tier": "Portfolio", "cap_bucket": buckets.get(sym, "Micro"), "owned": True,
                }
    return meta


# ---------------------------------------------------------------------------
# Liquidity (median 20-day traded value, Rs Cr) — written by engines that download OHLCV
# ---------------------------------------------------------------------------

def turnover_cr_from_df(df: Any) -> Optional[float]:
    try:
        tail = df.tail(20)
        val = (tail["Close"].astype(float) * tail["Volume"].astype(float)).median()
        val = float(val) / 1e7
        return round(val, 2) if val == val and val > 0 else None
    except Exception:
        return None


def update_liquidity(turnover_cr: dict[str, Optional[float]]) -> None:
    clean = {str(k).upper(): float(v) for k, v in turnover_cr.items() if v is not None and v > 0}
    if not clean:
        return
    with _lock:
        cur = get_portfolio_state(LIQUIDITY_KEY)
        cur = dict(cur) if isinstance(cur, dict) else {}
        now = time.time()
        for sym, v in clean.items():
            cur[sym] = {"cr": round(v, 2), "ts": now}
        save_portfolio_state(LIQUIDITY_KEY, cur)
        _mem["liq"] = cur
        _mem["liq_ts"] = now


def get_liquidity_map() -> dict[str, float]:
    with _lock:
        if _mem.get("liq") is not None and time.time() - _mem.get("liq_ts", 0) < 300:
            src = _mem["liq"]
        else:
            src = get_portfolio_state(LIQUIDITY_KEY) or {}
            _mem["liq"] = src
            _mem["liq_ts"] = time.time()
    return {k: float(v.get("cr") or 0.0) for k, v in src.items() if isinstance(v, dict)}


def liquidity_check(symbol: str) -> tuple[bool, Optional[float]]:
    """(tradeable, median turnover Rs Cr). Unknown liquidity: Large caps pass, everything else fails safe."""
    sym = str(symbol).upper()
    cr = get_liquidity_map().get(sym)
    if cr is None:
        return (cap_bucket(sym) == "Large", None)
    return (cr >= LIQ_FLOOR_CR, cr)
