import logging
import math
from typing import Any, Optional

import yfinance as yf

from .cache import get_cached_fundamental, set_cached_fundamental

logger = logging.getLogger(__name__)


def _safe_num(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except Exception:
        return None


def _is_financial_sector(sector: str, industry: str) -> bool:
    s = f"{sector} {industry}".lower()
    keywords = ("bank", "financial", "insurance", "nbfc", "credit", "capital markets", "housing finance")
    return any(k in s for k in keywords)


def _extract_quarterly_results(ticker: yf.Ticker) -> list[dict[str, Any]]:
    """Extract last 4 quarters Revenue & Net Income (in ₹ Cr) from yfinance quarterly income statement."""
    quarters: list[dict[str, Any]] = []
    try:
        q_stmt = ticker.quarterly_income_stmt
        if q_stmt is None or q_stmt.empty:
            return quarters

        rev_row = None
        for key in ("Total Revenue", "Operating Revenue", "Revenue"):
            if key in q_stmt.index:
                rev_row = q_stmt.loc[key]
                break

        ni_row = None
        for key in ("Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"):
            if key in q_stmt.index:
                ni_row = q_stmt.loc[key]
                break

        cols = list(q_stmt.columns)[:4]
        for col in reversed(cols):
            period_label = col.strftime("%b %Y") if hasattr(col, "strftime") else str(col)[:10]
            rev_val = _safe_num(rev_row[col]) if rev_row is not None and col in rev_row else None
            ni_val = _safe_num(ni_row[col]) if ni_row is not None and col in ni_row else None
            rev_cr = round(rev_val / 1e7, 1) if rev_val is not None else None
            ni_cr = round(ni_val / 1e7, 1) if ni_val is not None else None
            margin_pct = (
                round((ni_val / rev_val) * 100.0, 1)
                if (rev_val is not None and ni_val is not None and rev_val > 0)
                else None
            )
            quarters.append(
                {
                    "period": period_label,
                    "revenue_cr": rev_cr,
                    "net_profit_cr": ni_cr,
                    "net_margin_pct": margin_pct,
                }
            )
    except Exception as exc:
        logger.debug("Could not extract quarterly income statement: %s", exc)
    return quarters


def fetch_and_score_fundamentals(
    symbol: str,
    index_tier: str = "NIFTY 500",
    fallback_name: str = "",
    fallback_industry: str = "",
    use_cache: bool = True,
) -> dict[str, Any]:
    """
    Fetch company results & reputation metrics from Yahoo Finance (cached 24h)
    and compute a 0-100 Fundamental & Reputation Score.
    """
    if use_cache:
        cached = get_cached_fundamental(symbol)
        if cached:
            # Ensure index_tier stays accurate
            if cached.get("index_tier") != index_tier:
                cached["index_tier"] = index_tier
            return cached

    yf_sym = f"{symbol}.NS"
    info: dict[str, Any] = {}
    quarters: list[dict[str, Any]] = []
    try:
        tk = yf.Ticker(yf_sym)
        info = tk.info or {}
        quarters = _extract_quarterly_results(tk)
    except Exception as exc:
        logger.warning("Failed fetching fundamentals for %s: %s", symbol, exc)

    company_name = info.get("longName") or info.get("shortName") or fallback_name or symbol
    sector = info.get("sector") or fallback_industry or "Diversified"
    industry = info.get("industry") or fallback_industry or sector
    is_fin = _is_financial_sector(sector, industry)

    market_cap = _safe_num(info.get("marketCap"))
    market_cap_cr = round(market_cap / 1e7, 0) if market_cap else None

    revenue_growth = _safe_num(info.get("revenueGrowth"))
    earnings_growth = _safe_num(info.get("earningsGrowth"))
    earnings_q_growth = _safe_num(info.get("earningsQuarterlyGrowth"))
    # Prefer quarterly earnings growth if available
    eff_earnings_growth = earnings_q_growth if earnings_q_growth is not None else earnings_growth

    profit_margin = _safe_num(info.get("profitMargins"))
    operating_margin = _safe_num(info.get("operatingMargins"))
    roe = _safe_num(info.get("returnOnEquity"))
    roa = _safe_num(info.get("returnOnAssets"))
    debt_to_equity = _safe_num(info.get("debtToEquity"))  # Yahoo reports as percentage (e.g. 45.2 means 0.45x)
    de_ratio = round(debt_to_equity / 100.0, 2) if debt_to_equity is not None else None
    free_cashflow = _safe_num(info.get("freeCashflow"))
    operating_cashflow = _safe_num(info.get("operatingCashflow"))

    trailing_pe = _safe_num(info.get("trailingPE"))
    forward_pe = _safe_num(info.get("forwardPE"))
    price_to_book = _safe_num(info.get("priceToBook"))
    dividend_yield = _safe_num(info.get("dividendYield"))
    # Normalize yfinance dividendYield (sometimes 0.015 or 1.5 depending on version)
    if dividend_yield is not None and dividend_yield < 0.25:
        div_yield_pct = round(dividend_yield * 100.0, 2)
    elif dividend_yield is not None:
        div_yield_pct = round(dividend_yield, 2)
    else:
        div_yield_pct = None

    inst_held = _safe_num(info.get("heldPercentInstitutions"))
    insider_held = _safe_num(info.get("heldPercentInsiders"))
    rec_mean = _safe_num(info.get("recommendationMean"))  # 1=Strong Buy, 2=Buy, 3=Hold, 4=Sell
    rec_key = (info.get("recommendationKey") or "").replace("_", " ").title()
    analyst_count = int(info.get("numberOfAnalystOpinions") or 0)
    target_mean_price = _safe_num(info.get("targetMeanPrice"))

    # --- 1. QUARTERLY RESULTS & GROWTH SCORE (0 - 40) ---
    results_score = 0.0
    checklist: list[dict[str, Any]] = []

    # Revenue Growth (0 - 13)
    if revenue_growth is not None:
        rg_pct = round(revenue_growth * 100.0, 1)
        if rg_pct >= 15:
            results_score += 13
            rg_st = "pass"
        elif rg_pct >= 8:
            results_score += 10
            rg_st = "pass"
        elif rg_pct >= 2:
            results_score += 6.5
            rg_st = "warn"
        elif rg_pct >= -3:
            results_score += 3
            rg_st = "warn"
        else:
            rg_st = "fail"
        checklist.append({"label": "Revenue Growth (YoY)", "status": rg_st, "detail": f"{rg_pct:+.1f}% YoY"})
    else:
        results_score += 6.5  # Neutral when Yahoo omits field
        rg_pct = None

    # Earnings / Profit Growth (0 - 15)
    if eff_earnings_growth is not None:
        eg_pct = round(eff_earnings_growth * 100.0, 1)
        if eg_pct >= 20:
            results_score += 15
            eg_st = "pass"
        elif eg_pct >= 10:
            results_score += 12
            eg_st = "pass"
        elif eg_pct >= 2:
            results_score += 8
            eg_st = "warn"
        elif eg_pct >= -8:
            results_score += 3.5
            eg_st = "warn"
        else:
            eg_st = "fail"
        checklist.append({"label": "Quarterly Profit Growth", "status": eg_st, "detail": f"{eg_pct:+.1f}% YoY"})
    else:
        # Check quarterly profit trend if available
        valid_q_profits = [q["net_profit_cr"] for q in quarters if q.get("net_profit_cr") is not None]
        if len(valid_q_profits) >= 2 and valid_q_profits[-1] > 0:
            if valid_q_profits[-1] > valid_q_profits[0]:
                results_score += 11
            else:
                results_score += 7
        else:
            results_score += 7
        eg_pct = None

    # Profit Margins (0 - 12)
    pm_pct = round(profit_margin * 100.0, 1) if profit_margin is not None else None
    om_pct = round(operating_margin * 100.0, 1) if operating_margin is not None else None
    if pm_pct is not None:
        if pm_pct >= 15:
            results_score += 12
            pm_st = "pass"
        elif pm_pct >= 8:
            results_score += 9
            pm_st = "pass"
        elif pm_pct >= 3:
            results_score += 5.5
            pm_st = "warn"
        elif pm_pct > 0:
            results_score += 2.5
            pm_st = "warn"
        else:
            pm_st = "fail"
        checklist.append(
            {
                "label": "Profitability & Margins",
                "status": pm_st,
                "detail": f"Net Margin {pm_pct:.1f}%" + (f" · Operating {om_pct:.1f}%" if om_pct is not None else ""),
            }
        )
    else:
        results_score += 6

    # --- 2. FINANCIAL STRENGTH & EFFICIENCY SCORE (0 - 25) ---
    strength_score = 0.0
    roe_pct = round(roe * 100.0, 1) if roe is not None else None
    if roe_pct is not None:
        if roe_pct >= 18:
            strength_score += 13
            roe_st = "pass"
        elif roe_pct >= 12:
            strength_score += 10
            roe_st = "pass"
        elif roe_pct >= 7:
            strength_score += 6
            roe_st = "warn"
        elif roe_pct > 0:
            strength_score += 2.5
            roe_st = "warn"
        else:
            roe_st = "fail"
        checklist.append({"label": "Return on Equity (ROE)", "status": roe_st, "detail": f"ROE {roe_pct:.1f}%"})
    else:
        strength_score += 6.5

    if is_fin:
        # For Banks/NBFCs, judge ROA & profitability consistency instead of Debt/Equity
        roa_pct = round(roa * 100.0, 2) if roa is not None else None
        if roa_pct is not None:
            if roa_pct >= 1.4:
                strength_score += 12
                fin_st = "pass"
            elif roa_pct >= 0.9:
                strength_score += 9
                fin_st = "pass"
            elif roa_pct >= 0.5:
                strength_score += 5
                fin_st = "warn"
            else:
                fin_st = "fail"
            checklist.append({"label": "Bank/NBFC Asset Quality (ROA)", "status": fin_st, "detail": f"ROA {roa_pct:.2f}%"})
        else:
            strength_score += 8
    else:
        # Non-financials: Debt/Equity (0 - 8) + Cash flow (0 - 4)
        if de_ratio is not None:
            if de_ratio <= 0.35:
                strength_score += 8
                de_st = "pass"
            elif de_ratio <= 0.85:
                strength_score += 6
                de_st = "pass"
            elif de_ratio <= 1.5:
                strength_score += 3
                de_st = "warn"
            else:
                de_st = "fail"
            checklist.append({"label": "Balance Sheet Leverage", "status": de_st, "detail": f"Debt / Equity {de_ratio:.2f}x"})
        else:
            strength_score += 4.5

        if (free_cashflow is not None and free_cashflow > 0) or (operating_cashflow is not None and operating_cashflow > 0):
            strength_score += 4
        elif free_cashflow is None and operating_cashflow is None:
            strength_score += 2

    # --- 3. COMPANY REPUTATION & MARKET PEDIGREE SCORE (0 - 25) ---
    reputation_score = 0.0

    # Index Pedigree (0 - 8)
    tier_points = {"NIFTY 50": 8.0, "NIFTY 100": 6.8, "NIFTY 200": 5.5, "NIFTY 500": 4.0}
    reputation_score += tier_points.get(index_tier, 4.0)

    # Market Cap Scale (0 - 7)
    cap_category = "Mid/Small Cap"
    if market_cap_cr is not None:
        if market_cap_cr >= 100000:
            reputation_score += 7
            cap_category = "Mega Cap Blue-Chip"
        elif market_cap_cr >= 35000:
            reputation_score += 6
            cap_category = "Large Cap Leader"
        elif market_cap_cr >= 12000:
            reputation_score += 4.5
            cap_category = "Established Mid Cap"
        elif market_cap_cr >= 5000:
            reputation_score += 3
            cap_category = "Emerging Mid Cap"
        else:
            reputation_score += 1.5
            cap_category = "Small Cap"
    else:
        reputation_score += 3.5

    # Analyst Consensus & Coverage (0 - 6)
    if rec_mean is not None and analyst_count >= 5:
        if rec_mean <= 1.9:
            reputation_score += 6
            an_st = "pass"
        elif rec_mean <= 2.4:
            reputation_score += 4.8
            an_st = "pass"
        elif rec_mean <= 3.0:
            reputation_score += 3
            an_st = "warn"
        else:
            reputation_score += 1
            an_st = "fail"
        checklist.append(
            {
                "label": "Institutional & Analyst Consensus",
                "status": an_st,
                "detail": f"{rec_key or 'Rated'} ({analyst_count} analysts)",
            }
        )
    else:
        reputation_score += 3

    # Institutional + Promoter Trust & Dividend Track Record (0 - 4)
    total_strong_hands = (inst_held or 0.0) + (insider_held or 0.0)
    if total_strong_hands >= 0.55:
        reputation_score += 2.5
    elif total_strong_hands >= 0.35:
        reputation_score += 1.5
    else:
        reputation_score += 1.0

    if div_yield_pct is not None and div_yield_pct >= 0.4:
        reputation_score += 1.5
    else:
        reputation_score += 0.5

    checklist.append(
        {
            "label": "Company Reputation & Scale",
            "status": "pass" if (market_cap_cr or 0) >= 25000 or index_tier in ("NIFTY 50", "NIFTY 100") else "warn",
            "detail": f"{index_tier} · {cap_category}" + (f" (₹{market_cap_cr:,.0f} Cr)" if market_cap_cr else ""),
        }
    )

    # --- 4. VALUATION SANITY SCORE (0 - 10) ---
    valuation_score = 5.0
    if trailing_pe is not None and trailing_pe > 0:
        if 8 <= trailing_pe <= 32:
            valuation_score = 8.0
        elif 32 < trailing_pe <= 55:
            valuation_score = 6.0
        elif trailing_pe < 8:
            valuation_score = 6.5
        elif trailing_pe <= 85:
            valuation_score = 4.0
        else:
            valuation_score = 2.0
        # Earnings expansion bonus if Forward PE < Trailing PE
        if forward_pe is not None and 0 < forward_pe < trailing_pe * 0.92:
            valuation_score = min(10.0, valuation_score + 2.0)
    elif trailing_pe is not None and trailing_pe < 0:
        valuation_score = 1.0

    fundamental_score = round(min(100.0, results_score + strength_score + reputation_score + valuation_score), 1)

    # Reputation badge
    if fundamental_score >= 78 and (market_cap_cr or 0) >= 35000:
        reputation_tier = "Blue-Chip Leader"
    elif fundamental_score >= 70:
        reputation_tier = "High Quality"
    elif fundamental_score >= 55:
        reputation_tier = "Solid Fundamental"
    else:
        reputation_tier = "Mixed Results"

    data = {
        "symbol": symbol,
        "company_name": company_name,
        "sector": sector,
        "industry": industry,
        "index_tier": index_tier,
        "cap_category": cap_category,
        "reputation_tier": reputation_tier,
        "market_cap_cr": market_cap_cr,
        "revenue_growth_pct": rg_pct,
        "earnings_growth_pct": eg_pct,
        "profit_margin_pct": pm_pct,
        "operating_margin_pct": om_pct,
        "roe_pct": roe_pct,
        "debt_to_equity": de_ratio,
        "trailing_pe": round(trailing_pe, 1) if trailing_pe is not None else None,
        "forward_pe": round(forward_pe, 1) if forward_pe is not None else None,
        "price_to_book": round(price_to_book, 2) if price_to_book is not None else None,
        "dividend_yield_pct": div_yield_pct,
        "inst_held_pct": round(inst_held * 100.0, 1) if inst_held is not None else None,
        "promoter_held_pct": round(insider_held * 100.0, 1) if insider_held is not None else None,
        "analyst_consensus": rec_key or "N/A",
        "analyst_count": analyst_count,
        "analyst_target_price": round(target_mean_price, 2) if target_mean_price is not None else None,
        "fundamental_score": fundamental_score,
        "sub_scores": {
            "results": round(results_score, 1),
            "strength": round(strength_score, 1),
            "reputation": round(reputation_score, 1),
            "valuation": round(valuation_score, 1),
        },
        "quarterly_results": quarters,
        "checklist": checklist,
        "summary": (info.get("longBusinessSummary") or "")[:360],
    }

    if info:
        set_cached_fundamental(symbol, data)

    return data
