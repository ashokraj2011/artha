"""Automated Paper Trading Arena — every Artha model trades its own virtual ₹10 L book.

Design (honest, zero look-ahead):
  * Signals are generated AFTER the close from that day's completed data.
  * Orders fill at the NEXT session's OPEN (+0.125% cost per side ≈ 0.25% round trip).
  * Exits are evaluated on daily OHLC bars: Stop-Loss first (if a bar touches both stop and
    target we assume the worse outcome), then Target, then a Time Exit at the close.
  * Gap guard: if the next open is already below the stop or above the target, the order is
    cancelled (no edge left) instead of chasing.
  * Every top-ranked signal (not just the ones with capacity to trade) goes into a Signal
    Ledger with realized +1/+3/+5/+10/+20 session returns — this is how each model is graded.
  * A NIFTYBEES buy-and-hold book with the same start date is the benchmark.

Automation: a background scheduler runs one cycle per trading day after 15:45 IST (and a
catch-up cycle on weekends / after restarts). Each cycle:
  1. Process every new daily bar since the last cycle (fills, exits, mark-to-market, ledger).
  2. Refresh Omni-ML, Fluid Dynamics and Lead-Lag engines, generate tomorrow's orders.
  3. Run the Model Feedback Loop (label matured snapshots, refit/guard adaptive weights).
"""

from __future__ import annotations

import logging
import math
import socket
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd

from .cache import get_portfolio_state, save_portfolio_state
from .model_feedback import (
    fetch_daily_bars,
    fit_adaptive_weights,
    get_model_feedback_report,
    label_matured_snapshots,
    realtime_session_date,
)

logger = logging.getLogger(__name__)

STATE_KEY = "paper_trading_v1"
IST = timezone(timedelta(hours=5, minutes=30))

START_CAPITAL = 1_000_000.0
POSITION_SIZE_PCT = 0.10
MAX_POSITIONS = 10
MAX_NEW_PER_DAY = 3
LEDGER_TOP_N = 10
COST_PER_SIDE = 0.00125


def _cost_side(symbol: str) -> float:
    """Per-side cost by cap bucket: Large 0.125%, Mid 0.15%, Small 0.20%, Micro 0.25% (impact + spread)."""
    try:
        from .model_universe import cost_per_side

        return cost_per_side(symbol)
    except Exception:
        return COST_PER_SIDE
DEFAULT_MAX_HOLD = 20
BENCHMARK_SYMBOL = "NIFTYBEES"
LEDGER_HORIZONS = (1, 3, 5, 10, 20)
LEDGER_CAP = 9000

STRATEGY_DEFS: list[dict[str, str]] = [
    {
        "id": "omni_ml",
        "name": "Omni-ML Meta-Predictor",
        "description": "Strong Buy / Accumulate with Omni win-prob ≥ 55% and ≥ 3 agreeing engines; ranked by expected value.",
    },
    {
        "id": "fluid",
        "name": "Fluid Dynamics",
        "description": "Venturi Breakout or Laminar Current with Fluid Score ≥ 80.",
    },
    {
        "id": "leadlag",
        "name": "Lead–Lag Echo",
        "description": "OOS-verified unpriced followers of today's surging leaders; short 2–6 session holds.",
    },
    {
        "id": "cfa_quality",
        "name": "CFA Quality + Trend",
        "description": "CFA Grade A/A+ with Omni ≥ 50%, no downtrend, RSI < 70.",
    },
    {
        "id": "consensus",
        "name": "Multi-Engine Consensus",
        "description": "Stocks independently picked by ≥ 2 of the other strategies on the same day.",
    },
    {
        "id": "committee",
        "name": "Investment Committee",
        "description": "Chair-approved buys after Bull, Bear, CFA and Risk agents debate; ranked by composite score.",
    },
    {
        "id": "omni_global",
        "name": "Omni-ML + Global Timing",
        "description": "Same picks as Omni-ML, but entry uses the 09:00 US + Asia pre-open forecast: predicted gap-ups get a limit near the prior close (no chasing). A/B test of global data.",
    },
    {
        "id": "sde",
        "name": "Price Equations (SDE)",
        "description": "Highest expected value from 4,000 simulated paths of each stock's fitted SDE (trend, pull-back, GARCH volatility, jumps); skips jump-risk names.",
    },
    {
        "id": "rl_bandit",
        "name": "RL Contextual Bandit",
        "description": "Discounted LinUCB reinforcement-learning meta-allocator: reads today's market regime (HMM, VIX, NIFTY trend, Fluid breadth, global cue) and allocates across all base bots by learned regime alpha + UCB exploration.",
    },
    {
        "id": "vol_pulse_3d",
        "name": "Volume 3D Pulse",
        "description": "Short-horizon 3-day volume microstructure predictor (CLV, CMF, RVOL, VDU pullbacks, VWAP, OBV divergence) fused with Global Echo & Fluid; fast 3-session holds.",
    },
    {
        "id": "neural_cnn",
        "name": "Neural Pattern Net (1D-CNN)",
        "description": "PyTorch Multi-Scale 1D-CNN + Temporal Attention reading raw 30-day × 8-channel candlestick, volume & relative-strength shapes; 10-session holds.",
    },
    {
        "id": "ga_alpha",
        "name": "Genetic Alpha (GA DNA)",
        "description": "12-gene evolutionary strategy chromosome bred across 35 generations (Elitism, Crossover, Mutation) with Purged Walk-Forward OOS gate; uses its own evolved ATR stop, R/R target & hold window.",
    },
    {
        "id": "unified",
        "name": "Unified Signal (AUS)",
        "description": "Artha Unified Signal: every engine weighted by its measured out-of-sample & live edge, de-correlated, split into short/swing heads, with shock & IPS gates. Buys AUS Strong Buy / Buy only.",
    },
    {
        "id": "weekly_rotator",
        "name": "Weekly 3-Slot Rotator",
        "description": "OOS-verified 3-slot Stage-2 pullback rotator targeting +7%/+14% with 2.2× ATR noise-proof stops, RSI 38–66 anti-chase filter, max 1 stock per sector, NIFTY 50DMA cash guard, and 20-day time stop.",
    },
]
STRATEGY_IDS = [d["id"] for d in STRATEGY_DEFS]


def _now_ist() -> datetime:
    return datetime.now(IST)


def _latest_completed_nse_date(now: Optional[datetime] = None) -> str:
    """Most recent weekday whose NSE close (15:45 IST) has already passed."""
    now = now or _now_ist()
    d = now.date()
    minutes = now.hour * 60 + now.minute
    if now.weekday() >= 5 or minutes < 15 * 60 + 45:
        d -= timedelta(days=1)
        while d.weekday() >= 5:
            d -= timedelta(days=1)
    return d.isoformat()


