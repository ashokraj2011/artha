import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd
import yfinance as yf

from .cache import get_portfolio_state, save_portfolio_state
from .cfa import compute_stock_cfa_analysis
from .fundamental import fetch_and_score_fundamentals
from .portfolio import get_holding_map, get_portfolio_audit
from .predictor import score_custom_symbols_with_ml
from .scanner import _extract_symbol_df, get_market_pulse
from .smart_money import fetch_shareholding_for_symbol
from .technical import analyze_technical
from .universe import get_universe_stocks

logger = logging.getLogger(__name__)

DARK_HORSES_STATE_KEY = "dark_horses_report_v1"

# Curated high-moat "Catch Them Young" niche small/mid-cap compounders
# (included even when below NIFTY 500 market-cap cutoff so Dark Horses & Omni-ML always track them)
YOUNG_NICHE_RADAR: list[dict[str, str]] = [
    {"symbol": "TIPSMUSIC", "yf_symbol": "TIPSMUSIC.NS", "name": "Tips Music Ltd", "industry": "Music IP & Digital Royalties", "sector": "Communication Services"},
    {"symbol": "BLUEJET", "yf_symbol": "BLUEJET.NS", "name": "Blue Jet Healthcare Ltd", "industry": "Contrast Media & Specialty Pharma", "sector": "Healthcare"},
    {"symbol": "SJS", "yf_symbol": "SJS.NS", "name": "SJS Enterprises Ltd", "industry": "Auto & Appliance Aesthetics / HMI", "sector": "Consumer Cyclical"},
    {"symbol": "GARFIBRES", "yf_symbol": "GARFIBRES.NS", "name": "Garware Technical Fibres Ltd", "industry": "Aquaculture & Technical Textiles", "sector": "Consumer Cyclical"},
    {"symbol": "TDPOWERSYS", "yf_symbol": "TDPOWERSYS.NS", "name": "TD Power Systems Ltd", "industry": "AC Generators & Data Center Power", "sector": "Industrials"},
    {"symbol": "SENORES", "yf_symbol": "SENORES.NS", "name": "Senores Pharmaceuticals Ltd", "industry": "Specialty Pharma & CDMO", "sector": "Healthcare"},
    {"symbol": "KRN", "yf_symbol": "KRN.NS", "name": "KRN Heat Exchanger & Refrigeration", "industry": "HVAC & Data Center Heat Exchangers", "sector": "Industrials"},
    {"symbol": "UNIMECH", "yf_symbol": "UNIMECH.NS", "name": "Unimech Aerospace & Manufacturing", "industry": "Aero-Engine Precision Tooling", "sector": "Industrials"},
    {"symbol": "ROLEXRINGS", "yf_symbol": "ROLEXRINGS.NS", "name": "Rolex Rings Ltd", "industry": "Precision Bearing Rings & Drivetrain", "sector": "Consumer Cyclical"},
    {"symbol": "HAPPYFORGE", "yf_symbol": "HAPPYFORGE.NS", "name": "Happy Forgings Ltd", "industry": "Heavy Precision Machined Forgings", "sector": "Industrials"},
    {"symbol": "AEROFLEX", "yf_symbol": "AEROFLEX.NS", "name": "Aeroflex Industries Ltd", "industry": "Precision Metallic Hoses & AI Liquid Cooling", "sector": "Industrials"},
    {"symbol": "RACLGEAR", "yf_symbol": "RACLGEAR.NS", "name": "RACL Geartech Ltd", "industry": "CNC Precision Gears (BMW/KTM/Kubota)", "sector": "Consumer Cyclical"},
    {"symbol": "HARSHA", "yf_symbol": "HARSHA.NS", "name": "Harsha Engineers International Ltd", "industry": "Precision Bearing Cages (Global Leader)", "sector": "Industrials"},
]


class DarkHorsesManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            return self._jobs.get(job_id)

    def get_latest(self) -> Optional[dict[str, Any]]:
        return get_portfolio_state(DARK_HORSES_STATE_KEY)

    def start_scan(self) -> dict[str, Any]:
        job_id = f"dh-{str(uuid.uuid4())[:10]}"
        job = {
            "job_id": job_id,
            "status": "running",
            "stage": "universe",
            "message": "Loading NIFTY 500 universe (excluding NIFTY 50 mega-caps)...",
            "percent": 5,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "error": None,
            "data": None,
        }
        with self._lock:
            self._jobs[job_id] = job

        t = threading.Thread(target=self._run, args=(job_id,), daemon=True)
        t.start()
        return {"job_id": job_id, "status": "running"}

    def _update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)

    def _run(self, job_id: str) -> None:
        t0 = time.time()
        try:
            # 1. Build non-NIFTY-50 universe from NIFTY 500 (~450 emerging & mid-cap stocks) + Young Niche Radar
            n50 = {s["symbol"].upper() for s in get_universe_stocks("nifty50")}
            n500 = get_universe_stocks("nifty500")
            candidates_meta = [s for s in n500 if s["symbol"].upper() not in n50]
            seen_syms = {s["symbol"].upper() for s in candidates_meta}
            for yr in YOUNG_NICHE_RADAR:
                if yr["symbol"].upper() not in seen_syms and yr["symbol"].upper() not in n50:
                    candidates_meta.append({
                        "symbol": yr["symbol"],
                        "yf_symbol": yr["yf_symbol"],
                        "company_name": yr["name"],
                        "industry": yr["industry"],
                        "index_tier": "Young Niche",
                    })
                    seen_syms.add(yr["symbol"].upper())
            total_universe = len(candidates_meta)

            pulse = get_market_pulse()
            bench = {
                "ret_1m": pulse.get("nifty_1m_pct", 0.0) or 0.0,
                "ret_3m": pulse.get("nifty_3m_pct", 0.0) or 0.0,
            }

            holding_map = get_holding_map()
            audit = get_portfolio_audit()
            overweight_sectors = {
                s["sector"] for s in audit.get("sector_exposure", []) if s.get("overweight")
            }
            underweight_sectors = {
                s["sector"] for s in audit.get("sector_exposure", []) if float(s.get("weight_pct") or 0) <= 6.5
            }

            # Pull latest cached order wins from Smart Money if available
            sm_state = get_portfolio_state("smart_money_venn_ml_v2") or {}
            order_map: dict[str, dict[str, Any]] = {}
            for it in sm_state.get("items", []):
                if it.get("has_confirmed_order"):
                    order_map[it["symbol"]] = {
                        "order_count": it.get("order_count", 0),
                        "total_order_cr": it.get("total_order_cr", 0.0),
                        "has_nse_filing": it.get("has_nse_filing", False),
                    }
            for ord_ev in sm_state.get("recent_orders", []):
                sym = str(ord_ev.get("symbol", "")).upper()
                if sym and sym not in order_map:
                    order_map[sym] = {
                        "order_count": 1,
                        "total_order_cr": float(ord_ev.get("value_cr") or 0.0),
                        "has_nse_filing": bool(ord_ev.get("is_nse_filing")),
                    }

            # 2. Stage 1: Batch Technical Scan across ~450 non-NIFTY-50 stocks
            self._update(
                job_id,
                stage="technical",
                percent=12,
                message=f"Scanning {total_universe} non-NIFTY-50 stocks for early coiled bases & pullbacks...",
            )

            inflection_pool: list[dict[str, Any]] = []
            chunk_size = 90
            processed = 0

            for start_i in range(0, total_universe, chunk_size):
                chunk = candidates_meta[start_i : start_i + chunk_size]
                yf_syms = [s["yf_symbol"] for s in chunk]
                try:
                    batch = yf.download(
                        tickers=" ".join(yf_syms),
                        period="1y",
                        interval="1d",
                        group_by="ticker",
                        auto_adjust=True,
                        threads=True,
                        progress=False,
                    )
                except Exception as exc:
                    logger.warning("Dark horses chunk error at %d: %s", start_i, exc)
                    batch = pd.DataFrame()

                for meta in chunk:
                    df = _extract_symbol_df(batch, meta["yf_symbol"], single_ticker=(len(yf_syms) == 1))
                    if df is not None and len(df) >= 120:
                        tech = analyze_technical(df, benchmark_returns=bench, min_swing_pct=5.0)
                        if tech is not None:
                            # Dark Horse Technical Inflection Filter:
                            # Clean base / pullback / reversal (NOT downtrend, NOT overbought spike!)
                            if (
                                tech["setup_type"] in ("Breakout Base", "Support Pullback", "Reversal Base", "Momentum Trend")
                                and 42.0 <= tech["rsi14"] <= 68.0
                                and tech.get("weekly_trend") in ("Bullish", "Recovering")
                                and tech["risk_reward"] >= 1.8
                                and tech["expected_swing_pct"] >= 5.0
                                and tech["avg_turnover_cr"] >= 4.0
                                and tech["chart_score"] >= 62.0
                            ):
                                inflection_pool.append({"meta": meta, "tech": tech})
                    processed += 1

                pct = 12 + int((processed / max(total_universe, 1)) * 32)
                self._update(
                    job_id,
                    percent=min(44, pct),
                    message=f"Technical inflection scan: {processed}/{total_universe} stocks ({len(inflection_pool)} coiled bases found)...",
                )

            # Rank inflection pool by chart_score + R:R + non-extended RSI sweet spot (50-63)
            inflection_pool.sort(
                key=lambda x: (
                    1 if x["tech"].get("weekly_aligned") else 0,
                    x["tech"]["chart_score"] + min(15.0, x["tech"]["risk_reward"] * 3.0) - abs(x["tech"]["rsi14"] - 56.0) * 0.4,
                ),
                reverse=True,
            )
            shortlist = inflection_pool[:34]

            # 3. Stage 2: Deep Fundamental + CFA Forensics + Stealth Shareholding on Top 34
            self._update(
                job_id,
                stage="forensics",
                percent=48,
                message=f"Running CFA Forensics (Piotroski, ROIC, DCF) & Stealth MF/FII checks on top {len(shortlist)} setups...",
            )

            enriched: list[dict[str, Any]] = []
            done_f = 0

            def _analyze_candidate(item: dict[str, Any]) -> Optional[dict[str, Any]]:
                meta = item["meta"]
                tech = item["tech"]
                sym = meta["symbol"].upper()

                fund = fetch_and_score_fundamentals(
                    symbol=sym,
                    index_tier="NIFTY 500",
                    fallback_name=meta.get("name", sym),
                    fallback_industry=meta.get("industry", "Diversified"),
                    use_cache=True,
                )
                mcap_cr = fund.get("market_cap_cr")
                # True Dark Horse market cap filter: ₹3,000 Cr to ₹85,000 Cr (skip mega-caps & tiny micro-caps)
                if mcap_cr is not None and (mcap_cr < 3000 or mcap_cr > 95000):
                    return None

                cfa = compute_stock_cfa_analysis(sym, tech["price"], fund)
                time.sleep(0.06)
                shp = fetch_shareholding_for_symbol(sym)
                return {"sym": sym, "meta": meta, "tech": tech, "fund": fund, "cfa": cfa, "shp": shp}

            with ThreadPoolExecutor(max_workers=5) as ex:
                futs = [ex.submit(_analyze_candidate, it) for it in shortlist]
                for fut in as_completed(futs):
                    done_f += 1
                    try:
                        res = fut.result()
                        if res:
                            enriched.append(res)
                    except Exception:
                        pass
                    if done_f % 6 == 0 or done_f == len(shortlist):
                        pct = 48 + int((done_f / max(len(shortlist), 1)) * 34)
                        self._update(
                            job_id,
                            percent=min(82, pct),
                            message=f"Completed CFA Forensics & Smart-Money audit: {done_f}/{len(shortlist)} candidates...",
                        )

            # 4. Stage 3: Score all shortlisted candidates with our trained 5Y AI Swing ML model
            self._update(
                job_id,
                stage="ml_scoring",
                percent=86,
                message=f"Scoring {len(enriched)} Dark Horse candidates with 5Y AI Swing ML model...",
            )
            syms_to_ml = [e["sym"] for e in enriched]
            ml_map = score_custom_symbols_with_ml(syms_to_ml) if syms_to_ml else {}

            # 5. Stage 4: Compute Dark Horse Score (0 - 100) & Stealth Archetype
            dark_horses: list[dict[str, Any]] = []
            for e in enriched:
                sym = e["sym"]
                tech = e["tech"]
                fund = e["fund"]
                cfa = e["cfa"] or {}
                shp = e["shp"] or {}
                val = cfa.get("valuation") or {}
                piot = cfa.get("piotroski") or {}
                forn = cfa.get("forensics") or {}
                ml_it = ml_map.get(sym) or {}
                ord_it = order_map.get(sym)

                piot_score = int(piot.get("score") or 5)
                cfa_score = float(cfa.get("cfa_score") or 55.0)
                cfa_grade = str(cfa.get("cfa_grade") or "B")
                mos_pct = val.get("margin_of_safety_pct")
                roic_pct = val.get("roic_pct")
                roic_spread = val.get("roic_wacc_spread_pct")
                sloan = forn.get("sloan_accrual_pct")
                pe = fund.get("trailing_pe")
                fwd_pe = fund.get("forward_pe")
                analyst_cnt = int(fund.get("analyst_count") or 0)
                rev_g = fund.get("revenue_growth_pct")
                earn_g = fund.get("earnings_growth_pct")
                sector = fund.get("sector") or "Diversified"

                # Exclude severe valuation bubbles / accounting red flags from Dark Horses
                if (pe is not None and pe > 80.0 and (fwd_pe is None or fwd_pe > 50.0)) or piot_score <= 4:
                    continue
                if sloan is not None and sloan > 8.5:
                    continue

                fii_qoq = float(shp.get("fii_qoq_chg") or 0.0)
                mf_qoq = float(shp.get("mf_qoq_chg") or 0.0)
                prom_qoq = float(shp.get("promoter_qoq_chg") or 0.0)
                pub_qoq = float(shp.get("public_qoq_chg") or 0.0)
                mf_buy = int(shp.get("mf_buying_count") or 0)
                mf_sell = int(shp.get("mf_selling_count") or 0)

                # Reject stocks with heavy promoter dumping
                if prom_qoq < -1.0:
                    continue

                # --- 5-Pillar Dark Horse Score (0 - 100) ---
                # P1: Stealth / Under-the-Radar Score (20%)
                stealth_pts = 50.0
                if analyst_cnt <= 8:
                    stealth_pts += 25.0
                elif analyst_cnt <= 14:
                    stealth_pts += 15.0
                elif analyst_cnt >= 25:
                    stealth_pts -= 12.0
                mcap_cr = fund.get("market_cap_cr")
                if mcap_cr and 5000 <= mcap_cr <= 35000:
                    stealth_pts += 15.0
                elif mcap_cr and mcap_cr <= 60000:
                    stealth_pts += 8.0
                if pub_qoq <= -0.25:
                    stealth_pts += 15.0  # Retail leaving while institutions enter!
                stealth_pts = max(10.0, min(100.0, stealth_pts))

                # P2: CFA Forensic & Valuation Value Score (28%)
                val_pts = cfa_score * 0.65
                if piot_score >= 7:
                    val_pts += 16.0
                elif piot_score >= 6:
                    val_pts += 8.0
                if mos_pct is not None and mos_pct >= 15:
                    val_pts += 18.0
                elif mos_pct is not None and mos_pct >= -10:
                    val_pts += 10.0
                if (fwd_pe is not None and 5 < fwd_pe <= 26) or (pe is not None and 5 < pe <= 28):
                    val_pts += 10.0
                if sloan is not None and sloan <= 0.5:
                    val_pts += 6.0
                val_pts = max(15.0, min(100.0, val_pts))

                # P3: Smart Money Stealth Accumulation Score (22%)
                sm_pts = 48.0
                if fii_qoq >= 0.25:
                    sm_pts += 18.0
                elif fii_qoq > 0:
                    sm_pts += 9.0
                elif fii_qoq <= -0.5:
                    sm_pts -= 10.0
                if mf_qoq >= 0.20 or (mf_buy >= 2 and mf_buy > mf_sell):
                    sm_pts += 20.0
                elif mf_qoq > 0 or mf_buy > mf_sell:
                    sm_pts += 10.0
                elif mf_qoq <= -0.35:
                    sm_pts -= 10.0
                if prom_qoq >= 0.05:
                    sm_pts += 16.0
                if pub_qoq <= -0.20:
                    sm_pts += 8.0
                sm_pts = max(15.0, min(100.0, sm_pts))

                # P4: Chart Inflection + AI Edge Score (22%)
                ai_prob = ml_it.get("ai_rebound_prob_pct")
                ai_edge = ml_it.get("ai_edge_pct")
                tech_pts = tech["chart_score"] * 0.72 + min(18.0, tech["risk_reward"] * 4.5)
                if tech.get("weekly_aligned"):
                    tech_pts += 8.0
                if ai_edge is not None:
                    tech_pts += max(-8.0, min(12.0, float(ai_edge) * 1.4))
                tech_pts = max(20.0, min(100.0, tech_pts))

                # P5: Catalyst & Portfolio Fit Score (8%)
                cat_pts = 55.0
                if ord_it:
                    cat_pts += 25.0
                if rev_g is not None and rev_g >= 18 and earn_g is not None and earn_g >= 18:
                    cat_pts += 18.0
                if sector in underweight_sectors:
                    cat_pts += 12.0
                elif sector in overweight_sectors:
                    cat_pts -= 12.0
                cat_pts = max(15.0, min(100.0, cat_pts))

                dh_score = round(
                    0.20 * stealth_pts + 0.28 * val_pts + 0.22 * sm_pts + 0.22 * tech_pts + 0.08 * cat_pts,
                    1,
                )

                # Assign clear Dark Horse Archetype
                if ord_it:
                    archetype = "Order-Backed Dark Horse"
                elif mos_pct is not None and mos_pct >= 12.0 and piot_score >= 7:
                    archetype = "Deep Value Stealth"
                elif (fii_qoq >= 0.25 or mf_qoq >= 0.20 or prom_qoq >= 0.05) and pub_qoq <= -0.15:
                    archetype = "Smart-Money Accumulation"
                elif (rev_g or 0) >= 15 and (roic_spread or 0) >= 4:
                    archetype = "Hidden Growth Compounder"
                else:
                    archetype = "Coiled Base Inflection"

                # Build concise Stealth Badges
                badges: list[str] = []
                if mos_pct is not None and mos_pct >= 12.0:
                    badges.append(f"Undervalued (+{mos_pct:.0f}% MoS)")
                if piot_score >= 7:
                    badges.append(f"Piotroski {piot_score}/9")
                if mf_qoq >= 0.15 or (mf_buy >= 2 and mf_buy > mf_sell):
                    badges.append(f"MFs Buying ({mf_buy}↑)")
                if fii_qoq >= 0.20:
                    badges.append(f"FII +{fii_qoq:.2f}%")
                if prom_qoq >= 0.05:
                    badges.append(f"Promoter +{prom_qoq:.2f}%")
                if pub_qoq <= -0.25:
                    badges.append(f"Retail Float {pub_qoq:.2f}%")
                if analyst_cnt <= 10:
                    badges.append(f"Low Coverage ({analyst_cnt} analysts)")
                if ord_it:
                    oc = ord_it["total_order_cr"]
                    badges.append(f"Order Win{f' ₹{oc:,.0f}Cr' if oc > 0 else ''}")
                if sector in underweight_sectors:
                    badges.append("Fills Portfolio Gap")

                dark_horses.append(
                    {
                        "symbol": sym,
                        "company_name": fund.get("company_name") or sym,
                        "sector": sector,
                        "industry": fund.get("industry") or "",
                        "market_cap_cr": round(float(mcap_cr), 0) if mcap_cr else None,
                        "is_owned": sym in holding_map,
                        "fills_portfolio_gap": sector in underweight_sectors,
                        "in_overweight_sector": sector in overweight_sectors,
                        "archetype": archetype,
                        "dark_horse_score": dh_score,
                        "badges": badges[:5],
                        # Technical & Trade Levels
                        "price": tech["price"],
                        "change_1d_pct": tech["change_1d_pct"],
                        "ret_1m_pct": tech["ret_1m_pct"],
                        "rs_1m_pct": tech["rs_1m_pct"],
                        "rsi14": tech["rsi14"],
                        "atr_pct": tech["atr_pct"],
                        "setup_type": tech["setup_type"],
                        "weekly_trend": tech.get("weekly_trend") or "Neutral",
                        "chart_score": tech["chart_score"],
                        "stop_loss": tech["stop_loss"],
                        "stop_loss_pct": tech["stop_loss_pct"],
                        "target_1": tech["target_1"],
                        "expected_swing_pct": tech["expected_swing_pct"],
                        "risk_reward": tech["risk_reward"],
                        # CFA & Fundamentals
                        "fundamental_score": fund.get("fundamental_score", 60.0),
                        "trailing_pe": pe,
                        "forward_pe": fwd_pe,
                        "roe_pct": fund.get("roe_pct"),
                        "rev_growth_pct": rev_g,
                        "earnings_growth_pct": earn_g,
                        "analyst_count": analyst_cnt,
                        "analyst_target_price": fund.get("analyst_target_price"),
                        "cfa_grade": cfa_grade,
                        "cfa_score": round(cfa_score, 0),
                        "intrinsic_value": val.get("intrinsic_value"),
                        "margin_of_safety_pct": mos_pct,
                        "valuation_verdict": val.get("verdict") or "N/A",
                        "roic_pct": roic_pct,
                        "roic_wacc_spread_pct": roic_spread,
                        "piotroski_score": piot_score,
                        "sloan_accrual_pct": sloan,
                        # Smart Money & AI
                        "fii_qoq_chg": fii_qoq,
                        "mf_qoq_chg": mf_qoq,
                        "mf_buying_count": mf_buy,
                        "mf_selling_count": mf_sell,
                        "mf_increasing": shp.get("mf_increasing", [])[:3],
                        "promoter_qoq_chg": prom_qoq,
                        "public_qoq_chg": pub_qoq,
                        "smart_money_signal": shp.get("smart_money_signal") or "Steady",
                        "ai_win_prob_pct": ai_prob,
                        "ai_edge_pct": ai_edge,
                        "has_order_win": bool(ord_it),
                    }
                )

            dark_horses.sort(
                key=lambda x: (x["dark_horse_score"], x["piotroski_score"], x["risk_reward"]),
                reverse=True,
            )

            archetype_counts: dict[str, int] = {}
            for d in dark_horses:
                archetype_counts[d["archetype"]] = archetype_counts.get(d["archetype"], 0) + 1

            payload = {
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "elapsed_seconds": round(time.time() - t0, 1),
                "universe_scanned": total_universe,
                "inflection_passed": len(inflection_pool),
                "qualified_count": len(dark_horses),
                "archetype_counts": archetype_counts,
                "items": dark_horses[:25],
            }

            save_portfolio_state(DARK_HORSES_STATE_KEY, payload)
            self._update(
                job_id,
                status="completed",
                stage="done",
                percent=100,
                message=f"Discovered {len(dark_horses)} verified Dark Horses from {total_universe} non-NIFTY-50 stocks in {payload['elapsed_seconds']}s.",
                finished_at=datetime.now(timezone.utc).isoformat(),
                data=payload,
            )
        except Exception as exc:
            logger.exception("Dark Horses scan failed")
            self._update(
                job_id,
                status="failed",
                stage="failed",
                error=str(exc),
                finished_at=datetime.now(timezone.utc).isoformat(),
            )


dark_horses_manager = DarkHorsesManager()
