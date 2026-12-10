import { useState } from 'react'
import { ArrowUpDown, ChevronRight, TrendingUp, Award } from 'lucide-react'
import type { ScanResultItem } from '../types'

type SortKey =
  | 'risk_reward'
  | 'composite_score'
  | 'expected_swing_pct'
  | 'chart_score'
  | 'fundamental_score'
  | 'earnings_growth_pct'
  | 'roe_pct'
  | 'trailing_pe'
  | 'change_1d_pct'

interface ScannerTableProps {
  items: ScanResultItem[]
  selectedSymbol: string | null
  ownedSymbols?: Set<string>
  onSelectStock: (symbol: string) => void
}

function ScoreBar({ value, colorClass }: { value: number; colorClass: string }) {
  return (
    <div className="flex items-center gap-1.5">
      <span className="font-mono-num w-7 text-xs font-bold text-slate-100">{value.toFixed(0)}</span>
      <div className="h-1.5 w-12 overflow-hidden rounded-full bg-slate-800">
        <div className={`h-full rounded-full ${colorClass}`} style={{ width: `${Math.min(100, value)}%` }} />
      </div>
    </div>
  )
}

const QUICK_SORTS: { key: SortKey; label: string }[] = [
  { key: 'risk_reward', label: 'Risk : Reward' },
  { key: 'composite_score', label: 'Overall Score' },
  { key: 'expected_swing_pct', label: 'Swing %' },
  { key: 'chart_score', label: 'Chart' },
  { key: 'fundamental_score', label: 'Quality' },
  { key: 'earnings_growth_pct', label: 'PAT Growth' },
]

