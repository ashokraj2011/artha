import { useMemo, useState } from 'react'
import {
  Brain,
  Play,
  Loader2,
  Sparkles,
  CheckCircle2,
  BarChart2,
  ShieldCheck,
  TrendingUp,
  ArrowUpDown,
  ChevronRight,
  Info,
} from 'lucide-react'
import type { MlPredictionItem, MlPredictionJob } from '../types'
import { EquityCurveChart } from './EquityCurveChart'

type MlSortKey = 'ml_win_prob_pct' | 'expected_value_pct' | 'risk_reward' | 'fundamental_score' | 'ml_edge_pct'

interface AiPredictorSectionProps {
  mlJob: MlPredictionJob | null
  isTraining: boolean
  activeMlJob: MlPredictionJob | null
  mlUniverse: 'nifty100' | 'nifty200' | 'nifty500' | 'sector_leaders'
  setMlUniverse: (v: 'nifty100' | 'nifty200' | 'nifty500' | 'sector_leaders') => void
  targetPct: number
  setTargetPct: (v: number) => void
  stopPct: number
  setStopPct: (v: number) => void
  horizonDays: number
  setHorizonDays: (v: number) => void
  onTrainModel: () => void
  ownedSymbols?: Set<string>
  selectedSymbol: string | null
  onSelectStock: (symbol: string) => void
}

const SORT_PILLS: { key: MlSortKey; label: string }[] = [
  { key: 'ml_win_prob_pct', label: 'ML Win Prob %' },
  { key: 'expected_value_pct', label: 'Expected Value' },
  { key: 'risk_reward', label: 'Risk : Reward' },
  { key: 'fundamental_score', label: 'Screener Quality' },
  { key: 'ml_edge_pct', label: 'Edge vs Base' },
]

