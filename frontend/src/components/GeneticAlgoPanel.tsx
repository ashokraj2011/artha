import { useCallback, useEffect, useMemo, useState } from 'react'
import { Dna, RefreshCw, ShieldCheck, Sparkles, TrendingUp } from 'lucide-react'
import { evolveGeneticChallenger, fetchGeneticAlpha } from '../api'
import type { GeneticAlphaData, GeneticGenerationPoint } from '../types'

interface GeneticAlgoPanelProps {
  onSelectStock: (symbol: string) => void
}

function fmtPct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`
}

function EvolutionCurveChart({ history }: { history: GeneticGenerationPoint[] }) {
  if (history.length < 2) return null
  const W = 760
  const H = 190
  const pad = { l: 46, r: 18, t: 16, b: 26 }
  const allY = history.flatMap((h) => [h.best_fitness, h.median_fitness])
  const minY = Math.min(...allY)
  const maxY = Math.max(...allY)
  const span = Math.max(maxY - minY, 0.2)
  const lo = minY - span * 0.1
  const hi = maxY + span * 0.1
  const x = (i: number) => pad.l + (i / (history.length - 1)) * (W - pad.l - pad.r)
  const y = (v: number) => pad.t + (1 - (v - lo) / (hi - lo)) * (H - pad.t - pad.b)

  const bestPath = history.map((h, i) => `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(h.best_fitness).toFixed(1)}`).join(' ')
  const medPath = history.map((h, i) => `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(h.median_fitness).toFixed(1)}`).join(' ')
  const ticks = [lo, (lo + hi) / 2, hi]

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-[190px] w-full">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#1e293b" strokeDasharray="3 4" />
          <text x={pad.l - 6} y={y(t) + 3} textAnchor="end" fontSize="10" fill="#64748b">
            {t.toFixed(2)}
          </text>
        </g>
      ))}
      <path d={medPath} fill="none" stroke="#38bdf8" strokeWidth="1.5" strokeDasharray="4 4" opacity="0.8" />
      <path d={bestPath} fill="none" stroke="#34d399" strokeWidth="2.4" />
      <text x={pad.l} y={H - 6} fontSize="10" fill="#64748b">Gen 1</text>
      <text x={W / 2} y={H - 6} textAnchor="middle" fontSize="10" fill="#64748b">
        Gen {Math.round(history.length / 2)}
      </text>
      <text x={W - pad.r} y={H - 6} textAnchor="end" fontSize="10" fill="#64748b">
        Gen {history[history.length - 1].gen}
      </text>
    </svg>
  )
}

export function GeneticAlgoPanel({ onSelectStock }: GeneticAlgoPanelProps) {
  const [data, setData] = useState<GeneticAlphaData | null>(null)
  const [loading, setLoading] = useState(false)
  const [evolving, setEvolving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [view, setView] = useState<'buys' | 'holdings' | 'all'>('buys')

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      const res = await fetchGeneticAlpha(refresh)
      setData(res)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Genetic Algorithm Lab')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  const handleEvolveChallenger = async () => {
    setEvolving(true)
    try {
      const res = await evolveGeneticChallenger()
      setData(res)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Genetic evolution run failed')
    } finally {
      setEvolving(false)
    }
  }

  const rows = useMemo(() => {
    if (!data) return []
    if (view === 'buys') return data.top_buys
    if (view === 'holdings') return data.holdings_ga
    return data.stocks.slice(0, 60)
  }, [data, view])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-emerald-500/30 bg-[#0C1324] p-10 text-center">
        <Dna className="mx-auto h-8 w-8 animate-spin text-emerald-400" />
        <div className="mt-3 text-sm font-bold text-white">Breeding 2,100 Strategy Genomes Across 35 Generations...</div>
        <div className="mt-1 text-xs text-slate-400">Elitism · Tournament Selection · BLX-α Crossover · Adaptive Mutation · Purged OOS Gate</div>
      </div>
    )
  }

  if (error && !data) {
    return (
      <div className="rounded-2xl border border-rose-500/35 bg-rose-950/20 p-6 text-center text-xs text-rose-200">
        {error}
        <div className="mt-3">
          <button onClick={() => load(true)} className="rounded-lg border border-rose-500/40 bg-rose-500/20 px-4 py-1.5 font-bold">
            Retry Evolution
          </button>
        </div>
      </div>
    )
  }

  if (!data) return null
  const oos = data.oos_validation

  return (
    <div className="space-y-6">
      {/* HERO BANNER */}
      <div className="rounded-2xl border border-emerald-500/35 bg-gradient-to-br from-[#061B15] via-[#0C1324] to-[#110D22] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-emerald-400/50 bg-emerald-500/15">
              <Dna className="h-5 w-5 text-emerald-300" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-extrabold text-white">
                  Genetic Algorithm Strategy Evolver · Apex Genome v{data.champion_version}
                </h2>
                <span className="rounded-full border border-emerald-400/40 bg-emerald-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-emerald-200">
                  {data.config.organisms_evaluated.toLocaleString('en-IN')} Organisms · {data.config.generations} Gen × {data.config.population_size} Pop
                </span>
                <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${
                  oos.oos_edge_verified
                    ? 'border-lime-400/50 bg-lime-500/15 text-lime-200'
                    : 'border-amber-400/50 bg-amber-500/15 text-amber-200'
                }`}>
                  {oos.oos_edge_verified ? 'Verified OOS Edge' : 'Paper Arena Trial (Bot #12)'}
                </span>
              </div>
              <p className="mt-1 max-w-3xl text-xs text-slate-300">{oos.honest_verdict}</p>
              <p className="mt-1 text-[11px] text-slate-400">
                <span className="font-semibold text-emerald-300">Champion Gate:</span> {data.gate_reason} · Train {data.config.train_range} → {data.config.purge_sessions}d purge → Unseen OOS {data.config.oos_range}
              </p>
            </div>
          </div>

          <button
            onClick={handleEvolveChallenger}
            disabled={evolving}
            className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/45 bg-emerald-500/15 px-3.5 py-2 text-xs font-bold text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${evolving ? 'animate-spin' : ''}`} />
            {evolving ? 'Breeding 35 Generations...' : 'Evolve New Challenger'}
          </button>
        </div>

        {/* UNSEEN OOS METRICS STRIP */}
        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
            <div className="text-[10px] uppercase text-slate-400">Unseen OOS Return</div>
            <div className={`mt-0.5 font-mono-num text-lg font-black ${oos.total_return_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
              {fmtPct(oos.total_return_pct)}
            </div>
            <div className="text-[10px] text-slate-500">NIFTY: {fmtPct(oos.benchmark_return_pct)}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS Alpha vs NIFTY</div>
            <div className={`mt-0.5 font-mono-num text-lg font-black ${oos.alpha_vs_nifty_pct >= 0 ? 'text-lime-300' : 'text-rose-300'}`}>
              {fmtPct(oos.alpha_vs_nifty_pct)}
            </div>
            <div className="text-[10px] text-slate-500">Net of {data.config.cost_round_trip_pct}% costs</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS Sharpe Ratio</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-white">{oos.sharpe.toFixed(2)}</div>
            <div className="text-[10px] text-slate-500">Train Sharpe {data.train_stats.sharpe.toFixed(2)}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS Win Rate</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-cyan-200">{oos.win_rate_pct}%</div>
            <div className="text-[10px] text-slate-500">{oos.trades} unseen trades</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS Profit Factor</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-white">{oos.profit_factor.toFixed(2)}</div>
            <div className="text-[10px] text-slate-500">Avg trade {fmtPct(oos.avg_trade_pct, 2)}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS Max Drawdown</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-rose-300">-{oos.max_drawdown_pct}%</div>
            <div className="text-[10px] text-slate-500">Conservative stop-first</div>
          </div>
        </div>
      </div>

      {/* FITNESS CURVE + 12-GENE APEX DNA STRAND */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
              <TrendingUp className="h-4 w-4 text-emerald-400" /> Generation Fitness Evolution (Gen 1 → {data.config.generations})
            </h3>
            <div className="flex items-center gap-3 text-[10px]">
              <span className="inline-flex items-center gap-1 text-emerald-300"><span className="h-1.5 w-3 rounded bg-emerald-400" /> Best Genome</span>
              <span className="inline-flex items-center gap-1 text-sky-300"><span className="h-1.5 w-3 rounded bg-sky-400" /> Pop Median</span>
            </div>
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            Watch natural selection optimize net-of-cost risk-adjusted fitness strictly on the Train split before freezing for unseen OOS testing.
          </p>
          <div className="mt-3">
            <EvolutionCurveChart history={data.generation_history} />
          </div>
        </div>

        <div className="rounded-2xl border border-emerald-500/25 bg-[#0C1324] p-5">
          <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
            <ShieldCheck className="h-4 w-4 text-cyan-400" /> Evolved 12-Gene Apex Strategy Chromosome (v{data.champion_version})
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            Exact factor weights, RSI gate, ATR stop buffer, Reward/Risk target, and hold window discovered by evolution.
          </p>
          <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {data.apex_genome.map((g) => (
              <div key={g.key} className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-semibold text-slate-200">{g.label}</span>
                  <span className="font-mono-num font-black text-emerald-300">
                    {g.group === 'Entry Factor' && g.value >= 0 ? `+${g.value}` : g.value}
                    {g.unit !== 'w' ? ` ${g.unit}` : ''}
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className={`h-full rounded-full ${
                      g.group === 'Exit DNA' ? 'bg-amber-400' : g.group === 'Risk Filter' ? 'bg-cyan-400' : g.value >= 0 ? 'bg-emerald-400' : 'bg-rose-400'
                    }`}
                    style={{ width: `${g.norm_pct}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* LIVE STOCK PICKS SCORED BY APEX GENOME */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
              <Sparkles className="h-4 w-4 text-lime-400" /> Live Stocks Ranked by Apex Genome v{data.champion_version} (Bot #12 Signals)
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Stops, targets, and max-hold windows below are computed directly from the Genome&apos;s evolved Exit DNA.
            </p>
          </div>
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
            {([
              ['buys', `Top GA Buys (${data.top_buys.length})`],
              ['holdings', `My Holdings (${data.holdings_ga.length})`],
              ['all', `All Top 60`],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setView(k)}
                className={`rounded-md px-2.5 py-1 ${view === k ? 'bg-emerald-500/20 text-emerald-200' : 'text-slate-400 hover:text-slate-200'}`}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-2">Stock</th>
                <th className="py-2 px-2">GA Signal</th>
                <th className="py-2 px-2 text-right">GA Score</th>
                <th className="py-2 px-2 text-right">Price</th>
                <th className="py-2 px-2 text-right">Evolved Stop / Target</th>
                <th className="py-2 px-2 text-right">Hold / RSI</th>
                <th className="py-2 pl-2">Top Evolved Gene Drivers</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {rows.map((s) => (
                <tr key={s.symbol} className="hover:bg-slate-900/40">
                  <td className="py-2 pr-2">
                    <div className="flex items-center gap-1.5">
                      <button onClick={() => onSelectStock(s.symbol)} className="font-bold text-white hover:text-emerald-300">
                        {s.symbol}
                      </button>
                      {s.owned && <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-200">HELD</span>}
                    </div>
                    <div className="text-[10px] text-slate-500">{s.sector || 'NSE'}</div>
                  </td>
                  <td className="py-2 px-2">
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                      s.signal === 'GA Strong Buy'
                        ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                        : s.signal === 'GA Buy'
                          ? 'border-lime-400/40 bg-lime-500/15 text-lime-200'
                          : s.signal.includes('Overbought')
                            ? 'border-amber-400/40 bg-amber-500/15 text-amber-200'
                            : 'border-slate-700 bg-slate-800/70 text-slate-300'
                    }`}>
                      {s.signal}
                    </span>
                  </td>
                  <td className="py-2 px-2 text-right font-mono-num font-black text-white">{s.ga_score}</td>
                  <td className="py-2 px-2 text-right font-mono-num text-slate-200">₹{s.price}</td>
                  <td className="py-2 px-2 text-right font-mono-num">
                    <span className="text-rose-300">₹{s.stop_loss}</span> / <span className="text-emerald-300">₹{s.target_price}</span>
                  </td>
                  <td className="py-2 px-2 text-right font-mono-num text-slate-300">
                    {s.max_hold_days}d · RSI {s.rsi14}
                  </td>
                  <td className="py-2 pl-2 text-[10px] text-slate-400">{s.top_drivers.join(' · ') || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
