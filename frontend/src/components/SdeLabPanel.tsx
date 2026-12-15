import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, ArrowUpDown, RefreshCw, Sigma, Zap } from 'lucide-react'
import { fetchSdeLab } from '../api'
import type { SdeLabData, SdeStockRow } from '../types'

interface SdeLabPanelProps {
  onSelectStock: (symbol: string) => void
}

type SortKey = 'ev_std_pct' | 'p_up_std_pct' | 'vol_now_pct' | 'jumps_per_year' | 'share_own_pct' | 'p_target_first_pct'

function pct(v: number | null | undefined, d = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return `${v >= 0 ? '+' : ''}${v.toFixed(d)}%`
}

function tone(v: number): string {
  return v >= 0 ? 'text-emerald-300' : 'text-rose-300'
}

function regimeStyle(r: string): string {
  if (r === 'Trending') return 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
  if (r === 'Mean-reverting') return 'border-sky-500/40 bg-sky-500/15 text-sky-300'
  return 'border-slate-700 bg-slate-800/80 text-slate-300'
}

function ShareBar({ m, s, o }: { m: number; s: number; o: number }) {
  return (
    <div className="flex h-2 w-28 overflow-hidden rounded-full bg-slate-800" title={`Market ${m}% · Sector ${s}% · Own ${o}%`}>
      <div className="bg-indigo-400" style={{ width: `${m}%` }} />
      <div className="bg-amber-400" style={{ width: `${s}%` }} />
      <div className="bg-slate-500" style={{ width: `${o}%` }} />
    </div>
  )
}