def _signal_session_date() -> str:
    """Real-time session a signal belongs to. Orders only fill on bars STRICTLY after this date,
    so a signal can never be filled at an open that happened before it was generated.
    (Yahoo .NS daily bars can lag a session; anchoring to wall-clock time prevents leakage.)"""
    return realtime_session_date()


def _new_state() -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    return {
        "version": 1,
        "created_at": now,
        "start_capital": START_CAPITAL,
        "start_date": None,
        "last_bar_date": None,
        "last_signal_date": None,
        "last_cycle_at": None,
        "last_cycle_ist_date": None,
        "cycle_log": [],
        "strategies": {
            d["id"]: {
                "id": d["id"],
                "name": d["name"],
                "description": d["description"],
                "cash": START_CAPITAL,
                "positions": [],
                "pending": [],
                "closed": [],
                "cancelled_count": 0,
                "equity_curve": [],
            }
            for d in STRATEGY_DEFS
        },
        "benchmark": {"symbol": BENCHMARK_SYMBOL, "units": 0.0, "start_price": None, "equity_curve": []},
        "ledger": [],
    }


def _load_state() -> Optional[dict[str, Any]]:
    st = get_portfolio_state(STATE_KEY)
    if not (isinstance(st, dict) and st.get("strategies")):
        return None
    # Migrate: bots added after the arena started join with a fresh book from the last processed session
    for d in STRATEGY_DEFS:
        if d["id"] not in st["strategies"]:
            start_pt = [{"date": st["last_bar_date"], "equity": START_CAPITAL}] if st.get("last_bar_date") else []
            st["strategies"][d["id"]] = {
                "id": d["id"],
                "name": d["name"],
                "description": d["description"],
                "cash": START_CAPITAL,
                "positions": [],
                "pending": [],
                "closed": [],
                "cancelled_count": 0,
                "equity_curve": start_pt,
                "joined_date": st.get("last_bar_date"),
            }
    return st


def _bar(bars: dict[str, Any], sym: str, d: str) -> Optional[tuple[float, float, float, float]]:
    df = bars.get(sym)
    if df is None:
        return None
    try:
        row = df.loc[pd.Timestamp(d)]
    except KeyError:
        return None
    if hasattr(row, "ndim") and getattr(row, "ndim", 1) > 1:
        row = row.iloc[-1]
    o, h, lo, c = float(row["Open"]), float(row["High"]), float(row["Low"]), float(row["Close"])
    if not all(math.isfinite(v) and v > 0 for v in (o, h, lo, c)):
        return None
    return o, max(h, o, c), min(lo, o, c), c


def _levels(price: float, sl: Any, tgt: Any) -> tuple[float, float]:
    try:
        sl_f = float(sl)
    except (TypeError, ValueError):
        sl_f = 0.0
    try:
        tgt_f = float(tgt)
    except (TypeError, ValueError):
        tgt_f = 0.0
    if not (price * 0.88 <= sl_f < price * 0.995):
        sl_f = price * 0.95
    if not (price * 1.01 < tgt_f <= price * 1.30):
        tgt_f = price * 1.08
    return round(sl_f, 2), round(tgt_f, 2)


# ---------------------------------------------------------------------------
# Bar processing: fills, exits, mark-to-market, ledger
# ---------------------------------------------------------------------------

