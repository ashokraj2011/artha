import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd
import yfinance as yf

from .cache import get_latest_scan, save_scan_result
from .fundamental import fetch_and_score_fundamentals
from .technical import _safe_float, analyze_technical, build_chart_series, compute_indicators
from .universe import UNIVERSE_CONFIG, get_universe_stocks

logger = logging.getLogger(__name__)

# Short in-memory cache for benchmark / market pulse (5 min TTL)
_pulse_cache: dict[str, Any] = {"data": None, "ts": 0.0}
_pulse_lock = threading.Lock()


def _extract_symbol_df(batch_df: pd.DataFrame, yf_symbol: str, single_ticker: bool = False) -> Optional[pd.DataFrame]:
    if batch_df is None or batch_df.empty:
        return None
    try:
        if isinstance(batch_df.columns, pd.MultiIndex):
            level0 = batch_df.columns.get_level_values(0)
            level1 = batch_df.columns.get_level_values(1)
            if yf_symbol in level0:
                sub = batch_df[yf_symbol].copy()
            elif yf_symbol in level1:
                sub = batch_df.xs(yf_symbol, axis=1, level=1).copy()
            else:
                return None
        else:
            if not single_ticker:
                return None
            sub = batch_df.copy()

        needed = {"Open", "High", "Low", "Close", "Volume"}
        if not needed.issubset(set(sub.columns)):
            return None
        sub = sub[list(needed)].dropna(subset=["Close"])
        return sub if len(sub) >= 60 else None
    except Exception:
        return None


