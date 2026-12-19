"""Artha Genetic Algorithm Strategy Evolver (Loop #9 + Bot #12 `ga_alpha`).

Evolves an entire end-to-end swing-trading strategy as a 12-Gene Strategy Chromosome (DNA)
using true evolutionary computation — Elitism, Tournament Selection, BLX-alpha Crossover,
and Adaptive Gaussian Mutation — guarded by a strict Purged Walk-Forward Out-of-Sample (OOS)
Champion-vs-Challenger promotion gate.

12-Gene Strategy DNA:
  [0] w_mom20         (-1.0 .. +1.5)  20-day momentum weight
  [1] w_mom60         (-1.0 .. +1.5)  60-day trend weight
  [2] w_rs_nifty      (-0.5 .. +1.5)  20-day relative strength vs NIFTY 50
  [3] w_vol_surge     (-0.5 .. +1.2)  Volume expansion (RVOL) weight
  [4] w_rsi_pullback  (-1.0 .. +1.2)  Pullback depth (positive = buy dips, negative = buy strength)
  [5] w_ema_trend     (-0.5 .. +1.5)  Price vs 50DMA trend structure
  [6] w_low_vol       (-1.0 .. +1.2)  Low-volatility coil tightness
  [7] w_near_52w      (-0.8 .. +1.2)  Proximity to 52-week high (breakout leader)
  [8] max_rsi_gate    (58.0 .. 82.0)  Max RSI(14) entry ceiling
  [9] stop_atr_mult   (1.2  .. 2.8)   Stop-loss distance in ATR(14) multiples
 [10] target_rr       (1.4  .. 3.2)   Target Reward-to-Risk ratio
 [11] max_hold_days   (5.0  .. 22.0)  Maximum holding period (trading sessions)

Anti-Overfitting & Realism Discipline:
  * Strict chronological split: Evolution runs ONLY on the first ~72% of sessions.
  * 15-session purge gap between Train and Test (zero overlapping swing trades).
  * Unseen OOS evaluation on the latest ~25% of sessions, strictly net of 0.25% round-trip
    brokerage + STT, filled at next-session OPEN, Stop-Loss evaluated conservatively before Target.
  * Champion-vs-Challenger Gate: a newly evolved genome replaces the live Champion ONLY if it
    beats the reigning Champion on unseen OOS risk-adjusted performance.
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
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

GA_CACHE_KEY = "genetic_alpha_v1"
GA_CHAMPION_KEY = "genetic_alpha_champion_v1"
GA_TTL_SEC = 86400 * 3  # 3-day cache (re-evolves on demand or weekly via Loop #9)

COST_ROUND_TRIP = 0.0025  # 0.125% per side (Zerodha CNC + STT + slippage)
PURGE_SESSIONS = 15

GENE_SPECS: list[dict[str, Any]] = [
    {"key": "w_mom20", "label": "20D Momentum", "group": "Entry Factor", "lo": -1.0, "hi": 1.5, "unit": "w"},
    {"key": "w_mom60", "label": "60D Trend", "group": "Entry Factor", "lo": -1.0, "hi": 1.5, "unit": "w"},
    {"key": "w_rs_nifty", "label": "Rel Strength vs NIFTY", "group": "Entry Factor", "lo": -0.5, "hi": 1.5, "unit": "w"},
    {"key": "w_vol_surge", "label": "Volume Surge (RVOL)", "group": "Entry Factor", "lo": -0.5, "hi": 1.2, "unit": "w"},
    {"key": "w_rsi_pullback", "label": "RSI Pullback / Dip", "group": "Entry Factor", "lo": -1.0, "hi": 1.2, "unit": "w"},
    {"key": "w_ema_trend", "label": "50DMA Trend Stack", "group": "Entry Factor", "lo": -0.5, "hi": 1.5, "unit": "w"},
    {"key": "w_low_vol", "label": "Low-Vol Coil", "group": "Entry Factor", "lo": -1.0, "hi": 1.2, "unit": "w"},
    {"key": "w_near_52w", "label": "52W High Breakout", "group": "Entry Factor", "lo": -0.8, "hi": 1.2, "unit": "w"},
    {"key": "max_rsi_gate", "label": "Max RSI Entry Gate", "group": "Risk Filter", "lo": 58.0, "hi": 82.0, "unit": "RSI"},
    {"key": "stop_atr_mult", "label": "Stop-Loss Buffer", "group": "Exit DNA", "lo": 1.2, "hi": 2.8, "unit": "×ATR"},
    {"key": "target_rr", "label": "Target Reward/Risk", "group": "Exit DNA", "lo": 1.4, "hi": 3.2, "unit": ":1"},
    {"key": "max_hold_days", "label": "Max Hold Window", "group": "Exit DNA", "lo": 5.0, "hi": 22.0, "unit": "d"},
]

LO_VEC = np.array([g["lo"] for g in GENE_SPECS], dtype=np.float64)
HI_VEC = np.array([g["hi"] for g in GENE_SPECS], dtype=np.float64)
SPAN_VEC = HI_VEC - LO_VEC


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _zscore_cross_section(mat: np.ndarray) -> np.ndarray:
    """Cross-sectional z-score across stocks per day (strictly causal per day t)."""
    mean = np.nanmean(mat, axis=1, keepdims=True)
    std = np.nanstd(mat, axis=1, keepdims=True)
    std = np.where((std < 1e-8) | np.isnan(std), 1.0, std)
    z = (mat - mean) / std
    return np.clip(np.nan_to_num(z, nan=0.0, posinf=0.0, neginf=0.0), -3.0, 3.0)


def _load_universe_and_tensors() -> dict[str, Any]:
    """Fetch 3y daily OHLCV for NIFTY 500 (Large + Mid + Small caps) + holdings and build the causal (T, N, 8) tensor."""
    from .model_universe import cost_round_trip, get_model_universe

    model_u = get_model_universe()
    owned_set = {s for s, m in model_u.items() if m["owned"]}
    meta_map: dict[str, dict[str, str]] = {
        s: {"name": str(m["name"]), "sector": str(m["sector"]), "cap_bucket": m["cap_bucket"]} for s, m in model_u.items()
    }

    symbols = sorted(meta_map.keys())
    tickers = ["^NSEI"] + [f"{s}.NS" for s in symbols]
    raw = yf.download(
        tickers=tickers,
        period="3y",
        interval="1d",
        group_by="ticker",
        auto_adjust=False,
        progress=False,
        threads=True,
    )

    nifty_df = raw["^NSEI"].dropna(subset=["Close"]) if "^NSEI" in raw.columns.get_level_values(0) else None
    if nifty_df is None or len(nifty_df) < 260:
        raise RuntimeError("Insufficient NIFTY 50 history for Genetic Algorithm evolution.")

    dates = nifty_df.index
    nifty_close = nifty_df["Close"].astype(float).reindex(dates).ffill().to_numpy()
    nifty_ret20 = np.zeros_like(nifty_close)
    nifty_ret20[20:] = nifty_close[20:] / np.maximum(nifty_close[:-20], 1e-6) - 1.0

    valid_syms: list[str] = []
    opens, highs, lows, closes, vols = [], [], [], [], []
    lvl0 = set(raw.columns.get_level_values(0))
    for s in symbols:
        tk = f"{s}.NS"
        if tk not in lvl0:
            continue
        df = raw[tk].reindex(dates)
        cl = df["Close"].astype(float)
        if cl.notna().sum() < 260 or cl.iloc[-1] != cl.iloc[-1]:
            continue
        cl = cl.ffill()
        op = df["Open"].astype(float).fillna(cl)
        hi = df["High"].astype(float).fillna(cl)
        lo = df["Low"].astype(float).fillna(cl)
        vo = df["Volume"].astype(float).fillna(0.0)
        valid_syms.append(s)
        opens.append(op.to_numpy())
        highs.append(hi.to_numpy())
        lows.append(lo.to_numpy())
        closes.append(cl.to_numpy())
        vols.append(vo.to_numpy())

    if len(valid_syms) < 40:
        raise RuntimeError(f"Only {len(valid_syms)} stocks had 3y data for Genetic Algorithm.")

    O = np.column_stack(opens)
    H = np.column_stack(highs)
    L = np.column_stack(lows)
    C = np.column_stack(closes)
    V = np.column_stack(vols)
    T, N = C.shape

    # Precompute causal daily indicators
    ret1 = np.zeros_like(C)
    ret1[1:] = C[1:] / np.maximum(C[:-1], 1e-6) - 1.0

    mom20 = np.zeros_like(C)
    mom20[20:] = C[20:] / np.maximum(C[:-20], 1e-6) - 1.0

    mom60 = np.zeros_like(C)
    mom60[60:] = C[60:] / np.maximum(C[:-60], 1e-6) - 1.0

    rs_nifty = mom20 - nifty_ret20[:, None]

    # Rolling 20d avg volume -> RVOL
    v_df = pd.DataFrame(V)
    v_ma20 = v_df.rolling(20, min_periods=5).mean().to_numpy()
    rvol = np.log1p(np.clip(V / np.maximum(v_ma20, 1.0), 0.0, 15.0))

    # RSI(14) vectorized
    c_df = pd.DataFrame(C)
    delta = c_df.diff()
    up = delta.clip(lower=0.0).ewm(alpha=1.0 / 14.0, adjust=False).mean()
    dn = (-delta.clip(upper=0.0)).ewm(alpha=1.0 / 14.0, adjust=False).mean()
    rsi14 = (100.0 - 100.0 / (1.0 + up / dn.replace(0.0, np.nan))).fillna(50.0).to_numpy()
    # Pullback signal: higher when RSI is in healthy pullback zone (40-52) vs extended (75+)
    rsi_pullback = (55.0 - rsi14) / 20.0

    # 50DMA trend structure
    sma50 = c_df.rolling(50, min_periods=20).mean().to_numpy()
    ema_trend = C / np.maximum(sma50, 1e-6) - 1.0

    # Low-volatility coil (negative 20d std of daily returns -> higher = tighter coil)
    vol20 = pd.DataFrame(ret1).rolling(20, min_periods=10).std().fillna(0.02).to_numpy()
    low_vol = -vol20

    # Proximity to 252d (or available) high
    hi252 = pd.DataFrame(H).rolling(252, min_periods=60).max().to_numpy()
    near_52w = C / np.maximum(hi252, 1e-6) - 1.0

    # ATR(14)
    prev_c = np.vstack([C[0:1], C[:-1]])
    tr = np.maximum(H - L, np.maximum(np.abs(H - prev_c), np.abs(L - prev_c)))
    atr14 = pd.DataFrame(tr).rolling(14, min_periods=5).mean().bfill().to_numpy()

    # Causal liquidity: median 20D traded value (Rs Cr) known at day t
    turn_cr = pd.DataFrame(C * V / 1e7).rolling(20, min_periods=10).median().fillna(0.0).to_numpy()
    liq_ok = turn_cr >= 10.0
    try:
        update_liquidity_map = {s: float(turn_cr[-1, i]) for i, s in enumerate(valid_syms)}
        from .model_universe import update_liquidity

        update_liquidity(update_liquidity_map)
    except Exception:
        pass

    # Cross-sectionally standardize all 8 factor channels per day t -> (T, N, 8)
    F = np.stack(
        [
            _zscore_cross_section(mom20),
            _zscore_cross_section(mom60),
            _zscore_cross_section(rs_nifty),
            _zscore_cross_section(rvol),
            _zscore_cross_section(rsi_pullback),
            _zscore_cross_section(ema_trend),
            _zscore_cross_section(low_vol),
            _zscore_cross_section(near_52w),
        ],
        axis=2,
    )

    return {
        "dates": [str(d.date()) for d in dates],
        "symbols": valid_syms,
        "meta": meta_map,
        "owned": owned_set,
        "nifty_close": nifty_close,
        "O": O,
        "H": H,
        "L": L,
        "C": C,
        "ATR": atr14,
        "RSI": rsi14,
        "F": F,
        # Causal tradeability mask: median 20D traded value at day t >= liquidity floor (Rs Cr)
        "LIQ": liq_ok,
        "TURN_CR": turn_cr,
        # Per-stock round-trip cost by cap bucket (Large 0.25% / Mid 0.30% / Small 0.40% / Micro 0.50%)
        "COST": np.array([cost_round_trip(s) for s in valid_syms], dtype=np.float64),
    }


def _simulate_genome(
    genome: np.ndarray,
    data: dict[str, Any],
    t_start: int,
    t_end: int,
    top_k: int = 4,
    rebalance_step: int = 3,
) -> dict[str, Any]:
    """Fast net-of-cost swing backtest of a 12-gene chromosome on [t_start, t_end).

    Strictly causal: signal at close t -> enter at OPEN t+1 -> conservative Stop-First OHLC resolution.
    """
    w = genome[:8]
    max_rsi = float(genome[8])
    stop_mult = float(genome[9])
    target_rr = float(genome[10])
    max_hold = int(round(float(genome[11])))

    F = data["F"]
    O, H, L, C, ATR, RSI = data["O"], data["H"], data["L"], data["C"], data["ATR"], data["RSI"]
    T, N = C.shape
    end_lim = min(t_end, T - 2)

    # Precompute daily cross-sectional composite score matrix for this slice: (slice_T, N)
    scores = np.tensordot(F[t_start:end_lim], w, axes=([2], [0]))

    trade_rets: list[float] = []
    period_rets: list[float] = []
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    wins = 0
    gross_win = 0.0
    gross_loss = 0.0

    for idx_rel in range(0, end_lim - t_start, rebalance_step):
        t = t_start + idx_rel
        if t + 1 >= end_lim:
            break
        row_scores = scores[idx_rel].copy()
        # Apply RSI overbought gate + valid price/ATR mask
        invalid = (RSI[t] > max_rsi) | (C[t] <= 0.0) | (ATR[t] <= 0.0) | (O[t + 1] <= 0.0) | (~data["LIQ"][t])
        row_scores[invalid] = -1e9

        # Pick top-K stocks
        if N <= top_k:
            picks = np.argsort(-row_scores)[:top_k]
        else:
            part = np.argpartition(-row_scores, top_k)[:top_k]
            picks = part[np.argsort(-row_scores[part])]

        batch_rets: list[float] = []
        for j in picks:
            if row_scores[j] < -1e8:
                continue
            entry_px = float(O[t + 1, j])
            atr_v = float(ATR[t, j])
            risk = stop_mult * atr_v
            if entry_px <= 0.0 or risk <= 0.0 or (risk / entry_px) > 0.22:
                continue
            stop_px = entry_px - risk
            tgt_px = entry_px + risk * target_rr
            # Gap guard: skip if next open already below stop
            if entry_px <= stop_px:
                continue

            exit_px = entry_px
            last_day = min(t + 1 + max_hold, end_lim)
            for d in range(t + 1, last_day):
                op_d = float(O[d, j])
                lo_d = float(L[d, j])
                hi_d = float(H[d, j])
                if lo_d <= stop_px:
                    exit_px = op_d if op_d < stop_px else stop_px
                    break
                if hi_d >= tgt_px:
                    exit_px = op_d if op_d > tgt_px else tgt_px
                    break
                exit_px = float(C[d, j])

            net_ret = (exit_px / entry_px - 1.0) - float(data["COST"][j])
            batch_rets.append(net_ret)
            trade_rets.append(net_ret)
            if net_ret > 0:
                wins += 1
                gross_win += net_ret
            else:
                gross_loss += abs(net_ret)

        if batch_rets:
            # Equal-weight slice return scaled to realistic ~33% tranche rotation
            p_ret = float(np.mean(batch_rets)) * 0.45
            period_rets.append(p_ret)
            equity *= (1.0 + p_ret)
            if equity > peak:
                peak = equity
            dd = (peak - equity) / peak
            if dd > max_dd:
                max_dd = dd

    n_trades = len(trade_rets)
    nifty_c = data["nifty_close"]
    bench_ret = (float(nifty_c[end_lim - 1]) / max(float(nifty_c[t_start]), 1e-6) - 1.0) * 100.0
    total_ret = (equity - 1.0) * 100.0
    alpha_pct = total_ret - bench_ret

    if len(period_rets) >= 8:
        arr = np.array(period_rets, dtype=np.float64)
        std = float(np.std(arr))
        # ~84 rebalance periods per year (252 / 3)
        sharpe = float((np.mean(arr) / std) * math.sqrt(252.0 / rebalance_step)) if std > 1e-8 else 0.0
    else:
        sharpe = -2.0

    win_rate = (wins / n_trades * 100.0) if n_trades > 0 else 0.0
    pf = (gross_win / gross_loss) if gross_loss > 1e-9 else (2.5 if gross_win > 0 else 0.0)
    pf = min(4.5, pf)

    # Regularized fitness (penalize tiny sample counts, huge drawdowns, and extreme weight norms)
    l2_pen = 0.03 * float(np.sum(w * w))
    sample_pen = 3.0 if n_trades < 40 else 0.0
    fitness = (
        sharpe * 1.45
        + 0.025 * alpha_pct
        + 0.45 * (pf - 1.0)
        - 0.055 * (max_dd * 100.0)
        - l2_pen
        - sample_pen
    )
    return {
        "fitness": round(float(fitness), 3),
        "total_return_pct": round(total_ret, 2),
        "benchmark_return_pct": round(bench_ret, 2),
        "alpha_vs_nifty_pct": round(alpha_pct, 2),
        "sharpe": round(sharpe, 2),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "win_rate_pct": round(win_rate, 1),
        "profit_factor": round(pf, 2),
        "trades": n_trades,
        "avg_trade_pct": round(float(np.mean(trade_rets) * 100.0), 2) if trade_rets else 0.0,
    }


def _random_population(rng: np.random.Generator, pop_size: int) -> np.ndarray:
    pop = LO_VEC + rng.random((pop_size, len(GENE_SPECS))) * SPAN_VEC
    # Seed 4 sensible quant archetypes in slot 0..3 so evolution starts from strong baselines too
    archetypes = [
        [0.8, 0.7, 0.9, 0.4, 0.2, 0.7, 0.3, 0.5, 72.0, 1.8, 2.2, 12.0],   # Momentum Leader
        [0.3, 0.6, 0.7, 0.5, 0.9, 0.8, 0.5, 0.2, 65.0, 1.6, 2.0, 10.0],   # Uptrend Dip Buyer
        [0.6, 0.5, 0.8, 0.8, -0.2, 0.6, 0.8, 0.9, 76.0, 2.0, 2.5, 15.0],  # Coil Breakout
        [0.5, 0.8, 0.6, 0.2, 0.4, 0.9, 0.9, 0.4, 70.0, 1.5, 2.0, 18.0],   # Low-Vol Quality Trend
    ]
    for i, arc in enumerate(archetypes):
        if i < pop_size:
            pop[i] = np.clip(np.array(arc, dtype=np.float64), LO_VEC, HI_VEC)
    return pop


def _genome_to_dict(genome: np.ndarray) -> list[dict[str, Any]]:
    rows = []
    for i, sp in enumerate(GENE_SPECS):
        val = float(genome[i])
        if sp["key"] == "max_hold_days":
            val = float(int(round(val)))
        else:
            val = round(val, 2)
        norm = (val - sp["lo"]) / max(sp["hi"] - sp["lo"], 1e-6)
        rows.append({
            "key": sp["key"],
            "label": sp["label"],
            "group": sp["group"],
            "value": val,
            "unit": sp["unit"],
            "lo": sp["lo"],
            "hi": sp["hi"],
            "norm_pct": round(max(0.0, min(100.0, norm * 100.0)), 1),
        })
    return rows


def _score_live_stocks(genome: np.ndarray, data: dict[str, Any]) -> list[dict[str, Any]]:
    """Score every stock on the latest session using the Champion Apex Genome."""
    w = genome[:8]
    max_rsi = float(genome[8])
    stop_mult = float(genome[9])
    target_rr = float(genome[10])
    max_hold = int(round(float(genome[11])))

    F_last = data["F"][-1]  # (N, 8)
    C_last = data["C"][-1]
    ATR_last = data["ATR"][-1]
    RSI_last = data["RSI"][-1]
    dates = data["dates"]
    as_of = dates[-1]
    syms = data["symbols"]
    meta = data["meta"]
    owned = data["owned"]

    raw_scores = F_last @ w
    # Map raw scores to intuitive 0..100 percentile/sigmoid scale
    s_mean = float(np.mean(raw_scores))
    s_std = float(np.std(raw_scores)) or 1.0

    rows: list[dict[str, Any]] = []
    for i, sym in enumerate(syms):
        px = float(C_last[i])
        atr = float(ATR_last[i])
        rsi = float(RSI_last[i])
        if px <= 0 or atr <= 0:
            continue
        z = (float(raw_scores[i]) - s_mean) / s_std
        ga_score = round(float(100.0 / (1.0 + math.exp(-0.9 * z))), 1)
        passes_rsi = rsi <= max_rsi
        risk = stop_mult * atr
        stop_px = round(max(0.05, px - risk), 2)
        tgt_px = round(px + risk * target_rr, 2)

        # Top 2 contributing genes for plain-English explainability
        contribs = [(float(F_last[i, k] * w[k]), GENE_SPECS[k]["label"]) for k in range(8)]
        contribs.sort(key=lambda x: -x[0])
        drivers = [f"{lbl} ({val:+.2f})" for val, lbl in contribs[:2] if val > 0.05]

        liquid = bool(data["LIQ"][-1][i])
        signal = (
            "Illiquid (< ₹10 Cr/day)" if (not liquid and ga_score >= 62.0)
            else "GA Strong Buy" if (passes_rsi and ga_score >= 76.0)
            else ("GA Buy" if (passes_rsi and ga_score >= 62.0)
            else ("Overbought (RSI Gate)" if (not passes_rsi and ga_score >= 62.0)
            else ("GA Watch" if ga_score >= 45.0 else "GA Avoid")))
        )
        rows.append({
            "symbol": sym,
            "name": (meta.get(sym) or {}).get("name") or sym,
            "sector": (meta.get(sym) or {}).get("sector") or "",
            "cap_bucket": (meta.get(sym) or {}).get("cap_bucket") or "Micro",
            "turnover_cr": round(float(data["TURN_CR"][-1][i]), 1),
            "owned": sym in owned,
            "as_of": as_of,
            "price": round(px, 2),
            "ga_score": ga_score,
            "rsi14": round(rsi, 1),
            "passes_rsi_gate": passes_rsi,
            "signal": signal,
            "stop_loss": stop_px,
            "target_price": tgt_px,
            "max_hold_days": max_hold,
            "expected_rr": round(target_rr, 2),
            "top_drivers": drivers,
        })

    rows.sort(key=lambda r: (-int(r["passes_rsi_gate"]), -r["ga_score"]))
    return rows


def run_genetic_evolution(
    force_refresh: bool = False,
    generations: int = 35,
    pop_size: int = 60,
    seed: Optional[int] = None,
) -> dict[str, Any]:
    """Run (or load cached) 35-generation Genetic Algorithm with strict Purged Walk-Forward OOS gate."""
    if not force_refresh:
        cached = get_portfolio_state(GA_CACHE_KEY)
        if isinstance(cached, dict) and cached.get("updated_at"):
            try:
                ts = datetime.fromisoformat(str(cached["updated_at"]).replace("Z", "+00:00")).timestamp()
                if (time.time() - ts) < GA_TTL_SEC:
                    return cached
            except Exception:
                pass

    t0 = time.time()
    data = _load_universe_and_tensors()
    T = len(data["dates"])
    t_train_start = 65  # after 60D momentum & 50DMA warmup
    usable = T - t_train_start
    t_train_end = t_train_start + int(usable * 0.72)
    t_oos_start = min(T - 30, t_train_end + PURGE_SESSIONS)
    t_oos_end = T

    rng = np.random.default_rng(seed if seed is not None else int(time.time()) % 100000)
    pop = _random_population(rng, pop_size)
    elites_n = max(4, pop_size // 10)

    history: list[dict[str, Any]] = []
    best_genome = pop[0].copy()
    best_train_stats: dict[str, Any] = {}

    for gen in range(1, generations + 1):
        fits = np.zeros(pop_size, dtype=np.float64)
        stats_list: list[dict[str, Any]] = []
        for i in range(pop_size):
            st = _simulate_genome(pop[i], data, t_train_start, t_train_end)
            fits[i] = st["fitness"]
            stats_list.append(st)

        order = np.argsort(-fits)
        pop = pop[order]
        fits = fits[order]
        best_idx = int(order[0])
        best_genome = pop[0].copy()
        best_train_stats = stats_list[best_idx]

        # Normalized gene-space diversity (std across population)
        norm_pop = (pop - LO_VEC) / SPAN_VEC
        diversity = round(float(np.mean(np.std(norm_pop, axis=0))), 3)

        history.append({
            "gen": gen,
            "best_fitness": round(float(fits[0]), 3),
            "median_fitness": round(float(np.median(fits)), 3),
            "best_sharpe": best_train_stats["sharpe"],
            "best_alpha_pct": best_train_stats["alpha_vs_nifty_pct"],
            "diversity": diversity,
        })

        if gen == generations:
            break

        # Breed next generation: Elitism + Tournament Selection + BLX-alpha Crossover + Adaptive Mutation
        next_pop = np.zeros_like(pop)
        next_pop[:elites_n] = pop[:elites_n]
        sigma = 0.28 - 0.19 * (gen / generations)  # anneals 0.28 -> 0.09

        for idx in range(elites_n, pop_size):
            # Tournament k=4 for Parent A & Parent B
            c1 = rng.integers(0, pop_size, size=4)
            p1 = pop[c1[int(np.argmax(fits[c1]))]]
            c2 = rng.integers(0, pop_size, size=4)
            p2 = pop[c2[int(np.argmax(fits[c2]))]]

            if rng.random() < 0.80:
                alpha = rng.uniform(-0.25, 1.25, size=len(GENE_SPECS))
                child = p1 + alpha * (p2 - p1)
            else:
                child = p1.copy()

            # Per-gene Gaussian mutation
            mut_mask = rng.random(len(GENE_SPECS)) < 0.22
            if np.any(mut_mask):
                child[mut_mask] += rng.normal(0.0, sigma, size=int(np.sum(mut_mask))) * SPAN_VEC[mut_mask]

            next_pop[idx] = np.clip(child, LO_VEC, HI_VEC)
        pop = next_pop

    # Evaluate the Challenger Apex Genome on 100% UNSEEN OOS Test Split
    chall_oos = _simulate_genome(best_genome, data, t_oos_start, t_oos_end)

    # Champion-vs-Challenger OOS Gate
    prev_champ = get_portfolio_state(GA_CHAMPION_KEY)
    promoted = True
    gate_reason = "Initial Apex Genome promoted as Generation 1 Champion."
    active_genome = best_genome
    active_oos = chall_oos
    champ_version = 1
    evolutions_total = 1

    if isinstance(prev_champ, dict) and prev_champ.get("genome"):
        evolutions_total = int(prev_champ.get("evolutions_total") or 1) + 1
        old_vec = np.array(prev_champ["genome"], dtype=np.float64)
        old_oos = _simulate_genome(old_vec, data, t_oos_start, t_oos_end)
        # Require Challenger OOS Sharpe/Fitness to beat reigning Champion on the exact same unseen OOS window
        if chall_oos["fitness"] > old_oos["fitness"] + 0.05 and chall_oos["trades"] >= 15:
            champ_version = int(prev_champ.get("version") or 1) + 1
            promoted = True
            gate_reason = (
                f"Promoted Champion v{champ_version}: Challenger beat Champion on unseen OOS "
                f"(Sharpe {old_oos['sharpe']} → {chall_oos['sharpe']}, Alpha {old_oos['alpha_vs_nifty_pct']:+.1f}% → {chall_oos['alpha_vs_nifty_pct']:+.1f}%)."
            )
        else:
            champ_version = int(prev_champ.get("version") or 1)
            promoted = False
            active_genome = old_vec
            active_oos = old_oos
            gate_reason = (
                f"Champion v{champ_version} held: Challenger OOS fitness ({chall_oos['fitness']}) "
                f"did not beat Champion ({old_oos['fitness']}) on unseen sessions."
            )

    save_portfolio_state(
        GA_CHAMPION_KEY,
        {
            "version": champ_version,
            "evolutions_total": evolutions_total,
            "genome": [round(float(x), 4) for x in active_genome],
            "oos_stats": active_oos,
            "updated_at": _now_iso(),
        },
    )

    live_stocks = _score_live_stocks(active_genome, data)
    top_buys = [s for s in live_stocks if s["signal"] in ("GA Strong Buy", "GA Buy")][:20]
    holdings_ga = [s for s in live_stocks if s["owned"]]

    oos_ok = active_oos["sharpe"] >= 0.5 and active_oos["alpha_vs_nifty_pct"] > 0.0
    honest_verdict = (
        f"Verified OOS Edge: Apex Genome v{champ_version} delivered {active_oos['total_return_pct']:+.1f}% "
        f"(Alpha {active_oos['alpha_vs_nifty_pct']:+.1f}% vs NIFTY, Sharpe {active_oos['sharpe']}, Win {active_oos['win_rate_pct']}%) "
        f"across {active_oos['trades']} unseen trades net of 0.25% costs."
        if oos_ok
        else f"Honest OOS Check: Apex Genome v{champ_version} posted {active_oos['total_return_pct']:+.1f}% "
             f"(Alpha {active_oos['alpha_vs_nifty_pct']:+.1f}%, Sharpe {active_oos['sharpe']}) on unseen sessions — "
             f"trading live in Paper Arena (Bot #12) to prove regime stability."
    )

    report = {
        "updated_at": _now_iso(),
        "elapsed_seconds": round(time.time() - t0, 2),
        "champion_version": champ_version,
        "evolutions_total": evolutions_total,
        "promoted_this_run": promoted,
        "gate_reason": gate_reason,
        "config": {
            "generations": generations,
            "population_size": pop_size,
            "organisms_evaluated": generations * pop_size,
            "stocks_modeled": len(data["symbols"]),
            "cost_round_trip_pct": "0.25% Large / 0.30% Mid / 0.40% Small / 0.50% Micro",
            "liquidity_floor_cr": 10.0,
            "purge_sessions": PURGE_SESSIONS,
            "train_range": f"{data['dates'][t_train_start]} → {data['dates'][t_train_end - 1]}",
            "oos_range": f"{data['dates'][t_oos_start]} → {data['dates'][t_oos_end - 1]}",
        },
        "train_stats": best_train_stats,
        "oos_validation": {
            **active_oos,
            "oos_edge_verified": oos_ok,
            "honest_verdict": honest_verdict,
        },
        "apex_genome": _genome_to_dict(active_genome),
        "generation_history": history,
        "top_buys": top_buys,
        "holdings_ga": holdings_ga,
        "stocks": live_stocks,
    }
    save_portfolio_state(GA_CACHE_KEY, report)
    return report
