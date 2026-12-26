import type {
  AlertsData,
  AlertRuleItem,
  CfaPortfolioRiskData,
  DarkHorsesData,
  DarkHorsesJob,
  FluidDynamicsData,
  LeadLagRadarData,
  MarketBuzzData,
  MarketPulse,
  MasterRankData,
  MlPredictionJob,
  Nifty100QuantLabData,
  OmniMlData,
  OptionHedgeQuote,
  PaperDashboardData,
  PaperSchedulerStatus,
  PortfolioAuditData,
  PortfolioJob,
  PortfolioQuantLabData,
  ScanJob,
  SectorRotationData,
  SellPlanData,
  SmartMoneyJob,
  SmartMoneyVennData,
  StockDetail,
  StockLeadLagData,
  SyncAllJob,
  TimeSeriesAnalysisData,
  TimeSeriesOverviewData,
  UniverseId,
  WatchlistData,
  ZerodhaStatus,
  ZerodhaSyncSummary,
} from './types'

const API_BASE = '/api'

export async function fetchMarketPulse(refresh = false): Promise<MarketPulse> {
  const res = await fetch(`${API_BASE}/market-pulse${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to fetch market pulse')
  return res.json()
}

export async function fetchLatestScan(universe?: UniverseId): Promise<{ has_data: boolean; scan: ScanJob | null }> {
  const q = universe ? `?universe=${universe}` : ''
  const res = await fetch(`${API_BASE}/scan/latest${q}`)
  if (!res.ok) throw new Error('Failed to load latest scan')
  return res.json()
}

export async function startScan(params: {
  universe: UniverseId
  min_swing_pct: number
  min_chart_score: number
  min_fundamental_score: number
  force_refresh_fundamentals?: boolean
}): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/scan`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  })
  if (!res.ok) throw new Error('Failed to start scan')
  return res.json()
}

export async function fetchScanJob(jobId: string): Promise<ScanJob> {
  const res = await fetch(`${API_BASE}/scan/${jobId}`)
  if (!res.ok) throw new Error('Failed to check scan status')
  return res.json()
}

export async function fetchStockDetail(symbol: string, minSwingPct = 5.0): Promise<StockDetail> {
  const res = await fetch(`${API_BASE}/stock/${encodeURIComponent(symbol)}?min_swing_pct=${minSwingPct}`)
  if (!res.ok) throw new Error(`Could not load chart & fundamentals for ${symbol}`)
  return res.json()
}

export async function fetchPortfolioSnapshot(): Promise<{ analyzed: boolean; job: PortfolioJob }> {
  const res = await fetch(`${API_BASE}/portfolio`)
  if (!res.ok) throw new Error('Failed to load portfolio')
  return res.json()
}

export async function startPortfolioAnalysis(params: {
  min_swing_pct: number
  force_refresh_fundamentals?: boolean
}): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/portfolio/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  })
  if (!res.ok) throw new Error('Failed to start portfolio analysis')
  return res.json()
}

export async function fetchPortfolioJob(jobId: string): Promise<PortfolioJob> {
  const res = await fetch(`${API_BASE}/portfolio/analyze/${jobId}`)
  if (!res.ok) throw new Error('Failed to check portfolio analysis status')
  return res.json()
}

export async function importPortfolioHoldings(rawText: string): Promise<{ imported_count: number }> {
  const res = await fetch(`${API_BASE}/portfolio/import`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ raw_text: rawText }),
  })
  if (!res.ok) {
    const errData = await res.json().catch(() => ({}))
    throw new Error(errData.detail || 'Failed to import portfolio')
  }
  return res.json()
}

export async function fetchLatestMlPrediction(): Promise<{ has_data: boolean; prediction: MlPredictionJob | null }> {
  const res = await fetch(`${API_BASE}/predict/latest`)
  if (!res.ok) throw new Error('Failed to load latest ML predictions')
  return res.json()
}

