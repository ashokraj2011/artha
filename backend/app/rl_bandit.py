"""Reinforcement Learning Contextual Bandit (Discounted LinUCB) Meta-Allocator.

Bot #9 (`rl_bandit`) learns WHICH of Artha's 8 base trading bots to trust in WHICH
market regime, using online Reinforcement Learning (Disjoint Discounted LinUCB):

  State / Context x_t (6D, strictly causal — observed BEFORE session t+1 opens):
    x0 = 1.0               (intercept / baseline arm edge)
    x1 = hmm_bull_signal   (2 * P(Bull) - 1 in [-1, +1] from Quant Lab HMM)
    x2 = vix_regime        ((India VIX - 15) / 5 clipped to [-2, +2])
    x3 = nifty_trend_20d   (NIFTY 20-day return / 5% clipped to [-2, +2])
    x4 = fluid_breadth     (Laminar+Venturi vs Turbulent+Free-fall share in [-1, +1])
    x5 = global_cue        (Global Echo predicted NIFTY gap / 1% clipped to [-2, +2])

  Arms (the 8 base bots):
    omni_ml, fluid, leadlag, cfa_quality, consensus, committee, omni_global, sde

  Action / Policy (at close of day t, choosing orders for day t+1 open):
    For each arm a:
      theta_a = A_a^{-1} b_a                        (learned regime-response weights)
      mu_a    = theta_a^T x_t                       (expected excess reward in regime x_t)
      bonus_a = alpha * sqrt(x_t^T A_a^{-1} x_t)    (UCB epistemic exploration bonus)
      ucb_a   = mu_a + bonus_a
    Allocation weights w_a = softmax(ucb_a / temperature)
    Candidate stocks across arms are scored by sum(w_a * rank_weight) and queued.

  Reward Update (after session t+1 closes — zero look-ahead, idempotent per date):
    Observe realized daily alpha r_{t+1,a} = clip((ret_a - ret_benchmark) / 1.5, -2, +2)
    Update each active arm with exponential forgetting gamma = 0.985 (adapts to regime shifts):
      A_a <- gamma * A_a + x_t x_t^T
      b_a <- gamma * b_a + r_{t+1,a} * x_t
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np

from .cache import get_portfolio_state, save_portfolio_state

logger = logging.getLogger(__name__)

BANDIT_STATE_KEY = "rl_bandit_v1"

ARM_IDS: list[str] = [
    "omni_ml",
    "fluid",
    "leadlag",
    "cfa_quality",
    "consensus",
    "committee",
    "omni_global",
    "sde",
    "vol_pulse_3d",
    "neural_cnn",
    "ga_alpha",
    "unified",
]

ARM_LABELS: dict[str, str] = {
    "omni_ml": "Omni-ML",
    "fluid": "Fluid Dynamics",
    "leadlag": "Lead–Lag Echo",
    "cfa_quality": "CFA Quality",
    "consensus": "Consensus",
    "committee": "Committee",
    "omni_global": "Omni + Global",
    "sde": "Price SDE",
    "vol_pulse_3d": "Volume 3D Pulse",
    "neural_cnn": "Neural 1D-CNN",
    "ga_alpha": "Genetic Alpha",
    "unified": "Unified Signal",
}

CONTEXT_NAMES: list[str] = [
    "bias",
    "hmm_bull",
    "vix_regime",
    "nifty_trend",
    "fluid_breadth",
    "global_cue",
]

DIM = len(CONTEXT_NAMES)
RIDGE_LAMBDA = 2.0
UCB_ALPHA = 0.85
SOFTMAX_TEMP = 0.70
DISCOUNT_GAMMA = 0.985


def _clip(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _new_arm_state() -> dict[str, Any]:
    return {
        "A": (np.eye(DIM) * RIDGE_LAMBDA).tolist(),
        "b": [0.0] * DIM,
        "pulls": 0,
        "cumulative_reward": 0.0,
        "avg_reward": 0.0,
        "last_reward": None,
        "wins": 0,
    }


def _new_bandit_state() -> dict[str, Any]:
    return {
        "version": 1,
        "algorithm": "Discounted LinUCB Contextual Bandit",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": None,
        "gamma": DISCOUNT_GAMMA,
        "alpha": UCB_ALPHA,
        "temperature": SOFTMAX_TEMP,
        "dim": DIM,
        "context_names": CONTEXT_NAMES,
        "arms": {aid: _new_arm_state() for aid in ARM_IDS},
        "context_by_date": {},      # signal_date -> {"vec": [...], "label": ..., "raw": {...}}
        "updated_dates": [],        # bar_dates whose realized alpha has already updated A, b
        "history": [],              # recent policy snapshots (capped to 60)
        "last_context": None,
    }


def load_bandit_state() -> dict[str, Any]:
    st = get_portfolio_state(BANDIT_STATE_KEY)
    if not (isinstance(st, dict) and isinstance(st.get("arms"), dict)):
        st = _new_bandit_state()
    for aid in ARM_IDS:
        if aid not in st["arms"]:
            st["arms"][aid] = _new_arm_state()
    st.setdefault("context_by_date", {})
    st.setdefault("updated_dates", [])
    st.setdefault("history", [])
    return st


def save_bandit_state(st: dict[str, Any]) -> None:
    # Keep context_by_date bounded to last 90 dates
    cbd = st.get("context_by_date") or {}
    if len(cbd) > 90:
        keep = sorted(cbd.keys())[-90:]
        st["context_by_date"] = {k: cbd[k] for k in keep}
    st["history"] = (st.get("history") or [])[-60:]
    st["updated_at"] = datetime.now(timezone.utc).isoformat()
    save_portfolio_state(BANDIT_STATE_KEY, st)


def extract_market_context(
    fluid_data: Optional[dict[str, Any]] = None,
    global_echo_data: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Build the strictly causal 6D market regime vector from cached/live Artha engines."""
    # 1. HMM Bull probability + VIX + NIFTY 20d trend from Quant Lab / TimeSeries / Yahoo fallback
    hmm_bull_prob = 0.5
    vix = 15.0
    nifty_ret_20d = 0.0

    ql = get_portfolio_state("portfolio_quant_lab_v1") or {}
    if isinstance(ql, dict):
        hmm = ql.get("hmm_regime") or {}
        if hmm.get("bull_prob") is not None:
            hmm_bull_prob = float(hmm["bull_prob"])
            if hmm_bull_prob > 1.0:
                hmm_bull_prob /= 100.0
        elif str(hmm.get("current_regime") or "").lower().startswith("bull"):
            hmm_bull_prob = 0.72
        elif str(hmm.get("current_regime") or "").lower().startswith("bear"):
            hmm_bull_prob = 0.28
        mi = ql.get("market_inputs") or {}
        if mi.get("india_vix"):
            vix = float(mi["india_vix"])
        if mi.get("nifty_20d_return_pct") is not None:
            nifty_ret_20d = float(mi["nifty_20d_return_pct"])

    # Refresh live VIX / NIFTY 20d return lightly if still at defaults
    if vix == 15.0 or nifty_ret_20d == 0.0:
        try:
            import yfinance as yf

            if nifty_ret_20d == 0.0:
                nh = yf.Ticker("^NSEI").history(period="2mo")["Close"].dropna()
                if len(nh) >= 21:
                    nifty_ret_20d = float((nh.iloc[-1] / nh.iloc[-21] - 1.0) * 100.0)
            if vix == 15.0:
                vh = yf.Ticker("^INDIAVIX").history(period="5d")["Close"].dropna()
                if len(vh) >= 1:
                    vix = float(vh.iloc[-1])
        except Exception:
            pass

    # 2. Fluid breadth
    fluid_breadth = 0.0
    fl = fluid_data or get_portfolio_state("fluid_dynamics_v1") or {}
    if isinstance(fl, dict):
        stocks = fl.get("stocks") or []
        if stocks:
            bullish = sum(1 for s in stocks if s.get("fluid_verdict") in ("Venturi Breakout", "Laminar Current"))
            bearish = sum(1 for s in stocks if s.get("fluid_verdict") in ("Free-Fall", "Turbulent Chop", "Laminar Downtrend"))
            fluid_breadth = _clip((bullish - bearish) / max(len(stocks), 1) * 2.0, -1.0, 1.0)

    # 3. Global Echo NIFTY cue
    global_cue_pct = 0.0
    ge = global_echo_data or get_portfolio_state("global_echo_v1") or {}
    if isinstance(ge, dict):
        nifty_echo = ge.get("nifty") or {}
        if isinstance(nifty_echo, dict) and nifty_echo.get("pred_gap_pct") is not None:
            global_cue_pct = float(nifty_echo["pred_gap_pct"])
        else:
            # Fallback: average predicted gap across modeled stocks
            stks = ge.get("stocks") or []
            preds = [float(s["pred_gap_pct"]) for s in stks if s.get("pred_gap_pct") is not None]
            if preds:
                global_cue_pct = float(np.mean(preds))

    x_hmm = _clip(2.0 * hmm_bull_prob - 1.0, -1.0, 1.0)
    x_vix = _clip((vix - 15.0) / 5.0, -2.0, 2.0)
    x_trend = _clip(nifty_ret_20d / 5.0, -2.0, 2.0)
    x_fluid = _clip(fluid_breadth, -1.0, 1.0)
    x_global = _clip(global_cue_pct / 1.0, -2.0, 2.0)

    vec = [1.0, round(x_hmm, 4), round(x_vix, 4), round(x_trend, 4), round(x_fluid, 4), round(x_global, 4)]

    # Human-readable regime badge
    vol_lbl = "High-VIX" if vix >= 18.0 else ("Calm" if vix <= 14.5 else "Normal-Vol")
    dir_lbl = "Bull" if (x_hmm > 0.15 or nifty_ret_20d >= 1.5) else ("Bear" if (x_hmm < -0.15 or nifty_ret_20d <= -1.5) else "Sideways")
    label = f"{vol_lbl} {dir_lbl}"

    return {
        "vec": vec,
        "label": label,
        "raw": {
            "hmm_bull_prob_pct": round(hmm_bull_prob * 100.0, 1),
            "india_vix": round(vix, 2),
            "nifty_20d_pct": round(nifty_ret_20d, 2),
            "fluid_breadth": round(fluid_breadth, 2),
            "global_cue_pct": round(global_cue_pct, 2),
        },
    }