export function ScannerTable({ items, selectedSymbol, ownedSymbols, onSelectStock }: ScannerTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>('risk_reward')
  const [sortDir, setSortDir] = useState<'desc' | 'asc'>('desc')

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))
    } else {
      setSortKey(key)
      setSortDir(key === 'trailing_pe' ? 'asc' : 'desc')
    }
  }

  const sorted = [...items].sort((a, b) => {
    const av = a[sortKey] ?? (sortDir === 'desc' ? -9999 : 999999)
    const bv = b[sortKey] ?? (sortDir === 'desc' ? -9999 : 999999)
    if (Number(bv) === Number(av)) {
      return b.composite_score - a.composite_score
    }
    return sortDir === 'desc' ? Number(bv) - Number(av) : Number(av) - Number(bv)
  })

  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-[#0C1220] p-12 text-center">
        <TrendingUp className="mx-auto h-9 w-9 text-slate-600" />
        <p className="mt-3 text-sm font-semibold text-slate-300">No stocks match your current filters</p>
        <p className="mt-1 text-xs text-slate-500">
          Try lowering the minimum Chart / Quality score or switch to &ldquo;All Verdicts&rdquo;.
        </p>
      </div>
    )
  }

  const Th = ({ label, k, align = 'left' }: { label: string; k?: SortKey; align?: 'left' | 'right' }) => (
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
    <section className="overflow-hidden rounded-2xl border border-slate-800/90 bg-[#0C1220] shadow-xl shadow-black/25">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 px-4 py-3">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-bold text-white">Screened Swing Candidates</h2>
          <span className="rounded-full bg-slate-800 px-2 py-0.5 font-mono-num text-[11px] font-semibold text-slate-300">
            {sorted.length}
          </span>
        </div>

        {/* Quick Sort Pills */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] text-slate-400 mr-1">Order by:</span>
          {QUICK_SORTS.map((qs) => {
            const active = sortKey === qs.key
            return (
              <button
                key={qs.key}
                onClick={() => toggleSort(qs.key)}
                className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                  active
                    ? 'border border-emerald-500/45 bg-emerald-500/18 text-emerald-300'
                    : 'border border-slate-800 bg-slate-900/70 text-slate-400 hover:text-slate-200'
                }`}
              >
                {qs.label}
                {active ? (sortDir === 'desc' ? ' ↓' : ' ↑') : ''}
              </button>
            )
          })}
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left">
          <thead className="border-b border-slate-800/80 bg-slate-900/60">
            <tr>
              <Th label="Stock & Market Cap" />
              <Th label="Verdict" />
              <Th label="Price / 1D" k="change_1d_pct" align="right" />
              <Th label="R : R" k="risk_reward" align="right" />
              <Th label="Swing Target" k="expected_swing_pct" align="right" />
              <Th label="Chart Pattern" />
              <Th label="P/E · ROE" k="roe_pct" align="right" />
              <Th label="Sales · PAT YoY" k="earnings_growth_pct" align="right" />
              <Th label="Chart" k="chart_score" />
              <Th label="Quality" k="fundamental_score" />
              <Th label="Score" k="composite_score" align="right" />
              <th className="w-7" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {sorted.map((item) => {
              const isSelected = selectedSymbol === item.symbol
              const verdictStyle =
                item.verdict === 'Buy Next'
                  ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                  : item.verdict === 'Watchlist'
                    ? 'border-sky-500/35 bg-sky-500/12 text-sky-300'
                    : 'border-slate-700 bg-slate-800/70 text-slate-400'

              return (
                <tr
                  key={item.symbol}
                  onClick={() => onSelectStock(item.symbol)}
                  className={`cursor-pointer transition ${
                    isSelected ? 'bg-emerald-500/10' : 'hover:bg-slate-800/45'
                  }`}
                >
                  {/* Stock */}
                  <td className="px-3 py-2.5">
                    <div className="flex items-center gap-1.5">
                      <span className="font-bold text-sm text-white">{item.symbol}</span>
                      <span className="rounded bg-slate-800/90 px-1.5 py-0.5 text-[10px] font-medium text-slate-400">
                        {item.index_tier}
                      </span>
                      {ownedSymbols?.has(item.symbol) && (
                        <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
                          Owned
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 max-w-[195px] truncate text-[11px] text-slate-400">
                      {item.company_name}
                    </div>
                    <div className="font-mono-num text-[10px] text-slate-500">
                      {item.sector}
                      {item.market_cap_cr ? ` · ₹${(item.market_cap_cr / 1000).toFixed(1)}k Cr` : ''}
                    </div>
                  </td>

                  {/* Verdict */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-semibold ${verdictStyle}`}>
                      {item.verdict}
                    </span>
                    <div className="mt-1 flex items-center gap-1 text-[10px] text-amber-300/80">
                      <Award className="h-2.5 w-2.5" />
                      {item.reputation_tier}
                    </div>
                  </td>

                  {/* Price */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num">
                    <div className="text-xs font-bold text-white">
                      ₹{item.price.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </div>
                    <div
                      className={`text-[11px] font-semibold ${
                        item.change_1d_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                      }`}
                    >
                      {item.change_1d_pct >= 0 ? '+' : ''}
                      {item.change_1d_pct.toFixed(2)}%
                    </div>
                  </td>

                  {/* R:R (Highlighted Primary Sort Column) */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num">
                    <span
                      className={`inline-flex rounded-lg px-2 py-0.5 text-xs font-extrabold ${
                        item.risk_reward >= 2.5
                          ? 'border border-emerald-500/40 bg-emerald-500/20 text-emerald-300'
                          : item.risk_reward >= 1.8
                            ? 'border border-sky-500/35 bg-sky-500/15 text-sky-300'
                            : 'bg-slate-800 text-slate-300'
                      }`}
                    >
                      1 : {item.risk_reward.toFixed(1)}
                    </span>
                  </td>

                  {/* Swing Target */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num">
                    <div
                      className={`text-xs font-bold ${
                        item.expected_swing_pct >= 5 ? 'text-emerald-400' : 'text-amber-300'
                      }`}
                    >
                      +{item.expected_swing_pct.toFixed(1)}%
                    </div>
                    <div className="text-[10px] text-slate-400">
                      ₹{item.target_1.toLocaleString('en-IN', { maximumFractionDigits: 0 })} · SL -
                      {item.stop_loss_pct.toFixed(1)}%
                    </div>
                  </td>

                  {/* Pattern */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <div className="flex items-center gap-1.5">
                      <span className="inline-block rounded-lg border border-slate-700/70 bg-slate-900/90 px-2 py-0.5 text-[10px] font-medium text-sky-300">
                        {item.setup_type}
                      </span>
                      {item.weekly_trend && (
                        <span
                          title={`Weekly Multi-Timeframe: ${item.weekly_trend}`}
                          className={`rounded px-1.5 py-0.5 text-[9px] font-bold ${
                            item.weekly_aligned
                              ? 'bg-teal-500/15 text-teal-300'
                              : item.weekly_trend === 'Recovering'
                                ? 'bg-amber-500/15 text-amber-300'
                                : 'bg-rose-500/15 text-rose-300'
                          }`}
                        >
                          W:{item.weekly_aligned ? '✓' : item.weekly_trend[0]}
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                      RSI {item.rsi14.toFixed(0)} · RS{' '}
                      <span className={item.rs_1m_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                        {item.rs_1m_pct >= 0 ? '+' : ''}
                        {item.rs_1m_pct.toFixed(1)}%
                      </span>
                    </div>
                  </td>

                  {/* Screener: P/E & ROE */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-[11px]">
                    <div className="text-slate-200">
                      P/E <span className="font-semibold text-white">{item.trailing_pe ?? '—'}</span>
                    </div>
                    <div className="text-sky-300">
                      ROE {item.roe_pct !== null ? `${item.roe_pct.toFixed(1)}%` : '—'}
                    </div>
                  </td>

                  {/* Screener: Sales & PAT YoY */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-[11px]">
                    <div
                      className={
                        item.revenue_growth_pct !== null && item.revenue_growth_pct >= 0
                          ? 'text-slate-200'
                          : 'text-rose-400'
                      }
                    >
                      Rev{' '}
                      {item.revenue_growth_pct !== null
                        ? `${item.revenue_growth_pct >= 0 ? '+' : ''}${item.revenue_growth_pct.toFixed(0)}%`
                        : '—'}
                    </div>
                    <div
                      className={
                        item.earnings_growth_pct !== null && item.earnings_growth_pct >= 0
                          ? 'font-semibold text-emerald-400'
                          : 'text-rose-400'
                      }
                    >
                      PAT{' '}
                      {item.earnings_growth_pct !== null
                        ? `${item.earnings_growth_pct >= 0 ? '+' : ''}${item.earnings_growth_pct.toFixed(0)}%`
                        : '—'}
                    </div>
                  </td>

                  {/* Chart Score */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <ScoreBar
                      value={item.chart_score}
                      colorClass={item.chart_score >= 70 ? 'bg-sky-400' : item.chart_score >= 55 ? 'bg-amber-400' : 'bg-rose-400'}
                    />
                  </td>

                  {/* Fundamental Score */}
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <ScoreBar
                      value={item.fundamental_score}
                      colorClass={
                        item.fundamental_score >= 70 ? 'bg-emerald-400' : item.fundamental_score >= 55 ? 'bg-amber-400' : 'bg-rose-400'
                      }
                    />
                  </td>

                  {/* Composite */}
                  <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num">
                    <span
                      className={`inline-flex h-7 w-10 items-center justify-center rounded-lg text-xs font-extrabold ${
                        item.composite_score >= 75
                          ? 'border border-emerald-500/35 bg-emerald-500/20 text-emerald-300'
                          : item.composite_score >= 65
                            ? 'border border-sky-500/30 bg-sky-500/15 text-sky-300'
                            : 'bg-slate-800 text-slate-300'
                      }`}
                    >
                      {item.composite_score.toFixed(0)}
                    </span>
                  </td>

                  <td className="pr-2.5 text-slate-500">
                    <ChevronRight className="h-4 w-4" />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