export function AiPredictorSection({
  mlJob,
  isTraining,
  activeMlJob,
  mlUniverse,
  setMlUniverse,
  targetPct,
  setTargetPct,
  stopPct,
  setStopPct,
  horizonDays,
  setHorizonDays,
  onTrainModel,
  ownedSymbols,
  selectedSymbol,
  onSelectStock,
}: AiPredictorSectionProps) {
  const [sortKey, setSortKey] = useState<MlSortKey>('ml_win_prob_pct')
  const [sortDir, setSortDir] = useState<'desc' | 'asc'>('desc')
  const [convFilter, setConvFilter] = useState<string>('ALL')
  const [sectorFilter, setSectorFilter] = useState<string>('ALL')
  const [hideOwned, setHideOwned] = useState<boolean>(false)

  const bt = mlJob?.backtest
  const preds = mlJob?.predictions ?? []
  const universeDisplayName =
    mlJob?.config?.universe ??
    (mlUniverse === 'sector_leaders' ? 'Sector Leaders' : mlUniverse === 'nifty200' ? 'NIFTY 200' : mlUniverse === 'nifty500' ? 'NIFTY 500' : 'NIFTY 100')

  const availableSectors = useMemo(() => {
    const counts = new Map<string, number>()
    for (const p of preds) {
      counts.set(p.sector, (counts.get(p.sector) ?? 0) + 1)
    }
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1])
  }, [preds])

  // #1 AI-predicted leader per sector across current predictions
  const sectorAiLeaders = useMemo(() => {
    const bestBySector = new Map<string, MlPredictionItem>()
    for (const p of preds) {
      if (hideOwned && ownedSymbols?.has(p.symbol)) continue
      const existing = bestBySector.get(p.sector)
      if (
        !existing ||
        p.ml_win_prob_pct > existing.ml_win_prob_pct ||
        (p.ml_win_prob_pct === existing.ml_win_prob_pct && p.fundamental_score > existing.fundamental_score)
      ) {
        bestBySector.set(p.sector, p)
      }
    }
    return Array.from(bestBySector.values()).sort((a, b) => b.ml_win_prob_pct - a.ml_win_prob_pct)
  }, [preds, hideOwned, ownedSymbols])

  const toggleSort = (k: MlSortKey) => {
    if (sortKey === k) setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))
    else {
      setSortKey(k)
      setSortDir('desc')
    }
  }

  const filtered = useMemo(() => {
    return preds.filter((p) => {
      if (convFilter === 'High Conviction' && p.ai_conviction !== 'High Conviction') return false
      if (convFilter === 'Positive Edge' && p.ai_conviction === 'Neutral / Skip') return false
      if (sectorFilter !== 'ALL' && p.sector !== sectorFilter) return false
      if (hideOwned && ownedSymbols?.has(p.symbol)) return false
      return true
    })
  }, [preds, convFilter, sectorFilter, hideOwned, ownedSymbols])

  const sorted = useMemo(() => {
    return [...filtered].sort((a, b) => {
      const diff = Number(b[sortKey]) - Number(a[sortKey])
      return sortDir === 'desc' ? diff : -diff
    })
  }, [filtered, sortKey, sortDir])

  const heroPicks = useMemo(() => {
    const hc = filtered.filter((p) => p.ai_conviction === 'High Conviction')
    const pool = hc.length > 0 ? hc : filtered
    return [...pool].sort((a, b) => b.ml_win_prob_pct - a.ml_win_prob_pct || b.fundamental_score - a.fundamental_score).slice(0, 3)
  }, [filtered])

  return (
    <section id="ai-predictor-section" className="space-y-5">
      {/* Header & Training Controls */}
      <div className="rounded-2xl border border-violet-500/30 bg-gradient-to-b from-[#13122A] via-[#0E1325] to-[#0B101D] p-4 sm:p-5 shadow-xl shadow-black/30">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-violet-500/40 bg-violet-500/15">
              <Brain className="h-5 w-5 text-violet-300" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-bold text-white sm:text-lg">
                  AI Swing Probability Predictor ({universeDisplayName})
                </h2>
                <span className="rounded-full border border-violet-500/35 bg-violet-500/15 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-violet-300">
                  Calibrated GBDT · Purged Walk-Forward
                </span>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                Trained on 5Y NIFTY 100 history (~100k samples) using Triple-Barrier labeling: predicts exact
                probability of hitting <strong className="text-emerald-300">+{targetPct}%</strong> before{' '}
                <strong className="text-rose-300">-{stopPct}%</strong> stop within{' '}
                <strong className="text-sky-300">{horizonDays} trading days</strong>.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="flex items-center gap-2 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-1.5 text-xs">
              <label className="flex items-center gap-1 text-slate-400">
                Universe
                <select
                  value={mlUniverse}
                  onChange={(e) => setMlUniverse(e.target.value as 'nifty100' | 'nifty200' | 'nifty500' | 'sector_leaders')}
                  disabled={isTraining}
                  className="bg-transparent font-mono-num font-bold text-violet-300 focus:outline-none"
                >
                  <option value="nifty100" className="bg-slate-900">NIFTY 100</option>
                  <option value="nifty200" className="bg-slate-900">NIFTY 200</option>
                  <option value="nifty500" className="bg-slate-900">NIFTY 500 (Large + Mid + Small)</option>
                  <option value="sector_leaders" className="bg-slate-900">Sector Leaders (~94)</option>
                </select>
              </label>
              <span className="text-slate-700">|</span>
              <label className="flex items-center gap-1 text-slate-400">
                Target
                <select
                  value={targetPct}
                  onChange={(e) => setTargetPct(Number(e.target.value))}
                  disabled={isTraining}
                  className="bg-transparent font-mono-num font-bold text-emerald-400 focus:outline-none"
                >
                  <option value={5} className="bg-slate-900">+5%</option>
                  <option value={7} className="bg-slate-900">+7%</option>
                  <option value={10} className="bg-slate-900">+10%</option>
                </select>
              </label>
              <span className="text-slate-700">|</span>
              <label className="flex items-center gap-1 text-slate-400">
                SL
                <select
                  value={stopPct}
                  onChange={(e) => setStopPct(Number(e.target.value))}
                  disabled={isTraining}
                  className="bg-transparent font-mono-num font-bold text-rose-400 focus:outline-none"
                >
                  <option value={3} className="bg-slate-900">-3%</option>
                  <option value={4} className="bg-slate-900">-4%</option>
                  <option value={5} className="bg-slate-900">-5%</option>
                </select>
              </label>
              <span className="text-slate-700">|</span>
              <label className="flex items-center gap-1 text-slate-400">
                Window
                <select
                  value={horizonDays}
                  onChange={(e) => setHorizonDays(Number(e.target.value))}
                  disabled={isTraining}
                  className="bg-transparent font-mono-num font-bold text-sky-400 focus:outline-none"
                >
                  <option value={15} className="bg-slate-900">15d</option>
                  <option value={20} className="bg-slate-900">20d</option>
                  <option value={30} className="bg-slate-900">30d</option>
                </select>
              </label>
            </div>

            <button
              onClick={onTrainModel}
              disabled={isTraining}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-violet-500 via-indigo-500 to-emerald-500 px-5 py-2.5 text-xs font-bold text-white shadow-lg shadow-violet-950/50 transition hover:brightness-110 disabled:opacity-60"
            >
              {isTraining ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Training ML Model...
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5 fill-current" />
                  {bt ? 'Retrain & Refresh Predictions' : 'Train & Predict NIFTY 100'}
                </>
              )}
            </button>
          </div>
        </div>

        {/* Live Training Progress */}
        {isTraining && activeMlJob && (
          <div className="mt-4 rounded-xl border border-violet-500/30 bg-violet-950/20 p-3.5">
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-medium text-violet-200">{activeMlJob.message}</span>
              <span className="font-mono-num font-bold text-violet-300">{activeMlJob.percent}%</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className="h-full rounded-full bg-gradient-to-r from-violet-500 via-sky-400 to-emerald-400 transition-all duration-300"
                style={{ width: `${Math.max(4, activeMlJob.percent)}%` }}
              />
            </div>
          </div>
        )}

        {/* Empty State before first training */}
        {!bt && !isTraining && (
          <div className="mt-5 rounded-xl border border-slate-800/90 bg-slate-950/60 p-8 text-center">
            <Brain className="mx-auto h-10 w-10 text-violet-400" />
            <h3 className="mt-3 text-sm font-bold text-white">No Trained NIFTY 100 Model Cached Yet</h3>
            <p className="mx-auto mt-1.5 max-w-xl text-xs text-slate-400">
              Click <strong className="text-violet-300">Train &amp; Predict NIFTY 100</strong> to download 5 years of
              NIFTY 100 history, run 3-fold Purged Walk-Forward out-of-sample validation (with 0.25% NSE costs), and
              score today&apos;s live top 100 stocks with calibrated swing probabilities.
            </p>
          </div>
        )}

        {/* Out-of-Sample Walk-Forward Proof Dashboard */}
        {bt && (
          <div className="mt-5 space-y-4">
            {/* 4 Honest Out-of-Sample KPI Cards */}
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <div className="rounded-xl border border-emerald-500/25 bg-emerald-950/15 p-3.5">
                <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-emerald-300">
                  <span>OOS Win Rate</span>
                  <ShieldCheck className="h-3.5 w-3.5" />
                </div>
                <div className="mt-1 flex items-baseline gap-2 font-mono-num">
                  <span className="text-xl font-extrabold text-emerald-400">{bt.simulation.win_rate_pct}%</span>
                  <span className="text-[11px] text-slate-400">vs {bt.base_rate_pct}% base</span>
                </div>
                <div className="mt-0.5 font-mono-num text-[11px] text-slate-400">
                  {bt.simulation.trades} OOS trades (P ≥ {bt.simulation.prob_threshold_pct}%)
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3.5">
                <div className="text-[11px] uppercase tracking-wider text-slate-400">Model Calibration &amp; AUC</div>
                <div className="mt-1 flex items-baseline gap-2 font-mono-num">
                  <span className="text-xl font-extrabold text-violet-300">{bt.roc_auc.toFixed(3)}</span>
                  <span className="text-[11px] text-slate-400">ROC-AUC</span>
                </div>
                <div className="mt-0.5 font-mono-num text-[11px] text-slate-400">
                  {bt.samples_trained.toLocaleString('en-IN')} rows · {bt.stocks_modeled} stocks · Brier {bt.brier_score}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3.5">
                <div className="text-[11px] uppercase tracking-wider text-slate-400">Profit Factor &amp; Net Trade</div>
                <div className="mt-1 flex items-baseline gap-2 font-mono-num">
                  <span className="text-xl font-extrabold text-sky-300">{bt.simulation.profit_factor.toFixed(2)}x</span>
                  <span
                    className={`text-xs font-bold ${
                      bt.simulation.avg_net_ret_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    {bt.simulation.avg_net_ret_pct >= 0 ? '+' : ''}
                    {bt.simulation.avg_net_ret_pct}% / trade
                  </span>
                </div>
                <div className="mt-0.5 text-[11px] text-slate-400">Net after 0.25% NSE STT &amp; slippage</div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3.5">
                <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400">
                  <span>OOS Return ({bt.oos_period})</span>
                  <TrendingUp className="h-3.5 w-3.5 text-emerald-400" />
                </div>
                <div className="mt-1 flex items-baseline gap-2 font-mono-num">
                  <span
                    className={`text-xl font-extrabold ${
                      bt.simulation.total_return_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    {bt.simulation.total_return_pct >= 0 ? '+' : ''}
                    {bt.simulation.total_return_pct}%
                  </span>
                  <span className="text-[11px] text-slate-400">NIFTY {bt.simulation.nifty_return_pct >= 0 ? '+' : ''}{bt.simulation.nifty_return_pct}%</span>
                </div>
                <div className="mt-0.5 font-mono-num text-[11px] text-slate-400">
                  Max DD {bt.simulation.max_drawdown_pct}% · Max 5 slots
                </div>
              </div>
            </div>

            {/* qtmath Statistical Self-Audit Strip (DSR, PSR, p-Value & Backtest Half-Kelly) */}
            {bt.simulation.quant_audit && (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-indigo-500/30 bg-indigo-950/15 px-4 py-2.5 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-md bg-indigo-500/20 px-2 py-0.5 font-mono-num text-[10px] font-bold uppercase tracking-wider text-indigo-200">
                    qtmath ML Self-Audit (41 Features · 6 Causal Quant)
                  </span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                      bt.simulation.quant_audit.statistically_significant
                        ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                        : 'border-amber-500/40 bg-amber-500/15 text-amber-200'
                    }`}
                  >
                    {bt.simulation.quant_audit.statistically_significant
                      ? 'Statistically Significant OOS Edge'
                      : 'Moderate OOS Confidence'}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-4 font-mono-num text-[11px]">
                  <span className="text-slate-300">
                    PSR <strong className="text-cyan-300">{bt.simulation.quant_audit.psr_pct.toFixed(1)}%</strong>
                  </span>
                  <span className="text-slate-300">
                    DSR (8x) <strong className="text-indigo-300">{bt.simulation.quant_audit.dsr_pct.toFixed(1)}%</strong>
                  </span>
                  <span className="text-slate-300">
                    t-Stat <strong className="text-white">{bt.simulation.quant_audit.t_stat.toFixed(2)}</strong> (p={bt.simulation.quant_audit.p_value.toFixed(4)})
                  </span>
                  <span className="text-slate-300">
                    Half-Kelly <strong className="text-emerald-300">{bt.simulation.quant_audit.kelly_fraction_pct.toFixed(1)}%</strong>
                  </span>
                </div>
              </div>
            )}

            {/* Visual Proof: Equity Curve + Probability Bucket Calibration + Top Features */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
              <div className="lg:col-span-6">
                <EquityCurveChart points={bt.simulation.equity_curve} />
              </div>

              {/* Calibration Buckets */}
              <div className="rounded-xl border border-slate-800 bg-[#090F1C] p-3.5 lg:col-span-3">
                <div className="mb-2.5 flex items-center gap-1.5 text-xs font-bold text-slate-200">
                  <BarChart2 className="h-3.5 w-3.5 text-violet-400" />
                  Actual OOS Win Rate by Prob
                </div>
                <div className="space-y-2.5 font-mono-num text-[11px]">
                  {bt.calibration_buckets.map((b) => (
                    <div key={b.bucket}>
                      <div className="mb-0.5 flex justify-between">
                        <span className="text-slate-300">{b.bucket}</span>
                        <span className="font-bold text-white">
                          {b.actual_win_rate_pct !== null ? `${b.actual_win_rate_pct}%` : '—'}{' '}
                          <span className="font-normal text-slate-500">({b.count.toLocaleString('en-IN')})</span>
                        </span>
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                        <div
                          className={`h-full rounded-full ${
                            (b.actual_win_rate_pct ?? 0) >= 60
                              ? 'bg-emerald-400'
                              : (b.actual_win_rate_pct ?? 0) >= 50
                                ? 'bg-sky-400'
                                : 'bg-slate-500'
                          }`}
                          style={{ width: `${Math.min(100, b.actual_win_rate_pct ?? 0)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Top Feature Importance */}
              <div className="rounded-xl border border-slate-800 bg-[#090F1C] p-3.5 lg:col-span-3">
                <div className="mb-2.5 flex items-center gap-1.5 text-xs font-bold text-slate-200">
                  <Sparkles className="h-3.5 w-3.5 text-amber-400" />
                  Top Predictive Signals
                </div>
                <div className="space-y-2 text-[11px]">
                  {(mlJob?.feature_importance ?? []).slice(0, 6).map((fi) => (
                    <div key={fi.feature}>
                      <div className="mb-0.5 flex justify-between">
                        <span className="truncate text-slate-300 pr-2">{fi.label}</span>
                        <span className="font-mono-num text-violet-300">{fi.importance.toFixed(0)}</span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-violet-500 to-sky-400"
                          style={{ width: `${Math.min(100, fi.importance)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            <div className="flex items-start gap-2 rounded-lg border border-slate-800/80 bg-slate-950/50 px-3 py-2 text-[11px] text-slate-400">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-sky-400" />
              <span>
                Leak-free validation: ML model trains strictly on point-in-time price, volume, relative strength &amp;
                India VIX features across 3 expanding walk-forward folds with a 25-day purge gap. Current Screener
                fundamental &amp; reputation scores are layered live as a quality gate. Past NIFTY 100 membership
                carries mild index-constituent survivorship bias.
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Top 3 AI High-Conviction Cards */}
      {heroPicks.length > 0 && (
        <div>
          <div className="mb-3 flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-violet-400" />
            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-200">
              Top AI-Predicted {universeDisplayName} Swing Setups
            </h3>
            <span className="text-xs text-slate-400">
              Highest calibrated probability of +{mlJob?.config.target_pct ?? targetPct}% before -
              {mlJob?.config.stop_pct ?? stopPct}% in {mlJob?.config.horizon_days ?? horizonDays} days
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {heroPicks.map((p, idx) => (
              <button
                key={p.symbol}
                onClick={() => onSelectStock(p.symbol)}
                className="group flex flex-col justify-between rounded-2xl border border-violet-500/25 bg-gradient-to-b from-[#12152C] to-[#0B101D] p-4 text-left transition hover:border-violet-400/60 hover:shadow-xl hover:shadow-violet-950/30"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-1.5">
                        <span className="inline-flex h-5 w-5 items-center justify-center rounded bg-violet-500/25 font-mono-num text-[11px] font-bold text-violet-200">
                          #{idx + 1}
                        </span>
                        <span className="text-base font-bold text-white group-hover:text-violet-300 transition">
                          {p.symbol}
                        </span>
                        {ownedSymbols?.has(p.symbol) && (
                          <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
                            Owned
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 line-clamp-1 text-xs text-slate-400">
                        {p.company_name} · {p.sector}
                      </p>
                    </div>

                    <div className="text-right font-mono-num">
                      <div className="text-xl font-extrabold text-emerald-400">{p.ml_win_prob_pct.toFixed(1)}%</div>
                      <div className="text-[10px] text-violet-300">
                        {p.ml_edge_pct >= 0 ? '+' : ''}
                        {p.ml_edge_pct.toFixed(1)}% edge
                      </div>
                    </div>
                  </div>

                  <div className="mt-3 grid grid-cols-3 gap-2 rounded-xl border border-slate-800/80 bg-slate-950/60 p-2.5 font-mono-num">
                    <div>
                      <div className="text-[10px] uppercase text-slate-400">Expected Val</div>
                      <div className={`text-xs font-bold ${p.expected_value_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {p.expected_value_pct >= 0 ? '+' : ''}
                        {p.expected_value_pct.toFixed(2)}%
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] uppercase text-slate-400">CMP / Target</div>
                      <div className="text-xs font-bold text-white">₹{p.price.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</div>
                      <div className="text-[10px] text-emerald-400">→ ₹{p.target_price.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</div>
                    </div>
                    <div>
                      <div className="text-[10px] uppercase text-slate-400">Quality / R:R</div>
                      <div className="text-xs font-bold text-sky-300">{p.fundamental_score.toFixed(0)}/100</div>
                      <div className="text-[10px] text-slate-400">R:R 1:{p.risk_reward.toFixed(1)}</div>
                    </div>
                  </div>

                  <ul className="mt-3 space-y-1">
                    {p.drivers.map((d, i) => (
                      <li key={i} className="flex items-start gap-1.5 text-[11px] text-slate-300">
                        <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-violet-400" />
                        <span className="line-clamp-1">{d}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="mt-3 flex items-center justify-between border-t border-slate-800/70 pt-2.5 text-[11px]">
                  <span className="rounded-full border border-emerald-500/35 bg-emerald-500/15 px-2 py-0.5 font-semibold text-emerald-300">
                    {p.ai_conviction}
                  </span>
                  <span className="text-violet-300 font-semibold">Inspect Chart &amp; Screener →</span>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Sector-Wise #1 AI Leaders Strip */}
      {sectorAiLeaders.length > 0 && (
        <div className="rounded-2xl border border-teal-500/25 bg-[#0A1120] p-4 shadow-lg shadow-black/25">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-xs font-extrabold uppercase tracking-wider text-teal-200">
                Sector-Wise #1 AI Leaders ({sectorAiLeaders.length} Sectors)
              </h3>
              <p className="text-[11px] text-slate-400">
                Highest AI swing-probability leader in each sector — click a sector card to filter the table, or click the ticker to inspect Chart &amp; CFA.
              </p>
            </div>
            {sectorFilter !== 'ALL' && (
              <button
                onClick={() => setSectorFilter('ALL')}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-slate-200 hover:border-teal-400/50"
              >
                Clear Sector Filter ({sectorFilter}) ×
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
            {sectorAiLeaders.map((p) => {
              const activeSec = sectorFilter === p.sector
              return (
                <div
                  key={p.sector}
                  onClick={() => setSectorFilter(activeSec ? 'ALL' : p.sector)}
                  className={`cursor-pointer rounded-xl border p-3 transition ${
                    activeSec
                      ? 'border-teal-400/60 bg-teal-950/30'
                      : 'border-slate-800/90 bg-slate-950/70 hover:border-violet-400/45'
                  }`}
                >
                  <div className="flex items-center justify-between gap-1 text-[10px]">
                    <span className="truncate font-semibold uppercase tracking-wider text-slate-400">{p.sector}</span>
                    <span
                      className={`font-mono-num font-extrabold ${
                        p.ml_edge_pct >= 5 ? 'text-emerald-400' : p.ml_edge_pct > 0 ? 'text-cyan-300' : 'text-slate-400'
                      }`}
                    >
                      {p.ml_win_prob_pct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between gap-1">
                    <button
                      onClick={(e) => {
                        e.stopPropagation()
                        onSelectStock(p.symbol)
                      }}
                      className="text-left text-sm font-extrabold text-white hover:text-violet-300"
                    >
                      {p.symbol}
                    </button>
                    <span className="font-mono-num text-[10px] font-semibold text-violet-300">
                      {p.ml_edge_pct >= 0 ? '+' : ''}
                      {p.ml_edge_pct.toFixed(1)}% edge
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between font-mono-num text-[10px] text-slate-400">
                    <span>₹{p.price.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</span>
                    <span>R:R 1:{p.risk_reward.toFixed(1)}</span>
                    <span>Q {p.fundamental_score.toFixed(0)}</span>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* Full Live Predictions Table */}
      {preds.length > 0 && (
        <div className="overflow-hidden rounded-2xl border border-slate-800/90 bg-[#0C1220] shadow-xl shadow-black/25">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 px-4 py-3">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-bold text-white">{universeDisplayName} Live ML Predictions</h3>
              <span className="rounded-full bg-slate-800 px-2 py-0.5 font-mono-num text-[11px] text-slate-300">
                {sorted.length}
              </span>
              <select
                value={sectorFilter}
                onChange={(e) => setSectorFilter(e.target.value)}
                className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 focus:outline-none"
              >
                <option value="ALL">All Sectors</option>
                {availableSectors.map(([sec, cnt]) => (
                  <option key={sec} value={sec}>
                    {sec} ({cnt})
                  </option>
                ))}
              </select>
              <select
                value={convFilter}
                onChange={(e) => setConvFilter(e.target.value)}
                className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 focus:outline-none"
              >
                <option value="ALL">All Signals</option>
                <option value="High Conviction">High Conviction Only</option>
                <option value="Positive Edge">High Conviction + Positive Edge</option>
              </select>
              <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-slate-300">
                <input
                  type="checkbox"
                  checked={hideOwned}
                  onChange={(e) => setHideOwned(e.target.checked)}
                  className="h-3.5 w-3.5 accent-violet-500"
                />
                Fresh only
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-slate-400">Order by:</span>
              {SORT_PILLS.map((sp) => (
                <button
                  key={sp.key}
                  onClick={() => toggleSort(sp.key)}
                  className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                    sortKey === sp.key
                      ? 'border border-violet-500/45 bg-violet-500/20 text-violet-200'
                      : 'border border-slate-800 bg-slate-900/70 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {sp.label}
                  {sortKey === sp.key ? (sortDir === 'desc' ? ' ↓' : ' ↑') : ''}
                </button>
              ))}
            </div>
          </div>

          <div className="max-h-[560px] overflow-auto">
            <table className="w-full border-collapse text-left">
              <thead className="sticky top-0 z-10 border-b border-slate-800 bg-[#0F1729]">
                <tr className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  <th className="px-3.5 py-3">Stock</th>
                  <th className="px-3 py-3">AI Signal</th>
                  <th className="px-3 py-3 text-right">
                    <button onClick={() => toggleSort('ml_win_prob_pct')} className="inline-flex items-center gap-1 hover:text-white">
                      Win Prob % <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-3 py-3 text-right">
                    <button onClick={() => toggleSort('expected_value_pct')} className="inline-flex items-center gap-1 hover:text-white">
                      EV / Trade <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-3 py-3 text-right">Price / Target</th>
                  <th className="px-3 py-3 text-right">
                    <button onClick={() => toggleSort('risk_reward')} className="inline-flex items-center gap-1 hover:text-white">
                      Chart R:R <ArrowUpDown className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="px-3 py-3 text-right">Quality · P/E · ROE</th>
                  <th className="px-3 py-3">Top AI Driver</th>
                  <th className="w-7" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {sorted.map((item: MlPredictionItem) => (
                  <tr
                    key={item.symbol}
                    onClick={() => onSelectStock(item.symbol)}
                    className={`cursor-pointer transition ${
                      selectedSymbol === item.symbol ? 'bg-violet-500/12' : 'hover:bg-slate-800/45'
                    }`}
                  >
                    <td className="px-3.5 py-2.5">
                      <div className="flex items-center gap-1.5">
                        <span className="font-bold text-sm text-white">{item.symbol}</span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                          {item.index_tier}
                        </span>
                        {ownedSymbols?.has(item.symbol) && (
                          <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
                            Owned
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 max-w-[190px] truncate text-[10px] text-slate-400">
                        {item.company_name} · {item.sector}
                      </div>
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                          item.ai_conviction === 'High Conviction'
                            ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                            : item.ai_conviction === 'Positive Edge'
                              ? 'border-violet-500/35 bg-violet-500/15 text-violet-300'
                              : 'border-slate-700 bg-slate-800/80 text-slate-400'
                        }`}
                      >
                        {item.ai_conviction}
                      </span>
                      <div className="mt-0.5 text-[10px] text-sky-300/90">{item.setup_type}</div>
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num">
                      <div
                        className={`text-sm font-extrabold ${
                          item.ml_win_prob_pct >= 60
                            ? 'text-emerald-400'
                            : item.ml_win_prob_pct >= 50
                              ? 'text-violet-300'
                              : 'text-slate-300'
                        }`}
                      >
                        {item.ml_win_prob_pct.toFixed(1)}%
                      </div>
                      <div className={`text-[10px] ${item.ml_edge_pct >= 0 ? 'text-emerald-400/80' : 'text-rose-400/80'}`}>
                        {item.ml_edge_pct >= 0 ? '+' : ''}
                        {item.ml_edge_pct.toFixed(1)}% vs base
                      </div>
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-xs font-bold">
                      <div className={item.expected_value_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                        {item.expected_value_pct >= 0 ? '+' : ''}
                        {item.expected_value_pct.toFixed(2)}%
                      </div>
                      {item.kelly_alloc_pct !== undefined && (
                        <div className="mt-0.5 text-[10px] font-semibold text-indigo-300">
                          Kelly {item.kelly_alloc_pct.toFixed(1)}%
                          {item.vol_regime === 'Vol Squeeze' ? ' · Squeeze' : ''}
                        </div>
                      )}
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-[11px]">
                      <div className="font-bold text-white">₹{item.price.toLocaleString('en-IN')}</div>
                      <div className="text-[10px] text-emerald-400">
                        T: ₹{item.target_price.toLocaleString('en-IN', { maximumFractionDigits: 0 })} · SL: ₹
                        {item.stop_price.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                      </div>
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num">
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-xs font-bold text-sky-300">
                        1:{item.risk_reward.toFixed(1)}
                      </span>
                    </td>

                    <td className="whitespace-nowrap px-3 py-2.5 text-right font-mono-num text-[11px]">
                      <div className="font-bold text-emerald-300">{item.fundamental_score.toFixed(0)}/100</div>
                      <div className="text-[10px] text-slate-400">
                        P/E {item.trailing_pe ?? '—'} · ROE {item.roe_pct !== null ? `${item.roe_pct.toFixed(0)}%` : '—'}
                      </div>
                    </td>

                    <td className="max-w-[230px] px-3 py-2.5 text-[11px] text-slate-300">
                      <div className="truncate">{item.drivers[0]}</div>
                      {item.drivers[1] && <div className="truncate text-[10px] text-slate-500">{item.drivers[1]}</div>}
                    </td>

                    <td className="pr-2.5 text-slate-500">
                      <ChevronRight className="h-4 w-4" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  )
}
