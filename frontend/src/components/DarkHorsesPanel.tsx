import { useMemo, useState } from 'react'
import {
  Eye,
  Flame,
  Loader2,
  RefreshCw,
  Shield,
  Sparkles,
  Target,
  TrendingUp,
} from 'lucide-react'
import type { DarkHorseItem, DarkHorsesData, DarkHorsesJob } from '../types'

interface DarkHorsesPanelProps {
  data: DarkHorsesData | null
  activeJob: DarkHorsesJob | null
  isRunning: boolean
  error: string | null
  selectedSymbol: string | null
  onRunScan: () => void
  onSelectStock: (symbol: string) => void
}

function archetypeBadge(arch: string): string {
  if (arch.includes('Order')) return 'border-orange-400/50 bg-orange-500/20 text-orange-200'
  if (arch.includes('Deep Value')) return 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
  if (arch.includes('Smart-Money')) return 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200'
  if (arch.includes('Growth')) return 'border-violet-400/50 bg-violet-500/20 text-violet-200'
  return 'border-amber-400/45 bg-amber-500/15 text-amber-200'
}

export function DarkHorsesPanel({
  data,
  activeJob,
  isRunning,
  error,
  selectedSymbol,
  onRunScan,
  onSelectStock,
}: DarkHorsesPanelProps) {
  const [archFilter, setArchFilter] = useState<string>('ALL')
  const [freshOnly, setFreshOnly] = useState<boolean>(true)
  const [skipOverweight, setSkipOverweight] = useState<boolean>(false)
  const [skipTech, setSkipTech] = useState<boolean>(false)
  const [gapOnly, setGapOnly] = useState<boolean>(false)

  const items = data?.items ?? []

  const filtered = useMemo(() => {
    return items.filter((it) => {
      if (archFilter !== 'ALL' && it.archetype !== archFilter) return false
      if (freshOnly && it.is_owned) return false
      if (skipOverweight && it.in_overweight_sector) return false
      if (skipTech && it.sector === 'Technology') return false
      if (gapOnly && !it.fills_portfolio_gap) return false
      return true
    })
  }, [items, archFilter, freshOnly, skipOverweight, skipTech, gapOnly])

  const topThree: DarkHorseItem[] = filtered.slice(0, 3)

  return (
    <section
      id="dark-horses-section"
      className="space-y-5 rounded-2xl border border-fuchsia-500/25 bg-gradient-to-b from-[#141029] via-[#0C1220] to-[#090E1A] p-4 sm:p-5 shadow-xl shadow-black/35"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-fuchsia-400/40 bg-fuchsia-500/15">
            <Eye className="h-5 w-5 text-fuchsia-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-extrabold text-white sm:text-lg">
                Dark Horses Report — Under-the-Radar NIFTY 500 Gems
              </h2>
              {data && (
                <span className="rounded-full border border-fuchsia-400/35 bg-fuchsia-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-fuchsia-200">
                  {data.universe_scanned} Scanned → {data.inflection_passed} Coiled Bases → {data.qualified_count} Dark Horses
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Hunts non-NIFTY-50 emerging leaders (₹3K–₹95K Cr) with coiled non-extended charts (`RSI 42–68`), CFA forensic strength (`Piotroski ≥ 5`, clean Sloan accruals), quiet FII/MF/Promoter accumulation &amp; dropping retail float.
            </p>
          </div>
        </div>

        <button
          onClick={onRunScan}
          disabled={isRunning}
          className="inline-flex items-center gap-2 self-start rounded-xl border border-fuchsia-400/45 bg-fuchsia-500/20 px-4 py-2 text-xs font-bold text-fuchsia-100 transition hover:bg-fuchsia-500/30 disabled:opacity-55"
        >
          {isRunning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          {isRunning ? `Hunting (${activeJob?.percent ?? 10}%)...` : data ? 'Rescan 450 Dark Horses' : 'Run Dark Horses Report'}
        </button>
      </div>

      {/* Live Progress */}
      {isRunning && activeJob && (
        <div className="rounded-xl border border-fuchsia-500/30 bg-fuchsia-950/20 p-3.5">
          <div className="flex items-center justify-between text-xs font-semibold text-fuchsia-200">
            <span>{activeJob.message}</span>
            <span className="font-mono-num">{activeJob.percent}%</span>
          </div>
          <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full rounded-full bg-gradient-to-r from-fuchsia-400 via-violet-400 to-emerald-400 transition-all duration-300"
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
            Discover Under-the-Radar NSE Dark Horses Across 450 Non-NIFTY-50 Stocks
          </p>
          <p className="mt-1 text-xs text-slate-400">
            Filters out crowded mega-caps, extended spikes, and accounting traps — takes ~25–35s and caches in SQLite.
          </p>
          <button
            onClick={onRunScan}
            className="mt-4 inline-flex items-center gap-2 rounded-xl bg-fuchsia-500 px-5 py-2.5 text-xs font-extrabold text-white transition hover:bg-fuchsia-400"
          >
            <Sparkles className="h-4 w-4" />
            Generate Dark Horses Report
          </button>
        </div>
      ) : data ? (
        <>
          {/* Filter Controls */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/90 bg-slate-950/65 px-3.5 py-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                onClick={() => setArchFilter('ALL')}
                className={`rounded-lg border px-2.5 py-1 text-[11px] font-bold transition ${
                  archFilter === 'ALL'
                    ? 'border-fuchsia-400/50 bg-fuchsia-500/20 text-fuchsia-100'
                    : 'border-slate-800 bg-slate-900 text-slate-400 hover:text-slate-200'
                }`}
              >
                All ({items.length})
              </button>
              {Object.entries(data.archetype_counts).map(([arch, cnt]) => (
                <button
                  key={arch}
                  onClick={() => setArchFilter(archFilter === arch ? 'ALL' : arch)}
                  className={`rounded-lg border px-2.5 py-1 text-[11px] font-bold transition ${
                    archFilter === arch
                      ? archetypeBadge(arch)
                      : 'border-slate-800 bg-slate-900 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {arch} ({cnt})
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-300">
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={freshOnly}
                  onChange={(e) => setFreshOnly(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-fuchsia-500"
                />
                Fresh only
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={skipOverweight}
                  onChange={(e) => setSkipOverweight(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-amber-500"
                />
                Skip OW Industrials
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={skipTech}
                  onChange={(e) => setSkipTech(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-rose-500"
                />
                Skip Tech / IT
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={gapOnly}
                  onChange={(e) => setGapOnly(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-emerald-500"
                />
                Fills Portfolio Gap
              </label>
            </div>
          </div>

          {/* Top 3 Dark Horse Spotlight Cards */}
          {topThree.length > 0 && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              {topThree.map((dh, idx) => (
                <button
                  key={dh.symbol}
                  onClick={() => onSelectStock(dh.symbol)}
                  className="group flex flex-col justify-between rounded-2xl border border-fuchsia-500/30 bg-gradient-to-b from-[#171230] via-[#0E1426] to-[#0A0F1D] p-4 text-left transition hover:border-fuchsia-400/65 hover:shadow-xl hover:shadow-fuchsia-950/30"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="inline-flex h-5 w-5 items-center justify-center rounded bg-fuchsia-500/25 font-mono-num text-[11px] font-extrabold text-fuchsia-200">
                            #{idx + 1}
                          </span>
                          <span className="text-base font-extrabold text-white group-hover:text-fuchsia-200">
                            {dh.symbol}
                          </span>
                          <span className={`rounded-full border px-2 py-0.5 text-[9px] font-bold ${archetypeBadge(dh.archetype)}`}>
                            {dh.archetype}
                          </span>
                        </div>
                        <p className="mt-0.5 line-clamp-1 text-xs text-slate-400">
                          {dh.company_name} · {dh.sector}
                        </p>
                      </div>

                      <div className="text-right font-mono-num">
                        <div className="text-xl font-extrabold text-fuchsia-300">{dh.dark_horse_score.toFixed(0)}</div>
                        <div className="text-[9px] uppercase text-slate-400">DH Score</div>
                      </div>
                    </div>

                    <div className="mt-3 grid grid-cols-3 gap-2 rounded-xl border border-slate-800/80 bg-slate-950/65 p-2.5 font-mono-num">
                      <div>
                        <div className="text-[9px] uppercase text-slate-400">Price / RSI</div>
                        <div className="text-xs font-bold text-white">
                          ₹{dh.price.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                        </div>
                        <div className="text-[10px] text-sky-300">RSI {dh.rsi14.toFixed(0)}</div>
                      </div>
                      <div>
                        <div className="flex items-center gap-0.5 text-[9px] uppercase text-emerald-300">
                          <Target className="h-2.5 w-2.5" /> T1 / R:R
                        </div>
                        <div className="text-xs font-bold text-emerald-400">+{dh.expected_swing_pct.toFixed(1)}%</div>
                        <div className="text-[10px] text-slate-300">1:{dh.risk_reward.toFixed(1)}</div>
                      </div>
                      <div>
                        <div className="flex items-center gap-0.5 text-[9px] uppercase text-cyan-300">
                          <Shield className="h-2.5 w-2.5" /> CFA / Piot
                        </div>
                        <div className="text-xs font-bold text-cyan-200">
                          {dh.cfa_grade} · {dh.piotroski_score}/9
                        </div>
                        <div className="text-[10px] text-slate-400">
                          {dh.trailing_pe ? `P/E ${dh.trailing_pe.toFixed(0)}x` : 'N/A'}
                        </div>
                      </div>
                    </div>

                    <div className="mt-2.5 flex flex-wrap gap-1">
                      {dh.badges.map((b) => (
                        <span
                          key={b}
                          className="rounded border border-slate-700/80 bg-slate-900/90 px-1.5 py-0.5 text-[10px] font-medium text-slate-200"
                        >
                          {b}
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="mt-3 flex items-center justify-between border-t border-slate-800/70 pt-2 text-[11px] font-mono-num">
                    <span className="text-slate-400">
                      SL ₹{dh.stop_loss.toFixed(0)} · FII {dh.fii_qoq_chg >= 0 ? '+' : ''}
                      {dh.fii_qoq_chg.toFixed(2)}%
                    </span>
                    <span className="font-sans font-bold text-fuchsia-300">Inspect Chart &amp; CFA →</span>
                  </div>
                </button>
              ))}
            </div>
          )}

          {/* Full Dark Horses Table */}
          <div className="overflow-x-auto rounded-xl border border-slate-800/90 bg-[#080D1A]">
            <table className="w-full min-w-[1040px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-slate-900/80 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="px-3 py-2.5">Dark Horse &amp; Archetype</th>
                  <th className="px-3 py-2.5 text-right">DH Score</th>
                  <th className="px-3 py-2.5 text-right">Price / Setup</th>
                  <th className="px-3 py-2.5 text-right">SL / Target / R:R</th>
                  <th className="px-3 py-2.5 text-right">CFA / Piot / MoS</th>
                  <th className="px-3 py-2.5 text-right">ROIC / P/E</th>
                  <th className="px-3 py-2.5 text-right">Stealth Flows (FII / MF / Ret)</th>
                  <th className="px-3 py-2.5 text-right">AI Prob</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filtered.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="px-4 py-8 text-center text-xs text-slate-400">
                      No Dark Horses match the active checkboxes — relax a filter above to see all {items.length} qualified stocks.
                    </td>
                  </tr>
                ) : (
                  filtered.map((dh) => {
                    const isSel = selectedSymbol === dh.symbol
                    return (
                      <tr
                        key={dh.symbol}
                        onClick={() => onSelectStock(dh.symbol)}
                        className={`cursor-pointer transition hover:bg-slate-800/50 ${
                          isSel ? 'bg-fuchsia-500/10' : ''
                        }`}
                      >
                        <td className="px-3 py-2.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-extrabold text-white">{dh.symbol}</span>
                            <span className={`rounded border px-1.5 py-0.5 text-[9px] font-bold ${archetypeBadge(dh.archetype)}`}>
                              {dh.archetype}
                            </span>
                            {dh.fills_portfolio_gap && (
                              <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[9px] font-bold text-emerald-300">
                                Gap Fit
                              </span>
                            )}
                            {dh.is_owned && (
                              <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[9px] font-bold text-sky-300">
                                Owned
                              </span>
                            )}
                          </div>
                          <div className="mt-0.5 text-[10px] text-slate-400">
                            {dh.sector} · {dh.market_cap_cr ? `₹${dh.market_cap_cr.toLocaleString('en-IN')} Cr` : '—'} ·{' '}
                            {dh.analyst_count} analysts
                          </div>
                        </td>

                        <td className="px-3 py-2.5 text-right font-mono-num">
                          <div className="text-sm font-extrabold text-fuchsia-300">{dh.dark_horse_score.toFixed(1)}</div>
                          <div className="text-[10px] text-slate-500">Ch {dh.chart_score.toFixed(0)}</div>
                        </td>

                        <td className="px-3 py-2.5 text-right font-mono-num">
                          <div className="font-bold text-white">
                            ₹{dh.price.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
                          </div>
                          <div className="text-[10px] text-emerald-300">
                            {dh.setup_type} · RSI {dh.rsi14.toFixed(0)}
                          </div>
                        </td>

                        <td className="px-3 py-2.5 text-right font-mono-num">
                          <div className="font-bold text-emerald-400">
                            +{dh.expected_swing_pct.toFixed(1)}% · 1:{dh.risk_reward.toFixed(1)}
                          </div>
                          <div className="text-[10px] text-slate-400">
                            SL ₹{dh.stop_loss.toFixed(0)} (-{dh.stop_loss_pct.toFixed(1)}%)
                          </div>
                        </td>

                        <td className="px-3 py-2.5 text-right font-mono-num">
                          <div className="font-bold text-cyan-200">
                            {dh.cfa_grade} · Piot {dh.piotroski_score}/9
                          </div>
                          <div
                            className={`text-[10px] ${
                              (dh.margin_of_safety_pct ?? -999) >= 10
                                ? 'text-emerald-400'
                                : (dh.margin_of_safety_pct ?? -999) >= -15
                                  ? 'text-sky-300'
                                  : 'text-slate-400'
                            }`}
                          >
                            {dh.margin_of_safety_pct !== null
                              ? `MoS ${dh.margin_of_safety_pct >= 0 ? '+' : ''}${dh.margin_of_safety_pct.toFixed(0)}%`
                              : dh.valuation_verdict}
                          </div>
                        </td>

                        <td className="px-3 py-2.5 text-right font-mono-num">
                          <div className="font-bold text-slate-100">
                            {dh.roic_pct !== null ? `${dh.roic_pct.toFixed(1)}%` : '—'}
                          </div>
                          <div className="text-[10px] text-slate-400">
                            P/E {dh.trailing_pe ? `${dh.trailing_pe.toFixed(1)}x` : '—'}
                          </div>
                        </td>

                        <td className="px-3 py-2.5 text-right font-mono-num text-[11px]">
                          <div className="flex justify-end gap-1.5">
                            <span className={dh.fii_qoq_chg > 0 ? 'text-emerald-400 font-bold' : dh.fii_qoq_chg < 0 ? 'text-rose-400' : 'text-slate-400'}>
                              FII {dh.fii_qoq_chg >= 0 ? '+' : ''}
                              {dh.fii_qoq_chg.toFixed(2)}%
                            </span>
                            <span className={dh.mf_qoq_chg > 0 ? 'text-emerald-400 font-bold' : dh.mf_qoq_chg < 0 ? 'text-rose-400' : 'text-slate-400'}>
                              MF {dh.mf_qoq_chg >= 0 ? '+' : ''}
                              {dh.mf_qoq_chg.toFixed(2)}%
                            </span>
                          </div>
                          <div className="text-[10px] text-slate-400">
                            Retail {dh.public_qoq_chg >= 0 ? '+' : ''}
                            {dh.public_qoq_chg.toFixed(2)}%
                            {dh.has_order_win && (
                              <span className="ml-1.5 inline-flex items-center gap-0.5 text-orange-300 font-bold">
                                <Flame className="h-2.5 w-2.5" /> ORDER
                              </span>
                            )}
                          </div>
                        </td>

                        <td className="px-3 py-2.5 text-right font-mono-num">
                          {dh.ai_win_prob_pct !== null ? (
                            <>
                              <div className={`font-bold ${(dh.ai_edge_pct ?? 0) > 0 ? 'text-emerald-400' : 'text-slate-300'}`}>
                                {dh.ai_win_prob_pct.toFixed(1)}%
                              </div>
                              <div className="text-[10px] text-slate-400">
                                {(dh.ai_edge_pct ?? 0) >= 0 ? '+' : ''}
                                {(dh.ai_edge_pct ?? 0).toFixed(1)}%
                              </div>
                            </>
                          ) : (
                            <span className="inline-flex items-center gap-0.5 text-[10px] text-slate-500">
                              <TrendingUp className="h-3 w-3" /> —
                            </span>
                          )}
                        </td>
                      </tr>
                    )
                  })
                )}
              </tbody>
            </table>
          </div>
        </>
      ) : null}
    </section>
  )
}
