import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, FileUp, HeartPulse, RefreshCw, Trash2 } from 'lucide-react'
import { clearTradebook, fetchCoachReport, uploadTradebook } from '../api'
import type { CoachReport } from '../types'

interface BehaviourCoachPanelProps {
  onSelectStock: (symbol: string) => void
}

function inr(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  const abs = Math.abs(v)
  const sign = v < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function pct(v: number | null | undefined, d = 1): string {
  if (v === null || v === undefined) return '—'
  return `${v >= 0 ? '+' : ''}${v.toFixed(d)}%`
}

const SEV: Record<string, string> = {
  high: 'border-rose-500/40 bg-rose-950/20',
  medium: 'border-amber-500/35 bg-amber-950/15',
  low: 'border-slate-700 bg-slate-900/60',
}

export function BehaviourCoachPanel({ onSelectStock }: BehaviourCoachPanelProps) {
  const [data, setData] = useState<CoachReport | null>(null)
  const [loading, setLoading] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement | null>(null)

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      setData(await fetchCoachReport(refresh))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Coach report failed')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  const handleFile = async (f: File | undefined) => {
    if (!f) return
    setUploading(true)
    setMsg(null)
    setError(null)
    try {
      const text = await f.text()
      const res = await uploadTradebook(text)
      setMsg(`Imported ${res.rows_parsed} trades (${res.rows_added} new) from ${res.first_date} to ${res.last_date}.`)
      await load(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed')
    } finally {
      setUploading(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  const handleClear = async () => {
    await clearTradebook()
    setMsg('Tradebook cleared.')
    await load(false)
  }

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-pink-500/30 bg-[#0C1324] p-10 text-center">
        <HeartPulse className="mx-auto h-8 w-8 animate-pulse text-pink-400" />
        <div className="mt-3 text-sm font-bold text-white">Reviewing your trading habits...</div>
      </div>
    )
  }
  if (!data) {
    return error ? (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-6 text-center text-sm text-rose-200">{error}</div>
    ) : null
  }

  const h = data.holdings
  const tb = data.tradebook
  const scoreTone = data.behaviour_score >= 70 ? 'text-emerald-300' : data.behaviour_score >= 50 ? 'text-amber-300' : 'text-rose-300'

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-pink-500/30 bg-gradient-to-br from-[#1A0D18] via-[#0E1325] to-[#090F1D] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-pink-400/40 bg-pink-500/15">
              <HeartPulse className="h-5 w-5 text-pink-300" />
            </div>
            <div>
              <h2 className="text-lg font-extrabold tracking-tight text-white">Behaviour Coach</h2>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                Measures your habits in rupees — anchoring on losers, selling winners early, chasing run-ups, averaging down and over-trading. Your trade data stays on this machine.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input ref={fileRef} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => handleFile(e.target.files?.[0])} />
            <button
              onClick={() => fileRef.current?.click()}
              disabled={uploading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-pink-500/40 bg-pink-500/15 px-3.5 py-2 text-xs font-semibold text-pink-200 hover:bg-pink-500/25 disabled:opacity-50"
            >
              <FileUp className="h-3.5 w-3.5" />
              {uploading ? 'Analysing trades...' : data.has_tradebook ? 'Add Tradebook CSV' : 'Upload Tradebook CSV'}
            </button>
            {data.has_tradebook && (
              <button onClick={handleClear} className="inline-flex items-center gap-1 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-400 hover:text-rose-300">
                <Trash2 className="h-3.5 w-3.5" /> Clear
              </button>
            )}
            <button
              onClick={() => load(true)}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
            </button>
          </div>
        </div>
        {msg && <div className="mt-3 rounded-lg border border-emerald-500/30 bg-emerald-950/20 px-3 py-2 text-xs text-emerald-200">{msg}</div>}
        {error && <div className="mt-3 rounded-lg border border-rose-500/30 bg-rose-950/20 px-3 py-2 text-xs text-rose-300">{error}</div>}

        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-5">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Behaviour Score</div>
            <div className={`mt-0.5 font-mono-num text-2xl font-black ${scoreTone}`}>{data.behaviour_score}</div>
            <div className="text-[10px] text-slate-500">{data.has_tradebook ? 'holdings + trade history' : 'holdings only'}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Stuck in deep losers</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-rose-300">{inr(h.deep_losers_value)}</div>
            <div className="text-[10px] text-slate-500">{h.deep_losers.length} stocks · {h.deep_losers_value_pct}% of equity</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Committee: sell these</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-amber-300">{h.losers_committee_says_trim_or_exit}</div>
            <div className="text-[10px] text-slate-500">deep losers rated Trim/Exit</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Positions</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-white">{h.equity_positions}</div>
            <div className="text-[10px] text-slate-500">{h.effective_positions} effective · {h.tiny_positions.length} under 0.5%</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Top-5 weight</div>
            <div className="mt-0.5 font-mono-num text-lg font-black text-white">{h.top5_weight_pct}%</div>
            <div className="text-[10px] text-slate-500">of equity</div>
          </div>
        </div>
      </div>

      {/* Insights */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <h3 className="text-sm font-extrabold text-white">What to fix first</h3>
        <div className="mt-3 space-y-2.5">
          {data.insights.map((i) => (
            <div key={i.title} className={`rounded-xl border p-3.5 ${SEV[i.severity]}`}>
              <div className="flex items-center gap-2">
                <AlertTriangle className={`h-3.5 w-3.5 ${i.severity === 'high' ? 'text-rose-400' : i.severity === 'medium' ? 'text-amber-400' : 'text-slate-400'}`} />
                <span className="text-xs font-bold text-white">{i.title}</span>
                <span className="text-[10px] uppercase text-slate-500">{i.severity}</span>
              </div>
              <p className="mt-1 text-[11px] text-slate-300">{i.detail}</p>
              <p className="mt-1 text-[11px] text-emerald-300">Fix: {i.fix}</p>
            </div>
          ))}
          {data.insights.length === 0 && <div className="text-xs text-slate-500">No significant behavioural issues detected.</div>}
        </div>
      </div>

      {/* Deep losers */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <h3 className="text-sm font-extrabold text-white">The "would I buy it today?" test — positions 20%+ under water</h3>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-1.5 pr-2">Stock</th>
                <th className="py-1.5 px-2">Your P&amp;L</th>
                <th className="py-1.5 px-2">Value now</th>
                <th className="py-1.5 px-2">Committee verdict</th>
                <th className="py-1.5 pl-2">Would buy today?</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {h.deep_losers.map((l) => (
                <tr key={l.symbol}>
                  <td className="py-1.5 pr-2"><button onClick={() => onSelectStock(l.symbol)} className="font-bold text-white hover:text-pink-300">{l.symbol}</button></td>
                  <td className="py-1.5 px-2 font-mono-num font-bold text-rose-300">{pct(l.pnl_pct)}</td>
                  <td className="py-1.5 px-2 font-mono-num text-slate-300">{inr(l.cur_val)} <span className="text-slate-500">(cost {inr(l.invested)})</span></td>
                  <td className="py-1.5 px-2 text-[11px]">
                    {l.committee_verdict ?? '—'} {l.composite !== null && <span className="text-slate-500">({l.composite?.toFixed(0)})</span>}
                  </td>
                  <td className={`py-1.5 pl-2 text-[11px] font-semibold ${l.would_buy_today ? 'text-emerald-300' : l.committee_verdict === 'Hold' ? 'text-slate-300' : 'text-rose-300'}`}>
                    {l.would_buy_today ? 'Yes' : l.committee_verdict === 'Hold' ? 'Maybe — no edge either way' : 'No'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Tradebook section */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <h3 className="text-sm font-extrabold text-white">Trade history analysis</h3>
        {!tb ? (
          <div className="mt-3 rounded-xl border border-dashed border-pink-500/30 bg-pink-950/10 p-4 text-xs text-slate-300">
            <p className="font-semibold text-pink-200">Upload your Zerodha tradebook to unlock: disposition effect, sold-too-early, chasing, averaging-down and over-trading costs.</p>
            <p className="mt-1 text-slate-400">{data.how_to_export}</p>
            {data.tradebook_error && <p className="mt-1 text-rose-300">Last analysis error: {data.tradebook_error}</p>}
          </div>
        ) : (
          <div className="mt-3 space-y-4">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
              {[
                ['Trades', `${tb.trades}`, `${tb.first_date} → ${tb.last_date}`],
                ['Round trips', `${tb.round_trips}`, `${tb.symbols_traded} symbols`],
                ['Realized P&L', inr(tb.realized_pnl), `Win rate ${tb.win_rate_pct ?? '—'}%`],
                ['Avg win / loss', `${pct(tb.avg_win_pct)} / ${pct(tb.avg_loss_pct)}`, `Payoff ${tb.payoff_ratio ?? '—'}x`],
                ['Hold: winners vs losers', `${tb.median_hold_days_winners ?? '—'}d / ${tb.median_hold_days_losers ?? '—'}d`, 'median days'],
                ['Activity', `${tb.activity.trades_per_month}/mo`, `cost ≈ ${inr(tb.activity.est_cost_drag_rs)}`],
              ].map(([k, v, sub]) => (
                <div key={k} className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                  <div className="text-[10px] uppercase text-slate-400">{k}</div>
                  <div className="mt-0.5 font-mono-num text-sm font-black text-white">{v}</div>
                  <div className="text-[10px] text-slate-500">{sub}</div>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                <div className="text-[11px] font-bold uppercase text-slate-400">Disposition effect</div>
                <div className="mt-1 font-mono-num text-xl font-black text-white">{tb.disposition.effect_pts !== null ? `${tb.disposition.effect_pts >= 0 ? '+' : ''}${tb.disposition.effect_pts} pts` : '—'}</div>
                <p className="mt-1 text-[11px] text-slate-400">
                  You realised {tb.disposition.pgr_pct ?? '—'}% of available gains vs {tb.disposition.plr_pct ?? '—'}% of available losses on sell days. Positive = selling winners faster than losers.
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                <div className="text-[11px] font-bold uppercase text-slate-400">Selling too early</div>
                <div className={`mt-1 font-mono-num text-xl font-black ${tb.sold_too_early.net_vs_holding_60d_rs > 0 ? 'text-rose-300' : 'text-emerald-300'}`}>
                  {inr(tb.sold_too_early.net_vs_holding_60d_rs)}
                </div>
                <p className="mt-1 text-[11px] text-slate-400">
                  Net value of sold shares 60 sessions later vs your sell price (left {inr(tb.sold_too_early.left_on_table_60d_rs)}, saved {inr(tb.sold_too_early.saved_by_selling_60d_rs)}). If held to today: {inr(tb.sold_too_early.net_if_held_until_today_rs)}.
                </p>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
                <div className="text-[11px] font-bold uppercase text-slate-400">Chasing &amp; averaging down</div>
                <p className="mt-1 text-[11px] text-slate-300">
                  {tb.chasing.chase_share_pct}% of buys followed a 15%+ run-up → next 20 sessions {pct(tb.chasing.chase_fwd_20d_avg_pct)} vs {pct(tb.chasing.other_fwd_20d_avg_pct)} for other buys.
                </p>
                <p className="mt-1 text-[11px] text-slate-300">
                  {tb.averaging_down.adds_to_losers} adds to losing positions → next 60 sessions {pct(tb.averaging_down.fwd_60d_avg_pct)} vs {pct(tb.averaging_down.other_buys_fwd_60d_avg_pct)}.
                </p>
              </div>
            </div>

            {tb.sold_too_early.worst.length > 0 && (
              <div>
                <div className="text-[11px] font-bold uppercase text-slate-400">Costliest early exits</div>
                <table className="mt-1 w-full text-left text-xs">
                  <tbody className="divide-y divide-slate-800/60">
                    {tb.sold_too_early.worst.slice(0, 6).map((w) => (
                      <tr key={`${w.symbol}-${w.date}`}>
                        <td className="py-1 pr-2 font-bold text-white">{w.symbol}</td>
                        <td className="py-1 px-2 text-slate-400">sold {w.date} @ ₹{w.sell_price}</td>
                        <td className="py-1 px-2 text-slate-400">60 sessions later ₹{w.price_60d_later}</td>
                        <td className={`py-1 pl-2 text-right font-mono-num font-bold ${w.delta_rs > 0 ? 'text-rose-300' : 'text-emerald-300'}`}>{inr(w.delta_rs)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {tb.unmatched_sell_note && <p className="text-[10px] text-slate-500">{tb.unmatched_sell_note}</p>}
          </div>
        )}
      </div>
    </div>
  )
}
