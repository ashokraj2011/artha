export type UniverseId = 'nifty50' | 'nifty100' | 'nifty200' | 'nifty500'

export interface MarketPulse {
  nifty_price: number | null
  nifty_change_pct: number
  nifty_1m_pct: number
  nifty_3m_pct: number
  nifty_rsi: number
  nifty_above_50ema: boolean
  nifty_above_200ema: boolean
  india_vix: number | null
  regime: 'Bullish' | 'Cautious' | 'Risk-Off' | 'Neutral'
  regime_note: string
  updated_at: string
}

export interface ScanResultItem {
  rank: number
  symbol: string
  company_name: string
  sector: string
  industry: string
  index_tier: string
  cap_category: string
  reputation_tier: string
  market_cap_cr: number | null
  price: number
  change_1d_pct: number
  ret_1w_pct: number
  ret_1m_pct: number
  rs_1m_pct: number
  setup_type: string
  setup_notes: string
  entry_low: number
  entry_high: number
  stop_loss: number
  stop_loss_pct: number
  target_1: number
  expected_swing_pct: number
  target_2: number
  target_2_pct: number
  risk_reward: number
  meets_min_swing: boolean
  weekly_trend?: string
  weekly_aligned?: boolean
  rsi14: number
  ema20: number
  ema50: number
  ema200: number
  vol_ratio: number
  up_down_vol_ratio: number
  avg_turnover_cr: number
  revenue_growth_pct: number | null
  earnings_growth_pct: number | null
  profit_margin_pct: number | null
  roe_pct: number | null
  debt_to_equity: number | null
  trailing_pe: number | null
  analyst_consensus: string
  analyst_count: number
  chart_score: number
  fundamental_score: number
  composite_score: number
  verdict: 'Buy Next' | 'Watchlist' | 'Monitor'
  verdict_rank: number
  why_buy: string[]
}

export interface ScanSummary {
  universe: UniverseId
  universe_name: string
  total_scanned: number
  charts_analyzed: number
  deep_evaluated: number
  buy_next_count: number
  watchlist_count: number
  swing_qualified_count: number
  min_swing_pct: number
  sectors: string[]
  elapsed_seconds: number
}

export interface ScanJob {
  job_id: string
  status: 'running' | 'completed' | 'failed'
  universe: UniverseId
  universe_name: string
  stage: string
  message: string
  percent: number
  completed: number
  total: number
  started_at: string
  finished_at: string | null
  error: string | null
  params: {
    universe: UniverseId
    min_swing_pct: number
    min_chart_score: number
    min_fundamental_score: number
  }
  market_pulse: MarketPulse | null
  summary: ScanSummary | null
  results: ScanResultItem[]
}

export interface ChecklistItem {
  label: string
  status: 'pass' | 'warn' | 'fail'
  detail: string
}

export interface CandlePoint {
  time: string
  open: number
  high: number
  low: number
  close: number
  volume: number
  ema20: number | null
  ema50: number | null
  ema200: number | null
  rsi14: number | null
}

export interface QuarterlyResult {
  period: string
  revenue_cr: number | null
  net_profit_cr: number | null
  net_margin_pct: number | null
}

export interface PortfolioHoldingItem {
  instrument: string
  symbol: string
  yf_symbol: string | null
  asset_type: 'Equity' | 'ETF' | 'Mutual Fund'
  qty: number
  avg_cost: number
  ltp: number
  invested: number
  cur_val: number
  pnl: number
  net_chg_pct: number
  day_chg_pct: number
  weight_pct: number
  company_name: string
  sector: string
  index_tier: string
  reputation_tier: string
  market_cap_cr: number | null
  live_price: number
  setup_type: string
  setup_notes: string
  rsi14: number | null
  rs_1m_pct: number | null
  entry_low: number | null
  entry_high: number | null
  stop_loss: number | null
  stop_loss_pct: number | null
  target_1: number | null
  expected_swing_pct: number | null
  target_2: number | null
  risk_reward: number | null
  roe_pct: number | null
  earnings_growth_pct: number | null
  revenue_growth_pct: number | null
  profit_margin_pct: number | null
  trailing_pe: number | null
  analyst_consensus: string
  chart_score: number | null
  fundamental_score: number | null
  composite_score: number | null
  action: string
  action_rank: number
  has_chart: boolean
}

export interface PortfolioSummary {
  total_holdings: number
  equity_count: number
  etf_count: number
  mf_count: number
  total_invested: number
  total_cur_val: number
  total_pnl: number
  total_pnl_pct: number
  day_pnl: number
  day_pnl_pct: number
  equity_val: number
  etf_val: number
  mf_val: number
  winners: number
  losers: number
  actions: {
    add_buy_more: number
    hold_strong: number
    trail_sl: number
    hold_watch: number
    review_weak: number
  }
  sectors: string[]
  elapsed_seconds: number
}

export interface PortfolioJob {
  job_id: string
  status: 'running' | 'completed' | 'failed'
  stage: string
  message: string
  percent: number
  completed: number
  total: number
  started_at: string
  finished_at: string | null
  error: string | null
  min_swing_pct: number
  summary: PortfolioSummary | null
  items: PortfolioHoldingItem[]
}

export interface BasicHoldingInfo {
  instrument: string
  symbol: string
  asset_type: string
  qty: number
  avg_cost: number
  ltp: number
  invested: number
  cur_val: number
  pnl: number
  net_chg_pct: number
  day_chg_pct: number
}

export interface ScreenerQuarterlyRow {
  period: string
  sales_cr: number | null
  op_profit_cr: number | null
  opm_pct: number | null
  interest_cr: number | null
  tax_cr: number | null
  net_profit_cr: number | null
  net_margin_pct: number | null
  eps: number | null
  sales_yoy_pct: number | null
  profit_yoy_pct: number | null
}

export interface ScreenerAnnualRow {
  fy: string
  period: string
  sales_cr: number | null
  op_profit_cr: number | null
  ebit_cr: number | null
  opm_pct: number | null
  interest_cr: number | null
  net_profit_cr: number | null
  net_margin_pct: number | null
  eps: number | null
}

export interface ScreenerBalanceRow {
  period: string
  equity_cr: number | null
  borrowings_cr: number | null
  total_assets_cr: number | null
  cash_cr: number | null
}

export interface ScreenerCashFlowRow {
  period: string
  cfo_cr: number | null
  cfi_cr: number | null
  cff_cr: number | null
  fcf_cr: number | null
}

export interface ScreenerCatalysts {
  next_earnings_date: string | null
  days_to_earnings: number | null
  earnings_warning: string | null
  ex_dividend_date: string | null
  news: {
    title: string
    publisher: string
    published_at: string
    url: string
  }[]
}

export interface ScreenerProfile {
  ratios: {
    market_cap_cr: number | null
    stock_pe: number | null
    forward_pe: number | null
    peg_ratio: number | null
    book_value: number | null
    price_to_book: number | null
    dividend_yield_pct: number | null
    roce_pct: number | null
    roe_pct: number | null
    eps_ttm: number | null
    forward_eps: number | null
    debt_to_equity: number | null
    total_debt_cr: number | null
    total_cash_cr: number | null
    current_ratio: number | null
    ebitda_margin_pct: number | null
    cfo_to_pat_pct: number | null
  }
  growth: {
    sales_cagr_pct: number | null
    profit_cagr_pct: number | null
    avg_opm_pct: number | null
    years: number | null
  }
  shareholding: {
    promoter_pct: number | null
    institutional_pct: number | null
    public_pct: number | null
  }
  quarterly: ScreenerQuarterlyRow[]
  annual_pl: ScreenerAnnualRow[]
  balance_sheet: ScreenerBalanceRow[]
  cashflow: ScreenerCashFlowRow[]
  catalysts?: ScreenerCatalysts | null
  pros: string[]
  cons: string[]
  screener_url: string
  nse_url: string
}

export interface CfaStockAnalysis {
  cfa_grade: string
  cfa_score: number
  bucket_role: string
  is_financial: boolean
  cost_of_capital: {
    beta: number
    risk_free_pct: number
    cost_of_equity_pct: number
    wacc_pct: number
  }
  valuation: {
    method: string
    intrinsic_value: number | null
    margin_of_safety_pct: number | null
    intrinsic_upside_pct: number | null
    assumed_growth_pct: number | null
    verdict: string
    roic_pct: number | null
    roic_wacc_spread_pct: number | null
    value_creation: string
    ev_ebitda: number | null
    fcf_yield_pct: number | null
  }
  piotroski: {
    score: number
    raw_passed: number
    available: number
    label: string
    checks: { name: string; status: 'pass' | 'fail' | 'na'; detail: string }[]
  }
  dupont: {
    net_margin_pct: number | null
    asset_turnover: number | null
    equity_multiplier: number | null
    computed_roe_pct: number | null
    driver: string
  }
  forensics: {
    sloan_accrual_pct: number | null
    accrual_status: string
    interest_coverage: number | null
  }
}

export interface CfaPortfolioRiskData {
  updated_at: string
  stocks_modeled: number
  equity_coverage_pct: number
  total_equity_val: number
  metrics: {
    beta: number
    ann_return_pct: number
    nifty_ann_return_pct: number
    jensens_alpha_pct: number
    ann_vol_pct: number
    nifty_vol_pct: number
    sharpe_ratio: number
    sortino_ratio: number
    max_drawdown_1y_pct: number
    var_95_monthly_pct: number
    var_95_monthly_rupees: number
    cvar_95_monthly_pct: number
    cvar_95_monthly_rupees: number
    stress_nifty_10pct_drop_pct: number
    stress_nifty_10pct_drop_rupees: number
    diversification_ratio: number
    effective_n_weight: number
    avg_pairwise_corr: number
  }
  risk_contributors: {
    symbol: string
    weight_pct: number
    risk_share_pct: number
    ann_vol_pct: number
  }[]
  correlated_pairs: {
    pair: string
    sym_a: string
    sym_b: string
    correlation: number
    combined_weight_pct: number
  }[]
  ips_checks: {
    rule: string
    status: 'pass' | 'warn' | 'fail'
    actual: string
    note: string
  }[]
}

export interface StockDetail {
  symbol: string
  verdict: 'Buy Next' | 'Watchlist' | 'Monitor'
  composite_score: number
  why_buy: string[]
  holding?: BasicHoldingInfo | null
  screener?: ScreenerProfile | null
  cfa?: CfaStockAnalysis | null
  quant?: StockQuantMath | null
  smart_money?: StockSmartMoneyDetail | null
  sentiment?: {
    sentiment_score: number
    sentiment_label: string
    mention_count: number
    catalysts: string[]
    headlines: {
      title: string
      source: string
      url: string
      published_at: string
      sentiment: string
    }[]
  } | null
  technical: {
    price: number
    change_1d_pct: number
    ret_1w_pct: number
    ret_1m_pct: number
    ret_3m_pct: number
    rs_1m_pct: number
    rs_3m_pct: number
    ema20: number
    ema50: number
    ema200: number
    rsi14: number
    macd: number
    macd_signal: number
    macd_hist: number
    atr14: number
    atr_pct: number
    high_20d: number
    low_20d: number
    high_52w: number
    low_52w: number
    dist_ema20_pct: number
    dist_52w_high_pct: number
    vol_ratio: number
    up_down_vol_ratio: number
    avg_turnover_cr: number
    setup_type: string
    setup_notes: string
    entry_low: number
    entry_high: number
    stop_loss: number
    stop_loss_pct: number
    target_1: number
    expected_swing_pct: number
    target_2: number
    target_2_pct: number
    risk_reward: number
    meets_min_swing: boolean
    weekly_trend?: string
    weekly_aligned?: boolean
    weekly_rsi14?: number
    weekly_ema20?: number
    chart_score: number
    sub_scores: {
      trend: number
      pattern: number
      momentum: number
      volume: number
      risk_reward: number
    }
    checklist: ChecklistItem[]
  }
  fundamental: {
    symbol: string
    company_name: string
    sector: string
    industry: string
    index_tier: string
    cap_category: string
    reputation_tier: string
    market_cap_cr: number | null
    revenue_growth_pct: number | null
    earnings_growth_pct: number | null
    profit_margin_pct: number | null
    operating_margin_pct: number | null
    roe_pct: number | null
    debt_to_equity: number | null
    trailing_pe: number | null
    forward_pe: number | null
    price_to_book: number | null
    dividend_yield_pct: number | null
    inst_held_pct: number | null
    promoter_held_pct: number | null
    analyst_consensus: string
    analyst_count: number
    analyst_target_price: number | null
    fundamental_score: number
    sub_scores: {
      results: number
      strength: number
      reputation: number
      valuation: number
    }
    quarterly_results: QuarterlyResult[]
    checklist: ChecklistItem[]
    summary: string
  }
  candles: CandlePoint[]
}

