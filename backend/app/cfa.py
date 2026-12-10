import logging
import math
from datetime import datetime, timezone
from typing import Any, Optional

import numpy as np
import pandas as pd
import yfinance as yf

from .cache import get_cached_fundamental, get_portfolio_state, save_portfolio_state, set_cached_fundamental
from .portfolio import get_portfolio_audit, get_portfolio_snapshot
from .scanner import _extract_symbol_df

logger = logging.getLogger(__name__)

INDIA_RF = 0.070  # India 10Y G-Sec yield (~7.0%)
INDIA_ERP = 0.055  # India Equity Risk Premium (~5.5%)
INDIA_TAX = 0.252  # Corporate tax rate (~25.2%)
TERMINAL_G = 0.055  # Long-term nominal India terminal growth (5.5%)
CFA_RISK_CACHE_KEY = "portfolio_cfa_risk_v1"
_FX_CACHE: dict[str, float] = {"INR": 1.0}
_FX_FALLBACK: dict[str, float] = {"USD": 86.0, "EUR": 93.0, "GBP": 109.0, "JPY": 0.58}


def _get_fx_to_inr(fin_ccy: Optional[str]) -> float:
    ccy = (fin_ccy or "INR").upper().strip()
    if ccy == "INR" or not ccy:
        return 1.0
    if ccy in _FX_CACHE:
        return _FX_CACHE[ccy]
    try:
        hist = yf.Ticker(f"{ccy}INR=X").history(period="5d")
        if hist is not None and not hist.empty and "Close" in hist.columns:
            rate = float(hist["Close"].dropna().iloc[-1])
            if rate > 0:
                _FX_CACHE[ccy] = rate
                return rate
    except Exception:
        pass
    rate = _FX_FALLBACK.get(ccy, 1.0)
    _FX_CACHE[ccy] = rate
    return rate


