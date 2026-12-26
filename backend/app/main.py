import logging
import resource
from typing import Optional

# NIFTY 500 engines download ~500 tickers in parallel (sockets + yfinance tz cache + SQLite);
# macOS launchd defaults to 256 open files, which caused 'unable to open database file'. Raise the soft limit.
try:
    _soft, _hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    _target = 8192 if _hard == resource.RLIM_INFINITY else min(8192, _hard)
    if _soft < _target:
        resource.setrlimit(resource.RLIMIT_NOFILE, (_target, _hard))
except Exception:
    pass

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .alerts import create_alert_rule, delete_alert_rule, evaluate_all_alerts, update_alert_rule
from .cache import get_latest_scan, init_db
from .cfa import compute_portfolio_cfa_risk
from .dark_horses import dark_horses_manager
from .fluid_dynamics import compute_fluid_dynamics
from .lead_lag import compute_lead_lag_radar, query_stock_lead_lag
from .master_rank import compute_master_leaderboard
from .model_feedback import get_model_feedback_report
from .omni_ml import compute_omni_ml_predictions
from .paper_trading import get_paper_dashboard, paper_scheduler
from .portfolio import (
    ensure_default_portfolio,
    get_portfolio_audit,
    get_portfolio_snapshot,
    import_portfolio_text,
    portfolio_manager,
)
from .predictor import get_latest_ml_prediction, predictor_manager
from .quant_lab import compute_nifty100_quant_lab, compute_portfolio_quant_lab, price_option_hedge
from .scanner import get_market_pulse, get_stock_deep_dive, scan_manager
from .sectors import get_sector_rotation
from .sell_engine import compute_portfolio_sell_plan
from .sentiment import get_market_buzz, save_x_bearer_token
from .smart_money import smart_money_manager
from .sync_all import sync_all_manager
from .timeseries_lab import analyze_timeseries_target, compute_timeseries_overview, get_timeseries_catalog
from .universe import list_universes
from .watchlist import (
    add_watchlist_item,
    delete_watchlist_item,
    list_watchlist_live,
    update_watchlist_item,
)
from .zerodha import (
    FRONTEND_APP_URL,
    disconnect_zerodha,
    get_zerodha_status,
    handle_zerodha_callback,
    save_zerodha_config,
    sync_zerodha_holdings,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title="NIFTY Swing Radar API",
    description="Technical + Fundamental Swing Trade Scanner for NSE NIFTY 50/100/200/500 stocks",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    ensure_default_portfolio()
    paper_scheduler.start()


@app.get("/api/paper")
def paper_dashboard() -> dict:
    try:
        return get_paper_dashboard()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Paper trading dashboard error: {exc}")


@app.post("/api/paper/run")
def paper_run_cycle() -> dict:
    return paper_scheduler.trigger_async(trigger="manual")


@app.post("/api/paper/preopen")
def paper_run_preopen() -> dict:
    return paper_scheduler.maybe_run_preopen(force=True)


@app.get("/api/paper/status")
def paper_status() -> dict:
    return {**paper_scheduler.status, "next_run": paper_scheduler.next_run_hint()}


class PaperAutoRequest(BaseModel):
    enabled: bool = True


@app.post("/api/paper/auto")
def paper_set_auto(req: PaperAutoRequest) -> dict:
    paper_scheduler.status["auto_enabled"] = bool(req.enabled)
    return {**paper_scheduler.status, "next_run": paper_scheduler.next_run_hint()}


@app.post("/api/paper/reset")
def paper_reset(confirm: bool = Query(default=False)) -> dict:
    if not confirm:
        raise HTTPException(status_code=400, detail="Pass confirm=true to wipe the paper trading arena")
    return paper_scheduler.reset()


@app.get("/api/model-feedback")
def model_feedback_report() -> dict:
    return get_model_feedback_report()


@app.get("/api/global-echo")
def global_echo(refresh: bool = Query(default=False)) -> dict:
    try:
        from .global_echo import compute_global_echo

        return compute_global_echo(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Global Overnight Echo error: {exc}")


@app.get("/api/committee")
def committee_review(refresh: bool = Query(default=False)) -> dict:
    try:
        from .committee import attach_ai_memos, run_committee_review

        return attach_ai_memos(run_committee_review(force_refresh=refresh, record_votes=True))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Investment Committee error: {exc}")


@app.post("/api/committee/memo/{symbol}")
def committee_ai_memo(symbol: str, force: bool = Query(default=False)) -> dict:
    from .committee import generate_ai_memo
    from .llm import LlmUnavailable

    try:
        return generate_ai_memo(symbol, force=force)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except LlmUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))


