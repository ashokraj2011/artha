"""Behaviour Coach — measures your own trading habits in rupees.

Two modes:
  * Holdings mode (always on): anchoring on deep losers, would-you-buy-it-today check against the
    Investment Committee, clutter / concentration.
  * Tradebook mode (after uploading Zerodha Console -> Reports -> Tradebook CSV): FIFO round trips plus
      - Disposition effect (Odean PGR vs PLR on every sell day): do you realise winners faster than losers?
      - Holding time of winners vs losers
      - Sold too early: what each sold lot is worth 60 sessions later / today
      - Chasing: buys made after a >= 15% run-up in the prior 20 sessions, and how they did next
      - Averaging down: adds to positions already >= 5% under water, and how they did next
      - Overtrading: trades per month, turnover and estimated cost drag
Personal trade data stays in the local SQLite cache (git-ignored).
"""

from __future__ import annotations

import csv
import io
import logging
import re
import time
from collections import defaultdict, deque
from datetime import date, datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd

from .cache import get_portfolio_state, save_portfolio_state
from .model_feedback import fetch_daily_bars

logger = logging.getLogger(__name__)

TRADEBOOK_KEY = "coach_tradebook_v1"
REPORT_KEY = "coach_report_v1"
COST_PER_SIDE_PCT = 0.12  # STT + exchange + stamp + GST, delivery (approx)


def _clean_sym(s: str) -> str:
    return re.sub(r"-(BE|BZ|SM|BL|IL|EQ)$", "", s.strip().upper())