def _num(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except Exception:
        return None


def _pick(df: Optional[pd.DataFrame], keys: tuple[str, ...]) -> Optional[pd.Series]:
    if df is None or df.empty:
        return None
    for k in keys:
        if k in df.index:
            return df.loc[k]
    return None


def _at(s: Optional[pd.Series], idx: int) -> Optional[float]:
    if s is None or len(s) <= idx:
        return None
    return _num(s.iloc[idx])


def _is_financial(sector: str, industry: str) -> bool:
    s = f"{sector} {industry}".lower()
    return any(k in s for k in ("bank", "financial", "insurance", "nbfc", "credit", "capital markets", "housing finance"))


def compute_stock_cfa_analysis(
    symbol: str,
    price: float,
    fund: dict[str, Any],
) -> dict[str, Any]:
    """
    CFA Institutional Single-Stock Research Layer (cached 6h):
    - CAPM Cost of Equity (Ke) & WACC (India Rf=7%, ERP=5.5%)
    - Intrinsic Value & Margin of Safety:
        * Non-Financials: 2-Stage FCFF/FCF DCF
        * Banks/NBFCs: CFA Justified P/B (Residual Income) Model
    - Economic Value Added: ROIC vs WACC spread, EV/EBITDA, FCF Yield
    - Piotroski F-Score (0-9) with per-criterion audit
    - DuPont 3-Factor ROE Decomposition (Margin x Turnover x Leverage)
    - Sloan Accrual Ratio & Interest Coverage forensic checks
    """
    cache_key = f"CFA_V2::{symbol}"
    cached = get_cached_fundamental(cache_key, ttl_seconds=21600)
    if cached:
        # Refresh Margin of Safety with live price
        fv = cached.get("valuation", {}).get("intrinsic_value")
        if fv and price > 0:
            mos = round(((fv - price) / fv) * 100.0, 1)
            upside = round(((fv - price) / price) * 100.0, 1)
            cached["valuation"]["margin_of_safety_pct"] = mos
            cached["valuation"]["intrinsic_upside_pct"] = upside
            cached["valuation"]["verdict"] = (
                "Undervalued" if mos >= 12 else ("Fairly Valued" if mos >= -15 else "Rich Valuation")
            )
        return cached

    yf_sym = f"{symbol}.NS"
    tk = yf.Ticker(yf_sym)
    info: dict[str, Any] = {}
    inc = bs = cf = None
    try:
        info = tk.info or {}
        inc = tk.income_stmt
        bs = tk.balance_sheet
        cf = tk.cashflow
    except Exception as exc:
        logger.debug("CFA statement fetch error for %s: %s", symbol, exc)

    sector = fund.get("sector") or info.get("sector") or "Diversified"
    industry = fund.get("industry") or info.get("industry") or ""
    is_fin = _is_financial(sector, industry)

    # 1. CAPM Cost of Equity & WACC
    raw_beta = _num(info.get("beta"))
    beta = round(max(0.55, min(1.85, raw_beta if raw_beta is not None else 1.0)), 2)
    ke = INDIA_RF + beta * INDIA_ERP  # e.g., 7.0% + 1.0*5.5% = 12.5%

    # Currency normalization: Indian ADRs (e.g. INFY) report financial statements in USD while trading in INR
    trade_ccy = (info.get("currency") or "INR").upper()
    fin_ccy = (info.get("financialCurrency") or trade_ccy).upper()
    fx = _get_fx_to_inr(fin_ccy) if (trade_ccy == "INR" and fin_ccy != "INR") else 1.0

    def _fx(v: Optional[float]) -> Optional[float]:
        return (v * fx) if v is not None else None

    mcap = _num(info.get("marketCap")) or (price * (_num(info.get("sharesOutstanding")) or 0))
    total_debt = (_num(info.get("totalDebt")) or 0.0) * fx
    total_cash = (_num(info.get("totalCash")) or 0.0) * fx
    ev = (mcap + total_debt - total_cash) if mcap else _num(info.get("enterpriseValue"))

    # Latest annual statement series (column 0 = most recent FY, column 1 = prior FY)
    rev_s = _pick(inc, ("Total Revenue", "Operating Revenue", "Revenue"))
    gp_s = _pick(inc, ("Gross Profit", "Operating Income", "EBITDA"))
    ebit_s = _pick(inc, ("EBIT", "Operating Income", "Pretax Income"))
    ebitda_s = _pick(inc, ("EBITDA", "Normalized EBITDA"))
    int_s = _pick(inc, ("Interest Expense", "Interest Expense Non Operating"))
    ni_s = _pick(inc, ("Net Income", "Net Income Common Stockholders", "Net Income Continuous Operations"))

    assets_s = _pick(bs, ("Total Assets",))
    eq_s = _pick(bs, ("Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"))
    debt_s = _pick(bs, ("Total Debt", "Long Term Debt And Capital Lease Obligation", "Long Term Debt"))
    curr_a_s = _pick(bs, ("Current Assets", "Total Current Assets"))
    curr_l_s = _pick(bs, ("Current Liabilities", "Total Current Liabilities"))
    shares_s = _pick(bs, ("Ordinary Shares Number", "Share Issued"))

    cfo_s = _pick(cf, ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"))
    fcf_s = _pick(cf, ("Free Cash Flow",))

    rev0, rev1 = _fx(_at(rev_s, 0)), _fx(_at(rev_s, 1))
    gp0, gp1 = _fx(_at(gp_s, 0)), _fx(_at(gp_s, 1))
    ebit0 = _fx(_at(ebit_s, 0))
    ebitda0 = _fx(_at(ebitda_s, 0))
    int0 = _fx(abs(_at(int_s, 0))) if _at(int_s, 0) is not None else None
    ni0, ni1 = _fx(_at(ni_s, 0)), _fx(_at(ni_s, 1))

    a0, a1 = _fx(_at(assets_s, 0)), _fx(_at(assets_s, 1))
    eq0 = _fx(_at(eq_s, 0))
    d0, d1 = _fx(_at(debt_s, 0)), _fx(_at(debt_s, 1))
    ca0, ca1 = _fx(_at(curr_a_s, 0)), _fx(_at(curr_a_s, 1))
    cl0, cl1 = _fx(_at(curr_l_s, 0)), _fx(_at(curr_l_s, 1))
    sh0, sh1 = _at(shares_s, 0), _at(shares_s, 1)
    cfo0 = _fx(_at(cfo_s, 0))
    fcf0 = _fx(_at(fcf_s, 0))

    # Cost of debt & WACC
    kd_pre = 0.085
    if int0 and total_debt > 0:
        est_kd = int0 / total_debt
        if 0.04 <= est_kd <= 0.14:
            kd_pre = est_kd
    kd_after = kd_pre * (1.0 - INDIA_TAX)
    if not is_fin and mcap and (mcap + total_debt) > 0:
        we = mcap / (mcap + total_debt)
        wd = total_debt / (mcap + total_debt)
        wacc = we * ke + wd * kd_after
    else:
        wacc = ke
    wacc = max(0.095, min(0.165, wacc))

    # 2. ROIC vs WACC Spread & Multiples
    roic_pct: Optional[float] = None
    roic_wacc_spread: Optional[float] = None
    if not is_fin and ebit0 is not None and eq0 is not None:
        invested_cap = eq0 + (d0 or total_debt) - total_cash
        if invested_cap > 0:
            nopat = ebit0 * (1.0 - INDIA_TAX)
            roic = nopat / invested_cap
            roic_pct = round(roic * 100.0, 1)
            roic_wacc_spread = round((roic - wacc) * 100.0, 1)
    elif is_fin and fund.get("roe_pct") is not None:
        # For banks/NBFCs, economic value creation is ROE - Cost of Equity (Ke)!
        roic_pct = float(fund["roe_pct"])
        roic_wacc_spread = round(roic_pct - (ke * 100.0), 1)

    ev_ebitda = round(ev / ebitda0, 1) if (not is_fin and ev and ebitda0 and ebitda0 > 0) else None
    fcf_yield_pct = round((fcf0 / mcap) * 100.0, 2) if (not is_fin and fcf0 is not None and mcap and mcap > 0) else None

    # 3. Intrinsic Value & Margin of Safety
    intrinsic_value: Optional[float] = None
    valuation_method = "2-Stage DCF (FCFF)"
    assumed_growth_pct: Optional[float] = None
    shares_est = (mcap / price) if (mcap and price > 0) else (sh0 or _num(info.get("sharesOutstanding")))

    if is_fin:
        # CFA Level II Justified P/B (Residual Income) Model for Banks/NBFCs
        valuation_method = "CFA Justified P/B (ROE vs Ke)"
        bv = _num(info.get("bookValue"))
        roe_dec = (float(fund["roe_pct"]) / 100.0) if fund.get("roe_pct") is not None else None
        if bv and bv > 0 and roe_dec is not None:
            g_bank = min(0.085, max(0.045, roe_dec * 0.45))
            denom = max(0.035, ke - g_bank)
            justified_pb = max(0.5, min(6.5, (roe_dec - g_bank) / denom))
            intrinsic_value = round(bv * justified_pb, 1)
            assumed_growth_pct = round(g_bank * 100.0, 1)
    else:
        # 2-Stage FCF DCF (FX-normalized to INR)
        fcf_vals = [v * fx for v in (_at(fcf_s, i) for i in range(3)) if v is not None]
        base_fcf: Optional[float] = None
        if fcf_vals:
            pos_fcfs = [v for v in fcf_vals if v > 0]
            if pos_fcfs:
                base_fcf = float(np.mean(pos_fcfs))
        if base_fcf is None and ni0 and ni0 > 0:
            # Capex-heavy growth firm fallback: normalized steady-state FCF = 70% of Net Profit
            base_fcf = ni0 * 0.70

        if base_fcf and base_fcf > 0 and shares_est and shares_est > 0:
            # Conservative Stage-1 growth estimate
            rev_g = _num(info.get("revenueGrowth")) or 0.10
            earn_g = _num(info.get("earningsGrowth")) or rev_g
            g1 = max(0.06, min(0.20, 0.55 * rev_g + 0.45 * min(earn_g, 0.25)))
            assumed_growth_pct = round(g1 * 100.0, 1)

            pv_stage1 = 0.0
            cf_proj = base_fcf
            for yr in range(1, 6):
                cf_proj *= 1.0 + g1
                pv_stage1 += cf_proj / ((1.0 + wacc) ** yr)

            tv_denom = max(0.035, wacc - TERMINAL_G)
            tv = (cf_proj * (1.0 + TERMINAL_G)) / tv_denom
            pv_tv = tv / ((1.0 + wacc) ** 5)

            eq_val = (pv_stage1 + pv_tv) + total_cash - total_debt
            if eq_val > 0:
                intrinsic_value = round(eq_val / shares_est, 1)

    mos_pct = round(((intrinsic_value - price) / intrinsic_value) * 100.0, 1) if (intrinsic_value and intrinsic_value > 0) else None
    upside_pct = round(((intrinsic_value - price) / price) * 100.0, 1) if (intrinsic_value and price > 0) else None
    val_verdict = (
        "Undervalued"
        if (mos_pct is not None and mos_pct >= 12.0)
        else ("Fairly Valued" if (mos_pct is not None and mos_pct >= -15.0) else ("Rich Valuation" if mos_pct is not None else "N/A"))
    )

    # 4. Piotroski F-Score (0 - 9)
    f_checks: list[dict[str, Any]] = []
    roa0 = (ni0 / a0) if (ni0 is not None and a0 and a0 > 0) else None
    roa1 = (ni1 / a1) if (ni1 is not None and a1 and a1 > 0) else None

    def _add_f(name: str, passed: Optional[bool], detail: str) -> int:
        if passed is None:
            f_checks.append({"name": name, "status": "na", "detail": detail})
            return 0
        f_checks.append({"name": name, "status": "pass" if passed else "fail", "detail": detail})
        return 1 if passed else 0

    f_score = 0
    f_available = 0

    if roa0 is not None:
        f_available += 1
        f_score += _add_f("Positive ROA", roa0 > 0, f"ROA {roa0 * 100:.2f}%")
    if cfo0 is not None:
        f_available += 1
        f_score += _add_f("Positive Operating Cash Flow", cfo0 > 0, f"CFO ₹{cfo0 / 1e7:,.0f} Cr")
    if roa0 is not None and roa1 is not None:
        f_available += 1
        f_score += _add_f("Improving ROA YoY", roa0 > roa1, f"{roa1 * 100:.2f}% → {roa0 * 100:.2f}%")
    if cfo0 is not None and ni0 is not None:
        f_available += 1
        f_score += _add_f("Cash-Backed Earnings (CFO > PAT)", cfo0 >= ni0 * 0.95, f"CFO/PAT {(cfo0 / max(abs(ni0), 1)) * 100:.0f}%")
    if d0 is not None and d1 is not None and a0 and a1:
        f_available += 1
        lev0, lev1 = d0 / a0, d1 / a1
        f_score += _add_f("Decreasing Leverage", lev0 <= lev1 + 0.01, f"Debt/Assets {lev1 * 100:.1f}% → {lev0 * 100:.1f}%")
    if ca0 is not None and cl0 and ca1 is not None and cl1:
        f_available += 1
        cr0, cr1 = ca0 / cl0, ca1 / cl1
        f_score += _add_f("Improving Current Ratio", cr0 >= cr1 - 0.02, f"{cr1:.2f}x → {cr0:.2f}x")
    if sh0 is not None and sh1 is not None and sh1 > 0:
        f_available += 1
        f_score += _add_f("No Equity Dilution", sh0 <= sh1 * 1.02, f"Shares chg {((sh0 / sh1) - 1) * 100:+.1f}%")
    if gp0 is not None and rev0 and gp1 is not None and rev1:
        f_available += 1
        gm0, gm1 = gp0 / rev0, gp1 / rev1
        f_score += _add_f("Expanding Margin YoY", gm0 >= gm1 - 0.003, f"{gm1 * 100:.1f}% → {gm0 * 100:.1f}%")
    if rev0 is not None and a0 and rev1 is not None and a1:
        f_available += 1
        at0, at1 = rev0 / a0, rev1 / a1
        f_score += _add_f("Rising Asset Turnover", at0 >= at1 - 0.01, f"{at1:.2f}x → {at0:.2f}x")

    # Normalize to /9 scale if a bank omits Current Ratio
    f_scaled = round((f_score / f_available) * 9.0) if f_available >= 5 else f_score
    f_label = "Strong (Institutional Quality)" if f_scaled >= 7 else ("Moderate" if f_scaled >= 4 else "Weak / Watch")

    # 5. DuPont 3-Factor ROE Decomposition
    net_margin_pct = round((ni0 / rev0) * 100.0, 1) if (ni0 is not None and rev0 and rev0 > 0) else fund.get("profit_margin_pct")
    asset_turnover = round(rev0 / a0, 2) if (rev0 is not None and a0 and a0 > 0) else None
    equity_multiplier = round(a0 / eq0, 2) if (a0 is not None and eq0 and eq0 > 0) else None
    dupont_roe_pct = (
        round((net_margin_pct / 100.0) * asset_turnover * equity_multiplier * 100.0, 1)
        if (net_margin_pct is not None and asset_turnover is not None and equity_multiplier is not None)
        else fund.get("roe_pct")
    )
    if is_fin:
        dupont_driver = "Banking Spread & Asset Efficiency"
    elif equity_multiplier is not None and equity_multiplier > 3.5:
        dupont_driver = "Leverage-Heavy ROE (Monitor Debt)"
    elif (net_margin_pct or 0) >= 14.0 or (asset_turnover or 0) >= 1.1:
        dupont_driver = "High-Quality Margin & Efficiency Driven"
    else:
        dupont_driver = "Balanced Operating Profile"

    # 6. Forensic Accounting: Sloan Accrual Ratio & Interest Coverage
    sloan_accrual_pct: Optional[float] = None
    accrual_status = "N/A"
    if not is_fin and ni0 is not None and cfo0 is not None and a0 and a0 > 0:
        sloan_accrual_pct = round(((ni0 - cfo0) / a0) * 100.0, 1)
        if sloan_accrual_pct <= 4.0:
            accrual_status = "Clean Cash Earnings"
        elif sloan_accrual_pct <= 9.0:
            accrual_status = "Moderate Accruals"
        else:
            accrual_status = "High Accrual Warning"

    interest_cov = round(ebit0 / int0, 1) if (not is_fin and ebit0 is not None and int0 and int0 > 0) else None

    # 7. Overall CFA Grade & Core vs Tactical Classification
    cfa_pts = 0
    if f_scaled >= 7:
        cfa_pts += 35
    elif f_scaled >= 5:
        cfa_pts += 22
    else:
        cfa_pts += 10

    if roic_wacc_spread is not None:
        if roic_wacc_spread >= 5:
            cfa_pts += 30
        elif roic_wacc_spread >= 0:
            cfa_pts += 20
        else:
            cfa_pts += 6
    else:
        cfa_pts += 15

    if mos_pct is not None:
        if mos_pct >= 12:
            cfa_pts += 20
        elif mos_pct >= -15:
            cfa_pts += 14
        else:
            cfa_pts += 6
    else:
        cfa_pts += 11

    if sloan_accrual_pct is None or sloan_accrual_pct <= 4.0:
        cfa_pts += 15
    elif sloan_accrual_pct <= 9.0:
        cfa_pts += 9
    else:
        cfa_pts += 2

    if cfa_pts >= 82:
        cfa_grade = "A+"
    elif cfa_pts >= 72:
        cfa_grade = "A"
    elif cfa_pts >= 60:
        cfa_grade = "B+"
    elif cfa_pts >= 48:
        cfa_grade = "B"
    else:
        cfa_grade = "C"

    bucket_role = (
        "Core Long-Term Compounder"
        if (f_scaled >= 6 and (roic_wacc_spread or 0) >= 2.0 and (fund.get("fundamental_score") or 0) >= 72)
        else "Tactical Swing Satellite"
    )

    result = {
        "cfa_grade": cfa_grade,
        "cfa_score": cfa_pts,
        "bucket_role": bucket_role,
        "is_financial": is_fin,
        "cost_of_capital": {
            "beta": beta,
            "risk_free_pct": round(INDIA_RF * 100.0, 1),
            "cost_of_equity_pct": round(ke * 100.0, 1),
            "wacc_pct": round(wacc * 100.0, 1),
        },
        "valuation": {
            "method": valuation_method,
            "intrinsic_value": intrinsic_value,
            "margin_of_safety_pct": mos_pct,
            "intrinsic_upside_pct": upside_pct,
            "assumed_growth_pct": assumed_growth_pct,
            "verdict": val_verdict,
            "roic_pct": roic_pct,
            "roic_wacc_spread_pct": roic_wacc_spread,
            "value_creation": (
                "Value Creator"
                if (roic_wacc_spread is not None and roic_wacc_spread >= 2.0)
                else ("Value Neutral" if (roic_wacc_spread is not None and roic_wacc_spread >= -1.0) else "Value Destroyer")
            )
            if roic_wacc_spread is not None
            else "N/A",
            "ev_ebitda": ev_ebitda,
            "fcf_yield_pct": fcf_yield_pct,
        },
        "piotroski": {
            "score": f_scaled,
            "raw_passed": f_score,
            "available": f_available,
            "label": f_label,
            "checks": f_checks,
        },
        "dupont": {
            "net_margin_pct": net_margin_pct,
            "asset_turnover": asset_turnover,
            "equity_multiplier": equity_multiplier,
            "computed_roe_pct": dupont_roe_pct,
            "driver": dupont_driver,
        },
        "forensics": {
            "sloan_accrual_pct": sloan_accrual_pct,
            "accrual_status": accrual_status,
            "interest_coverage": interest_cov,
        },
    }

    set_cached_fundamental(cache_key, result)
    return result


def compute_portfolio_cfa_risk(force_refresh: bool = False) -> dict[str, Any]:
    """
    CFA Level III Portfolio Risk & Modern Portfolio Theory Analytics across user's real portfolio:
    - Portfolio Beta vs NIFTY 50 + -10% Crash Stress Test (₹)
    - Annualized Volatility, Sharpe Ratio, Sortino Ratio, Jensen's Alpha, Max Drawdown
    - 95% Monthly Value at Risk (VaR) & Conditional VaR (CVaR) in % and ₹ Lakhs
    - Effective Diversification (Diversification Ratio, Weight N_eff, Avg Pairwise Correlation)
    - Top Risk Contributors (% of Total Variance) & Top Correlated Pairs (r > 0.60)
    - CFA Investment Policy Statement (IPS) Guardrail Checklist
    """
    if not force_refresh:
        cached = get_portfolio_state(CFA_RISK_CACHE_KEY)
        if cached and cached.get("metrics"):
            return cached

    snap = get_portfolio_snapshot()
    audit = get_portfolio_audit()
    all_items = snap["job"]["items"]
    eq_items = sorted(
        [x for x in all_items if x["asset_type"] == "Equity" and x["cur_val"] > 0],
        key=lambda r: -r["cur_val"],
    )
    total_eq_val = sum(x["cur_val"] for x in eq_items) or 1.0
    total_port_val = sum(x["cur_val"] for x in all_items) or 1.0

    # Take top 65 equities by value (~95% of equity capital) for clean covariance matrix
    top_eq = eq_items[:65]
    yf_syms = [f"{x['symbol']}.NS" for x in top_eq]

    nsei_raw = yf.download("^NSEI", period="1y", auto_adjust=True, progress=False)
    nsei_df = _extract_symbol_df(nsei_raw, "^NSEI", single_ticker=True)
    if nsei_df is None or len(nsei_df) < 60:
        raise RuntimeError("Could not download NIFTY 50 benchmark for CFA risk calculation.")
    nifty_ret = nsei_df["Close"].astype(float).pct_change().dropna()

    # Batch download 1Y returns for top 65 equities
    close_series: dict[str, pd.Series] = {}
    weights_raw: dict[str, float] = {}
    chunk_size = 50
    for i in range(0, len(top_eq), chunk_size):
        chunk = top_eq[i : i + chunk_size]
        syms_c = [f"{x['symbol']}.NS" for x in chunk]
        batch = yf.download(
            tickers=syms_c if len(syms_c) > 1 else syms_c[0],
            period="1y",
            group_by="ticker",
            auto_adjust=True,
            threads=True,
            progress=False,
        )
        for x, yfs in zip(chunk, syms_c):
            sub = _extract_symbol_df(batch, yfs, single_ticker=(len(syms_c) == 1))
            if sub is not None and len(sub) >= 60:
                close_series[x["symbol"]] = sub["Close"].astype(float)
                weights_raw[x["symbol"]] = float(x["cur_val"])

    if len(close_series) < 5:
        raise RuntimeError("Insufficient equity history to compute portfolio covariance matrix.")

    prices_df = pd.DataFrame(close_series).ffill().dropna(thresh=int(len(close_series) * 0.7))
    rets_df = prices_df.pct_change().dropna(how="all").fillna(0.0)
    common_idx = rets_df.index.intersection(nifty_ret.index)
    rets_df = rets_df.loc[common_idx]
    mkt_ret = nifty_ret.loc[common_idx]

    syms_used = list(rets_df.columns)
    w_vec = np.array([weights_raw[s] for s in syms_used], dtype=np.float64)
    coverage_pct = round((float(w_vec.sum()) / total_eq_val) * 100.0, 1)
    w_vec = w_vec / w_vec.sum()

    # Daily portfolio return series
    port_ret = rets_df.to_numpy() @ w_vec
    mkt_arr = mkt_ret.to_numpy(dtype=np.float64)

    ann_factor = 252.0
    port_ann_ret = float(np.mean(port_ret) * ann_factor)
    port_ann_vol = float(np.std(port_ret, ddof=1) * math.sqrt(ann_factor))
    mkt_ann_ret = float(np.mean(mkt_arr) * ann_factor)
    mkt_ann_vol = float(np.std(mkt_arr, ddof=1) * math.sqrt(ann_factor))

    # Beta & Jensen's Alpha
    cov_pm = float(np.cov(port_ret, mkt_arr, ddof=1)[0, 1])
    var_m = float(np.var(mkt_arr, ddof=1)) or 1e-9
    beta_p = cov_pm / var_m
    jensens_alpha = port_ann_ret - (INDIA_RF + beta_p * (mkt_ann_ret - INDIA_RF))

    # Sharpe & Sortino
    sharpe = (port_ann_ret - INDIA_RF) / max(port_ann_vol, 1e-6)
    downside = port_ret[port_ret < 0]
    downside_vol = float(np.std(downside, ddof=1) * math.sqrt(ann_factor)) if len(downside) > 5 else port_ann_vol
    sortino = (port_ann_ret - INDIA_RF) / max(downside_vol, 1e-6)

    # Max 1Y Drawdown
    cum = np.cumprod(1.0 + port_ret)
    peak = np.maximum.accumulate(cum)
    dd_series = (cum - peak) / peak
    max_dd_pct = round(float(dd_series.min()) * 100.0, 1)

    # 95% Monthly VaR & CVaR (21-day rolling historical + parametric blend)
    roll_21 = pd.Series(port_ret).rolling(21).sum().dropna().to_numpy()
    if len(roll_21) >= 30:
        var_95_pct = abs(float(np.percentile(roll_21, 5))) * 100.0
        tail = roll_21[roll_21 <= np.percentile(roll_21, 5)]
        cvar_95_pct = abs(float(np.mean(tail))) * 100.0 if len(tail) > 0 else var_95_pct * 1.25
    else:
        monthly_vol = port_ann_vol / math.sqrt(12.0)
        var_95_pct = 1.645 * monthly_vol * 100.0
        cvar_95_pct = 2.063 * monthly_vol * 100.0

    var_95_rupees = round(total_eq_val * (var_95_pct / 100.0), 0)
    cvar_95_rupees = round(total_eq_val * (cvar_95_pct / 100.0), 0)
    stress_10pct_rupees = round(total_eq_val * (beta_p * 0.10), 0)

    # Covariance & Correlation Structure -> Effective Diversification & Risk Contributions
    cov_mat = np.cov(rets_df.to_numpy().T, ddof=1) * ann_factor
    corr_mat = np.corrcoef(rets_df.to_numpy().T)
    indiv_vols = np.sqrt(np.maximum(np.diag(cov_mat), 1e-12))

    port_var = float(w_vec @ cov_mat @ w_vec)
    port_sd = math.sqrt(max(port_var, 1e-12))
    weighted_avg_vol = float(w_vec @ indiv_vols)
    diversification_ratio = round(weighted_avg_vol / max(port_sd, 1e-9), 2)

    # Weight-based effective N (1 / sum(w^2))
    n_eff_weight = round(1.0 / float(np.sum(w_vec ** 2)), 1)

    # Average pairwise correlation
    n_s = len(syms_used)
    triu_idx = np.triu_indices(n_s, k=1)
    pair_corrs = corr_mat[triu_idx]
    avg_corr = round(float(np.nanmean(pair_corrs)), 2) if len(pair_corrs) > 0 else 0.0

    # Marginal & Component Risk Contributions (% of total portfolio variance)
    mrc = (cov_mat @ w_vec) / max(port_sd, 1e-9)
    rc_pct = (w_vec * mrc / max(port_sd, 1e-9)) * 100.0
    risk_contribs = sorted(
        [
            {
                "symbol": syms_used[i],
                "weight_pct": round(float(w_vec[i]) * 100.0, 2),
                "risk_share_pct": round(float(rc_pct[i]), 2),
                "ann_vol_pct": round(float(indiv_vols[i]) * 100.0, 1),
            }
            for i in range(n_s)
        ],
        key=lambda x: -x["risk_share_pct"],
    )[:8]

    # Top Correlated Pairs (hidden duplicate bets)
    corr_pairs = []
    for i in range(n_s):
        for j in range(i + 1, n_s):
            cval = float(corr_mat[i, j])
            if not math.isnan(cval) and cval >= 0.58:
                corr_pairs.append(
                    {
                        "pair": f"{syms_used[i]} ↔ {syms_used[j]}",
                        "sym_a": syms_used[i],
                        "sym_b": syms_used[j],
                        "correlation": round(cval, 2),
                        "combined_weight_pct": round(float(w_vec[i] + w_vec[j]) * 100.0, 1),
                    }
                )
    corr_pairs.sort(key=lambda x: (-x["correlation"], -x["combined_weight_pct"]))

    # CFA Investment Policy Statement (IPS) Guardrails
    top_stock = eq_items[0]
    top_stock_wt = round((top_stock["cur_val"] / total_eq_val) * 100.0, 1)
    top_sector = audit["sector_exposure"][0] if audit.get("sector_exposure") else {"sector": "N/A", "weight_pct": 0.0}
    eq_alloc_pct = round((total_eq_val / total_port_val) * 100.0, 1)

    ips_checks = [
        {
            "rule": "Max Single-Stock Limit (≤ 5.0%)",
            "status": "pass" if top_stock_wt <= 5.0 else "warn",
            "actual": f"{top_stock['symbol']} at {top_stock_wt}%",
            "note": "Within institutional single-stock cap" if top_stock_wt <= 5.0 else f"Consider trimming {top_stock['symbol']} below 5% weight",
        },
        {
            "rule": "Max Sector Concentration (≤ 25.0%)",
            "status": "pass" if top_sector["weight_pct"] <= 25.0 else "fail",
            "actual": f"{top_sector['sector']} at {top_sector['weight_pct']}%",
            "note": "Healthy sector balance" if top_sector["weight_pct"] <= 25.0 else f"Rotate weak {top_sector['sector']} laggards into Healthcare/IT/Banks",
        },
        {
            "rule": "Target Portfolio Beta (0.85 – 1.20)",
            "status": "pass" if 0.85 <= beta_p <= 1.20 else "warn",
            "actual": f"Beta {beta_p:.2f}",
            "note": "Controlled market sensitivity" if beta_p <= 1.20 else "Aggressive beta — keep cash/debt buffer for corrections",
        },
        {
            "rule": "Focused Equity Count (25 – 45 Stocks)",
            "status": "pass" if len(eq_items) <= 45 else "warn",
            "actual": f"{len(eq_items)} stocks (Effective N = {n_eff_weight})",
            "note": "Optimal monitorable focus" if len(eq_items) <= 45 else "Over-diversified tail — consolidate dust & weak losers over time",
        },
        {
            "rule": "Defensive Ballast (Gold / Debt / MFs ≥ 10%)",
            "status": "pass" if (100.0 - eq_alloc_pct) >= 10.0 else "warn",
            "actual": f"{round(100.0 - eq_alloc_pct, 1)}% Non-Equity (MFs + ETFs)",
            "note": "Healthy portfolio shock absorber" if (100.0 - eq_alloc_pct) >= 10.0 else "Consider keeping 10–15% in Gold/Silver/Liquid/Index funds",
        },
    ]

    result = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "stocks_modeled": n_s,
        "equity_coverage_pct": coverage_pct,
        "total_equity_val": round(total_eq_val, 0),
        "metrics": {
            "beta": round(beta_p, 2),
            "ann_return_pct": round(port_ann_ret * 100.0, 1),
            "nifty_ann_return_pct": round(mkt_ann_ret * 100.0, 1),
            "jensens_alpha_pct": round(jensens_alpha * 100.0, 1),
            "ann_vol_pct": round(port_ann_vol * 100.0, 1),
            "nifty_vol_pct": round(mkt_ann_vol * 100.0, 1),
            "sharpe_ratio": round(sharpe, 2),
            "sortino_ratio": round(sortino, 2),
            "max_drawdown_1y_pct": max_dd_pct,
            "var_95_monthly_pct": round(var_95_pct, 1),
            "var_95_monthly_rupees": var_95_rupees,
            "cvar_95_monthly_pct": round(cvar_95_pct, 1),
            "cvar_95_monthly_rupees": cvar_95_rupees,
            "stress_nifty_10pct_drop_pct": round(beta_p * 10.0, 1),
            "stress_nifty_10pct_drop_rupees": stress_10pct_rupees,
            "diversification_ratio": diversification_ratio,
            "effective_n_weight": n_eff_weight,
            "avg_pairwise_corr": avg_corr,
        },
        "risk_contributors": risk_contribs,
        "correlated_pairs": corr_pairs[:8],
        "ips_checks": ips_checks,
    }

    save_portfolio_state(CFA_RISK_CACHE_KEY, result)
    return result
