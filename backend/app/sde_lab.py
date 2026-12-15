"""Price Equations Lab — a fitted stochastic differential equation (SDE) for every stock and sector.

For log price x_t = ln S_t, each series is fitted to

    dx_t = [ mu + rho * (r_{t-1} - mu) ] dt  +  sqrt(h_t) dW_t  +  J dN_t

  * mu      : drift (shrunk 65% toward a 12%/yr prior — raw 2-year drift is very noisy)
  * rho     : short-term momentum (+) / reversal (-) of daily returns, with a variance-ratio test of
              whether 10-day moves are larger (trending) or smaller (mean-reverting) than a random walk.
              (Deviation-from-moving-average 'half-lives' are NOT used: a pure random walk shows a fake
              9-22 day half-life against its own 50-day EMA.)
  * h_t     : GARCH(1,1) variance  h_{t+1} = w + a e_t^2 + b h_t   (volatility clustering)
  * J dN_t  : jumps — robustly detected (> 4 x MAD), Poisson intensity lambda, normal jump sizes

The simplest adequate return model (constant-vol / GARCH / jump-mixture) is chosen by AIC.
Stocks are coupled to their sector and the market:  r_i = beta_m r_mkt + gamma_s r_sector_resid + e_i.

Monte Carlo (paths simulated from the fitted SDE) gives, per trade: probability of hitting the target
before the stop, expected days to exit and a 5/10/20-session price range. A walk-forward test (fit on the
first half of history, frozen, then scored on the second half) reports whether these odds actually have
skill versus a constant base rate — barriers are evaluated on daily closes in both simulation and reality.
"""

from __future__ import annotations

import logging
import math
import time
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.signal import lfilter

from .cache import get_portfolio_state, save_portfolio_state
from .lead_lag import _build_universe_meta
from .model_feedback import fetch_daily_bars

logger = logging.getLogger(__name__)

SDE_CACHE_KEY = "sde_lab_v1"
SDE_TTL_SEC = 6 * 3600
PRIOR_MU_ANNUAL = 0.12
MU_SHRINK = 0.35  # weight on the sample drift
MC_PATHS = 4000
VAL_PATHS = 800
VAL_UP, VAL_DN, VAL_H = 0.05, 0.04, 20
COST_ROUND_TRIP = 0.0025

SECTOR_INDICES: list[tuple[str, str]] = [
    ("^NSEBANK", "Banking & Financials"),
    ("^CNXIT", "IT Services"),
    ("^CNXPHARMA", "Pharma & Healthcare"),
    ("^CNXAUTO", "Auto & EV"),
    ("^CNXMETAL", "Metals & Mining"),
    ("^CNXFMCG", "FMCG & Staples"),
    ("^CNXENERGY", "Energy, Oil & Power"),
    ("^CNXINFRA", "Infra & Industrials"),
    ("^CNXREALTY", "Real Estate"),
    ("^CNXMEDIA", "Media & Communication"),
]
SECTOR_KEYWORDS: list[tuple[tuple[str, ...], str]] = [
    (("bank", "financial", "finance", "insurance", "capital market"), "^NSEBANK"),
    (("information technology", "software", "technology"), "^CNXIT"),
    (("pharma", "healthcare", "hospital", "diagnostic"), "^CNXPHARMA"),
    (("auto",), "^CNXAUTO"),
    (("metal", "mining", "steel", "basic material", "chemical"), "^CNXMETAL"),
    (("fast moving", "fmcg", "consumer defensive", "food", "consumer staples"), "^CNXFMCG"),
    (("oil", "gas", "energy", "power", "utilit", "fuel"), "^CNXENERGY"),
    (("industrial", "capital goods", "construction", "cement", "engineering", "infra"), "^CNXINFRA"),
    (("realty", "real estate"), "^CNXREALTY"),
    (("media", "entertainment", "communication", "telecom"), "^CNXMEDIA"),
]


def _sector_index_for(sector: str) -> Optional[str]:
    s = (sector or "").lower()
    for keys, idx in SECTOR_KEYWORDS:
        if any(k in s for k in keys):
            return idx
    return None


