import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  GitBranch,
  Radar,
  RefreshCw,
  Search,
  Sparkles,
  Zap,
} from 'lucide-react'
import { fetchLeadLagRadar, fetchStockLeadLag } from '../api'
import type { LeadLagRadarData, StockLeadLagData } from '../types'

interface LeadLagPanelProps {
  onSelectStock: (symbol: string) => void
}

type DominoFilter = 'all' | 'unpriced' | 'owned' | 'new' | 'same_sector'

export function LeadLagPanel({ onSelectStock }: LeadLagPanelProps) {
  const [radar, setRadar] = useState<LeadLagRadarData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [dominoFilter, setDominoFilter] = useState<DominoFilter>('all')
  const [showStructural, setShowStructural] = useState(false)

  // Interactive Stock Ripple Explorer state
  const [queryInput, setQueryInput] = useState('')
  const [selectedLeader, setSelectedLeader] = useState<string>('')
  const [stockRipple, setStockRipple] = useState<StockLeadLagData | null>(null)
  const [loadingRipple, setLoadingRipple] = useState(false)
  const [rippleError, setRippleError] = useState<string | null>(null)

  const loadRipple = useCallback(async (sym: string) => {
    const clean = sym.trim().toUpperCase()
    if (!clean) return
    setSelectedLeader(clean)
    setLoadingRipple(true)
    setRippleError(null)
    try {
      const res = await fetchStockLeadLag(clean)
      setStockRipple(res)
    } catch (err) {
      setRippleError(err instanceof Error ? err.message : `Could not analyze ${clean}`)
      setStockRipple(null)
    } finally {
      setLoadingRipple(false)
    }
  }, [])

  const loadRadar = useCallback(async (refresh = false) => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetchLeadLagRadar(refresh)
      setRadar(res)
      // Auto-load the #1 active mover today in the interactive explorer on first boot
      if (!selectedLeader && res.active_movers_today.length > 0) {
        loadRipple(res.active_movers_today[0].symbol)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Lead-Lag Echo Radar')
    } finally {
      setLoading(false)
    }
  }, [loadRipple, selectedLeader])

  useEffect(() => {
    loadRadar(false)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const filteredDominoes = useMemo(() => {
    const src = showStructural ? (radar?.structural_chains ?? []) : (radar?.live_dominoes ?? [])
    return src.filter((d) => {
      if (dominoFilter === 'unpriced' && !d.unpriced_now) return false
      if (dominoFilter === 'owned' && !d.follower_owned) return false
      if (dominoFilter === 'new' && d.follower_owned) return false
      if (dominoFilter === 'same_sector' && !d.same_sector) return false
      return true
    })
  }, [radar, dominoFilter, showStructural])

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (queryInput.trim()) {
      loadRipple(queryInput.trim())
    }
  }

  if (loading && !radar) {
    return (
      <div className="rounded-2xl border border-violet-500/30 bg-[#0C1324] p-10 text-center">
        <GitBranch className="mx-auto h-8 w-8 animate-pulse text-violet-400" />
        <div className="mt-3 text-sm font-bold text-white">Computing 2-Year Cross-Stock Lead–Lag Propagation Matrix...</div>
        <p className="mt-1 text-xs text-slate-400">
          Testing 30,000+ directed Leader → Follower pairs over 500 NSE trading days with 2-half walk-forward OOS validation...
        </p>
      </div>
    )
  }

  if (error && !radar) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-6 text-center">
        <AlertTriangle className="mx-auto h-6 w-6 text-rose-400" />
        <div className="mt-2 text-sm font-bold text-rose-200">{error}</div>
        <button
          onClick={() => loadRadar(true)}
          className="mt-3 rounded-lg border border-rose-500/40 bg-rose-500/20 px-4 py-1.5 text-xs font-semibold text-rose-100"
        >
          Retry Scan
        </button>
      </div>
    )
  }

  if (!radar) return null

  return (
    <div className="space-y-6">
      {/* HEADER + SUMMARY */}
      <div className="rounded-2xl border border-violet-500/30 bg-gradient-to-br from-[#130E29] via-[#0E1325] to-[#090F1D] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-violet-400/40 bg-violet-500/15">
              <GitBranch className="h-5 w-5 text-violet-300" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-extrabold tracking-tight text-white">
                  Who Moves Next? · Cross-Stock Lead–Lag Echo Engine
                </h3>
                <span className="rounded-full border border-violet-400/40 bg-violet-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-violet-200">
                  2Y Walk-Forward OOS Verified · Zero Same-Day Leakage
                </span>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                When a Leader surges today, measures strictly future (+1D / +3D / +5D) follower echoes that held positive in BOTH Year 1 &amp; Year 2 (t ≥ 1.85). Flags <strong className="text-emerald-300">UNPRICED LAG</strong> followers that haven't moved yet!
              </p>
            </div>
          </div>

          <button
            onClick={() => loadRadar(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-violet-500/40 bg-violet-500/15 px-3.5 py-2 text-xs font-semibold text-violet-200 transition hover:bg-violet-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Scanning...' : 'Refresh Echoes'}
          </button>
        </div>

        {/* KPI Strip */}
        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Universe Modeled</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-white">{radar.universe_count}</div>
            <div className="text-[10px] text-slate-500">{radar.trading_days_modeled} trading days</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Active Leaders Today</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-violet-300">{radar.summary.active_leaders_today}</div>
            <div className="text-[10px] text-slate-500">Surging movers</div>
          </div>
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-3">
            <div className="text-[10px] uppercase text-emerald-300">Unpriced Lag Now</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-emerald-300">{radar.summary.unpriced_opportunities}</div>
            <div className="text-[10px] text-slate-400">Leader up, follower flat</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Live Domino Signals</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-cyan-300">{radar.summary.live_domino_signals}</div>
            <div className="text-[10px] text-slate-500">OOS-verified links</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">In Your Portfolio</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-indigo-300">{radar.summary.portfolio_echo_hits}</div>
            <div className="text-[10px] text-slate-500">Held followers primed</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Same-Sector Echoes</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-amber-300">{radar.summary.same_sector_dominoes}</div>
            <div className="text-[10px] text-slate-500">Peer/supply-chain links</div>
          </div>
        </div>
      </div>

      {/* SECTION 1: INTERACTIVE "IF STOCK X MOVES TODAY -> WHO FOLLOWS?" EXPLORER */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
              <Zap className="h-4 w-4 text-amber-400" />
              Interactive Stock Ripple Explorer — Pick Any Stock
            </h4>
            <p className="mt-0.5 text-xs text-slate-400">
              Click any active green mover below or search any NSE symbol to see its <strong className="text-emerald-300">Downstream Followers</strong> (+1–5d) and <strong className="text-violet-300">Upstream Predictors</strong>.
            </p>
          </div>

          <form onSubmit={handleSearchSubmit} className="flex items-center gap-1.5">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
              <input
                list="leadlag-symbols"
                value={queryInput}
                onChange={(e) => setQueryInput(e.target.value)}
                placeholder="Type symbol (e.g. SBIN, HAL)..."
                className="w-52 rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 text-xs uppercase text-slate-100 placeholder:normal-case placeholder:text-slate-500 focus:border-violet-500/50 focus:outline-none"
              />
              <datalist id="leadlag-symbols">
                {radar.stock_catalog.map((s) => (
                  <option key={s.symbol} value={s.symbol}>
                    {s.symbol} · {s.sector} ({s.chg_1d_pct >= 0 ? '+' : ''}{s.chg_1d_pct}%)
                  </option>
                ))}
              </datalist>
            </div>
            <button
              type="submit"
              className="rounded-lg border border-violet-500/45 bg-violet-500/20 px-3 py-1.5 text-xs font-bold text-violet-200 hover:bg-violet-500/30"
            >
              Trace Ripple
            </button>
          </form>
        </div>

        {/* Quick-Click Active Movers Today */}
        {radar.active_movers_today.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Today&apos;s Movers:</span>
            {radar.active_movers_today.map((m) => (
              <button
                key={m.symbol}
                onClick={() => loadRipple(m.symbol)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 font-mono-num text-[11px] font-semibold transition ${
                  selectedLeader === m.symbol
                    ? 'border-violet-400/60 bg-violet-500/25 text-white'
                    : 'border-slate-800 bg-slate-950/70 text-slate-300 hover:border-violet-500/40'
                }`}
              >
                <span>{m.symbol}</span>
                <span className="text-emerald-400">+{m.chg_1d_pct}%</span>
              </button>
            ))}
          </div>
        )}

        {/* Ripple Results (2 Columns: Downstream Followers | Upstream Leaders) */}
        {loadingRipple && (
          <div className="mt-4 py-6 text-center text-xs text-slate-400">
            Tracing 2-year conditional ripple paths for <strong className="text-white">{selectedLeader}</strong>...
          </div>
        )}
        {rippleError && (
          <div className="mt-4 rounded-lg border border-rose-500/30 bg-rose-950/20 p-3 text-xs text-rose-300">
            {rippleError}
          </div>
        )}

        {stockRipple && !loadingRipple && (
          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* LEFT: Downstream Echoes */}
            <div className="rounded-xl border border-emerald-500/25 bg-slate-950/70 p-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h5 className="text-xs font-extrabold text-emerald-300">
                    If {stockRipple.symbol} Goes Up Today (≥+{stockRipple.trigger_threshold_pct}%) → Who Moves Next?
                  </h5>
                  <p className="mt-0.5 text-[10px] text-slate-400">
                    {stockRipple.symbol} now ₹{stockRipple.price} ({stockRipple.chg_1d_pct >= 0 ? '+' : ''}{stockRipple.chg_1d_pct}%) · Strictly future +1D/+3D/+5D returns
                  </p>
                </div>
                <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono-num text-[10px] font-bold text-emerald-300">
                  {stockRipple.downstream.length} Verified
                </span>
              </div>

              {stockRipple.downstream.length === 0 ? (
                <div className="mt-3 py-4 text-xs text-slate-500">
                  No OOS-verified downstream followers passed strict 2-half t-stat guardrails for {stockRipple.symbol}.
                </div>
              ) : (
                <div className="mt-3 space-y-1.5">
                  {stockRipple.downstream.slice(0, 8).map((edge) => (
                    <button
                      key={`${edge.leader}-${edge.follower}`}
                      onClick={() => onSelectStock(edge.follower)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-900/70 px-3 py-2 text-left transition hover:border-emerald-500/40"
                    >
                      <div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-xs font-bold text-white">{edge.follower}</span>
                          {edge.unpriced_now && (
                            <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[9px] font-extrabold text-emerald-300">
                              UNPRICED LAG
                            </span>
                          )}
                          {edge.same_sector && (
                            <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[9px] font-bold text-amber-300">
                              SAME SECTOR
                            </span>
                          )}
                          {edge.follower_owned && (
                            <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-300">
                              HELD
                            </span>
                          )}
                        </div>
                        <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                          Today {edge.follower_chg_1d_pct >= 0 ? '+' : ''}{edge.follower_chg_1d_pct}% · Peak lag{' '}
                          <strong className="text-cyan-300">+{edge.best_lag_days}d</strong> · {edge.events_count} events · t={edge.t_stat}
                        </div>
                      </div>
                      <div className="text-right font-mono-num">
                        <div className="text-xs font-extrabold text-emerald-300">
                          {edge.win_rate_pct}% Win
                        </div>
                        <div className="text-[10px] text-slate-300">
                          +1d {edge.avg_next_1d_pct >= 0 ? '+' : ''}{edge.avg_next_1d_pct}% · +3d {edge.avg_next_3d_pct >= 0 ? '+' : ''}{edge.avg_next_3d_pct}% · +5d {edge.avg_next_5d_pct >= 0 ? '+' : ''}{edge.avg_next_5d_pct}%
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* RIGHT: Upstream Predictors */}
            <div className="rounded-xl border border-violet-500/25 bg-slate-950/70 p-4">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h5 className="text-xs font-extrabold text-violet-300">
                    Early-Warning Leaders → Who Predicts {stockRipple.symbol} 1–5 Days Ahead?
                  </h5>
                  <p className="mt-0.5 text-[10px] text-slate-400">
                    Watch these upstream bellwethers; when they surge, {stockRipple.symbol} statistically follows
                  </p>
                </div>
                <span className="rounded-full border border-violet-500/30 bg-violet-500/10 px-2 py-0.5 font-mono-num text-[10px] font-bold text-violet-300">
                  {stockRipple.upstream.length} Leaders
                </span>
              </div>

              {stockRipple.upstream.length === 0 ? (
                <div className="mt-3 py-4 text-xs text-slate-500">
                  No strong upstream leaders passed OOS verification for {stockRipple.symbol}.
                </div>
              ) : (
                <div className="mt-3 space-y-1.5">
                  {stockRipple.upstream.slice(0, 8).map((up) => (
                    <button
                      key={`up-${up.leader}-${stockRipple.symbol}`}
                      onClick={() => loadRipple(up.leader)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-900/70 px-3 py-2 text-left transition hover:border-violet-500/40"
                    >
                      <div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-xs font-bold text-white">{up.leader}</span>
                          {up.leader_firing_today && (
                            <span className="rounded bg-emerald-500/25 px-1.5 py-0.5 text-[9px] font-extrabold text-emerald-200 animate-pulse">
                              FIRING TODAY (+{up.leader_chg_1d_pct}%)
                            </span>
                          )}
                          {up.same_sector && (
                            <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[9px] font-bold text-amber-300">
                              SAME SECTOR
                            </span>
                          )}
                        </div>
                        <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                          {up.leader_sector} · Leads by <strong className="text-violet-300">+{up.best_lag_days}d</strong> · {up.events_count} events · t={up.t_stat}
                        </div>
                      </div>
                      <div className="text-right font-mono-num">
                        <div className="text-xs font-extrabold text-violet-300">{up.win_rate_pct}% Win</div>
                        <div className="text-[10px] text-slate-300">
                          {stockRipple.symbol} +3d {up.avg_next_3d_pct >= 0 ? '+' : ''}{up.avg_next_3d_pct}% · +5d {up.avg_next_5d_pct >= 0 ? '+' : ''}{up.avg_next_5d_pct}%
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* SECTION 2: LIVE DOMINO RADAR TABLE (TRIGGERED BY TODAY'S ACTUAL MOVERS) */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
              <Radar className="h-4 w-4 text-emerald-400" />
              {showStructural ? 'Structural NSE Bellwether Lead–Lag Chains' : "Today's Live Domino Radar (Who Could Move Next 1–5 Days)"}
            </h4>
            <p className="mt-0.5 text-xs text-slate-400">
              {showStructural
                ? 'Highest-confidence 2-year OOS-verified ripple chains from India’s top sector bellwethers.'
                : 'Triggered automatically by today’s surging NSE leaders. Focus on UNPRICED LAG followers where the echo has not started yet.'}
            </p>
          </div>

          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
            <button
              onClick={() => setShowStructural(false)}
              className={`rounded-md px-2.5 py-1 transition ${!showStructural ? 'bg-emerald-500/20 text-emerald-200' : 'text-slate-400'}`}
            >
              Today&apos;s Live Dominoes ({radar.live_dominoes.length})
            </button>
            <button
              onClick={() => setShowStructural(true)}
              className={`rounded-md px-2.5 py-1 transition ${showStructural ? 'bg-violet-500/20 text-violet-200' : 'text-slate-400'}`}
            >
              Bellwether Chains ({radar.structural_chains.length})
            </button>
          </div>
        </div>

        {/* Filter Pills */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          {([
            ['all', 'All Verified'],
            ['unpriced', 'Unpriced Lag Only'],
            ['same_sector', 'Same-Sector Peers'],
            ['owned', 'My Portfolio Followers'],
            ['new', 'New Ideas Only'],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setDominoFilter(key)}
              className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
                dominoFilter === key
                  ? 'border-violet-400/50 bg-violet-500/20 text-violet-200'
                  : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-2">Leader Today → Follower Next</th>
                <th className="py-2 px-2">Lag Window</th>
                <th className="py-2 px-2">Win Rate</th>
                <th className="py-2 px-2">Avg +1D / +3D / +5D</th>
                <th className="py-2 px-2">Excess Lift &amp; t-Stat</th>
                <th className="py-2 px-2">2-Half OOS Check</th>
                <th className="py-2 pl-2 text-right">Status Today</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filteredDominoes.slice(0, 30).map((d) => (
                <tr key={`${d.leader}-${d.follower}`} className="transition hover:bg-slate-800/40">
                  <td className="py-2.5 pr-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        onClick={() => loadRipple(d.leader)}
                        className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 font-mono-num text-[11px] font-bold text-slate-200 hover:border-violet-400/50"
                      >
                        {d.leader}{' '}
                        <span className={d.leader_chg_1d_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                          {d.leader_chg_1d_pct >= 0 ? '+' : ''}{d.leader_chg_1d_pct}%
                        </span>
                      </button>
                      <ArrowRight className="h-3.5 w-3.5 text-violet-400" />
                      <button
                        onClick={() => onSelectStock(d.follower)}
                        className="font-bold text-white hover:text-emerald-300"
                      >
                        {d.follower}
                      </button>
                      {d.follower_owned && (
                        <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-300">
                          HELD
                        </span>
                      )}
                      {d.same_sector && (
                        <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[9px] font-bold text-amber-300">
                          PEER
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-400">
                      ₹{d.follower_price.toLocaleString('en-IN')} · {d.follower_sector} · {d.events_count} triggers
                    </div>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num">
                    <span className="rounded border border-cyan-500/35 bg-cyan-500/15 px-2 py-0.5 text-[11px] font-bold text-cyan-200">
                      +{d.best_lag_days} Day{d.best_lag_days > 1 ? 's' : ''}
                    </span>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num">
                    <span className="text-sm font-black text-emerald-300">{d.win_rate_pct}%</span>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num text-[11px]">
                    <span className={d.avg_next_1d_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                      {d.avg_next_1d_pct >= 0 ? '+' : ''}{d.avg_next_1d_pct}%
                    </span>
                    <span className="mx-1 text-slate-600">/</span>
                    <span className={d.avg_next_3d_pct >= 0 ? 'text-emerald-300 font-bold' : 'text-rose-300'}>
                      {d.avg_next_3d_pct >= 0 ? '+' : ''}{d.avg_next_3d_pct}%
                    </span>
                    <span className="mx-1 text-slate-600">/</span>
                    <span className={d.avg_next_5d_pct >= 0 ? 'text-cyan-300 font-bold' : 'text-rose-300'}>
                      {d.avg_next_5d_pct >= 0 ? '+' : ''}{d.avg_next_5d_pct}%
                    </span>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num">
                    <div className="font-bold text-violet-300">+{d.excess_lift_pct}% lift</div>
                    <div className="text-[10px] text-slate-400">t = {d.t_stat} · ρ={d.lag_corr_3d}</div>
                  </td>

                  <td className="py-2.5 px-2 font-mono-num text-[10px]">
                    <div className="inline-flex items-center gap-1 font-bold text-emerald-300">
                      <CheckCircle2 className="h-3 w-3" /> OOS Pass
                    </div>
                    <div className="text-slate-400">
                      Y1 {d.h1_3d_pct >= 0 ? '+' : ''}{d.h1_3d_pct}% · Y2 {d.h2_3d_pct >= 0 ? '+' : ''}{d.h2_3d_pct}%
                    </div>
                  </td>

                  <td className="py-2.5 pl-2 text-right font-mono-num">
                    {d.unpriced_now ? (
                      <span className="inline-flex items-center gap-1 rounded-md border border-emerald-400/50 bg-emerald-500/20 px-2 py-0.5 text-[10px] font-extrabold text-emerald-200">
                        <Sparkles className="h-3 w-3" /> UNPRICED ({d.follower_chg_1d_pct >= 0 ? '+' : ''}{d.follower_chg_1d_pct}%)
                      </span>
                    ) : (
                      <span className="text-[11px] text-slate-400">
                        Today {d.follower_chg_1d_pct >= 0 ? '+' : ''}{d.follower_chg_1d_pct}%
                      </span>
                    )}
                  </td>
                </tr>
              ))}
              {filteredDominoes.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-xs text-slate-400">
                    No echo pairs match this filter right now. Switch to &ldquo;All Verified&rdquo; or &ldquo;Bellwether Chains&rdquo;.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
