import { useEffect, useState } from 'react'
import {
  Activity,
  AlertCircle,
  Calendar,
  Compass,
  GitCommitHorizontal,
  Layers,
  LineChart,
  RefreshCw,
  Search,
  Sparkles,
  TrendingDown,
} from 'lucide-react'
import { fetchTimeSeriesAnalysis } from '../api'
import type { TimeSeriesAnalysisData, TimeSeriesOverviewData, TimeSeriesOverviewRow } from '../types'

interface TimeSeriesLabPanelProps {
  overview: TimeSeriesOverviewData | null
  loadingOverview: boolean
  onRefreshOverview: () => void
  onSelectStock: (symbol: string) => void
}

const SEGMENT_CHIPS = [
  { id: 'NIFTY50', label: 'NIFTY 50 (Large)' },
  { id: 'NIFTYNEXT50', label: 'Next 50' },
  { id: 'NIFTYMIDCAP', label: 'Midcap' },
  { id: 'NIFTYSMALLCAP', label: 'Smallcap 250' },
  { id: 'NIFTY500', label: 'NIFTY 500' },
]

const SECTOR_CHIPS = [
  { id: 'NIFTYBANK', label: 'Bank' },
  { id: 'NIFTYPHARMA', label: 'Pharma' },
  { id: 'NIFTYFMCG', label: 'FMCG' },
  { id: 'NIFTYAUTO', label: 'Auto' },
  { id: 'NIFTYMETAL', label: 'Metal' },
  { id: 'NIFTYENERGY', label: 'Energy' },
  { id: 'NIFTYIT', label: 'IT' },
  { id: 'NIFTYINFRA', label: 'Infra' },
  { id: 'NIFTYPSE', label: 'PSE / PSU' },
  { id: 'NIFTYREALTY', label: 'Realty' },
]

function PriceTrendSvg({
  points,
}: {
  points: { date: string; price: number; trend: number; drawdown_pct: number; calm_prob_pct: number }[]
}) {
  if (!points.length) return null
  const W = 680
  const H = 190
  const padL = 52
  const padR = 14
  const padT = 14
  const padB = 24
  const plotW = W - padL - padR
  const plotH = H - padT - padB

  const allVals = points.flatMap((p) => [p.price, p.trend])
  const minV = Math.min(...allVals) * 0.985
  const maxV = Math.max(...allVals) * 1.015
  const span = Math.max(maxV - minV, 1e-6)

  const xOf = (i: number) => padL + (i / Math.max(points.length - 1, 1)) * plotW
  const yOf = (v: number) => padT + (1 - (v - minV) / span) * plotH

  const pricePath = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(p.price).toFixed(1)}`).join(' ')
  const trendPath = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(p.trend).toFixed(1)}`).join(' ')
  const areaPath = `${pricePath} L${xOf(points.length - 1).toFixed(1)},${(padT + plotH).toFixed(1)} L${padL},${(padT + plotH).toFixed(1)} Z`

  const ticks = [0, 0.5, 1].map((frac) => {
    const val = minV + frac * span
    return { val, y: yOf(val) }
  })

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-48 w-full">
      <defs>
        <linearGradient id="tsPriceFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.25" />
          <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.01" />
        </linearGradient>
      </defs>
      {ticks.map((t, idx) => (
        <g key={idx}>
          <line x1={padL} y1={t.y} x2={W - padR} y2={t.y} stroke="#1e293b" strokeDasharray="3 3" />
          <text x={padL - 6} y={t.y + 3} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
            {t.val >= 1000 ? `${(t.val / 1000).toFixed(1)}k` : t.val.toFixed(0)}
          </text>
        </g>
      ))}
      <path d={areaPath} fill="url(#tsPriceFill)" />
      <path d={trendPath} fill="none" stroke="#f59e0b" strokeWidth="1.6" strokeDasharray="4 3" />
      <path d={pricePath} fill="none" stroke="#38bdf8" strokeWidth="2.1" />
      <text x={padL} y={H - 6} fill="#64748b" fontSize="9" fontFamily="monospace">
        {points[0]?.date}
      </text>
      <text x={W - padR} y={H - 6} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
        {points[points.length - 1]?.date}
      </text>
    </svg>
  )
}

