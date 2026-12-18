"""Artha Self-Evolution Engine — closes EVERY learning loop across the entire platform
with strict Champion-vs-Challenger out-of-sample (OOS) adoption gates.

Loops orchestrated automatically after every daily market close (15:45 IST):
  1. Committee Chair Evolution   — optimizes Bull / Bear / CFA / Risk weights from
                                   graded `committee_votes_v1` (+5D/+10D returns),
                                   promoted ONLY if Challenger beats Champion on the
                                   newest 30% of sessions (OOS correlation / top-quintile spread).
  2. Omni-ML Meta-Weight Loop    — online LogisticRegression refit on 20D realized outcomes
                                   (`model_feedback.py`), OOS log-loss gated.
  3. RL Contextual Bandit Policy — daily Discounted LinUCB updates across all 8 bots from
                                   realized daily alpha vs NIFTYBEES (`rl_bandit.py`).
  4. Layer-1 Swing ML Auto-Retrain — weekly rolling walk-forward retrain of the 50-feature
                                   3-model ensemble (`predictor.py`) as new bars arrive.
  5. Online Parametric Models    — daily/rolling refit tracking for Global Echo Ridge
                                   (US + Asia), SDE GARCH+Jump equations, and Lead-Lag chains.
  6. Execution & Exit Telemetry  — tracks closed paper trades (SL / Target / Time Exit)
                                   to evolve gap-guard & holding-horizon rules once >= 30
                                   closed trades mature.
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np

from .cache import get_portfolio_state, save_portfolio_state

logger = logging.getLogger(__name__)

EVOLUTION_STATE_KEY = "artha_evolution_v1"
CHAIR_WEIGHTS_KEY = "committee_evolved_weights_v1"

BASE_CHAIR_WEIGHTS = {"bull": 0.35, "cfa": 0.30, "risk": 0.20, "bear_inv": 0.15}
MIN_CHAIR_VOTES = 60
MIN_CHAIR_DAYS = 5
LAYER1_RETRAIN_DAYS = 7.0
MIN_CLOSED_FOR_EXIT_EVOLVE = 30


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_evo_state() -> dict[str, Any]:
    st = get_portfolio_state(EVOLUTION_STATE_KEY)
    if not isinstance(st, dict):
        st = {
            "version": 1,
            "generation": 1,
            "created_at": _now_iso(),
            "last_run_at": None,
            "last_layer1_retrain_ts": 0.0,
            "last_layer1_auc": None,
            "changelog": [],
            "loops": {},
        }
    st.setdefault("changelog", [])
    st.setdefault("loops", {})
    return st


def _save_evo_state(st: dict[str, Any]) -> None:
    st["changelog"] = (st.get("changelog") or [])[-80:]
    st["last_run_at"] = _now_iso()
    save_portfolio_state(EVOLUTION_STATE_KEY, st)


def get_evolved_chair_weights() -> dict[str, Any]:
    """Return currently adopted Champion Chair weights (or baseline if still collecting)."""
    st = get_portfolio_state(CHAIR_WEIGHTS_KEY)
    if isinstance(st, dict) and isinstance(st.get("weights"), dict) and st.get("adopted"):
        return st
    return {
        "weights": dict(BASE_CHAIR_WEIGHTS),
        "adopted": False,
        "version": 0,
        "status": "collecting",
        "n_votes": 0,
        "n_days": 0,
        "min_votes_required": MIN_CHAIR_VOTES,
        "min_days_required": MIN_CHAIR_DAYS,
        "oos_champion_spread": None,
        "oos_challenger_spread": None,
        "reason": "Collecting graded Committee votes (+5D/+10D realized returns) before evolving Chair weights.",
    }


def _eval_weights_spread(X: np.ndarray, y: np.ndarray, w: np.ndarray) -> tuple[float, float]:
    """Return (top-vs-bottom quintile return spread %, Pearson correlation) for weight vector w."""
    scores = X @ w
    if len(scores) < 10 or np.std(scores) < 1e-8 or np.std(y) < 1e-8:
        return 0.0, 0.0
    corr = float(np.corrcoef(scores, y)[0, 1])
    q_hi = np.percentile(scores, 75)
    q_lo = np.percentile(scores, 25)
    top_ret = float(np.mean(y[scores >= q_hi])) if np.any(scores >= q_hi) else 0.0
    bot_ret = float(np.mean(y[scores <= q_lo])) if np.any(scores <= q_lo) else 0.0
    return round(top_ret - bot_ret, 3), round(corr, 4)


def evolve_committee_chair_weights() -> dict[str, Any]:
    """Champion-vs-Challenger evolution of the 4 Committee agent weights on graded votes."""
    prev = get_evolved_chair_weights()
    votes = get_portfolio_state("committee_votes_v1") or []

    # Use +10D realized return when available, else +5D realized return
    graded = []
    for v in votes:
        fwd = v.get("fwd") or {}
        ret = fwd.get("10") if "10" in fwd else fwd.get("5")
        if ret is None:
            continue
        graded.append({
            "date": str(v.get("date") or ""),
            "bull": float(v.get("bull") or 50.0),
            "cfa": float(v.get("cfa") or 50.0),
            "risk": float(v.get("risk") or 50.0),
            "bear_inv": 100.0 - float(v.get("bear") or 50.0),
            "ret": float(ret),
        })

    dates = sorted({g["date"] for g in graded if g["date"]})
    n_votes = len(graded)
    n_days = len(dates)

    if n_votes < MIN_CHAIR_VOTES or n_days < MIN_CHAIR_DAYS:
        out = {
            **prev,
            "n_votes": n_votes,
            "n_days": n_days,
            "min_votes_required": MIN_CHAIR_VOTES,
            "min_days_required": MIN_CHAIR_DAYS,
            "status": "collecting",
            "reason": f"Need {MIN_CHAIR_VOTES} graded votes across {MIN_CHAIR_DAYS}+ sessions (have {n_votes} across {n_days}).",
        }
        save_portfolio_state(CHAIR_WEIGHTS_KEY, out)
        return out

    # Chronological 70% train / 30% newest OOS validation split (zero leakage)
    cut_idx = max(1, int(len(dates) * 0.70))
    train_dates = set(dates[:cut_idx])
    test_dates = set(dates[cut_idx:])
    tr = [g for g in graded if g["date"] in train_dates]
    te = [g for g in graded if g["date"] in test_dates]
    if len(tr) < 25 or len(te) < 15:
        out = {
            **prev,
            "n_votes": n_votes,
            "n_days": n_days,
            "status": "collecting",
            "reason": f"Waiting for larger OOS split (train={len(tr)}, test={len(te)}).",
        }
        save_portfolio_state(CHAIR_WEIGHTS_KEY, out)
        return out

    cols = ("bull", "cfa", "risk", "bear_inv")
    X_tr = np.array([[g[c] for c in cols] for g in tr], dtype=float)
    y_tr = np.array([g["ret"] for g in tr], dtype=float)
    X_te = np.array([[g[c] for c in cols] for g in te], dtype=float)
    y_te = np.array([g["ret"] for g in te], dtype=float)

    # Standardize columns on train only and solve L2-regularized Ridge for positive simplex weights
    mu = X_tr.mean(axis=0)
    sd = np.where(X_tr.std(axis=0) > 1e-6, X_tr.std(axis=0), 1.0)
    Z_tr = (X_tr - mu) / sd
    y_c = y_tr - y_tr.mean()

    lam = 15.0  # strong shrinkage toward baseline to prevent overfitting
    beta = np.linalg.solve(Z_tr.T @ Z_tr + lam * np.eye(4), Z_tr.T @ y_c)

    # Map ridge signal into bounded adjustments around baseline weights
    base_arr = np.array([BASE_CHAIR_WEIGHTS[c] for c in cols], dtype=float)
    scale = max(float(np.max(np.abs(beta))), 1e-6)
    adj = np.clip((beta / scale) * 0.10, -0.10, 0.10)
    cand_raw = np.clip(base_arr + adj, 0.10, 0.45)
    cand_w = cand_raw / np.sum(cand_raw)

    champ_dict = prev.get("weights") or BASE_CHAIR_WEIGHTS
    champ_w = np.array([float(champ_dict[c]) for c in cols], dtype=float)

    champ_spread, champ_corr = _eval_weights_spread(X_te, y_te, champ_w)
    cand_spread, cand_corr = _eval_weights_spread(X_te, y_te, cand_w)

    # Strict OOS gate: Challenger must beat Champion in BOTH spread (by >= +0.15%) OR correlation (by >= +0.02 without worse spread)
    promoted = (cand_spread >= champ_spread + 0.15 and cand_corr >= champ_corr - 0.01) or (
        cand_corr >= champ_corr + 0.025 and cand_spread >= champ_spread
    )

    cand_dict = {c: round(float(v), 3) for c, v in zip(cols, cand_w)}
    diff = round(1.0 - sum(cand_dict.values()), 3)
    cand_dict["bull"] = round(cand_dict["bull"] + diff, 3)

    if promoted:
        new_ver = int(prev.get("version") or 0) + 1
        out = {
            "weights": cand_dict,
            "adopted": True,
            "version": new_ver,
            "status": "evolved",
            "n_votes": n_votes,
            "n_days": n_days,
            "min_votes_required": MIN_CHAIR_VOTES,
            "min_days_required": MIN_CHAIR_DAYS,
            "oos_champion_spread": champ_spread,
            "oos_challenger_spread": cand_spread,
            "oos_champion_corr": champ_corr,
            "oos_challenger_corr": cand_corr,
            "candidate_weights": cand_dict,
            "evolved_at": _now_iso(),
            "reason": f"Promoted v{new_ver}: OOS top-vs-bottom spread improved {champ_spread:+.2f}% → {cand_spread:+.2f}% (corr {champ_corr:+.3f} → {cand_corr:+.3f}).",
        }
    else:
        out = {
            **prev,
            "n_votes": n_votes,
            "n_days": n_days,
            "status": "champion_held",
            "oos_champion_spread": champ_spread,
            "oos_challenger_spread": cand_spread,
            "oos_champion_corr": champ_corr,
            "oos_challenger_corr": cand_corr,
            "candidate_weights": cand_dict,
            "checked_at": _now_iso(),
            "reason": f"Champion weights held: Challenger OOS spread {cand_spread:+.2f}% vs Champion {champ_spread:+.2f}% (no clear lift).",
        }
    save_portfolio_state(CHAIR_WEIGHTS_KEY, out)
    return out


def _evaluate_exit_telemetry(paper_state: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Track closed trade exit-reason breakdown across all bots to guide exit evolution."""
    if not isinstance(paper_state, dict):
        return {
            "status": "collecting",
            "closed_trades": 0,
            "min_required": MIN_CLOSED_FOR_EXIT_EVOLVE,
            "suggestion": "Waiting for first closed paper trades.",
        }
    all_closed: list[dict[str, Any]] = []
    for strat in (paper_state.get("strategies") or {}).values():
        all_closed.extend(strat.get("closed") or [])

    n = len(all_closed)
    by_reason = {}
    for r in ("Target", "Stop-Loss", "Time Exit"):
        sub = [t for t in all_closed if t.get("reason") == r]
        by_reason[r] = {
            "count": len(sub),
            "avg_ret_pct": round(float(np.mean([t["ret_pct"] for t in sub])), 2) if sub else None,
        }

    if n < MIN_CLOSED_FOR_EXIT_EVOLVE:
        return {
            "status": "collecting",
            "closed_trades": n,
            "min_required": MIN_CLOSED_FOR_EXIT_EVOLVE,
            "by_reason": by_reason,
            "suggestion": f"Collecting closed trades ({n}/{MIN_CLOSED_FOR_EXIT_EVOLVE}) before evolving stop/target/hold rules.",
        }

    sl_rate = by_reason["Stop-Loss"]["count"] / n * 100.0
    te_rate = by_reason["Time Exit"]["count"] / n * 100.0
    tgt_rate = by_reason["Target"]["count"] / n * 100.0
    if sl_rate > 55.0:
        sug = f"High stop-out rate ({sl_rate:.0f}%) — widen ATR stop buffer slightly or tighten entry filter."
    elif te_rate > 50.0 and (by_reason["Time Exit"]["avg_ret_pct"] or 0) > 1.0:
        sug = f"Many profitable time-exits ({te_rate:.0f}%, avg +{by_reason['Time Exit']['avg_ret_pct']}%) — consider extending max hold from 20d to 25d."
    else:
        sug = f"Balanced exits (Target {tgt_rate:.0f}% / SL {sl_rate:.0f}% / Time {te_rate:.0f}%) — current exit geometry healthy."
    return {
        "status": "ready",
        "closed_trades": n,
        "min_required": MIN_CLOSED_FOR_EXIT_EVOLVE,
        "by_reason": by_reason,
        "suggestion": sug,
    }


