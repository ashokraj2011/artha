import logging
from datetime import datetime, timezone
from typing import Any

from .cache import get_portfolio_state, save_portfolio_state
from .portfolio import get_portfolio_audit, get_portfolio_snapshot
from .predictor import score_custom_symbols_with_ml
from .sentiment import get_market_buzz

logger = logging.getLogger(__name__)
SELL_CACHE_KEY = "portfolio_sell_plan_v1"


def compute_portfolio_sell_plan(force_refresh: bool = False) -> dict[str, Any]:
    """
    AI-Linked Sell, Bottom-Shield & Capital Rotation Engine:
    Scores ALL equity holdings with the persisted trained ML ensemble + oversold/bottom
    detectors so the user NEVER panic-sells an oversold bottom, while cleanly flagging:
      - EXIT / ROTATE (broken chart + weak earnings + low AI rebound odds + not at bottom)
      - HOLD FOR BOUNCE (near oversold bottom / MACD turning / high quality / positive AI rebound edge)
      - BOOK PARTIAL (big winners that are overbought RSI>=70 or rolling over into downtrend)
      - CLEAN DUST (tiny < ₹10k odd-lots)
      - RIDE WINNER (healthy uptrend + quality -> do not sell)
    """
    if not force_refresh:
        cached = get_portfolio_state(SELL_CACHE_KEY)
        if cached and cached.get("items"):
            return cached

    snap = get_portfolio_snapshot()
    audit = get_portfolio_audit()
    eq_items = [x for x in snap["job"]["items"] if x["asset_type"] == "Equity"]
    sec_wt = {s["sector"]: float(s["weight_pct"]) for s in audit.get("sector_exposure", [])}

    # Score ALL portfolio equities through the trained NIFTY AI ML model + Live Market Buzz!
    syms = [x["symbol"] for x in eq_items]
    ml_scores = score_custom_symbols_with_ml(syms)
    buzz_map = (get_market_buzz(force_refresh=False).get("by_symbol") or {})

    analyzed_rows: list[dict[str, Any]] = []
    for x in eq_items:
        sym = x["symbol"]
        ml = ml_scores.get(sym, {})
        price = float(x.get("live_price") or x["ltp"] or 0.0)
        if price <= 0:
            continue

        chart_sc = float(x.get("chart_score") if x.get("chart_score") is not None else 50.0)
        fund_sc = float(x.get("fundamental_score") if x.get("fundamental_score") is not None else 60.0)
        setup = x.get("setup_type") or "Neutral / Consolidating"
        rsi14 = float(ml.get("rsi14") if ml.get("rsi14") is not None else (x.get("rsi14") or 50.0))
        rsi5 = float(ml.get("rsi5") if ml.get("rsi5") is not None else rsi14)
        dist_52w_low = ml.get("dist_52w_low_pct")
        dist_52w_high = ml.get("dist_52w_high_pct")
        ema20 = float(ml.get("ema20") or price * 1.05)
        ema50 = float(ml.get("ema50") or price * 1.10)
        low_20d = float(ml.get("low_20d") or price * 0.94)
        macd_up = bool(ml.get("macd_turning_up", False))
        ai_prob = ml.get("ai_rebound_prob_pct")
        ai_edge = ml.get("ai_edge_pct")

        net_chg = float(x["net_chg_pct"])
        cur_val = float(x["cur_val"])
        pnl = float(x["pnl"])
        pat_g = x.get("earnings_growth_pct")
        sector = x.get("sector") or "Other"
        is_overweight = sec_wt.get(sector, 0.0) >= 22.0

        # --- 1. BOTTOM / OVERSOLD EXHAUSTION SHIELD (0 - 100) ---
        bottom_score = 0.0
        bottom_reasons: list[str] = []

        if rsi14 <= 34.0:
            bottom_score += 32.0
            bottom_reasons.append(f"Deeply oversold RSI(14) at {rsi14:.1f}")
        elif rsi14 <= 40.0:
            bottom_score += 18.0
            bottom_reasons.append(f"Oversold zone RSI(14) at {rsi14:.1f}")

        if rsi5 <= 26.0:
            bottom_score += 20.0
            bottom_reasons.append(f"Short-term selling exhaustion (RSI5 {rsi5:.0f})")

        if dist_52w_low is not None and dist_52w_low <= 9.0:
            bottom_score += 22.0
            bottom_reasons.append(f"Near 52-week floor (+{dist_52w_low:.1f}% above 52W low)")
        elif dist_52w_high is not None and dist_52w_high <= -32.0:
            bottom_score += 12.0
            bottom_reasons.append(f"Already corrected {abs(dist_52w_high):.0f}% off 52W high")

        if macd_up:
            bottom_score += 16.0
            bottom_reasons.append("MACD histogram turning upward (early bottoming)")

        if ai_edge is not None and ai_edge >= 1.5:
            bottom_score += 18.0
            bottom_reasons.append(f"AI sees +{ai_edge:.1f}% rebound edge ({ai_prob:.1f}% +5% bounce prob)")

        bottom_score = round(min(100.0, bottom_score), 0)
        near_bottom = bottom_score >= 46.0

        # --- 2. SELL ACTION CLASSIFICATION ---
        sell_urgency = 0.0
        sell_action = "RIDE WINNER"
        action_rank = 5
        sell_reasons: list[str] = []
        plan_note = ""
        bounce_target = round(max(ema20, price * 1.07), 2)
        hard_floor = round(min(low_20d * 0.985, price * 0.94), 2)
        suggested_trim_pct = 0

        # Case A: Tiny Dust Odd-Lots (< ₹10,000)
        if cur_val < 10000:
            sell_action = "CLEAN DUST"
            action_rank = 4
            sell_urgency = 55.0
            suggested_trim_pct = 100
            sell_reasons.append(f"Tiny ₹{cur_val:,.0f} odd-lot ({x['qty']} shares) clutters portfolio")
            plan_note = "Exit to declutter portfolio count; negligible P&L impact."

        # Case B: Big Winners (+30%+) -> Book Partial / Protect Profits
        elif net_chg >= 30.0 and cur_val >= 40000 and (setup == "Extended / Overbought" or rsi14 >= 69.0 or chart_sc < 44.0):
            sell_action = "BOOK PARTIAL"
            action_rank = 2
            if chart_sc < 44.0:
                suggested_trim_pct = 45 if fund_sc < 70 else 35
                sell_urgency = 78.0 if fund_sc < 70 else 68.0
                sell_reasons.append(f"Up +{net_chg:.0f}% (+₹{pnl:,.0f}) but chart broke into {setup} (Score {chart_sc:.0f})")
                if is_overweight:
                    sell_reasons.append(f"Also trims overweight {sector} ({sec_wt.get(sector, 0):.1f}%)")
                if near_bottom:
                    sell_reasons.append(f"Oversold RSI {rsi14:.0f} — trim into bounce toward ₹{bounce_target:,.0f}")
                plan_note = f"Book {suggested_trim_pct}% (~₹{cur_val * suggested_trim_pct / 100:,.0f}) to lock gains; Trail SL ₹{hard_floor:,.0f} on rest."
            else:
                suggested_trim_pct = 25
                sell_urgency = 62.0
                sell_reasons.append(f"Extended multi-bagger (+{net_chg:.0f}%, RSI {rsi14:.1f}) — lock partial profits into strength")
                plan_note = f"Trim 25% (~₹{cur_val * 0.25:,.0f}) into strength; tighten Trail SL to ₹{round(price * 0.94, 1):,.0f}."

        # Case C: Weak Chart Losers -> Split cleanly between HOLD FOR BOUNCE vs EXIT / ROTATE!
        elif chart_sc < 45.0 and pnl < 0:
            weak_results = (fund_sc < 62.0) or (pat_g is not None and pat_g <= -20.0)
            strong_ai_rebound = (ai_edge is not None and ai_edge >= 2.0)
            strong_quality = fund_sc >= 72.0

            # True Value Trap Exit Now: weak results AND NOT sitting on an oversold exhaustion bottom AND no AI rebound edge
            if weak_results and not near_bottom and not strong_ai_rebound:
                sell_action = "EXIT / ROTATE"
                action_rank = 1
                suggested_trim_pct = 100
                sell_urgency = min(98.0, round(100.0 - (chart_sc * 0.45 + fund_sc * 0.40) + (8.0 if is_overweight else 0.0), 0))
                sell_reasons.append(f"Broken trend (Chart {chart_sc:.0f}) + weak results (Quality {fund_sc:.0f})")
                if pat_g is not None and pat_g < 0:
                    sell_reasons.append(f"Quarterly profits contracting ({pat_g:.1f}% YoY)")
                if ai_prob is not None:
                    sell_reasons.append(f"Low AI 20d bounce odds ({ai_prob:.1f}%, {ai_edge:+.1f}% edge)")
                if is_overweight:
                    sell_reasons.append(f"Reduces overweight {sector} ({sec_wt.get(sector, 0):.1f}%)")
                plan_note = f"Exit & rotate ₹{cur_val:,.0f} into Master Top Picks; harvest ₹{abs(pnl):,.0f} tax loss."
            else:
                # Near Bottom OR Strong Quality OR AI Rebound Edge -> DON'T PANIC SELL AT THE BOTTOM!
                sell_action = "HOLD FOR BOUNCE"
                action_rank = 3
                suggested_trim_pct = 50 if weak_results else 0
                sell_urgency = round(max(25.0, 58.0 - bottom_score * 0.35), 0)
                if near_bottom:
                    sell_reasons.extend(bottom_reasons[:2])
                if strong_quality:
                    sell_reasons.append(f"Quality business intact (Screener {fund_sc:.0f}/100) — avoid selling low")
                if strong_ai_rebound and not any("AI sees" in r for r in sell_reasons):
                    sell_reasons.append(f"AI rebound edge +{ai_edge:.1f}% ({ai_prob:.1f}% +5% bounce prob)")
                if not sell_reasons:
                    sell_reasons.append(f"Extended drawdown ({net_chg:.1f}%) — wait for relief rally toward 20 EMA")

                if weak_results:
                    plan_note = f"Don't sell the bottom! Sell on relief bounce near ₹{bounce_target:,.0f} (+{((bounce_target/price)-1)*100:.0f}%); Hard exit only if < ₹{hard_floor:,.0f}."
                else:
                    plan_note = f"Quality stock near support — hold for recovery to ₹{round(max(ema50, bounce_target), 1):,.0f}; Hard SL ₹{hard_floor:,.0f}."

        # Case D: Healthy Winners / Consolidating Holds
        else:
            sell_action = "RIDE WINNER"
            action_rank = 5
            sell_urgency = round(max(5.0, 45.0 - chart_sc * 0.35), 0)
            sell_reasons.append(f"Constructive trend ({setup}, Chart {chart_sc:.0f}) & Quality {fund_sc:.0f}")
            if ai_prob is not None:
                sell_reasons.append(f"AI +5% swing probability: {ai_prob:.1f}% ({ai_edge:+.1f}% edge)")
            plan_note = f"Keep riding — Trail SL ₹{(x.get('stop_loss') or hard_floor):,.0f}."

        capital_freed = round(cur_val * (suggested_trim_pct / 100.0), 0)
        tax_loss_harvest = round(abs(pnl) * (suggested_trim_pct / 100.0), 0) if pnl < 0 else 0.0

        # Marry Live News & Broker Sentiment onto each holding!
        bz = buzz_map.get(sym)
        news_sent_score = bz["sentiment_score"] if bz else None
        news_sent_label = bz["sentiment_label"] if bz else None
        news_catalysts = bz["catalysts"] if bz else []
        news_risk_flag = bool(bz.get("has_risk_flag")) if bz else False
        top_headline = bz["headlines"][0]["title"] if (bz and bz.get("headlines")) else None
        if news_risk_flag:
            sell_urgency = min(100.0, sell_urgency + 12.0)
            sell_reasons.insert(0, f"News Risk Alert: {', '.join(news_catalysts[:2])}")
        elif bz and news_sent_score is not None and news_sent_score >= 66 and news_catalysts:
            sell_reasons.append(f"Live Catalyst: {', '.join(news_catalysts[:2])}")

        analyzed_rows.append(
            {
                "symbol": sym,
                "instrument": x["instrument"],
                "company_name": x.get("company_name", sym),
                "sector": sector,
                "is_overweight_sector": is_overweight,
                "qty": x["qty"],
                "avg_cost": x["avg_cost"],
                "live_price": price,
                "cur_val": round(cur_val, 0),
                "pnl": round(pnl, 0),
                "net_chg_pct": net_chg,
                "chart_score": chart_sc,
                "fundamental_score": fund_sc,
                "setup_type": setup,
                "rsi14": rsi14,
                "rsi5": rsi5,
                "dist_52w_low_pct": dist_52w_low,
                "macd_turning_up": macd_up,
                "earnings_growth_pct": pat_g,
                "roe_pct": x.get("roe_pct"),
                "ai_rebound_prob_pct": ai_prob,
                "ai_edge_pct": ai_edge,
                "bottom_score": bottom_score,
                "near_bottom": near_bottom,
                "sell_action": sell_action,
                "action_rank": action_rank,
                "sell_urgency": sell_urgency,
                "suggested_trim_pct": suggested_trim_pct,
                "capital_freed": capital_freed,
                "tax_loss_harvest": tax_loss_harvest,
                "bounce_target": bounce_target,
                "hard_floor": hard_floor,
                "news_sentiment_score": news_sent_score,
                "news_sentiment_label": news_sent_label,
                "news_catalysts": news_catalysts,
                "news_risk_flag": news_risk_flag,
                "top_headline": top_headline,
                "reasons": sell_reasons[:3],
                "plan_note": plan_note,
            }
        )

    analyzed_rows.sort(key=lambda r: (r["action_rank"], -r["sell_urgency"], -r["cur_val"]))

    exit_now = [r for r in analyzed_rows if r["sell_action"] == "EXIT / ROTATE"]
    book_partial = [r for r in analyzed_rows if r["sell_action"] == "BOOK PARTIAL"]
    hold_bounce = [r for r in analyzed_rows if r["sell_action"] == "HOLD FOR BOUNCE"]
    clean_dust = [r for r in analyzed_rows if r["sell_action"] == "CLEAN DUST"]
    ride = [r for r in analyzed_rows if r["sell_action"] == "RIDE WINNER"]

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "ml_linked": len(ml_scores) > 0,
        "ml_scored_count": len(ml_scores),
        "summary": {
            "exit_now_count": len(exit_now),
            "exit_now_capital": round(sum(r["capital_freed"] for r in exit_now), 0),
            "exit_now_tax_loss": round(sum(r["tax_loss_harvest"] for r in exit_now), 0),
            "book_partial_count": len(book_partial),
            "book_partial_capital": round(sum(r["capital_freed"] for r in book_partial), 0),
            "hold_bounce_count": len(hold_bounce),
            "hold_bounce_capital": round(sum(r["cur_val"] for r in hold_bounce), 0),
            "clean_dust_count": len(clean_dust),
            "clean_dust_capital": round(sum(r["capital_freed"] for r in clean_dust), 0),
            "ride_winner_count": len(ride),
            "total_freed_capital": round(
                sum(r["capital_freed"] for r in exit_now + book_partial + clean_dust), 0
            ),
        },
        "items": analyzed_rows,
    }

    save_portfolio_state(SELL_CACHE_KEY, result)
    return result