export interface MlCalibrationBucket {
  bucket: string
  count: number
  actual_win_rate_pct: number | null
  avg_net_ret_pct: number | null
}

export interface MlEquityPoint {
  time: string
  strategy: number
  nifty: number
}

export interface MlBacktestReport {
  samples_trained: number
  oos_samples: number
  stocks_modeled: number
  oos_period: string
  base_rate_pct: number
  roc_auc: number
  brier_score: number
  high_conviction_count: number
  positive_edge_count: number
  calibration_buckets: MlCalibrationBucket[]
  simulation: {
    trades: number
    win_rate_pct: number
    avg_net_ret_pct: number
    profit_factor: number
    total_return_pct: number
    nifty_return_pct: number
    max_drawdown_pct: number
    prob_threshold_pct: number
    quant_audit?: {
      trade_sharpe: number
      t_stat: number
      p_value: number
      psr_pct: number
      dsr_pct: number
      kelly_fraction_pct: number
      statistically_significant: boolean
    }
    equity_curve: MlEquityPoint[]
  }
  elapsed_seconds: number
}

export interface MlPredictionItem {
  symbol: string
  company_name: string
  sector: string
  index_tier: string
  reputation_tier: string
  price: number
  change_1d_pct: number
  setup_type: string
  rsi14: number
  rs_1m_pct: number
  ml_win_prob_pct: number
  ml_edge_pct: number
  expected_value_pct: number
  kelly_alloc_pct?: number
  garch_vol_ratio?: number
  serial_regime?: string
  vol_regime?: string
  vol_drag_pct?: number
  ai_conviction: 'High Conviction' | 'Positive Edge' | 'Neutral / Skip'
  conviction_rank: number
  target_price: number
  stop_price: number
  chart_target_1: number
  expected_swing_pct: number
  stop_loss_pct: number
  risk_reward: number
  chart_score: number
  fundamental_score: number
  trailing_pe: number | null
  roe_pct: number | null
  earnings_growth_pct: number | null
  drivers: string[]
}

export interface MlPredictionJob {
  job_id: string
  status: 'running' | 'completed' | 'failed'
  stage: string
  message: string
  percent: number
  started_at: string
  finished_at: string | null
  error: string | null
  config: {
    universe: string
    universe_id?: 'nifty100' | 'nifty200' | 'nifty500' | 'sector_leaders'
    target_pct: number
    stop_pct: number
    horizon_days: number
    slippage_pct: number
  }
  backtest: MlBacktestReport | null
  feature_importance: { feature: string; label: string; importance: number }[]
  predictions: MlPredictionItem[]
}

export interface SectorRotationItem {
  symbol: string
  name: string
  sector_match: string
  price: number
  change_1d_pct: number
  ret_1w_pct: number
  ret_1m_pct: number
  ret_3m_pct: number
  rs_1w_pct: number
  rs_1m_pct: number
  rs_3m_pct: number
  rsi14: number
  above_20ema: boolean
  above_50ema: boolean
  above_200ema: boolean
  quadrant: 'Leading' | 'Improving' | 'Weakening' | 'Lagging'
  q_rank: number
  rotation_score: number
}

export interface SectorLeaderStock {
  symbol: string
  company_name: string
  sector: string
  price: number
  change_1d_pct: number
  ret_1m_pct: number
  ret_3m_pct: number
  rs_1m_pct: number
  rs_3m_pct: number
  rsi14: number
  above_50ema: boolean
  setup_type: string
  fundamental_score: number
  ml_win_prob_pct: number | null
  ml_edge_pct: number | null
  is_owned: boolean
  leader_score: number
}

export interface SectorLeaderGroup {
  sector: string
  index_name: string
  quadrant: 'Leading' | 'Improving' | 'Weakening' | 'Lagging' | 'Neutral'
  q_rank: number
  sector_rs_1m_pct: number
  sector_ret_1m_pct: number
  leaders: SectorLeaderStock[]
  total_tracked: number
}

export interface SectorRotationData {
  nifty_1w_pct: number
  nifty_1m_pct: number
  nifty_3m_pct: number
  sectors: SectorRotationItem[]
  sector_leaders?: SectorLeaderGroup[]
  leading_count: number
  improving_count: number
  weakening_count: number
  lagging_count: number
  breadth_above_50ema_pct: number
  updated_at: string
}

export interface PortfolioAuditData {
  analyzed: boolean
  total_equity_count: number
  total_equity_val: number
  sector_exposure: {
    sector: string
    cur_val: number
    weight_pct: number
    pnl: number
    pnl_pct: number
    count: number
    overweight: boolean
  }[]
  big_winners: {
    symbol: string
    instrument: string
    cur_val: number
    pnl: number
    net_chg_pct: number
    live_price: number
    suggested_trail_sl: number
    trail_sl_dist_pct: number
    protected_profit: number
    chart_score: number | null
    setup_type: string
  }[]
  big_winners_total_profit: number
  dust_positions: {
    symbol: string
    instrument: string
    qty: number
    cur_val: number
    pnl: number
    net_chg_pct: number
    weight_pct: number
  }[]
  dust_total_val: number
  weak_laggards: {
    symbol: string
    instrument: string
    sector: string
    cur_val: number
    pnl: number
    net_chg_pct: number
    chart_score: number | null
    fundamental_score: number | null
    setup_type: string
  }[]
  weak_laggards_capital: number
  weak_laggards_loss: number
}

export interface WatchlistItem {
  id: string
  symbol: string
  entry_price: number
  target_price: number
  stop_loss: number
  qty: number
  status: 'watching' | 'active' | 'closed'
  list_name?: string
  setup_type: string
  notes: string
  exit_price: number | null
  live_price: number
  change_1d_pct: number
  pnl: number
  pnl_pct: number
  progress_pct: number
  alert: string | null
  target_pct: number
  stop_pct: number
  created_at: string
}

export interface WatchlistData {
  items: WatchlistItem[]
  stats: {
    watching: number
    active: number
    closed: number
    active_invested: number
    active_pnl: number
    closed_win_rate_pct: number | null
    closed_pnl: number
    alerts_count: number
  }
}

export interface MasterRankItem {
  symbol: string
  company_name: string
  sector: string
  sector_quadrant: string
  portfolio_sector_wt_pct: number
  is_overweight_sector: boolean
  is_owned: boolean
  index_tier: string
  reputation_tier: string
  price: number
  change_1d_pct: number
  setup_type: string
  weekly_trend: string
  weekly_aligned: boolean
  target_1: number
  expected_swing_pct: number
  stop_loss: number
  stop_loss_pct: number
  risk_reward: number
  rsi14: number
  trailing_pe: number | null
  roe_pct: number | null
  earnings_growth_pct: number | null
  ml_win_prob_pct: number | null
  ml_edge_pct: number | null
  ml_ev_pct: number | null
  has_ml: boolean
  quant_score?: number | null
  quant_psr_pct?: number | null
  quant_kelly_pct?: number | null
  quant_regime?: string | null
  quant_vol_regime?: string | null
  has_quant?: boolean
  sentiment_label?: string
  sentiment_mentions?: number
  sentiment_catalysts?: string[]
  hype_warning?: boolean
  pillars: {
    chart: number
    rr: number
    quality: number
    ml: number
    quant?: number
    sector: number
    fit: number
    sentiment?: number
  }
  gates: {
    swing_rr: boolean
    chart_safe: boolean
    quality: boolean
    weekly_ok: boolean
    passes_strict: boolean
  }
  master_score: number
}

export interface MasterRankData {
  updated_at: string
  sources: {
    scanner_universe: string | null
    ml_universe: string | null
    ml_base_rate_pct: number | null
    sectors_loaded: number
    portfolio_holdings: number
  }
  total_candidates: number
  strict_qualified_count: number
  items: MasterRankItem[]
}

export interface SellPlanItem {
  symbol: string
  instrument: string
  company_name: string
  sector: string
  is_overweight_sector: boolean
  qty: number
  avg_cost: number
  live_price: number
  cur_val: number
  pnl: number
  net_chg_pct: number
  chart_score: number
  fundamental_score: number
  setup_type: string
  rsi14: number
  rsi5: number
  dist_52w_low_pct: number | null
  macd_turning_up: boolean
  earnings_growth_pct: number | null
  roe_pct: number | null
  ai_rebound_prob_pct: number | null
  ai_edge_pct: number | null
  bottom_score: number
  near_bottom: boolean
  sell_action: 'EXIT / ROTATE' | 'BOOK PARTIAL' | 'HOLD FOR BOUNCE' | 'CLEAN DUST' | 'RIDE WINNER'
  action_rank: number
  sell_urgency: number
  suggested_trim_pct: number
  capital_freed: number
  tax_loss_harvest: number
  bounce_target: number
  hard_floor: number
  news_sentiment_score?: number | null
  news_sentiment_label?: string | null
  news_catalysts?: string[]
  news_risk_flag?: boolean
  top_headline?: string | null
  reasons: string[]
  plan_note: string
}

export interface BuzzStockItem {
  symbol: string
  is_owned: boolean
  mention_count: number
  sentiment_score: number
  sentiment_label: string
  has_risk_flag: boolean
  catalysts: string[]
  sources: string[]
  headlines: {
    title: string
    source: string
    url: string
    published_at: string
    sentiment: string
  }[]
}

export interface MarketBuzzData {
  updated_at: string
  sources_active: string[]
  x_api_configured: boolean
  total_articles: number
  stocks_mentioned: number
  market_mood_score: number
  market_mood: 'Bullish' | 'Balanced' | 'Bearish'
  bullish_articles: number
  bearish_articles: number
  portfolio_buzz: BuzzStockItem[]
  bullish_catalysts: BuzzStockItem[]
  bearish_alerts: BuzzStockItem[]
  top_headlines: {
    title: string
    summary: string
    url: string
    published_at: string
    source: string
    category: string
    sentiment_delta: number
    sentiment_label: string
    catalysts: string[]
    symbols: string[]
  }[]
}

