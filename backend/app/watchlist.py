import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import yfinance as yf

from .cache import get_portfolio_state, save_portfolio_state
from .scanner import _extract_symbol_df
from .technical import _safe_float

logger = logging.getLogger(__name__)
STATE_KEY = "swing_watchlist_v1"


def _load_raw() -> list[dict[str, Any]]:
    items = get_portfolio_state(STATE_KEY)
    return items if isinstance(items, list) else []


def _save_raw(items: list[dict[str, Any]]) -> None:
    save_portfolio_state(STATE_KEY, items)


def _infer_list_name(item: dict[str, Any]) -> str:
    if item.get("list_name"):
        return str(item["list_name"])
    sym = str(item.get("symbol", "")).upper()
    if sym in {"ROLEXRINGS", "HAPPYFORGE", "AEROFLEX", "RACLGEAR", "HARSHA", "MTARTECH", "TDPOWERSYS"}:
        return "Precision Niche"
    if sym in {"TIPSMUSIC", "BLUEJET", "SJS", "GARFIBRES", "SENORES"}:
        return "Young Compounders"
    if item.get("status") == "active":
        return "Core Active"
    return "Breakout Radar"


def list_watchlist_live() -> dict[str, Any]:
    """Return all watchlist & active/closed swing trades enriched with live prices & trigger alerts."""
    items = _load_raw()
    if not items:
        return {
            "items": [],
            "stats": {
                "watching": 0,
                "active": 0,
                "closed": 0,
                "active_invested": 0.0,
                "active_pnl": 0.0,
                "closed_win_rate_pct": None,
                "closed_pnl": 0.0,
                "alerts_count": 0,
            },
        }

    # Batch fetch live 5d prices for non-closed symbols
    open_syms = sorted({re.sub(r"-(BE|BZ|SM|BL|IL)$", "", it["symbol"].upper()) for it in items if it.get("status") != "closed"})
    live_prices: dict[str, tuple[float, float]] = {}  # sym -> (price, chg_1d_pct)
    if open_syms:
        yf_syms = [f"{s}.NS" for s in open_syms]
        try:
            df = yf.download(
                tickers=yf_syms if len(yf_syms) > 1 else yf_syms[0],
                period="5d",
                group_by="ticker",
                auto_adjust=True,
                threads=True,
                progress=False,
            )
            for s, yfs in zip(open_syms, yf_syms):
                sub = _extract_symbol_df(df, yfs, single_ticker=(len(yf_syms) == 1))
                if sub is not None and len(sub) >= 1:
                    c = sub["Close"].dropna()
                    if len(c) >= 1:
                        p = _safe_float(c.iloc[-1])
                        prev = _safe_float(c.iloc[-2], p) if len(c) >= 2 else p
                        chg = _safe_float(((p - prev) / prev) * 100.0) if prev > 0 else 0.0
                        live_prices[s] = (p, chg)
        except Exception as exc:
            logger.debug("Watchlist live price batch error: %s", exc)

    enriched: list[dict[str, Any]] = []
    alerts_count = 0
    active_invested = 0.0
    active_pnl = 0.0
    closed_rets: list[float] = []
    closed_pnl = 0.0

    for it in items:
        sym = re.sub(r"-(BE|BZ|SM|BL|IL)$", "", it["symbol"].upper())
        entry = float(it.get("entry_price") or 0)
        target = float(it.get("target_price") or 0)
        stop = float(it.get("stop_loss") or 0)
        qty = float(it.get("qty") or 0)
        status = it.get("status", "watching")

        live_p, chg_1d = live_prices.get(sym, (float(it.get("last_price") or entry), 0.0))
        if status == "closed" and it.get("exit_price"):
            live_p = float(it["exit_price"])

        # Alert detection & progress calculation
        alert = None
        if status == "active" and live_p > 0:
            if target > 0 and live_p >= target:
                alert = "TARGET HIT"
                alerts_count += 1
            elif stop > 0 and live_p <= stop:
                alert = "STOP BREACHED"
                alerts_count += 1
        elif status == "watching" and live_p > 0 and entry > 0:
            dist = abs((live_p - entry) / entry) * 100.0
            if dist <= 1.2:
                alert = "IN ENTRY ZONE"
                alerts_count += 1
            elif live_p >= target > 0:
                alert = "PAST TARGET"

        pnl = 0.0
        pnl_pct = 0.0
        if entry > 0 and live_p > 0:
            pnl_pct = round(((live_p - entry) / entry) * 100.0, 2)
            pnl = round((live_p - entry) * qty, 2)

        progress_pct = 50.0
        if target > stop and live_p > 0:
            progress_pct = round(max(0.0, min(100.0, ((live_p - stop) / (target - stop)) * 100.0)), 1)

        if status == "active":
            active_invested += entry * qty
            active_pnl += pnl
        elif status == "closed":
            closed_rets.append(pnl_pct)
            closed_pnl += pnl

        enriched.append(
            {
                **it,
                "list_name": _infer_list_name(it),
                "live_price": live_p,
                "change_1d_pct": chg_1d,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "progress_pct": progress_pct,
                "alert": alert,
                "target_pct": round(((target - entry) / entry) * 100.0, 1) if entry > 0 else 0.0,
                "stop_pct": round(((entry - stop) / entry) * 100.0, 1) if entry > 0 else 0.0,
            }
        )

    # Sort: Active alerts first, then Active, then Watching, then Closed
    rank_map = {"active": 1, "watching": 2, "closed": 3}
    enriched.sort(key=lambda x: (0 if x.get("alert") else 1, rank_map.get(x["status"], 9), x.get("created_at", "")))

    win_rate = (
        round((sum(1 for r in closed_rets if r > 0) / len(closed_rets)) * 100.0, 1)
        if closed_rets
        else None
    )

    return {
        "items": enriched,
        "stats": {
            "watching": sum(1 for x in enriched if x["status"] == "watching"),
            "active": sum(1 for x in enriched if x["status"] == "active"),
            "closed": sum(1 for x in enriched if x["status"] == "closed"),
            "active_invested": round(active_invested, 2),
            "active_pnl": round(active_pnl, 2),
            "closed_win_rate_pct": win_rate,
            "closed_pnl": round(closed_pnl, 2),
            "alerts_count": alerts_count,
        },
    }