def _fill_pending(strat: dict[str, Any], d: str, bars: dict[str, Any]) -> None:
    keep: list[dict[str, Any]] = []
    for o in strat["pending"]:
        if o["signal_date"] >= d:
            keep.append(o)
            continue
        bar = _bar(bars, o["symbol"], d)
        if bar is None:
            o["wait_days"] = int(o.get("wait_days", 0)) + 1
            if o["wait_days"] >= 3:
                strat["cancelled_count"] = int(strat.get("cancelled_count", 0)) + 1
            else:
                keep.append(o)
            continue
        open_p = bar[0]
        low_p = bar[2]
        held = {p["symbol"] for p in strat["positions"]}
        limit = o.get("limit_price")
        if (
            open_p <= o["stop_loss"]
            or (open_p >= o["target"] and not limit)
            or len(strat["positions"]) >= MAX_POSITIONS
            or o["symbol"] in held
        ):
            strat["cancelled_count"] = int(strat.get("cancelled_count", 0)) + 1
            continue
        if limit:
            if open_p <= limit:
                fill_px = open_p
            elif low_p <= limit:
                fill_px = float(limit)
            else:
                o["wait_days"] = int(o.get("wait_days", 0)) + 1
                if o["wait_days"] >= 3:
                    strat["cancelled_count"] = int(strat.get("cancelled_count", 0)) + 1
                    strat["limit_unfilled_count"] = int(strat.get("limit_unfilled_count", 0)) + 1
                else:
                    keep.append(o)
                continue
        else:
            fill_px = open_p
        alloc = min(START_CAPITAL * POSITION_SIZE_PCT, strat["cash"])
        cost_ps = fill_px * (1.0 + _cost_side(o["symbol"]))
        qty = int(alloc // cost_ps)
        if qty < 1:
            strat["cancelled_count"] = int(strat.get("cancelled_count", 0)) + 1
            continue
        strat["cash"] -= qty * cost_ps
        strat["positions"].append({
            "id": f"pos-{uuid.uuid4().hex[:8]}",
            "symbol": o["symbol"],
            "sector": o.get("sector", ""),
            "signal_date": o["signal_date"],
            "entry_date": d,
            "entry_price": round(fill_px, 2),
            "cost_per_share": round(cost_ps, 4),
            "qty": qty,
            "stop_loss": o["stop_loss"],
            "target": o["target"],
            "max_hold": int(o.get("max_hold", DEFAULT_MAX_HOLD)),
            "days_held": 0,
            "last_price": round(fill_px, 2),
            "score": o.get("score"),
            "note": o.get("note", "") + (f" · {o['timing_note']}" if o.get("timing_note") else ""),
        })
    strat["pending"] = keep


def _check_exits(strat: dict[str, Any], d: str, bars: dict[str, Any]) -> None:
    still_open: list[dict[str, Any]] = []
    for p in strat["positions"]:
        bar = _bar(bars, p["symbol"], d)
        if bar is None:
            still_open.append(p)
            continue
        o, h, lo, c = bar
        p["days_held"] = int(p.get("days_held", 0)) + 1
        exit_px: Optional[float] = None
        reason = ""
        if lo <= p["stop_loss"]:
            exit_px = o if o < p["stop_loss"] else p["stop_loss"]
            reason = "Stop-Loss"
        elif h >= p["target"]:
            exit_px = o if o > p["target"] else p["target"]
            reason = "Target"
        elif p["days_held"] >= p["max_hold"]:
            exit_px = c
            reason = "Time Exit"

        if exit_px is None:
            p["last_price"] = round(c, 2)
            still_open.append(p)
            continue

        proceeds = p["qty"] * exit_px * (1.0 - _cost_side(p["symbol"]))
        invested = p["qty"] * p["cost_per_share"]
        pnl = proceeds - invested
        strat["cash"] += proceeds
        strat["closed"].append({
            **{k: p[k] for k in ("id", "symbol", "sector", "signal_date", "entry_date", "entry_price", "qty", "stop_loss", "target", "score", "note")},
            "exit_date": d,
            "exit_price": round(exit_px, 2),
            "reason": reason,
            "days_held": p["days_held"],
            "pnl": round(pnl, 2),
            "ret_pct": round((pnl / invested) * 100.0, 2) if invested > 0 else 0.0,
        })
    strat["positions"] = still_open


def _equity(strat: dict[str, Any]) -> float:
    return float(strat["cash"] + sum(p["qty"] * p["last_price"] for p in strat["positions"]))


def _update_ledger(state: dict[str, Any], d: str, bars: dict[str, Any]) -> None:
    for rec in state["ledger"]:
        if rec.get("final") or rec["signal_date"] >= d:
            continue
        bar = _bar(bars, rec["symbol"], d)
        if bar is None:
            continue
        o, _, _, c = bar
        if rec.get("entry_price") is None:
            rec["entry_price"] = round(o, 2)
            rec["entry_date"] = d
            rec["bars"] = 0
        rec["bars"] = int(rec.get("bars", 0)) + 1
        ret = (c / rec["entry_price"] - 1.0) * 100.0
        for hz in LEDGER_HORIZONS:
            if rec["bars"] == hz:
                rec["fwd"][str(hz)] = round(ret, 2)
        if rec["bars"] >= max(LEDGER_HORIZONS):
            rec["final"] = True


def _process_new_bars(state: dict[str, Any], bars: dict[str, Any], calendar: list[str]) -> list[str]:
    last = state["last_bar_date"]
    new_dates = [d for d in calendar if last is None or d > last]
    bench = state["benchmark"]
    for d in new_dates:
        for sid in STRATEGY_IDS:
            strat = state["strategies"][sid]
            _fill_pending(strat, d, bars)
            _check_exits(strat, d, bars)
            strat["equity_curve"].append({"date": d, "equity": round(_equity(strat), 2)})
        bbar = _bar(bars, BENCHMARK_SYMBOL, d)
        if bbar is not None:
            if not bench.get("units"):
                bench["units"] = START_CAPITAL * (1.0 - COST_PER_SIDE) / bbar[0]
                bench["start_price"] = round(bbar[0], 2)
            bench["equity_curve"].append({"date": d, "equity": round(bench["units"] * bbar[3], 2)})
        _update_ledger(state, d, bars)
        state["last_bar_date"] = d
    return new_dates


# ---------------------------------------------------------------------------
# Signal generation from live Artha engines
# ---------------------------------------------------------------------------

def _candidate(sym: str, price: float, score: float, sl: Any, tgt: Any, note: str, sector: str = "", max_hold: Optional[int] = None) -> dict[str, Any]:
    if max_hold is None:
        try:
            from .beast_evolution import get_execution_policy

            max_hold = int(get_execution_policy().get("default_max_hold") or DEFAULT_MAX_HOLD)
        except Exception:
            max_hold = DEFAULT_MAX_HOLD
    stop, target = _levels(float(price), sl, tgt)
    return {
        "symbol": sym.upper(),
        "ref_price": round(float(price), 2),
        "score": round(float(score), 1),
        "stop_loss": stop,
        "target": target,
        "note": note,
        "sector": sector,
        "max_hold": int(max_hold),
    }


def _build_candidates(signal_date: Optional[str] = None) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    from .fluid_dynamics import compute_fluid_dynamics
    from .lead_lag import compute_lead_lag_radar
    from .omni_ml import compute_omni_ml_predictions
    from .rl_bandit import build_bandit_candidates

    meta: dict[str, Any] = {}
    echo_data: Optional[dict[str, Any]] = None
    omni = compute_omni_ml_predictions(force_refresh=True)
    omni_items = omni.get("items") or []
    omni_map = {x["symbol"]: x for x in omni_items}
    meta["omni_as_of"] = (omni.get("summary") or {}).get("live_candle_as_of")

    try:
        fluid = compute_fluid_dynamics(force_refresh=True)
    except Exception as exc:
        logger.warning("Paper trading: fluid refresh failed: %s", exc)
        fluid = get_portfolio_state("fluid_dynamics_v1") or {}
    try:
        leadlag = compute_lead_lag_radar(force_refresh=True)
    except Exception as exc:
        logger.warning("Paper trading: lead-lag refresh failed: %s", exc)
        leadlag = get_portfolio_state("lead_lag_echo_v1") or {}
    try:
        from .global_echo import compute_global_echo

        echo_data = compute_global_echo(force_refresh=True)
    except Exception as exc:
        logger.warning("Paper trading: global echo refresh failed: %s", exc)

    cands: dict[str, list[dict[str, Any]]] = {sid: [] for sid in STRATEGY_IDS}

    # 1. Omni-ML
    for x in omni_items:
        if (
            x.get("action_verdict") in ("Strong Buy", "Accumulate", "Buy on Pullback")
            and float(x.get("omni_win_prob_pct") or 0) >= 55.0
            and int(x.get("engines_agreeing") or 0) >= 3
            and x.get("setup_type") != "Downtrend"
        ):
            cands["omni_ml"].append(_candidate(
                x["symbol"], x["price"], float(x.get("omni_ev_pct") or 0) * 10 + float(x["omni_win_prob_pct"]),
                x.get("stop_loss"), x.get("target_price"),
                f"Omni {x['omni_win_prob_pct']}% · {x.get('engines_agreeing')}/7 engines · {x['action_verdict']}",
                x.get("sector", ""),
            ))

    # 2. Fluid Dynamics
    for s in fluid.get("stocks") or []:
        if s.get("fluid_verdict") in ("Venturi Breakout", "Laminar Current") and float(s.get("fluid_score") or 0) >= 80.0:
            om = omni_map.get(s["symbol"], {})
            cands["fluid"].append(_candidate(
                s["symbol"], s["price"], float(s["fluid_score"]),
                om.get("stop_loss"), om.get("target_price"),
                f"{s['fluid_verdict']} · Fluid {s['fluid_score']:.0f} · Pe {s['peclet']:+.2f} · Re {s['reynolds']}",
                s.get("sector", ""),
            ))

    # 3. Lead-Lag Echo (short holds)
    seen: set[str] = set()
    for e in leadlag.get("live_dominoes") or []:
        fol = e["follower"]
        if not (e.get("unpriced_now") and e.get("oos_verified") and float(e.get("echo_score") or 0) >= 60.0) or fol in seen:
            continue
        seen.add(fol)
        px = float(e["follower_price"])
        cands["leadlag"].append(_candidate(
            fol, px, float(e["echo_score"]), px * 0.965, px * 1.045,
            f"{e['leader']} {e['leader_chg_1d_pct']:+.1f}% → +{e['best_lag_days']}d echo · {e['win_rate_pct']}% win · t={e['t_stat']}",
            e.get("follower_sector", ""),
            max_hold=min(6, int(e.get("best_lag_days") or 3) + 2),
        ))

    # 4. CFA Quality + Trend
    for x in omni_items:
        if (
            x.get("cfa_grade") in ("A", "A+")
            and float(x.get("omni_win_prob_pct") or 0) >= 50.0
            and x.get("setup_type") != "Downtrend"
            and float(x.get("rsi14") or 50) < 70.0
        ):
            cands["cfa_quality"].append(_candidate(
                x["symbol"], x["price"], float(x["omni_win_prob_pct"]) + (5.0 if x["cfa_grade"] == "A+" else 0.0),
                x.get("stop_loss"), x.get("target_price"),
                f"CFA {x['cfa_grade']} · Omni {x['omni_win_prob_pct']}% · {x.get('setup_type')}",
                x.get("sector", ""),
            ))

    for sid in ("omni_ml", "fluid", "leadlag", "cfa_quality"):
        cands[sid].sort(key=lambda c: c["score"], reverse=True)
    # A/B twin of Omni-ML: identical picks, entry timing decided at 09:00 from US + Asia pre-open
    cands["omni_global"] = [dict(c) for c in cands["omni_ml"]]

    # Price Equations (SDE) bot
    try:
        from .sde_lab import compute_sde_lab

        sde = compute_sde_lab(force_refresh=True)
        for s in sde.get("stocks") or []:
            if s["ev_std_pct"] >= 0.3 and not s.get("jump_risk"):
                px = float(s["price"])
                cands["sde"].append(_candidate(
                    s["symbol"], px, s["ev_std_pct"], px * 0.96, px * 1.05,
                    f"SDE EV {s['ev_std_pct']:+.2f}% · P(+5% before -4%) {s['p_up_std_pct']}% · vol {s['vol_now_pct']}%",
                    s.get("sector", ""),
                ))
        cands["sde"].sort(key=lambda c: c["score"], reverse=True)
    except Exception as exc:
        logger.warning("Paper trading: SDE lab failed: %s", exc)

    # 5. Consensus (picked by >= 2 strategies within their top 15)
    votes: dict[str, list[str]] = {}
    for sid in ("omni_ml", "fluid", "leadlag", "cfa_quality"):
        for c in cands[sid][:15]:
            votes.setdefault(c["symbol"], []).append(sid)
    for sym, sids in votes.items():
        if len(sids) < 2:
            continue
        base = next(c for c in cands[sids[0]] if c["symbol"] == sym)
        om = omni_map.get(sym, {})
        cands["consensus"].append(_candidate(
            sym, base["ref_price"], len(sids) * 25.0 + float(om.get("omni_win_prob_pct") or 0),
            om.get("stop_loss", base["stop_loss"]), om.get("target_price", base["target"]),
            f"Picked by {len(sids)} models: {', '.join(sids)}",
            base.get("sector", ""),
        ))
    cands["consensus"].sort(key=lambda c: c["score"], reverse=True)

    # 6. Investment Committee (Chair-approved buys)
    try:
        from .committee import run_committee_review

        review = run_committee_review(force_refresh=True, record_votes=True)
        for r in (review.get("new_ideas") or []) + (review.get("holdings") or []):
            if r["verdict"] in ("Approve Buy", "Add More") and r.get("price"):
                cands["committee"].append(_candidate(
                    r["symbol"], r["price"], r["composite"], r.get("stop_loss"), r.get("target_price"),
                    f"Committee {r['verdict']} · composite {r['composite']:.0f}" + (f" · {r['dissent'][0]}" if r.get("dissent") else ""),
                    r.get("sector", ""),
                ))
        cands["committee"].sort(key=lambda c: c["score"], reverse=True)
    except Exception as exc:
        logger.warning("Paper trading: committee review failed: %s", exc)

    # 9. Volume 3D Pulse bot (short 3-session holds)
    try:
        from .volume_pulse import compute_volume_pulse

        vp = compute_volume_pulse(force_refresh=True)
        for s in vp.get("stocks") or []:
            if s.get("signal") == "Bullish 3D Pulse":
                cands["vol_pulse_3d"].append(_candidate(
                    s["symbol"], s["price"],
                    float(s["p_up_1_5_pct"]) + float(s["pred_3d_mid_pct"]) * 6.0,
                    s.get("stop_3d"), s.get("target_3d"),
                    f"3D Pulse {s['pred_3d_mid_pct']:+.1f}% (P+1.5% {s['p_up_1_5_pct']}%) · {s['footprint']} · RVOL {s['rvol_1d']}x",
                    s.get("sector", ""),
                    max_hold=3,
                ))
        cands["vol_pulse_3d"].sort(key=lambda c: c["score"], reverse=True)
    except Exception as exc:
        logger.warning("Paper trading: Volume 3D Pulse failed: %s", exc)

    # 10. Neural Pattern Net (PyTorch 1D-CNN + Temporal Attention, 10-session holds)
    try:
        from .neural_net import compute_neural_pattern_net

        nn_res = compute_neural_pattern_net(force_refresh=False)
        for s in nn_res.get("stocks") or []:
            if s.get("signal") == "Neural Buy":
                cands["neural_cnn"].append(_candidate(
                    s["symbol"], s["price"],
                    float(s["neural_win_prob_pct"]) + float(s["expected_10d_pct"]) * 2.5,
                    s.get("stop_loss"), s.get("target_price"),
                    f"Neural 1D-CNN {s['neural_win_prob_pct']}% (10D {s['expected_10d_pct']:+.1f}%) · {s['pattern']} · {s['attention_focus']}",
                    s.get("sector", ""),
                    max_hold=10,
                ))
        cands["neural_cnn"].sort(key=lambda c: c["score"], reverse=True)
    except Exception as exc:
        logger.warning("Paper trading: Neural Pattern Net failed: %s", exc)

    # 11. Genetic Algorithm Evolved Apex Genome (Bot #12, evolved ATR stop/target/hold DNA)
    try:
        from .genetic_algo import run_genetic_evolution

        ga_res = run_genetic_evolution(force_refresh=False)
        for s in ga_res.get("stocks") or []:
            if s.get("signal") in ("GA Strong Buy", "GA Buy"):
                drv = ", ".join(s.get("top_drivers") or [])
                cands["ga_alpha"].append(_candidate(
                    s["symbol"], s["price"],
                    float(s["ga_score"]),
                    s.get("stop_loss"), s.get("target_price"),
                    f"GA Genome v{ga_res.get('champion_version', 1)} ({s['ga_score']:.0f}/100 · {s['signal']}) · {drv}",
                    s.get("sector", ""),
                    max_hold=int(s.get("max_hold_days") or 12),
                ))
        cands["ga_alpha"].sort(key=lambda c: c["score"], reverse=True)
    except Exception as exc:
        logger.warning("Paper trading: Genetic Alpha failed: %s", exc)

    # 12. Artha Unified Signal (Bot #13) — evidence-weighted fusion of every engine above
    try:
        from .unified_signal import compute_unified_signal

        aus_res = compute_unified_signal(force_refresh=True)
        for s in aus_res.get("stocks") or []:
            if s.get("action") in ("Strong Buy", "Buy") and s.get("price"):
                drv = ", ".join(f"{c['label']} {c['points']:+.0f}" for c in (s.get("contributions") or [])[:2])
                cands["unified"].append(_candidate(
                    s["symbol"], s["price"],
                    float(s["aus"]) + float(s["conviction"]) * 10.0,
                    s.get("stop_loss"), s.get("target"),
                    f"AUS {s['aus']:.0f} · {s['action']} · conv {s['conviction']:.2f} · {drv}",
                    s.get("sector", ""),
                    max_hold=12,
                ))
        cands["unified"].sort(key=lambda c: c["score"], reverse=True)
    except Exception as exc:
        logger.warning("Paper trading: Unified Signal failed: %s", exc)

    # 13. Weekly 3-Slot Swing Rotator (Bot #14) — mechanical 5-10% target / -3.5% stop
    try:
        from .weekly_rotator import compute_weekly_rotator

        rot_res = compute_weekly_rotator(force_refresh=True)
        for s in rot_res.get("slots") or []:
            if s.get("slot_status") == "ACTIVE" and s.get("price"):
                cands["weekly_rotator"].append(_candidate(
                    s["symbol"], s["price"],
                    float(s.get("rotator_score") or s.get("aus") or 75.0),
                    s.get("stop_loss"), s.get("target_2"),
                    f"Slot #{s['slot']} · AUS {s['aus']:.0f} · RSI {s['rsi14']:.0f} · T1 ₹{s['target_1']} / T2 ₹{s['target_2']}",
                    s.get("sector", ""),
                    max_hold=20,
                ))
        cands["weekly_rotator"].sort(key=lambda c: c["score"], reverse=True)
    except Exception as exc:
        logger.warning("Paper trading: Weekly 3-Slot Rotator failed: %s", exc)

    # 14. RL Contextual Bandit Meta-Allocator (LinUCB over all base arms)
    try:
        s_date = signal_date or _signal_session_date()
        rl_cands, rl_meta = build_bandit_candidates(cands, s_date, fluid_data=fluid, global_echo_data=echo_data)
        cands["rl_bandit"] = rl_cands
        meta["rl_bandit"] = {"context": rl_meta.get("context", {}).get("label"), "top_arms": rl_meta.get("top_arms")}
    except Exception as exc:
        logger.warning("Paper trading: RL contextual bandit failed: %s", exc)

    meta["counts"] = {sid: len(v) for sid, v in cands.items()}
    return cands, meta


def _queue_orders(state: dict[str, Any], cands: dict[str, list[dict[str, Any]]], signal_date: str) -> dict[str, int]:
    queued: dict[str, int] = {}
    try:
        from .model_universe import liquidity_check
    except Exception:
        liquidity_check = None  # type: ignore[assignment]
    illiquid_skipped: dict[str, int] = {}
    for sid in STRATEGY_IDS:
        strat = state["strategies"][sid]
        busy = {p["symbol"] for p in strat["positions"]} | {o["symbol"] for o in strat["pending"]}
        slots = max(0, MAX_POSITIONS - len(strat["positions"]) - len(strat["pending"]))
        n_new = 0
        for c in cands.get(sid, []):
            if n_new >= min(MAX_NEW_PER_DAY, slots):
                break
            if c["symbol"] in busy:
                continue
            if liquidity_check is not None and not liquidity_check(c["symbol"])[0]:
                # Still graded in the Signal Ledger below, but never traded: median turnover < Rs 10 Cr/day
                illiquid_skipped[sid] = illiquid_skipped.get(sid, 0) + 1
                continue
            strat["pending"].append({
                **c,
                "id": f"ord-{uuid.uuid4().hex[:8]}",
                "signal_date": signal_date,
                "wait_days": 0,
                **({"entry_rule": "global_timing", "timing_applied": False} if sid == "omni_global" else {}),
            })
            busy.add(c["symbol"])
            n_new += 1
        queued[sid] = n_new

        for rank, c in enumerate(cands.get(sid, [])[:LEDGER_TOP_N], start=1):
            state["ledger"].append({
                "id": f"sig-{uuid.uuid4().hex[:8]}",
                "strategy": sid,
                "signal_date": signal_date,
                "symbol": c["symbol"],
                "rank": rank,
                "score": c["score"],
                "ref_price": c["ref_price"],
                "note": c["note"],
                "entry_date": None,
                "entry_price": None,
                "bars": 0,
                "fwd": {},
                "final": False,
            })
    if len(state["ledger"]) > LEDGER_CAP:
        state["ledger"] = state["ledger"][-LEDGER_CAP:]
    if illiquid_skipped:
        queued["_illiquid_skipped"] = sum(illiquid_skipped.values())
    return queued


# ---------------------------------------------------------------------------
# Cycle orchestration + scheduler
# ---------------------------------------------------------------------------

GAP_CHASE_THRESHOLD_PCT = 0.8
GAP_LIMIT_BUFFER = 0.002


def _apply_global_timing(state: dict[str, Any], echo: dict[str, Any], today: str) -> dict[str, Any]:
    """Decide entry style for the Global Timing bot BEFORE the open (stored, so no look-ahead).
    Evidence (2y, ~80k stock-days): gap-ups of 0.7-2% faded on average (-0.16% open->close, 44% closed
    above open) while big gap-downs recovered (+1.18%, 66%). So: predicted gap-up >= 0.8% on a stock
    where the model is reliable -> limit near the prior close instead of buying the open."""
    strat = state["strategies"].get("omni_global")
    if not strat:
        return {"orders": 0}
    try:
        from .beast_evolution import get_execution_policy

        gap_thresh = float(get_execution_policy().get("gap_chase_threshold_pct") or GAP_CHASE_THRESHOLD_PCT)
    except Exception:
        gap_thresh = GAP_CHASE_THRESHOLD_PCT
    rows = {r["symbol"]: r for r in echo.get("all_stocks") or []}
    limited = market = 0
    for o in strat["pending"]:
        if o.get("entry_rule") != "global_timing" or o.get("timing_applied") or o["signal_date"] >= today:
            continue
        r = rows.get(o["symbol"])
        pred = float(r["predicted_gap_pct"]) if r else None
        reliable = bool(r and (r.get("oos_sign_hit_pct") or 0) >= 58.0)
        o["predicted_gap_pct"] = pred
        o["timing_mode"] = echo.get("mode")
        if pred is not None and reliable and pred >= gap_thresh:
            o["limit_price"] = round(o["ref_price"] * (1.0 + GAP_LIMIT_BUFFER), 2)
            o["timing_note"] = f"pre-open forecast {pred:+.1f}% gap → limit ₹{o['limit_price']} (no chase)"
            limited += 1
        else:
            o["timing_note"] = f"pre-open forecast {pred:+.1f}% → buy at open" if pred is not None else "no forecast → buy at open"
            market += 1
        o["timing_applied"] = True
    return {"orders": limited + market, "limit_orders": limited, "market_orders": market}


def _has_internet(timeout: float = 3.0) -> bool:
    """Fast connectivity check so wake-from-sleep without Wi-Fi waits instead of failing."""
    for host, port in (("query1.finance.yahoo.com", 443), ("1.1.1.1", 443)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------

class PaperTradingScheduler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self.status: dict[str, Any] = {
            "running": False,
            "stage": "idle",
            "trigger": None,
            "started_at": None,
            "finished_at": None,
            "error": None,
            "last_result": None,
            "auto_enabled": True,
            "network_online": True,
            "pending_catchup": False,
        }

    # -- scheduling ---------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, daemon=True, name="paper-trading-scheduler")
        self._thread.start()

    def _loop(self) -> None:
        time.sleep(10)
        while True:
            try:
                if self.status.get("auto_enabled", True):
                    need_pre = self._needs_preopen()
                    need_post = self.should_run()
                    self.status["pending_catchup"] = bool(need_pre or need_post)
                    if need_pre or need_post:
                        if not _has_internet():
                            self.status["network_online"] = False
                            self.status["stage"] = "waiting_for_network"
                            logger.info("Autopilot catch-up pending; waiting for internet connection...")
                        else:
                            self.status["network_online"] = True
                            if self.status.get("stage") == "waiting_for_network":
                                self.status["stage"] = "idle"
                            if need_pre:
                                self.maybe_run_preopen()
                            if self.should_run():
                                now = _now_ist()
                                is_catchup = now.weekday() < 5 and (9 * 60) <= (now.hour * 60 + now.minute) < (15 * 60 + 45)
                                self.run_cycle(trigger="catchup" if is_catchup else "auto")
                            self.status["pending_catchup"] = False
            except Exception as exc:
                logger.exception("Paper trading scheduler error: %s", exc)
            time.sleep(60)

    def _needs_preopen(self) -> bool:
        now = _now_ist()
        if now.weekday() >= 5:
            return False
        minutes = now.hour * 60 + now.minute
        # Run on time (08:50-09:14 IST) OR catch up anytime during the trading day if laptop was asleep at 09:00
        if not (8 * 60 + 50 <= minutes < 15 * 60 + 30):
            return False
        st = _load_state()
        return not (st and st.get("preopen_date") == now.date().isoformat())

    # -- 09:00 IST pre-open (with missed-wake catch-up): US + Asia forecast & global-timed entries --
    def maybe_run_preopen(self, force: bool = False) -> dict[str, Any]:
        now = _now_ist()
        minutes = now.hour * 60 + now.minute
        st = _load_state()
        is_catchup = False
        if not force:
            if now.weekday() >= 5 or not (8 * 60 + 50 <= minutes < 15 * 60 + 30):
                return {"skipped": "outside weekday pre-open / catch-up window (08:50-15:30 IST)"}
            if st and st.get("preopen_date") == now.date().isoformat():
                return {"skipped": "already ran today"}
            is_catchup = minutes >= 9 * 60 + 15
        if not _has_internet():
            return {"skipped": "offline; will retry when network returns"}
        if not self._lock.acquire(blocking=False):
            return {"skipped": "cycle running"}
        try:
            from .global_echo import compute_global_echo

            echo = compute_global_echo(force_refresh=True)
            st = _load_state()
            if st is None:
                return {"skipped": "arena not initialised"}
            # Preserve strict zero-look-ahead: only rewrite entry limits if market hasn't opened yet (or forced)
            if not is_catchup or force:
                applied = _apply_global_timing(st, echo, now.date().isoformat())
            else:
                applied = {"orders": 0, "note": "catch-up after 09:15 IST open — refreshed Global Echo without retroactive order edits"}
            st["preopen_date"] = now.date().isoformat()
            entry = {
                "trigger": "preopen_catchup" if is_catchup else "preopen",
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "echo_mode": echo.get("mode"),
                "asia_markets_in": echo.get("asia_markets_in"),
                "global_timing": applied,
            }
            st["cycle_log"] = ([entry] + list(st.get("cycle_log") or []))[:40]
            save_portfolio_state(STATE_KEY, st)
            self.status["last_preopen"] = entry
            return entry
        except Exception as exc:
            logger.exception("Pre-open run failed: %s", exc)
            return {"error": str(exc)}
        finally:
            self._lock.release()

    def should_run(self) -> bool:
        st = _load_state()
        now = _now_ist()
        if st is None:
            return True
        target = _latest_completed_nse_date(now)
        # Catch up immediately on wake/boot whenever any completed NSE close was missed!
        return (st.get("last_cycle_ist_date") or "") < target

    def next_run_hint(self) -> str:
        now = _now_ist()
        st = _load_state()
        minutes = now.hour * 60 + now.minute
        target = _latest_completed_nse_date(now)
        if st and (st.get("last_cycle_ist_date") or "") >= target:
            if now.weekday() < 5 and minutes < 15 * 60 + 45:
                return f"Today {now.strftime('%d %b')} 15:45 IST"
            nxt = now + timedelta(days=1)
            while nxt.weekday() >= 5:
                nxt += timedelta(days=1)
            return f"{nxt.strftime('%a %d %b')} 15:45 IST"
        if not self.status.get("network_online", True):
            return "Queued — waiting for internet"
        return "Catch-up within 1 min"

    # -- cycle --------------------------------------------------------------
    def trigger_async(self, trigger: str = "manual") -> dict[str, Any]:
        if self.status["running"]:
            return {"started": False, "status": self.status}
        threading.Thread(target=self.run_cycle, kwargs={"trigger": trigger}, daemon=True).start()
        time.sleep(0.2)
        return {"started": True, "status": self.status}

    def _stage(self, stage: str) -> None:
        self.status["stage"] = stage

    def run_cycle(self, trigger: str = "manual") -> dict[str, Any]:
        if not self._lock.acquire(blocking=False):
            return {"skipped": True, "reason": "cycle already running"}
        t0 = time.time()
        self.status.update({
            "running": True,
            "stage": "loading",
            "trigger": trigger,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "error": None,
        })
        result: dict[str, Any] = {"trigger": trigger}
        try:
            state = _load_state() or _new_state()

            # 1. Daily bars for everything we need to evaluate
            self._stage("bars")
            syms = {BENCHMARK_SYMBOL}
            for sid in STRATEGY_IDS:
                strat = state["strategies"][sid]
                syms |= {p["symbol"] for p in strat["positions"]}
                syms |= {o["symbol"] for o in strat["pending"]}
            syms |= {r["symbol"] for r in state["ledger"] if not r.get("final")}
            bars = fetch_daily_bars(sorted(syms), period="3mo")
            bdf = bars.get(BENCHMARK_SYMBOL)
            target_nse_date = _latest_completed_nse_date(_now_ist())
            # Filter strictly to completed NSE sessions so mid-day wake catch-up NEVER reads a partial intraday bar
            calendar = [str(ix.date()) for ix in bdf.index if str(ix.date()) <= target_nse_date] if bdf is not None else []
            latest = calendar[-1] if calendar else None
            if not latest:
                raise RuntimeError("No market bars fetched (likely offline) — will retry when laptop reconnects.")

            # 2. Process new sessions (or initialise the arena on first run)
            self._stage("process_bars")
            if state["last_bar_date"] is None:
                if latest:
                    state["last_bar_date"] = latest
                    state["start_date"] = latest
                    for sid in STRATEGY_IDS:
                        state["strategies"][sid]["equity_curve"] = [{"date": latest, "equity": START_CAPITAL}]
                    state["benchmark"]["equity_curve"] = [{"date": latest, "equity": START_CAPITAL}]
                processed: list[str] = []
            else:
                processed = _process_new_bars(state, bars, calendar)
            result["sessions_processed"] = processed

            # 2b. RL Bandit reward update from newly completed bars (before picking next session's orders)
            try:
                from .rl_bandit import update_bandit_from_paper_state

                result["rl_bandit_update"] = update_bandit_from_paper_state(state)
            except Exception as exc:
                logger.warning("Paper trading: RL bandit update failed: %s", exc)

            # 3. New signals once per real-time session (never fillable at a past open)
            self._stage("signals")
            sig_date = _signal_session_date()
            if latest and (state["last_signal_date"] is None or sig_date > state["last_signal_date"]):
                cands, meta = _build_candidates(signal_date=sig_date)
                result["orders_queued"] = _queue_orders(state, cands, sig_date)
                result["candidate_counts"] = meta.get("counts")
                result["signal_date"] = sig_date
                state["last_signal_date"] = sig_date
            else:
                result["orders_queued"] = {}

            # 4. Self-learning feedback loop
            self._stage("feedback")
            try:
                result["labeling"] = label_matured_snapshots()
                fit = fit_adaptive_weights()
                result["learning_status"] = fit.get("status")
                from .committee import grade_committee_votes

                result["committee_grading"] = grade_committee_votes()
                from .committee import auto_generate_ai_memos

                result["ai_memos"] = auto_generate_ai_memos(limit=12)
                from .goal_tracker import update_goal_tracker

                result["goal_tracker"] = update_goal_tracker()
                try:
                    from .living_exchange import compute_living_exchange

                    le = compute_living_exchange(force_refresh=True)
                    result["living_exchange_sessions"] = le.get("sessions")
                except Exception as le_exc:
                    logger.warning("Living exchange daily memory refresh skipped: %s", le_exc)
                from .evolution_engine import run_evolution_cycle

                try:
                    from .unified_signal import log_and_grade_unified

                    result["unified_signal"] = log_and_grade_unified()
                except Exception as aus_exc:
                    logger.warning("Unified Signal ledger/grading skipped: %s", aus_exc)

                evo_rep = run_evolution_cycle(paper_state=state, force_layer1=False, trigger="daily")
                result["evolution"] = {
                    "generation": evo_rep.get("generation"),
                    "loops_active": evo_rep.get("loops_active"),
                }
            except Exception as exc:
                logger.warning("Model feedback step failed: %s", exc)
                result["feedback_error"] = str(exc)

            now_utc = datetime.now(timezone.utc).isoformat()
            state["last_cycle_at"] = now_utc
            state["last_cycle_ist_date"] = _latest_completed_nse_date(_now_ist())
            result["elapsed_seconds"] = round(time.time() - t0, 1)
            result["finished_at"] = now_utc
            result["market_date"] = latest
            state["cycle_log"] = ([result] + list(state.get("cycle_log") or []))[:40]
            save_portfolio_state(STATE_KEY, state)

            self.status["last_result"] = result
            return result
        except Exception as exc:
            logger.exception("Paper trading cycle failed: %s", exc)
            self.status["error"] = str(exc)
            return {"error": str(exc)}
        finally:
            self.status["running"] = False
            self.status["stage"] = "idle"
            self.status["finished_at"] = datetime.now(timezone.utc).isoformat()
            self._lock.release()

    def reset(self) -> dict[str, Any]:
        with self._lock:
            save_portfolio_state(STATE_KEY, _new_state())
            from .rl_bandit import BANDIT_STATE_KEY, _new_bandit_state

            save_portfolio_state(BANDIT_STATE_KEY, _new_bandit_state())
        return {"reset": True}


paper_scheduler = PaperTradingScheduler()


# ---------------------------------------------------------------------------
# Dashboard / scorecard
# ---------------------------------------------------------------------------

def _max_drawdown(curve: list[dict[str, Any]]) -> float:
    peak = -1.0
    mdd = 0.0
    for pt in curve:
        eq = float(pt["equity"])
        peak = max(peak, eq)
        if peak > 0:
            mdd = min(mdd, (eq / peak - 1.0) * 100.0)
    return round(mdd, 2)


def _sharpe(curve: list[dict[str, Any]]) -> Optional[float]:
    if len(curve) < 15:
        return None
    eq = np.array([float(p["equity"]) for p in curve])
    r = np.diff(eq) / eq[:-1]
    if np.std(r) <= 0:
        return None
    return round(float(np.mean(r) / np.std(r, ddof=1) * math.sqrt(252)), 2)


def _ledger_stats(ledger: list[dict[str, Any]], sid: str) -> dict[str, Any]:
    recs = [r for r in ledger if r["strategy"] == sid]
    out: dict[str, Any] = {"signals": len(recs), "filled": sum(1 for r in recs if r.get("entry_price") is not None)}
    for hz in LEDGER_HORIZONS:
        vals = [r["fwd"][str(hz)] for r in recs if str(hz) in r["fwd"]]
        out[f"n_{hz}d"] = len(vals)
        out[f"avg_{hz}d"] = round(float(np.mean(vals)), 2) if vals else None
        out[f"hit_{hz}d"] = round(float(np.mean([v > 0 for v in vals])) * 100.0, 1) if vals else None
    return out


def get_paper_dashboard() -> dict[str, Any]:
    state = _load_state()
    sched = {**paper_scheduler.status, "next_run": paper_scheduler.next_run_hint()}
    if state is None:
        return {"initialized": False, "scheduler": sched, "feedback": get_model_feedback_report()}

    bench = state["benchmark"]
    bench_curve = bench.get("equity_curve") or []
    bench_eq = float(bench_curve[-1]["equity"]) if bench_curve else START_CAPITAL
    bench_ret = round((bench_eq / START_CAPITAL - 1.0) * 100.0, 2)

    strategies_out = []
    for d in STRATEGY_DEFS:
        s = state["strategies"][d["id"]]
        closed = s["closed"]
        wins = [t for t in closed if t["pnl"] > 0]
        losses = [t for t in closed if t["pnl"] <= 0]
        gp = sum(t["pnl"] for t in wins)
        gl = -sum(t["pnl"] for t in losses)
        eq = _equity(s)
        unreal = sum(p["qty"] * (p["last_price"] - p["cost_per_share"]) for p in s["positions"])
        total_ret = round((eq / START_CAPITAL - 1.0) * 100.0, 2)
        strategies_out.append({
            "id": d["id"],
            "name": d["name"],
            "description": d["description"],
            "equity": round(eq, 2),
            "cash": round(s["cash"], 2),
            "total_return_pct": total_ret,
            "alpha_vs_nifty_pct": round(total_ret - bench_ret, 2),
            "realized_pnl": round(sum(t["pnl"] for t in closed), 2),
            "unrealized_pnl": round(unreal, 2),
            "trades_closed": len(closed),
            "win_rate_pct": round(len(wins) / len(closed) * 100.0, 1) if closed else None,
            "avg_trade_ret_pct": round(float(np.mean([t["ret_pct"] for t in closed])), 2) if closed else None,
            "profit_factor": round(gp / gl, 2) if gl > 0 else (None if not closed else 99.0),
            "max_drawdown_pct": _max_drawdown(s["equity_curve"]),
            "sharpe": _sharpe(s["equity_curve"]),
            "open_positions": len(s["positions"]),
            "pending_orders": len(s["pending"]),
            "cancelled_orders": int(s.get("cancelled_count", 0)),
            "exit_reasons": {r: sum(1 for t in closed if t["reason"] == r) for r in ("Target", "Stop-Loss", "Time Exit")},
            "signal_quality": _ledger_stats(state["ledger"], d["id"]),
            "equity_curve": s["equity_curve"][-260:],
        })

    # Leader: highest equity once there is real activity; before that, best early signal quality
    active = [x for x in strategies_out if x["trades_closed"] > 0 or x["open_positions"] > 0]
    if active:
        leader = max(active, key=lambda x: x["total_return_pct"])
        leader_basis = "Highest paper equity"
    else:
        scored = [x for x in strategies_out if x["signal_quality"].get("avg_5d") is not None]
        leader = max(scored, key=lambda x: x["signal_quality"]["avg_5d"]) if scored else None
        leader_basis = "Best +5D signal return" if leader else None

    positions = []
    pending = []
    closed_recent = []
    for d in STRATEGY_DEFS:
        s = state["strategies"][d["id"]]
        for p in s["positions"]:
            positions.append({
                "strategy": d["id"],
                "strategy_name": d["name"],
                **{k: p[k] for k in ("symbol", "sector", "entry_date", "entry_price", "qty", "stop_loss", "target", "days_held", "max_hold", "last_price", "note")},
                "unrealized_pct": round((p["last_price"] / p["cost_per_share"] - 1.0) * 100.0, 2),
                "unrealized_pnl": round(p["qty"] * (p["last_price"] - p["cost_per_share"]), 2),
            })
        for o in s["pending"]:
            pending.append({
                "strategy": d["id"],
                "strategy_name": d["name"],
                **{k: o.get(k) for k in ("symbol", "signal_date", "ref_price", "stop_loss", "target", "score", "note", "max_hold", "limit_price", "timing_note")},
            })
        for t in s["closed"]:
            closed_recent.append({"strategy": d["id"], "strategy_name": d["name"], **t})
    closed_recent.sort(key=lambda t: (t["exit_date"], t["symbol"]), reverse=True)

    return {
        "initialized": True,
        "start_date": state.get("start_date"),
        "start_capital": START_CAPITAL,
        "last_bar_date": state.get("last_bar_date"),
        "last_signal_date": state.get("last_signal_date"),
        "last_cycle_at": state.get("last_cycle_at"),
        "sessions_live": max(0, len(bench_curve) - 1),
        "rules": {
            "position_size_pct": POSITION_SIZE_PCT * 100,
            "max_positions": MAX_POSITIONS,
            "max_new_per_day": MAX_NEW_PER_DAY,
            "cost_round_trip_pct": COST_PER_SIDE * 200,
            "cost_model": "Large 0.25% / Mid 0.30% / Small 0.40% / Micro 0.50% round trip",
            "liquidity_floor_cr": 10.0,
            "fill": "Next session open",
            "default_max_hold": DEFAULT_MAX_HOLD,
        },
        "scheduler": sched,
        "benchmark": {
            "symbol": BENCHMARK_SYMBOL,
            "equity": round(bench_eq, 2),
            "total_return_pct": bench_ret,
            "max_drawdown_pct": _max_drawdown(bench_curve),
            "equity_curve": bench_curve[-260:],
        },
        "leader": {"id": leader["id"], "name": leader["name"], "basis": leader_basis} if leader else None,
        "strategies": strategies_out,
        "positions": positions,
        "pending": pending,
        "closed_recent": closed_recent[:60],
        "cycle_log": (state.get("cycle_log") or [])[:12],
        "feedback": get_model_feedback_report(),
        "rl_bandit": _safe_bandit_report(state),
        "evolution": _safe_evolution_report(),
        "beast": _safe_beast_report(),
    }


def _safe_bandit_report(state: dict[str, Any]) -> Optional[dict[str, Any]]:
    try:
        from .rl_bandit import get_rl_bandit_report

        return get_rl_bandit_report(state)
    except Exception as exc:
        logger.warning("RL bandit report failed: %s", exc)
        return None


def _safe_evolution_report() -> Optional[dict[str, Any]]:
    try:
        from .evolution_engine import get_evolution_report

        return get_evolution_report()
    except Exception as exc:
        logger.warning("Evolution report failed: %s", exc)
        return None


def _safe_beast_report() -> Optional[dict[str, Any]]:
    try:
        from .beast_evolution import get_beast_report

        return get_beast_report(run_mutations=False)
    except Exception as exc:
        logger.warning("Beast report failed: %s", exc)
        return None