function StockDetail({ r, oddsModel, onSelectStock }: { r: SdeStockRow; oddsModel: string | null; onSelectStock: (s: string) => void }) {
  const g = r.garch
  const muD = r.drift_used_pct / 100 / 252
  return (
    <div className="rounded-xl border border-violet-500/30 bg-violet-950/10 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <button onClick={() => onSelectStock(r.symbol)} className="text-base font-extrabold text-white hover:text-violet-300">
            {r.symbol}
          </button>
          <span className="ml-2 text-xs text-slate-400">{r.name} · {r.sector} · ₹{r.price}</span>
        </div>
        <span className={`rounded-md border px-2 py-0.5 text-[10px] font-bold ${regimeStyle(r.regime)}`}>{r.regime}</span>
      </div>

      <div className="mt-3 overflow-x-auto rounded-lg border border-slate-800 bg-slate-950/80 p-3 font-mono-num text-[12px] leading-relaxed text-slate-200">
        <div>
          dx = [ {muD.toFixed(5)}{r.ar_significant ? ` ${r.rho >= 0 ? '+' : '−'} ${Math.abs(r.rho).toFixed(3)}·(r₋₁ − μ)` : ''} ] dt + √h dW
          {r.jumps_per_year > 0 ? ` + J·dN   (λ = ${r.jumps_per_year}/yr, J ≈ ${pct(r.jump_mean_pct, 1)} ± ${r.jump_abs_avg_pct.toFixed(1)}%)` : ''}
        </div>
        {g && (
          <div>
            h(t+1) = {g.w.toExponential(2)} + {g.a.toFixed(3)}·e(t)² + {g.b.toFixed(3)}·h(t)   (persistence {g.persistence.toFixed(3)})
          </div>
        )}
        <div className="text-slate-400">
          r_i = {r.beta_market.toFixed(2)}·r_NIFTY{r.gamma_sector !== null ? ` + ${r.gamma_sector.toFixed(2)}·r_sector` : ''} + ε_i
        </div>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 font-mono-num text-[11px] sm:grid-cols-4">
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2">
          <div className="text-[10px] text-slate-500">Drift used (raw)</div>
          <div className="text-slate-200">{pct(r.drift_used_pct)} <span className="text-slate-500">({pct(r.drift_raw_pct)} ± {r.drift_se_pct}%)</span></div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2">
          <div className="text-[10px] text-slate-500">Volatility now / long-run</div>
          <div className="text-slate-200">{r.vol_now_pct}% / {r.vol_long_run_pct}%</div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2">
          <div className="text-[10px] text-slate-500">10-day variance ratio</div>
          <div className="text-slate-200">{r.variance_ratio_10d} <span className="text-slate-500">(z {r.variance_ratio_z})</span></div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2">
          <div className="text-[10px] text-slate-500">Distance from 50-day trend</div>
          <div className={tone(r.deviation_from_trend_pct)}>{pct(r.deviation_from_trend_pct)}</div>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
          <div className="text-[10px] font-bold uppercase text-slate-400">Odds over 20 sessions ({oddsModel ?? 'fitted model'}, 4,000 paths)</div>
          <table className="mt-1.5 w-full text-left text-[11px]">
            <thead>
              <tr className="text-[10px] text-slate-500">
                <th className="py-0.5">Setup</th>
                <th className="py-0.5">Target first</th>
                <th className="py-0.5">Stop first</th>
                <th className="py-0.5">Neither</th>
                <th className="py-0.5">Days to exit</th>
              </tr>
            </thead>
            <tbody className="font-mono-num">
              <tr>
                <td className="py-0.5 text-slate-300">+5% / −4% (validated)</td>
                <td className="text-emerald-300">{r.p_up_std_pct}%</td>
                <td className="text-rose-300">{r.p_dn_std_pct}%</td>
                <td className="text-slate-400">{(100 - r.p_up_std_pct - r.p_dn_std_pct).toFixed(1)}%</td>
                <td className="text-slate-300">{r.exp_days_std}</td>
              </tr>
              <tr>
                <td className="py-0.5 text-slate-300">Plan: ₹{r.target} / ₹{r.stop_loss}</td>
                <td className="text-emerald-300">{r.p_target_first_pct}%</td>
                <td className="text-rose-300">{r.p_stop_first_pct}%</td>
                <td className="text-slate-400">{r.p_neither_pct}%</td>
                <td className="text-slate-300">{r.expected_days_to_exit}</td>
              </tr>
            </tbody>
          </table>
          {r.jump_risk && (
            <div className="mt-2 flex items-center gap-1 text-[11px] text-amber-300">
              <Zap className="h-3 w-3" /> Jump risk: big moves (~{r.jump_abs_avg_pct}%) are larger than the {r.stop_pct.toFixed(1)}% stop — size for the gap, not the stop.
            </div>
          )}
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3">
          <div className="text-[10px] font-bold uppercase text-slate-400">Simulated price range (10th / median / 90th percentile)</div>
          <table className="mt-1.5 w-full text-left text-[11px]">
            <tbody className="font-mono-num">
              {Object.entries(r.range).map(([h, [p10, p50, p90]]) => (
                <tr key={h}>
                  <td className="py-0.5 text-slate-400">+{h} sessions</td>
                  <td className="text-rose-300">₹{p10}</td>
                  <td className="text-white">₹{p50}</td>
                  <td className="text-emerald-300">₹{p90}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="mt-2 flex items-center gap-2 text-[10px] text-slate-400">
            <ShareBar m={r.share_market_pct} s={r.share_sector_pct} o={r.share_own_pct} />
            Market {r.share_market_pct}% · Sector {r.share_sector_pct}% · Own {r.share_own_pct}%
          </div>
        </div>
      </div>
    </div>
  )
}

export function SdeLabPanel({ onSelectStock }: SdeLabPanelProps) {
  const [data, setData] = useState<SdeLabData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [own, setOwn] = useState<'all' | 'owned' | 'new'>('all')
  const [regime, setRegime] = useState<string>('ALL')
  const [sortBy, setSortBy] = useState<SortKey>('ev_std_pct')
  const [selected, setSelected] = useState<string | null>(null)

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      const d = await fetchSdeLab(refresh)
      setData(d)
      setError(null)
      if (!selected && d.stocks.length) setSelected(d.stocks[0].symbol)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Price equation fit failed')
    } finally {
      setLoading(false)
    }
  }, [selected])

  useEffect(() => {
    load(false)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const rows = useMemo(() => {
    const list = (data?.stocks ?? []).filter((r) => {
      if (own === 'owned' && !r.owned) return false
      if (own === 'new' && r.owned) return false
      if (regime !== 'ALL' && r.regime !== regime) return false
      return true
    })
    return [...list].sort((a, b) => Number(b[sortBy]) - Number(a[sortBy]))
  }, [data, own, regime, sortBy])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-violet-500/30 bg-[#0C1324] p-10 text-center">
        <Sigma className="mx-auto h-8 w-8 animate-pulse text-violet-400" />
        <div className="mt-3 text-sm font-bold text-white">Fitting a stochastic differential equation to every stock and sector, then walk-forward testing the odds...</div>
        <p className="mt-1 text-xs text-slate-400">About 20 seconds.</p>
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

  const v = data.validation
  const sel = data.stocks.find((r) => r.symbol === selected) ?? null

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-violet-500/30 bg-gradient-to-br from-[#140E2A] via-[#0E1325] to-[#090F1D] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-violet-400/40 bg-violet-500/15">
              <Sigma className="h-5 w-5 text-violet-300" />
            </div>
            <div>
              <h3 className="text-base font-extrabold tracking-tight text-white">Price Equations · a fitted SDE for every stock and sector</h3>
              <p className="mt-1 font-mono-num text-xs text-violet-200">{data.equation}</p>
              <p className="mt-1 max-w-3xl text-xs text-slate-400">
                Drift, GARCH volatility, jumps and short-term momentum/reversal fitted to 2 years of daily prices for {data.stocks_fitted} stocks, NIFTY and 10 sectors; each stock is linked to the market and its sector.
                Odds come from simulating the fitted equation — not from exact price predictions.
              </p>
            </div>
          </div>
          <button
            onClick={() => load(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-violet-500/40 bg-violet-500/15 px-3.5 py-2 text-xs font-semibold text-violet-200 hover:bg-violet-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> {loading ? 'Refitting...' : 'Refit'}
          </button>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          {Object.entries(data.regime_counts).map(([k, n]) => (
            <div key={k} className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
              <div className="text-[10px] uppercase text-slate-400">{k}</div>
              <div className="mt-0.5 font-mono-num text-lg font-black text-white">{n}</div>
              <div className="text-[10px] text-slate-500">stocks (10-day variance ratio test)</div>
            </div>
          ))}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Best return model (AIC)</div>
            <div className="mt-0.5 text-[11px] text-slate-200">
              {Object.entries(data.best_model_counts).map(([k, n]) => `${k}: ${n}`).join(' · ')}
            </div>
          </div>
        </div>
      </div>

      {/* Validation */}
      {v.available && (
        <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-sm font-extrabold text-white">Do the odds work? Walk-forward test</h4>
            <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${v.has_skill ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200' : 'border-rose-500/40 bg-rose-500/15 text-rose-200'}`}>
              {v.has_skill ? `Modest skill: ${v.best_skill_vs_base_pct}% better than a constant base rate` : 'No skill vs a constant base rate'}
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-400">{v.setup}. {v.samples?.toLocaleString('en-IN')} predictions; realized hit rate {v.realized_hit_pct}%.</p>
          <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-500">
                  <th className="py-1 pr-2">Model variant</th>
                  <th className="py-1 px-2">Brier (lower better)</th>
                  <th className="py-1 px-2">Skill vs base</th>
                  <th className="py-1 pl-2">AUC</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono-num">
                <tr>
                  <td className="py-1 pr-2 text-slate-400">Constant base rate</td>
                  <td className="py-1 px-2 text-slate-400">{v.brier_base_rate}</td>
                  <td className="py-1 px-2 text-slate-500">—</td>
                  <td className="py-1 pl-2 text-slate-500">0.5</td>
                </tr>
                {v.variants?.map((x) => (
                  <tr key={x.variant} className={x.variant === v.best_variant ? 'bg-violet-950/20' : ''}>
                    <td className="py-1 pr-2 text-slate-200">{x.variant}{x.variant === v.best_variant ? ' ★' : ''}</td>
                    <td className="py-1 px-2 text-slate-300">{x.brier}</td>
                    <td className={`py-1 px-2 ${tone(x.skill_vs_base_pct)}`}>{pct(x.skill_vs_base_pct, 2)}</td>
                    <td className="py-1 pl-2 text-slate-300">{x.auc}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-500">
                  <th className="py-1 pr-2">Predicted odds</th>
                  <th className="py-1 px-2">Count</th>
                  <th className="py-1 px-2">Avg predicted</th>
                  <th className="py-1 pl-2">Actually happened</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono-num">
                {v.calibration?.map((c) => (
                  <tr key={c.bucket}>
                    <td className="py-1 pr-2 text-slate-200">{c.bucket}</td>
                    <td className="py-1 px-2 text-slate-400">{c.count}</td>
                    <td className="py-1 px-2 text-slate-300">{c.predicted_pct}%</td>
                    <td className="py-1 pl-2 font-bold text-white">{c.realized_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Sector equations */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <h4 className="text-sm font-extrabold text-white">Sector equations</h4>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-500">
                <th className="py-1.5 pr-2">Sector</th>
                <th className="py-1.5 px-2">β to NIFTY</th>
                <th className="py-1.5 px-2">Explained by market</th>
                <th className="py-1.5 px-2">Vol now / long-run</th>
                <th className="py-1.5 px-2">Jumps / yr</th>
                <th className="py-1.5 px-2">10-day VR</th>
                <th className="py-1.5 pl-2">Regime</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono-num">
              {data.sectors.map((s) => (
                <tr key={s.index}>
                  <td className="py-1.5 pr-2 font-sans font-bold text-white">{s.sector}</td>
                  <td className="py-1.5 px-2 text-slate-300">{s.beta_market}</td>
                  <td className="py-1.5 px-2 text-slate-300">{s.market_share_pct}%</td>
                  <td className="py-1.5 px-2 text-slate-300">{s.vol_now_pct}% / {s.vol_long_run_pct}%</td>
                  <td className="py-1.5 px-2 text-slate-300">{s.jumps_per_year} <span className="text-slate-500">(~{s.jump_abs_avg_pct}%)</span></td>
                  <td className="py-1.5 px-2 text-slate-300">{s.variance_ratio_10d}</td>
                  <td className="py-1.5 pl-2"><span className={`rounded border px-1.5 py-0.5 font-sans text-[10px] ${regimeStyle(s.regime)}`}>{s.regime}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Stock table + detail */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h4 className="text-sm font-extrabold text-white">Stock equations ({rows.length})</h4>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
              {([['all', 'All'], ['owned', 'My Portfolio'], ['new', 'New Only']] as const).map(([k, l]) => (
                <button key={k} onClick={() => setOwn(k)} className={`rounded-md px-2.5 py-1 ${own === k ? 'bg-violet-500/20 text-violet-200' : 'text-slate-400'}`}>{l}</button>
              ))}
            </div>
            <select value={regime} onChange={(e) => setRegime(e.target.value)} className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100">
              <option value="ALL">All regimes</option>
              {Object.keys(data.regime_counts).map((k) => <option key={k} value={k}>{k}</option>)}
            </select>
          </div>
        </div>

        {sel && <div className="mt-4"><StockDetail r={sel} oddsModel={data.odds_model} onSelectStock={onSelectStock} /></div>}

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-2">Stock</th>
                {([
                  ['ev_std_pct', 'EV (+5/−4)'],
                  ['p_up_std_pct', 'P(+5% first)'],
                  ['p_target_first_pct', 'P(plan target)'],
                  ['vol_now_pct', 'Vol now'],
                  ['jumps_per_year', 'Jumps/yr'],
                  ['share_own_pct', 'Market / sector / own'],
                ] as const).map(([k, l]) => (
                  <th key={k} className="cursor-pointer py-2 px-2 hover:text-violet-300" onClick={() => setSortBy(k)}>
                    <span className="inline-flex items-center gap-1">{l} <ArrowUpDown className="h-3 w-3" /></span>
                  </th>
                ))}
                <th className="py-2 pl-2">Regime</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {rows.slice(0, 60).map((r) => (
                <tr key={r.symbol} onClick={() => setSelected(r.symbol)} className={`cursor-pointer transition hover:bg-slate-800/40 ${selected === r.symbol ? 'bg-violet-950/20' : ''}`}>
                  <td className="py-2 pr-2">
                    <span className="font-bold text-white">{r.symbol}</span>
                    {r.owned && <span className="ml-1 rounded bg-indigo-500/20 px-1 py-0.5 text-[9px] font-bold text-indigo-300">HELD</span>}
                    {r.jump_risk && <span className="ml-1 rounded bg-amber-500/20 px-1 py-0.5 text-[9px] font-bold text-amber-300">JUMP RISK</span>}
                    <div className="text-[10px] text-slate-500">₹{r.price} · {r.sector}</div>
                  </td>
                  <td className={`py-2 px-2 font-mono-num font-bold ${tone(r.ev_std_pct)}`}>{pct(r.ev_std_pct, 2)}</td>
                  <td className="py-2 px-2 font-mono-num text-slate-200">{r.p_up_std_pct}% <span className="text-slate-500">/ {r.p_dn_std_pct}%</span></td>
                  <td className="py-2 px-2 font-mono-num text-slate-300">{r.p_target_first_pct}%</td>
                  <td className="py-2 px-2 font-mono-num text-slate-300">{r.vol_now_pct}%</td>
                  <td className="py-2 px-2 font-mono-num text-slate-300">{r.jumps_per_year}</td>
                  <td className="py-2 px-2"><ShareBar m={r.share_market_pct} s={r.share_sector_pct} o={r.share_own_pct} /></td>
                  <td className="py-2 pl-2"><span className={`rounded border px-1.5 py-0.5 text-[10px] ${regimeStyle(r.regime)}`}>{r.regime}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <ul className="mt-4 list-disc space-y-0.5 pl-4 text-[10px] text-slate-500">
          {data.notes.map((n) => <li key={n}>{n}</li>)}
        </ul>
      </div>
    </div>
  )
}
