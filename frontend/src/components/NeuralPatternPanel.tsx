import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Cpu, RefreshCw, Search, ShieldCheck, Zap } from 'lucide-react'
import { fetchNeuralPatternNet, runNeuralWeightFeedback } from '../api'
import type { NeuralPatternData, NeuralPatternStock } from '../types'

interface NeuralPatternPanelProps {
  onSelectStock: (symbol: string) => void
}

const SIG_BADGE: Record<string, string> = {
  'Neural Buy': 'border-fuchsia-400/50 bg-fuchsia-500/20 text-fuchsia-200',
  'Neural Caution': 'border-rose-400/50 bg-rose-500/20 text-rose-200',
  Neutral: 'border-slate-700 bg-slate-900 text-slate-300',
}

function pct(v: number, digits = 2): string {
  return `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`
}

function AttentionStrip({ weights }: { weights: number[] }) {
  const maxW = Math.max(...weights, 0.001)
  return (
    <div className="flex h-6 w-32 items-end gap-[1px]" title="30-day neural attention weights (left = 30d ago, right = today)">
      {weights.map((w, i) => {
        const hPct = Math.max(12, Math.round((w / maxW) * 100))
        const isPeak = w >= maxW * 0.85
        return (
          <div
            key={i}
            className="flex-1 rounded-t-[1px]"
            style={{
              height: `${hPct}%`,
              background: isPeak ? '#f0abfc' : i >= 25 ? '#22d3ee' : '#a855f7',
              opacity: 0.35 + (w / maxW) * 0.65,
            }}
          />
        )
      })}
    </div>
  )
}

