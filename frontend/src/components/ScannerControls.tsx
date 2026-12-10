import { Play, Loader2, SlidersHorizontal, Search, Filter } from 'lucide-react'
import type { ScanJob, UniverseId } from '../types'

const UNIVERSES: { id: UniverseId; label: string; hint: string }[] = [
  { id: 'nifty50', label: 'NIFTY 50', hint: '~10s · Blue-Chips' },
  { id: 'nifty100', label: 'NIFTY 100', hint: '~18s · Large Caps' },
  { id: 'nifty200', label: 'NIFTY 200', hint: '~25s · Large + Mid' },
  { id: 'nifty500', label: 'NIFTY 500', hint: '~45s · Broad NSE' },
]

interface ScannerControlsProps {
  universe: UniverseId
  setUniverse: (u: UniverseId) => void
  minSwingPct: number
  setMinSwingPct: (v: number) => void
  minChartScore: number
  setMinChartScore: (v: number) => void
  minFundScore: number
  setMinFundScore: (v: number) => void
  setupFilter: string
  setSetupFilter: (v: string) => void
  sectorFilter: string
  setSectorFilter: (v: string) => void
  verdictFilter: string
  setVerdictFilter: (v: string) => void
  searchQuery: string
  setSearchQuery: (v: string) => void
  sectors: string[]
  isScanning: boolean
  activeJob: ScanJob | null
  onRunScan: () => void
}

