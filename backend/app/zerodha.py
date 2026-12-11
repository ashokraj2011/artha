"""Official Zerodha Kite Connect (Personal Free Tier) Live Portfolio & Cash Sync.

Uses the official `kiteconnect` Python SDK (OAuth request_token -> daily access_token).
Credentials and daily access tokens are stored strictly in local git-ignored SQLite
(`backend/data/cache.db`) and are never returned in plaintext by status APIs.

Works with Zerodha's FREE Kite Connect Personal plan (₹0/month):
  - kite.holdings()     -> Demat Equities & ETFs (including T+1 unsettled quantity)
  - kite.positions()    -> Same-day T0 CNC buys not yet settled into holdings
  - kite.mf_holdings()  -> Coin Mutual Fund holdings
  - kite.margins()      -> Exact live deployable Equity cash balance (₹)
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

from kiteconnect import KiteConnect

from .cache import get_portfolio_state, save_portfolio_state
from .portfolio import classify_asset_type, normalize_nse_symbol

logger = logging.getLogger(__name__)

ZERODHA_STATE_KEY = "zerodha_kite_config_v1"
DEFAULT_REDIRECT_URL = "http://127.0.0.1:8000/api/zerodha/callback"
FRONTEND_APP_URL = "http://127.0.0.1:5174/"


def _load_cfg() -> dict[str, Any]:
    saved = get_portfolio_state(ZERODHA_STATE_KEY)
    cfg = dict(saved) if isinstance(saved, dict) else {}
    # Optional env var override if user prefers .env
    if not cfg.get("api_key") and os.environ.get("KITE_API_KEY"):
        cfg["api_key"] = os.environ["KITE_API_KEY"].strip()
    if not cfg.get("api_secret") and os.environ.get("KITE_API_SECRET"):
        cfg["api_secret"] = os.environ["KITE_API_SECRET"].strip()
    if not cfg.get("redirect_url"):
        cfg["redirect_url"] = DEFAULT_REDIRECT_URL
    return cfg


def _save_cfg(cfg: dict[str, Any]) -> None:
    save_portfolio_state(ZERODHA_STATE_KEY, cfg)


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 6:
        return "*" * len(key)
    return f"{key[:4]}••••{key[-3:]}"


def get_zerodha_status() -> dict[str, Any]:
    """Return safe connection status (never exposes api_secret or access_token)."""
    cfg = _load_cfg()
    api_key = str(cfg.get("api_key") or "").strip()
    api_secret = str(cfg.get("api_secret") or "").strip()
    access_token = str(cfg.get("access_token") or "").strip()
    configured = bool(api_key and api_secret)

    login_url: Optional[str] = None
    if configured:
        try:
            kite = KiteConnect(api_key=api_key)
            login_url = kite.login_url()
        except Exception:
            login_url = f"https://kite.zerodha.com/connect/login?v=3&api_key={api_key}"

    # Verify whether today's access_token is still active (Kite expires tokens at 6:00 AM IST)
    connected = False
    session_note = ""
    if configured and access_token:
        token_date = cfg.get("token_date")
        today_str = datetime.now().strftime("%Y-%m-%d")
        if token_date == today_str:
            connected = True
        else:
            session_note = "Previous session expired (Zerodha resets tokens daily at 6:00 AM IST). Click Login to reconnect."

    return {
        "configured": configured,
        "connected": connected,
        "has_api_secret": bool(api_secret),
        "api_key_preview": _mask_key(api_key),
        "redirect_url": cfg.get("redirect_url") or DEFAULT_REDIRECT_URL,
        "login_url": login_url,
        "user_name": cfg.get("user_name"),
        "user_id": cfg.get("user_id"),
        "available_cash_rs": cfg.get("available_cash_rs"),
        "last_sync_at": cfg.get("last_sync_at"),
        "last_sync_summary": cfg.get("last_sync_summary"),
        "session_note": session_note or None,
    }


def save_zerodha_config(api_key: str, api_secret: str, redirect_url: Optional[str] = None) -> dict[str, Any]:
    """Store Zerodha Kite Connect API key & secret locally in SQLite."""
    clean_key = api_key.strip()
    clean_secret = api_secret.strip()
    if len(clean_key) < 6 or len(clean_secret) < 8:
        raise ValueError("Please provide a valid Zerodha Kite API Key and API Secret.")

    cfg = _load_cfg()
    cfg["api_key"] = clean_key
    cfg["api_secret"] = clean_secret
    cfg["redirect_url"] = (redirect_url or DEFAULT_REDIRECT_URL).strip()
    # Clear any stale session token when credentials change
    cfg.pop("access_token", None)
    cfg.pop("token_date", None)
    _save_cfg(cfg)
    return get_zerodha_status()


def disconnect_zerodha(clear_credentials: bool = False) -> dict[str, Any]:
    """Clear active Zerodha OAuth session (and optionally saved API key/secret)."""
    cfg = _load_cfg()
    cfg.pop("access_token", None)
    cfg.pop("token_date", None)
    if clear_credentials:
        cfg.pop("api_key", None)
        cfg.pop("api_secret", None)
        cfg.pop("user_name", None)
        cfg.pop("user_id", None)
    _save_cfg(cfg)
    return get_zerodha_status()


def handle_zerodha_callback(request_token: str) -> dict[str, Any]:
    """Exchange OAuth request_token for today's access_token and immediately sync live holdings."""
    cfg = _load_cfg()
    api_key = str(cfg.get("api_key") or "").strip()
    api_secret = str(cfg.get("api_secret") or "").strip()
    if not api_key or not api_secret:
        raise ValueError("Zerodha API Key and Secret are not configured yet.")

    kite = KiteConnect(api_key=api_key)
    session = kite.generate_session(request_token.strip(), api_secret=api_secret)
    access_token = session.get("access_token")
    if not access_token:
        raise ValueError("Zerodha did not return an access_token.")

    cfg["access_token"] = access_token
    cfg["token_date"] = datetime.now().strftime("%Y-%m-%d")
    cfg["user_name"] = session.get("user_name") or session.get("user_shortname")
    cfg["user_id"] = session.get("user_id")
    _save_cfg(cfg)

    sync_res = sync_zerodha_holdings()
    return {
        "connected": True,
        "user_name": cfg.get("user_name"),
        "user_id": cfg.get("user_id"),
        "sync": sync_res,
    }