class CioPolicyRequest(BaseModel):
    mode: Optional[str] = None
    excluded_sectors: Optional[list[str]] = None
    target_holdings_count: Optional[int] = None
    max_single_stock_pct: Optional[float] = None
    max_actions_per_day: Optional[int] = None


@app.get("/api/committee/policy")
def get_committee_policy() -> dict:
    from .cio_brain import get_cio_policy

    return get_cio_policy()


@app.post("/api/committee/policy")
def update_committee_policy(req: CioPolicyRequest) -> dict:
    from .cio_brain import save_cio_policy
    from .committee import attach_ai_memos, run_committee_review

    try:
        save_cio_policy(req.model_dump(exclude_none=True))
        return attach_ai_memos(run_committee_review(force_refresh=True, record_votes=False))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"CIO Policy update error: {exc}")


@app.get("/api/evolution")
def evolution_status() -> dict:
    from .evolution_engine import get_evolution_report

    try:
        return get_evolution_report()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Evolution engine error: {exc}")


@app.post("/api/evolution/run")
def evolution_run(force_layer1: bool = Query(default=False)) -> dict:
    from .evolution_engine import run_evolution_cycle

    try:
        return run_evolution_cycle(force_layer1=force_layer1, trigger="manual")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Evolution run error: {exc}")


@app.get("/api/atlas")
def atlas_overview() -> dict:
    from .atlas import get_atlas_overview

    try:
        return get_atlas_overview()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Artha Atlas error: {exc}")


@app.get("/api/atlas/xray/{symbol}")
def atlas_stock_xray(symbol: str) -> dict:
    from .atlas import get_stock_xray

    try:
        return get_stock_xray(symbol)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Stock X-Ray error: {exc}")


@app.get("/api/quant/volume-pulse")
def quant_volume_pulse(refresh: bool = Query(default=False)) -> dict:
    from .volume_pulse import compute_volume_pulse

    try:
        return compute_volume_pulse(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"3-Day Volume Price Pulse error: {exc}")