# ---------------------------------------------------------------------------
# Fitting pieces
# ---------------------------------------------------------------------------

def _garch_filter(e: np.ndarray, w: float, a: float, b: float, h0: float) -> np.ndarray:
    # h_t = w + a e_{t-1}^2 + b h_{t-1}  (vectorised via a linear filter)
    x = np.empty_like(e)
    x[0] = h0
    x[1:] = w + a * e[:-1] ** 2
    h, _ = lfilter([1.0], [1.0, -b], x, zi=[0.0])
    return np.maximum(h, 1e-10)


def _garch_fit(e: np.ndarray) -> Optional[dict[str, float]]:
    v0 = float(np.var(e))
    if v0 <= 0 or len(e) < 150:
        return None

    def nll(p: np.ndarray) -> float:
        w, a, b = p
        if w <= 0 or a < 0 or b < 0 or a + b >= 0.995:
            return 1e12
        h = _garch_filter(e, w, a, b, v0)
        return float(0.5 * np.sum(np.log(2 * np.pi * h) + e ** 2 / h))

    best = None
    for a0, b0 in ((0.06, 0.90), (0.10, 0.80), (0.03, 0.95)):
        x0 = np.array([v0 * (1 - a0 - b0), a0, b0])
        try:
            res = minimize(nll, x0, method="Nelder-Mead", options={"maxiter": 400, "xatol": 1e-9, "fatol": 1e-6})
        except Exception:
            continue
        if best is None or res.fun < best.fun:
            best = res
    if best is None or best.fun >= 1e11:
        return None
    w, a, b = (float(v) for v in best.x)
    return {"w": w, "a": a, "b": b, "nll": float(best.fun), "persistence": a + b, "long_run_var": w / max(1e-9, 1 - a - b)}


def _normal_nll(r: np.ndarray, m: float, s2: float) -> float:
    return float(0.5 * np.sum(np.log(2 * np.pi * s2) + (r - m) ** 2 / s2))


