# Artha — NIFTY Swing Radar & Quant Portfolio Workstation

A full-stack NSE swing trading, CFA valuation, Smart Money flow, Dark Horses discovery, and institutional Quant Math workstation built with **FastAPI (Python)** and **React + TypeScript + Tailwind CSS (Vite)**.

## Core Modules

- **Today's Brief & Master Rank**: Unified daily command center fusing technical setups, fundamentals, AI swing probabilities, sector rotation, CFA grades, and Dalal Street news buzz.
- **NIFTY Scanner (`50 / 100 / 200 / 500`)**: Stage-2 trend alignment (EMA 20/50/200), RSI/MACD, Relative Strength vs NIFTY 50, Risk:Reward swing plans, and interactive TradingView candlestick charts.
- **AI Swing Predictor**: Walk-forward out-of-sample ML classifier across `NIFTY 100`, `NIFTY 200`, and `Sector Leaders` (~94 stocks across 10 NSE sectors).
- **Venn & Smart Money ML**: Official NSE order wins, Screener.in multi-quarter FII/DII/Promoter/Public flows, Mutual Fund AMC increasing/decreasing drilldown, and a 3-circle Venn-ML picker.
- **Dark Horses Report**: Scans 440+ non-NIFTY-50 NIFTY 500 stocks for under-the-radar inflection breakouts with strong fundamentals and institutional buying.
- **CFA Institutional Valuation & Risk**: DCF / P/B intrinsic valuation, ROIC vs WACC spread, Piotroski F-Score, DuPont ROE, Sloan accruals, portfolio VaR/CVaR, stress tests, and IPS guardrails.
- **Quant Math Lab (`qtmath` · Levels 1–10)**:
  - **2-State Gaussian HMM** causal NIFTY regime filter
  - **Sharpe t-Stat, PSR & Deflated Sharpe Ratio (DSR)** anti-overfitting audit
  - **Ledoit-Wolf Shrinkage Covariance, PCA Hidden Risk Factors & Min-Variance Optimizer**
  - **Cointegrated Portfolio Pairs & OU Half-Life Scanner** (Engle-Granger ADF)
  - **Interactive Black-Scholes NIFTY 50 Protective Put Hedger** (Greeks & crash payoff simulator)
  - **Per-Stock Quant Card**: Bayesian Kelly sizing, Gambler's Ruin, GARCH(1,1) volatility & drag, autocorrelation regime, and NSE square-root market-impact slippage.
- **Portfolio Audit, Sell & Rotate Advisor & Active Watchlist**: Zerodha Kite CSV import, trailing stop-loss management, bottom-shield sell advisor, and trade journal.

## Quick Start

```bash
# Backend setup
cd backend
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend setup (new terminal)
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5174
```

Or run `./start.sh` from the repository root.

> *Disclaimer: Quantitative models, DCF estimates, ML probabilities, and option pricing outputs are for educational and research use only — not SEBI-registered investment advice.*
