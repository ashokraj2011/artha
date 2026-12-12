"""Goal Tracker — honest weekly goals for the whole portfolio.

Measures:
  * Daily mark-to-market P&L on what you hold:  sum(qty x (close_t - close_{t-1})) for equities & ETFs;
    mutual funds are estimated with index proxies (NIFTY 50 / Midcap / silver / gold / Hang Seng).
    Cash flows and buy/sell timing don't distort it, because it only measures price moves on holdings.
  * Weekly P&L split into Market (portfolio beta x NIFTY 50 move x value) and Your Edge (the rest).
  * 13-week rolling average vs the target implied by your annual goal.
  * Six weekly habits — auto-checked where Artha can see the data, manual ticks otherwise.
  * Guardrails: max weekly loss, drawdown from peak, per-trade risk and total open swing risk.

History: on first run the last ~13 weeks are back-filled using CURRENT holdings (flagged as
estimates). From then on, each daily cycle appends new sessions using the holdings of that day.
"""

from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd

from .cache import get_portfolio_state, save_portfolio_state
from .model_feedback import fetch_daily_bars

logger = logging.getLogger(__name__)

STATE_KEY = "goal_tracker_v1"
BACKFILL_SESSIONS = 70

DEFAULT_SETTINGS: dict[str, Any] = {
    "annual_target_pct": 20.0,
    "stretch_target_pct": 25.0,
    "max_weekly_loss_rs": 600000.0,
    "max_drawdown_pct": 8.0,
    "max_risk_per_trade_rs": 45000.0,
    "max_total_swing_risk_rs": 200000.0,
    "target_stock_count": 50,
    "consolidate_per_week": 2,
}

HABITS: list[dict[str, str]] = [
    {"id": "stops", "title": "Stop-loss on every new position", "how": "auto"},
    {"id": "risk", "title": "Risk ≤ limit per trade and in total", "how": "auto"},
    {"id": "signals", "title": "Only Committee / proven-bot buys", "how": "auto"},
    {"id": "consolidate", "title": "Cut stocks toward the target count", "how": "auto"},
    {"id": "alerts", "title": "Critical alerts acted on within a day", "how": "manual"},
    {"id": "review", "title": "30-minute Saturday review done", "how": "manual"},
]


def _week_key(d: date) -> str:
    return (d - timedelta(days=d.weekday())).isoformat()


def _mf_proxy(name: str) -> list[tuple[str, float]]:
    n = name.lower()
    if "silver" in n and "gold" in n:
        return [("GOLDBEES.NS", 0.5), ("SILVERBEES.NS", 0.5)]
    if "silver" in n:
        return [("SILVERBEES.NS", 1.0)]
    if "gold" in n:
        return [("GOLDBEES.NS", 1.0)]
    if "midcap" in n:
        return [("^NSMIDCP", 1.0)]
    if "china" in n:
        return [("^HSI", 1.0)]
    if "multi asset" in n:
        return [("^NSEI", 0.55), ("GOLDBEES.NS", 0.25)]
    return [("^NSEI", 1.0)]


