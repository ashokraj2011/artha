import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, BarChart3, RefreshCw, Search, ShieldCheck } from 'lucide-react'
import { fetchVolumePulse } from '../api'
import type { VolumePulseData, VolumePulseStock } from '../types'

interface VolumePulsePanelProps {
  onSelectStock: (symbol: string) => void
}

const FOOTPRINT_BADGE: Record<string, string> = {
  'Breakout Surge': 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200',
  'Dry-Up Pullback': 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200',
  'Stealth Accumulation': 'border-teal-400/45 bg-teal-500/15 text-teal-200',
  'Climax Exhaustion': 'border-amber-400/50 bg-amber-500/20 text-amber-200',
  'Heavy Distribution': 'border-rose-400/50 bg-rose-500/20 text-rose-200',
  'Quiet Distribution': 'border-rose-500/35 bg-rose-950/30 text-rose-300',
  'Neutral Flow': 'border-slate-700 bg-slate-900 text-slate-300',
}

const SIGNAL_BADGE: Record<string, string> = {
  'Bullish 3D Pulse': 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200',
  'Fade / Caution': 'border-rose-400/50 bg-rose-500/20 text-rose-200',
  'Neutral 3D': 'border-slate-700 bg-slate-900 text-slate-300',
}

function pct(v: number, digits = 2): string {
  return `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`
}

