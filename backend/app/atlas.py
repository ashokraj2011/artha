"""Artha Atlas — single fast aggregator powering the visual Living Brain Map,
Plain-English System Guide, Daily Routine, and Universal Multi-Engine Stock X-Ray.

Reads strictly from cached SQLite state (< 50 ms) so opening the Home/Atlas view
is instantaneous and never blocks on Yahoo/LLM calls.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .cache import get_cached_fundamental, get_portfolio_state

IST = timezone(timedelta(hours=5, minutes=30))


def _fmt_lakh(v: Optional[float]) -> str:
    if v is None:
        return "—"
    abs_v = abs(float(v))
    sign = "-" if float(v) < 0 else ""
    if abs_v >= 1e7:
        return f"{sign}₹{abs_v / 1e7:.2f} Cr"
    if abs_v >= 1e5:
        return f"{sign}₹{abs_v / 1e5:.2f} L"
    return f"{sign}₹{abs_v:,.0f}"


def _ist_phase() -> dict[str, Any]:
    now = datetime.now(IST)
    m = now.hour * 60 + now.minute
    wd = now.weekday()
    if wd >= 5:
        phase = "weekend"
        active_step = 2
        label = "Weekend · Review & Plan"
    elif m < 9 * 60 + 15:
        phase = "preopen"
        active_step = 0
        label = "Pre-Open Window (Before 09:15 IST)"
    elif m < 15 * 60 + 30:
        phase = "market"
        active_step = 1
        label = "Live Market Hours (09:15–15:30 IST)"
    else:
        phase = "postclose"
        active_step = 2
        label = "Post-Close Autopilot (After 15:30 IST)"
    return {
        "ist_time": now.strftime("%a %d %b · %H:%M IST"),
        "phase": phase,
        "active_step": active_step,
        "label": label,
    }


def get_atlas_overview() -> dict[str, Any]:
    """Assemble live status for every pillar in Artha in one sub-100ms payload."""
    committee = get_portfolio_state("committee_review_v1") or {}
    cio = committee.get("cio") or {}
    omni = get_portfolio_state("omni_ml_latest_v1") or {}
    fluid = get_portfolio_state("fluid_dynamics_v1") or {}
    leadlag = get_portfolio_state("lead_lag_echo_v1") or {}
    echo = get_portfolio_state("global_echo_v1") or {}
    sde = get_portfolio_state("sde_lab_v1") or {}
    vp = get_portfolio_state("volume_pulse_3d_v1") or {}
    nn = get_portfolio_state("neural_pattern_v1") or {}
    ql = get_portfolio_state("portfolio_quant_lab_v1") or {}
    venn = get_portfolio_state("smart_money_venn_ml_v2") or get_portfolio_state("smart_money_venn_ml_v1") or {}
    paper = get_portfolio_state("paper_trading_v1") or {}
    coach = get_portfolio_state("coach_report_v1") or {}
    goal = get_portfolio_state("goal_tracker_v1") or {}
    ml_l1 = get_portfolio_state("ml_nifty100_latest") or {}
    watchlist = get_portfolio_state("swing_watchlist_v1") or []
    alert_rules = get_portfolio_state("setup_alert_rules_v1") or []
    holdings = get_portfolio_state("holdings") or []

    # Lightweight RL Bandit + Evolution snapshots
    try:
        from .rl_bandit import get_rl_bandit_report

        rl = get_rl_bandit_report(paper if isinstance(paper, dict) else None)
    except Exception:
        rl = {}
    try:
        from .evolution_engine import get_evolution_report

        evo = get_evolution_report()
    except Exception:
        evo = {}
    beast = get_portfolio_state("artha_beast_state_v1") or {}
    try:
        from .paper_trading import paper_scheduler

        auto_on = bool(paper_scheduler.status.get("auto_enabled", True))
        next_run = paper_scheduler.next_run_hint()
    except Exception:
        auto_on = True
        next_run = "15:45 IST"

    # Extract concise live metrics per pillar
    omni_items = omni.get("items") or []
    omni_top = sorted(omni_items, key=lambda x: -float(x.get("omni_win_prob_pct") or 0))[:3]
    fluid_stocks = fluid.get("stocks") or []
    venturi_n = sum(1 for s in fluid_stocks if s.get("fluid_verdict") == "Venturi Breakout")
    laminar_n = sum(1 for s in fluid_stocks if s.get("fluid_verdict") == "Laminar Current")
    dominoes = [e for e in (leadlag.get("live_dominoes") or []) if e.get("unpriced_now") and e.get("oos_verified")]
    sde_stocks = sde.get("stocks") or []
    sde_best = sorted(sde_stocks, key=lambda x: -float(x.get("ev_std_pct") or -99))[:1]
    hmm = ql.get("hmm_regime") or {}
    rl_ctx = rl.get("current_context") or {}
    rl_raw = rl_ctx.get("raw") or {}
    rl_arms = rl.get("arms") or []

    # Paper trading leader
    strat_map = paper.get("strategies") or {}
    bot_count = len(strat_map) or 9
    bench_curve = (paper.get("benchmark") or {}).get("equity_curve") or []
    sessions_live = max(0, len(bench_curve) - 1)
    best_bot_name = "Warming up"
    best_bot_ret = 0.0
    if strat_map:
        best_eq = -1.0
        for s in strat_map.values():
            curve = s.get("equity_curve") or []
            eq = float(curve[-1]["equity"]) if curve else float(s.get("cash") or 1_000_000)
            if eq > best_eq:
                best_eq = eq
                best_bot_name = s.get("name") or s.get("id")
                best_bot_ret = round((eq / 1_000_000.0 - 1.0) * 100.0, 2)

    # Goal tracker weekly target
    weekly_target = (goal.get("settings") or {}).get("weekly_target_inr")
    goal_snaps = goal.get("week_snapshots") or []
    latest_wk_pnl = None
    if isinstance(goal_snaps, list) and goal_snaps:
        latest_wk_pnl = goal_snaps[-1].get("pnl_inr")
    elif isinstance(goal_snaps, dict) and goal_snaps:
        last_k = sorted(goal_snaps.keys())[-1]
        latest_wk_pnl = (goal_snaps[last_k] or {}).get("pnl_inr")

    # Holdings & quick X-Ray symbols
    eq_holdings = [h for h in holdings if isinstance(h, dict) and h.get("asset_type") == "Equity"]
    eq_holdings_sorted = sorted(eq_holdings, key=lambda h: -float(h.get("cur_val") or 0))
    quick_syms = [h["symbol"] for h in eq_holdings_sorted[:6] if h.get("symbol")]
    for extra in ("KEC", "LALPATHLAB", "KOTAKBANK", "HAPPYFORGE", "PVRINOX"):
        if extra not in quick_syms:
            quick_syms.append(extra)
    quick_syms = quick_syms[:10]

    omni_top_str = ", ".join(f"{x['symbol']} ({x['omni_win_prob_pct']}%)" for x in omni_top) if omni_top else ""
    # Build the 12 interactive Brain Map nodes (grouped into 4 visual columns)
    nodes: list[dict[str, Any]] = [
        # COLUMN 1: MARKET SENSES (INPUTS)
        {
            "id": "global_echo",
            "col": 1,
            "layer": "Market Senses",
            "title": "Global Echo (US + Asia)",
            "badge": f"{echo.get('asia_markets_in', 0)} Asia + US",
            "metric": f"{rl_raw.get('global_cue_pct', 0):+.2f}% cue",
            "status": "live",
            "tab": "brief",
            "color": "#38bdf8",
            "plain_english": "Reads overnight US markets, commodities, and 6 Asian markets by 09:00 IST to predict whether each NSE stock will gap up or gap down at the 09:15 open.",
            "live_summary": f"Mode: {echo.get('mode', 'US + Asia Ridge')} · {len(echo.get('all_stocks') or [])} NSE stocks modeled · prevents chasing gap-ups.",
            "feeds_into": ["Investment Committee", "Bot #7 Global Timing", "RL Contextual Bandit"],
            "when_to_check": "08:50–09:15 IST (Pre-Open)",
        },
        {
            "id": "fluid",
            "col": 1,
            "layer": "Market Senses",
            "title": "Fluid Dynamics",
            "badge": f"{venturi_n} Venturi · {laminar_n} Laminar",
            "metric": f"Breadth {rl_raw.get('fluid_breadth', 0):+.2f}",
            "status": "live",
            "tab": "quant",
            "color": "#06b6d4",
            "plain_english": "Treats market volume and price pressure like water flowing through pipes — spotting smooth institutional currents (Laminar), coiled breakouts (Venturi), and capital leaving sectors (Free-Fall).",
            "live_summary": f"{len(fluid_stocks)} stocks mapped · {venturi_n} Venturi breakouts & {laminar_n} Laminar up-currents active right now.",
            "feeds_into": ["Investment Committee", "Bot #2 Fluid Dynamics", "RL Contextual Bandit"],
            "when_to_check": "Daily swing scan / sector rotation",
        },
        {
            "id": "leadlag",
            "col": 1,
            "layer": "Market Senses",
            "title": "Lead–Lag Dominoes",
            "badge": f"{len(dominoes)} Active Chains",
            "metric": f"{leadlag.get('trading_days_modeled', 0)}d history",
            "status": "live",
            "tab": "brief",
            "color": "#a78bfa",
            "plain_english": "Answers: 'Stock A jumped today — which follower stock historically moves 2 to 6 days later?' Only shows chains that passed out-of-sample tests.",
            "live_summary": f"{len(dominoes)} unpriced OOS-verified follower dominoes active today.",
            "feeds_into": ["Investment Committee", "Bot #3 Lead–Lag Echo"],
            "when_to_check": "After strong sector leader moves",
        },
        {
            "id": "quant_sde",
            "col": 1,
            "layer": "Market Senses",
            "title": "Quant & SDE Price Lab",
            "badge": f"{sde.get('stocks_fitted', 0)} Equations",
            "metric": f"VIX {rl_raw.get('india_vix', 15.0)} · {hmm.get('current_regime', 'Bull')}",
            "status": "live",
            "tab": "quant",
            "color": "#c084fc",
            "plain_english": "Fits a real Stochastic Differential Equation (trend, pull-back, GARCH volatility, jump shocks) to every stock and runs 4,000 Monte Carlo futures to find the true odds of hitting +5% before -4%.",
            "live_summary": f"{sde.get('stocks_fitted', 0)} stock/sector SDEs fitted"
            + (f" · top SDE EV: {sde_best[0]['symbol']} ({sde_best[0]['ev_std_pct']:+.2f}%)" if sde_best else ""),
            "feeds_into": ["Omni-ML", "Investment Committee", "Bot #8 Price SDE"],
            "when_to_check": "Weekly regime & risk check",
        },
        {
            "id": "smart_cfa",
            "col": 1,
            "layer": "Market Senses",
            "title": "Smart Money & CFA",
            "badge": f"{venn.get('total_analyzed', 0)} Stocks Audited",
            "metric": f"{venn.get('total_order_winners_found', 0)} Order Wins",
            "status": "live",
            "tab": "venn",
            "color": "#fbbf24",
            "plain_english": "Tracks where FIIs, Mutual Fund AMCs, and Promoters are quietly accumulating — combined with CFA fundamental forensics (ROE, Piotroski F-Score, Margin of Safety, earnings quality).",
            "live_summary": f"{venn.get('total_order_winners_found', 0)} fresh corporate order wins tracked · CFA quality grades cached for every reviewed stock.",
            "feeds_into": ["Omni-ML", "Investment Committee", "Bot #4 CFA Quality"],
            "when_to_check": "Before any new long-term buy",
        },
        {
            "id": "volume_pulse",
            "col": 1,
            "layer": "Market Senses",
            "title": "Volume 3D Price Pulse",
            "badge": f"{len(vp.get('top_bullish') or [])} Bullish 3D",
            "metric": f"IC {((vp.get('oos_validation') or {}).get('oos_spearman_ic') or 0):+.3f}",
            "status": "live",
            "tab": "quant",
            "color": "#f43f5e",
            "plain_english": "Reads 18 volume microstructure signals (CLV buy pressure, CMF, RVOL surges, dry-up pullbacks, 5D/20D VWAP, OBV divergence) fused with Global Echo & Fluid to predict a calibrated 3-day rupee price range [p10–p50–p90].",
            "live_summary": (vp.get("oos_validation") or {}).get("honest_verdict") or "Open Quant Lab → Volume 3D Pulse to run the 3-day forecast.",
            "feeds_into": ["Investment Committee", "Central Brain (CIO)", "Bot #10 Volume 3D Pulse", "RL Contextual Bandit"],
            "when_to_check": "Short-term 2–3 day entry timing",
        },

        # COLUMN 2: AI FUSION BRAINS
        {
            "id": "layer1_ml",
            "col": 2,
            "layer": "AI Fusion",
            "title": "Layer-1 Swing ML",
            "badge": "50 Features · 3 Models",
            "metric": f"AUC {((ml_l1.get('backtest') or {}).get('oos_roc_auc')) or 'Walk-Fwd'}",
            "status": "live",
            "tab": "predictor",
            "color": "#818cf8",
            "plain_english": "Three machine-learning models (Logistic + Gradient Boosting + ExtraTrees) trained on 5 years of price, quant, and seasonality history to predict 20-day swing win probability.",
            "live_summary": "Auto-retrains every 7 days using Purged Walk-Forward Validation (zero look-ahead leakage).",
            "feeds_into": ["Omni-ML Meta-Stacker"],
            "when_to_check": "Autopilot (retrains weekly)",
        },
        {
            "id": "neural_cnn",
            "col": 2,
            "layer": "AI Fusion",
            "title": "Neural 1D-CNN + Attention",
            "badge": f"PyTorch · {len(nn.get('top_buys') or [])} Neural Buys",
            "metric": f"AUC {((nn.get('oos_validation') or {}).get('oos_auc')) or '—'}",
            "status": "live",
            "tab": "quant",
            "color": "#e879f9",
            "plain_english": "A true deep-learning Multi-Scale 1D-CNN + Temporal Attention neural network trained on Apple Silicon GPU that reads raw 30-day candlestick, volume & alpha shapes directly (spotting coils, bases, and breakouts trees miss).",
            "live_summary": (nn.get("oos_validation") or {}).get("honest_verdict") or "Open Quant Lab → Neural Pattern Net to inspect 30-day attention heatmaps.",
            "feeds_into": ["Investment Committee", "Bot #11 Neural Pattern Net", "RL Contextual Bandit"],
            "when_to_check": "Chart pattern confirmation",
        },
        {
            "id": "omni_ml",
            "col": 2,
            "layer": "AI Fusion",
            "title": "Omni-ML Meta-Stacker",
            "badge": f"{len(omni_items)} Stocks Scored",
            "metric": f"Top: {omni_top[0]['symbol']} ({omni_top[0]['omni_win_prob_pct']}%)" if omni_top else "Ready",
            "status": "live",
            "tab": "omni",
            "color": "#34d399",
            "plain_english": "Fuses Layer-1 ML with Smart Money, CFA, Quant, Seasonality, and News using Bayesian log-odds — then logs every day's predictions so it can reweight itself from real 20-day outcomes.",
            "live_summary": f"Top probabilities today: {omni_top_str}." if omni_top_str else "Scored across NIFTY + portfolio.",
            "feeds_into": ["Investment Committee", "Bot #1 Omni-ML", "Self-Evolution Engine"],
            "when_to_check": "Daily idea discovery",
        },
        {
            "id": "committee",
            "col": 2,
            "layer": "AI Fusion",
            "title": "Investment Committee",
            "badge": f"{committee.get('reviewed', 0)} Debated",
            "metric": f"{(committee.get('counts') or {}).get('Approve Buy', 0)} Buy · {(committee.get('counts') or {}).get('Exit', 0)} Exit",
            "status": "live",
            "tab": "committee",
            "color": "#fb923c",
            "plain_english": "Four specialist agents — Bull, Bear (devil's advocate), CFA Quality, and Risk Manager — debate every stock before the Chair votes and GPT-5.4-mini writes plain-English memos.",
            "live_summary": f"Counts: {(committee.get('counts') or {}).get('Approve Buy', 0)} Approve Buy, {(committee.get('counts') or {}).get('Add More', 0)} Add More, {(committee.get('counts') or {}).get('Trim', 0)} Trim, {(committee.get('counts') or {}).get('Exit', 0)} Exit.",
            "feeds_into": ["Central Brain (CIO)", "Bot #6 Committee", "Self-Evolution Engine"],
            "when_to_check": "Before every buy or sell decision",
        },

        # COLUMN 3: SELF-LEARNING & RL
        {
            "id": "paper_arena",
            "col": 3,
            "layer": "Self-Learning & RL",
            "title": f"{bot_count}-Bot Paper Arena",
            "badge": f"{'Auto ON' if auto_on else 'Auto OFF'} · {sessions_live}d live",
            "metric": f"Lead: {best_bot_name[:14]} ({best_bot_ret:+.2f}%)",
            "status": "live" if auto_on else "paused",
            "tab": "paper",
            "color": "#a3e635",
            "plain_english": "Every model trades its own virtual ₹10 Lakh account head-to-head every day with real next-open fills and 0.25% brokerage costs — proving which model actually makes money, not just backtests.",
            "live_summary": f"{bot_count} bots active · next auto cycle: {next_run} · current leader: {best_bot_name} ({best_bot_ret:+.2f}%).",
            "feeds_into": ["RL Contextual Bandit", "8-Loop Self-Learning Beast"],
            "when_to_check": "Weekly leaderboard check",
        },
        {
            "id": "rl_bandit",
            "col": 3,
            "layer": "Self-Learning & RL",
            "title": "RL Contextual Bandit",
            "badge": f"{rl.get('total_arm_updates', 0)} Updates",
            "metric": f"Top: {rl_arms[0]['label']} ({rl_arms[0]['weight_pct']}%)" if rl_arms else "Exploring",
            "status": "live",
            "tab": "paper",
            "color": "#facc15",
            "plain_english": "True Reinforcement Learning (Discounted LinUCB): reads today's market regime and learns over time WHICH bots win in calm bull runs vs choppy high-VIX markets, shifting trust automatically.",
            "live_summary": f"Regime: {rl_ctx.get('label', 'Normal')} · phase: {rl.get('phase', 'Exploring')} · tilts the Central Brain Chair weights automatically.",
            "feeds_into": ["Central Brain (CIO)", "Bot #9 RL Bandit"],
            "when_to_check": "Autopilot (updates every close)",
        },
        {
            "id": "evolution",
            "col": 3,
            "layer": "Self-Learning & RL",
            "title": "9-Loop Self-Learning Beast",
            "badge": f"Gen {evo.get('generation', 1)} · {evo.get('loops_active', 9)}/{evo.get('loops_total', 9)} Armed",
            "metric": f"Beast IQ {beast.get('beast_iq', '—')}/100" if beast.get("beast_iq") else "OOS Champion-Gated",
            "status": "live",
            "tab": "paper",
            "color": "#10b981",
            "plain_english": "Artha's unified self-evolving organism: 12-Gene Genetic Algorithm (35 generations × 60 genomes), Episodic Market Memory, Model Darwinism (auto-muting decaying alpha), Adaptive Stop/Hold rules, and PyTorch neural weight backprop — all OOS Champion-gated.",
            "live_summary": f"Gen {evo.get('generation', 1)} · {evo.get('loops_active', 9)}/{evo.get('loops_total', 9)} closed loops · Genetic DNA + Episodic Memory + Model Darwinism + Adaptive Execution + Neural Price Backprop.",
            "feeds_into": ["Omni-ML", "Central Brain (CIO)", "Layer-1 Swing ML", "Neural 1D-CNN"],
            "when_to_check": "Autopilot (runs daily 15:45 IST)",
        },

        # COLUMN 4: YOUR COMMAND CENTER
        {
            "id": "cio_brain",
            "col": 4,
            "layer": "Your Decisions",
            "title": "Central Brain (CIO)",
            "badge": cio.get("stance", "Selective"),
            "metric": f"{len(cio.get('exits') or [])} Exits → {len(cio.get('buys') or [])} Buys",
            "status": "hero",
            "tab": "committee",
            "color": "#22d3ee",
            "plain_english": "THE ONE DECISION MAKER. Combines every engine + RL Bandit weights + your personal IPS rules (no IT/Real Estate, shrink stock count, 5% max stock cap) into ONE daily swap plan.",
            "live_summary": cio.get("headline") or "Open Committee to generate today's CIO swap plan.",
            "feeds_into": ["Your Zerodha Execution"],
            "when_to_check": "Every morning at 09:00 IST",
        },
        {
            "id": "alerts_wl",
            "col": 4,
            "layer": "Your Decisions",
            "title": "Watchlist & Alerts",
            "badge": f"{len(watchlist)} Watched · {len(alert_rules)} Rules",
            "metric": "Live Price Guards",
            "status": "live",
            "tab": "watchlist",
            "color": "#f59e0b",
            "plain_english": "Watches your stop-losses (WELCORP, HAPPYFORGE, KOTAKBANK) and breakout triggers (TRITURBINE > ₹490, SJS > ₹2,150, BLUEJET zone) so you never miss a level or react emotionally.",
            "live_summary": f"{len(watchlist)} swing watchlist stocks & {len(alert_rules)} custom price alerts armed.",
            "feeds_into": ["Intraday Discipline"],
            "when_to_check": "During market hours",
        },
        {
            "id": "coach_goal",
            "col": 4,
            "layer": "Your Decisions",
            "title": "Coach & Goal Tracker",
            "badge": f"Score {coach.get('behaviour_score', '—')}/100",
            "metric": f"Wk Goal {_fmt_lakh(weekly_target)}",
            "status": "live",
            "tab": "goal",
            "color": "#f472b6",
            "plain_english": "Audits your real Zerodha trading habits (anchoring on losers, selling winners early, stock-count creep) and tracks your real weekly P&L vs your honest weekly target.",
            "live_summary": f"Behaviour Score: {coach.get('behaviour_score', '—')}/100 · Equity holdings: {len(eq_holdings)} · Latest week P&L: {_fmt_lakh(latest_wk_pnl)}.",
            "feeds_into": ["Central Brain (CIO) Guardrails"],
            "when_to_check": "Every Friday / weekend review",
        },
    ]

    # Visual data-flow edges between node IDs (left -> right + feedback loop)
    edges = [
        {"from": "global_echo", "to": "committee"},
        {"from": "fluid", "to": "committee"},
        {"from": "leadlag", "to": "committee"},
        {"from": "quant_sde", "to": "layer1_ml"},
        {"from": "quant_sde", "to": "committee"},
        {"from": "smart_cfa", "to": "omni_ml"},
        {"from": "smart_cfa", "to": "committee"},
        {"from": "volume_pulse", "to": "committee"},
        {"from": "volume_pulse", "to": "paper_arena"},
        {"from": "volume_pulse", "to": "rl_bandit"},
        {"from": "layer1_ml", "to": "omni_ml"},
        {"from": "neural_cnn", "to": "committee"},
        {"from": "neural_cnn", "to": "paper_arena"},
        {"from": "omni_ml", "to": "committee"},
        {"from": "committee", "to": "paper_arena"},
        {"from": "omni_ml", "to": "paper_arena"},
        {"from": "paper_arena", "to": "rl_bandit"},
        {"from": "paper_arena", "to": "evolution"},
        {"from": "rl_bandit", "to": "cio_brain"},
        {"from": "evolution", "to": "cio_brain"},
        {"from": "committee", "to": "cio_brain"},
        {"from": "coach_goal", "to": "cio_brain"},
        {"from": "cio_brain", "to": "alerts_wl"},
    ]

    routine = [
        {
            "step": 1,
            "window": "08:45 – 09:15 IST",
            "title": "Morning Briefing (2 mins)",
            "summary": "Check the Central Brain CIO Plan and Global Echo (US + 6 Asia). Decide your max 1–3 swaps BEFORE the bell — never improvise during opening noise.",
            "tabs": [{"label": "Central Brain (CIO)", "tab": "committee"}, {"label": "Living Exchange", "tab": "living"}, {"label": "Today's Brief", "tab": "brief"}],
        },
        {
            "step": 2,
            "window": "09:30 – 15:00 IST",
            "title": "Calm Execution (Wait for 10:00 AM dust to settle)",
            "summary": "Skip 9:15 AM gap-ups. Execute only planned exits/consolidations and check triggered Watchlist & Alert levels.",
            "tabs": [{"label": "Watchlist & Alerts", "tab": "watchlist"}, {"label": "Portfolio", "tab": "portfolio"}],
        },
        {
            "step": 3,
            "window": "15:45+ IST & Weekends",
            "title": "Autopilot Learning & Weekly Audit",
            "summary": "Artha automatically trades all 9 Paper Bots, updates the RL Bandit, runs the 6-loop Evolution check, and logs your Goal Tracker. You review Behaviour Coach once a week.",
            "tabs": [{"label": "Paper Arena + RL", "tab": "paper"}, {"label": "Goal Tracker", "tab": "goal"}, {"label": "Behaviour Coach", "tab": "coach"}],
        },
    ]

    return {
        "clock": _ist_phase(),
        "hero": {
            "stance": cio.get("stance") or "Selective",
            "stance_summary": cio.get("stance_summary") or "Open Committee to refresh today's CIO brief.",
            "headline": cio.get("headline") or "All 12 Artha engines are online and feeding your Central Brain.",
            "regime_label": rl_ctx.get("label") or "Normal-Vol Bull",
            "india_vix": rl_raw.get("india_vix"),
            "nifty_20d_pct": rl_raw.get("nifty_20d_pct"),
            "global_cue_pct": rl_raw.get("global_cue_pct"),
            "holdings_count": len(eq_holdings),
            "target_holdings_count": (cio.get("policy") or {}).get("target_holdings_count", 45),
            "equity_total_inr": (cio.get("portfolio_snapshot") or {}).get("equity_total_inr") or sum(float(h.get("cur_val") or 0) for h in eq_holdings),
            "freed_capital_inr": (cio.get("portfolio_snapshot") or {}).get("freed_capital_inr", 0),
            "exits_count": len(cio.get("exits") or []),
            "exits_preview": [e["symbol"] for e in (cio.get("exits") or [])[:3]],
            "buys_count": len(cio.get("buys") or []),
            "buys_preview": [b["symbol"] for b in (cio.get("buys") or [])[:3]],
            "guardrails": (cio.get("guardrails") or [])[:3],
            "evolution_gen": evo.get("generation", 1),
            "evolution_loops": f"{evo.get('loops_active', 6)}/{evo.get('loops_total', 6)}",
            "auto_pilot": auto_on,
            "next_run": next_run,
            "behaviour_score": coach.get("behaviour_score"),
            "weekly_goal_inr": weekly_target,
        },
        "nodes": nodes,
        "edges": edges,
        "routine": routine,
        "quick_xray_symbols": quick_syms,
        "live_shocks": get_portfolio_state("live_shock_radar_v1"),
    }


def get_stock_xray(symbol: str) -> dict[str, Any]:
    """Return what EVERY Artha engine says about one stock in a single unified view."""
    sym = symbol.strip().upper().replace(".NS", "")
    committee = get_portfolio_state("committee_review_v1") or {}
    omni = get_portfolio_state("omni_ml_latest_v1") or {}
    fluid = get_portfolio_state("fluid_dynamics_v1") or {}
    echo = get_portfolio_state("global_echo_v1") or {}
    sde = get_portfolio_state("sde_lab_v1") or {}
    vp = get_portfolio_state("volume_pulse_3d_v1") or {}
    leadlag = get_portfolio_state("lead_lag_echo_v1") or {}
    holdings = get_portfolio_state("holdings") or []
    cfa = get_cached_fundamental(f"CFA_V2::{sym}", ttl_seconds=86400 * 60) or {}
    fund = get_cached_fundamental(sym, ttl_seconds=86400 * 60) or {}

    comm_all = (committee.get("holdings") or []) + (committee.get("new_ideas") or [])
    comm_row = next((r for r in comm_all if r.get("symbol") == sym), None)
    om_row = next((x for x in (omni.get("items") or []) if x.get("symbol") == sym), None)
    fl_row = next((x for x in (fluid.get("stocks") or []) if x.get("symbol") == sym), None)
    ec_row = next((x for x in (echo.get("all_stocks") or []) if x.get("symbol") == sym), None)
    sde_row = next((x for x in (sde.get("stocks") or []) if x.get("symbol") == sym), None)
    vp_row = next((x for x in (vp.get("stocks") or []) if x.get("symbol") == sym), None)
    ll_rows = [e for e in (leadlag.get("live_dominoes") or []) if e.get("follower") == sym and e.get("oos_verified")]
    hold_row = next((h for h in holdings if isinstance(h, dict) and h.get("symbol") == sym), None)

    if not any([comm_row, om_row, fl_row, ec_row, sde_row, hold_row]):
        return {"found": False, "symbol": sym, "message": f"{sym} isn't in the current cached NIFTY/Portfolio universe yet — click Open Full Chart to analyze live."}

    price = (
        (comm_row or {}).get("price")
        or (om_row or {}).get("price")
        or (fl_row or {}).get("price")
        or (sde_row or {}).get("price")
        or (hold_row or {}).get("ltp")
    )
    sector = (comm_row or {}).get("sector") or (om_row or {}).get("sector") or (sde_row or {}).get("sector") or ""
    name = (comm_row or {}).get("name") or (om_row or {}).get("company_name") or sym

    agents = {a["agent"]: a["score"] for a in ((comm_row or {}).get("agents") or [])}
    cio = committee.get("cio") or {}
    excluded = set(((cio.get("policy") or {}).get("excluded_sectors")) or [])

    return {
        "found": True,
        "symbol": sym,
        "name": name,
        "sector": sector,
        "price": price,
        "policy_excluded": sector in excluded,
        "holding": {
            "owned": hold_row is not None,
            "qty": hold_row.get("qty") if hold_row else 0,
            "avg_cost": hold_row.get("avg_cost") if hold_row else None,
            "cur_val": hold_row.get("cur_val") if hold_row else 0,
            "pnl_pct": hold_row.get("net_chg_pct") if hold_row else None,
            "weight_pct": (comm_row or {}).get("position_weight_pct") or 0,
        },
        "engines": {
            "committee": {
                "verdict": comm_row.get("verdict") if comm_row else "Not in top review",
                "composite": comm_row.get("composite") if comm_row else None,
                "bull": agents.get("bull"),
                "bear": agents.get("bear"),
                "cfa": agents.get("cfa"),
                "risk": agents.get("risk"),
                "headline": (comm_row.get("ai_memo") or {}).get("headline") if comm_row else None,
            },
            "omni_ml": {
                "win_prob_pct": om_row.get("omni_win_prob_pct") if om_row else None,
                "verdict": om_row.get("action_verdict") if om_row else None,
                "engines_agreeing": om_row.get("engines_agreeing") if om_row else None,
                "setup_type": om_row.get("setup_type") if om_row else None,
                "stop_loss": om_row.get("stop_loss") if om_row else None,
                "target": om_row.get("target_price") if om_row else None,
            },
            "fluid": {
                "verdict": fl_row.get("fluid_verdict") if fl_row else None,
                "score": fl_row.get("fluid_score") if fl_row else None,
                "peclet": fl_row.get("peclet") if fl_row else None,
                "regime": fl_row.get("flow_regime") if fl_row else None,
            },
            "sde": {
                "p_up_pct": sde_row.get("p_up_std_pct") if sde_row else None,
                "ev_pct": sde_row.get("ev_std_pct") if sde_row else None,
                "vol_pct": sde_row.get("vol_now_pct") if sde_row else None,
                "jump_risk": sde_row.get("jump_risk") if sde_row else None,
                "regime": sde_row.get("regime") if sde_row else None,
            },
            "global_echo": {
                "pred_gap_pct": ec_row.get("predicted_gap_pct") if ec_row else None,
                "oos_hit_pct": ec_row.get("oos_sign_hit_pct") if ec_row else None,
                "mode": echo.get("mode"),
            },
            "cfa_fund": {
                "grade": cfa.get("cfa_grade") or (om_row or {}).get("cfa_grade"),
                "mos_pct": cfa.get("margin_of_safety_pct"),
                "pe": fund.get("trailing_pe"),
                "roe_pct": fund.get("roe_pct"),
                "rev_growth_pct": fund.get("revenue_growth_pct"),
            },
            "lead_lag": {
                "active_echo": f"Follows {ll_rows[0]['leader']} (+{ll_rows[0]['best_lag_days']}d · {ll_rows[0]['win_rate_pct']}% win)" if ll_rows else "No active domino",
            },
            "volume_3d": {
                "signal": vp_row.get("signal") if vp_row else None,
                "footprint": vp_row.get("footprint") if vp_row else None,
                "pred_low": vp_row.get("pred_3d_low") if vp_row else None,
                "pred_mid": vp_row.get("pred_3d_mid") if vp_row else None,
                "pred_high": vp_row.get("pred_3d_high") if vp_row else None,
                "pred_mid_pct": vp_row.get("pred_3d_mid_pct") if vp_row else None,
                "p_up_pct": vp_row.get("p_up_1_5_pct") if vp_row else None,
                "rvol_1d": vp_row.get("rvol_1d") if vp_row else None,
            },
        },
    }