def get_market_pulse(force_refresh: bool = False) -> dict[str, Any]:
    """Fetch NIFTY 50 (^NSEI) and India VIX (^INDIAVIX) to gauge overall market regime."""
    with _pulse_lock:
        if not force_refresh and _pulse_cache["data"] and (time.time() - _pulse_cache["ts"]) < 300:
            return _pulse_cache["data"]

    result: dict[str, Any] = {
        "nifty_price": None,
        "nifty_change_pct": 0.0,
        "nifty_1m_pct": 0.0,
        "nifty_3m_pct": 0.0,
        "nifty_rsi": 50.0,
        "nifty_above_50ema": True,
        "nifty_above_200ema": True,
        "india_vix": None,
        "regime": "Neutral",
        "regime_note": "Standard swing risk management applies.",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        nsei = yf.download("^NSEI", period="1y", auto_adjust=True, progress=False)
        df = _extract_symbol_df(nsei, "^NSEI", single_ticker=True)
        if df is not None and len(df) >= 60:
            ind = compute_indicators(df)
            latest = ind.iloc[-1]
            prev = ind.iloc[-2]
            price = _safe_float(latest["Close"])
            prev_close = _safe_float(prev["Close"], price)
            ema20 = _safe_float(latest["EMA20"], price)
            ema50 = _safe_float(latest["EMA50"], price)
            ema200 = _safe_float(latest["EMA200"], price)
            rsi = _safe_float(latest["RSI14"], 50.0)
            ret_1m = _safe_float(((price / float(ind["Close"].iloc[-22])) - 1) * 100.0) if len(ind) >= 22 else 0.0
            ret_3m = _safe_float(((price / float(ind["Close"].iloc[-64])) - 1) * 100.0) if len(ind) >= 64 else 0.0

            result["nifty_price"] = price
            result["nifty_change_pct"] = _safe_float(((price - prev_close) / prev_close) * 100.0) if prev_close > 0 else 0.0
            result["nifty_1m_pct"] = ret_1m
            result["nifty_3m_pct"] = ret_3m
            result["nifty_rsi"] = rsi
            result["nifty_above_50ema"] = price > ema50
            result["nifty_above_200ema"] = price > ema200

            # Try India VIX
            vix_val = None
            try:
                vix_df = yf.download("^INDIAVIX", period="1mo", auto_adjust=True, progress=False)
                if vix_df is not None and not vix_df.empty:
                    if isinstance(vix_df.columns, pd.MultiIndex):
                        vix_close = vix_df["Close"].iloc[:, 0].dropna()
                    else:
                        vix_close = vix_df["Close"].dropna()
                    if len(vix_close) > 0:
                        vix_val = _safe_float(vix_close.iloc[-1])
            except Exception:
                pass
            result["india_vix"] = vix_val

            if price > ema50 and ema20 >= ema50 and (vix_val is None or vix_val < 18.5):
                result["regime"] = "Bullish"
                result["regime_note"] = "NIFTY 50 is in an uptrend above key EMAs — favorable environment for long swings."
            elif price > ema200 and (vix_val is None or vix_val < 22):
                result["regime"] = "Cautious"
                result["regime_note"] = "NIFTY 50 is consolidating — stick to high-quality pullbacks and strict stop-losses."
            else:
                result["regime"] = "Risk-Off"
                result["regime_note"] = "Broader market is weak or volatile — reduce position size and prioritize blue-chip defense."
    except Exception as exc:
        logger.warning("Market pulse fetch failed: %s", exc)

    with _pulse_lock:
        _pulse_cache["data"] = result
        _pulse_cache["ts"] = time.time()
    return result


def _build_why_buy(tech: dict[str, Any], fund: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    reasons.append(f"{tech['setup_type']}: +{tech['expected_swing_pct']:.1f}% target (R:R {tech['risk_reward']:.1f}x)")
    if tech["rs_1m_pct"] > 0:
        reasons.append(f"Outperforming NIFTY 50 by {tech['rs_1m_pct']:+.1f}% (1M)")
    if fund.get("earnings_growth_pct") is not None and fund["earnings_growth_pct"] >= 10:
        reasons.append(f"Strong results: {fund['earnings_growth_pct']:+.1f}% YoY profit growth")
    elif fund.get("revenue_growth_pct") is not None and fund["revenue_growth_pct"] >= 8:
        reasons.append(f"Steady growth: {fund['revenue_growth_pct']:+.1f}% YoY revenue")
    if fund.get("roe_pct") is not None and fund["roe_pct"] >= 14:
        reasons.append(f"High capital efficiency (ROE {fund['roe_pct']:.1f}%)")
    if fund.get("index_tier") in ("NIFTY 50", "NIFTY 100"):
        reasons.append(f"{fund['index_tier']} {fund.get('cap_category', 'Blue-Chip')}")
    return reasons[:4]


def _classify_verdict(
    composite: float,
    chart_score: float,
    fund_score: float,
    tech: dict[str, Any],
    min_swing_pct: float,
) -> tuple[str, int]:
    setup = tech["setup_type"]
    bad_setup = setup in ("Downtrend", "Extended / Overbought")
    if (
        not bad_setup
        and composite >= 73.0
        and chart_score >= 66.0
        and fund_score >= 66.0
        and tech["expected_swing_pct"] >= min_swing_pct
        and tech["risk_reward"] >= 1.5
    ):
        return "Buy Next", 1
    if (
        not bad_setup
        and composite >= 63.0
        and chart_score >= 56.0
        and fund_score >= 56.0
        and tech["expected_swing_pct"] >= min_swing_pct
        and tech["risk_reward"] >= 1.2
    ):
        return "Watchlist", 2
    return "Monitor", 3


class ScanJobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def start_scan(
        self,
        universe: str = "nifty200",
        min_swing_pct: float = 5.0,
        min_chart_score: float = 55.0,
        min_fundamental_score: float = 55.0,
        force_refresh_fundamentals: bool = False,
    ) -> dict[str, Any]:
        uid = universe.lower()
        if uid not in UNIVERSE_CONFIG:
            uid = "nifty200"

        job_id = str(uuid.uuid4())[:12]
        job_state = {
            "job_id": job_id,
            "status": "running",
            "universe": uid,
            "universe_name": UNIVERSE_CONFIG[uid]["name"],
            "stage": "initializing",
            "message": f"Loading {UNIVERSE_CONFIG[uid]['name']} constituents...",
            "percent": 2,
            "completed": 0,
            "total": 0,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "finished_at": None,
            "error": None,
            "params": {
                "universe": uid,
                "min_swing_pct": min_swing_pct,
                "min_chart_score": min_chart_score,
                "min_fundamental_score": min_fundamental_score,
            },
            "market_pulse": None,
            "summary": None,
            "results": [],
        }

        with self._lock:
            self._jobs[job_id] = job_state

        t = threading.Thread(
            target=self._run_scan_worker,
            args=(job_id, uid, min_swing_pct, min_chart_score, min_fundamental_score, force_refresh_fundamentals),
            daemon=True,
        )
        t.start()
        return {"job_id": job_id, "status": "running"}

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            return dict(job)

    def _update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kwargs)

    def _run_scan_worker(
        self,
        job_id: str,
        universe: str,
        min_swing_pct: float,
        min_chart_score: float,
        min_fundamental_score: float,
        force_refresh_fundamentals: bool,
    ) -> None:
        t0 = time.time()
        try:
            pulse = get_market_pulse(force_refresh=True)
            self._update(job_id, market_pulse=pulse)

            stocks = get_universe_stocks(universe)
            total_stocks = len(stocks)
            self._update(
                job_id,
                stage="technical",
                total=total_stocks,
                percent=8,
                message=f"Downloading 1Y price charts for {total_stocks} {UNIVERSE_CONFIG[universe]['name']} stocks...",
            )

            bench_returns = {
                "ret_1m": pulse.get("nifty_1m_pct", 0.0) or 0.0,
                "ret_3m": pulse.get("nifty_3m_pct", 0.0) or 0.0,
            }

            # Stage 1: Batch download OHLCV in chunks of 50
            chunk_size = 50
            tech_candidates: list[dict[str, Any]] = []
            processed_tech = 0

            for start_idx in range(0, total_stocks, chunk_size):
                chunk = stocks[start_idx : start_idx + chunk_size]
                yf_syms = [s["yf_symbol"] for s in chunk]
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
                    logger.warning("Batch download error at chunk %d: %s", start_idx, exc)
                    batch_df = pd.DataFrame()

                for stock in chunk:
                    df = _extract_symbol_df(batch_df, stock["yf_symbol"], single_ticker=(len(yf_syms) == 1))
                    if df is not None:
                        tech = analyze_technical(df, benchmark_returns=bench_returns, min_swing_pct=min_swing_pct)
                        if tech is not None:
                            tech_candidates.append({"meta": stock, "tech": tech})
                    processed_tech += 1

                pct = 8 + int((processed_tech / max(total_stocks, 1)) * 47)
                self._update(
                    job_id,
                    completed=processed_tech,
                    percent=min(55, pct),
                    message=f"Analyzed technical charts for {processed_tech}/{total_stocks} stocks...",
                )

            # Filter shortlist for Stage 2 fundamental & reputation deep-dive
            # Sort by chart_score and prioritize stocks meeting >= min_swing_pct and liquid turnover
            tech_candidates.sort(
                key=lambda x: (
                    1 if x["tech"]["expected_swing_pct"] >= min_swing_pct else 0,
                    x["tech"]["chart_score"],
                ),
                reverse=True,
            )

            # For NIFTY 50 scan all analyzed stocks; for NIFTY 100/200/500 take top 70 best chart setups
            max_fund_fetch = total_stocks if total_stocks <= 60 else 70
            shortlist = [
                c
                for c in tech_candidates
                if c["tech"]["chart_score"] >= max(45.0, min_chart_score - 12.0)
                and c["tech"]["avg_turnover_cr"] >= 5.0
            ][:max_fund_fetch]

            # Ensure we always inspect at least top 30 even in a rough market
            if len(shortlist) < min(30, len(tech_candidates)):
                shortlist = tech_candidates[: min(30, len(tech_candidates))]

            self._update(
                job_id,
                stage="fundamentals",
                completed=0,
                total=len(shortlist),
                percent=58,
                message=f"Evaluating quarterly results & company reputation for top {len(shortlist)} chart setups...",
            )

            combined_results: list[dict[str, Any]] = []
            done_fund = 0

            def _score_one(item: dict[str, Any]) -> dict[str, Any]:
                meta = item["meta"]
                tech = item["tech"]
                fund = fetch_and_score_fundamentals(
                    symbol=meta["symbol"],
                    index_tier=meta.get("index_tier", "NIFTY 500"),
                    fallback_name=meta.get("name", meta["symbol"]),
                    fallback_industry=meta.get("industry", "Diversified"),
                    use_cache=not force_refresh_fundamentals,
                )
                chart_sc = tech["chart_score"]
                fund_sc = fund["fundamental_score"]
                composite = round((chart_sc * 0.52) + (fund_sc * 0.48), 1)
                verdict, verdict_rank = _classify_verdict(composite, chart_sc, fund_sc, tech, min_swing_pct)
                why_buy = _build_why_buy(tech, fund)

                return {
                    "symbol": meta["symbol"],
                    "company_name": fund["company_name"],
                    "sector": fund["sector"],
                    "industry": fund["industry"],
                    "index_tier": fund["index_tier"],
                    "cap_category": fund["cap_category"],
                    "reputation_tier": fund["reputation_tier"],
                    "market_cap_cr": fund["market_cap_cr"],
                    "price": tech["price"],
                    "change_1d_pct": tech["change_1d_pct"],
                    "ret_1w_pct": tech["ret_1w_pct"],
                    "ret_1m_pct": tech["ret_1m_pct"],
                    "rs_1m_pct": tech["rs_1m_pct"],
                    "setup_type": tech["setup_type"],
                    "setup_notes": tech["setup_notes"],
                    "entry_low": tech["entry_low"],
                    "entry_high": tech["entry_high"],
                    "stop_loss": tech["stop_loss"],
                    "stop_loss_pct": tech["stop_loss_pct"],
                    "target_1": tech["target_1"],
                    "expected_swing_pct": tech["expected_swing_pct"],
                    "target_2": tech["target_2"],
                    "target_2_pct": tech["target_2_pct"],
                    "risk_reward": tech["risk_reward"],
                    "meets_min_swing": tech["meets_min_swing"],
                    "weekly_trend": tech.get("weekly_trend", "Neutral"),
                    "weekly_aligned": tech.get("weekly_aligned", False),
                    "rsi14": tech["rsi14"],
                    "ema20": tech["ema20"],
                    "ema50": tech["ema50"],
                    "ema200": tech["ema200"],
                    "vol_ratio": tech["vol_ratio"],
                    "up_down_vol_ratio": tech["up_down_vol_ratio"],
                    "avg_turnover_cr": tech["avg_turnover_cr"],
                    "revenue_growth_pct": fund["revenue_growth_pct"],
                    "earnings_growth_pct": fund["earnings_growth_pct"],
                    "profit_margin_pct": fund["profit_margin_pct"],
                    "roe_pct": fund["roe_pct"],
                    "debt_to_equity": fund["debt_to_equity"],
                    "trailing_pe": fund["trailing_pe"],
                    "analyst_consensus": fund["analyst_consensus"],
                    "analyst_count": fund["analyst_count"],
                    "chart_score": chart_sc,
                    "fundamental_score": fund_sc,
                    "composite_score": composite,
                    "verdict": verdict,
                    "verdict_rank": verdict_rank,
                    "why_buy": why_buy,
                }

            with ThreadPoolExecutor(max_workers=8) as pool:
                futures = [pool.submit(_score_one, item) for item in shortlist]
                for fut in as_completed(futures):
                    try:
                        combined_results.append(fut.result())
                    except Exception as exc:
                        logger.debug("Fundamental scoring failed: %s", exc)
                    done_fund += 1
                    pct = 58 + int((done_fund / max(len(shortlist), 1)) * 38)
                    self._update(
                        job_id,
                        completed=done_fund,
                        percent=min(96, pct),
                        message=f"Checked results & reputation for {done_fund}/{len(shortlist)} shortlisted companies...",
                    )

            # Rank cleanly: Verdict tier first, then Composite Score descending
            combined_results.sort(
                key=lambda r: (
                    r["verdict_rank"],
                    -r["composite_score"],
                    -r["expected_swing_pct"],
                )
            )

            for idx, r in enumerate(combined_results, start=1):
                r["rank"] = idx

            buy_next_count = sum(1 for r in combined_results if r["verdict"] == "Buy Next")
            watchlist_count = sum(1 for r in combined_results if r["verdict"] == "Watchlist")
            swing_qualified = sum(1 for r in combined_results if r["expected_swing_pct"] >= min_swing_pct)
            sectors = sorted({r["sector"] for r in combined_results if r.get("sector")})
            elapsed = round(time.time() - t0, 1)

            summary = {
                "universe": universe,
                "universe_name": UNIVERSE_CONFIG[universe]["name"],
                "total_scanned": total_stocks,
                "charts_analyzed": len(tech_candidates),
                "deep_evaluated": len(combined_results),
                "buy_next_count": buy_next_count,
                "watchlist_count": watchlist_count,
                "swing_qualified_count": swing_qualified,
                "min_swing_pct": min_swing_pct,
                "sectors": sectors,
                "elapsed_seconds": elapsed,
            }

            finished_at = datetime.now(timezone.utc).isoformat()
            self._update(
                job_id,
                status="completed",
                stage="done",
                percent=100,
                message=f"Scan complete in {elapsed}s — found {buy_next_count} Buy Next setups & {watchlist_count} Watchlist picks.",
                finished_at=finished_at,
                summary=summary,
                results=combined_results,
            )

            final_snapshot = self.get_job(job_id)
            if final_snapshot:
                save_scan_result(job_id, universe, final_snapshot["params"], final_snapshot)

        except Exception as exc:
            logger.exception("Scan job %s failed", job_id)
            self._update(
                job_id,
                status="failed",
                stage="error",
                error=str(exc),
                message=f"Scan failed: {exc}",
                finished_at=datetime.now(timezone.utc).isoformat(),
            )


scan_manager = ScanJobManager()


def get_stock_deep_dive(symbol: str, min_swing_pct: float = 5.0) -> Optional[dict[str, Any]]:
    """Fetch complete candlestick history, indicators, swing plan, and fundamentals for one stock."""
    import re
    raw_sym = symbol.strip().upper().replace(".NS", "")
    clean_sym = re.sub(r"-(BE|BZ|SM|BL|IL)$", "", raw_sym)
    yf_sym = f"{clean_sym}.NS"

    df_raw = yf.download(yf_sym, period="1y", auto_adjust=True, progress=False)
    df = _extract_symbol_df(df_raw, yf_sym, single_ticker=True)
    if df is None:
        return None

    pulse = get_market_pulse()
    bench = {
        "ret_1m": pulse.get("nifty_1m_pct", 0.0) or 0.0,
        "ret_3m": pulse.get("nifty_3m_pct", 0.0) or 0.0,
    }
    tech = analyze_technical(df, benchmark_returns=bench, min_swing_pct=min_swing_pct)
    if tech is None:
        return None

    candles = build_chart_series(df, days=240)

    # Determine index tier if known
    index_tier = "NSE Listed"
    for uid, tier_label in (("nifty50", "NIFTY 50"), ("nifty100", "NIFTY 100"), ("nifty200", "NIFTY 200"), ("nifty500", "NIFTY 500")):
        try:
            u_list = get_universe_stocks(uid)
            if any(x["symbol"] == clean_sym for x in u_list):
                index_tier = tier_label
                break
        except Exception:
            continue

    fund = fetch_and_score_fundamentals(symbol=clean_sym, index_tier=index_tier, use_cache=True)
    composite = round((tech["chart_score"] * 0.52) + (fund["fundamental_score"] * 0.48), 1)
    verdict, _ = _classify_verdict(composite, tech["chart_score"], fund["fundamental_score"], tech, min_swing_pct)
    why_buy = _build_why_buy(tech, fund)

    from .cfa import compute_stock_cfa_analysis
    from .portfolio import get_holding_map
    from .predictor import get_latest_ml_prediction
    from .quant_lab import compute_stock_quant_math
    from .screener import fetch_screener_profile
    from .sentiment import get_stock_live_sentiment
    from .smart_money import fetch_shareholding_for_symbol

    holding_map = get_holding_map()
    holding = holding_map.get(raw_sym) or holding_map.get(clean_sym)
    screener = fetch_screener_profile(clean_sym, fund, tech)
    live_sentiment = get_stock_live_sentiment(clean_sym, fund.get("company_name", clean_sym))
    cfa_analysis = compute_stock_cfa_analysis(clean_sym, tech["price"], fund)
    try:
        shp_flows = fetch_shareholding_for_symbol(clean_sym)
    except Exception:
        shp_flows = None

    # Optional AI prior win probability if this symbol was scored in latest ML run
    ai_prob_prior = None
    try:
        latest_ml = get_latest_ml_prediction()
        if latest_ml and latest_ml.get("predictions"):
            for pred in latest_ml["predictions"]:
                wp = pred.get("ml_win_prob_pct") if pred.get("ml_win_prob_pct") is not None else pred.get("win_probability")
                if pred.get("symbol") == clean_sym and wp is not None:
                    ai_prob_prior = float(wp) / 100.0
                    break
    except Exception:
        ai_prob_prior = None

    quant_math = compute_stock_quant_math(
        symbol=clean_sym,
        df=df,
        tech=tech,
        fund=fund,
        cfa=cfa_analysis,
        ai_prob=ai_prob_prior,
    )

    return {
        "symbol": clean_sym,
        "verdict": verdict,
        "composite_score": composite,
        "why_buy": why_buy,
        "technical": tech,
        "fundamental": fund,
        "screener": screener,
        "cfa": cfa_analysis,
        "quant": quant_math,
        "sentiment": live_sentiment,
        "smart_money": shp_flows,
        "candles": candles,
        "holding": holding,
    }
