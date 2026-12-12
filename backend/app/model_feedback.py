"""Self-Learning Model Feedback Loop for the Omni-ML Meta-Predictor.

Closes the loop between live predictions and realized outcomes — strictly without look-ahead:

  1. LABEL  : Every daily Omni-ML snapshot (omni_daily_feature_store) is labeled once the
              future has actually happened. Entry = NEXT session's open after the snapshot
              date. Labels: forward 5D / 10D / 20D returns + a triple-barrier hit label
              (+5% target before -4% stop within 20 sessions; same-bar ties count as losses).
  2. SCORE  : Calibration (predicted probability bucket vs realized hit rate), Brier score,
              and per-engine realized lift (hit rate when an engine was bullish vs not).
  3. LEARN  : Once >= 300 final labels across >= 12 distinct snapshot dates exist, fits an
              L2-regularised logistic regression of the realized hit label on the six
              Layer-2 log-odds contributions. Coefficients become per-engine multipliers,
              shrunk toward 1.0 and clamped to [0.4, 1.6].
  4. GUARD  : The new multipliers are adopted ONLY if they beat the current fixed weights on
              a chronological hold-out (newest 30% of snapshot dates) by log-loss. Otherwise
              Omni-ML keeps the hand-calibrated priors. Every fit is versioned in history.
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import yfinance as yf

from .cache import DB_PATH, _db_lock, get_portfolio_state, save_portfolio_state

logger = logging.getLogger(__name__)

WEIGHTS_KEY = "omni_adaptive_weights_v1"
ENGINE_KEYS = ["l1", "quant", "sm", "cfa", "ts", "buzz"]
ENGINE_LABELS = {
    "l1": "Layer-1 ML Ensemble",
    "quant": "qtmath Quant Edge",
    "sm": "Smart Money & Orders",
    "cfa": "CFA Forensics & Valuation",
    "ts": "Time-Series & Chart Regime",
    "buzz": "News Buzz & Overbought Guard",
}
FEATURE_FIELD = {"quant": "d_quant", "sm": "d_sm", "cfa": "d_cfa", "ts": "d_ts", "buzz": "d_buzz"}

MIN_FINAL_LABELS = 300
MIN_DISTINCT_DATES = 12
SHRINK_N0 = 600.0
TARGET_PCT = 0.05
STOP_PCT = 0.04
HORIZON_BARS = 20
ADOPT_MIN_IMPROVEMENT = 0.001

_mult_cache: dict[str, Any] = {"ts": 0.0, "mult": None}


def _logit(p: float) -> float:
    pc = max(0.03, min(0.97, float(p)))
    return math.log(pc / (1.0 - pc))


def realtime_session_date() -> str:
    """NSE session that real-time data belongs to (IST). Weekday after 09:15 -> today, otherwise the
    previous weekday. Outcomes are always measured from the first bar STRICTLY after this date."""
    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    if now.weekday() < 5 and (now.hour * 60 + now.minute) >= 9 * 60 + 15:
        return now.date().isoformat()
    d = now.date() - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -12.0, 12.0)))


def get_active_multipliers() -> dict[str, float]:
    """Per-engine log-odds multipliers consumed by Omni-ML Layer 2 (1.0 = hand-calibrated prior)."""
    if _mult_cache["mult"] is not None and (time.time() - _mult_cache["ts"]) < 120:
        return dict(_mult_cache["mult"])
    st = get_portfolio_state(WEIGHTS_KEY) or {}
    learned = st.get("multipliers") if st.get("adopted") else None
    out = {k: float((learned or {}).get(k, 1.0)) for k in ENGINE_KEYS}
    _mult_cache["mult"] = out
    _mult_cache["ts"] = time.time()
    return dict(out)


def _ensure_labels_table() -> None:
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS omni_daily_feature_store (
                    snap_date TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    price REAL NOT NULL,
                    omni_prob_pct REAL NOT NULL,
                    features_json TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    PRIMARY KEY (snap_date, symbol)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS omni_feature_labels (
                    snap_date TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    entry_date TEXT,
                    entry_price REAL,
                    fwd_5d REAL,
                    fwd_10d REAL,
                    fwd_20d REAL,
                    hit_label INTEGER,
                    bars_seen INTEGER NOT NULL DEFAULT 0,
                    is_final INTEGER NOT NULL DEFAULT 0,
                    labeled_at REAL NOT NULL,
                    PRIMARY KEY (snap_date, symbol)
                )
                """
            )
            conn.commit()
        finally:
            conn.close()


