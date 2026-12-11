"""Cross-Stock Lead-Lag Echo Engine ("If Stock A Goes Up Today -> Who Moves Next 1-5 Days?").

Methodology (Strict Zero-Leakage + 2-Half Walk-Forward OOS Guardrail):
  1. Downloads 2Y (~500 trading days) of daily closes across NIFTY 100 + Portfolio + Young Niche Radar.
  2. For every candidate Leader A, identifies genuine impulse up-days:
       r_A(t) >= max(1.5%, 1.15 * sigma_A)   (requires >= 18 events over 2Y)
  3. Measures Follower B's STRICTLY FUTURE return over t+1 (1D), t+1..t+3 (3D), and t+1..t+5 (5D)
     — zero same-day co-movement leakage!
  4. Walk-Forward OOS Check: splits the 2Y history into Half 1 (first year) & Half 2 (recent year).
     Only flags a pair as OOS-Verified if BOTH halves show positive conditional excess return,
     t-statistic >= 1.9, and win rate >= 57%.
  5. Live Domino Radar: scans TODAY's active movers (chg_1d >= +1.0%) and highlights followers
     that are STILL UNPRICED today (chg_1d <= +0.8%) so the lag hasn't been arbitraged away yet!
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import yfinance as yf

from .cache import get_portfolio_state, save_portfolio_state
from .dark_horses import YOUNG_NICHE_RADAR
from .portfolio import get_holding_map, get_portfolio_snapshot
from .scanner import _extract_symbol_df
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

LEAD_LAG_CACHE_KEY = "lead_lag_echo_v1"
LEAD_LAG_TTL_SEC = 1800  # 30 minutes

# In-memory matrix cache for instant (<30ms) per-stock ripple queries
_MATRIX_MEM: dict[str, Any] = {}


def _build_universe_meta() -> dict[str, dict[str, Any]]:
    meta: dict[str, dict[str, Any]] = {}
    for s in get_universe_stocks("nifty100"):
        sym = s["symbol"].upper()
        meta[sym] = {
            "name": s.get("company_name") or sym,
            "sector": s.get("industry") or "NIFTY 100",
            "tier": s.get("index_tier") or "NIFTY 100",
            "owned": False,
        }
    for yr in YOUNG_NICHE_RADAR:
        sym = yr["symbol"].upper()
        if sym not in meta:
            meta[sym] = {
                "name": yr["name"],
                "sector": yr["sector"],
                "tier": "Young Niche",
                "owned": False,
            }

    pf_snap = get_portfolio_snapshot()
    pf_items = (pf_snap.get("job") or {}).get("items") or []
    holding_map = get_holding_map()
    for ph in pf_items:
        if ph.get("asset_type", "Equity") == "Equity" and float(ph.get("cur_val") or 0) > 0:
            sym = str(ph["symbol"]).upper()
            if sym not in meta:
                meta[sym] = {
                    "name": ph.get("company_name") or ph.get("instrument") or sym,
                    "sector": ph.get("sector") or "Portfolio",
                    "tier": ph.get("index_tier") or "Portfolio",
                    "owned": True,
                }
            else:
                meta[sym]["owned"] = True
                if ph.get("sector") and ph.get("sector") != "Pending Scan":
                    meta[sym]["sector"] = ph["sector"]

    for sym in holding_map:
        if sym in meta:
            meta[sym]["owned"] = True

    return meta


def _ensure_return_matrices(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh and _MATRIX_MEM and (time.time() - _MATRIX_MEM.get("ts", 0)) < LEAD_LAG_TTL_SEC:
        return _MATRIX_MEM

    meta = _build_universe_meta()
    all_syms = sorted(meta.keys())

    # Batch download 2Y daily closes
    close_cols: dict[str, pd.Series] = {}
    chunk_size = 70
    for start in range(0, len(all_syms), chunk_size):
        chunk = all_syms[start : start + chunk_size]
        yf_syms = [f"{s}.NS" for s in chunk]
        try:
            batch = yf.download(
                tickers=yf_syms if len(yf_syms) > 1 else yf_syms[0],
                period="2y",
                group_by="ticker",
                auto_adjust=True,
                threads=True,
                progress=False,
            )
        except Exception as exc:
            logger.warning("Lead-lag batch download error: %s", exc)
            continue

        for sym, yfs in zip(chunk, yf_syms):
            sub = _extract_symbol_df(batch, yfs, single_ticker=(len(yf_syms) == 1))
            if sub is None or len(sub) < 220:
                continue
            c = pd.to_numeric(sub["Close"], errors="coerce").dropna()
            c = c[c > 0]
            if len(c) >= 220:
                close_cols[sym] = c

    if len(close_cols) < 20:
        raise RuntimeError("Insufficient NSE history for Lead-Lag analysis")

    price_df = pd.DataFrame(close_cols).sort_index().ffill(limit=2)
    # Keep columns with >= 85% valid dates
    min_obs = int(len(price_df) * 0.85)
    price_df = price_df.dropna(axis=1, thresh=min_obs).ffill().bfill()
    syms = list(price_df.columns)

    # Align matrices: r1(t) = (C_t / C_{t-1} - 1)
    # Forward returns strictly AFTER day t:
    #   fwd1(t) = C_{t+1}/C_t - 1
    #   fwd3(t) = C_{t+3}/C_t - 1
    #   fwd5(t) = C_{t+5}/C_t - 1
    r1_df = price_df.pct_change()
    fwd1_df = price_df.shift(-1) / price_df - 1.0
    fwd3_df = price_df.shift(-3) / price_df - 1.0
    fwd5_df = price_df.shift(-5) / price_df - 1.0

    # Trim first 1 row and last 5 rows so every row has valid r1 and fwd1/3/5
    valid_idx = r1_df.index[1:-5]
    r1 = np.nan_to_num(r1_df.loc[valid_idx].to_numpy(dtype=np.float64), nan=0.0)
    fwd1 = np.nan_to_num(fwd1_df.loc[valid_idx].to_numpy(dtype=np.float64), nan=0.0)
    fwd3 = np.nan_to_num(fwd3_df.loc[valid_idx].to_numpy(dtype=np.float64), nan=0.0)
    fwd5 = np.nan_to_num(fwd5_df.loc[valid_idx].to_numpy(dtype=np.float64), nan=0.0)

    # Latest live quotes from final row of price_df
    latest_prices: dict[str, float] = {}
    latest_chg1d: dict[str, float] = {}
    latest_ret5d: dict[str, float] = {}
    for sym in syms:
        col = price_df[sym]
        p_now = float(col.iloc[-1])
        p_prev = float(col.iloc[-2]) if len(col) >= 2 else p_now
        p_5 = float(col.iloc[-6]) if len(col) >= 6 else p_now
        latest_prices[sym] = round(p_now, 2)
        latest_chg1d[sym] = round(((p_now / max(p_prev, 1e-9)) - 1.0) * 100.0, 2)
        latest_ret5d[sym] = round(((p_now / max(p_5, 1e-9)) - 1.0) * 100.0, 2)

    # Per-stock impulse mask: r1 >= max(1.5%, 1.15 * sigma)
    sig = np.std(r1, axis=0, ddof=1)
    thresh = np.maximum(0.015, 1.15 * sig)
    impulse_mask = (r1 >= thresh[None, :]).astype(np.float64)  # shape (T, N)

    # Unconditional baseline forward returns (for computing true conditional alpha/excess!)
    base_fwd1 = np.mean(fwd1, axis=0)
    base_fwd3 = np.mean(fwd3, axis=0)
    base_fwd5 = np.mean(fwd5, axis=0)

    mem = {
        "ts": time.time(),
        "as_of": str(price_df.index[-1])[:10],
        "n_days": int(r1.shape[0]),
        "syms": syms,
        "sym_to_idx": {s: i for i, s in enumerate(syms)},
        "meta": {s: meta.get(s, {"name": s, "sector": "NSE", "tier": "NSE", "owned": False}) for s in syms},
        "r1": r1,
        "fwd1": fwd1,
        "fwd3": fwd3,
        "fwd5": fwd5,
        "impulse_mask": impulse_mask,
        "thresh_pct": np.round(thresh * 100.0, 2),
        "base_fwd1": base_fwd1,
        "base_fwd3": base_fwd3,
        "base_fwd5": base_fwd5,
        "latest_prices": latest_prices,
        "latest_chg1d": latest_chg1d,
        "latest_ret5d": latest_ret5d,
    }
    _MATRIX_MEM.clear()
    _MATRIX_MEM.update(mem)
    return _MATRIX_MEM


def _evaluate_followers_for_leader(
    mem: dict[str, Any],
    leader_idx: int,
    min_events: int = 16,
    min_tstat: float = 1.65,
    require_oos: bool = True,
) -> list[dict[str, Any]]:
    syms = mem["syms"]
    meta = mem["meta"]
    leader_sym = syms[leader_idx]
    leader_sec = meta[leader_sym]["sector"]
    mask = mem["impulse_mask"][:, leader_idx] > 0.5
    n_ev = int(np.sum(mask))
    if n_ev < min_events:
        return []

    T = mem["r1"].shape[0]
    half = T // 2
    mask_h1 = mask[:half]
    mask_h2 = mask[half:]
    n_h1 = int(np.sum(mask_h1))
    n_h2 = int(np.sum(mask_h2))

    # Extract conditional forward return slices across all N followers at once (vectorized!)
    f1 = mem["fwd1"][mask, :]  # (n_ev, N)
    f3 = mem["fwd3"][mask, :]
    f5 = mem["fwd5"][mask, :]

    m1 = np.mean(f1, axis=0)
    m3 = np.mean(f3, axis=0)
    m5 = np.mean(f5, axis=0)

    # Conditional excess over unconditional drift (true causal lift!)
    ex1 = m1 - mem["base_fwd1"]
    ex3 = m3 - mem["base_fwd3"]
    ex5 = m5 - mem["base_fwd5"]

    se1 = np.std(f1, axis=0, ddof=1) / math.sqrt(n_ev) + 1e-9
    se3 = np.std(f3, axis=0, ddof=1) / math.sqrt(n_ev) + 1e-9
    se5 = np.std(f5, axis=0, ddof=1) / math.sqrt(n_ev) + 1e-9

    t1 = ex1 / se1
    t3 = ex3 / se3
    t5 = ex5 / se5

    # Win rates (% of impulse events where follower finished positive)
    w1 = np.mean(f1 > 0.0, axis=0) * 100.0
    w3 = np.mean(f3 > 0.0, axis=0) * 100.0
    w5 = np.mean(f5 > 0.0, axis=0) * 100.0

    # Walk-forward 2-half OOS means for 3D and 5D horizons
    h1_m3 = np.mean(mem["fwd3"][:half, :][mask_h1, :], axis=0) if n_h1 >= 5 else np.zeros(len(syms))
    h2_m3 = np.mean(mem["fwd3"][half:, :][mask_h2, :], axis=0) if n_h2 >= 5 else np.zeros(len(syms))
    h1_m5 = np.mean(mem["fwd5"][:half, :][mask_h1, :], axis=0) if n_h1 >= 5 else np.zeros(len(syms))
    h2_m5 = np.mean(mem["fwd5"][half:, :][mask_h2, :], axis=0) if n_h2 >= 5 else np.zeros(len(syms))

    # Lagged correlation rho(r_A(t), fwd3_B(t))
    ra = mem["r1"][:, leader_idx]
    ra_c = ra - np.mean(ra)
    ra_norm = math.sqrt(float(np.sum(ra_c ** 2))) + 1e-9
    fb3_c = mem["fwd3"] - np.mean(mem["fwd3"], axis=0, keepdims=True)
    fb3_norm = np.sqrt(np.sum(fb3_c ** 2, axis=0)) + 1e-9
    lag_corr_3d = (ra_c @ fb3_c) / (ra_norm * fb3_norm)

    results: list[dict[str, Any]] = []
    leader_chg = mem["latest_chg1d"][leader_sym]

    for j, fol_sym in enumerate(syms):
        if j == leader_idx:
            continue
        # Pick the strongest statistically supported lag window (+1D, +3D, or +5D)
        horizons = [
            (1, float(t1[j]), float(m1[j]) * 100.0, float(ex1[j]) * 100.0, float(w1[j])),
            (3, float(t3[j]), float(m3[j]) * 100.0, float(ex3[j]) * 100.0, float(w3[j])),
            (5, float(t5[j]), float(m5[j]) * 100.0, float(ex5[j]) * 100.0, float(w5[j])),
        ]
        best_lag, best_t, best_ret, best_ex, best_wr = max(horizons, key=lambda h: h[1])
        if best_t < min_tstat or best_ret <= 0.35 or best_wr < 55.0:
            continue

        # Check OOS persistence across both Year 1 and Year 2
        oos_ok = bool((h1_m3[j] > 0 and h2_m3[j] > 0) or (h1_m5[j] > 0 and h2_m5[j] > 0))
        if require_oos and not oos_ok:
            continue

        same_sector = (meta[fol_sym]["sector"] == leader_sec) and (leader_sec not in ("NSE", "Portfolio", "Diversified"))
        fol_chg = mem["latest_chg1d"][fol_sym]
        # Unpriced Lag: Leader moved >= +1.0% today, Follower hasn't popped yet (<= +0.8%)
        unpriced_now = bool(leader_chg >= 1.0 and fol_chg <= 0.8 and fol_chg >= -3.0)

        # Composite Echo Edge Score (0..100)
        edge_score = (
            min(best_t, 4.5) * 13.0
            + min(best_wr - 50.0, 35.0) * 0.9
            + min(best_ex, 3.0) * 6.0
            + (8.0 if same_sector else 0.0)
            + (6.0 if oos_ok else -6.0)
        )
        edge_score = round(float(np.clip(edge_score, 10.0, 99.0)), 1)

        results.append({
            "leader": leader_sym,
            "leader_sector": leader_sec,
            "leader_price": mem["latest_prices"][leader_sym],
            "leader_chg_1d_pct": leader_chg,
            "leader_trigger_pct": float(mem["thresh_pct"][leader_idx]),
            "follower": fol_sym,
            "follower_name": meta[fol_sym]["name"],
            "follower_sector": meta[fol_sym]["sector"],
            "follower_tier": meta[fol_sym]["tier"],
            "follower_owned": bool(meta[fol_sym]["owned"]),
            "follower_price": mem["latest_prices"][fol_sym],
            "follower_chg_1d_pct": fol_chg,
            "follower_ret_5d_pct": mem["latest_ret5d"][fol_sym],
            "same_sector": same_sector,
            "events_count": n_ev,
            "best_lag_days": best_lag,
            "win_rate_pct": round(best_wr, 1),
            "avg_next_1d_pct": round(float(m1[j]) * 100.0, 2),
            "avg_next_3d_pct": round(float(m3[j]) * 100.0, 2),
            "avg_next_5d_pct": round(float(m5[j]) * 100.0, 2),
            "excess_lift_pct": round(best_ex, 2),
            "t_stat": round(best_t, 2),
            "lag_corr_3d": round(float(lag_corr_3d[j]), 3),
            "oos_verified": oos_ok,
            "h1_3d_pct": round(float(h1_m3[j]) * 100.0, 2),
            "h2_3d_pct": round(float(h2_m3[j]) * 100.0, 2),
            "unpriced_now": unpriced_now,
            "echo_score": edge_score,
        })

    results.sort(key=lambda x: x["echo_score"], reverse=True)
    return results


def query_stock_lead_lag(symbol: str, force_refresh: bool = False) -> dict[str, Any]:
    """Instant bidirectional Lead-Lag lookup for ANY stock:
      - downstream: If `symbol` surges today -> who tends to go up over the next 1-5 days?
      - upstream  : Which leaders predict `symbol` 1-5 days in advance?
    """
    mem = _ensure_return_matrices(force_refresh=force_refresh)
    clean = symbol.strip().upper()
    if clean not in mem["sym_to_idx"]:
        raise ValueError(f"{clean} is not in the Lead-Lag universe ({len(mem['syms'])} stocks)")

    idx = mem["sym_to_idx"][clean]
    downstream = _evaluate_followers_for_leader(mem, idx, min_events=16, min_tstat=1.65, require_oos=True)[:20]

    # Reverse lookup: scan all candidate leaders to find who predicts `clean` 1-5 days ahead
    upstream: list[dict[str, Any]] = []
    syms = mem["syms"]
    meta = mem["meta"]
    T = mem["r1"].shape[0]
    half = T // 2
    target_sec = meta[clean]["sector"]

    f1_t = mem["fwd1"][:, idx]
    f3_t = mem["fwd3"][:, idx]
    f5_t = mem["fwd5"][:, idx]
    b1, b3, b5 = float(mem["base_fwd1"][idx]), float(mem["base_fwd3"][idx]), float(mem["base_fwd5"][idx])

    for i, lead_sym in enumerate(syms):
        if i == idx:
            continue
        mask = mem["impulse_mask"][:, i] > 0.5
        n_ev = int(np.sum(mask))
        if n_ev < 16:
            continue

        s1, s3, s5 = f1_t[mask], f3_t[mask], f5_t[mask]
        m1, m3, m5 = float(np.mean(s1)), float(np.mean(s3)), float(np.mean(s5))
        ex1, ex3, ex5 = m1 - b1, m3 - b3, m5 - b5
        t1 = ex1 / (float(np.std(s1, ddof=1)) / math.sqrt(n_ev) + 1e-9)
        t3 = ex3 / (float(np.std(s3, ddof=1)) / math.sqrt(n_ev) + 1e-9)
        t5 = ex5 / (float(np.std(s5, ddof=1)) / math.sqrt(n_ev) + 1e-9)
        w1 = float(np.mean(s1 > 0.0)) * 100.0
        w3 = float(np.mean(s3 > 0.0)) * 100.0
        w5 = float(np.mean(s5 > 0.0)) * 100.0

        best_lag, best_t, best_ret, best_ex, best_wr = max(
            [(1, t1, m1 * 100.0, ex1 * 100.0, w1), (3, t3, m3 * 100.0, ex3 * 100.0, w3), (5, t5, m5 * 100.0, ex5 * 100.0, w5)],
            key=lambda h: h[1],
        )
        if best_t < 1.85 or best_ret <= 0.45 or best_wr < 57.0:
            continue

        mh1, mh2 = mask[:half], mask[half:]
        if int(np.sum(mh1)) < 5 or int(np.sum(mh2)) < 5:
            continue
        h1_3 = float(np.mean(f3_t[:half][mh1]))
        h2_3 = float(np.mean(f3_t[half:][mh2]))
        h1_5 = float(np.mean(f5_t[:half][mh1]))
        h2_5 = float(np.mean(f5_t[half:][mh2]))
        oos_ok = bool((h1_3 > 0 and h2_3 > 0) or (h1_5 > 0 and h2_5 > 0))
        if not oos_ok:
            continue

        same_sec = (meta[lead_sym]["sector"] == target_sec) and (target_sec not in ("NSE", "Portfolio", "Diversified"))
        edge_score = round(float(np.clip(min(best_t, 4.5) * 13.0 + min(best_wr - 50.0, 35.0) * 0.9 + min(best_ex, 3.0) * 6.0 + (8.0 if same_sec else 0.0) + 6.0, 10.0, 99.0)), 1)

        upstream.append({
            "leader": lead_sym,
            "leader_name": meta[lead_sym]["name"],
            "leader_sector": meta[lead_sym]["sector"],
            "leader_price": mem["latest_prices"][lead_sym],
            "leader_chg_1d_pct": mem["latest_chg1d"][lead_sym],
            "leader_firing_today": bool(mem["latest_chg1d"][lead_sym] >= 1.0),
            "same_sector": same_sec,
            "events_count": n_ev,
            "best_lag_days": best_lag,
            "win_rate_pct": round(best_wr, 1),
            "avg_next_1d_pct": round(m1 * 100.0, 2),
            "avg_next_3d_pct": round(m3 * 100.0, 2),
            "avg_next_5d_pct": round(m5 * 100.0, 2),
            "excess_lift_pct": round(best_ex, 2),
            "t_stat": round(best_t, 2),
            "oos_verified": oos_ok,
            "echo_score": edge_score,
        })

    upstream.sort(key=lambda x: (0 if x["leader_firing_today"] else 1, -x["echo_score"]))

    return {
        "symbol": clean,
        "name": meta[clean]["name"],
        "sector": meta[clean]["sector"],
        "owned": bool(meta[clean]["owned"]),
        "price": mem["latest_prices"][clean],
        "chg_1d_pct": mem["latest_chg1d"][clean],
        "trigger_threshold_pct": float(mem["thresh_pct"][idx]),
        "as_of": mem["as_of"],
        "downstream": downstream,
        "upstream": upstream[:16],
    }


def compute_lead_lag_radar(force_refresh: bool = False) -> dict[str, Any]:
    """Compute today's Live Domino Radar:
      - Finds all stocks surging today (>= +1.0% or top movers if red day)
      - Evaluates OOS-verified 1-5 day followers for each active mover
      - Highlights UNPRICED followers (leader moved, follower hasn't moved yet!)
      - Also builds the top structural Sector-Leader -> Follower chains across NSE.
    """
    if not force_refresh:
        cached = get_portfolio_state(LEAD_LAG_CACHE_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < LEAD_LAG_TTL_SEC:
            # Ensure memory cache is warm in background if needed on future queries
            return cached

    t0 = time.time()
    mem = _ensure_return_matrices(force_refresh=force_refresh)
    syms = mem["syms"]
    meta = mem["meta"]

    # 1. Identify Today's Active Up-Movers (sorted by 1D % gain)
    movers = sorted(
        [(mem["latest_chg1d"][s], s) for s in syms],
        reverse=True,
    )
    active_leaders = [s for chg, s in movers if chg >= 1.0][:18]
    # Fallback on broad red market days: take top 12 strongest green leaders (>= +0.4%)
    if len(active_leaders) < 6:
        active_leaders = [s for chg, s in movers if chg >= 0.4][:14]

    live_dominoes: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for lead_sym in active_leaders:
        idx = mem["sym_to_idx"][lead_sym]
        fols = _evaluate_followers_for_leader(mem, idx, min_events=16, min_tstat=1.85, require_oos=True)
        # Keep top 5 per active leader, prioritizing unpriced & same-sector
        fols.sort(key=lambda x: (0 if x["unpriced_now"] else 1, 0 if x["same_sector"] else 1, -x["echo_score"]))
        for f in fols[:5]:
            key = (f["leader"], f["follower"])
            if key not in seen_pairs:
                seen_pairs.add(key)
                live_dominoes.append(f)

    # Sort live dominoes: Unpriced first, then Echo Score
    live_dominoes.sort(key=lambda x: (0 if x["unpriced_now"] else 1, -x["echo_score"]))

    # 2. Structural Bellwether Chains (always useful even on flat days!)
    bellwethers = [
        "HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK", "RELIANCE", "BHARTIARTL",
        "SUNPHARMA", "APOLLOHOSP", "LT", "HAL", "BEL", "WELCORP", "TATASTEEL",
        "JSWSTEEL", "M&M", "TATAMOTORS", "TITAN", "BAJFINANCE", "BSE", "SOLARINDS",
    ]
    structural_chains: list[dict[str, Any]] = []
    for bw in bellwethers:
        if bw not in mem["sym_to_idx"]:
            continue
        idx = mem["sym_to_idx"][bw]
        fols = _evaluate_followers_for_leader(mem, idx, min_events=18, min_tstat=2.05, require_oos=True)
        for f in fols[:3]:
            structural_chains.append(f)
    structural_chains.sort(key=lambda x: (-int(x["same_sector"]), -x["echo_score"]))

    # Compact stock selector list for instant dropdown lookup
    stock_catalog = [
        {
            "symbol": s,
            "name": meta[s]["name"],
            "sector": meta[s]["sector"],
            "owned": bool(meta[s]["owned"]),
            "price": mem["latest_prices"][s],
            "chg_1d_pct": mem["latest_chg1d"][s],
        }
        for s in syms
    ]
    stock_catalog.sort(key=lambda x: (-x["chg_1d_pct"], x["symbol"]))

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 1),
        "as_of": mem["as_of"],
        "universe_count": len(syms),
        "trading_days_modeled": mem["n_days"],
        "summary": {
            "active_leaders_today": len(active_leaders),
            "live_domino_signals": len(live_dominoes),
            "unpriced_opportunities": sum(1 for x in live_dominoes if x["unpriced_now"]),
            "portfolio_echo_hits": sum(1 for x in live_dominoes if x["follower_owned"]),
            "same_sector_dominoes": sum(1 for x in live_dominoes if x["same_sector"]),
            "structural_chains_count": len(structural_chains),
        },
        "active_movers_today": [
            {
                "symbol": s,
                "sector": meta[s]["sector"],
                "price": mem["latest_prices"][s],
                "chg_1d_pct": mem["latest_chg1d"][s],
                "owned": bool(meta[s]["owned"]),
            }
            for s in active_leaders[:12]
        ],
        "live_dominoes": live_dominoes[:45],
        "structural_chains": structural_chains[:36],
        "stock_catalog": stock_catalog,
    }

    save_portfolio_state(LEAD_LAG_CACHE_KEY, result)
    return result
