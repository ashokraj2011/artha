import csv
import io
import logging
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd
import yfinance as yf

from .cache import get_portfolio_state, save_portfolio_state
from .fundamental import fetch_and_score_fundamentals
from .scanner import _extract_symbol_df, get_market_pulse
from .technical import _safe_float, analyze_technical
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

# User's seeded Zerodha Kite holdings (Equities, ETFs & Mutual Funds)
DEFAULT_PORTFOLIO_TSV = """Instrument\tQty.\tAvg. cost\tLTP\tInvested\tCur. val\tP&L\tNet chg.\tDay chg.
ACI\t66\t600.15\t480.15\t39609.9\t31689.9\t-7920\t-20\t3.72
ACUTAAS\t98\t1303.76\t4179.9\t127768.4\t409630.2\t281861.8\t220.6\t-0.24
ADANIENSOL\t125\t807.16\t1353\t100894.8\t169125\t68230.2\t67.63\t-0.51
ADANIPORTS\t116\t1326.91\t1917\t153921\t222372\t68451\t44.47\t-0.25
ANANTRAJ\t181\t589.54\t450\t106707\t81450\t-25257\t-23.67\t0.48
APLAPOLLO\t85\t1298.88\t1588\t110404.7\t134980\t24575.3\t22.26\t0.57
APOLLO\t800\t122.3\t447.55\t97840.35\t358040\t260199.65\t265.94\t-1.59
ARE&M\t98\t1014\t717\t99372\t70266\t-29106\t-29.29\t-1.18
ASTRAMICRO\t57\t734\t1727.5\t41838\t98467.5\t56629.5\t135.35\t-1.19
AWHCL\t215\t591.63\t301.5\t127201.4\t64822.5\t-62378.9\t-49.04\t-1.53
AZAD\t60\t1477.08\t2602.5\t88624.85\t156150\t67525.15\t76.19\t0.45
BALRAMCHIN\t160\t620.65\t697.2\t99304.75\t111552\t12247.25\t12.33\t3.4
BANKBARODA\t465\t215.42\t289\t100169.73\t134385\t34215.27\t34.16\t4.39
BHARTIARTL\t125\t1452.52\t2049\t181565\t256125\t74560\t41.07\t-0.24
BHEL\t340\t209.21\t437.5\t71133\t148750\t77617\t109.12\t-1.86
BLUESTARCO\t53\t1856.2\t1763\t98378.6\t93439\t-4939.6\t-5.02\t0.17
BPCL\t390\t233.58\t292.75\t91097.25\t114172.5\t23075.25\t25.33\t1.02
BSE\t39\t2546.7\t4121.4\t99321.3\t160734.6\t61413.3\t61.83\t1.05
CANBK\t575\t68.99\t131.47\t39669.25\t75595.25\t35926\t90.56\t2.41
CDSL\t125\t1643.92\t1434\t205489.5\t179250\t-26239.5\t-12.77\t0.26
COALINDIA\t250\t470.39\t388\t117598.55\t97000\t-20598.55\t-17.52\t-0.54
DATAPATTNS\t90\t2684.21\t4409.9\t241578.65\t396891\t155312.35\t64.29\t-0.34
DIXON\t19\t15665.32\t12800\t297641\t243200\t-54441\t-18.29\t-2.3
EIHAHOTELS\t280\t251.11\t296.85\t70311.25\t83118\t12806.75\t18.21\t0.49
ELECON\t198\t656.58\t439.4\t130001.85\t87001.2\t-43000.65\t-33.08\t-1.84
ENGINERSIN\t462\t215.71\t299.05\t99659.95\t138161.1\t38501.15\t38.63\t-3.67
FEDERALBNK\t950\t162.55\t356\t154418.6\t338200\t183781.4\t119.02\t2.01
GAIL\t1719\t131.75\t192.28\t226472.05\t330529.32\t104057.27\t45.95\t1.22
GENUSPOWER\t875\t324.09\t248.15\t283581.86\t217131.25\t-66450.61\t-23.43\t-1.7
GENUSPRIME\t123\t218.29\t13.68\t26849.51\t1682.64\t0\t0\t-5
GESHIP\t113\t1423.71\t1683.7\t160879.2\t190258.1\t29378.9\t18.26\t2.23
GLOBUSSPR\t58\t849.51\t733.05\t49271.35\t42516.9\t-6754.45\t-13.71\t0.47
GNFC\t185\t549.16\t443.2\t101594.55\t81992\t-19602.55\t-19.29\t0.16
GOLDBEES\t224\t46.76\t102.56\t10473.62\t22973.44\t12499.82\t119.35\t-1.03
GRAVITA\t86\t1752\t1486.1\t150672\t127804.6\t-22867.4\t-15.18\t0.83
GSPLTRANS\t1\t299.36\t109.5\t299.36\t109.5\t-189.86\t-63.42\t-0.99
GUJALKALI\t3\t334\t592.15\t1002\t1776.45\t774.45\t77.29\t0.8
GUJENERGY\t3\t192.3\t232\t576.91\t696\t119.09\t20.64\t-1.86
HAL\t23\t4334.9\t5452\t99702.7\t125396\t25693.3\t25.77\t-0.33
HBLENGINE\t364\t524.69\t731.5\t190988.8\t266266\t75277.2\t39.41\t-1.38
HEGAM\t225\t93.82\t353.8\t21109.2\t79605\t58495.8\t277.11\t-1.63
HEGRAPHITE-BE\t225\t246.1\t567.5\t55373.4\t127687.5\t72314.1\t130.59\t-2.99
HFCL\t2149\t86.5\t176.14\t185893.42\t378524.86\t192631.44\t103.62\t0
HINDCOPPER\t650\t310\t405.15\t201500.1\t263347.5\t61847.4\t30.69\t-0.87
HSCL\t212\t469.8\t539.65\t99597.95\t114405.8\t14807.85\t14.87\t0.67
ICICIBANK\t261\t1251.52\t1663\t326645.55\t434043\t107397.45\t32.88\t1.22
ICICILIFE\t2\t441.75\t478\t883.5\t956\t72.5\t8.21\t0.06
IOC\t970\t100.56\t144.4\t97546\t140068\t42522\t43.59\t1.73
IRB\t9160\t25.78\t16.78\t236136.53\t153704.8\t-82431.73\t-34.91\t0.3
ITC\t370\t308.6\t302.2\t114181.55\t111814\t-2367.55\t-2.07\t1.22
JINDRILL\t135\t736.16\t518.85\t99381.25\t70044.75\t-29336.5\t-29.52\t-0.71
JKTYRE\t180\t457.8\t378.75\t82404\t68175\t-14229\t-17.27\t1.03
JSWSTEEL\t100\t820.97\t1305.1\t82096.7\t130510\t48413.3\t58.97\t-0.46
JUBLPHARMA\t100\t1147.33\t952.1\t114733.2\t95210\t-19523.2\t-17.02\t0.6
JUNIORBEES\t3\t274.76\t791.5\t824.28\t2374.5\t1550.22\t188.07\t-0.23
KAYNES\t18\t5432.8\t2750\t97790.4\t49500\t-48290.4\t-49.38\t-6.34
KEC\t180\t580.35\t283.9\t104463.3\t51102\t-53361.3\t-51.08\t-2.19
KIRLPNU\t226\t446.63\t660.05\t100938.25\t149171.3\t48233.05\t47.78\t4.03
KPIGREEN\t186\t552.93\t314.7\t102845.6\t58534.2\t-44311.4\t-43.09\t0.4
LICI\t622\t394.73\t405\t245518.95\t251910\t6391.05\t2.6\t0.25
LIQUIDBEES\t2\t774.3\t1000.01\t1548.59\t2000.02\t451.43\t29.15\t0
LT\t52\t3659.68\t4113.1\t190303.15\t213881.2\t23578.05\t12.39\t-0.34
MAHABANK\t1800\t54.11\t100\t97398\t180000\t82602\t84.81\t2.39
MAHSEAMLES\t180\t671.97\t479.65\t120953.9\t86337\t-34616.9\t-28.62\t0.72
MANINDS\t275\t352.88\t709.65\t97042.95\t195153.75\t98110.8\t101.1\t-2.32
MANINFRA\t350\t142.75\t109.18\t49962.5\t38213\t-11749.5\t-23.52\t-3.41
MANKIND\t23\t2144.25\t2751\t49317.75\t63273\t13955.25\t28.3\t0.51
MOTHERSON\t1219\t84.52\t163.4\t103031.21\t199184.6\t96153.39\t93.32\t-1.83
NATIONALUM\t260\t76.65\t300.95\t19929\t78247\t58318\t292.63\t-0.59
NAVINFLUOR\t15\t7712.7\t10670\t115690.45\t160050\t44359.55\t38.34\t-0.84
NIFTYBEES\t109\t171.68\t293.94\t18713.25\t32039.46\t13326.21\t71.21\t0.43
NMDC\t2000\t50.21\t67.2\t100422.1\t134400\t33977.9\t33.84\t-0.84
NTPC\t330\t256\t322\t84479.75\t106260\t21780.25\t25.78\t-1.32
ONGC\t1265\t234.95\t222.13\t297215.55\t280994.45\t-16221.1\t-5.46\t-0.59
PERSISTENT\t2\t379.98\t6175\t759.95\t12350\t11590.05\t1525.11\t0.41
PFC\t110\t434.45\t322.05\t47789.5\t35425.5\t-12364\t-25.87\t-0.23
PIIND\t14\t3503.42\t1616.8\t49047.9\t22635.2\t-26412.7\t-53.85\t-1.8
PITTIENG\t100\t693.15\t885.8\t69315\t88580\t19265\t27.79\t-0.4
PNB\t1650\t89.46\t149.1\t147609.5\t246015\t98405.5\t66.67\t2.33
POWERGRID\t180\t278.52\t262\t50133.9\t47160\t-2973.9\t-5.93\t-1.23
PRICOLLTD\t200\t418.95\t621.2\t83790\t124240\t40450\t48.28\t0.6
PSPPROJECT\t97\t512.64\t761.5\t49726.4\t73865.5\t24139.1\t48.54\t0.12
RELIANCE\t138\t1385.75\t1341.6\t191234\t185140.8\t-6093.2\t-3.19\t0.44
SBILIFE\t1\t862.6\t1830\t862.6\t1830\t967.4\t112.15\t-0.17
SBIN\t247\t559.33\t1127.2\t138153.6\t278418.4\t140264.8\t101.53\t1.09
SHYAMMETL\t100\t514.16\t1340.3\t51415.5\t134030\t82614.5\t160.68\t-1.78
SILVERIETF\t3040\t111.96\t149.37\t340372\t454084.8\t113712.8\t33.41\t-4.06
SKIPPER\t620\t377.85\t521.9\t234263.9\t323578\t89314.1\t38.13\t-1.57
SOLARINDS\t10\t10000\t20050\t100000\t200500\t100500\t100.5\t-2.34
SOUTHBANK\t4000\t24.93\t54.97\t99704.44\t219880\t120175.56\t120.53\t0.94
TALBROAUTO\t161\t318.63\t417.65\t51299.5\t67241.65\t15942.15\t31.08\t-1.01
TARIL\t400\t451.27\t298.9\t180509.55\t119560\t-60949.55\t-33.77\t-1.27
TATACOMM\t100\t1831.67\t1760.9\t183167.1\t176090\t-7077.1\t-3.86\t0.9
TATACONSUM\t4\t727.95\t1120\t2911.8\t4480\t1568.2\t53.86\t-0.28
TATAPOWER\t670\t378.35\t323.1\t253492\t216477\t-37015\t-14.6\t-1.09
TATASTEEL\t15\t64.39\t161.9\t965.89\t2428.5\t1462.61\t151.43\t0.56
TCS\t1\t3503.4\t2546\t3503.4\t2546\t-957.4\t-27.33\t1.84
TITAN\t16\t4227.3\t4576\t67636.8\t73216\t5579.2\t8.25\t-0.87
TMCV\t127\t245.45\t433.55\t31171.7\t55060.85\t23889.15\t76.64\t4.99
TMPV\t257\t462.17\t259.65\t118778.95\t66730.05\t-52048.9\t-43.82\t-0.13
TORNTPOWER\t3\t323.4\t1166.4\t970.2\t3499.2\t2529\t260.67\t-0.55
TRANSRAILL\t135\t569.9\t417.15\t76936.65\t56315.25\t-20621.4\t-26.8\t-0.97
TRITURBINE\t160\t611.06\t480.85\t97769.1\t76936\t-20833.1\t-21.31\t0.38
UJJIVANSFB\t4800\t40.75\t54.45\t195611.69\t261360\t65748.31\t33.61\t-0.51
VARROC\t85\t597.76\t827.9\t50809.8\t70371.5\t19561.7\t38.5\t1.04
VENUSPIPES\t40\t1376.12\t1753\t55044.8\t70120\t15075.2\t27.39\t-0.61
VOLTAMP\t30\t9248.16\t9620.5\t277444.75\t288615\t11170.25\t4.03\t-0.75
VOLTAS\t93\t1269.93\t1194.5\t118103.3\t111088.5\t-7014.8\t-5.94\t-1.63
WABAG\t136\t1464.31\t1842.4\t199145.5\t250566.4\t51420.9\t25.82\t2.37
WELCORP\t340\t409.09\t2335\t139091.55\t793900\t654808.45\t470.78\t-2.13
ZEEL\t11\t187.8\t69\t2065.8\t759\t-1306.8\t-63.26\t2.21
Edelweiss Gold and Silver ETF FoF\t6745.025\t14.83\t23.936\t99995\t161448.92\t61453.92\t61.46\t-2.6
Edelweiss Greater China Equity Offshore Fund\t1051.251\t47.56\t57.312\t49997.5\t60249.3\t10251.8\t20.5\t-2.39
ICICI Prudential Innovation Fund - Direct Fund\t5717.267\t17.49\t20.69\t99995\t118290.25\t18295.25\t18.3\t-0.1
ICICI Prudential Manufacturing Fund\t2569.245\t38.92\t41.99\t99995.02\t107882.6\t7887.58\t7.89\t-0.71
ICICI Prudential Silver ETF FOF\t21238.301\t14.12\t22.9143\t299984.63\t486660.8\t186676.17\t62.23\t-4.06
JioBlackRock Nifty 50 Index Fund\t9909.129\t10.09\t10.434\t99995\t103391.85\t3396.85\t3.4\t0.2
JioBlackRock Nifty Midcap 150 Index Fund\t9704.295\t10.3\t10.7105\t99995\t103937.85\t3942.86\t3.94\t-0.08
JioBlackRock Sector Rotation Fund\t4999.75\t10\t10.4431\t49997.5\t52212.89\t2215.39\t4.43\t0.14
Parag Parikh Flexi Cap Fund\t1795.542\t94.67\t96.3596\t169991.5\t173017.71\t3026.21\t1.78\t0.22
UTI Nifty200 Momentum 30 Index Fund\t4632.1\t21.59\t21.1507\t99995\t97972.16\t-2022.84\t-2.02\t-0.45
Zerodha CASE Multi Asset Passive FoF\t8873.379\t11.27\t11.1732\t99995\t99144.04\t-850.96\t-0.85\t-0.17
"""

