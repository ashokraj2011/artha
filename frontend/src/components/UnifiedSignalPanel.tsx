import { Fragment, useCallback, useEffect, useMemo, useState } from 'react'
import { Layers, RefreshCw, Repeat, Scale, ShieldAlert, Trophy } from 'lucide-react'
import { fetchUnifiedSignal } from '../api'
import type { UnifiedSignalData, UnifiedStockRow } from '../types'
import { WeeklyRotatorCard } from './WeeklyRotatorCard'

interface UnifiedSignalPanelProps {
  onSelectStock: (symbol: string) => void
}

type Filter = 'buys' | 'holdings' | 'all' | 'avoid' | 'gated'

const ACTION_STYLE: Record<string, string> = {
  'Strong Buy': 'border-emerald-400/60 bg-emerald-500/20 text-emerald-100',
  Buy: 'border-lime-400/50 bg-lime-500/15 text-lime-200',
  'Short-Term Pop Only': 'border-sky-400/45 bg-sky-500/15 text-sky-200',
  Neutral: 'border-slate-600 bg-slate-800/80 text-slate-200',
  Weak: 'border-amber-500/45 bg-amber-500/15 text-amber-200',
  Avoid: 'border-rose-500/50 bg-rose-500/20 text-rose-200',
  Vetoed: 'border-rose-400/60 bg-rose-600/25 text-rose-100',
  'IPS Excluded': 'border-slate-500 bg-slate-800 text-slate-300',
  Illiquid: 'border-slate-500 bg-slate-900 text-slate-400',
}

const CAP_STYLE: Record<string, string> = {
  Large: 'bg-sky-500/15 text-sky-200',
  Mid: 'bg-violet-500/15 text-violet-200',
  Small: 'bg-amber-500/15 text-amber-200',
  Micro: 'bg-slate-700/60 text-slate-300',
}

function scoreTone(v: number): string {
  if (v >= 66) return 'text-emerald-300'
  if (v >= 55) return 'text-lime-300'
  if (v >= 45) return 'text-slate-200'
  if (v >= 35) return 'text-amber-300'
  return 'text-rose-300'
}