def fetch_daily_bars(symbols: list[str], period: str = "6mo", raw: bool = False) -> dict[str, pd.DataFrame]:
    """Batch-download daily OHLC bars. Returns {SYMBOL: df[Open,High,Low,Close]} with naive date index.
    raw=True uses tickers exactly as given (global indices, futures, ADRs); otherwise NSE '.NS' is appended."""
    out: dict[str, pd.DataFrame] = {}
    syms = sorted({s.strip().upper() for s in symbols if s and s.strip()})
    for start in range(0, len(syms), 60):
        chunk = syms[start : start + 60]
        yf_syms = [s if (raw or s.startswith("^") or s.endswith(".NS")) else f"{s}.NS" for s in chunk]
        try:
            batch = yf.download(
                tickers=yf_syms if len(yf_syms) > 1 else yf_syms[0],
                period=period,
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                threads=True,
                progress=False,
            )
        except Exception as exc:
            logger.warning("Daily bar download error: %s", exc)
            continue
        if batch is None or batch.empty:
            continue
        for sym, yfs in zip(chunk, yf_syms):
            try:
                if isinstance(batch.columns, pd.MultiIndex):
                    lv0 = batch.columns.get_level_values(0)
                    lv1 = batch.columns.get_level_values(1)
                    if yfs in lv0:
                        sub = batch[yfs].copy()
                    elif yfs in lv1:
                        sub = batch.xs(yfs, axis=1, level=1).copy()
                    else:
                        continue
                else:
                    if len(yf_syms) != 1:
                        continue
                    sub = batch.copy()
                if not {"Open", "High", "Low", "Close"}.issubset(sub.columns):
                    continue
                sub = sub[["Open", "High", "Low", "Close"]].apply(pd.to_numeric, errors="coerce").dropna()
                sub = sub[(sub["Close"] > 0) & (sub["Open"] > 0)]
                if sub.empty:
                    continue
                idx = pd.to_datetime(sub.index)
                if getattr(idx, "tz", None) is not None:
                    idx = idx.tz_localize(None)
                sub.index = idx.normalize()
                sub = sub[~sub.index.duplicated(keep="last")].sort_index()
                out[sym] = sub
            except Exception:
                continue
    return out


def label_matured_snapshots() -> dict[str, Any]:
    """Attach realized forward outcomes to past Omni-ML snapshots (entry = next session open)."""
    _ensure_labels_table()
    today = date.today().isoformat()
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            rows = conn.execute(
                """
                SELECT f.snap_date, f.symbol
                FROM omni_daily_feature_store f
                LEFT JOIN omni_feature_labels l
                  ON f.snap_date = l.snap_date AND f.symbol = l.symbol
                WHERE (l.is_final IS NULL OR l.is_final = 0) AND f.snap_date < ?
                """,
                (today,),
            ).fetchall()
        finally:
            conn.close()

    if not rows:
        return {"pending_rows": 0, "updated": 0, "newly_final": 0}

    syms = sorted({r[1] for r in rows})
    oldest = min(r[0] for r in rows)
    days_back = (date.today() - date.fromisoformat(oldest)).days + 10
    period = "3mo" if days_back <= 85 else ("6mo" if days_back <= 175 else "1y")
    bars = fetch_daily_bars(syms, period=period)

    updates: list[tuple] = []
    newly_final = 0
    now_ts = time.time()
    for snap, sym in rows:
        df = bars.get(sym)
        if df is None:
            continue
        fwd = df[df.index > pd.Timestamp(snap)]
        if fwd.empty:
            continue
        o = fwd["Open"].to_numpy(dtype=float)
        h = fwd["High"].to_numpy(dtype=float)
        lo = fwd["Low"].to_numpy(dtype=float)
        c = fwd["Close"].to_numpy(dtype=float)
        entry = float(o[0])
        if entry <= 0:
            continue
        n = len(c)
        f5 = round((c[4] / entry - 1.0) * 100.0, 3) if n >= 5 else None
        f10 = round((c[9] / entry - 1.0) * 100.0, 3) if n >= 10 else None
        f20 = round((c[19] / entry - 1.0) * 100.0, 3) if n >= 20 else None

        hit: Optional[int] = None
        final = 0
        stop_px = entry * (1.0 - STOP_PCT)
        tgt_px = entry * (1.0 + TARGET_PCT)
        for i in range(min(n, HORIZON_BARS)):
            if lo[i] <= stop_px:
                hit, final = 0, 1
                break
            if h[i] >= tgt_px:
                hit, final = 1, 1
                break
        if hit is None and n >= HORIZON_BARS:
            hit, final = 0, 1
        # Row stays open until all 20 sessions exist (so fwd_20d fills in);
        # the barrier hit label is usable for learning as soon as it resolves.
        is_final = 1 if n >= HORIZON_BARS else 0
        if is_final:
            newly_final += 1
        updates.append(
            (
                snap,
                sym,
                str(fwd.index[0].date()),
                round(entry, 4),
                f5,
                f10,
                f20,
                hit,
                int(min(n, HORIZON_BARS)),
                is_final,
                now_ts,
            )
        )

    if updates:
        with _db_lock:
            conn = sqlite3.connect(DB_PATH, check_same_thread=False)
            try:
                conn.executemany(
                    """
                    INSERT INTO omni_feature_labels
                        (snap_date, symbol, entry_date, entry_price, fwd_5d, fwd_10d, fwd_20d,
                         hit_label, bars_seen, is_final, labeled_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(snap_date, symbol) DO UPDATE SET
                        entry_date = excluded.entry_date,
                        entry_price = excluded.entry_price,
                        fwd_5d = excluded.fwd_5d,
                        fwd_10d = excluded.fwd_10d,
                        fwd_20d = excluded.fwd_20d,
                        hit_label = excluded.hit_label,
                        bars_seen = excluded.bars_seen,
                        is_final = excluded.is_final,
                        labeled_at = excluded.labeled_at
                    """,
                    updates,
                )
                conn.commit()
            finally:
                conn.close()

    return {"pending_rows": len(rows), "updated": len(updates), "newly_final": newly_final}


