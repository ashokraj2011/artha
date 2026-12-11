import { Activity, ShieldCheck, ShieldAlert, TrendingUp, RefreshCw, Radar, Zap } from 'lucide-react'
import type { MarketPulse, SyncAllJob } from '../types'

interface MarketPulseBarProps {
  pulse: MarketPulse | null
  onRefreshPulse: () => void
  refreshingPulse: boolean
  onQuickLookup: (symbol: string) => void
  onSyncAll?: () => void
  isSyncingAll?: boolean
  syncAllJob?: SyncAllJob | null
}

export function MarketPulseBar({
  pulse,
  onRefreshPulse,
  refreshingPulse,
  onQuickLookup,
  onSyncAll,
  isSyncingAll,
  syncAllJob,
}: MarketPulseBarProps) {
  const regimeStyles =
    pulse?.regime === 'Bullish'
      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
      : pulse?.regime === 'Risk-Off'
        ? 'bg-rose-500/15 text-rose-300 border-rose-500/30'
        : 'bg-amber-500/15 text-amber-300 border-amber-500/30'

  const handleQuickSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const fd = new FormData(e.currentTarget)
    const sym = String(fd.get('quickSym') || '').trim().toUpperCase()
    if (sym) {
      onQuickLookup(sym)
      e.currentTarget.reset()
    }
  }

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#090E1A]/90 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500/20 via-teal-500/15 to-sky-500/20 border border-emerald-500/30 shadow-lg shadow-emerald-950/40">
            <Radar className="h-5 w-5 text-emerald-400" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-bold tracking-tight text-white sm:text-lg">
                NIFTY Swing Radar
              </h1>
              <span className="rounded-md bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300 border border-emerald-500/25">
                NSE Live
              </span>
            </div>
            <p className="text-xs text-slate-400">
              5%+ Swing Setups · Chart Structure · Quarterly Results &amp; Reputation
            </p>
          </div>
        </div>

        {/* Live Market Telemetry */}
        <div className="flex flex-wrap items-center gap-3">
          {pulse && pulse.nifty_price ? (
            <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/70 px-3.5 py-1.5">
              <div className="flex items-center gap-2">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  NIFTY 50
                </span>
                <span className="font-mono-num text-sm font-semibold text-white">
                  ₹{pulse.nifty_price.toLocaleString('en-IN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}
                </span>
                <span
                  className={`font-mono-num text-xs font-semibold ${
                    pulse.nifty_change_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                  }`}
                >
                  {pulse.nifty_change_pct >= 0 ? '+' : ''}
                  {pulse.nifty_change_pct.toFixed(2)}%
                </span>
              </div>

              <div className="hidden h-4 w-px bg-slate-700/70 sm:block" />

              {pulse.india_vix !== null && (
                <div className="hidden items-center gap-1.5 sm:flex">
                  <Activity className="h-3.5 w-3.5 text-slate-400" />
                  <span className="text-[11px] text-slate-400">VIX</span>
                  <span className="font-mono-num text-xs font-semibold text-slate-200">
                    {pulse.india_vix.toFixed(2)}
                  </span>
                </div>
              )}

              <div className="hidden h-4 w-px bg-slate-700/70 md:block" />

              <span
                title={pulse.regime_note}
                className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${regimeStyles}`}
              >
                {pulse.regime === 'Bullish' ? (
                  <TrendingUp className="h-3 w-3" />
                ) : pulse.regime === 'Risk-Off' ? (
                  <ShieldAlert className="h-3 w-3" />
                ) : (
                  <ShieldCheck className="h-3 w-3" />
                )}
                {pulse.regime} Regime
              </span>

              <button
                onClick={onRefreshPulse}
                disabled={refreshingPulse}
                title="Refresh NIFTY 50 & VIX"
                className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-800 hover:text-slate-200 disabled:opacity-40"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshingPulse ? 'animate-spin' : ''}`} />
              </button>
            </div>
          ) : (
            <div className="rounded-xl border border-slate-800 bg-slate-900/60 px-3 py-1.5 text-xs text-slate-400">
              Loading NIFTY 50 pulse...
            </div>
          )}

          {/* One-Click Sync All Live Engines */}
          {onSyncAll && (
            <button
              onClick={onSyncAll}
              disabled={isSyncingAll}
              title="Refresh Market Pulse, Sectors, Buzz, Time-Series, Quant Lab, CFA Risk, Sell Plan, Master Rank & Live Portfolio Candles in Omni-ML"
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
                isSyncingAll
                  ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                  : 'border-emerald-500/40 bg-gradient-to-r from-emerald-500/20 to-teal-500/20 text-emerald-200 hover:border-emerald-400 hover:brightness-110'
              } disabled:cursor-wait`}
            >
              {isSyncingAll ? (
                <RefreshCw className="h-3.5 w-3.5 animate-spin text-emerald-300" />
              ) : (
                <Zap className="h-3.5 w-3.5 text-emerald-300" />
              )}
              <span>{isSyncingAll ? `Syncing ${syncAllJob?.percent ?? 5}%` : 'Sync All Live'}</span>
            </button>
          )}

          {/* Direct NSE Symbol Lookup */}
          <form onSubmit={handleQuickSubmit} className="hidden lg:flex items-center">
            <input
              name="quickSym"
              type="text"
              placeholder="Inspect symbol (e.g. TCS)..."
              className="w-48 rounded-l-lg border border-r-0 border-slate-700/80 bg-slate-900/80 px-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-emerald-500/60 focus:outline-none"
            />
            <button
              type="submit"
              className="rounded-r-lg border border-slate-700/80 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-700"
            >
              Chart
            </button>
          </form>
        </div>
      </div>

      {/* Live Sync-All Progress Bar */}
      {(isSyncingAll || (syncAllJob && syncAllJob.status === 'completed' && syncAllJob.elapsed_seconds > 0)) && (
        <div className="border-t border-emerald-500/20 bg-emerald-950/25 px-4 py-1.5">
          <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2 text-[11px]">
            <span className="font-medium text-emerald-200">
              {syncAllJob?.message || 'Syncing all live market & portfolio engines...'}
            </span>
            <div className="flex items-center gap-2 font-mono-num">
              <div className="h-1.5 w-28 overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-teal-300 transition-all duration-300"
                  style={{ width: `${syncAllJob?.percent ?? 10}%` }}
                />
              </div>
              <span className="font-bold text-emerald-300">{syncAllJob?.percent ?? 10}%</span>
            </div>
          </div>
        </div>
      )}
    </header>
  )
}
