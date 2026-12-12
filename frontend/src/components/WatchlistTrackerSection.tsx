import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  Bell,
  BellOff,
  BellRing,
  BookmarkCheck,
  Check,
  CheckCircle2,
  FolderKanban,
  Pause,
  Play,
  PlayCircle,
  Plus,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Trash2,
} from 'lucide-react'
import { createAlertRuleApi, deleteAlertRuleApi, fetchAlerts, updateAlertRuleApi } from '../api'
import type { AlertsData, WatchlistData, WatchlistItem } from '../types'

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
  onAlertsCountChange?: (count: number) => void
}

const RULE_TYPE_OPTIONS = [
  { value: 'price_above', label: 'Price Breaks Above (₹)', placeholder: 'e.g. 520' },
  { value: 'price_below', label: 'Price Drops Below (₹)', placeholder: 'e.g. 2078' },
  { value: 'pct_drop_day', label: 'Intraday Dip Below (-%)', placeholder: 'e.g. 3' },
  { value: 'rsi_oversold', label: 'RSI(14) Oversold (≤)', placeholder: 'e.g. 35' },
  { value: 'rsi_overbought', label: 'RSI(14) Overbought (≥)', placeholder: 'e.g. 72' },
  { value: 'venturi_squeeze', label: 'Fluid Venturi Breakout (≥)', placeholder: 'e.g. 62' },
  { value: 'omni_strong_buy', label: 'Omni-ML Win Prob (≥ %)', placeholder: 'e.g. 58' },
] as const

function alertBadge(alert: string | null): string {
  if (alert === 'TARGET HIT') return 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200 animate-pulse'
  if (alert === 'STOP BREACHED') return 'border-rose-400/50 bg-rose-500/20 text-rose-200 animate-pulse'
  if (alert === 'IN ENTRY ZONE') return 'border-amber-400/50 bg-amber-500/20 text-amber-200'
  return 'border-slate-700 bg-slate-800 text-slate-300'
}

function sourceTag(source: string): string {
  if (source === 'custom_rule') return 'Custom Rule'
  if (source === 'watchlist') return 'Watchlist'
  if (source === 'fluid_dynamics') return 'Fluid Venturi'
  if (source === 'global_echo') return 'Overnight Echo'
  if (source === 'committee') return 'Committee'
  return 'Portfolio Guard'
}

