import { useEffect, useMemo, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowUpDown,
  Droplets,
  Flame,
  Gauge,
  RefreshCw,
  Search,
  ShieldCheck,
  Waves,
  Wind,
} from 'lucide-react'
import { fetchFluidDynamics } from '../api'
import type { FluidDynamicsData } from '../types'

interface FluidDynamicsPanelProps {
  onSelectStock: (symbol: string) => void
}

type OwnershipFilter = 'all' | 'owned' | 'new'
type VerdictFilter = 'all' | 'venturi' | 'laminar' | 'stagnation' | 'turbulent'
type FluidSortKey = 'fluid_score' | 'reynolds' | 'peclet' | 'venturi_score' | 'viscosity_score' | 'fp_prob_up5_pct'

function regimeBadge(regime: string): string {
  if (regime === 'Laminar Up') return 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
  if (regime === 'Laminar Down') return 'border-rose-500/40 bg-rose-500/15 text-rose-300'
  if (regime === 'Turbulent Chop') return 'border-amber-500/40 bg-amber-500/15 text-amber-300'
  return 'border-sky-500/40 bg-sky-500/15 text-sky-300'
}

function verdictBadge(verdict: string): string {
  if (verdict === 'Venturi Breakout') return 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200'
  if (verdict === 'Laminar Current') return 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
  if (verdict === 'Stagnation Support') return 'border-indigo-400/50 bg-indigo-500/20 text-indigo-200'
  if (verdict === 'High-Viscosity Trap' || verdict === 'Laminar Downtrend') {
    return 'border-rose-500/40 bg-rose-500/15 text-rose-300'
  }
  if (verdict === 'Turbulent Wait') return 'border-amber-500/40 bg-amber-500/15 text-amber-300'
  return 'border-slate-700 bg-slate-800/80 text-slate-300'
}