export interface SellPlanData {
  updated_at: string
  ml_linked: boolean
  ml_scored_count: number
  summary: {
    exit_now_count: number
    exit_now_capital: number
    exit_now_tax_loss: number
    book_partial_count: number
    book_partial_capital: number
    hold_bounce_count: number
    hold_bounce_capital: number
    clean_dust_count: number
    clean_dust_capital: number
    ride_winner_count: number
    total_freed_capital: number
  }
  items: SellPlanItem[]
}

export type VennRegionCode = 'ALL' | 'ABC' | 'AB' | 'AC' | 'BC' | 'A' | 'B' | 'C' | 'NONE'

export interface OrderWinEvent {
  symbol: string
  title: string
  source: string
  date: string
  url: string
  value_cr: number | null
  is_nse_filing: boolean
}

export interface MfHouseMove {
  fund: string
  prev_pct: number
  curr_pct: number
  chg: number
  is_new?: boolean
  is_exit?: boolean
}

export interface StockSmartMoneyDetail {
  symbol: string
  latest_quarter: string
  promoter_pct: number
  fii_pct: number
  dii_pct: number
  public_pct: number
  promoter_qoq_chg: number
  promoter_yoy_chg: number
  fii_qoq_chg: number
  fii_yoy_chg: number
  dii_qoq_chg: number
  dii_yoy_chg: number
  inst_qoq_chg: number
  public_qoq_chg: number
  mf_pct: number
  mf_qoq_chg: number
  mf_yoy_chg: number
  mf_buying_count: number
  mf_selling_count: number
  mf_houses_count: number
  mf_signal: string
  mf_increasing: MfHouseMove[]
  mf_decreasing: MfHouseMove[]
  smart_money_score: number
  smart_money_signal: string
}

export interface SmartMoneyStockItem {
  symbol: string
  company_name: string
  sector: string
  sector_quadrant: string
  is_owned: boolean
  price: number
  market_cap_cr: number | null
  setup_type: string
  weekly_trend: string
  chart_score: number
  fundamental_score: number
  master_score: number
  risk_reward: number
  expected_swing_pct: number
  rev_growth_pct: number | null
  earnings_growth_pct: number | null
  roe_pct: number | null
  latest_quarter: string
  promoter_pct: number
  fii_pct: number
  dii_pct: number
  public_pct: number
  promoter_qoq_chg: number
  promoter_yoy_chg: number
  fii_qoq_chg: number
  fii_yoy_chg: number
  dii_qoq_chg: number
  dii_yoy_chg: number
  inst_qoq_chg: number
  public_qoq_chg: number
  mf_pct: number
  mf_qoq_chg: number
  mf_yoy_chg: number
  mf_buying_count: number
  mf_selling_count: number
  mf_houses_count: number
  mf_signal: string
  mf_increasing: MfHouseMove[]
  mf_decreasing: MfHouseMove[]
  smart_money_score: number
  smart_money_signal: string
  order_count: number
  total_order_cr: number
  order_to_mcap_pct: number | null
  has_nse_filing: boolean
  orders: OrderWinEvent[]
  in_tech_ai: boolean
  in_smart_money: boolean
  has_confirmed_order: boolean
  in_orders_growth: boolean
  venn_strict: Exclude<VennRegionCode, 'ALL'>
  venn_catalyst: Exclude<VennRegionCode, 'ALL'>
  ml_alpha_prob_pct: number
  ml_edge_pct: number
  base_sm_ml_prob_pct: number
  reasons: string[]
}

export interface SmartMoneyMlReport {
  samples_trained: number
  oos_samples: number
  stocks_modeled: number
  base_rate_pct: number
  oos_roc_auc: number
  top_quartile_hit_rate_pct: number
  top_quartile_avg_30d_ret_pct: number
  all_stocks_avg_30d_ret_pct: number
  horizon_label: string
  feature_importance: {
    feature: string
    label: string
    importance_pct: number
    direction: 'positive' | 'negative'
  }[]
}

export interface SmartMoneyVennData {
  updated_at: string
  elapsed_seconds: number
  total_analyzed: number
  total_order_winners_found: number
  venn_counts_catalyst: Record<Exclude<VennRegionCode, 'ALL'>, number>
  venn_counts_strict: Record<Exclude<VennRegionCode, 'ALL'>, number>
  ml_report: SmartMoneyMlReport
  mf_top_increasing?: SmartMoneyStockItem[]
  mf_top_decreasing?: SmartMoneyStockItem[]
  recent_orders: OrderWinEvent[]
  items: SmartMoneyStockItem[]
}

export interface SmartMoneyJob {
  job_id: string
  status: 'running' | 'completed' | 'failed'
  stage: string
  message: string
  percent: number
  started_at: string
  finished_at: string | null
  error: string | null
  data: SmartMoneyVennData | null
}

export interface DarkHorseItem {
  symbol: string
  company_name: string
  sector: string
  industry: string
  market_cap_cr: number | null
  is_owned: boolean
  fills_portfolio_gap: boolean
  in_overweight_sector: boolean
  archetype: string
  dark_horse_score: number
  badges: string[]
  price: number
  change_1d_pct: number
  ret_1m_pct: number
  rs_1m_pct: number
  rsi14: number
  atr_pct: number
  setup_type: string
  weekly_trend: string
  chart_score: number
  stop_loss: number
  stop_loss_pct: number
  target_1: number
  expected_swing_pct: number
  risk_reward: number
  fundamental_score: number
  trailing_pe: number | null
  forward_pe: number | null
  roe_pct: number | null
  rev_growth_pct: number | null
  earnings_growth_pct: number | null
  analyst_count: number
  analyst_target_price: number | null
  cfa_grade: string
  cfa_score: number
  intrinsic_value: number | null
  margin_of_safety_pct: number | null
  valuation_verdict: string
  roic_pct: number | null
  roic_wacc_spread_pct: number | null
  piotroski_score: number
  sloan_accrual_pct: number | null
  fii_qoq_chg: number
  mf_qoq_chg: number
  mf_buying_count: number
  mf_selling_count: number
  mf_increasing: MfHouseMove[]
  promoter_qoq_chg: number
  public_qoq_chg: number
  smart_money_signal: string
  ai_win_prob_pct: number | null
  ai_edge_pct: number | null
  has_order_win: boolean
}

export interface DarkHorsesData {
  updated_at: string
  elapsed_seconds: number
  universe_scanned: number
  inflection_passed: number
  qualified_count: number
  archetype_counts: Record<string, number>
  items: DarkHorseItem[]
}

export interface DarkHorsesJob {
  job_id: string
  status: 'running' | 'completed' | 'failed'
  stage: string
  message: string
  percent: number
  started_at: string
  finished_at: string | null
  error: string | null
  data: DarkHorsesData | null
}

export interface StockQuantMath {
  symbol: string
  bayes: {
    prior_win_pct: number
    posterior_win_pct: number
    evidence: { signal: string; impact: string }[]
  }
  kelly: {
    payoff_rr: number
    full_kelly_pct: number
    half_kelly_pct: number
    quarter_kelly_pct: number
    practical_alloc_pct: number
    suggested_rs_per_1l: number
    suggested_qty_per_1l: number
    ruin_3r_prob_pct: number
    verdict: string
  }
  time_series: {
    autocorr_lag1: number
    autocorr_lag5: number
    regime: string
    hint: string
    adf_stat: number
    adf_stationary: boolean
    half_life_days: number | null
  }
  volatility: {
    annual_vol_pct: number
    realized_20d_vol_pct: number
    garch_forecast_vol_pct: number
    vol_regime: string
    vol_drag_pct_yr: number
    arithmetic_cagr_pct: number
    geometric_cagr_pct: number
  }
  microstructure: {
    avg_daily_turnover_cr: number
    impact_1l_bps: number
    impact_1l_rs: number
    impact_5l_bps: number
    impact_5l_rs: number
    impact_25l_bps: number
    impact_25l_rs: number
    liquidity_verdict: string
  }
}

export interface OptionHedgeQuote {
  spot: number
  strike: number
  strike_offset_pct: number
  days_to_expiry: number
  vix_pct: number
  rf_pct: number
  lot_size: number
  put_premium: number
  call_premium: number
  cost_per_lot_rs: number
  lots_required: number
  hedge_coverage_pct: number
  total_hedge_cost_rs: number
  cost_pct_of_equity: number
  annualized_cost_pct: number
  greeks: {
    delta: number
    gamma: number
    vega_per_1pct_iv: number
    theta_per_day_unit: number
    theta_per_day_total_rs: number
    daily_breakeven_pts: number
    daily_breakeven_pct: number
  }
  crash_scenarios: {
    nifty_drop_pct: number
    nifty_level: number
    unhedged_loss_rs: number
    put_payoff_net_rs: number
    hedged_net_rs: number
    loss_saved_rs: number
  }[]
}

export interface QuantAuditSeries {
  label: string
  n_obs_days: number
  ann_return_pct: number
  ann_vol_pct: number
  vol_drag_pct: number
  sharpe_ann: number
  t_stat: number
  p_value: number
  skew: number
  kurtosis: number
  psr_pct: number
  n_trials_tested: number
  expected_luck_sharpe: number
  dsr_pct: number
  false_discovery_risk_pct: number
  verdict: string
}

export interface PortfolioQuantLabData {
  computed_at: string
  compute_sec: number
  library: string
  market_inputs: {
    nifty_spot: number
    india_vix: number
    risk_free_pct: number
    equity_portfolio_value_rs: number
    portfolio_beta: number
    top_stocks_analyzed: number
    total_equity_stocks: number
    nifty_lot_size: number
  }
  hmm_regime: {
    current_regime: string
    bull_prob_pct: number
    stress_prob_pct: number
    action_guidance: string
    states: {
      name: string
      ann_return_pct: number
      ann_vol_pct: number
      persistence_pct: number
      avg_duration_days: number
      stationary_pct: number
      current_prob_pct: number
    }[]
    timeline: {
      date: string
      nifty: number
      bull_prob_pct: number
      stress_prob_pct: number
    }[]
    train_days: number
    total_days: number
  }
  statistical_audit: {
    portfolio: QuantAuditSeries
    nifty: QuantAuditSeries
    ml_multiple_testing: {
      trials_assumed: number
      false_win_prob_pct: number
      luck_sharpe_hurdle: number
      note: string
    }
  }
  covariance_pca: {
    n_assets: number
    n_obs_days: number
    shrinkage_intensity_pct: number
    raw_condition_number: number
    shrunk_condition_number: number
    effective_independent_bets: number
    pc1_share_pct: number
    top3_cumulative_pct: number
    factors: {
      component: string
      label: string
      variance_pct: number
      cumulative_pct: number
    }[]
  }
  min_variance: {
    current_ann_vol_pct: number
    min_var_ann_vol_pct: number
    vol_reduction_pct: number
    rebalance_table: {
      symbol: string
      current_value_rs: number
      current_weight_pct: number
      min_var_weight_pct: number
      delta_pct: number
      ann_vol_pct: number
      action: string
    }[]
  }
  cointegrated_pairs: {
    stock_a: string
    stock_b: string
    sector: string
    correlation: number
    hedge_ratio: number
    adf_stat: number
    adf_crit_5pct: number
    cointegrated: boolean
    half_life_days: number | null
    current_zscore: number
    signal: string
  }[]
  hedging: {
    default_quote: OptionHedgeQuote
    matrix: OptionHedgeQuote[]
  }
}

