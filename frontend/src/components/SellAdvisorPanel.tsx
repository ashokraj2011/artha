import { useMemo, useState } from 'react'
import {
  Scissors,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
  RefreshCw,
  Brain,
  ChevronRight,
  Sparkles,
  ArrowDownUp,
} from 'lucide-react'
import type { SellPlanData, SellPlanItem } from '../types'

interface SellAdvisorPanelProps {
  data: SellPlanData | null
  loading: boolean
  onRefresh: () => void
  selectedSymbol: string | null
  onSelectStock: (symbol: string) => void
}

function fmtLakhs(val: number): string {
  const abs = Math.abs(val)
  const sign = val < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function actionStyle(a: SellPlanItem['sell_action']): string {
  switch (a) {
    case 'EXIT / ROTATE':
      return 'border-rose-500/45 bg-rose-500/18 text-rose-200'
    case 'BOOK PARTIAL':
      return 'border-amber-400/45 bg-amber-500/18 text-amber-200'
    case 'HOLD FOR BOUNCE':
      return 'border-sky-400/45 bg-sky-500/18 text-sky-200'
    case 'CLEAN DUST':
      return 'border-slate-600 bg-slate-800 text-slate-300'
    default:
      return 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
  }
}

export function SellAdvisorPanel({
  data,
  loading,
  onRefresh,
  selectedSymbol,
  onSelectStock,
}: SellAdvisorPanelProps) {
  const [bucket, setBucket] = useState<string>('ACTIONABLE')

  const summary = data?.summary
  const items = data?.items ?? []

  const filtered = useMemo(() => {
    if (bucket === 'ALL') return items
    if (bucket === 'ACTIONABLE') return items.filter((i) => i.sell_action !== 'RIDE WINNER')
    return items.filter((i) => i.sell_action === bucket)
  }, [items, bucket])

  return (
    <section
      id="sell-advisor-section"
      className="rounded-2xl border border-rose-500/25 bg-gradient-to-b from-[#171122] via-[#0F1220] to-[#0B101D] p-4 sm:p-5 shadow-xl shadow-black/30"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-rose-500/35 bg-rose-500/15">
            <ArrowDownUp className="h-5 w-5 text-rose-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-extrabold text-white sm:text-lg">
                AI-Linked Sell, Bottom-Shield &amp; Rotation Advisor
              </h2>
              {data?.ml_linked && (
                <span className="inline-flex items-center gap-1 rounded-full border border-violet-500/35 bg-violet-500/15 px-2.5 py-0.5 text-[10px] font-bold text-violet-200">
                  <Brain className="h-3 w-3" />
                  AI Scored ({data.ml_scored_count} stocks)
                </span>
              )}
              {summary && (
                <span
                  title="Combined cash from Exit/Rotate + Book Partial + Clean Dust"
                  className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-emerald-200"
                >
                  Total Rotatable Cash: {fmtLakhs(summary.total_freed_capital)}
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Links our trained AI rebound model + oversold bottom detector to prevent panic-selling at bottoms while
              flagging true value traps &amp; profit-locking trims
            </p>
          </div>
        </div>

        <button
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-xl border border-rose-500/35 bg-rose-500/15 px-4 py-2 text-xs font-bold text-rose-200 transition hover:bg-rose-500/25 disabled:opacity-55"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          {loading ? 'Scoring Portfolio with AI...' : 'Refresh AI Sell Plan'}
        </button>
      </div>

      {/* 4 Clickable Action KPI Buckets */}
      {summary && (
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <button
            onClick={() => setBucket((b) => (b === 'EXIT / ROTATE' ? 'ACTIONABLE' : 'EXIT / ROTATE'))}
            className={`rounded-xl border p-3.5 text-left transition ${
              bucket === 'EXIT / ROTATE'
                ? 'border-rose-400 bg-rose-500/20'
                : 'border-rose-500/25 bg-rose-950/15 hover:border-rose-400/50'
            }`}
          >
            <div className="flex items-center justify-between text-[11px] font-bold uppercase text-rose-300">
              <span>Exit / Rotate Now</span>
              <ShieldAlert className="h-4 w-4" />
            </div>
            <div className="mt-1 flex items-baseline gap-2 font-mono-num">
              <span className="text-xl font-extrabold text-white">{summary.exit_now_count}</span>
              <span className="text-xs font-semibold text-rose-300">frees {fmtLakhs(summary.exit_now_capital)}</span>
            </div>
            <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
              Tax-loss harvest offset: {fmtLakhs(summary.exit_now_tax_loss)}
            </div>
          </button>

          <button
            onClick={() => setBucket((b) => (b === 'HOLD FOR BOUNCE' ? 'ACTIONABLE' : 'HOLD FOR BOUNCE'))}
            className={`rounded-xl border p-3.5 text-left transition ${
              bucket === 'HOLD FOR BOUNCE'
                ? 'border-sky-400 bg-sky-500/20'
                : 'border-sky-500/25 bg-sky-950/15 hover:border-sky-400/50'
            }`}
          >
            <div className="flex items-center justify-between text-[11px] font-bold uppercase text-sky-300">
              <span>Bottom Shield (Hold Bounce)</span>
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div className="mt-1 flex items-baseline gap-2 font-mono-num">
              <span className="text-xl font-extrabold text-white">{summary.hold_bounce_count}</span>
              <span className="text-xs font-semibold text-sky-300">{fmtLakhs(summary.hold_bounce_capital)} protected</span>
            </div>
            <div className="mt-0.5 text-[10px] text-slate-400">
              Oversold / Quality / AI rebound — don&apos;t sell low!
            </div>
          </button>

          <button
            onClick={() => setBucket((b) => (b === 'BOOK PARTIAL' ? 'ACTIONABLE' : 'BOOK PARTIAL'))}
            className={`rounded-xl border p-3.5 text-left transition ${
              bucket === 'BOOK PARTIAL'
                ? 'border-amber-400 bg-amber-500/20'
                : 'border-amber-500/25 bg-amber-950/15 hover:border-amber-400/50'
            }`}
          >
            <div className="flex items-center justify-between text-[11px] font-bold uppercase text-amber-300">
              <span>Book Partial (30–50%)</span>
              <TrendingUp className="h-4 w-4" />
            </div>
            <div className="mt-1 flex items-baseline gap-2 font-mono-num">
              <span className="text-xl font-extrabold text-white">{summary.book_partial_count}</span>
              <span className="text-xs font-semibold text-amber-300">locks {fmtLakhs(summary.book_partial_capital)}</span>
            </div>
            <div className="mt-0.5 text-[10px] text-slate-400">
              Extended RSI ≥ 70 or weakening big winners
            </div>
          </button>

          <button
            onClick={() => setBucket((b) => (b === 'CLEAN DUST' ? 'ACTIONABLE' : 'CLEAN DUST'))}
            className={`rounded-xl border p-3.5 text-left transition ${
              bucket === 'CLEAN DUST'
                ? 'border-slate-400 bg-slate-700/40'
                : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
            }`}
          >
            <div className="flex items-center justify-between text-[11px] font-bold uppercase text-slate-300">
              <span>Clean Dust (&lt; ₹10k)</span>
              <Scissors className="h-4 w-4 text-slate-400" />
            </div>
            <div className="mt-1 flex items-baseline gap-2 font-mono-num">
              <span className="text-xl font-extrabold text-white">{summary.clean_dust_count}</span>
              <span className="text-xs font-semibold text-slate-300">{fmtLakhs(summary.clean_dust_capital)} total</span>
            </div>
            <div className="mt-0.5 text-[10px] text-slate-400">
              {summary.clean_dust_count === 0 ? 'No tiny < ₹10k tail holdings' : 'Sub-₹10k tail positions to sweep'}
            </div>
          </button>
        </div>
      )}

      {/* Filter Pills */}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              ['ACTIONABLE', 'All Actionable'],
              ['EXIT / ROTATE', 'Exit / Rotate'],
              ['HOLD FOR BOUNCE', 'Hold for Bounce'],
              ['BOOK PARTIAL', 'Book Partial'],
              ['CLEAN DUST', 'Clean Dust'],
              ['RIDE WINNER', `Ride Winners (${summary?.ride_winner_count ?? 0})`],
            ] as const
          ).map(([k, lbl]) => (
            <button
              key={k}
              onClick={() => setBucket(k)}
              className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                bucket === k
                  ? 'border border-rose-400/45 bg-rose-500/20 text-rose-200'
                  : 'border border-slate-800 bg-slate-900/70 text-slate-400 hover:text-slate-200'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>

        <span className="font-mono-num text-[11px] text-slate-400">
          Showing {filtered.length} holdings · click any stock to inspect chart &amp; Screener results
        </span>
      </div>

      {/* Table */}
      <div className="mt-3 max-h-[520px] overflow-auto rounded-xl border border-slate-800/90 bg-[#0A0F1C]">
        {filtered.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-400">
            {loading ? 'Running live AI rebound & bottom-shield scoring across your portfolio...' : 'No holdings in this bucket.'}
          </div>
        ) : (
          <table className="w-full border-collapse text-left">
            <thead className="sticky top-0 z-10 border-b border-slate-800 bg-[#0F1729] text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-3 py-2.5">Stock &amp; Shield</th>
                <th className="px-2.5 py-2.5">AI Sell Action</th>
                <th className="px-2.5 py-2.5 text-right">Cur Val / P&amp;L</th>
                <th className="px-2.5 py-2.5 text-right">AI +5% Bounce</th>
                <th className="px-2.5 py-2.5 text-right">Bottom / RSI</th>
                <th className="px-2.5 py-2.5 text-right">Chart · Qual · PAT</th>
                <th className="px-3 py-2.5">Recommended Action Plan</th>
                <th className="w-6" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-xs">
              {filtered.map((item) => (
                <tr
                  key={item.instrument}
                  onClick={() => onSelectStock(item.symbol)}
                  className={`cursor-pointer transition ${
                    selectedSymbol === item.symbol ? 'bg-rose-500/12' : 'hover:bg-slate-800/45'
                  }`}
                >
                  {/* Stock & Shield */}
                  <td className="px-3 py-2.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-bold text-white">{item.symbol}</span>
                      {item.near_bottom && (
                        <span className="inline-flex items-center gap-0.5 rounded border border-sky-400/40 bg-sky-500/15 px-1.5 py-0.5 text-[9px] font-bold text-sky-200">
                          <Sparkles className="h-2.5 w-2.5" /> Near Bottom
                        </span>
                      )}
                      {item.is_overweight_sector && (
                        <span className="rounded bg-amber-500/15 px-1 py-0.5 text-[9px] font-bold text-amber-300">
                          OW Sector
                        </span>
                      )}
                      {item.news_risk_flag && (
                        <span className="rounded border border-rose-500/40 bg-rose-500/20 px-1 py-0.5 text-[9px] font-bold text-rose-200">
                          News Risk
                        </span>
                      )}
                      {!item.news_risk_flag && (item.news_sentiment_score ?? 50) >= 65 && (
                        <span className="rounded border border-orange-500/35 bg-orange-500/15 px-1 py-0.5 text-[9px] font-bold text-orange-200">
                          Bullish Buzz
                        </span>
                      )}
                    </div>
                    <div className="text-[10px] text-slate-400">
                      {item.sector} · CMP ₹{item.live_price.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
                    </div>
                  </td>

                  {/* AI Sell Action */}
                  <td className="whitespace-nowrap px-2.5 py-2.5">
                    <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-bold ${actionStyle(item.sell_action)}`}>
                      {item.sell_action}
                    </span>
                    {item.suggested_trim_pct > 0 && item.suggested_trim_pct < 100 && (
                      <div className="mt-0.5 font-mono-num text-[10px] text-amber-300">
                        Trim {item.suggested_trim_pct}% ({fmtLakhs(item.capital_freed)})
                      </div>
                    )}
                  </td>

                  {/* Cur Val / P&L */}
                  <td className="whitespace-nowrap px-2.5 py-2.5 text-right font-mono-num text-[11px]">
                    <div className="font-bold text-white">{fmtLakhs(item.cur_val)}</div>
                    <div className={item.pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                      {item.pnl >= 0 ? '+' : ''}
                      {fmtLakhs(item.pnl)} ({item.net_chg_pct >= 0 ? '+' : ''}
                      {item.net_chg_pct.toFixed(0)}%)
                    </div>
                  </td>

                  {/* AI +5% Bounce Prob */}
                  <td className="whitespace-nowrap px-2.5 py-2.5 text-right font-mono-num">
                    {item.ai_rebound_prob_pct !== null ? (
                      <>
                        <div
                          className={`text-xs font-extrabold ${
                            (item.ai_edge_pct ?? 0) >= 2
                              ? 'text-emerald-400'
                              : (item.ai_edge_pct ?? 0) >= 0
                                ? 'text-violet-300'
                                : 'text-slate-400'
                          }`}
                        >
                          {item.ai_rebound_prob_pct.toFixed(1)}%
                        </div>
                        <div
                          className={`text-[10px] ${
                            (item.ai_edge_pct ?? 0) >= 0 ? 'text-emerald-400/80' : 'text-rose-400/80'
                          }`}
                        >
                          {(item.ai_edge_pct ?? 0) >= 0 ? '+' : ''}
                          {item.ai_edge_pct?.toFixed(1)}% edge
                        </div>
                      </>
                    ) : (
                      <span className="text-slate-600">—</span>
                    )}
                  </td>

                  {/* Bottom Score / RSI */}
                  <td className="whitespace-nowrap px-2.5 py-2.5 text-right font-mono-num text-[11px]">
                    <div className={item.near_bottom ? 'font-bold text-sky-300' : 'text-slate-300'}>
                      RSI {item.rsi14.toFixed(0)} {item.macd_turning_up ? '↑' : ''}
                    </div>
                    <div className="text-[10px] text-slate-400">
                      {item.dist_52w_low_pct !== null ? `+${item.dist_52w_low_pct.toFixed(0)}% vs 52W L` : `Score ${item.bottom_score}`}
                    </div>
                  </td>

                  {/* Chart / Quality / PAT */}
                  <td className="whitespace-nowrap px-2.5 py-2.5 text-right font-mono-num text-[10px]">
                    <div className="text-slate-200">
                      C <strong className={item.chart_score >= 55 ? 'text-sky-300' : 'text-rose-400'}>{item.chart_score.toFixed(0)}</strong> · Q{' '}
                      <strong className={item.fundamental_score >= 65 ? 'text-emerald-300' : 'text-amber-300'}>
                        {item.fundamental_score.toFixed(0)}
                      </strong>
                    </div>
                    <div
                      className={
                        item.earnings_growth_pct !== null && item.earnings_growth_pct >= 0
                          ? 'text-emerald-400'
                          : 'text-rose-400'
                      }
                    >
                      PAT{' '}
                      {item.earnings_growth_pct !== null
                        ? `${item.earnings_growth_pct >= 0 ? '+' : ''}${item.earnings_growth_pct.toFixed(0)}%`
                        : '—'}
                    </div>
                  </td>

                  {/* Action Plan Note */}
                  <td className="max-w-[300px] px-3 py-2.5 text-[11px] leading-snug text-slate-200">
                    <div>{item.plan_note}</div>
                    {item.reasons[0] && <div className="mt-0.5 text-[10px] text-slate-400">{item.reasons[0]}</div>}
                  </td>

                  <td className="pr-2 text-slate-500">
                    <ChevronRight className="h-4 w-4" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  )
}
