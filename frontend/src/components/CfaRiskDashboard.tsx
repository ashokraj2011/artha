import {
  Scale,
  RefreshCw,
  ShieldAlert,
  Activity,
  GitBranch,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Gauge,
} from 'lucide-react'
import type { CfaPortfolioRiskData } from '../types'

interface CfaRiskDashboardProps {
  data: CfaPortfolioRiskData | null
  loading: boolean
  onRefresh: () => void
  onSelectStock: (symbol: string) => void
}

function fmtLakhs(val: number): string {
  const abs = Math.abs(val)
  const sign = val < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function CfaRiskDashboard({ data, loading, onRefresh, onSelectStock }: CfaRiskDashboardProps) {
  const m = data?.metrics

  return (
    <section
      id="cfa-risk-section"
      className="rounded-2xl border border-cyan-500/25 bg-gradient-to-b from-[#0E1829] via-[#0C1322] to-[#0B101D] p-4 sm:p-5 shadow-xl shadow-black/30"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-cyan-500/35 bg-cyan-500/15">
            <Scale className="h-5 w-5 text-cyan-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-extrabold text-white sm:text-lg">
                CFA Institutional Portfolio Risk &amp; IPS Analytics
              </h2>
              {data && (
                <span className="rounded-full border border-cyan-500/35 bg-cyan-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-cyan-200">
                  {data.stocks_modeled} Equities Modeled ({data.equity_coverage_pct}% of Equity Value)
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Modern Portfolio Theory covariance analytics: Beta vs NIFTY 50, Sharpe/Sortino, 95% Monthly VaR/CVaR,
              Effective Diversification &amp; IPS Guardrails
            </p>
          </div>
        </div>

        <button
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-xl border border-cyan-500/35 bg-cyan-500/15 px-4 py-2 text-xs font-bold text-cyan-200 transition hover:bg-cyan-500/25 disabled:opacity-55"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          {loading ? 'Computing Covariance Matrix...' : 'Recompute CFA Risk'}
        </button>
      </div>

      {!m ? (
        <div className="mt-4 py-10 text-center text-xs text-slate-400">
          {loading
            ? 'Downloading 1-year returns & computing portfolio covariance matrix, Beta, VaR & correlations...'
            : 'Click "Recompute CFA Risk" to run Modern Portfolio Theory risk analytics on your portfolio.'}
        </div>
      ) : (
        <div className="mt-4 space-y-4">
          {/* 4 Institutional Risk KPI Cards */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {/* Beta & Stress Test */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-slate-400">
                <span>Portfolio Beta vs NIFTY</span>
                <Gauge className="h-3.5 w-3.5 text-cyan-400" />
              </div>
              <div className="mt-1 flex items-baseline gap-2 font-mono-num">
                <span className={`text-xl font-extrabold ${m.beta <= 1.2 ? 'text-cyan-300' : 'text-amber-300'}`}>
                  {m.beta.toFixed(2)}β
                </span>
                <span className="text-[11px] text-slate-400">
                  Vol {m.ann_vol_pct}% (NIFTY {m.nifty_vol_pct}%)
                </span>
              </div>
              <div className="mt-1 font-mono-num text-[11px] text-rose-300">
                If NIFTY -10% → est. -{m.stress_nifty_10pct_drop_pct}% ({fmtLakhs(-m.stress_nifty_10pct_drop_rupees)})
              </div>
            </div>

            {/* Sharpe / Sortino / Alpha */}
            <div className="rounded-xl border border-emerald-500/25 bg-emerald-950/15 p-3.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-emerald-300">
                <span>Risk-Adjusted Return</span>
                <Activity className="h-3.5 w-3.5" />
              </div>
              <div className="mt-1 flex items-baseline gap-3 font-mono-num">
                <span className="text-xl font-extrabold text-emerald-400">{m.sharpe_ratio.toFixed(2)}</span>
                <span className="text-[11px] text-slate-300">
                  Sharpe · Sortino <strong>{m.sortino_ratio.toFixed(2)}</strong>
                </span>
              </div>
              <div className="mt-1 font-mono-num text-[11px] text-slate-300">
                Jensen&apos;s Alpha:{' '}
                <strong className={m.jensens_alpha_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                  {m.jensens_alpha_pct >= 0 ? '+' : ''}
                  {m.jensens_alpha_pct}%
                </strong>{' '}
                (1Y {m.ann_return_pct >= 0 ? '+' : ''}
                {m.ann_return_pct}%)
              </div>
            </div>

            {/* 95% Monthly VaR & CVaR */}
            <div className="rounded-xl border border-rose-500/25 bg-rose-950/15 p-3.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-rose-300">
                <span>95% Monthly VaR / CVaR</span>
                <ShieldAlert className="h-3.5 w-3.5" />
              </div>
              <div className="mt-1 flex items-baseline gap-2 font-mono-num">
                <span className="text-xl font-extrabold text-rose-400">-{m.var_95_monthly_pct}%</span>
                <span className="text-xs font-bold text-rose-200">({fmtLakhs(-m.var_95_monthly_rupees)})</span>
              </div>
              <div className="mt-1 font-mono-num text-[11px] text-slate-400">
                Tail CVaR: -{m.cvar_95_monthly_pct}% ({fmtLakhs(-m.cvar_95_monthly_rupees)}) · Max DD {m.max_drawdown_1y_pct}%
              </div>
            </div>

            {/* Diversification Structure */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3.5">
              <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-slate-400">
                <span>True Diversification</span>
                <GitBranch className="h-3.5 w-3.5 text-sky-400" />
              </div>
              <div className="mt-1 flex items-baseline gap-2 font-mono-num">
                <span className="text-xl font-extrabold text-sky-300">{m.diversification_ratio.toFixed(2)}x</span>
                <span className="text-[11px] text-slate-400">Div. Ratio</span>
              </div>
              <div className="mt-1 font-mono-num text-[11px] text-slate-300">
                Effective N: <strong className="text-white">{m.effective_n_weight}</strong> · Avg Corr:{' '}
                <strong className="text-cyan-300">{m.avg_pairwise_corr.toFixed(2)}</strong>
              </div>
            </div>
          </div>

          {/* 3-Column Institutional Breakdown */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* 1. CFA IPS Guardrail Monitor */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/55 p-3.5 lg:col-span-5">
              <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-cyan-300">
                CFA Investment Policy Statement (IPS) Guardrails
              </h3>
              <div className="space-y-2">
                {data.ips_checks.map((chk, idx) => (
                  <div key={idx} className="flex items-start gap-2 rounded-lg border border-slate-800/80 bg-slate-900/60 p-2.5">
                    {chk.status === 'pass' ? (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                    ) : chk.status === 'warn' ? (
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                    ) : (
                      <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-1 text-xs">
                        <span className="font-semibold text-white">{chk.rule}</span>
                        <span className="font-mono-num text-[11px] font-bold text-cyan-200">{chk.actual}</span>
                      </div>
                      <div className="mt-0.5 text-[10px] text-slate-400">{chk.note}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* 2. Top Portfolio Risk Contributors */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/55 p-3.5 lg:col-span-4">
              <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-slate-200">
                Top Variance Risk Contributors
              </h3>
              <div className="space-y-2 font-mono-num text-[11px]">
                {data.risk_contributors.map((rc) => (
                  <button
                    key={rc.symbol}
                    onClick={() => onSelectStock(rc.symbol)}
                    className="block w-full rounded-lg bg-slate-900/60 px-2.5 py-1.5 text-left transition hover:bg-slate-800"
                  >
                    <div className="flex justify-between">
                      <span className="font-sans font-bold text-white">{rc.symbol}</span>
                      <span className="text-rose-300 font-bold">
                        {rc.risk_share_pct.toFixed(1)}% risk{' '}
                        <span className="font-normal text-slate-400">(wt {rc.weight_pct.toFixed(1)}%)</span>
                      </span>
                    </div>
                    <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-rose-400"
                        style={{ width: `${Math.min(100, rc.risk_share_pct * 8)}%` }}
                      />
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {/* 3. Hidden Correlation Clusters */}
            <div className="rounded-xl border border-slate-800 bg-slate-950/55 p-3.5 lg:col-span-3">
              <h3 className="mb-2.5 text-xs font-bold uppercase tracking-wider text-amber-300">
                Highest Correlated Pairs
              </h3>
              <div className="space-y-1.5 font-mono-num text-[11px]">
                {data.correlated_pairs.length === 0 ? (
                  <p className="py-6 text-center font-sans text-xs text-slate-500">
                    No overly correlated pairs (r ≥ 0.58) detected.
                  </p>
                ) : (
                  data.correlated_pairs.map((cp) => (
                    <div
                      key={cp.pair}
                      className="flex items-center justify-between rounded-lg border border-slate-800/80 bg-slate-900/60 px-2.5 py-2"
                    >
                      <div>
                        <div className="font-sans text-xs font-bold text-white">
                          <button onClick={() => onSelectStock(cp.sym_a)} className="hover:text-cyan-300">
                            {cp.sym_a}
                          </button>{' '}
                          ↔{' '}
                          <button onClick={() => onSelectStock(cp.sym_b)} className="hover:text-cyan-300">
                            {cp.sym_b}
                          </button>
                        </div>
                        <div className="text-[10px] text-slate-400">Combined wt {cp.combined_weight_pct}%</div>
                      </div>
                      <span
                        className={`rounded px-1.5 py-0.5 text-xs font-extrabold ${
                          cp.correlation >= 0.72
                            ? 'bg-rose-500/20 text-rose-300'
                            : 'bg-amber-500/15 text-amber-300'
                        }`}
                      >
                        r = {cp.correlation.toFixed(2)}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
