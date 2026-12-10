import { useMemo, useState } from 'react'
import {
  Brain,
  CircleDot,
  ExternalLink,
  FileCheck2,
  Loader2,
  RefreshCw,
  Sparkles,
  TrendingDown,
  TrendingUp,
  Trophy,
  Users,
} from 'lucide-react'
import type { SmartMoneyJob, SmartMoneyStockItem, SmartMoneyVennData, VennRegionCode } from '../types'

interface VennSmartMoneyPanelProps {
  data: SmartMoneyVennData | null
  activeJob: SmartMoneyJob | null
  isRunning: boolean
  error: string | null
  selectedSymbol: string | null
  onRunAnalysis: (forceRefresh?: boolean) => void
  onSelectStock: (symbol: string) => void
}

type VennMode = 'catalyst' | 'strict'

const REGION_META: Record<
  VennRegionCode,
  { label: string; short: string; desc: string; badgeCls: string }
> = {
  ALL: {
    label: 'All Analyzed Stocks',
    short: 'All',
    desc: 'Every stock analyzed across Technical/AI, FII/Promoter Shareholding & Orders Won',
    badgeCls: 'border-slate-700 bg-slate-800 text-slate-200',
  },
  ABC: {
    label: 'All 3 Sweet Spot (Pick First)',
    short: 'ABC Sweet Spot',
    desc: 'Chart/AI Uptrend + FII/DII/Promoter Accumulation + Orders Won / Growth Catalyst',
    badgeCls: 'border-amber-400/60 bg-amber-500/20 text-amber-200',
  },
  AB: {
    label: 'Chart/AI + Smart Money',
    short: 'Chart + Smart Money',
    desc: 'Strong technical trend backed by rising FII / DII / Promoter stakes',
    badgeCls: 'border-teal-400/50 bg-teal-500/20 text-teal-200',
  },
  AC: {
    label: 'Chart/AI + Orders/Growth',
    short: 'Chart + Orders',
    desc: 'Technical breakout / reversal backed by fresh order wins or high growth',
    badgeCls: 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200',
  },
  BC: {
    label: 'Smart Money + Orders/Growth',
    short: 'Smart Money + Orders',
    desc: 'FII/Promoter accumulation + order wins (early watch before chart breakout)',
    badgeCls: 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200',
  },
  A: {
    label: 'Chart & AI Only',
    short: 'Chart Only',
    desc: 'Technical setup active; institutional holding flat & no recent order win',
    badgeCls: 'border-emerald-500/35 bg-emerald-950/40 text-emerald-300',
  },
  B: {
    label: 'Smart Money Only',
    short: 'Smart Money Only',
    desc: 'FII/DII/Promoter buying quietly; chart still consolidating',
    badgeCls: 'border-sky-500/35 bg-sky-950/40 text-sky-300',
  },
  C: {
    label: 'Orders / Growth Only',
    short: 'Orders Only',
    desc: 'Recent contract win or growth surge; waiting for chart + FII confirmation',
    badgeCls: 'border-orange-500/35 bg-orange-950/40 text-orange-300',
  },
  NONE: {
    label: 'Outside All 3 Circles',
    short: 'Outside',
    desc: 'Does not meet current threshold on any of the 3 circles',
    badgeCls: 'border-slate-700 bg-slate-900 text-slate-400',
  },
}

function fmtSigned(val: number): string {
  return `${val > 0 ? '+' : ''}${val.toFixed(2)}%`
}