ETF_SUFFIXES = ("BEES", "IETF", "ETF")


def normalize_nse_symbol(instrument: str) -> str:
    """Strip NSE surveillance suffixes like -BE, -BZ, -SM for Yahoo Finance lookup."""
    sym = instrument.strip().upper()
    sym = re.sub(r"-(BE|BZ|SM|BL|IL)$", "", sym)
    return sym


def classify_asset_type(instrument: str) -> str:
    s = instrument.strip()
    upper = s.upper()
    if " " in s or "FUND" in upper or "FOF" in upper:
        return "Mutual Fund"
    clean = normalize_nse_symbol(s)
    if any(clean.endswith(sfx) for sfx in ETF_SUFFIXES):
        return "ETF"
    return "Equity"


def _parse_num(val: str) -> float:
    cleaned = val.strip().replace(",", "").replace("₹", "").replace("%", "")
    if not cleaned or cleaned == "-":
        return 0.0
    return float(cleaned)


def parse_holdings_text(raw_text: str) -> list[dict[str, Any]]:
    """Parse pasted Zerodha Kite TSV or CSV holdings table into structured items."""
    lines = [ln.strip() for ln in raw_text.strip().splitlines() if ln.strip()]
    if not lines:
        return []

    delimiter = "\t" if "\t" in lines[0] else ","
    reader = csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter)
    holdings: list[dict[str, Any]] = []

    for row in reader:
        cells = [c.strip() for c in row if c.strip() != ""]
        if len(cells) < 6:
            continue
        instrument = cells[0]
        if instrument.lower() in ("instrument", "symbol", "stock", "tradingsymbol"):
            continue
        try:
            qty = _parse_num(cells[1])
            avg_cost = _parse_num(cells[2])
            ltp = _parse_num(cells[3])
            invested = _parse_num(cells[4]) if len(cells) > 4 else round(qty * avg_cost, 2)
            cur_val = _parse_num(cells[5]) if len(cells) > 5 else round(qty * ltp, 2)
            pnl = _parse_num(cells[6]) if len(cells) > 6 else round(cur_val - invested, 2)
            net_chg = _parse_num(cells[7]) if len(cells) > 7 else (
                round(((cur_val - invested) / invested) * 100.0, 2) if invested > 0 else 0.0
            )
            day_chg = _parse_num(cells[8]) if len(cells) > 8 else 0.0
        except Exception:
            continue

        asset_type = classify_asset_type(instrument)
        yf_clean = normalize_nse_symbol(instrument) if asset_type != "Mutual Fund" else ""

        holdings.append(
            {
                "instrument": instrument,
                "symbol": yf_clean or instrument,
                "yf_symbol": f"{yf_clean}.NS" if yf_clean else None,
                "asset_type": asset_type,
                "qty": round(qty, 4) if asset_type == "Mutual Fund" else round(qty, 2),
                "avg_cost": round(avg_cost, 4) if asset_type == "Mutual Fund" else round(avg_cost, 2),
                "ltp": round(ltp, 4) if asset_type == "Mutual Fund" else round(ltp, 2),
                "invested": round(invested, 2),
                "cur_val": round(cur_val, 2),
                "pnl": round(pnl, 2),
                "net_chg_pct": round(net_chg, 2),
                "day_chg_pct": round(day_chg, 2),
            }
        )

    return holdings