export function NeuralPatternPanel({ onSelectStock }: NeuralPatternPanelProps) {
  const [data, setData] = useState<NeuralPatternData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<'all' | 'buys' | 'holdings' | 'caution'>('holdings')
  const [search, setSearch] = useState('')
  const [updatingFb, setUpdatingFb] = useState(false)

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      setData(await fetchNeuralPatternNet(refresh))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Neural Pattern Net failed')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  const handleFeedbackBackprop = async () => {
    setUpdatingFb(true)
    try {
      const fb = await runNeuralWeightFeedback()
      setData((prev) => (prev ? { ...prev, feedback: fb } : prev))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Feedback backprop failed')
    } finally {
      setUpdatingFb(false)
    }
  }

  const rows = useMemo(() => {
    const src = data?.stocks ?? []
    const q = search.trim().toUpperCase()
    return src.filter((s: NeuralPatternStock) => {
      if (q && !s.symbol.includes(q) && !s.name.toUpperCase().includes(q)) return false
      if (filter === 'buys') return s.signal === 'Neural Buy'
      if (filter === 'holdings') return s.owned
      if (filter === 'caution') return s.signal === 'Neural Caution'
      return true
    })
  }, [data, filter, search])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-fuchsia-500/30 bg-[#0C1324] p-10 text-center">
        <Cpu className="mx-auto h-8 w-8 animate-pulse text-fuchsia-400" />
        <div className="mt-3 text-sm font-bold text-white">Training PyTorch 1D-CNN + Temporal Attention on GPU...</div>
        <div className="mt-1 text-xs text-slate-400">3-seed bagged neural network over 30-day × 8-channel tensors (~30s on first run)</div>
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
  const arch = data.architecture
  const oos = data.oos_validation

  return (
    <div className="space-y-5">
      {/* HEADER + ARCHITECTURE + OOS BENCHMARK */}
      <div className="rounded-2xl border border-fuchsia-500/35 bg-gradient-to-br from-[#1B0924] via-[#0C1324] to-[#081020] p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="flex items-center gap-2 text-base font-extrabold text-white">
                <Cpu className="h-4 w-4 text-fuchsia-400" /> {arch.name}
              </h3>
              <span className="rounded-full border border-fuchsia-400/40 bg-fuchsia-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-fuchsia-200">
                {arch.device} · {arch.parameters.toLocaleString('en-IN')} params · Bot #11
              </span>
            </div>
            <p className="mt-1 max-w-3xl text-xs text-slate-400">
              Reads raw <strong className="text-slate-200">{arch.input_shape}</strong> candlestick, wick, volume &amp; NIFTY-alpha tensors directly with parallel 3d/5d/9d convolutions and GroupNorm.
              Target: <strong className="text-fuchsia-200">{arch.target}</strong>. Attention bars show which exact days in the last 30 sessions the network focuses on.
            </p>
          </div>
          <button
            onClick={() => load(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-fuchsia-500/40 bg-fuchsia-500/15 px-3.5 py-2 text-xs font-semibold text-fuchsia-200 hover:bg-fuchsia-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Retraining GPU...' : 'Retrain Neural Net'}
          </button>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS Unseen Sequences</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-white">{oos.test_sequences.toLocaleString('en-IN')}</div>
            <div className="text-[10px] text-slate-500">{oos.test_start}+ ({oos.purge_days}d purge)</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Top vs Bot Decile (10D α)</div>
            <div className={`mt-0.5 font-mono-num text-sm font-black ${oos.decile_spread_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
              {pct(oos.decile_spread_pct)}
            </div>
            <div className="text-[10px] text-slate-500">{pct(oos.top_decile_avg_10d_pct)} vs {pct(oos.bottom_decile_avg_10d_pct)}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS AUC / IC</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-fuchsia-300">
              {oos.oos_auc} <span className="text-xs text-slate-400">· IC {oos.oos_spearman_ic >= 0 ? '+' : ''}{oos.oos_spearman_ic.toFixed(3)}</span>
            </div>
            <div className="text-[10px] text-slate-500">best epoch {arch.best_epoch}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Top-Decile Beat NIFTY</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-emerald-300">{oos.top_decile_hit_pct}%</div>
            <div className="text-[10px] text-slate-500">vs {oos.base_hit_rate_pct}% base rate</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">OOS 5D Price MAE / Band</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-amber-200">
              {oos.oos_price_mae_5d_pct ?? '—'}% <span className="text-xs text-slate-400">· {oos.oos_band_coverage_5d_pct ?? '—'}% in-band</span>
            </div>
            <div className="text-[10px] text-slate-500">Pinball q10–q50–q90 (target 80%)</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
            <div className="text-[10px] uppercase text-slate-400">Weights Version</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-cyan-300">
              v{data.feedback?.weight_version ?? arch.weight_version ?? 1}{' '}
              <span className="text-xs text-slate-400">({data.feedback?.updates_applied ?? 0} backprop)</span>
            </div>
            <div className="text-[10px] text-slate-500">{data.elapsed_seconds}s · {arch.weights_saved ? '.pt saved' : 'in memory'}</div>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-fuchsia-500/25 bg-fuchsia-950/15 px-3 py-2 text-xs text-fuchsia-100">
          <ShieldCheck className="h-4 w-4 shrink-0 text-fuchsia-300" />
          <span>{oos.honest_verdict}</span>
        </div>
      </div>

      {/* ONLINE FEEDBACK BACKPROPAGATION & WEIGHT EVOLUTION */}
      {data.feedback && (
        <div className="rounded-2xl border border-cyan-500/30 bg-[#0A1324] p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
                <Zap className="h-4 w-4 text-cyan-300" /> Self-Adjusting Weight Feedback Loop (Experience-Replay Backprop · v{data.feedback.weight_version})
              </h4>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                Logs every stock&apos;s 5-day rupee price forecast daily. Once real T+5 prices arrive ({data.feedback.pending_for_backprop}/{data.feedback.min_feedback_required} ready),
                PyTorch runs low-LR backpropagation (80% historical replay + 20% live errors) and promotes new weights ONLY if Pinball Loss beats Champion.
              </p>
            </div>
            <button
              onClick={handleFeedbackBackprop}
              disabled={updatingFb}
              className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${updatingFb ? 'animate-spin' : ''}`} />
              {updatingFb ? 'Running Backprop...' : 'Grade & Adjust Weights'}
            </button>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
              <div className="text-[10px] uppercase text-slate-500">Logged 5D Forecasts</div>
              <div className="font-mono-num text-sm font-black text-white">
                {data.feedback.total_logged.toLocaleString('en-IN')} <span className="text-[11px] font-normal text-slate-400">({data.feedback.logged_days}d)</span>
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
              <div className="text-[10px] uppercase text-slate-500">Matured / Ready</div>
              <div className="font-mono-num text-sm font-black text-cyan-300">
                {data.feedback.matured_count} <span className="text-[11px] font-normal text-slate-400">({data.feedback.pending_for_backprop}/{data.feedback.min_feedback_required} queued)</span>
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
              <div className="text-[10px] uppercase text-slate-500">Live Realized MAE</div>
              <div className="font-mono-num text-sm font-black text-white">
                {data.feedback.live_mae_pct !== null ? `${data.feedback.live_mae_pct}%` : 'Pending T+5'}
              </div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
              <div className="text-[10px] uppercase text-slate-500">Live Band Coverage</div>
              <div className="font-mono-num text-sm font-black text-emerald-300">
                {data.feedback.live_in_band_pct !== null ? `${data.feedback.live_in_band_pct}%` : 'Pending T+5'}
              </div>
            </div>
          </div>
          <p className="mt-2 text-[11px] text-slate-400">{data.feedback.last_reason}</p>
        </div>
      )}

      {/* LIVE SCORED STOCKS WITH 30-DAY ATTENTION HEATMAPS */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {([
              ['buys', `Neural Buys (${data.stocks.filter((s) => s.signal === 'Neural Buy').length})`],
              ['holdings', `My Holdings (${data.holdings_neural.length})`],
              ['caution', `Neural Caution (${data.stocks.filter((s) => s.signal === 'Neural Caution').length})`],
              ['all', `All (${data.stocks.length})`],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setFilter(k)}
                className={`rounded-lg border px-2.5 py-1 text-xs font-semibold transition ${
                  filter === k ? 'border-fuchsia-400/50 bg-fuchsia-500/20 text-fuchsia-200' : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200'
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
              className="w-40 rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 font-mono-num text-xs text-white placeholder-slate-500 focus:border-fuchsia-400 focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-2">Stock</th>
                <th className="py-2 px-2 text-right">Now (₹)</th>
                <th className="py-2 px-2">Neural 5-Day Price Forecast (p10 — p50 — p90)</th>
                <th className="py-2 px-2 text-right">10D α Odds</th>
                <th className="py-2 px-2">Pattern Shape</th>
                <th className="py-2 px-2">30-Day Attention Map</th>
                <th className="py-2 pl-2">Signal</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {rows.slice(0, 60).map((s) => (
                <tr key={s.symbol} className="hover:bg-slate-900/40">
                  <td className="py-2.5 pr-2">
                    <div className="flex items-center gap-1.5">
                      <button onClick={() => onSelectStock(s.symbol)} className="font-bold text-white hover:text-fuchsia-300">
                        {s.symbol}
                      </button>
                      {s.owned && <span className="rounded bg-indigo-500/20 px-1 py-0.5 text-[9px] font-bold text-indigo-300">HELD</span>}
                    </div>
                    <div className="text-[10px] text-slate-500">{s.sector}</div>
                  </td>
                  <td className="py-2.5 px-2 text-right font-mono-num font-bold text-white">₹{s.price}</td>
                  <td className="py-2.5 px-2 font-mono-num">
                    {s.pred_5d_mid !== undefined ? (
                      <>
                        <div className="flex items-center gap-1.5 text-[11px]">
                          <span className="text-rose-300">₹{s.pred_5d_low}</span>
                          <span className="text-slate-600">—</span>
                          <span className={`font-black ${(s.pred_5d_mid_pct ?? 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                            ₹{s.pred_5d_mid} ({pct(s.pred_5d_mid_pct ?? 0)})
                          </span>
                          <span className="text-slate-600">—</span>
                          <span className="text-emerald-300">₹{s.pred_5d_high}</span>
                        </div>
                        <div className="text-[10px] text-slate-500">
                          5D Band {pct(s.pred_5d_low_pct ?? 0, 1)} to {pct(s.pred_5d_high_pct ?? 0, 1)}
                        </div>
                      </>
                    ) : (
                      <span className="text-slate-500">—</span>
                    )}
                  </td>
                  <td className="py-2.5 px-2 text-right font-mono-num">
                    <div className={`font-black ${s.neural_win_prob_pct >= 53 ? 'text-fuchsia-300' : s.neural_win_prob_pct <= 45 ? 'text-rose-300' : 'text-slate-200'}`}>
                      {s.neural_win_prob_pct}%
                    </div>
                    <div className={`text-[10px] ${s.expected_10d_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                      10D α {pct(s.expected_10d_pct)}
                    </div>
                  </td>
                  <td className="py-2.5 px-2">
                    <div className="font-semibold text-slate-200">{s.pattern}</div>
                    <div className="text-[10px] text-slate-500">{s.attention_focus}</div>
                  </td>
                  <td className="py-2.5 px-2">
                    <AttentionStrip weights={s.attention_30d} />
                  </td>
                  <td className="py-2.5 pl-2">
                    <span className={`inline-block rounded-md border px-2 py-0.5 text-[10px] font-bold ${SIG_BADGE[s.signal] ?? ''}`}>
                      {s.signal}
                    </span>
                    {s.omni_win_prob_pct !== null && (
                      <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">Omni-ML {s.omni_win_prob_pct}%</div>
                    )}
                  </td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-xs text-slate-500">
                    No stocks match this filter today.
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