export function FluidDynamicsPanel({ onSelectStock }: FluidDynamicsPanelProps) {
  const [data, setData] = useState<FluidDynamicsData | null>(null)
  const [loading, setLoading] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)

  const [ownership, setOwnership] = useState<OwnershipFilter>('all')
  const [verdictFilter, setVerdictFilter] = useState<VerdictFilter>('all')
  const [search, setSearch] = useState<string>('')
  const [sortBy, setSortBy] = useState<FluidSortKey>('fluid_score')
  const [sortAsc, setSortAsc] = useState<boolean>(false)
  const [showAll, setShowAll] = useState<boolean>(false)

  const loadData = async (refresh = false) => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchFluidDynamics(refresh)
      setData(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to compute fluid dynamics')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData(false)
  }, [])

  const handleSort = (key: FluidSortKey) => {
    if (sortBy === key) {
      setSortAsc((v) => !v)
    } else {
      setSortBy(key)
      setSortAsc(key === 'reynolds' || key === 'viscosity_score')
    }
  }

  const filteredStocks = useMemo(() => {
    const raw = data?.stocks ?? []
    const q = search.trim().toLowerCase()
    const list = raw.filter((s) => {
      if (ownership === 'owned' && !s.owned) return false
      if (ownership === 'new' && s.owned) return false
      if (verdictFilter === 'venturi' && s.fluid_verdict !== 'Venturi Breakout') return false
      if (verdictFilter === 'laminar' && s.fluid_verdict !== 'Laminar Current') return false
      if (verdictFilter === 'stagnation' && s.fluid_verdict !== 'Stagnation Support') return false
      if (
        verdictFilter === 'turbulent' &&
        s.flow_regime !== 'Turbulent Chop' &&
        s.fluid_verdict !== 'High-Viscosity Trap' &&
        s.fluid_verdict !== 'Laminar Downtrend'
      ) {
        return false
      }
      if (q && !s.symbol.toLowerCase().includes(q) && !s.name.toLowerCase().includes(q) && !s.sector.toLowerCase().includes(q)) {
        return false
      }
      return true
    })
    list.sort((a, b) => {
      const diff = Number(a[sortBy]) - Number(b[sortBy])
      return sortAsc ? diff : -diff
    })
    return list
  }, [data, ownership, verdictFilter, search, sortBy, sortAsc])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-cyan-500/30 bg-[#0C1324] p-10 text-center">
        <Waves className="mx-auto h-8 w-8 animate-pulse text-cyan-400" />
        <div className="mt-3 text-sm font-bold text-white">Solving Stochastic Fluid Dynamics Equations...</div>
        <p className="mt-1 text-xs text-slate-400">
          Computing Reynolds Turbulence (Re), Péclet Advection/Diffusion (Pe), Venturi Squeezes, Order-Book Viscosity (μ), and Fokker–Planck 20D Cones across NIFTY 100 + Portfolio + Young Niche...
        </p>
      </div>
    )
  }

  if (error && !data) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-6 text-center">
        <AlertTriangle className="mx-auto h-6 w-6 text-rose-400" />
        <div className="mt-2 text-sm font-bold text-rose-200">{error}</div>
        <button
          onClick={() => loadData(true)}
          className="mt-3 rounded-lg border border-rose-500/40 bg-rose-500/20 px-4 py-1.5 text-xs font-semibold text-rose-100 hover:bg-rose-500/30"
        >
          Retry Computation
        </button>
      </div>
    )
  }

  if (!data) return null

  const mf = data.market_flow
  const pf = data.portfolio_fluid
  const rePct = Math.min(100, Math.max(4, ((mf.market_reynolds - 800) / 4000) * 100))
  const maxFluxAbs = Math.max(4, ...data.sector_flux.map((s) => Math.abs(s.flux_index)))
  const visibleRows = showAll ? filteredStocks : filteredStocks.slice(0, 35)

  return (
    <div className="space-y-6">
      {/* 1. STOCHASTIC FLUID REGIME & REYNOLDS GAUGE */}
      <div className="rounded-2xl border border-cyan-500/30 bg-gradient-to-br from-[#0A1628] via-[#0C1526] to-[#08101D] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-cyan-400/40 bg-cyan-500/15">
              <Waves className="h-5 w-5 text-cyan-300" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-extrabold tracking-tight text-white">
                  Market Fluid Dynamics · Stochastic Continuum Lab
                </h3>
                <span className="rounded-full border border-cyan-400/40 bg-cyan-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-cyan-200">
                  Advection-Diffusion + Non-Newtonian Liquidity
                </span>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                Models NSE stocks &amp; sectors as a stochastic fluid: deterministic institutional currents (advection) competing against random volatility &amp; shock-wave uncertainties (Brownian diffusion).
              </p>
            </div>
          </div>

          <button
            onClick={() => loadData(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Solving...' : 'Refresh Live Flow'}
          </button>
        </div>

        {/* Reynolds Gauge + Top Physics KPIs */}
        <div className="mt-5 grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="rounded-xl border border-slate-800/90 bg-slate-950/70 p-4 lg:col-span-5">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                <Gauge className="h-3.5 w-3.5 text-cyan-400" />
                Market Reynolds Number (Re)
              </span>
              <span
                className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                  mf.market_reynolds < 2100
                    ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                    : mf.market_reynolds < 3100
                      ? 'border-sky-500/40 bg-sky-500/15 text-sky-300'
                      : 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                }`}
              >
                {mf.market_regime}
              </span>
            </div>

            <div className="mt-2 flex items-baseline gap-3">
              <span className="font-mono-num text-3xl font-black text-white">
                Re = {mf.market_reynolds.toLocaleString('en-IN')}
              </span>
              <span className="font-mono-num text-xs text-slate-400">
                Midcap Re {mf.midcap_reynolds.toLocaleString('en-IN')} ({mf.midcap_regime})
              </span>
            </div>

            {/* Spectrum Bar: Laminar | Transitional | Turbulent */}
            <div className="mt-3">
              <div className="relative h-2.5 w-full overflow-hidden rounded-full bg-gradient-to-r from-emerald-500 via-sky-500 to-rose-500">
                <div
                  className="absolute top-0 h-full w-1.5 -translate-x-1/2 rounded-full bg-white shadow-[0_0_8px_#fff]"
                  style={{ left: `${rePct}%` }}
                />
              </div>
              <div className="mt-1 flex justify-between font-mono-num text-[10px] text-slate-400">
                <span>Laminar (&lt;2,100)</span>
                <span>Transitional (2.1k–3.1k)</span>
                <span>Turbulent (&gt;3,100)</span>
              </div>
            </div>

            <p className="mt-3 rounded-lg border border-slate-800 bg-slate-900/70 p-2.5 text-[11px] leading-relaxed text-slate-300">
              <span className="font-bold text-cyan-300">Flow Playbook:</span> {mf.playbook}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:col-span-7">
            <div className="rounded-xl border border-slate-800/90 bg-slate-950/70 p-3.5">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Non-Newtonian Stress</div>
              <div className="mt-1 font-mono-num text-xl font-black text-white">{mf.shear_stress_ratio.toFixed(2)}x</div>
              <div className="mt-1 text-[11px] text-amber-300">{mf.non_newtonian_state}</div>
              <div className="mt-1 text-[10px] text-slate-500">Down-day vs Up-day vol</div>
            </div>

            <div className="rounded-xl border border-slate-800/90 bg-slate-950/70 p-3.5">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">NIFTY Fokker–Planck 20D</div>
              <div className="mt-1 font-mono-num text-lg font-black text-cyan-300">
                {mf.nifty_fp_low_20d_pct > 0 ? '+' : ''}
                {mf.nifty_fp_low_20d_pct}% to +{mf.nifty_fp_high_20d_pct}%
              </div>
              <div className="mt-1 text-[11px] text-slate-300">±1σ Stochastic Cone</div>
              <div className="mt-1 text-[10px] text-slate-500">Péclet Pe = {mf.nifty_peclet.toFixed(2)}</div>
            </div>

            <div className="rounded-xl border border-slate-800/90 bg-slate-950/70 p-3.5">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Your Portfolio Flow</div>
              <div className="mt-1 font-mono-num text-xl font-black text-emerald-300">
                {pf.laminar_up_count} <span className="text-xs font-semibold text-slate-400">Laminar Up</span>
              </div>
              <div className="mt-1 text-[11px] text-cyan-300">{pf.venturi_ready_count} Venturi Ready</div>
              <div className="mt-1 text-[10px] text-slate-500">Avg Re {pf.avg_reynolds.toLocaleString('en-IN')}</div>
            </div>

            <div className="rounded-xl border border-slate-800/90 bg-slate-950/70 p-3.5">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Portfolio Viscosity (μ)</div>
              <div className="mt-1 font-mono-num text-xl font-black text-white">{pf.avg_viscosity}</div>
              <div className="mt-1 text-[11px] text-rose-300">
                {pf.high_viscosity_count} High-Drag · {pf.turbulent_count} Chop
              </div>
              <div className="mt-1 text-[10px] text-slate-500">0=Water, 100=Thick Honey</div>
            </div>
          </div>
        </div>
      </div>

      {/* 2. CONTINUITY EQUATION: SECTOR CAPITAL FLUX MAP (∇·v) */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
              <Wind className="h-4 w-4 text-cyan-400" />
              Continuity Equation (∇·v = 0) · NSE Sector Capital Flux Map
            </h4>
            <p className="mt-0.5 text-xs text-slate-400">
              In an incompressible liquidity pool, capital draining from outflow chambers (Sources) pools into inflow chambers (Sinks). Ranked by live relative flux &amp; Péclet drift.
            </p>
          </div>
          <div className="flex items-center gap-3 text-[11px]">
            <span className="inline-flex items-center gap-1 text-emerald-300">
              <span className="h-2 w-2 rounded-full bg-emerald-400" /> Liquidity Sink (Inflow)
            </span>
            <span className="inline-flex items-center gap-1 text-rose-300">
              <span className="h-2 w-2 rounded-full bg-rose-400" /> Liquidity Source (Outflow)
            </span>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-2.5 md:grid-cols-2">
          {data.sector_flux.map((sec) => {
            const isPos = sec.flux_index >= 0
            const barWidth = Math.min(100, (Math.abs(sec.flux_index) / maxFluxAbs) * 100)
            return (
              <div
                key={sec.id}
                className="rounded-xl border border-slate-800/80 bg-slate-950/60 px-3.5 py-2.5"
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-white">{sec.sector}</span>
                    <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${regimeBadge(sec.flow_regime)}`}>
                      {sec.flow_regime}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 font-mono-num">
                    <span className="text-[11px] text-slate-400">Pe {sec.peclet >= 0 ? '+' : ''}{sec.peclet.toFixed(2)}</span>
                    <span className={`font-bold ${isPos ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {isPos ? '+' : ''}{sec.flux_index.toFixed(1)}
                    </span>
                  </div>
                </div>

                {/* Diverging Bar */}
                <div className="mt-2 grid grid-cols-2 items-center gap-1">
                  <div className="flex justify-end">
                    {!isPos && (
                      <div
                        className="h-2 rounded-l-full bg-gradient-to-l from-rose-500/90 to-rose-400/60"
                        style={{ width: `${barWidth}%` }}
                      />
                    )}
                  </div>
                  <div className="flex justify-start">
                    {isPos && (
                      <div
                        className="h-2 rounded-r-full bg-gradient-to-r from-emerald-500/90 to-cyan-400/70"
                        style={{ width: `${barWidth}%` }}
                      />
                    )}
                  </div>
                </div>

                <div className="mt-1.5 flex items-center justify-between font-mono-num text-[10px] text-slate-400">
                  <span>
                    5D vs NIFTY: <strong className={sec.rel_5d_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>{sec.rel_5d_pct >= 0 ? '+' : ''}{sec.rel_5d_pct}%</strong>
                  </span>
                  <span>
                    20D vs NIFTY: <strong className={sec.rel_20d_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>{sec.rel_20d_pct >= 0 ? '+' : ''}{sec.rel_20d_pct}%</strong>
                  </span>
                  <span>Venturi {sec.venturi_score}</span>
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* 3. PER-STOCK STOCHASTIC FLUID TABLE */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
              <Droplets className="h-4 w-4 text-cyan-400" />
              Stochastic Fluid Diagnostics ({filteredStocks.length} / {data.summary.total_stocks} Stocks)
            </h4>
            <p className="mt-0.5 text-xs text-slate-400">
              Covers NIFTY 100 + All Portfolio Equities + Young Niche Radar. Click any ticker for full chart &amp; CFA deep dive.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* 3-Way Ownership Toggle */}
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
              {([
                ['all', 'All'],
                ['owned', 'My Portfolio'],
                ['new', 'New Only'],
              ] as const).map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => setOwnership(key)}
                  className={`rounded-md px-2.5 py-1 transition ${
                    ownership === key
                      ? 'bg-cyan-500/20 text-cyan-200'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search symbol / sector..."
                className="w-44 rounded-lg border border-slate-800 bg-slate-950 py-1.5 pl-8 pr-2.5 text-xs text-slate-200 placeholder-slate-500 focus:border-cyan-500/50 focus:outline-none"
              />
            </div>
          </div>
        </div>

        {/* Physics Verdict Filter Pills */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          {([
            ['all', `All (${data.summary.total_stocks})`, Activity],
            ['venturi', `Venturi Breakout (${data.summary.venturi_breakout_count})`, Flame],
            ['laminar', `Laminar Current (${data.summary.laminar_current_count})`, Waves],
            ['stagnation', `Stagnation Support (${data.summary.stagnation_support_count})`, ShieldCheck],
            ['turbulent', `Turbulent / Trap (${data.summary.turbulent_count + data.summary.high_viscosity_trap_count})`, AlertTriangle],
          ] as const).map(([key, label, Icon]) => (
            <button
              key={key}
              onClick={() => setVerdictFilter(key)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
                verdictFilter === key
                  ? 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200'
                  : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="h-3 w-3" />
              {label}
            </button>
          ))}
        </div>

        {/* Table */}
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-3">Stock</th>
                <th className="cursor-pointer py-2 px-2 hover:text-cyan-300" onClick={() => handleSort('fluid_score')}>
                  <span className="inline-flex items-center gap-1">Fluid Score <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="py-2 px-2">Fluid Verdict</th>
                <th className="cursor-pointer py-2 px-2 hover:text-cyan-300" onClick={() => handleSort('reynolds')}>
                  <span className="inline-flex items-center gap-1">Reynolds (Re) <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="cursor-pointer py-2 px-2 hover:text-cyan-300" onClick={() => handleSort('peclet')}>
                  <span className="inline-flex items-center gap-1">Péclet (Pe) <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="cursor-pointer py-2 px-2 hover:text-cyan-300" onClick={() => handleSort('venturi_score')}>
                  <span className="inline-flex items-center gap-1">Venturi <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="cursor-pointer py-2 px-2 hover:text-cyan-300" onClick={() => handleSort('viscosity_score')}>
                  <span className="inline-flex items-center gap-1">Viscosity (μ) <ArrowUpDown className="h-3 w-3" /></span>
                </th>
                <th className="cursor-pointer py-2 pl-2 text-right hover:text-cyan-300" onClick={() => handleSort('fp_prob_up5_pct')}>
                  <span className="inline-flex items-center justify-end gap-1">Fokker–Planck 20D (±1σ) <ArrowUpDown className="h-3 w-3" /></span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {visibleRows.map((s) => (
                <tr
                  key={s.symbol}
                  onClick={() => onSelectStock(s.symbol)}
                  className="cursor-pointer transition hover:bg-slate-800/40"
                >
                  <td className="py-2.5 pr-3">
                    <div className="flex items-center gap-1.5">
                      <span className="font-bold text-white">{s.symbol}</span>
                      {s.owned && (
                        <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-300">
                          HELD
                        </span>
                      )}
                      {s.tier === 'Young Niche' && (
                        <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-[9px] font-bold text-cyan-300">
                          NICHE
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                      ₹{s.price.toLocaleString('en-IN')} ·{' '}
                      <span className={s.chg_1d_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                        {s.chg_1d_pct >= 0 ? '+' : ''}{s.chg_1d_pct}%
                      </span>{' '}
                      · {s.sector}
                    </div>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num">
                    <span
                      className={`text-sm font-black ${
                        s.fluid_score >= 68
                          ? 'text-emerald-300'
                          : s.fluid_score >= 48
                            ? 'text-cyan-300'
                            : 'text-rose-300'
                      }`}
                    >
                      {s.fluid_score.toFixed(0)}
                    </span>
                  </td>

                  <td className="py-2.5 px-2">
                    <span className={`inline-block rounded-md border px-2 py-0.5 text-[10px] font-bold ${verdictBadge(s.fluid_verdict)}`}>
                      {s.fluid_verdict}
                    </span>
                    <div className="mt-0.5 text-[10px] text-slate-500">{s.stagnation_status}</div>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num">
                    <div className="font-bold text-slate-200">{s.reynolds.toLocaleString('en-IN')}</div>
                    <span className={`mt-0.5 inline-block rounded border px-1.5 py-0.5 text-[9px] font-semibold ${regimeBadge(s.flow_regime)}`}>
                      {s.flow_regime}
                    </span>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num">
                    <div className={`font-bold ${s.peclet >= 0.3 ? 'text-emerald-300' : s.peclet <= -0.3 ? 'text-rose-300' : 'text-slate-300'}`}>
                      {s.peclet >= 0 ? '+' : ''}{s.peclet.toFixed(2)}
                    </div>
                    <div className="text-[10px] text-slate-500">{s.peclet_label}</div>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num">
                    <div className={`font-bold ${s.venturi_score >= 62 ? 'text-cyan-300' : 'text-slate-300'}`}>
                      {s.venturi_score.toFixed(0)}/100
                    </div>
                    <div className="text-[10px] text-slate-500">σ10/σ60 {s.vol_squeeze_ratio}x</div>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num">
                    <div
                      className={`font-bold ${
                        s.viscosity_score >= 70
                          ? 'text-rose-300'
                          : s.viscosity_score >= 48
                            ? 'text-amber-300'
                            : 'text-emerald-300'
                      }`}
                    >
                      μ {s.viscosity_score.toFixed(0)}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      ₹{s.median_turnover_cr}Cr · {s.crash_thickening}x stress
                    </div>
                  </td>

                  <td className="py-2.5 pl-2 text-right font-mono-num">
                    <div className="font-bold text-slate-200">
                      {s.fp_band_low_pct}% to +{s.fp_band_high_pct}%
                    </div>
                    <div className="text-[10px]">
                      <span className="text-emerald-400">P(+5%) {s.fp_prob_up5_pct}%</span>
                      <span className="mx-1 text-slate-600">/</span>
                      <span className="text-rose-400">P(-5%) {s.fp_prob_dn5_pct}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {filteredStocks.length > 35 && (
          <div className="mt-3 text-center">
            <button
              onClick={() => setShowAll((v) => !v)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-4 py-1.5 text-xs font-semibold text-slate-300 hover:border-cyan-500/40 hover:text-cyan-200"
            >
              {showAll ? 'Show Top 35' : `Show All ${filteredStocks.length} Stocks`}
            </button>
          </div>
        )}

        {/* Physics Decoder Strip */}
        <div className="mt-5 grid grid-cols-1 gap-2 rounded-xl border border-slate-800/80 bg-slate-950/60 p-3 text-[11px] text-slate-400 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <strong className="text-cyan-300">Reynolds (Re):</strong> &lt;2,100 = smooth Laminar streamlines; &gt;3,050 = Turbulent whipsaw eddies.
          </div>
          <div>
            <strong className="text-emerald-300">Péclet (Pe):</strong> Advection ÷ Diffusion. |Pe| &gt; 0.85 = true institutional current; near 0 = random Brownian noise.
          </div>
          <div>
            <strong className="text-indigo-300">Venturi + Viscosity (μ):</strong> Venturi ≥62 = coiled nozzle squeeze; μ &gt; 70 = thick-honey illiquidity drag.
          </div>
          <div>
            <strong className="text-amber-300">Fokker–Planck 20D:</strong> Bayesian shrunk drift ±1σ stochastic uncertainty cone with P(+5%) vs P(-5%) asymmetry.
          </div>
        </div>
      </div>
    </div>
  )
}