def ensure_default_portfolio() -> list[dict[str, Any]]:
    """Return saved holdings, seeding the user's default portfolio if DB is empty."""
    existing = get_portfolio_state("holdings")
    if existing and len(existing) > 0:
        return existing
    seeded = parse_holdings_text(DEFAULT_PORTFOLIO_TSV)
    save_portfolio_state("holdings", seeded)
    return seeded


def get_holding_map() -> dict[str, dict[str, Any]]:
    holdings = ensure_default_portfolio()
    out: dict[str, dict[str, Any]] = {}
    for h in holdings:
        out[h["symbol"].upper()] = h
        out[h["instrument"].upper()] = h
    return out


def _classify_portfolio_action(
    holding: dict[str, Any],
    tech: Optional[dict[str, Any]],
    fund: Optional[dict[str, Any]],
    min_swing_pct: float = 5.0,
) -> tuple[str, int]:
    """
    Tailored action verdict for an existing portfolio holding:
    1 = Add / Buy More (great chart + strong results + >=5% swing R:R)
    2 = Hold Strong (solid uptrend & quality, let winner run)
    3 = Trail SL / Book Partial (extended/overbought or large gain losing steam)
    4 = Hold / Watch (consolidating / mixed chart)
    5 = Review / Exit Risk (downtrend below key EMAs + weak chart/results)
    6 = ETF / Mutual Fund
    """
    if holding["asset_type"] == "Mutual Fund":
        return "Mutual Fund", 6
    if holding["asset_type"] == "ETF":
        return "Core ETF", 6
    if tech is None:
        return "Hold / Watch", 4

    chart_sc = tech["chart_score"]
    fund_sc = fund["fundamental_score"] if fund else 55.0
    composite = round((chart_sc * 0.52) + (fund_sc * 0.48), 1)
    setup = tech["setup_type"]
    net_chg = holding["net_chg_pct"]

    if setup == "Extended / Overbought" or (net_chg >= 60 and tech["rsi14"] >= 70):
        return "Trail SL / Partial", 3

    if (
        setup not in ("Downtrend", "Extended / Overbought")
        and composite >= 73.0
        and chart_sc >= 66.0
        and fund_sc >= 66.0
        and tech["expected_swing_pct"] >= min_swing_pct
        and tech["risk_reward"] >= 1.5
    ):
        return "Add / Buy More", 1

    if setup == "Downtrend" and (chart_sc < 44.0 or (net_chg <= -15 and fund_sc < 62.0)):
        return "Review / Weak", 5

    if composite >= 64.0 and chart_sc >= 56.0:
        return "Hold Strong", 2

    if chart_sc < 40.0 and fund_sc < 55.0:
        return "Review / Weak", 5

    return "Hold / Watch", 4