export async function startMlTraining(params: {
  universe: 'nifty100' | 'nifty200' | 'nifty500' | 'sector_leaders'
  target_pct: number
  stop_pct: number
  horizon_days: number
}): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/predict/train`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  })
  if (!res.ok) throw new Error('Failed to start ML training')
  return res.json()
}

export async function fetchMlJob(jobId: string): Promise<MlPredictionJob> {
  const res = await fetch(`${API_BASE}/predict/${jobId}`)
  if (!res.ok) throw new Error('Failed to check ML job status')
  return res.json()
}

export async function fetchSectorRotation(refresh = false): Promise<SectorRotationData> {
  const res = await fetch(`${API_BASE}/sectors${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to fetch sector rotation')
  return res.json()
}

export async function fetchPortfolioAudit(): Promise<PortfolioAuditData> {
  const res = await fetch(`${API_BASE}/portfolio/audit`)
  if (!res.ok) throw new Error('Failed to fetch portfolio audit')
  return res.json()
}

export async function fetchWatchlist(): Promise<WatchlistData> {
  const res = await fetch(`${API_BASE}/watchlist`)
  if (!res.ok) throw new Error('Failed to fetch watchlist')
  return res.json()
}

export async function addWatchlistItem(payload: {
  symbol: string
  entry_price: number
  target_price: number
  stop_loss: number
  qty?: number
  status?: 'watching' | 'active'
  setup_type?: string
  notes?: string
}): Promise<void> {
  const res = await fetch(`${API_BASE}/watchlist`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('Failed to add to watchlist')
}

export async function updateWatchlistItem(
  id: string,
  payload: {
    status?: 'watching' | 'active' | 'closed'
    exit_price?: number
    stop_loss?: number
    target_price?: number
    qty?: number
    notes?: string
  }
): Promise<void> {
  const res = await fetch(`${API_BASE}/watchlist/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('Failed to update watchlist item')
}

export async function deleteWatchlistItem(id: string): Promise<void> {
  const res = await fetch(`${API_BASE}/watchlist/${encodeURIComponent(id)}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to remove watchlist item')
}

export async function fetchMasterRank(): Promise<MasterRankData> {
  const res = await fetch(`${API_BASE}/master-rank`)
  if (!res.ok) throw new Error('Failed to fetch master ranked leaderboard')
  return res.json()
}

export async function fetchSellPlan(refresh = false): Promise<SellPlanData> {
  const res = await fetch(`${API_BASE}/portfolio/sell-plan${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to fetch AI sell plan')
  return res.json()
}

export async function fetchMarketBuzz(refresh = false): Promise<MarketBuzzData> {
  const res = await fetch(`${API_BASE}/sentiment${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to fetch market buzz & sentiment')
  return res.json()
}

export async function saveXBearerToken(token: string): Promise<{ x_api_configured: boolean }> {
  const res = await fetch(`${API_BASE}/sentiment/x-token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  })
  if (!res.ok) throw new Error('Failed to save X API token')
  return res.json()
}

export async function fetchCfaPortfolioRisk(refresh = false): Promise<CfaPortfolioRiskData> {
  const res = await fetch(`${API_BASE}/portfolio/cfa-risk${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to compute CFA portfolio risk analytics')
  return res.json()
}

export async function fetchLatestSmartMoney(): Promise<{ has_data: boolean; data: SmartMoneyVennData | null }> {
  const res = await fetch(`${API_BASE}/smart-money/latest`)
  if (!res.ok) throw new Error('Failed to fetch latest Smart Money Venn ML analysis')
  return res.json()
}

export async function startSmartMoneyAnalysis(forceRefresh = false): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/smart-money/run${forceRefresh ? '?force_refresh=true' : ''}`, {
    method: 'POST',
  })
  if (!res.ok) throw new Error('Failed to start Smart Money & Venn ML engine')
  return res.json()
}

export async function fetchSmartMoneyJob(jobId: string): Promise<SmartMoneyJob> {
  const res = await fetch(`${API_BASE}/smart-money/jobs/${encodeURIComponent(jobId)}`)
  if (!res.ok) throw new Error('Failed to poll Smart Money job status')
  return res.json()
}

export async function fetchLatestDarkHorses(): Promise<{ has_data: boolean; data: DarkHorsesData | null }> {
  const res = await fetch(`${API_BASE}/dark-horses/latest`)
  if (!res.ok) throw new Error('Failed to fetch latest Dark Horses report')
  return res.json()
}

export async function startDarkHorsesScan(): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/dark-horses/run`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to start Dark Horses scan')
  return res.json()
}

export async function fetchDarkHorsesJob(jobId: string): Promise<DarkHorsesJob> {
  const res = await fetch(`${API_BASE}/dark-horses/jobs/${encodeURIComponent(jobId)}`)
  if (!res.ok) throw new Error('Failed to check Dark Horses scan status')
  return res.json()
}

export async function fetchPortfolioQuantLab(refresh = false): Promise<PortfolioQuantLabData> {
  const res = await fetch(`${API_BASE}/quant/portfolio${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to compute Quant Math Lab analytics')
  return res.json()
}

export async function fetchNifty100QuantLab(refresh = false): Promise<Nifty100QuantLabData> {
  const res = await fetch(`${API_BASE}/quant/nifty100${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to compute NIFTY 100 Quant Math analytics')
  return res.json()
}

export async function fetchFluidDynamics(refresh = false): Promise<FluidDynamicsData> {
  const res = await fetch(`${API_BASE}/quant/fluid-dynamics${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to compute Market Fluid Dynamics analytics')
  return res.json()
}

export async function fetchLeadLagRadar(refresh = false): Promise<LeadLagRadarData> {
  const res = await fetch(`${API_BASE}/quant/lead-lag${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to compute Lead-Lag Echo Radar')
  return res.json()
}

export async function fetchStockLeadLag(symbol: string): Promise<StockLeadLagData> {
  const res = await fetch(`${API_BASE}/quant/lead-lag/${encodeURIComponent(symbol)}`)
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Lead-Lag lookup failed for ${symbol}`)
  }
  return res.json()
}

export async function fetchOptionHedgeQuote(params: {
  strike_offset_pct: number
  days_to_expiry: number
  vix_pct?: number
  hedge_coverage_pct?: number
}): Promise<OptionHedgeQuote> {
  const qs = new URLSearchParams({
    strike_offset_pct: String(params.strike_offset_pct),
    days_to_expiry: String(params.days_to_expiry),
    hedge_coverage_pct: String(params.hedge_coverage_pct ?? 100),
  })
  if (params.vix_pct !== undefined && !Number.isNaN(params.vix_pct)) {
    qs.set('vix_pct', String(params.vix_pct))
  }
  const res = await fetch(`${API_BASE}/quant/option-pricer?${qs.toString()}`)
  if (!res.ok) throw new Error('Failed to price Black-Scholes NIFTY protective put')
  return res.json()
}

export async function fetchTimeSeriesOverview(refresh = false): Promise<TimeSeriesOverviewData> {
  const res = await fetch(`${API_BASE}/timeseries/overview${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to load Time-Series segment & sector overview')
  return res.json()
}

export async function fetchTimeSeriesAnalysis(
  target: string,
  period: '2y' | '5y' | '10y' = '5y',
  refresh = false
): Promise<TimeSeriesAnalysisData> {
  const qs = new URLSearchParams({ target, period })
  if (refresh) qs.set('refresh', 'true')
  const res = await fetch(`${API_BASE}/timeseries/analyze?${qs.toString()}`)
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || `Could not analyze time-series for ${target}`)
  }
  return res.json()
}

export async function fetchOmniMl(refresh = false): Promise<OmniMlData> {
  const res = await fetch(`${API_BASE}/omni-ml${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to load Unified Omni-ML Meta-Predictor')
  return res.json()
}

export async function startSyncAll(): Promise<{ job_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/sync-all`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to start Sync All Live engines')
  return res.json()
}

export async function fetchSyncAllJob(jobId: string): Promise<SyncAllJob> {
  const res = await fetch(`${API_BASE}/sync-all/${encodeURIComponent(jobId)}`)
  if (!res.ok) throw new Error('Failed to poll Sync All status')
  return res.json()
}

export async function fetchZerodhaStatus(): Promise<ZerodhaStatus> {
  const res = await fetch(`${API_BASE}/zerodha/status`)
  if (!res.ok) throw new Error('Failed to check Zerodha Kite status')
  return res.json()
}

export async function saveZerodhaConfig(payload: {
  api_key: string
  api_secret: string
  redirect_url?: string
}): Promise<ZerodhaStatus> {
  const res = await fetch(`${API_BASE}/zerodha/config`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || 'Failed to save Zerodha credentials')
  }
  return res.json()
}

export async function syncZerodhaNow(): Promise<{ ok: boolean; sync: ZerodhaSyncSummary; status: ZerodhaStatus }> {
  const res = await fetch(`${API_BASE}/zerodha/sync`, { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || 'Zerodha live sync failed')
  }
  return res.json()
}

export async function disconnectZerodha(clearCredentials = false): Promise<ZerodhaStatus> {
  const res = await fetch(`${API_BASE}/zerodha/disconnect${clearCredentials ? '?clear_credentials=true' : ''}`, {
    method: 'POST',
  })
  if (!res.ok) throw new Error('Failed to disconnect Zerodha')
  return res.json()
}

export async function fetchAlerts(): Promise<AlertsData> {
  const res = await fetch(`${API_BASE}/alerts`)
  if (!res.ok) throw new Error('Failed to evaluate setup alerts')
  return res.json()
}

export async function fetchPaperDashboard(): Promise<PaperDashboardData> {
  const res = await fetch(`${API_BASE}/paper`)
  if (!res.ok) throw new Error('Failed to load paper trading dashboard')
  return res.json()
}

export async function runPaperCycle(): Promise<{ started: boolean; status: PaperSchedulerStatus }> {
  const res = await fetch(`${API_BASE}/paper/run`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to start paper trading cycle')
  return res.json()
}

export async function fetchPaperStatus(): Promise<PaperSchedulerStatus> {
  const res = await fetch(`${API_BASE}/paper/status`)
  if (!res.ok) throw new Error('Failed to check paper trading status')
  return res.json()
}

export async function setPaperAuto(enabled: boolean): Promise<PaperSchedulerStatus> {
  const res = await fetch(`${API_BASE}/paper/auto`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  })
  if (!res.ok) throw new Error('Failed to toggle paper auto-pilot')
  return res.json()
}

export async function createAlertRuleApi(payload: {
  symbol: string
  rule_type: string
  threshold: number
  note?: string
  severity?: 'critical' | 'opportunity' | 'info'
}): Promise<AlertRuleItem> {
  const res = await fetch(`${API_BASE}/alerts`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || 'Failed to create alert rule')
  }
  return res.json()
}

export async function updateAlertRuleApi(
  ruleId: string,
  payload: { enabled?: boolean; acknowledged?: boolean; threshold?: number; note?: string }
): Promise<AlertRuleItem> {
  const res = await fetch(`${API_BASE}/alerts/${encodeURIComponent(ruleId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('Failed to update alert rule')
  return res.json()
}

export async function deleteAlertRuleApi(ruleId: string): Promise<{ deleted: boolean }> {
  const res = await fetch(`${API_BASE}/alerts/${encodeURIComponent(ruleId)}`, { method: 'DELETE' })
  if (!res.ok) throw new Error('Failed to delete alert rule')
  return res.json()
}

export async function fetchGlobalEcho(refresh = false): Promise<import('./types').GlobalEchoData> {
  const res = await fetch(`${API_BASE}/global-echo${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to compute Global Overnight Echo')
  return res.json()
}

export async function fetchCommittee(refresh = false): Promise<import('./types').CommitteeData> {
  const res = await fetch(`${API_BASE}/committee${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to run Investment Committee review')
  return res.json()
}

export async function updateCioPolicy(patch: Partial<import('./types').CioPolicy>): Promise<import('./types').CommitteeData> {
  const res = await fetch(`${API_BASE}/committee/policy`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) throw new Error('Failed to update CIO policy')
  return res.json()
}

export async function runEvolutionCheck(forceLayer1 = false): Promise<import('./types').EvolutionReport> {
  const res = await fetch(`${API_BASE}/evolution/run?force_layer1=${forceLayer1}`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to run self-evolution check')
  return res.json()
}

export async function runBeastEvolve(): Promise<import('./types').BeastReport> {
  const res = await fetch(`${API_BASE}/beast/evolve`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to run Self-Learning Beast evolution')
  return res.json()
}

export async function fetchAtlasOverview(): Promise<import('./types').AtlasOverviewData> {
  const res = await fetch(`${API_BASE}/atlas`)
  if (!res.ok) throw new Error('Failed to load Artha Atlas')
  return res.json()
}

export async function fetchStockXray(symbol: string): Promise<import('./types').StockXrayData> {
  const res = await fetch(`${API_BASE}/atlas/xray/${encodeURIComponent(symbol)}`)
  if (!res.ok) throw new Error(`Failed to fetch X-Ray for ${symbol}`)
  return res.json()
}

export async function fetchVolumePulse(refresh = false): Promise<import('./types').VolumePulseData> {
  const res = await fetch(`${API_BASE}/quant/volume-pulse${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to compute 3-Day Volume Price Pulse')
  return res.json()
}

export async function fetchLivingExchange(refresh = false): Promise<import('./types').LivingExchangeData> {
  const res = await fetch(`${API_BASE}/living-exchange${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to load Living Exchange timeline')
  return res.json()
}

export async function fetchNeuralPatternNet(refresh = false): Promise<import('./types').NeuralPatternData> {
  const res = await fetch(`${API_BASE}/quant/neural-net${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to run Neural Pattern Net')
  return res.json()
}

export async function runNeuralWeightFeedback(): Promise<import('./types').NeuralFeedbackSummary> {
  const res = await fetch(`${API_BASE}/quant/neural-net/feedback`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to run neural weight feedback update')
  return res.json()
}

export async function fetchCoachReport(refresh = false): Promise<import('./types').CoachReport> {
  const res = await fetch(`${API_BASE}/coach${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to compute Behaviour Coach report')
  return res.json()
}

export async function uploadTradebook(rawText: string): Promise<{ rows_parsed: number; rows_added: number; total_trades: number; first_date: string; last_date: string }> {
  const res = await fetch(`${API_BASE}/coach/tradebook`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ raw_text: rawText }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || 'Tradebook import failed')
  }
  return res.json()
}

export async function clearTradebook(): Promise<{ cleared: boolean }> {
  const res = await fetch(`${API_BASE}/coach/clear`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to clear tradebook')
  return res.json()
}

export async function generateCommitteeMemo(symbol: string, force = false): Promise<import('./types').CommitteeAiMemo> {
  const res = await fetch(`${API_BASE}/committee/memo/${encodeURIComponent(symbol)}${force ? '?force=true' : ''}`, { method: 'POST' })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error(err.detail || 'AI memo generation failed')
  }
  return res.json()
}

export async function fetchGoalDashboard(refresh = false): Promise<import('./types').GoalDashboard> {
  const res = await fetch(`${API_BASE}/goal${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to load Goal Tracker')
  return res.json()
}

export async function saveGoalSettings(patch: Partial<import('./types').GoalSettings>): Promise<import('./types').GoalDashboard> {
  const res = await fetch(`${API_BASE}/goal/settings`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) throw new Error('Failed to save goal settings')
  return res.json()
}

export async function setGoalCheck(week: string, habit: 'alerts' | 'review', done: boolean): Promise<import('./types').GoalDashboard> {
  const res = await fetch(`${API_BASE}/goal/check`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ week, habit, done }),
  })
  if (!res.ok) throw new Error('Failed to update checklist')
  return res.json()
}

export async function fetchSdeLab(refresh = false): Promise<import('./types').SdeLabData> {
  const res = await fetch(`${API_BASE}/quant/sde${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to fit price equations')
  return res.json()
}

export async function fetchLiveShocks(refresh = false): Promise<import('./types').LiveShockRadarData> {
  const res = await fetch(`${API_BASE}/shocks${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to scan live tape shocks')
  return res.json()
}

export async function fetchWhyMoving(symbol: string): Promise<import('./types').LiveShockItem> {
  const res = await fetch(`${API_BASE}/shocks/why/${encodeURIComponent(symbol)}`)
  if (!res.ok) throw new Error(`Failed to investigate why ${symbol} is moving`)
  return res.json()
}

export async function fetchMfRadar(): Promise<import('./types').MfRadarData> {
  const res = await fetch(`${API_BASE}/mf-radar`)
  if (!res.ok) throw new Error('Failed to load Mutual Fund Radar')
  return res.json()
}

export async function startMfRadarScan(force = false): Promise<import('./types').MfScanJob> {
  const res = await fetch(`${API_BASE}/mf-radar/scan?force=${force}`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to start Mutual Fund scan')
  return res.json()
}

export async function fetchMfRadarJob(jobId: string): Promise<import('./types').MfScanJob> {
  const res = await fetch(`${API_BASE}/mf-radar/job/${encodeURIComponent(jobId)}`)
  if (!res.ok) throw new Error('Failed to check MF scan job')
  return res.json()
}

export async function fetchStockMfDetail(symbol: string, refresh = false): Promise<import('./types').MfStockDetailData> {
  const res = await fetch(`${API_BASE}/mf-radar/stock/${encodeURIComponent(symbol)}${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error(`Failed to fetch MF holdings for ${symbol}`)
  return res.json()
}

export async function fetchGeneticAlpha(refresh = false): Promise<import('./types').GeneticAlphaData> {
  const res = await fetch(`${API_BASE}/quant/genetic${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to load Genetic Algorithm Lab')
  return res.json()
}

export async function evolveGeneticChallenger(): Promise<import('./types').GeneticAlphaData> {
  const res = await fetch(`${API_BASE}/quant/genetic/evolve`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to run Genetic Algorithm evolution')
  return res.json()
}

export async function fetchIndustryRsTrend(refresh = false): Promise<import('./types').IndustryRsTrendData> {
  const res = await fetch(`${API_BASE}/sectors/rs-trend${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to load Industry RS Trend')
  return res.json()
}

export async function fetchUnifiedSignal(refresh = false): Promise<import('./types').UnifiedSignalData> {
  const res = await fetch(`${API_BASE}/unified${refresh ? '?refresh=true' : ''}`)
  if (!res.ok) throw new Error('Failed to load Artha Unified Signal')
  return res.json()
}

export async function fetchWeeklyRotator(capital = 1_500_000, refresh = false): Promise<import('./types').WeeklyRotatorData> {
  const res = await fetch(`${API_BASE}/rotator?capital=${encodeURIComponent(capital)}&refresh=${refresh ? 'true' : 'false'}`)
  if (!res.ok) throw new Error('Failed to load Weekly 3-Slot Rotator')
  return res.json()
}

export async function runWeeklyRotatorBacktest(): Promise<import('./types').WeeklyRotatorBacktest> {
  const res = await fetch(`${API_BASE}/rotator/backtest?refresh=true`, { method: 'POST' })
  if (!res.ok) throw new Error('Failed to run Weekly Rotator backtest')
  return res.json()
}