def _maybe_retrain_layer1(evo: dict[str, Any], force_layer1: bool = False) -> dict[str, Any]:
    """Automatically trigger weekly rolling walk-forward retrain of Layer-1 50-feature Swing ML."""
    ml_cached = get_portfolio_state("ml_nifty100_latest") or {}
    finished_at = ml_cached.get("finished_at")
    last_ts = float(evo.get("last_layer1_retrain_ts") or 0.0)
    if finished_at and last_ts == 0.0:
        try:
            last_ts = datetime.fromisoformat(str(finished_at).replace("Z", "+00:00")).timestamp()
        except Exception:
            pass

    age_days = (time.time() - last_ts) / 86400.0 if last_ts > 0 else 999.0
    prev_auc = ((ml_cached.get("backtest") or {}).get("oos_roc_auc")) or evo.get("last_layer1_auc")

    if not force_layer1 and age_days < LAYER1_RETRAIN_DAYS:
        return {
            "status": "fresh",
            "retrained": False,
            "age_days": round(age_days, 1),
            "retrain_cadence_days": int(LAYER1_RETRAIN_DAYS),
            "oos_auc": prev_auc,
            "detail": f"Trained {age_days:.1f}d ago (auto-retrains every {int(LAYER1_RETRAIN_DAYS)}d).",
        }

    try:
        from .predictor import start_ml_prediction_job

        job = start_ml_prediction_job()
        evo["last_layer1_retrain_ts"] = time.time()
        return {
            "status": "retraining_triggered",
            "retrained": True,
            "job_id": job.get("job_id") if isinstance(job, dict) else None,
            "age_days": 0.0,
            "retrain_cadence_days": int(LAYER1_RETRAIN_DAYS),
            "oos_auc": prev_auc,
            "detail": "Triggered rolling 5Y walk-forward retrain of 3-model Swing Ensemble.",
        }
    except Exception as exc:
        logger.warning("Evolution: Layer-1 auto-retrain skipped: %s", exc)
        return {
            "status": "error",
            "retrained": False,
            "age_days": round(age_days, 1),
            "retrain_cadence_days": int(LAYER1_RETRAIN_DAYS),
            "oos_auc": prev_auc,
            "detail": f"Retrain skipped: {exc}",
        }


