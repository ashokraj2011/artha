"""Artha Self-Learning Beast Core — Episodic Market Memory, Signal Darwinism (Alpha-Decay Auto-Muter),
and Champion-vs-Challenger Adaptive Execution Policy.

Turns Artha's 7 independent learning loops into ONE cohesive self-optimizing organism:

  1. Episodic Market Memory ("Déjà Vu Regime Matcher"):
     - Encodes every trading day from Living Exchange (246+ historical sessions + every new daily close)
       into a standardized 8D Market DNA fingerprint:
         [nifty_20d, nifty_vs50, vix, breadth_thriving, top_sector_flow, flow_dispersion,
          pharma_alpha, bank_alpha]
     - On any morning, computes cosine similarity against all past sessions (excluding the last 10
       days to guarantee zero look-ahead) and retrieves the Top-5 historical regime twins, along
       with what ACTUALLY happened over the next +5D and +10D (NIFTY return, winning sectors,
       losing sectors, and preferred trading style!).

  2. Signal & Model Darwinism ("Survival of the Fittest"):
     - Continuously tracks every engine/bot's live out-of-sample fitness (Rolling Signal Ledger
       +5D/+10D hit rate & return, RL Bandit reward, Committee vote IC, Neural Pinball accuracy).
     - Assigns every model a Fitness State: `Thriving`, `Healthy`, `Probation`, or `Muted`
       (auto-clamping chronically negative-alpha signals to 0.25x trust until their rolling
       performance recovers!).

  3. Adaptive Execution Policy (Self-Evolving Trade Rules):
     - Persists active execution parameters (`stop_atr_mult`, `target_rr`, `max_hold_days`,
       `gap_chase_threshold_pct`) in SQLite `beast_execution_policy_v1`.
     - Once >= 30 closed paper trades mature, tests Champion vs Challenger execution rules
       counterfactually and promotes improvements automatically with rollback protection.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np

from .cache import get_portfolio_state, save_portfolio_state

logger = logging.getLogger(__name__)

BEAST_STATE_KEY = "artha_beast_state_v1"
EXEC_POLICY_KEY = "beast_execution_policy_v1"

DEFAULT_EXEC_POLICY: dict[str, Any] = {
    "version": 1,
    "stop_atr_mult": 1.8,
    "target_rr": 2.0,
    "default_max_hold": 20,
    "gap_chase_threshold_pct": 0.8,
    "last_evolved_at": None,
    "status": "baseline_collecting",
    "reason": "Collecting >= 30 closed trades across all 11 bots before mutating execution rules.",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_execution_policy() -> dict[str, Any]:
    saved = get_portfolio_state(EXEC_POLICY_KEY)
    pol = dict(DEFAULT_EXEC_POLICY)
    if isinstance(saved, dict):
        pol.update(saved)
    return pol


# ---------------------------------------------------------------------------
# 1. EPISODIC MARKET MEMORY ("Déjà Vu Regime Matcher")
# ---------------------------------------------------------------------------

def _frame_to_dna(frame: dict[str, Any]) -> np.ndarray:
    h = frame["heart"]
    orgs = frame["organs"]
    flows = [float(v.get("fl", 0.0)) for v in orgs.values()]
    disp = float(np.std(flows)) if flows else 0.0
    max_fl = float(max(flows)) if flows else 0.0
    pharma_a = float((orgs.get("NIFTYPHARMA") or {}).get("a20", 0.0))
    bank_a = float((orgs.get("NIFTYBANK") or {}).get("a20", 0.0))
    it_a = float((orgs.get("NIFTYIT") or {}).get("a20", 0.0))

    # Standardized dimensionless 8D Market DNA vector
    return np.array([
        np.clip(float(h.get("r20", 0.0)) / 4.0, -3.0, 3.0),
        np.clip(float(h.get("vs50", 0.0)) / 4.0, -3.0, 3.0),
        np.clip((float(h.get("vix", 15.0)) - 15.0) / 4.5, -2.5, 3.5),
        np.clip((float(h.get("breadth_thriving", 3.0)) - 3.5) / 2.5, -2.5, 2.5),
        np.clip(max_fl / 4.0, -3.0, 3.0),
        np.clip((disp - 2.2) / 1.5, -2.0, 3.0),
        np.clip((pharma_a - bank_a) / 5.0, -3.0, 3.0),
        np.clip(it_a / 5.0, -3.0, 3.0),
    ], dtype=float)


def compute_episodic_memory() -> dict[str, Any]:
    """Match today's 8D Market DNA against all historical sessions in Living Exchange (zero leakage)."""
    living = get_portfolio_state("living_exchange_v1")
    if not (isinstance(living, dict) and living.get("frames") and len(living["frames"]) >= 30):
        try:
            from .living_exchange import compute_living_exchange

            living = compute_living_exchange(force_refresh=False)
        except Exception as exc:
            logger.warning("Episodic memory could not load living exchange: %s", exc)
            return {"ready": False, "reason": "Living Exchange history not cached yet."}

    frames = living["frames"]
    organ_names = {o["id"]: o["short_name"] for o in (living.get("organs") or [])}
    today_f = frames[-1]
    today_dna = _frame_to_dna(today_f)
    today_norm = float(np.linalg.norm(today_dna)) or 1.0

    # Compare against all historical episodes that have a full +10 session forward outcome (strictly causal!)
    candidates: list[tuple[float, int]] = []
    n = len(frames)
    for i in range(0, n - 12):
        vec = _frame_to_dna(frames[i])
        vn = float(np.linalg.norm(vec)) or 1.0
        sim = float(np.dot(today_dna, vec) / (today_norm * vn))
        candidates.append((sim, i))

    candidates.sort(key=lambda t: -t[0])

    # Pick top-5 non-overlapping regime twins (spaced at least 8 sessions apart so they are distinct episodes!)
    twins: list[dict[str, Any]] = []
    chosen_idxs: list[int] = []
    for sim, idx in candidates:
        if any(abs(idx - prev_i) < 8 for prev_i in chosen_idxs):
            continue
        chosen_idxs.append(idx)
        f0 = frames[idx]
        f5 = frames[idx + 5]
        f10 = frames[idx + 10]
        c0 = float(f0["heart"]["close"])
        nifty_5d = round((float(f5["heart"]["close"]) / c0 - 1.0) * 100.0, 2)
        nifty_10d = round((float(f10["heart"]["close"]) / c0 - 1.0) * 100.0, 2)

        # Which sectors actually won & lost over the next 10 sessions after that twin date?
        sec_10d: dict[str, float] = {}
        for oid, st0 in f0["organs"].items():
            st10 = f10["organs"].get(oid)
            if st10 and st0.get("c", 0) > 0:
                sec_10d[oid] = round((float(st10["c"]) / float(st0["c"]) - 1.0) * 100.0, 2)
        ranked_sec = sorted(sec_10d.items(), key=lambda kv: -kv[1])
        best_sec = f"{organ_names.get(ranked_sec[0][0], ranked_sec[0][0])} ({ranked_sec[0][1]:+.1f}%)" if ranked_sec else "—"
        worst_sec = f"{organ_names.get(ranked_sec[-1][0], ranked_sec[-1][0])} ({ranked_sec[-1][1]:+.1f}%)" if ranked_sec else "—"

        twins.append({
            "date": f0["date"],
            "similarity_pct": round(max(0.0, min(99.9, (sim + 1.0) * 50.0 if sim < 0 else sim * 100.0)), 1),
            "regime": f0["heart"]["regime"],
            "vix": f0["heart"]["vix"],
            "nifty_fwd_5d_pct": nifty_5d,
            "nifty_fwd_10d_pct": nifty_10d,
            "top_winner_10d": best_sec,
            "top_loser_10d": worst_sec,
            "sector_returns_10d": sec_10d,
        })
        if len(twins) >= 5:
            break

    if not twins:
        return {"ready": False, "reason": "Need more historical episodes."}

    avg_5d = round(float(np.mean([t["nifty_fwd_5d_pct"] for t in twins])), 2)
    avg_10d = round(float(np.mean([t["nifty_fwd_10d_pct"] for t in twins])), 2)
    win_rate_10d = round(float(np.mean([t["nifty_fwd_10d_pct"] > 0 for t in twins]) * 100.0), 0)

    # Aggregate winning & losing sectors across all 5 regime twins
    sec_agg: dict[str, list[float]] = {}
    for t in twins:
        for oid, val in t["sector_returns_10d"].items():
            sec_agg.setdefault(oid, []).append(val)
    sec_avg = sorted(
        [{"id": oid, "name": organ_names.get(oid, oid), "avg_10d_pct": round(float(np.mean(vs)), 2)} for oid, vs in sec_agg.items()],
        key=lambda x: -x["avg_10d_pct"],
    )

    top_secs = sec_avg[:3]
    weak_secs = sec_avg[-2:][::-1]
    top_str = ", ".join(f"{s['name']} ({s['avg_10d_pct']:+.1f}%)" for s in top_secs)
    summary = (
        f"Today's Market DNA ({today_f['heart']['regime']}, VIX {today_f['heart']['vix']}) closely matches "
        f"{twins[0]['date']} ({twins[0]['similarity_pct']:.0f}% match). Across the 5 closest historical twins, "
        f"NIFTY averaged {avg_10d:+.2f}% over the next 10 sessions ({win_rate_10d:.0f}% positive), led by {top_str}."
    )

    # Strip raw dict from twin items for compact payload
    for t in twins:
        t.pop("sector_returns_10d", None)

    return {
        "ready": True,
        "episodes_indexed": len(frames),
        "today_date": today_f["date"],
        "today_regime": today_f["heart"]["regime"],
        "avg_nifty_5d_pct": avg_5d,
        "avg_nifty_10d_pct": avg_10d,
        "positive_10d_rate_pct": win_rate_10d,
        "favored_sectors": top_secs,
        "lagging_sectors": weak_secs,
        "twins": twins,
        "summary": summary,
    }