export interface Nifty100QuantStock {
  symbol: string
  name: string
  sector: string
  owned: boolean
  price: number
  change_1d_pct: number
  weekly_trend: string
  setup_type: string
  expected_swing_pct: number
  risk_reward: number
  quant_score: number
  bayes_win_pct: number
  has_ai_prior: boolean
  full_kelly_pct: number
  half_kelly_pct: number
  capped_alloc_pct: number
  ruin_3r_pct: number
  ann_return_pct: number
  sharpe_ann: number
  t_stat: number
  psr_pct: number
  autocorr_lag1: number
  autocorr_lag5: number
  ts_regime: string
  adf_stat: number
  half_life_days: number | null
  garch_vol_pct: number
  realized_20d_vol_pct: number
  vol_regime: string
  vol_drag_pct: number
  avg_turnover_cr: number
  slip_5l_bps: number
  slip_25l_bps: number
}

export interface Nifty100QuantPair {
  stock_a: string
  stock_b: string
  sector: string
  owned_a: boolean
  owned_b: boolean
  correlation: number
  hedge_ratio: number
  adf_stat: number
  cointegrated: boolean
  half_life_days: number | null
  current_zscore: number
  signal: string
}

export interface Nifty100QuantLabData {
  computed_at: string
  compute_sec: number
  summary: {
    stocks_analyzed: number
    positive_kelly_count: number
    high_psr_count: number
    vol_squeeze_count: number
    trending_count: number
    mean_reverting_count: number
    cointegrated_pairs_found: number
    total_sector_pairs_tested: number
    sectors: string[]
  }
  stocks: Nifty100QuantStock[]
  covariance_pca: {
    n_assets: number
    n_obs_days: number
    shrinkage_intensity_pct: number
    raw_condition_number: number
    shrunk_condition_number: number
    effective_independent_bets: number
    top3_cumulative_pct: number
    factors: {
      component: string
      label: string
      variance_pct: number
      cumulative_pct: number
    }[]
  }
  min_variance: {
    equal_weight_vol_pct: number
    min_var_vol_pct: number
    vol_reduction_pct: number
    stabilizers: {
      symbol: string
      sector: string
      owned: boolean
      min_var_weight_pct: number
      ann_vol_pct: number
      sharpe_ann: number
      psr_pct: number
    }[]
  }
  cointegrated_pairs: Nifty100QuantPair[]
}

export interface TimeSeriesOverviewRow {
  id: string
  name: string
  category: 'Segment' | 'Sector'
  price: number
  ret_1m_pct: number | null
  ret_3m_pct: number | null
  ret_1y_pct: number | null
  cagr_pct: number
  rs_60d_pct: number
  sharpe_ann: number
  hurst: number
  hurst_regime: string
  trend_zscore: number
  garch_vol_pct: number
  vol_percentile: number
  drawdown_pct: number
  hmm_regime: string
  hmm_calm_pct: number
  curr_month: string
  curr_month_avg_pct: number
  curr_month_win_pct: number
  next_month: string
  next_month_avg_pct: number
  next_month_win_pct: number
}

export interface TimeSeriesOverviewData {
  computed_at: string
  compute_sec: number
  segments: TimeSeriesOverviewRow[]
  sectors: TimeSeriesOverviewRow[]
}

export interface TimeSeriesMonthStat {
  month_num: number
  month: string
  avg_return_pct: number
  median_return_pct: number
  win_rate_pct: number
  best_pct: number
  worst_pct: number
  years: number
  is_current_month: boolean
  is_next_month: boolean
}

export interface TimeSeriesAnalysisData {
  period: '2y' | '5y' | '10y'
  compute_sec: number
  computed_at: string
  meta: {
    id: string
    ticker: string
    name: string
    category: 'Segment' | 'Sector' | 'Stock'
  }
  history: {
    start_date: string
    end_date: string
    trading_days: number
    years: number
  }
  performance: {
    price: number
    ret_1w_pct: number | null
    ret_1m_pct: number | null
    ret_3m_pct: number | null
    ret_6m_pct: number | null
    ret_1y_pct: number | null
    cagr_pct: number
    ann_vol_pct: number
    sharpe_ann: number
    psr_pct: number
    vol_drag_pct: number
    skew: number
    kurtosis: number
    beta_vs_nifty: number
    corr_vs_nifty: number
    rs_60d_vs_nifty_pct: number
  }
  persistence: {
    hurst: number
    regime: string
    hint: string
    adf_detrended_stat: number
    detrended_stationary: boolean
    half_life_days: number | null
    trend_zscore: number
    trend_distance_pct: number
    acf_sig_band: number
    acf: { lag: number; acf: number; significant: boolean }[]
  }
  volatility: {
    garch_forecast_vol_pct: number
    cone: {
      windows: {
        window_days: number
        current_vol_pct: number
        p10_pct: number
        p25_pct: number
        p50_pct: number
        p75_pct: number
        p90_pct: number
        percentile: number
      }[]
      vol_20d_percentile: number
      verdict: string
    }
  }
  drawdown: {
    current_drawdown_pct: number
    max_drawdown_5y_pct: number
    max_drawdown_date: string
    pct_days_within_5pct_of_ath: number
    avg_recovery_days: number | null
  }
  hmm: {
    current_regime: string
    calm_prob_pct: number
    stress_prob_pct: number
    calm_state_vol_pct: number
    stress_state_vol_pct: number
    calm_persistence_pct: number
    calm_avg_days: number
    stress_avg_days: number
    calm_long_run_pct: number
  }
  seasonality: {
    months: TimeSeriesMonthStat[]
    best_months: string[]
    worst_months: string[]
    current_month: TimeSeriesMonthStat
    next_month: TimeSeriesMonthStat
  }
  lead_lag: {
    lags: { lag_days: number; corr: number }[]
    verdict: string
  }
  series: {
    date: string
    price: number
    trend: number
    drawdown_pct: number
    garch_vol_pct: number
    calm_prob_pct: number
    rs_60d_pct: number
  }[]
}

export interface OmniMlWaterfall {
  layer1_ml_pct: number
  has_layer1_ml: boolean
  quant_delta_pct: number
  smart_money_delta_pct: number
  cfa_delta_pct: number
  ts_sector_delta_pct: number
  buzz_risk_delta_pct: number
  final_omni_pct: number
}

export interface OmniMlItem {
  symbol: string
  company_name: string
  sector: string
  index_tier: string
  is_owned: boolean
  is_dark_horse: boolean
  price: number
  change_1d_pct: number
  setup_type: string
  rsi14: number
  target_price: number
  expected_swing_pct: number
  stop_loss: number
  stop_loss_pct: number
  risk_reward: number
  omni_win_prob_pct: number
  omni_edge_pct: number
  omni_ev_pct: number
  omni_kelly_pct: number
  suggested_rs_per_1l: number
  engines_agreeing: number
  action_verdict: 'Strong Buy' | 'Buy on Pullback' | 'Accumulate' | 'Wait for Dip' | 'Hold / Watch' | 'Avoid / Wait'
  action_rank: number
  entry_style: string
  serial_regime: string
  vol_regime: string
  cfa_grade: string | null
  psr_pct: number | null
  slip_5l_bps: number
  key_signals: string[]
  waterfall: OmniMlWaterfall
}

export interface OmniMlData {
  computed_at: string
  compute_sec: number
  architecture: {
    layer1_name: string
    layer1_oos_auc: number | null
    layer1_oos_win_pct: number | null
    layer1_profit_factor: number | null
    layer1_base_rate_pct: number
    layer1_psr_pct: number | null
    layer2_name: string
    layer3_feature_store: {
      days_logged: number
      target_days_for_meta_train: number
      total_snapshots: number
      mode: string
    }
  }
  summary: {
    total_scored: number
    strong_buy_count: number
    pullback_buy_count: number
    avoid_count?: number
    wait_dip_count?: number
    owned_count?: number
    live_candles_synced?: number
    live_candle_as_of?: string | null
    high_consensus_count: number
    sectors: string[]
  }
  items: OmniMlItem[]
}

export interface SyncAllJob {
  job_id: string
  status: 'running' | 'completed' | 'failed'
  stage: string
  message: string
  percent: number
  completed_steps: string[]
  started_at: string
  finished_at: string | null
  elapsed_seconds: number
  error: string | null
}

export interface ZerodhaSyncSummary {
  total_holdings: number
  equities: number
  etfs: number
  mutual_funds: number
  total_invested_rs: number
  total_current_rs: number
  available_cash_rs: number | null
  added_symbols: string[]
  removed_symbols: string[]
  synced_at: string
}

export interface ZerodhaStatus {
  configured: boolean
  connected: boolean
  has_api_secret: boolean
  api_key_preview: string
  redirect_url: string
  login_url: string | null
  user_name: string | null
  user_id: string | null
  available_cash_rs: number | null
  last_sync_at: string | null
  last_sync_summary: ZerodhaSyncSummary | null
  session_note: string | null
}

export interface FluidMarketFlow {
  nifty_spot: number
  nifty_chg_1d_pct: number
  india_vix: number
  market_reynolds: number
  market_regime: string
  playbook: string
  nifty_peclet: number
  nifty_venturi: number
  nifty_fp_low_20d_pct: number
  nifty_fp_high_20d_pct: number
  midcap_reynolds: number
  midcap_regime: string
  shear_stress_ratio: number
  non_newtonian_state: string
}

export interface FluidSectorChamber {
  id: string
  sector: string
  price: number
  chg_1d_pct: number
  ret_5d_pct: number
  ret_20d_pct: number
  rel_5d_pct: number
  rel_20d_pct: number
  flux_index: number
  chamber_role: string
  reynolds: number
  flow_regime: string
  peclet: number
  venturi_score: number
  fp_expected_20d_pct: number
}

export interface FluidStockItem {
  symbol: string
  name: string
  sector: string
  tier: string
  owned: boolean
  price: number
  chg_1d_pct: number
  ret_5d_pct: number
  ret_20d_pct: number
  reynolds: number
  efficiency_ratio: number
  flow_regime: string
  peclet: number
  peclet_label: string
  venturi_score: number
  vol_squeeze_ratio: number
  viscosity_score: number
  viscosity_label: string
  median_turnover_cr: number
  crash_thickening: number
  stagnation_status: string
  fp_expected_20d_pct: number
  fp_band_low_pct: number
  fp_band_high_pct: number
  fp_prob_up5_pct: number
  fp_prob_dn5_pct: number
  fp_asymmetry: number
  above_sma50: boolean
  above_sma200: boolean
  fluid_score: number
  fluid_verdict: string
}

export interface FluidDynamicsData {
  updated_at: string
  elapsed_seconds: number
  market_flow: FluidMarketFlow
  portfolio_fluid: {
    owned_analyzed: number
    avg_reynolds: number
    avg_viscosity: number
    laminar_up_count: number
    turbulent_count: number
    high_viscosity_count: number
    venturi_ready_count: number
  }
  summary: {
    total_stocks: number
    venturi_breakout_count: number
    laminar_current_count: number
    stagnation_support_count: number
    turbulent_count: number
    high_viscosity_trap_count: number
    inflow_sectors: string[]
    outflow_sectors: string[]
  }
  sector_flux: FluidSectorChamber[]
  stocks: FluidStockItem[]
}

export interface AlertRuleItem {
  id: string
  symbol: string
  rule_type: string
  rule_label: string
  threshold: number
  severity: 'critical' | 'opportunity' | 'info'
  note: string
  enabled: boolean
  acknowledged: boolean
  live_price: number
  change_1d_pct: number
  current_value: number
  distance_pct: number | null
  distance_label: string
  triggered: boolean
  created_at?: string
  updated_at?: string
}