def _build_portfolio_summary(items: list[dict[str, Any]], elapsed: float = 0.0) -> dict[str, Any]:
    total_invested = round(sum(x["invested"] for x in items), 2)
    total_cur_val = round(sum(x["cur_val"] for x in items), 2)
    total_pnl = round(total_cur_val - total_invested, 2)
    total_pnl_pct = round((total_pnl / total_invested) * 100.0, 2) if total_invested > 0 else 0.0

    # Approximate today's rupee change from day_chg_pct
    day_pnl = 0.0
    for x in items:
        d = x.get("day_chg_pct", 0.0)
        if d != 0 and (100.0 + d) > 0:
            prev_val = x["cur_val"] / (1.0 + d / 100.0)
            day_pnl += x["cur_val"] - prev_val
    day_pnl = round(day_pnl, 2)
    day_pnl_pct = round((day_pnl / max(total_cur_val - day_pnl, 1.0)) * 100.0, 2)

    eq_items = [x for x in items if x["asset_type"] == "Equity"]
    etf_items = [x for x in items if x["asset_type"] == "ETF"]
    mf_items = [x for x in items if x["asset_type"] == "Mutual Fund"]

    winners = sum(1 for x in items if x["pnl"] > 0)
    losers = sum(1 for x in items if x["pnl"] < 0)

    action_counts = {
        "add_buy_more": sum(1 for x in eq_items if x.get("action") == "Add / Buy More"),
        "hold_strong": sum(1 for x in eq_items if x.get("action") == "Hold Strong"),
        "trail_sl": sum(1 for x in eq_items if x.get("action") == "Trail SL / Partial"),
        "hold_watch": sum(1 for x in eq_items if x.get("action") == "Hold / Watch"),
        "review_weak": sum(1 for x in eq_items if x.get("action") == "Review / Weak"),
    }

    sectors = sorted({x["sector"] for x in eq_items if x.get("sector")})

    return {
        "total_holdings": len(items),
        "equity_count": len(eq_items),
        "etf_count": len(etf_items),
        "mf_count": len(mf_items),
        "total_invested": total_invested,
        "total_cur_val": total_cur_val,
        "total_pnl": total_pnl,
        "total_pnl_pct": total_pnl_pct,
        "day_pnl": day_pnl,
        "day_pnl_pct": day_pnl_pct,
        "equity_val": round(sum(x["cur_val"] for x in eq_items), 2),
        "etf_val": round(sum(x["cur_val"] for x in etf_items), 2),
        "mf_val": round(sum(x["cur_val"] for x in mf_items), 2),
        "winners": winners,
        "losers": losers,
        "actions": action_counts,
        "sectors": sectors,
        "elapsed_seconds": elapsed,
    }