def import_tradebook(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip().lstrip("\ufeff")
    if not text:
        raise ValueError("Empty tradebook")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("Could not read CSV headers")
    norm = {f: re.sub(r"[^a-z_]", "", f.strip().lower().replace(" ", "_")) for f in reader.fieldnames}
    needed = {"symbol", "trade_date", "trade_type", "quantity", "price"}
    if not needed.issubset(set(norm.values())):
        raise ValueError(
            "Expected a Zerodha Console tradebook with columns symbol, trade_date, trade_type, quantity, price "
            f"(found: {', '.join(reader.fieldnames)})"
        )
    trades: list[dict[str, Any]] = []
    for row in reader:
        r = {norm[k]: (v or "").strip() for k, v in row.items() if k in norm}
        seg = (r.get("segment") or "EQ").upper()
        if seg not in ("EQ", ""):
            continue
        side = r.get("trade_type", "").lower()
        if side not in ("buy", "sell"):
            continue
        try:
            qty = float(r["quantity"])
            px = float(r["price"])
            d = pd.to_datetime(r["trade_date"], dayfirst=False).date()
        except Exception:
            continue
        if qty <= 0 or px <= 0:
            continue
        trades.append({
            "symbol": _clean_sym(r["symbol"]),
            "date": d.isoformat(),
            "time": r.get("order_execution_time", ""),
            "side": side,
            "qty": qty,
            "price": px,
            "trade_id": r.get("trade_id", ""),
        })
    if not trades:
        raise ValueError("No equity buy/sell rows found in the tradebook")

    existing = get_portfolio_state(TRADEBOOK_KEY) or []
    seen = {(t["symbol"], t["date"], t["side"], t["qty"], t["price"], t.get("trade_id", "")) for t in existing}
    added = 0
    for t in trades:
        key = (t["symbol"], t["date"], t["side"], t["qty"], t["price"], t.get("trade_id", ""))
        if key not in seen:
            existing.append(t)
            seen.add(key)
            added += 1
    existing.sort(key=lambda t: (t["date"], t.get("time", ""), 0 if t["side"] == "buy" else 1))
    save_portfolio_state(TRADEBOOK_KEY, existing)
    report = compute_coach_report(force_refresh=True)
    return {
        "rows_parsed": len(trades),
        "rows_added": added,
        "total_trades": len(existing),
        "first_date": existing[0]["date"],
        "last_date": existing[-1]["date"],
        "report_ready": bool(report.get("tradebook")),
    }


def clear_tradebook() -> dict[str, Any]:
    save_portfolio_state(TRADEBOOK_KEY, [])
    compute_coach_report(force_refresh=True)
    return {"cleared": True}


# ---------------------------------------------------------------------------
# Holdings-only behaviour checks
# ---------------------------------------------------------------------------

def _holdings_analysis() -> dict[str, Any]:
    from .portfolio import get_portfolio_snapshot

    snap = get_portfolio_snapshot()
    items = [x for x in ((snap.get("job") or {}).get("items") or []) if x.get("asset_type") == "Equity"]
    eq_total = sum(float(x.get("cur_val") or 0) for x in items) or 1.0
    review = get_portfolio_state("committee_review_v1") or {}
    verdict_map = {r["symbol"]: r for r in (review.get("holdings") or [])}

    losers = []
    for x in items:
        pnl_pct = float(x.get("net_chg_pct") or 0)
        if pnl_pct <= -20:
            rv = verdict_map.get(x["symbol"], {})
            losers.append({
                "symbol": x["symbol"],
                "pnl_pct": round(pnl_pct, 1),
                "cur_val": round(float(x.get("cur_val") or 0)),
                "invested": round(float(x.get("invested") or 0)),
                "committee_verdict": rv.get("verdict"),
                "composite": rv.get("composite"),
                "would_buy_today": rv.get("verdict") in ("Add More",),
            })
    losers.sort(key=lambda r: r["pnl_pct"])
    stuck_val = sum(l["cur_val"] for l in losers)
    stuck_not_buyable = [l for l in losers if l["committee_verdict"] in ("Trim", "Exit")]

    weights = sorted([float(x.get("cur_val") or 0) / eq_total * 100.0 for x in items], reverse=True)
    tiny = [x["symbol"] for x in items if float(x.get("cur_val") or 0) / eq_total * 100.0 < 0.5]
    hhi = sum((w / 100.0) ** 2 for w in weights)
    eff_n = round(1.0 / hhi, 1) if hhi > 0 else None

    winners_big = sorted(
        [x for x in items if float(x.get("net_chg_pct") or 0) >= 100],
        key=lambda x: -float(x.get("cur_val") or 0),
    )

    return {
        "equity_positions": len(items),
        "equity_value": round(eq_total),
        "deep_losers": losers,
        "deep_losers_value": round(stuck_val),
        "deep_losers_value_pct": round(stuck_val / eq_total * 100.0, 1),
        "losers_committee_says_trim_or_exit": len(stuck_not_buyable),
        "tiny_positions": tiny,
        "effective_positions": eff_n,
        "top5_weight_pct": round(sum(weights[:5]), 1),
        "multibaggers": [
            {"symbol": x["symbol"], "pnl_pct": round(float(x.get("net_chg_pct") or 0), 1), "weight_pct": round(float(x.get("cur_val") or 0) / eq_total * 100.0, 1)}
            for x in winners_big[:8]
        ],
    }


# ---------------------------------------------------------------------------
# Tradebook analytics
# ---------------------------------------------------------------------------

def _tradebook_analysis(trades: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not trades:
        return None
    syms = sorted({t["symbol"] for t in trades})
    first = date.fromisoformat(trades[0]["date"])
    span_days = (date.today() - first).days + 40
    period = "1y" if span_days <= 360 else ("2y" if span_days <= 720 else ("5y" if span_days <= 1800 else "max"))
    bars = fetch_daily_bars(syms, period=period)
    closes = {s: df["Close"] for s, df in bars.items()}

    def px_on_or_after(sym: str, d: str, offset_sessions: int = 0) -> Optional[float]:
        s = closes.get(sym)
        if s is None:
            return None
        sub = s[s.index >= pd.Timestamp(d)]
        if len(sub) <= offset_sessions:
            return None
        return float(sub.iloc[offset_sessions])

    def px_before(sym: str, d: str, sessions_back: int) -> Optional[float]:
        s = closes.get(sym)
        if s is None:
            return None
        sub = s[s.index < pd.Timestamp(d)]
        if len(sub) < sessions_back:
            return None
        return float(sub.iloc[-sessions_back])

    def last_px(sym: str) -> Optional[float]:
        s = closes.get(sym)
        return float(s.iloc[-1]) if s is not None and len(s) else None

    lots: dict[str, deque] = defaultdict(deque)  # sym -> deque[[qty, price, date]]
    round_trips: list[dict[str, Any]] = []
    buys_info: list[dict[str, Any]] = []
    sells_info: list[dict[str, Any]] = []
    pgr = {"rg": 0, "rl": 0, "pg": 0, "pl": 0}
    by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in trades:
        by_date[t["date"]].append(t)

    for d in sorted(by_date.keys()):
        day = by_date[d]
        sold_today = {t["symbol"] for t in day if t["side"] == "sell"}

        # Odean disposition counting on days with at least one sale (positions held at the open of the day)
        if sold_today:
            for sym, q in lots.items():
                qty = sum(l[0] for l in q)
                if qty <= 0:
                    continue
                avg = sum(l[0] * l[1] for l in q) / qty
                if sym in sold_today:
                    sell_px = np.mean([t["price"] for t in day if t["symbol"] == sym and t["side"] == "sell"])
                    if sell_px > avg:
                        pgr["rg"] += 1
                    elif sell_px < avg:
                        pgr["rl"] += 1
                else:
                    c = px_on_or_after(sym, d)
                    if c is None:
                        continue
                    if c > avg:
                        pgr["pg"] += 1
                    elif c < avg:
                        pgr["pl"] += 1

        for t in day:
            sym = t["symbol"]
            if t["side"] == "buy":
                held = lots[sym]
                held_qty = sum(l[0] for l in held)
                avg_before = (sum(l[0] * l[1] for l in held) / held_qty) if held_qty > 0 else None
                pre20 = px_before(sym, d, 20)
                runup = ((t["price"] / pre20) - 1.0) * 100.0 if pre20 else None
                fwd20 = px_on_or_after(sym, d, 20)
                fwd60 = px_on_or_after(sym, d, 60)
                buys_info.append({
                    "symbol": sym,
                    "date": d,
                    "value": t["qty"] * t["price"],
                    "runup_20d_pct": runup,
                    "fwd_20d_pct": ((fwd20 / t["price"]) - 1.0) * 100.0 if fwd20 else None,
                    "fwd_60d_pct": ((fwd60 / t["price"]) - 1.0) * 100.0 if fwd60 else None,
                    "averaging_down": bool(avg_before and t["price"] <= avg_before * 0.95),
                })
                held.append([t["qty"], t["price"], d])
            else:
                remaining = t["qty"]
                held = lots[sym]
                p60 = px_on_or_after(sym, d, 60)
                pnow = last_px(sym)
                matched_qty = 0.0
                while remaining > 1e-9 and held:
                    lot = held[0]
                    take = min(lot[0], remaining)
                    pnl = (t["price"] - lot[1]) * take
                    round_trips.append({
                        "symbol": sym,
                        "buy_date": lot[2],
                        "sell_date": d,
                        "qty": take,
                        "buy_price": lot[1],
                        "sell_price": t["price"],
                        "pnl": pnl,
                        "ret_pct": (t["price"] / lot[1] - 1.0) * 100.0,
                        "hold_days": (date.fromisoformat(d) - date.fromisoformat(lot[2])).days,
                    })
                    lot[0] -= take
                    remaining -= take
                    matched_qty += take
                    if lot[0] <= 1e-9:
                        held.popleft()
                sells_info.append({
                    "symbol": sym,
                    "date": d,
                    "qty": t["qty"],
                    "price": t["price"],
                    "value": t["qty"] * t["price"],
                    "after_60d": p60,
                    "now": pnow,
                    "unmatched_qty": remaining,  # sells of shares bought before the tradebook window
                })

    # Round-trip stats
    wins = [r for r in round_trips if r["pnl"] > 0]
    losses = [r for r in round_trips if r["pnl"] <= 0]
    gp = sum(r["pnl"] for r in wins)
    gl = -sum(r["pnl"] for r in losses)

    def _med(vals: list[float]) -> Optional[float]:
        return round(float(np.median(vals)), 1) if vals else None

    pgr_v = pgr["rg"] / (pgr["rg"] + pgr["pg"]) if (pgr["rg"] + pgr["pg"]) else None
    plr_v = pgr["rl"] / (pgr["rl"] + pgr["pl"]) if (pgr["rl"] + pgr["pl"]) else None
    disposition = round((pgr_v - plr_v) * 100.0, 1) if (pgr_v is not None and plr_v is not None) else None

    # Sold too early / sold well
    left_60 = 0.0
    saved_60 = 0.0
    if_held_now = 0.0
    early_list = []
    for s in sells_info:
        if s["after_60d"] is not None:
            delta = (s["after_60d"] - s["price"]) * s["qty"]
            if delta > 0:
                left_60 += delta
            else:
                saved_60 += -delta
            early_list.append({"symbol": s["symbol"], "date": s["date"], "sell_price": round(s["price"], 2), "price_60d_later": round(s["after_60d"], 2), "delta_rs": round(delta)})
        if s["now"] is not None:
            if_held_now += (s["now"] - s["price"]) * s["qty"]
    early_list.sort(key=lambda r: -r["delta_rs"])

    # Chasing
    chase = [b for b in buys_info if b["runup_20d_pct"] is not None and b["runup_20d_pct"] >= 15.0]
    calm = [b for b in buys_info if b["runup_20d_pct"] is not None and b["runup_20d_pct"] < 15.0]
    chase_f = [b["fwd_20d_pct"] for b in chase if b["fwd_20d_pct"] is not None]
    calm_f = [b["fwd_20d_pct"] for b in calm if b["fwd_20d_pct"] is not None]

    # Averaging down
    avg_dn = [b for b in buys_info if b["averaging_down"]]
    avg_dn_f = [b["fwd_60d_pct"] for b in avg_dn if b["fwd_60d_pct"] is not None]
    other_f60 = [b["fwd_60d_pct"] for b in buys_info if not b["averaging_down"] and b["fwd_60d_pct"] is not None]

    # Overtrading
    months = max(1.0, (date.fromisoformat(trades[-1]["date"]) - date.fromisoformat(trades[0]["date"])).days / 30.4)
    traded_value = sum(t["qty"] * t["price"] for t in trades)
    cost_drag = traded_value * COST_PER_SIDE_PCT / 100.0

    return {
        "trades": len(trades),
        "first_date": trades[0]["date"],
        "last_date": trades[-1]["date"],
        "symbols_traded": len(syms),
        "round_trips": len(round_trips),
        "realized_pnl": round(gp - gl),
        "win_rate_pct": round(len(wins) / len(round_trips) * 100.0, 1) if round_trips else None,
        "avg_win_pct": round(float(np.mean([r["ret_pct"] for r in wins])), 1) if wins else None,
        "avg_loss_pct": round(float(np.mean([r["ret_pct"] for r in losses])), 1) if losses else None,
        "payoff_ratio": round((gp / len(wins)) / (gl / len(losses)), 2) if wins and losses and gl > 0 else None,
        "profit_factor": round(gp / gl, 2) if gl > 0 else None,
        "median_hold_days_winners": _med([r["hold_days"] for r in wins]),
        "median_hold_days_losers": _med([r["hold_days"] for r in losses]),
        "disposition": {
            "pgr_pct": round(pgr_v * 100.0, 1) if pgr_v is not None else None,
            "plr_pct": round(plr_v * 100.0, 1) if plr_v is not None else None,
            "effect_pts": disposition,
            "counts": pgr,
        },
        "sold_too_early": {
            "left_on_table_60d_rs": round(left_60),
            "saved_by_selling_60d_rs": round(saved_60),
            "net_vs_holding_60d_rs": round(left_60 - saved_60),
            "net_if_held_until_today_rs": round(if_held_now),
            "worst": early_list[:8],
        },
        "chasing": {
            "chase_buys": len(chase),
            "chase_share_pct": round(len(chase) / max(1, len(chase) + len(calm)) * 100.0, 1),
            "chase_fwd_20d_avg_pct": round(float(np.mean(chase_f)), 2) if chase_f else None,
            "other_fwd_20d_avg_pct": round(float(np.mean(calm_f)), 2) if calm_f else None,
        },
        "averaging_down": {
            "adds_to_losers": len(avg_dn),
            "fwd_60d_avg_pct": round(float(np.mean(avg_dn_f)), 2) if avg_dn_f else None,
            "other_buys_fwd_60d_avg_pct": round(float(np.mean(other_f60)), 2) if other_f60 else None,
        },
        "activity": {
            "trades_per_month": round(len(trades) / months, 1),
            "traded_value_rs": round(traded_value),
            "est_cost_drag_rs": round(cost_drag),
        },
        "unmatched_sell_note": (
            "Some sells match shares bought before your tradebook starts; those are excluded from round-trip P&L."
            if any(s["unmatched_qty"] > 0 for s in sells_info)
            else None
        ),
    }


def _insights(h: dict[str, Any], tb: Optional[dict[str, Any]]) -> tuple[int, list[dict[str, Any]]]:
    score = 70.0
    out: list[dict[str, Any]] = []

    if h["losers_committee_says_trim_or_exit"] >= 2:
        score -= 8
        names = ", ".join(l["symbol"] for l in h["deep_losers"] if l["committee_verdict"] in ("Trim", "Exit"))
        out.append({
            "severity": "high",
            "title": "Anchoring on losers",
            "detail": f"{h['losers_committee_says_trim_or_exit']} positions are 20%+ under water and the Committee would not buy them today ({names}). That's ₹{h['deep_losers_value'] / 1e5:.1f} L ({h['deep_losers_value_pct']}% of equity) waiting to 'get back to cost'.",
            "fix": "Ask of each: would I buy this today at this price? If not, exit and redeploy — the market doesn't know your buy price.",
        })
    if h["equity_positions"] > 50:
        score -= 6
        out.append({
            "severity": "medium",
            "title": "Too many positions",
            "detail": f"{h['equity_positions']} stocks but only {h['effective_positions']} effective positions; {len(h['tiny_positions'])} are under 0.5% of equity and can't move results.",
            "fix": "Keep consolidating toward ~45–55 names; every exit funds a top-up of a high-conviction holding.",
        })

    if tb:
        disp = tb["disposition"]["effect_pts"]
        if disp is not None and disp >= 5:
            score -= min(15, disp * 0.6)
            out.append({
                "severity": "high",
                "title": "Disposition effect: selling winners, keeping losers",
                "detail": f"On sell days you realised {tb['disposition']['pgr_pct']}% of available gains but only {tb['disposition']['plr_pct']}% of available losses (gap {disp:+.1f} pts).",
                "fix": "Use trailing stops on winners instead of fixed profit targets, and hard stops on losers.",
            })
        elif disp is not None and disp <= -5:
            score += 5
        wh, lh = tb["median_hold_days_winners"], tb["median_hold_days_losers"]
        if wh is not None and lh is not None and lh > wh * 1.3:
            score -= 6
            out.append({
                "severity": "medium",
                "title": "Losers held longer than winners",
                "detail": f"Median hold: winners {wh:.0f} days vs losers {lh:.0f} days.",
                "fix": "Give every new position a stop-loss and a review date at entry.",
            })
        ste = tb["sold_too_early"]["net_vs_holding_60d_rs"]
        if ste > 25000:
            score -= 6
            out.append({
                "severity": "medium",
                "title": "Selling too early",
                "detail": f"Shares you sold were worth ₹{ste / 1e5:.2f} L more 60 sessions later than what you sold them for (net of the ones that fell).",
                "fix": "Sell in tranches (e.g. 1/3 at target, trail the rest) rather than all at once.",
            })
        ch = tb["chasing"]
        if ch["chase_share_pct"] >= 25 and ch["chase_fwd_20d_avg_pct"] is not None and ch["other_fwd_20d_avg_pct"] is not None and ch["chase_fwd_20d_avg_pct"] < ch["other_fwd_20d_avg_pct"]:
            score -= 6
            out.append({
                "severity": "medium",
                "title": "Chasing run-ups",
                "detail": f"{ch['chase_share_pct']}% of your buys came after a 15%+ run in 20 sessions; those returned {ch['chase_fwd_20d_avg_pct']:+.1f}% over the next 20 sessions vs {ch['other_fwd_20d_avg_pct']:+.1f}% for your other buys.",
                "fix": "Use Artha's 'Wait for Dip' / pullback alerts instead of buying extended charts.",
            })
        ad = tb["averaging_down"]
        if ad["adds_to_losers"] >= 5 and ad["fwd_60d_avg_pct"] is not None and ad["other_buys_fwd_60d_avg_pct"] is not None and ad["fwd_60d_avg_pct"] < ad["other_buys_fwd_60d_avg_pct"]:
            score -= 5
            out.append({
                "severity": "medium",
                "title": "Averaging down doesn't pay for you",
                "detail": f"{ad['adds_to_losers']} adds to losing positions returned {ad['fwd_60d_avg_pct']:+.1f}% over 60 sessions vs {ad['other_buys_fwd_60d_avg_pct']:+.1f}% for other buys.",
                "fix": "Only add to a loser if the Committee still rates it Add More.",
            })
        if tb["activity"]["trades_per_month"] >= 40:
            score -= 4
            out.append({
                "severity": "low",
                "title": "High activity",
                "detail": f"{tb['activity']['trades_per_month']} trades/month; estimated costs ≈ ₹{tb['activity']['est_cost_drag_rs'] / 1e5:.2f} L over the period.",
                "fix": "Batch decisions into a weekly review.",
            })
        if tb["payoff_ratio"] is not None and tb["payoff_ratio"] >= 1.5:
            score += 5

    sev_rank = {"high": 0, "medium": 1, "low": 2}
    out.sort(key=lambda i: sev_rank.get(i["severity"], 3))
    return int(max(5, min(98, round(score)))), out


def compute_coach_report(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(REPORT_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < 1800:
            return cached
    t0 = time.time()
    trades = get_portfolio_state(TRADEBOOK_KEY) or []
    h = _holdings_analysis()
    tb = None
    tb_error = None
    if trades:
        try:
            tb = _tradebook_analysis(trades)
        except Exception as exc:
            logger.exception("Tradebook analysis failed: %s", exc)
            tb_error = str(exc)
    score, insights = _insights(h, tb)
    report = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 1),
        "behaviour_score": score,
        "has_tradebook": bool(trades),
        "tradebook_error": tb_error,
        "holdings": h,
        "tradebook": tb,
        "insights": insights,
        "how_to_export": "Zerodha Console → Reports → Tradebook → Segment: Equity → choose the widest date range → Download CSV, then upload it here.",
    }
    save_portfolio_state(REPORT_KEY, report)
    return report
