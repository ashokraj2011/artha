import math
from typing import Any, Optional

import numpy as np
import pandas as pd


def _safe_float(val: Any, default: float = 0.0, ndigits: int = 2) -> float:
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return default
        return round(f, ndigits)
    except Exception:
        return default


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute EMA20/50/200, RSI14, MACD(12,26,9), ATR14, Bollinger Bands, Volume SMA20."""
    data = df.copy()
    close = data["Close"].astype(float)
    high = data["High"].astype(float)
    low = data["Low"].astype(float)
    volume = data["Volume"].astype(float).fillna(0)

    data["EMA20"] = close.ewm(span=20, adjust=False).mean()
    data["EMA50"] = close.ewm(span=50, adjust=False).mean()
    data["EMA200"] = close.ewm(span=200, adjust=False).mean()

    # RSI(14) using Wilder's smoothing
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    data["RSI14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    # MACD(12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    data["MACD"] = ema12 - ema26
    data["MACD_SIGNAL"] = data["MACD"].ewm(span=9, adjust=False).mean()
    data["MACD_HIST"] = data["MACD"] - data["MACD_SIGNAL"]

    # ATR(14)
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    data["ATR14"] = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()

    # Bollinger Bands (20, 2)
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    data["BB_UPPER"] = sma20 + 2 * std20
    data["BB_LOWER"] = sma20 - 2 * std20

    # Volume SMA20
    data["VOL_SMA20"] = volume.rolling(20).mean()

    return data


def analyze_technical(
    df: pd.DataFrame,
    benchmark_returns: Optional[dict[str, float]] = None,
    min_swing_pct: float = 5.0,
) -> Optional[dict[str, Any]]:
    """
    Evaluate chart position, swing pattern, entry/stop-loss/target levels,
    and assign a 0-100 Chart Position Score.
    """
    if df is None or len(df) < 60:
        return None

    df = df.dropna(subset=["Close", "High", "Low", "Open"]).copy()
    if len(df) < 60:
        return None

    ind = compute_indicators(df)
    latest = ind.iloc[-1]
    prev = ind.iloc[-2]

    price = _safe_float(latest["Close"])
    prev_close = _safe_float(prev["Close"])
    if price <= 5.0 or prev_close <= 0:
        return None

    change_1d_pct = _safe_float(((price - prev_close) / prev_close) * 100.0)
    ema20 = _safe_float(latest["EMA20"], price)
    ema50 = _safe_float(latest["EMA50"], price)
    ema200 = _safe_float(latest["EMA200"], price)
    rsi = _safe_float(latest["RSI14"], 50.0)
    macd = _safe_float(latest["MACD"], 0.0, 3)
    macd_sig = _safe_float(latest["MACD_SIGNAL"], 0.0, 3)
    macd_hist = _safe_float(latest["MACD_HIST"], 0.0, 3)
    prev_macd_hist = _safe_float(prev["MACD_HIST"], 0.0, 3)
    atr14 = _safe_float(latest["ATR14"], price * 0.02)
    atr_pct = _safe_float((atr14 / price) * 100.0)

    # Liquidity check: average daily traded value (in ₹ Cr)
    vol_sma20 = _safe_float(latest["VOL_SMA20"], 0.0, 0)
    latest_vol = _safe_float(latest["Volume"], 0.0, 0)
    avg_turnover_cr = _safe_float((vol_sma20 * price) / 1e7)
    vol_ratio = _safe_float(latest_vol / vol_sma20, 1.0) if vol_sma20 > 0 else 1.0

    # Returns & Relative Strength vs NIFTY 50
    ret_1w = _safe_float(((price / float(ind["Close"].iloc[-6])) - 1) * 100.0) if len(ind) >= 6 else 0.0
    ret_1m = _safe_float(((price / float(ind["Close"].iloc[-22])) - 1) * 100.0) if len(ind) >= 22 else 0.0
    ret_3m = _safe_float(((price / float(ind["Close"].iloc[-64])) - 1) * 100.0) if len(ind) >= 64 else 0.0

    bench_1m = (benchmark_returns or {}).get("ret_1m", 0.0)
    bench_3m = (benchmark_returns or {}).get("ret_3m", 0.0)
    rs_1m = _safe_float(ret_1m - bench_1m)
    rs_3m = _safe_float(ret_3m - bench_3m)

    # Key price levels
    high_20d = _safe_float(ind["High"].tail(20).max(), price)
    low_20d = _safe_float(ind["Low"].tail(20).min(), price)
    high_60d = _safe_float(ind["High"].tail(60).max(), price)
    high_52w = _safe_float(ind["High"].tail(252).max(), price)
    low_52w = _safe_float(ind["Low"].tail(252).min(), price)

    dist_ema20_pct = _safe_float(((price - ema20) / ema20) * 100.0) if ema20 > 0 else 0.0
    dist_ema50_pct = _safe_float(((price - ema50) / ema50) * 100.0) if ema50 > 0 else 0.0
    dist_52w_high_pct = _safe_float(((price - high_52w) / high_52w) * 100.0) if high_52w > 0 else 0.0
    range_20d_pct = _safe_float(((high_20d - low_20d) / price) * 100.0)

    # EMA slopes (rising trend verification)
    ema20_10d_ago = _safe_float(ind["EMA20"].iloc[-11], ema20) if len(ind) >= 11 else ema20
    ema50_10d_ago = _safe_float(ind["EMA50"].iloc[-11], ema50) if len(ind) >= 11 else ema50
    ema20_rising = ema20 > ema20_10d_ago
    ema50_rising = ema50 > ema50_10d_ago

    # Up-day vs Down-day volume accumulation (20d)
    last20 = ind.tail(20)
    up_mask = last20["Close"] >= last20["Open"]
    down_mask = ~up_mask
    avg_up_vol = float(last20.loc[up_mask, "Volume"].mean()) if up_mask.any() else 0.0
    avg_down_vol = float(last20.loc[down_mask, "Volume"].mean()) if down_mask.any() else 0.0
    if avg_down_vol > 0:
        up_down_vol_ratio = _safe_float(avg_up_vol / avg_down_vol, 1.0)
    else:
        up_down_vol_ratio = 1.25 if avg_up_vol > 0 else 1.0

    # --- 1. TREND STRUCTURE SCORE (0 - 30) ---
    trend_score = 0.0
    checklist: list[dict[str, Any]] = []

    above_200 = price > ema200
    above_50 = price > ema50
    above_20 = price > ema20
    ema_aligned = ema20 > ema50 > ema200

    if above_200:
        trend_score += 9
    if above_50:
        trend_score += 7
    if above_20:
        trend_score += 5
    if ema20 > ema50:
        trend_score += 4
    if ema50 > ema200:
        trend_score += 3
    if ema50_rising:
        trend_score += 2

    checklist.append(
        {
            "label": "Long-Term Uptrend (Above 200 EMA)",
            "status": "pass" if above_200 else "fail",
            "detail": f"Price ₹{price:,.2f} vs 200 EMA ₹{ema200:,.2f}",
        }
    )
    checklist.append(
        {
            "label": "EMA Stack Alignment (20 > 50 > 200)",
            "status": "pass" if ema_aligned else ("warn" if (above_50 and ema20 > ema50) else "fail"),
            "detail": f"20E ₹{ema20:,.1f} · 50E ₹{ema50:,.1f} · 200E ₹{ema200:,.1f}",
        }
    )

    # --- 2. CHART POSITION & SETUP PATTERN (0 - 25) ---
    pattern_score = 0.0
    setup_type = "Neutral / Consolidating"
    setup_notes = "Price lacks a clear swing catalyst."

    near_20d_high = price >= high_20d * 0.965
    pullback_to_20 = (-1.8 <= dist_ema20_pct <= 3.2) and ema20_rising and above_50
    pullback_to_50 = (-2.0 <= dist_ema50_pct <= 3.0) and ema50_rising and above_200
    is_extended = dist_ema20_pct > 8.5 or rsi > 73.0
    is_tight_base = range_20d_pct <= 13.0 and above_50 and above_200

    if is_extended and above_50:
        setup_type = "Extended / Overbought"
        setup_notes = f"Price is {dist_ema20_pct:.1f}% above 20 EMA (RSI {rsi:.1f}); wait for a pullback."
        pattern_score = 8.0
    elif is_tight_base and near_20d_high and (vol_ratio >= 0.9 or up_down_vol_ratio >= 1.1):
        setup_type = "Breakout Base"
        setup_notes = f"Tight {range_20d_pct:.1f}% 20-day consolidation pressing near ₹{high_20d:,.1f} breakout."
        pattern_score = 24.0
    elif pullback_to_20 and ema_aligned and (change_1d_pct >= -0.8):
        setup_type = "Support Pullback"
        setup_notes = f"Clean pullback to rising 20 EMA (₹{ema20:,.1f}) within a Stage-2 uptrend."
        pattern_score = 23.0
    elif pullback_to_50 and (change_1d_pct >= -0.5 or macd_hist > prev_macd_hist):
        setup_type = "Support Pullback"
        setup_notes = f"Testing rising 50 EMA support (₹{ema50:,.1f}) above long-term 200 EMA."
        pattern_score = 20.0
    elif ema_aligned and above_20 and (0 <= dist_ema20_pct <= 6.5) and (48 <= rsi <= 68):
        setup_type = "Momentum Trend"
        setup_notes = "Higher highs & higher lows with controlled distance from 20 EMA."
        pattern_score = 21.0
    elif above_50 and macd_hist > prev_macd_hist and macd > macd_sig and rsi < 66:
        setup_type = "Reversal Base"
        setup_notes = "Turning upward above 50 EMA with fresh MACD momentum."
        pattern_score = 16.0
    elif not above_200 and not above_50:
        setup_type = "Downtrend"
        setup_notes = "Trading below 50 & 200 EMA; weak chart structure."
        pattern_score = 3.0
    else:
        pattern_score = 11.0

    checklist.append(
        {
            "label": f"Chart Pattern: {setup_type}",
            "status": "pass" if pattern_score >= 19 else ("warn" if pattern_score >= 12 else "fail"),
            "detail": setup_notes,
        }
    )

    # --- 3. MOMENTUM & RELATIVE STRENGTH (0 - 20) ---
    momentum_score = 0.0
    if 48 <= rsi <= 66:
        momentum_score += 9
        rsi_status = "pass"
        rsi_detail = f"RSI(14) at {rsi:.1f} — ideal swing momentum zone (48–66)"
    elif (42 <= rsi < 48) or (66 < rsi <= 71):
        momentum_score += 6
        rsi_status = "warn"
        rsi_detail = f"RSI(14) at {rsi:.1f} — workable, watch momentum follow-through"
    else:
        momentum_score += 1.5
        rsi_status = "fail"
        rsi_detail = f"RSI(14) at {rsi:.1f} — {'overbought' if rsi > 71 else 'weak momentum'}"

    if macd > macd_sig and macd_hist > 0:
        momentum_score += 5
        macd_status = "pass"
        macd_detail = "MACD above signal with positive histogram"
    elif macd_hist > prev_macd_hist:
        momentum_score += 3
        macd_status = "warn"
        macd_detail = "MACD histogram improving toward bullish cross"
    else:
        macd_status = "fail"
        macd_detail = "MACD bearish / losing momentum"

    if rs_1m > 1.5 and rs_3m > 0:
        momentum_score += 6
        rs_status = "pass"
    elif rs_1m > 0 or rs_3m > 2:
        momentum_score += 3.5
        rs_status = "warn"
    else:
        rs_status = "fail"

    checklist.append({"label": "RSI Swing Zone", "status": rsi_status, "detail": rsi_detail})
    checklist.append({"label": "MACD Momentum", "status": macd_status, "detail": macd_detail})
    checklist.append(
        {
            "label": "Relative Strength vs NIFTY 50",
            "status": rs_status,
            "detail": f"1M RS {rs_1m:+.1f}% · 3M RS {rs_3m:+.1f}%",
        }
    )

    # --- 4. VOLUME & ACCUMULATION (0 - 15) ---
    volume_score = 0.0
    if up_down_vol_ratio >= 1.35:
        volume_score += 9
    elif up_down_vol_ratio >= 1.12:
        volume_score += 6.5
    elif up_down_vol_ratio >= 0.95:
        volume_score += 4
    else:
        volume_score += 1.5

    if vol_ratio >= 1.2 and change_1d_pct > 0:
        volume_score += 6
    elif vol_ratio >= 0.9 and change_1d_pct >= 0:
        volume_score += 3.5
    elif avg_turnover_cr >= 25:
        volume_score += 2

    checklist.append(
        {
            "label": "Volume Accumulation",
            "status": "pass" if volume_score >= 10 else ("warn" if volume_score >= 6 else "fail"),
            "detail": f"Up/Down Vol {up_down_vol_ratio:.2f}x · Avg Turnover ₹{avg_turnover_cr:,.1f} Cr/day",
        }
    )

    # --- 5. SWING TARGET (>= 5%) & RISK-REWARD CALCULATION (0 - 10) ---
    # Stop loss: structural support near recent 15-day low or EMA20/50, bounded by ATR
    low_15d = _safe_float(ind["Low"].tail(15).min(), price * 0.95)
    atr_stop = price - (1.7 * atr14)
    support_candidates = [low_15d * 0.992, atr_stop]
    if above_50 and ema50 < price:
        support_candidates.append(ema50 * 0.988)
    # Pick tightest reasonable structural support between 2.5% and 7.5% below price
    valid_stops = [s for s in support_candidates if price * 0.92 <= s <= price * 0.975]
    if valid_stops:
        stop_loss = max(valid_stops)
    else:
        stop_loss = max(price * 0.93, min(price * 0.968, atr_stop))
    stop_loss = _safe_float(stop_loss)
    stop_loss_pct = _safe_float(((price - stop_loss) / price) * 100.0)
    stop_loss_pct = max(stop_loss_pct, 1.5)

    # Swing Target 1: Realistic 2-to-6 week swing target combining overhead resistance & ATR projection
    # If stock is near 52W high (breakout blue-sky), use ATR-measured swing move (2.8x - 3.5x ATR)
    # If below resistance, consider 60d/52w resistance and ATR move
    atr_swing_target = price + (3.2 * atr14)
    resistance_levels = [lvl for lvl in [high_60d, high_52w] if lvl > price * 1.03]

    if resistance_levels:
        nearest_res = min(resistance_levels)
        # If stock is in a strong breakout/uptrend near 52W high, allow blue-sky extension
        if price >= high_52w * 0.96:
            target_1 = max(atr_swing_target, high_52w * 1.06)
        else:
            # Blend nearest overhead resistance with ATR swing capacity
            target_1 = min(max(nearest_res, price * 1.04), max(high_52w, atr_swing_target))
            # If nearest resistance is close (<4.5%), check if 52W high offers room and trend is strong
            if ((target_1 - price) / price) * 100 < min_swing_pct and high_52w > price * (1 + min_swing_pct / 100) and above_50:
                target_1 = min(high_52w * 0.99, atr_swing_target)
    else:
        # At or above 52-week high (all-time / blue-sky breakout)
        target_1 = max(atr_swing_target, price * 1.065)

    target_1 = _safe_float(target_1)
    expected_swing_pct = _safe_float(((target_1 - price) / price) * 100.0)
    target_2 = _safe_float(max(target_1 * 1.05, price + 4.8 * atr14))
    target_2_pct = _safe_float(((target_2 - price) / price) * 100.0)

    risk_reward = _safe_float(expected_swing_pct / stop_loss_pct, 0.0)

    rr_score = 0.0
    if expected_swing_pct >= min_swing_pct and risk_reward >= 2.0:
        rr_score = 10.0
    elif expected_swing_pct >= min_swing_pct and risk_reward >= 1.5:
        rr_score = 7.5
    elif expected_swing_pct >= min_swing_pct and risk_reward >= 1.2:
        rr_score = 5.0
    elif expected_swing_pct >= 3.5:
        rr_score = 2.5

    checklist.append(
        {
            "label": f"Swing Potential (≥ {min_swing_pct:.0f}% Target)",
            "status": "pass" if (expected_swing_pct >= min_swing_pct and risk_reward >= 1.5) else ("warn" if expected_swing_pct >= min_swing_pct else "fail"),
            "detail": f"Target ₹{target_1:,.2f} (+{expected_swing_pct:.1f}%) · Stop ₹{stop_loss:,.2f} (-{stop_loss_pct:.1f}%) · R:R {risk_reward:.2f}x",
        }
    )

    # --- 6. MULTI-TIMEFRAME WEEKLY ALIGNMENT (Zero extra API calls!) ---
    weekly_trend = "Neutral"
    weekly_aligned = False
    weekly_rsi = 50.0
    weekly_ema20 = ema50
    try:
        wdf = df.resample("W-FRI").agg(
            {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
        ).dropna(subset=["Close"])
        if len(wdf) >= 22:
            wc = wdf["Close"].astype(float)
            w_ema10 = wc.ewm(span=10, adjust=False).mean()
            w_ema20 = wc.ewm(span=20, adjust=False).mean()
            w_delta = wc.diff()
            w_gain = w_delta.clip(lower=0.0).ewm(alpha=1 / 14, min_periods=10, adjust=False).mean()
            w_loss = (-w_delta.clip(upper=0.0)).ewm(alpha=1 / 14, min_periods=10, adjust=False).mean()
            w_rs = w_gain / w_loss.replace(0, np.nan)
            w_rsi_s = (100.0 - (100.0 / (1.0 + w_rs))).fillna(50.0)

            w_last = float(wc.iloc[-1])
            w10 = float(w_ema10.iloc[-1])
            w20 = float(w_ema20.iloc[-1])
            weekly_ema20 = _safe_float(w20)
            weekly_rsi = _safe_float(w_rsi_s.iloc[-1], 50.0)
            if w_last > w20 and w10 >= w20:
                weekly_trend = "Bullish"
                weekly_aligned = True
            elif w_last > w20 or w10 > w20:
                weekly_trend = "Recovering"
            else:
                weekly_trend = "Bearish"
    except Exception:
        pass

    checklist.append(
        {
            "label": f"Weekly Multi-Timeframe: {weekly_trend}",
            "status": "pass" if weekly_aligned else ("warn" if weekly_trend == "Recovering" else "fail"),
            "detail": f"Weekly 20 EMA ₹{weekly_ema20:,.1f} · Weekly RSI {weekly_rsi:.1f}",
        }
    )

    chart_score = _safe_float(min(100.0, trend_score + pattern_score + momentum_score + volume_score + rr_score), 0.0, 1)

    # Entry zone (ideal buy range around current price / slight dip)
    entry_low = _safe_float(max(stop_loss * 1.015, price * 0.99))
    entry_high = _safe_float(price * 1.01)

    return {
        "price": price,
        "change_1d_pct": change_1d_pct,
        "ret_1w_pct": ret_1w,
        "ret_1m_pct": ret_1m,
        "ret_3m_pct": ret_3m,
        "rs_1m_pct": rs_1m,
        "rs_3m_pct": rs_3m,
        "ema20": ema20,
        "ema50": ema50,
        "ema200": ema200,
        "rsi14": rsi,
        "macd": macd,
        "macd_signal": macd_sig,
        "macd_hist": macd_hist,
        "atr14": atr14,
        "atr_pct": atr_pct,
        "high_20d": high_20d,
        "low_20d": low_20d,
        "high_52w": high_52w,
        "low_52w": low_52w,
        "dist_ema20_pct": dist_ema20_pct,
        "dist_52w_high_pct": dist_52w_high_pct,
        "vol_ratio": vol_ratio,
        "up_down_vol_ratio": up_down_vol_ratio,
        "avg_turnover_cr": avg_turnover_cr,
        "setup_type": setup_type,
        "setup_notes": setup_notes,
        "entry_low": entry_low,
        "entry_high": entry_high,
        "stop_loss": stop_loss,
        "stop_loss_pct": stop_loss_pct,
        "target_1": target_1,
        "expected_swing_pct": expected_swing_pct,
        "target_2": target_2,
        "target_2_pct": target_2_pct,
        "risk_reward": risk_reward,
        "meets_min_swing": expected_swing_pct >= min_swing_pct,
        "weekly_trend": weekly_trend,
        "weekly_aligned": weekly_aligned,
        "weekly_rsi14": weekly_rsi,
        "weekly_ema20": weekly_ema20,
        "chart_score": chart_score,
        "sub_scores": {
            "trend": _safe_float(trend_score, 0.0, 1),
            "pattern": _safe_float(pattern_score, 0.0, 1),
            "momentum": _safe_float(momentum_score, 0.0, 1),
            "volume": _safe_float(volume_score, 0.0, 1),
            "risk_reward": _safe_float(rr_score, 0.0, 1),
        },
        "checklist": checklist,
    }


def build_chart_series(df: pd.DataFrame, days: int = 220) -> list[dict[str, Any]]:
    """Build OHLCV + EMA20/50/200 + RSI array for TradingView lightweight-charts."""
    ind = compute_indicators(df.dropna(subset=["Open", "High", "Low", "Close"]).copy())
    sliced = ind.tail(days)
    candles: list[dict[str, Any]] = []
    for idx, row in sliced.iterrows():
        dt_str = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10]
        candles.append(
            {
                "time": dt_str,
                "open": _safe_float(row["Open"]),
                "high": _safe_float(row["High"]),
                "low": _safe_float(row["Low"]),
                "close": _safe_float(row["Close"]),
                "volume": _safe_float(row["Volume"], 0.0, 0),
                "ema20": _safe_float(row["EMA20"]) if not pd.isna(row["EMA20"]) else None,
                "ema50": _safe_float(row["EMA50"]) if not pd.isna(row["EMA50"]) else None,
                "ema200": _safe_float(row["EMA200"]) if not pd.isna(row["EMA200"]) else None,
                "rsi14": _safe_float(row["RSI14"]) if not pd.isna(row["RSI14"]) else None,
            }
        )
    return candles