def _build_index_tier_lookup() -> dict[str, str]:
    lookup: dict[str, str] = {}
    for uid, label in (
        ("nifty500", "NIFTY 500"),
        ("nifty200", "NIFTY 200"),
        ("nifty100", "NIFTY 100"),
        ("nifty50", "NIFTY 50"),
    ):
        try:
            for st in get_universe_stocks(uid):
                lookup[st["symbol"]] = label
        except Exception:
            continue
    return lookup


class PortfolioJobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start_analysis(
        self,
        min_swing_pct: float = 5.0,
        force_refresh_fundamentals: bool = False,
    ) -> dict[str, Any]:
        holdings = ensure_default_portfolio()
        job_id = f"pf-{str(uuid.uuid4())[:10]}"
        job_state = {
            "job_id": job_id,
            "status": "running",
            "stage": "initializing",
            "message": f"Preparing live chart & fundamental scan for {len(holdings)} portfolio holdings...",
            "percent": 3,
            "completed": 0,
            "total": len(holdings),
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "error": None,
            "min_swing_pct": min_swing_pct,
            "summary": None,
            "items": [],
        }
        with self._lock:
            self._jobs[job_id] = job_state

        t = threading.Thread(
            target=self._run_worker,
            args=(job_id, holdings, min_swing_pct, force_refresh_fundamentals),
            daemon=True,
        )
        t.start()
        return {"job_id": job_id, "status": "running"}

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def _update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)

    def _run_worker(
        self,
        job_id: str,
        holdings: list[dict[str, Any]],
        min_swing_pct: float,
        force_refresh_fundamentals: bool,
    ) -> None:
        t0 = time.time()
        try:
            pulse = get_market_pulse()
            bench = {
                "ret_1m": pulse.get("nifty_1m_pct", 0.0) or 0.0,
                "ret_3m": pulse.get("nifty_3m_pct", 0.0) or 0.0,
            }
            tier_lookup = _build_index_tier_lookup()

            market_holdings = [h for h in holdings if h["yf_symbol"]]
            total_mkt = len(market_holdings)
            self._update(
                job_id,
                stage="technical",
                percent=8,
                total=total_mkt,
                message=f"Downloading 1Y price charts for {total_mkt} equities & ETFs in your portfolio...",
            )

            # Stage 1: Batch download OHLCV in chunks of 50
            tech_by_sym: dict[str, Optional[dict[str, Any]]] = {}
            done_tech = 0
            chunk_size = 50
            for i in range(0, total_mkt, chunk_size):
                chunk = market_holdings[i : i + chunk_size]
                yf_syms = [h["yf_symbol"] for h in chunk if h["yf_symbol"]]
                try:
                    batch_df = yf.download(
                        tickers=yf_syms if len(yf_syms) > 1 else yf_syms[0],
                        period="1y",
                        group_by="ticker",
                        auto_adjust=True,
                        threads=True,
                        progress=False,
                    )
                except Exception as exc:
                    logger.warning("Portfolio batch download error: %s", exc)
                    batch_df = pd.DataFrame()

                for h in chunk:
                    df = _extract_symbol_df(batch_df, h["yf_symbol"], single_ticker=(len(yf_syms) == 1))
                    if df is not None:
                        tech_by_sym[h["symbol"]] = analyze_technical(
                            df, benchmark_returns=bench, min_swing_pct=min_swing_pct
                        )
                    else:
                        tech_by_sym[h["symbol"]] = None
                    done_tech += 1

                pct = 8 + int((done_tech / max(total_mkt, 1)) * 42)
                self._update(
                    job_id,
                    completed=done_tech,
                    percent=min(50, pct),
                    message=f"Analyzed technical charts for {done_tech}/{total_mkt} portfolio stocks...",
                )

            # Stage 2: Concurrent fundamentals for all Equities
            equities = [h for h in holdings if h["asset_type"] == "Equity"]
            self._update(
                job_id,
                stage="fundamentals",
                completed=0,
                total=len(equities),
                percent=52,
                message=f"Checking quarterly results, ROE & reputation for {len(equities)} equity holdings...",
            )

            fund_by_sym: dict[str, dict[str, Any]] = {}
            done_fund = 0

            def _fetch_f(h: dict[str, Any]) -> tuple[str, dict[str, Any]]:
                sym = h["symbol"]
                tier = tier_lookup.get(sym, "NSE Listed")
                f = fetch_and_score_fundamentals(
                    symbol=sym,
                    index_tier=tier,
                    fallback_name=h["instrument"],
                    fallback_industry="Diversified",
                    use_cache=not force_refresh_fundamentals,
                )
                return sym, f

            with ThreadPoolExecutor(max_workers=8) as pool:
                futures = [pool.submit(_fetch_f, h) for h in equities]
                for fut in as_completed(futures):
                    try:
                        sym, fdata = fut.result()
                        fund_by_sym[sym] = fdata
                    except Exception as exc:
                        logger.debug("Portfolio fundamental error: %s", exc)
                    done_fund += 1
                    pct = 52 + int((done_fund / max(len(equities), 1)) * 44)
                    self._update(
                        job_id,
                        completed=done_fund,
                        percent=min(96, pct),
                        message=f"Evaluated fundamentals for {done_fund}/{len(equities)} companies...",
                    )

            # Stage 3: Assemble full enriched portfolio rows
            total_val_all = sum(h["cur_val"] for h in holdings) or 1.0
            enriched: list[dict[str, Any]] = []

            for h in holdings:
                sym = h["symbol"]
                tech = tech_by_sym.get(sym)
                fund = fund_by_sym.get(sym)
                weight_pct = round((h["cur_val"] / total_val_all) * 100.0, 2)
                action, action_rank = _classify_portfolio_action(h, tech, fund, min_swing_pct)

                chart_sc = tech["chart_score"] if tech else None
                fund_sc = fund["fundamental_score"] if fund else None
                composite = (
                    round((chart_sc * 0.52) + (fund_sc * 0.48), 1)
                    if (chart_sc is not None and fund_sc is not None)
                    else chart_sc
                )

                enriched.append(
                    {
                        **h,
                        "weight_pct": weight_pct,
                        "company_name": (fund["company_name"] if fund else h["instrument"]),
                        "sector": (
                            fund["sector"]
                            if fund
                            else ("ETF" if h["asset_type"] == "ETF" else "Mutual Fund" if h["asset_type"] == "Mutual Fund" else "Other")
                        ),
                        "index_tier": (
                            fund["index_tier"]
                            if fund
                            else ("ETF" if h["asset_type"] == "ETF" else "Mutual Fund" if h["asset_type"] == "Mutual Fund" else "NSE Listed")
                        ),
                        "reputation_tier": fund["reputation_tier"] if fund else h["asset_type"],
                        "market_cap_cr": fund["market_cap_cr"] if fund else None,
                        "live_price": tech["price"] if tech else h["ltp"],
                        "setup_type": tech["setup_type"] if tech else ("Fund / NAV" if h["asset_type"] == "Mutual Fund" else "Limited History"),
                        "setup_notes": tech["setup_notes"] if tech else "",
                        "rsi14": tech["rsi14"] if tech else None,
                        "rs_1m_pct": tech["rs_1m_pct"] if tech else None,
                        "entry_low": tech["entry_low"] if tech else None,
                        "entry_high": tech["entry_high"] if tech else None,
                        "stop_loss": tech["stop_loss"] if tech else None,
                        "stop_loss_pct": tech["stop_loss_pct"] if tech else None,
                        "target_1": tech["target_1"] if tech else None,
                        "expected_swing_pct": tech["expected_swing_pct"] if tech else None,
                        "target_2": tech["target_2"] if tech else None,
                        "risk_reward": tech["risk_reward"] if tech else None,
                        "weekly_trend": tech.get("weekly_trend") if tech else None,
                        "weekly_aligned": tech.get("weekly_aligned") if tech else None,
                        "roe_pct": fund["roe_pct"] if fund else None,
                        "earnings_growth_pct": fund["earnings_growth_pct"] if fund else None,
                        "revenue_growth_pct": fund["revenue_growth_pct"] if fund else None,
                        "profit_margin_pct": fund["profit_margin_pct"] if fund else None,
                        "trailing_pe": fund["trailing_pe"] if fund else None,
                        "analyst_consensus": fund["analyst_consensus"] if fund else "N/A",
                        "chart_score": chart_sc,
                        "fundamental_score": fund_sc,
                        "composite_score": composite,
                        "action": action,
                        "action_rank": action_rank,
                        "has_chart": bool(tech is not None),
                    }
                )

            # Default sort: Equities first by current value / action, then ETFs & MFs
            enriched.sort(
                key=lambda x: (
                    0 if x["asset_type"] == "Equity" else (1 if x["asset_type"] == "ETF" else 2),
                    x["action_rank"],
                    -(x["composite_score"] or 0.0),
                    -x["cur_val"],
                )
            )

            elapsed = round(time.time() - t0, 1)
            summary = _build_portfolio_summary(enriched, elapsed=elapsed)
            finished_at = datetime.now(timezone.utc).isoformat()

            self._update(
                job_id,
                status="completed",
                stage="done",
                percent=100,
                message=f"Portfolio analyzed in {elapsed}s — {summary['actions']['add_buy_more']} Add/Buy More · {summary['actions']['hold_strong']} Hold Strong · {summary['actions']['review_weak']} Review/Weak.",
                finished_at=finished_at,
                summary=summary,
                items=enriched,
            )

            snap = self.get_job(job_id)
            if snap:
                save_portfolio_state("latest_analysis", snap)

        except Exception as exc:
            logger.exception("Portfolio analysis job %s failed", job_id)
            self._update(
                job_id,
                status="failed",
                stage="error",
                error=str(exc),
                message=f"Portfolio analysis failed: {exc}",
                finished_at=datetime.now(timezone.utc).isoformat(),
            )


