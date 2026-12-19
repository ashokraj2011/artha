"""Artha Central Brain (CIO) — unifies ALL engines, RL Bandit weights, personal IPS rules,
Behaviour Coach, Goal Tracker, and Portfolio Risk into ONE daily actionable decision.

Closes the final 20% gap on top of the Investment Committee:
  1. RL-weighted Chair: tilts Bull / CFA / Risk / Bear weights dynamically from Bot #9
     (RL Contextual Bandit)'s live regime weights instead of fixed static weights.
  2. Personal IPS Policy (persisted in SQLite `cio_policy_v1`): honours sector exclusions
     (e.g. Technology, Real Estate), portfolio consolidation mode (shrink stock count),
     single-stock concentration cap, and daily action cap.
  3. One Daily Action Plan (`cio_brief`): concrete Exit/Trim -> Deploy/Consolidate swaps
     with ₹ sizing, anti-chase gap guards, and Behaviour Coach / Goal Tracker guardrails.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from .cache import get_portfolio_state, save_portfolio_state

logger = logging.getLogger(__name__)

POLICY_KEY = "cio_policy_v1"

AVAILABLE_SECTORS: list[str] = [
    "Technology",
    "Real Estate",
    "Financial Services",
    "Healthcare",
    "Industrials",
    "Basic Materials",
    "Consumer Cyclical",
    "Consumer Defensive",
    "Energy",
    "Utilities",
    "Communication Services",
]

DEFAULT_POLICY: dict[str, Any] = {
    "mode": "consolidate",                      # consolidate | balanced | growth
    "excluded_sectors": ["Technology", "Real Estate"],
    "target_holdings_count": 45,
    "max_single_stock_pct": 5.0,
    "max_actions_per_day": 3,
}


def get_cio_policy() -> dict[str, Any]:
    saved = get_portfolio_state(POLICY_KEY)
    pol = dict(DEFAULT_POLICY)
    if isinstance(saved, dict):
        if saved.get("mode") in ("consolidate", "balanced", "growth"):
            pol["mode"] = saved["mode"]
        if isinstance(saved.get("excluded_sectors"), list):
            pol["excluded_sectors"] = [str(s) for s in saved["excluded_sectors"]]
        if saved.get("target_holdings_count") is not None:
            pol["target_holdings_count"] = max(10, min(150, int(saved["target_holdings_count"])))
        if saved.get("max_single_stock_pct") is not None:
            pol["max_single_stock_pct"] = max(2.0, min(15.0, float(saved["max_single_stock_pct"])))
        if saved.get("max_actions_per_day") is not None:
            pol["max_actions_per_day"] = max(1, min(6, int(saved["max_actions_per_day"])))
    return pol


def save_cio_policy(patch: dict[str, Any]) -> dict[str, Any]:
    cur = get_cio_policy()
    if patch.get("mode") in ("consolidate", "balanced", "growth"):
        cur["mode"] = patch["mode"]
    if isinstance(patch.get("excluded_sectors"), list):
        cur["excluded_sectors"] = sorted({str(s) for s in patch["excluded_sectors"] if str(s).strip()})
    if patch.get("target_holdings_count") is not None:
        cur["target_holdings_count"] = max(10, min(150, int(patch["target_holdings_count"])))
    if patch.get("max_single_stock_pct") is not None:
        cur["max_single_stock_pct"] = round(max(2.0, min(15.0, float(patch["max_single_stock_pct"]))), 1)
    if patch.get("max_actions_per_day") is not None:
        cur["max_actions_per_day"] = max(1, min(6, int(patch["max_actions_per_day"])))
    save_portfolio_state(POLICY_KEY, cur)
    return cur


def compute_rl_chair_weights() -> dict[str, Any]:
    """Derive dynamic Chair weights from Evolved Champion Chair weights + Bot #9 (RL Bandit).

    Starts from the OOS-evolved Champion Chair weights (falling back to 0.35/0.30/0.20/0.15
    while collecting votes), then applies smooth +/-0.06 regime tilts from Bot #9 (RL Bandit).
    """
    from .evolution_engine import get_evolved_chair_weights

    evolved = get_evolved_chair_weights()
    base = dict(evolved.get("weights") or {"bull": 0.35, "cfa": 0.30, "risk": 0.20, "bear_inv": 0.15})
    chair_version = int(evolved.get("version") or 0)
    chair_adopted = bool(evolved.get("adopted"))
    regime_label = "Normal-Vol Sideways"
    regime_raw: dict[str, Any] = {}
    top_arms: list[dict[str, Any]] = []
    phase = "Exploring (early)"
    sessions_learned = 0
    rationale = (
        f"Evolved Champion Chair v{chair_version} + RL regime tilt."
        if chair_adopted
        else "Baseline Chair weights + RL regime tilt (collecting graded votes for v1 evolution)."
    )

    try:
        from .rl_bandit import get_rl_bandit_report

        paper_state = get_portfolio_state("paper_trading_v1")
        rep = get_rl_bandit_report(paper_state if isinstance(paper_state, dict) else None)
        ctx = rep.get("current_context") or {}
        regime_label = ctx.get("label") or regime_label
        regime_raw = ctx.get("raw") or {}
        arms = rep.get("arms") or []
        top_arms = [{"arm": a["arm"], "label": a["label"], "weight_pct": a["weight_pct"]} for a in arms[:3]]
        phase = rep.get("phase") or phase
        sessions_learned = int(rep.get("sessions_learned") or 0)

        w_map = {a["arm"]: float(a.get("weight", 0.125)) for a in arms}
        if w_map:
            uniform = 1.0 / max(len(w_map), 1)
            mom_avg = sum(w_map.get(k, uniform) for k in ("omni_ml", "fluid", "leadlag", "omni_global", "vol_pulse_3d", "neural_cnn")) / 6.0
            qual_w = w_map.get("cfa_quality", uniform)
            def_avg = sum(w_map.get(k, uniform) for k in ("sde", "consensus", "committee")) / 3.0

            # Smooth bounded tilts from RL arm allocations
            d_bull = max(-0.05, min(0.05, (mom_avg - uniform) * 1.4))
            d_cfa = max(-0.05, min(0.05, (qual_w - uniform) * 1.4))
            d_risk = max(-0.04, min(0.04, (def_avg - uniform) * 1.2))

            # Explicit macro regime safety tilt (VIX / HMM bear protection)
            vix = float(regime_raw.get("india_vix") or 15.0)
            hmm_bull = float(regime_raw.get("hmm_bull_prob_pct") or 50.0)
            d_bear = 0.0
            if vix >= 18.0 or hmm_bull <= 38.0:
                d_bull -= 0.04
                d_bear += 0.04
                d_risk += 0.02
                rationale = f"Defensive RL tilt for {regime_label} (VIX {vix:.1f}): extra weight on Bear veto, Risk & CFA quality."
            elif vix <= 14.5 and hmm_bull >= 60.0:
                d_bull += 0.03
                d_cfa -= 0.01
                d_bear -= 0.02
                rationale = f"Constructive RL tilt for {regime_label} (VIX {vix:.1f}): leaning into Bull/Momentum + top RL arm ({top_arms[0]['label'] if top_arms else 'Omni-ML'})."
            else:
                lead_lbl = top_arms[0]["label"] if top_arms else "CFA Quality"
                rationale = f"Regime-aware RL weights ({regime_label}): top RL arm is {lead_lbl} ({top_arms[0]['weight_pct']:.1f}% weight)." if top_arms else rationale

            raw_w = {
                "bull": max(0.24, base["bull"] + d_bull),
                "cfa": max(0.22, base["cfa"] + d_cfa),
                "risk": max(0.14, base["risk"] + d_risk),
                "bear_inv": max(0.10, base["bear_inv"] + d_bear),
            }
            tot = sum(raw_w.values()) or 1.0
            weights = {k: round(v / tot, 3) for k, v in raw_w.items()}
            # Fix rounding residue on bull
            diff = round(1.0 - sum(weights.values()), 3)
            weights["bull"] = round(weights["bull"] + diff, 3)
        else:
            weights = base
    except Exception as exc:
        logger.warning("CIO RL weight blend fallback: %s", exc)
        weights = base

    return {
        "weights": weights,
        "chair_version": chair_version,
        "chair_evolved": chair_adopted,
        "regime_label": regime_label,
        "regime_raw": regime_raw,
        "rl_phase": phase,
        "sessions_learned": sessions_learned,
        "top_arms": top_arms,
        "rationale": rationale,
    }


def _fmt_lakh(v: float) -> str:
    if abs(v) >= 1e5:
        return f"₹{v / 1e5:.2f} L"
    return f"₹{v:,.0f}"


def build_cio_brief(
    reviews: list[dict[str, Any]],
    pf_map: dict[str, dict[str, Any]],
    eq_total: float,
    rl_info: dict[str, Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    """Synthesize ONE prioritized Daily CIO Action Plan across all Artha engines."""
    excluded = set(policy.get("excluded_sectors") or [])
    mode = policy.get("mode", "consolidate")
    target_n = int(policy.get("target_holdings_count", 45))
    max_w = float(policy.get("max_single_stock_pct", 5.0))
    max_acts = int(policy.get("max_actions_per_day", 3))

    holdings_count = len(pf_map)
    need_shrink = holdings_count > target_n

    # 1. Market Stance from RL 6D Regime
    raw = rl_info.get("regime_raw") or {}
    vix = float(raw.get("india_vix") or 15.0)
    hmm_bull = float(raw.get("hmm_bull_prob_pct") or 50.0)
    nifty_20d = float(raw.get("nifty_20d_pct") or 0.0)
    global_cue = float(raw.get("global_cue_pct") or 0.0)

    if vix >= 19.0 or (hmm_bull < 38.0 and nifty_20d < -2.0):
        stance = "Defensive"
        stance_summary = f"High-stress tape ({rl_info['regime_label']}, VIX {vix:.1f}) — prioritize exits/cash protection over fresh risk."
    elif vix <= 16.0 and (hmm_bull >= 55.0 or nifty_20d >= 0.5):
        stance = "Selective Offense" if need_shrink else "Offensive"
        stance_summary = (
            f"{rl_info['regime_label']} (VIX {vix:.1f}, NIFTY 20D {nifty_20d:+.1f}%) — rotate weak laggards into high-conviction winners."
            if need_shrink
            else f"{rl_info['regime_label']} (VIX {vix:.1f}) — favourable tape for deploying into top RL-backed ideas."
        )
    else:
        stance = "Selective"
        stance_summary = f"{rl_info['regime_label']} (VIX {vix:.1f}, Global cue {global_cue:+.1f}%) — stick strictly to highest-conviction swaps; don't chase opening gaps."

    # 2. Step 1: Exit / Trim Queue (prioritize Exit -> Excluded weak holdings -> worst Trims)
    owned_reviews = [r for r in reviews if r["owned"]]
    exit_candidates: list[tuple[float, dict[str, Any], str, float, str]] = []
    for r in owned_reviews:
        sym = r["symbol"]
        agents = {a["agent"]: a for a in r["agents"]}
        bear_s = float(agents["bear"]["score"])
        comp = float(r["composite"])
        cur_val = float((pf_map.get(sym) or {}).get("cur_val") or 0.0)
        qty = float((pf_map.get(sym) or {}).get("qty") or 0.0)
        if cur_val < 5000:
            continue

        sec_excl = r["sector"] in excluded
        if r["verdict"] == "Exit":
            prio = 200.0 + bear_s - comp
            act = "Full Exit"
            frac = 1.0
            why = f"Committee EXIT (composite {comp:.0f}, Bear {bear_s:.0f}) — {(agents['bear']['points'] or ['downtrend'])[0]}"
            exit_candidates.append((prio, r, act, frac, why))
        elif r["verdict"] == "Trim":
            # In consolidate mode, smaller weak trims (< 1.2L) are cleaner as Full Exit to shrink stock count
            is_full = (mode == "consolidate" and (cur_val <= 125_000 or sec_excl))
            prio = 120.0 + (25.0 if sec_excl else 0.0) + bear_s - comp
            act = "Full Exit" if is_full else "Trim 40%"
            frac = 1.0 if is_full else 0.40
            tag = f"Excluded sector ({r['sector']}) + " if sec_excl else ""
            why = f"{tag}Committee TRIM (composite {comp:.0f}, Bear {bear_s:.0f}) — {(agents['bear']['points'] or ['weak setup'])[0]}"
            exit_candidates.append((prio, r, act, frac, why))
        elif sec_excl and comp < 62 and bear_s >= 50:
            prio = 90.0 + bear_s - comp
            act = "Full Exit" if mode == "consolidate" else "Trim 50%"
            frac = 1.0 if mode == "consolidate" else 0.50
            why = f"Excluded sector ({r['sector']}) with weak composite {comp:.0f} (Bear {bear_s:.0f})"
            exit_candidates.append((prio, r, act, frac, why))

    exit_candidates.sort(key=lambda t: -t[0])
    exits_out: list[dict[str, Any]] = []
    freed_inr = 0.0
    stocks_exited = 0
    for _, r, act, frac, why in exit_candidates[:max_acts]:
        sym = r["symbol"]
        pf = pf_map.get(sym) or {}
        cur_val = float(pf.get("cur_val") or 0.0)
        qty = int(round(float(pf.get("qty") or 0.0) * frac))
        est_inr = round(cur_val * frac, 0)
        freed_inr += est_inr
        if frac >= 0.99:
            stocks_exited += 1
        exits_out.append({
            "symbol": sym,
            "sector": r["sector"],
            "action": act,
            "qty": qty,
            "price": r["price"],
            "est_value_inr": est_inr,
            "pnl_pct": r["pnl_pct"],
            "composite": r["composite"],
            "bear_score": next((a["score"] for a in r["agents"] if a["agent"] == "bear"), 0),
            "reason": why,
        })

    # 3. Step 2: Deploy / Consolidate Queue (honoring IPS exclusions, concentration cap, gap guard & live shock veto)
    try:
        from .shock_radar import get_active_shock_veto_map

        shock_vetoes = get_active_shock_veto_map()
    except Exception:
        shock_vetoes = {}
    blocked_by_policy: list[dict[str, str]] = []
    add_candidates: list[dict[str, Any]] = []
    fresh_candidates: list[dict[str, Any]] = []
    shock_vetoed_buys: list[dict[str, Any]] = []
    # Artha Unified Signal: CIO ranks by AUS only after AUS beats the Committee on graded history
    try:
        from .unified_signal import AUS_CHAMPION_KEY, get_unified_map

        aus_map = get_unified_map()
        aus_champion = (get_portfolio_state(AUS_CHAMPION_KEY) or {}).get("champion") == "AUS"
    except Exception:
        aus_map, aus_champion = {}, False

    for r in reviews:
        sym = r["symbol"]
        sec = r["sector"]
        verdict = r["verdict"]
        if verdict not in ("Add More", "Approve Buy", "Starter Position"):
            continue
        if sec in excluded:
            blocked_by_policy.append({"symbol": sym, "sector": sec, "verdict": verdict, "reason": f"Excluded sector ({sec})"})
            continue
        if r["owned"] and float(r.get("position_weight_pct") or 0) >= (max_w - 0.5):
            blocked_by_policy.append({
                "symbol": sym,
                "sector": sec,
                "verdict": verdict,
                "reason": f"Near/above {max_w:.1f}% single-stock cap ({r['position_weight_pct']}%)",
            })
            continue

        agents = {a["agent"]: a for a in r["agents"]}
        bull_pts = agents["bull"].get("points") or []
        gap = r.get("next_open_forecast_pct")
        v3 = r.get("volume_3d") or {}
        if v3.get("footprint") in ("Climax Exhaustion", "Heavy Distribution"):
            timing = f"Wait — {v3['footprint']} ({v3.get('rvol_1d', 1)}x vol)"
        elif gap is not None and float(gap) >= 1.2:
            timing = "Wait for dip (gap-up forecast)"
        elif v3.get("pred_3d_mid") is not None:
            timing = f"3D Vol Band ₹{v3['pred_3d_low']:.0f}–₹{v3['pred_3d_high']:.0f} ({v3['pred_3d_mid_pct']:+.1f}%)"
        else:
            timing = "Actionable on flat/dip"
        vol_rank_bonus = (
            2.5 if v3.get("signal") == "Bullish 3D Pulse"
            else (-4.0 if v3.get("footprint") in ("Climax Exhaustion", "Heavy Distribution") else 0.0)
        )
        sv = shock_vetoes.get(sym)
        if sv and sv.get("veto_buy"):
            timing = f"LIVE SHOCK VETO ({sv['day_chg_pct']:+.1f}%) — {sv.get('action_tag') or 'PAUSE BUY'}"
            vol_rank_bonus -= 25.0
            shock_vetoed_buys.append(sv)
        entry_obj = {
            "symbol": sym,
            "sector": sec,
            "owned": r["owned"],
            "action": "Consolidate / Top-Up" if r["owned"] else ("New Buy" if verdict == "Approve Buy" else "Starter Buy"),
            "verdict": verdict,
            "price": r["price"],
            "stop_loss": r["stop_loss"],
            "target_price": r["target_price"],
            "position_weight_pct": r["position_weight_pct"],
            "composite": r["composite"],
            "bull_score": agents["bull"]["score"],
            "bear_score": agents["bear"]["score"],
            "cfa_score": agents["cfa"]["score"],
            "timing_note": timing,
            "live_shock_veto": sv if (sv and sv.get("veto_buy")) else None,
            "aus": (aus_map.get(sym) or {}).get("aus"),
            "aus_action": (aus_map.get(sym) or {}).get("action"),
            "reason": bull_pts[0] if bull_pts else f"Composite {r['composite']:.0f} · CFA {agents['cfa']['score']:.0f}",
        }
        rank_base = float(r["composite"])
        if aus_champion and entry_obj["aus"] is not None:
            rank_base = float(entry_obj["aus"])
        if r["owned"] and verdict == "Add More":
            # Prefer underweight winners (< 2.5% weight) so portfolio balances out
            underweight_bonus = max(0.0, (2.5 - float(r["position_weight_pct"])) * 2.5)
            entry_obj["_rank"] = rank_base + underweight_bonus + vol_rank_bonus
            add_candidates.append(entry_obj)
        elif not r["owned"] and verdict == "Approve Buy":
            entry_obj["_rank"] = rank_base + vol_rank_bonus
            fresh_candidates.append(entry_obj)

    add_candidates.sort(key=lambda x: -x["_rank"])
    fresh_candidates.sort(key=lambda x: -x["_rank"])

    buys_out: list[dict[str, Any]] = []
    if stance != "Defensive":
        if mode == "consolidate":
            # Prioritize topping up existing high-conviction holdings so stock count shrinks!
            buys_out.extend(add_candidates[: max(1, max_acts - 1)])
            if fresh_candidates and len(buys_out) < max_acts:
                opt = dict(fresh_candidates[0])
                opt["action"] = "Optional New Idea"
                buys_out.append(opt)
        elif mode == "growth":
            buys_out.extend(fresh_candidates[:max_acts])
            if len(buys_out) < max_acts:
                buys_out.extend(add_candidates[: max_acts - len(buys_out)])
        else:
            # Balanced: blend top Add More + top Approve Buy
            pool = sorted(add_candidates + fresh_candidates, key=lambda x: -x["_rank"])
            buys_out.extend(pool[:max_acts])

    deploy_budget = freed_inr if freed_inr >= 50_000 else 100_000.0 * min(len(buys_out), 2)
    n_primary_buys = max(1, sum(1 for b in buys_out if b["action"] != "Optional New Idea"))
    for b in buys_out:
        b.pop("_rank", None)
        if b["action"] == "Optional New Idea":
            b["suggested_inr"] = round(min(100_000.0, deploy_budget * 0.5), 0)
        else:
            b["suggested_inr"] = round(deploy_budget / n_primary_buys, 0)

    # 4. Guardrails from Behaviour Coach, Goal Tracker, Concentration, Shock Radar & Active Alerts
    guardrails: list[str] = []
    try:
        from .unified_signal import AUS_CHAMPION_KEY as _AUS_KEY

        _ch = get_portfolio_state(_AUS_KEY) or {}
        if _ch:
            guardrails.append(f"Unified Signal: {_ch.get('champion', 'Committee')} ranks buys — {_ch.get('reason', '')}")
    except Exception:
        pass
    if shock_vetoed_buys:
        sv_txt = ", ".join(f"{x['symbol']} ({x['day_chg_pct']:+.1f}%, {x.get('category', 'Shock')})" for x in shock_vetoed_buys[:4])
        guardrails.append(f"LIVE SHOCK VETO: Paused {len(shock_vetoed_buys)} Buy/Add More recommendation(s) due to live tape drop — {sv_txt}.")
    if need_shrink:
        guardrails.append(f"Stock count is {holdings_count} vs your target of {target_n} — Consolidate mode is prioritizing exits & existing-winner top-ups.")
    top_held = sorted(owned_reviews, key=lambda r: -float(r.get("position_weight_pct") or 0))
    if top_held and float(top_held[0].get("position_weight_pct") or 0) >= (max_w - 0.5):
        h0 = top_held[0]
        guardrails.append(f"Concentration guard: {h0['symbol']} is already {h0['position_weight_pct']}% of equity (near {max_w:.1f}% cap) — hold, don't overload.")

    coach = get_portfolio_state("coach_report_v1") or {}
    coach_score = coach.get("behaviour_score")
    if isinstance(coach.get("insights"), list) and coach["insights"]:
        top_ins = coach["insights"][0]
        if isinstance(top_ins, dict) and top_ins.get("title"):
            guardrails.append(f"Behaviour Coach ({coach_score}/100): {top_ins['title']}")

    gt = get_portfolio_state("goal_tracker_v1") or {}
    if isinstance(gt, dict) and gt.get("settings"):
        wt = gt["settings"].get("weekly_target_inr")
        snaps = gt.get("week_snapshots") or []
        last_w = None
        if isinstance(snaps, list) and snaps:
            last_w = snaps[-1]
        elif isinstance(snaps, dict) and snaps:
            last_w = snaps[sorted(snaps.keys())[-1]]
        if wt and isinstance(last_w, dict):
            wpnl = last_w.get("pnl_inr")
            if wpnl is not None:
                guardrails.append(f"Goal Tracker: latest week {_fmt_lakh(float(wpnl))} vs {_fmt_lakh(float(wt))} target.")

    if blocked_by_policy:
        sec_blocks = [b["symbol"] for b in blocked_by_policy if "Excluded sector" in b["reason"]]
        if sec_blocks:
            guardrails.append(f"IPS Filter blocked {len(sec_blocks)} idea(s) in excluded sectors ({', '.join(sec_blocks[:5])}).")

    # Episodic Memory insight from Beast Core
    try:
        from .beast_evolution import compute_episodic_memory

        mem = compute_episodic_memory()
        if mem.get("ready"):
            favs = ", ".join(s["name"] for s in (mem.get("favored_sectors") or [])[:2])
            guardrails.append(
                f"Episodic Memory ({mem['episodes_indexed']}d): 5 regime twins averaged {mem['avg_nifty_10d_pct']:+.1f}% over 10d (led by {favs})."
            )
    except Exception:
        pass

    # 5. Executive 1-Line Verdict
    primary_buys = [b for b in buys_out if b["action"] != "Optional New Idea"]
    if stance == "Defensive":
        headline = (
            f"Defensive posture: trim/exit {', '.join(e['symbol'] for e in exits_out[:2])} ({_fmt_lakh(freed_inr)} freed) and hold cash."
            if exits_out
            else "Defensive posture: sit on hands and protect capital today."
        )
    elif exits_out and primary_buys:
        net_delta = -stocks_exited
        ex_names = " + ".join(e["symbol"] for e in exits_out)
        buy_names = " & ".join(b["symbol"] for b in primary_buys[:2])
        headline = (
            f"Swap Plan: Exit/trim {ex_names} (frees {_fmt_lakh(freed_inr)}) → consolidate into {buy_names}"
            + (f" (net stock count: {holdings_count} → {holdings_count + net_delta})." if net_delta < 0 else ".")
        )
    elif primary_buys:
        buy_names = ", ".join(b["symbol"] for b in primary_buys[:2])
        headline = f"No urgent exits — deploy selectively on dips into {buy_names}."
    elif exits_out:
        ex_names = ", ".join(e["symbol"] for e in exits_out[:2])
        headline = f"Clean-up day: exit/trim {ex_names} ({_fmt_lakh(freed_inr)} freed) and wait for cleaner setups."
    else:
        headline = "Sit on hands today — portfolio is aligned with regime and IPS rules."

    return {
        "stance": stance,
        "stance_summary": stance_summary,
        "headline": headline,
        "policy": policy,
        "available_sectors": AVAILABLE_SECTORS,
        "rl_chair": rl_info,
        "portfolio_snapshot": {
            "holdings_count": holdings_count,
            "target_holdings_count": target_n,
            "equity_total_inr": round(eq_total, 0),
            "behaviour_score": coach_score,
            "freed_capital_inr": round(freed_inr, 0),
            "net_stock_count_delta": -stocks_exited,
        },
        "exits": exits_out,
        "buys": buys_out,
        "blocked_by_policy": blocked_by_policy[:10],
        "guardrails": guardrails[:5],
    }
