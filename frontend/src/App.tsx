import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowDownUp,
  BookmarkCheck,
  Brain,
  Briefcase,
  Calculator,
  CheckCircle2,
  CircleDot,
  Clock,
  Compass,
  Cpu,
  Eye,
  FlaskConical,
  Flame,
  Gavel,
  Goal,
  HeartPulse,
  Landmark,
  Layers,
  LayoutGrid,
  LineChart,
  Radar,
  Scale,
  Sparkles,
  TrendingUp,
  Trophy,
} from 'lucide-react'
import {
  addWatchlistItem,
  deleteWatchlistItem,
  fetchAlerts,
  fetchCfaPortfolioRisk,
  fetchDarkHorsesJob,
  fetchLatestDarkHorses,
  fetchLatestMlPrediction,
  fetchLatestScan,
  fetchLatestSmartMoney,
  fetchMarketBuzz,
  fetchMarketPulse,
  fetchMasterRank,
  fetchMlJob,
  fetchNifty100QuantLab,
  fetchOmniMl,
  fetchPortfolioAudit,
  fetchPortfolioJob,
  fetchPortfolioQuantLab,
  fetchPortfolioSnapshot,
  fetchScanJob,
  fetchSectorRotation,
  fetchSellPlan,
  fetchSmartMoneyJob,
  fetchSyncAllJob,
  fetchTimeSeriesOverview,
  fetchWatchlist,
  fetchZerodhaStatus,
  importPortfolioHoldings,
  saveXBearerToken,
  startDarkHorsesScan,
  startMlTraining,
  startPortfolioAnalysis,
  startScan,
  startSmartMoneyAnalysis,
  startSyncAll,
  updateWatchlistItem,
} from './api'
import { MarketPulseBar } from './components/MarketPulseBar'
import { DailyActionBrief } from './components/DailyActionBrief'
import { MasterLeaderboard } from './components/MasterLeaderboard'
import { OmniMlPanel } from './components/OmniMlPanel'
import { BuzzPulsePanel } from './components/BuzzPulsePanel'
import { SectorRotationPanel } from './components/SectorRotationPanel'
import { WatchlistTrackerSection } from './components/WatchlistTrackerSection'
import { PaperTradingPanel } from './components/PaperTradingPanel'
import { CommitteePanel } from './components/CommitteePanel'
import { ArthaAtlasPanel } from './components/ArthaAtlasPanel'
import { LivingExchangePanel } from './components/LivingExchangePanel'
import { MfRadarPanel } from './components/MfRadarPanel'
import { UnifiedSignalPanel } from './components/UnifiedSignalPanel'
import { BehaviourCoachPanel } from './components/BehaviourCoachPanel'
import { GoalTrackerPanel } from './components/GoalTrackerPanel'
import { PortfolioSection } from './components/PortfolioSection'
import { CfaRiskDashboard } from './components/CfaRiskDashboard'
import { QuantLabPanel } from './components/QuantLabPanel'
import { TimeSeriesLabPanel } from './components/TimeSeriesLabPanel'
import { VennSmartMoneyPanel } from './components/VennSmartMoneyPanel'
import { DarkHorsesPanel } from './components/DarkHorsesPanel'
import { SellAdvisorPanel } from './components/SellAdvisorPanel'
import { AiPredictorSection } from './components/AiPredictorSection'
import { ScannerControls } from './components/ScannerControls'
import { TopPicksHero } from './components/TopPicksHero'
import { ScannerTable } from './components/ScannerTable'
import { StockDetailDrawer } from './components/StockDetailDrawer'
import type {
  CfaPortfolioRiskData,
  DarkHorsesData,
  DarkHorsesJob,
  MarketBuzzData,
  MarketPulse,
  MasterRankData,
  MlPredictionJob,
  Nifty100QuantLabData,
  OmniMlData,
  PortfolioAuditData,
  PortfolioJob,
  PortfolioQuantLabData,
  ScanJob,
  SectorRotationData,
  SellPlanData,
  SmartMoneyJob,
  SmartMoneyVennData,
  SyncAllJob,
  TimeSeriesOverviewData,
  UniverseId,
  WatchlistData,
  ZerodhaStatus,
} from './types'

type PageViewMode = 'atlas' | 'living' | 'brief' | 'unified' | 'omni' | 'both' | 'master' | 'venn' | 'mfradar' | 'darkhorses' | 'sell' | 'cfa' | 'quant' | 'timeseries' | 'buzz' | 'sectors' | 'watchlist' | 'predictor' | 'portfolio' | 'scanner' | 'paper' | 'committee' | 'coach' | 'goal'

