"""Artha Investment Committee — four analyst agents debate every candidate, a Chair decides.

Agents (deterministic, evidence-based, fully explainable — each cites the Artha data it used):
  * Bull Analyst      : trend, Omni-ML odds, Fluid flow, smart money, lead-lag & overnight echoes, growth
  * Bear Analyst      : overbought / downtrend, valuation stretch, earnings decay, turbulence, gap risk
  * CFA Analyst       : grade, Piotroski, margin of safety, ROE, accrual quality, interest cover
  * Risk Manager      : stop distance, volatility regime, liquidity drag, sector overweight, concentration

Chair: weighted composite + veto rules -> verdict (new ideas: Approve Buy / Starter / Watchlist / Reject;
holdings: Add More / Hold / Trim / Exit), dissent notes, a one-page memo and position size.

Every vote is logged and later graded on realized +5 / +10 session returns from the next open, so the
UI can show which agent's instinct is actually right. The Chair also trades as bot #6 in the arena.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd

from .cache import get_cached_fundamental, get_portfolio_state, save_portfolio_state
from .dark_horses import YOUNG_NICHE_RADAR
from .model_feedback import fetch_daily_bars, realtime_session_date

logger = logging.getLogger(__name__)

COMMITTEE_CACHE_KEY = "committee_review_v1"
VOTES_KEY = "committee_votes_v1"
VOTES_CAP = 25000
COMMITTEE_TTL_SEC = 1800

NEW_VERDICTS = ["Approve Buy", "Starter Position", "Watchlist", "Reject"]
HOLD_VERDICTS = ["Add More", "Hold", "Trim", "Exit"]


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return float(max(lo, min(hi, v)))


def _f(v: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        if v is None:
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# The four agents
# ---------------------------------------------------------------------------

def _bull(ctx: dict[str, Any]) -> dict[str, Any]:
    om, fl, fund = ctx["om"], ctx["fl"], ctx["fund"]
    s = 50.0
    pts: list[str] = []
    prob = _f(om.get("omni_win_prob_pct"), 45.0) or 45.0
    s += (prob - 50.0) * 0.8
    if prob >= 58:
        pts.append(f"Omni-ML gives {prob:.0f}% odds with {om.get('engines_agreeing', 0)}/7 engines agreeing")
    setup = om.get("setup_type") or ""
    if setup in ("Breakout Base", "Momentum Trend", "Support Pullback"):
        s += 10
        pts.append(f"Constructive chart: {setup}")
    if fl:
        if fl.get("fluid_verdict") == "Venturi Breakout":
            s += 10
            pts.append(f"Fluid Venturi breakout (score {fl.get('fluid_score', 0):.0f})")
        elif fl.get("fluid_verdict") == "Laminar Current":
            s += 8
            pts.append(f"Smooth laminar up-current (Pe {fl.get('peclet', 0):+.2f})")
        elif _f(fl.get("peclet"), 0) >= 0.85:
            s += 5
            pts.append(f"Strong institutional drift (Pe {fl.get('peclet'):+.2f})")
    sm_delta = _f((om.get("waterfall") or {}).get("smart_money_delta_pct"), 0) or 0
    if sm_delta >= 0.5:
        s += 6
        pts.append("Smart money (FII/MF/orders) is accumulating")
    if ctx["echo_edges"]:
        e = ctx["echo_edges"][0]
        s += 6
        pts.append(f"Unpriced lead–lag echo from {e['leader']} ({e['win_rate_pct']}% historical win)")
    gap = _f((ctx["echo"] or {}).get("predicted_gap_pct"))
    if gap is not None and gap >= 0.5:
        s += 4
        pts.append(f"Overnight global cues imply a {gap:+.1f}% open")
    sde = ctx.get("sde") or {}
    if (_f(sde.get("p_up_std_pct"), 0) or 0) >= 52:
        s += 4
        pts.append(f"Price equation: {sde['p_up_std_pct']:.0f}% odds of +5% before -4% (base ~44%)")
    vp = ctx.get("vol_pulse") or {}
    if vp:
        if vp.get("signal") == "Bullish 3D Pulse":
            s += 5
            pts.append(f"Volume 3D Pulse: {vp['pred_3d_mid_pct']:+.1f}% expected in 3d (P+1.5% {vp['p_up_1_5_pct']}%, {vp['rvol_1d']}x vol)")
        if vp.get("footprint") in ("Breakout Surge", "Dry-Up Pullback", "Stealth Accumulation"):
            s += 4
            pts.append(f"Volume footprint: {vp['footprint']} ({vp['rvol_1d']}x vol)")
    nn_row = ctx.get("neural") or {}
    if nn_row and nn_row.get("oos_gate_passed") and nn_row.get("signal") == "Neural Buy":
        s += 5
        pts.append(f"Neural 1D-CNN: {nn_row['neural_win_prob_pct']}% 10d alpha odds ({nn_row['pattern']})")
    rev = _f(fund.get("revenue_growth_pct"))
    eps = _f(fund.get("earnings_growth_pct"))
    if rev is not None and rev >= 20:
        s += 5
        pts.append(f"Revenue growing {rev:.0f}% YoY")
    if eps is not None and eps >= 25:
        s += 5
        pts.append(f"Earnings growing {eps:.0f}% YoY")
    s = _clamp(s)
    return {"agent": "bull", "label": "Bull Analyst", "score": round(s, 1), "stance": "bullish" if s >= 65 else ("neutral" if s >= 45 else "unconvinced"), "points": pts[:4]}


def _bear(ctx: dict[str, Any]) -> dict[str, Any]:
    """Devil's advocate. Graded (not on/off) concerns so every stock gets a real score, and it always
    names its strongest objections — even for the best ideas."""
    om, fl, fund, cfa = ctx["om"], ctx["fl"], ctx["fund"], ctx["cfa"]
    sde = ctx.get("sde") or {}
    s = 20.0
    concerns: list[tuple[float, str]] = []  # (weight, text)

    def add(w: float, text: str) -> None:
        nonlocal s
        if w > 0:
            s += w
            concerns.append((w, text))

    # 1. Stretched price
    rsi = _f(om.get("rsi14"), 50) or 50
    if rsi > 60:
        add(min(15.0, (rsi - 60) * 0.75), f"RSI {rsi:.0f} — {'overbought' if rsi >= 72 else 'getting stretched'}")
    dev = _f(sde.get("deviation_from_trend_pct"))
    if dev is not None and dev > 6:
        add(min(10.0, (dev - 6) * 0.8), f"{dev:.1f}% above its 50-day trend")

    # 2. Trend damage
    if om.get("setup_type") == "Downtrend":
        add(20.0, "Chart is in a downtrend")
    if "Weekly Bearish" in (om.get("key_signals") or []):
        add(10.0, "Weekly trend is bearish")
    if fl:
        if fl.get("fluid_verdict") == "Laminar Downtrend" or fl.get("stagnation_status") == "Free-Fall Slip":
            add(12.0, "Fluid engine: free-fall / laminar downtrend")
        elif fl.get("flow_regime") == "Turbulent Chop":
            add(6.0, f"Choppy, turbulent price action (Re {fl.get('reynolds')})")
        if (_f(fl.get("crash_thickening"), 1) or 1) >= 1.4:
            add(5.0, "Liquidity thins sharply on down days")
    if ctx.get("sector_outflow"):
        add(5.0, f"Money is flowing out of {ctx['sector']}")

    # 3. Valuation (relative to sector, plus absolute)
    pe = _f(fund.get("trailing_pe"))
    med = ctx.get("sector_median_pe")
    if pe is not None and pe > 0 and med:
        ratio = pe / med
        if ratio > 1.3:
            add(min(12.0, (ratio - 1.3) * 15), f"P/E {pe:.0f} is {ratio:.1f}x the sector median ({med:.0f})")
    if pe is not None and pe >= 70:
        add(6.0, f"Rich absolute valuation: {pe:.0f}x trailing P/E")
    mos = _f((cfa.get("valuation") or {}).get("margin_of_safety_pct"))
    if mos is not None and mos <= -100:
        add(8.0, f"Trades far above intrinsic value (MoS {mos:.0f}%)")
    elif mos is not None and mos <= -40:
        add(4.0, f"Above intrinsic value (MoS {mos:.0f}%)")

    # 4. Business momentum
    eps = _f(fund.get("earnings_growth_pct"))
    if eps is not None and eps < 0:
        add(10.0, f"Earnings shrinking {eps:.0f}% YoY")
    elif eps is not None and eps < 10:
        add(4.0, f"Earnings growth only {eps:.0f}% YoY")
    de = _f(fund.get("debt_to_equity"))
    if de is not None and de > 150 and not cfa.get("is_financial"):
        add(6.0, f"High leverage (D/E {de:.0f}%)")
    sm_delta = _f((om.get("waterfall") or {}).get("smart_money_delta_pct"), 0) or 0
    if sm_delta <= -0.5:
        add(6.0, "Institutions (FII/MF) are trimming")

    # 5. Odds & risk
    prob = _f(om.get("omni_win_prob_pct"), 45) or 45
    if prob < 45:
        add(10.0, f"Weak model odds ({prob:.0f}%)")
    elif prob < 50:
        add(4.0, f"Only middling model odds ({prob:.0f}%)")
    if (_f(sde.get("p_dn_std_pct"), 0) or 0) >= 52:
        add(5.0, f"Price equation: {sde['p_dn_std_pct']:.0f}% odds of -4% before +5%")
    vp = ctx.get("vol_pulse") or {}
    if vp:
        if vp.get("footprint") in ("Heavy Distribution", "Climax Exhaustion"):
            add(6.0, f"Volume warning: {vp['footprint']} ({vp['rvol_1d']}x vol)")
        elif vp.get("signal") == "Fade / Caution" and (_f(vp.get("pred_3d_mid_pct"), 0) or 0) <= -0.35:
            add(4.0, f"Volume 3D Pulse flags short-term fade ({vp['pred_3d_mid_pct']:+.1f}% in 3d)")
    nn_row = ctx.get("neural") or {}
    if nn_row and nn_row.get("oos_gate_passed") and nn_row.get("signal") == "Neural Caution":
        add(5.0, f"Neural 1D-CNN warns: {nn_row['pattern']} ({nn_row['neural_win_prob_pct']}% 10d alpha odds)")
    vol = _f(sde.get("vol_now_pct"))
    if vol is not None and vol >= 45:
        add(5.0, f"Very volatile right now ({vol:.0f}% annualised)")
    gap = _f((ctx["echo"] or {}).get("predicted_gap_pct"))
    if gap is not None and gap <= -0.8:
        add(6.0, f"Overnight global cues imply a {gap:+.1f}% gap-down")

    s = _clamp(s)
    concerns.sort(key=lambda c: -c[0])
    pts = [t for _, t in concerns[:4]]
    if not pts:
        # Devil's advocate: name the weakest spot even when nothing is alarming
        weakest = []
        if pe is not None and med:
            weakest.append(f"Valuation is the main thing to watch: P/E {pe:.0f} vs sector median {med:.0f}")
        if vol is not None:
            weakest.append(f"A normal 20-day swing at {vol:.0f}% volatility is about ±{vol / 100 * (20 / 252) ** 0.5 * 100:.1f}%")
        pts = (weakest or ["No material concerns found in the data"])[:2]
        pts.insert(0, "No red flags — devil's advocate notes:")
    stance = "bearish" if s >= 60 else ("cautious" if s >= 40 else "low concern")
    return {"agent": "bear", "label": "Bear Analyst", "score": round(s, 1), "stance": stance, "points": pts[:4]}


def _cfa_agent(ctx: dict[str, Any]) -> dict[str, Any]:
    fund, cfa = ctx["fund"], ctx["cfa"]
    grade = cfa.get("cfa_grade") or ctx["om"].get("cfa_grade")
    base = {"A+": 85.0, "A": 75.0, "B+": 62.0, "B": 52.0, "C": 35.0}.get(grade or "", None)
    pts: list[str] = []
    if base is None:
        fs = _f(fund.get("fundamental_score"), 55) or 55
        base = min(fs, 68.0)
        pts.append(f"No CFA forensic grade yet; fundamental score {fs:.0f} (capped until verified)")
    else:
        pts.append(f"CFA grade {grade}")
    s = base
    pio = _f((cfa.get("piotroski") or {}).get("score"))
    if pio is not None:
        if pio >= 8:
            s += 6
            pts.append(f"Piotroski {pio:.0f}/9 (strong balance-sheet trend)")
        elif pio <= 3:
            s -= 8
            pts.append(f"Piotroski only {pio:.0f}/9")
    mos = _f((cfa.get("valuation") or {}).get("margin_of_safety_pct"))
    if mos is not None and mos >= 15:
        s += 6
        pts.append(f"Margin of safety +{mos:.0f}% vs intrinsic value")
    roe = _f(fund.get("roe_pct"))
    if roe is not None and roe >= 18:
        s += 4
        pts.append(f"ROE {roe:.0f}%")
    sloan = _f((cfa.get("forensics") or {}).get("sloan_accrual_pct"))
    if sloan is not None and sloan > 8.5:
        s -= 8
        pts.append(f"Accrual red flag (Sloan {sloan:.1f}%)")
    icov = _f((cfa.get("forensics") or {}).get("interest_coverage"))
    if icov is not None and icov < 2 and not cfa.get("is_financial"):
        s -= 6
        pts.append(f"Thin interest cover ({icov:.1f}x)")
    s = _clamp(s)
    return {"agent": "cfa", "label": "CFA Analyst", "score": round(s, 1), "stance": "high quality" if s >= 72 else ("acceptable" if s >= 55 else "low quality"), "points": pts[:4]}


def _risk(ctx: dict[str, Any]) -> dict[str, Any]:
    om, fl = ctx["om"], ctx["fl"]
    s = 70.0
    pts: list[str] = []
    stop_pct = _f(om.get("stop_loss_pct"), 5) or 5
    if stop_pct > 8:
        s -= 10
        pts.append(f"Wide stop needed ({stop_pct:.1f}%)")
    if om.get("vol_regime") == "Vol Expanding":
        s -= 8
        pts.append("Volatility expanding")
    if fl:
        visc = _f(fl.get("viscosity_score"), 20) or 20
        if visc > 60:
            s -= 10
            pts.append(f"Thin liquidity (viscosity μ={visc:.0f})")
        if fl.get("flow_regime") == "Turbulent Chop":
            s -= 6
    sec_w = ctx["sector_weight"]
    if sec_w is not None and sec_w >= 25 and not ctx["owned"]:
        s -= 12
        pts.append(f"Adds to overweight {ctx['sector']} ({sec_w:.1f}% of equity)")
    if ctx["owned"] and ctx["position_weight"] >= 4.0:
        s -= 8
        pts.append(f"Already a large position ({ctx['position_weight']:.1f}% of equity)")
    rr = _f(om.get("risk_reward"), 1.5) or 1.5
    if rr >= 2:
        s += 6
        pts.append(f"Reward/risk {rr:.1f}x")
    sde = ctx.get("sde") or {}
    if sde.get("jump_risk"):
        s -= 6
        pts.append(f"Jump risk: ~{sde['jumps_per_year']:.1f} big moves/yr averaging {sde['jump_abs_avg_pct']:.1f}% — larger than the stop")
    s = _clamp(s)
    kelly = _f(om.get("omni_kelly_pct"), 0) or 0
    size = kelly * 0.5 if s >= 55 else kelly * 0.25
    if not pts:
        pts.append("No portfolio-level risk flags")
    return {
        "agent": "risk",
        "label": "Risk Manager",
        "score": round(s, 1),
        "stance": "acceptable" if s >= 55 else ("elevated" if s >= 40 else "too risky"),
        "points": pts[:4],
        "size_pct_of_capital": round(min(size, 5.0), 1),
    }


def _chair(
    ctx: dict[str, Any],
    bull: dict,
    bear: dict,
    cfa: dict,
    risk: dict,
    weights: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    w = weights or {"bull": 0.35, "cfa": 0.30, "risk": 0.20, "bear_inv": 0.15}
    comp = (
        w["bull"] * bull["score"]
        + w["cfa"] * cfa["score"]
        + w["risk"] * risk["score"]
        + w["bear_inv"] * (100.0 - bear["score"])
    )
    owned = ctx["owned"]
    dissent: list[str] = []

    if owned:
        if comp < 45 and bear["score"] >= 75:
            verdict = "Exit"
        elif bear["score"] >= 70 and comp < 58:
            verdict = "Trim"
        elif comp >= 74 and bull["score"] >= 65 and bear["score"] < 45 and risk["score"] >= 55:
            verdict = "Add More"
        else:
            verdict = "Hold"
    else:
        if bear["score"] >= 75 or risk["score"] < 35:
            verdict = "Reject"
        elif comp >= 72 and bull["score"] >= 65 and bear["score"] < 50:
            verdict = "Approve Buy"
        elif comp >= 64 and bear["score"] < 60:
            verdict = "Starter Position"
        elif comp >= 54:
            verdict = "Watchlist"
        else:
            verdict = "Reject"

    positive = verdict in ("Approve Buy", "Starter Position", "Add More")
    if positive and bear["score"] >= 55 and bear["points"]:
        dissent.append(f"Bear dissents: {bear['points'][0]}")
    if positive and risk["score"] < 50 and risk["points"]:
        dissent.append(f"Risk Manager warns: {risk['points'][0]}")
    if not positive and bull["score"] >= 65 and bull["points"]:
        dissent.append(f"Bull dissents: {bull['points'][0]}")
    if not positive and cfa["score"] >= 75:
        dissent.append(f"CFA Analyst notes quality is high ({cfa['points'][0]})")

    size = risk.get("size_pct_of_capital", 0) if positive else 0.0
    if verdict == "Starter Position":
        size = round(size * 0.5, 1)

    sym = ctx["symbol"]
    memo_parts = [f"{sym} — Committee verdict: {verdict} (composite {comp:.0f}/100)."]
    if bull["points"]:
        memo_parts.append("For: " + "; ".join(bull["points"][:2]) + ".")
    if bear["points"]:
        memo_parts.append("Against: " + "; ".join(bear["points"][:2]) + ".")
    memo_parts.append(f"Quality: {cfa['stance']} ({cfa['points'][0] if cfa['points'] else 'n/a'}).")
    memo_parts.append(f"Risk: {risk['stance']}" + (f" — {risk['points'][0]}." if risk["points"] else "."))
    if positive:
        memo_parts.append(f"Suggested size: {size:.1f}% of capital (≈ ₹{int(size * 1000):,} per ₹1 L).")

    return {
        "composite": round(comp, 1),
        "verdict": verdict,
        "dissent": dissent,
        "size_pct": round(size, 1),
        "memo": " ".join(memo_parts),
    }


# ---------------------------------------------------------------------------
# Review orchestration
# ---------------------------------------------------------------------------

def run_committee_review(force_refresh: bool = False, record_votes: bool = True) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(COMMITTEE_CACHE_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < COMMITTEE_TTL_SEC:
            return cached

    from .cio_brain import build_cio_brief, compute_rl_chair_weights, get_cio_policy
    from .portfolio import get_portfolio_audit, get_portfolio_snapshot

    t0 = time.time()
    policy = get_cio_policy()
    rl_info = compute_rl_chair_weights()
    chair_weights = rl_info["weights"]
    excluded_sectors = set(policy.get("excluded_sectors") or [])
    omni = get_portfolio_state("omni_ml_latest_v1") or {}
    fluid = get_portfolio_state("fluid_dynamics_v1") or {}
    leadlag = get_portfolio_state("lead_lag_echo_v1") or {}
    echo = get_portfolio_state("global_echo_v1") or {}
    sde_map = {x["symbol"]: x for x in ((get_portfolio_state("sde_lab_v1") or {}).get("stocks") or [])}
    vp_map = {x["symbol"]: x for x in ((get_portfolio_state("volume_pulse_3d_v1") or {}).get("stocks") or [])}
    nn_state = get_portfolio_state("neural_pattern_v1") or {}
    nn_oos_ok = float((nn_state.get("oos_validation") or {}).get("oos_auc") or 0) >= 0.525
    nn_map = {x["symbol"]: {**x, "oos_gate_passed": nn_oos_ok} for x in (nn_state.get("stocks") or [])}


    omni_items = omni.get("items") or []
    omni_map = {x["symbol"]: x for x in omni_items}

    # Sector median P/E across the whole Omni-ML universe, and sectors money is leaving (Fluid flux map)
    pe_by_sector: dict[str, list[float]] = {}
    for x in omni_items:
        f = get_cached_fundamental(x["symbol"], ttl_seconds=86400 * 45) or {}
        pe_v = _f(f.get("trailing_pe"))
        if pe_v is not None and 0 < pe_v < 400:
            pe_by_sector.setdefault(x.get("sector") or "", []).append(pe_v)
    sector_median_pe = {k: float(np.median(v)) for k, v in pe_by_sector.items() if len(v) >= 3}
    from .sde_lab import _sector_index_for
    from .fluid_dynamics import SECTOR_CHAMBERS

    tick_to_fluid = {t: sid for sid, t, _ in SECTOR_CHAMBERS}
    outflow_ids = {x["id"] for x in (fluid.get("sector_flux") or []) if str(x.get("chamber_role", "")).startswith("Liquidity Source")}
    fluid_map = {x["symbol"]: x for x in (fluid.get("stocks") or [])}
    echo_map = {x["symbol"]: x for x in (echo.get("all_stocks") or [])}
    echo_edges: dict[str, list[dict[str, Any]]] = {}
    for e in leadlag.get("live_dominoes") or []:
        if e.get("unpriced_now") and e.get("oos_verified"):
            echo_edges.setdefault(e["follower"], []).append(e)

    audit = get_portfolio_audit()
    sector_w = {s["sector"]: float(s.get("weight_pct") or 0) for s in audit.get("sector_exposure", [])}
    snap = get_portfolio_snapshot()
    pf_items = [x for x in ((snap.get("job") or {}).get("items") or []) if x.get("asset_type") == "Equity"]
    eq_total = sum(float(x.get("cur_val") or 0) for x in pf_items) or 1.0
    pf_map = {x["symbol"]: x for x in pf_items}

    # Universe: top Omni ideas, Fluid leaders, lead-lag followers, Young Niche radar, all holdings
    universe: set[str] = set()
    universe |= {x["symbol"] for x in sorted(omni_items, key=lambda z: -float(z.get("omni_win_prob_pct") or 0))[:30]}
    universe |= {x["symbol"] for x in sorted(fluid.get("stocks") or [], key=lambda z: -float(z.get("fluid_score") or 0))[:12]}
    universe |= {x["symbol"] for x in vp_map.values() if x.get("signal") == "Bullish 3D Pulse"}
    universe |= set(list(echo_edges.keys())[:12])
    universe |= {r["symbol"] for r in YOUNG_NICHE_RADAR}
    universe |= set(pf_map.keys())
    universe = {s for s in universe if s in omni_map}

    reviews: list[dict[str, Any]] = []
    for sym in sorted(universe):
        om = omni_map[sym]
        owned = sym in pf_map
        ctx = {
            "symbol": sym,
            "om": om,
            "fl": fluid_map.get(sym) or {},
            "echo": echo_map.get(sym),
            "sde": sde_map.get(sym),
            "vol_pulse": vp_map.get(sym),
            "neural": nn_map.get(sym),
            "sector_median_pe": sector_median_pe.get(om.get("sector") or ""),
            "sector_outflow": tick_to_fluid.get(_sector_index_for(om.get("sector") or "") or "") in outflow_ids,
            "echo_edges": sorted(echo_edges.get(sym, []), key=lambda e: -float(e.get("echo_score") or 0)),
            "fund": get_cached_fundamental(sym, ttl_seconds=86400 * 45) or {},
            "cfa": get_cached_fundamental(f"CFA_V2::{sym}", ttl_seconds=86400 * 45) or {},
            "owned": owned,
            "sector": om.get("sector") or "",
            "sector_weight": sector_w.get(om.get("sector") or ""),
            "position_weight": (float(pf_map[sym].get("cur_val") or 0) / eq_total * 100.0) if owned else 0.0,
        }
        bull, bear, cfa, risk = _bull(ctx), _bear(ctx), _cfa_agent(ctx), _risk(ctx)
        chair = _chair(ctx, bull, bear, cfa, risk, weights=chair_weights)
        reviews.append({
            "symbol": sym,
            "name": om.get("company_name") or sym,
            "sector": om.get("sector") or "",
            "owned": owned,
            "policy_excluded": (om.get("sector") or "") in excluded_sectors,
            "position_weight_pct": round(ctx["position_weight"], 2),
            "pnl_pct": round(float(pf_map[sym].get("net_chg_pct") or 0), 1) if owned else None,
            "price": om.get("price"),
            "stop_loss": om.get("stop_loss"),
            "target_price": om.get("target_price"),
            "omni_win_prob_pct": om.get("omni_win_prob_pct"),
            "next_open_forecast_pct": (echo_map.get(sym) or {}).get("predicted_gap_pct"),
            "next_open_forecast_basis": echo.get("mode"),
            "volume_3d": (
                {
                    "signal": vp_map[sym]["signal"],
                    "footprint": vp_map[sym]["footprint"],
                    "pred_3d_low": vp_map[sym]["pred_3d_low"],
                    "pred_3d_mid": vp_map[sym]["pred_3d_mid"],
                    "pred_3d_high": vp_map[sym]["pred_3d_high"],
                    "pred_3d_mid_pct": vp_map[sym]["pred_3d_mid_pct"],
                    "p_up_1_5_pct": vp_map[sym]["p_up_1_5_pct"],
                    "rvol_1d": vp_map[sym]["rvol_1d"],
                }
                if sym in vp_map
                else None
            ),
            "agents": [bull, bear, cfa, risk],
            **chair,
        })

    reviews.sort(key=lambda r: -r["composite"])
    session = realtime_session_date()

    if record_votes:
        _record_votes(reviews, session)

    counts = {v: sum(1 for r in reviews if r["verdict"] == v) for v in NEW_VERDICTS + HOLD_VERDICTS}
    cio_brief = build_cio_brief(reviews, pf_map, eq_total, rl_info, policy)
    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cached_ts": time.time(),
        "session_date": session,
        "elapsed_seconds": round(time.time() - t0, 2),
        "reviewed": len(reviews),
        "counts": counts,
        "cio": cio_brief,
        "new_ideas": [r for r in reviews if not r["owned"]],
        "holdings": sorted([r for r in reviews if r["owned"]], key=lambda r: r["composite"]),
        "agent_scorecard": get_agent_scorecard(),
    }
    save_portfolio_state(COMMITTEE_CACHE_KEY, result)
    return result


def _record_votes(reviews: list[dict[str, Any]], session: str) -> None:
    votes = get_portfolio_state(VOTES_KEY) or []
    votes = [v for v in votes if v.get("date") != session]  # one vote set per session (latest wins)
    for r in reviews:
        a = {x["agent"]: x["score"] for x in r["agents"]}
        votes.append({
            "date": session,
            "symbol": r["symbol"],
            "owned": r["owned"],
            "bull": a["bull"],
            "bear": a["bear"],
            "cfa": a["cfa"],
            "risk": a["risk"],
            "composite": r["composite"],
            "verdict": r["verdict"],
            "entry_price": None,
            "entry_date": None,
            "bars": 0,
            "fwd": {},
            "final": False,
        })
    save_portfolio_state(VOTES_KEY, votes[-VOTES_CAP:])


def grade_committee_votes() -> dict[str, Any]:
    """Attach realized +5/+10 session returns (from the next open) to past committee votes."""
    votes = get_portfolio_state(VOTES_KEY) or []
    open_votes = [v for v in votes if not v.get("final")]
    if not open_votes:
        return {"graded": 0}
    bars = fetch_daily_bars(sorted({v["symbol"] for v in open_votes}), period="3mo")
    graded = 0
    for v in open_votes:
        df = bars.get(v["symbol"])
        if df is None:
            continue
        fwd = df[df.index > pd.Timestamp(v["date"])]
        if fwd.empty:
            continue
        entry = float(fwd["Open"].iloc[0])
        closes = fwd["Close"].to_numpy(dtype=float)
        v["entry_price"] = round(entry, 2)
        v["entry_date"] = str(fwd.index[0].date())
        v["bars"] = int(len(closes))
        for hz in (5, 10):
            if len(closes) >= hz:
                v["fwd"][str(hz)] = round((closes[hz - 1] / entry - 1.0) * 100.0, 2)
        if len(closes) >= 10:
            v["final"] = True
        graded += 1
    save_portfolio_state(VOTES_KEY, votes)
    return {"graded": graded}


def get_agent_scorecard() -> dict[str, Any]:
    votes = get_portfolio_state(VOTES_KEY) or []
    days = sorted({v["date"] for v in votes})

    def _stats(sel: list[dict[str, Any]], want_negative: bool = False) -> dict[str, Any]:
        out: dict[str, Any] = {"calls": len(sel)}
        for hz in ("5", "10"):
            vals = [v["fwd"][hz] for v in sel if hz in v.get("fwd", {})]
            out[f"n_{hz}d"] = len(vals)
            out[f"avg_{hz}d"] = round(float(np.mean(vals)), 2) if vals else None
            if vals:
                hits = [(x < 0) if want_negative else (x > 0) for x in vals]
                out[f"hit_{hz}d"] = round(float(np.mean(hits)) * 100.0, 1)
            else:
                out[f"hit_{hz}d"] = None
        return out

    agents = [
        {"agent": "bull", "label": "Bull Analyst", "call": "Bullish (score ≥ 65)", **_stats([v for v in votes if v["bull"] >= 65])},
        {"agent": "bear", "label": "Bear Analyst", "call": "Bearish (score ≥ 60) — hit = stock fell", **_stats([v for v in votes if v["bear"] >= 60], want_negative=True)},
        {"agent": "cfa", "label": "CFA Analyst", "call": "High quality (score ≥ 72)", **_stats([v for v in votes if v["cfa"] >= 72])},
        {"agent": "risk", "label": "Risk Manager", "call": "Risk acceptable (score ≥ 55)", **_stats([v for v in votes if v["risk"] >= 55])},
    ]
    verdicts = [
        {"verdict": vd, **_stats([v for v in votes if v["verdict"] == vd], want_negative=vd in ("Reject", "Exit", "Trim"))}
        for vd in NEW_VERDICTS + HOLD_VERDICTS
    ]
    return {"vote_days": len(days), "total_votes": len(votes), "agents": agents, "verdicts": verdicts}


# ---------------------------------------------------------------------------
# AI-written committee memos (OpenAI) — narrative only, never changes the verdict
# ---------------------------------------------------------------------------

AI_MEMOS_KEY = "committee_ai_memos_v1"
AI_MEMO_CAP = 400

AI_SYSTEM_PROMPT = """You are the secretary of an equity investment committee for an Indian retail investor (NSE stocks).
Four analysts (Bull, Bear, CFA, Risk) have already scored the stock and a Chair has already decided the verdict.
Write the committee memo.