def add_watchlist_item(
    symbol: str,
    entry_price: float,
    target_price: float,
    stop_loss: float,
    qty: int = 10,
    status: str = "watching",
    setup_type: str = "",
    notes: str = "",
    list_name: str = "",
) -> dict[str, Any]:
    items = _load_raw()
    clean_sym = symbol.strip().upper()
    resolved_list = list_name.strip() or _infer_list_name({"symbol": clean_sym, "status": status})
    # Update existing open item for same symbol if already watching/active
    for it in items:
        if it["symbol"].upper() == clean_sym and it.get("status") != "closed":
            it.update(
                {
                    "entry_price": round(entry_price, 2),
                    "target_price": round(target_price, 2),
                    "stop_loss": round(stop_loss, 2),
                    "qty": int(qty),
                    "status": status,
                    "setup_type": setup_type or it.get("setup_type", ""),
                    "notes": notes if notes != "" else it.get("notes", ""),
                    "list_name": resolved_list,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
            )
            _save_raw(items)
            return it

    new_item = {
        "id": f"wl-{str(uuid.uuid4())[:8]}",
        "symbol": clean_sym,
        "entry_price": round(entry_price, 2),
        "target_price": round(target_price, 2),
        "stop_loss": round(stop_loss, 2),
        "qty": int(qty),
        "status": status if status in ("watching", "active", "closed") else "watching",
        "setup_type": setup_type,
        "notes": notes,
        "list_name": resolved_list,
        "exit_price": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    items.append(new_item)
    _save_raw(items)
    return new_item


def update_watchlist_item(
    item_id: str,
    status: Optional[str] = None,
    entry_price: Optional[float] = None,
    target_price: Optional[float] = None,
    stop_loss: Optional[float] = None,
    qty: Optional[int] = None,
    exit_price: Optional[float] = None,
    notes: Optional[str] = None,
    list_name: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    items = _load_raw()
    for it in items:
        if it["id"] == item_id:
            if status in ("watching", "active", "closed"):
                it["status"] = status
            if entry_price is not None:
                it["entry_price"] = round(entry_price, 2)
            if target_price is not None:
                it["target_price"] = round(target_price, 2)
            if stop_loss is not None:
                it["stop_loss"] = round(stop_loss, 2)
            if qty is not None:
                it["qty"] = int(qty)
            if exit_price is not None:
                it["exit_price"] = round(exit_price, 2)
            if notes is not None:
                it["notes"] = notes
            if list_name is not None and list_name.strip():
                it["list_name"] = list_name.strip()
            it["updated_at"] = datetime.now(timezone.utc).isoformat()
            _save_raw(items)
            return it
    return None


def delete_watchlist_item(item_id: str) -> bool:
    items = _load_raw()
    new_items = [it for it in items if it["id"] != item_id]
    if len(new_items) == len(items):
        return False
    _save_raw(new_items)
    return True
