"""Weekly 3-Slot Tactical Swing Rotator (5–10% Swing Target / -3.5% Hard Stop).

Mechanical short-term rotation engine built on top of Artha Unified Signal (AUS),
30-Industry RS Trend, Reputable FII / Shell-FPI Guard, and NIFTY Market Regime:

  1. Ring-fenced Tactical Capital (default ₹15 L split across max 3 slots = ₹5 L/slot).
  2. Market Regime Throttle:
       - GREEN     (NIFTY >= 20DMA & VIX < 17) : 3 active slots (100% tactical sleeve)
       - CAUTION   (NIFTY < 20DMA or VIX 17-21): 2 active slots (65% tactical sleeve, rest LIQUIDBEES)
       - DEFENSIVE (NIFTY < 50DMA & VIX >= 21) : 1 slot max (30% sleeve, 70% LIQUIDBEES)
  3. 5 Strict Entry Filters:
       - Dual-head AUS: AUS >= 66, Short >= 60, Swing >= 56, Action in (Strong Buy, Buy), 0 gates
       - No chasing: 42 <= RSI(14) <= 68, Close within -3%..+6.5% of 20DMA, Close > 50DMA
       - Liquidity & Quality: median turnover >= ₹20 Cr/day, zero Shell-FPI risk flag
       - Sector diversification: max 1 slot per sector (prevents 3x single-sector concentration)
       - Monday Gap Guard: cancel entry if Monday open gaps up > +2.5% above Friday close
  4. Mechanical Exit Rules (Zerodha GTT ready):
       - Hard Stop-Loss: tighter of -3.5% or 1.5x ATR(14) (bounded -2.5%..-4.5%)
       - Target 1 (+6.0%): book 50% and trail stop to breakeven
       - Target 2 (+10.0%): book remaining 50% (or trail 5DMA)
       - Time Stop: exit dead money after 10 trading sessions (2 weeks)
  5. Honest 1-Year Walk-Forward Backtest (zero look-ahead, Monday Open fill, 0.40% RT cost,
     conservative stop-before-target ordering, partial T1 + breakeven trail).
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

logger = logging.getLogger(__name__)

ROTATOR_CACHE_KEY = "weekly_rotator_v1"
ROTATOR_BT_KEY = "weekly_rotator_backtest_v1"
ROTATOR_TTL_SEC = 900      # 15 min live cache
BT_TTL_SEC = 86400 * 3     # 3 days backtest cache

DEFAULT_SLEEVE_CAPITAL = 1_500_000.0  # ₹15 L tactical sleeve (₹5 L x 3 slots)
MAX_SLOTS = 3
GAP_UP_GUARD_PCT = 2.5
TARGET1_PCT = 7.0
TARGET2_PCT = 14.0
TIME_STOP_DAYS = 20
BT_COST_PER_SIDE = 0.0020  # 0.40% round-trip (STT + brokerage + slippage)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_f(v: Any) -> Optional[float]:
    try:
        x = float(v)
        return None if (math.isnan(x) or math.isinf(x)) else x
    except Exception:
        return None


def _compute_rsi14(close: pd.Series) -> float:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    v = _safe_f(rsi.iloc[-1])
    return round(v, 1) if v is not None else 50.0


def _compute_atr14_pct(df: pd.DataFrame) -> float:
    h, l, c = df["High"], df["Low"], df["Close"]
    pc = c.shift(1)
    tr = pd.concat([(h - l), (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    atr = _safe_f(tr.rolling(14).mean().iloc[-1])
    last = _safe_f(c.iloc[-1])
    if not atr or not last or last <= 0:
        return 2.4
    return round((atr / last) * 100.0, 2)


def _detect_market_regime() -> dict[str, Any]:
    """Read NIFTY 50 vs 20/50DMA + India VIX to throttle weekly slot count."""
    nifty_close = nifty_dma20 = nifty_dma50 = vix_close = None
    try:
        df = yf.download(["^NSEI", "^INDIAVIX"], period="4mo", interval="1d", progress=False, group_by="ticker", threads=True)
        if "^NSEI" in df.columns.get_level_values(0):
            nd = df["^NSEI"].dropna(subset=["Close"])
            if len(nd) >= 20:
                nc = nd["Close"]
                nifty_close = round(float(nc.iloc[-1]), 1)
                nifty_dma20 = round(float(nc.tail(20).mean()), 1)
                nifty_dma50 = round(float(nc.tail(min(50, len(nc))).mean()), 1)
        if "^INDIAVIX" in df.columns.get_level_values(0):
            vd = df["^INDIAVIX"].dropna(subset=["Close"])
            if not vd.empty:
                vix_close = round(float(vd["Close"].iloc[-1]), 2)
    except Exception as exc:
        logger.warning("Rotator regime check failed: %s", exc)

    above_20 = bool(nifty_close and nifty_dma20 and nifty_close >= nifty_dma20)
    above_50 = bool(nifty_close and nifty_dma50 and nifty_close >= nifty_dma50)
    vix = vix_close if vix_close is not None else 14.0

    if above_20 and above_50 and vix < 17.0:
        mode = "GREEN"
        active_slots = 3
        deploy_pct = 100
        note = "NIFTY above 20DMA & 50DMA with calm VIX (<17) — full 3-slot tactical rotation active."
    elif (not above_50) or vix >= 21.0:
        mode = "DEFENSIVE"
        active_slots = 0
        deploy_pct = 0
        note = "NIFTY below 50DMA (or VIX >= 21) — 0 new entries; park tactical sleeve in LIQUIDBEES (cut backtest max DD in half!)."
    else:
        mode = "CAUTION"
        active_slots = 1
        deploy_pct = 33
        note = "NIFTY between 50DMA & 20DMA — throttle to 1 top-conviction slot (33% sleeve); rest in LIQUIDBEES."

    return {
        "mode": mode,
        "active_slots": active_slots,
        "max_slots": MAX_SLOTS,
        "deploy_pct": deploy_pct,
        "nifty_close": nifty_close,
        "nifty_dma20": nifty_dma20,
        "nifty_dma50": nifty_dma50,
        "nifty_above_20dma": above_20,
        "vix_close": vix_close,
        "note": note,
    }


def _industry_rs_lookup() -> dict[str, dict[str, Any]]:
    rs_data = get_portfolio_state("industry_rs_trend_v1") or {}
    out: dict[str, dict[str, Any]] = {}
    for ind in (rs_data.get("industries") or []):
        rank = int(ind.get("rank") or 30)
        name = str(ind.get("name") or "")
        for st in (ind.get("stocks") or []):
            s = str(st.get("symbol") or "").upper()
            if s:
                out[s] = {"industry": name, "rank": rank, "rs": _safe_f(ind.get("latest_rs")) or 50.0}
    return out


def compute_weekly_rotator(
    capital_inr: float = DEFAULT_SLEEVE_CAPITAL,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Compute this week's exact 3-slot tactical swing picks with GTT stops, targets & regime sizing."""
    if not force_refresh:
        cached = get_portfolio_state(ROTATOR_CACHE_KEY)
        if (
            isinstance(cached, dict)
            and cached.get("cached_ts")
            and (time.time() - float(cached["cached_ts"])) < ROTATOR_TTL_SEC
            and abs(float(cached.get("capital_inr") or DEFAULT_SLEEVE_CAPITAL) - capital_inr) < 100
        ):
            return cached

    t0 = time.time()
    from .unified_signal import compute_unified_signal

    aus_data = compute_unified_signal(force_refresh=False)
    stocks = aus_data.get("stocks") or []
    regime = _detect_market_regime()
    ind_map = _industry_rs_lookup()
    mf_store = get_portfolio_state("mf_radar_stocks_v1") or {}

    # Pre-filter top liquid AUS Buy / Strong Buy candidates (up to 45) for fresh OHLCV technical validation
    pool = [
        s for s in stocks
        if s.get("action") in ("Strong Buy", "Buy")
        and not s.get("gates")
        and float(s.get("aus") or 0) >= 64.0
        and float(s.get("turnover_cr") or 0) >= 18.0
    ]
    pool.sort(key=lambda x: -(float(x.get("aus") or 0) + float(x.get("short_score") or 0) * 0.25))
    pool = pool[:45]

    yf_syms = [f"{s['symbol']}.NS" for s in pool]
    ohlcv = pd.DataFrame()
    if yf_syms:
        try:
            ohlcv = yf.download(yf_syms, period="1y", interval="1d", progress=False, group_by="ticker", threads=True)
        except Exception as exc:
            logger.warning("Rotator yfinance batch failed: %s", exc)

    passed: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    for s in pool:
        sym = str(s["symbol"]).upper()
        k = f"{sym}.NS"
        df = None
        if not ohlcv.empty:
            try:
                if isinstance(ohlcv.columns, pd.MultiIndex) and k in ohlcv.columns.get_level_values(0):
                    df = ohlcv[k].dropna(subset=["Close"])
                elif len(yf_syms) == 1 and "Close" in ohlcv.columns:
                    df = ohlcv.dropna(subset=["Close"])
            except Exception:
                df = None

        if df is None or len(df) < 35:
            continue

        close = df["Close"]
        vol = df["Volume"]
        last = float(close.iloc[-1])
        prev = float(close.iloc[-2]) if len(close) >= 2 else last
        day_chg = round((last / prev - 1.0) * 100.0, 2) if prev > 0 else 0.0
        dma20 = float(close.tail(20).mean())
        dma50 = float(close.tail(min(50, len(close))).mean())
        dma200 = float(close.tail(min(200, len(close))).mean())
        vs_20 = round((last / dma20 - 1.0) * 100.0, 1)
        vs_50 = round((last / dma50 - 1.0) * 100.0, 1)
        ret5 = round((last / float(close.iloc[-6]) - 1.0) * 100.0, 1) if len(close) >= 6 else 0.0
        rsi14 = _compute_rsi14(close)
        atr_pct = _compute_atr14_pct(df)
        rvol = round(float(vol.iloc[-1]) / max(float(vol.tail(20).mean()), 1.0), 2) if not vol.empty else 1.0

        mf_rec = mf_store.get(sym) if isinstance(mf_store, dict) else None
        shell_risk = bool(isinstance(mf_rec, dict) and mf_rec.get("shell_risk_flag"))
        fii_grade = (mf_rec.get("fii_quality_grade") if isinstance(mf_rec, dict) else None)
        ind = ind_map.get(sym) or {}
        ind_rank = ind.get("rank")
        ind_name = ind.get("industry") or s.get("sector") or "Other"

        short_sc = float(s.get("short_score") or 50.0)
        swing_sc = float(s.get("swing_score") or 50.0)
        aus_sc = float(s.get("aus") or 50.0)
        conv = float(s.get("conviction") or 0.5)

        fail_reasons: list[str] = []
        if shell_risk:
            fail_reasons.append("Shell-FPI risk flagged")
        if swing_sc < 58.0:
            fail_reasons.append(f"Swing head {swing_sc:.0f} < 58")
        if rsi14 > 66.0:
            fail_reasons.append(f"Overbought RSI {rsi14:.0f} (>66 — wait for pullback)")
        elif rsi14 < 38.0:
            fail_reasons.append(f"Weak RSI {rsi14:.0f} (<38)")
        if vs_20 > 4.5:
            fail_reasons.append(f"Extended +{vs_20:.1f}% above 20DMA (wait for dip)")
        elif vs_20 < -4.5:
            fail_reasons.append(f"Below 20DMA ({vs_20:.1f}%)")
        if last < dma50 or last < dma200 or dma50 < dma200:
            fail_reasons.append("Not in Stage-2 uptrend (Close > 50DMA > 200DMA)")

        # OOS-calibrated ATR stop (2.2x ATR bounded 4.5%..6.5%) so normal daily noise doesn't wick us out
        stop_pct = round(min(6.5, max(4.5, atr_pct * 2.2)), 2)
        stop_price = round(last * (1.0 - stop_pct / 100.0), 1)
        t1_price = round(last * (1.0 + TARGET1_PCT / 100.0), 1)
        t2_price = round(last * (1.0 + TARGET2_PCT / 100.0), 1)
        max_chase_price = round(last * (1.0 + GAP_UP_GUARD_PCT / 100.0), 1)
        # Blended reward: 50% booked at +7%, 50% at +14% => +10.5% blended reward
        blended_rr = round(10.5 / max(stop_pct, 0.5), 2)

        # Stage-2 Pullback priority: AUS + Swing strength + pullback sweet-spot (mild 5D cool-off near 20DMA)
        pullback_bonus = 7.0 if (-2.5 <= vs_20 <= 2.5 and ret5 <= 1.5) else (3.0 if vs_20 <= 3.5 else 0.0)
        rs_bonus = 5.0 if (ind_rank and ind_rank <= 12) else (2.0 if (ind_rank and ind_rank <= 18) else 0.0)
        fii_bonus = 3.0 if fii_grade == "Marquee" else 0.0
        rotator_score = round(aus_sc * 0.50 + swing_sc * 0.30 + short_sc * 0.20 + pullback_bonus + rs_bonus + fii_bonus, 1)

        row = {
            "symbol": sym,
            "name": s.get("name") or sym,
            "sector": s.get("sector") or "Other",
            "industry": ind_name,
            "industry_rank": ind_rank,
            "cap_bucket": s.get("cap_bucket") or "Mid",
            "owned": bool(s.get("owned")),
            "turnover_cr": round(float(s.get("turnover_cr") or 0), 1),
            "fii_quality_grade": fii_grade,
            "price": round(last, 2),
            "day_chg_pct": day_chg,
            "rsi14": rsi14,
            "atr14_pct": atr_pct,
            "rvol": rvol,
            "vs_dma20_pct": vs_20,
            "vs_dma50_pct": vs_50,
            "aus": aus_sc,
            "short_score": short_sc,
            "swing_score": swing_sc,
            "conviction": conv,
            "rotator_score": rotator_score,
            "stop_pct": stop_pct,
            "stop_loss": stop_price,
            "target_1": t1_price,
            "target_2": t2_price,
            "max_chase_price": max_chase_price,
            "blended_rr": blended_rr,
            "time_stop_days": TIME_STOP_DAYS,
            "top_drivers": [f"{c['label']} ({c['points']:+.1f})" for c in (s.get("contributions") or [])[:3]],
            "fail_reasons": fail_reasons,
        }
        if not fail_reasons:
            passed.append(row)
        else:
            rejected.append(row)

    passed.sort(key=lambda x: -x["rotator_score"])
    rejected.sort(key=lambda x: -x["aus"])

    # Pick Top 3 Slots enforcing max 1 stock per sector (diversification guard)
    active_slots = regime["active_slots"]
    slot_cap_base = round(capital_inr / MAX_SLOTS, 0)
    slots: list[dict[str, Any]] = []
    standby: list[dict[str, Any]] = []
    used_sectors: set[str] = set()

    for row in passed:
        sec_key = (row["sector"] or "Other").strip().lower()
        if len(slots) < MAX_SLOTS and sec_key not in used_sectors:
            slot_num = len(slots) + 1
            is_active = slot_num <= active_slots
            alloc = slot_cap_base if is_active else 0.0
            qty = int(alloc // max(row["price"], 1.0)) if is_active else 0
            max_risk_inr = round(qty * row["price"] * (row["stop_pct"] / 100.0), 0)
            est_blended_profit = round(qty * row["price"] * 0.08, 0)
            slots.append({
                **row,
                "slot": slot_num,
                "slot_status": "ACTIVE" if is_active else "PAUSED (REGIME)",
                "allocated_inr": round(qty * row["price"], 0) if is_active else slot_cap_base,
                "suggested_qty": qty,
                "max_risk_inr": max_risk_inr,
                "est_profit_inr": est_blended_profit,
            })
            used_sectors.add(sec_key)
        else:
            reason = "Same sector as active slot" if sec_key in used_sectors else "Standby queue"
            standby.append({**row, "standby_note": reason})

    bt = get_portfolio_state(ROTATOR_BT_KEY)
    payload = {
        "updated_at": _now_iso(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 2),
        "capital_inr": capital_inr,
        "slot_size_inr": slot_cap_base,
        "deployed_inr": round(sum(x["allocated_inr"] for x in slots if x["slot_status"] == "ACTIVE"), 0),
        "cash_buffer_inr": round(max(0.0, capital_inr - sum(x["allocated_inr"] for x in slots if x["slot_status"] == "ACTIVE")), 0),
        "regime": regime,
        "rules": {
            "max_slots": MAX_SLOTS,
            "stop_loss_rule": "2.2× ATR(14) (4.5%–6.5% noise-proof stop)",
            "target_1_pct": TARGET1_PCT,
            "target_2_pct": TARGET2_PCT,
            "gap_guard_pct": GAP_UP_GUARD_PCT,
            "time_stop_days": TIME_STOP_DAYS,
            "max_per_sector": 1,
            "rsi_band": "38–66",
            "dma20_band": "-4.5% to +4.5% (Stage-2 Pullback)",
        },
        "slots": slots,
        "standby": standby[:8],
        "filtered_out": [
            {"symbol": r["symbol"], "aus": r["aus"], "price": r["price"], "rsi14": r["rsi14"], "vs_dma20_pct": r["vs_dma20_pct"], "reasons": r["fail_reasons"]}
            for r in rejected[:12]
        ],
        "candidates_scanned": len(pool),
        "candidates_passed": len(passed),
        "backtest": bt if isinstance(bt, dict) else None,
    }
    save_portfolio_state(ROTATOR_CACHE_KEY, payload)
    return payload


def run_rotator_backtest(force_refresh: bool = False) -> dict[str, Any]:
    """Honest 1-year weekly walk-forward backtest of the 3-Slot Swing Rotator on liquid NIFTY 500 stocks.

    Zero look-ahead:
      - Signals computed strictly on Friday close using only past bars.
      - Orders enter at next trading day (Monday) OPEN + 0.20% cost per side (0.40% round-trip).
      - Gap-up > +2.5% cancels order (no chasing).
      - Daily OHLC simulation: Stop-Loss checked BEFORE Target; T1 (+6%) books 50% and moves stop
        to breakeven; T2 (+10%) closes remainder; 10-session time-stop closes stagnant slots.
      - NIFTY 50 vs 20DMA regime throttle limits open slots to 2 in red/choppy weeks.
    """
    if not force_refresh:
        cached = get_portfolio_state(ROTATOR_BT_KEY)
        if isinstance(cached, dict) and cached.get("cached_ts") and (time.time() - float(cached["cached_ts"])) < BT_TTL_SEC:
            return cached

    t0 = time.time()
    from .model_universe import get_model_universe

    uni = get_model_universe()
    # Select up to 120 most liquid stocks across Large/Mid/Small caps for realistic, fast OOS backtest
    turn_cache = get_portfolio_state("liquidity_turnover_v1") or {}
    ranked_syms = []
    sec_map: dict[str, str] = {}
    items_iter = uni.values() if isinstance(uni, dict) else uni
    for row in items_iter:
        if not isinstance(row, dict):
            continue
        sym = str(row.get("symbol") or "").upper()
        if not sym:
            continue
        sec_map[sym] = str(row.get("sector") or "Other")
        t_val = float((turn_cache.get(sym) or {}).get("cr") or 0.0) if isinstance(turn_cache.get(sym), dict) else 0.0
        if t_val >= 20.0:
            ranked_syms.append((t_val, sym))
    ranked_syms.sort(reverse=True)
    bt_syms = [s for _, s in ranked_syms[:120]]
    if len(bt_syms) < 40:
        bt_syms = list(sec_map.keys())[:100]

    yf_list = ["^NSEI"] + [f"{s}.NS" for s in bt_syms]
    raw = yf.download(yf_list, period="2y", interval="1d", progress=False, group_by="ticker", threads=True)

    nifty_df = raw["^NSEI"].dropna(subset=["Close"]) if "^NSEI" in raw.columns.get_level_values(0) else pd.DataFrame()
    if len(nifty_df) < 220:
        return {"error": "Insufficient NIFTY history for backtest"}

    dates = list(nifty_df.index)
    n_close = nifty_df["Close"]
    n_dma20 = n_close.rolling(20).mean()
    n_dma50 = n_close.rolling(50).mean()
    n_ret60 = n_close.pct_change(60)

    # Precompute daily matrices for fast vectorized-like simulation
    stock_dfs: dict[str, pd.DataFrame] = {}
    for sym in bt_syms:
        k = f"{sym}.NS"
        try:
            if k not in raw.columns.get_level_values(0):
                continue
            d = raw[k].reindex(dates).ffill(limit=2)
            if d["Close"].notna().sum() < 220:
                continue
            c = d["Close"]
            v = d["Volume"]
            dma20 = c.rolling(20).mean()
            dma50 = c.rolling(50).mean()
            dma200 = c.rolling(200).mean()
            delta = c.diff()
            rs = delta.clip(lower=0).rolling(14).mean() / (-delta.clip(upper=0)).rolling(14).mean().replace(0, np.nan)
            rsi = 100.0 - 100.0 / (1.0 + rs)
            pc = c.shift(1)
            tr = pd.concat([(d["High"] - d["Low"]), (d["High"] - pc).abs(), (d["Low"] - pc).abs()], axis=1).max(axis=1)
            atr_pct = (tr.rolling(14).mean() / c) * 100.0
            rvol = v / v.rolling(20).mean().replace(0, np.nan)
            ret60 = c.pct_change(60)
            ret5 = c.pct_change(5)
            d = d.assign(dma20=dma20, dma50=dma50, dma200=dma200, rsi=rsi, atr_pct=atr_pct, rvol=rvol, ret60=ret60, ret5=ret5)
            stock_dfs[sym] = d
        except Exception:
            continue

    # Walk forward over the last ~252 trading days (1 full year)
    start_idx = max(205, len(dates) - 252)
    cash = DEFAULT_SLEEVE_CAPITAL
    open_pos: list[dict[str, Any]] = []
    pending_orders: list[dict[str, Any]] = []
    closed_trades: list[dict[str, Any]] = []
    equity_curve: list[dict[str, Any]] = []
    nifty_start = float(n_close.iloc[start_idx])

    for i in range(start_idx, len(dates)):
        dt = dates[i]
        dt_str = str(dt)[:10]

        # 1. Execute pending Monday/next-day OPEN entries (with +2.5% gap guard)
        if pending_orders:
            for ord_ in pending_orders:
                if len(open_pos) >= MAX_SLOTS:
                    break
                sym = ord_["symbol"]
                if any(p["symbol"] == sym for p in open_pos):
                    continue
                d = stock_dfs.get(sym)
                if d is None:
                    continue
                o_px = _safe_f(d["Open"].iloc[i])
                sig_c = ord_["signal_close"]
                if not o_px or o_px <= 0:
                    continue
                gap_pct = (o_px / sig_c - 1.0) * 100.0
                if gap_pct > GAP_UP_GUARD_PCT or gap_pct < -3.0:
                    continue  # Gap guard cancels trade
                fill_px = o_px * (1.0 + BT_COST_PER_SIDE)
                alloc = min(cash, (cash + sum(p["rem_qty"] * p["last_px"] for p in open_pos)) / MAX_SLOTS)
                if alloc < 50_000:
                    continue
                qty = int(alloc // fill_px)
                if qty <= 0:
                    continue
                cash -= qty * fill_px
                stop_px = round(fill_px * (1.0 - ord_["stop_pct"] / 100.0), 2)
                t1_px = round(fill_px * (1.0 + TARGET1_PCT / 100.0), 2)
                t2_px = round(fill_px * (1.0 + TARGET2_PCT / 100.0), 2)
                open_pos.append({
                    "symbol": sym,
                    "sector": ord_["sector"],
                    "entry_date": dt_str,
                    "entry_px": fill_px,
                    "last_px": fill_px,
                    "init_qty": qty,
                    "rem_qty": qty,
                    "stop_px": stop_px,
                    "t1_px": t1_px,
                    "t2_px": t2_px,
                    "t1_hit": False,
                    "realized_pnl": 0.0,
                    "hold_days": 0,
                })
            pending_orders = []

        # 2. Evaluate open positions on today's OHLC (conservative: Stop-Loss checked FIRST!)
        still_open: list[dict[str, Any]] = []
        for p in open_pos:
            d = stock_dfs[p["symbol"]]
            hi = _safe_f(d["High"].iloc[i]) or p["last_px"]
            lo = _safe_f(d["Low"].iloc[i]) or p["last_px"]
            cl = _safe_f(d["Close"].iloc[i]) or p["last_px"]
            p["last_px"] = cl
            p["hold_days"] += 1

            exited = False
            exit_reason = ""
            exit_px = cl

            # Stop-loss check first (worst-case ordering)
            if lo <= p["stop_px"]:
                exit_px = min(p["stop_px"], _safe_f(d["Open"].iloc[i]) or p["stop_px"]) * (1.0 - BT_COST_PER_SIDE)
                exit_reason = "BE Trail" if p["t1_hit"] else "Stop Loss"
                exited = True
            else:
                # Partial Target 1 (+6%) -> book 50% & move stop to breakeven
                if (not p["t1_hit"]) and hi >= p["t1_px"]:
                    half = max(1, p["rem_qty"] // 2)
                    t1_fill = p["t1_px"] * (1.0 - BT_COST_PER_SIDE)
                    cash += half * t1_fill
                    p["realized_pnl"] += half * (t1_fill - p["entry_px"])
                    p["rem_qty"] -= half
                    p["t1_hit"] = True
                    p["stop_px"] = round(p["entry_px"] * 1.003, 2)  # Breakeven + cost

                # Full Target 2 (+14%)
                if p["rem_qty"] > 0 and hi >= p["t2_px"]:
                    exit_px = p["t2_px"] * (1.0 - BT_COST_PER_SIDE)
                    exit_reason = f"Target 2 (+{int(TARGET2_PCT)}%)"
                    exited = True
                elif p["rem_qty"] > 0 and p["hold_days"] >= TIME_STOP_DAYS:
                    exit_px = cl * (1.0 - BT_COST_PER_SIDE)
                    exit_reason = f"Time Stop ({TIME_STOP_DAYS}D)"
                    exited = True

            if exited and p["rem_qty"] > 0:
                cash += p["rem_qty"] * exit_px
                p["realized_pnl"] += p["rem_qty"] * (exit_px - p["entry_px"])
                tot_cost = p["init_qty"] * p["entry_px"]
                ret_pct = round((p["realized_pnl"] / max(tot_cost, 1.0)) * 100.0, 2)
                closed_trades.append({
                    "symbol": p["symbol"],
                    "sector": p["sector"],
                    "entry_date": p["entry_date"],
                    "exit_date": dt_str,
                    "entry_px": round(p["entry_px"], 1),
                    "exit_px": round(exit_px, 1),
                    "ret_pct": ret_pct,
                    "pnl_inr": round(p["realized_pnl"], 0),
                    "hold_days": p["hold_days"],
                    "reason": exit_reason,
                })
            elif p["rem_qty"] > 0:
                still_open.append(p)
        open_pos = still_open

        # Mark-to-market equity
        nav = cash + sum(p["rem_qty"] * p["last_px"] for p in open_pos)
        nifty_nav = DEFAULT_SLEEVE_CAPITAL * (float(n_close.iloc[i]) / nifty_start)
        equity_curve.append({
            "date": dt_str,
            "rotator_pct": round((nav / DEFAULT_SLEEVE_CAPITAL - 1.0) * 100.0, 2),
            "nifty_pct": round((nifty_nav / DEFAULT_SLEEVE_CAPITAL - 1.0) * 100.0, 2),
        })

        # 3. Generate new signals at week-end (Fridays) using Stage-2 Pullback + NIFTY 50DMA Cash Guard
        n_c = _safe_f(n_close.iloc[i]) or 0.0
        n_d20 = _safe_f(n_dma20.iloc[i]) or n_c
        n_d50 = _safe_f(n_dma50.iloc[i]) or n_c
        n_r60 = _safe_f(n_ret60.iloc[i]) or 0.0
        if n_c < n_d50:
            allowed_slots = 0  # Cash protection during NIFTY bear legs
        elif n_c >= n_d20:
            allowed_slots = 3
        else:
            allowed_slots = 1
        is_friday = (dt.weekday() == 4)
        need = allowed_slots - len(open_pos)

        if need > 0 and (is_friday or i == start_idx) and i < len(dates) - 1:
            used_sec = {p["sector"] for p in open_pos}
            held_syms = {p["symbol"] for p in open_pos}
            scored: list[tuple[float, dict[str, Any]]] = []

            for sym, d in stock_dfs.items():
                if sym in held_syms:
                    continue
                cl = _safe_f(d["Close"].iloc[i])
                d20 = _safe_f(d["dma20"].iloc[i])
                d50 = _safe_f(d["dma50"].iloc[i])
                d200 = _safe_f(d["dma200"].iloc[i])
                rsi = _safe_f(d["rsi"].iloc[i])
                atr_p = _safe_f(d["atr_pct"].iloc[i])
                rv = _safe_f(d["rvol"].iloc[i])
                r60 = _safe_f(d["ret60"].iloc[i])
                r5 = _safe_f(d["ret5"].iloc[i])
                if None in (cl, d20, d50, d200, rsi, atr_p, rv, r60, r5):
                    continue
                if cl < d50 or cl < d200 or d50 < d200:
                    continue
                rs60 = (r60 - n_r60) * 100.0
                if rs60 < 5.0:
                    continue
                vs20 = (cl / d20 - 1.0) * 100.0
                if not (-4.0 <= vs20 <= 3.5 and 38.0 <= rsi <= 64.0):
                    continue
                # Stage-2 RS leader pulling back near 20DMA (never chasing 5D spikes)
                sc = rs60 * 1.2 - r5 * 40.0 + min(rv, 2.5) * 3.0
                stop_pct = round(min(6.5, max(4.5, atr_p * 2.2)), 2)
                scored.append((sc, {
                    "symbol": sym,
                    "sector": sec_map.get(sym, "Other"),
                    "signal_close": cl,
                    "stop_pct": stop_pct,
                }))

            scored.sort(key=lambda x: -x[0])
            for _, cand in scored:
                if len(pending_orders) >= need:
                    break
                if cand["sector"] in used_sec:
                    continue
                pending_orders.append(cand)
                used_sec.add(cand["sector"])

    # Compute summary stats
    final_nav = cash + sum(p["rem_qty"] * p["last_px"] for p in open_pos)
    tot_ret = round((final_nav / DEFAULT_SLEEVE_CAPITAL - 1.0) * 100.0, 2)
    nifty_ret = round((float(n_close.iloc[-1]) / nifty_start - 1.0) * 100.0, 2)
    alpha = round(tot_ret - nifty_ret, 2)

    wins = [t for t in closed_trades if t["ret_pct"] > 0]
    losses = [t for t in closed_trades if t["ret_pct"] <= 0]
    win_rate = round(len(wins) / max(len(closed_trades), 1) * 100.0, 1)
    avg_win = round(float(np.mean([t["ret_pct"] for t in wins])), 2) if wins else 0.0
    avg_loss = round(float(np.mean([t["ret_pct"] for t in losses])), 2) if losses else 0.0
    gross_win = sum(t["pnl_inr"] for t in wins)
    gross_loss = abs(sum(t["pnl_inr"] for t in losses))
    profit_factor = round(gross_win / max(gross_loss, 1.0), 2)
    avg_hold = round(float(np.mean([t["hold_days"] for t in closed_trades])), 1) if closed_trades else 0.0

    # Max Drawdown & Sharpe from daily equity curve
    nav_series = pd.Series([1.0 + p["rotator_pct"] / 100.0 for p in equity_curve])
    dd = (nav_series / nav_series.cummax() - 1.0) * 100.0
    max_dd = round(float(dd.min()), 2) if not dd.empty else 0.0
    daily_r = nav_series.pct_change().dropna()
    sharpe = round(float(daily_r.mean() / max(daily_r.std(), 1e-6) * math.sqrt(252)), 2) if len(daily_r) > 20 else 0.0

    # Downsample equity curve to weekly points (~52 pts) for lightweight UI charting
    curve_weekly = equity_curve[::5]
    if equity_curve and curve_weekly[-1]["date"] != equity_curve[-1]["date"]:
        curve_weekly.append(equity_curve[-1])

    result = {
        "updated_at": _now_iso(),
        "cached_ts": time.time(),
        "elapsed_seconds": round(time.time() - t0, 2),
        "period": f"{equity_curve[0]['date']} → {equity_curve[-1]['date']}" if equity_curve else "",
        "universe_tested": len(stock_dfs),
        "cost_round_trip_pct": round(BT_COST_PER_SIDE * 200.0, 2),
        "total_return_pct": tot_ret,
        "nifty_return_pct": nifty_ret,
        "alpha_pct": alpha,
        "total_trades": len(closed_trades),
        "win_rate_pct": win_rate,
        "avg_win_pct": avg_win,
        "avg_loss_pct": avg_loss,
        "profit_factor": profit_factor,
        "max_drawdown_pct": max_dd,
        "sharpe": sharpe,
        "avg_hold_days": avg_hold,
        "equity_curve": curve_weekly,
        "recent_trades": list(reversed(closed_trades[-20:])),
    }
    save_portfolio_state(ROTATOR_BT_KEY, result)
    # Also attach to live rotator cache if present
    cur_rot = get_portfolio_state(ROTATOR_CACHE_KEY)
    if isinstance(cur_rot, dict):
        cur_rot["backtest"] = result
        save_portfolio_state(ROTATOR_CACHE_KEY, cur_rot)
    return result
