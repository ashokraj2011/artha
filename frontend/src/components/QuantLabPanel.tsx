import { useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Calculator,
  CheckCircle2,
  GitCompare,
  Layers,
  RefreshCw,
  Shield,
  ShieldCheck,
  Sliders,
  Sparkles,
} from 'lucide-react'
import { fetchOptionHedgeQuote } from '../api'
import type { OptionHedgeQuote, PortfolioQuantLabData } from '../types'

interface QuantLabPanelProps {
  data: PortfolioQuantLabData | null
  loading: boolean
  onRefresh: () => void
  onSelectStock: (symbol: string) => void
}

function fmtInr(val: number): string {
  const abs = Math.abs(val)
  const sign = val < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function QuantLabPanel({ data, loading, onRefresh, onSelectStock }: QuantLabPanelProps) {
  const [strikeOffset, setStrikeOffset] = useState<number>(-4)
  const [daysToExpiry, setDaysToExpiry] = useState<number>(30)
  const [customVix, setCustomVix] = useState<number>(14.5)
  const [coveragePct, setCoveragePct] = useState<number>(100)
  const [liveQuote, setLiveQuote] = useState<OptionHedgeQuote | null>(null)
  const [pricingOption, setPricingOption] = useState<boolean>(false)
  const [showAllRebal, setShowAllRebal] = useState<boolean>(false)

  useEffect(() => {
    if (data?.hedging?.default_quote) {
      setLiveQuote(data.hedging.default_quote)
      setCustomVix(Number(data.market_inputs.india_vix.toFixed(1)))
    }
  }, [data])

  const handleRecalculatePut = async (
    nextOffset = strikeOffset,
    nextDays = daysToExpiry,
    nextVix = customVix,
    nextCov = coveragePct
  ) => {
    setPricingOption(true)
    try {
      const q = await fetchOptionHedgeQuote({
        strike_offset_pct: nextOffset,
        days_to_expiry: nextDays,
        vix_pct: nextVix,
        hedge_coverage_pct: nextCov,
      })
      setLiveQuote(q)
    } catch {
      // keep existing quote
    } finally {
      setPricingOption(false)
    }
  }

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-indigo-500/30 bg-[#0B101D] p-10 text-center">
        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl border border-indigo-500/35 bg-indigo-500/15">
          <Calculator className="h-6 w-6 animate-pulse text-indigo-400" />
        </div>
        <h3 className="text-base font-bold text-white">Running 10-Level Quant Math Lab (qtmath)...</h3>
        <p className="mt-1 text-xs text-slate-400">
          Fitting 2-state Gaussian HMM on NIFTY 50, Ledoit-Wolf shrinkage covariance, PCA factors, ADF cointegration &amp; Black-Scholes Greeks...
        </p>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-8 text-center">
        <p className="text-sm text-slate-300">Quant Math Lab data not loaded yet.</p>
        <button
          onClick={onRefresh}
          className="mt-3 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Compute Quant Lab
        </button>
      </div>
    )
  }

  const { market_inputs: mi, hmm_regime: hmm, statistical_audit: audit, covariance_pca: pca, min_variance: mv, cointegrated_pairs: pairs, hedging } = data
  const activeQuote = liveQuote ?? hedging.default_quote
  const isLowVol = hmm.current_regime.includes('Low-Vol') || hmm.current_regime.includes('Calm')
  const rebalRows = showAllRebal ? mv.rebalance_table : mv.rebalance_table.slice(0, 12)
  const cointCount = pairs.filter((p) => p.cointegrated).length

  return (
    <div className="space-y-6">
      {/* HEADER BANNER */}
      <div className="rounded-2xl border border-indigo-500/30 bg-gradient-to-br from-[#0F172A] via-[#0C1324] to-[#0A0F1C] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-indigo-400/40 bg-indigo-500/15">
                <Calculator className="h-5 w-5 text-indigo-300" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-extrabold tracking-tight text-white">Quant Math Lab</h2>
                  <span className="rounded-full border border-indigo-400/40 bg-indigo-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-indigo-200">
                    {data.library}
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-slate-400">
                  Institutional portfolio math across all 10 quant levels — HMM Regimes, Deflated Sharpe Audit, Ledoit-Wolf PCA, Min-Variance Rebalancing, Cointegrated Pairs &amp; Black-Scholes NIFTY Hedging.
                </p>
              </div>
            </div>
          </div>

          <button
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-500/40 bg-indigo-500/15 px-3.5 py-2 text-xs font-semibold text-indigo-200 transition hover:bg-indigo-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Recomputing...' : 'Refresh Live Quant'}
          </button>
        </div>

        {/* LIVE MARKET INPUTS STRIP */}
        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">NIFTY 50 Spot</div>
            <div className="mt-0.5 font-mono-num text-sm font-extrabold text-white">
              {mi.nifty_spot.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">India VIX</div>
            <div className="mt-0.5 font-mono-num text-sm font-extrabold text-amber-300">{mi.india_vix.toFixed(2)}%</div>
          </div>
          <div className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">Equity Modeled</div>
            <div className="mt-0.5 font-mono-num text-sm font-extrabold text-sky-300">
              {fmtInr(mi.equity_portfolio_value_rs)}
            </div>
          </div>
          <div className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">Portfolio Beta</div>
            <div className="mt-0.5 font-mono-num text-sm font-extrabold text-white">{mi.portfolio_beta.toFixed(2)}β</div>
          </div>
          <div className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">Risk-Free Rate</div>
            <div className="mt-0.5 font-mono-num text-sm font-extrabold text-slate-200">{mi.risk_free_pct.toFixed(1)}%</div>
          </div>
          <div className="rounded-xl border border-slate-800/90 bg-slate-950/60 p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">NIFTY Lot Size</div>
            <div className="mt-0.5 font-mono-num text-sm font-extrabold text-indigo-300">
              {mi.nifty_lot_size} units ({data.compute_sec}s)
            </div>
          </div>
        </div>
      </div>

      {/* SECTION 1 (LEVEL 10): 2-STATE GAUSSIAN HMM MARKET REGIME DETECTOR */}
      <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-bold text-white">Level 10 · 2-State Gaussian HMM NIFTY Regime Filter</h3>
            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono-num text-[10px] text-slate-400">
              Causal Forward Filter (No Look-Ahead)
            </span>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono-num text-xs font-bold ${
              isLowVol
                ? 'border-emerald-500/45 bg-emerald-500/15 text-emerald-300'
                : 'border-rose-500/45 bg-rose-500/15 text-rose-300'
            }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            {hmm.current_regime} · {isLowVol ? hmm.bull_prob_pct.toFixed(1) : hmm.stress_prob_pct.toFixed(1)}% Prob
          </span>
        </div>

        <p className="mt-2 rounded-lg border border-slate-800/80 bg-slate-950/50 px-3 py-2 text-xs text-slate-300">
          <strong className="text-white">Regime Guidance:</strong> {hmm.action_guidance}
        </p>

        <div className="mt-4 grid grid-cols-1 gap-3 lg:grid-cols-3">
          {hmm.states.map((st) => {
            const calm = st.name.includes('Low-Vol') || st.name.includes('Calm')
            return (
              <div
                key={st.name}
                className={`rounded-xl border p-3.5 ${
                  calm ? 'border-emerald-500/25 bg-emerald-950/15' : 'border-rose-500/25 bg-rose-950/15'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className={`text-xs font-bold ${calm ? 'text-emerald-300' : 'text-rose-300'}`}>{st.name}</span>
                  <span className="font-mono-num text-sm font-extrabold text-white">{st.current_prob_pct.toFixed(1)}% Now</span>
                </div>
                <div className="mt-2.5 grid grid-cols-2 gap-2 font-mono-num text-[11px]">
                  <div className="rounded bg-slate-950/60 px-2 py-1.5">
                    <div className="text-[10px] text-slate-400">Ann. Volatility</div>
                    <div className="font-bold text-white">{st.ann_vol_pct.toFixed(1)}%</div>
                  </div>
                  <div className="rounded bg-slate-950/60 px-2 py-1.5">
                    <div className="text-[10px] text-slate-400">Persistence P(ii)</div>
                    <div className="font-bold text-white">{st.persistence_pct.toFixed(1)}%</div>
                  </div>
                  <div className="rounded bg-slate-950/60 px-2 py-1.5">
                    <div className="text-[10px] text-slate-400">Avg Duration</div>
                    <div className="font-bold text-slate-200">{st.avg_duration_days.toFixed(0)} days</div>
                  </div>
                  <div className="rounded bg-slate-950/60 px-2 py-1.5">
                    <div className="text-[10px] text-slate-400">Long-Run Share</div>
                    <div className="font-bold text-slate-200">{st.stationary_pct.toFixed(1)}%</div>
                  </div>
                </div>
              </div>
            )
          })}

          {/* 60-Day Regime Probability Spark-Bar Timeline */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3.5">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-bold text-slate-200">Last 60 Trading Days Regime Prob</span>
              <span className="font-mono-num text-[10px] text-slate-400">Green = Calm · Red = Stress</span>
            </div>
            <div className="mt-3 flex h-24 items-end gap-[2px]">
              {hmm.timeline.map((pt) => (
                <div
                  key={pt.date}
                  title={`${pt.date} · NIFTY ${pt.nifty} · Calm ${pt.bull_prob_pct}% / Stress ${pt.stress_prob_pct}%`}
                  className="flex h-full flex-1 flex-col justify-end overflow-hidden rounded-[1px] bg-rose-500/75"
                >
                  <div
                    className="w-full bg-emerald-500/85"
                    style={{ height: `${Math.max(0, Math.min(100, pt.bull_prob_pct))}%` }}
                  />
                </div>
              ))}
            </div>
            <div className="mt-1.5 flex justify-between font-mono-num text-[10px] text-slate-500">
              <span>{hmm.timeline[0]?.date}</span>
              <span>Trained on {hmm.train_days}d / Filtered {hmm.total_days}d</span>
              <span>{hmm.timeline[hmm.timeline.length - 1]?.date}</span>
            </div>
          </div>
        </div>
      </div>

      {/* SECTION 2 (LEVELS 2 & 10): SHARPE T-STAT, PSR & DEFLATED SHARPE ANTI-OVERFIT AUDIT */}
      <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-cyan-400" />
            <h3 className="text-sm font-bold text-white">Levels 2 &amp; 10 · Statistical Significance &amp; Deflated Sharpe (DSR) Audit</h3>
          </div>
          <span className="text-[11px] text-slate-400">Skill vs Luck after Skewness, Fat-Tails &amp; Multiple-Testing Penalty</span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
          {[audit.portfolio, audit.nifty].map((s, idx) => (
            <div
              key={s.label}
              className={`rounded-xl border p-4 ${
                idx === 0 ? 'border-cyan-500/30 bg-cyan-950/10' : 'border-slate-800 bg-slate-950/50'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold text-white">{s.label}</span>
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${
                    s.psr_pct >= 85
                      ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                      : s.psr_pct >= 65
                        ? 'border-amber-500/40 bg-amber-500/15 text-amber-200'
                        : 'border-slate-700 bg-slate-800 text-slate-300'
                  }`}
                >
                  {s.verdict}
                </span>
              </div>

              <div className="mt-3 grid grid-cols-3 gap-2 font-mono-num text-xs sm:grid-cols-6">
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">Sharpe</div>
                  <div className={`font-extrabold ${s.sharpe_ann >= 1 ? 'text-emerald-400' : s.sharpe_ann >= 0 ? 'text-white' : 'text-rose-400'}`}>
                    {s.sharpe_ann.toFixed(2)}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">t-Stat</div>
                  <div className="font-bold text-white">{s.t_stat.toFixed(2)}</div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">p-Value</div>
                  <div className="font-bold text-slate-200">{s.p_value.toFixed(3)}</div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">PSR (&gt;0)</div>
                  <div className="font-extrabold text-cyan-300">{s.psr_pct.toFixed(1)}%</div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">DSR ({s.n_trials_tested}x)</div>
                  <div className="font-extrabold text-indigo-300">{s.dsr_pct.toFixed(1)}%</div>
                </div>
                <div className="rounded-lg bg-slate-950/70 p-2">
                  <div className="text-[10px] text-slate-400">Vol Drag</div>
                  <div className="font-bold text-amber-300">-{s.vol_drag_pct.toFixed(2)}%</div>
                </div>
              </div>

              <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 font-mono-num text-[11px] text-slate-400">
                <span>
                  1Y Return <strong className={s.ann_return_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>{s.ann_return_pct >= 0 ? '+' : ''}{s.ann_return_pct.toFixed(1)}%</strong> · Vol {s.ann_vol_pct.toFixed(1)}%
                </span>
                <span>
                  Skew {s.skew.toFixed(2)} · Kurt {s.kurtosis.toFixed(2)} · {s.n_obs_days}d
                </span>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-3 flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-950/15 px-3.5 py-2.5 text-xs text-amber-100">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <div>
            <strong className="text-amber-300">Multiple-Testing Guardrail (Level 2 &amp; 10):</strong> {audit.ml_multiple_testing.note}
          </div>
        </div>
      </div>

      {/* SECTION 3 (LEVELS 3 & 4): LEDOIT-WOLF PCA FACTORS + MIN-VARIANCE REBALANCER */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* PCA Hidden Risk Factors */}
        <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5 xl:col-span-5">
          <div className="flex items-center gap-2">
            <Layers className="h-4 w-4 text-violet-400" />
            <h3 className="text-sm font-bold text-white">Level 3 · Ledoit-Wolf Shrinkage &amp; PCA Hidden Factors</h3>
          </div>
          <p className="mt-1 text-xs text-slate-400">
            How many truly independent market forces drive your top {pca.n_assets} equity holdings.
          </p>

          <div className="mt-3 grid grid-cols-3 gap-2 font-mono-num">
            <div className="rounded-xl border border-violet-500/30 bg-violet-950/20 p-2.5">
              <div className="text-[10px] text-slate-400">Effective Bets</div>
              <div className="mt-0.5 text-lg font-extrabold text-violet-300">
                {pca.effective_independent_bets.toFixed(1)}
                <span className="text-xs font-normal text-slate-400"> / {pca.n_assets}</span>
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-2.5">
              <div className="text-[10px] text-slate-400">Condition #</div>
              <div className="mt-0.5 text-sm font-bold text-white">
                {pca.raw_condition_number.toFixed(0)} → <span className="text-emerald-400">{pca.shrunk_condition_number.toFixed(0)}</span>
              </div>
              <div className="text-[10px] text-slate-500">LW δ={pca.shrinkage_intensity_pct.toFixed(1)}%</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-2.5">
              <div className="text-[10px] text-slate-400">Top 3 Share</div>
              <div className="mt-0.5 text-lg font-extrabold text-sky-300">{pca.top3_cumulative_pct.toFixed(1)}%</div>
            </div>
          </div>

          <div className="mt-4 space-y-2.5">
            {pca.factors.map((f) => (
              <div key={f.component}>
                <div className="flex items-center justify-between text-[11px]">
                  <span className="truncate font-medium text-slate-200">{f.label}</span>
                  <span className="shrink-0 font-mono-num font-bold text-violet-300">
                    {f.variance_pct.toFixed(1)}% <span className="text-slate-500">(cum {f.cumulative_pct.toFixed(0)}%)</span>
                  </span>
                </div>
                <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-900">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-violet-500 to-indigo-400"
                    style={{ width: `${Math.min(100, f.variance_pct * 2.2)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Min-Variance Weight Optimizer */}
        <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5 xl:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-sky-400" />
              <h3 className="text-sm font-bold text-white">Level 4 · Minimum-Variance Optimizer (Your Weights vs Quant Optimal)</h3>
            </div>
            <div className="rounded-full border border-emerald-500/40 bg-emerald-500/15 px-3 py-0.5 font-mono-num text-xs font-bold text-emerald-300">
              Vol {mv.current_ann_vol_pct.toFixed(1)}% → {mv.min_var_ann_vol_pct.toFixed(1)}% (-{mv.vol_reduction_pct.toFixed(1)}% risk)
            </div>
          </div>

          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-3">Stock</th>
                  <th className="py-2 px-2 text-right">Current %</th>
                  <th className="py-2 px-2 text-right">Min-Var %</th>
                  <th className="py-2 px-2 text-right">Delta</th>
                  <th className="py-2 px-2 text-right">Ann Vol</th>
                  <th className="py-2 pl-2 text-right">Quant Signal</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono-num">
                {rebalRows.map((row) => (
                  <tr
                    key={row.symbol}
                    onClick={() => onSelectStock(row.symbol)}
                    className="cursor-pointer transition hover:bg-slate-800/40"
                  >
                    <td className="py-2 pr-3 font-sans font-bold text-sky-300 hover:underline">{row.symbol}</td>
                    <td className="py-2 px-2 text-right text-slate-200">{row.current_weight_pct.toFixed(1)}%</td>
                    <td className="py-2 px-2 text-right font-bold text-white">{row.min_var_weight_pct.toFixed(1)}%</td>
                    <td
                      className={`py-2 px-2 text-right font-bold ${
                        row.delta_pct >= 2 ? 'text-emerald-400' : row.delta_pct <= -2 ? 'text-rose-400' : 'text-slate-400'
                      }`}
                    >
                      {row.delta_pct >= 0 ? '+' : ''}
                      {row.delta_pct.toFixed(1)}%
                    </td>
                    <td className="py-2 px-2 text-right text-slate-300">{row.ann_vol_pct.toFixed(1)}%</td>
                    <td className="py-2 pl-2 text-right font-sans">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          row.action === 'Trim Overweight'
                            ? 'bg-rose-500/15 text-rose-300'
                            : row.action === 'Add Stabilizer'
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : 'bg-slate-800 text-slate-400'
                        }`}
                      >
                        {row.action}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {mv.rebalance_table.length > 12 && (
            <button
              onClick={() => setShowAllRebal((v) => !v)}
              className="mt-2.5 text-xs font-semibold text-indigo-300 hover:text-indigo-200"
            >
              {showAllRebal ? 'Show Top 12 Deviations' : `Show All ${mv.rebalance_table.length} Modeled Holdings`}
            </button>
          )}
        </div>
      </div>

      {/* SECTION 4 (LEVEL 5): COINTEGRATED PORTFOLIO PAIRS & HALF-LIFE SCANNER */}
      <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-amber-400" />
            <h3 className="text-sm font-bold text-white">Level 5 · Portfolio Cointegrated Pairs &amp; OU Half-Life Scanner</h3>
          </div>
          <span className="rounded-full border border-amber-500/35 bg-amber-500/10 px-2.5 py-0.5 font-mono-num text-[11px] font-bold text-amber-300">
            {cointCount} Cointegrated at 5% ADF · {pairs.length} Held Pairs Tested
          </span>
        </div>

        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-3">Portfolio Pair</th>
                <th className="py-2 px-2">Theme</th>
                <th className="py-2 px-2 text-right">Corr</th>
                <th className="py-2 px-2 text-right">Hedge β</th>
                <th className="py-2 px-2 text-right">ADF Stat</th>
                <th className="py-2 px-2 text-right">OU Half-Life</th>
                <th className="py-2 px-2 text-right">Spread Z</th>
                <th className="py-2 pl-2">Relative Rotation Signal</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono-num">
              {pairs.map((p) => (
                <tr key={`${p.stock_a}-${p.stock_b}`} className="hover:bg-slate-800/35">
                  <td className="py-2.5 pr-3 font-sans">
                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => onSelectStock(p.stock_a)}
                        className="font-bold text-sky-300 hover:underline"
                      >
                        {p.stock_a}
                      </button>
                      <span className="text-slate-500">↔</span>
                      <button
                        onClick={() => onSelectStock(p.stock_b)}
                        className="font-bold text-sky-300 hover:underline"
                      >
                        {p.stock_b}
                      </button>
                      {p.cointegrated && (
                        <span className="inline-flex items-center gap-0.5 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[9px] font-bold text-emerald-300">
                          <CheckCircle2 className="h-2.5 w-2.5" /> COINT
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="py-2.5 px-2 font-sans text-slate-400">{p.sector}</td>
                  <td className="py-2.5 px-2 text-right text-slate-200">{p.correlation.toFixed(2)}</td>
                  <td className="py-2.5 px-2 text-right text-slate-300">{p.hedge_ratio.toFixed(2)}</td>
                  <td className={`py-2.5 px-2 text-right font-bold ${p.cointegrated ? 'text-emerald-400' : 'text-slate-400'}`}>
                    {p.adf_stat.toFixed(2)}
                  </td>
                  <td className="py-2.5 px-2 text-right text-slate-200">
                    {p.half_life_days !== null ? `${p.half_life_days.toFixed(1)}d` : '—'}
                  </td>
                  <td className="py-2.5 px-2 text-right">
                    <span
                      className={`rounded px-1.5 py-0.5 font-bold ${
                        Math.abs(p.current_zscore) >= 1.5
                          ? p.current_zscore > 0
                            ? 'bg-rose-500/20 text-rose-300'
                            : 'bg-emerald-500/20 text-emerald-300'
                          : 'bg-slate-800 text-slate-300'
                      }`}
                    >
                      {p.current_zscore >= 0 ? '+' : ''}
                      {p.current_zscore.toFixed(2)}σ
                    </span>
                  </td>
                  <td className="py-2.5 pl-2 font-sans text-[11px] text-slate-200">{p.signal}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* SECTION 5 (LEVEL 7): INTERACTIVE BLACK-SCHOLES NIFTY PROTECTIVE PUT HEDGER */}
      <div className="rounded-2xl border border-indigo-500/30 bg-gradient-to-b from-[#0E162B] to-[#0A101D] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-indigo-400" />
            <h3 className="text-sm font-bold text-white">Level 7 · Interactive Black-Scholes NIFTY 50 Protective Put Hedger</h3>
          </div>
          <span className="font-mono-num text-xs text-slate-400">
            Tail-Risk Insurance for {fmtInr(mi.equity_portfolio_value_rs)} Equity Portfolio ({mi.portfolio_beta.toFixed(2)}β)
          </span>
        </div>

        {/* Quick Preset Strike Matrix */}
        <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          {hedging.matrix.map((q) => {
            const selected = activeQuote.strike === q.strike && activeQuote.days_to_expiry === q.days_to_expiry
            return (
              <button
                key={q.strike}
                onClick={() => {
                  const off = Math.round(q.strike_offset_pct)
                  setStrikeOffset(off)
                  setDaysToExpiry(30)
                  setCoveragePct(100)
                  setLiveQuote(q)
                }}
                className={`rounded-xl border p-3 text-left transition ${
                  selected
                    ? 'border-indigo-400/60 bg-indigo-500/15'
                    : 'border-slate-800 bg-slate-950/60 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between font-mono-num text-[11px]">
                  <span className="font-bold text-white">NIFTY {q.strike} PE</span>
                  <span className="text-indigo-300">{q.strike_offset_pct.toFixed(1)}% OTM</span>
                </div>
                <div className="mt-1.5 flex items-baseline justify-between font-mono-num">
                  <span className="text-base font-extrabold text-emerald-300">₹{q.put_premium.toFixed(1)}</span>
                  <span className="text-[11px] text-slate-400">{q.lots_required} lots</span>
                </div>
                <div className="mt-1 flex items-center justify-between font-mono-num text-[10px] text-slate-400">
                  <span>Cost: {fmtInr(q.total_hedge_cost_rs)} ({q.cost_pct_of_equity.toFixed(2)}%)</span>
                  <span>Δ {q.greeks.delta.toFixed(2)}</span>
                </div>
              </button>
            )
          })}
        </div>

        {/* Interactive Sliders + Live Greeks & Crash Stress Test */}
        <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Controls */}
          <div className="space-y-3.5 rounded-xl border border-slate-800 bg-slate-950/70 p-4 lg:col-span-5">
            <div className="flex items-center gap-2 text-xs font-bold text-indigo-200">
              <Sliders className="h-3.5 w-3.5" /> Custom Put Parameters
            </div>

            <div>
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-400">Strike Offset vs Spot</span>
                <span className="font-mono-num font-bold text-white">{strikeOffset}% OTM (Strike {activeQuote.strike})</span>
              </div>
              <input
                type="range"
                min={-10}
                max={0}
                step={1}
                value={strikeOffset}
                onChange={(e) => {
                  const v = Number(e.target.value)
                  setStrikeOffset(v)
                  handleRecalculatePut(v, daysToExpiry, customVix, coveragePct)
                }}
                className="mt-1 w-full accent-indigo-500"
              />
            </div>

            <div>
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-400">Days to Expiry</span>
                <span className="font-mono-num font-bold text-white">{daysToExpiry} days</span>
              </div>
              <input
                type="range"
                min={7}
                max={90}
                step={1}
                value={daysToExpiry}
                onChange={(e) => {
                  const v = Number(e.target.value)
                  setDaysToExpiry(v)
                  handleRecalculatePut(strikeOffset, v, customVix, coveragePct)
                }}
                className="mt-1 w-full accent-indigo-500"
              />
            </div>

            <div>
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-400">Implied Vol (India VIX %)</span>
                <span className="font-mono-num font-bold text-amber-300">{customVix.toFixed(1)}%</span>
              </div>
              <input
                type="range"
                min={9}
                max={35}
                step={0.5}
                value={customVix}
                onChange={(e) => {
                  const v = Number(e.target.value)
                  setCustomVix(v)
                  handleRecalculatePut(strikeOffset, daysToExpiry, v, coveragePct)
                }}
                className="mt-1 w-full accent-amber-500"
              />
            </div>

            <div>
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-400">Portfolio Hedge Coverage</span>
                <span className="font-mono-num font-bold text-emerald-300">{coveragePct}% ({activeQuote.lots_required} lots)</span>
              </div>
              <input
                type="range"
                min={25}
                max={100}
                step={25}
                value={coveragePct}
                onChange={(e) => {
                  const v = Number(e.target.value)
                  setCoveragePct(v)
                  handleRecalculatePut(strikeOffset, daysToExpiry, customVix, v)
                }}
                className="mt-1 w-full accent-emerald-500"
              />
            </div>
          </div>

          {/* Live Black-Scholes Greeks & Crash Payoff Table */}
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/70 p-4 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-mono-num text-xs font-bold text-white">
                NIFTY {activeQuote.strike} PE · {activeQuote.days_to_expiry}D · VIX {activeQuote.vix_pct.toFixed(1)}%
              </div>
              <div className="font-mono-num text-xs text-indigo-300">
                {pricingOption ? 'Pricing...' : `Total Premium: ${fmtInr(activeQuote.total_hedge_cost_rs)} (${activeQuote.cost_pct_of_equity.toFixed(2)}% of equity)`}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 font-mono-num text-xs sm:grid-cols-5">
              <div className="rounded-lg bg-slate-900/90 p-2">
                <div className="text-[10px] text-slate-400">Put / Lot</div>
                <div className="font-extrabold text-emerald-300">₹{activeQuote.put_premium.toFixed(1)}</div>
                <div className="text-[10px] text-slate-500">{fmtInr(activeQuote.cost_per_lot_rs)}/lot</div>
              </div>
              <div className="rounded-lg bg-slate-900/90 p-2">
                <div className="text-[10px] text-slate-400">Delta (Δ)</div>
                <div className="font-bold text-white">{activeQuote.greeks.delta.toFixed(3)}</div>
                <div className="text-[10px] text-slate-500">Γ {activeQuote.greeks.gamma.toFixed(5)}</div>
              </div>
              <div className="rounded-lg bg-slate-900/90 p-2">
                <div className="text-[10px] text-slate-400">Vega (+1% IV)</div>
                <div className="font-bold text-sky-300">+₹{activeQuote.greeks.vega_per_1pct_iv.toFixed(1)}</div>
                <div className="text-[10px] text-slate-500">per NIFTY unit</div>
              </div>
              <div className="rounded-lg bg-slate-900/90 p-2">
                <div className="text-[10px] text-slate-400">Daily Theta</div>
                <div className="font-bold text-rose-300">{fmtInr(activeQuote.greeks.theta_per_day_total_rs)}/d</div>
                <div className="text-[10px] text-slate-500">₹{activeQuote.greeks.theta_per_day_unit.toFixed(1)}/unit</div>
              </div>
              <div className="rounded-lg bg-slate-900/90 p-2">
                <div className="text-[10px] text-slate-400">1σ Daily Move</div>
                <div className="font-bold text-amber-300">±{activeQuote.greeks.daily_breakeven_pts.toFixed(0)} pts</div>
                <div className="text-[10px] text-slate-500">±{activeQuote.greeks.daily_breakeven_pct.toFixed(2)}%</div>
              </div>
            </div>

            {/* Crash Scenario Payoff Table */}
            <div className="overflow-x-auto">
              <table className="w-full text-left font-mono-num text-[11px]">
                <thead>
                  <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                    <th className="py-1.5 pr-2">Crash Scenario</th>
                    <th className="py-1.5 px-2 text-right">NIFTY Level</th>
                    <th className="py-1.5 px-2 text-right">Unhedged Loss</th>
                    <th className="py-1.5 px-2 text-right">Put Net Payoff</th>
                    <th className="py-1.5 pl-2 text-right">Hedged Net P&amp;L</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {activeQuote.crash_scenarios.map((sc) => (
                    <tr key={sc.nifty_drop_pct}>
                      <td className="py-1.5 pr-2 font-bold text-rose-300">NIFTY {sc.nifty_drop_pct.toFixed(0)}%</td>
                      <td className="py-1.5 px-2 text-right text-slate-300">{sc.nifty_level.toLocaleString('en-IN')}</td>
                      <td className="py-1.5 px-2 text-right text-rose-400">{fmtInr(sc.unhedged_loss_rs)}</td>
                      <td className="py-1.5 px-2 text-right font-bold text-emerald-400">
                        {sc.put_payoff_net_rs >= 0 ? '+' : ''}
                        {fmtInr(sc.put_payoff_net_rs)}
                      </td>
                      <td className="py-1.5 pl-2 text-right font-bold text-white">{fmtInr(sc.hedged_net_rs)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <p className="mt-3 text-[10px] text-slate-500">
          Quantitative research tool powered by <code className="text-slate-400">qtmath</code> (European Black-Scholes, Ledoit-Wolf shrinkage, Baum-Welch HMM, Engle-Granger ADF). Not SEBI-registered investment advice; actual NSE option prices reflect skew, STT, and bid-ask spreads.
        </p>
      </div>
    </div>
  )
}