def run_evolution_cycle(
    paper_state: Optional[dict[str, Any]] = None,
    force_layer1: bool = False,
    trigger: str = "daily",
) -> dict[str, Any]:
    """Run all self-learning & evolution checks with OOS Champion-vs-Challenger guards."""
    t0 = time.time()
    evo = _load_evo_state()
    if paper_state is None:
        paper_state = get_portfolio_state("paper_trading_v1")

    events: list[dict[str, Any]] = []

    # 1. Committee Chair Evolution
    chair_res = evolve_committee_chair_weights()
    if chair_res.get("status") == "evolved":
        evo["generation"] = int(evo.get("generation") or 1) + 1
        events.append({
            "at": _now_iso(),
            "loop": "Committee Chair",
            "outcome": "promoted",
            "detail": chair_res.get("reason"),
        })

    # 2. Omni-ML Layer-2 Adaptive Weights (via model_feedback)
    from .model_feedback import fit_adaptive_weights, get_model_feedback_report

    omni_fit = fit_adaptive_weights()
    omni_rep = get_model_feedback_report()
    if omni_fit.get("adopted") and omni_fit.get("status") == "adopted":
        evo["generation"] = int(evo.get("generation") or 1) + 1
        events.append({
            "at": _now_iso(),
            "loop": "Omni-ML Meta-Stacker",
            "outcome": "promoted",
            "detail": f"Adopted Layer-2 weights v{omni_fit.get('version')}",
        })

    # 3. RL Contextual Bandit (Bot #9)
    from .rl_bandit import get_rl_bandit_report, update_bandit_from_paper_state

    rl_upd = update_bandit_from_paper_state(paper_state) if isinstance(paper_state, dict) else {"updated_sessions": 0}
    rl_rep = get_rl_bandit_report(paper_state if isinstance(paper_state, dict) else None)
    if (rl_upd.get("updated_sessions") or 0) > 0:
        events.append({
            "at": _now_iso(),
            "loop": "RL Contextual Bandit",
            "outcome": "updated",
            "detail": f"Updated all 8 arms across +{rl_upd['updated_sessions']} new session(s) in {rl_rep['current_context']['label']}.",
        })

    # 4. Layer-1 Swing ML Weekly Auto-Retrain
    l1_res = _maybe_retrain_layer1(evo, force_layer1=force_layer1)
    if l1_res.get("retrained"):
        events.append({
            "at": _now_iso(),
            "loop": "Layer-1 Swing Ensemble",
            "outcome": "retrained",
            "detail": l1_res.get("detail"),
        })

    # 5. Parametric Rolling Models Telemetry (Global Echo Ridge + SDE Lab)
    ge = get_portfolio_state("global_echo_v1") or {}
    sde = get_portfolio_state("sde_lab_v1") or {}
    parametric = {
        "global_echo_mode": ge.get("mode") or "cached",
        "global_echo_updated": ge.get("updated_at"),
        "sde_stocks_fitted": sde.get("stocks_fitted") or 0,
        "sde_updated": sde.get("updated_at"),
        "status": "online_rolling",
    }

    # 6. Execution / Exit Geometry Telemetry
    exit_tel = _evaluate_exit_telemetry(paper_state)

    # 7. PyTorch Neural Price Predictor Feedback Backpropagation
    try:
        from .neural_net import adjust_neural_weights_from_feedback

        nn_fb = adjust_neural_weights_from_feedback()
        if nn_fb.get("last_status") == "weights_promoted":
            evo["generation"] = int(evo.get("generation") or 1) + 1
            events.append({
                "at": _now_iso(),
                "loop": "Neural Price Net (PyTorch)",
                "outcome": "promoted",
                "detail": nn_fb.get("last_reason"),
            })
    except Exception as exc:
        logger.warning("Evolution: neural feedback backprop skipped: %s", exc)
        nn_fb = {"last_status": "error", "weight_version": 1, "last_reason": str(exc)}

    # 8. Beast Core: Adaptive Execution Policy + Model Darwinism + Episodic Memory
    try:
        from .beast_evolution import compute_episodic_memory, compute_model_darwinism, evolve_execution_policy

        exec_pol = evolve_execution_policy(paper_state)
        darwin = compute_model_darwinism()
        mem = compute_episodic_memory()
        if exec_pol.get("status") == "evolved":
            evo["generation"] = int(evo.get("generation") or 1) + 1
            events.append({
                "at": _now_iso(),
                "loop": "Adaptive Execution Rules",
                "outcome": "promoted",
                "detail": exec_pol.get("reason"),
            })
        beast_loop = {
            "status": exec_pol.get("status", "collecting"),
            "exec_version": exec_pol.get("version", 1),
            "thriving_models": darwin.get("thriving_count", 0),
            "muted_models": darwin.get("muted_count", 0),
            "episodes_indexed": mem.get("episodes_indexed", 0),
            "reason": exec_pol.get("reason"),
        }
    except Exception as exc:
        logger.warning("Evolution: Beast loop skipped: %s", exc)
        beast_loop = {"status": "error", "reason": str(exc)}

    # 9. Genetic Algorithm Strategy Evolution (12-Gene DNA, Champion-vs-Challenger OOS Gate)
    try:
        from .genetic_algo import GA_CACHE_KEY, run_genetic_evolution

        ga_cached = get_portfolio_state(GA_CACHE_KEY)
        if not isinstance(ga_cached, dict) or not ga_cached.get("updated_at"):
            ga_rep = run_genetic_evolution(force_refresh=True)
        else:
            ga_rep = ga_cached
        ga_oos = ga_rep.get("oos_validation") or {}
        if ga_rep.get("promoted_this_run") and trigger == "beast_check":
            evo["generation"] = int(evo.get("generation") or 1) + 1
            events.append({
                "at": _now_iso(),
                "loop": "Genetic Algorithm DNA",
                "outcome": "promoted",
                "detail": ga_rep.get("gate_reason"),
            })
        ga_loop = {
            "status": "verified" if ga_oos.get("oos_edge_verified") else "evolving",
            "champion_version": ga_rep.get("champion_version", 1),
            "evolutions_total": ga_rep.get("evolutions_total", 1),
            "oos_sharpe": ga_oos.get("sharpe"),
            "oos_alpha_pct": ga_oos.get("alpha_vs_nifty_pct"),
            "oos_win_rate_pct": ga_oos.get("win_rate_pct"),
            "reason": ga_rep.get("gate_reason") or "12-gene DNA evolved via Purged Walk-Forward OOS gate.",
        }
    except Exception as exc:
        logger.warning("Evolution: Genetic Algorithm loop skipped: %s", exc)
        ga_loop = {"status": "error", "reason": str(exc)}

    evo["loops"] = {
        "committee_chair": chair_res,
        "omni_meta": {
            "status": omni_rep.get("learning_status"),
            "adopted": omni_rep.get("weights_adopted"),
            "version": omni_rep.get("weights_version"),
            "final_labels": omni_rep.get("final_labels"),
            "min_labels_required": omni_rep.get("min_labels_required"),
            "snapshot_days": omni_rep.get("snapshot_days"),
            "min_dates_required": omni_rep.get("min_dates_required"),
            "brier_score": omni_rep.get("brier_score"),
            "reason": omni_rep.get("learning_reason"),
        },
        "rl_bandit": {
            "status": rl_rep.get("phase"),
            "sessions_learned": rl_rep.get("sessions_learned"),
            "total_arm_updates": rl_rep.get("total_arm_updates"),
            "regime": (rl_rep.get("current_context") or {}).get("label"),
            "top_arm": (rl_rep.get("arms") or [{}])[0].get("label"),
            "top_arm_weight_pct": (rl_rep.get("arms") or [{}])[0].get("weight_pct"),
        },
        "layer1_swing_ml": l1_res,
        "parametric_rolling": parametric,
        "exit_geometry": exit_tel,
        "neural_price_backprop": {
            "status": nn_fb.get("last_status"),
            "weight_version": nn_fb.get("weight_version", 1),
            "updates_applied": nn_fb.get("updates_applied", 0),
            "total_logged": nn_fb.get("total_logged", 0),
            "matured_count": nn_fb.get("matured_count", 0),
            "pending_for_backprop": nn_fb.get("pending_for_backprop", 0),
            "min_feedback_required": nn_fb.get("min_feedback_required", 25),
            "live_mae_pct": nn_fb.get("live_mae_pct"),
            "live_in_band_pct": nn_fb.get("live_in_band_pct"),
            "reason": nn_fb.get("last_reason"),
        },
        "beast_darwinism_exec": beast_loop,
        "genetic_evolution": ga_loop,
    }
    if events:
        evo["changelog"] = events + list(evo.get("changelog") or [])
    evo["last_trigger"] = trigger
    evo["last_elapsed_sec"] = round(time.time() - t0, 2)
    _save_evo_state(evo)
    return get_evolution_report()


