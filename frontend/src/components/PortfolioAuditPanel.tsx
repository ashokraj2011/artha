import { Shield, AlertTriangle, Scissors, PieChart, ArrowUpRight } from 'lucide-react'
import type { PortfolioAuditData } from '../types'

interface PortfolioAuditPanelProps {
  audit: PortfolioAuditData | null
  onSelectStock: (symbol: string) => void
}

function fmtLakhs(val: number): string {
  const abs = Math.abs(val)
  const sign = val < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function PortfolioAuditPanel({ audit, onSelectStock }: PortfolioAuditPanelProps) {
  if (!audit) return null

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* 1. Sector Concentration Breakdown */}
      <div className="rounded-2xl border border-slate-800/90 bg-[#0C1220] p-4 lg:col-span-4">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <PieChart className="h-4 w-4 text-sky-400" />
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
              Equity Sector Concentration
            </h3>
          </div>
          <span className="font-mono-num text-[11px] text-slate-400">{audit.total_equity_count} stocks</span>
        </div>

        <div className="space-y-2.5 font-mono-num text-[11px]">
          {audit.sector_exposure.slice(0, 8).map((sec) => (
            <div key={sec.sector}>
              <div className="mb-0.5 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 truncate">
                  <span className="font-sans font-medium text-slate-200 truncate">{sec.sector}</span>
                  <span className="text-[10px] text-slate-500">({sec.count})</span>
                  {sec.overweight && (
                    <span className="rounded bg-amber-500/20 px-1 py-0.5 font-sans text-[9px] font-bold text-amber-300">
                      OVERWEIGHT
                    </span>
                  )}
                </div>
                <span className="shrink-0 text-slate-200">
                  {fmtLakhs(sec.cur_val)} <strong className="text-sky-300">{sec.weight_pct}%</strong>
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className={`h-full rounded-full ${sec.overweight ? 'bg-amber-400' : 'bg-sky-400'}`}
                  style={{ width: `${Math.min(100, sec.weight_pct * 2.5)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 2. Big Winners Trailing Stop Shield */}
      <div className="rounded-2xl border border-emerald-500/25 bg-[#0C1220] p-4 lg:col-span-4">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Shield className="h-4 w-4 text-emerald-400" />
            <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-300">
              Winner Trailing-Stop Shield (≥ +50%)
            </h3>
          </div>
          <span className="font-mono-num text-[11px] font-bold text-emerald-400">
            +{fmtLakhs(audit.big_winners_total_profit)}
          </span>
        </div>

        <div className="max-h-[250px] space-y-1.5 overflow-y-auto pr-1">
          {audit.big_winners.slice(0, 8).map((w) => (
            <button
              key={w.instrument}
              onClick={() => onSelectStock(w.symbol)}
              className="flex w-full items-center justify-between rounded-lg border border-slate-800/80 bg-slate-950/60 px-2.5 py-2 text-left transition hover:border-emerald-500/40"
            >
              <div>
                <div className="flex items-center gap-1.5">
                  <span className="text-xs font-bold text-white">{w.symbol}</span>
                  <span className="font-mono-num text-[10px] font-bold text-emerald-400">
                    +{w.net_chg_pct.toFixed(0)}%
                  </span>
                </div>
                <div className="font-mono-num text-[10px] text-slate-400">
                  Val {fmtLakhs(w.cur_val)} · P&amp;L +{fmtLakhs(w.pnl)}
                </div>
              </div>
              <div className="text-right font-mono-num">
                <div className="text-[11px] font-bold text-amber-300">
                  Trail SL ₹{w.suggested_trail_sl.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                </div>
                <div className="text-[10px] text-slate-500">-{w.trail_sl_dist_pct}% buffer</div>
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* 3. Cleanup & Rotation Audit (Weak Laggards + Dust Holdings) */}
      <div className="rounded-2xl border border-rose-500/25 bg-[#0C1220] p-4 lg:col-span-4">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Scissors className="h-4 w-4 text-rose-400" />
            <h3 className="text-xs font-bold uppercase tracking-wider text-rose-300">
              Cleanup &amp; Capital Rotation Audit
            </h3>
          </div>
          <span className="font-mono-num text-[11px] text-slate-400">
            {audit.weak_laggards.length} weak · {audit.dust_positions.length} tail
          </span>
        </div>

        {/* Summary chips */}
        <div className="mb-3 grid grid-cols-2 gap-2 font-mono-num text-[11px]">
          <div className="rounded-lg border border-rose-500/25 bg-rose-950/15 p-2">
            <div className="font-sans text-[10px] text-rose-300">Weak Laggards Capital</div>
            <div className="mt-0.5 text-sm font-bold text-white">{fmtLakhs(audit.weak_laggards_capital)}</div>
            <div className="text-[10px] text-rose-400">{fmtLakhs(audit.weak_laggards_loss)} unrealized</div>
          </div>
          <div className="rounded-lg border border-amber-500/25 bg-amber-950/15 p-2">
            <div className="font-sans text-[10px] text-amber-300">Tail / Dust (&lt; ₹15k)</div>
            <div className="mt-0.5 text-sm font-bold text-white">{audit.dust_positions.length} stocks</div>
            <div className="text-[10px] text-slate-400">{fmtLakhs(audit.dust_total_val)} total value</div>
          </div>
        </div>

        <div className="max-h-[168px] space-y-1.5 overflow-y-auto pr-1">
          {audit.weak_laggards.slice(0, 6).map((l) => (
            <button
              key={l.instrument}
              onClick={() => onSelectStock(l.symbol)}
              className="flex w-full items-center justify-between rounded-lg border border-slate-800/80 bg-slate-950/60 px-2.5 py-1.5 text-left transition hover:border-rose-500/40"
            >
              <div className="flex items-center gap-1.5">
                <AlertTriangle className="h-3 w-3 shrink-0 text-rose-400" />
                <div>
                  <div className="text-xs font-bold text-white">{l.symbol}</div>
                  <div className="font-mono-num text-[10px] text-slate-400">
                    Chart {l.chart_score?.toFixed(0) ?? '—'} · Qual {l.fundamental_score?.toFixed(0) ?? '—'}
                  </div>
                </div>
              </div>
              <div className="text-right font-mono-num">
                <div className="text-[11px] font-bold text-rose-400">
                  {fmtLakhs(l.pnl)} ({l.net_chg_pct.toFixed(0)}%)
                </div>
                <div className="inline-flex items-center gap-0.5 text-[10px] text-slate-400">
                  Val {fmtLakhs(l.cur_val)} <ArrowUpRight className="h-2.5 w-2.5" />
                </div>
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