export interface TriggeredAlertItem {
  id: string
  source: 'custom_rule' | 'watchlist' | 'fluid_dynamics' | 'portfolio_guard' | 'global_echo' | 'committee'
  symbol: string
  severity: 'critical' | 'opportunity' | 'info'
  title: string
  detail: string
  live_price: number
  change_1d_pct: number
  can_ack: boolean
}

export interface AlertsData {
  updated_at: string
  rule_types: Record<string, string>
  triggered: TriggeredAlertItem[]
  rules: AlertRuleItem[]
  counts: {
    total_triggered: number
    custom_triggered: number
    critical: number
    opportunity: number
    active_rules: number
    total_rules: number
  }
}

export interface LeadLagEchoEdge {
  leader: string
  leader_sector: string
  leader_price: number
  leader_chg_1d_pct: number
  leader_trigger_pct: number
  follower: string
  follower_name: string
  follower_sector: string
  follower_tier: string
  follower_owned: boolean
  follower_price: number
  follower_chg_1d_pct: number
  follower_ret_5d_pct: number
  same_sector: boolean
  events_count: number
  best_lag_days: number
  win_rate_pct: number
  avg_next_1d_pct: number
  avg_next_3d_pct: number
  avg_next_5d_pct: number
  excess_lift_pct: number
  t_stat: number
  lag_corr_3d: number
  oos_verified: boolean
  h1_3d_pct: number
  h2_3d_pct: number
  unpriced_now: boolean
  echo_score: number
}

export interface LeadLagUpstreamLeader {
  leader: string
  leader_name: string
  leader_sector: string
  leader_price: number
  leader_chg_1d_pct: number
  leader_firing_today: boolean
  same_sector: boolean
  events_count: number
  best_lag_days: number
  win_rate_pct: number
  avg_next_1d_pct: number
  avg_next_3d_pct: number
  avg_next_5d_pct: number
  excess_lift_pct: number
  t_stat: number
  oos_verified: boolean
  echo_score: number
}

export interface StockLeadLagData {
  symbol: string
  name: string
  sector: string
  owned: boolean
  price: number
  chg_1d_pct: number
  trigger_threshold_pct: number
  as_of: string
  downstream: LeadLagEchoEdge[]
  upstream: LeadLagUpstreamLeader[]
}

export interface LeadLagRadarData {
  updated_at: string
  elapsed_seconds: number
  as_of: string
  universe_count: number
  trading_days_modeled: number
  summary: {
    active_leaders_today: number
    live_domino_signals: number
    unpriced_opportunities: number
    portfolio_echo_hits: number
    same_sector_dominoes: number
    structural_chains_count: number
  }
  active_movers_today: Array<{
    symbol: string
    sector: string
    price: number
    chg_1d_pct: number
    owned: boolean
  }>
  live_dominoes: LeadLagEchoEdge[]
  structural_chains: LeadLagEchoEdge[]
  stock_catalog: Array<{
    symbol: string
    name: string
    sector: string
    owned: boolean
    price: number
    chg_1d_pct: number
  }>
}

export interface PaperSchedulerStatus {
  running: boolean
  stage: string
  trigger: string | null
  started_at: string | null
  finished_at: string | null
  error: string | null
  last_result: Record<string, unknown> | null
  auto_enabled: boolean
  next_run: string
}

export interface PaperEquityPoint {
  date: string
  equity: number
}

export interface PaperSignalQuality {
  signals: number
  filled: number
  [key: string]: number | null
}

export interface PaperStrategyStats {
  id: string
  name: string
  description: string
  equity: number
  cash: number
  total_return_pct: number
  alpha_vs_nifty_pct: number
  realized_pnl: number
  unrealized_pnl: number
  trades_closed: number
  win_rate_pct: number | null
  avg_trade_ret_pct: number | null
  profit_factor: number | null
  max_drawdown_pct: number
  sharpe: number | null
  open_positions: number
  pending_orders: number
  cancelled_orders: number
  exit_reasons: Record<string, number>
  signal_quality: PaperSignalQuality
  equity_curve: PaperEquityPoint[]
}

export interface PaperPosition {
  strategy: string
  strategy_name: string
  symbol: string
  sector: string
  entry_date: string
  entry_price: number
  qty: number
  stop_loss: number
  target: number
  days_held: number
  max_hold: number
  last_price: number
  note: string
  unrealized_pct: number
  unrealized_pnl: number
}

export interface PaperPendingOrder {
  strategy: string
  strategy_name: string
  symbol: string
  signal_date: string
  ref_price: number
  stop_loss: number
  target: number
  score: number
  note: string
  max_hold: number
  limit_price?: number | null
  timing_note?: string | null
}

export interface PaperClosedTrade {
  strategy: string
  strategy_name: string
  symbol: string
  entry_date: string
  entry_price: number
  exit_date: string
  exit_price: number
  reason: string
  days_held: number
  qty: number
  pnl: number
  ret_pct: number
  note: string
}

export interface ModelFeedbackReport {
  snapshot_days: number
  snapshot_rows: number
  labeled_rows: number
  final_labels: number
  min_labels_required: number
  min_dates_required: number
  label_definition: string
  brier_score: number | null
  calibration: Array<{ bucket: string; count: number; avg_predicted_pct: number | null; realized_hit_pct: number | null }>
  fwd_5d: { n: number; avg_all_pct: number | null; n_top: number; avg_top_pct: number | null; hit_top_pct: number | null }
  fwd_10d: { n: number; avg_all_pct: number | null; n_top: number; avg_top_pct: number | null; hit_top_pct: number | null }
  engine_lift: Array<{
    engine: string
    label: string
    n_bullish: number
    hit_when_bullish_pct: number | null
    hit_otherwise_pct: number | null
    lift_pts: number | null
  }>
  active_multipliers: Array<{ engine: string; label: string; multiplier: number }>
  learning_status: string
  learning_reason: string
  weights_version: number
  weights_adopted: boolean
  last_candidate: Record<string, unknown> | null
  history: Array<Record<string, unknown>>
}

export interface RlBanditArm {
  arm: string
  label: string
  pulls: number
  wins: number
  win_rate_pct: number | null
  avg_reward: number
  last_reward: number | null
  expected_reward: number
  exploration_bonus: number
  ucb_score: number
  weight: number
  weight_pct: number
  theta: number[]
}

export interface RlBanditReport {
  algorithm: string
  phase: string
  sessions_learned: number
  total_arm_updates: number
  gamma: number
  alpha: number
  temperature: number
  current_context: {
    vec: number[]
    label: string
    raw: {
      hmm_bull_prob_pct: number
      india_vix: number
      nifty_20d_pct: number
      fluid_breadth: number
      global_cue_pct: number
    }
  }
  arms: RlBanditArm[]
  recent_updates: Array<{
    date: string
    context_label: string
    bench_ret_pct: number
    rewards: Record<string, number>
    best_arm: string | null
  }>
  updated_at: string | null
}

export interface AtlasNode {
  id: string
  col: number
  layer: string
  title: string
  badge: string
  metric: string
  status: string
  tab: string
  color: string
  plain_english: string
  live_summary: string
  feeds_into: string[]
  when_to_check: string
}

export interface AtlasOverviewData {
  clock: {
    ist_time: string
    phase: string
    active_step: number
    label: string
  }
  hero: {
    stance: string
    stance_summary: string
    headline: string
    regime_label: string
    india_vix: number | null
    nifty_20d_pct: number | null
    global_cue_pct: number | null
    holdings_count: number
    target_holdings_count: number
    equity_total_inr: number
    freed_capital_inr: number
    exits_count: number
    exits_preview: string[]
    buys_count: number
    buys_preview: string[]
    guardrails: string[]
    evolution_gen: number
    evolution_loops: string
    auto_pilot: boolean
    next_run: string
    behaviour_score: number | null
    weekly_goal_inr: number | null
  }
  nodes: AtlasNode[]
  edges: Array<{ from: string; to: string }>
  routine: Array<{
    step: number
    window: string
    title: string
    summary: string
    tabs: Array<{ label: string; tab: string }>
  }>
  quick_xray_symbols: string[]
  live_shocks?: LiveShockRadarData | null
}

export interface LiveShockHeadline {
  title: string
  source: string
  url: string
  published_at: string
}

export interface LiveShockVeto {
  symbol: string
  day_chg_pct: number
  rvol: number
  scope: string
  category?: string
  action_tag?: string
  veto_buy: boolean
  headline_reason?: string
  playbook?: string
}

export interface LiveShockItem {
  found?: boolean
  error?: string
  symbol: string
  name: string
  sector: string
  owned: boolean
  cur_val_inr: number | null
  pnl_pct: number | null
  price: number
  prev_close: number
  day_chg_pct: number
  rvol: number
  ma50: number | null
  ma200: number | null
  vs_50dma_pct: number | null
  broke_50dma: boolean
  day_low: number
  day_high: number
  bar_date: string
  sector_bench_name: string
  sector_chg_pct: number
  nifty_chg_pct: number
  rel_vs_sector_pct: number
  scope: string
  direction: 'down' | 'up'
  model_verdict: string | null
  model_composite: number | null
  model_stop_loss: number | null
  broke_stop: boolean
  model_conflict: boolean
  category: string
  severity: 'critical' | 'high' | 'medium' | 'positive'
  veto_buy: boolean
  action_tag: string
  headline_reason: string
  playbook: string
  ai_powered?: boolean
  headlines: LiveShockHeadline[]
  elapsed_seconds?: number
  checked_at?: string
}

export interface LiveShockRadarData {
  updated_at: string
  elapsed_seconds: number
  session_date: string
  nifty_chg_pct: number
  stocks_scanned: number
  flagged_count: number
  down_shock_count: number
  up_surge_count: number
  model_conflict_count: number
  veto_count: number
  veto_symbols: string[]
  shocks: LiveShockItem[]
}

export interface MfScanJob {
  job_id: string
  status: 'running' | 'completed' | 'failed'
  started_at: string
  finished_at: string | null
  total: number
  completed: number
  fetched_live: number
  cached_reused: number
  errors: number
  message: string
}

export interface MfRadarStockRow {
  symbol: string
  name: string
  sector: string
  owned: boolean
  pnl_pct: number | null
  cur_val_inr: number | null
  price: number | null
  latest_quarter: string
  mf_total_pct: number
  mf_qoq_chg: number
  active_mf_total_pct: number
  active_mf_qoq_chg: number
  houses_count: number
  buying_count: number
  selling_count: number
  fresh_entry_count: number
  active_fresh_entry_count: number
  exit_count: number
  verdict: string | null
  composite: number | null
  omni_win_prob_pct: number | null
  new_entrants: Array<{ amc: string; curr_pct: number; is_active: boolean; scheme: string }>
  top_buyers: Array<{ amc: string; prev_pct: number; curr_pct: number; chg: number; is_new: boolean }>
  top_sellers: Array<{ amc: string; prev_pct: number; curr_pct: number; chg: number; is_exit: boolean }>
  fii_quality_grade?: string | null
  shell_risk_flag?: boolean
  shell_risk_reason?: string
  tier1_fii_pct?: number
  tier1_fii_qoq?: number
  sovereign_fii_pct?: number
  passive_fii_pct?: number
  odi_fii_pct?: number
  unverified_fii_pct?: number
  tier1_fii_fresh_count?: number
  top_tier1_fiis?: Array<{
    house: string
    name: string
    tier: string
    tier_label: string
    curr_pct: number
    chg: number
    is_new: boolean
  }>
  unverified_fiis?: Array<{
    house: string
    name: string
    curr_pct: number
    chg: number
    is_shell_hint: boolean
  }>
}