function DrawdownSvg({ points }: { points: { date: string; drawdown_pct: number; garch_vol_pct: number }[] }) {
  if (!points.length) return null
  const W = 680
  const H = 120
  const padL = 44
  const padR = 14
  const padT = 10
  const padB = 20
  const plotW = W - padL - padR
  const plotH = H - padT - padB

  const minDD = Math.min(-5, ...points.map((p) => p.drawdown_pct)) * 1.08
  const xOf = (i: number) => padL + (i / Math.max(points.length - 1, 1)) * plotW
  const yOf = (dd: number) => padT + (dd / Math.min(minDD, -1)) * plotH

  const linePath = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(p.drawdown_pct).toFixed(1)}`).join(' ')
  const areaPath = `M${padL},${padT} ${points.map((p, i) => `L${xOf(i).toFixed(1)},${yOf(p.drawdown_pct).toFixed(1)}`).join(' ')} L${xOf(points.length - 1).toFixed(1)},${padT} Z`

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-32 w-full">
      <line x1={padL} y1={padT} x2={W - padR} y2={padT} stroke="#334155" />
      <line x1={padL} y1={padT + plotH} x2={W - padR} y2={padT + plotH} stroke="#1e293b" strokeDasharray="3 3" />
      <text x={padL - 5} y={padT + 4} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
        0%
      </text>
      <text x={padL - 5} y={padT + plotH + 3} textAnchor="end" fill="#fb7185" fontSize="9" fontFamily="monospace">
        {minDD.toFixed(0)}%
      </text>
      <path d={areaPath} fill="#f43f5e" fillOpacity="0.22" />
      <path d={linePath} fill="none" stroke="#fb7185" strokeWidth="1.6" />
      <text x={padL} y={H - 4} fill="#64748b" fontSize="9" fontFamily="monospace">
        {points[0]?.date}
      </text>
      <text x={W - padR} y={H - 4} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
        {points[points.length - 1]?.date}
      </text>
    </svg>
  )
}

export function TimeSeriesLabPanel({
  overview,
  loadingOverview,
  onRefreshOverview,
  onSelectStock,
}: TimeSeriesLabPanelProps) {
  const [selectedTarget, setSelectedTarget] = useState<string>('NIFTYPHARMA')
  const [period, setPeriod] = useState<'2y' | '5y' | '10y'>('5y')
  const [customInput, setCustomInput] = useState<string>('')
  const [analysis, setAnalysis] = useState<TimeSeriesAnalysisData | null>(null)
  const [loadingTarget, setLoadingTarget] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)
  const [overviewTab, setOverviewTab] = useState<'all' | 'segments' | 'sectors'>('all')

  const runTargetAnalysis = async (target: string, p: '2y' | '5y' | '10y' = period, force = false) => {
    setSelectedTarget(target.toUpperCase())
    setLoadingTarget(true)
    setError(null)
    try {
      const res = await fetchTimeSeriesAnalysis(target, p, force)
      setAnalysis(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to analyze time-series')
    } finally {
      setLoadingTarget(false)
    }
  }

  useEffect(() => {
    runTargetAnalysis('NIFTYPHARMA', '5y', false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleCustomSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const sym = customInput.trim().toUpperCase()
    if (!sym) return
    runTargetAnalysis(sym, period, false)
  }

  const overviewRows: TimeSeriesOverviewRow[] = overview
    ? overviewTab === 'segments'
      ? overview.segments
      : overviewTab === 'sectors'
        ? overview.sectors
        : [...overview.segments, ...overview.sectors]
    : []

  return (
    <div className="space-y-6">
      {/* HEADER & INTERACTIVE SELECTOR (SEGMENT / SECTOR / ANY NSE STOCK) */}
      <div className="rounded-2xl border border-teal-500/30 bg-gradient-to-br from-[#0B1726] via-[#0B1220] to-[#090E1A] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-teal-400/40 bg-teal-500/15">
              <LineChart className="h-5 w-5 text-teal-300" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold tracking-tight text-white">Time-Series Analysis Lab</h2>
                <span className="rounded-full border border-teal-400/40 bg-teal-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-teal-200">
                  Segments · Sectors · Any NSE Stock
                </span>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                5–10Y monthly seasonality heatmaps, Hurst persistence, ACF(1–15) correlogram, GARCH(1,1) volatility cones, underwater drawdowns, 2-state HMM regimes &amp; lead-lag vs NIFTY 50.
              </p>
            </div>
          </div>

          {/* Custom Stock Input + Horizon Selector */}
          <div className="flex flex-wrap items-center gap-2">
            <form onSubmit={handleCustomSubmit} className="flex items-center gap-1.5">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
                <input
                  type="text"
                  value={customInput}
                  onChange={(e) => setCustomInput(e.target.value)}
                  placeholder="Any stock (e.g. PVRINOX)"
                  className="w-44 rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 text-xs uppercase text-white placeholder:normal-case placeholder:text-slate-500 focus:border-teal-400 focus:outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={loadingTarget}
                className="rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-bold text-white transition hover:bg-teal-500 disabled:opacity-50"
              >
                Analyze
              </button>
            </form>

            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 font-mono-num text-xs">
              {(['2y', '5y', '10y'] as const).map((p) => (
                <button
                  key={p}
                  onClick={() => {
                    setPeriod(p)
                    runTargetAnalysis(selectedTarget, p, false)
                  }}
                  className={`rounded-md px-2.5 py-1 font-bold uppercase transition ${
                    period === p ? 'bg-teal-500/25 text-teal-200' : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Quick Segment & Sector Picker Pills */}
        <div className="mt-4 space-y-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">Segments:</span>
            {SEGMENT_CHIPS.map((s) => (
              <button
                key={s.id}
                onClick={() => runTargetAnalysis(s.id, period, false)}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                  selectedTarget === s.id
                    ? 'border border-sky-400/50 bg-sky-500/20 text-sky-200'
                    : 'border border-slate-800 bg-slate-950/70 text-slate-300 hover:border-slate-700 hover:text-white'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">Sectors:</span>
            {SECTOR_CHIPS.map((s) => (
              <button
                key={s.id}
                onClick={() => runTargetAnalysis(s.id, period, false)}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                  selectedTarget === s.id
                    ? 'border border-teal-400/50 bg-teal-500/20 text-teal-200'
                    : 'border border-slate-800 bg-slate-950/70 text-slate-300 hover:border-slate-700 hover:text-white'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-500/40 bg-rose-950/25 px-4 py-3 text-xs text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {/* DEEP TIME-SERIES ANALYSIS PANEL FOR SELECTED TARGET */}
      {loadingTarget && !analysis && (
        <div className="rounded-2xl border border-teal-500/25 bg-[#0B101D] p-10 text-center">
          <LineChart className="mx-auto mb-2 h-7 w-7 animate-pulse text-teal-400" />
          <p className="text-sm font-bold text-white">Running Time-Series Decomposition &amp; HMM Filter...</p>
        </div>
      )}

      {analysis && (
        <div className="space-y-6">
          {/* TARGET TITLE + CORE TIME-SERIES KPI STRIP */}
          <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="rounded-md border border-teal-500/35 bg-teal-500/15 px-2 py-0.5 text-[10px] font-bold uppercase text-teal-300">
                  {analysis.meta.category}
                </span>
                <h3 className="text-base font-extrabold text-white">{analysis.meta.name}</h3>
                <span className="font-mono-num text-xs text-slate-400">
                  {analysis.history.start_date} → {analysis.history.end_date} ({analysis.history.trading_days} bars · {analysis.history.years}Y)
                </span>
                {analysis.meta.category === 'Stock' && (
                  <button
                    onClick={() => onSelectStock(analysis.meta.id)}
                    className="rounded-lg border border-sky-500/35 bg-sky-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-sky-300 hover:bg-sky-500/25"
                  >
                    Open Full Stock Drawer →
                  </button>
                )}
              </div>

              <div className="flex items-center gap-2">
                <span
                  className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 font-mono-num text-xs font-bold ${
                    analysis.hmm.calm_prob_pct >= 55
                      ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                      : 'border-rose-500/40 bg-rose-500/15 text-rose-300'
                  }`}
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  HMM: {analysis.hmm.current_regime} ({Math.max(analysis.hmm.calm_prob_pct, analysis.hmm.stress_prob_pct).toFixed(0)}%)
                </span>
                <button
                  onClick={() => runTargetAnalysis(analysis.meta.id, period, true)}
                  disabled={loadingTarget}
                  className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:text-white disabled:opacity-50"
                  title="Recompute live"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${loadingTarget ? 'animate-spin' : ''}`} />
                </button>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-2.5 font-mono-num sm:grid-cols-4 lg:grid-cols-8">
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">Latest Level</div>
                <div className="mt-0.5 text-sm font-extrabold text-white">
                  {analysis.performance.price.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
                </div>
                <div className={`text-[10px] ${(analysis.performance.ret_1m_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  1M {analysis.performance.ret_1m_pct !== null ? `${analysis.performance.ret_1m_pct >= 0 ? '+' : ''}${analysis.performance.ret_1m_pct}%` : '—'}
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">3M / 1Y Ret</div>
                <div className={`mt-0.5 text-sm font-extrabold ${(analysis.performance.ret_3m_pct ?? 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                  {analysis.performance.ret_3m_pct !== null ? `${analysis.performance.ret_3m_pct >= 0 ? '+' : ''}${analysis.performance.ret_3m_pct}%` : '—'}
                </div>
                <div className="text-[10px] text-slate-400">
                  1Y {analysis.performance.ret_1y_pct !== null ? `${analysis.performance.ret_1y_pct >= 0 ? '+' : ''}${analysis.performance.ret_1y_pct}%` : '—'}
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">{analysis.history.years}Y CAGR / SR</div>
                <div className="mt-0.5 text-sm font-extrabold text-sky-300">{analysis.performance.cagr_pct}%</div>
                <div className="text-[10px] text-slate-400">
                  SR {analysis.performance.sharpe_ann} · PSR {analysis.performance.psr_pct}%
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">Hurst H</div>
                <div className="mt-0.5 text-sm font-extrabold text-indigo-300">{analysis.persistence.hurst.toFixed(2)}</div>
                <div className="truncate font-sans text-[10px] text-slate-400">{analysis.persistence.regime}</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">Trend Z-Score</div>
                <div
                  className={`mt-0.5 text-sm font-extrabold ${
                    analysis.persistence.trend_zscore >= 2
                      ? 'text-amber-300'
                      : analysis.persistence.trend_zscore <= -1.5
                        ? 'text-emerald-300'
                        : 'text-white'
                  }`}
                >
                  {analysis.persistence.trend_zscore >= 0 ? '+' : ''}
                  {analysis.persistence.trend_zscore.toFixed(1)}σ
                </div>
                <div className="text-[10px] text-slate-400">
                  {analysis.persistence.trend_distance_pct >= 0 ? '+' : ''}
                  {analysis.persistence.trend_distance_pct}% vs 63D
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">GARCH Vol</div>
                <div className="mt-0.5 text-sm font-extrabold text-amber-300">
                  {analysis.volatility.garch_forecast_vol_pct.toFixed(1)}%
                </div>
                <div className="text-[10px] text-slate-400">
                  {analysis.volatility.cone.vol_20d_percentile}th %ile (5Y)
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">Drawdown</div>
                <div className={`mt-0.5 text-sm font-extrabold ${analysis.drawdown.current_drawdown_pct <= -10 ? 'text-rose-400' : 'text-emerald-300'}`}>
                  {analysis.drawdown.current_drawdown_pct.toFixed(1)}%
                </div>
                <div className="text-[10px] text-slate-400">5Y Max {analysis.drawdown.max_drawdown_5y_pct}%</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">vs NIFTY 50</div>
                <div className={`mt-0.5 text-sm font-extrabold ${analysis.performance.rs_60d_vs_nifty_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                  {analysis.performance.rs_60d_vs_nifty_pct >= 0 ? '+' : ''}
                  {analysis.performance.rs_60d_vs_nifty_pct}%
                </div>
                <div className="text-[10px] text-slate-400">
                  β {analysis.performance.beta_vs_nifty} · r {analysis.performance.corr_vs_nifty}
                </div>
              </div>
            </div>

            {/* PRICE vs STRUCTURAL TREND + UNDERWATER DRAWDOWN CHARTS */}
            <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-12">
              <div className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-3.5 lg:col-span-7">
                <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="font-bold text-slate-200">1-Year Price vs 63-Day Structural Trend</span>
                  <div className="flex items-center gap-3 font-mono-num text-[10px]">
                    <span className="text-sky-300">━ Price</span>
                    <span className="text-amber-300">┄ 63D Trend</span>
                  </div>
                </div>
                <PriceTrendSvg points={analysis.series} />
              </div>

              <div className="space-y-3 rounded-xl border border-slate-800/90 bg-slate-950/60 p-3.5 lg:col-span-5">
                <div className="flex items-center justify-between text-xs">
                  <span className="flex items-center gap-1.5 font-bold text-slate-200">
                    <TrendingDown className="h-3.5 w-3.5 text-rose-400" /> Underwater Drawdown (1Y)
                  </span>
                  <span className="font-mono-num text-[10px] text-slate-400">
                    Near ATH {analysis.drawdown.pct_days_within_5pct_of_ath}% of days
                    {analysis.drawdown.avg_recovery_days ? ` · Avg Rec ${analysis.drawdown.avg_recovery_days}d` : ''}
                  </span>
                </div>
                <DrawdownSvg points={analysis.series} />

                {/* Mini 1Y HMM Regime Probability Strip */}
                <div>
                  <div className="mb-1 flex items-center justify-between text-[11px]">
                    <span className="font-semibold text-slate-300">2-State HMM Regime Timeline (1Y)</span>
                    <span className="font-mono-num text-[10px] text-slate-400">
                      Calm Vol {analysis.hmm.calm_state_vol_pct}% vs Stress {analysis.hmm.stress_state_vol_pct}%
                    </span>
                  </div>
                  <div className="flex h-6 items-end gap-[1px] overflow-hidden rounded bg-rose-500/70">
                    {analysis.series.map((pt) => (
                      <div
                        key={pt.date}
                        title={`${pt.date} · Calm ${pt.calm_prob_pct}% · GARCH Vol ${pt.garch_vol_pct}%`}
                        className="h-full flex-1 flex flex-col justify-end"
                      >
                        <div className="w-full bg-emerald-500/85" style={{ height: `${pt.calm_prob_pct}%` }} />
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* 5-YEAR MONTHLY SEASONALITY HEATMAP (JAN – DEC) */}
          <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Calendar className="h-4 w-4 text-emerald-400" />
                <h3 className="text-sm font-bold text-white">
                  Monthly Seasonality Heatmap ({analysis.history.years}Y History · {analysis.meta.name})
                </h3>
              </div>
              <div className="flex flex-wrap items-center gap-2 font-mono-num text-[11px]">
                <span className="rounded border border-emerald-500/35 bg-emerald-500/15 px-2 py-0.5 text-emerald-300">
                  Best: {analysis.seasonality.best_months.join(', ')}
                </span>
                <span className="rounded border border-rose-500/35 bg-rose-500/15 px-2 py-0.5 text-rose-300">
                  Weakest: {analysis.seasonality.worst_months.join(', ')}
                </span>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-3 gap-2 font-mono-num sm:grid-cols-4 lg:grid-cols-12">
              {analysis.seasonality.months.map((m) => {
                const pos = m.avg_return_pct >= 0
                const strong = Math.abs(m.avg_return_pct) >= 2.0
                const bgCls = pos
                  ? strong
                    ? 'border-emerald-500/45 bg-emerald-500/20'
                    : 'border-emerald-500/25 bg-emerald-950/20'
                  : strong
                    ? 'border-rose-500/45 bg-rose-500/20'
                    : 'border-rose-500/25 bg-rose-950/20'
                return (
                  <div
                    key={m.month}
                    className={`relative rounded-xl border p-2.5 text-center ${bgCls} ${
                      m.is_current_month || m.is_next_month ? 'ring-1 ring-amber-400/70' : ''
                    }`}
                  >
                    <div className="flex items-center justify-center gap-1 text-[11px] font-bold text-slate-200">
                      <span>{m.month}</span>
                      {m.is_current_month && (
                        <span className="rounded bg-amber-400 px-1 text-[8px] font-extrabold text-slate-950">NOW</span>
                      )}
                      {m.is_next_month && (
                        <span className="rounded bg-sky-400 px-1 text-[8px] font-extrabold text-slate-950">NEXT</span>
                      )}
                    </div>
                    <div className={`mt-1 text-sm font-extrabold ${pos ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {pos ? '+' : ''}
                      {m.avg_return_pct.toFixed(1)}%
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-300">{m.win_rate_pct.toFixed(0)}% win</div>
                    <div className="mt-0.5 text-[9px] text-slate-500">
                      {m.worst_pct.toFixed(0)}% / +{m.best_pct.toFixed(0)}%
                    </div>
                  </div>
                )
              })}
            </div>
          </div>

          {/* PERSISTENCE ACF CORRELOGRAM + 5Y VOLATILITY CONE + LEAD-LAG */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* ACF(1..15) & Hurst */}
            <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5 lg:col-span-5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <GitCommitHorizontal className="h-4 w-4 text-indigo-400" />
                  <h3 className="text-sm font-bold text-white">ACF(1–15) Correlogram &amp; Stationarity</h3>
                </div>
                <span className="font-mono-num text-[10px] text-slate-400">
                  95% Band ±{analysis.persistence.acf_sig_band.toFixed(3)}
                </span>
              </div>
              <p className="mt-1.5 text-xs text-slate-400">{analysis.persistence.hint}</p>

              <div className="mt-3 grid grid-cols-3 gap-2 font-mono-num text-xs">
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">Hurst H</div>
                  <div className="font-extrabold text-indigo-300">{analysis.persistence.hurst.toFixed(3)}</div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">Detrend ADF</div>
                  <div className={`font-bold ${analysis.persistence.detrended_stationary ? 'text-emerald-400' : 'text-slate-200'}`}>
                    {analysis.persistence.adf_detrended_stat.toFixed(2)}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">OU Half-Life</div>
                  <div className="font-bold text-sky-300">
                    {analysis.persistence.half_life_days !== null ? `${analysis.persistence.half_life_days}d` : '—'}
                  </div>
                </div>
              </div>

              {/* ACF Bar Chart */}
              <div className="mt-4 flex h-28 items-center gap-1 rounded-xl border border-slate-800/80 bg-slate-950/60 px-2 py-2">
                {analysis.persistence.acf.map((pt) => {
                  const pct = Math.min(100, (Math.abs(pt.acf) / 0.16) * 100)
                  const pos = pt.acf >= 0
                  return (
                    <div
                      key={pt.lag}
                      title={`Lag ${pt.lag}d: ACF = ${pt.acf >= 0 ? '+' : ''}${pt.acf.toFixed(3)}`}
                      className="flex h-full flex-1 flex-col items-center justify-center"
                    >
                      <div className="flex h-1/2 w-full items-end justify-center">
                        {pos && (
                          <div
                            className={`w-full rounded-t ${pt.significant ? 'bg-emerald-400' : 'bg-sky-500/60'}`}
                            style={{ height: `${Math.max(4, pct)}%` }}
                          />
                        )}
                      </div>
                      <div className="h-[1px] w-full bg-slate-700" />
                      <div className="flex h-1/2 w-full items-start justify-center">
                        {!pos && (
                          <div
                            className={`w-full rounded-b ${pt.significant ? 'bg-rose-400' : 'bg-amber-500/60'}`}
                            style={{ height: `${Math.max(4, pct)}%` }}
                          />
                        )}
                      </div>
                      <span className="mt-0.5 font-mono-num text-[8px] text-slate-500">{pt.lag}</span>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* 5-Year Volatility Cone */}
            <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5 lg:col-span-4">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-amber-400" />
                <h3 className="text-sm font-bold text-white">Historical Volatility Cone</h3>
              </div>
              <p className="mt-1 text-xs text-amber-200/90">{analysis.volatility.cone.verdict}</p>

              <div className="mt-4 space-y-3.5">
                {analysis.volatility.cone.windows.map((w) => {
                  const range = Math.max(w.p90_pct - w.p10_pct, 1)
                  const posPct = Math.max(0, Math.min(100, ((w.current_vol_pct - w.p10_pct) / range) * 100))
                  return (
                    <div key={w.window_days} className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3">
                      <div className="flex items-center justify-between font-mono-num text-xs">
                        <span className="font-bold text-slate-200">{w.window_days}D Realized Vol</span>
                        <span className="font-extrabold text-amber-300">
                          {w.current_vol_pct.toFixed(1)}% ({w.percentile}th %ile)
                        </span>
                      </div>
                      <div className="relative mt-2 h-2 w-full rounded-full bg-gradient-to-r from-emerald-500/40 via-sky-500/40 to-rose-500/50">
                        <div
                          className="absolute -top-1 h-4 w-1.5 rounded-full bg-white shadow"
                          style={{ left: `calc(${posPct}% - 3px)` }}
                        />
                      </div>
                      <div className="mt-1 flex justify-between font-mono-num text-[10px] text-slate-500">
                        <span>P10: {w.p10_pct}%</span>
                        <span>Med: {w.p50_pct}%</span>
                        <span>P90: {w.p90_pct}%</span>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* Lead-Lag vs NIFTY 50 */}
            <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5 lg:col-span-3">
              <div className="flex items-center gap-2">
                <Compass className="h-4 w-4 text-sky-400" />
                <h3 className="text-sm font-bold text-white">Lead-Lag vs NIFTY 50</h3>
              </div>
              <p className="mt-1.5 rounded-lg border border-slate-800 bg-slate-950/60 px-2.5 py-2 text-xs text-slate-200">
                {analysis.lead_lag.verdict}
              </p>

              {analysis.lead_lag.lags.length > 0 ? (
                <div className="mt-3 space-y-1.5 font-mono-num text-[11px]">
                  {analysis.lead_lag.lags.map((l) => (
                    <div key={l.lag_days} className="flex items-center justify-between gap-2">
                      <span className="w-16 text-[10px] text-slate-400">
                        {l.lag_days === 0
                          ? 'Same Day'
                          : l.lag_days > 0
                            ? `NIFTY -${l.lag_days}d`
                            : `Target -${Math.abs(l.lag_days)}d`}
                      </span>
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-900">
                        <div
                          className={`h-full rounded-full ${l.lag_days === 0 ? 'bg-sky-400' : l.corr >= 0 ? 'bg-emerald-400/80' : 'bg-rose-400/80'}`}
                          style={{ width: `${Math.min(100, Math.abs(l.corr) * 100)}%` }}
                        />
                      </div>
                      <span className={`w-11 text-right ${l.lag_days === 0 ? 'font-bold text-sky-300' : 'text-slate-300'}`}>
                        {l.corr >= 0 ? '+' : ''}
                        {l.corr.toFixed(2)}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="mt-4 text-xs text-slate-500">Select any Sector, Cap Segment, or Stock to measure lead-lag against NIFTY 50.</div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* MULTI-SEGMENT & MULTI-SECTOR COMPARISON MATRIX */}
      <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Layers className="h-4 w-4 text-teal-400" />
            <h3 className="text-sm font-bold text-white">
              All NSE Cap Segments &amp; Sectors — Live Time-Series Matrix
            </h3>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-xs">
              {(
                [
                  ['all', 'All (15)'],
                  ['segments', 'Cap Segments (5)'],
                  ['sectors', 'NSE Sectors (10)'],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  onClick={() => setOverviewTab(id)}
                  className={`rounded-md px-2.5 py-1 font-semibold transition ${
                    overviewTab === id ? 'bg-teal-500/20 text-teal-200' : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <button
              onClick={onRefreshOverview}
              disabled={loadingOverview}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${loadingOverview ? 'animate-spin' : ''}`} /> Refresh Matrix
            </button>
          </div>
        </div>

        {loadingOverview && !overview ? (
          <div className="py-8 text-center text-xs text-slate-400">
            Computing 5-year time-series diagnostics across all 5 NSE Cap Segments &amp; 10 Sectors...
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-3">Segment / Sector</th>
                  <th className="py-2 px-2 text-right">3M / 1Y</th>
                  <th className="py-2 px-2 text-right">60D RS</th>
                  <th className="py-2 px-2 text-right">Hurst H</th>
                  <th className="py-2 px-2 text-right">Trend Z</th>
                  <th className="py-2 px-2 text-right">Vol Cone</th>
                  <th className="py-2 px-2 text-right">Drawdown</th>
                  <th className="py-2 px-2 text-center">HMM Regime</th>
                  <th className="py-2 px-2 text-right">Now Seasonality</th>
                  <th className="py-2 pl-2 text-right">Next Month</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono-num">
                {overviewRows.map((row) => (
                  <tr
                    key={row.id}
                    onClick={() => runTargetAnalysis(row.id, period, false)}
                    className={`cursor-pointer transition ${
                      selectedTarget === row.id ? 'bg-teal-500/12' : 'hover:bg-slate-800/40'
                    }`}
                  >
                    <td className="py-2.5 pr-3 font-sans">
                      <div className="flex items-center gap-1.5">
                        <span className="font-bold text-white hover:text-teal-300">{row.name}</span>
                        <span
                          className={`rounded px-1.5 py-0.2 text-[9px] font-bold ${
                            row.category === 'Segment' ? 'bg-sky-500/15 text-sky-300' : 'bg-teal-500/15 text-teal-300'
                          }`}
                        >
                          {row.category}
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right">
                      <span className={(row.ret_3m_pct ?? 0) >= 0 ? 'font-bold text-emerald-400' : 'font-bold text-rose-400'}>
                        {row.ret_3m_pct !== null ? `${row.ret_3m_pct >= 0 ? '+' : ''}${row.ret_3m_pct}%` : '—'}
                      </span>
                      <span className="text-slate-500"> / </span>
                      <span className={(row.ret_1y_pct ?? 0) >= 0 ? 'text-slate-200' : 'text-rose-300'}>
                        {row.ret_1y_pct !== null ? `${row.ret_1y_pct >= 0 ? '+' : ''}${row.ret_1y_pct}%` : '—'}
                      </span>
                    </td>
                    <td className={`py-2.5 px-2 text-right font-bold ${row.rs_60d_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {row.rs_60d_pct >= 0 ? '+' : ''}
                      {row.rs_60d_pct.toFixed(1)}%
                    </td>
                    <td className="py-2.5 px-2 text-right">
                      <span className="font-bold text-indigo-300">{row.hurst.toFixed(2)}</span>
                    </td>
                    <td className="py-2.5 px-2 text-right">
                      <span
                        className={`rounded px-1.5 py-0.5 font-bold ${
                          row.trend_zscore >= 2
                            ? 'bg-amber-500/20 text-amber-300'
                            : row.trend_zscore <= -1.2
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : 'text-slate-300'
                        }`}
                      >
                        {row.trend_zscore >= 0 ? '+' : ''}
                        {row.trend_zscore.toFixed(1)}σ
                      </span>
                    </td>
                    <td className="py-2.5 px-2 text-right">
                      <span
                        className={`font-bold ${
                          row.vol_percentile <= 25
                            ? 'text-emerald-300'
                            : row.vol_percentile >= 75
                              ? 'text-rose-300'
                              : 'text-slate-300'
                        }`}
                      >
                        {row.vol_percentile.toFixed(0)}%ile
                      </span>
                      <span className="ml-1 text-[10px] text-slate-500">({row.garch_vol_pct}%)</span>
                    </td>
                    <td className={`py-2.5 px-2 text-right ${row.drawdown_pct <= -12 ? 'text-rose-400' : 'text-slate-300'}`}>
                      {row.drawdown_pct.toFixed(1)}%
                    </td>
                    <td className="py-2.5 px-2 text-center font-sans">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          row.hmm_calm_pct >= 55 ? 'bg-emerald-500/15 text-emerald-300' : 'bg-rose-500/15 text-rose-300'
                        }`}
                      >
                        {row.hmm_calm_pct >= 55 ? `Calm ${row.hmm_calm_pct.toFixed(0)}%` : `Stress ${(100 - row.hmm_calm_pct).toFixed(0)}%`}
                      </span>
                    </td>
                    <td className="py-2.5 px-2 text-right">
                      <span className={row.curr_month_avg_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                        {row.curr_month}: {row.curr_month_avg_pct >= 0 ? '+' : ''}
                        {row.curr_month_avg_pct.toFixed(1)}%
                      </span>
                      <span className="ml-1 text-[10px] text-slate-500">({row.curr_month_win_pct.toFixed(0)}%)</span>
                    </td>
                    <td className="py-2.5 pl-2 text-right">
                      <span className={`font-bold ${row.next_month_avg_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {row.next_month}: {row.next_month_avg_pct >= 0 ? '+' : ''}
                        {row.next_month_avg_pct.toFixed(1)}%
                      </span>
                      <span className="ml-1 text-[10px] text-slate-500">({row.next_month_win_pct.toFixed(0)}%)</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <p className="text-[10px] text-slate-500">
        Time-Series Lab uses historical NSE index/equity data (`yfinance`) with `qtmath` GARCH(1,1), ADF, OU Half-Life &amp; causal 2-State Gaussian HMM. Quantitative research tool only — past seasonality and statistical patterns do not guarantee future returns.
      </p>
    </div>
  )
}