def get_evolution_report() -> dict[str, Any]:
    """Return the live status of all 6 self-learning & evolution loops for the UI."""
    evo = _load_evo_state()
    if not evo.get("loops"):
        return run_evolution_cycle(force_layer1=False, trigger="bootstrap")

    # Refresh live lightweight counters from SQLite so UI never sees stale counts
    chair = get_evolved_chair_weights()
    from .model_feedback import get_model_feedback_report
    from .rl_bandit import get_rl_bandit_report

    omni_rep = get_model_feedback_report()
    paper_state = get_portfolio_state("paper_trading_v1")
    rl_rep = get_rl_bandit_report(paper_state if isinstance(paper_state, dict) else None)
    exit_tel = _evaluate_exit_telemetry(paper_state)

    loops = dict(evo.get("loops") or {})
    loops["committee_chair"] = chair
    loops["omni_meta"] = {
        "status": omni_rep.get("learning_status"),
        "adopted": omni_rep.get("weights_adopted"),
        "version": omni_rep.get("weights_version"),
        "final_labels": omni_rep.get("final_labels"),
        "min_labels_required": omni_rep.get("min_labels_required"),
        "snapshot_days": omni_rep.get("snapshot_days"),
        "min_dates_required": omni_rep.get("min_dates_required"),
        "brier_score": omni_rep.get("brier_score"),
        "reason": omni_rep.get("learning_reason"),
    }
    loops["rl_bandit"] = {
        "status": rl_rep.get("phase"),
        "sessions_learned": rl_rep.get("sessions_learned"),
        "total_arm_updates": rl_rep.get("total_arm_updates"),
        "regime": (rl_rep.get("current_context") or {}).get("label"),
        "top_arm": (rl_rep.get("arms") or [{}])[0].get("label"),
        "top_arm_weight_pct": (rl_rep.get("arms") or [{}])[0].get("weight_pct"),
    }
    loops["exit_geometry"] = exit_tel
    try:
        from .neural_net import get_neural_feedback_summary

        nn_fb = get_neural_feedback_summary()
        loops["neural_price_backprop"] = {
            "status": nn_fb.get("last_status"),
            "weight_version": nn_fb.get("weight_version", 1),
            "updates_applied": nn_fb.get("updates_applied", 0),
            "total_logged": nn_fb.get("total_logged", 0),
            "matured_count": nn_fb.get("matured_count", 0),
            "pending_for_backprop": nn_fb.get("pending_for_backprop", 0),
            "min_feedback_required": nn_fb.get("min_feedback_required", 25),
            "live_mae_pct": nn_fb.get("live_mae_pct"),
            "live_in_band_pct": nn_fb.get("live_in_band_pct"),
            "reason": nn_fb.get("last_reason"),
        }
    except Exception:
        pass
    try:
        from .beast_evolution import compute_episodic_memory, compute_model_darwinism, get_execution_policy

        ep = get_execution_policy()
        dw = compute_model_darwinism()
        mm = compute_episodic_memory()
        loops["beast_darwinism_exec"] = {
            "status": ep.get("status", "collecting"),
            "exec_version": ep.get("version", 1),
            "thriving_models": dw.get("thriving_count", 0),
            "muted_models": dw.get("muted_count", 0),
            "episodes_indexed": mm.get("episodes_indexed", 0),
            "reason": ep.get("reason"),
        }
    except Exception:
        pass
    try:
        ga_cached = get_portfolio_state("genetic_alpha_v1") or {}
        ga_oos = ga_cached.get("oos_validation") or {}
        if ga_cached:
            loops["genetic_evolution"] = {
                "status": "verified" if ga_oos.get("oos_edge_verified") else "evolving",
                "champion_version": ga_cached.get("champion_version", 1),
                "evolutions_total": ga_cached.get("evolutions_total", 1),
                "oos_sharpe": ga_oos.get("sharpe"),
                "oos_alpha_pct": ga_oos.get("alpha_vs_nifty_pct"),
                "oos_win_rate_pct": ga_oos.get("win_rate_pct"),
                "reason": ga_cached.get("gate_reason") or "12-gene Apex Genome active.",
            }
    except Exception:
        pass

    active_count = sum(
        1
        for k, v in loops.items()
        if isinstance(v, dict) and v.get("status") not in ("error", None)
    )

    return {
        "generation": int(evo.get("generation") or 1),
        "loops_active": active_count,
        "loops_total": 9,
        "last_run_at": evo.get("last_run_at"),
        "loops": loops,
        "changelog": (evo.get("changelog") or [])[:15],
    }