def score_arms(st: dict[str, Any], ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """Compute LinUCB expected reward, exploration bonus, UCB score, and softmax allocation weight per arm."""
    x = np.array(ctx["vec"], dtype=float)
    alpha = float(st.get("alpha", UCB_ALPHA))
    temp = float(st.get("temperature", SOFTMAX_TEMP))

    rows: list[dict[str, Any]] = []
    ucbs: list[float] = []
    for aid in ARM_IDS:
        arm = st["arms"][aid]
        A = np.array(arm["A"], dtype=float)
        b = np.array(arm["b"], dtype=float)
        try:
            A_inv = np.linalg.inv(A)
        except np.linalg.LinAlgError:
            A_inv = np.linalg.pinv(A)
        theta = A_inv @ b
        expected = float(theta @ x)
        var = max(0.0, float(x @ A_inv @ x))
        bonus = alpha * math.sqrt(var)
        ucb = expected + bonus
        ucbs.append(ucb)
        rows.append({
            "arm": aid,
            "label": ARM_LABELS.get(aid, aid),
            "pulls": int(arm.get("pulls", 0)),
            "wins": int(arm.get("wins", 0)),
            "win_rate_pct": round(int(arm.get("wins", 0)) / int(arm["pulls"]) * 100.0, 1) if arm.get("pulls", 0) > 0 else None,
            "avg_reward": round(float(arm.get("avg_reward", 0.0)), 3),
            "last_reward": arm.get("last_reward"),
            "expected_reward": round(expected, 3),
            "exploration_bonus": round(bonus, 3),
            "ucb_score": round(ucb, 3),
            "theta": [round(float(v), 3) for v in theta],
        })

    # Softmax over UCB scores -> allocation weights summing to 1.0
    arr = np.array(ucbs, dtype=float)
    logits = (arr - np.max(arr)) / max(temp, 0.1)
    exps = np.exp(logits)
    weights = exps / np.sum(exps)
    for row, w in zip(rows, weights):
        row["weight"] = round(float(w), 4)
        row["weight_pct"] = round(float(w) * 100.0, 1)

    rows.sort(key=lambda r: r["ucb_score"], reverse=True)
    return rows


def update_bandit_from_paper_state(
    paper_state: dict[str, Any],
    current_ctx: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Update LinUCB matrices from every newly completed trading session in the Paper Arena.

    Uses realized daily excess return (arm daily return minus NIFTYBEES benchmark daily return)
    paired strictly with the prior session's recorded context vector (zero look-ahead).
    """
    st = load_bandit_state()
    bench_curve = (paper_state.get("benchmark") or {}).get("equity_curve") or []
    if len(bench_curve) < 2:
        if current_ctx:
            st["last_context"] = current_ctx
            save_bandit_state(st)
        return {"updated_sessions": 0, "total_sessions_learned": len(st["updated_dates"])}

    bench_by_date = {pt["date"]: float(pt["equity"]) for pt in bench_curve}
    dates = sorted(bench_by_date.keys())
    already = set(st.get("updated_dates") or [])
    gamma = float(st.get("gamma", DISCOUNT_GAMMA))

    # Map each arm's equity curve by date
    arm_curves: dict[str, dict[str, float]] = {}
    for aid in ARM_IDS:
        strat = (paper_state.get("strategies") or {}).get(aid) or {}
        arm_curves[aid] = {pt["date"]: float(pt["equity"]) for pt in (strat.get("equity_curve") or [])}

    n_new = 0
    for i in range(1, len(dates)):
        d_prev = dates[i - 1]
        d_curr = dates[i]
        if d_curr in already:
            continue

        b_prev = bench_by_date[d_prev]
        b_curr = bench_by_date[d_curr]
        if b_prev <= 0:
            continue
        bench_ret_pct = (b_curr / b_prev - 1.0) * 100.0

        # Strictly causal context from d_prev (falls back to neutral prior [1, 0, 0, 0, 0, 0] for pre-bandit sessions)
        ctx_entry = (st.get("context_by_date") or {}).get(d_prev)
        x_vec = np.array(ctx_entry["vec"], dtype=float) if ctx_entry else np.array([1.0, 0.0, 0.0, 0.0, 0.0, 0.0], dtype=float)

        any_updated = False
        session_rewards: dict[str, float] = {}
        for aid in ARM_IDS:
            eq_prev = arm_curves[aid].get(d_prev)
            eq_curr = arm_curves[aid].get(d_curr)
            if not (eq_prev and eq_curr and eq_prev > 0):
                continue
            # Skip arms that were flat 100% cash (not joined yet / zero positions)
            if eq_prev == eq_curr and abs(eq_curr - 1_000_000.0) < 1e-6:
                continue
            arm_ret_pct = (eq_curr / eq_prev - 1.0) * 100.0
            alpha_pct = arm_ret_pct - bench_ret_pct
            reward = _clip(alpha_pct / 1.5, -2.0, 2.0)

            arm = st["arms"][aid]
            A = np.array(arm["A"], dtype=float)
            b = np.array(arm["b"], dtype=float)
            A = gamma * A + np.outer(x_vec, x_vec)
            b = gamma * b + reward * x_vec
            arm["A"] = A.tolist()
            arm["b"] = b.tolist()
            arm["pulls"] = int(arm.get("pulls", 0)) + 1
            arm["cumulative_reward"] = round(float(arm.get("cumulative_reward", 0.0)) + reward, 4)
            arm["avg_reward"] = round(arm["cumulative_reward"] / arm["pulls"], 4)
            arm["last_reward"] = round(reward, 3)
            if alpha_pct > 0:
                arm["wins"] = int(arm.get("wins", 0)) + 1
            session_rewards[aid] = round(reward, 3)
            any_updated = True

        if any_updated:
            st["updated_dates"].append(d_curr)
            already.add(d_curr)
            st["history"].append({
                "date": d_curr,
                "context_label": ctx_entry["label"] if ctx_entry else "Neutral Prior",
                "bench_ret_pct": round(bench_ret_pct, 2),
                "rewards": session_rewards,
                "best_arm": max(session_rewards, key=session_rewards.get) if session_rewards else None,
            })
            n_new += 1

    if current_ctx:
        st["last_context"] = current_ctx

    save_bandit_state(st)
    return {
        "updated_sessions": n_new,
        "total_sessions_learned": len(st["updated_dates"]),
    }


def build_bandit_candidates(
    base_cands: dict[str, list[dict[str, Any]]],
    signal_date: str,
    fluid_data: Optional[dict[str, Any]] = None,
    global_echo_data: Optional[dict[str, Any]] = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Use the LinUCB policy in today's market context to select top stock picks across the 8 arms."""
    st = load_bandit_state()
    ctx = extract_market_context(fluid_data=fluid_data, global_echo_data=global_echo_data)
    st["context_by_date"][signal_date] = ctx
    st["last_context"] = ctx
    scored_arms = score_arms(st, ctx)
    save_bandit_state(st)

    weight_map = {a["arm"]: a["weight"] for a in scored_arms}
    top_arms = scored_arms[:3]
    top_arm_summary = ", ".join(f"{a['label']} {a['weight_pct']:.0f}%" for a in top_arms)

    # Aggregate stock scores weighted by RL arm allocation & per-arm rank
    stock_scores: dict[str, float] = {}
    stock_arms: dict[str, list[tuple[str, float, int]]] = {}
    stock_proto: dict[str, dict[str, Any]] = {}

    for aid in ARM_IDS:
        w = weight_map.get(aid, 1.0 / len(ARM_IDS))
        for rank, c in enumerate(base_cands.get(aid, [])[:10], start=1):
            sym = c["symbol"]
            rank_factor = 1.0 + (1.0 / (rank + 1.0))
            contrib = w * rank_factor * 100.0
            stock_scores[sym] = stock_scores.get(sym, 0.0) + contrib
            stock_arms.setdefault(sym, []).append((aid, w, rank))
            # Keep prototype from the highest-weighted arm that picked this stock
            prev = stock_proto.get(sym)
            if prev is None or w > prev["_arm_w"]:
                stock_proto[sym] = {**c, "_arm_w": w}

    out: list[dict[str, Any]] = []
    for sym, tot_score in sorted(stock_scores.items(), key=lambda kv: kv[1], reverse=True):
        proto = stock_proto[sym]
        supporters = sorted(stock_arms[sym], key=lambda t: t[1], reverse=True)
        sup_txt = ", ".join(f"{ARM_LABELS.get(a, a)} (#{r})" for a, _, r in supporters[:3])
        out.append({
            "symbol": sym,
            "sector": proto.get("sector", ""),
            "ref_price": proto["ref_price"],
            "stop_loss": proto["stop_loss"],
            "target": proto["target"],
            "score": round(tot_score, 2),
            "note": f"RL LinUCB [{ctx['label']}] · {sup_txt}",
            "max_hold": proto.get("max_hold", 20),
        })

    meta = {
        "context": ctx,
        "top_arms": top_arm_summary,
        "arms": scored_arms,
    }
    return out, meta


def get_rl_bandit_report(paper_state: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Return the live RL Contextual Bandit brain state for the Paper Trading Arena UI."""
    st = load_bandit_state()
    if paper_state is not None:
        # Ensure any newly closed sessions are reflected in the report
        update_bandit_from_paper_state(paper_state)
        st = load_bandit_state()

    ctx = st.get("last_context") or extract_market_context()
    scored_arms = score_arms(st, ctx)
    total_pulls = sum(a["pulls"] for a in scored_arms)
    sessions_learned = len(st.get("updated_dates") or [])

    phase = (
        "Exploring (early)" if sessions_learned < 5
        else ("Adapting to regimes" if sessions_learned < 20 else "Exploiting learned policy")
    )

    return {
        "algorithm": st.get("algorithm", "Discounted LinUCB Contextual Bandit"),
        "phase": phase,
        "sessions_learned": sessions_learned,
        "total_arm_updates": total_pulls,
        "gamma": st.get("gamma", DISCOUNT_GAMMA),
        "alpha": st.get("alpha", UCB_ALPHA),
        "temperature": st.get("temperature", SOFTMAX_TEMP),
        "current_context": ctx,
        "arms": scored_arms,
        "recent_updates": list(reversed((st.get("history") or [])[-10:])),
        "updated_at": st.get("updated_at"),
    }