export default function App() {
  const [viewMode, setViewMode] = useState<PageViewMode>('atlas')
  const [pulse, setPulse] = useState<MarketPulse | null>(null)
  const [refreshingPulse, setRefreshingPulse] = useState(false)

  // Master Ranked Leaderboard & Market Buzz state
  const [masterData, setMasterData] = useState<MasterRankData | null>(null)
  const [loadingMaster, setLoadingMaster] = useState(false)
  const [buzzData, setBuzzData] = useState<MarketBuzzData | null>(null)
  const [loadingBuzz, setLoadingBuzz] = useState(false)

  // Sector Rotation state
  const [sectorData, setSectorData] = useState<SectorRotationData | null>(null)
  const [loadingSectors, setLoadingSectors] = useState(false)

  // Watchlist & Active Swing Tracker state
  const [watchlistData, setWatchlistData] = useState<WatchlistData | null>(null)
  const [loadingWatchlist, setLoadingWatchlist] = useState(false)
  const [liveAlertsCount, setLiveAlertsCount] = useState<number>(0)

  // AI Predictor state (NIFTY 100 / 200)
  const [mlJob, setMlJob] = useState<MlPredictionJob | null>(null)
  const [activeMlJob, setActiveMlJob] = useState<MlPredictionJob | null>(null)
  const [isTrainingMl, setIsTrainingMl] = useState<boolean>(false)
  const [mlError, setMlError] = useState<string | null>(null)
  const [mlUniverse, setMlUniverse] = useState<'nifty100' | 'nifty200' | 'nifty500' | 'sector_leaders'>('nifty500')
  const [mlTargetPct, setMlTargetPct] = useState<number>(5)
  const [mlStopPct, setMlStopPct] = useState<number>(4)
  const [mlHorizonDays, setMlHorizonDays] = useState<number>(20)

  // Portfolio state
  const [portfolioJob, setPortfolioJob] = useState<PortfolioJob | null>(null)
  const [portfolioAudit, setPortfolioAudit] = useState<PortfolioAuditData | null>(null)
  const [sellPlan, setSellPlan] = useState<SellPlanData | null>(null)
  const [loadingSellPlan, setLoadingSellPlan] = useState<boolean>(false)
  const [cfaRisk, setCfaRisk] = useState<CfaPortfolioRiskData | null>(null)
  const [loadingCfaRisk, setLoadingCfaRisk] = useState<boolean>(false)
  const [quantLab, setQuantLab] = useState<PortfolioQuantLabData | null>(null)
  const [loadingQuantLab, setLoadingQuantLab] = useState<boolean>(false)
  const [nifty100Quant, setNifty100Quant] = useState<Nifty100QuantLabData | null>(null)
  const [loadingNifty100Quant, setLoadingNifty100Quant] = useState<boolean>(false)
  const [tsOverview, setTsOverview] = useState<TimeSeriesOverviewData | null>(null)
  const [loadingTsOverview, setLoadingTsOverview] = useState<boolean>(false)
  const [omniMl, setOmniMl] = useState<OmniMlData | null>(null)
  const [loadingOmniMl, setLoadingOmniMl] = useState<boolean>(false)
  const [isSyncingAll, setIsSyncingAll] = useState<boolean>(false)
  const [syncAllJob, setSyncAllJob] = useState<SyncAllJob | null>(null)
  const [zerodhaStatus, setZerodhaStatus] = useState<ZerodhaStatus | null>(null)

  // Smart Money, Orders Won & Venn-ML state
  const [smartMoneyData, setSmartMoneyData] = useState<SmartMoneyVennData | null>(null)
  const [activeSmJob, setActiveSmJob] = useState<SmartMoneyJob | null>(null)
  const [isRunningSm, setIsRunningSm] = useState<boolean>(false)
  const [smError, setSmError] = useState<string | null>(null)

  // Dark Horses Report state
  const [darkHorsesData, setDarkHorsesData] = useState<DarkHorsesData | null>(null)
  const [activeDhJob, setActiveDhJob] = useState<DarkHorsesJob | null>(null)
  const [isRunningDh, setIsRunningDh] = useState<boolean>(false)
  const [dhError, setDhError] = useState<string | null>(null)
  const [portfolioAnalyzed, setPortfolioAnalyzed] = useState<boolean>(false)
  const [activePortfolioJob, setActivePortfolioJob] = useState<PortfolioJob | null>(null)
  const [isAnalyzingPortfolio, setIsAnalyzingPortfolio] = useState<boolean>(false)
  const [portfolioError, setPortfolioError] = useState<string | null>(null)

  // Scanner parameters
  const [universe, setUniverse] = useState<UniverseId>('nifty200')
  const [minSwingPct, setMinSwingPct] = useState<number>(5)
  const [minChartScore, setMinChartScore] = useState<number>(55)
  const [minFundScore, setMinFundScore] = useState<number>(55)

  // Client-side instant filters
  const [setupFilter, setSetupFilter] = useState<string>('ALL')
  const [sectorFilter, setSectorFilter] = useState<string>('ALL')
  const [verdictFilter, setVerdictFilter] = useState<string>('ALL')
  const [searchQuery, setSearchQuery] = useState<string>('')
  const [hideOwnedInScanner, setHideOwnedInScanner] = useState<boolean>(false)

  // Scan state
  const [activeJob, setActiveJob] = useState<ScanJob | null>(null)
  const [completedScan, setCompletedScan] = useState<ScanJob | null>(null)
  const [isScanning, setIsScanning] = useState<boolean>(false)
  const [scanError, setScanError] = useState<string | null>(null)

  // Selected stock drawer
  const [selectedSymbol, setSelectedSymbol] = useState<string | null>(null)

  const scanPollRef = useRef<number | null>(null)
  const pfPollRef = useRef<number | null>(null)
  const mlPollRef = useRef<number | null>(null)
  const smPollRef = useRef<number | null>(null)
  const dhPollRef = useRef<number | null>(null)
  const syncPollRef = useRef<number | null>(null)

  const stopSyncPolling = () => {
    if (syncPollRef.current !== null) {
      window.clearInterval(syncPollRef.current)
      syncPollRef.current = null
    }
  }

  const stopScanPolling = () => {
    if (scanPollRef.current !== null) {
      window.clearInterval(scanPollRef.current)
      scanPollRef.current = null
    }
  }
  const stopPfPolling = () => {
    if (pfPollRef.current !== null) {
      window.clearInterval(pfPollRef.current)
      pfPollRef.current = null
    }
  }
  const stopMlPolling = () => {
    if (mlPollRef.current !== null) {
      window.clearInterval(mlPollRef.current)
      mlPollRef.current = null
    }
  }
  const stopSmPolling = () => {
    if (smPollRef.current !== null) {
      window.clearInterval(smPollRef.current)
      smPollRef.current = null
    }
  }
  const stopDhPolling = () => {
    if (dhPollRef.current !== null) {
      window.clearInterval(dhPollRef.current)
      dhPollRef.current = null
    }
  }

  const loadPulse = useCallback(async (force = false) => {
    setRefreshingPulse(true)
    try {
      const data = await fetchMarketPulse(force)
      setPulse(data)
    } catch {
      // ignore
    } finally {
      setRefreshingPulse(false)
    }
  }, [])

  const loadMasterRank = useCallback(async () => {
    setLoadingMaster(true)
    try {
      const data = await fetchMasterRank()
      setMasterData(data)
    } catch {
      // ignore
    } finally {
      setLoadingMaster(false)
    }
  }, [])

  const loadBuzz = useCallback(
    async (force = false) => {
      setLoadingBuzz(true)
      try {
        const data = await fetchMarketBuzz(force)
        setBuzzData(data)
        if (force) loadMasterRank()
      } catch {
        // ignore
      } finally {
        setLoadingBuzz(false)
      }
    },
    [loadMasterRank]
  )

  const handleSaveXToken = useCallback(
    async (token: string) => {
      await saveXBearerToken(token)
      await loadBuzz(true)
    },
    [loadBuzz]
  )

  const loadSectors = useCallback(async (force = false) => {
    setLoadingSectors(true)
    try {
      const data = await fetchSectorRotation(force)
      setSectorData(data)
      if (force) loadMasterRank()
    } catch {
      // ignore
    } finally {
      setLoadingSectors(false)
    }
  }, [loadMasterRank])

  const loadWatchlist = useCallback(async () => {
    setLoadingWatchlist(true)
    try {
      const data = await fetchWatchlist()
      setWatchlistData(data)
    } catch {
      // ignore
    } finally {
      setLoadingWatchlist(false)
    }
  }, [])

  const loadSellPlan = useCallback(async (force = false) => {
    setLoadingSellPlan(true)
    try {
      const data = await fetchSellPlan(force)
      setSellPlan(data)
    } catch {
      // ignore
    } finally {
      setLoadingSellPlan(false)
    }
  }, [])

  const loadCfaRisk = useCallback(async (force = false) => {
    setLoadingCfaRisk(true)
    try {
      const data = await fetchCfaPortfolioRisk(force)
      setCfaRisk(data)
    } catch {
      // ignore
    } finally {
      setLoadingCfaRisk(false)
    }
  }, [])

  const loadQuantLab = useCallback(async (force = false) => {
    setLoadingQuantLab(true)
    try {
      const data = await fetchPortfolioQuantLab(force)
      setQuantLab(data)
    } catch {
      // ignore
    } finally {
      setLoadingQuantLab(false)
    }
  }, [])

  const loadNifty100Quant = useCallback(async (force = false) => {
    setLoadingNifty100Quant(true)
    try {
      const data = await fetchNifty100QuantLab(force)
      setNifty100Quant(data)
    } catch {
      // ignore
    } finally {
      setLoadingNifty100Quant(false)
    }
  }, [])

  const loadTsOverview = useCallback(async (force = false) => {
    setLoadingTsOverview(true)
    try {
      const data = await fetchTimeSeriesOverview(force)
      setTsOverview(data)
    } catch {
      // ignore
    } finally {
      setLoadingTsOverview(false)
    }
  }, [])

  const loadOmniMl = useCallback(async (force = false) => {
    setLoadingOmniMl(true)
    try {
      const data = await fetchOmniMl(force)
      setOmniMl(data)
    } catch {
      // ignore
    } finally {
      setLoadingOmniMl(false)
    }
  }, [])

  const loadZerodhaStatus = useCallback(async () => {
    try {
      const st = await fetchZerodhaStatus()
      setZerodhaStatus(st)
    } catch {
      // ignore
    }
  }, [])

  const runSyncAll = useCallback(async () => {
    stopSyncPolling()
    setIsSyncingAll(true)
    try {
      const { job_id } = await startSyncAll()
      const poll = async () => {
        try {
          const job = await fetchSyncAllJob(job_id)
          setSyncAllJob(job)
          if (job.status === 'completed') {
            stopSyncPolling()
            setIsSyncingAll(false)
            // Reload all freshly cached live engines into UI state at once
            loadPulse(false)
            loadSectors(false)
            loadBuzz(false)
            loadTsOverview(false)
            loadQuantLab(false)
            loadNifty100Quant(false)
            loadCfaRisk(false)
            loadSellPlan(false)
            loadMasterRank()
            loadOmniMl(false)
            loadWatchlist()
            window.setTimeout(() => setSyncAllJob(null), 6000)
          } else if (job.status === 'failed') {
            stopSyncPolling()
            setIsSyncingAll(false)
          }
        } catch {
          stopSyncPolling()
          setIsSyncingAll(false)
        }
      }
      await poll()
      syncPollRef.current = window.setInterval(poll, 1000)
    } catch {
      setIsSyncingAll(false)
    }
  }, [
    loadPulse,
    loadSectors,
    loadBuzz,
    loadTsOverview,
    loadQuantLab,
    loadNifty100Quant,
    loadCfaRisk,
    loadSellPlan,
    loadMasterRank,
    loadOmniMl,
    loadWatchlist,
  ])

  const runSmartMoneyEngine = useCallback(async (forceRefresh = false) => {
    stopSmPolling()
    setSmError(null)
    setIsRunningSm(true)
    try {
      const { job_id } = await startSmartMoneyAnalysis(forceRefresh)
      const poll = async () => {
        try {
          const job = await fetchSmartMoneyJob(job_id)
          setActiveSmJob(job)
          if (job.status === 'completed') {
            stopSmPolling()
            setIsRunningSm(false)
            if (job.data) setSmartMoneyData(job.data)
          } else if (job.status === 'failed') {
            stopSmPolling()
            setIsRunningSm(false)
            setSmError(job.error || 'Smart Money & Venn ML run failed')
          }
        } catch (err) {
          stopSmPolling()
          setIsRunningSm(false)
          setSmError(err instanceof Error ? err.message : 'Lost connection to Smart Money API')
        }
      }
      await poll()
      smPollRef.current = window.setInterval(poll, 1000)
    } catch (err) {
      setIsRunningSm(false)
      setSmError(err instanceof Error ? err.message : 'Could not start Smart Money engine')
    }
  }, [])

  const runDarkHorsesReport = useCallback(async () => {
    stopDhPolling()
    setDhError(null)
    setIsRunningDh(true)
    try {
      const { job_id } = await startDarkHorsesScan()
      const poll = async () => {
        try {
          const job = await fetchDarkHorsesJob(job_id)
          setActiveDhJob(job)
          if (job.status === 'completed') {
            stopDhPolling()
            setIsRunningDh(false)
            if (job.data) setDarkHorsesData(job.data)
          } else if (job.status === 'failed') {
            stopDhPolling()
            setIsRunningDh(false)
            setDhError(job.error || 'Dark Horses scan failed')
          }
        } catch (err) {
          stopDhPolling()
          setIsRunningDh(false)
          setDhError(err instanceof Error ? err.message : 'Lost connection to Dark Horses API')
        }
      }
      await poll()
      dhPollRef.current = window.setInterval(poll, 1000)
    } catch (err) {
      setIsRunningDh(false)
      setDhError(err instanceof Error ? err.message : 'Could not start Dark Horses scan')
    }
  }, [])

  const loadPortfolio = useCallback(async () => {
    try {
      const [res, aud] = await Promise.all([fetchPortfolioSnapshot(), fetchPortfolioAudit()])
      setPortfolioJob(res.job)
      setPortfolioAnalyzed(res.analyzed)
      setPortfolioAudit(aud)
    } catch {
      // ignore
    }
  }, [])

  const handlePinToWatchlist = useCallback(
    async (payload: {
      symbol: string
      entry_price: number
      target_price: number
      stop_loss: number
      qty: number
      setup_type: string
    }) => {
      await addWatchlistItem({ ...payload, status: 'watching' })
      await loadWatchlist()
    },
    [loadWatchlist]
  )

  const handleUpdateWatchlist = useCallback(
    async (id: string, payload: { status?: 'watching' | 'active' | 'closed'; exit_price?: number }) => {
      await updateWatchlistItem(id, payload)
      await loadWatchlist()
    },
    [loadWatchlist]
  )

  const handleDeleteWatchlist = useCallback(
    async (id: string) => {
      await deleteWatchlistItem(id)
      await loadWatchlist()
    },
    [loadWatchlist]
  )

  const runMlTraining = useCallback(
    async (overrideUniverse?: 'nifty100' | 'nifty200' | 'nifty500' | 'sector_leaders') => {
      stopMlPolling()
      setMlError(null)
      setIsTrainingMl(true)
      const targetUniv = overrideUniverse ?? mlUniverse
      if (overrideUniverse) setMlUniverse(overrideUniverse)
      try {
        const { job_id } = await startMlTraining({
          universe: targetUniv,
          target_pct: mlTargetPct,
          stop_pct: mlStopPct,
          horizon_days: mlHorizonDays,
        })

        const poll = async () => {
          try {
            const job = await fetchMlJob(job_id)
            setActiveMlJob(job)
            if (job.status === 'completed') {
              stopMlPolling()
              setIsTrainingMl(false)
              setMlJob(job)
              loadMasterRank()
              loadSectors(true)
            } else if (job.status === 'failed') {
              stopMlPolling()
              setIsTrainingMl(false)
              setMlError(job.error || 'ML Predictor training failed')
            }
          } catch (err) {
            stopMlPolling()
            setIsTrainingMl(false)
            setMlError(err instanceof Error ? err.message : 'Lost connection to ML predictor API')
          }
        }

        await poll()
        mlPollRef.current = window.setInterval(poll, 1000)
      } catch (err) {
        setIsTrainingMl(false)
        setMlError(err instanceof Error ? err.message : 'Could not start ML training')
      }
    },
    [mlUniverse, mlTargetPct, mlStopPct, mlHorizonDays, loadMasterRank, loadSectors]
  )

  const runPortfolioAnalysis = useCallback(async () => {
    stopPfPolling()
    setPortfolioError(null)
    setIsAnalyzingPortfolio(true)
    try {
      const { job_id } = await startPortfolioAnalysis({ min_swing_pct: minSwingPct })

      const poll = async () => {
        try {
          const job = await fetchPortfolioJob(job_id)
          setActivePortfolioJob(job)
          if (job.status === 'completed') {
            stopPfPolling()
            setIsAnalyzingPortfolio(false)
            setPortfolioJob(job)
            setPortfolioAnalyzed(true)
            fetchPortfolioAudit().then(setPortfolioAudit).catch(() => {})
            loadMasterRank()
            loadCfaRisk(true)
            loadQuantLab(true)
          } else if (job.status === 'failed') {
            stopPfPolling()
            setIsAnalyzingPortfolio(false)
            setPortfolioError(job.error || 'Portfolio analysis failed')
          }
        } catch (err) {
          stopPfPolling()
          setIsAnalyzingPortfolio(false)
          setPortfolioError(err instanceof Error ? err.message : 'Lost connection to portfolio API')
        }
      }

      await poll()
      pfPollRef.current = window.setInterval(poll, 900)
    } catch (err) {
      setIsAnalyzingPortfolio(false)
      setPortfolioError(err instanceof Error ? err.message : 'Could not start portfolio analysis')
    }
  }, [minSwingPct])

  const handleImportPortfolio = useCallback(
    async (rawText: string) => {
      await importPortfolioHoldings(rawText)
      await loadPortfolio()
      await runPortfolioAnalysis()
    },
    [loadPortfolio, runPortfolioAnalysis]
  )

  const runLiveScan = useCallback(
    async (overrideUniverse?: UniverseId) => {
      stopScanPolling()
      setScanError(null)
      setIsScanning(true)
      const targetUniverse = overrideUniverse ?? universe
      try {
        const { job_id } = await startScan({
          universe: targetUniverse,
          min_swing_pct: minSwingPct,
          min_chart_score: minChartScore,
          min_fundamental_score: minFundScore,
        })

        const poll = async () => {
          try {
            const job = await fetchScanJob(job_id)
            setActiveJob(job)
            if (job.market_pulse) setPulse(job.market_pulse)
            if (job.status === 'completed') {
              stopScanPolling()
              setIsScanning(false)
              setCompletedScan(job)
              loadMasterRank()
            } else if (job.status === 'failed') {
              stopScanPolling()
              setIsScanning(false)
              setScanError(job.error || 'Scan failed unexpectedly')
            }
          } catch (err) {
            stopScanPolling()
            setIsScanning(false)
            setScanError(err instanceof Error ? err.message : 'Lost connection to scanner API')
          }
        }

        await poll()
        scanPollRef.current = window.setInterval(poll, 900)
      } catch (err) {
        setIsScanning(false)
        setScanError(err instanceof Error ? err.message : 'Could not start scan. Is the FastAPI backend running?')
      }
    },
    [universe, minSwingPct, minChartScore, minFundScore]
  )

  // Initial boot: fetch pulse + master rank + sectors + watchlist + portfolio + latest NIFTY scan + latest ML prediction
  useEffect(() => {
    loadPulse(false)
    loadMasterRank()
    loadBuzz(false)
    loadSellPlan(false)
    loadCfaRisk(false)
    loadQuantLab(false)
    loadNifty100Quant(false)
    loadTsOverview(false)
    loadOmniMl(false)
    loadZerodhaStatus()
    loadSectors(false)
    loadWatchlist()
    fetchAlerts()
      .then((res) => setLiveAlertsCount(res.counts.total_triggered))
      .catch(() => {})
    loadPortfolio()

    // Handle redirect back from official Zerodha Kite OAuth callback
    const params = new URLSearchParams(window.location.search)
    if (params.get('zerodha') === 'connected') {
      setViewMode('portfolio')
      window.history.replaceState({}, '', window.location.pathname)
    }
    fetchLatestScan()
      .then((res) => {
        if (res.has_data && res.scan) {
          setCompletedScan(res.scan)
          setUniverse(res.scan.universe)
          if (res.scan.market_pulse) setPulse(res.scan.market_pulse)
        }
      })
      .catch(() => {})
    fetchLatestMlPrediction()
      .then((res) => {
        if (res.has_data && res.prediction) {
          setMlJob(res.prediction)
          if (res.prediction.config) {
            if (res.prediction.config.universe_id) setMlUniverse(res.prediction.config.universe_id)
            setMlTargetPct(res.prediction.config.target_pct)
            setMlStopPct(res.prediction.config.stop_pct)
            setMlHorizonDays(res.prediction.config.horizon_days)
          }
        }
      })
      .catch(() => {})
    fetchLatestSmartMoney()
      .then((res) => {
        if (res.has_data && res.data) {
          setSmartMoneyData(res.data)
        }
      })
      .catch(() => {})
    fetchLatestDarkHorses()
      .then((res) => {
        if (res.has_data && res.data) {
          setDarkHorsesData(res.data)
        }
      })
      .catch(() => {})

    return () => {
      stopScanPolling()
      stopPfPolling()
      stopMlPolling()
      stopSmPolling()
      stopDhPolling()
      stopSyncPolling()
    }
  }, [loadPulse, loadSectors, loadWatchlist, loadPortfolio])

  const ownedSymbols = useMemo(() => {
    const s = new Set<string>()
    for (const item of portfolioJob?.items ?? []) {
      s.add(item.symbol.toUpperCase())
      s.add(item.instrument.toUpperCase())
    }
    return s
  }, [portfolioJob])

  const sectors = useMemo(() => {
    return completedScan?.summary?.sectors ?? []
  }, [completedScan])

  const filteredResults = useMemo(() => {
    const raw = completedScan?.results ?? []
    const q = searchQuery.trim().toLowerCase()
    return raw.filter((item) => {
      if (item.expected_swing_pct < minSwingPct) return false
      if (item.chart_score < minChartScore) return false
      if (item.fundamental_score < minFundScore) return false
      if (verdictFilter === 'Buy Next' && item.verdict !== 'Buy Next') return false
      if (verdictFilter === 'Watchlist' && item.verdict === 'Monitor') return false
      if (setupFilter !== 'ALL' && item.setup_type !== setupFilter) return false
      if (sectorFilter !== 'ALL' && item.sector !== sectorFilter) return false
      if (hideOwnedInScanner && ownedSymbols.has(item.symbol.toUpperCase())) return false
      if (q && !item.symbol.toLowerCase().includes(q) && !item.company_name.toLowerCase().includes(q)) return false
      return true
    })
  }, [
    completedScan,
    minSwingPct,
    minChartScore,
    minFundScore,
    verdictFilter,
    setupFilter,
    sectorFilter,
    hideOwnedInScanner,
    ownedSymbols,
    searchQuery,
  ])

  const topPicks = useMemo(() => {
    const pool = filteredResults.filter((r) => r.verdict === 'Buy Next')
    const base = pool.length > 0 ? [...pool] : [...filteredResults]
    base.sort((a, b) => b.risk_reward - a.risk_reward || b.composite_score - a.composite_score)
    return base.slice(0, 3)
  }, [filteredResults])

  const summary = completedScan?.summary

  const handleSectorTileClick = (secMatch: string) => {
    setSectorFilter(secMatch)
    if (viewMode !== 'both' && viewMode !== 'scanner') setViewMode('scanner')
    window.setTimeout(() => {
      document.getElementById('scanner-section')?.scrollIntoView({ behavior: 'smooth' })
    }, 60)
  }

  return (
    <div className="min-h-screen bg-[#070B14] text-slate-100">
      <MarketPulseBar
        pulse={pulse}
        onRefreshPulse={() => loadPulse(true)}
        refreshingPulse={refreshingPulse}
        onQuickLookup={(sym) => setSelectedSymbol(sym)}
        onSyncAll={runSyncAll}
        isSyncingAll={isSyncingAll}
        syncAllJob={syncAllJob}
      />

      {/* Unified One-Page View Switcher */}
      <div className="border-b border-slate-800/70 bg-[#080D18]/90">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
          <div className="inline-flex flex-wrap gap-1 rounded-xl border border-slate-800 bg-slate-900/70 p-1">
            {(
              [
                ['atlas', 'Artha Atlas', Compass, 'border-cyan-400/60 bg-gradient-to-r from-cyan-500/25 to-emerald-500/25 text-cyan-100'],
                ['living', 'Living Exchange', HeartPulse, 'border-emerald-400/60 bg-gradient-to-r from-emerald-500/25 to-teal-500/25 text-emerald-100'],
                ['brief', "Today's Brief", Sparkles, 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'],
                ['unified', 'Unified Signal', Layers, 'border-indigo-400/60 bg-gradient-to-r from-indigo-500/25 to-violet-500/20 text-indigo-100'],
                ['goal', 'Goal Tracker', Goal, 'border-lime-400/50 bg-lime-500/20 text-lime-200'],
                ['omni', 'Omni ML', Cpu, 'border-emerald-400/55 bg-gradient-to-r from-emerald-500/25 to-violet-500/25 text-emerald-200'],
                ['paper', 'Paper Trading', FlaskConical, 'border-lime-400/50 bg-lime-500/20 text-lime-200'],
                ['committee', 'Committee', Gavel, 'border-amber-400/50 bg-amber-500/20 text-amber-200'],
                ['coach', 'Behaviour Coach', HeartPulse, 'border-pink-400/50 bg-pink-500/20 text-pink-200'],
                ['both', 'All in One Page', LayoutGrid, 'border-slate-500/45 bg-slate-700/40 text-white'],
                ['master', 'Master Rank', Trophy, 'border-amber-400/45 bg-amber-500/20 text-amber-200'],
                ['venn', 'Venn & Smart Money', CircleDot, 'border-yellow-400/45 bg-yellow-500/20 text-yellow-200'],
                ['mfradar', 'MF Radar', Landmark, 'border-amber-400/55 bg-gradient-to-r from-amber-500/25 to-emerald-500/20 text-amber-100'],
                ['darkhorses', 'Dark Horses', Eye, 'border-fuchsia-400/45 bg-fuchsia-500/20 text-fuchsia-200'],
                ['sell', 'Sell & Rotate', ArrowDownUp, 'border-rose-400/45 bg-rose-500/20 text-rose-200'],
                ['cfa', 'CFA Risk', Scale, 'border-cyan-400/45 bg-cyan-500/20 text-cyan-200'],
                ['quant', 'Quant Lab', Calculator, 'border-indigo-400/45 bg-indigo-500/20 text-indigo-200'],
                ['timeseries', 'Time Series', LineChart, 'border-teal-400/45 bg-teal-500/20 text-teal-200'],
                ['buzz', 'News & Buzz', Flame, 'border-orange-400/45 bg-orange-500/20 text-orange-200'],
                ['sectors', 'Sector Rotation', Compass, 'border-teal-500/35 bg-teal-500/20 text-teal-200'],
                [
                  'watchlist',
                  `Watchlist & Alerts${liveAlertsCount > 0 ? ` (${liveAlertsCount})` : ` (${watchlistData?.items.length ?? 0})`}`,
                  BookmarkCheck,
                  'border-amber-500/35 bg-amber-500/20 text-amber-200',
                ],
                ['predictor', 'AI Predictor', Brain, 'border-violet-500/40 bg-violet-500/20 text-violet-200'],
                [
                  'portfolio',
                  `Portfolio (${portfolioJob?.summary?.total_holdings ?? 0})`,
                  Briefcase,
                  'border-sky-500/35 bg-sky-500/20 text-sky-300',
                ],
                ['scanner', 'NIFTY Scanner', Radar, 'border-emerald-500/35 bg-emerald-500/20 text-emerald-300'],
              ] as const
            ).map(([mode, label, Icon, activeCls]) => (
              <button
                key={mode}
                onClick={() => setViewMode(mode)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                  viewMode === mode ? `border ${activeCls}` : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>

      <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-6 sm:px-6">
        {/* #1 DEFAULT LANDING VIEW: ARTHA ATLAS (ONE PLACE TO UNDERSTAND EVERYTHING) */}
        {viewMode === 'atlas' && (
          <ArthaAtlasPanel
            onNavigateTab={(tab) => setViewMode(tab as PageViewMode)}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* LIVING EXCHANGE: ANIMATED NSE CIRCULATORY ORGANISM + 1Y PLAYABLE TIMELINE */}
        {viewMode === 'living' && (
          <LivingExchangePanel onSelectStock={(sym) => setSelectedSymbol(sym)} />
        )}

        {/* MUTUAL FUND HOLDINGS & FRESH-BUY RADAR */}
        {viewMode === 'mfradar' && (
          <MfRadarPanel onSelectStock={(sym) => setSelectedSymbol(sym)} />
        )}

        {/* ARTHA UNIFIED SIGNAL (EVIDENCE-WEIGHTED FUSION OF EVERY ENGINE) */}
        {viewMode === 'unified' && (
          <UnifiedSignalPanel onSelectStock={(sym) => setSelectedSymbol(sym)} />
        )}

        {/* TODAY'S 60-SECOND ACTION BRIEF */}
        {viewMode === 'brief' && (
          <DailyActionBrief
            pulse={pulse}
            sectors={sectorData}
            masterData={masterData}
            sellPlan={sellPlan}
            buzzData={buzzData}
            watchlistData={watchlistData}
            refreshing={refreshingPulse || loadingMaster || loadingBuzz || loadingSectors}
            onRefreshAll={() => {
              loadPulse(true)
              loadSectors(true)
              loadBuzz(true)
              loadMasterRank()
              loadWatchlist()
            }}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
            onNavigateTab={(tab) => setViewMode(tab)}
          />
        )}

        {/* AUTOMATED PAPER TRADING ARENA + SELF-LEARNING MODEL FEEDBACK */}
        {viewMode === 'goal' && <GoalTrackerPanel />}
        {viewMode === 'paper' && <PaperTradingPanel onSelectStock={(sym) => setSelectedSymbol(sym)} />}
        {viewMode === 'committee' && <CommitteePanel onSelectStock={(sym) => setSelectedSymbol(sym)} />}
        {viewMode === 'coach' && <BehaviourCoachPanel onSelectStock={(sym) => setSelectedSymbol(sym)} />}

        {/* SECTION -0.5: UNIFIED 2-LAYER OMNI-ML META-PREDICTOR (ALL 7 ENGINES) */}
        {(viewMode === 'both' || viewMode === 'omni') && (
          <OmniMlPanel
            data={omniMl}
            loading={loadingOmniMl}
            onRefresh={() => loadOmniMl(true)}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* SECTION 0: MASTER RANKED BUY-NEXT LEADERBOARD (ALL 7 ENGINES FUSED) */}
        {(viewMode === 'both' || viewMode === 'master') && (
          <MasterLeaderboard
            data={masterData}
            loading={loadingMaster}
            onRefresh={loadMasterRank}
            selectedSymbol={selectedSymbol}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* SECTION 0.3: INTERACTIVE VENN DIAGRAM — ORDERS WON, FII/PROMOTER FLOWS & SMART-MONEY ML */}
        {(viewMode === 'both' || viewMode === 'venn') && (
          <VennSmartMoneyPanel
            data={smartMoneyData}
            activeJob={activeSmJob}
            isRunning={isRunningSm}
            error={smError}
            selectedSymbol={selectedSymbol}
            onRunAnalysis={runSmartMoneyEngine}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* SECTION 0.4: DARK HORSES REPORT (UNDER-THE-RADAR NIFTY 500 GEMS) */}
        {(viewMode === 'both' || viewMode === 'darkhorses') && (
          <DarkHorsesPanel
            data={darkHorsesData}
            activeJob={activeDhJob}
            isRunning={isRunningDh}
            error={dhError}
            selectedSymbol={selectedSymbol}
            onRunScan={runDarkHorsesReport}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* SECTION 0.5: AI-LINKED SELL, BOTTOM-SHIELD & ROTATION ADVISOR */}
        {(viewMode === 'both' || viewMode === 'sell' || viewMode === 'portfolio') && (
          <SellAdvisorPanel
            data={sellPlan}
            loading={loadingSellPlan}
            onRefresh={() => loadSellPlan(true)}
            selectedSymbol={selectedSymbol}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* SECTION 0.6: CFA INSTITUTIONAL PORTFOLIO RISK & IPS ANALYTICS */}
        {(viewMode === 'both' || viewMode === 'cfa' || viewMode === 'portfolio') && (
          <CfaRiskDashboard
            data={cfaRisk}
            loading={loadingCfaRisk}
            onRefresh={() => loadCfaRisk(true)}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* SECTION 0.65: QUANT MATH LAB (qtmath · NIFTY 100 + PORTFOLIO · 10 LEVELS) */}
        {(viewMode === 'both' || viewMode === 'quant') && (
          <QuantLabPanel
            data={quantLab}
            nifty100Data={nifty100Quant}
            loading={loadingQuantLab}
            loadingNifty100={loadingNifty100Quant}
            onRefreshPortfolio={() => loadQuantLab(true)}
            onRefreshNifty100={() => loadNifty100Quant(true)}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* SECTION 0.68: TIME-SERIES ANALYSIS LAB (SEGMENTS, SECTORS & ANY NSE STOCK) */}
        {(viewMode === 'both' || viewMode === 'timeseries') && (
          <TimeSeriesLabPanel
            overview={tsOverview}
            loadingOverview={loadingTsOverview}
            onRefreshOverview={() => loadTsOverview(true)}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* SECTION 0.7: LIVE DALAL STREET BUZZ, BROKER CALLS & SENTIMENT PULSE */}
        {(viewMode === 'both' || viewMode === 'buzz') && (
          <BuzzPulsePanel
            data={buzzData}
            loading={loadingBuzz}
            onRefresh={() => loadBuzz(true)}
            onSaveXToken={handleSaveXToken}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
          />
        )}

        {/* SECTION 1: SECTOR ROTATION & BREADTH HEATMAP + SECTOR-WISE LEADERS */}
        {(viewMode === 'both' || viewMode === 'sectors') && (
          <SectorRotationPanel
            data={sectorData}
            loading={loadingSectors}
            onRefresh={() => loadSectors(true)}
            onFilterScannerSector={handleSectorTileClick}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
            onRunSectorLeadersAi={() => {
              setViewMode('predictor')
              runMlTraining('sector_leaders')
            }}
          />
        )}

        {/* SECTION 2: ACTIVE SWING WATCHLIST & TRADE JOURNAL */}
        {(viewMode === 'both' || viewMode === 'watchlist') && (
          <WatchlistTrackerSection
            data={watchlistData}
            loading={loadingWatchlist}
            onRefresh={loadWatchlist}
            onUpdateItem={handleUpdateWatchlist}
            onDeleteItem={handleDeleteWatchlist}
            onQuickAdd={(sym) => setSelectedSymbol(sym)}
            onSelectStock={(sym) => setSelectedSymbol(sym)}
            onAlertsCountChange={setLiveAlertsCount}
          />
        )}

        {/* SECTION 3: AI SWING PREDICTOR (NIFTY 100 / 200) */}
        {(viewMode === 'both' || viewMode === 'predictor') && (
          <>
            {mlError && (
              <div className="flex items-center gap-2.5 rounded-xl border border-rose-500/35 bg-rose-950/25 px-4 py-3 text-sm text-rose-200">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
                <span>{mlError}</span>
              </div>
            )}
            <AiPredictorSection
              mlJob={mlJob}
              isTraining={isTrainingMl}
              activeMlJob={activeMlJob}
              mlUniverse={mlUniverse}
              setMlUniverse={setMlUniverse}
              targetPct={mlTargetPct}
              setTargetPct={setMlTargetPct}
              stopPct={mlStopPct}
              setStopPct={setMlStopPct}
              horizonDays={mlHorizonDays}
              setHorizonDays={setMlHorizonDays}
              onTrainModel={() => runMlTraining()}
              ownedSymbols={ownedSymbols}
              selectedSymbol={selectedSymbol}
              onSelectStock={(sym) => setSelectedSymbol(sym)}
            />
          </>
        )}

        {/* SECTION 4: MY PORTFOLIO + AUDIT & TRAILING STOP MANAGER */}
        {(viewMode === 'both' || viewMode === 'portfolio') && (
          <>
            {portfolioError && (
              <div className="flex items-center gap-2.5 rounded-xl border border-rose-500/35 bg-rose-950/25 px-4 py-3 text-sm text-rose-200">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
                <span>{portfolioError}</span>
              </div>
            )}
            <PortfolioSection
              portfolioJob={portfolioJob}
              audit={portfolioAudit}
              analyzed={portfolioAnalyzed}
              isAnalyzing={isAnalyzingPortfolio}
              activeAnalysisJob={activePortfolioJob}
              onRunAnalysis={runPortfolioAnalysis}
              onImportHoldings={handleImportPortfolio}
              zerodhaStatus={zerodhaStatus}
              onZerodhaStatusChange={(next) => setZerodhaStatus(next)}
              onAfterZerodhaSync={() => {
                loadPortfolio()
                loadSellPlan(true)
                loadCfaRisk(true)
                loadQuantLab(true)
                loadOmniMl(true)
                loadMasterRank()
              }}
              selectedSymbol={selectedSymbol}
              onSelectStock={(sym) => setSelectedSymbol(sym)}
            />
          </>
        )}

        {/* SECTION 5: NIFTY SWING SCANNER */}
        {(viewMode === 'both' || viewMode === 'scanner') && (
          <div id="scanner-section" className="space-y-6">
            <ScannerControls
              universe={universe}
              setUniverse={setUniverse}
              minSwingPct={minSwingPct}
              setMinSwingPct={setMinSwingPct}
              minChartScore={minChartScore}
              setMinChartScore={setMinChartScore}
              minFundScore={minFundScore}
              setMinFundScore={setMinFundScore}
              setupFilter={setupFilter}
              setSetupFilter={setSetupFilter}
              sectorFilter={sectorFilter}
              setSectorFilter={setSectorFilter}
              verdictFilter={verdictFilter}
              setVerdictFilter={setVerdictFilter}
              searchQuery={searchQuery}
              setSearchQuery={setSearchQuery}
              sectors={sectors}
              isScanning={isScanning}
              activeJob={activeJob}
              onRunScan={() => runLiveScan()}
            />

            {scanError && (
              <div className="flex items-center gap-2.5 rounded-xl border border-rose-500/35 bg-rose-950/25 px-4 py-3 text-sm text-rose-200">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
                <span>{scanError}</span>
              </div>
            )}

            {completedScan && ownedSymbols.size > 0 && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/80 bg-[#0B101D] px-4 py-2.5 text-xs">
                <span className="text-slate-400">
                  Stocks you already own are tagged with a{' '}
                  <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
                    Owned
                  </span>{' '}
                  badge below.
                </span>
                <label className="inline-flex cursor-pointer items-center gap-2 font-medium text-slate-200">
                  <input
                    type="checkbox"
                    checked={hideOwnedInScanner}
                    onChange={(e) => setHideOwnedInScanner(e.target.checked)}
                    className="h-3.5 w-3.5 rounded accent-emerald-500"
                  />
                  Show only fresh stocks (hide already owned)
                </label>
              </div>
            )}

            {summary && (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-xl border border-slate-800/90 bg-[#0C1220] px-4 py-3">
                  <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-slate-400">
                    <Layers className="h-3.5 w-3.5 text-sky-400" />
                    Scanned Universe
                  </div>
                  <div className="mt-1 font-mono-num text-xl font-bold text-white">
                    {summary.universe_name}{' '}
                    <span className="text-xs font-normal text-slate-400">({summary.charts_analyzed} charts)</span>
                  </div>
                </div>

                <div className="rounded-xl border border-emerald-500/25 bg-emerald-950/15 px-4 py-3">
                  <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-emerald-300">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Buy Next Setups
                  </div>
                  <div className="mt-1 font-mono-num text-xl font-bold text-emerald-400">
                    {summary.buy_next_count}
                    <span className="ml-2 text-xs font-normal text-slate-400">
                      + {summary.watchlist_count} Watchlist
                    </span>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800/90 bg-[#0C1220] px-4 py-3">
                  <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-slate-400">
                    <TrendingUp className="h-3.5 w-3.5 text-emerald-400" />
                    ≥ {minSwingPct}% Swing Qualified
                  </div>
                  <div className="mt-1 font-mono-num text-xl font-bold text-white">
                    {filteredResults.length}
                    <span className="ml-2 text-xs font-normal text-slate-400">matching filters</span>
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800/90 bg-[#0C1220] px-4 py-3">
                  <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-slate-400">
                    <Clock className="h-3.5 w-3.5 text-slate-400" />
                    Last Scan Speed
                  </div>
                  <div className="mt-1 font-mono-num text-xl font-bold text-slate-200">
                    {summary.elapsed_seconds}s
                    <span className="ml-2 font-sans text-xs font-normal text-slate-400">
                      {completedScan?.finished_at
                        ? new Date(completedScan.finished_at).toLocaleTimeString('en-IN', {
                            hour: '2-digit',
                            minute: '2-digit',
                          })
                        : ''}
                    </span>
                  </div>
                </div>
              </div>
            )}

            {completedScan && (
              <>
                <TopPicksHero
                  picks={topPicks}
                  ownedSymbols={ownedSymbols}
                  onSelectStock={(sym) => setSelectedSymbol(sym)}
                />
                <ScannerTable
                  items={filteredResults}
                  selectedSymbol={selectedSymbol}
                  ownedSymbols={ownedSymbols}
                  onSelectStock={(sym) => setSelectedSymbol(sym)}
                />
              </>
            )}
          </div>
        )}

        <footer className="border-t border-slate-800/70 pt-4 pb-8 text-center text-[11px] leading-relaxed text-slate-500">
          Market data powered by Yahoo Finance (NSE) &amp; NSE Indices constituents. ML swing probabilities, sector
          rotation, trailing stops, and trade plans are quantitative research estimates — not SEBI-registered investment
          advice.
        </footer>
      </main>

      <StockDetailDrawer
        symbol={selectedSymbol}
        minSwingPct={minSwingPct}
        onClose={() => setSelectedSymbol(null)}
        onPinToWatchlist={handlePinToWatchlist}
      />
    </div>
  )
}