export function VolumePulsePanel({ onSelectStock }: VolumePulsePanelProps) {
  const [data, setData] = useState<VolumePulseData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<'all' | 'bullish' | 'holdings' | 'caution' | 'surge'>('bullish')
  const [search, setSearch] = useState('')

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      setData(await fetchVolumePulse(refresh))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Volume 3D Pulse failed')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  const rows = useMemo(() => {
    const src = data?.stocks ?? []
    const q = search.trim().toUpperCase()
    return src.filter((s: VolumePulseStock) => {
      if (q && !s.symbol.includes(q) && !s.name.toUpperCase().includes(q)) return false
      if (filter === 'bullish') return s.signal === 'Bullish 3D Pulse'
      if (filter === 'holdings') return s.owned
      if (filter === 'caution') return s.signal === 'Fade / Caution'
      if (filter === 'surge') return ['Breakout Surge', 'Dry-Up Pullback', 'Stealth Accumulation'].includes(s.footprint)
      return true
    })
  }, [data, filter, search])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-[#0C1324] p-10 text-center">
        <BarChart3 className="mx-auto h-8 w-8 animate-pulse text-rose-400" />
        <div className="mt-3 text-sm font-bold text-white">Training 3-Day Volume Microstructure &amp; Quantile Price Bands...</div>
        <div className="mt-1 text-xs text-slate-400">Chronological walk-forward OOS test across 170+ NSE stocks (takes ~35s on first run)</div>
      </div>
    )
  }

  if (error && !data) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-6 text-center">
        <AlertTriangle className="mx-auto h-6 w-6 text-rose-400" />
        <div className="mt-2 text-sm font-bold text-rose-200">{error}</div>
      </div>
    )
  }

  if (!data) return null
  const oos = data.oos_validation

  return (
    <div className="space-y-5">
      {/* HEADER + HONEST OOS VALIDATION */}
      <div className="rounded-2xl border border-rose-500/30 bg-gradient-to-br from-[#1C0B16] via-[#0C1324] to-[#09101E] p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="flex items-center gap-2 text-base font-extrabold text-white">
                <BarChart3 className="h-4 w-4 text-rose-400" /> 3-Day Volume Price Pulse · Microstructure + Quantile Bands
              </h3>
              <span className="rounded-full border border-rose-400/40 bg-rose-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-rose-200">
                18 Volume Features · T+{data.horizon_days} Forecast · Bot #10
              </span>
            </div>
            <p className="mt-1 max-w-3xl text-xs text-slate-400">
              Combines Close-Location buy pressure (CLV), 3D/5D/10D Chaikin Money Flow, Relative Volume (RVOL), Dry-Up Pullbacks, 5D/20D VWAP,
              OBV–Price divergence, and Amihud impact with Global Echo, Fluid Dynamics &amp; SDE volatility to output a calibrated 3-day rupee price band [p10 — p50 — p90].
            </p>
          </div>
          <button
            onClick={() => load(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/40 bg-rose-500/15 px-3.5 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Refitting...' : 'Refit 3D Model'}
          </button>
        </div>

        {/* HONEST WALK-FORWARD PROOF STRIP */}
        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS Test Sample</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-white">{oos.test_rows.toLocaleString('en-IN')}</div>
            <div className="text-[10px] text-slate-500">unseen stock-days ({oos.test_start}+)</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Top vs Bot Decile (3D)</div>
            <div className={`mt-0.5 font-mono-num text-sm font-black ${oos.decile_spread_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
              {pct(oos.decile_spread_pct)}
            </div>
            <div className="text-[10px] text-slate-500">{pct(oos.top_decile_avg_3d_pct)} vs {pct(oos.bottom_decile_avg_3d_pct)}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS Spearman IC / AUC</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-cyan-300">
              {oos.oos_spearman_ic >= 0 ? '+' : ''}{oos.oos_spearman_ic.toFixed(3)} <span className="text-xs text-slate-400">· {oos.oos_auc_up_1_5}</span>
            </div>
            <div className="text-[10px] text-slate-500">3-day purge gap</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Top-Decile Hit (+1.5%)</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-emerald-300">{oos.top_decile_hit_pct}%</div>
            <div className="text-[10px] text-slate-500">vs {oos.base_up_rate_pct}% base rate</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">p10–p90 Band Calibration</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-amber-200">{oos.band_p10_p90_coverage_pct}%</div>
            <div className="text-[10px] text-slate-500">target = 80.0% actual hits</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Bullish / Caution Now</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-white">
              <span className="text-emerald-300">{data.top_bullish.length}</span> / <span className="text-rose-300">{data.top_caution.length}</span>
            </div>
            <div className="text-[10px] text-slate-500">{data.stocks_modeled} NSE stocks scored</div>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-emerald-500/25 bg-emerald-950/15 px-3 py-2 text-xs text-emerald-100">
          <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400" />
          <span>{oos.honest_verdict}</span>
        </div>

        {/* TOP OOS VOLUME DRIVERS */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="font-bold text-slate-400">Top Volume Drivers (OOS):</span>
          {data.top_features.slice(0, 6).map((f) => (
            <span key={f.feature} className="rounded-md border border-slate-800 bg-slate-950/80 px-2 py-0.5 font-mono-num text-[10px] text-slate-300">
              {f.label} <span className={f.coef >= 0 ? 'text-emerald-300' : 'text-rose-300'}>({f.coef >= 0 ? '+' : ''}{f.coef})</span>
            </span>
          ))}
        </div>
      </div>

      {/* LIVE 3-DAY PRICE FORECAST TABLE */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {([
              ['bullish', `Bullish 3D (${data.stocks.filter((s) => s.signal === 'Bullish 3D Pulse').length})`],
              ['holdings', `My Holdings (${data.holdings_pulse.length})`],
              ['surge', 'Volume Surges / Accumulation'],
              ['caution', `Fade / Caution (${data.stocks.filter((s) => s.signal === 'Fade / Caution').length})`],
              ['all', `All (${data.stocks.length})`],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setFilter(k)}
                className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                  filter === k ? 'border-rose-400/50 bg-rose-500/20 text-rose-200' : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter ticker..."
              className="w-40 rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 font-mono-num text-xs text-white placeholder-slate-500 focus:border-rose-400 focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-2">Stock</th>
                <th className="py-2 px-2 text-right">Now (₹)</th>
                <th className="py-2 px-2">Predicted 3-Day Price Band (p10 — p50 — p90)</th>
                <th className="py-2 px-2 text-right">P(+1.5%)</th>
                <th className="py-2 px-2">Volume Footprint</th>
                <th className="py-2 px-2 text-right">RVOL / CMF</th>
                <th className="py-2 pl-2">Signal &amp; Fusion</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {rows.slice(0, 60).map((s) => (
                <tr key={s.symbol} className="hover:bg-slate-900/40">
                  <td className="py-2.5 pr-2">
                    <div className="flex items-center gap-1.5">
                      <button onClick={() => onSelectStock(s.symbol)} className="font-bold text-white hover:text-rose-300">
                        {s.symbol}
                      </button>
                      {s.owned && <span className="rounded bg-indigo-500/20 px-1 py-0.5 text-[9px] font-bold text-indigo-300">HELD</span>}
                    </div>
                    <div className="text-[10px] text-slate-500">{s.sector}</div>
                  </td>
                  <td className="py-2.5 px-2 text-right font-mono-num font-bold text-white">₹{s.price}</td>
                  <td className="py-2.5 px-2 font-mono-num">
                    <div className="flex items-center gap-1.5 text-[11px]">
                      <span className="text-rose-300">₹{s.pred_3d_low}</span>
                      <span className="text-slate-600">—</span>
                      <span className={`font-black ${s.pred_3d_mid_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                        ₹{s.pred_3d_mid} ({pct(s.pred_3d_mid_pct)})
                      </span>
                      <span className="text-slate-600">—</span>
                      <span className="text-emerald-300">₹{s.pred_3d_high}</span>
                    </div>
                    <div className="text-[10px] text-slate-500">
                      Band {pct(s.pred_3d_low_pct, 1)} to {pct(s.pred_3d_high_pct, 1)} · 3D SL ₹{s.stop_3d}
                    </div>
                  </td>
                  <td className="py-2.5 px-2 text-right font-mono-num">
                    <div className={`font-bold ${s.p_up_1_5_pct >= 34 ? 'text-emerald-300' : 'text-slate-300'}`}>{s.p_up_1_5_pct}%</div>
                    <div className="text-[10px] text-slate-500">P(&gt;0) {s.p_positive_pct}%</div>
                  </td>
                  <td className="py-2.5 px-2">
                    <span className={`inline-block rounded-md border px-2 py-0.5 text-[10px] font-bold ${FOOTPRINT_BADGE[s.footprint] ?? ''}`}>
                      {s.footprint}
                    </span>
                    <div className="mt-0.5 max-w-[210px] truncate text-[10px] text-slate-500" title={s.footprint_reason}>
                      {s.footprint_reason}
                    </div>
                  </td>
                  <td className="py-2.5 px-2 text-right font-mono-num text-[11px]">
                    <div className="text-white">{s.rvol_1d}× vol</div>
                    <div className={s.cmf_5d >= 0 ? 'text-emerald-300' : 'text-rose-300'}>CMF {s.cmf_5d >= 0 ? '+' : ''}{s.cmf_5d}</div>
                  </td>
                  <td className="py-2.5 pl-2">
                    <span className={`inline-block rounded-md border px-2 py-0.5 text-[10px] font-bold ${SIGNAL_BADGE[s.signal] ?? ''}`}>
                      {s.signal}
                    </span>
                    {s.fusion_notes.length > 0 && (
                      <div className="mt-0.5 text-[10px] text-cyan-300">{s.fusion_notes.join(' · ')}</div>
                    )}
                  </td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-xs text-slate-500">
                    No stocks match this filter today. Try switching to All or My Holdings.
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