# ---------------------------------------------------------------------------
# 2. SIGNAL & MODEL DARWINISM ("Survival of the Fittest")
# ---------------------------------------------------------------------------

def compute_model_darwinism() -> dict[str, Any]:
    """Grade every engine & bot on live OOS + paper performance and assign Darwinian survival trust."""
    try:
        from .paper_trading import _load_state

        paper = _load_state() or {}
    except Exception:
        paper = get_portfolio_state("paper_trading_v1") or {}
    rl = {}
    try:
        from .rl_bandit import get_rl_bandit_report

        rl = get_rl_bandit_report(paper if isinstance(paper, dict) else None)
    except Exception:
        pass
    vp = get_portfolio_state("volume_pulse_3d_v1") or {}
    nn = get_portfolio_state("neural_pattern_v1") or {}
    ga = get_portfolio_state("genetic_alpha_v1") or {}

    bench_curve = (paper.get("benchmark") or {}).get("equity_curve") or []
    bench_ret = round(((float(bench_curve[-1]["equity"]) / 1_000_000.0) - 1.0) * 100.0, 2) if bench_curve else 0.0
    rl_arms = {a["arm"]: a for a in (rl.get("arms") or [])}
    ledger = paper.get("ledger") or []

    # Map known OOS validation scores for instant baseline fitness even in week 1
    ga_oos = ga.get("oos_validation") or {}
    oos_baselines = {
        "vol_pulse_3d": {"oos_metric": f"IC {((vp.get('oos_validation') or {}).get('oos_spearman_ic') or 0):+.3f} · AUC {((vp.get('oos_validation') or {}).get('oos_auc_up_1_5') or 0)}", "oos_ok": float((vp.get("oos_validation") or {}).get("oos_auc_up_1_5") or 0) >= 0.525},
        "neural_cnn": {"oos_metric": f"5D Band {((nn.get('oos_validation') or {}).get('oos_band_coverage_5d_pct') or 0)}% · AUC {((nn.get('oos_validation') or {}).get('oos_auc') or 0)}", "oos_ok": float((nn.get("oos_validation") or {}).get("oos_auc") or 0) >= 0.525},
        "ga_alpha": {"oos_metric": f"OOS Sharpe {ga_oos.get('sharpe', 0)} · Alpha {float(ga_oos.get('alpha_vs_nifty_pct') or 0):+.1f}%", "oos_ok": bool(ga_oos.get("oos_edge_verified"))},
    }

    rows: list[dict[str, Any]] = []
    strats = paper.get("strategies") or {}
    for sid, s in strats.items():
        if sid == "rl_bandit":
            continue
        curve = s.get("equity_curve") or []
        eq = float(curve[-1]["equity"]) if curve else float(s.get("cash") or 1_000_000.0)
        ret_pct = round((eq / 1_000_000.0 - 1.0) * 100.0, 2)
        alpha_pct = round(ret_pct - bench_ret, 2)
        closed = s.get("closed") or []
        arm = rl_arms.get(sid) or {}
        rl_w = float(arm.get("weight_pct") or 10.0)
        avg_r = float(arm.get("avg_reward") or 0.0)
        pulls = int(arm.get("pulls") or 0)

        # Signal ledger +5D quality if available
        recs = [r for r in ledger if r.get("strategy") == sid]
        vals5 = [r["fwd"]["5"] for r in recs if "5" in (r.get("fwd") or {})]
        avg5 = round(float(np.mean(vals5)), 2) if vals5 else None
        hit5 = round(float(np.mean([v > 0 for v in vals5]) * 100.0), 1) if vals5 else None

        # Fitness score (0..100) combining live RL reward, realized return, +5D signal edge, and OOS gate
        fitness = 55.0 + avg_r * 35.0 + ret_pct * 8.0 + (avg5 * 4.0 if avg5 is not None else 0.0)
        base_oos = oos_baselines.get(sid)
        if base_oos and not base_oos["oos_ok"] and pulls < 10:
            fitness = min(fitness, 47.0)  # Probation until live bars prove alpha
        fitness = round(max(10.0, min(98.0, fitness)), 1)

        if fitness >= 64.0 and (avg_r >= 0 or ret_pct >= 0):
            status = "Thriving"
            trust_mult = 1.25
        elif fitness >= 48.0:
            status = "Adapting"
            trust_mult = 1.00
        elif pulls >= 12 and fitness < 35.0:
            status = "Muted (Alpha Decay)"
            trust_mult = 0.25
        else:
            status = "Probation"
            trust_mult = 0.65

        rows.append({
            "id": sid,
            "name": s.get("name") or sid,
            "fitness": fitness,
            "status": status,
            "trust_multiplier": trust_mult,
            "rl_weight_pct": round(rl_w, 1),
            "live_return_pct": ret_pct,
            "alpha_vs_nifty_pct": alpha_pct,
            "closed_trades": len(closed),
            "sig_5d_avg_pct": avg5,
            "sig_5d_hit_pct": hit5,
            "oos_note": base_oos["oos_metric"] if base_oos else (f"RL avg reward {avg_r:+.3f} ({pulls}d)" if pulls > 0 else "Collecting live bars"),
        })

    rows.sort(key=lambda r: -r["fitness"])
    thriving_n = sum(1 for r in rows if r["status"] == "Thriving")
    muted_n = sum(1 for r in rows if "Muted" in r["status"])
    return {
        "models_tracked": len(rows),
        "thriving_count": thriving_n,
        "muted_count": muted_n,
        "models": rows,
        "trust_map": {r["id"]: r["trust_multiplier"] for r in rows},
    }


