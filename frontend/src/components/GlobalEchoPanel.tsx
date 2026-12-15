import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Globe2, Moon, RefreshCw, TrendingDown, TrendingUp } from 'lucide-react'
import { fetchGlobalEcho } from '../api'
import type { EchoStockRow, GlobalEchoData } from '../types'

interface GlobalEchoPanelProps {
  onSelectStock: (symbol: string) => void
}

function pct(v: number | null | undefined, d = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return `${v >= 0 ? '+' : ''}${v.toFixed(d)}%`
}

function tone(v: number | null | undefined): string {
  if (v === null || v === undefined) return 'text-slate-400'
  return v >= 0 ? 'text-emerald-300' : 'text-rose-300'
}

function continuation(row: EchoStockRow): string {
  const up = row.predicted_gap_pct >= 0
  const c = up ? row.gap_continuation_up_pct : row.gap_continuation_down_pct
  if (c === null || c === undefined) return '—'
  const extends_ = up ? c > 0.15 : c < -0.15
  const fades = up ? c < -0.15 : c > 0.15
  return `${extends_ ? 'Extends' : fades ? 'Fades' : 'Flat'} (${pct(c, 1)} intraday)`
}

function GapTable({ rows, onSelectStock }: { rows: EchoStockRow[]; onSelectStock: (s: string) => void }) {
  return (
    <table className="w-full text-left text-xs">
      <thead>
        <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
          <th className="py-1.5 pr-2">Stock</th>
          <th className="py-1.5 px-2">Expected Open</th>
          <th className="py-1.5 px-2">Driven by</th>
          <th className="py-1.5 px-2">Model reliability</th>
          <th className="py-1.5 pl-2">After big gaps it…</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-800/60">
        {rows.map((r) => (
          <tr key={r.symbol}>
            <td className="py-1.5 pr-2">
              <button onClick={() => onSelectStock(r.symbol)} className="font-bold text-white hover:text-sky-300">
                {r.symbol}
              </button>
              {r.owned && <span className="ml-1 rounded bg-indigo-500/20 px-1 py-0.5 text-[9px] font-bold text-indigo-300">HELD</span>}
              <div className="text-[10px] text-slate-500">{r.sector}</div>
            </td>
            <td className={`py-1.5 px-2 font-mono-num text-sm font-black ${tone(r.predicted_gap_pct)}`}>{pct(r.predicted_gap_pct)}</td>
            <td className="py-1.5 px-2 text-[11px] text-slate-300">
              {r.drivers_explain.length
                ? r.drivers_explain.map((e) => `${e.driver} ${pct(e.contrib_pct, 1)}`).join(' · ')
                : 'Broad global move'}
            </td>
            <td className="py-1.5 px-2 font-mono-num text-[11px]">
              <span className={(r.oos_sign_hit_pct ?? 0) >= 60 ? 'text-emerald-300' : 'text-slate-400'}>
                {r.oos_sign_hit_pct !== null ? `${r.oos_sign_hit_pct}% sign hit` : '—'}
              </span>
              <span className="text-slate-500"> · ρ {r.oos_corr}</span>
            </td>
            <td className="py-1.5 pl-2 text-[11px] text-slate-300">{continuation(r)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function GlobalEchoPanel({ onSelectStock }: GlobalEchoPanelProps) {
  const [data, setData] = useState<GlobalEchoData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [view, setView] = useState<'portfolio' | 'market' | 'links'>('portfolio')

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      setData(await fetchGlobalEcho(refresh))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load overnight echo')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-sky-500/30 bg-[#0C1324] p-10 text-center">
        <Moon className="mx-auto h-8 w-8 animate-pulse text-sky-400" />
        <div className="mt-3 text-sm font-bold text-white">Aligning 2 years of US, commodity and FX sessions to NSE opens...</div>
      </div>
    )
  }
  if (error && !data) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-6 text-center">
        <AlertTriangle className="mx-auto h-6 w-6 text-rose-400" />
        <div className="mt-2 text-sm font-bold text-rose-200">{error}</div>
        <button onClick={() => load(true)} className="mt-3 rounded-lg border border-rose-500/40 bg-rose-500/20 px-4 py-1.5 text-xs font-semibold text-rose-100">Retry</button>
      </div>
    )
  }
  if (!data) return null

  const mq = data.model_quality

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-sky-500/30 bg-gradient-to-br from-[#0A1630] via-[#0C1326] to-[#090F1D] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-sky-400/40 bg-sky-500/15">
              <Globe2 className="h-5 w-5 text-sky-300" />
            </div>
            <div>
              <h3 className="text-base font-extrabold tracking-tight text-white">Global Overnight Echo · US Night + Asia Morning → Today's NSE Open</h3>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                {data.drivers_count} global drivers — US indices, Indian ADRs, INDA, crude, metals, yields, the dollar, and 6 Asian markets (Japan, Korea, Taiwan, Australia, Hong Kong, Shanghai) using only hourly bars closed by 09:00 IST.
                Forecasting the {data.target_session} open vs the {data.last_nse_session} close. Per-stock models trained on {data.sessions_modeled} sessions, tested on the newest 30%.
              </p>
            </div>
          </div>
          <button
            onClick={() => load(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-500/40 bg-sky-500/15 px-3.5 py-2 text-xs font-semibold text-sky-200 hover:bg-sky-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Refreshing...' : 'Refresh Overnight'}
          </button>
        </div>

        <div className={`mt-4 rounded-lg border px-3 py-2 text-xs font-semibold ${data.uses_asia ? 'border-emerald-500/35 bg-emerald-950/15 text-emerald-200' : 'border-amber-500/35 bg-amber-950/15 text-amber-200'}`}>
          Model in use: {data.mode}
          {!data.uses_asia && ' — the forecast upgrades automatically at 09:00 IST on trading days once Asian hourly bars have closed.'}
        </div>

        <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">US-only model (OOS)</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-white">{mq.us_only.median_sign_hit_pct ?? '—'}%</div>
            <div className="text-[10px] text-slate-500">sign hit · ρ {mq.us_only.median_corr ?? '—'}</div>
          </div>
          <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/15 p-3">
            <div className="text-[10px] uppercase text-emerald-300">US + Asia model (OOS)</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-emerald-300">{mq.us_asia.median_sign_hit_pct ?? '—'}%</div>
            <div className="text-[10px] text-slate-400">sign hit · ρ {mq.us_asia.median_corr ?? '—'}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Reliable stocks</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-sky-300">{mq.reliable_stocks} / {data.stocks_modeled}</div>
            <div className="text-[10px] text-slate-500">hit ≥ 58% and ρ ≥ 0.15</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Last NSE close</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-white">{data.last_nse_session}</div>
            <div className="text-[10px] text-slate-500">gaps are vs this close</div>
          </div>
        </div>

        {/* Driver scoreboard */}
        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
          {[...data.drivers.filter((d) => d.group !== 'Asia (pre-open)').slice(0, 12), ...data.drivers.filter((d) => d.group === 'Asia (pre-open)')].map((d) => (
            <div key={d.driver} className={`rounded-lg border px-2.5 py-2 ${Math.abs(d.z) >= 1.5 ? 'border-amber-500/40 bg-amber-950/15' : 'border-slate-800 bg-slate-950/60'}`}>
              <div className="truncate text-[10px] text-slate-400">{d.name}</div>
              <div className={`font-mono-num text-sm font-black ${tone(d.move_pct)}`}>{pct(d.move_pct)}</div>
              <div className="truncate font-mono-num text-[10px] text-slate-500">
                {d.group === 'Asia (pre-open)' ? d.as_of : `z ${d.z >= 0 ? '+' : ''}${d.z}`} · {d.links_count} links
              </div>
            </div>
          ))}
        </div>

        {data.gap_behaviour.length > 0 && (
          <div className="mt-4 overflow-x-auto rounded-xl border border-slate-800 bg-slate-950/60 p-3">
            <div className="text-[11px] font-bold uppercase text-slate-400">How NSE stocks behave after the open (2 years, all modeled stocks)</div>
            <table className="mt-1.5 w-full text-left text-xs">
              <thead>
                <tr className="text-[10px] uppercase text-slate-500">
                  <th className="py-1 pr-2">Opening gap</th>
                  <th className="py-1 px-2">Stock-days</th>
                  <th className="py-1 px-2">Avg open → close</th>
                  <th className="py-1 pl-2">Closed above open</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {data.gap_behaviour.map((g) => (
                  <tr key={g.bucket}>
                    <td className="py-1 pr-2 text-slate-200">{g.bucket}</td>
                    <td className="py-1 px-2 font-mono-num text-slate-400">{g.count.toLocaleString('en-IN')}</td>
                    <td className={`py-1 px-2 font-mono-num font-bold ${tone(g.avg_open_to_close_pct)}`}>{pct(g.avg_open_to_close_pct)}</td>
                    <td className="py-1 pl-2 font-mono-num text-slate-300">{g.close_above_open_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-1 text-[10px] text-slate-500">Big gap-downs have tended to recover during the day and gap-ups to fade slightly — so don't chase gap-ups at 09:15; quality names gapping down hard have been better entries.</p>
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
            <Moon className="h-4 w-4 text-sky-400" /> Expected Opening Gaps
          </h4>
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
            {([
              ['portfolio', `My Holdings (${data.portfolio_gaps.length})`],
              ['market', 'Biggest Up / Down'],
              ['links', `Strongest Links (${data.links.length})`],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setView(k)}
                className={`rounded-md px-2.5 py-1 transition ${view === k ? 'bg-sky-500/20 text-sky-200' : 'text-slate-400 hover:text-slate-200'}`}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-3 overflow-x-auto">
          {view === 'portfolio' && <GapTable rows={data.portfolio_gaps} onSelectStock={onSelectStock} />}
          {view === 'market' && (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
              <div>
                <div className="mb-1 flex items-center gap-1 text-[11px] font-bold uppercase text-emerald-300">
                  <TrendingUp className="h-3.5 w-3.5" /> Gap-up candidates
                </div>
                <GapTable rows={data.predicted_gaps_up} onSelectStock={onSelectStock} />
              </div>
              <div>
                <div className="mb-1 flex items-center gap-1 text-[11px] font-bold uppercase text-rose-300">
                  <TrendingDown className="h-3.5 w-3.5" /> Gap-down risk
                </div>
                <GapTable rows={data.predicted_gaps_down} onSelectStock={onSelectStock} />
              </div>
            </div>
          )}
          {view === 'links' && (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-1.5 pr-2">Global driver → NSE stock</th>
                  <th className="py-1.5 px-2">Correlation (Y1 / Y2)</th>
                  <th className="py-1.5 px-2">Gap per 1% driver move</th>
                  <th className="py-1.5 pl-2 text-right">Tonight's implied gap</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {data.links.slice(0, 40).map((l) => (
                  <tr key={`${l.driver}-${l.symbol}`}>
                    <td className="py-1.5 pr-2">
                      <span className="text-slate-300">{l.driver_name}</span> <span className="text-slate-500">→</span>{' '}
                      <button onClick={() => onSelectStock(l.symbol)} className="font-bold text-white hover:text-sky-300">{l.symbol}</button>
                      {l.owned && <span className="ml-1 rounded bg-indigo-500/20 px-1 py-0.5 text-[9px] font-bold text-indigo-300">HELD</span>}
                    </td>
                    <td className="py-1.5 px-2 font-mono-num text-slate-300">
                      {l.corr >= 0 ? '+' : ''}{l.corr} <span className="text-slate-500">({l.corr_y1} / {l.corr_y2}) · t={l.t_stat}</span>
                    </td>
                    <td className="py-1.5 px-2 font-mono-num text-slate-300">{l.beta >= 0 ? '+' : ''}{l.beta.toFixed(2)}%</td>
                    <td className={`py-1.5 pl-2 text-right font-mono-num font-bold ${tone(l.live_implied_gap_pct)}`}>
                      {pct(l.live_implied_gap_pct)} <span className="text-[10px] font-normal text-slate-500">({pct(l.live_driver_move_pct, 1)})</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <p className="mt-3 text-[10px] text-slate-500">
          {mq.note} Gaps are mostly priced in at 09:15 — use this to avoid chasing or panic at the open, and to see whether a stock tends to extend or fade its gap.
        </p>
      </div>
    </div>
  )
}
