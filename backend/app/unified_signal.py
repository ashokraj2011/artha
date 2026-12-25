"""Artha Unified Signal (AUS) — one evidence-weighted score per stock across every engine.

Pipeline (see brain artifact `artha_model_audit.md`):
  1. Signal Bus      : every engine publishes a raw per-stock value (read from SQLite caches only).
  2. Standardise     : robust cross-sectional z-score per engine (median / MAD), clipped to [-1, +1].
  3. Horizon heads   : SHORT (3-5D timing) and SWING (10-20D selection) are scored separately.
  4. Evidence weight : w = max(0, shrunk IC) x Darwinism trust, where
                         shrunk IC = (n0 * prior_IC + n * live_IC) / (n0 + n)
                       prior_IC  = honest out-of-sample evidence from each engine's own validation,
                       live_IC   = per-signal edge of the engine's Paper-Arena bot vs same-day peers
                                   (Signal Ledger, graded at the head's horizon).
  5. De-correlation  : effective-N discount — weights shrink when an engine's signal overlaps others.
                       Omni-ML is DECOMPOSED into its parts (never counted together with them).
  6. Context gates   : Industry RS & fresh MF buying = bounded tilts; Live Shock veto & IPS
                       exclusions = hard caps.
  7. Output          : AUS 1-99, short/swing head scores, conviction, per-engine contribution waterfall.
  8. Self-grading    : daily ledger graded at +5/+10D; Champion-vs-Committee IC test decides whether
                       the CIO ranks buys by AUS or by the Committee composite.
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import numpy as np
import pandas as pd

from .cache import get_portfolio_state, save_portfolio_state

logger = logging.getLogger(__name__)

AUS_CACHE_KEY = "unified_signal_v1"
AUS_LEDGER_KEY = "unified_signal_ledger_v1"
AUS_CHAMPION_KEY = "unified_signal_champion_v1"
AUS_TTL_SEC = 900
LEDGER_CAP = 15000
SHRINK_N0 = 150.0          # prior strength (pseudo-observations) before live evidence dominates
HEAD_WEIGHTS = {"short": 0.35, "swing": 0.65}
MAX_ENGINE_WEIGHT = 0.40
SCORE_GAIN = 2.2
AUS_K = 0.45
MIN_ENGINES = 4
CHAMPION_MIN_DATES = 8
CHAMPION_MIN_ROWS = 300
CHAMPION_MARGIN = 0.01


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _f(v: Any) -> Optional[float]:
    try:
        if v is None:
            return None
        x = float(v)
        return None if (math.isnan(x) or math.isinf(x)) else x
    except (TypeError, ValueError):
        return None


def _rows(key: str, list_key: str) -> list[dict[str, Any]]:
    s = get_portfolio_state(key) or {}
    return [r for r in (s.get(list_key) or []) if isinstance(r, dict) and r.get("symbol")]


# ---------------------------------------------------------------------------
# 1. SIGNAL BUS — engine registry
# ---------------------------------------------------------------------------

def _engine_registry() -> list[dict[str, Any]]:
    """Each engine: id, label, head, live-proxy bot, ledger horizon, honest prior IC, raw extractor."""
    omni = {r["symbol"].upper(): r for r in _rows("omni_ml_latest_v1", "items")}
    fluid = {r["symbol"].upper(): r for r in _rows("fluid_dynamics_v1", "stocks")}
    sde = {r["symbol"].upper(): r for r in _rows("sde_lab_v1", "stocks")}
    vp_state = get_portfolio_state("volume_pulse_3d_v1") or {}
    vp = {r["symbol"].upper(): r for r in (vp_state.get("stocks") or []) if r.get("symbol")}
    nn_state = get_portfolio_state("neural_pattern_v1") or {}
    nn = {r["symbol"].upper(): r for r in (nn_state.get("stocks") or []) if r.get("symbol")}
    ga_state = get_portfolio_state("genetic_alpha_v1") or {}
    ga = {r["symbol"].upper(): r for r in (ga_state.get("stocks") or []) if r.get("symbol")}
    echo = {r["symbol"].upper(): r for r in ((get_portfolio_state("global_echo_v1") or {}).get("all_stocks") or []) if r.get("symbol")}

    ll_best: dict[str, float] = {}
    for d in (get_portfolio_state("lead_lag_echo_v1") or {}).get("live_dominoes") or []:
        if d.get("oos_verified") and d.get("unpriced_now") and d.get("follower"):
            fol = str(d["follower"]).upper()
            lift = _f(d.get("excess_lift_pct")) or 0.0
            ll_best[fol] = max(ll_best.get(fol, -99.0), lift)

    ml = get_portfolio_state("ml_nifty100_latest") or {}
    l1_auc = _f((ml.get("backtest") or {}).get("roc_auc")) or 0.5
    l1_base = _f((ml.get("backtest") or {}).get("base_rate_pct")) or 40.0
    vp_ic = _f((vp_state.get("oos_validation") or {}).get("oos_spearman_ic")) or 0.0
    nn_auc = _f((nn_state.get("oos_validation") or {}).get("oos_auc")) or 0.5
    ga_oos = ga_state.get("oos_validation") or {}

    def auc_to_ic(auc: float) -> float:
        # AUC 0.5 = no skill. Rough monotone map to a Spearman-IC scale (AUC 0.55 ~ IC 0.03).
        return max(0.0, (auc - 0.5) * 0.6)

    def wf(sym: str, key: str) -> Optional[float]:
        r = omni.get(sym)
        return _f((r.get("waterfall") or {}).get(key)) if r else None

    def l1(sym: str) -> Optional[float]:
        r = omni.get(sym)
        if not r or not (r.get("waterfall") or {}).get("has_layer1_ml"):
            return None
        v = wf(sym, "layer1_ml_pct")
        return None if v is None else v - l1_base

    def gate_echo(sym: str) -> Optional[float]:
        r = echo.get(sym)
        if not r:
            return None
        hit = _f(r.get("oos_sign_hit_pct")) or 0.0
        gap = _f(r.get("predicted_gap_pct"))
        return None if gap is None else (gap if hit >= 55.0 else 0.0)

    E: list[dict[str, Any]] = [
        # ---------------- SHORT head (3-5 day timing) ----------------
        {"id": "vol_pulse", "label": "Volume 3D Pulse", "head": "short", "bot": "vol_pulse_3d", "hz": "3",
         "prior_ic": max(0.0, vp_ic), "prior_src": f"OOS Spearman IC {vp_ic:+.3f}",
         "raw": lambda s: _f(vp[s]["pred_3d_mid_pct"]) if s in vp else None},
        {"id": "lead_lag", "label": "Lead–Lag Echo", "head": "short", "bot": "leadlag", "hz": "3",
         "prior_ic": 0.03, "prior_src": "Only OOS-verified, unpriced echoes",
         "raw": lambda s: ll_best.get(s)},
        {"id": "global_echo", "label": "Global Echo (gap)", "head": "short", "bot": None, "hz": "1",
         "prior_ic": 0.015, "prior_src": "Per-stock OOS gap sign-hit ≥ 55% (1-session effect, decays fast)",
         "raw": gate_echo},
        {"id": "neural_price", "label": "Neural 5D Price Head", "head": "short", "bot": "neural_cnn", "hz": "5",
         "prior_ic": 0.01, "prior_src": "5D band well calibrated (~80%); direction edge unproven",
         "raw": lambda s: _f(nn[s].get("pred_5d_mid_pct")) if s in nn else None},
        # ---------------- SWING head (10-20 day selection) ----------------
        {"id": "layer1_ml", "label": "Layer-1 Swing ML", "head": "swing", "bot": "omni_ml", "hz": "5",
         "prior_ic": auc_to_ic(l1_auc), "prior_src": f"Walk-forward AUC {l1_auc:.3f}",
         "raw": l1},
        {"id": "omni_quant", "label": "Quant Edge (PSR/GARCH)", "head": "swing", "bot": "omni_ml", "hz": "5",
         "prior_ic": 0.015, "prior_src": "Omni Layer-2 component (hand-calibrated)",
         "raw": lambda s: wf(s, "quant_delta_pct")},
        {"id": "smart_money", "label": "Smart Money Flows", "head": "swing", "bot": "omni_ml", "hz": "5",
         "prior_ic": 0.01, "prior_src": "Omni Layer-2 component (hand-calibrated)",
         "raw": lambda s: wf(s, "smart_money_delta_pct")},
        {"id": "cfa_quality", "label": "CFA Quality", "head": "swing", "bot": "cfa_quality", "hz": "5",
         "prior_ic": 0.01, "prior_src": "Quality filter; weak timing evidence",
         "raw": lambda s: wf(s, "cfa_delta_pct")},
        {"id": "ts_sector", "label": "Sector Regime & Seasonality", "head": "swing", "bot": "omni_ml", "hz": "5",
         "prior_ic": 0.01, "prior_src": "Omni Layer-2 component (hand-calibrated)",
         "raw": lambda s: wf(s, "ts_sector_delta_pct")},
        {"id": "news_buzz", "label": "News & Anti-Hype", "head": "swing", "bot": "omni_ml", "hz": "5",
         "prior_ic": 0.005, "prior_src": "Not graded",
         "raw": lambda s: wf(s, "buzz_risk_delta_pct")},
        {"id": "fluid", "label": "Fluid Dynamics", "head": "swing", "bot": "fluid", "hz": "5",
         "prior_ic": 0.02, "prior_src": "No formal OOS score",
         "raw": lambda s: (_f(fluid[s].get("fluid_score")) - 50.0) if s in fluid and _f(fluid[s].get("fluid_score")) is not None else None},
        {"id": "sde", "label": "Price Equations (SDE)", "head": "swing", "bot": "sde", "hz": "5",
         "prior_ic": 0.015, "prior_src": "Probabilistic, not OOS-graded",
         "raw": lambda s: _f(sde[s].get("ev_std_pct")) if s in sde else None},
        {"id": "neural_alpha", "label": "Neural 1D-CNN Alpha", "head": "swing", "bot": "neural_cnn", "hz": "5",
         "prior_ic": auc_to_ic(nn_auc), "prior_src": f"OOS AUC {nn_auc:.3f}",
         "raw": lambda s: (_f(nn[s].get("neural_win_prob_pct")) - 50.0) if s in nn and _f(nn[s].get("neural_win_prob_pct")) is not None else None},
        {"id": "genetic", "label": "Genetic Algorithm DNA", "head": "swing", "bot": "ga_alpha", "hz": "5",
         "prior_ic": 0.03 if ga_oos.get("oos_edge_verified") else 0.005,
         "prior_src": f"OOS α {(_f(ga_oos.get('alpha_vs_nifty_pct')) or 0):+.1f}%, Sharpe {ga_oos.get('sharpe', '—')}",
         "raw": lambda s: (_f(ga[s].get("ga_score")) - 50.0) if s in ga and _f(ga[s].get("ga_score")) is not None else None},
    ]
    return E


# ---------------------------------------------------------------------------
# 2-5. Standardisation, live evidence, weighting, de-correlation
# ---------------------------------------------------------------------------

def _robust_z(values: dict[str, float], buckets: Optional[dict[str, str]] = None) -> dict[str, float]:
    """Robust (median/MAD) z-score. With `buckets`, standardise WITHIN each cap bucket (size-neutral):
    small caps are compared with small caps, so volatility-driven scale differences don't bias rankings."""
    if len(values) < 8:
        return {}
    if buckets:
        groups: dict[str, dict[str, float]] = {}
        for k, v in values.items():
            b = buckets.get(k, "Small")
            groups.setdefault("Small" if b == "Micro" else b, {})[k] = v
        if all(len(g) >= 20 for g in groups.values()) and len(groups) > 1:
            out: dict[str, float] = {}
            for g in groups.values():
                out.update(_robust_z(g))
            return out
    arr = np.array(list(values.values()), dtype=float)
    med = float(np.median(arr))
    mad = float(np.median(np.abs(arr - med))) * 1.4826
    if mad < 1e-9:
        sd = float(np.std(arr))
        if sd < 1e-9:
            return {k: 0.0 for k in values}
        mad = sd
    return {k: float(np.clip((v - med) / mad, -3.0, 3.0) / 3.0) for k, v in values.items()}


