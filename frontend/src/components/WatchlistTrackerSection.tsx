import { useState } from 'react'
import { BookmarkCheck, BellRing, PlayCircle, CheckCircle2, Trash2, RefreshCw, Plus } from 'lucide-react'
import type { WatchlistData, WatchlistItem } from '../types'

interface WatchlistTrackerSectionProps {
  data: WatchlistData | null
  loading: boolean
  onRefresh: () => void
  onUpdateItem: (
    id: string,
    payload: { status?: 'watching' | 'active' | 'closed'; exit_price?: number }
  ) => Promise<void>
  onDeleteItem: (id: string) => Promise<void>
  onQuickAdd: (symbol: string) => void
  onSelectStock: (symbol: string) => void
}

function alertBadge(alert: string | null): string {
  if (alert === 'TARGET HIT') return 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200 animate-pulse'
  if (alert === 'STOP BREACHED') return 'border-rose-400/50 bg-rose-500/20 text-rose-200 animate-pulse'
  if (alert === 'IN ENTRY ZONE') return 'border-amber-400/50 bg-amber-500/20 text-amber-200'
  return 'border-slate-700 bg-slate-800 text-slate-300'
}

export function WatchlistTrackerSection({
  data,
  loading,
  onRefresh,
  onUpdateItem,
  onDeleteItem,
  onQuickAdd,
  onSelectStock,
}: WatchlistTrackerSectionProps) {
  const [tab, setTab] = useState<'all' | 'watching' | 'active' | 'closed'>('all')
  const [quickSym, setQuickSym] = useState('')

  const items = (data?.items ?? []).filter((it) => tab === 'all' || it.status === tab)
  const stats = data?.stats

  const handleQuickLookup = (e: React.FormEvent) => {
    e.preventDefault()
    if (!quickSym.trim()) return
    onQuickAdd(quickSym.trim().toUpperCase())
    setQuickSym('')
  }

  return (
    <section
      id="watchlist-section"
      className="rounded-2xl border border-slate-800/90 bg-[#0C1220] p-4 sm:p-5 shadow-xl shadow-black/25"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-amber-500/35 bg-amber-500/15">
            <BookmarkCheck className="h-5 w-5 text-amber-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold text-white">Active Swing Watchlist &amp; Trade Journal</h2>
              {stats && stats.alerts_count > 0 && (
                <span className="inline-flex items-center gap-1 rounded-full border border-amber-400/40 bg-amber-500/20 px-2.5 py-0.5 text-[11px] font-bold text-amber-200">
                  <BellRing className="h-3 w-3" /> {stats.alerts_count} Trigger Alert{stats.alerts_count > 1 ? 's' : ''}
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Pin setups from any stock chart drawer — tracks live Entry Zone, Stop Loss &amp; Target (+5%+) progress
              and your realized Win Rate
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <form onSubmit={handleQuickLookup} className="flex items-center">
            <input
              value={quickSym}
              onChange={(e) => setQuickSym(e.target.value)}
              placeholder="Inspect & pin symbol..."
              className="w-40 rounded-l-lg border border-r-0 border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-amber-500/50 focus:outline-none"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 rounded-r-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-semibold text-amber-300 hover:bg-slate-700"
            >
              <Plus className="h-3.5 w-3.5" /> Pin
            </button>
          </form>

          <button
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Live Prices
          </button>
        </div>
      </div>

      {/* Stats + Tabs Strip */}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              ['all', `All (${(data?.items ?? []).length})`],
              ['watching', `Watching (${stats?.watching ?? 0})`],
              ['active', `Active Trades (${stats?.active ?? 0})`],
              ['closed', `Closed (${stats?.closed ?? 0})`],
            ] as const
          ).map(([k, lbl]) => (
            <button
              key={k}
              onClick={() => setTab(k)}
              className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                tab === k
                  ? 'border border-amber-500/40 bg-amber-500/15 text-amber-200'
                  : 'border border-slate-800 bg-slate-900/70 text-slate-400 hover:text-slate-200'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>

        {stats && (stats.active > 0 || stats.closed > 0) && (
          <div className="flex flex-wrap items-center gap-4 font-mono-num text-xs">
            {stats.active > 0 && (
              <span className="text-slate-300">
                Active P&amp;L:{' '}
                <strong className={stats.active_pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                  {stats.active_pnl >= 0 ? '+' : '-'}₹{Math.abs(stats.active_pnl).toLocaleString('en-IN')}
                </strong>
              </span>
            )}
            {stats.closed > 0 && stats.closed_win_rate_pct !== null && (
              <span className="text-slate-300">
                Realized Win Rate: <strong className="text-emerald-300">{stats.closed_win_rate_pct}%</strong> (
                {stats.closed_pnl >= 0 ? '+' : '-'}₹{Math.abs(stats.closed_pnl).toLocaleString('en-IN')})
              </span>
            )}
          </div>
        )}
      </div>

      {/* Cards / Rows */}
      {items.length === 0 ? (
        <div className="py-7 text-center text-xs text-slate-400">
          No swings tracked here yet. Click any stock in the scanner, AI predictor, or portfolio and press{' '}
          <strong className="text-amber-300">+ Watch / Track Swing</strong> inside the chart drawer!
        </div>
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {items.map((item: WatchlistItem) => (
            <div
              key={item.id}
              className="flex flex-col justify-between rounded-xl border border-slate-800 bg-slate-950/65 p-3.5 transition hover:border-slate-700"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <button
                    onClick={() => onSelectStock(item.symbol)}
                    className="text-left group"
                  >
                    <div className="flex items-center gap-1.5">
                      <span className="text-sm font-bold text-white group-hover:text-amber-300 transition">
                        {item.symbol}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          item.status === 'active'
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : item.status === 'closed'
                              ? 'bg-slate-800 text-slate-400'
                              : 'bg-sky-500/15 text-sky-300'
                        }`}
                      >
                        {item.status}
                      </span>
                    </div>
                    {item.setup_type && <div className="text-[10px] text-slate-400">{item.setup_type}</div>}
                  </button>

                  <div className="text-right font-mono-num">
                    <div className="text-sm font-bold text-white">
                      ₹{item.live_price.toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                    </div>
                    <div className={`text-[11px] font-semibold ${item.pnl_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                      {item.pnl_pct >= 0 ? '+' : ''}
                      {item.pnl_pct.toFixed(1)}% ({item.pnl >= 0 ? '+' : '-'}₹
                      {Math.abs(item.pnl).toLocaleString('en-IN', { maximumFractionDigits: 0 })})
                    </div>
                  </div>
                </div>

                {item.alert && (
                  <div className={`mt-2 inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-bold ${alertBadge(item.alert)}`}>
                    <BellRing className="h-3 w-3" /> {item.alert}
                  </div>
                )}

                {/* Progress Bar from Stop Loss -> Target */}
                <div className="mt-3">
                  <div className="mb-1 flex justify-between font-mono-num text-[10px]">
                    <span className="text-rose-400">SL ₹{item.stop_loss}</span>
                    <span className="text-sky-300">Entry ₹{item.entry_price} ({item.qty} sh)</span>
                    <span className="text-emerald-400">T1 ₹{item.target_price}</span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full rounded-full transition-all ${
                        item.progress_pct >= 80
                          ? 'bg-emerald-400'
                          : item.progress_pct <= 20
                            ? 'bg-rose-400'
                            : 'bg-sky-400'
                      }`}
                      style={{ width: `${item.progress_pct}%` }}
                    />
                  </div>
                </div>
              </div>

              {/* Action Controls */}
              <div className="mt-3 flex items-center justify-between border-t border-slate-800/70 pt-2.5 text-[11px]">
                <div className="flex items-center gap-1.5">
                  {item.status === 'watching' && (
                    <button
                      onClick={() => onUpdateItem(item.id, { status: 'active' })}
                      className="inline-flex items-center gap-1 rounded-md border border-emerald-500/35 bg-emerald-500/15 px-2 py-1 font-semibold text-emerald-300 hover:bg-emerald-500/25"
                    >
                      <PlayCircle className="h-3 w-3" /> Mark Entered
                    </button>
                  )}
                  {item.status === 'active' && (
                    <button
                      onClick={() => onUpdateItem(item.id, { status: 'closed', exit_price: item.live_price })}
                      className="inline-flex items-center gap-1 rounded-md border border-sky-500/35 bg-sky-500/15 px-2 py-1 font-semibold text-sky-300 hover:bg-sky-500/25"
                    >
                      <CheckCircle2 className="h-3 w-3" /> Close @ ₹{item.live_price.toFixed(0)}
                    </button>
                  )}
                </div>

                <button
                  onClick={() => onDeleteItem(item.id)}
                  title="Remove"
                  className="rounded-md p-1 text-slate-500 transition hover:bg-rose-500/15 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
