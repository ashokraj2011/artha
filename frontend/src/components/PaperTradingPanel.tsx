import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  Bot,
  Brain,
  Clock,
  Crown,
  Dna,
  Flame,
  FlaskConical,
  History,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
  Target,
} from 'lucide-react'
import { fetchPaperDashboard, runBeastEvolve, runPaperCycle, setPaperAuto } from '../api'
import type { PaperDashboardData, PaperEquityPoint, PaperStrategyStats } from '../types'

interface PaperTradingPanelProps {
  onSelectStock: (symbol: string) => void
}

const STRAT_COLORS: Record<string, string> = {
  omni_ml: '#34d399',
  fluid: '#38bdf8',
  leadlag: '#a78bfa',
  cfa_quality: '#fbbf24',
  consensus: '#f472b6',
  committee: '#fb923c',
  omni_global: '#2dd4bf',
  sde: '#c084fc',
  rl_bandit: '#facc15',
  vol_pulse_3d: '#f43f5e',
  neural_cnn: '#e879f9',
  ga_alpha: '#10b981',
  unified: '#818cf8',
  benchmark: '#94a3b8',
}

function fmtInr(v: number): string {
  const abs = Math.abs(v)
  const sign = v < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function pct(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`
}

function tone(v: number | null | undefined): string {
  if (v === null || v === undefined) return 'text-slate-400'
  return v >= 0 ? 'text-emerald-300' : 'text-rose-300'
}

function EquityChart({ series }: { series: Array<{ id: string; name: string; points: PaperEquityPoint[] }> }) {
  const W = 900
  const H = 240
  const pad = { l: 56, r: 16, t: 12, b: 28 }
  const allDates = useMemo(() => {
    const s = new Set<string>()
    series.forEach((ser) => ser.points.forEach((p) => s.add(p.date)))
    return Array.from(s).sort()
  }, [series])
  const allVals = series.flatMap((s) => s.points.map((p) => p.equity))
  if (allDates.length < 2 || allVals.length === 0) {
    return (
      <div className="flex h-[200px] items-center justify-center rounded-xl border border-dashed border-slate-800 text-xs text-slate-500">
        Equity curves appear after the first trading session is processed (orders fill at the next open).
      </div>
    )
  }
  const minV = Math.min(...allVals)
  const maxV = Math.max(...allVals)
  const span = Math.max(maxV - minV, 2000)
  const lo = minV - span * 0.08
  const hi = maxV + span * 0.08
  const x = (d: string) => pad.l + (allDates.indexOf(d) / (allDates.length - 1)) * (W - pad.l - pad.r)
  const y = (v: number) => pad.t + (1 - (v - lo) / (hi - lo)) * (H - pad.t - pad.b)
  const ticks = [lo, (lo + hi) / 2, hi]
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-[240px] w-full">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#1e293b" strokeDasharray="3 4" />
          <text x={pad.l - 6} y={y(t) + 3} textAnchor="end" fontSize="10" fill="#64748b">
            {(t / 1e5).toFixed(2)}L
          </text>
        </g>
      ))}
      <line x1={pad.l} x2={W - pad.r} y1={y(1_000_000)} y2={y(1_000_000)} stroke="#475569" strokeWidth="1" />
      {series.map((ser) => {
        if (ser.points.length < 2) return null
        const d = ser.points.map((p, i) => `${i === 0 ? 'M' : 'L'}${x(p.date).toFixed(1)},${y(p.equity).toFixed(1)}`).join(' ')
        return (
          <path
            key={ser.id}
            d={d}
            fill="none"
            stroke={STRAT_COLORS[ser.id] ?? '#e2e8f0'}
            strokeWidth={ser.id === 'benchmark' ? 1.5 : 2}
            strokeDasharray={ser.id === 'benchmark' ? '5 4' : undefined}
          />
        )
      })}
      <text x={pad.l} y={H - 8} fontSize="10" fill="#64748b">{allDates[0]}</text>
      <text x={W - pad.r} y={H - 8} textAnchor="end" fontSize="10" fill="#64748b">{allDates[allDates.length - 1]}</text>
    </svg>
  )
}

export function PaperTradingPanel({ onSelectStock }: PaperTradingPanelProps) {
  const [data, setData] = useState<PaperDashboardData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [stratFilter, setStratFilter] = useState<string>('ALL')
  const [tradeTab, setTradeTab] = useState<'positions' | 'pending' | 'closed'>('positions')
  const [evolving, setEvolving] = useState(false)
  const pollRef = useRef<number | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await fetchPaperDashboard()
      setData(res)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load paper trading')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  // Poll quickly while a cycle runs, slowly otherwise
  useEffect(() => {
    const running = data?.scheduler?.running
    if (pollRef.current) window.clearInterval(pollRef.current)
    pollRef.current = window.setInterval(load, running ? 4000 : 60000)
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current)
    }
  }, [data?.scheduler?.running, load])

  const handleRunNow = async () => {
    try {
      await runPaperCycle()
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not start cycle')
    }
  }

  const handleToggleAuto = async () => {
    if (!data) return
    await setPaperAuto(!data.scheduler.auto_enabled)
    await load()
  }

  const handleEvolveNow = async () => {
    setEvolving(true)
    try {
      await runBeastEvolve()
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Beast evolution check failed')
    } finally {
      setEvolving(false)
    }
  }

  const strategies = data?.strategies ?? []
  const fb = data?.feedback
  const rl = data?.rl_bandit
  const evo = data?.evolution
  const beast = data?.beast
  const sched = data?.scheduler

  const series = useMemo(() => {
    const s = strategies.map((st) => ({ id: st.id, name: st.name, points: st.equity_curve }))
    if (data?.benchmark) s.push({ id: 'benchmark', name: `${data.benchmark.symbol} (Benchmark)`, points: data.benchmark.equity_curve })
    return s
  }, [strategies, data?.benchmark])

  const positions = (data?.positions ?? []).filter((p) => stratFilter === 'ALL' || p.strategy === stratFilter)
  const pending = (data?.pending ?? []).filter((p) => stratFilter === 'ALL' || p.strategy === stratFilter)
  const closed = (data?.closed_recent ?? []).filter((p) => stratFilter === 'ALL' || p.strategy === stratFilter)

  // Group queued proposals & open holdings across ALL bots so user sees consensus at 1 glance
  const consensusQueued = useMemo(() => {
    const map = new Map<
      string,
      {
        symbol: string
        ref_price: number
        stop_loss: number
        target: number
        signal_date: string
        bots: Array<{ id: string; name: string }>
      }
    >()
    ;(data?.pending ?? []).forEach((o) => {
      const ex = map.get(o.symbol)
      if (!ex) {
        map.set(o.symbol, {
          symbol: o.symbol,
          ref_price: o.ref_price,
          stop_loss: o.stop_loss,
          target: o.target,
          signal_date: o.signal_date,
          bots: [{ id: o.strategy, name: o.strategy_name }],
        })
      } else if (!ex.bots.some((b) => b.id === o.strategy)) {
        ex.bots.push({ id: o.strategy, name: o.strategy_name })
      }
    })
    return Array.from(map.values()).sort((a, b) => b.bots.length - a.bots.length || a.symbol.localeCompare(b.symbol))
  }, [data?.pending])

  const consensusOpen = useMemo(() => {
    const map = new Map<
      string,
      {
        symbol: string
        entry_price: number
        last_price: number
        stop_loss: number
        target: number
        avg_pct: number
        pcts: number[]
        bots: Array<{ id: string; name: string }>
      }
    >()
    ;(data?.positions ?? []).forEach((p) => {
      const ex = map.get(p.symbol)
      if (!ex) {
        map.set(p.symbol, {
          symbol: p.symbol,
          entry_price: p.entry_price,
          last_price: p.last_price,
          stop_loss: p.stop_loss,
          target: p.target,
          avg_pct: p.unrealized_pct,
          pcts: [p.unrealized_pct],
          bots: [{ id: p.strategy, name: p.strategy_name }],
        })
      } else {
        if (!ex.bots.some((b) => b.id === p.strategy)) {
          ex.bots.push({ id: p.strategy, name: p.strategy_name })
        }
        ex.pcts.push(p.unrealized_pct)
        ex.avg_pct = ex.pcts.reduce((acc, v) => acc + v, 0) / ex.pcts.length
      }
    })
    return Array.from(map.values()).sort((a, b) => b.bots.length - a.bots.length || b.avg_pct - a.avg_pct)
  }, [data?.positions])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-lime-500/30 bg-[#0C1324] p-10 text-center">
        <FlaskConical className="mx-auto h-8 w-8 animate-pulse text-lime-400" />
        <div className="mt-3 text-sm font-bold text-white">Loading Paper Trading Arena...</div>
      </div>
    )
  }

  if (error && !data) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-6 text-center">
        <AlertTriangle className="mx-auto h-6 w-6 text-rose-400" />
        <div className="mt-2 text-sm font-bold text-rose-200">{error}</div>
        <button onClick={load} className="mt-3 rounded-lg border border-rose-500/40 bg-rose-500/20 px-4 py-1.5 text-xs font-semibold text-rose-100">
          Retry
        </button>
      </div>
    )
  }

  if (!data) return null

  const leaderId = data.leader?.id

  return (
    <div className="space-y-6">
      {/* HEADER + AUTOPILOT */}
      <div className="rounded-2xl border border-lime-500/30 bg-gradient-to-br from-[#0F1A10] via-[#0C1426] to-[#090F1D] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-lime-400/40 bg-lime-500/15">
              <FlaskConical className="h-5 w-5 text-lime-300" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold tracking-tight text-white">Paper Trading Arena · Model vs Model</h2>
                <span className="rounded-full border border-lime-400/40 bg-lime-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-lime-200">
                  {strategies.length || 9} Bots × ₹10 L Virtual · RL + Self-Learning
                </span>
              </div>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                Each Artha model trades its own book automatically: signals after the close, fills at the next open, stop / target / time exits on daily bars,
                0.25% round-trip costs. Every signal is graded at +1/+3/+5/+10/+20 sessions and fed back to retrain Omni-ML's engine weights.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleToggleAuto}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                sched?.auto_enabled
                  ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
                  : 'border-slate-700 bg-slate-900 text-slate-400'
              }`}
            >
              {sched?.auto_enabled ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
              Auto-Pilot {sched?.auto_enabled ? 'ON' : 'OFF'}
            </button>
            <button
              onClick={handleRunNow}
              disabled={sched?.running}
              className="inline-flex items-center gap-1.5 rounded-xl border border-lime-500/40 bg-lime-500/15 px-3.5 py-2 text-xs font-semibold text-lime-200 transition hover:bg-lime-500/25 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${sched?.running ? 'animate-spin' : ''}`} />
              {sched?.running ? `Running: ${sched.stage}...` : 'Run Cycle Now'}
            </button>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Arena Started</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-white">{data.start_date ?? 'Not yet'}</div>
            <div className="text-[10px] text-slate-500">{data.sessions_live ?? 0} sessions live</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Last Cycle</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-white">
              {data.last_cycle_at ? new Date(data.last_cycle_at).toLocaleString('en-IN', { dateStyle: 'short', timeStyle: 'short' }) : '—'}
            </div>
            <div className="text-[10px] text-slate-500">Bars through {data.last_bar_date ?? '—'}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="flex items-center gap-1 text-[10px] uppercase text-slate-400">
              <Clock className="h-3 w-3" /> Next Auto Cycle
            </div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-lime-300">{sched?.next_run ?? '—'}</div>
            <div className="text-[10px] text-slate-500">Daily after 15:45 IST</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">NIFTY Benchmark</div>
            <div className={`mt-0.5 font-mono-num text-sm font-black ${tone(data.benchmark?.total_return_pct)}`}>
              {pct(data.benchmark?.total_return_pct)}
            </div>
            <div className="text-[10px] text-slate-500">{data.benchmark?.symbol} buy &amp; hold</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Open / Pending</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-white">
              {data.positions?.length ?? 0} / {data.pending?.length ?? 0}
            </div>
            <div className="text-[10px] text-slate-500">Fill at next open</div>
          </div>
          <div className="rounded-xl border border-amber-500/30 bg-amber-950/15 p-3">
            <div className="flex items-center gap-1 text-[10px] uppercase text-amber-300">
              <Crown className="h-3 w-3" /> Current Leader
            </div>
            <div className="mt-0.5 truncate text-sm font-black text-amber-200">{data.leader?.name ?? 'Too early'}</div>
            <div className="text-[10px] text-slate-500">{data.leader?.basis ?? 'Needs first closed results'}</div>
          </div>
        </div>
        {sched?.error && (
          <div className="mt-3 rounded-lg border border-rose-500/30 bg-rose-950/20 px-3 py-2 text-xs text-rose-300">Last cycle error: {sched.error}</div>
        )}
      </div>

      {/* CROSS-BOT CONSENSUS RADAR (GROUPED BY STOCK — WHAT ALL 12 BOTS ARE PROPOSING & HOLDING) */}
      <div className="rounded-2xl border border-cyan-500/30 bg-gradient-to-br from-[#081724] via-[#0C1324] to-[#0A1120] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
              <Target className="h-4 w-4 text-cyan-300" /> Cross-Bot Trade Consensus · What All {strategies.length || 12} Bots Are Buying &amp; Holding
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Grouped by stock so you don&apos;t have to scan {data.positions?.length ?? 0} rows — click any stock for its chart or click any bot pill to filter Paper Book below.
            </p>
          </div>
          {stratFilter !== 'ALL' && (
            <button
              onClick={() => setStratFilter('ALL')}
              className="rounded-lg border border-lime-500/40 bg-lime-500/15 px-2.5 py-1 text-[11px] font-bold text-lime-200"
            >
              Clear Filter ({strategies.find((s) => s.id === stratFilter)?.name})
            </button>
          )}
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
          {/* Left: Queued Proposed New Buys */}
          <div className="rounded-xl border border-emerald-500/25 bg-slate-950/65 p-3.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-extrabold uppercase tracking-wider text-emerald-300">
                Proposed New Buys · Next Open ({consensusQueued.length} stocks)
              </span>
              <button
                onClick={() => setTradeTab('pending')}
                className="text-[10px] font-semibold text-cyan-300 hover:underline"
              >
                View full queue ↓
              </button>
            </div>
            <div className="mt-2.5 space-y-2">
              {consensusQueued.slice(0, 8).map((item) => (
                <div key={item.symbol} className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <button onClick={() => onSelectStock(item.symbol)} className="text-xs font-black text-white hover:text-emerald-300">
                        {item.symbol}
                      </button>
                      <span className="rounded-full border border-emerald-400/45 bg-emerald-500/20 px-2 py-0.5 font-mono-num text-[10px] font-black text-emerald-200">
                        {item.bots.length} {item.bots.length === 1 ? 'bot' : 'bots'}
                      </span>
                    </div>
                    <div className="font-mono-num text-[11px] text-slate-300">
                      Ref <span className="font-bold text-white">₹{item.ref_price}</span> ·{' '}
                      <span className="text-rose-300">SL ₹{item.stop_loss}</span> /{' '}
                      <span className="text-emerald-300">Tgt ₹{item.target}</span>
                    </div>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {item.bots.map((b) => (
                      <button
                        key={b.id}
                        onClick={() => {
                          setStratFilter(b.id)
                          setTradeTab('pending')
                        }}
                        className="inline-flex items-center gap-1 rounded border border-slate-800 bg-slate-950 px-1.5 py-0.5 text-[10px] text-slate-300 hover:border-lime-400/50 hover:text-white"
                      >
                        <span className="h-1.5 w-1.5 rounded-full" style={{ background: STRAT_COLORS[b.id] ?? '#94a3b8' }} />
                        {b.name}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
              {consensusQueued.length === 0 && (
                <div className="py-5 text-center text-xs text-slate-500">No pending buy proposals queued yet — new orders generate daily after 15:45 IST.</div>
              )}
            </div>
          </div>

          {/* Right: Most-Held Active Positions */}
          <div className="rounded-xl border border-cyan-500/25 bg-slate-950/65 p-3.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-extrabold uppercase tracking-wider text-cyan-300">
                Most-Held Active Positions ({consensusOpen.length} unique stocks)
              </span>
              <button
                onClick={() => setTradeTab('positions')}
                className="text-[10px] font-semibold text-cyan-300 hover:underline"
              >
                View all {data.positions?.length ?? 0} rows ↓
              </button>
            </div>
            <div className="mt-2.5 space-y-2">
              {consensusOpen.slice(0, 8).map((item) => (
                <div key={item.symbol} className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <button onClick={() => onSelectStock(item.symbol)} className="text-xs font-black text-white hover:text-cyan-300">
                        {item.symbol}
                      </button>
                      <span className="rounded-full border border-cyan-400/45 bg-cyan-500/15 px-2 py-0.5 font-mono-num text-[10px] font-black text-cyan-200">
                        {item.bots.length} {item.bots.length === 1 ? 'bot' : 'bots'}
                      </span>
                      <span className={`font-mono-num text-[11px] font-bold ${tone(item.avg_pct)}`}>
                        {pct(item.avg_pct)}
                      </span>
                    </div>
                    <div className="font-mono-num text-[11px] text-slate-300">
                      ₹{item.entry_price} → <span className="font-bold text-white">₹{item.last_price}</span> ·{' '}
                      <span className="text-rose-300">SL ₹{item.stop_loss}</span>
                    </div>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {item.bots.map((b) => (
                      <button
                        key={b.id}
                        onClick={() => {
                          setStratFilter(b.id)
                          setTradeTab('positions')
                        }}
                        className="inline-flex items-center gap-1 rounded border border-slate-800 bg-slate-950 px-1.5 py-0.5 text-[10px] text-slate-300 hover:border-cyan-400/50 hover:text-white"
                      >
                        <span className="h-1.5 w-1.5 rounded-full" style={{ background: STRAT_COLORS[b.id] ?? '#94a3b8' }} />
                        {b.name}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
              {consensusOpen.length === 0 && (
                <div className="py-5 text-center text-xs text-slate-500">No active open positions yet.</div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* LEADERBOARD */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
          <Bot className="h-4 w-4 text-lime-400" /> Strategy Leaderboard
        </h3>
        <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
          {[...strategies]
            .sort((a, b) => b.total_return_pct - a.total_return_pct)
            .map((s: PaperStrategyStats) => (
              <button
                key={s.id}
                onClick={() => setStratFilter(stratFilter === s.id ? 'ALL' : s.id)}
                className={`rounded-xl border p-3.5 text-left transition ${
                  stratFilter === s.id ? 'border-lime-400/60 bg-lime-500/10' : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ background: STRAT_COLORS[s.id] }} />
                    <span className="text-xs font-bold text-white">{s.name}</span>
                  </div>
                  {leaderId === s.id && <Crown className="h-3.5 w-3.5 text-amber-300" />}
                </div>
                <div className="mt-2 flex items-baseline gap-2">
                  <span className={`font-mono-num text-xl font-black ${tone(s.total_return_pct)}`}>{pct(s.total_return_pct)}</span>
                  <span className={`font-mono-num text-[11px] ${tone(s.alpha_vs_nifty_pct)}`}>α {pct(s.alpha_vs_nifty_pct)}</span>
                </div>
                <div className="font-mono-num text-[11px] text-slate-400">{fmtInr(s.equity)}</div>
                <div className="mt-2 grid grid-cols-3 gap-1 font-mono-num text-[10px]">
                  <div>
                    <div className="text-slate-500">Trades</div>
                    <div className="font-bold text-slate-200">{s.trades_closed}</div>
                  </div>
                  <div>
                    <div className="text-slate-500">Win</div>
                    <div className="font-bold text-slate-200">{s.win_rate_pct !== null ? `${s.win_rate_pct}%` : '—'}</div>
                  </div>
                  <div>
                    <div className="text-slate-500">PF</div>
                    <div className="font-bold text-slate-200">{s.profit_factor ?? '—'}</div>
                  </div>
                  <div>
                    <div className="text-slate-500">Max DD</div>
                    <div className="font-bold text-rose-300">{s.max_drawdown_pct}%</div>
                  </div>
                  <div>
                    <div className="text-slate-500">Open</div>
                    <div className="font-bold text-slate-200">{s.open_positions}</div>
                  </div>
                  <div>
                    <div className="text-slate-500">Queued</div>
                    <div className="font-bold text-slate-200">{s.pending_orders}</div>
                  </div>
                </div>
                <p className="mt-2 line-clamp-2 text-[10px] text-slate-500">{s.description}</p>
              </button>
            ))}
        </div>

        <div className="mt-5">
          <div className="mb-2 flex flex-wrap items-center gap-3 text-[11px]">
            {series.map((s) => (
              <span key={s.id} className="inline-flex items-center gap-1 text-slate-300">
                <span className="h-2 w-3 rounded-sm" style={{ background: STRAT_COLORS[s.id] }} /> {s.name}
              </span>
            ))}
          </div>
          <EquityChart series={series} />
        </div>
      </div>

      {/* SIGNAL QUALITY LEDGER */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
          <Target className="h-4 w-4 text-cyan-400" /> Signal Quality Ledger (top-10 signals per model per day, traded or not)
        </h3>
        <p className="mt-0.5 text-xs text-slate-400">Average realized return and hit rate from the next open, measured at each horizon once it has actually happened.</p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-2">Model</th>
                <th className="py-2 px-2">Signals</th>
                {[1, 3, 5, 10, 20].map((h) => (
                  <th key={h} className="py-2 px-2">+{h}D avg / hit</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {strategies.map((s) => (
                <tr key={s.id}>
                  <td className="py-2 pr-2">
                    <span className="inline-flex items-center gap-1.5 font-bold text-white">
                      <span className="h-2 w-2 rounded-full" style={{ background: STRAT_COLORS[s.id] }} />
                      {s.name}
                    </span>
                  </td>
                  <td className="py-2 px-2 font-mono-num text-slate-300">
                    {s.signal_quality.signals} <span className="text-slate-500">({s.signal_quality.filled} live)</span>
                  </td>
                  {[1, 3, 5, 10, 20].map((h) => {
                    const avg = s.signal_quality[`avg_${h}d`] as number | null
                    const hit = s.signal_quality[`hit_${h}d`] as number | null
                    const n = s.signal_quality[`n_${h}d`] as number | null
                    return (
                      <td key={h} className="py-2 px-2 font-mono-num">
                        {n ? (
                          <>
                            <span className={tone(avg)}>{pct(avg)}</span>
                            <span className="text-slate-500"> · {hit}% ({n})</span>
                          </>
                        ) : (
                          <span className="text-slate-600">pending</span>
                        )}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* POSITIONS / PENDING / CLOSED */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
            <Activity className="h-4 w-4 text-emerald-400" /> Paper Book {stratFilter !== 'ALL' && <span className="text-xs text-lime-300">· {strategies.find((s) => s.id === stratFilter)?.name}</span>}
          </h3>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={stratFilter}
              onChange={(e) => setStratFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
            >
              <option value="ALL">All models</option>
              {strategies.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
              {([
                ['positions', `Open (${positions.length})`],
                ['pending', `Queued for Next Open (${pending.length})`],
                ['closed', `Closed (${closed.length})`],
              ] as const).map(([k, lbl]) => (
                <button
                  key={k}
                  onClick={() => setTradeTab(k)}
                  className={`rounded-md px-2.5 py-1 transition ${tradeTab === k ? 'bg-emerald-500/20 text-emerald-200' : 'text-slate-400 hover:text-slate-200'}`}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-3 overflow-x-auto">
          {tradeTab === 'positions' && (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-2">Symbol</th>
                  <th className="py-2 px-2">Model</th>
                  <th className="py-2 px-2">Entry</th>
                  <th className="py-2 px-2">Last</th>
                  <th className="py-2 px-2">SL / Target</th>
                  <th className="py-2 px-2">Held</th>
                  <th className="py-2 pl-2 text-right">Unrealized</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {positions.map((p) => (
                  <tr key={`${p.strategy}-${p.symbol}`}>
                    <td className="py-2 pr-2">
                      <button onClick={() => onSelectStock(p.symbol)} className="font-bold text-white hover:text-lime-300">{p.symbol}</button>
                      <div className="text-[10px] text-slate-500">{p.note}</div>
                    </td>
                    <td className="py-2 px-2 text-[11px]" style={{ color: STRAT_COLORS[p.strategy] }}>{p.strategy_name}</td>
                    <td className="py-2 px-2 font-mono-num text-slate-300">₹{p.entry_price} <span className="text-slate-500">× {p.qty}</span><div className="text-[10px] text-slate-500">{p.entry_date}</div></td>
                    <td className="py-2 px-2 font-mono-num text-white">₹{p.last_price}</td>
                    <td className="py-2 px-2 font-mono-num"><span className="text-rose-300">₹{p.stop_loss}</span> / <span className="text-emerald-300">₹{p.target}</span></td>
                    <td className="py-2 px-2 font-mono-num text-slate-300">{p.days_held}/{p.max_hold}d</td>
                    <td className={`py-2 pl-2 text-right font-mono-num font-bold ${tone(p.unrealized_pct)}`}>
                      {pct(p.unrealized_pct)}<div className="text-[10px] font-normal">{fmtInr(p.unrealized_pnl)}</div>
                    </td>
                  </tr>
                ))}
                {positions.length === 0 && (
                  <tr><td colSpan={7} className="py-6 text-center text-xs text-slate-500">No open paper positions yet — queued orders fill at the next session open.</td></tr>
                )}
              </tbody>
            </table>
          )}

          {tradeTab === 'pending' && (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-2">Symbol</th>
                  <th className="py-2 px-2">Model</th>
                  <th className="py-2 px-2">Signal Date</th>
                  <th className="py-2 px-2">Ref Price</th>
                  <th className="py-2 px-2">SL / Target</th>
                  <th className="py-2 px-2">Max Hold</th>
                  <th className="py-2 pl-2">Why</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {pending.map((o) => (
                  <tr key={`${o.strategy}-${o.symbol}`}>
                    <td className="py-2 pr-2"><button onClick={() => onSelectStock(o.symbol)} className="font-bold text-white hover:text-lime-300">{o.symbol}</button></td>
                    <td className="py-2 px-2 text-[11px]" style={{ color: STRAT_COLORS[o.strategy] }}>{o.strategy_name}</td>
                    <td className="py-2 px-2 font-mono-num text-slate-300">{o.signal_date}</td>
                    <td className="py-2 px-2 font-mono-num text-white">₹{o.ref_price}</td>
                    <td className="py-2 px-2 font-mono-num"><span className="text-rose-300">₹{o.stop_loss}</span> / <span className="text-emerald-300">₹{o.target}</span></td>
                    <td className="py-2 px-2 font-mono-num text-slate-300">{o.max_hold}d</td>
                    <td className="py-2 pl-2 text-[11px] text-slate-400">
                      {o.note}
                      {o.timing_note && <div className="text-teal-300">{o.timing_note}</div>}
                      {o.limit_price ? <div className="text-teal-300">Limit ₹{o.limit_price}</div> : null}
                    </td>
                  </tr>
                ))}
                {pending.length === 0 && (
                  <tr><td colSpan={7} className="py-6 text-center text-xs text-slate-500">No queued orders.</td></tr>
                )}
              </tbody>
            </table>
          )}

          {tradeTab === 'closed' && (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-2">Symbol</th>
                  <th className="py-2 px-2">Model</th>
                  <th className="py-2 px-2">Entry → Exit</th>
                  <th className="py-2 px-2">Reason</th>
                  <th className="py-2 px-2">Days</th>
                  <th className="py-2 pl-2 text-right">Return</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {closed.map((t, i) => (
                  <tr key={`${t.strategy}-${t.symbol}-${t.exit_date}-${i}`}>
                    <td className="py-2 pr-2"><button onClick={() => onSelectStock(t.symbol)} className="font-bold text-white hover:text-lime-300">{t.symbol}</button></td>
                    <td className="py-2 px-2 text-[11px]" style={{ color: STRAT_COLORS[t.strategy] }}>{t.strategy_name}</td>
                    <td className="py-2 px-2 font-mono-num text-slate-300">₹{t.entry_price} ({t.entry_date}) → ₹{t.exit_price} ({t.exit_date})</td>
                    <td className={`py-2 px-2 text-[11px] font-semibold ${t.reason === 'Target' ? 'text-emerald-300' : t.reason === 'Stop-Loss' ? 'text-rose-300' : 'text-slate-300'}`}>{t.reason}</td>
                    <td className="py-2 px-2 font-mono-num text-slate-300">{t.days_held}</td>
                    <td className={`py-2 pl-2 text-right font-mono-num font-bold ${tone(t.ret_pct)}`}>{pct(t.ret_pct)}<div className="text-[10px] font-normal">{fmtInr(t.pnl)}</div></td>
                  </tr>
                ))}
                {closed.length === 0 && (
                  <tr><td colSpan={6} className="py-6 text-center text-xs text-slate-500">No closed paper trades yet.</td></tr>
                )}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* FULL-STACK 8-LOOP SELF-LEARNING BEAST */}
      {evo && (
        <div className="rounded-2xl border border-emerald-500/35 bg-gradient-to-br from-[#071A14] via-[#0C1324] to-[#120A1E] p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
                  <Flame className="h-4 w-4 text-emerald-300" /> Artha Self-Learning Beast · Gen {evo.generation}
                </h3>
                {beast && (
                  <span className="rounded-full border border-fuchsia-400/40 bg-fuchsia-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-black text-fuchsia-200">
                    Beast IQ {beast.beast_iq}/100
                  </span>
                )}
                <span className="rounded-full border border-emerald-400/40 bg-emerald-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-emerald-200">
                  {evo.loops_active}/{evo.loops_total} Closed Loops Armed
                </span>
              </div>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                Every layer of Artha evolves automatically after 15:45 IST with strict Champion-vs-Challenger out-of-sample (OOS) adoption gates,
                Episodic Market Memory, Model Darwinism (alpha-decay auto-muting), and Adaptive Execution Rules.
              </p>
            </div>
            <button
              onClick={handleEvolveNow}
              disabled={evolving}
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${evolving ? 'animate-spin' : ''}`} />
              {evolving ? 'Evolving Beast...' : 'Evolve Beast Now'}
            </button>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
            {/* Loop 1: Committee Chair */}
            {evo.loops.committee_chair && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-amber-200">1. Committee Chair Weights</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-num text-[10px] text-slate-300">
                    {evo.loops.committee_chair.adopted ? `v${evo.loops.committee_chair.version} active` : evo.loops.committee_chair.status}
                  </span>
                </div>
                <div className="mt-1.5 font-mono-num text-xs text-white">
                  {evo.loops.committee_chair.n_votes}/{evo.loops.committee_chair.min_votes_required} graded votes · {evo.loops.committee_chair.n_days}/{evo.loops.committee_chair.min_days_required}d
                </div>
                <p className="mt-1 text-[10px] text-slate-400">{evo.loops.committee_chair.reason}</p>
              </div>
            )}

            {/* Loop 2: Omni-ML Meta-Stacker */}
            {evo.loops.omni_meta && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-violet-200">2. Omni-ML Layer-2 Weights</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-num text-[10px] text-slate-300">
                    {evo.loops.omni_meta.adopted ? `v${evo.loops.omni_meta.version} active` : evo.loops.omni_meta.status}
                  </span>
                </div>
                <div className="mt-1.5 font-mono-num text-xs text-white">
                  {evo.loops.omni_meta.final_labels}/{evo.loops.omni_meta.min_labels_required} 20D labels · {evo.loops.omni_meta.snapshot_days}/{evo.loops.omni_meta.min_dates_required}d
                </div>
                <p className="mt-1 text-[10px] text-slate-400">{evo.loops.omni_meta.reason}</p>
              </div>
            )}

            {/* Loop 3: RL Contextual Bandit */}
            {evo.loops.rl_bandit && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-yellow-200">3. RL Contextual Bandit (LinUCB)</span>
                  <span className="rounded bg-yellow-500/15 px-1.5 py-0.5 font-mono-num text-[10px] text-yellow-200">Live Online</span>
                </div>
                <div className="mt-1.5 font-mono-num text-xs text-white">
                  {evo.loops.rl_bandit.total_arm_updates} arm updates · top: {evo.loops.rl_bandit.top_arm} ({evo.loops.rl_bandit.top_arm_weight_pct}%)
                </div>
                <p className="mt-1 text-[10px] text-slate-400">Updates every close in {evo.loops.rl_bandit.regime} regime (γ=0.985).</p>
              </div>
            )}

            {/* Loop 4: Layer-1 Swing ML */}
            {evo.loops.layer1_swing_ml && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-emerald-200">4. Layer-1 Swing Ensemble (50 feat)</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-num text-[10px] text-slate-300">
                    Weekly Auto-Retrain
                  </span>
                </div>
                <div className="mt-1.5 font-mono-num text-xs text-white">
                  OOS AUC: {evo.loops.layer1_swing_ml.oos_auc ?? '—'} · age {evo.loops.layer1_swing_ml.age_days}d / {evo.loops.layer1_swing_ml.retrain_cadence_days}d
                </div>
                <p className="mt-1 text-[10px] text-slate-400">{evo.loops.layer1_swing_ml.detail}</p>
              </div>
            )}

            {/* Loop 5: Parametric Rolling */}
            {evo.loops.parametric_rolling && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-cyan-200">5. Global Echo Ridge + SDE Lab</span>
                  <span className="rounded bg-cyan-500/15 px-1.5 py-0.5 font-mono-num text-[10px] text-cyan-200">Daily Rolling</span>
                </div>
                <div className="mt-1.5 font-mono-num text-xs text-white">
                  {evo.loops.parametric_rolling.sde_stocks_fitted} SDE equations · {evo.loops.parametric_rolling.global_echo_mode}
                </div>
                <p className="mt-1 text-[10px] text-slate-400">Refits US+Asia Ridge at 09:00 IST &amp; GARCH+Jump SDEs daily.</p>
              </div>
            )}

            {/* Loop 6: Exit Geometry */}
            {evo.loops.exit_geometry && (
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-pink-200">6. Stop / Target / Hold Telemetry</span>
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-num text-[10px] text-slate-300">
                    {evo.loops.exit_geometry.closed_trades}/{evo.loops.exit_geometry.min_required} trades
                  </span>
                </div>
                <div className="mt-1.5 font-mono-num text-xs text-white">Status: {evo.loops.exit_geometry.status}</div>
                <p className="mt-1 text-[10px] text-slate-400">{evo.loops.exit_geometry.suggestion}</p>
              </div>
            )}

            {/* Loop 7: PyTorch Neural Price Net Feedback Backprop */}
            {evo.loops.neural_price_backprop && (
              <div className="rounded-xl border border-fuchsia-500/30 bg-fuchsia-950/15 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-fuchsia-200">7. PyTorch Neural Price Backprop</span>
                  <span className="rounded bg-fuchsia-500/20 px-1.5 py-0.5 font-mono-num text-[10px] text-fuchsia-200">
                    v{evo.loops.neural_price_backprop.weight_version} ({evo.loops.neural_price_backprop.updates_applied} adj)
                  </span>
                </div>
                <div className="mt-1.5 font-mono-num text-xs text-white">
                  {evo.loops.neural_price_backprop.total_logged} logged · {evo.loops.neural_price_backprop.pending_for_backprop}/{evo.loops.neural_price_backprop.min_feedback_required} ready
                </div>
                <p className="mt-1 text-[10px] text-slate-400">{evo.loops.neural_price_backprop.reason}</p>
              </div>
            )}

            {/* Loop 8: Beast Model Darwinism & Adaptive Execution */}
            {evo.loops.beast_darwinism_exec && (
              <div className="rounded-xl border border-emerald-500/35 bg-emerald-950/20 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-emerald-200">8. Darwinism &amp; Adaptive Rules</span>
                  <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 font-mono-num text-[10px] text-emerald-200">
                    Rule v{evo.loops.beast_darwinism_exec.exec_version}
                  </span>
                </div>
                <div className="mt-1.5 font-mono-num text-xs text-white">
                  {evo.loops.beast_darwinism_exec.episodes_indexed} episodes · {evo.loops.beast_darwinism_exec.thriving_models} thriving · {evo.loops.beast_darwinism_exec.muted_models} muted
                </div>
                <p className="mt-1 text-[10px] text-slate-400">{evo.loops.beast_darwinism_exec.reason}</p>
              </div>
            )}

            {/* Loop 9: Genetic Algorithm Strategy DNA */}
            {evo.loops.genetic_evolution && (
              <div className="rounded-xl border border-lime-500/35 bg-lime-950/20 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-lime-200">9. Genetic Algorithm DNA</span>
                  <span className="rounded bg-lime-500/20 px-1.5 py-0.5 font-mono-num text-[10px] text-lime-200">
                    Apex v{evo.loops.genetic_evolution.champion_version}
                  </span>
                </div>
                <div className="mt-1.5 font-mono-num text-xs text-white">
                  OOS Sharpe {evo.loops.genetic_evolution.oos_sharpe ?? '—'} · α {evo.loops.genetic_evolution.oos_alpha_pct !== null && evo.loops.genetic_evolution.oos_alpha_pct !== undefined ? `${evo.loops.genetic_evolution.oos_alpha_pct >= 0 ? '+' : ''}${evo.loops.genetic_evolution.oos_alpha_pct}%` : '—'}
                </div>
                <p className="mt-1 text-[10px] text-slate-400">{evo.loops.genetic_evolution.reason}</p>
              </div>
            )}
          </div>

          {/* BEAST CORE: EPISODIC MEMORY + MODEL DARWINISM + ADAPTIVE EXECUTION */}
          {beast && (
            <div className="mt-5 space-y-4">
              {/* A. Episodic Market Memory ("Déjà Vu Regime Matcher") */}
              {beast.episodic_memory?.ready && (
                <div className="rounded-xl border border-cyan-500/25 bg-slate-950/70 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h4 className="flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-cyan-200">
                        <History className="h-3.5 w-3.5 text-cyan-300" /> Episodic Market Memory · Déjà Vu Regime Matcher
                      </h4>
                      <p className="mt-1 text-xs text-slate-300">{beast.episodic_memory.summary}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 font-mono-num text-[11px]">
                      <span className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-slate-300">
                        {beast.episodic_memory.episodes_indexed} sessions indexed
                      </span>
                      <span className={`rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 font-bold ${tone(beast.episodic_memory.avg_nifty_5d_pct)}`}>
                        Twin +5D: {pct(beast.episodic_memory.avg_nifty_5d_pct)}
                      </span>
                      <span className={`rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 font-bold ${tone(beast.episodic_memory.avg_nifty_10d_pct)}`}>
                        Twin +10D: {pct(beast.episodic_memory.avg_nifty_10d_pct)} ({beast.episodic_memory.positive_10d_rate_pct}% up)
                      </span>
                    </div>
                  </div>

                  {/* Favored & Lagging Sectors */}
                  <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px]">
                    <span className="font-semibold text-slate-400">Next-10D Twin Winners:</span>
                    {(beast.episodic_memory.favored_sectors ?? []).map((s) => (
                      <span key={s.id} className="rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-0.5 font-mono-num font-bold text-emerald-200">
                        {s.name} {pct(s.avg_10d_pct, 1)}
                      </span>
                    ))}
                    <span className="ml-2 font-semibold text-slate-400">Laggards:</span>
                    {(beast.episodic_memory.lagging_sectors ?? []).map((s) => (
                      <span key={s.id} className="rounded-full border border-rose-500/35 bg-rose-500/10 px-2.5 py-0.5 font-mono-num font-bold text-rose-200">
                        {s.name} {pct(s.avg_10d_pct, 1)}
                      </span>
                    ))}
                  </div>

                  {/* Top-5 Historical Regime Twins */}
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                          <th className="py-1.5 pr-2">Historical Twin Date</th>
                          <th className="py-1.5 px-2">DNA Match</th>
                          <th className="py-1.5 px-2">Regime / VIX</th>
                          <th className="py-1.5 px-2 text-right">NIFTY +5D</th>
                          <th className="py-1.5 px-2 text-right">NIFTY +10D</th>
                          <th className="py-1.5 px-2">Top Winning Sector (+10D)</th>
                          <th className="py-1.5 pl-2">Lagging Sector (+10D)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {(beast.episodic_memory.twins ?? []).map((tw) => (
                          <tr key={tw.date}>
                            <td className="py-1.5 pr-2 font-mono-num font-bold text-white">{tw.date}</td>
                            <td className="py-1.5 px-2 font-mono-num font-bold text-cyan-300">{tw.similarity_pct.toFixed(1)}%</td>
                            <td className="py-1.5 px-2 text-[11px] text-slate-300">
                              {tw.regime} <span className="font-mono-num text-slate-500">· VIX {tw.vix}</span>
                            </td>
                            <td className={`py-1.5 px-2 text-right font-mono-num font-bold ${tone(tw.nifty_fwd_5d_pct)}`}>{pct(tw.nifty_fwd_5d_pct)}</td>
                            <td className={`py-1.5 px-2 text-right font-mono-num font-bold ${tone(tw.nifty_fwd_10d_pct)}`}>{pct(tw.nifty_fwd_10d_pct)}</td>
                            <td className="py-1.5 px-2 font-mono-num text-[11px] text-emerald-300">{tw.top_winner_10d}</td>
                            <td className="py-1.5 pl-2 font-mono-num text-[11px] text-rose-300">{tw.top_loser_10d}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* B. Model Darwinism + C. Adaptive Execution Policy */}
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
                {/* Model Darwinism Survival Table (2 cols) */}
                {beast.darwinism && (
                  <div className="rounded-xl border border-amber-500/25 bg-slate-950/70 p-4 xl:col-span-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-amber-200">
                        <Dna className="h-3.5 w-3.5 text-amber-300" /> Signal &amp; Model Darwinism (Survival of the Fittest)
                      </h4>
                      <span className="font-mono-num text-[10px] text-slate-400">
                        {beast.darwinism.models_tracked} tracked · {beast.darwinism.thriving_count} thriving · {beast.darwinism.muted_count} muted
                      </span>
                    </div>
                    <div className="mt-2.5 overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                            <th className="py-1.5 pr-2">Engine / Bot</th>
                            <th className="py-1.5 px-2">Fitness</th>
                            <th className="py-1.5 px-2">State</th>
                            <th className="py-1.5 px-2 text-right">Trust</th>
                            <th className="py-1.5 px-2 text-right">Live α</th>
                            <th className="py-1.5 pl-2">Telemetry / OOS Gate</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/60">
                          {beast.darwinism.models.map((m) => {
                            const badgeCls =
                              m.status === 'Thriving'
                                ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
                                : m.status === 'Adapting'
                                  ? 'border-cyan-500/40 bg-cyan-500/15 text-cyan-200'
                                  : m.status.includes('Muted')
                                    ? 'border-rose-500/40 bg-rose-500/15 text-rose-200'
                                    : 'border-amber-500/40 bg-amber-500/15 text-amber-200'
                            return (
                              <tr key={m.id}>
                                <td className="py-1.5 pr-2">
                                  <span className="inline-flex items-center gap-1.5 font-semibold text-white">
                                    <span className="h-2 w-2 rounded-full" style={{ background: STRAT_COLORS[m.id] ?? '#94a3b8' }} />
                                    {m.name}
                                  </span>
                                </td>
                                <td className="py-1.5 px-2">
                                  <div className="flex items-center gap-1.5">
                                    <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
                                      <div
                                        className={`h-full rounded-full ${m.fitness >= 64 ? 'bg-emerald-400' : m.fitness >= 48 ? 'bg-cyan-400' : 'bg-amber-400'}`}
                                        style={{ width: `${Math.min(100, m.fitness)}%` }}
                                      />
                                    </div>
                                    <span className="font-mono-num text-[11px] font-bold text-white">{m.fitness}</span>
                                  </div>
                                </td>
                                <td className="py-1.5 px-2">
                                  <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${badgeCls}`}>{m.status}</span>
                                </td>
                                <td className={`py-1.5 px-2 text-right font-mono-num font-bold ${m.trust_multiplier > 1 ? 'text-emerald-300' : m.trust_multiplier < 1 ? 'text-amber-300' : 'text-slate-300'}`}>
                                  ×{m.trust_multiplier.toFixed(2)}
                                </td>
                                <td className={`py-1.5 px-2 text-right font-mono-num ${tone(m.alpha_vs_nifty_pct)}`}>
                                  {pct(m.alpha_vs_nifty_pct)}
                                </td>
                                <td className="py-1.5 pl-2 text-[10px] text-slate-400">{m.oos_note}</td>
                              </tr>
                            )
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* Adaptive Execution Policy (1 col) */}
                {beast.execution_policy && (
                  <div className="rounded-xl border border-emerald-500/25 bg-slate-950/70 p-4">
                    <div className="flex items-center justify-between gap-2">
                      <h4 className="flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-emerald-200">
                        <ShieldCheck className="h-3.5 w-3.5 text-emerald-300" /> Adaptive Execution Policy
                      </h4>
                      <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono-num text-[10px] font-bold text-emerald-200">
                        v{beast.execution_policy.version}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-400">
                      Live trade-execution DNA governing stop buffers, hold window &amp; pre-open gap chasing across the arena.
                    </p>
                    <div className="mt-3 grid grid-cols-2 gap-2">
                      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5">
                        <div className="text-[10px] uppercase text-slate-500">Stop Buffer</div>
                        <div className="font-mono-num text-sm font-black text-white">{beast.execution_policy.stop_atr_mult}× ATR</div>
                      </div>
                      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5">
                        <div className="text-[10px] uppercase text-slate-500">Target R/R</div>
                        <div className="font-mono-num text-sm font-black text-white">{beast.execution_policy.target_rr}:1</div>
                      </div>
                      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5">
                        <div className="text-[10px] uppercase text-slate-500">Max Hold</div>
                        <div className="font-mono-num text-sm font-black text-white">{beast.execution_policy.default_max_hold} days</div>
                      </div>
                      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2.5">
                        <div className="text-[10px] uppercase text-slate-500">Gap Chase Guard</div>
                        <div className="font-mono-num text-sm font-black text-white">≥ +{beast.execution_policy.gap_chase_threshold_pct}%</div>
                      </div>
                    </div>
                    <div className="mt-3">
                      <div className="flex items-center justify-between font-mono-num text-[10px] text-slate-400">
                        <span>Closed Trades Sample</span>
                        <span>
                          {beast.execution_policy.closed_trades ?? 0} / {beast.execution_policy.min_required ?? 30}
                        </span>
                      </div>
                      <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                        <div
                          className="h-full rounded-full bg-emerald-400"
                          style={{
                            width: `${Math.min(
                              100,
                              ((beast.execution_policy.closed_trades ?? 0) / (beast.execution_policy.min_required ?? 30)) * 100
                            )}%`,
                          }}
                        />
                      </div>
                      <p className="mt-2 text-[10px] text-slate-400">{beast.execution_policy.reason}</p>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          {evo.changelog.length > 0 && (
            <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 text-[11px]">
              <div className="font-bold uppercase tracking-wider text-[10px] text-slate-400">Evolution Changelog</div>
              <div className="mt-1 space-y-1">
                {evo.changelog.slice(0, 5).map((ev, i) => (
                  <div key={`${ev.at}-${i}`} className="flex flex-wrap items-center gap-2 text-slate-300">
                    <span className="font-mono-num text-[10px] text-slate-500">{ev.at.slice(0, 10)}</span>
                    <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-bold text-emerald-200">{ev.loop}</span>
                    <span>{ev.detail}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* RL CONTEXTUAL BANDIT META-ALLOCATOR */}
      {rl && (
        <div className="rounded-2xl border border-yellow-500/30 bg-gradient-to-br from-[#17160A] via-[#0C1324] to-[#0A1020] p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
                <Bot className="h-4 w-4 text-yellow-300" /> Bot #9 · RL Contextual Bandit Policy ({rl.algorithm})
              </h3>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                Reads the daily 6D market regime context (HMM bull prob, India VIX, NIFTY 20D trend, Fluid breadth, Global cue) and dynamically
                allocates across the 8 base bots by learned regime alpha + UCB exploration bonus (γ={rl.gamma}, α={rl.alpha}). Updates every close from realized daily alpha vs NIFTYBEES.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full border border-yellow-400/40 bg-yellow-500/15 px-2.5 py-0.5 font-mono-num text-[11px] font-bold text-yellow-200">
                Regime: {rl.current_context.label}
              </span>
              <span className="rounded-full border border-slate-700 bg-slate-900 px-2.5 py-0.5 text-[11px] font-semibold text-slate-300">
                {rl.phase} · {rl.sessions_learned}d ({rl.total_arm_updates} arm updates)
              </span>
            </div>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2">
              <div className="text-[10px] uppercase text-slate-500">HMM Bull Prob</div>
              <div className="font-mono-num text-sm font-bold text-white">{rl.current_context.raw.hmm_bull_prob_pct}%</div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2">
              <div className="text-[10px] uppercase text-slate-500">India VIX</div>
              <div className="font-mono-num text-sm font-bold text-white">{rl.current_context.raw.india_vix}</div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2">
              <div className="text-[10px] uppercase text-slate-500">NIFTY 20D Trend</div>
              <div className={`font-mono-num text-sm font-bold ${tone(rl.current_context.raw.nifty_20d_pct)}`}>{pct(rl.current_context.raw.nifty_20d_pct)}</div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2">
              <div className="text-[10px] uppercase text-slate-500">Fluid Breadth</div>
              <div className={`font-mono-num text-sm font-bold ${tone(rl.current_context.raw.fluid_breadth)}`}>
                {rl.current_context.raw.fluid_breadth >= 0 ? '+' : ''}{rl.current_context.raw.fluid_breadth.toFixed(2)}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2">
              <div className="text-[10px] uppercase text-slate-500">Global Echo Cue</div>
              <div className={`font-mono-num text-sm font-bold ${tone(rl.current_context.raw.global_cue_pct)}`}>{pct(rl.current_context.raw.global_cue_pct)}</div>
            </div>
          </div>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-1.5 pr-2">Arm (Base Bot)</th>
                  <th className="py-1.5 px-2">Policy Weight</th>
                  <th className="py-1.5 px-2 text-right">Expected μ</th>
                  <th className="py-1.5 px-2 text-right">Explore +u</th>
                  <th className="py-1.5 px-2 text-right">UCB Score</th>
                  <th className="py-1.5 px-2 text-right">Avg Reward</th>
                  <th className="py-1.5 pl-2 text-right">Alpha Win</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {rl.arms.map((a) => (
                  <tr key={a.arm}>
                    <td className="py-1.5 pr-2">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-white">
                        <span className="h-2 w-2 rounded-full" style={{ background: STRAT_COLORS[a.arm] ?? '#94a3b8' }} />
                        {a.label}
                      </span>
                    </td>
                    <td className="py-1.5 px-2">
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-24 overflow-hidden rounded-full bg-slate-800">
                          <div className="h-full rounded-full bg-yellow-400" style={{ width: `${Math.min(100, a.weight_pct * 3)}%` }} />
                        </div>
                        <span className="font-mono-num font-bold text-yellow-200">{a.weight_pct.toFixed(1)}%</span>
                      </div>
                    </td>
                    <td className={`py-1.5 px-2 text-right font-mono-num ${tone(a.expected_reward)}`}>
                      {a.expected_reward >= 0 ? '+' : ''}{a.expected_reward.toFixed(3)}
                    </td>
                    <td className="py-1.5 px-2 text-right font-mono-num text-cyan-300">+{a.exploration_bonus.toFixed(3)}</td>
                    <td className="py-1.5 px-2 text-right font-mono-num font-bold text-white">{a.ucb_score.toFixed(3)}</td>
                    <td className={`py-1.5 px-2 text-right font-mono-num ${tone(a.avg_reward)}`}>
                      {a.pulls > 0 ? `${a.avg_reward >= 0 ? '+' : ''}${a.avg_reward.toFixed(3)}` : '—'}
                    </td>
                    <td className="py-1.5 pl-2 text-right font-mono-num text-slate-300">
                      {a.win_rate_pct !== null ? `${a.win_rate_pct}% (${a.pulls})` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {rl.recent_updates.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
              <span className="font-semibold text-slate-300">Recent RL Reward Updates:</span>
              {rl.recent_updates.slice(0, 5).map((u) => (
                <span key={u.date} className="rounded-md border border-slate-800 bg-slate-950/70 px-2 py-0.5 font-mono-num">
                  {u.date} · best: <span className="text-yellow-300">{u.best_arm ?? '—'}</span>
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* SELF-LEARNING FEEDBACK LOOP */}
      {fb && (
        <div className="rounded-2xl border border-violet-500/25 bg-[#0C1324] p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
                <Brain className="h-4 w-4 text-violet-400" /> Self-Learning Loop · Omni-ML Engine Weights
              </h3>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                Label: {fb.label_definition}. New weights are adopted only if they beat the current weights on the newest 30% of days (log-loss).
              </p>
            </div>
            <span
              className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${
                fb.weights_adopted ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200' : 'border-slate-700 bg-slate-900 text-slate-300'
              }`}
            >
              {fb.weights_adopted ? `Learned weights v${fb.weights_version} active` : 'Hand-calibrated weights active'}
            </span>
          </div>

          {/* Progress */}
          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-[10px] uppercase text-slate-400">Resolved Outcome Labels</div>
              <div className="mt-1 font-mono-num text-lg font-black text-white">
                {fb.final_labels} <span className="text-xs text-slate-500">/ {fb.min_labels_required}</span>
              </div>
              <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div className="h-full rounded-full bg-violet-400" style={{ width: `${Math.min(100, (fb.final_labels / fb.min_labels_required) * 100)}%` }} />
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-[10px] uppercase text-slate-400">Daily Snapshots Logged</div>
              <div className="mt-1 font-mono-num text-lg font-black text-white">
                {fb.snapshot_days} <span className="text-xs text-slate-500">/ {fb.min_dates_required} days</span>
              </div>
              <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div className="h-full rounded-full bg-cyan-400" style={{ width: `${Math.min(100, (fb.snapshot_days / fb.min_dates_required) * 100)}%` }} />
              </div>
              <div className="mt-1 text-[10px] text-slate-500">{fb.snapshot_rows.toLocaleString('en-IN')} stock-day rows</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-[10px] uppercase text-slate-400">Brier Score (lower = better)</div>
              <div className="mt-1 font-mono-num text-lg font-black text-white">{fb.brier_score ?? '—'}</div>
              <div className="mt-1 text-[10px] text-slate-500">
                +5D top-signal avg: <span className={tone(fb.fwd_5d.avg_top_pct)}>{pct(fb.fwd_5d.avg_top_pct)}</span> ({fb.fwd_5d.n_top})
              </div>
            </div>
          </div>
          <p className="mt-2 text-[11px] text-slate-400">{fb.learning_reason}</p>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div>
              <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">Engine Weights &amp; Realized Lift</h4>
              <table className="mt-2 w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-500">
                    <th className="py-1.5 pr-2">Engine</th>
                    <th className="py-1.5 px-2">Weight</th>
                    <th className="py-1.5 px-2">Hit when bullish</th>
                    <th className="py-1.5 pl-2 text-right">Lift</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {fb.active_multipliers.map((m) => {
                    const lift = fb.engine_lift.find((e) => e.engine === m.engine)
                    return (
                      <tr key={m.engine}>
                        <td className="py-1.5 pr-2 text-slate-200">{m.label}</td>
                        <td className={`py-1.5 px-2 font-mono-num font-bold ${m.multiplier > 1.02 ? 'text-emerald-300' : m.multiplier < 0.98 ? 'text-rose-300' : 'text-slate-300'}`}>
                          ×{m.multiplier.toFixed(2)}
                        </td>
                        <td className="py-1.5 px-2 font-mono-num text-slate-300">
                          {lift?.hit_when_bullish_pct !== null && lift?.hit_when_bullish_pct !== undefined ? `${lift.hit_when_bullish_pct}% (${lift.n_bullish})` : '—'}
                        </td>
                        <td className={`py-1.5 pl-2 text-right font-mono-num ${tone(lift?.lift_pts ?? null)}`}>
                          {lift?.lift_pts !== null && lift?.lift_pts !== undefined ? `${lift.lift_pts >= 0 ? '+' : ''}${lift.lift_pts} pts` : '—'}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <div>
              <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-400">Calibration: Predicted vs Realized</h4>
              <table className="mt-2 w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-500">
                    <th className="py-1.5 pr-2">Omni Bucket</th>
                    <th className="py-1.5 px-2">Count</th>
                    <th className="py-1.5 px-2">Predicted</th>
                    <th className="py-1.5 pl-2 text-right">Realized Hit</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {fb.calibration.map((c) => (
                    <tr key={c.bucket}>
                      <td className="py-1.5 pr-2 text-slate-200">{c.bucket}</td>
                      <td className="py-1.5 px-2 font-mono-num text-slate-300">{c.count}</td>
                      <td className="py-1.5 px-2 font-mono-num text-slate-300">{c.avg_predicted_pct !== null ? `${c.avg_predicted_pct}%` : '—'}</td>
                      <td className="py-1.5 pl-2 text-right font-mono-num font-bold text-white">{c.realized_hit_pct !== null ? `${c.realized_hit_pct}%` : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
