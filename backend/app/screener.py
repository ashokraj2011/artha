import logging
import math
from datetime import date, datetime, timezone
from typing import Any, Optional

import pandas as pd
import yfinance as yf

from .cache import get_cached_fundamental, set_cached_fundamental

logger = logging.getLogger(__name__)


def _num(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except Exception:
        return None


def _to_cr(val: Optional[float], digits: int = 1) -> Optional[float]:
    if val is None:
        return None
    return round(val / 1e7, digits)


def _pick_row(df: pd.DataFrame, candidates: tuple[str, ...]) -> Optional[pd.Series]:
    if df is None or df.empty:
        return None
    for key in candidates:
        if key in df.index:
            return df.loc[key]
    return None


def _cell(series: Optional[pd.Series], col: Any) -> Optional[float]:
    if series is None or col not in series:
        return None
    return _num(series[col])


def _extract_quarterly(tk: yf.Ticker) -> list[dict[str, Any]]:
    rows_out: list[dict[str, Any]] = []
    try:
        q = tk.quarterly_income_stmt
        if q is None or q.empty:
            return rows_out

        rev_r = _pick_row(q, ("Total Revenue", "Operating Revenue", "Revenue"))
        ebitda_r = _pick_row(q, ("EBITDA", "Normalized EBITDA", "Operating Income", "Pretax Income"))
        ebit_r = _pick_row(q, ("EBIT", "Operating Income", "Pretax Income"))
        int_r = _pick_row(q, ("Interest Expense", "Interest Expense Non Operating"))
        tax_r = _pick_row(q, ("Tax Provision",))
        ni_r = _pick_row(q, ("Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"))
        eps_r = _pick_row(q, ("Diluted EPS", "Basic EPS"))

        # Keep up to 7 most recent quarters (chronological order oldest -> newest)
        cols = list(q.columns)[:7]
        cols_chrono = list(reversed(cols))

        raw_list: list[dict[str, Any]] = []
        for col in cols_chrono:
            period = col.strftime("%b %Y") if hasattr(col, "strftime") else str(col)[:10]
            rev = _cell(rev_r, col)
            op = _cell(ebitda_r, col)
            if op is None:
                op = _cell(ebit_r, col)
            interest = _cell(int_r, col)
            tax = _cell(tax_r, col)
            ni = _cell(ni_r, col)
            eps = _cell(eps_r, col)

            opm = round((op / rev) * 100.0, 1) if (op is not None and rev and rev > 0) else None
            npm = round((ni / rev) * 100.0, 1) if (ni is not None and rev and rev > 0) else None

            raw_list.append(
                {
                    "period": period,
                    "sales_cr": _to_cr(rev),
                    "op_profit_cr": _to_cr(op),
                    "opm_pct": opm,
                    "interest_cr": _to_cr(abs(interest)) if interest is not None else None,
                    "tax_cr": _to_cr(tax),
                    "net_profit_cr": _to_cr(ni),
                    "net_margin_pct": npm,
                    "eps": round(eps, 2) if eps is not None else None,
                    "sales_yoy_pct": None,
                    "profit_yoy_pct": None,
                }
            )

        # Compute YoY growth where 4 quarters prior exists
        for idx in range(len(raw_list)):
            if idx >= 4:
                prev_q = raw_list[idx - 4]
                curr_q = raw_list[idx]
                if prev_q["sales_cr"] and prev_q["sales_cr"] > 0 and curr_q["sales_cr"] is not None:
                    curr_q["sales_yoy_pct"] = round(
                        ((curr_q["sales_cr"] - prev_q["sales_cr"]) / abs(prev_q["sales_cr"])) * 100.0, 1
                    )
                if prev_q["net_profit_cr"] and prev_q["net_profit_cr"] > 0 and curr_q["net_profit_cr"] is not None:
                    curr_q["profit_yoy_pct"] = round(
                        ((curr_q["net_profit_cr"] - prev_q["net_profit_cr"]) / abs(prev_q["net_profit_cr"])) * 100.0, 1
                    )

        rows_out = raw_list
    except Exception as exc:
        logger.debug("Quarterly extraction failed: %s", exc)
    return rows_out


def _extract_annual_pl(tk: yf.Ticker) -> tuple[list[dict[str, Any]], dict[str, Optional[float]]]:
    annual: list[dict[str, Any]] = []
    growth: dict[str, Optional[float]] = {
        "sales_cagr_pct": None,
        "profit_cagr_pct": None,
        "avg_opm_pct": None,
        "years": None,
    }
    try:
        inc = tk.income_stmt
        if inc is None or inc.empty:
            return annual, growth

        rev_r = _pick_row(inc, ("Total Revenue", "Operating Revenue", "Revenue"))
        ebitda_r = _pick_row(inc, ("EBITDA", "Normalized EBITDA", "Operating Income", "Pretax Income"))
        ebit_r = _pick_row(inc, ("EBIT", "Operating Income", "Pretax Income"))
        int_r = _pick_row(inc, ("Interest Expense", "Interest Expense Non Operating"))
        ni_r = _pick_row(inc, ("Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"))
        eps_r = _pick_row(inc, ("Diluted EPS", "Basic EPS"))

        cols = list(reversed(list(inc.columns)[:5]))
        opms: list[float] = []
        for col in cols:
            yr = f"FY{col.strftime('%y')}" if hasattr(col, "strftime") else str(col)[:4]
            period = col.strftime("%b %Y") if hasattr(col, "strftime") else str(col)[:10]
            rev = _cell(rev_r, col)
            op = _cell(ebitda_r, col)
            if op is None:
                op = _cell(ebit_r, col)
            ebit = _cell(ebit_r, col)
            interest = _cell(int_r, col)
            ni = _cell(ni_r, col)
            eps = _cell(eps_r, col)

            if rev is None and ni is None:
                continue

            opm = round((op / rev) * 100.0, 1) if (op is not None and rev and rev > 0) else None
            if opm is not None:
                opms.append(opm)
            npm = round((ni / rev) * 100.0, 1) if (ni is not None and rev and rev > 0) else None

            annual.append(
                {
                    "fy": yr,
                    "period": period,
                    "sales_cr": _to_cr(rev),
                    "op_profit_cr": _to_cr(op),
                    "ebit_cr": _to_cr(ebit),
                    "opm_pct": opm,
                    "interest_cr": _to_cr(abs(interest)) if interest is not None else None,
                    "net_profit_cr": _to_cr(ni),
                    "net_margin_pct": npm,
                    "eps": round(eps, 2) if eps is not None else None,
                }
            )

        if len(annual) >= 2:
            n_years = len(annual) - 1
            growth["years"] = n_years
            s0, s1 = annual[0]["sales_cr"], annual[-1]["sales_cr"]
            if s0 and s1 and s0 > 0 and s1 > 0:
                growth["sales_cagr_pct"] = round((((s1 / s0) ** (1.0 / n_years)) - 1.0) * 100.0, 1)
            p0, p1 = annual[0]["net_profit_cr"], annual[-1]["net_profit_cr"]
            if p0 and p1 and p0 > 0 and p1 > 0:
                growth["profit_cagr_pct"] = round((((p1 / p0) ** (1.0 / n_years)) - 1.0) * 100.0, 1)
        if opms:
            growth["avg_opm_pct"] = round(sum(opms) / len(opms), 1)
    except Exception as exc:
        logger.debug("Annual P&L extraction failed: %s", exc)
    return annual, growth


def _extract_balance_sheet(tk: yf.Ticker) -> tuple[list[dict[str, Any]], Optional[float]]:
    bs_rows: list[dict[str, Any]] = []
    capital_employed_cr: Optional[float] = None
    try:
        bs = tk.balance_sheet
        if bs is None or bs.empty:
            return bs_rows, capital_employed_cr

        eq_r = _pick_row(bs, ("Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"))
        debt_r = _pick_row(bs, ("Total Debt", "Long Term Debt And Capital Lease Obligation", "Long Term Debt"))
        assets_r = _pick_row(bs, ("Total Assets",))
        curr_liab_r = _pick_row(bs, ("Current Liabilities", "Total Current Liabilities"))
        cash_r = _pick_row(bs, ("Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"))

        cols = list(reversed(list(bs.columns)[:4]))
        for col in cols:
            period = col.strftime("%b %Y") if hasattr(col, "strftime") else str(col)[:10]
            eq = _cell(eq_r, col)
            debt = _cell(debt_r, col)
            assets = _cell(assets_r, col)
            curr_liab = _cell(curr_liab_r, col)
            cash = _cell(cash_r, col)
            if eq is None and assets is None:
                continue

            if assets is not None and curr_liab is not None and (assets - curr_liab) > 0:
                capital_employed_cr = _to_cr(assets - curr_liab)
            elif eq is not None:
                capital_employed_cr = _to_cr(eq + (debt or 0.0))

            bs_rows.append(
                {
                    "period": period,
                    "equity_cr": _to_cr(eq),
                    "borrowings_cr": _to_cr(debt),
                    "total_assets_cr": _to_cr(assets),
                    "cash_cr": _to_cr(cash),
                }
            )
    except Exception as exc:
        logger.debug("Balance sheet extraction failed: %s", exc)
    return bs_rows, capital_employed_cr


def _extract_cashflow(tk: yf.Ticker) -> list[dict[str, Any]]:
    cf_rows: list[dict[str, Any]] = []
    try:
        cf = tk.cashflow
        if cf is None or cf.empty:
            return cf_rows

        cfo_r = _pick_row(cf, ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"))
        cfi_r = _pick_row(cf, ("Investing Cash Flow", "Cash Flow From Continuing Investing Activities"))
        cff_r = _pick_row(cf, ("Financing Cash Flow", "Cash Flow From Continuing Financing Activities"))
        fcf_r = _pick_row(cf, ("Free Cash Flow",))

        cols = list(reversed(list(cf.columns)[:4]))
        for col in cols:
            period = col.strftime("%b %Y") if hasattr(col, "strftime") else str(col)[:10]
            cfo = _cell(cfo_r, col)
            cfi = _cell(cfi_r, col)
            cff = _cell(cff_r, col)
            fcf = _cell(fcf_r, col)
            if cfo is None and fcf is None:
                continue
            cf_rows.append(
                {
                    "period": period,
                    "cfo_cr": _to_cr(cfo),
                    "cfi_cr": _to_cr(cfi),
                    "cff_cr": _to_cr(cff),
                    "fcf_cr": _to_cr(fcf),
                }
            )
    except Exception as exc:
        logger.debug("Cash flow extraction failed: %s", exc)
    return cf_rows


def _build_pros_and_cons(
    ratios: dict[str, Any],
    growth: dict[str, Optional[float]],
    fund: dict[str, Any],
    tech: dict[str, Any],
    is_fin: bool,
) -> tuple[list[str], list[str]]:
    pros: list[str] = []
    cons: list[str] = []

    de = fund.get("debt_to_equity")
    if not is_fin and de is not None:
        if de <= 0.2:
            pros.append(f"Company is almost debt-free (Debt / Equity {de:.2f}x)")
        elif de > 1.2:
            cons.append(f"Elevated balance sheet leverage (Debt / Equity {de:.2f}x)")

    roce = ratios.get("roce_pct")
    roe = fund.get("roe_pct")
    if roce is not None and roce >= 18:
        pros.append(f"Strong capital efficiency with ROCE of {roce:.1f}%")
    if roe is not None:
        if roe >= 16:
            pros.append(f"Healthy Return on Equity (ROE) of {roe:.1f}%")
        elif roe < 8:
            cons.append(f"Low Return on Equity (ROE) of {roe:.1f}%")

    eg = fund.get("earnings_growth_pct")
    rg = fund.get("revenue_growth_pct")
    if eg is not None:
        if eg >= 18:
            pros.append(f"Strong latest quarterly profit growth of +{eg:.1f}% YoY")
        elif eg < -5:
            cons.append(f"Latest quarterly earnings contracted ({eg:.1f}% YoY)")

    if rg is not None:
        if rg >= 15:
            pros.append(f"Healthy top-line sales growth of +{rg:.1f}% YoY")
        elif rg < 3:
            cons.append(f"Sluggish recent revenue growth ({rg:+.1f}% YoY)")

    if growth.get("profit_cagr_pct") is not None and growth["profit_cagr_pct"] >= 18:
        pros.append(
            f"Consistent {growth['years']}Y compounded profit growth of +{growth['profit_cagr_pct']:.1f}% CAGR"
        )

    cfo_pat = ratios.get("cfo_to_pat_pct")
    if not is_fin and cfo_pat is not None:
        if cfo_pat >= 85:
            pros.append(f"High earnings cash conversion (CFO / Net Profit at {cfo_pat:.0f}%)")
        elif cfo_pat < 40:
            cons.append(f"Weak operating cash conversion (CFO / Net Profit at {cfo_pat:.0f}%)")

    pe = fund.get("trailing_pe")
    pb = fund.get("price_to_book")
    if pe is not None:
        if pe > 65:
            cons.append(f"Rich valuation — stock trades at {pe:.1f}x trailing earnings")
        elif 8 <= pe <= 22:
            pros.append(f"Reasonable valuation at {pe:.1f}x P/E")
    if pb is not None and pb > 10:
        cons.append(f"Stock is trading at {pb:.1f} times its book value")

    if tech["price"] > tech["ema20"] > tech["ema50"] > tech["ema200"]:
        pros.append("Clean Stage-2 technical uptrend (Price > 20 > 50 > 200 EMA)")
    elif tech["price"] < tech["ema200"]:
        cons.append("Trading below long-term 200 EMA trend line")

    if tech["atr_pct"] >= 3.8:
        cons.append(f"Higher short-term volatility (Daily ATR {tech['atr_pct']:.1f}%) — size carefully")

    if fund.get("analyst_count", 0) >= 8 and fund.get("analyst_consensus") in ("Strong Buy", "Buy"):
        pros.append(f"Strong institutional backing ({fund['analyst_consensus']} from {fund['analyst_count']} analysts)")

    if not pros:
        pros.append("Established NSE-listed company with liquid daily trading volume")
    if not cons:
        cons.append("No major red flags detected in latest automated fundamental & technical checks")

    return pros[:6], cons[:5]


def _extract_catalysts_and_news(tk: yf.Ticker) -> dict[str, Any]:
    """Extract upcoming earnings date (gap-risk warning), ex-dividend date, and top 5 news headlines."""
    next_earnings_str: Optional[str] = None
    days_to_earnings: Optional[int] = None
    earnings_warning: Optional[str] = None
    ex_div_str: Optional[str] = None

    today = date.today()
    try:
        cal = tk.calendar
        if isinstance(cal, dict):
            ed = cal.get("Earnings Date")
            if isinstance(ed, (list, tuple)) and ed:
                dt_obj = ed[0]
                if isinstance(dt_obj, datetime):
                    dt_obj = dt_obj.date()
                if isinstance(dt_obj, date):
                    next_earnings_str = dt_obj.strftime("%d %b %Y")
                    diff = (dt_obj - today).days
                    days_to_earnings = diff
                    if 0 <= diff <= 14:
                        earnings_warning = f"Quarterly results in {diff} day{'s' if diff != 1 else ''} ({next_earnings_str}) — high earnings gap risk!"
                    elif 15 <= diff <= 25:
                        earnings_warning = f"Results upcoming in {diff} days ({next_earnings_str}) — falls inside 20-day swing window."

            exd = cal.get("Ex-Dividend Date")
            if isinstance(exd, datetime):
                exd = exd.date()
            if isinstance(exd, date):
                ex_div_str = exd.strftime("%d %b %Y")
    except Exception as exc:
        logger.debug("Calendar extraction failed: %s", exc)

    news_items: list[dict[str, Any]] = []
    try:
        raw_news = tk.news or []
        for entry in raw_news[:5]:
            c = entry.get("content") if isinstance(entry, dict) else None
            if not isinstance(c, dict):
                continue
            title = (c.get("title") or "").strip()
            if not title:
                continue
            provider = ""
            if isinstance(c.get("provider"), dict):
                provider = c["provider"].get("displayName") or ""
            url = ""
            if isinstance(c.get("canonicalUrl"), dict):
                url = c["canonicalUrl"].get("url") or ""
            elif isinstance(c.get("clickThroughUrl"), dict):
                url = c["clickThroughUrl"].get("url") or ""
            elif c.get("previewUrl"):
                url = str(c["previewUrl"])
            pub = (c.get("pubDate") or c.get("displayTime") or "")[:10]
            news_items.append(
                {
                    "title": title,
                    "publisher": provider or "Market News",
                    "published_at": pub,
                    "url": url,
                }
            )
    except Exception as exc:
        logger.debug("News extraction failed: %s", exc)

    return {
        "next_earnings_date": next_earnings_str,
        "days_to_earnings": days_to_earnings,
        "earnings_warning": earnings_warning,
        "ex_dividend_date": ex_div_str,
        "news": news_items,
    }


def fetch_screener_profile(
    symbol: str,
    fund: dict[str, Any],
    tech: dict[str, Any],
) -> dict[str, Any]:
    """
    Build a Screener.in-style deep company dossier (Key Ratios, ROCE, Pros & Cons,
    Quarterly Results with OPM/EPS/YoY, Annual P&L + CAGRs, Balance Sheet, Cash Flows,
    Shareholding Pattern, Earnings Calendar & Latest News) cached in SQLite.
    """
    cache_key = f"SCREENER_V2::{symbol}"
    cached = get_cached_fundamental(cache_key, ttl_seconds=21600)  # 6h TTL for fresh news/earnings

    if cached:
        is_fin = any(
            k in f"{fund.get('sector','')} {fund.get('industry','')}".lower()
            for k in ("bank", "financial", "insurance", "nbfc")
        )
        pros, cons = _build_pros_and_cons(cached["ratios"], cached["growth"], fund, tech, is_fin)
        return {**cached, "pros": pros, "cons": cons}

    yf_sym = f"{symbol}.NS"
    tk = yf.Ticker(yf_sym)
    info = {}
    try:
        info = tk.info or {}
    except Exception:
        pass

    quarterly = _extract_quarterly(tk)
    annual_pl, growth = _extract_annual_pl(tk)
    balance_sheet, cap_emp_cr = _extract_balance_sheet(tk)
    cashflow = _extract_cashflow(tk)
    catalysts = _extract_catalysts_and_news(tk)

    # Compute ROCE (%) = latest Annual EBIT / Capital Employed
    roce_pct: Optional[float] = None
    if annual_pl and cap_emp_cr and cap_emp_cr > 0:
        latest_ebit = annual_pl[-1].get("ebit_cr") or annual_pl[-1].get("op_profit_cr")
        if latest_ebit is not None:
            roce_pct = round((latest_ebit / cap_emp_cr) * 100.0, 1)

    # Compute CFO / Net Profit conversion ratio
    cfo_to_pat_pct: Optional[float] = None
    if cashflow and annual_pl:
        latest_cfo = cashflow[-1].get("cfo_cr")
        latest_pat = annual_pl[-1].get("net_profit_cr")
        if latest_cfo is not None and latest_pat and latest_pat > 0:
            cfo_to_pat_pct = round((latest_cfo / latest_pat) * 100.0, 0)

    promoter_pct = fund.get("promoter_held_pct")
    inst_pct = fund.get("inst_held_pct")
    public_pct: Optional[float] = None
    if promoter_pct is not None or inst_pct is not None:
        public_pct = round(max(0.0, 100.0 - (promoter_pct or 0.0) - (inst_pct or 0.0)), 1)

    raw_ebitda_m = _num(info.get("ebitdaMargins"))
    ebitda_m_pct = round(raw_ebitda_m * 100.0, 1) if (raw_ebitda_m is not None and raw_ebitda_m > 0) else None
    raw_peg = _num(info.get("pegRatio"))

    ratios = {
        "market_cap_cr": fund.get("market_cap_cr"),
        "stock_pe": fund.get("trailing_pe"),
        "forward_pe": fund.get("forward_pe"),
        "peg_ratio": round(raw_peg, 2) if raw_peg is not None else None,
        "book_value": round(_num(info.get("bookValue")), 1) if _num(info.get("bookValue")) is not None else None,
        "price_to_book": fund.get("price_to_book"),
        "dividend_yield_pct": fund.get("dividend_yield_pct"),
        "roce_pct": roce_pct,
        "roe_pct": fund.get("roe_pct"),
        "eps_ttm": round(_num(info.get("trailingEps")), 2) if _num(info.get("trailingEps")) is not None else None,
        "forward_eps": round(_num(info.get("forwardEps")), 2) if _num(info.get("forwardEps")) is not None else None,
        "debt_to_equity": fund.get("debt_to_equity"),
        "total_debt_cr": _to_cr(_num(info.get("totalDebt"))),
        "total_cash_cr": _to_cr(_num(info.get("totalCash"))),
        "current_ratio": round(_num(info.get("currentRatio")), 2) if _num(info.get("currentRatio")) is not None else None,
        "ebitda_margin_pct": ebitda_m_pct,
        "cfo_to_pat_pct": cfo_to_pat_pct,
    }

    shareholding = {
        "promoter_pct": promoter_pct,
        "institutional_pct": inst_pct,
        "public_pct": public_pct,
    }

    payload = {
        "ratios": ratios,
        "growth": growth,
        "shareholding": shareholding,
        "quarterly": quarterly,
        "annual_pl": annual_pl,
        "balance_sheet": balance_sheet,
        "cashflow": cashflow,
        "catalysts": catalysts,
        "screener_url": f"https://www.screener.in/company/{symbol}/consolidated/",
        "nse_url": f"https://www.nseindia.com/get-quotes/equity?symbol={symbol}",
    }

    set_cached_fundamental(cache_key, payload)

    is_fin = any(
        k in f"{fund.get('sector','')} {fund.get('industry','')}".lower()
        for k in ("bank", "financial", "insurance", "nbfc")
    )
    pros, cons = _build_pros_and_cons(ratios, growth, fund, tech, is_fin)
    return {**payload, "pros": pros, "cons": cons}