def fit_series(close: pd.Series) -> Optional[dict[str, Any]]:
    c = close.dropna()
    c = c[c > 0]
    if len(c) < 200:
        return None
    x = np.log(c.to_numpy(dtype=float))
    r = np.diff(x)
    n = len(r)

    # Drift & diffusion
    mu_raw = float(np.mean(r))
    sig = float(np.std(r, ddof=1))
    mu_d = MU_SHRINK * mu_raw + (1 - MU_SHRINK) * PRIOR_MU_ANNUAL / 252.0
    mu_se_annual = sig * math.sqrt(252.0) / math.sqrt(n / 252.0)

    # Jumps (robust)
    med = float(np.median(r))
    mad = 1.4826 * float(np.median(np.abs(r - med))) + 1e-9
    jmask = np.abs(r - med) > 4.0 * mad
    nj = int(jmask.sum())
    lam = nj / (n / 252.0)
    rj = r[jmask]
    r_core = r[~jmask]
    s_core = float(np.std(r_core, ddof=1)) if len(r_core) > 20 else sig
    mu_j = float(np.mean(rj)) if nj else 0.0
    s_j = float(np.std(rj, ddof=1)) if nj > 1 else (abs(mu_j) if nj else 0.0)

    # Short-term dynamics: AR(1) of daily returns + Lo-MacKinlay variance ratio VR(10)
    ema = pd.Series(x).ewm(span=50, adjust=False).mean().to_numpy()
    d = x - ema  # descriptive only: distance from the 50-day trend
    rc = np.clip(r - med, -4.0 * mad, 4.0 * mad)
    rho = float(np.corrcoef(rc[:-1], rc[1:])[0, 1]) if n > 50 else 0.0
    rho_t = rho * math.sqrt(n)
    q = 10
    r10 = np.convolve(rc, np.ones(q), mode="valid")
    vr = float(np.var(r10, ddof=1) / (q * np.var(rc, ddof=1))) if n > 3 * q else 1.0
    vr_z = (vr - 1.0) / math.sqrt(2 * (2 * q - 1) * (q - 1) / (3 * q * n))
    ar_significant = bool(abs(rho_t) >= 2.5)
    if vr_z <= -2.0:
        regime = "Mean-reverting"
    elif vr_z >= 2.0:
        regime = "Trending"
    else:
        regime = "Random-walk-like"

    # Volatility dynamics (GARCH on de-jumped residuals)
    e = np.where(jmask, np.sign(r - med) * 4.0 * mad, r - med)
    g = _garch_fit(e)
    if g:
        h_path = _garch_filter(e, g["w"], g["a"], g["b"], float(np.var(e)))
        h_now = float(g["w"] + g["a"] * e[-1] ** 2 + g["b"] * h_path[-1])
    else:
        h_now = s_core ** 2

    # Model selection on the return distribution (AIC)
    aic = {"Constant volatility": 2 * 2 + 2 * _normal_nll(r, mu_raw, sig ** 2)}
    if g:
        aic["GARCH volatility"] = 2 * 4 + 2 * float(g["nll"])
    if nj >= 3:
        p = nj / n
        dens = (1 - p) * np.exp(-0.5 * (r - med) ** 2 / s_core ** 2) / math.sqrt(2 * math.pi * s_core ** 2) + p * np.exp(
            -0.5 * (r - med - mu_j) ** 2 / (s_core ** 2 + s_j ** 2)
        ) / math.sqrt(2 * math.pi * (s_core ** 2 + s_j ** 2))
        aic["Jump-diffusion"] = 2 * 5 + 2 * float(-np.sum(np.log(np.maximum(dens, 1e-300))))
    best_model = min(aic, key=aic.get)

    return {
        "price": round(float(c.iloc[-1]), 2),
        "n_days": n,
        "mu_d": mu_d,
        "drift_raw_pct": round(mu_raw * 252 * 100, 1),
        "drift_used_pct": round(mu_d * 252 * 100, 1),
        "drift_se_pct": round(mu_se_annual * 100, 1),
        "vol_pct": round(sig * math.sqrt(252) * 100, 1),
        "vol_now_pct": round(math.sqrt(h_now * 252) * 100, 1),
        "vol_long_run_pct": round(math.sqrt(g["long_run_var"] * 252) * 100, 1) if g else round(s_core * math.sqrt(252) * 100, 1),
        "garch": {k: round(v, 8) for k, v in g.items() if k in ("w", "a", "b", "persistence")} if g else None,
        "h_now": h_now,
        "s_core": s_core,
        "jumps_per_year": round(lam, 2),
        "jump_mean_pct": round(mu_j * 100, 2),
        "jump_abs_avg_pct": round(float(np.mean(np.abs(rj))) * 100, 2) if nj else 0.0,
        "jump_sd": s_j,
        "jump_p_daily": nj / n,
        "rho": round(rho, 3),
        "rho_t": round(rho_t, 2),
        "ar_significant": ar_significant,
        "variance_ratio_10d": round(vr, 3),
        "variance_ratio_z": round(vr_z, 2),
        "r_last": float(rc[-1]) + med,
        "regime": regime,
        "deviation_from_trend_pct": round(float(d[-1]) * 100, 2),
        "trend_level": round(float(math.exp(ema[-1])), 2),
        "best_model": best_model,
        "aic": {k: round(v, 1) for k, v in aic.items()},
    }


# ---------------------------------------------------------------------------
# Monte Carlo from the fitted SDE
# ---------------------------------------------------------------------------