export interface MfAmcMove {
  symbol: string
  name: string
  sector: string
  owned: boolean
  price: number | null
  verdict: string | null
  omni_win_prob_pct: number | null
  prev_pct: number
  curr_pct: number
  chg: number
  is_active_equity: boolean
  top_scheme: string
  quarter: string
}

export interface MfAmcSummary {
  amc: string
  stocks_held: number
  new_count: number
  active_new_count: number
  increased_count: number
  decreased_count: number
  exits_count: number
  owned_overlap_count: number
  new_entries: MfAmcMove[]
  increased: MfAmcMove[]
  decreased: MfAmcMove[]
  exits: MfAmcMove[]
}

export interface FiiHouseMove {
  symbol: string
  name: string
  sector: string
  owned: boolean
  price: number | null
  verdict: string | null
  prev_pct: number
  curr_pct: number
  chg: number
  is_new: boolean
  entity_name: string
  quarter: string
}

export interface FiiHouseSummary {
  house: string
  tier: string
  tier_label: string
  stocks_held: number
  new_count: number
  increased_count: number
  owned_overlap_count: number
  new_entries: FiiHouseMove[]
  increased: FiiHouseMove[]
  holdings: FiiHouseMove[]
}

export interface MfRadarData {
  updated_at: string
  stocks_indexed: number
  stocks_with_mf: number
  portfolio_total: number
  portfolio_scheme_covered: number
  fresh_entry_stocks_count: number
  active_fresh_entry_stocks_count: number
  amc_count: number
  fii_indexed_count?: number
  fii_marquee_count?: number
  fii_shell_risk_count?: number
  fresh_entries: MfRadarStockRow[]
  top_accumulations: MfRadarStockRow[]
  top_exits: MfRadarStockRow[]
  portfolio_buying: MfRadarStockRow[]
  portfolio_selling: MfRadarStockRow[]
  amcs: MfAmcSummary[]
  fii_fresh_entries?: MfRadarStockRow[]
  fii_marquee_accum?: MfRadarStockRow[]
  fii_shell_warnings?: MfRadarStockRow[]
  fii_houses?: FiiHouseSummary[]
  monthly_news: Array<{ title: string; source: string; url: string; date: string }>
  scan_job?: MfScanJob | null
}

export interface GeneticGeneItem {
  key: string
  label: string
  group: string
  value: number
  unit: string
  lo: number
  hi: number
  norm_pct: number
}

export interface GeneticGenerationPoint {
  gen: number
  best_fitness: number
  median_fitness: number
  best_sharpe: number
  best_alpha_pct: number
  diversity: number
}

export interface GeneticStockRow {
  symbol: string
  name: string
  sector: string
  owned: boolean
  as_of: string
  price: number
  ga_score: number
  rsi14: number
  passes_rsi_gate: boolean
  signal: string
  stop_loss: number
  target_price: number
  max_hold_days: number
  expected_rr: number
  top_drivers: string[]
}

export interface GeneticStatsBlock {
  fitness: number
  total_return_pct: number
  benchmark_return_pct: number
  alpha_vs_nifty_pct: number
  sharpe: number
  max_drawdown_pct: number
  win_rate_pct: number
  profit_factor: number
  trades: number
  avg_trade_pct: number
}

export interface GeneticAlphaData {
  updated_at: string
  elapsed_seconds: number
  champion_version: number
  evolutions_total: number
  promoted_this_run: boolean
  gate_reason: string
  config: {
    generations: number
    population_size: number
    organisms_evaluated: number
    stocks_modeled: number
    cost_round_trip_pct: number
    purge_sessions: number
    train_range: string
    oos_range: string
  }
  train_stats: GeneticStatsBlock
  oos_validation: GeneticStatsBlock & {
    oos_edge_verified: boolean
    honest_verdict: string
  }
  apex_genome: GeneticGeneItem[]
  generation_history: GeneticGenerationPoint[]
  top_buys: GeneticStockRow[]
  holdings_ga: GeneticStockRow[]
  stocks: GeneticStockRow[]
}

export interface IndustryRsStock {
  symbol: string
  price: number
  ret_1m_pct: number
  ret_3m_pct: number
  rs_vs_nifty_3m: number
  owned: boolean
}

export interface IndustryRsItem {
  id: string
  rank: number
  name: string
  color: string
  rs_now: number
  rs_1m_ago: number
  rs_3m_ago: number
  rs_6m_ago: number
  delta_1m: number
  delta_3m: number
  ret_1m_pct: number
  ret_3m_pct: number
  ret_1y_pct: number
  stock_count: number
  owned_count: number
  series: number[]
  stocks: IndustryRsStock[]
}

export interface IndustryRsTrendData {
  updated_at: string
  elapsed_seconds: number
  as_of: string
  start_date: string
  industry_count: number
  stocks_tracked: number
  dates: string[]
  industries: IndustryRsItem[]
  rising_stars: Array<{ id: string; name: string; rank: number; rs_now: number; delta_1m: number }>
}

export interface MfStockDetailData {
  symbol: string
  name: string
  found: boolean
  error?: string
  latest_quarter: string
  prev_quarter: string
  mf_total_pct: number
  mf_qoq_chg: number
  active_mf_total_pct: number
  active_mf_qoq_chg: number
  houses_count: number
  fresh_entry_count: number
  active_fresh_entry_count: number
  exit_count: number
  houses: Array<{
    amc: string
    prev_pct: number
    curr_pct: number
    chg: number
    is_new: boolean
    is_exit: boolean
    is_active_equity: boolean
    is_active_new: boolean
    action: string
    top_scheme: string
    scheme_count: number
  }>
  schemes: Array<{
    amc: string
    scheme: string
    is_passive_or_arb: boolean
    prev_pct: number
    curr_pct: number
    chg: number
    is_new: boolean
    is_exit: boolean
  }>
  fii_quality_grade?: string | null
  shell_risk_flag?: boolean
  shell_risk_reason?: string
  fii_named_total_pct?: number
  fii_named_qoq_chg?: number
  tier1_fii_pct?: number
  tier1_fii_qoq?: number
  sovereign_fii_pct?: number
  passive_fii_pct?: number
  odi_fii_pct?: number
  unverified_fii_pct?: number
  tier1_fii_count?: number
  tier1_fii_fresh_count?: number
  fii_holders?: Array<{
    name: string
    house: string
    tier: string
    tier_label: string
    is_reputable: boolean
    is_shell_hint: boolean
    prev_pct: number
    curr_pct: number
    chg: number
    is_new: boolean
    is_exit: boolean
    action: string
  }>
}

export interface StockXrayData {
  found: boolean
  symbol: string
  message?: string
  name?: string
  sector?: string
  price?: number | null
  policy_excluded?: boolean
  holding?: {
    owned: boolean
    qty: number
    avg_cost: number | null
    cur_val: number
    pnl_pct: number | null
    weight_pct: number
  }
  engines?: {
    committee: {
      verdict: string
      composite: number | null
      bull: number | null
      bear: number | null
      cfa: number | null
      risk: number | null
      headline: string | null
    }
    omni_ml: {
      win_prob_pct: number | null
      verdict: string | null
      engines_agreeing: number | null
      setup_type: string | null
      stop_loss: number | null
      target: number | null
    }
    fluid: {
      verdict: string | null
      score: number | null
      peclet: number | null
      regime: string | null
    }
    sde: {
      p_up_pct: number | null
      ev_pct: number | null
      vol_pct: number | null
      jump_risk: boolean | null
      regime: string | null
    }
    global_echo: {
      pred_gap_pct: number | null
      oos_hit_pct: number | null
      mode: string | null
    }
    cfa_fund: {
      grade: string | null
      mos_pct: number | null
      pe: number | null
      roe_pct: number | null
      rev_growth_pct: number | null
    }
    lead_lag: {
      active_echo: string
    }
    volume_3d?: {
      signal: string | null
      footprint: string | null
      pred_low: number | null
      pred_mid: number | null
      pred_high: number | null
      pred_mid_pct: number | null
      p_up_pct: number | null
      rvol_1d: number | null
    }
  }
}

export interface NeuralFeedbackSummary {
  weight_version: number
  updates_applied: number
  updates_rejected: number
  last_status: string
  last_reason: string
  last_checked_at: string | null
  last_promoted_at: string | null
  total_logged: number
  logged_days: number
  matured_count: number
  pending_for_backprop: number
  min_feedback_required: number
  live_mae_pct: number | null
  live_in_band_pct: number | null
  live_direction_hit_pct: number | null
  recent_graded: Array<{
    pred_date: string
    symbol: string
    start_price: number
    pred_low: number
    pred_mid: number
    pred_high: number
    pred_mid_pct: number
    actual_date: string
    actual_price: number
    actual_ret_pct: number
    abs_err_pct: number
    in_band: boolean
  }>
  history: Array<{
    at: string
    outcome: string
    version: number
    feedback_rows: number
    champ_pinball: number
    chall_pinball: number
    reason: string
  }>
}

export interface NeuralPatternStock {
  symbol: string
  name: string
  sector: string
  owned: boolean
  as_of: string
  price: number
  neural_win_prob_pct: number
  expected_10d_pct: number
  pred_5d_low?: number
  pred_5d_mid?: number
  pred_5d_high?: number
  pred_5d_low_pct?: number
  pred_5d_mid_pct?: number
  pred_5d_high_pct?: number
  signal: string
  pattern: string
  attention_focus: string
  attention_30d: number[]
  stop_loss: number
  target_price: number
  omni_win_prob_pct: number | null
}

export interface NeuralPatternData {
  updated_at: string
  elapsed_seconds: number
  architecture: {
    name: string
    device: string
    parameters: number
    input_shape: string
    horizon_days: number
    price_horizon_days?: number
    target: string
    best_epoch: number
    prod_epoch: number
    weights_saved: boolean
    weight_version?: number
  }
  oos_validation: {
    train_sequences: number
    val_sequences: number
    test_sequences: number
    train_end: string
    test_start: string
    purge_days: number
    oos_auc: number
    oos_spearman_ic: number
    top_decile_avg_10d_pct: number
    bottom_decile_avg_10d_pct: number
    decile_spread_pct: number
    top_decile_hit_pct: number
    base_hit_rate_pct: number
    oos_price_mae_5d_pct?: number
    oos_band_coverage_5d_pct?: number
    honest_verdict: string
  }
  feedback?: NeuralFeedbackSummary
  stocks_scored: number
  pattern_counts: Record<string, number>
  top_buys: NeuralPatternStock[]
  top_caution: NeuralPatternStock[]
  holdings_neural: NeuralPatternStock[]
  stocks: NeuralPatternStock[]
}

export interface LivingOrganMeta {
  id: string
  ticker: string
  short_name: string
  name: string
  color: string
  portfolio: {
    weight_pct: number
    value_inr: number
    count: number
    stocks: Array<{ symbol: string; value_inr: number; weight_pct: number; pnl_pct: number }>
  }
}

export interface LivingOrganDay {
  c: number
  r1: number
  r5: number
  r20: number
  a20: number
  rs: number
  rm: number
  en: number
  fl: number
  vit: number
  ph: 'Thriving' | 'Awakening' | 'Fatiguing' | 'Draining'
}

