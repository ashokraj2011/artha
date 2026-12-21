import { useMemo, useState } from 'react'
import {
  Briefcase,
  Play,
  Loader2,
  Upload,
  Search,
  ArrowUpDown,
  ChevronRight,
  Award,
  TrendingUp,
  TrendingDown,
  PieChart,
  X,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react'
import type { PortfolioAuditData, PortfolioHoldingItem, PortfolioJob, ZerodhaStatus } from '../types'
import { PortfolioAuditPanel } from './PortfolioAuditPanel'
import { ZerodhaConnectCard } from './ZerodhaConnectCard'

type PortfolioSortKey =
  | 'cur_val'
  | 'pnl'
  | 'net_chg_pct'
  | 'composite_score'
  | 'chart_score'
  | 'fundamental_score'
  | 'expected_swing_pct'
  | 'risk_reward'

interface PortfolioSectionProps {
  portfolioJob: PortfolioJob | null
  audit: PortfolioAuditData | null
  analyzed: boolean
  isAnalyzing: boolean
  activeAnalysisJob: PortfolioJob | null
  onRunAnalysis: () => void
  onImportHoldings: (rawText: string) => Promise<void>
  zerodhaStatus?: ZerodhaStatus | null
  onZerodhaStatusChange?: (next: ZerodhaStatus) => void
  onAfterZerodhaSync?: () => void
  selectedSymbol: string | null
  onSelectStock: (symbol: string) => void
}

function formatINR(val: number, decimals = 0): string {
  const abs = Math.abs(val)
  const sign = val < 0 ? '-' : ''
  return `${sign}₹${abs.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`
}

function formatLakhs(val: number): string {
  const abs = Math.abs(val)
  const sign = val < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return formatINR(val, 0)
}

function ScoreMiniBar({ value, colorClass }: { value: number | null; colorClass: string }) {
  if (value === null) return <span className="font-mono-num text-xs text-slate-600">—</span>
  return (
    <div className="flex items-center gap-1.5">
      <span className="font-mono-num w-7 text-xs font-bold text-slate-100">{value.toFixed(0)}</span>
      <div className="h-1.5 w-12 overflow-hidden rounded-full bg-slate-800">
        <div className={`h-full rounded-full ${colorClass}`} style={{ width: `${Math.min(100, value)}%` }} />
      </div>
    </div>
  )
}

function actionBadgeStyle(action: string): string {
  switch (action) {
    case 'Add / Buy More':
      return 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
    case 'Hold Strong':
      return 'border-sky-500/35 bg-sky-500/15 text-sky-300'
    case 'Trail SL / Partial':
      return 'border-amber-500/40 bg-amber-500/15 text-amber-300'
    case 'Review / Weak':
      return 'border-rose-500/40 bg-rose-500/15 text-rose-300'
    case 'Core ETF':
      return 'border-violet-500/35 bg-violet-500/15 text-violet-300'
    case 'Mutual Fund':
      return 'border-indigo-500/35 bg-indigo-500/15 text-indigo-300'
    default:
      return 'border-slate-700 bg-slate-800/80 text-slate-300'
  }
}

export function PortfolioSection({
  portfolioJob,
  audit,
  analyzed,
  isAnalyzing,
  activeAnalysisJob,
  onRunAnalysis,
  onImportHoldings,
  zerodhaStatus,
  onZerodhaStatusChange,
  onAfterZerodhaSync,
  selectedSymbol,
  onSelectStock,
}: PortfolioSectionProps) {
  const [assetTab, setAssetTab] = useState<'ALL' | 'Equity' | 'ETF' | 'Mutual Fund'>('ALL')
  const [actionFilter, setActionFilter] = useState<string>('ALL')
  const [sectorFilter, setSectorFilter] = useState<string>('ALL')
  const [search, setSearch] = useState<string>('')
  const [sortKey, setSortKey] = useState<PortfolioSortKey>('risk_reward')
  const [sortDir, setSortDir] = useState<'desc' | 'asc'>('desc')

  // Paste/Import modal
  const [importOpen, setImportOpen] = useState(false)
  const [rawPaste, setRawPaste] = useState('')
  const [importing, setImporting] = useState(false)
  const [importError, setImportError] = useState<string | null>(null)

  const summary = portfolioJob?.summary
  const items = portfolioJob?.items ?? []

  const toggleSort = (key: PortfolioSortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))
    } else {
      setSortKey(key)
      setSortDir('desc')
    }
  }

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    return items.filter((item) => {
      if (assetTab !== 'ALL' && item.asset_type !== assetTab) return false
      if (actionFilter !== 'ALL' && item.action !== actionFilter) return false
      if (sectorFilter !== 'ALL' && item.sector !== sectorFilter) return false
      if (
        q &&
        !item.symbol.toLowerCase().includes(q) &&
        !item.instrument.toLowerCase().includes(q) &&
        !item.company_name.toLowerCase().includes(q)
      ) {
        return false
      }
      return true
    })
  }, [items, assetTab, actionFilter, sectorFilter, search])

  const sorted = useMemo(() => {
    return [...filtered].sort((a, b) => {
      const av = a[sortKey] ?? -99999999
      const bv = b[sortKey] ?? -99999999
      return sortDir === 'desc' ? Number(bv) - Number(av) : Number(av) - Number(bv)
    })
  }, [filtered, sortKey, sortDir])

  const handleImportSubmit = async () => {
    if (!rawPaste.trim()) return
    setImporting(true)
    setImportError(null)
    try {
      await onImportHoldings(rawPaste)
      setRawPaste('')
      setImportOpen(false)
    } catch (err) {
      setImportError(err instanceof Error ? err.message : 'Failed to parse pasted holdings')
    } finally {
      setImporting(false)
    }
  }

  const Th = ({
    label,
    k,
    align = 'left',
  }: {
    label: string
    k?: PortfolioSortKey
    align?: 'left' | 'right'
  }) => (
    <th
      className={`whitespace-nowrap px-3 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 ${
        align === 'right' ? 'text-right' : 'text-left'
      }`}
    >
      {k ? (
        <button
          onClick={() => toggleSort(k)}
          className={`inline-flex items-center gap-1 transition hover:text-white ${
            sortKey === k ? 'text-emerald-400' : ''
          }`}
        >
          {label}
          <ArrowUpDown className="h-3 w-3" />
        </button>
      ) : (
        label
      )}
    </th>
  )

  return (
    <section id="portfolio-section" className="space-y-4">
      {/* Portfolio Header & Action Bar */}
      <div className="rounded-2xl border border-slate-800/90 bg-gradient-to-b from-[#0E1629] to-[#0B1120] p-4 sm:p-5 shadow-xl shadow-black/25">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-sky-500/30 bg-sky-500/15">
              <Briefcase className="h-5 w-5 text-sky-400" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-white sm:text-lg">My Portfolio Intelligence</h2>
                {summary && (
                  <span className="rounded-full border border-slate-700 bg-slate-800/90 px-2.5 py-0.5 font-mono-num text-[11px] font-semibold text-slate-300">
                    {summary.total_holdings} Holdings ({summary.equity_count} Stocks · {summary.etf_count} ETFs ·{' '}
                    {summary.mf_count} MFs)
                  </span>
                )}
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                Live Chart Position, Swing Targets (≥ 5%), Quarterly Results &amp; Reputation for every stock you own
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              onClick={() => setImportOpen(true)}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-700/80 bg-slate-900/80 px-3.5 py-2.5 text-xs font-semibold text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
            >
              <Upload className="h-3.5 w-3.5 text-slate-400" />
              Update Holdings
            </button>

            <button
              onClick={onRunAnalysis}
              disabled={isAnalyzing}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-sky-500 to-emerald-500 px-5 py-2.5 text-xs font-bold text-slate-950 shadow-lg shadow-sky-950/50 transition hover:from-sky-400 hover:to-emerald-400 disabled:opacity-60"
            >
              {isAnalyzing ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing Portfolio...
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5 fill-current" />
                  {analyzed ? 'Refresh Portfolio Scan' : 'Analyze Portfolio Charts & Results'}
                </>
              )}
            </button>
          </div>
        </div>

        {/* Live Progress Bar */}
        {isAnalyzing && activeAnalysisJob && (
          <div className="mt-4 rounded-xl border border-sky-500/25 bg-sky-950/20 p-3.5">
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-medium text-sky-200">{activeAnalysisJob.message}</span>
              <span className="font-mono-num font-bold text-sky-400">{activeAnalysisJob.percent}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className="h-full rounded-full bg-gradient-to-r from-sky-500 via-teal-400 to-emerald-400 transition-all duration-300"
                style={{ width: `${Math.max(4, activeAnalysisJob.percent)}%` }}
              />
            </div>
          </div>
        )}

        {/* Zerodha Kite Live Connect & Holdings Sync Card */}
        {onZerodhaStatusChange && onAfterZerodhaSync && (
          <div className="mt-4">
            <ZerodhaConnectCard
              status={zerodhaStatus ?? null}
              onStatusChange={onZerodhaStatusChange}
              onAfterSync={onAfterZerodhaSync}
            />
          </div>
        )}

        {/* Executive Portfolio KPI Strip */}
        {summary && (
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {/* Total Value & Invested */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                Current Portfolio Value
              </div>
              <div className="mt-1 font-mono-num text-xl font-extrabold text-white">
                {formatLakhs(summary.total_cur_val)}
              </div>
              <div className="mt-0.5 font-mono-num text-[11px] text-slate-400">
                Invested {formatLakhs(summary.total_invested)} ({formatINR(summary.total_cur_val)})
              </div>
            </div>

            {/* Total P&L */}
            <div
              className={`rounded-xl border p-3.5 ${
                summary.total_pnl >= 0
                  ? 'border-emerald-500/25 bg-emerald-950/15'
                  : 'border-rose-500/25 bg-rose-950/15'
              }`}
            >
              <div className="flex items-center justify-between text-[11px] font-medium uppercase tracking-wider text-slate-300">
                <span>Overall Unrealized P&amp;L</span>
                {summary.total_pnl >= 0 ? (
                  <TrendingUp className="h-3.5 w-3.5 text-emerald-400" />
                ) : (
                  <TrendingDown className="h-3.5 w-3.5 text-rose-400" />
                )}
              </div>
              <div
                className={`mt-1 flex items-baseline gap-2 font-mono-num text-xl font-extrabold ${
                  summary.total_pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                <span>
                  {summary.total_pnl >= 0 ? '+' : ''}
                  {formatLakhs(summary.total_pnl)}
                </span>
                <span className="text-xs font-bold">
                  ({summary.total_pnl_pct >= 0 ? '+' : ''}
                  {summary.total_pnl_pct.toFixed(1)}%)
                </span>
              </div>
              <div className="mt-0.5 font-mono-num text-[11px] text-slate-400">
                <span className="text-emerald-400">{summary.winners} winners</span> ·{' '}
                <span className="text-rose-400">{summary.losers} in loss</span> · Day{' '}
                <span className={summary.day_pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                  {summary.day_pnl >= 0 ? '+' : ''}
                  {formatINR(summary.day_pnl)}
                </span>
              </div>
            </div>

            {/* Asset Allocation */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <div className="flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
                <PieChart className="h-3.5 w-3.5 text-sky-400" />
                Asset Allocation
              </div>
              <div className="mt-1.5 space-y-1 font-mono-num text-xs">
                <div className="flex justify-between">
                  <span className="text-slate-300">Equities ({summary.equity_count})</span>
                  <span className="font-semibold text-white">
                    {formatLakhs(summary.equity_val)} (
                    {((summary.equity_val / Math.max(summary.total_cur_val, 1)) * 100).toFixed(0)}%)
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-indigo-300">Mutual Funds ({summary.mf_count})</span>
                  <span className="font-semibold text-slate-200">
                    {formatLakhs(summary.mf_val)} (
                    {((summary.mf_val / Math.max(summary.total_cur_val, 1)) * 100).toFixed(0)}%)
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-violet-300">ETFs ({summary.etf_count})</span>
                  <span className="font-semibold text-slate-200">{formatLakhs(summary.etf_val)}</span>
                </div>
              </div>
            </div>

            {/* Action Health Signals (Clickable Filters!) */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
              <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                Portfolio Action Signals
              </div>
              {analyzed ? (
                <div className="mt-2 grid grid-cols-2 gap-1.5 text-[11px]">
                  <button
                    onClick={() => {
                      setAssetTab('Equity')
                      setActionFilter((f) => (f === 'Add / Buy More' ? 'ALL' : 'Add / Buy More'))
                    }}
                    className={`flex items-center justify-between rounded-lg border px-2 py-1 font-semibold transition ${
                      actionFilter === 'Add / Buy More'
                        ? 'border-emerald-400 bg-emerald-500/25 text-emerald-200'
                        : 'border-emerald-500/25 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20'
                    }`}
                  >
                    <span>Add / Buy</span>
                    <span className="font-mono-num">{summary.actions.add_buy_more}</span>
                  </button>

                  <button
                    onClick={() => {
                      setAssetTab('Equity')
                      setActionFilter((f) => (f === 'Hold Strong' ? 'ALL' : 'Hold Strong'))
                    }}
                    className={`flex items-center justify-between rounded-lg border px-2 py-1 font-semibold transition ${
                      actionFilter === 'Hold Strong'
                        ? 'border-sky-400 bg-sky-500/25 text-sky-200'
                        : 'border-sky-500/25 bg-sky-500/10 text-sky-300 hover:bg-sky-500/20'
                    }`}
                  >
                    <span>Hold Strong</span>
                    <span className="font-mono-num">{summary.actions.hold_strong}</span>
                  </button>

                  <button
                    onClick={() => {
                      setAssetTab('Equity')
                      setActionFilter((f) => (f === 'Trail SL / Partial' ? 'ALL' : 'Trail SL / Partial'))
                    }}
                    className={`flex items-center justify-between rounded-lg border px-2 py-1 font-semibold transition ${
                      actionFilter === 'Trail SL / Partial'
                        ? 'border-amber-400 bg-amber-500/25 text-amber-200'
                        : 'border-amber-500/25 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20'
                    }`}
                  >
                    <span>Trail SL</span>
                    <span className="font-mono-num">{summary.actions.trail_sl}</span>
                  </button>

                  <button
                    onClick={() => {
                      setAssetTab('Equity')
                      setActionFilter((f) => (f === 'Review / Weak' ? 'ALL' : 'Review / Weak'))
                    }}
                    className={`flex items-center justify-between rounded-lg border px-2 py-1 font-semibold transition ${
                      actionFilter === 'Review / Weak'
                        ? 'border-rose-400 bg-rose-500/25 text-rose-200'
                        : 'border-rose-500/25 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20'
                    }`}
                  >
                    <span>Review / Weak</span>
                    <span className="font-mono-num">{summary.actions.review_weak}</span>
                  </button>
                </div>
              ) : (
                <div className="mt-2 flex items-center gap-2 text-xs text-amber-300/90">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>Click &ldquo;Analyze Portfolio&rdquo; to score all 98 stocks</span>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Portfolio Cleanup, Sector Concentration & Trailing Stop Shield */}
      {audit && <PortfolioAuditPanel audit={audit} onSelectStock={onSelectStock} />}

      {/* Portfolio Filter + Table Card */}
      <div className="overflow-hidden rounded-2xl border border-slate-800/90 bg-[#0C1220] shadow-xl shadow-black/25">
        {/* Filter Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 px-4 py-3">
          {/* Asset Type Pills */}
          <div className="flex flex-wrap items-center gap-1.5">
            {(
              [
                ['ALL', `All (${summary?.total_holdings ?? items.length})`],
                ['Equity', `Equities (${summary?.equity_count ?? 0})`],
                ['ETF', `ETFs (${summary?.etf_count ?? 0})`],
                ['Mutual Fund', `Mutual Funds (${summary?.mf_count ?? 0})`],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                onClick={() => setAssetTab(val)}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                  assetTab === val
                    ? 'bg-sky-500/20 text-sky-300 border border-sky-500/40'
                    : 'bg-slate-900/70 text-slate-400 border border-slate-800 hover:text-slate-200'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Search + Dropdowns + Quick Sort */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950/70 p-0.5">
              {(
                [
                  ['risk_reward', 'R:R'],
                  ['cur_val', 'Value'],
                  ['net_chg_pct', 'P&L %'],
                  ['composite_score', 'Score'],
                  ['expected_swing_pct', 'Swing %'],
                ] as const
              ).map(([k, lbl]) => (
                <button
                  key={k}
                  onClick={() => toggleSort(k)}
                  className={`rounded-md px-2 py-1 text-[10px] font-semibold transition ${
                    sortKey === k
                      ? 'bg-emerald-500/20 text-emerald-300'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {lbl}
                  {sortKey === k ? (sortDir === 'desc' ? ' ↓' : ' ↑') : ''}
                </button>
              ))}
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search holding..."
                className="w-44 rounded-lg border border-slate-800 bg-slate-900/80 py-1.5 pl-8 pr-2.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-sky-500/50 focus:outline-none"
              />
            </div>

            <select
              value={actionFilter}
              onChange={(e) => setActionFilter(e.target.value)}
              className="rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-xs text-slate-200 focus:border-sky-500/50 focus:outline-none"
            >
              <option value="ALL">All Actions</option>
              <option value="Add / Buy More">Add / Buy More</option>
              <option value="Hold Strong">Hold Strong</option>
              <option value="Trail SL / Partial">Trail SL / Partial</option>
              <option value="Hold / Watch">Hold / Watch</option>
              <option value="Review / Weak">Review / Weak</option>
              <option value="Core ETF">Core ETF</option>
              <option value="Mutual Fund">Mutual Fund</option>
            </select>

            {summary && summary.sectors.length > 0 && (
              <select
                value={sectorFilter}
                onChange={(e) => setSectorFilter(e.target.value)}
                className="rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-xs text-slate-200 focus:border-sky-500/50 focus:outline-none"
              >
                <option value="ALL">All Sectors</option>
                {summary.sectors.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        {/* Scrollable Portfolio Table */}
        <div className="max-h-[620px] overflow-auto">
          <table className="w-full border-collapse text-left">
            <thead className="sticky top-0 z-10 border-b border-slate-800 bg-[#0F1729]">
              <tr>
                <Th label="Holding & Sector" />
                <Th label="Action & Quality" />
                <Th label="Qty / Avg" align="right" />
                <Th label="LTP / 1D" align="right" />
                <Th label="Cur Val / P&L" k="cur_val" align="right" />
                <Th label="Net %" k="net_chg_pct" align="right" />
                <Th label="R : R" k="risk_reward" align="right" />
                <Th label="Swing Target" k="expected_swing_pct" align="right" />
                <Th label="Chart Pattern" />
                <Th label="P/E · ROE · PAT" align="right" />
                <Th label="Chart" k="chart_score" />
                <Th label="Quality" k="fundamental_score" />
                <Th label="Score" k="composite_score" align="right" />
                <th className="w-7" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {sorted.map((item: PortfolioHoldingItem) => {
                const clickable = item.asset_type !== 'Mutual Fund'
                const isSelected = selectedSymbol === item.symbol
                return (
                  <tr
                    key={item.instrument}
                    onClick={() => {
                      if (clickable) onSelectStock(item.symbol)
                    }}
                    className={`transition ${
                      clickable ? 'cursor-pointer' : 'cursor-default opacity-90'
                    } ${isSelected ? 'bg-sky-500/12' : clickable ? 'hover:bg-slate-800/45' : ''}`}
                  >
                    {/* Holding */}
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-1.5">
                        <span className="max-w-[190px] truncate text-xs font-bold text-white">
                          {item.instrument}
                        </span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-num text-[10px] text-slate-400">
                          {item.weight_pct.toFixed(1)}%
                        </span>
                      </div>
                      <div className="mt-0.5 max-w-[205px] truncate text-[10px] text-slate-400">
                        {item.company_name !== item.instrument ? item.company_name : item.index_tier} · {item.sector}
                      </div>
                    </td>

                    {/* Action */}
                    <td className="whitespace-nowrap px-3 py-2.5">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-semibold ${actionBadgeStyle(
                          item.action
                        )}`}
                      >
                        {item.action}
                      </span>
                      {item.asset_type === 'Equity' && item.reputation_tier && (
                        <div className="mt-0.5 flex items-center gap-1 text-[10px] text-amber-300/80">
                          <Award className="h-2.5 w-2.5" />
                          {item.reputation_tier}
                        </div>
                      )}
                    </td>

                    {/* Qty / Avg */}
                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-[11px]">
                      <div className="font-semibold text-slate-200">{item.qty.toLocaleString('en-IN')}</div>
                      <div className="text-[10px] text-slate-400">
                        Avg ₹{item.avg_cost.toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                      </div>
                    </td>

                    {/* LTP / 1D */}
                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-[11px]">
                      <div className="font-bold text-white">
                        ₹{item.ltp.toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                      </div>
                      <div className={item.day_chg_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                        {item.day_chg_pct >= 0 ? '+' : ''}
                        {item.day_chg_pct.toFixed(2)}%
                      </div>
                    </td>

                    {/* Cur Val / P&L */}
                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-[11px]">
                      <div className="font-bold text-white">{formatINR(item.cur_val)}</div>
                      <div className={item.pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                        {item.pnl >= 0 ? '+' : ''}
                        {formatINR(item.pnl)}
                      </div>
                    </td>

                    {/* Net % */}
                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-xs font-bold">
                      <span className={item.net_chg_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                        {item.net_chg_pct >= 0 ? '+' : ''}
                        {item.net_chg_pct.toFixed(1)}%
                      </span>
                    </td>

                    {/* Risk : Reward */}
                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num">
                      {item.risk_reward !== null ? (
                        <span
                          className={`inline-flex rounded-md px-2 py-0.5 text-xs font-extrabold ${
                            item.risk_reward >= 2.2
                              ? 'border border-emerald-500/35 bg-emerald-500/20 text-emerald-300'
                              : item.risk_reward >= 1.5
                                ? 'border border-sky-500/30 bg-sky-500/15 text-sky-300'
                                : 'bg-slate-800 text-slate-300'
                          }`}
                        >
                          1:{item.risk_reward.toFixed(1)}
                        </span>
                      ) : (
                        <span className="text-xs text-slate-600">—</span>
                      )}
                    </td>

                    {/* Swing Target */}
                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num">
                      {item.expected_swing_pct !== null && item.target_1 !== null ? (
                        <>
                          <div
                            className={`text-xs font-bold ${
                              item.expected_swing_pct >= 5 ? 'text-emerald-400' : 'text-amber-300'
                            }`}
                          >
                            +{item.expected_swing_pct.toFixed(1)}%
                          </div>
                          <div className="text-[10px] text-slate-400">
                            ₹{item.target_1.toLocaleString('en-IN', { maximumFractionDigits: 0 })} · SL -
                            {item.stop_loss_pct?.toFixed(1)}%
                          </div>
                        </>
                      ) : (
                        <span className="text-xs text-slate-600">—</span>
                      )}
                    </td>

                    {/* Chart Pattern */}
                    <td className="whitespace-nowrap px-3 py-2.5">
                      <span className="inline-block rounded-md border border-slate-700/70 bg-slate-900 px-2 py-0.5 text-[10px] font-medium text-sky-300">
                        {item.setup_type}
                      </span>
                      {item.rsi14 !== null && (
                        <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                          RSI {item.rsi14.toFixed(0)}
                          {item.rs_1m_pct !== null && (
                            <>
                              {' '}
                              · RS{' '}
                              <span className={item.rs_1m_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                                {item.rs_1m_pct >= 0 ? '+' : ''}
                                {item.rs_1m_pct.toFixed(0)}%
                              </span>
                            </>
                          )}
                        </div>
                      )}
                    </td>

                    {/* Screener Snapshot: P/E · ROE · PAT */}
                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-[10px]">
                      {item.asset_type === 'Equity' ? (
                        <>
                          <div className="text-slate-200">
                            P/E {item.trailing_pe ?? '—'} · ROE {item.roe_pct !== null ? `${item.roe_pct.toFixed(0)}%` : '—'}
                          </div>
                          <div
                            className={
                              item.earnings_growth_pct !== null && item.earnings_growth_pct >= 0
                                ? 'font-semibold text-emerald-400'
                                : 'text-slate-400'
                            }
                          >
                            PAT{' '}
                            {item.earnings_growth_pct !== null
                              ? `${item.earnings_growth_pct >= 0 ? '+' : ''}${item.earnings_growth_pct.toFixed(0)}% YoY`
                              : '—'}
                          </div>
                        </>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>

                    {/* Chart Score */}
                    <td className="whitespace-nowrap px-3 py-2.5">
                      <ScoreMiniBar
                        value={item.chart_score}
                        colorClass={
                          (item.chart_score ?? 0) >= 70
                            ? 'bg-sky-400'
                            : (item.chart_score ?? 0) >= 55
                              ? 'bg-amber-400'
                              : 'bg-rose-400'
                        }
                      />
                    </td>

                    {/* Fundamental Score */}
                    <td className="whitespace-nowrap px-3 py-2.5">
                      <ScoreMiniBar
                        value={item.fundamental_score}
                        colorClass={
                          (item.fundamental_score ?? 0) >= 70
                            ? 'bg-emerald-400'
                            : (item.fundamental_score ?? 0) >= 55
                              ? 'bg-amber-400'
                              : 'bg-rose-400'
                        }
                      />
                    </td>

                    {/* Composite Score */}
                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num">
                      {item.composite_score !== null ? (
                        <span
                          className={`inline-flex h-7 w-10 items-center justify-center rounded-lg text-xs font-extrabold ${
                            item.composite_score >= 74
                              ? 'border border-emerald-500/35 bg-emerald-500/20 text-emerald-300'
                              : item.composite_score >= 62
                                ? 'border border-sky-500/30 bg-sky-500/15 text-sky-300'
                                : 'bg-slate-800 text-slate-300'
                          }`}
                        >
                          {item.composite_score.toFixed(0)}
                        </span>
                      ) : (
                        <span className="text-xs text-slate-600">—</span>
                      )}
                    </td>

                    <td className="pr-2.5 text-slate-500">
                      {clickable && <ChevronRight className="h-4 w-4" />}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Paste / Update Holdings Modal */}
      {importOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-2xl rounded-2xl border border-slate-800 bg-[#0D1424] p-5 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div>
                <h3 className="text-base font-bold text-white">Update Portfolio Holdings</h3>
                <p className="text-xs text-slate-400">
                  Upload Zerodha Kite CSV or paste holdings — automatically refreshes Portfolio, Unified Signal, Committee, Shock Radar, CIO &amp; Risk metrics
                </p>
              </div>
              <button
                onClick={() => setImportOpen(false)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed border-slate-700 bg-slate-950/60 px-3.5 py-2.5 text-xs">
              <span className="text-slate-300">
                Upload Zerodha Kite <code className="text-emerald-300">holdings.csv</code> directly:
              </span>
              <label className="cursor-pointer rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1 font-semibold text-sky-300 hover:bg-sky-500/25">
                Choose CSV File
                <input
                  type="file"
                  accept=".csv,.tsv,.txt"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0]
                    if (!file) return
                    const reader = new FileReader()
                    reader.onload = () => setRawPaste(String(reader.result || ''))
                    reader.readAsText(file)
                  }}
                />
              </label>
            </div>

            <textarea
              rows={10}
              value={rawPaste}
              onChange={(e) => setRawPaste(e.target.value)}
              placeholder={'Instrument\tQty.\tAvg. cost\tLTP\tInvested\tCur. val\tP&L\tNet chg.\tDay chg.\nICICIBANK\t261\t1251.52\t1663\t...'}
              className="mt-3 w-full rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono-num text-xs text-slate-200 placeholder:text-slate-600 focus:border-sky-500/60 focus:outline-none"
            />

            {importError && <p className="mt-2 text-xs text-rose-400">{importError}</p>}

            <div className="mt-4 flex items-center justify-end gap-2">
              <button
                onClick={() => setImportOpen(false)}
                className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                onClick={handleImportSubmit}
                disabled={importing || !rawPaste.trim()}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2 text-xs font-bold text-slate-950 hover:bg-emerald-400 disabled:opacity-50"
              >
                {importing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                Save &amp; Re-Analyze
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