function Waterfall({ row }: { row: UnifiedStockRow }) {
  const items = [...row.contributions, ...row.tilts.map((t) => ({ label: t.label, points: t.points, head: 'context' as const }))]
  const maxAbs = Math.max(1, ...items.map((c) => Math.abs(c.points)))
  return (
    <div className="space-y-1">
      {items.map((c, i) => (
        <div key={`${c.label}-${i}`} className="grid grid-cols-[180px_1fr_52px] items-center gap-2 text-[11px]">
          <span className="truncate text-slate-300">
            <span className={`mr-1 rounded px-1 py-0.5 text-[9px] font-bold uppercase ${
              c.head === 'short' ? 'bg-sky-500/15 text-sky-300' : c.head === 'swing' ? 'bg-violet-500/15 text-violet-300' : 'bg-amber-500/15 text-amber-300'
            }`}>{c.head === 'context' ? 'ctx' : c.head}</span>
            {c.label}
          </span>
          <div className="relative h-2.5 rounded bg-slate-800/70">
            <div className="absolute inset-y-0 left-1/2 w-px bg-slate-600" />
            <div
              className={`absolute inset-y-0 rounded ${c.points >= 0 ? 'bg-emerald-400' : 'bg-rose-400'}`}
              style={
                c.points >= 0
                  ? { left: '50%', width: `${(Math.abs(c.points) / maxAbs) * 50}%` }
                  : { right: '50%', width: `${(Math.abs(c.points) / maxAbs) * 50}%` }
              }
            />
          </div>
          <span className={`text-right font-mono-num font-bold ${c.points >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
            {c.points >= 0 ? '+' : ''}{c.points.toFixed(1)}
          </span>
        </div>
      ))}
    </div>
  )
}

export function UnifiedSignalPanel({ onSelectStock }: UnifiedSignalPanelProps) {
  const [data, setData] = useState<UnifiedSignalData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<Filter>('buys')
  const [capFilter, setCapFilter] = useState<'ALL' | 'Large' | 'Mid' | 'Small' | 'Micro'>('ALL')
  const [search, setSearch] = useState('')
  const [openSym, setOpenSym] = useState<string | null>(null)
  const [viewMode, setViewMode] = useState<'unified' | 'rotator'>('unified')

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      setData(await fetchUnifiedSignal(refresh))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Unified Signal')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  const rows = useMemo(() => {
    const list = data?.stocks ?? []
    const q = search.trim().toUpperCase()
    return list
      .filter((s) => {
        if (q && !s.symbol.includes(q) && !s.name.toUpperCase().includes(q)) return false
        if (capFilter !== 'ALL' && s.cap_bucket !== capFilter) return false
        if (filter === 'buys') return s.action === 'Strong Buy' || s.action === 'Buy'
        if (filter === 'holdings') return s.owned
        if (filter === 'avoid') return s.action === 'Avoid' || s.action === 'Weak'
        if (filter === 'gated') return s.gates.length > 0 || s.action === 'Short-Term Pop Only'
        return true
      })
      .sort((a, b) => (filter === 'avoid' ? a.aus - b.aus : b.aus - a.aus))
  }, [data, filter, search, capFilter])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-indigo-500/30 bg-[#0C1324] p-10 text-center">
        <Layers className="mx-auto h-8 w-8 animate-pulse text-indigo-400" />
        <div className="mt-3 text-sm font-bold text-white">Fusing 14 engines into the Artha Unified Signal...</div>
      </div>
    )
  }
  if (error && !data) {
    return <div className="rounded-2xl border border-rose-500/35 bg-rose-950/20 p-6 text-center text-xs text-rose-200">{error}</div>
  }
  if (!data) return null

  const ch = data.champion
  const shortEngines = data.engines.filter((e) => e.head === 'short')
  const swingEngines = data.engines.filter((e) => e.head === 'swing')

  return (
    <div className="space-y-6">
      {/* VIEW SWITCHER: UNIFIED SIGNAL vs WEEKLY 3-SLOT ROTATOR */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex rounded-xl border border-slate-800 bg-slate-900/80 p-1 text-xs font-bold">
          <button
            onClick={() => setViewMode('unified')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 transition ${
              viewMode === 'unified'
                ? 'border border-indigo-400/50 bg-indigo-500/20 text-indigo-100'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Layers className="h-3.5 w-3.5" /> Unified Signal (All {data.stocks_scored})
          </button>
          <button
            onClick={() => setViewMode('rotator')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 transition ${
              viewMode === 'rotator'
                ? 'border border-emerald-400/50 bg-emerald-500/20 text-emerald-100'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Repeat className="h-3.5 w-3.5" /> Weekly 3-Slot Rotator (5–10% Swing)
          </button>
        </div>
      </div>

      {viewMode === 'rotator' ? (
        <WeeklyRotatorCard onSelectStock={onSelectStock} />
      ) : (
        <>
      {/* HERO */}
      <div className="rounded-2xl border border-indigo-500/35 bg-gradient-to-br from-[#0E1030] via-[#0C1324] to-[#0A1424] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-indigo-400/45 bg-indigo-500/15">
              <Layers className="h-5 w-5 text-indigo-300" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold tracking-tight text-white">Artha Unified Signal (AUS)</h2>
                <span className="rounded-full border border-indigo-400/40 bg-indigo-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-indigo-200">
                  {data.engines.length} engines · {data.stocks_scored} stocks · evidence-weighted
                </span>
              </div>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                One score per stock. Each engine is weighted by its measured edge (out-of-sample prior, updated by live Paper-Arena results and shrunk
                toward the prior until enough data arrives), discounted when it overlaps other engines, and split into a short-term timing head and a swing
                selection head. Shock vetoes, IPS rules and a ₹{data.liquidity_floor_cr ?? 10} Cr/day liquidity floor are hard gates. Covers NIFTY 500
                (large, mid & small caps) with higher trading costs for smaller caps.
              </p>
            </div>
          </div>
          <button
            onClick={() => load(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-500/45 bg-indigo-500/15 px-3.5 py-2 text-xs font-bold text-indigo-200 hover:bg-indigo-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Fusing...' : 'Recompute'}
          </button>
        </div>

        {/* Champion gate */}
        <div className={`mt-4 flex flex-wrap items-center gap-3 rounded-xl border p-3 text-xs ${
          ch.champion === 'AUS' ? 'border-emerald-500/40 bg-emerald-950/20' : 'border-amber-500/35 bg-amber-950/15'
        }`}>
          <Trophy className={`h-4 w-4 ${ch.champion === 'AUS' ? 'text-emerald-300' : 'text-amber-300'}`} />
          <span className="font-bold text-white">
            Who ranks the CIO&apos;s buys: <span className={ch.champion === 'AUS' ? 'text-emerald-300' : 'text-amber-300'}>{ch.champion}</span>
          </span>
          <span className="text-slate-300">{ch.reason}</span>
          {ch.aus_ic_5d != null && ch.committee_ic_5d != null && (
            <span className="font-mono-num text-slate-400">+5D IC · AUS {ch.aus_ic_5d.toFixed(3)} vs Committee {ch.committee_ic_5d.toFixed(3)}</span>
          )}
        </div>

        {/* Action counts */}
        <div className="mt-3 flex flex-wrap gap-1.5">
          {Object.entries(data.action_counts)
            .sort((a, b) => b[1] - a[1])
            .map(([k, v]) => (
              <span key={k} className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${ACTION_STYLE[k] ?? ''}`}>
                {k}: {v}
              </span>
            ))}
        </div>
      </div>

      {/* ENGINE WEIGHT TABLES */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        {([
          ['Short-Term Timing Head (3–5D)', shortEngines, data.head_weights.short, 'text-sky-300'],
          ['Swing Selection Head (10–20D)', swingEngines, data.head_weights.swing, 'text-violet-300'],
        ] as const).map(([title, list, hw, tone]) => (
          <div key={title} className="rounded-2xl border border-slate-800 bg-[#0C1324] p-4">
            <h3 className={`flex items-center gap-2 text-sm font-extrabold ${tone}`}>
              <Scale className="h-4 w-4" /> {title} <span className="font-mono-num text-[11px] text-slate-400">· {(hw * 100).toFixed(0)}% of AUS</span>
            </h3>
            <div className="mt-2 overflow-x-auto">
              <table className="w-full text-left text-[11px]">
                <thead>
                  <tr className="border-b border-slate-800 text-[9px] uppercase tracking-wider text-slate-500">
                    <th className="py-1.5 pr-2">Engine</th>
                    <th className="py-1.5 px-1 text-right">Prior IC</th>
                    <th className="py-1.5 px-1 text-right">Live (n)</th>
                    <th className="py-1.5 px-1 text-right">Blended</th>
                    <th className="py-1.5 px-1 text-right">Trust</th>
                    <th className="py-1.5 px-1 text-right">Overlap</th>
                    <th className="py-1.5 pl-1">Weight</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {list.map((e) => (
                    <tr key={e.id} title={e.prior_src}>
                      <td className="py-1.5 pr-2">
                        <div className="font-semibold text-white">{e.label}</div>
                        <div className="text-[9px] text-slate-500">{e.prior_src}</div>
                      </td>
                      <td className="py-1.5 px-1 text-right font-mono-num text-slate-300">{e.prior_ic.toFixed(3)}</td>
                      <td className={`py-1.5 px-1 text-right font-mono-num ${e.live_ic == null ? 'text-slate-600' : e.live_ic >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                        {e.live_ic == null ? '—' : `${e.live_ic >= 0 ? '+' : ''}${e.live_ic.toFixed(3)}`}
                        <span className="text-slate-500"> ({e.live_n})</span>
                      </td>
                      <td className="py-1.5 px-1 text-right font-mono-num text-white">{e.shrunk_ic.toFixed(4)}</td>
                      <td className={`py-1.5 px-1 text-right font-mono-num ${e.trust > 1 ? 'text-emerald-300' : e.trust < 1 ? 'text-amber-300' : 'text-slate-300'}`}>×{e.trust.toFixed(2)}</td>
                      <td className="py-1.5 px-1 text-right font-mono-num text-slate-400">{e.overlap.toFixed(2)}</td>
                      <td className="py-1.5 pl-1">
                        <div className="flex items-center gap-1.5">
                          <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
                            <div className="h-full rounded-full bg-indigo-400" style={{ width: `${Math.min(100, e.weight * 250)}%` }} />
                          </div>
                          <span className="font-mono-num font-bold text-indigo-200">{(e.weight * 100).toFixed(0)}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </div>
      <p className="-mt-3 text-[11px] text-slate-500">
        Blended IC = (n₀·prior + n·live) / (n₀ + n) with n₀ = {data.shrink_n0}. Live edge comes from each engine&apos;s Paper-Arena bot vs same-day peers.
        Omni-ML is split into its parts so nothing is counted twice; parts that share Omni&apos;s bot count its live evidence at half strength.
        {data.correlations.length > 0 && (
          <> Most overlapping pairs: {data.correlations.slice(0, 3).map((c) => `${c.a}↔${c.b} ρ${c.rho.toFixed(2)}`).join(' · ')}.</>
        )}
      </p>

      {/* STOCK TABLE */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex flex-wrap rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
            {([
              ['buys', `AUS Buys (${(data.action_counts['Strong Buy'] ?? 0) + (data.action_counts['Buy'] ?? 0)})`],
              ['holdings', 'My Holdings'],
              ['gated', 'Vetoed / Timing Only'],
              ['avoid', 'Weak & Avoid'],
              ['all', `All ${data.stocks_scored}`],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setFilter(k)}
                className={`rounded-md px-2.5 py-1 ${filter === k ? 'bg-indigo-500/25 text-indigo-100' : 'text-slate-400 hover:text-slate-200'}`}
              >
                {lbl}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
              {(['ALL', 'Large', 'Mid', 'Small', 'Micro'] as const).map((b) => {
                const bc = data.cap_bucket_counts?.[b]
                return (
                  <button
                    key={b}
                    onClick={() => setCapFilter(b)}
                    className={`rounded-md px-2.5 py-1 ${capFilter === b ? 'bg-indigo-500/25 text-indigo-100' : 'text-slate-400 hover:text-slate-200'}`}
                  >
                    {b === 'ALL' ? 'All caps' : `${b} cap`}
                    {bc ? <span className="ml-1 font-mono-num text-[10px] text-slate-500">{bc.buys}/{bc.scored}</span> : null}
                  </button>
                )
              })}
            </div>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search symbol..."
              className="w-44 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-indigo-400 focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-2">Stock</th>
                <th className="py-2 px-2 text-right">AUS</th>
                <th className="py-2 px-2">Action</th>
                <th className="py-2 px-2 text-right">Short / Swing</th>
                <th className="py-2 px-2 text-right">Conviction</th>
                <th className="py-2 px-2">Biggest Drivers</th>
                <th className="py-2 px-2">Committee</th>
                <th className="py-2 pl-2 text-right">Why</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {rows.slice(0, 80).map((s) => (
                <Fragment key={s.symbol}>
                  <tr className="hover:bg-slate-900/40">
                    <td className="py-2 pr-2">
                      <div className="flex items-center gap-1.5">
                        <button onClick={() => onSelectStock(s.symbol)} className="font-bold text-white hover:text-indigo-300">{s.symbol}</button>
                        <span className={`rounded px-1.5 py-0.5 text-[9px] font-bold ${CAP_STYLE[s.cap_bucket] ?? ''}`}>{s.cap_bucket}</span>
                        {s.owned && (
                          <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-200">
                            HELD{s.pnl_pct != null ? ` ${s.pnl_pct >= 0 ? '+' : ''}${s.pnl_pct}%` : ''}
                          </span>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-500">
                        {s.sector || 'NSE'}{s.price ? ` · ₹${s.price}` : ''} · {s.engines_used} engines
                        {s.turnover_cr != null ? ` · ₹${s.turnover_cr.toFixed(0)} Cr/day` : ''}
                      </div>
                    </td>
                    <td className={`py-2 px-2 text-right font-mono-num text-base font-black ${scoreTone(s.aus)}`}>{s.aus.toFixed(0)}</td>
                    <td className="py-2 px-2">
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${ACTION_STYLE[s.action] ?? ''}`}>{s.action}</span>
                      {s.gates.map((g) => (
                        <div key={g} className="mt-1 flex items-center gap-1 text-[10px] text-rose-300">
                          <ShieldAlert className="h-3 w-3" /> {g}
                        </div>
                      ))}
                    </td>
                    <td className="py-2 px-2 text-right font-mono-num">
                      <span className={scoreTone(s.short_score)}>{s.short_score.toFixed(0)}</span>
                      <span className="text-slate-600"> / </span>
                      <span className={scoreTone(s.swing_score)}>{s.swing_score.toFixed(0)}</span>
                    </td>
                    <td className="py-2 px-2 text-right font-mono-num text-slate-200">{(s.conviction * 100).toFixed(0)}%</td>
                    <td className="py-2 px-2">
                      <div className="flex flex-wrap gap-1">
                        {s.contributions.slice(0, 3).map((c) => (
                          <span key={c.engine} className={`rounded px-1.5 py-0.5 font-mono-num text-[10px] ${c.points >= 0 ? 'bg-emerald-500/10 text-emerald-200' : 'bg-rose-500/10 text-rose-200'}`}>
                            {c.label} {c.points >= 0 ? '+' : ''}{c.points.toFixed(0)}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="py-2 px-2 text-[10px] text-slate-400">
                      {s.committee_verdict ? `${s.committee_verdict} (${s.committee_composite?.toFixed(0)})` : '—'}
                    </td>
                    <td className="py-2 pl-2 text-right">
                      <button
                        onClick={() => setOpenSym(openSym === s.symbol ? null : s.symbol)}
                        className="rounded-md border border-indigo-500/35 bg-indigo-500/10 px-2 py-1 text-[10px] font-bold text-indigo-200 hover:bg-indigo-500/20"
                      >
                        {openSym === s.symbol ? 'Hide' : 'Waterfall'}
                      </button>
                    </td>
                  </tr>
                  {openSym === s.symbol && (
                    <tr>
                      <td colSpan={8} className="bg-slate-950/70 px-3 py-3">
                        <div className="mb-2 text-[11px] text-slate-400">
                          Contribution of each engine to {s.symbol}&apos;s AUS (points from neutral 50). SL ₹{s.stop_loss ?? '—'} · Target ₹{s.target ?? '—'}
                        </div>
                        <Waterfall row={s} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-xs text-slate-500">No stocks match this filter.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
        </>
      )}
    </div>
  )
}