def _load_labeled_rows(final_only: bool = True) -> list[dict[str, Any]]:
    _ensure_labels_table()
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            q = """
                SELECT f.snap_date, f.symbol, f.omni_prob_pct, f.features_json,
                       l.hit_label, l.fwd_5d, l.fwd_10d, l.fwd_20d, l.is_final
                FROM omni_daily_feature_store f
                JOIN omni_feature_labels l ON f.snap_date = l.snap_date AND f.symbol = l.symbol
            """
            if final_only:
                q += " WHERE l.hit_label IS NOT NULL"
            rows = conn.execute(q).fetchall()
        finally:
            conn.close()
    out = []
    for snap, sym, prob, fj, hit, f5, f10, f20, fin in rows:
        try:
            fv = json.loads(fj)
        except Exception:
            continue
        out.append({
            "snap_date": snap,
            "symbol": sym,
            "omni_prob": float(prob) / 100.0,
            "fv": fv,
            "hit": None if hit is None else int(hit),
            "fwd_5d": f5,
            "fwd_10d": f10,
            "fwd_20d": f20,
            "final": int(fin or 0),
        })
    return out


def _design_matrix(rows: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    X = np.zeros((len(rows), len(ENGINE_KEYS)), dtype=float)
    base_logit = np.zeros(len(rows), dtype=float)
    y = np.zeros(len(rows), dtype=float)
    for i, r in enumerate(rows):
        fv = r["fv"]
        base = float(fv.get("base_rate", 0.40))
        bl = _logit(base)
        base_logit[i] = bl
        X[i, 0] = _logit(float(fv.get("l1_prob", base))) - bl
        for j, k in enumerate(ENGINE_KEYS[1:], start=1):
            X[i, j] = float(fv.get(FEATURE_FIELD[k], 0.0))
        y[i] = float(r["hit"] or 0)
    return X, base_logit, y


def _log_loss(y: np.ndarray, p: np.ndarray) -> float:
    pc = np.clip(p, 1e-4, 1.0 - 1e-4)
    return float(-np.mean(y * np.log(pc) + (1.0 - y) * np.log(1.0 - pc)))


def fit_adaptive_weights() -> dict[str, Any]:
    """Learn per-engine multipliers from realized outcomes; adopt only if they win out-of-sample."""
    rows = _load_labeled_rows(final_only=True)
    n = len(rows)
    dates = sorted({r["snap_date"] for r in rows})
    prev = get_portfolio_state(WEIGHTS_KEY) or {}
    history = list(prev.get("history") or [])
    now_iso = datetime.now(timezone.utc).isoformat()

    base_state = {
        "fitted_at": now_iso,
        "n_final_labels": n,
        "n_distinct_dates": len(dates),
        "min_labels_required": MIN_FINAL_LABELS,
        "min_dates_required": MIN_DISTINCT_DATES,
        "multipliers": prev.get("multipliers") or {k: 1.0 for k in ENGINE_KEYS},
        "adopted": bool(prev.get("adopted", False)),
        "version": int(prev.get("version", 0)),
        "history": history,
    }

    if n < MIN_FINAL_LABELS or len(dates) < MIN_DISTINCT_DATES:
        base_state["status"] = "collecting"
        base_state["reason"] = (
            f"Collecting outcomes: {n}/{MIN_FINAL_LABELS} final labels across "
            f"{len(dates)}/{MIN_DISTINCT_DATES} snapshot days. Omni-ML keeps hand-calibrated weights until then."
        )
        save_portfolio_state(WEIGHTS_KEY, base_state)
        _mult_cache["mult"] = None
        return base_state

    from sklearn.linear_model import LogisticRegression

    cut_date = dates[int(len(dates) * 0.70)]
    train = [r for r in rows if r["snap_date"] < cut_date]
    test = [r for r in rows if r["snap_date"] >= cut_date]
    Xtr, bltr, ytr = _design_matrix(train)
    Xte, blte, yte = _design_matrix(test)

    if len(set(ytr.tolist())) < 2 or len(test) < 40:
        base_state["status"] = "insufficient_variation"
        base_state["reason"] = "Not enough outcome variation in the training window yet."
        save_portfolio_state(WEIGHTS_KEY, base_state)
        return base_state

    model = LogisticRegression(C=1.0, max_iter=500)
    # Offset-free fit; intercept absorbs drift between base rate & realized hit rate
    model.fit(Xtr, ytr)
    coefs = model.coef_[0]

    w_shrink = len(train) / (len(train) + SHRINK_N0)
    mults = {}
    for j, k in enumerate(ENGINE_KEYS):
        m = 1.0 + w_shrink * (float(coefs[j]) - 1.0)
        mults[k] = round(float(np.clip(m, 0.4, 1.6)), 3)

    m_vec = np.array([mults[k] for k in ENGINE_KEYS])
    p_fixed = _sigmoid(blte + Xte.sum(axis=1))
    p_new = _sigmoid(blte + Xte @ m_vec)
    ll_fixed = _log_loss(yte, p_fixed)
    ll_new = _log_loss(yte, p_new)
    adopt = ll_new < (ll_fixed - ADOPT_MIN_IMPROVEMENT)

    version = int(prev.get("version", 0)) + (1 if adopt else 0)
    entry = {
        "fitted_at": now_iso,
        "n_train": len(train),
        "n_test": len(test),
        "cut_date": cut_date,
        "raw_coefs": {k: round(float(coefs[j]), 3) for j, k in enumerate(ENGINE_KEYS)},
        "candidate_multipliers": mults,
        "oos_logloss_fixed": round(ll_fixed, 4),
        "oos_logloss_learned": round(ll_new, 4),
        "adopted": adopt,
    }
    history = ([entry] + history)[:30]

    state = {
        **base_state,
        "status": "adopted" if adopt else "rejected_oos",
        "reason": (
            f"Learned weights beat fixed weights out-of-sample (log-loss {ll_new:.4f} vs {ll_fixed:.4f}) — adopted v{version}."
            if adopt
            else f"Learned weights did NOT beat fixed weights out-of-sample (log-loss {ll_new:.4f} vs {ll_fixed:.4f}) — kept previous weights."
        ),
        "multipliers": mults if adopt else (prev.get("multipliers") or {k: 1.0 for k in ENGINE_KEYS}),
        "adopted": True if adopt else bool(prev.get("adopted", False)),
        "version": version,
        "last_candidate": entry,
        "history": history,
    }
    save_portfolio_state(WEIGHTS_KEY, state)
    _mult_cache["mult"] = None
    return state


def get_model_feedback_report() -> dict[str, Any]:
    """Calibration, per-engine realized lift and learning status for the UI."""
    _ensure_labels_table()
    all_rows = _load_labeled_rows(final_only=False)
    final_rows = [r for r in all_rows if r["hit"] is not None]

    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            snap_days = conn.execute("SELECT COUNT(DISTINCT snap_date), COUNT(*) FROM omni_daily_feature_store").fetchone()
        finally:
            conn.close()

    # Calibration buckets
    buckets = [(0.0, 0.40, "< 40%"), (0.40, 0.50, "40–50%"), (0.50, 0.58, "50–58%"), (0.58, 1.01, "≥ 58%")]
    calibration = []
    for lo, hi, label in buckets:
        sel = [r for r in final_rows if lo <= r["omni_prob"] < hi]
        if sel:
            calibration.append({
                "bucket": label,
                "count": len(sel),
                "avg_predicted_pct": round(float(np.mean([r["omni_prob"] for r in sel])) * 100.0, 1),
                "realized_hit_pct": round(float(np.mean([r["hit"] for r in sel])) * 100.0, 1),
            })
        else:
            calibration.append({"bucket": label, "count": 0, "avg_predicted_pct": None, "realized_hit_pct": None})

    brier = None
    if final_rows:
        brier = round(float(np.mean([(r["omni_prob"] - r["hit"]) ** 2 for r in final_rows])), 4)

    # Forward-return quality using partially matured rows too (5D/10D)
    def _fwd_stats(key: str) -> dict[str, Any]:
        vals = [r[key] for r in all_rows if r[key] is not None]
        top = [r[key] for r in all_rows if r[key] is not None and r["omni_prob"] >= 0.55]
        return {
            "n": len(vals),
            "avg_all_pct": round(float(np.mean(vals)), 2) if vals else None,
            "n_top": len(top),
            "avg_top_pct": round(float(np.mean(top)), 2) if top else None,
            "hit_top_pct": round(float(np.mean([v > 0 for v in top])) * 100.0, 1) if top else None,
        }

    # Per-engine realized lift (hit rate when engine bullish vs not)
    engine_lift = []
    for k in ENGINE_KEYS:
        if k == "l1":
            bull = [r for r in final_rows if float(r["fv"].get("l1_prob", 0.4)) >= float(r["fv"].get("base_rate", 0.40)) + 0.02]
            rest = [r for r in final_rows if r not in bull]
        else:
            fld = FEATURE_FIELD[k]
            bull = [r for r in final_rows if float(r["fv"].get(fld, 0.0)) >= 0.10]
            rest = [r for r in final_rows if float(r["fv"].get(fld, 0.0)) < 0.10]
        hb = round(float(np.mean([r["hit"] for r in bull])) * 100.0, 1) if bull else None
        hr = round(float(np.mean([r["hit"] for r in rest])) * 100.0, 1) if rest else None
        engine_lift.append({
            "engine": k,
            "label": ENGINE_LABELS[k],
            "n_bullish": len(bull),
            "hit_when_bullish_pct": hb,
            "hit_otherwise_pct": hr,
            "lift_pts": round(hb - hr, 1) if (hb is not None and hr is not None) else None,
        })

    weights = get_portfolio_state(WEIGHTS_KEY) or {}
    active = get_active_multipliers()

    return {
        "snapshot_days": int(snap_days[0] or 0),
        "snapshot_rows": int(snap_days[1] or 0),
        "labeled_rows": len(all_rows),
        "final_labels": len(final_rows),
        "min_labels_required": MIN_FINAL_LABELS,
        "min_dates_required": MIN_DISTINCT_DATES,
        "label_definition": f"+{int(TARGET_PCT*100)}% target before -{int(STOP_PCT*100)}% stop within {HORIZON_BARS} sessions, entry at next open",
        "brier_score": brier,
        "calibration": calibration,
        "fwd_5d": _fwd_stats("fwd_5d"),
        "fwd_10d": _fwd_stats("fwd_10d"),
        "engine_lift": engine_lift,
        "active_multipliers": [{"engine": k, "label": ENGINE_LABELS[k], "multiplier": active[k]} for k in ENGINE_KEYS],
        "learning_status": weights.get("status", "collecting"),
        "learning_reason": weights.get(
            "reason",
            f"Collecting outcomes: need {MIN_FINAL_LABELS} final labels across {MIN_DISTINCT_DATES} snapshot days.",
        ),
        "weights_version": int(weights.get("version", 0)),
        "weights_adopted": bool(weights.get("adopted", False)),
        "last_candidate": weights.get("last_candidate"),
        "history": (weights.get("history") or [])[:10],
    }