def sync_zerodha_holdings() -> dict[str, Any]:
    """Pull live Equities, ETFs, T+1/T0 CNC Positions, Coin MFs & Available Cash from Zerodha Kite."""
    cfg = _load_cfg()
    api_key = str(cfg.get("api_key") or "").strip()
    access_token = str(cfg.get("access_token") or "").strip()
    if not api_key or not access_token:
        raise ValueError("Not logged in to Zerodha Kite today. Click 'Login with Zerodha Kite' first.")

    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)

    # 1. Fetch Demat Equity & ETF Holdings (including T+1 unsettled quantity)
    try:
        raw_holdings = kite.holdings() or []
    except Exception as exc:
        msg = str(exc)
        if "TokenException" in type(exc).__name__ or "token" in msg.lower() or "session" in msg.lower():
            cfg.pop("access_token", None)
            cfg.pop("token_date", None)
            _save_cfg(cfg)
            raise ValueError("Zerodha session expired. Please click 'Login with Zerodha Kite' again.")
        raise

    # 2. Fetch Today's CNC Positions (captures T0 same-day buys not yet in demat holdings)
    try:
        positions_net = (kite.positions() or {}).get("net") or []
    except Exception as exc:
        logger.warning("Could not fetch Kite positions: %s", exc)
        positions_net = []

    # 3. Fetch Coin Mutual Funds
    try:
        raw_mfs = kite.mf_holdings() or []
    except Exception as exc:
        logger.warning("Could not fetch Kite MF holdings: %s", exc)
        raw_mfs = []

    # 4. Fetch Live Equity Available Cash Balance
    available_cash_rs: Optional[float] = None
    try:
        margins = kite.margins("equity") or {}
        avail = margins.get("available") or {}
        # `live_balance` is Kite's exact available cash (excluding collateral if cash-only; fallback to net)
        if avail.get("live_balance") is not None:
            available_cash_rs = round(float(avail["live_balance"]), 2)
        elif margins.get("net") is not None:
            available_cash_rs = round(float(margins["net"]), 2)
    except Exception as exc:
        logger.warning("Could not fetch Kite margins: %s", exc)

    # Build normalized Artha holdings list
    by_sym: dict[str, dict[str, Any]] = {}
    eq_cnt = 0
    etf_cnt = 0
    mf_cnt = 0

    for row in raw_holdings:
        tsym = str(row.get("tradingsymbol") or "").strip()
        if not tsym:
            continue
        # Combine settled + T+1 unsettled + collateral/authorised shares
        qty = float(row.get("quantity") or 0) + float(row.get("t1_quantity") or 0) + float(row.get("collateral_quantity") or 0)
        if qty <= 0:
            continue
        avg_cost = float(row.get("average_price") or 0.0)
        ltp = float(row.get("last_price") or row.get("close_price") or avg_cost)
        invested = round(qty * avg_cost, 2)
        cur_val = round(qty * ltp, 2)
        pnl = round(cur_val - invested, 2)
        net_chg = round(((cur_val - invested) / invested) * 100.0, 2) if invested > 0 else 0.0
        day_chg = round(float(row.get("day_change_percentage") or 0.0), 2)

        asset_type = classify_asset_type(tsym)
        yf_clean = normalize_nse_symbol(tsym) if asset_type != "Mutual Fund" else ""
        norm_sym = yf_clean or tsym

        item = {
            "instrument": tsym,
            "symbol": norm_sym,
            "yf_symbol": f"{yf_clean}.NS" if yf_clean else None,
            "asset_type": asset_type,
            "qty": round(qty, 2),
            "avg_cost": round(avg_cost, 2),
            "ltp": round(ltp, 2),
            "invested": invested,
            "cur_val": cur_val,
            "pnl": pnl,
            "net_chg_pct": net_chg,
            "day_chg_pct": day_chg,
        }
        by_sym[norm_sym.upper()] = item

    # Merge any T0 same-day CNC buy positions not yet reflected in holdings
    for pos in positions_net:
        if str(pos.get("product") or "").upper() != "CNC":
            continue
        qty_p = float(pos.get("quantity") or 0)
        if qty_p <= 0:
            continue
        tsym = str(pos.get("tradingsymbol") or "").strip()
        if not tsym:
            continue
        asset_type = classify_asset_type(tsym)
        yf_clean = normalize_nse_symbol(tsym)
        norm_sym = yf_clean or tsym
        key = norm_sym.upper()
        avg_p = float(pos.get("average_price") or pos.get("buy_price") or 0.0)
        ltp_p = float(pos.get("last_price") or avg_p)

        if key in by_sym:
            # Add T0 newly bought shares to existing demat holding
            ex = by_sym[key]
            tot_qty = ex["qty"] + qty_p
            tot_inv = round(ex["invested"] + (qty_p * avg_p), 2)
            tot_val = round(tot_qty * ltp_p, 2)
            ex["qty"] = round(tot_qty, 2)
            ex["avg_cost"] = round(tot_inv / max(tot_qty, 1e-6), 2)
            ex["ltp"] = round(ltp_p, 2)
            ex["invested"] = tot_inv
            ex["cur_val"] = tot_val
            ex["pnl"] = round(tot_val - tot_inv, 2)
            ex["net_chg_pct"] = round(((tot_val - tot_inv) / tot_inv) * 100.0, 2) if tot_inv > 0 else 0.0
        else:
            inv = round(qty_p * avg_p, 2)
            val = round(qty_p * ltp_p, 2)
            by_sym[key] = {
                "instrument": tsym,
                "symbol": norm_sym,
                "yf_symbol": f"{yf_clean}.NS" if yf_clean else None,
                "asset_type": asset_type,
                "qty": round(qty_p, 2),
                "avg_cost": round(avg_p, 2),
                "ltp": round(ltp_p, 2),
                "invested": inv,
                "cur_val": val,
                "pnl": round(val - inv, 2),
                "net_chg_pct": round(((val - inv) / inv) * 100.0, 2) if inv > 0 else 0.0,
                "day_chg_pct": 0.0,
            }

    final_holdings: list[dict[str, Any]] = []
    for item in by_sym.values():
        if item["asset_type"] == "ETF":
            etf_cnt += 1
        else:
            eq_cnt += 1
        final_holdings.append(item)

    # Add Coin Mutual Fund Holdings
    for mf in raw_mfs:
        fund_name = str(mf.get("fund") or mf.get("tradingsymbol") or "").strip()
        units = float(mf.get("quantity") or 0)
        if not fund_name or units <= 0:
            continue
        avg_nav = float(mf.get("average_price") or 0.0)
        last_nav = float(mf.get("last_price") or avg_nav)
        inv = round(units * avg_nav, 2)
        val = round(units * last_nav, 2)
        pnl = round(val - inv, 2)
        net_chg = round(((val - inv) / inv) * 100.0, 2) if inv > 0 else 0.0
        mf_cnt += 1
        final_holdings.append(
            {
                "instrument": fund_name,
                "symbol": fund_name,
                "yf_symbol": None,
                "asset_type": "Mutual Fund",
                "qty": round(units, 4),
                "avg_cost": round(avg_nav, 4),
                "ltp": round(last_nav, 4),
                "invested": inv,
                "cur_val": val,
                "pnl": pnl,
                "net_chg_pct": net_chg,
                "day_chg_pct": 0.0,
            }
        )

    if not final_holdings:
        raise ValueError("Zerodha returned 0 holdings across equities, positions, and mutual funds.")

    # Diff against previous holdings
    prev_holdings = get_portfolio_state("holdings") or []
    prev_syms = {str(h.get("symbol", "")).upper() for h in prev_holdings}
    new_syms = {str(h.get("symbol", "")).upper() for h in final_holdings}
    added = sorted(new_syms - prev_syms)
    removed = sorted(prev_syms - new_syms)

    # Save live synced holdings & invalidate stale derived caches
    save_portfolio_state("holdings", final_holdings)
    for stale_key in (
        "latest_analysis",
        "portfolio_sell_plan_v1",
        "portfolio_cfa_risk_v1",
        "portfolio_quant_lab_v1",
        "omni_ml_latest_v1",
    ):
        save_portfolio_state(stale_key, None)

    total_inv = round(sum(x["invested"] for x in final_holdings), 2)
    total_val = round(sum(x["cur_val"] for x in final_holdings), 2)
    sync_summary = {
        "total_holdings": len(final_holdings),
        "equities": eq_cnt,
        "etfs": etf_cnt,
        "mutual_funds": mf_cnt,
        "total_invested_rs": total_inv,
        "total_current_rs": total_val,
        "available_cash_rs": available_cash_rs,
        "added_symbols": added[:20],
        "removed_symbols": removed[:20],
        "synced_at": datetime.now(timezone.utc).isoformat(),
    }

    cfg["available_cash_rs"] = available_cash_rs
    cfg["last_sync_at"] = sync_summary["synced_at"]
    cfg["last_sync_summary"] = sync_summary
    _save_cfg(cfg)

    return sync_summary