def _simulate(fit: dict[str, Any], x0: np.ndarray, rprev0: np.ndarray, h0: np.ndarray, H: int, N: int, rng: np.random.Generator,
              use_ar: bool = True, use_garch: bool = True, use_jumps: bool = True) -> np.ndarray:
    """Return simulated log-price paths, shape (len(x0), N, H). Vectorised over start points and paths."""
    K = len(x0)
    x = np.repeat(x0[:, None], N, axis=1)
    rprev = np.repeat(rprev0[:, None], N, axis=1)
    h = np.repeat(h0[:, None], N, axis=1)
    g = fit.get("garch") if use_garch else None
    rho = fit["rho"] if (use_ar and fit["ar_significant"]) else 0.0
    p_j = fit["jump_p_daily"] if use_jumps else 0.0
    out = np.empty((K, N, H))
    for t in range(H):
        z = rng.standard_normal((K, N))
        e = np.sqrt(h) * z
        jump = 0.0
        if p_j > 0:
            hit = rng.random((K, N)) < p_j
            jump = np.where(hit, fit["jump_mean_pct"] / 100.0 + fit["jump_sd"] * rng.standard_normal((K, N)), 0.0)
        step = fit["mu_d"] + rho * (rprev - fit["mu_d"]) + e + jump
        x = x + step
        rprev = step
        if g:
            h = g["w"] + g["a"] * e ** 2 + g["b"] * h
        out[:, :, t] = x
    return out


def _barrier_stats(paths: np.ndarray, x0: np.ndarray, up: np.ndarray, dn: np.ndarray) -> dict[str, np.ndarray]:
    """paths (K,N,H) of log prices; up/dn as log thresholds per start point."""
    K, N, H = paths.shape
    hit_up = paths >= up[:, None, None]
    hit_dn = paths <= dn[:, None, None]
    big = H + 10
    t_up = np.where(hit_up.any(axis=2), hit_up.argmax(axis=2), big)
    t_dn = np.where(hit_dn.any(axis=2), hit_dn.argmax(axis=2), big)
    up_first = t_up < t_dn
    dn_first = t_dn <= t_up
    dn_first &= t_dn < big
    neither = ~(up_first | dn_first)
    exit_t = np.minimum(np.minimum(t_up, t_dn), H - 1) + 1
    return {
        "p_up": up_first.mean(axis=1),
        "p_dn": dn_first.mean(axis=1),
        "p_neither": neither.mean(axis=1),
        "exp_days": exit_t.mean(axis=1),
    }


# ---------------------------------------------------------------------------
# Walk-forward validation of the odds
# ---------------------------------------------------------------------------