portfolio_manager = PortfolioJobManager()


def get_portfolio_snapshot() -> dict[str, Any]:
    """Return latest analyzed portfolio if available, otherwise return raw seeded holdings with summary."""
    holdings = ensure_default_portfolio()
    latest = get_portfolio_state("latest_analysis")
    if latest and latest.get("items"):
        return {
            "analyzed": True,
            "job": latest,
        }

    total_val = sum(h["cur_val"] for h in holdings) or 1.0
    raw_items = []
    for h in holdings:
        raw_items.append(
            {
                **h,
                "weight_pct": round((h["cur_val"] / total_val) * 100.0, 2),
                "company_name": h["instrument"],
                "sector": "ETF" if h["asset_type"] == "ETF" else ("Mutual Fund" if h["asset_type"] == "Mutual Fund" else "Pending Scan"),
                "index_tier": h["asset_type"],
                "reputation_tier": "Run Analysis",
                "market_cap_cr": None,
                "live_price": h["ltp"],
                "setup_type": "Not Scanned" if h["asset_type"] != "Mutual Fund" else "Fund / NAV",
                "setup_notes": "",
                "rsi14": None,
                "rs_1m_pct": None,
                "entry_low": None,
                "entry_high": None,
                "stop_loss": None,
                "stop_loss_pct": None,
                "target_1": None,
                "expected_swing_pct": None,
                "target_2": None,
                "risk_reward": None,
                "roe_pct": None,
                "earnings_growth_pct": None,
                "revenue_growth_pct": None,
                "profit_margin_pct": None,
                "trailing_pe": None,
                "analyst_consensus": "N/A",
                "chart_score": None,
                "fundamental_score": None,
                "composite_score": None,
                "action": "Mutual Fund" if h["asset_type"] == "Mutual Fund" else ("Core ETF" if h["asset_type"] == "ETF" else "Pending"),
                "action_rank": 6 if h["asset_type"] != "Equity" else 4,
                "has_chart": False,
            }
        )

    return {
        "analyzed": False,
        "job": {
            "job_id": "raw",
            "status": "completed",
            "stage": "raw",
            "message": "Portfolio loaded. Click 'Analyze Portfolio' to compute live charts, swing targets & quarterly results.",
            "percent": 0,
            "completed": 0,
            "total": len(raw_items),
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "error": None,
            "min_swing_pct": 5.0,
            "summary": _build_portfolio_summary(raw_items),
            "items": raw_items,
        },
    }