def _new_state() -> dict[str, Any]:
    return {
        "settings": dict(DEFAULT_SETTINGS),
        "anchor_date": None,
        "daily": [],
        "week_snapshots": {},
        "manual_checks": {},
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def _load() -> dict[str, Any]:
    st = get_portfolio_state(STATE_KEY)
    if not isinstance(st, dict) or "daily" not in st:
        st = _new_state()
    st.setdefault("settings", dict(DEFAULT_SETTINGS))
    for k, v in DEFAULT_SETTINGS.items():
        st["settings"].setdefault(k, v)
    st.setdefault("week_snapshots", {})
    st.setdefault("manual_checks", {})
    return st


def _holdings() -> tuple[list[dict[str, Any]], float]:
    from .portfolio import get_portfolio_snapshot

    items = (get_portfolio_snapshot().get("job") or {}).get("items") or []
    rows = []
    total = 0.0
    for x in items:
        val = float(x.get("cur_val") or 0)
        if val <= 0:
            continue
        total += val
        if x.get("asset_type") in ("Equity", "ETF"):
            rows.append({"kind": "stock", "symbol": x["symbol"], "qty": float(x.get("qty") or 0), "value": val, "asset": x.get("asset_type")})
        else:
            rows.append({"kind": "mf", "symbol": x["instrument"], "value": val, "proxy": _mf_proxy(x["instrument"])})
    return rows, total


def _compute_daily_pnl(holdings: list[dict[str, Any]], since: Optional[str]) -> list[dict[str, Any]]:
    """Daily MTM P&L for sessions after `since` (or the last BACKFILL_SESSIONS if None)."""
    stock_syms = [h["symbol"] for h in holdings if h["kind"] == "stock"]
    proxy_ticks = sorted({p for h in holdings if h["kind"] == "mf" for p, _ in h["proxy"]} | {"^NSEI"})
    period = "6mo"
    bars = fetch_daily_bars(stock_syms, period=period)
    pbars = fetch_daily_bars(proxy_ticks, period=period, raw=True)

    nifty = pbars.get("^NSEI")
    if nifty is None:
        return []
    # Session calendar = days where at least 80% of held stocks printed a bar (Yahoo .NS can lag)
    counts: dict[pd.Timestamp, int] = {}
    for s in stock_syms:
        df = bars.get(s)
        if df is None:
            continue
        for ix in df.index:
            counts[ix] = counts.get(ix, 0) + 1
    need = max(1, int(0.8 * len([s for s in stock_syms if s in bars])))
    cal = sorted(ix for ix, c in counts.items() if c >= need)
    if len(cal) < 2:
        return []

    closes = pd.DataFrame({s: bars[s]["Close"] for s in stock_syms if s in bars}).reindex(cal).ffill()
    proxy_closes = pd.DataFrame({t: pbars[t]["Close"] for t in pbars}).reindex(pd.DatetimeIndex(cal).union(pbars["^NSEI"].index)).ffill().reindex(cal)

    qty = {h["symbol"]: h["qty"] for h in holdings if h["kind"] == "stock"}
    mfs = [h for h in holdings if h["kind"] == "mf"]
    mf_val_now = sum(h["value"] for h in mfs)

    out: list[dict[str, Any]] = []
    start_idx = 1
    if since is None:
        start_idx = max(1, len(cal) - BACKFILL_SESSIONS)
    for i in range(start_idx, len(cal)):
        d = cal[i]
        if since is not None and str(d.date()) <= since:
            continue
        prev = closes.iloc[i - 1]
        cur = closes.iloc[i]
        stock_pnl = 0.0
        stock_val = 0.0
        for s, q in qty.items():
            if s not in closes.columns:
                continue
            c0, c1 = prev.get(s), cur.get(s)
            if pd.notna(c0) and pd.notna(c1):
                stock_pnl += q * (float(c1) - float(c0))
                stock_val += q * float(c1)
        mf_pnl = 0.0
        for h in mfs:
            r = 0.0
            for t, w in h["proxy"]:
                if t in proxy_closes.columns:
                    a, b = proxy_closes[t].iloc[i - 1], proxy_closes[t].iloc[i]
                    if pd.notna(a) and pd.notna(b) and a > 0:
                        r += w * (float(b) / float(a) - 1.0)
            mf_pnl += h["value"] * r
        n0 = proxy_closes["^NSEI"].iloc[i - 1]
        n1 = proxy_closes["^NSEI"].iloc[i]
        nifty_ret = float(n1 / n0 - 1.0) if pd.notna(n0) and pd.notna(n1) and n0 > 0 else 0.0
        out.append({
            "date": str(d.date()),
            "pnl": round(stock_pnl + mf_pnl, 2),
            "stock_pnl": round(stock_pnl, 2),
            "mf_pnl_est": round(mf_pnl, 2),
            "value": round(stock_val + mf_val_now, 2),
            "nifty_ret_pct": round(nifty_ret * 100.0, 3),
        })
    return out


def update_goal_tracker() -> dict[str, Any]:
    """Append new sessions (or back-fill on first run). Called by the daily cycle and on demand."""
    st = _load()
    holdings, total_val = _holdings()
    if not holdings:
        return {"updated": 0}
    since = st["daily"][-1]["date"] if st["daily"] else None
    new_rows = _compute_daily_pnl(holdings, since)
    estimated = st["anchor_date"] is None
    for r in new_rows:
        r["estimated"] = estimated
    st["daily"].extend(new_rows)
    st["daily"] = st["daily"][-800:]
    if st["anchor_date"] is None and st["daily"]:
        st["anchor_date"] = st["daily"][-1]["date"]

    # Weekly holdings snapshot (symbol set + count) for habit checks
    wk = _week_key(date.today())
    syms = sorted(h["symbol"] for h in holdings if h["kind"] == "stock" and h.get("asset") == "Equity")
    snaps = st["week_snapshots"]
    if wk not in snaps:
        snaps[wk] = {"symbols": syms, "equity_count": len(syms), "taken_at": datetime.now(timezone.utc).isoformat()}
    snaps[wk]["latest_symbols"] = syms
    snaps[wk]["latest_count"] = len(syms)
    for k in sorted(snaps.keys())[:-30]:
        snaps.pop(k, None)

    st["total_value"] = round(total_val, 2)
    st["updated_at"] = datetime.now(timezone.utc).isoformat()
    save_portfolio_state(STATE_KEY, st)
    return {"updated": len(new_rows), "estimated": estimated}


def save_goal_settings(patch: dict[str, Any]) -> dict[str, Any]:
    st = _load()
    for k, v in patch.items():
        if k in DEFAULT_SETTINGS and v is not None:
            st["settings"][k] = type(DEFAULT_SETTINGS[k])(v)
    save_portfolio_state(STATE_KEY, st)
    return get_goal_dashboard()


def set_manual_check(week: str, habit: str, done: bool) -> dict[str, Any]:
    st = _load()
    st["manual_checks"].setdefault(week, {})[habit] = bool(done)
    save_portfolio_state(STATE_KEY, st)
    return get_goal_dashboard()


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

def _portfolio_beta() -> float:
    cfa = get_portfolio_state("portfolio_cfa_risk_v1") or {}
    b = (cfa.get("metrics") or {}).get("beta")
    try:
        return float(b) if b else 0.94
    except (TypeError, ValueError):
        return 0.94


def _habit_checks(st: dict[str, Any], week: str, settings: dict[str, Any]) -> tuple[list[dict[str, Any]], float, list[dict[str, Any]]]:
    wl = get_portfolio_state("swing_watchlist_v1") or []
    active = [w for w in wl if isinstance(w, dict) and w.get("status") == "active"]
    review = get_portfolio_state("committee_review_v1") or {}
    verdicts = {r["symbol"]: r["verdict"] for r in (review.get("new_ideas") or []) + (review.get("holdings") or [])}
    snaps = st["week_snapshots"]
    weeks = sorted(snaps.keys())
    cur = snaps.get(week) or {}
    prev = snaps.get(weeks[weeks.index(week) - 1]) if week in weeks and weeks.index(week) > 0 else None
    base_syms = set((prev or {}).get("latest_symbols") or cur.get("symbols") or [])
    now_syms = set(cur.get("latest_symbols") or cur.get("symbols") or [])
    new_buys = sorted(now_syms - base_syms) if prev else []
    base_count = (prev or {}).get("latest_count") or cur.get("equity_count") or len(now_syms)
    now_count = cur.get("latest_count") or len(now_syms)

    # Active swing trades include T+0 buys that are not yet in the holdings CSV
    active_syms = {str(w["symbol"]).upper() for w in active}
    new_buys = sorted(set(new_buys) | {s for s in active_syms if s not in base_syms})

    risks = [
        {"symbol": w["symbol"], "risk_rs": round(max(0.0, (float(w.get("entry_price") or 0) - float(w.get("stop_loss") or 0))) * float(w.get("qty") or 0))}
        for w in active
    ]
    total_risk = sum(r["risk_rs"] for r in risks)
    over = [r for r in risks if r["risk_rs"] > settings["max_risk_per_trade_rs"]]
    missing_stop = [w["symbol"] for w in active if not float(w.get("stop_loss") or 0)]
    new_without_stop = [s for s in new_buys if s not in active_syms]

    off_signal = [s for s in new_buys if verdicts.get(s) not in ("Approve Buy", "Starter Position", "Add More", None)]
    manual = st["manual_checks"].get(week, {})

    target_cut = int(settings["consolidate_per_week"])
    cut_done = base_count - now_count
    at_target = now_count <= int(settings["target_stock_count"])

    return [
        {
            "id": "stops",
            "title": HABITS[0]["title"],
            "how": "auto",
            "done": not missing_stop and not new_without_stop,
            "detail": (
                "All active swing trades have stops."
                if not missing_stop and not new_without_stop
                else f"Missing stops: {', '.join(missing_stop + new_without_stop)} — pin them in Watchlist & Alerts with a stop-loss."
            ),
        },
        {
            "id": "risk",
            "title": HABITS[1]["title"],
            "how": "auto",
            "done": not over and total_risk <= settings["max_total_swing_risk_rs"],
            "detail": f"Open swing risk ₹{total_risk:,.0f} of ₹{settings['max_total_swing_risk_rs']:,.0f} limit"
            + (f"; over per-trade limit: {', '.join(r['symbol'] + ' ₹' + format(r['risk_rs'], ',') for r in over)}" if over else "."),
        },
        {
            "id": "signals",
            "title": HABITS[2]["title"],
            "how": "auto",
            "done": not off_signal,
            "detail": (
                f"New buys this week: {', '.join(new_buys) if new_buys else 'none'}."
                + (f" Not Committee-approved: {', '.join(off_signal)}." if off_signal else "")
            ),
        },
        {
            "id": "consolidate",
            "title": HABITS[3]["title"],
            "how": "auto",
            "done": at_target or cut_done >= target_cut,
            "detail": f"{now_count} stocks now (week start {base_count}); target −{target_cut}/week toward {settings['target_stock_count']}.",
        },
        {
            "id": "alerts",
            "title": HABITS[4]["title"],
            "how": "manual",
            "done": bool(manual.get("alerts")),
            "detail": "Tick when every critical alert (stop hit, Exit/Trim vote, big gap-down on a holding) has been handled.",
        },
        {
            "id": "review",
            "title": HABITS[5]["title"],
            "how": "manual",
            "done": bool(manual.get("review")),
            "detail": "Paper bot leaderboard, Behaviour Coach, Committee holdings, next week's plan.",
        },
    ], total_risk, risks


def get_goal_dashboard() -> dict[str, Any]:
    st = _load()
    if not st["daily"]:
        update_goal_tracker()
        st = _load()
    settings = st["settings"]
    daily = st["daily"]
    beta = _portfolio_beta()
    total_val = float(st.get("total_value") or (daily[-1]["value"] if daily else 0))

    weekly_rate = (1.0 + settings["annual_target_pct"] / 100.0) ** (1.0 / 52.0) - 1.0
    stretch_rate = (1.0 + settings["stretch_target_pct"] / 100.0) ** (1.0 / 52.0) - 1.0

    # Weekly aggregation
    weeks: dict[str, dict[str, Any]] = {}
    for r in daily:
        d = date.fromisoformat(r["date"])
        wk = _week_key(d)
        w = weeks.setdefault(wk, {"week": wk, "pnl": 0.0, "market": 0.0, "sessions": 0, "estimated": False, "start_value": None, "end_value": 0.0})
        start_val = r["value"] - r["pnl"]
        if w["start_value"] is None:
            w["start_value"] = start_val
        w["pnl"] += r["pnl"]
        w["market"] += beta * (r["nifty_ret_pct"] / 100.0) * start_val
        w["sessions"] += 1
        w["end_value"] = r["value"]
        w["estimated"] = w["estimated"] or bool(r.get("estimated"))
    week_list = []
    for wk in sorted(weeks.keys()):
        w = weeks[wk]
        tgt = (w["start_value"] or total_val) * weekly_rate
        week_list.append({
            "week": wk,
            "pnl": round(w["pnl"]),
            "market": round(w["market"]),
            "edge": round(w["pnl"] - w["market"]),
            "target": round(tgt),
            "sessions": w["sessions"],
            "estimated": w["estimated"],
            "end_value": round(w["end_value"]),
        })

    last13 = week_list[-13:]
    rolling_avg = round(float(np.mean([w["pnl"] for w in last13]))) if last13 else 0
    rolling_edge = round(float(np.mean([w["edge"] for w in last13]))) if last13 else 0
    pos_share = round(sum(1 for w in last13 if w["pnl"] > 0) / len(last13) * 100.0, 1) if last13 else None
    target_week = round(total_val * weekly_rate)
    stretch_week = round(total_val * stretch_rate)

    # Drawdown from peak (cumulative P&L path on current base)
    cum = np.cumsum([r["pnl"] for r in daily]) if daily else np.array([0.0])
    base_start = (daily[0]["value"] - daily[0]["pnl"]) if daily else total_val
    equity_path = base_start + cum
    peak = float(np.max(equity_path)) if len(equity_path) else total_val
    dd_pct = round((float(equity_path[-1]) / peak - 1.0) * 100.0, 2) if peak > 0 else 0.0

    this_week_key = _week_key(date.today())
    this_week = next((w for w in week_list if w["week"] == this_week_key), None)
    last_week = week_list[-1] if week_list else None
    current_week = this_week or last_week

    checks, total_risk, risks = _habit_checks(st, this_week_key, settings)
    habits_done = sum(1 for c in checks if c["done"])

    weekly_loss_breach = bool(current_week and current_week["pnl"] <= -settings["max_weekly_loss_rs"])
    dd_breach = dd_pct <= -settings["max_drawdown_pct"]
    risk_breach = total_risk > settings["max_total_swing_risk_rs"] or any(r["risk_rs"] > settings["max_risk_per_trade_rs"] for r in risks)
    if weekly_loss_breach or dd_breach:
        mode = "Defend: no new swing buys this week — manage existing positions only."
    elif risk_breach:
        mode = "Reduce risk: tighten stops or trim size before adding anything new."
    else:
        mode = "Normal: follow the plan."

    return {
        "updated_at": st.get("updated_at"),
        "anchor_date": st.get("anchor_date"),
        "settings": settings,
        "beta_used": beta,
        "total_value": round(total_val),
        "target": {
            "annual_pct": settings["annual_target_pct"],
            "weekly_rs": target_week,
            "stretch_weekly_rs": stretch_week,
            "annual_rs": round(total_val * settings["annual_target_pct"] / 100.0),
        },
        "rolling_13w": {
            "weeks": len(last13),
            "avg_pnl": rolling_avg,
            "avg_edge": rolling_edge,
            "positive_weeks_pct": pos_share,
            "vs_target_pct": round(rolling_avg / target_week * 100.0, 1) if target_week else None,
            "includes_estimates": any(w["estimated"] for w in last13),
        },
        "current_week": current_week,
        "current_week_is_live": this_week is not None,
        "drawdown_pct": dd_pct,
        "weeks": week_list[-26:],
        "habits": checks,
        "habits_done": habits_done,
        "guardrails": {
            "mode": mode,
            "weekly_loss": {"value": current_week["pnl"] if current_week else 0, "limit": -settings["max_weekly_loss_rs"], "breach": weekly_loss_breach},
            "drawdown": {"value": dd_pct, "limit": -settings["max_drawdown_pct"], "breach": dd_breach},
            "swing_risk": {"value": round(total_risk), "limit": settings["max_total_swing_risk_rs"], "breach": risk_breach, "per_trade": risks},
        },
        "notes": [
            "P&L = daily price moves on what you hold (cash flows and trade timing excluded). Mutual funds are estimated with index proxies.",
            "Weeks before the tracker started are back-filled using today's holdings and marked as estimates.",
            f"Market part = portfolio beta {beta:.2f} × NIFTY 50 move × value; Your Edge = the rest.",
        ],
    }