export function WatchlistTrackerSection({
  data,
  loading,
  onRefresh,
  onUpdateItem,
  onDeleteItem,
  onQuickAdd,
  onSelectStock,
  onAlertsCountChange,
}: WatchlistTrackerSectionProps) {
  const [subView, setSubView] = useState<'both' | 'alerts' | 'watchlists'>('both')
  const [tab, setTab] = useState<'all' | 'watching' | 'active' | 'closed'>('all')
  const [listFilter, setListFilter] = useState<string>('ALL')
  const [quickSym, setQuickSym] = useState('')

  // Alerts engine state
  const [alertsData, setAlertsData] = useState<AlertsData | null>(null)
  const [loadingAlerts, setLoadingAlerts] = useState(false)
  const [autoPoll, setAutoPoll] = useState(true)
  const [desktopNotify, setDesktopNotify] = useState(false)
  const notifiedIdsRef = useRef<Set<string>>(new Set())

  // New Alert Rule form state
  const [ruleSym, setRuleSym] = useState('')
  const [ruleType, setRuleType] = useState<string>('price_above')
  const [ruleThreshold, setRuleThreshold] = useState('')
  const [ruleNote, setRuleNote] = useState('')
  const [savingRule, setSavingRule] = useState(false)
  const [ruleError, setRuleError] = useState<string | null>(null)

  const loadAlerts = useCallback(async () => {
    setLoadingAlerts(true)
    try {
      const res = await fetchAlerts()
      setAlertsData(res)
      onAlertsCountChange?.(res.counts.total_triggered)

      // Fire browser desktop notification for newly triggered custom/critical alerts
      if (desktopNotify && typeof window !== 'undefined' && 'Notification' in window && Notification.permission === 'granted') {
        for (const t of res.triggered) {
          if ((t.source === 'custom_rule' || t.severity === 'critical') && !notifiedIdsRef.current.has(t.id)) {
            notifiedIdsRef.current.add(t.id)
            new Notification(`Artha Alert: ${t.symbol}`, { body: `${t.title} — ${t.detail}` })
          }
        }
      }
    } catch {
      // keep previous alerts visible
    } finally {
      setLoadingAlerts(false)
    }
  }, [desktopNotify, onAlertsCountChange])

  useEffect(() => {
    loadAlerts()
  }, [loadAlerts])

  useEffect(() => {
    if (!autoPoll) return
    const timer = window.setInterval(() => {
      loadAlerts()
    }, 60_000)
    return () => window.clearInterval(timer)
  }, [autoPoll, loadAlerts])

  const handleToggleDesktopNotify = async () => {
    if (desktopNotify) {
      setDesktopNotify(false)
      return
    }
    if (typeof window === 'undefined' || !('Notification' in window)) return
    if (Notification.permission === 'granted') {
      setDesktopNotify(true)
    } else {
      const perm = await Notification.requestPermission()
      if (perm === 'granted') setDesktopNotify(true)
    }
  }

  const handleCreateRule = async (e: React.FormEvent) => {
    e.preventDefault()
    setRuleError(null)
    const sym = ruleSym.trim().toUpperCase()
    const thr = parseFloat(ruleThreshold)
    if (!sym || Number.isNaN(thr)) {
      setRuleError('Enter a valid NSE symbol and numeric trigger value.')
      return
    }
    setSavingRule(true)
    try {
      await createAlertRuleApi({
        symbol: sym,
        rule_type: ruleType,
        threshold: thr,
        note: ruleNote.trim(),
      })
      setRuleSym('')
      setRuleThreshold('')
      setRuleNote('')
      await loadAlerts()
    } catch (err) {
      setRuleError(err instanceof Error ? err.message : 'Could not save alert rule')
    } finally {
      setSavingRule(false)
    }
  }

  const handleToggleRule = async (ruleId: string, enabled: boolean) => {
    await updateAlertRuleApi(ruleId, { enabled })
    await loadAlerts()
  }

  const handleAckRule = async (ruleId: string) => {
    await updateAlertRuleApi(ruleId, { acknowledged: true })
    await loadAlerts()
  }

  const handleDeleteRule = async (ruleId: string) => {
    await deleteAlertRuleApi(ruleId)
    await loadAlerts()
  }

  const handleQuickLookup = (e: React.FormEvent) => {
    e.preventDefault()
    if (!quickSym.trim()) return
    onQuickAdd(quickSym.trim().toUpperCase())
    setQuickSym('')
  }

  const namedLists = useMemo(() => {
    const counts = new Map<string, number>()
    for (const it of data?.items ?? []) {
      const name = it.list_name || 'Breakout Radar'
      counts.set(name, (counts.get(name) ?? 0) + 1)
    }
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1])
  }, [data])

  const items = useMemo(() => {
    return (data?.items ?? []).filter((it) => {
      if (tab !== 'all' && it.status !== tab) return false
      if (listFilter !== 'ALL' && (it.list_name || 'Breakout Radar') !== listFilter) return false
      return true
    })
  }, [data, tab, listFilter])

  const stats = data?.stats
  const counts = alertsData?.counts

  return (
    <section
      id="watchlist-section"
      className="space-y-5 rounded-2xl border border-slate-800/90 bg-[#0C1220] p-4 sm:p-5 shadow-xl shadow-black/25"
    >
      {/* MASTER HEADER */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-amber-500/35 bg-amber-500/15">
            <BookmarkCheck className="h-5 w-5 text-amber-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold text-white">Watchlists &amp; Live Setup Alerts Center</h2>
              {counts && counts.total_triggered > 0 && (
                <span className="inline-flex items-center gap-1 rounded-full border border-rose-400/45 bg-rose-500/20 px-2.5 py-0.5 text-[11px] font-bold text-rose-200">
                  <BellRing className="h-3 w-3 animate-pulse" /> {counts.total_triggered} Live Trigger{counts.total_triggered > 1 ? 's' : ''}
                </span>
              )}
              {counts && (
                <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono-num text-[10px] font-semibold text-slate-300">
                  {counts.active_rules} Armed Rules
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Custom price, RSI, Fluid Venturi &amp; Omni-ML trigger rules + automatic Portfolio Stop-Loss guards + named watchlists
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Sub-view filter */}
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
            {([
              ['both', 'All'],
              ['alerts', 'Alerts'],
              ['watchlists', 'Watchlists'],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setSubView(k)}
                className={`rounded-md px-2.5 py-1 transition ${
                  subView === k ? 'bg-amber-500/20 text-amber-200' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          <button
            onClick={() => setAutoPoll((v) => !v)}
            title="Auto-check live prices every 60 seconds"
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition ${
              autoPoll
                ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                : 'border-slate-700 bg-slate-900 text-slate-400'
            }`}
          >
            {autoPoll ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
            60s Auto
          </button>

          <button
            onClick={handleToggleDesktopNotify}
            title="Toggle browser desktop push notifications on triggered alerts"
            className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold transition ${
              desktopNotify
                ? 'border-cyan-500/40 bg-cyan-500/15 text-cyan-200'
                : 'border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200'
            }`}
          >
            {desktopNotify ? <Bell className="h-3 w-3" /> : <BellOff className="h-3 w-3" />}
            {desktopNotify ? 'Notify ON' : 'Notify'}
          </button>

          <button
            onClick={() => {
              onRefresh()
              loadAlerts()
            }}
            disabled={loading || loadingAlerts}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading || loadingAlerts ? 'animate-spin' : ''}`} />
            Check Live
          </button>
        </div>
      </div>

      {/* ================================================================= */}
      {/* SECTION A: LIVE SETUP ALERTS & CUSTOM TRIGGER RULES               */}
      {/* ================================================================= */}
      {(subView === 'both' || subView === 'alerts') && (
        <div className="space-y-4 rounded-xl border border-slate-800/90 bg-slate-950/60 p-4">
          {/* 1. Live Triggered Alerts Feed */}
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-amber-300">
                <BellRing className="h-3.5 w-3.5" />
                Live Triggered Alerts ({alertsData?.triggered.length ?? 0})
              </h3>
              {counts && (
                <div className="flex items-center gap-3 font-mono-num text-[11px]">
                  <span className="text-rose-300">{counts.critical} Critical</span>
                  <span className="text-emerald-300">{counts.opportunity} Opportunity</span>
                </div>
              )}
            </div>

            {alertsData && alertsData.triggered.length > 0 ? (
              <div className="mt-2.5 grid grid-cols-1 gap-2 md:grid-cols-2">
                {alertsData.triggered.map((al) => {
                  const isCrit = al.severity === 'critical'
                  return (
                    <div
                      key={al.id}
                      className={`flex items-start justify-between gap-2.5 rounded-xl border p-3 transition ${
                        isCrit
                          ? 'border-rose-500/40 bg-rose-950/25'
                          : 'border-emerald-500/35 bg-emerald-950/20'
                      }`}
                    >
                      <button
                        onClick={() => onSelectStock(al.symbol)}
                        className="flex-1 text-left group"
                      >
                        <div className="flex flex-wrap items-center gap-1.5">
                          {isCrit ? (
                            <ShieldAlert className="h-3.5 w-3.5 text-rose-400" />
                          ) : (
                            <Sparkles className="h-3.5 w-3.5 text-emerald-400" />
                          )}
                          <span className="text-xs font-bold text-white group-hover:text-amber-300">
                            {al.title}
                          </span>
                          <span className="rounded bg-slate-900/90 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-slate-400">
                            {sourceTag(al.source)}
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] text-slate-300">{al.detail}</p>
                      </button>

                      <div className="flex flex-col items-end gap-1.5 font-mono-num">
                        <span className="text-xs font-bold text-white">
                          ₹{al.live_price.toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                        </span>
                        <span className={`text-[10px] font-semibold ${al.change_1d_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          {al.change_1d_pct >= 0 ? '+' : ''}{al.change_1d_pct}%
                        </span>
                        {al.can_ack && (
                          <button
                            onClick={() => handleAckRule(al.id)}
                            title="Acknowledge & mute trigger"
                            className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[10px] text-slate-300 hover:border-emerald-500/40 hover:text-emerald-200"
                          >
                            <Check className="h-2.5 w-2.5" /> Ack
                          </button>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            ) : (
              <div className="mt-2 rounded-lg border border-slate-800/80 bg-slate-900/50 px-3 py-2.5 text-xs text-slate-400">
                No urgent triggers firing right now — all armed stop-loss &amp; breakout rules are actively monitored below.
              </div>
            )}
          </div>

          {/* 2. Create Custom Alert Rule Form */}
          <div className="border-t border-slate-800/80 pt-3.5">
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-xs font-extrabold uppercase tracking-wider text-cyan-300">
                + Create Setup Alert Rule
              </h3>
              <span className="text-[10px] text-slate-500">
                Supports Price, Intraday Dip %, RSI(14), Fluid Venturi &amp; Omni-ML triggers
              </span>
            </div>

            <form onSubmit={handleCreateRule} className="grid grid-cols-1 gap-2 sm:grid-cols-12">
              <input
                value={ruleSym}
                onChange={(e) => setRuleSym(e.target.value)}
                placeholder="Symbol (e.g. WELCORP)"
                className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs uppercase text-slate-100 placeholder:normal-case placeholder:text-slate-500 focus:border-cyan-500/50 focus:outline-none sm:col-span-2"
              />
              <select
                value={ruleType}
                onChange={(e) => setRuleType(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500/50 focus:outline-none sm:col-span-3"
              >
                {RULE_TYPE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <input
                type="number"
                step="any"
                value={ruleThreshold}
                onChange={(e) => setRuleThreshold(e.target.value)}
                placeholder={RULE_TYPE_OPTIONS.find((o) => o.value === ruleType)?.placeholder ?? 'Threshold'}
                className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono-num text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-500/50 focus:outline-none sm:col-span-2"
              />
              <input
                value={ruleNote}
                onChange={(e) => setRuleNote(e.target.value)}
                placeholder="Action note (e.g. Reclaim 20DMA -> buy)"
                className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-cyan-500/50 focus:outline-none sm:col-span-3"
              />
              <button
                type="submit"
                disabled={savingRule}
                className="inline-flex items-center justify-center gap-1 rounded-lg border border-cyan-500/45 bg-cyan-500/20 px-3 py-1.5 text-xs font-bold text-cyan-200 transition hover:bg-cyan-500/30 disabled:opacity-50 sm:col-span-2"
              >
                <Plus className="h-3.5 w-3.5" /> {savingRule ? 'Saving...' : 'Arm Alert'}
              </button>
            </form>
            {ruleError && (
              <div className="mt-1.5 flex items-center gap-1 text-[11px] text-rose-400">
                <AlertTriangle className="h-3 w-3" /> {ruleError}
              </div>
            )}
          </div>

          {/* 3. Armed Custom Alert Rules Table */}
          {alertsData && alertsData.rules.length > 0 && (
            <div className="overflow-x-auto border-t border-slate-800/80 pt-3">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-800/80 text-[10px] uppercase tracking-wider text-slate-400">
                    <th className="py-1.5 pr-2">Symbol</th>
                    <th className="py-1.5 px-2">Condition</th>
                    <th className="py-1.5 px-2">Live Price</th>
                    <th className="py-1.5 px-2">Status / Distance</th>
                    <th className="py-1.5 px-2">Action Plan Note</th>
                    <th className="py-1.5 pl-2 text-right">Controls</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/50">
                  {alertsData.rules.map((r) => (
                    <tr key={r.id} className={!r.enabled ? 'opacity-45' : ''}>
                      <td className="py-2 pr-2">
                        <button
                          onClick={() => onSelectStock(r.symbol)}
                          className="font-bold text-white hover:text-amber-300"
                        >
                          {r.symbol}
                        </button>
                      </td>
                      <td className="py-2 px-2 font-mono-num text-slate-300">
                        {r.rule_label}: <strong className="text-cyan-300">{r.threshold.toLocaleString('en-IN')}</strong>
                      </td>
                      <td className="py-2 px-2 font-mono-num">
                        <span className="font-semibold text-white">
                          ₹{r.live_price.toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                        </span>{' '}
                        <span className={`text-[10px] ${r.change_1d_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                          ({r.change_1d_pct >= 0 ? '+' : ''}{r.change_1d_pct}%)
                        </span>
                      </td>
                      <td className="py-2 px-2 font-mono-num">
                        {r.triggered ? (
                          <span className="inline-flex items-center gap-1 rounded border border-rose-500/45 bg-rose-500/20 px-2 py-0.5 text-[10px] font-bold text-rose-200">
                            <BellRing className="h-3 w-3" /> {r.acknowledged ? 'ACKED' : 'TRIGGERED'}
                          </span>
                        ) : (
                          <span className="rounded border border-slate-700/80 bg-slate-900 px-2 py-0.5 text-[10px] font-semibold text-slate-300">
                            {r.distance_label}
                          </span>
                        )}
                      </td>
                      <td className="py-2 px-2 text-[11px] text-slate-400">{r.note || '—'}</td>
                      <td className="py-2 pl-2 text-right">
                        <div className="inline-flex items-center gap-1">
                          <button
                            onClick={() => handleToggleRule(r.id, !r.enabled)}
                            title={r.enabled ? 'Pause rule' : 'Resume rule'}
                            className="rounded border border-slate-700 bg-slate-900 p-1 text-slate-300 hover:border-cyan-500/40 hover:text-cyan-200"
                          >
                            {r.enabled ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                          </button>
                          <button
                            onClick={() => handleDeleteRule(r.id)}
                            title="Delete alert rule"
                            className="rounded border border-slate-700 bg-slate-900 p-1 text-slate-400 hover:border-rose-500/40 hover:text-rose-300"
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ================================================================= */}
      {/* SECTION B: NAMED WATCHLISTS & SWING TRADE JOURNAL                 */}
      {/* ================================================================= */}
      {(subView === 'both' || subView === 'watchlists') && (
        <div>
          {/* Named Watchlist Group Pills + Quick Pin */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-3">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 inline-flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                <FolderKanban className="h-3.5 w-3.5 text-amber-400" /> Lists:
              </span>
              <button
                onClick={() => setListFilter('ALL')}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                  listFilter === 'ALL'
                    ? 'border border-amber-500/40 bg-amber-500/15 text-amber-200'
                    : 'border border-slate-800 bg-slate-900/70 text-slate-400 hover:text-slate-200'
                }`}
              >
                All Lists ({(data?.items ?? []).length})
              </button>
              {namedLists.map(([name, cnt]) => (
                <button
                  key={name}
                  onClick={() => setListFilter(name)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                    listFilter === name
                      ? 'border border-amber-500/40 bg-amber-500/15 text-amber-200'
                      : 'border border-slate-800 bg-slate-900/70 text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {name} ({cnt})
                </button>
              ))}
            </div>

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
          </div>

          {/* Status Filter + Active P&L */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  ['all', `All Status (${(data?.items ?? []).length})`],
                  ['watching', `Watching (${stats?.watching ?? 0})`],
                  ['active', `Active Trades (${stats?.active ?? 0})`],
                  ['closed', `Closed (${stats?.closed ?? 0})`],
                ] as const
              ).map(([k, lbl]) => (
                <button
                  key={k}
                  onClick={() => setTab(k)}
                  className={`rounded-lg px-2.5 py-1 text-[11px] font-semibold transition ${
                    tab === k
                      ? 'border border-sky-500/40 bg-sky-500/15 text-sky-200'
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

          {/* Watchlist Cards */}
          {items.length === 0 ? (
            <div className="py-7 text-center text-xs text-slate-400">
              No setups in this filter yet. Click any stock in Artha and press{' '}
              <strong className="text-amber-300">+ Watch / Track Swing</strong> inside the chart drawer.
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
                      <button onClick={() => onSelectStock(item.symbol)} className="text-left group">
                        <div className="flex flex-wrap items-center gap-1.5">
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
                          {item.list_name && (
                            <span className="rounded bg-amber-500/10 px-1.5 py-0.5 text-[9px] font-semibold text-amber-300">
                              {item.list_name}
                            </span>
                          )}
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

                    {item.notes && (
                      <p className="mt-2 line-clamp-2 text-[10px] text-slate-400">{item.notes}</p>
                    )}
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
        </div>
      )}
    </section>
  )
}