export interface LivingFrame {
  date: string
  heart: {
    close: number
    r1: number
    r5: number
    r20: number
    vs50: number
    vix: number
    bpm: number
    health: number
    regime: string
    breadth_thriving: number
    portfolio_vitality: number
  }
  inflow: string[]
  outflow: string[]
  organs: Record<string, LivingOrganDay>
}

export interface LivingExchangeData {
  updated_at: string
  elapsed_seconds: number
  sessions: number
  start_date: string
  end_date: string
  organs: LivingOrganMeta[]
  events: Array<{ idx: number; date: string; label: string; kind: string }>
  frames: LivingFrame[]
}

export interface VolumePulseStock {
  symbol: string
  name: string
  sector: string
  owned: boolean
  as_of: string
  price: number
  pred_3d_low: number
  pred_3d_mid: number
  pred_3d_high: number
  pred_3d_low_pct: number
  pred_3d_mid_pct: number
  pred_3d_high_pct: number
  p_up_1_5_pct: number
  p_positive_pct: number
  signal: string
  footprint: string
  footprint_reason: string
  rvol_1d: number
  cmf_5d: number
  clv_1d: number
  vwap5_dist_atr: number
  rsi2: number
  vdu_pullback: number
  fusion_nudge_pct: number
  fusion_notes: string[]
  stop_3d: number
  target_3d: number
}

export interface VolumePulseData {
  updated_at: string
  elapsed_seconds: number
  horizon_days: number
  up_threshold_pct: number
  stocks_modeled: number
  oos_validation: {
    train_rows: number
    test_rows: number
    train_end: string
    test_start: string
    purge_days: number
    oos_auc_up_1_5: number
    oos_auc_positive: number
    oos_spearman_ic: number
    top_decile_avg_3d_pct: number
    bottom_decile_avg_3d_pct: number
    decile_spread_pct: number
    top_decile_hit_pct: number
    base_up_rate_pct: number
    band_p10_p90_coverage_pct: number
    honest_verdict: string
  }
  top_features: Array<{ feature: string; label: string; coef: number }>
  footprint_counts: Record<string, number>
  top_bullish: VolumePulseStock[]
  top_caution: VolumePulseStock[]
  holdings_pulse: VolumePulseStock[]
  stocks: VolumePulseStock[]
}

export interface EvolutionReport {
  generation: number
  loops_active: number
  loops_total: number
  last_run_at: string | null
  loops: {
    committee_chair?: {
      status: string
      adopted: boolean
      version: number
      n_votes: number
      n_days: number
      min_votes_required: number
      min_days_required: number
      weights: Record<string, number>
      oos_champion_spread: number | null
      oos_challenger_spread: number | null
      reason: string
    }
    omni_meta?: {
      status: string
      adopted: boolean
      version: number
      final_labels: number
      min_labels_required: number
      snapshot_days: number
      min_dates_required: number
      brier_score: number | null
      reason: string
    }
    rl_bandit?: {
      status: string
      sessions_learned: number
      total_arm_updates: number
      regime: string
      top_arm: string
      top_arm_weight_pct: number
    }
    layer1_swing_ml?: {
      status: string
      retrained: boolean
      age_days: number
      retrain_cadence_days: number
      oos_auc: number | null
      detail: string
    }
    parametric_rolling?: {
      global_echo_mode: string
      sde_stocks_fitted: number
      status: string
    }
    exit_geometry?: {
      status: string
      closed_trades: number
      min_required: number
      suggestion: string
    }
    neural_price_backprop?: {
      status: string
      weight_version: number
      updates_applied: number
      total_logged: number
      matured_count: number
      pending_for_backprop: number
      min_feedback_required: number
      live_mae_pct: number | null
      live_in_band_pct: number | null
      reason: string
    }
    beast_darwinism_exec?: {
      status: string
      exec_version: number
      thriving_models: number
      muted_models: number
      episodes_indexed: number
      reason: string
    }
    genetic_evolution?: {
      status: string
      champion_version: number
      evolutions_total: number
      oos_sharpe: number | null
      oos_alpha_pct: number | null
      oos_win_rate_pct: number | null
      reason: string
    }
  }
  changelog: Array<{ at: string; loop: string; outcome: string; detail: string }>
}

export interface BeastEpisodicTwin {
  date: string
  similarity_pct: number
  regime: string
  vix: number
  nifty_fwd_5d_pct: number
  nifty_fwd_10d_pct: number
  top_winner_10d: string
  top_loser_10d: string
}

export interface BeastEpisodicMemory {
  ready: boolean
  reason?: string
  episodes_indexed?: number
  today_date?: string
  today_regime?: string
  avg_nifty_5d_pct?: number
  avg_nifty_10d_pct?: number
  positive_10d_rate_pct?: number
  favored_sectors?: Array<{ id: string; name: string; avg_10d_pct: number }>
  lagging_sectors?: Array<{ id: string; name: string; avg_10d_pct: number }>
  twins?: BeastEpisodicTwin[]
  summary?: string
}

export interface BeastDarwinismModel {
  id: string
  name: string
  fitness: number
  status: string
  trust_multiplier: number
  rl_weight_pct: number
  live_return_pct: number
  alpha_vs_nifty_pct: number
  closed_trades: number
  sig_5d_avg_pct: number | null
  sig_5d_hit_pct: number | null
  oos_note: string
}

export interface BeastExecutionPolicy {
  version: number
  stop_atr_mult: number
  target_rr: number
  default_max_hold: number
  gap_chase_threshold_pct: number
  last_evolved_at: string | null
  status: string
  closed_trades?: number
  min_required?: number
  reason: string
}

export interface BeastReport {
  updated_at: string
  beast_iq: number
  generation: number
  loops_active: number
  loops_total: number
  episodic_memory: BeastEpisodicMemory
  darwinism: {
    models_tracked: number
    thriving_count: number
    muted_count: number
    models: BeastDarwinismModel[]
    trust_map: Record<string, number>
  }
  execution_policy: BeastExecutionPolicy
}

export interface PaperDashboardData {
  initialized: boolean
  start_date?: string | null
  start_capital?: number
  last_bar_date?: string | null
  last_signal_date?: string | null
  last_cycle_at?: string | null
  sessions_live?: number
  rules?: {
    position_size_pct: number
    max_positions: number
    max_new_per_day: number
    cost_round_trip_pct: number
    fill: string
    default_max_hold: number
  }
  scheduler: PaperSchedulerStatus
  benchmark?: {
    symbol: string
    equity: number
    total_return_pct: number
    max_drawdown_pct: number
    equity_curve: PaperEquityPoint[]
  }
  leader?: { id: string; name: string; basis: string | null } | null
  strategies?: PaperStrategyStats[]
  positions?: PaperPosition[]
  pending?: PaperPendingOrder[]
  closed_recent?: PaperClosedTrade[]
  cycle_log?: Array<Record<string, unknown>>
  feedback: ModelFeedbackReport
  rl_bandit?: RlBanditReport | null
  evolution?: EvolutionReport | null
  beast?: BeastReport | null
}

export interface EchoStockRow {
  symbol: string
  name: string
  sector: string
  owned: boolean
  last_close: number
  last_bar_date: string
  predicted_gap_pct: number
  drivers_explain: Array<{ driver: string; name: string; contrib_pct: number }>
  oos_sign_hit_pct: number | null
  oos_corr: number
  gap_continuation_up_pct: number | null
  gap_continuation_down_pct: number | null
  avg_abs_gap_pct: number
}

export interface EchoLink {
  driver: string
  driver_name: string
  driver_group: string
  symbol: string
  sector: string
  owned: boolean
  corr: number
  t_stat: number
  beta: number
  corr_y1: number
  corr_y2: number
  live_driver_move_pct: number
  live_implied_gap_pct: number
}

export interface EchoDriverRow {
  driver: string
  name: string
  group: string
  move_pct: number
  z: number
  as_of: string
  last: number
  links_count: number
  top_links: EchoLink[]
}

export interface GlobalEchoData {
  updated_at: string
  elapsed_seconds: number
  last_nse_session: string
  target_session: string
  mode: string
  uses_asia: boolean
  asia_markets_in: number
  asia_live: Array<{
    driver: string
    name: string
    prev_close_date?: string
    preopen_move_pct?: number | null
    latest_move_pct?: number | null
    last_bar_close_ist?: string | null
  }>
  gap_behaviour: Array<{ bucket: string; count: number; avg_open_to_close_pct: number; close_above_open_pct: number }>
  sessions_modeled: number
  drivers_count: number
  stocks_modeled: number
  model_quality: {
    median_oos_sign_hit_pct: number | null
    median_oos_corr: number | null
    us_only: { median_sign_hit_pct: number | null; median_corr: number | null }
    us_asia: { median_sign_hit_pct: number | null; median_corr: number | null }
    reliable_stocks: number
    note: string
  }
  drivers: EchoDriverRow[]
  predicted_gaps_down: EchoStockRow[]
  predicted_gaps_up: EchoStockRow[]
  portfolio_gaps: EchoStockRow[]
  links: EchoLink[]
  all_stocks: EchoStockRow[]
}

export interface CommitteeAgentVote {
  agent: 'bull' | 'bear' | 'cfa' | 'risk'
  label: string
  score: number
  stance: string
  points: string[]
  size_pct_of_capital?: number
}

export interface CommitteeReview {
  symbol: string
  name: string
  sector: string
  owned: boolean
  position_weight_pct: number
  pnl_pct: number | null
  price: number
  stop_loss: number
  target_price: number
  omni_win_prob_pct: number
  agents: CommitteeAgentVote[]
  composite: number
  verdict: string
  dissent: string[]
  size_pct: number
  memo: string
  ai_memo?: CommitteeAiMemo | null
  live_shock?: LiveShockVeto | null
  unified?: {
    aus: number
    action: string
    conviction: number
    short_score: number
    swing_score: number
    top: string[]
  } | null
}

export interface CommitteeAiMemo {
  headline: string
  thesis: string
  bull_case: string[]
  bear_case: string[]
  key_risk: string
  what_would_change_our_mind: string
  action: string
  generated_at: string
  verdict: string
  composite: number
}

export interface LlmStatus {
  configured: boolean
  provider: string
  model: string
  calls_today: number
  daily_cap: number
  tokens_today: number
  errors_today: number
}

export interface CommitteeScoreRow {
  calls: number
  n_5d: number
  avg_5d: number | null
  hit_5d: number | null
  n_10d: number
  avg_10d: number | null
  hit_10d: number | null
}

export interface CioPolicy {
  mode: 'consolidate' | 'balanced' | 'growth'
  excluded_sectors: string[]
  target_holdings_count: number
  max_single_stock_pct: number
  max_actions_per_day: number
}

export interface CioExitItem {
  symbol: string
  sector: string
  action: string
  qty: number
  price: number
  est_value_inr: number
  pnl_pct: number | null
  composite: number
  bear_score: number
  reason: string
}

export interface CioBuyItem {
  symbol: string
  sector: string
  owned: boolean
  action: string
  verdict: string
  price: number
  stop_loss: number | null
  target_price: number | null
  position_weight_pct: number
  composite: number
  bull_score: number
  bear_score: number
  cfa_score: number
  timing_note: string
  live_shock_veto?: LiveShockVeto | null
  aus?: number | null
  aus_action?: string | null
  reason: string
  suggested_inr: number
}