HOLDINGS_DEPENDENT_CACHE_KEYS: tuple[str, ...] = (
    "latest_analysis",
    "portfolio_sell_plan_v1",
    "portfolio_cfa_risk_v1",
    "portfolio_quant_lab_v1",
    "committee_review_v1",
    "unified_signal_v1",
    "live_shock_radar_v1",
    "omni_ml_latest_v1",
)


def invalidate_holdings_dependent_caches(warm_fast_engines: bool = True) -> list[str]:
    """Clear all portfolio-dependent derived caches whenever holdings change,
    preserving learned model weights, paper trading, alerts, and historical ledgers.
    Optionally warms fast composite engines (Unified Signal & Committee) in the background.
    """
    cleared: list[str] = []
    for key in HOLDINGS_DEPENDENT_CACHE_KEYS:
        save_portfolio_state(key, None)
        cleared.append(key)

    if warm_fast_engines:
        def _warm() -> None:
            try:
                from .unified_signal import compute_unified_signals
                compute_unified_signals(force_refresh=True)
            except Exception as exc:
                logger.warning("Background AUS warm after holdings update failed: %s", exc)
            try:
                from .committee import run_committee_review
                run_committee_review(force_refresh=True)
            except Exception as exc:
                logger.warning("Background Committee warm after holdings update failed: %s", exc)

        threading.Thread(target=_warm, daemon=True, name="holdings-cache-warm").start()

    return cleared