def _live_edge_by_bot(horizon: str) -> dict[str, dict[str, float]]:
    """Per-bot per-signal edge vs same-date peers from the Paper-Arena Signal Ledger."""
    paper = get_portfolio_state("paper_trading_v1") or {}
    led = [r for r in (paper.get("ledger") or []) if horizon in (r.get("fwd") or {})]
    if not led:
        return {}
    by_date: dict[str, list[float]] = {}
    for r in led:
        by_date.setdefault(r["signal_date"], []).append(float(r["fwd"][horizon]))
    base = {d: float(np.mean(v)) for d, v in by_date.items()}
    all_vals = np.array([float(r["fwd"][horizon]) for r in led])
    sd = float(np.std(all_vals)) or 1.0
    out: dict[str, list[float]] = {}
    for r in led:
        out.setdefault(r["strategy"], []).append(float(r["fwd"][horizon]) - base[r["signal_date"]])
    return {
        bot: {"ic": float(np.clip(np.mean(ex) / sd, -0.15, 0.15)), "n": float(len(ex)), "mean_excess_pct": float(np.mean(ex))}
        for bot, ex in out.items()
    }


def _spearman(a: list[float], b: list[float]) -> Optional[float]:
    if len(a) < 25:
        return None
    ra = pd.Series(a).rank().to_numpy()
    rb = pd.Series(b).rank().to_numpy()
    if np.std(ra) < 1e-9 or np.std(rb) < 1e-9:
        return None
    return float(np.corrcoef(ra, rb)[0, 1])