@app.get("/api/living-exchange")
def living_exchange(refresh: bool = Query(default=False)) -> dict:
    from .living_exchange import compute_living_exchange

    try:
        return compute_living_exchange(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Living Exchange error: {exc}")


@app.get("/api/quant/neural-net")
def quant_neural_net(refresh: bool = Query(default=False)) -> dict:
    from .neural_net import compute_neural_pattern_net

    try:
        return compute_neural_pattern_net(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Neural Pattern Net error: {exc}")


@app.post("/api/quant/neural-net/feedback")
def quant_neural_net_feedback() -> dict:
    from .neural_net import adjust_neural_weights_from_feedback

    try:
        return adjust_neural_weights_from_feedback()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Neural feedback backprop error: {exc}")


@app.get("/api/beast")
def beast_status() -> dict:
    from .beast_evolution import get_beast_report

    try:
        return get_beast_report(run_mutations=False)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Beast Evolution error: {exc}")


@app.post("/api/beast/evolve")
def beast_evolve() -> dict:
    from .beast_evolution import get_beast_report

    try:
        return get_beast_report(run_mutations=True)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Beast Evolution run error: {exc}")


@app.get("/api/llm/status")
def llm_status_endpoint() -> dict:
    from .llm import llm_status

    return llm_status()


@app.get("/api/goal")
def goal_dashboard(refresh: bool = Query(default=False)) -> dict:
    from .goal_tracker import get_goal_dashboard, update_goal_tracker

    try:
        if refresh:
            update_goal_tracker()
        return get_goal_dashboard()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Goal Tracker error: {exc}")


class GoalSettingsRequest(BaseModel):
    annual_target_pct: Optional[float] = Field(default=None, ge=1, le=100)
    stretch_target_pct: Optional[float] = Field(default=None, ge=1, le=150)
    max_weekly_loss_rs: Optional[float] = Field(default=None, ge=0)
    max_drawdown_pct: Optional[float] = Field(default=None, ge=1, le=60)
    max_risk_per_trade_rs: Optional[float] = Field(default=None, ge=0)
    max_total_swing_risk_rs: Optional[float] = Field(default=None, ge=0)
    target_stock_count: Optional[int] = Field(default=None, ge=5, le=200)
    consolidate_per_week: Optional[int] = Field(default=None, ge=0, le=20)


@app.post("/api/goal/settings")
def goal_settings(req: GoalSettingsRequest) -> dict:
    from .goal_tracker import save_goal_settings

    return save_goal_settings(req.model_dump(exclude_none=True))


class GoalCheckRequest(BaseModel):
    week: str = Field(..., min_length=10, max_length=10)
    habit: str = Field(..., pattern="^(alerts|review)$")
    done: bool


@app.post("/api/goal/check")
def goal_check(req: GoalCheckRequest) -> dict:
    from .goal_tracker import set_manual_check

    return set_manual_check(req.week, req.habit, req.done)


class TradebookImportRequest(BaseModel):
    raw_text: str = Field(..., min_length=10)


@app.get("/api/coach")
def coach_report(refresh: bool = Query(default=False)) -> dict:
    try:
        from .behavior_coach import compute_coach_report

        return compute_coach_report(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Behaviour Coach error: {exc}")


@app.post("/api/coach/tradebook")
def coach_import_tradebook(req: TradebookImportRequest) -> dict:
    from .behavior_coach import import_tradebook

    try:
        return import_tradebook(req.raw_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/coach/clear")
def coach_clear_tradebook() -> dict:
    from .behavior_coach import clear_tradebook

    return clear_tradebook()


class ScanRequest(BaseModel):
    universe: str = Field(default="nifty200", description="nifty50 | nifty100 | nifty200 | nifty500")
    min_swing_pct: float = Field(default=5.0, ge=3.0, le=30.0)
    min_chart_score: float = Field(default=55.0, ge=0.0, le=95.0)
    min_fundamental_score: float = Field(default=55.0, ge=0.0, le=95.0)
    force_refresh_fundamentals: bool = Field(default=False)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "nifty-swing-radar"}


@app.get("/api/universes")
def universes() -> dict:
    return {"universes": list_universes()}


@app.get("/api/market-pulse")
def market_pulse(refresh: bool = Query(default=False)) -> dict:
    return get_market_pulse(force_refresh=refresh)


@app.post("/api/scan")
def start_scan(req: ScanRequest) -> dict:
    return scan_manager.start_scan(
        universe=req.universe,
        min_swing_pct=req.min_swing_pct,
        min_chart_score=req.min_chart_score,
        min_fundamental_score=req.min_fundamental_score,
        force_refresh_fundamentals=req.force_refresh_fundamentals,
    )


@app.get("/api/scan/latest")
def latest_scan(universe: Optional[str] = Query(default=None)) -> dict:
    data = get_latest_scan(universe=universe)
    if not data:
        return {"has_data": False, "scan": None}
    return {"has_data": True, "scan": data}


@app.get("/api/scan/{job_id}")
def scan_status(job_id: str) -> dict:
    job = scan_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Scan job not found")
    return job


@app.get("/api/stock/{symbol}")
def stock_detail(symbol: str, min_swing_pct: float = Query(default=5.0, ge=3.0, le=30.0)) -> dict:
    detail = get_stock_deep_dive(symbol, min_swing_pct=min_swing_pct)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Could not fetch market data for {symbol}")
    return detail


class PortfolioAnalyzeRequest(BaseModel):
    min_swing_pct: float = Field(default=5.0, ge=3.0, le=30.0)
    force_refresh_fundamentals: bool = Field(default=False)


class PortfolioImportRequest(BaseModel):
    raw_text: str = Field(..., min_length=10)


@app.get("/api/portfolio")
def get_portfolio() -> dict:
    return get_portfolio_snapshot()


@app.post("/api/portfolio/analyze")
def analyze_portfolio(req: PortfolioAnalyzeRequest) -> dict:
    return portfolio_manager.start_analysis(
        min_swing_pct=req.min_swing_pct,
        force_refresh_fundamentals=req.force_refresh_fundamentals,
    )


@app.get("/api/portfolio/analyze/{job_id}")
def portfolio_job_status(job_id: str) -> dict:
    job = portfolio_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Portfolio analysis job not found")
    return job


@app.post("/api/portfolio/import")
def import_portfolio(req: PortfolioImportRequest) -> dict:
    try:
        return import_portfolio_text(req.raw_text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class PredictTrainRequest(BaseModel):
    universe: str = Field(default="nifty500", description="nifty100 | nifty200 | nifty500 | sector_leaders")
    target_pct: float = Field(default=5.0, ge=3.0, le=15.0)
    stop_pct: float = Field(default=4.0, ge=2.0, le=10.0)
    horizon_days: int = Field(default=20, ge=10, le=45)


@app.get("/api/sectors")
def sector_rotation(refresh: bool = Query(default=False)) -> dict:
    return get_sector_rotation(force_refresh=refresh)


@app.get("/api/master-rank")
def master_rank() -> dict:
    return compute_master_leaderboard()


class XTokenRequest(BaseModel):
    token: str = Field(default="")


@app.get("/api/sentiment")
def market_sentiment(refresh: bool = Query(default=False)) -> dict:
    data = get_market_buzz(force_refresh=refresh)
    # Strip internal full by_symbol map from large payload (keep clean arrays)
    return {k: v for k, v in data.items() if k != "by_symbol"}


@app.post("/api/sentiment/x-token")
def configure_x_token(req: XTokenRequest) -> dict:
    return save_x_bearer_token(req.token)


@app.get("/api/portfolio/audit")
def portfolio_audit() -> dict:
    return get_portfolio_audit()


@app.get("/api/portfolio/sell-plan")
def portfolio_sell_plan(refresh: bool = Query(default=False)) -> dict:
    return compute_portfolio_sell_plan(force_refresh=refresh)


@app.get("/api/portfolio/cfa-risk")
def portfolio_cfa_risk(refresh: bool = Query(default=False)) -> dict:
    try:
        return compute_portfolio_cfa_risk(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


class WatchlistCreateRequest(BaseModel):
    symbol: str = Field(..., min_length=1)
    entry_price: float = Field(..., gt=0)
    target_price: float = Field(..., gt=0)
    stop_loss: float = Field(..., gt=0)
    qty: int = Field(default=10, ge=1)
    status: str = Field(default="watching")
    setup_type: str = Field(default="")
    notes: str = Field(default="")
    list_name: str = Field(default="")


class WatchlistUpdateRequest(BaseModel):
    status: Optional[str] = None
    entry_price: Optional[float] = None
    target_price: Optional[float] = None
    stop_loss: Optional[float] = None
    qty: Optional[int] = None
    exit_price: Optional[float] = None
    notes: Optional[str] = None
    list_name: Optional[str] = None


@app.get("/api/watchlist")
def get_watchlist() -> dict:
    return list_watchlist_live()


@app.post("/api/watchlist")
def create_watchlist(req: WatchlistCreateRequest) -> dict:
    return add_watchlist_item(
        symbol=req.symbol,
        entry_price=req.entry_price,
        target_price=req.target_price,
        stop_loss=req.stop_loss,
        qty=req.qty,
        status=req.status,
        setup_type=req.setup_type,
        notes=req.notes,
        list_name=req.list_name,
    )


@app.patch("/api/watchlist/{item_id}")
def patch_watchlist(item_id: str, req: WatchlistUpdateRequest) -> dict:
    updated = update_watchlist_item(
        item_id=item_id,
        status=req.status,
        entry_price=req.entry_price,
        target_price=req.target_price,
        stop_loss=req.stop_loss,
        qty=req.qty,
        exit_price=req.exit_price,
        notes=req.notes,
        list_name=req.list_name,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Watchlist item not found")
    return updated


@app.delete("/api/watchlist/{item_id}")
def remove_watchlist(item_id: str) -> dict:
    ok = delete_watchlist_item(item_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Watchlist item not found")
    return {"deleted": True}


class AlertRuleCreateRequest(BaseModel):
    symbol: str = Field(..., min_length=1)
    rule_type: str = Field(..., min_length=1)
    threshold: float
    note: str = Field(default="")
    severity: Optional[str] = None


class AlertRuleUpdateRequest(BaseModel):
    enabled: Optional[bool] = None
    acknowledged: Optional[bool] = None
    threshold: Optional[float] = None
    note: Optional[str] = None


@app.get("/api/alerts")
def get_alerts() -> dict:
    try:
        return evaluate_all_alerts()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Alerts evaluation error: {exc}")


@app.post("/api/alerts")
def add_alert(req: AlertRuleCreateRequest) -> dict:
    try:
        return create_alert_rule(
            symbol=req.symbol,
            rule_type=req.rule_type,
            threshold=req.threshold,
            note=req.note,
            severity=req.severity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/alerts/{rule_id}")
def patch_alert(rule_id: str, req: AlertRuleUpdateRequest) -> dict:
    updated = update_alert_rule(
        rule_id=rule_id,
        enabled=req.enabled,
        acknowledged=req.acknowledged,
        threshold=req.threshold,
        note=req.note,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    return updated


@app.delete("/api/alerts/{rule_id}")
def remove_alert(rule_id: str) -> dict:
    ok = delete_alert_rule(rule_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    return {"deleted": True}


@app.get("/api/predict/latest")
def latest_prediction() -> dict:
    data = get_latest_ml_prediction()
    if not data:
        return {"has_data": False, "prediction": None}
    return {"has_data": True, "prediction": data}


@app.post("/api/predict/train")
def train_predictor(req: PredictTrainRequest) -> dict:
    return predictor_manager.start_training(
        universe=req.universe,
        target_pct=req.target_pct,
        stop_pct=req.stop_pct,
        horizon_days=req.horizon_days,
    )


@app.get("/api/predict/{job_id}")
def prediction_job_status(job_id: str) -> dict:
    job = predictor_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="ML predictor job not found")
    return job


@app.get("/api/smart-money/latest")
def latest_smart_money() -> dict:
    data = smart_money_manager.get_latest()
    if not data:
        return {"has_data": False, "data": None}
    return {"has_data": True, "data": data}


@app.post("/api/smart-money/run")
def run_smart_money(force_refresh: bool = Query(default=False)) -> dict:
    return smart_money_manager.start_job(force_refresh=force_refresh)


@app.get("/api/smart-money/jobs/{job_id}")
def smart_money_job_status(job_id: str) -> dict:
    job = smart_money_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Smart Money & Venn ML job not found")
    return job


@app.get("/api/dark-horses/latest")
def latest_dark_horses() -> dict:
    data = dark_horses_manager.get_latest()
    if not data:
        return {"has_data": False, "data": None}
    return {"has_data": True, "data": data}


@app.post("/api/dark-horses/run")
def run_dark_horses() -> dict:
    return dark_horses_manager.start_scan()


@app.get("/api/dark-horses/jobs/{job_id}")
def dark_horses_job_status(job_id: str) -> dict:
    job = dark_horses_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Dark Horses scan job not found")
    return job


@app.get("/api/quant/portfolio")
def quant_portfolio_lab(refresh: bool = Query(default=False)) -> dict:
    try:
        return compute_portfolio_quant_lab(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Quant Math Lab error: {exc}")


@app.get("/api/quant/nifty100")
def quant_nifty100_lab(refresh: bool = Query(default=False)) -> dict:
    try:
        return compute_nifty100_quant_lab(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"NIFTY 100 Quant Math Lab error: {exc}")


@app.get("/api/quant/fluid-dynamics")
def quant_fluid_dynamics(refresh: bool = Query(default=False)) -> dict:
    try:
        return compute_fluid_dynamics(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Fluid Dynamics Lab error: {exc}")


@app.get("/api/quant/sde")
def quant_sde_lab(refresh: bool = Query(default=False)) -> dict:
    try:
        from .sde_lab import compute_sde_lab

        return compute_sde_lab(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Price Equations Lab error: {exc}")


@app.get("/api/quant/lead-lag")
def quant_lead_lag_radar(refresh: bool = Query(default=False)) -> dict:
    try:
        return compute_lead_lag_radar(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lead-Lag Echo Radar error: {exc}")


@app.get("/api/quant/lead-lag/{symbol}")
def quant_lead_lag_stock(symbol: str, refresh: bool = Query(default=False)) -> dict:
    try:
        return query_stock_lead_lag(symbol=symbol, force_refresh=refresh)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Stock Lead-Lag lookup error: {exc}")


@app.get("/api/quant/option-pricer")
def quant_option_pricer(
    strike_offset_pct: float = Query(default=-4.0, ge=-15.0, le=5.0),
    days_to_expiry: int = Query(default=30, ge=1, le=180),
    vix_pct: Optional[float] = Query(default=None, ge=5.0, le=60.0),
    hedge_coverage_pct: float = Query(default=100.0, ge=10.0, le=100.0),
) -> dict:
    lab = compute_portfolio_quant_lab(force_refresh=False)
    mi = lab.get("market_inputs", {})
    return price_option_hedge(
        spot=float(mi.get("nifty_spot", 24500.0)),
        vix_pct=float(vix_pct if vix_pct is not None else mi.get("india_vix", 14.5)),
        strike_offset_pct=strike_offset_pct,
        days_to_expiry=days_to_expiry,
        portfolio_equity_value=float(mi.get("equity_portfolio_value_rs", 15_000_000.0)),
        portfolio_beta=float(mi.get("portfolio_beta", 0.95)),
        hedge_coverage_pct=hedge_coverage_pct,
        rf_pct=float(mi.get("risk_free_pct", 7.0)),
    )


@app.get("/api/timeseries/catalog")
def timeseries_catalog() -> dict:
    return get_timeseries_catalog()


@app.get("/api/timeseries/overview")
def timeseries_overview(refresh: bool = Query(default=False)) -> dict:
    try:
        return compute_timeseries_overview(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Time-series overview error: {exc}")


@app.get("/api/timeseries/analyze")
def timeseries_analyze(
    target: str = Query(default="NIFTY50", min_length=1, max_length=32),
    period: str = Query(default="5y", pattern="^(2y|5y|10y)$"),
    refresh: bool = Query(default=False),
) -> dict:
    try:
        return analyze_timeseries_target(target=target, period=period, force_refresh=refresh)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Time-series analysis error: {exc}")


@app.get("/api/omni-ml")
def omni_ml_unified(refresh: bool = Query(default=False)) -> dict:
    try:
        return compute_omni_ml_predictions(force_refresh=refresh)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Omni-ML Meta-Predictor error: {exc}")


@app.post("/api/sync-all")
def start_sync_all() -> dict:
    return sync_all_manager.start_sync()


@app.get("/api/sync-all/{job_id}")
def sync_all_status(job_id: str) -> dict:
    job = sync_all_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Sync-All job not found")
    return job


class ZerodhaConfigRequest(BaseModel):
    api_key: str = Field(..., min_length=6, max_length=64)
    api_secret: str = Field(..., min_length=8, max_length=128)
    redirect_url: Optional[str] = Field(default=None, max_length=256)


@app.get("/api/zerodha/status")
def zerodha_status() -> dict:
    return get_zerodha_status()


@app.post("/api/zerodha/config")
def zerodha_save_config(req: ZerodhaConfigRequest) -> dict:
    try:
        return save_zerodha_config(req.api_key, req.api_secret, req.redirect_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/zerodha/callback", response_class=HTMLResponse)
def zerodha_oauth_callback(
    request_token: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
) -> HTMLResponse:
    if status != "success" or not request_token:
        return HTMLResponse(
            content=f"""<!doctype html><html><body style="background:#070B14;color:#fda4af;font-family:system-ui;padding:40px;text-align:center;">
            <h2>Zerodha Login Cancelled or Failed</h2>
            <p>No valid request_token was received. <a href="{FRONTEND_APP_URL}?zerodha=error" style="color:#38bdf8;">Return to Artha</a></p>
            </body></html>""",
            status_code=400,
        )
    try:
        res = handle_zerodha_callback(request_token)
        cnt = res["sync"]["total_holdings"]
        cash = res["sync"].get("available_cash_rs")
        cash_txt = f"₹{cash:,.0f}" if cash is not None else "synced"
        return HTMLResponse(
            content=f"""<!doctype html><html><head><meta http-equiv="refresh" content="1;url={FRONTEND_APP_URL}?zerodha=connected"></head>
            <body style="background:#070B14;color:#e2e8f0;font-family:system-ui;padding:48px;text-align:center;">
            <h2 style="color:#34d399;">Zerodha Kite Connected &amp; Synced!</h2>
            <p>Imported <strong>{cnt}</strong> live holdings (Available Cash: <strong>{cash_txt}</strong>).</p>
            <p style="color:#94a3b8;font-size:13px;">Redirecting back to Artha...</p>
            <a href="{FRONTEND_APP_URL}?zerodha=connected" style="color:#38bdf8;">Click here if not redirected</a>
            </body></html>"""
        )
    except Exception as exc:
        return HTMLResponse(
            content=f"""<!doctype html><html><body style="background:#070B14;color:#fda4af;font-family:system-ui;padding:40px;text-align:center;">
            <h2>Zerodha Sync Error</h2>
            <p>{str(exc)}</p>
            <a href="{FRONTEND_APP_URL}?zerodha=error" style="color:#38bdf8;">Return to Artha</a>
            </body></html>""",
            status_code=400,
        )


@app.post("/api/zerodha/sync")
def zerodha_sync_now() -> dict:
    try:
        return {"ok": True, "sync": sync_zerodha_holdings(), "status": get_zerodha_status()}
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Zerodha live sync failed: {exc}")


@app.post("/api/zerodha/disconnect")
def zerodha_disconnect(clear_credentials: bool = Query(default=False)) -> dict:
    return disconnect_zerodha(clear_credentials=clear_credentials)


# ---------------------------------------------------------------------------
# Live Shock & Catalyst Radar ("Why Is X Moving Today?" + Buy Reality-Check Veto)
# ---------------------------------------------------------------------------

@app.get("/api/shocks")
def live_shocks_endpoint(refresh: bool = Query(default=False)) -> dict:
    from .shock_radar import scan_live_shocks

    return scan_live_shocks(force_refresh=refresh)


@app.get("/api/shocks/why/{symbol}")
def stock_shock_why_endpoint(symbol: str) -> dict:
    from .shock_radar import investigate_stock_shock

    return investigate_stock_shock(symbol)


# ---------------------------------------------------------------------------
# Mutual Fund Holdings & Fresh-Buy Radar ("Who Is Buying What New?")
# ---------------------------------------------------------------------------

@app.get("/api/mf-radar")
def mf_radar_dashboard_endpoint() -> dict:
    from .mf_radar import get_mf_radar_dashboard, mf_radar_manager

    data = get_mf_radar_dashboard(include_news=True)
    data["scan_job"] = mf_radar_manager.latest_job()
    return data


@app.post("/api/mf-radar/scan")
def mf_radar_start_scan_endpoint(force: bool = Query(default=False)) -> dict:
    from .mf_radar import mf_radar_manager

    return mf_radar_manager.start_scan(force_refresh=force)


@app.get("/api/mf-radar/job/{job_id}")
def mf_radar_job_endpoint(job_id: str) -> dict:
    from .mf_radar import mf_radar_manager

    j = mf_radar_manager.get_job(job_id)
    if not j:
        raise HTTPException(status_code=404, detail="MF scan job not found")
    return j


@app.get("/api/mf-radar/stock/{symbol}")
def mf_radar_stock_endpoint(symbol: str, refresh: bool = Query(default=False)) -> dict:
    from .mf_radar import fetch_stock_mf_holdings

    return fetch_stock_mf_holdings(symbol, force_refresh=refresh)


# ---------------------------------------------------------------------------
# Genetic Algorithm Strategy Evolver (Loop #9 + Bot #12 `ga_alpha`)
# ---------------------------------------------------------------------------

@app.get("/api/quant/genetic")
def genetic_alpha_endpoint(refresh: bool = Query(default=False)) -> dict:
    from .genetic_algo import run_genetic_evolution

    return run_genetic_evolution(force_refresh=refresh)


@app.post("/api/quant/genetic/evolve")
def genetic_alpha_evolve_endpoint() -> dict:
    from .genetic_algo import run_genetic_evolution

    return run_genetic_evolution(force_refresh=True)


# ---------------------------------------------------------------------------
# 30-Industry Relative Strength (RS) Percentile Trend (WealthLab-style)
# ---------------------------------------------------------------------------

@app.get("/api/sectors/rs-trend")
def industry_rs_trend_endpoint(refresh: bool = Query(default=False)) -> dict:
    from .industry_rs import compute_industry_rs_trend

    return compute_industry_rs_trend(force_refresh=refresh)


# ---------------------------------------------------------------------------
# Artha Unified Signal (AUS) — evidence-weighted fusion of every engine
# ---------------------------------------------------------------------------

@app.get("/api/unified")
def unified_signal_endpoint(refresh: bool = Query(default=False)) -> dict:
    from .unified_signal import compute_unified_signal

    return compute_unified_signal(force_refresh=refresh)


@app.post("/api/unified/grade")
def unified_signal_grade_endpoint() -> dict:
    from .unified_signal import log_and_grade_unified

    return log_and_grade_unified()


# ---------------------------------------------------------------------------
# Weekly 3-Slot Tactical Swing Rotator (5-10% Swing / -3.5% Hard Stop)
# ---------------------------------------------------------------------------

@app.get("/api/rotator")
def weekly_rotator_endpoint(
    capital: float = Query(default=1_500_000.0, ge=100_000.0, le=50_000_000.0),
    refresh: bool = Query(default=False),
) -> dict:
    from .weekly_rotator import compute_weekly_rotator

    return compute_weekly_rotator(capital_inr=capital, force_refresh=refresh)


@app.post("/api/rotator/backtest")
def weekly_rotator_backtest_endpoint(refresh: bool = Query(default=True)) -> dict:
    from .weekly_rotator import run_rotator_backtest

    return run_rotator_backtest(force_refresh=refresh)
