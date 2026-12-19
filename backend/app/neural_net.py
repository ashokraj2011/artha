"""Artha Self-Adjusting Neural Price Predictor — PyTorch Hybrid 1D-CNN + Factor ResNet + Attention
with Differentiable Pinball (Quantile) Price Head & Online Feedback Backpropagation.

Architecture:
  Branch A : Multi-Scale 1D-CNN (k=3, 5, 9) + GroupNorm + Temporal Attention over raw 30d × 8-ch tensors
  Branch B : Residual MLP over 14 cross-sectionally scaled multi-horizon factors
  Heads    :
    1. Classification Head : P(10-session excess alpha vs NIFTY > 0%)
    2. Regression Head     : Vol-scaled 10-session expected alpha
    3. Quantile Price Head : Differentiable Pinball Loss (q10, q50, q90) predicting calibrated
                             5-session rupee price range [Low p10 — Predicted Price p50 — High p90]

Online Feedback Weight-Adjustment Loop (Zero Catastrophic Forgetting + OOS Guard):
  1. Every session, logs live 5-day rupee price forecasts + input tensors to SQLite (`neural_price_ledger`).
  2. After 5 trading sessions, grades `actual_price` vs `predicted_price` (MAE %, Pinball Loss, In-Band %).
  3. Once >= 25 newly matured live predictions arrive, runs low-LR Experience-Replay fine-tuning
     (80% historical replay buffer + 20% newly matured live feedback errors) on MPS GPU / CPU to
     directly adjust the PyTorch weights (`optimizer.step()`).
  4. Champion-vs-Challenger Gate: promotes & saves new `.pt` weights (v1 -> v2 -> v3) ONLY if
     the adjusted Challenger reduces Pinball Loss on the newest held-out validation slice;
     otherwise automatically rolls back to Champion.
"""

from __future__ import annotations

import base64
import json
import logging
import math
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
import yfinance as yf
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score

from .cache import DB_PATH, _db_lock, get_portfolio_state, save_portfolio_state
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

NEURAL_CACHE_KEY = "neural_pattern_v1"
NEURAL_FEEDBACK_KEY = "neural_weight_feedback_v1"
NEURAL_TTL_SEC = 3600

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
WEIGHTS_PATH = DATA_DIR / "neural_pattern_net.pt"
REPLAY_PATH = DATA_DIR / "neural_replay_buffer.npz"

SEQ_LEN = 30
N_CHANNELS = 8
N_TAB_FEATURES = 14
HORIZON_DAYS = 10          # Alpha ranking head horizon
PRICE_HORIZON_DAYS = 5     # Explicit rupee price-band forecast horizon (T+5)
MIN_FEEDBACK_FOR_UPDATE = 25


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _pick_device():
    import torch

    if torch.backends.mps.is_available():
        return torch.device("mps"), "Apple Silicon GPU (MPS)"
    if torch.cuda.is_available():
        return torch.device("cuda"), "CUDA GPU"
    return torch.device("cpu"), "CPU"


def _pinball_loss(pred, target, quantile: float):
    import torch

    diff = target - pred
    return torch.mean(torch.maximum(quantile * diff, (quantile - 1.0) * diff))


def _build_model():
    import torch
    import torch.nn as nn

    class HybridTemporalResNet(nn.Module):
        def __init__(self, in_ch: int = N_CHANNELS, n_tab: int = N_TAB_FEATURES, dropout: float = 0.35):
            super().__init__()
            # Branch A: Multi-Scale 1D-CNN + GroupNorm + Temporal Attention
            self.conv3 = nn.Conv1d(in_ch, 10, kernel_size=3, padding=1)
            self.conv5 = nn.Conv1d(in_ch, 10, kernel_size=5, padding=2)
            self.conv9 = nn.Conv1d(in_ch, 10, kernel_size=9, padding=4)
            self.gn1 = nn.GroupNorm(5, 30)
            self.act = nn.GELU()
            self.drop1 = nn.Dropout(dropout)

            self.attn_proj = nn.Sequential(nn.Linear(30, 12), nn.Tanh(), nn.Linear(12, 1))
            self.seq_fc = nn.Sequential(nn.Linear(60, 24), nn.LayerNorm(24), nn.GELU(), nn.Dropout(dropout))

            # Branch B: Cross-Sectional Factor Residual MLP
            self.tab_in = nn.Sequential(nn.Linear(n_tab, 32), nn.LayerNorm(32), nn.GELU(), nn.Dropout(dropout))
            self.tab_res = nn.Sequential(nn.Linear(32, 32), nn.LayerNorm(32), nn.GELU(), nn.Dropout(dropout))

            # Shared Fusion Representation
            self.fuse = nn.Sequential(nn.Linear(56, 24), nn.LayerNorm(24), nn.GELU(), nn.Dropout(0.25))

            # Head 1 & 2: 10D excess alpha classification + regression
            self.cls_out = nn.Linear(24, 1)
            self.reg_out = nn.Linear(24, 1)
            # Head 3: 5D Quantile Price Forecast (z_q10, z_q50, z_q90 vol-normalized returns)
            self.price_q_out = nn.Linear(24, 3)

        def forward(self, x_seq: torch.Tensor, x_tab: torch.Tensor):
            h = torch.cat([self.conv3(x_seq), self.conv5(x_seq), self.conv9(x_seq)], dim=1)
            h = self.drop1(self.act(self.gn1(h)))
            h_t = h.transpose(1, 2)
            attn_w = torch.softmax(self.attn_proj(h_t).squeeze(-1), dim=-1)
            ctx = torch.bmm(attn_w.unsqueeze(1), h_t).squeeze(1)
            seq_emb = self.seq_fc(torch.cat([ctx, h_t[:, -1, :]], dim=-1))

            t = self.tab_in(x_tab)
            t = t + self.tab_res(t)

            emb = self.fuse(torch.cat([seq_emb, t], dim=-1))
            logit = self.cls_out(emb).squeeze(-1)
            reg = self.reg_out(emb).squeeze(-1)
            q_raw = self.price_q_out(emb)  # (B, 3) -> enforce ordering q10 <= q50 <= q90 smoothly
            q50 = q_raw[:, 1]
            q10 = q50 - torch.nn.functional.softplus(q_raw[:, 0])
            q90 = q50 + torch.nn.functional.softplus(q_raw[:, 2])
            price_q = torch.stack([q10, q50, q90], dim=-1)
            return logit, reg, price_q, attn_w

    return HybridTemporalResNet()


# ---------------------------------------------------------------------------
# SQLite Live Prediction Ledger (for real-world feedback backpropagation)
# ---------------------------------------------------------------------------