def _darwin_trust() -> dict[str, float]:
    try:
        from .beast_evolution import compute_model_darwinism

        return dict(compute_model_darwinism().get("trust_map") or {})
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# Main compute
# ---------------------------------------------------------------------------

def compute_unified_signal(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(AUS_CACHE_KEY)
        if isinstance(cached, dict) and cached.get("cached_ts") and (time.time() - float(cached["cached_ts"])) < AUS_TTL_SEC:
            return cached

    t0 = time.time()
    engines = _engine_registry()
    trust = _darwin_trust()
    live_by_hz = {hz: _live_edge_by_bot(hz) for hz in {e["hz"] for e in engines}}

    # Raw values + robust z per engine (symbols: union of all engine caches; extractors return None when absent)
    universe: set[str] = set()
    sym_pool: set[str] = set()
    for key, lk in (("omni_ml_latest_v1", "items"), ("fluid_dynamics_v1", "stocks"), ("sde_lab_v1", "stocks"),
                    ("volume_pulse_3d_v1", "stocks"), ("neural_pattern_v1", "stocks"), ("genetic_alpha_v1", "stocks")):
        sym_pool |= {r["symbol"].upper() for r in _rows(key, lk)}
    from .model_universe import get_cap_bucket_map

    _bmap = get_cap_bucket_map()
    size_buckets = {s: _bmap.get(s, "Micro") for s in sym_pool}
    for e in engines:
        e["_raw"] = {}
        for s in sym_pool:
            try:
                v = e["raw"](s)
            except Exception:
                v = None
            if v is not None:
                e["_raw"][s] = float(v)
        e["_z"] = _robust_z(e["_raw"], size_buckets)
        universe |= set(e["_z"].keys())

    # Evidence weights (shrunk IC x trust)
    for e in engines:
        live = (live_by_hz.get(e["hz"]) or {}).get(e["bot"] or "", {})
        n = float(live.get("n") or 0.0)
        live_ic = float(live.get("ic") or 0.0)
        # Omni's sub-engines share one live proxy bot: count it at half strength to avoid over-trusting a proxy
        n_eff = n * (0.5 if e["bot"] == "omni_ml" and e["id"] != "layer1_ml" else 1.0)
        shrunk = (SHRINK_N0 * e["prior_ic"] + n_eff * live_ic) / (SHRINK_N0 + n_eff)
        t = float(trust.get(e["bot"], 1.0)) if e["bot"] else 1.0
        e["live_ic"] = round(live_ic, 4) if n else None
        e["live_n"] = int(n)
        e["live_excess_pct"] = round(float(live.get("mean_excess_pct") or 0.0), 2) if n else None
        e["shrunk_ic"] = round(shrunk, 4)
        e["trust"] = round(t, 2)
        e["w_raw"] = max(0.0, shrunk) * t
        e["coverage"] = len(e["_z"])

    # De-correlation (effective-N discount) within each head
    corr_out: list[dict[str, Any]] = []
    for head in ("short", "swing"):
        H = [e for e in engines if e["head"] == head and e["w_raw"] > 0 and e["_z"]]
        tot = sum(e["w_raw"] for e in H) or 1.0
        for e in H:
            overlap = 0.0
            for o in H:
                if o is e:
                    continue
                common = sorted(set(e["_z"]) & set(o["_z"]))
                rho = _spearman([e["_z"][s] for s in common], [o["_z"][s] for s in common])
                if rho is not None:
                    if e["id"] < o["id"]:
                        corr_out.append({"a": e["id"], "b": o["id"], "rho": round(rho, 2), "n": len(common)})
                    overlap += max(0.0, rho) * o["w_raw"] / tot
            e["w_decor"] = e["w_raw"] / (1.0 + overlap)
            e["overlap"] = round(overlap, 3)
        tot2 = sum(e["w_decor"] for e in H) or 1.0
        norm = {e["id"]: e["w_decor"] / tot2 for e in H}
        # Diversification guard: no single engine may exceed MAX_ENGINE_WEIGHT of a head (excess redistributed)
        for _ in range(6):
            over = {k: v for k, v in norm.items() if v > MAX_ENGINE_WEIGHT + 1e-9}
            if not over or len(norm) * MAX_ENGINE_WEIGHT <= 1.0:
                break
            excess = sum(v - MAX_ENGINE_WEIGHT for v in over.values())
            under = {k: v for k, v in norm.items() if k not in over}
            u_tot = sum(under.values()) or 1.0
            for k in over:
                norm[k] = MAX_ENGINE_WEIGHT
            for k, v in under.items():
                norm[k] = v + excess * v / u_tot
        for e in engines:
            if e["head"] == head:
                e["weight"] = round(norm.get(e["id"], 0.0), 4)

    # Context: Industry RS, MF Radar, gates
    ind_map: dict[str, dict[str, Any]] = {}
    for ind in (get_portfolio_state("industry_rs_trend_v1") or {}).get("industries") or []:
        for st in ind.get("stocks") or []:
            ind_map[str(st["symbol"]).upper()] = {"name": ind["name"], "rs": float(ind["rs_now"]), "rank": ind["rank"]}
    mf_store = get_portfolio_state("mf_radar_stocks_v1") or {}
    try:
        from .shock_radar import get_active_shock_veto_map

        shock = get_active_shock_veto_map()
    except Exception:
        shock = {}
    try:
        from .cio_brain import get_cio_policy

        excluded = set(get_cio_policy().get("excluded_sectors") or [])
    except Exception:
        excluded = set()
    from .model_universe import LIQ_FLOOR_CR, cap_bucket, get_model_universe, liquidity_check

    model_meta = get_model_universe()

    omni = {r["symbol"].upper(): r for r in _rows("omni_ml_latest_v1", "items")}
    sde_rows = {r["symbol"].upper(): r for r in _rows("sde_lab_v1", "stocks")}
    meta_rows: dict[str, dict[str, Any]] = {}
    for key, lk in (("fluid_dynamics_v1", "stocks"), ("volume_pulse_3d_v1", "stocks"), ("neural_pattern_v1", "stocks"), ("genetic_alpha_v1", "stocks")):
        for r in _rows(key, lk):
            meta_rows.setdefault(r["symbol"].upper(), r)
    holdings = {str(h.get("symbol", "")).upper(): h for h in (get_portfolio_state("holdings") or []) if isinstance(h, dict) and h.get("asset_type") == "Equity"}
    comm = get_portfolio_state("committee_review_v1") or {}
    comm_map = {r["symbol"].upper(): r for r in (comm.get("holdings") or []) + (comm.get("new_ideas") or []) if r.get("symbol")}

    stocks: list[dict[str, Any]] = []
    for sym in sorted(universe):
        avail = [e for e in engines if sym in e["_z"]]
        if len(avail) < MIN_ENGINES:
            continue
        heads: dict[str, float] = {}
        contribs: list[dict[str, Any]] = []
        agree_num = 0.0
        agree_den = 0.0
        coverage_total = 0.0
        for head in ("short", "swing"):
            HA = [e for e in avail if e["head"] == head and e["weight"] > 0]
            w_av = sum(e["weight"] for e in HA)
            if w_av <= 0:
                heads[head] = 0.0
                continue
            cov = min(1.0, w_av)
            hs = sum(e["weight"] * e["_z"][sym] for e in HA) / w_av * math.sqrt(cov)
            heads[head] = hs
            coverage_total += HEAD_WEIGHTS[head] * cov
            for e in HA:
                c = HEAD_WEIGHTS[head] * e["weight"] * e["_z"][sym] / w_av * math.sqrt(cov)
                contribs.append({"engine": e["id"], "label": e["label"], "head": head, "z": round(e["_z"][sym], 3), "points": round(c * 50.0 * SCORE_GAIN, 1)})
        base_combined = HEAD_WEIGHTS["short"] * heads.get("short", 0.0) + HEAD_WEIGHTS["swing"] * heads.get("swing", 0.0)

        # Bounded context tilts
        tilts: list[dict[str, Any]] = []
        ind = ind_map.get(sym)
        if ind:
            t_ind = (ind["rs"] - 50.0) / 50.0 * 0.05
            tilts.append({"label": f"Industry RS: {ind['name']} #{ind['rank']} ({ind['rs']:.0f})", "points": round(t_ind * 50.0 * SCORE_GAIN, 1), "value": t_ind})
        mf = mf_store.get(sym) if isinstance(mf_store, dict) else None
        if isinstance(mf, dict) and mf.get("found"):
            t_mf = float(np.clip((_f(mf.get("mf_qoq_chg")) or 0.0) * 0.015, -0.03, 0.03))
            if int(mf.get("active_fresh_entry_count") or 0) > 0:
                t_mf += 0.02
            if int(mf.get("exit_count") or 0) > 0:
                t_mf -= 0.015
            if abs(t_mf) > 1e-6:
                tilts.append({"label": f"MF flows ({(_f(mf.get('mf_qoq_chg')) or 0):+.2f}% QoQ, {int(mf.get('active_fresh_entry_count') or 0)} fresh)", "points": round(t_mf * 50.0 * SCORE_GAIN, 1), "value": t_mf})
            # Reputable FII vs Shell-FPI quality tilt
            if mf.get("shell_risk_flag"):
                t_fii = -0.055
                unv = _f(mf.get("unverified_fii_pct")) or 0.0
                tilts.append({"label": f"Shell-FPI Risk ({unv:.1f}% unverified offshore, 0% Tier-1)", "points": round(t_fii * 50.0 * SCORE_GAIN, 1), "value": t_fii})
            else:
                t1_pct = _f(mf.get("tier1_fii_pct")) or 0.0
                t1_qoq = _f(mf.get("tier1_fii_qoq")) or 0.0
                t1_fresh = int(mf.get("tier1_fii_fresh_count") or 0)
                if t1_fresh > 0 or t1_qoq >= 0.20:
                    t_fii = float(np.clip(t1_qoq * 0.015 + (0.025 if t1_fresh > 0 else 0.0), 0.01, 0.045))
                    tilts.append({"label": f"Marquee FII ({t1_pct:.1f}%, {t1_qoq:+.2f}% QoQ, {t1_fresh} fresh)", "points": round(t_fii * 50.0 * SCORE_GAIN, 1), "value": t_fii})
        combined = base_combined + sum(t["value"] for t in tilts)

        for e in avail:
            if e["weight"] > 0 and abs(e["_z"][sym]) > 0.05 and abs(combined) > 0.01:
                agree_den += e["weight"] * HEAD_WEIGHTS[e["head"]]
                if (e["_z"][sym] > 0) == (combined > 0):
                    agree_num += e["weight"] * HEAD_WEIGHTS[e["head"]]
        agreement = (agree_num / agree_den) if agree_den > 0 else 0.5
        conviction = round(agreement * math.sqrt(max(0.0, min(1.0, coverage_total))), 2)
        aus = round(float(np.clip(50.0 + 50.0 * math.tanh(SCORE_GAIN * combined), 1.0, 99.0)), 1)
        short_sc = round(50.0 + 50.0 * math.tanh(SCORE_GAIN * heads.get("short", 0.0)), 1)
        swing_sc = round(50.0 + 50.0 * math.tanh(SCORE_GAIN * heads.get("swing", 0.0)), 1)

        om = omni.get(sym) or {}
        mr = meta_rows.get(sym) or {}
        sector = om.get("sector") or (comm_map.get(sym) or {}).get("sector") or mr.get("sector") or (model_meta.get(sym) or {}).get("sector") or ""
        gates: list[str] = []
        sv = shock.get(sym)
        if sv and sv.get("veto_buy"):
            gates.append(f"Live Shock Veto ({sv['day_chg_pct']:+.1f}% · {sv.get('category', '')})")
        if sector and sector in excluded:
            gates.append(f"IPS excluded sector ({sector})")
        liquid, turn_cr = liquidity_check(sym)
        bucket = cap_bucket(sym)
        if not liquid:
            gates.append(
                f"Illiquid: median turnover ₹{turn_cr:.1f} Cr/day < ₹{LIQ_FLOOR_CR:.0f} Cr" if turn_cr is not None
                else "Liquidity unknown (not yet measured)"
            )

        # Buys need the SWING head (selection) to agree; the SHORT head only refines timing
        if gates:
            action = (
                "Vetoed" if any("Shock" in g for g in gates)
                else "IPS Excluded" if any("IPS" in g for g in gates)
                else "Illiquid"
            )
        elif aus >= 66 and conviction >= 0.55 and swing_sc >= 60 and short_sc >= 48:
            action = "Strong Buy"
        elif aus >= 58 and conviction >= 0.45 and swing_sc >= 54:
            action = "Buy"
        elif aus >= 58 and swing_sc < 54:
            action = "Short-Term Pop Only"
        elif aus >= 45:
            action = "Neutral"
        elif aus >= 35:
            action = "Weak"
        else:
            action = "Avoid"

        price = _f(om.get("price")) or _f(mr.get("price")) or _f((sde_rows.get(sym) or {}).get("price"))
        stop = _f(om.get("stop_loss")) or _f((sde_rows.get(sym) or {}).get("stop_loss")) or _f(mr.get("stop_loss"))
        target = _f(om.get("target_price")) or _f((sde_rows.get(sym) or {}).get("target")) or _f(mr.get("target_price"))
        h = holdings.get(sym)
        contribs.sort(key=lambda c: -abs(c["points"]))
        stocks.append({
            "symbol": sym,
            "name": om.get("company_name") or mr.get("name") or (model_meta.get(sym) or {}).get("name") or sym,
            "sector": sector,
            "cap_bucket": bucket,
            "turnover_cr": turn_cr,
            "owned": bool(h),
            "pnl_pct": round(float(h.get("net_chg_pct") or 0), 1) if h else None,
            "price": round(price, 2) if price else None,
            "stop_loss": round(stop, 2) if stop else None,
            "target": round(target, 2) if target else None,
            "aus": aus,
            "short_score": short_sc,
            "swing_score": swing_sc,
            "conviction": conviction,
            "engines_used": len(avail),
            "action": action,
            "gates": gates,
            "committee_verdict": (comm_map.get(sym) or {}).get("verdict"),
            "committee_composite": (comm_map.get(sym) or {}).get("composite"),
            "contributions": contribs[:14],
            "tilts": [{k: v for k, v in t.items() if k != "value"} for t in tilts],
            "_combined": combined,
            "_short_raw": heads.get("short", 0.0),
            "_swing_raw": heads.get("swing", 0.0),
        })

    _finalize_scores(stocks)
    stocks.sort(key=lambda s: (-int(s["action"] in ("Strong Buy", "Buy")), -s["aus"]))
    champ = get_portfolio_state(AUS_CHAMPION_KEY) or {}
    engines_out = [
        {
            "id": e["id"], "label": e["label"], "head": e["head"], "live_bot": e["bot"],
            "prior_ic": round(e["prior_ic"], 4), "prior_src": e["prior_src"],
            "live_ic": e["live_ic"], "live_n": e["live_n"], "live_excess_pct": e["live_excess_pct"], "ledger_horizon_d": int(e["hz"]),
            "shrunk_ic": e["shrunk_ic"], "trust": e["trust"], "overlap": e.get("overlap", 0.0),
            "weight": e.get("weight", 0.0), "coverage": e["coverage"],
        }
        for e in engines
    ]
    counts: dict[str, int] = {}
    bucket_counts: dict[str, dict[str, int]] = {}
    for s in stocks:
        counts[s["action"]] = counts.get(s["action"], 0) + 1
        bc = bucket_counts.setdefault(s["cap_bucket"], {"scored": 0, "buys": 0})
        bc["scored"] += 1
        if s["action"] in ("Strong Buy", "Buy"):
            bc["buys"] += 1

    payload = {
        "updated_at": _now_iso(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 2),
        "stocks_scored": len(stocks),
        "head_weights": HEAD_WEIGHTS,
        "shrink_n0": SHRINK_N0,
        "action_counts": counts,
        "cap_bucket_counts": bucket_counts,
        "liquidity_floor_cr": LIQ_FLOOR_CR,
        "engines": sorted(engines_out, key=lambda x: (x["head"], -x["weight"])),
        "correlations": sorted(corr_out, key=lambda c: -abs(c["rho"]))[:12],
        "champion": champ or {"champion": "Committee", "reason": "Collecting graded AUS history before any switch."},
        "stocks": stocks,
    }
    save_portfolio_state(AUS_CACHE_KEY, payload)
    return payload


def _robust_sigma(vals: list[float]) -> float:
    arr = np.array(vals, dtype=float)
    if arr.size < 10:
        return 0.15
    mad = float(np.median(np.abs(arr - np.median(arr)))) * 1.4826
    return mad if mad > 1e-6 else (float(np.std(arr)) or 0.15)


def _finalize_scores(stocks: list[dict[str, Any]]) -> None:
    """Standardise AUS so its meaning is stable whatever the universe size:
    AUS = 50 + 50·tanh(K · combined / σ), σ = robust cross-sectional spread of `combined`.
    With K = 0.45: +1σ ≈ 71, +1.6σ ≈ 81, −1σ ≈ 29. Action thresholds are set on this standardised scale."""
    if not stocks:
        return
    sig_c = _robust_sigma([s["_combined"] for s in stocks])
    sig_s = _robust_sigma([s["_short_raw"] for s in stocks])
    sig_w = _robust_sigma([s["_swing_raw"] for s in stocks])
    for s in stocks:
        g = AUS_K / sig_c
        aus = round(float(np.clip(50.0 + 50.0 * math.tanh(g * s["_combined"]), 1.0, 99.0)), 1)
        short_sc = round(50.0 + 50.0 * math.tanh(AUS_K / sig_s * s["_short_raw"]), 1)
        swing_sc = round(50.0 + 50.0 * math.tanh(AUS_K / sig_w * s["_swing_raw"]), 1)
        scale = g / SCORE_GAIN
        for c in s["contributions"]:
            c["points"] = round(c["points"] * scale, 1)
        for t in s["tilts"]:
            t["points"] = round(t["points"] * scale, 1)
        s["contributions"].sort(key=lambda c: -abs(c["points"]))
        conv = s["conviction"]
        gates = s["gates"]
        if gates:
            action = (
                "Vetoed" if any("Shock" in x for x in gates)
                else "IPS Excluded" if any("IPS" in x for x in gates)
                else "Illiquid"
            )
        elif aus >= 80 and conv >= 0.55 and swing_sc >= 64 and short_sc >= 45:
            action = "Strong Buy"
        elif aus >= 70 and conv >= 0.45 and swing_sc >= 58:
            action = "Buy"
        elif aus >= 70 and swing_sc < 58:
            action = "Short-Term Pop Only"
        elif aus >= 40:
            action = "Neutral"
        elif aus >= 30:
            action = "Weak"
        else:
            action = "Avoid"
        s.update({"aus": aus, "short_score": short_sc, "swing_score": swing_sc, "action": action})
        for k in ("_combined", "_short_raw", "_swing_raw"):
            s.pop(k, None)


def get_unified_map() -> dict[str, dict[str, Any]]:
    """Fast cached lookup for Committee / CIO / Paper Arena."""
    data = get_portfolio_state(AUS_CACHE_KEY) or {}
    return {s["symbol"]: s for s in data.get("stocks") or []}


# ---------------------------------------------------------------------------
# 8. Self-grading ledger + Champion-vs-Committee gate
# ---------------------------------------------------------------------------

def log_and_grade_unified() -> dict[str, Any]:
    from .model_feedback import fetch_daily_bars, realtime_session_date

    data = compute_unified_signal(force_refresh=True)
    session = realtime_session_date()
    ledger = get_portfolio_state(AUS_LEDGER_KEY)
    if not isinstance(ledger, list):
        ledger = []
    ledger = [r for r in ledger if r.get("date") != session]  # latest snapshot per session wins
    for s in data.get("stocks") or []:
        if s.get("price"):
            ledger.append({
                "date": session, "symbol": s["symbol"], "aus": s["aus"], "action": s["action"],
                "committee_composite": s.get("committee_composite"), "fwd": {}, "final": False,
            })
    ledger = ledger[-LEDGER_CAP:]

    open_recs = [r for r in ledger if not r.get("final")]
    graded = 0
    if open_recs:
        bars = fetch_daily_bars(sorted({r["symbol"] for r in open_recs}), period="3mo")
        for r in open_recs:
            df = bars.get(r["symbol"])
            if df is None:
                continue
            fwd = df[df.index > pd.Timestamp(r["date"])]
            if fwd.empty:
                continue
            entry = float(fwd["Open"].iloc[0])
            closes = fwd["Close"].to_numpy(dtype=float)
            for hz in (5, 10):
                if len(closes) >= hz and entry > 0:
                    r["fwd"][str(hz)] = round((closes[hz - 1] / entry - 1.0) * 100.0, 2)
            if len(closes) >= 10:
                r["final"] = True
            graded += 1
    save_portfolio_state(AUS_LEDGER_KEY, ledger)

    # Champion test on matured +5D records: mean daily Spearman IC of AUS vs Committee composite
    by_date: dict[str, list[dict[str, Any]]] = {}
    for r in ledger:
        if "5" in r.get("fwd", {}) and r.get("committee_composite") is not None:
            by_date.setdefault(r["date"], []).append(r)
    ic_aus: list[float] = []
    ic_com: list[float] = []
    rows = 0
    for recs in by_date.values():
        if len(recs) < 25:
            continue
        f = [x["fwd"]["5"] for x in recs]
        a = _spearman([x["aus"] for x in recs], f)
        c = _spearman([float(x["committee_composite"]) for x in recs], f)
        if a is not None and c is not None:
            ic_aus.append(a)
            ic_com.append(c)
            rows += len(recs)
    mean_a = round(float(np.mean(ic_aus)), 4) if ic_aus else None
    mean_c = round(float(np.mean(ic_com)), 4) if ic_com else None
    if len(ic_aus) >= CHAMPION_MIN_DATES and rows >= CHAMPION_MIN_ROWS and mean_a is not None and mean_c is not None and mean_a > mean_c + CHAMPION_MARGIN:
        champ = "AUS"
        reason = f"AUS out-predicted the Committee composite on {len(ic_aus)} graded sessions (+5D IC {mean_a:+.3f} vs {mean_c:+.3f})."
    else:
        champ = "Committee"
        if len(ic_aus) < CHAMPION_MIN_DATES or rows < CHAMPION_MIN_ROWS:
            reason = f"Collecting evidence: {len(ic_aus)}/{CHAMPION_MIN_DATES} graded sessions, {rows}/{CHAMPION_MIN_ROWS} rows. Committee stays in charge."
        else:
            reason = f"Committee held: AUS +5D IC {mean_a:+.3f} did not beat Committee {mean_c:+.3f} by {CHAMPION_MARGIN}."
    champ_state = {
        "champion": champ, "reason": reason, "graded_sessions": len(ic_aus), "graded_rows": rows,
        "aus_ic_5d": mean_a, "committee_ic_5d": mean_c, "checked_at": _now_iso(),
    }
    save_portfolio_state(AUS_CHAMPION_KEY, champ_state)
    data["champion"] = champ_state
    save_portfolio_state(AUS_CACHE_KEY, data)
    return {"logged": len(data.get("stocks") or []), "graded": graded, "champion": champ_state}