def _auc(scores: np.ndarray, labels: np.ndarray) -> Optional[float]:
    pos, neg = labels == 1, labels == 0
    if pos.sum() < 5 or neg.sum() < 5:
        return None
    ranks = pd.Series(scores).rank().to_numpy()
    return float((ranks[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * neg.sum()))


VARIANTS: dict[str, dict[str, bool]] = {
    "Constant volatility (GBM)": {"use_ar": False, "use_garch": False, "use_jumps": False},
    "GARCH volatility": {"use_ar": False, "use_garch": True, "use_jumps": False},
    "GARCH + jumps": {"use_ar": False, "use_garch": True, "use_jumps": True},
    "GARCH + jumps + momentum/reversal": {"use_ar": True, "use_garch": True, "use_jumps": True},
}


def _validate(closes: dict[str, pd.Series], rng: np.random.Generator) -> dict[str, Any]:
    preds: dict[str, list[float]] = {k: [] for k in VARIANTS}
    labels: list[int] = []
    base_rates: list[float] = []
    for sym, c in closes.items():
        c = c.dropna()
        if len(c) < 400:
            continue
        x_all = np.log(c.to_numpy(dtype=float))
        split = len(x_all) // 2
        fit = fit_series(c.iloc[: split + 1])
        if not fit:
            continue
        r_all = np.diff(x_all)
        med = float(np.median(r_all[:split]))
        mad = 1.4826 * float(np.median(np.abs(r_all[:split] - med))) + 1e-9
        e_all = np.clip(r_all - med, -4 * mad, 4 * mad)
        g = fit.get("garch")
        h_all = _garch_filter(e_all, g["w"], g["a"], g["b"], float(np.var(e_all[:split]))) if g else None

        def realized(i: int) -> Optional[int]:
            fut = x_all[i + 1 : i + 1 + VAL_H]
            if len(fut) < VAL_H:
                return None
            upl, dnl = x_all[i] + math.log(1 + VAL_UP), x_all[i] + math.log(1 - VAL_DN)
            for v in fut:
                if v >= upl:
                    return 1
                if v <= dnl:
                    return 0
            return 0

        train_lab = [v for v in (realized(i) for i in range(60, split - VAL_H, 5)) if v is not None]
        if len(train_lab) < 10:
            continue
        base = float(np.mean(train_lab))
        idx = [i for i in range(split, len(x_all) - VAL_H - 1, 5)]
        if not idx:
            continue
        idx_a = np.array(idx)
        x0 = x_all[idx_a]
        rprev0 = np.array([r_all[i - 1] for i in idx])
        flat_var = fit["s_core"] ** 2
        flat_var_j = flat_var + fit["jump_p_daily"] * (fit["jump_sd"] ** 2 + (fit["jump_mean_pct"] / 100) ** 2)
        h_garch = np.array([(g["w"] + g["a"] * e_all[i - 1] ** 2 + g["b"] * h_all[i - 1]) for i in idx]) if g else np.full(len(idx), flat_var)
        up = x0 + math.log(1 + VAL_UP)
        dn = x0 + math.log(1 - VAL_DN)
        for name, flags in VARIANTS.items():
            if flags["use_garch"]:
                h0 = h_garch
            else:
                h0 = np.full(len(idx), flat_var if flags["use_jumps"] else flat_var_j)
            paths = _simulate(fit, x0, rprev0, h0, VAL_H, VAL_PATHS, rng, **flags)
            p = _barrier_stats(paths, x0, up, dn)["p_up"]
            preds[name].extend(float(v) for v in p)
        for i in idx:
            labels.append(realized(i) or 0)
            base_rates.append(base)

    if len(labels) < 200:
        return {"available": False, "reason": "Not enough history to validate"}
    y = np.array(labels, dtype=float)
    pb = np.array(base_rates)
    b_base = float(np.mean((pb - y) ** 2))
    variants = []
    for name in VARIANTS:
        pv = np.array(preds[name])
        b = float(np.mean((pv - y) ** 2))
        variants.append({
            "variant": name,
            "brier": round(b, 4),
            "skill_vs_base_pct": round((1 - b / b_base) * 100, 2),
            "auc": round(_auc(pv, y) or 0.0, 3),
        })
    best = min(variants, key=lambda v: v["brier"])
    pf = np.array(preds[best["variant"]])
    calib = []
    for lo, hi in ((0, 0.25), (0.25, 0.35), (0.35, 0.45), (0.45, 0.55), (0.55, 1.01)):
        sel = (pf >= lo) & (pf < hi)
        if sel.sum() >= 20:
            calib.append({
                "bucket": f"{int(lo*100)}–{int(min(hi,1)*100)}%",
                "count": int(sel.sum()),
                "predicted_pct": round(float(pf[sel].mean()) * 100, 1),
                "realized_pct": round(float(y[sel].mean()) * 100, 1),
            })
    return {
        "available": True,
        "samples": int(len(y)),
        "setup": f"+{int(VAL_UP*100)}% target vs -{int(VAL_DN*100)}% stop within {VAL_H} sessions, on daily closes; fit on first half, scored on second half every 5 sessions",
        "realized_hit_pct": round(float(y.mean()) * 100, 1),
        "brier_base_rate": round(b_base, 4),
        "variants": variants,
        "best_variant": best["variant"],
        "best_skill_vs_base_pct": best["skill_vs_base_pct"],
        "has_skill": best["skill_vs_base_pct"] > 0.5,
        "calibration": calib,
    }


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def compute_sde_lab(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(SDE_CACHE_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < SDE_TTL_SEC:
            return cached

    t0 = time.time()
    rng = np.random.default_rng(20261213)
    meta = _build_universe_meta()
    syms = sorted(meta.keys())
    bars = fetch_daily_bars(syms, period="2y")
    idx_bars = fetch_daily_bars(["^NSEI"] + [s[0] for s in SECTOR_INDICES], period="2y", raw=True)
    mkt = idx_bars.get("^NSEI")
    if mkt is None:
        raise RuntimeError("NIFTY 50 history unavailable")
    r_m = np.log(mkt["Close"]).diff()

    omni = get_portfolio_state("omni_ml_latest_v1") or {}
    omni_map = {x["symbol"]: x for x in (omni.get("items") or [])}

    # Sector SDEs + sector residual returns (orthogonal to the market)
    sector_rows = []
    sector_resid: dict[str, pd.Series] = {}
    nifty_fit = fit_series(mkt["Close"])
    for tick, name in SECTOR_INDICES:
        df = idx_bars.get(tick)
        if df is None:
            continue
        f = fit_series(df["Close"])
        if not f:
            continue
        r_s = np.log(df["Close"]).diff()
        al = pd.concat([r_s, r_m], axis=1, join="inner").dropna()
        beta = float(np.cov(al.iloc[:, 0], al.iloc[:, 1])[0, 1] / al.iloc[:, 1].var())
        r2 = float(np.corrcoef(al.iloc[:, 0], al.iloc[:, 1])[0, 1] ** 2)
        sector_resid[tick] = (al.iloc[:, 0] - beta * al.iloc[:, 1])
        sector_rows.append({"index": tick, "sector": name, "beta_market": round(beta, 2), "market_share_pct": round(r2 * 100, 1), **{k: v for k, v in f.items() if k not in ("h_now", "s_core", "mu_d", "jump_sd", "jump_p_daily")}})

    closes_for_val: dict[str, pd.Series] = {s: bars[s]["Close"] for s in syms if s in bars and len(bars[s]) >= 220}
    validation = _validate(closes_for_val, rng)
    prod_flags = VARIANTS.get(validation.get("best_variant", ""), VARIANTS["GARCH + jumps"])

    stock_rows = []
    for sym in syms:
        df = bars.get(sym)
        if df is None or len(df) < 220:
            continue
        f = fit_series(df["Close"])
        if not f:
            continue

        # Market / sector / own decomposition
        r_i = np.log(df["Close"]).diff()
        sec_tick = _sector_index_for(meta[sym]["sector"])
        cols = [r_i, r_m] + ([sector_resid[sec_tick]] if sec_tick in sector_resid else [])
        al = pd.concat(cols, axis=1, join="inner").dropna()
        y = al.iloc[:, 0].to_numpy()
        Xr = np.column_stack([np.ones(len(al))] + [al.iloc[:, j].to_numpy() for j in range(1, al.shape[1])])
        coef = np.linalg.lstsq(Xr, y, rcond=None)[0]
        var_y = float(np.var(y))
        mkt_share = float(coef[1] ** 2 * np.var(Xr[:, 1]) / var_y) if var_y > 0 else 0.0
        sec_share = float(coef[2] ** 2 * np.var(Xr[:, 2]) / var_y) if (var_y > 0 and Xr.shape[1] > 2) else 0.0
        own_share = max(0.0, 1.0 - mkt_share - sec_share)

        # Trade odds from the fitted SDE using Omni stop / target (fallback -5% / +8%)
        om = omni_map.get(sym, {})
        px = f["price"]
        stop = float(om.get("stop_loss") or px * 0.95)
        tgt = float(om.get("target_price") or px * 1.08)
        if not (px * 0.85 <= stop < px * 0.995):
            stop = px * 0.95
        if not (px * 1.01 < tgt <= px * 1.35):
            tgt = px * 1.08
        x0 = np.array([math.log(px)])
        rprev0 = np.array([f["r_last"]])
        if prod_flags["use_garch"]:
            h0 = np.array([f["h_now"]])
        elif prod_flags["use_jumps"]:
            h0 = np.array([f["s_core"] ** 2])
        else:
            h0 = np.array([f["s_core"] ** 2 + f["jump_p_daily"] * (f["jump_sd"] ** 2 + (f["jump_mean_pct"] / 100) ** 2)])
        paths = _simulate(f, x0, rprev0, h0, 20, MC_PATHS, rng, **prod_flags)
        st = _barrier_stats(paths, x0, np.array([math.log(tgt)]), np.array([math.log(stop)]))
        # Standardised geometry (+5% / -4%, the setup the walk-forward test validated) for ranking
        std = _barrier_stats(paths, x0, x0 + math.log(1 + VAL_UP), x0 + math.log(1 - VAL_DN))
        p_up_std, p_dn_std = float(std["p_up"][0]), float(std["p_dn"][0])
        ev_std = p_up_std * VAL_UP * 100 - p_dn_std * VAL_DN * 100 - COST_ROUND_TRIP * 100
        p_up, p_dn = float(st["p_up"][0]), float(st["p_dn"][0])
        tgt_pct = (tgt / px - 1) * 100
        stop_pct = (1 - stop / px) * 100
        ev = p_up * tgt_pct - p_dn * stop_pct - COST_ROUND_TRIP * 100
        q = {h: np.exp(np.percentile(paths[0, :, h - 1], [10, 50, 90])) for h in (5, 10, 20)}

        jump_risk = bool(f["jumps_per_year"] >= 2.5 and f["jump_abs_avg_pct"] >= stop_pct)
        stock_rows.append({
            "symbol": sym,
            "name": meta[sym]["name"],
            "sector": meta[sym]["sector"],
            "sector_index": sec_tick,
            "owned": bool(meta[sym]["owned"]),
            **{k: v for k, v in f.items() if k not in ("h_now", "s_core", "mu_d", "jump_sd", "jump_p_daily")},
            "beta_market": round(float(coef[1]), 2),
            "gamma_sector": round(float(coef[2]), 2) if Xr.shape[1] > 2 else None,
            "share_market_pct": round(mkt_share * 100, 1),
            "share_sector_pct": round(sec_share * 100, 1),
            "share_own_pct": round(own_share * 100, 1),
            "stop_loss": round(stop, 2),
            "target": round(tgt, 2),
            "stop_pct": round(stop_pct, 2),
            "target_pct": round(tgt_pct, 2),
            "p_target_first_pct": round(p_up * 100, 1),
            "p_stop_first_pct": round(p_dn * 100, 1),
            "p_neither_pct": round(float(st["p_neither"][0]) * 100, 1),
            "expected_days_to_exit": round(float(st["exp_days"][0]), 1),
            "expected_value_pct": round(ev, 2),
            "p_up_std_pct": round(p_up_std * 100, 1),
            "p_dn_std_pct": round(p_dn_std * 100, 1),
            "ev_std_pct": round(ev_std, 2),
            "exp_days_std": round(float(std["exp_days"][0]), 1),
            "range": {str(h): [round(float(v), 2) for v in q[h]] for h in q},
            "jump_risk": jump_risk,
        })

    stock_rows.sort(key=lambda r: -r["ev_std_pct"])

    regimes: dict[str, int] = {}
    models: dict[str, int] = {}
    for r in stock_rows:
        regimes[r["regime"]] = regimes.get(r["regime"], 0) + 1
        models[r["best_model"]] = models.get(r["best_model"], 0) + 1

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 1),
        "equation": "dx = [μ + ρ(r₋₁ − μ)]dt + √h dW + J dN,   h(t+1) = ω + α e(t)² + β h(t)",
        "odds_model": validation.get("best_variant"),
        "stocks_fitted": len(stock_rows),
        "regime_counts": regimes,
        "best_model_counts": models,
        "nifty": {k: v for k, v in (nifty_fit or {}).items() if k not in ("h_now", "s_core", "mu_d", "jump_sd", "jump_p_daily")},
        "sectors": sector_rows,
        "stocks": stock_rows,
        "validation": validation,
        "notes": [
            "Drift is shrunk toward 12%/yr: two years of data leave a ±15–30%/yr margin of error on a stock's own drift.",
            "Momentum/reversal (ρ) is only used when |t| ≥ 2.5; the variance ratio says whether 10-day moves are bigger (trending) or smaller (mean-reverting) than a random walk.",
            "The model used for live odds is the variant that scored best in the walk-forward test.",
            "Odds come from 4,000 simulated 20-session paths; barriers use daily closes (intraday touches are not modelled).",
            "These are probabilities under a fitted model, not forecasts of exact prices; parameters are refit daily.",
        ],
    }
    save_portfolio_state(SDE_CACHE_KEY, result)
    return result