Rules:
- Use ONLY the facts in the JSON you are given. Do not invent news, events, numbers, price targets or company details.
- Never change or second-guess the verdict or the suggested size; explain them.
- Plain, direct English. No hype. Indian conventions (₹, L for lakh, Cr for crore).
- If evidence is thin, say so.
- This is research, not investment advice; do not add disclaimers, the app shows one.

Return JSON with exactly these keys:
{
  "headline": "<= 14 words, the decision and the main reason",
  "thesis": "2-3 sentences: why the committee landed here",
  "bull_case": ["up to 3 short bullets from the facts"],
  "bear_case": ["up to 3 short bullets from the facts"],
  "key_risk": "1 sentence: the single biggest risk",
  "what_would_change_our_mind": "1-2 sentences naming concrete observable triggers (use the stop-loss / target levels or scores given)",
  "action": "1 sentence consistent with the verdict and suggested size"
}"""


def _memo_key(session: str, r: dict[str, Any]) -> str:
    return f"{session}:{r['symbol']}:{r['verdict']}:{int(round(float(r['composite'])))}"


def _memo_facts(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": r["symbol"],
        "company": r.get("name"),
        "sector": r.get("sector"),
        "already_owned": r.get("owned"),
        "position_weight_pct_of_equity": r.get("position_weight_pct"),
        "investor_unrealized_pnl_pct": r.get("pnl_pct"),
        "price": r.get("price"),
        "stop_loss": r.get("stop_loss"),
        "target_price": r.get("target_price"),
        "omni_ml_win_probability_pct": r.get("omni_win_prob_pct"),
        "next_session_open_forecast_pct": r.get("next_open_forecast_pct"),
        "open_forecast_basis": r.get("next_open_forecast_basis"),
        "historical_gap_behaviour": "Across NSE stocks over 2 years, gap-ups of 0.7-2% faded slightly by the close on average, while gap-downs of 2%+ recovered about +1.2% by the close.",
        "chair_verdict": r["verdict"],
        "composite_score_0_100": r["composite"],
        "suggested_size_pct_of_capital": r.get("size_pct"),
        "dissent": r.get("dissent"),
        "analysts": [
            {"role": a["label"], "score_0_100": a["score"], "stance": a["stance"], "evidence": a["points"]}
            for a in r.get("agents", [])
        ],
    }


def _load_memos() -> dict[str, Any]:
    m = get_portfolio_state(AI_MEMOS_KEY)
    return m if isinstance(m, dict) else {}


def attach_ai_memos(review: dict[str, Any]) -> dict[str, Any]:
    memos = _load_memos()
    session = review.get("session_date", "")
    try:
        from .shock_radar import get_active_shock_veto_map

        shock_map = get_active_shock_veto_map()
    except Exception:
        shock_map = {}
    try:
        from .unified_signal import get_unified_map

        aus_map = get_unified_map()
    except Exception:
        aus_map = {}
    for bucket in ("new_ideas", "holdings"):
        for r in review.get(bucket) or []:
            r["ai_memo"] = memos.get(_memo_key(session, r))
            r["live_shock"] = shock_map.get(str(r.get("symbol", "")).upper())
            u = aus_map.get(str(r.get("symbol", "")).upper())
            r["unified"] = (
                {
                    "aus": u["aus"],
                    "action": u["action"],
                    "conviction": u["conviction"],
                    "short_score": u["short_score"],
                    "swing_score": u["swing_score"],
                    "top": [f"{c['label']} {c['points']:+.0f}" for c in (u.get("contributions") or [])[:3]],
                }
                if u
                else None
            )
    # Also dynamically attach live shock vetoes to CIO buys even on cached committee responses
    cio = review.get("cio")
    if isinstance(cio, dict) and shock_map:
        for b in cio.get("buys") or []:
            sv = shock_map.get(str(b.get("symbol", "")).upper())
            if sv and sv.get("veto_buy"):
                b["live_shock_veto"] = sv
                b["timing_note"] = f"LIVE SHOCK VETO ({sv['day_chg_pct']:+.1f}%) — {sv.get('action_tag') or 'PAUSE BUY'}"
    try:
        from .llm import llm_status

        review["ai"] = llm_status()
    except Exception:
        review["ai"] = {"configured": False}
    return review


def generate_ai_memo(symbol: str, force: bool = False) -> dict[str, Any]:
    from .llm import chat_json

    review = get_portfolio_state(COMMITTEE_CACHE_KEY) or run_committee_review(force_refresh=True)
    session = review.get("session_date", "")
    sym = symbol.strip().upper()
    r = next((x for x in (review.get("new_ideas") or []) + (review.get("holdings") or []) if x["symbol"] == sym), None)
    if r is None:
        raise ValueError(f"{sym} was not reviewed by the committee this session")

    key = _memo_key(session, r)
    memos = _load_memos()
    if not force and key in memos:
        return memos[key]

    out = chat_json(AI_SYSTEM_PROMPT, json.dumps(_memo_facts(r), ensure_ascii=False), max_tokens=900)
    memo = {
        "headline": str(out.get("headline", "")).strip()[:160],
        "thesis": str(out.get("thesis", "")).strip()[:700],
        "bull_case": [str(x).strip()[:200] for x in (out.get("bull_case") or [])][:3],
        "bear_case": [str(x).strip()[:200] for x in (out.get("bear_case") or [])][:3],
        "key_risk": str(out.get("key_risk", "")).strip()[:300],
        "what_would_change_our_mind": str(out.get("what_would_change_our_mind", "")).strip()[:400],
        "action": str(out.get("action", "")).strip()[:300],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "verdict": r["verdict"],
        "composite": r["composite"],
    }
    memos[key] = memo
    if len(memos) > AI_MEMO_CAP:
        for k in sorted(memos.keys())[: len(memos) - AI_MEMO_CAP]:
            memos.pop(k, None)
    save_portfolio_state(AI_MEMOS_KEY, memos)
    return memo


def auto_generate_ai_memos(limit: int = 12) -> dict[str, Any]:
    """Daily batch: the decisions that matter most — top approvals, exits/trims, top add-mores."""
    from .llm import LlmUnavailable, llm_status

    if not llm_status().get("configured"):
        return {"generated": 0, "skipped": "OPENAI_API_KEY not set"}
    review = get_portfolio_state(COMMITTEE_CACHE_KEY) or {}
    new = review.get("new_ideas") or []
    hold = review.get("holdings") or []
    picks: list[str] = []
    picks += [r["symbol"] for r in new if r["verdict"] == "Approve Buy"][:6]
    picks += [r["symbol"] for r in hold if r["verdict"] == "Exit"]
    picks += [r["symbol"] for r in sorted(hold, key=lambda x: x["composite"]) if r["verdict"] == "Trim"][:4]
    picks += [r["symbol"] for r in sorted(hold, key=lambda x: -x["composite"]) if r["verdict"] == "Add More"][:3]
    done, errors = 0, []
    for sym in list(dict.fromkeys(picks))[:limit]:
        try:
            generate_ai_memo(sym)
            done += 1
        except LlmUnavailable as exc:
            errors.append(str(exc))
            break
        except Exception as exc:
            errors.append(f"{sym}: {exc}")
    return {"generated": done, "errors": errors[:3]}