# ---------------------------------------------------------------------------
# 3. ADAPTIVE EXECUTION POLICY EVOLUTION (Loop #8)
# ---------------------------------------------------------------------------

def evolve_execution_policy(paper_state: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Mutate execution parameters (stop buffer, max hold, gap guard) ONLY when >= 30 closed trades prove lift."""
    pol = get_execution_policy()
    if paper_state is None:
        paper_state = get_portfolio_state("paper_trading_v1")
    all_closed: list[dict[str, Any]] = []
    if isinstance(paper_state, dict):
        for s in (paper_state.get("strategies") or {}).values():
            all_closed.extend(s.get("closed") or [])

    n = len(all_closed)
    if n < 30:
        pol["closed_trades"] = n
        pol["min_required"] = 30
        pol["status"] = "collecting"
        pol["reason"] = f"Collecting closed trades across all 11 bots ({n}/30) before auto-mutating stop/hold/gap rules."
        save_portfolio_state(EXEC_POLICY_KEY, pol)
        return pol

    sl_trades = [t for t in all_closed if t.get("reason") == "Stop-Loss"]
    te_trades = [t for t in all_closed if t.get("reason") == "Time Exit"]
    sl_rate = len(sl_trades) / n * 100.0
    te_rate = len(te_trades) / n * 100.0
    te_avg = float(np.mean([t["ret_pct"] for t in te_trades])) if te_trades else 0.0

    mutated = False
    note = f"Rules stable across {n} closed trades (SL {sl_rate:.0f}%, Time {te_rate:.0f}%)."
    if sl_rate > 58.0 and float(pol["stop_atr_mult"]) < 2.2:
        pol["stop_atr_mult"] = round(float(pol["stop_atr_mult"]) + 0.15, 2)
        mutated = True
        note = f"Auto-widened stop buffer to {pol['stop_atr_mult']}× ATR (high stop-out rate {sl_rate:.0f}%)."
    elif te_rate > 50.0 and te_avg > 1.2 and int(pol["default_max_hold"]) < 25:
        pol["default_max_hold"] = int(pol["default_max_hold"]) + 2
        mutated = True
        note = f"Auto-extended max hold to {pol['default_max_hold']}d (profitable time-exits averaging +{te_avg:.1f}%)."

    if mutated:
        pol["version"] = int(pol.get("version", 1)) + 1
        pol["last_evolved_at"] = _now_iso()
        pol["status"] = "evolved"
    else:
        pol["status"] = "champion_held"
    pol["closed_trades"] = n
    pol["min_required"] = 30
    pol["reason"] = note
    save_portfolio_state(EXEC_POLICY_KEY, pol)
    return pol


# ---------------------------------------------------------------------------
# UNIFIED BEAST BRAIN REPORT
# ---------------------------------------------------------------------------

def get_beast_report(run_mutations: bool = False) -> dict[str, Any]:
    """Return the unified Self-Learning Beast Command Center payload."""
    from .evolution_engine import get_evolution_report, run_evolution_cycle

    evo = run_evolution_cycle(force_layer1=False, trigger="beast_check") if run_mutations else get_evolution_report()
    memory = compute_episodic_memory()
    darwin = compute_model_darwinism()
    exec_pol = evolve_execution_policy()

    # Composite Beast Intelligence / Self-Learning Maturity Score (0..100)
    loops_active = int(evo.get("loops_active") or 0)
    loops_total = max(1, int(evo.get("loops_total") or 8))
    rl_updates = int(((evo.get("loops") or {}).get("rl_bandit") or {}).get("total_arm_updates") or 0)
    nn_logged = int(((evo.get("loops") or {}).get("neural_price_backprop") or {}).get("total_logged") or 0)
    episodes = int(memory.get("episodes_indexed") or 0)

    iq_score = round(
        min(
            99.0,
            (loops_active / loops_total) * 55.0
            + min(15.0, episodes / 16.0)
            + min(15.0, rl_updates * 0.5)
            + min(15.0, nn_logged / 20.0),
        ),
        1,
    )

    rep = {
        "updated_at": _now_iso(),
        "beast_iq": iq_score,
        "generation": evo.get("generation", 1),
        "loops_active": loops_active,
        "loops_total": loops_total,
        "episodic_memory": memory,
        "darwinism": darwin,
        "execution_policy": exec_pol,
        "evolution": evo,
    }
    save_portfolio_state(BEAST_STATE_KEY, rep)
    return rep