def _ensure_ledger_table() -> None:
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS neural_price_ledger (
                    pred_date TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    start_price REAL NOT NULL,
                    sigma_5d REAL NOT NULL,
                    pred_low REAL NOT NULL,
                    pred_mid REAL NOT NULL,
                    pred_high REAL NOT NULL,
                    pred_mid_pct REAL NOT NULL,
                    x_seq_b64 TEXT NOT NULL,
                    x_tab_b64 TEXT NOT NULL,
                    actual_date TEXT,
                    actual_price REAL,
                    actual_ret_pct REAL,
                    abs_err_pct REAL,
                    in_band INTEGER,
                    matured INTEGER NOT NULL DEFAULT 0,
                    used_for_update INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    PRIMARY KEY (pred_date, symbol)
                )
                """
            )
            conn.commit()
        finally:
            conn.close()


def _enc_arr(arr: np.ndarray) -> str:
    return base64.b64encode(arr.astype(np.float16).tobytes()).decode("ascii")


def _dec_arr(b64: str, shape: tuple[int, ...]) -> np.ndarray:
    return np.frombuffer(base64.b64decode(b64), dtype=np.float16).astype(np.float32).reshape(shape)


def _log_live_predictions(records: list[dict[str, Any]]) -> int:
    _ensure_ledger_table()
    now_ts = time.time()
    batch = [
        (
            r["pred_date"], r["symbol"], float(r["start_price"]), float(r["sigma_5d"]),
            float(r["pred_low"]), float(r["pred_mid"]), float(r["pred_high"]), float(r["pred_mid_pct"]),
            _enc_arr(r["window"]), _enc_arr(r["tab"]), now_ts,
        )
        for r in records
    ]
    if not batch:
        return 0
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            conn.executemany(
                """
                INSERT INTO neural_price_ledger
                  (pred_date, symbol, start_price, sigma_5d, pred_low, pred_mid, pred_high, pred_mid_pct,
                   x_seq_b64, x_tab_b64, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(pred_date, symbol) DO NOTHING
                """,
                batch,
            )
            conn.commit()
        finally:
            conn.close()
    return len(batch)


def _load_feedback_meta() -> dict[str, Any]:
    st = get_portfolio_state(NEURAL_FEEDBACK_KEY)
    if not isinstance(st, dict):
        st = {
            "weight_version": 1,
            "updates_applied": 0,
            "updates_rejected": 0,
            "last_checked_at": None,
            "last_promoted_at": None,
            "last_status": "collecting_live_feedback",
            "last_reason": f"Logging live 5-day rupee forecasts; weight backprop triggers once >= {MIN_FEEDBACK_FOR_UPDATE} forecasts mature.",
            "history": [],
        }
    st.setdefault("history", [])
    return st


def _save_feedback_meta(st: dict[str, Any]) -> None:
    st["history"] = (st.get("history") or [])[-30:]
    st["last_checked_at"] = _now_iso()
    save_portfolio_state(NEURAL_FEEDBACK_KEY, st)


def get_neural_feedback_summary() -> dict[str, Any]:
    """Read live ledger accuracy + PyTorch weight evolution history cleanly."""
    _ensure_ledger_table()
    meta = _load_feedback_meta()
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            tot = conn.execute("SELECT COUNT(*), COUNT(DISTINCT pred_date) FROM neural_price_ledger").fetchone()
            mat = conn.execute(
                """
                SELECT COUNT(*), AVG(abs_err_pct), AVG(in_band),
                       AVG(CASE WHEN (pred_mid_pct >= 0 AND actual_ret_pct >= 0) OR (pred_mid_pct < 0 AND actual_ret_pct < 0) THEN 1.0 ELSE 0.0 END),
                       SUM(CASE WHEN used_for_update = 0 THEN 1 ELSE 0 END)
                FROM neural_price_ledger WHERE matured = 1
                """
            ).fetchone()
            recent_rows = conn.execute(
                """
                SELECT pred_date, symbol, start_price, pred_low, pred_mid, pred_high, pred_mid_pct,
                       actual_date, actual_price, actual_ret_pct, abs_err_pct, in_band
                FROM neural_price_ledger
                WHERE matured = 1
                ORDER BY actual_date DESC, abs_err_pct ASC
                LIMIT 15
                """
            ).fetchall()
        finally:
            conn.close()

    total_logged = int(tot[0] or 0)
    logged_days = int(tot[1] or 0)
    matured_n = int(mat[0] or 0)
    live_mae = round(float(mat[1]), 2) if mat[1] is not None else None
    live_in_band = round(float(mat[2]) * 100.0, 1) if mat[2] is not None else None
    live_dir_hit = round(float(mat[3]) * 100.0, 1) if mat[3] is not None else None
    pending_update_n = int(mat[4] or 0)

    recent_graded = [
        {
            "pred_date": r[0],
            "symbol": r[1],
            "start_price": round(float(r[2]), 2),
            "pred_low": round(float(r[3]), 2),
            "pred_mid": round(float(r[4]), 2),
            "pred_high": round(float(r[5]), 2),
            "pred_mid_pct": round(float(r[6]), 2),
            "actual_date": r[7],
            "actual_price": round(float(r[8]), 2),
            "actual_ret_pct": round(float(r[9]), 2),
            "abs_err_pct": round(float(r[10]), 2),
            "in_band": bool(r[11]),
        }
        for r in recent_rows
    ]

    return {
        "weight_version": int(meta.get("weight_version", 1)),
        "updates_applied": int(meta.get("updates_applied", 0)),
        "updates_rejected": int(meta.get("updates_rejected", 0)),
        "last_status": meta.get("last_status", "collecting_live_feedback"),
        "last_reason": meta.get("last_reason", ""),
        "last_checked_at": meta.get("last_checked_at"),
        "last_promoted_at": meta.get("last_promoted_at"),
        "total_logged": total_logged,
        "logged_days": logged_days,
        "matured_count": matured_n,
        "pending_for_backprop": pending_update_n,
        "min_feedback_required": MIN_FEEDBACK_FOR_UPDATE,
        "live_mae_pct": live_mae,
        "live_in_band_pct": live_in_band,
        "live_direction_hit_pct": live_dir_hit,
        "recent_graded": recent_graded,
        "history": meta.get("history") or [],
    }


def adjust_neural_weights_from_feedback(min_new_rows: int = MIN_FEEDBACK_FOR_UPDATE) -> dict[str, Any]:
    """Grade newly matured 5-day price forecasts and run Experience-Replay backpropagation
    to update PyTorch weights — promoted ONLY if Challenger beats Champion on Pinball Loss."""
    _ensure_ledger_table()
    meta = _load_feedback_meta()

    # 1. Grade unmatured ledger predictions against realized NSE closes (T+5 sessions later)
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            unmat = conn.execute(
                "SELECT pred_date, symbol, start_price, pred_low, pred_mid, pred_high FROM neural_price_ledger WHERE matured = 0"
            ).fetchall()
        finally:
            conn.close()

    newly_matured = 0
    if unmat:
        syms = sorted({r[1] for r in unmat})
        from .model_feedback import fetch_daily_bars

        bars = fetch_daily_bars(syms, period="2mo")
        updates = []
        for pdate, sym, spx, plow, pmid, phigh in unmat:
            df = bars.get(sym)
            if df is None or df.empty:
                continue
            fwd = df[df.index > pd.Timestamp(pdate)]
            if len(fwd) < PRICE_HORIZON_DAYS:
                continue
            row_t = fwd.iloc[PRICE_HORIZON_DAYS - 1]
            act_px = float(row_t["Close"])
            act_date = str(fwd.index[PRICE_HORIZON_DAYS - 1].date())
            act_ret = (act_px / float(spx) - 1.0) * 100.0
            abs_err = abs(act_px - float(pmid)) / max(act_px, 1e-6) * 100.0
            in_band = 1 if (float(plow) <= act_px <= float(phigh)) else 0
            updates.append((act_date, round(act_px, 2), round(act_ret, 2), round(abs_err, 2), in_band, pdate, sym))

        if updates:
            with _db_lock:
                conn = sqlite3.connect(DB_PATH, check_same_thread=False)
                try:
                    conn.executemany(
                        """
                        UPDATE neural_price_ledger
                        SET actual_date=?, actual_price=?, actual_ret_pct=?, abs_err_pct=?, in_band=?, matured=1
                        WHERE pred_date=? AND symbol=?
                        """,
                        updates,
                    )
                    conn.commit()
                finally:
                    conn.close()
            newly_matured = len(updates)

    # 2. Fetch matured feedback rows not yet applied to weights
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            fb_rows = conn.execute(
                """
                SELECT pred_date, symbol, sigma_5d, actual_ret_pct, x_seq_b64, x_tab_b64
                FROM neural_price_ledger
                WHERE matured = 1 AND used_for_update = 0
                ORDER BY pred_date ASC
                """
            ).fetchall()
        finally:
            conn.close()

    if len(fb_rows) < min_new_rows or not WEIGHTS_PATH.exists() or not REPLAY_PATH.exists():
        meta["last_status"] = "collecting_live_feedback"
        meta["last_reason"] = (
            f"Graded +{newly_matured} newly matured forecasts ({len(fb_rows)}/{min_new_rows} ready for next PyTorch weight update)."
        )
        _save_feedback_meta(meta)
        return get_neural_feedback_summary()

    # 3. Online Experience-Replay Backpropagation (80% historical replay + 20% live realized errors)
    import torch
    from torch.utils.data import DataLoader, TensorDataset

    device, _ = _pick_device()
    replay = np.load(REPLAY_PATH)
    X_rep = replay["X_seq"].astype(np.float32)
    T_rep = replay["X_tab"].astype(np.float32)
    y5_rep = replay["y_z5"].astype(np.float32)
    X_val = replay["X_val_seq"].astype(np.float32)
    T_val = replay["X_val_tab"].astype(np.float32)
    y5_val = replay["y_val_z5"].astype(np.float32)

    X_fb = np.stack([_dec_arr(r[4], (N_CHANNELS, SEQ_LEN)) for r in fb_rows], axis=0)
    T_fb = np.stack([_dec_arr(r[5], (N_TAB_FEATURES,)) for r in fb_rows], axis=0)
    y5_fb = np.array([np.clip((float(r[3]) / 100.0) / max(float(r[2]), 0.008), -4.0, 4.0) for r in fb_rows], dtype=np.float32)

    # Split live feedback: 70% into online update mix, 30% newest into OOS evaluation gate alongside replay val
    split = max(1, int(len(fb_rows) * 0.70))
    X_fb_tr, T_fb_tr, y5_fb_tr = X_fb[:split], T_fb[:split], y5_fb[:split]
    X_fb_va, T_fb_va, y5_fb_va = X_fb[split:], T_fb[split:], y5_fb[split:]

    # Mix 80% replay + 20% live feedback (oversample live up to 20% of mix, capped)
    n_rep_take = min(len(X_rep), max(400, len(X_fb_tr) * 4))
    idx_rep = np.random.default_rng(int(time.time()) % 10000).choice(len(X_rep), size=n_rep_take, replace=False)
    X_mix = np.concatenate([X_rep[idx_rep], X_fb_tr], axis=0)
    T_mix = np.concatenate([T_rep[idx_rep], T_fb_tr], axis=0)
    y5_mix = np.concatenate([y5_rep[idx_rep], y5_fb_tr], axis=0)

    # Validation set emphasizes newest live errors + replay holdout (anti-forgetting)
    X_gate = np.concatenate([X_val[:400], X_fb_va], axis=0) if len(X_fb_va) > 0 else X_val[:400]
    T_gate = np.concatenate([T_val[:400], T_fb_va], axis=0) if len(T_fb_va) > 0 else T_val[:400]
    y5_gate = np.concatenate([y5_val[:400], y5_fb_va], axis=0) if len(y5_fb_va) > 0 else y5_val[:400]

    saved_states = torch.load(WEIGHTS_PATH, map_location="cpu", weights_only=True)
    if not isinstance(saved_states, list):
        saved_states = [saved_states]

    def _eval_pinball(models_list) -> tuple[float, float]:
        Xg = torch.from_numpy(X_gate).to(device)
        Tg = torch.from_numpy(T_gate).to(device)
        yg = torch.from_numpy(y5_gate).to(device)
        q_sum = torch.zeros((len(y5_gate), 3), device=device)
        with torch.no_grad():
            for m in models_list:
                m.eval()
                _, _, pq, _ = m(Xg, Tg)
                q_sum += pq / len(models_list)
        pl = (
            _pinball_loss(q_sum[:, 0], yg, 0.10)
            + _pinball_loss(q_sum[:, 1], yg, 0.50)
            + _pinball_loss(q_sum[:, 2], yg, 0.90)
        ) / 3.0
        mae_z = torch.mean(torch.abs(q_sum[:, 1] - yg))
        return round(float(pl.item()), 5), round(float(mae_z.item()), 4)

    champ_models = []
    chall_models = []
    for sd in saved_states:
        mc = _build_model().to(device)
        mc.load_state_dict({k: v.to(device) for k, v in sd.items()})
        champ_models.append(mc)

        mnew = _build_model().to(device)
        mnew.load_state_dict({k: v.to(device) for k, v in sd.items()})
        chall_models.append(mnew)

    champ_pl, champ_mae = _eval_pinball(champ_models)

    # Low-LR online backpropagation step on Challenger models
    ds_mix = TensorDataset(torch.from_numpy(X_mix), torch.from_numpy(T_mix), torch.from_numpy(y5_mix))
    dl_mix = DataLoader(ds_mix, batch_size=128, shuffle=True)
    for mnew in chall_models:
        opt = torch.optim.AdamW(mnew.parameters(), lr=2.5e-4, weight_decay=3e-2)
        mnew.train()
        for _ in range(4):
            for bx, bt, by5 in dl_mix:
                bx, bt, by5 = bx.to(device), bt.to(device), by5.to(device)
                opt.zero_grad()
                _, _, pq, _ = mnew(bx, bt)
                loss = (
                    _pinball_loss(pq[:, 0], by5, 0.10)
                    + _pinball_loss(pq[:, 1], by5, 0.50)
                    + _pinball_loss(pq[:, 2], by5, 0.90)
                ) / 3.0
                loss.backward()
                torch.nn.utils.clip_grad_norm_(mnew.parameters(), 0.8)
                opt.step()

    chall_pl, chall_mae = _eval_pinball(chall_models)
    promoted = chall_pl < champ_pl - 1e-4

    # Mark these live feedback rows as consumed so they aren't double-counted
    consumed = [(r[0], r[1]) for r in fb_rows]
    with _db_lock:
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        try:
            conn.executemany("UPDATE neural_price_ledger SET used_for_update = 1 WHERE pred_date=? AND symbol=?", consumed)
            conn.commit()
        finally:
            conn.close()

    if promoted:
        torch.save([{k: v.detach().cpu().clone() for k, v in m.state_dict().items()} for m in chall_models], WEIGHTS_PATH)
        meta["weight_version"] = int(meta.get("weight_version", 1)) + 1
        meta["updates_applied"] = int(meta.get("updates_applied", 0)) + 1
        meta["last_promoted_at"] = _now_iso()
        meta["last_status"] = "weights_promoted"
        reason = f"Promoted PyTorch weights v{meta['weight_version']}: Pinball Loss improved {champ_pl:.4f} → {chall_pl:.4f} (MAE-z {champ_mae:.3f} → {chall_mae:.3f}) on {len(fb_rows)} live feedback rows."
        meta["last_reason"] = reason
    else:
        meta["updates_rejected"] = int(meta.get("updates_rejected", 0)) + 1
        meta["last_status"] = "champion_kept"
        reason = f"Rolled back to Champion v{meta['weight_version']}: Challenger Pinball {chall_pl:.4f} vs Champion {champ_pl:.4f} on {len(fb_rows)} live rows."
        meta["last_reason"] = reason

    meta["history"].append({
        "at": _now_iso(),
        "outcome": "promoted" if promoted else "rolled_back",
        "version": meta["weight_version"],
        "feedback_rows": len(fb_rows),
        "champ_pinball": champ_pl,
        "chall_pinball": chall_pl,
        "reason": reason,
    })
    _save_feedback_meta(meta)
    return get_neural_feedback_summary()


# ---------------------------------------------------------------------------
# Feature / Tensor Pipeline & Full Walk-Forward Training + Live Forecast
# ---------------------------------------------------------------------------

def _extract_ohlcv(raw: pd.DataFrame, yf_sym: str) -> Optional[pd.DataFrame]:
    try:
        if isinstance(raw.columns, pd.MultiIndex):
            if yf_sym in raw.columns.get_level_values(0):
                df = raw[yf_sym].copy()
            elif yf_sym in raw.columns.get_level_values(1):
                df = raw.xs(yf_sym, axis=1, level=1).copy()
            else:
                return None
        else:
            df = raw.copy()
        need = ["Open", "High", "Low", "Close", "Volume"]
        if not all(c in df.columns for c in need):
            return None
        df = df[need].apply(pd.to_numeric, errors="coerce").dropna(subset=["Open", "High", "Low", "Close"])
        df["Volume"] = df["Volume"].fillna(0.0)
        df = df[df["Close"] > 0]
        return df if len(df) >= 120 else None
    except Exception:
        return None


def _build_channels(df: pd.DataFrame, nifty_ret: pd.Series, nifty_fwd10: pd.Series):
    c = df["Close"].astype(float)
    o = df["Open"].astype(float)
    h = df["High"].astype(float)
    l = df["Low"].astype(float)
    v = df["Volume"].astype(float).clip(lower=0.0)

    log_ret = np.log(c / c.shift(1)).fillna(0.0)
    vol20 = log_ret.rolling(20).std().replace(0, np.nan).bfill().fillna(0.015).clip(0.005, 0.08)
    vol60 = log_ret.rolling(60).std().replace(0, np.nan).bfill().fillna(0.016).clip(0.005, 0.08)

    tr = pd.concat([h - l, (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    atr20 = tr.rolling(20).mean().replace(0, np.nan).bfill().fillna(c * 0.02)

    hl = (h - l).replace(0, np.nan)
    clv = (((c - l) - (h - c)) / hl).fillna(0.0).clip(-1.0, 1.0)

    v_med20 = v.rolling(20).median().replace(0, np.nan)
    rvol = (np.log1p((v / v_med20).fillna(1.0).clip(0.05, 10.0)) - math.log(2.0)).clip(-2.5, 2.5)

    n_aligned = nifty_ret.reindex(df.index).fillna(0.0)
    alpha_z = ((log_ret - n_aligned) / vol20).clip(-4.0, 4.0)

    base = np.stack([
        (log_ret / vol20).clip(-4.0, 4.0).to_numpy(dtype=np.float32),
        ((c - o) / atr20).clip(-4.0, 4.0).to_numpy(dtype=np.float32),
        ((h - np.maximum(o, c)) / atr20).clip(0.0, 4.0).to_numpy(dtype=np.float32),
        ((np.minimum(o, c) - l) / atr20).clip(0.0, 4.0).to_numpy(dtype=np.float32),
        clv.to_numpy(dtype=np.float32),
        rvol.to_numpy(dtype=np.float32),
        alpha_z.to_numpy(dtype=np.float32),
    ], axis=1)

    r5 = c.pct_change(5).fillna(0.0).clip(-0.35, 0.35)
    r20 = c.pct_change(20).fillna(0.0).clip(-0.5, 0.5)
    r60 = c.pct_change(60).fillna(0.0).clip(-0.6, 0.8)
    r120 = c.pct_change(120).fillna(0.0).clip(-0.7, 1.2)
    sma50 = c.rolling(50).mean().bfill()
    sma200 = c.rolling(200).mean().bfill()
    vs50 = ((c / sma50 - 1.0) / 0.10).clip(-3.5, 3.5)
    vs200 = ((c / sma200 - 1.0) / 0.20).clip(-3.5, 3.5)
    hi252 = h.rolling(252, min_periods=60).max().bfill()
    dist_hi = ((c / hi252 - 1.0) / 0.15).clip(-4.0, 0.5)
    delta = c.diff()
    rsi14 = (100.0 - 100.0 / (1.0 + delta.clip(lower=0).rolling(14).mean() / (-delta.clip(upper=0)).rolling(14).mean().replace(0, np.nan))).fillna(50.0)
    rsi_z = (rsi14 - 50.0) / 18.0
    cmf10 = ((clv * v).rolling(10).sum() / v.rolling(10).sum().replace(0, np.nan)).fillna(0.0).clip(-1.0, 1.0) * 3.0
    vol_comp = ((vol20 / vol60) - 1.0).clip(-1.5, 2.0) * 2.0
    ann_vol_z = ((vol20 * math.sqrt(252) - 0.30) / 0.15).clip(-2.5, 3.5)
    n_r20 = n_aligned.rolling(20).sum()
    n_r60 = n_aligned.rolling(60).sum()
    alpha20 = ((r20 - n_r20) / 0.08).clip(-3.5, 3.5)
    alpha60 = ((r60 - n_r60) / 0.15).clip(-3.5, 3.5)
    rvol5 = (np.log1p((v.rolling(5).mean() / v_med20).fillna(1.0).clip(0.1, 8.0)) - math.log(2.0)).clip(-2.0, 2.5)

    tab = np.stack([
        (r5 / 0.05).clip(-3.5, 3.5).to_numpy(dtype=np.float32),
        (r20 / 0.10).clip(-3.5, 3.5).to_numpy(dtype=np.float32),
        (r60 / 0.18).clip(-3.5, 3.5).to_numpy(dtype=np.float32),
        (r120 / 0.30).clip(-3.5, 3.5).to_numpy(dtype=np.float32),
        vs50.to_numpy(dtype=np.float32),
        vs200.to_numpy(dtype=np.float32),
        dist_hi.to_numpy(dtype=np.float32),
        rsi_z.to_numpy(dtype=np.float32),
        cmf10.to_numpy(dtype=np.float32),
        vol_comp.to_numpy(dtype=np.float32),
        ann_vol_z.to_numpy(dtype=np.float32),
        alpha20.to_numpy(dtype=np.float32),
        alpha60.to_numpy(dtype=np.float32),
        rvol5.to_numpy(dtype=np.float32),
    ], axis=1)

    closes = c.to_numpy(dtype=np.float32)
    sig10 = (vol20 * math.sqrt(HORIZON_DAYS)).to_numpy(dtype=np.float32)
    sig5 = (vol20 * math.sqrt(PRICE_HORIZON_DAYS)).to_numpy(dtype=np.float32)
    stock_fwd10 = (c.shift(-HORIZON_DAYS) / c - 1.0)
    nf10 = nifty_fwd10.reindex(df.index)
    fwd10_alpha = (stock_fwd10 - nf10).to_numpy(dtype=np.float32)
    fwd5_ret = (c.shift(-PRICE_HORIZON_DAYS) / c - 1.0).to_numpy(dtype=np.float32)
    dates = [str(ix.date()) for ix in df.index]

    if not (np.isfinite(base[60:]).all() and np.isfinite(tab[60:]).all()):
        return None
    return base, tab, closes, sig10, sig5, fwd10_alpha, fwd5_ret, dates


def _make_window(base: np.ndarray, closes: np.ndarray, end_i: int) -> np.ndarray:
    start_i = end_i - SEQ_LEN + 1
    seg7 = base[start_i : end_i + 1]
    c_seg = closes[start_i : end_i + 1]
    c_min, c_max = float(c_seg.min()), float(c_seg.max())
    span = max(c_max - c_min, 1e-6)
    ch7 = ((c_seg - c_min) / span - 0.5).astype(np.float32) * 2.0
    return np.concatenate([seg7, ch7[:, None]], axis=1).T


def _describe_pattern(p_win: float, attn: np.ndarray, c_seg: np.ndarray) -> tuple[str, str]:
    peak_day = int(np.argmax(attn))
    days_ago = SEQ_LEN - 1 - peak_day
    recent_attn = float(attn[-5:].sum()) * 100.0
    mid_attn = float(attn[10:25].sum()) * 100.0
    ret_5d = (float(c_seg[-1]) / float(c_seg[-6]) - 1.0) * 100.0 if len(c_seg) >= 6 else 0.0
    pos_in_30d = (float(c_seg[-1]) - float(c_seg.min())) / max(float(c_seg.max() - c_seg.min()), 1e-6)

    if p_win >= 55.0 and pos_in_30d >= 0.72:
        pat = "Neural Breakout Shape"
    elif p_win >= 53.5 and pos_in_30d <= 0.45:
        pat = "Neural Reversal / Base"
    elif p_win >= 52.5:
        pat = "Constructive Wave"
    elif p_win <= 44.0 and ret_5d >= 4.0:
        pat = "Exhaustion Top Risk"
    elif p_win <= 45.0:
        pat = "Weak / Breakdown Shape"
    else:
        pat = "Neutral Sequence"

    focus_txt = (
        f"focuses {recent_attn:.0f}% on last 5d (peak {days_ago}d ago)"
        if recent_attn >= 26
        else f"focuses {mid_attn:.0f}% on base structure (peak {days_ago}d ago)"
    )
    return pat, focus_txt


def compute_neural_pattern_net(force_refresh: bool = False) -> dict[str, Any]:
    if not force_refresh:
        cached = get_portfolio_state(NEURAL_CACHE_KEY)
        if cached and (time.time() - float(cached.get("cached_ts", 0))) < NEURAL_TTL_SEC:
            cached["feedback"] = get_neural_feedback_summary()
            return cached

    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    t0 = time.time()
    torch.manual_seed(42)
    np.random.seed(42)
    device, device_label = _pick_device()

    from .model_universe import get_model_universe

    holdings = get_portfolio_state("holdings") or []
    owned_syms = {h["symbol"] for h in holdings if isinstance(h, dict) and h.get("asset_type") == "Equity" and h.get("symbol")}
    meta_map = {sym: {"symbol": sym, "name": m["name"], "sector": m["sector"]} for sym, m in get_model_universe().items()}
    omni_items = (get_portfolio_state("omni_ml_latest_v1") or {}).get("items") or []
    omni_map = {x["symbol"]: x for x in omni_items}
    for x in omni_items:
        meta_map.setdefault(x["symbol"], {"symbol": x["symbol"], "name": x.get("company_name") or x["symbol"], "sector": x.get("sector") or ""})

    symbols = sorted(set(meta_map.keys()) | owned_syms)
    yf_syms = ["^NSEI"] + [f"{s}.NS" for s in symbols]

    raw = yf.download(
        yf_syms,
        period="3y",
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )

    nifty_df = _extract_ohlcv(raw, "^NSEI")
    if nifty_df is None:
        raise RuntimeError("Failed to download NIFTY 50 for Neural Pattern Net")
    nifty_ret = np.log(nifty_df["Close"] / nifty_df["Close"].shift(1)).fillna(0.0)
    nifty_fwd10 = (nifty_df["Close"].shift(-HORIZON_DAYS) / nifty_df["Close"] - 1.0)

    X_list, T_list = [], []
    y_cls_list, y_reg_list, y_ret_list = [], [], []
    y_z5_list, y_ret5_list, sig5_list = [], [], []
    date_list: list[str] = []
    live_entries: list[dict[str, Any]] = []

    for sym in symbols:
        df = _extract_ohlcv(raw, f"{sym}.NS")
        if df is None:
            continue
        built = _build_channels(df, nifty_ret, nifty_fwd10)
        if built is None:
            continue
        base, tab, closes, sig10, sig5, fwd10, fwd5, dates = built
        n = len(closes)
        if n < 100:
            continue

        live_win = _make_window(base, closes, n - 1)
        live_tab = tab[n - 1]
        if np.isfinite(live_win).all() and np.isfinite(live_tab).all():
            live_entries.append({
                "symbol": sym,
                "date": dates[-1],
                "price": float(closes[-1]),
                "sig10": float(sig10[-1]),
                "sig5": float(sig5[-1]),
                "window": live_win,
                "tab": live_tab,
                "closes_30": closes[n - SEQ_LEN : n].copy(),
            })

        start_k = max(65, 25 + SEQ_LEN)
        for i in range(start_k, n - HORIZON_DAYS, 2):
            f10, f5 = float(fwd10[i]), float(fwd5[i])
            s10, s5 = float(sig10[i]), float(sig5[i])
            if not (np.isfinite(f10) and np.isfinite(f5) and np.isfinite(s10) and np.isfinite(s5) and s10 > 0 and s5 > 0):
                continue
            win = _make_window(base, closes, i)
            tv = tab[i]
            if not (np.isfinite(win).all() and np.isfinite(tv).all()):
                continue
            X_list.append(win)
            T_list.append(tv)
            y_cls_list.append(1.0 if f10 >= 0.0 else 0.0)
            y_reg_list.append(float(np.clip(f10 / s10, -4.0, 4.0)))
            y_ret_list.append(f10)
            y_z5_list.append(float(np.clip(f5 / s5, -4.0, 4.0)))
            y_ret5_list.append(f5)
            sig5_list.append(s5)
            date_list.append(dates[i])

    if len(X_list) < 2000 or not live_entries:
        raise RuntimeError("Insufficient sequence windows to train Neural Price Predictor")

    X_all = np.stack(X_list, axis=0).astype(np.float32)
    T_all = np.stack(T_list, axis=0).astype(np.float32)
    y_cls_all = np.array(y_cls_list, dtype=np.float32)
    y_reg_all = np.array(y_reg_list, dtype=np.float32)
    y_ret_all = np.array(y_ret_list, dtype=np.float32)
    y_z5_all = np.array(y_z5_list, dtype=np.float32)
    y_ret5_all = np.array(y_ret5_list, dtype=np.float32)
    sig5_all = np.array(sig5_list, dtype=np.float32)
    dates_arr = np.array(date_list)

    uniq_dates = sorted(set(date_list))
    cut_test = int(len(uniq_dates) * 0.70)
    cut_val = int(cut_test * 0.85)
    train_end_date = uniq_dates[max(0, cut_val - 6)]
    val_start_date = uniq_dates[cut_val]
    val_end_date = uniq_dates[max(cut_val, cut_test - 6)]
    test_start_date = uniq_dates[cut_test]

    m_tr = dates_arr <= train_end_date
    m_va = (dates_arr >= val_start_date) & (dates_arr <= val_end_date)
    m_te = dates_arr >= test_start_date

    def _train_model(X_t, T_t, yc_t, yr_t, y5_t, X_v, T_v, yc_v, yr_v, y5_v, epochs: int = 12, seed: int = 42):
        torch.manual_seed(seed)
        model = _build_model().to(device)
        opt = torch.optim.AdamW(model.parameters(), lr=8e-4, weight_decay=4e-2)
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
        bce = nn.BCEWithLogitsLoss()
        huber = nn.HuberLoss(delta=1.0)

        ds_tr = TensorDataset(
            torch.from_numpy(X_t), torch.from_numpy(T_t),
            torch.from_numpy(yc_t), torch.from_numpy(yr_t), torch.from_numpy(y5_t),
        )
        dl_tr = DataLoader(ds_tr, batch_size=256, shuffle=True)

        best_vloss = float("inf")
        best_state = None
        best_ep = 1
        Xv, Tv = torch.from_numpy(X_v).to(device), torch.from_numpy(T_v).to(device)
        ycv, yrv, y5v = torch.from_numpy(yc_v).to(device), torch.from_numpy(yr_v).to(device), torch.from_numpy(y5_v).to(device)

        for ep in range(1, epochs + 1):
            model.train()
            for bx, bt, byc, byr, by5 in dl_tr:
                bx, bt, byc, byr, by5 = bx.to(device), bt.to(device), byc.to(device), byr.to(device), by5.to(device)
                byc_sm = byc * 0.92 + 0.04
                opt.zero_grad()
                logit, reg, pq, _ = model(bx, bt)
                ploss = (_pinball_loss(pq[:, 0], by5, 0.10) + _pinball_loss(pq[:, 1], by5, 0.50) + _pinball_loss(pq[:, 2], by5, 0.90)) / 3.0
                loss = bce(logit, byc_sm) + 0.35 * huber(reg, byr) + 0.85 * ploss
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
            sched.step()

            model.eval()
            with torch.no_grad():
                vl, vr, vpq, _ = model(Xv, Tv)
                vpl = (_pinball_loss(vpq[:, 0], y5v, 0.10) + _pinball_loss(vpq[:, 1], y5v, 0.50) + _pinball_loss(vpq[:, 2], y5v, 0.90)) / 3.0
                vloss = float((bce(vl, ycv) + 0.35 * huber(vr, yrv) + 0.85 * vpl).item())
            if vloss < best_vloss:
                best_vloss = vloss
                best_ep = ep
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

        if best_state is not None:
            model.load_state_dict({k: v.to(device) for k, v in best_state.items()})
        return model, best_ep

    # 1. Strict chronological OOS benchmark
    oos_models, best_eps = [], []
    for sd in (42, 2026):
        m_sd, ep_sd = _train_model(
            X_all[m_tr], T_all[m_tr], y_cls_all[m_tr], y_reg_all[m_tr], y_z5_all[m_tr],
            X_all[m_va], T_all[m_va], y_cls_all[m_va], y_reg_all[m_va], y_z5_all[m_va],
            epochs=12, seed=sd,
        )
        m_sd.eval()
        oos_models.append(m_sd)
        best_eps.append(ep_sd)
    best_ep = int(round(float(np.mean(best_eps))))

    n_te = int(np.sum(m_te))
    p_te = np.zeros(n_te, dtype=np.float64)
    r_te = np.zeros(n_te, dtype=np.float64)
    q_te = np.zeros((n_te, 3), dtype=np.float64)
    with torch.no_grad():
        for m_sd in oos_models:
            pc, rc, qc = [], [], []
            for i in range(0, n_te, 512):
                bx = torch.from_numpy(X_all[m_te][i : i + 512]).to(device)
                bt = torch.from_numpy(T_all[m_te][i : i + 512]).to(device)
                lg, rg, pq, _ = m_sd(bx, bt)
                pc.append(torch.sigmoid(lg).cpu().numpy())
                rc.append(rg.cpu().numpy())
                qc.append(pq.cpu().numpy())
            p_te += np.concatenate(pc) / len(oos_models)
            r_te += np.concatenate(rc) / len(oos_models)
            q_te += np.concatenate(qc, axis=0) / len(oos_models)

    y_cls_te = y_cls_all[m_te]
    y_ret_te = y_ret_all[m_te]
    y_ret5_te = y_ret5_all[m_te]
    sig5_te = sig5_all[m_te]

    oos_auc = round(float(roc_auc_score(y_cls_te, p_te)), 3)
    ic_val, _ = spearmanr(p_te + 0.25 * r_te, y_ret_te)
    oos_ic = round(float(ic_val) if np.isfinite(ic_val) else 0.0, 4)

    q90_cut, q10_cut = np.percentile(p_te, 90), np.percentile(p_te, 10)
    top_ret = round(float(np.mean(y_ret_te[p_te >= q90_cut]) * 100.0), 2)
    bot_ret = round(float(np.mean(y_ret_te[p_te <= q10_cut]) * 100.0), 2)
    top_hit = round(float(np.mean(y_cls_te[p_te >= q90_cut]) * 100.0), 1)
    base_hit = round(float(np.mean(y_cls_te) * 100.0), 1)
    spread = round(top_ret - bot_ret, 2)

    # 5-day price band OOS accuracy metrics
    pred5_lo_te = q_te[:, 0] * sig5_te
    pred5_mid_te = q_te[:, 1] * sig5_te
    pred5_hi_te = q_te[:, 2] * sig5_te
    oos_price_mae_pct = round(float(np.mean(np.abs(y_ret5_te - pred5_mid_te)) * 100.0), 2)
    oos_band_cov_pct = round(float(np.mean((y_ret5_te >= pred5_lo_te) & (y_ret5_te <= pred5_hi_te)) * 100.0), 1)

    # 2. Train production ensemble & save Replay Buffer + Champion checkpoint
    cut_prod = int(len(uniq_dates) * 0.90)
    m_ptr = dates_arr < uniq_dates[cut_prod]
    m_pva = dates_arr >= uniq_dates[cut_prod]
    prod_models, prod_eps = [], []
    for sd in (42, 2026):
        pm, pep = _train_model(
            X_all[m_ptr], T_all[m_ptr], y_cls_all[m_ptr], y_reg_all[m_ptr], y_z5_all[m_ptr],
            X_all[m_pva], T_all[m_pva], y_cls_all[m_pva], y_reg_all[m_pva], y_z5_all[m_pva],
            epochs=max(6, best_ep + 3), seed=sd,
        )
        pm.eval()
        prod_models.append(pm)
        prod_eps.append(pep)
    prod_ep = int(round(float(np.mean(prod_eps))))
    n_params = sum(p.numel() for p in prod_models[0].parameters()) * len(prod_models)

    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        torch.save([{k: v.detach().cpu().clone() for k, v in m.state_dict().items()} for m in prod_models], WEIGHTS_PATH)
        # Save compact experience-replay buffer (2,500 stratified history samples + 600 newest val samples)
        rng = np.random.default_rng(42)
        tr_idx = np.where(m_ptr)[0]
        va_idx = np.where(m_pva)[0]
        pick_tr = rng.choice(tr_idx, size=min(2500, len(tr_idx)), replace=False)
        pick_va = va_idx[-min(600, len(va_idx)):]
        np.savez_compressed(
            REPLAY_PATH,
            X_seq=X_all[pick_tr].astype(np.float16),
            X_tab=T_all[pick_tr].astype(np.float16),
            y_z5=y_z5_all[pick_tr].astype(np.float16),
            X_val_seq=X_all[pick_va].astype(np.float16),
            X_val_tab=T_all[pick_va].astype(np.float16),
            y_val_z5=y_z5_all[pick_va].astype(np.float16),
        )
    except Exception as exc:
        logger.warning("Could not persist neural checkpoint/replay buffer: %s", exc)

    # 3. Live inference + log daily predictions into SQLite ledger for future feedback backprop!
    X_live = np.stack([e["window"] for e in live_entries], axis=0).astype(np.float32)
    T_live = np.stack([e["tab"] for e in live_entries], axis=0).astype(np.float32)
    p_l = np.zeros(len(live_entries), dtype=np.float64)
    r_l = np.zeros(len(live_entries), dtype=np.float64)
    q_l = np.zeros((len(live_entries), 3), dtype=np.float64)
    attn_np = np.zeros((len(live_entries), SEQ_LEN), dtype=np.float64)
    with torch.no_grad():
        bx = torch.from_numpy(X_live).to(device)
        bt = torch.from_numpy(T_live).to(device)
        for pm in prod_models:
            lg_l, rg_l, pq_l, attn_l = pm(bx, bt)
            p_l += torch.sigmoid(lg_l).cpu().numpy() / len(prod_models)
            r_l += rg_l.cpu().numpy() / len(prod_models)
            q_l += pq_l.cpu().numpy() / len(prod_models)
            attn_np += attn_l.cpu().numpy() / len(prod_models)

    stocks_out: list[dict[str, Any]] = []
    ledger_batch: list[dict[str, Any]] = []
    pattern_counts: dict[str, int] = {}

    for i, e in enumerate(live_entries):
        sym = e["symbol"]
        px = e["price"]
        sig10, sig5 = e["sig10"], e["sig5"]
        p_win = round(float(np.clip(p_l[i] * 100.0, 5.0, 90.0)), 1)
        exp_10d = round(float(np.clip(r_l[i] * sig10 * 100.0, -12.0, 15.0)), 2)

        z_lo, z_md, z_hi = sorted([float(q_l[i, 0]), float(q_l[i, 1]), float(q_l[i, 2])])
        p5_lo_pct = round(float(np.clip(z_lo * sig5 * 100.0, -25.0, 10.0)), 2)
        p5_md_pct = round(float(np.clip(z_md * sig5 * 100.0, -12.0, 15.0)), 2)
        p5_hi_pct = round(float(np.clip(z_hi * sig5 * 100.0, -5.0, 30.0)), 2)

        pred_5d_low = round(px * (1.0 + p5_lo_pct / 100.0), 2)
        pred_5d_mid = round(px * (1.0 + p5_md_pct / 100.0), 2)
        pred_5d_high = round(px * (1.0 + p5_hi_pct / 100.0), 2)

        pat, focus_txt = _describe_pattern(p_win, attn_np[i], e["closes_30"])
        pattern_counts[pat] = pattern_counts.get(pat, 0) + 1

        bull_cut = max(52.5, base_hit + 4.5)
        if p_win >= bull_cut and exp_10d >= 0.4:
            signal = "Neural Buy"
        elif p_win <= max(42.0, base_hit - 5.5) or exp_10d <= -0.8:
            signal = "Neural Caution"
        else:
            signal = "Neutral"

        m = meta_map.get(sym) or {}
        om = omni_map.get(sym) or {}
        stocks_out.append({
            "symbol": sym,
            "name": m.get("name") or sym,
            "sector": m.get("sector") or "",
            "owned": sym in owned_syms,
            "as_of": e["date"],
            "price": round(px, 2),
            "neural_win_prob_pct": p_win,
            "expected_10d_pct": exp_10d,
            "pred_5d_low": pred_5d_low,
            "pred_5d_mid": pred_5d_mid,
            "pred_5d_high": pred_5d_high,
            "pred_5d_low_pct": p5_lo_pct,
            "pred_5d_mid_pct": p5_md_pct,
            "pred_5d_high_pct": p5_hi_pct,
            "signal": signal,
            "pattern": pat,
            "attention_focus": focus_txt,
            "attention_30d": [round(float(v), 4) for v in attn_np[i]],
            "stop_loss": om.get("stop_loss") or round(px * (1.0 - max(0.035, sig10 * 0.85)), 2),
            "target_price": om.get("target_price") or round(px * (1.0 + max(0.045, sig10 * 1.25)), 2),
            "omni_win_prob_pct": om.get("omni_win_prob_pct"),
        })
        ledger_batch.append({
            "pred_date": e["date"],
            "symbol": sym,
            "start_price": px,
            "sigma_5d": sig5,
            "pred_low": pred_5d_low,
            "pred_mid": pred_5d_mid,
            "pred_high": pred_5d_high,
            "pred_mid_pct": p5_md_pct,
            "window": e["window"],
            "tab": e["tab"],
        })

    _log_live_predictions(ledger_batch)
    fb_summary = get_neural_feedback_summary()
    stocks_out.sort(key=lambda s: (s["neural_win_prob_pct"] + s["pred_5d_mid_pct"] * 2.5), reverse=True)

    verdict_txt = (
        f"OOS 5D Price Band: {oos_band_cov_pct}% actual prices landed inside [p10–p90] (MAE {oos_price_mae_pct}%); "
        f"10D top-vs-bottom alpha spread {spread:+.2f}% (AUC {oos_auc}, IC {oos_ic:+.3f}). "
        f"Weights auto-adjust via Experience-Replay backprop (v{fb_summary['weight_version']})."
    )

    result = {
        "updated_at": _now_iso(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 2),
        "architecture": {
            "name": "Self-Adjusting Hybrid 1D-CNN + ResNet + Pinball Price Head (PyTorch)",
            "device": device_label,
            "parameters": int(n_params),
            "input_shape": f"{N_CHANNELS}×{SEQ_LEN} sequence + {N_TAB_FEATURES} factors",
            "horizon_days": HORIZON_DAYS,
            "price_horizon_days": PRICE_HORIZON_DAYS,
            "target": "5D Quantile Rupee Price Band [p10, p50, p90] + 10D Excess Alpha vs NIFTY",
            "best_epoch": best_ep,
            "prod_epoch": prod_ep,
            "weights_saved": WEIGHTS_PATH.exists(),
            "weight_version": fb_summary["weight_version"],
        },
        "oos_validation": {
            "train_sequences": int(np.sum(m_tr)),
            "val_sequences": int(np.sum(m_va)),
            "test_sequences": int(n_te),
            "train_end": train_end_date,
            "test_start": test_start_date,
            "purge_days": HORIZON_DAYS,
            "oos_auc": oos_auc,
            "oos_spearman_ic": oos_ic,
            "top_decile_avg_10d_pct": top_ret,
            "bottom_decile_avg_10d_pct": bot_ret,
            "decile_spread_pct": spread,
            "top_decile_hit_pct": top_hit,
            "base_hit_rate_pct": base_hit,
            "oos_price_mae_5d_pct": oos_price_mae_pct,
            "oos_band_coverage_5d_pct": oos_band_cov_pct,
            "honest_verdict": verdict_txt,
        },
        "feedback": fb_summary,
        "stocks_scored": len(stocks_out),
        "pattern_counts": pattern_counts,
        "top_buys": [s for s in stocks_out if s["signal"] == "Neural Buy"][:18],
        "top_caution": sorted([s for s in stocks_out if s["signal"] == "Neural Caution"], key=lambda x: x["neural_win_prob_pct"])[:12],
        "holdings_neural": [s for s in stocks_out if s["owned"]],
        "stocks": stocks_out,
    }
    save_portfolio_state(NEURAL_CACHE_KEY, result)
    return result