def import_portfolio_text(raw_text: str) -> dict[str, Any]:
    parsed = parse_holdings_text(raw_text)
    if not parsed:
        raise ValueError("Could not parse any valid holdings rows. Paste tab- or comma-separated Kite holdings.")
    prev = get_portfolio_state("holdings") or []
    prev_syms = {str(h.get("symbol", "")).upper() for h in prev}
    new_syms = {str(h.get("symbol", "")).upper() for h in parsed}
    save_portfolio_state("holdings", parsed)
    cleared = invalidate_holdings_dependent_caches(warm_fast_engines=True)
    return {
        "imported_count": len(parsed),
        "added_symbols": sorted(new_syms - prev_syms)[:20],
        "removed_symbols": sorted(prev_syms - new_syms)[:20],
        "invalidated_caches": cleared,
        "summary": _build_portfolio_summary(parsed),
    }


def get_portfolio_audit() -> dict[str, Any]:
    """
    Build a deep Portfolio Cleanup, Sector Concentration, Trailing-Stop Shield,
    Dust/Tail Positions & Weak-Laggards Rotation Audit from the latest portfolio snapshot.
    """
    snap = get_portfolio_snapshot()
    items = snap["job"]["items"]
    eq_items = [x for x in items if x["asset_type"] == "Equity"]
    total_eq_val = sum(x["cur_val"] for x in eq_items) or 1.0

    # 1. Sector Concentration Breakdown
    sec_map: dict[str, dict[str, Any]] = {}
    for x in eq_items:
        sec = x.get("sector") or "Other"
        if sec not in sec_map:
            sec_map[sec] = {"sector": sec, "cur_val": 0.0, "invested": 0.0, "pnl": 0.0, "count": 0}
        sec_map[sec]["cur_val"] += x["cur_val"]
        sec_map[sec]["invested"] += x["invested"]
        sec_map[sec]["pnl"] += x["pnl"]
        sec_map[sec]["count"] += 1

    sector_exposure = []
    for s in sec_map.values():
        w = round((s["cur_val"] / total_eq_val) * 100.0, 1)
        pnl_pct = round((s["pnl"] / s["invested"]) * 100.0, 1) if s["invested"] > 0 else 0.0
        sector_exposure.append(
            {
                "sector": s["sector"],
                "cur_val": round(s["cur_val"], 0),
                "weight_pct": w,
                "pnl": round(s["pnl"], 0),
                "pnl_pct": pnl_pct,
                "count": s["count"],
                "overweight": w >= 22.0,
            }
        )
    sector_exposure.sort(key=lambda r: -r["cur_val"])

    # 2. Big Winners Trailing Stop Shield (Net >= +50% and Cur Val >= ₹25,000)
    big_winners = []
    for x in eq_items:
        if x["net_chg_pct"] >= 50.0 and x["cur_val"] >= 25000:
            price = x.get("live_price") or x["ltp"]
            raw_sl = x.get("stop_loss")
            # Suggested trailing stop: tighter of structural SL or 10% below price
            trail_sl = round(max(raw_sl or (price * 0.90), price * 0.88), 2)
            protected_pnl = round((trail_sl - x["avg_cost"]) * x["qty"], 0)
            big_winners.append(
                {
                    "symbol": x["symbol"],
                    "instrument": x["instrument"],
                    "cur_val": round(x["cur_val"], 0),
                    "pnl": round(x["pnl"], 0),
                    "net_chg_pct": x["net_chg_pct"],
                    "live_price": price,
                    "suggested_trail_sl": trail_sl,
                    "trail_sl_dist_pct": round(((price - trail_sl) / price) * 100.0, 1) if price > 0 else 0.0,
                    "protected_profit": protected_pnl,
                    "chart_score": x.get("chart_score"),
                    "setup_type": x.get("setup_type"),
                }
            )
    big_winners.sort(key=lambda r: -r["pnl"])

    # 3. Tail / Dust Holdings (Cur Val < ₹15,000 or Weight < 0.15%)
    dust_positions = [
        {
            "symbol": x["symbol"],
            "instrument": x["instrument"],
            "qty": x["qty"],
            "cur_val": round(x["cur_val"], 0),
            "pnl": round(x["pnl"], 0),
            "net_chg_pct": x["net_chg_pct"],
            "weight_pct": x["weight_pct"],
        }
        for x in eq_items
        if x["cur_val"] < 15000
    ]
    dust_positions.sort(key=lambda r: r["cur_val"])

    # 4. Weak-Chart Laggards (Review / Weak AND in loss)
    weak_laggards = [
        {
            "symbol": x["symbol"],
            "instrument": x["instrument"],
            "sector": x.get("sector"),
            "cur_val": round(x["cur_val"], 0),
            "pnl": round(x["pnl"], 0),
            "net_chg_pct": x["net_chg_pct"],
            "chart_score": x.get("chart_score"),
            "fundamental_score": x.get("fundamental_score"),
            "setup_type": x.get("setup_type"),
        }
        for x in eq_items
        if x.get("action") == "Review / Weak" and x["pnl"] < 0
    ]
    weak_laggards.sort(key=lambda r: r["pnl"])  # biggest ₹ loss first

    return {
        "analyzed": snap["analyzed"],
        "total_equity_count": len(eq_items),
        "total_equity_val": round(total_eq_val, 0),
        "sector_exposure": sector_exposure,
        "big_winners": big_winners[:15],
        "big_winners_total_profit": round(sum(w["pnl"] for w in big_winners), 0),
        "dust_positions": dust_positions,
        "dust_total_val": round(sum(d["cur_val"] for d in dust_positions), 0),
        "weak_laggards": weak_laggards,
        "weak_laggards_capital": round(sum(w["cur_val"] for w in weak_laggards), 0),
        "weak_laggards_loss": round(sum(w["pnl"] for w in weak_laggards), 0),
    }