export function VennSmartMoneyPanel({
  data,
  activeJob,
  isRunning,
  error,
  selectedSymbol,
  onRunAnalysis,
  onSelectStock,
}: VennSmartMoneyPanelProps) {
  const [vennMode, setVennMode] = useState<VennMode>('catalyst')
  const [activeRegion, setActiveRegion] = useState<VennRegionCode>('ABC')
  const [freshOnly, setFreshOnly] = useState<boolean>(false)
  const [ordersOnlyFilter, setOrdersOnlyFilter] = useState<boolean>(false)
  const [promoterUpOnly, setPromoterUpOnly] = useState<boolean>(false)
  const [fiiUpOnly, setFiiUpOnly] = useState<boolean>(false)
  const [mfFilter, setMfFilter] = useState<'all' | 'buying' | 'selling'>('all')

  const regionKey: 'venn_catalyst' | 'venn_strict' = vennMode === 'strict' ? 'venn_strict' : 'venn_catalyst'

  const baseItems = useMemo(() => {
    let list = data?.items ?? []
    if (freshOnly) list = list.filter((x) => !x.is_owned)
    if (ordersOnlyFilter) list = list.filter((x) => x.has_confirmed_order)
    if (promoterUpOnly) list = list.filter((x) => x.promoter_qoq_chg > 0)
    if (fiiUpOnly) list = list.filter((x) => x.fii_qoq_chg > 0)
    if (mfFilter === 'buying') list = list.filter((x) => (x.mf_qoq_chg ?? 0) > 0 || (x.mf_buying_count ?? 0) > (x.mf_selling_count ?? 0))
    if (mfFilter === 'selling') list = list.filter((x) => (x.mf_qoq_chg ?? 0) < 0 || (x.mf_selling_count ?? 0) > (x.mf_buying_count ?? 0))
    return list
  }, [data, freshOnly, ordersOnlyFilter, promoterUpOnly, fiiUpOnly, mfFilter])

  const counts = useMemo(() => {
    const c: Record<Exclude<VennRegionCode, 'ALL'>, number> = {
      ABC: 0,
      AB: 0,
      AC: 0,
      BC: 0,
      A: 0,
      B: 0,
      C: 0,
      NONE: 0,
    }
    for (const it of baseItems) {
      c[it[regionKey]] += 1
    }
    return c
  }, [baseItems, regionKey])

  // Auto-fallback display if ABC is empty in strict mode when user hasn't clicked elsewhere
  const effectiveRegion: VennRegionCode =
    activeRegion === 'ABC' && counts.ABC === 0 && baseItems.length > 0 ? 'ALL' : activeRegion

  const filteredItems = useMemo(() => {
    const list =
      effectiveRegion === 'ALL' ? baseItems : baseItems.filter((it) => it[regionKey] === effectiveRegion)
    return [...list].sort((a, b) => {
      const aSweet = a[regionKey] === 'ABC' ? 1 : 0
      const bSweet = b[regionKey] === 'ABC' ? 1 : 0
      if (bSweet !== aSweet) return bSweet - aSweet
      return b.ml_alpha_prob_pct - a.ml_alpha_prob_pct || b.smart_money_score - a.smart_money_score
    })
  }, [baseItems, effectiveRegion, regionKey])

  const sweetSpotTickers = useMemo(() => {
    return baseItems
      .filter((it) => it[regionKey] === 'ABC')
      .sort((a, b) => b.ml_alpha_prob_pct - a.ml_alpha_prob_pct)
      .slice(0, 6)
  }, [baseItems, regionKey])

  const topPick: SmartMoneyStockItem | null = filteredItems[0] ?? null
  const ml = data?.ml_report

  const renderSvgBadge = (
    code: Exclude<VennRegionCode, 'ALL' | 'NONE'>,
    cx: number,
    cy: number,
    subLabel: string,
    isCenter = false
  ) => {
    const active = effectiveRegion === code
    const cnt = counts[code]
    return (
      <g
        key={code}
        onClick={() => setActiveRegion(active ? 'ALL' : code)}
        className="cursor-pointer transition-opacity hover:opacity-100"
        style={{ opacity: active || effectiveRegion === 'ALL' ? 1 : 0.62 }}
      >
        <circle
          cx={cx}
          cy={cy}
          r={isCenter ? 32 : 22}
          fill={isCenter ? (active ? '#f59e0b' : '#b45309') : active ? '#1e293b' : '#0f172a'}
          fillOpacity={isCenter ? (active ? 0.92 : 0.8) : 0.88}
          stroke={isCenter ? '#fde68a' : active ? '#38bdf8' : '#475569'}
          strokeWidth={active ? 2.5 : 1.4}
        />
        <text
          x={cx}
          y={cy - (isCenter ? 3 : 2)}
          textAnchor="middle"
          fill="#ffffff"
          fontSize={isCenter ? '18' : '14'}
          fontWeight="800"
          className="font-mono-num select-none"
        >
          {cnt}
        </text>
        <text
          x={cx}
          y={cy + (isCenter ? 12 : 10)}
          textAnchor="middle"
          fill={isCenter ? '#fef3c7' : '#cbd5e1'}
          fontSize={isCenter ? '8.5' : '7.5'}
          fontWeight="700"
          className="select-none uppercase tracking-wider"
        >
          {subLabel}
        </text>
      </g>
    )
  }

  return (
    <section
      id="venn-smart-money-section"
      className="space-y-5 rounded-2xl border border-amber-500/25 bg-gradient-to-b from-[#111629] via-[#0C1220] to-[#0A0F1C] p-4 sm:p-5 shadow-xl shadow-black/35"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-amber-400/40 bg-amber-500/15">
            <CircleDot className="h-5 w-5 text-amber-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-extrabold text-white sm:text-lg">
                Smart Money, Orders Won &amp; Venn-ML Picker
              </h2>
              {data && (
                <span className="rounded-full border border-amber-400/35 bg-amber-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-amber-200">
                  {data.total_analyzed} Stocks · {data.total_order_winners_found} Live Order Winners
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Combines NSE Official Order Filings, ₹ Cr Order-Win RSS, Mutual Fund AMC Buying/Selling, Quarterly FII /
              Promoter Holding Δ &amp; Walk-Forward ML into an interactive 3-circle Venn picker.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => onRunAnalysis(false)}
            disabled={isRunning}
            className="inline-flex items-center gap-2 rounded-xl border border-amber-400/45 bg-amber-500/20 px-4 py-2 text-xs font-bold text-amber-100 transition hover:bg-amber-500/30 disabled:opacity-55"
          >
            {isRunning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
            {isRunning ? `Running (${activeJob?.percent ?? 10}%)...` : data ? 'Refresh Orders & ML' : 'Run Venn + Smart Money ML'}
          </button>
        </div>
      </div>

      {/* Progress Bar when running */}
      {isRunning && activeJob && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-950/20 p-3.5">
          <div className="flex items-center justify-between text-xs font-semibold text-amber-200">
            <span>{activeJob.message}</span>
            <span className="font-mono-num">{activeJob.percent}%</span>
          </div>
          <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full rounded-full bg-gradient-to-r from-emerald-400 via-cyan-400 to-amber-400 transition-all duration-300"
              style={{ width: `${Math.max(8, activeJob.percent)}%` }}
            />
          </div>
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-rose-500/35 bg-rose-950/25 px-4 py-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      {!data && !isRunning ? (
        <div className="rounded-xl border border-dashed border-slate-700 bg-slate-950/50 py-12 text-center">
          <p className="text-sm font-semibold text-slate-200">
            Scan live NSE Order Wins, Quarterly FII/DII/Promoter Stake Changes &amp; Train Smart-Money ML
          </p>
          <p className="mt-1 text-xs text-slate-400">
            Takes ~15–25s on first run (then cached in SQLite for instant reload).
          </p>
          <button
            onClick={() => onRunAnalysis(false)}
            className="mt-4 inline-flex items-center gap-2 rounded-xl bg-amber-500 px-5 py-2.5 text-xs font-extrabold text-slate-950 transition hover:bg-amber-400"
          >
            <Sparkles className="h-4 w-4" />
            Build Venn Diagram &amp; Run Smart-Money ML
          </button>
        </div>
      ) : data ? (
        <>
          {/* Mode & Filter Bar */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/90 bg-slate-950/65 px-3.5 py-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-[11px] font-semibold text-slate-400">Circle 3 Mode:</span>
              <button
                onClick={() => {
                  setVennMode('catalyst')
                  setActiveRegion('ABC')
                }}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-bold transition ${
                  vennMode === 'catalyst'
                    ? 'border border-amber-400/45 bg-amber-500/20 text-amber-200'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Orders Won + High Growth ({data.venn_counts_catalyst.ABC} in Sweet Spot)
              </button>
              <button
                onClick={() => {
                  setVennMode('strict')
                  setActiveRegion('ABC')
                }}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-bold transition ${
                  vennMode === 'strict'
                    ? 'border border-orange-400/45 bg-orange-500/20 text-orange-200'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                Strict Confirmed Order Wins Only ({data.venn_counts_strict.ABC} in Sweet Spot)
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-300">
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={freshOnly}
                  onChange={(e) => setFreshOnly(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-emerald-500"
                />
                Fresh only
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={ordersOnlyFilter}
                  onChange={(e) => setOrdersOnlyFilter(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-orange-500"
                />
                Order win only
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={fiiUpOnly}
                  onChange={(e) => setFiiUpOnly(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-cyan-500"
                />
                FII ↑ QoQ
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={promoterUpOnly}
                  onChange={(e) => setPromoterUpOnly(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-amber-500"
                />
                Promoter ↑ QoQ
              </label>
              <div className="inline-flex rounded-lg border border-slate-800 bg-slate-900 p-0.5">
                {(
                  [
                    ['all', 'All MFs'],
                    ['buying', 'MF ↑ Buying'],
                    ['selling', 'MF ↓ Selling'],
                  ] as const
                ).map(([k, lbl]) => (
                  <button
                    key={k}
                    onClick={() => setMfFilter(k)}
                    className={`rounded-md px-2 py-0.5 text-[10px] font-bold transition ${
                      mfFilter === k
                        ? k === 'buying'
                          ? 'bg-emerald-500/25 text-emerald-200'
                          : k === 'selling'
                            ? 'bg-rose-500/25 text-rose-200'
                            : 'bg-slate-700 text-white'
                        : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* MAIN 2-COLUMN HERO: INTERACTIVE SVG VENN + ML BEST PICK & FEATURE IMPORTANCE */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* LEFT: Interactive 3-Circle SVG Venn Diagram */}
            <div className="flex flex-col justify-between rounded-xl border border-slate-800 bg-[#080D1A] p-4 lg:col-span-6">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-white">Interactive 3-Circle Pick Venn Diagram</h3>
                  <p className="text-[11px] text-slate-400">
                    Click any circle or overlap to filter stocks. Center = highest confluence.
                  </p>
                </div>
                <button
                  onClick={() => setActiveRegion('ALL')}
                  className={`rounded-lg border px-2.5 py-1 text-[11px] font-bold transition ${
                    effectiveRegion === 'ALL'
                      ? 'border-sky-400/50 bg-sky-500/20 text-sky-200'
                      : 'border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-500'
                  }`}
                >
                  Show All ({baseItems.length})
                </button>
              </div>

              {/* SVG Canvas */}
              <div className="my-2 flex justify-center">
                <svg viewBox="0 0 460 355" className="h-auto w-full max-w-[460px]">
                  <defs>
                    <radialGradient id="gradA" cx="40%" cy="40%" r="65%">
                      <stop offset="0%" stopColor="#10b981" stopOpacity="0.34" />
                      <stop offset="100%" stopColor="#065f46" stopOpacity="0.12" />
                    </radialGradient>
                    <radialGradient id="gradB" cx="60%" cy="40%" r="65%">
                      <stop offset="0%" stopColor="#06b6d4" stopOpacity="0.34" />
                      <stop offset="100%" stopColor="#155e75" stopOpacity="0.12" />
                    </radialGradient>
                    <radialGradient id="gradC" cx="50%" cy="65%" r="65%">
                      <stop offset="0%" stopColor="#f59e0b" stopOpacity="0.34" />
                      <stop offset="100%" stopColor="#92400e" stopOpacity="0.12" />
                    </radialGradient>
                  </defs>

                  {/* Circle A: Technical + AI */}
                  <circle
                    cx="175"
                    cy="135"
                    r="108"
                    fill="url(#gradA)"
                    stroke="#34d399"
                    strokeWidth={effectiveRegion.includes('A') ? 2.5 : 1.5}
                    strokeOpacity="0.75"
                  />
                  {/* Circle B: Smart Money (FII / DII / Promoter) */}
                  <circle
                    cx="285"
                    cy="135"
                    r="108"
                    fill="url(#gradB)"
                    stroke="#22d3ee"
                    strokeWidth={effectiveRegion.includes('B') ? 2.5 : 1.5}
                    strokeOpacity="0.75"
                  />
                  {/* Circle C: Orders Won & Growth */}
                  <circle
                    cx="230"
                    cy="226"
                    r="108"
                    fill="url(#gradC)"
                    stroke="#fbbf24"
                    strokeWidth={effectiveRegion.includes('C') ? 2.5 : 1.5}
                    strokeOpacity="0.75"
                  />

                  {/* Circle Titles */}
                  <text x="86" y="20" fill="#6ee7b7" fontSize="11" fontWeight="800" className="uppercase">
                    A · Chart + AI Edge
                  </text>
                  <text x="270" y="20" fill="#67e8f9" fontSize="11" fontWeight="800" className="uppercase">
                    B · FII / MF / Promoter ↑
                  </text>
                  <text x="230" y="348" textAnchor="middle" fill="#fcd34d" fontSize="11" fontWeight="800" className="uppercase">
                    {vennMode === 'strict' ? 'C · Confirmed Orders Won' : 'C · Orders Won + Growth'}
                  </text>

                  {/* Clickable Region Count Badges */}
                  {renderSvgBadge('A', 124, 112, 'A Only')}
                  {renderSvgBadge('B', 336, 112, 'B Only')}
                  {renderSvgBadge('C', 230, 286, 'C Only')}
                  {renderSvgBadge('AB', 230, 96, 'A+B')}
                  {renderSvgBadge('AC', 168, 210, 'A+C')}
                  {renderSvgBadge('BC', 292, 210, 'B+C')}
                  {renderSvgBadge('ABC', 230, 168, 'PICK', true)}
                </svg>
              </div>

              {/* Sweet Spot Live Tickers Strip */}
              <div className="rounded-lg border border-amber-500/25 bg-amber-950/15 p-2.5">
                <div className="mb-1.5 flex items-center justify-between text-[11px]">
                  <span className="font-bold text-amber-200">
                    ★ Center Sweet Spot ({counts.ABC} stocks hitting all 3 circles)
                  </span>
                  <span className="text-[10px] text-slate-400">Click ticker to open chart &amp; CFA</span>
                </div>
                {sweetSpotTickers.length === 0 ? (
                  <p className="text-[11px] text-slate-400">
                    No stocks overlap all 3 in Strict Order-Win mode with current filters — click{' '}
                    <strong className="text-cyan-300">A+B</strong>, <strong className="text-emerald-300">A+C</strong>, or
                    switch to <strong className="text-amber-200">Orders + High Growth</strong>.
                  </p>
                ) : (
                  <div className="flex flex-wrap gap-1.5">
                    {sweetSpotTickers.map((st) => (
                      <button
                        key={st.symbol}
                        onClick={() => onSelectStock(st.symbol)}
                        className="inline-flex items-center gap-1.5 rounded-md border border-amber-400/40 bg-amber-500/15 px-2 py-1 text-[11px] font-bold text-amber-100 transition hover:bg-amber-500/30"
                      >
                        <span>{st.symbol}</span>
                        <span className="font-mono-num text-[10px] text-emerald-300">
                          {st.ml_alpha_prob_pct.toFixed(0)}% ML
                        </span>
                        {st.has_confirmed_order && (
                          <span className="rounded bg-orange-500/30 px-1 text-[9px] text-orange-200">ORDER</span>
                        )}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* RIGHT: ML Best Pick Card + Walk-Forward Smart-Money ML Report */}
            <div className="flex flex-col gap-3 lg:col-span-6">
              {/* ML #1 Winner Card */}
              {topPick && (
                <div className="rounded-xl border border-emerald-500/35 bg-gradient-to-br from-emerald-950/30 via-[#0E1629] to-[#0B101D] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Trophy className="h-4 w-4 text-amber-300" />
                      <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-300">
                        #1 Venn-ML Recommended Pick ({REGION_META[effectiveRegion].short})
                      </span>
                    </div>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${REGION_META[topPick[regionKey]].badgeCls}`}>
                      Zone: {topPick[regionKey]}
                    </span>
                  </div>

                  <div className="mt-2.5 flex flex-wrap items-end justify-between gap-3">
                    <div>
                      <button
                        onClick={() => onSelectStock(topPick.symbol)}
                        className="text-left text-xl font-extrabold text-white hover:text-emerald-300"
                      >
                        {topPick.symbol}
                        <span className="ml-2 text-xs font-medium text-slate-400">{topPick.company_name}</span>
                      </button>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-300">
                        <span>{topPick.sector}</span>
                        <span>·</span>
                        <span className="font-mono-num font-bold text-white">
                          {topPick.price > 0 ? `₹${topPick.price.toLocaleString('en-IN')}` : '—'}
                        </span>
                        <span>·</span>
                        <span className="text-emerald-300">{topPick.setup_type}</span>
                        {topPick.is_owned && (
                          <span className="rounded border border-sky-400/40 bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-bold text-sky-300">
                            Owned
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="text-right font-mono-num">
                      <div className="text-[10px] uppercase text-slate-400">ML Alpha Prob</div>
                      <div className="text-2xl font-extrabold text-emerald-400">
                        {topPick.ml_alpha_prob_pct.toFixed(1)}%
                      </div>
                      <div className="text-[11px] font-semibold text-cyan-300">
                        {topPick.ml_edge_pct >= 0 ? '+' : ''}
                        {topPick.ml_edge_pct.toFixed(1)}% vs base
                      </div>
                    </div>
                  </div>

                  {/* Quick Ownership + Order Strip */}
                  <div className="mt-3 grid grid-cols-2 gap-2 font-mono-num text-[11px] sm:grid-cols-4">
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                      <div className="font-sans text-[10px] text-slate-400">FII QoQ Δ</div>
                      <div className={`font-bold ${topPick.fii_qoq_chg > 0 ? 'text-emerald-400' : topPick.fii_qoq_chg < 0 ? 'text-rose-400' : 'text-slate-300'}`}>
                        {fmtSigned(topPick.fii_qoq_chg)}
                      </div>
                      <div className="text-[9px] text-slate-500">Now {topPick.fii_pct.toFixed(1)}%</div>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                      <div className="font-sans text-[10px] text-slate-400">DII QoQ Δ</div>
                      <div className={`font-bold ${topPick.dii_qoq_chg > 0 ? 'text-emerald-400' : topPick.dii_qoq_chg < 0 ? 'text-rose-400' : 'text-slate-300'}`}>
                        {fmtSigned(topPick.dii_qoq_chg)}
                      </div>
                      <div className="text-[9px] text-slate-500">Now {topPick.dii_pct.toFixed(1)}%</div>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                      <div className="font-sans text-[10px] text-slate-400">Promoter Δ</div>
                      <div className={`font-bold ${topPick.promoter_qoq_chg > 0 ? 'text-amber-300' : topPick.promoter_qoq_chg < 0 ? 'text-rose-400' : 'text-slate-300'}`}>
                        {fmtSigned(topPick.promoter_qoq_chg)}
                      </div>
                      <div className="text-[9px] text-slate-500">Now {topPick.promoter_pct.toFixed(1)}%</div>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                      <div className="font-sans text-[10px] text-slate-400">Orders Won</div>
                      <div className="font-bold text-orange-300">
                        {topPick.order_count > 0
                          ? topPick.total_order_cr > 0
                            ? `₹${topPick.total_order_cr.toLocaleString('en-IN')} Cr`
                            : `${topPick.order_count} NSE Filing`
                          : topPick.rev_growth_pct !== null
                            ? `Rev +${topPick.rev_growth_pct.toFixed(0)}%`
                            : 'None'}
                      </div>
                      <div className="text-[9px] text-slate-500">
                        {topPick.order_to_mcap_pct !== null ? `${topPick.order_to_mcap_pct}% of MCap` : topPick.smart_money_signal}
                      </div>
                    </div>
                  </div>

                  <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap gap-1.5">
                      {topPick.reasons.map((r) => (
                        <span key={r} className="rounded bg-slate-900 px-2 py-0.5 text-[10px] font-medium text-slate-200">
                          {r}
                        </span>
                      ))}
                    </div>
                    <button
                      onClick={() => onSelectStock(topPick.symbol)}
                      className="rounded-lg border border-emerald-400/45 bg-emerald-500/20 px-3 py-1 text-[11px] font-bold text-emerald-200 hover:bg-emerald-500/30"
                    >
                      Inspect Chart &amp; CFA →
                    </button>
                  </div>
                </div>
              )}

              {/* Walk-Forward Smart-Money ML Validation & Learned Feature Importances */}
              {ml && ml.samples_trained > 0 && (
                <div className="flex-1 rounded-xl border border-violet-500/25 bg-[#0A1020] p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Brain className="h-4 w-4 text-violet-400" />
                      <h3 className="text-xs font-bold uppercase tracking-wider text-violet-200">
                        Walk-Forward Smart-Money ML Validation ({ml.horizon_label})
                      </h3>
                    </div>
                    <span className="font-mono-num text-[10px] text-slate-400">
                      {ml.samples_trained} Qtr Samples · {ml.oos_samples} Out-of-Sample
                    </span>
                  </div>

                  <div className="mt-2.5 grid grid-cols-3 gap-2 font-mono-num">
                    <div className="rounded-lg border border-slate-800 bg-slate-950/65 p-2">
                      <div className="font-sans text-[10px] text-slate-400">OOS ROC-AUC</div>
                      <div className="text-sm font-extrabold text-violet-300">{ml.oos_roc_auc.toFixed(3)}</div>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-slate-950/65 p-2">
                      <div className="font-sans text-[10px] text-slate-400">Top-25% Hit Rate</div>
                      <div className="text-sm font-extrabold text-emerald-400">
                        {ml.top_quartile_hit_rate_pct}%
                        <span className="ml-1 text-[10px] font-normal text-slate-400">vs {ml.base_rate_pct}%</span>
                      </div>
                    </div>
                    <div className="rounded-lg border border-slate-800 bg-slate-950/65 p-2">
                      <div className="font-sans text-[10px] text-slate-400">Top-25% Avg 30D</div>
                      <div className={`text-sm font-extrabold ${ml.top_quartile_avg_30d_ret_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {ml.top_quartile_avg_30d_ret_pct >= 0 ? '+' : ''}
                        {ml.top_quartile_avg_30d_ret_pct}%
                      </div>
                    </div>
                  </div>

                  {/* Feature Importance Bars */}
                  <div className="mt-3 space-y-1.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                      What the ML Model Learned Drives Forward Alpha (Top Factors)
                    </div>
                    {ml.feature_importance.slice(0, 6).map((fi) => (
                      <div key={fi.feature} className="flex items-center gap-2 text-[11px]">
                        <span className="w-44 shrink-0 truncate text-slate-300">{fi.label}</span>
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-800">
                          <div
                            className={`h-full rounded-full ${fi.direction === 'positive' ? 'bg-emerald-400' : 'bg-rose-400'}`}
                            style={{ width: `${Math.min(100, fi.importance_pct * 3.5)}%` }}
                          />
                        </div>
                        <span className="w-14 shrink-0 text-right font-mono-num text-[10px] font-bold text-slate-200">
                          {fi.importance_pct}% {fi.direction === 'positive' ? '↑' : '↓'}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* MUTUAL FUND HOUSES: WHAT MFs ARE INCREASING vs DECREASING */}
          {((data.mf_top_increasing?.length ?? 0) > 0 || (data.mf_top_decreasing?.length ?? 0) > 0) && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {/* MFs Increasing */}
              <div className="rounded-xl border border-emerald-500/25 bg-emerald-950/12 p-3.5">
                <div className="mb-2.5 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <TrendingUp className="h-4 w-4 text-emerald-400" />
                    <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-200">
                      Mutual Funds Increasing Stakes (Top AMC Buying)
                    </h3>
                  </div>
                  <span className="text-[10px] text-slate-400">SEBI Qtr AMC Disclosures</span>
                </div>
                <div className="space-y-2">
                  {(data.mf_top_increasing ?? []).slice(0, 6).map((st) => (
                    <button
                      key={st.symbol}
                      onClick={() => onSelectStock(st.symbol)}
                      className="flex w-full items-start justify-between gap-3 rounded-lg border border-slate-800/90 bg-slate-950/75 px-3 py-2 text-left transition hover:border-emerald-400/45"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-xs font-extrabold text-white">{st.symbol}</span>
                          <span className={`rounded border px-1.5 py-0.5 font-mono-num text-[9px] font-bold ${REGION_META[st[regionKey]].badgeCls}`}>
                            {st[regionKey]}
                          </span>
                          {st.is_owned && (
                            <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[9px] font-bold text-sky-300">
                              Owned
                            </span>
                          )}
                          <span className="text-[10px] text-slate-400">
                            {st.mf_buying_count} AMCs ↑{st.mf_selling_count > 0 ? ` · ${st.mf_selling_count} ↓` : ''}
                          </span>
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1">
                          {(st.mf_increasing ?? []).slice(0, 3).map((mv) => (
                            <span
                              key={mv.fund}
                              className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono-num text-[10px] text-emerald-200"
                            >
                              {mv.fund} +{mv.chg.toFixed(2)}%{mv.is_new ? ' NEW' : ''}
                            </span>
                          ))}
                        </div>
                      </div>
                      <div className="shrink-0 text-right font-mono-num">
                        <div className="text-xs font-extrabold text-emerald-400">
                          {fmtSigned(st.mf_qoq_chg ?? 0)}
                        </div>
                        <div className="text-[10px] text-slate-400">MF {(st.mf_pct ?? 0).toFixed(1)}%</div>
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              {/* MFs Decreasing */}
              <div className="rounded-xl border border-rose-500/25 bg-rose-950/12 p-3.5">
                <div className="mb-2.5 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <TrendingDown className="h-4 w-4 text-rose-400" />
                    <h3 className="text-xs font-bold uppercase tracking-wider text-rose-200">
                      Mutual Funds Decreasing / Exiting Stakes (Watch-Out)
                    </h3>
                  </div>
                  <span className="text-[10px] text-slate-400">Flags Owned Stocks ↓</span>
                </div>
                <div className="space-y-2">
                  {(data.mf_top_decreasing ?? []).slice(0, 6).map((st) => (
                    <button
                      key={st.symbol}
                      onClick={() => onSelectStock(st.symbol)}
                      className="flex w-full items-start justify-between gap-3 rounded-lg border border-slate-800/90 bg-slate-950/75 px-3 py-2 text-left transition hover:border-rose-400/45"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-xs font-extrabold text-white">{st.symbol}</span>
                          {st.is_owned && (
                            <span className="rounded border border-rose-400/50 bg-rose-500/20 px-1.5 py-0.5 text-[9px] font-bold text-rose-200">
                              YOU OWN THIS
                            </span>
                          )}
                          <span className="text-[10px] text-slate-400">
                            {st.mf_selling_count} AMCs ↓{st.mf_buying_count > 0 ? ` · ${st.mf_buying_count} ↑` : ''}
                          </span>
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1">
                          {(st.mf_decreasing ?? []).slice(0, 3).map((mv) => (
                            <span
                              key={mv.fund}
                              className="rounded bg-rose-500/15 px-1.5 py-0.5 font-mono-num text-[10px] text-rose-200"
                            >
                              {mv.fund} {mv.chg.toFixed(2)}%{mv.is_exit ? ' EXIT' : ''}
                            </span>
                          ))}
                        </div>
                      </div>
                      <div className="shrink-0 text-right font-mono-num">
                        <div className="text-xs font-extrabold text-rose-400">
                          {fmtSigned(st.mf_qoq_chg ?? 0)}
                        </div>
                        <div className="text-[10px] text-slate-400">MF {(st.mf_pct ?? 0).toFixed(1)}%</div>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* RECENT LIVE ORDERS WON FEED (NSE FILINGS + ₹ Cr RSS) */}
          {data.recent_orders.length > 0 && (
            <div className="rounded-xl border border-orange-500/25 bg-orange-950/10 p-3.5">
              <div className="mb-2.5 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <FileCheck2 className="h-4 w-4 text-orange-300" />
                  <h3 className="text-xs font-bold uppercase tracking-wider text-orange-200">
                    Recent Live Orders &amp; Contract Wins (NSE Filings + Indian Market RSS)
                  </h3>
                </div>
                <span className="text-[10px] text-slate-400">Click ticker to analyze · link opens source</span>
              </div>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-3">
                {data.recent_orders.slice(0, 9).map((ord, idx) => (
                  <div
                    key={`${ord.symbol}-${idx}`}
                    className="flex items-start justify-between gap-2 rounded-lg border border-slate-800/90 bg-slate-950/75 p-2.5 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button
                          onClick={() => onSelectStock(ord.symbol)}
                          className="font-extrabold text-white hover:text-amber-300"
                        >
                          {ord.symbol}
                        </button>
                        {ord.is_nse_filing && (
                          <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[9px] font-bold text-emerald-300">
                            NSE Filing
                          </span>
                        )}
                        {ord.value_cr && (
                          <span className="rounded bg-orange-500/20 px-1.5 py-0.5 font-mono-num text-[10px] font-bold text-orange-200">
                            ₹{ord.value_cr.toLocaleString('en-IN')} Cr
                          </span>
                        )}
                      </div>
                      <p className="mt-1 line-clamp-2 text-[11px] text-slate-300">{ord.title}</p>
                      <div className="mt-1 text-[10px] text-slate-500">
                        {ord.source} · {ord.date}
                      </div>
                    </div>
                    {ord.url && (
                      <a
                        href={ord.url}
                        target="_blank"
                        rel="noreferrer"
                        className="shrink-0 rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* REGION FILTER PILLS + INTERACTIVE TABLE */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {(['ABC', 'AB', 'AC', 'BC', 'A', 'B', 'C', 'ALL'] as VennRegionCode[]).map((code) => {
                  const cnt = code === 'ALL' ? baseItems.length : counts[code as Exclude<VennRegionCode, 'ALL'>]
                  const active = effectiveRegion === code
                  return (
                    <button
                      key={code}
                      onClick={() => setActiveRegion(code)}
                      className={`rounded-lg border px-2.5 py-1 text-[11px] font-bold transition ${
                        active
                          ? REGION_META[code].badgeCls
                          : 'border-slate-800 bg-slate-900/60 text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {REGION_META[code].short} ({cnt})
                    </button>
                  )
                })}
              </div>
              <span className="text-[11px] text-slate-400">{REGION_META[effectiveRegion].desc}</span>
            </div>

            <div className="overflow-x-auto rounded-xl border border-slate-800/90 bg-[#080D1A]">
              <table className="w-full min-w-[980px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 bg-slate-900/80 text-[10px] uppercase tracking-wider text-slate-400">
                    <th className="px-3 py-2.5">Stock &amp; Venn Zone</th>
                    <th className="px-3 py-2.5 text-right">ML Alpha Prob</th>
                    <th className="px-3 py-2.5">Orders Won / Catalyst</th>
                    <th className="px-3 py-2.5 text-right">FII QoQ Δ</th>
                    <th className="px-3 py-2.5 text-right">MF QoQ Δ (AMCs)</th>
                    <th className="px-3 py-2.5 text-right">Promoter Δ</th>
                    <th className="px-3 py-2.5 text-right">Public Δ</th>
                    <th className="px-3 py-2.5">Smart Money Signal</th>
                    <th className="px-3 py-2.5 text-right">Chart / R:R</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {filteredItems.length === 0 ? (
                    <tr>
                      <td colSpan={9} className="px-4 py-8 text-center text-xs text-slate-400">
                        No stocks match this Venn region and checkbox combination. Click <strong>All</strong> or relax a filter.
                      </td>
                    </tr>
                  ) : (
                    filteredItems.map((it) => {
                      const zone = it[regionKey]
                      const isSel = selectedSymbol === it.symbol
                      return (
                        <tr
                          key={it.symbol}
                          onClick={() => onSelectStock(it.symbol)}
                          className={`cursor-pointer transition hover:bg-slate-800/50 ${
                            isSel ? 'bg-amber-500/10' : ''
                          }`}
                        >
                          <td className="px-3 py-2.5">
                            <div className="flex items-center gap-2">
                              <span className="font-extrabold text-white">{it.symbol}</span>
                              <span className={`rounded border px-1.5 py-0.5 font-mono-num text-[9px] font-bold ${REGION_META[zone].badgeCls}`}>
                                {zone}
                              </span>
                              {it.is_owned && (
                                <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[9px] font-bold text-sky-300">
                                  Owned
                                </span>
                              )}
                            </div>
                            <div className="mt-0.5 truncate text-[10px] text-slate-400 max-w-[210px]">
                              {it.sector} · {it.latest_quarter}
                            </div>
                          </td>

                          <td className="px-3 py-2.5 text-right font-mono-num">
                            <div
                              className={`text-sm font-extrabold ${
                                it.ml_alpha_prob_pct >= 55
                                  ? 'text-emerald-400'
                                  : it.ml_alpha_prob_pct >= 46
                                    ? 'text-cyan-300'
                                    : 'text-slate-300'
                              }`}
                            >
                              {it.ml_alpha_prob_pct.toFixed(1)}%
                            </div>
                            <div className="text-[10px] text-slate-400">
                              {it.ml_edge_pct >= 0 ? '+' : ''}
                              {it.ml_edge_pct.toFixed(1)}% edge
                            </div>
                          </td>

                          <td className="px-3 py-2.5">
                            {it.has_confirmed_order ? (
                              <div>
                                <span className="inline-flex items-center gap-1 rounded bg-orange-500/20 px-1.5 py-0.5 font-mono-num text-[10px] font-bold text-orange-200">
                                  {it.order_count} Win{it.order_count > 1 ? 's' : ''}
                                  {it.total_order_cr > 0 ? ` · ₹${it.total_order_cr.toLocaleString('en-IN')} Cr` : ''}
                                </span>
                                <div className="mt-0.5 text-[10px] text-slate-400">
                                  {it.has_nse_filing ? 'NSE Official Filing' : 'Order News'}
                                  {it.order_to_mcap_pct !== null ? ` · ${it.order_to_mcap_pct}% MCap` : ''}
                                </div>
                              </div>
                            ) : it.in_orders_growth ? (
                              <div>
                                <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                                  <TrendingUp className="h-3 w-3" /> Rev +{it.rev_growth_pct?.toFixed(0) ?? '—'}%
                                </span>
                                <div className="mt-0.5 text-[10px] text-slate-500">Growth catalyst</div>
                              </div>
                            ) : (
                              <span className="text-[11px] text-slate-500">—</span>
                            )}
                          </td>

                          <td className="px-3 py-2.5 text-right font-mono-num">
                            <div className={`font-bold ${it.fii_qoq_chg > 0 ? 'text-emerald-400' : it.fii_qoq_chg < 0 ? 'text-rose-400' : 'text-slate-400'}`}>
                              {fmtSigned(it.fii_qoq_chg)}
                            </div>
                            <div className="text-[10px] text-slate-500">{it.fii_pct.toFixed(1)}%</div>
                          </td>

                          <td className="px-3 py-2.5 text-right font-mono-num">
                            <div
                              className={`font-bold ${
                                (it.mf_qoq_chg ?? 0) > 0
                                  ? 'text-emerald-400'
                                  : (it.mf_qoq_chg ?? 0) < 0
                                    ? 'text-rose-400'
                                    : 'text-slate-400'
                              }`}
                            >
                              {fmtSigned(it.mf_qoq_chg ?? 0)}
                            </div>
                            <div className="text-[10px] text-slate-400">
                              {(it.mf_buying_count ?? 0) > 0 || (it.mf_selling_count ?? 0) > 0
                                ? `${it.mf_buying_count}↑ / ${it.mf_selling_count}↓ (${(it.mf_pct ?? 0).toFixed(1)}%)`
                                : `DII ${fmtSigned(it.dii_qoq_chg)}`}
                            </div>
                          </td>

                          <td className="px-3 py-2.5 text-right font-mono-num">
                            <div className={`font-bold ${it.promoter_qoq_chg > 0 ? 'text-amber-300' : it.promoter_qoq_chg < 0 ? 'text-rose-400' : 'text-slate-400'}`}>
                              {fmtSigned(it.promoter_qoq_chg)}
                            </div>
                            <div className="text-[10px] text-slate-500">{it.promoter_pct.toFixed(1)}%</div>
                          </td>

                          <td className="px-3 py-2.5 text-right font-mono-num">
                            <div className={`font-bold ${it.public_qoq_chg < 0 ? 'text-cyan-300' : it.public_qoq_chg > 0.3 ? 'text-amber-300' : 'text-slate-400'}`}>
                              {fmtSigned(it.public_qoq_chg)}
                            </div>
                            <div className="text-[10px] text-slate-500">{it.public_pct.toFixed(1)}%</div>
                          </td>

                          <td className="px-3 py-2.5">
                            <div className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-200">
                              <Users className="h-3 w-3 text-cyan-400" />
                              {it.smart_money_signal}
                            </div>
                            <div className="mt-0.5 font-mono-num text-[10px] text-slate-500">
                              SM Score {it.smart_money_score.toFixed(0)}/100
                            </div>
                          </td>

                          <td className="px-3 py-2.5 text-right font-mono-num">
                            <div className="font-bold text-white">
                              {it.chart_score.toFixed(0)} · {it.risk_reward > 0 ? `1:${it.risk_reward.toFixed(1)}` : '—'}
                            </div>
                            <div className="text-[10px] text-slate-400">{it.setup_type}</div>
                          </td>
                        </tr>
                      )
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : null}
    </section>
  )
}