export function ScannerControls({
  universe,
  setUniverse,
  minSwingPct,
  setMinSwingPct,
  minChartScore,
  setMinChartScore,
  minFundScore,
  setMinFundScore,
  setupFilter,
  setSetupFilter,
  sectorFilter,
  setSectorFilter,
  verdictFilter,
  setVerdictFilter,
  searchQuery,
  setSearchQuery,
  sectors,
  isScanning,
  activeJob,
  onRunScan,
}: ScannerControlsProps) {
  return (
    <section className="rounded-2xl border border-slate-800/90 bg-[#0C1220] p-4 sm:p-5 shadow-xl shadow-black/25">
      {/* Top Row: Universe + Run Scan CTA */}
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <SlidersHorizontal className="h-3.5 w-3.5 text-emerald-400" />
            NIFTY Index Universe
          </div>
          <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
            {UNIVERSES.map((u) => {
              const active = universe === u.id
              return (
                <button
                  key={u.id}
                  onClick={() => setUniverse(u.id)}
                  disabled={isScanning}
                  className={`flex flex-col items-start rounded-xl border px-3.5 py-2 text-left transition ${
                    active
                      ? 'border-emerald-500/60 bg-emerald-500/12 text-white shadow-sm shadow-emerald-950/60'
                      : 'border-slate-800 bg-slate-900/60 text-slate-300 hover:border-slate-700 hover:bg-slate-900'
                  } disabled:opacity-50`}
                >
                  <span className="text-xs font-bold tracking-wide">{u.label}</span>
                  <span className={`text-[10px] ${active ? 'text-emerald-300/90' : 'text-slate-500'}`}>
                    {u.hint}
                  </span>
                </button>
              )
            })}
          </div>
        </div>

        {/* Target Swing Slider + Run Scan Button */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="min-w-[190px] rounded-xl border border-slate-800 bg-slate-900/60 px-3.5 py-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-400">Min Swing Target</span>
              <span className="font-mono-num font-bold text-emerald-400">+{minSwingPct}%</span>
            </div>
            <input
              type="range"
              min={5}
              max={15}
              step={1}
              value={minSwingPct}
              onChange={(e) => setMinSwingPct(Number(e.target.value))}
              className="mt-1.5 h-1.5 w-full cursor-pointer accent-emerald-500"
            />
            <div className="mt-0.5 flex justify-between text-[10px] text-slate-500 font-mono-num">
              <span>5%</span>
              <span>10%</span>
              <span>15%</span>
            </div>
          </div>

          <button
            onClick={onRunScan}
            disabled={isScanning}
            className="inline-flex h-[62px] items-center justify-center gap-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 px-6 text-sm font-bold text-slate-950 shadow-lg shadow-emerald-950/50 transition hover:from-emerald-400 hover:to-teal-400 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-65"
          >
            {isScanning ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Scanning {universe.toUpperCase()}...
              </>
            ) : (
              <>
                <Play className="h-4 w-4 fill-current" />
                Run Live Scan
              </>
            )}
          </button>
        </div>
      </div>

      {/* Live Scan Progress Bar */}
      {isScanning && activeJob && (
        <div className="mt-4 rounded-xl border border-emerald-500/25 bg-emerald-950/20 p-3.5">
          <div className="mb-1.5 flex items-center justify-between text-xs">
            <span className="font-medium text-emerald-200">{activeJob.message}</span>
            <span className="font-mono-num font-bold text-emerald-400">{activeJob.percent}%</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full rounded-full bg-gradient-to-r from-emerald-500 via-teal-400 to-sky-400 transition-all duration-300"
              style={{ width: `${Math.max(4, activeJob.percent)}%` }}
            />
          </div>
        </div>
      )}

      {/* Instant Client-Side Filter Strip */}
      <div className="mt-4 flex flex-wrap items-center gap-2.5 border-t border-slate-800/80 pt-4">
        <div className="flex items-center gap-1.5 text-xs font-medium text-slate-400 mr-1">
          <Filter className="h-3.5 w-3.5" />
          Filter:
        </div>

        {/* Search */}
        <div className="relative flex-1 min-w-[180px] max-w-[260px]">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search symbol or company..."
            className="w-full rounded-lg border border-slate-800 bg-slate-900/80 py-1.5 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus:border-emerald-500/50 focus:outline-none"
          />
        </div>

        {/* Verdict */}
        <select
          value={verdictFilter}
          onChange={(e) => setVerdictFilter(e.target.value)}
          className="rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-xs text-slate-200 focus:border-emerald-500/50 focus:outline-none"
        >
          <option value="ALL">All Verdicts</option>
          <option value="Buy Next">Buy Next Only</option>
          <option value="Watchlist">Buy Next + Watchlist</option>
        </select>

        {/* Chart Setup Pattern */}
        <select
          value={setupFilter}
          onChange={(e) => setSetupFilter(e.target.value)}
          className="rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-xs text-slate-200 focus:border-emerald-500/50 focus:outline-none"
        >
          <option value="ALL">All Chart Patterns</option>
          <option value="Breakout Base">Breakout Base</option>
          <option value="Support Pullback">Support Pullback</option>
          <option value="Momentum Trend">Momentum Trend</option>
          <option value="Reversal Base">Reversal Base</option>
        </select>

        {/* Sector */}
        <select
          value={sectorFilter}
          onChange={(e) => setSectorFilter(e.target.value)}
          className="rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-xs text-slate-200 focus:border-emerald-500/50 focus:outline-none"
        >
          <option value="ALL">All Sectors</option>
          {sectors.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>

        {/* Min Chart Score */}
        <label className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1 text-xs text-slate-300">
          <span className="text-slate-400">Chart ≥</span>
          <input
            type="number"
            min={0}
            max={95}
            step={5}
            value={minChartScore}
            onChange={(e) => setMinChartScore(Number(e.target.value))}
            className="w-11 bg-transparent font-mono-num font-semibold text-sky-400 focus:outline-none"
          />
        </label>

        {/* Min Fundamental Score */}
        <label className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1 text-xs text-slate-300">
          <span className="text-slate-400">Quality ≥</span>
          <input
            type="number"
            min={0}
            max={95}
            step={5}
            value={minFundScore}
            onChange={(e) => setMinFundScore(Number(e.target.value))}
            className="w-11 bg-transparent font-mono-num font-semibold text-emerald-400 focus:outline-none"
          />
        </label>
      </div>
    </section>
  )
}