export interface CioBrief {
  stance: string
  stance_summary: string
  headline: string
  policy: CioPolicy
  available_sectors: string[]
  rl_chair: {
    weights: { bull: number; cfa: number; risk: number; bear_inv: number }
    regime_label: string
    regime_raw: Record<string, number>
    rl_phase: string
    sessions_learned: number
    top_arms: Array<{ arm: string; label: string; weight_pct: number }>
    rationale: string
  }
  portfolio_snapshot: {
    holdings_count: number
    target_holdings_count: number
    equity_total_inr: number
    behaviour_score: number | null
    freed_capital_inr: number
    net_stock_count_delta: number
  }
  exits: CioExitItem[]
  buys: CioBuyItem[]
  blocked_by_policy: Array<{ symbol: string; sector: string; verdict: string; reason: string }>
  guardrails: string[]
}

export interface CommitteeData {
  updated_at: string
  session_date: string
  ai?: LlmStatus
  reviewed: number
  counts: Record<string, number>
  cio?: CioBrief
  new_ideas: CommitteeReview[]
  holdings: CommitteeReview[]
  agent_scorecard: {
    vote_days: number
    total_votes: number
    agents: Array<CommitteeScoreRow & { agent: string; label: string; call: string }>
    verdicts: Array<CommitteeScoreRow & { verdict: string }>
  }
}

export interface CoachInsight {
  severity: 'high' | 'medium' | 'low'
  title: string
  detail: string
  fix: string
}

export interface CoachReport {
  updated_at: string
  behaviour_score: number
  has_tradebook: boolean
  tradebook_error: string | null
  how_to_export: string
  insights: CoachInsight[]
  holdings: {
    equity_positions: number
    equity_value: number
    deep_losers: Array<{
      symbol: string
      pnl_pct: number
      cur_val: number
      invested: number
      committee_verdict: string | null
      composite: number | null
      would_buy_today: boolean
    }>
    deep_losers_value: number
    deep_losers_value_pct: number
    losers_committee_says_trim_or_exit: number
    tiny_positions: string[]
    effective_positions: number | null
    top5_weight_pct: number
    multibaggers: Array<{ symbol: string; pnl_pct: number; weight_pct: number }>
  }
  tradebook: null | {
    trades: number
    first_date: string
    last_date: string
    symbols_traded: number
    round_trips: number
    realized_pnl: number
    win_rate_pct: number | null
    avg_win_pct: number | null
    avg_loss_pct: number | null
    payoff_ratio: number | null
    profit_factor: number | null
    median_hold_days_winners: number | null
    median_hold_days_losers: number | null
    disposition: { pgr_pct: number | null; plr_pct: number | null; effect_pts: number | null }
    sold_too_early: {
      left_on_table_60d_rs: number
      saved_by_selling_60d_rs: number
      net_vs_holding_60d_rs: number
      net_if_held_until_today_rs: number
      worst: Array<{ symbol: string; date: string; sell_price: number; price_60d_later: number; delta_rs: number }>
    }
    chasing: { chase_buys: number; chase_share_pct: number; chase_fwd_20d_avg_pct: number | null; other_fwd_20d_avg_pct: number | null }
    averaging_down: { adds_to_losers: number; fwd_60d_avg_pct: number | null; other_buys_fwd_60d_avg_pct: number | null }
    activity: { trades_per_month: number; traded_value_rs: number; est_cost_drag_rs: number }
    unmatched_sell_note: string | null
  }
}

export interface GoalWeek {
  week: string
  pnl: number
  market: number
  edge: number
  target: number
  sessions: number
  estimated: boolean
  end_value: number
}

export interface GoalHabit {
  id: string
  title: string
  how: 'auto' | 'manual'
  done: boolean
  detail: string
}

export interface GoalSettings {
  annual_target_pct: number
  stretch_target_pct: number
  max_weekly_loss_rs: number
  max_drawdown_pct: number
  max_risk_per_trade_rs: number
  max_total_swing_risk_rs: number
  target_stock_count: number
  consolidate_per_week: number
}

export interface GoalDashboard {
  updated_at: string | null
  anchor_date: string | null
  settings: GoalSettings
  beta_used: number
  total_value: number
  target: { annual_pct: number; weekly_rs: number; stretch_weekly_rs: number; annual_rs: number }
  rolling_13w: {
    weeks: number
    avg_pnl: number
    avg_edge: number
    positive_weeks_pct: number | null
    vs_target_pct: number | null
    includes_estimates: boolean
  }
  current_week: GoalWeek | null
  current_week_is_live: boolean
  drawdown_pct: number
  weeks: GoalWeek[]
  habits: GoalHabit[]
  habits_done: number
  guardrails: {
    mode: string
    weekly_loss: { value: number; limit: number; breach: boolean }
    drawdown: { value: number; limit: number; breach: boolean }
    swing_risk: { value: number; limit: number; breach: boolean; per_trade: Array<{ symbol: string; risk_rs: number }> }
  }
  notes: string[]
}

export interface SdeFitCore {
  price: number
  n_days: number
  drift_raw_pct: number
  drift_used_pct: number
  drift_se_pct: number
  vol_pct: number
  vol_now_pct: number
  vol_long_run_pct: number
  garch: { w: number; a: number; b: number; persistence: number } | null
  jumps_per_year: number
  jump_mean_pct: number
  jump_abs_avg_pct: number
  rho: number
  rho_t: number
  ar_significant: boolean
  variance_ratio_10d: number
  variance_ratio_z: number
  regime: string
  deviation_from_trend_pct: number
  trend_level: number
  best_model: string
  aic: Record<string, number>
}

export interface SdeStockRow extends SdeFitCore {
  symbol: string
  name: string
  sector: string
  sector_index: string | null
  owned: boolean
  beta_market: number
  gamma_sector: number | null
  share_market_pct: number
  share_sector_pct: number
  share_own_pct: number
  stop_loss: number
  target: number
  stop_pct: number
  target_pct: number
  p_target_first_pct: number
  p_stop_first_pct: number
  p_neither_pct: number
  expected_days_to_exit: number
  expected_value_pct: number
  ev_std_pct: number
  p_up_std_pct: number
  p_dn_std_pct: number
  exp_days_std: number
  range: Record<string, [number, number, number]>
  jump_risk: boolean
}

export interface SdeSectorRow extends SdeFitCore {
  index: string
  sector: string
  beta_market: number
  market_share_pct: number
}

export interface SdeLabData {
  updated_at: string
  elapsed_seconds: number
  equation: string
  odds_model: string | null
  stocks_fitted: number
  regime_counts: Record<string, number>
  best_model_counts: Record<string, number>
  nifty: Partial<SdeFitCore>
  sectors: SdeSectorRow[]
  stocks: SdeStockRow[]
  validation: {
    available: boolean
    reason?: string
    samples?: number
    setup?: string
    realized_hit_pct?: number
    brier_base_rate?: number
    variants?: Array<{ variant: string; brier: number; skill_vs_base_pct: number; auc: number }>
    best_variant?: string
    best_skill_vs_base_pct?: number
    has_skill?: boolean
    calibration?: Array<{ bucket: string; count: number; predicted_pct: number; realized_pct: number }>
  }
  notes: string[]
}

export interface UnifiedContribution {
  engine: string
  label: string
  head: 'short' | 'swing'
  z: number
  points: number
}

export interface UnifiedStockRow {
  symbol: string
  name: string
  sector: string
  cap_bucket: 'Large' | 'Mid' | 'Small' | 'Micro'
  turnover_cr: number | null
  owned: boolean
  pnl_pct: number | null
  price: number | null
  stop_loss: number | null
  target: number | null
  aus: number
  short_score: number
  swing_score: number
  conviction: number
  engines_used: number
  action: string
  gates: string[]
  committee_verdict: string | null
  committee_composite: number | null
  contributions: UnifiedContribution[]
  tilts: Array<{ label: string; points: number }>
}

export interface UnifiedEngineRow {
  id: string
  label: string
  head: 'short' | 'swing'
  live_bot: string | null
  prior_ic: number
  prior_src: string
  live_ic: number | null
  live_n: number
  live_excess_pct: number | null
  ledger_horizon_d: number
  shrunk_ic: number
  trust: number
  overlap: number
  weight: number
  coverage: number
}

export interface UnifiedChampion {
  champion: 'AUS' | 'Committee'
  reason: string
  graded_sessions?: number
  graded_rows?: number
  aus_ic_5d?: number | null
  committee_ic_5d?: number | null
  checked_at?: string
}

export interface UnifiedSignalData {
  updated_at: string
  elapsed_seconds: number
  stocks_scored: number
  head_weights: { short: number; swing: number }
  shrink_n0: number
  action_counts: Record<string, number>
  cap_bucket_counts?: Record<string, { scored: number; buys: number }>
  liquidity_floor_cr?: number
  engines: UnifiedEngineRow[]
  correlations: Array<{ a: string; b: string; rho: number; n: number }>
  champion: UnifiedChampion
  stocks: UnifiedStockRow[]
}

export interface WeeklyRotatorSlot {
  slot: number
  slot_status: string
  symbol: string
  name: string
  sector: string
  industry: string
  industry_rank: number | null
  cap_bucket: string
  owned: boolean
  turnover_cr: number
  fii_quality_grade: string | null
  price: number
  day_chg_pct: number
  rsi14: number
  atr14_pct: number
  rvol: number
  vs_dma20_pct: number
  vs_dma50_pct: number
  aus: number
  short_score: number
  swing_score: number
  conviction: number
  rotator_score: number
  stop_pct: number
  stop_loss: number
  target_1: number
  target_2: number
  max_chase_price: number
  blended_rr: number
  time_stop_days: number
  top_drivers: string[]
  allocated_inr: number
  suggested_qty: number
  max_risk_inr: number
  est_profit_inr: number
  standby_note?: string
}

export interface WeeklyRotatorBacktest {
  updated_at: string
  period: string
  universe_tested: number
  cost_round_trip_pct: number
  total_return_pct: number
  nifty_return_pct: number
  alpha_pct: number
  total_trades: number
  win_rate_pct: number
  avg_win_pct: number
  avg_loss_pct: number
  profit_factor: number
  max_drawdown_pct: number
  sharpe: number
  avg_hold_days: number
  equity_curve: Array<{ date: string; rotator_pct: number; nifty_pct: number }>
  recent_trades: Array<{
    symbol: string
    sector: string
    entry_date: string
    exit_date: string
    entry_px: number
    exit_px: number
    ret_pct: number
    pnl_inr: number
    hold_days: number
    reason: string
  }>
}

export interface WeeklyRotatorData {
  updated_at: string
  elapsed_seconds: number
  capital_inr: number
  slot_size_inr: number
  deployed_inr: number
  cash_buffer_inr: number
  regime: {
    mode: 'GREEN' | 'CAUTION' | 'DEFENSIVE'
    active_slots: number
    max_slots: number
    deploy_pct: number
    nifty_close: number | null
    nifty_dma20: number | null
    nifty_dma50: number | null
    nifty_above_20dma: boolean
    vix_close: number | null
    note: string
  }
  rules: {
    max_slots: number
    stop_loss_rule: string
    target_1_pct: number
    target_2_pct: number
    gap_guard_pct: number
    time_stop_days: number
    max_per_sector: number
    rsi_band: string
    dma20_band: string
  }
  slots: WeeklyRotatorSlot[]
  standby: WeeklyRotatorSlot[]
  filtered_out: Array<{
    symbol: string
    aus: number
    price: number
    rsi14: number
    vs_dma20_pct: number
    reasons: string[]
  }>
  candidates_scanned: number
  candidates_passed: number
  backtest: WeeklyRotatorBacktest | null
}
