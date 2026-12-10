import logging
from datetime import datetime, timezone
from typing import Any

from .cache import get_latest_scan, get_portfolio_state
from .portfolio import get_holding_map, get_portfolio_audit
from .predictor import get_latest_ml_prediction
from .sectors import get_sector_rotation
from .sentiment import get_market_buzz

logger = logging.getLogger(__name__)

QUADRANT_SCORE = {
    "Leading": 100.0,
    "Improving": 80.0,
    "Weakening": 45.0,
    "Lagging": 25.0,
}


def compute_master_leaderboard() -> dict[str, Any]:
    """
    Fuse all 6 live engines into one unified, instant (<50ms) ranked dataset:
      1. Chart Position + Weekly MTF Alignment
      2. Risk : Reward Asymmetry (capped smoothly at 1:4.0)
      3. Screener Results & Company Reputation
      4. AI ML Swing Probability Edge (above base rate)
      5. NSE Sector Rotation Tailwind (Leading / Improving / Weakening / Lagging)
      6. Portfolio Diversification Fit (rewards underweight fresh sectors, penalizes overweight/owned)
    """
    scan = get_latest_scan()
    ml_data = get_latest_ml_prediction()
    sec_rot = get_sector_rotation(force_refresh=False)
    buzz_data = get_market_buzz(force_refresh=False)
    buzz_map = buzz_data.get("by_symbol") or {}
    audit = get_portfolio_audit()
    holding_map = get_holding_map()

    # Sector rotation map: sector_match -> (best_score, quadrant_label)
    sec_quad: dict[str, tuple[float, str]] = {}
    for s in sec_rot.get("sectors", []):
        m = s.get("sector_match") or ""
        q = s.get("quadrant") or "Neutral"
        sc = QUADRANT_SCORE.get(q, 55.0)
        if m not in sec_quad or sc > sec_quad[m][0]:
            sec_quad[m] = (sc, q)

    # Portfolio sector weight map
    sec_wt = {s["sector"]: float(s["weight_pct"]) for s in audit.get("sector_exposure", [])}

    # ML predictions lookup
    ml_map: dict[str, dict[str, Any]] = {}
    ml_base_rate = None
    if ml_data and ml_data.get("predictions"):
        ml_base_rate = (ml_data.get("backtest") or {}).get("base_rate_pct")
        for p in ml_data["predictions"]:
            ml_map[p["symbol"].upper()] = p

    # NIFTY 100 qtmath Quant lookup (instant cached read)
    quant_data = get_portfolio_state("nifty100_quant_lab_v1") or {}
    quant_map: dict[str, dict[str, Any]] = {}
    for qs in quant_data.get("stocks") or []:
        quant_map[str(qs.get("symbol", "")).upper()] = qs

    # Unified candidate pool from latest NIFTY scan + ML predictions
    pool_by_sym: dict[str, dict[str, Any]] = {}
    if scan and scan.get("results"):
        for r in scan["results"]:
            pool_by_sym[r["symbol"].upper()] = dict(r)

    # Also include any ML-predicted NIFTY 100/200 stocks not present in latest scan shortlist
    for sym, mp in ml_map.items():
        if sym not in pool_by_sym:
            pool_by_sym[sym] = {
                "symbol": sym,
                "company_name": mp.get("company_name", sym),
                "sector": mp.get("sector", "Diversified"),
                "index_tier": mp.get("index_tier", "NIFTY 100"),
                "reputation_tier": mp.get("reputation_tier", "Large Cap"),
                "price": mp.get("price", 0.0),
                "change_1d_pct": mp.get("change_1d_pct", 0.0),
                "setup_type": mp.get("setup_type", "Neutral / Consolidating"),
                "target_1": mp.get("chart_target_1", mp.get("target_price", 0.0)),
                "expected_swing_pct": mp.get("expected_swing_pct", 0.0),
                "stop_loss": mp.get("stop_price", 0.0),
                "stop_loss_pct": mp.get("stop_loss_pct", 4.0),
                "risk_reward": mp.get("risk_reward", 1.0),
                "rsi14": mp.get("rsi14", 50.0),
                "rs_1m_pct": mp.get("rs_1m_pct", 0.0),
                "chart_score": mp.get("chart_score", 50.0),
                "fundamental_score": mp.get("fundamental_score", 60.0),
                "trailing_pe": mp.get("trailing_pe"),
                "roe_pct": mp.get("roe_pct"),
                "earnings_growth_pct": mp.get("earnings_growth_pct"),
                "revenue_growth_pct": None,
                "verdict": "Buy Next" if mp.get("ai_conviction") == "High Conviction" else "Watchlist",
                "weekly_trend": None,
                "weekly_aligned": False,
            }

    items: list[dict[str, Any]] = []
    for sym, r in pool_by_sym.items():
        price = float(r.get("price") or 0.0)
        if price <= 0:
            continue

        chart_raw = float(r.get("chart_score") or 50.0)
        weekly_trend = r.get("weekly_trend")
        weekly_aligned = bool(r.get("weekly_aligned"))
        rr = float(r.get("risk_reward") or 0.0)
        swing_pct = float(r.get("expected_swing_pct") or 0.0)
        sl_pct = float(r.get("stop_loss_pct") or 4.0)
        qual_raw = float(r.get("fundamental_score") or 55.0)
        setup = r.get("setup_type") or "Neutral / Consolidating"
        sector = r.get("sector") or "Diversified"

        # Pillar 1: Chart + Weekly MTF (0-100)
        p_chart = chart_raw + (4.0 if weekly_aligned else (-6.0 if weekly_trend == "Bearish" else 0.0))
        p_chart = round(max(0.0, min(100.0, p_chart)), 1)

        # Pillar 2: Risk:Reward Asymmetry (1:1.0 -> 0 up to 1:4.0+ -> 100)
        p_rr = round(max(0.0, min(100.0, ((rr - 1.0) / 3.0) * 100.0)), 1)

        # Pillar 3: Screener Quality & Reputation (0-100)
        p_quality = round(max(0.0, min(100.0, qual_raw)), 1)

        # Pillar 4: AI ML Swing Probability Edge (invariant to target % choice!)
        ml = ml_map.get(sym)
        if ml:
            ml_prob = float(ml["ml_win_prob_pct"])
            ml_edge = float(ml["ml_edge_pct"])
            ml_ev = float(ml["expected_value_pct"])
            p_ml = round(max(15.0, min(100.0, 55.0 + ml_edge * 4.5)), 1)
            has_ml = True
        else:
            ml_prob = None
            ml_edge = None
            ml_ev = None
            p_ml = 55.0  # neutral placeholder outside NIFTY 100/200 ML set
            has_ml = False

        # Pillar 5: Sector Rotation Tailwind (0-100)
        p_sector, sec_quadrant = sec_quad.get(sector, (55.0, "Neutral"))

        # Pillar 6: Portfolio Diversification Fit (0-100)
        is_owned = sym in holding_map
        portfolio_sec_wt = round(sec_wt.get(sector, 0.0), 1)
        is_overweight_sector = portfolio_sec_wt >= 22.0
        if is_owned:
            p_fit = 25.0 if is_overweight_sector else 45.0
        elif is_overweight_sector:
            p_fit = 30.0
        elif portfolio_sec_wt <= 8.0:
            p_fit = 100.0
        else:
            p_fit = 75.0

        # Pillar 7: Live Indian News, Broker Calls & Buzz Sentiment (0-100) + Anti-Hype Guardrail
        bz = buzz_map.get(sym)
        rsi_val = float(r.get("rsi14") or 50.0)
        hype_warning = False
        if bz:
            p_sentiment = float(bz["sentiment_score"])
            sent_label = bz["sentiment_label"]
            sent_mentions = int(bz["mention_count"])
            sent_catalysts = list(bz.get("catalysts", []))
            # Anti-Hype Guardrail: buzzing + overbought + low quality = distribution risk, NOT bullish!
            if sent_mentions >= 2 and rsi_val >= 72.0 and qual_raw < 58.0:
                p_sentiment = min(p_sentiment, 35.0)
                hype_warning = True
                sent_label = "Hype Risk"
        else:
            p_sentiment = 55.0  # neutral when no headline today
            sent_label = "Quiet"
            sent_mentions = 0
            sent_catalysts = []

        # Pillar 8: qtmath Quantitative Edge (Kelly + PSR + GARCH Squeeze + Low Drag)
        qs = quant_map.get(sym)
        if qs:
            p_quant = round(max(0.0, min(100.0, float(qs.get("quant_score", 55.0)))), 1)
            quant_psr = float(qs.get("psr_pct", 50.0))
            quant_kelly = float(qs.get("capped_alloc_pct", 0.0))
            quant_regime = str(qs.get("ts_regime", "Balanced"))
            quant_vol_regime = str(qs.get("vol_regime", "Normal Vol"))
            has_quant = True
        else:
            p_quant = 55.0
            quant_psr = None
            quant_kelly = None
            quant_regime = None
            quant_vol_regime = None
            has_quant = False

        # 8-Pillar Balanced Institutional Master Score (19 / 16 / 16 / 14 / 12 / 8 / 8 / 7 = 100%)
        master_score = round(
            0.19 * p_chart
            + 0.16 * p_rr
            + 0.16 * p_quality
            + 0.14 * p_ml
            + 0.12 * p_quant
            + 0.08 * p_sector
            + 0.08 * p_fit
            + 0.07 * p_sentiment,
            1,
        )

        # Hard Safety Gates
        gate_swing_rr = swing_pct >= 5.0 and rr >= 1.5
        gate_chart_safe = setup not in ("Downtrend", "Extended / Overbought")
        gate_quality = qual_raw >= 65.0
        gate_weekly_ok = weekly_trend != "Bearish"
        passes_strict_gates = gate_swing_rr and gate_chart_safe and gate_quality and gate_weekly_ok

        items.append(
            {
                "symbol": sym,
                "company_name": r.get("company_name", sym),
                "sector": sector,
                "sector_quadrant": sec_quadrant,
                "portfolio_sector_wt_pct": portfolio_sec_wt,
                "is_overweight_sector": is_overweight_sector,
                "is_owned": is_owned,
                "index_tier": r.get("index_tier", "NSE"),
                "reputation_tier": r.get("reputation_tier", "Quality"),
                "price": price,
                "change_1d_pct": float(r.get("change_1d_pct") or 0.0),
                "setup_type": setup,
                "weekly_trend": weekly_trend or "N/A",
                "weekly_aligned": weekly_aligned,
                "target_1": float(r.get("target_1") or 0.0),
                "expected_swing_pct": swing_pct,
                "stop_loss": float(r.get("stop_loss") or 0.0),
                "stop_loss_pct": sl_pct,
                "risk_reward": rr,
                "rsi14": float(r.get("rsi14") or 50.0),
                "trailing_pe": r.get("trailing_pe"),
                "roe_pct": r.get("roe_pct"),
                "earnings_growth_pct": r.get("earnings_growth_pct"),
                "ml_win_prob_pct": ml_prob,
                "ml_edge_pct": ml_edge,
                "ml_ev_pct": ml_ev,
                "has_ml": has_ml,
                "quant_score": p_quant if has_quant else None,
                "quant_psr_pct": quant_psr,
                "quant_kelly_pct": quant_kelly,
                "quant_regime": quant_regime,
                "quant_vol_regime": quant_vol_regime,
                "has_quant": has_quant,
                "sentiment_label": sent_label,
                "sentiment_mentions": sent_mentions,
                "sentiment_catalysts": sent_catalysts,
                "hype_warning": hype_warning,
                "pillars": {
                    "chart": p_chart,
                    "rr": p_rr,
                    "quality": p_quality,
                    "ml": p_ml,
                    "quant": p_quant,
                    "sector": p_sector,
                    "fit": p_fit,
                    "sentiment": round(p_sentiment, 1),
                },
                "gates": {
                    "swing_rr": gate_swing_rr,
                    "chart_safe": gate_chart_safe,
                    "quality": gate_quality,
                    "weekly_ok": gate_weekly_ok,
                    "passes_strict": passes_strict_gates,
                },
                "master_score": master_score,
            }
        )

    items.sort(key=lambda x: (-int(x["gates"]["passes_strict"]), -x["master_score"], -x["risk_reward"]))

    return {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "scanner_universe": (scan.get("universe_name") if scan else None),
            "ml_universe": ((ml_data.get("config") or {}).get("universe") if ml_data else None),
            "ml_base_rate_pct": ml_base_rate,
            "sectors_loaded": len(sec_rot.get("sectors", [])),
            "portfolio_holdings": len(holding_map) // 2 if holding_map else 0,
        },
        "total_candidates": len(items),
        "strict_qualified_count": sum(1 for x in items if x["gates"]["passes_strict"]),
        "items": items,
    }
