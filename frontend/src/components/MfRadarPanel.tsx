import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowDownRight,
  ArrowUpRight,
  Building2,
  ExternalLink,
  Globe,
  Landmark,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'
import { fetchMfRadar, fetchMfRadarJob, fetchStockMfDetail, startMfRadarScan } from '../api'
import type { MfRadarData, MfRadarStockRow, MfScanJob, MfStockDetailData } from '../types'

interface MfRadarPanelProps {
  onSelectStock: (symbol: string) => void
}

type SubTab = 'fresh' | 'fii' | 'amc' | 'portfolio' | 'flows'

function fmtPct(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`
}

export function MfRadarPanel({ onSelectStock }: MfRadarPanelProps) {
  const [data, setData] = useState<MfRadarData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<SubTab>('fresh')

  // Fresh entries filters
  const [activeOnly, setActiveOnly] = useState(true)
  const [ownershipFilter, setOwnershipFilter] = useState<'all' | 'fresh_ideas' | 'owned'>('all')
  const [selectedAmc, setSelectedAmc] = useState<string>('')
  const [selectedFiiHouse, setSelectedFiiHouse] = useState<string>('')

  // Background scan job
  const [scanJob, setScanJob] = useState<MfScanJob | null>(null)
  const pollRef = useRef<number | null>(null)

  // On-demand single-stock SEBI MF lookup
  const [lookupInput, setLookupInput] = useState('')
  const [stockDetail, setStockDetail] = useState<MfStockDetailData | null>(null)
  const [lookupLoading, setLookupLoading] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await fetchMfRadar()
      setData(res)
      if (res.scan_job) setScanJob(res.scan_job)
      if (!selectedAmc && res.amcs.length > 0) {
        setSelectedAmc(res.amcs[0].amc)
      }
      if (!selectedFiiHouse && res.fii_houses && res.fii_houses.length > 0) {
        setSelectedFiiHouse(res.fii_houses[0].house)
      }
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load MF Radar')
    } finally {
      setLoading(false)
    }
  }, [selectedAmc])

  useEffect(() => {
    load()
  }, [load])

  // Poll active scan job
  useEffect(() => {
    if (pollRef.current) window.clearInterval(pollRef.current)
    if (scanJob?.status === 'running' && scanJob.job_id) {
      pollRef.current = window.setInterval(async () => {
        try {
          const j = await fetchMfRadarJob(scanJob.job_id)
          setScanJob(j)
          if (j.status !== 'running') {
            if (pollRef.current) window.clearInterval(pollRef.current)
            await load()
          }
        } catch {
          // ignore transient poll error
        }
      }, 2500)
    }
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current)
    }
  }, [scanJob?.status, scanJob?.job_id, load])

  const handleStartScan = async (force = false) => {
    try {
      const job = await startMfRadarScan(force)
      setScanJob(job)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not start MF scan')
    }
  }

  const handleLookupStock = async (sym: string, refresh = false) => {
    const clean = sym.trim().toUpperCase()
    if (!clean) return
    setLookupInput(clean)
    setLookupLoading(true)
    try {
      const res = await fetchStockMfDetail(clean, refresh)
      setStockDetail(res)
      if (res.found) {
        // Silently refresh dashboard so newly fetched stock joins tables
        fetchMfRadar().then(setData).catch(() => {})
      }
    } catch (err) {
      setStockDetail({
        symbol: clean,
        name: clean,
        found: false,
        error: err instanceof Error ? err.message : 'Lookup failed',
        latest_quarter: '',
        prev_quarter: '',
        mf_total_pct: 0,
        mf_qoq_chg: 0,
        active_mf_total_pct: 0,
        active_mf_qoq_chg: 0,
        houses_count: 0,
        fresh_entry_count: 0,
        active_fresh_entry_count: 0,
        exit_count: 0,
        houses: [],
        schemes: [],
      })
    } finally {
      setLookupLoading(false)
    }
  }

  const filteredFresh = useMemo(() => {
    const list = data?.fresh_entries ?? []
    return list.filter((s: MfRadarStockRow) => {
      if (activeOnly && s.active_fresh_entry_count === 0) return false
      if (ownershipFilter === 'fresh_ideas' && s.owned) return false
      if (ownershipFilter === 'owned' && !s.owned) return false
      return true
    })
  }, [data, activeOnly, ownershipFilter])

  const activeAmcObj = useMemo(() => {
    if (!data?.amcs?.length) return null
    return data.amcs.find((a) => a.amc === selectedAmc) ?? data.amcs[0]
  }, [data, selectedAmc])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-amber-500/30 bg-[#0C1324] p-10 text-center">
        <Landmark className="mx-auto h-8 w-8 animate-pulse text-amber-400" />
        <div className="mt-3 text-sm font-bold text-white">Loading Mutual Fund Holdings &amp; Fresh-Buy Radar...</div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* HERO HEADER */}
      <div className="rounded-2xl border border-amber-500/35 bg-gradient-to-br from-[#1B1407] via-[#0D1324] to-[#08121E] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-amber-400/45 bg-amber-500/15">
              <Landmark className="h-5 w-5 text-amber-300" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold tracking-tight text-white">
                  Mutual Fund Holdings &amp; Fresh-Buy Radar
                </h2>
                <span className="rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-bold text-emerald-200">
                  SEBI Disclosed · Active vs Passive Separated
                </span>
              </div>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                Track which Mutual Fund houses (SBI, HDFC, Nippon, ICICI Pru, Kotak, Motilal Oswal, Quant, Parag Parikh...) are{' '}
                <span className="text-emerald-300">entering stocks NEW</span>, hiking stakes, or quietly exiting — across your entire portfolio + NIFTY 500 (large, mid & small caps).
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <form
              onSubmit={(e) => {
                e.preventDefault()
                handleLookupStock(lookupInput)
              }}
              className="flex items-center gap-1.5"
            >
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
                <input
                  value={lookupInput}
                  onChange={(e) => setLookupInput(e.target.value.toUpperCase())}
                  placeholder="Check any NSE stock (e.g. BLUEJET)"
                  className="w-56 rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 text-xs text-white placeholder:text-slate-500 focus:border-amber-400 focus:outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={lookupLoading || !lookupInput.trim()}
                className="rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-bold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
              >
                {lookupLoading ? 'Fetching...' : 'Check MFs'}
              </button>
            </form>

            <button
              onClick={() => handleStartScan(false)}
              disabled={scanJob?.status === 'running'}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/45 bg-amber-500/15 px-3 py-1.5 text-xs font-bold text-amber-200 hover:bg-amber-500/25 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${scanJob?.status === 'running' ? 'animate-spin' : ''}`} />
              {scanJob?.status === 'running'
                ? `Scanning ${scanJob.completed}/${scanJob.total}...`
                : 'Scan Portfolio + NIFTY 500'}
            </button>
          </div>
        </div>

        {/* Scan Progress Bar */}
        {scanJob?.status === 'running' && (
          <div className="mt-4 rounded-xl border border-amber-500/30 bg-slate-950/75 p-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-amber-200">{scanJob.message}</span>
              <span className="font-mono-num text-slate-300">
                {scanJob.completed} / {scanJob.total} ({scanJob.total > 0 ? Math.round((scanJob.completed / scanJob.total) * 100) : 0}%)
              </span>
            </div>
            <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className="h-full rounded-full bg-amber-400 transition-all"
                style={{ width: `${scanJob.total > 0 ? Math.min(100, (scanJob.completed / scanJob.total) * 100) : 5}%` }}
              />
            </div>
          </div>
        )}

        {/* KPI Strip */}
        {data && (
          <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-5">
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="text-[10px] uppercase text-slate-400">Stocks Indexed</div>
              <div className="mt-0.5 font-mono-num text-lg font-black text-white">
                {data.stocks_indexed}{' '}
                <span className="text-xs font-normal text-slate-400">({data.stocks_with_mf} w/ MF &gt;1%)</span>
              </div>
            </div>
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/15 p-3">
              <div className="text-[10px] uppercase text-emerald-300">Fresh MF Entries</div>
              <div className="mt-0.5 font-mono-num text-lg font-black text-emerald-200">
                {data.active_fresh_entry_stocks_count}{' '}
                <span className="text-xs font-normal text-slate-400">active ({data.fresh_entry_stocks_count} all)</span>
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="text-[10px] uppercase text-slate-400">Fund Houses Tracked</div>
              <div className="mt-0.5 font-mono-num text-lg font-black text-amber-200">{data.amc_count} AMCs</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="text-[10px] uppercase text-slate-400">My Portfolio Covered</div>
              <div className="mt-0.5 font-mono-num text-lg font-black text-cyan-200">
                {data.portfolio_scheme_covered} / {data.portfolio_total}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="text-[10px] uppercase text-slate-400">Portfolio MF Pulse</div>
              <div className="mt-0.5 font-mono-num text-sm font-black">
                <span className="text-emerald-300">{data.portfolio_buying.length} Buying</span>
                <span className="mx-1.5 text-slate-600">·</span>
                <span className="text-rose-300">{data.portfolio_selling.length} Trimming</span>
              </div>
            </div>
          </div>
        )}

        {error && <div className="mt-3 text-xs text-rose-300">{error}</div>}
      </div>

      {/* ON-DEMAND STOCK SCHEME DRILLDOWN CARD */}
      {stockDetail && (
        <div className="rounded-2xl border border-cyan-500/35 bg-[#0A1324] p-5">
          {!stockDetail.found ? (
            <div className="flex items-center justify-between text-xs text-rose-300">
              <span>{stockDetail.error || `No SEBI MF disclosure found for ${stockDetail.symbol}.`}</span>
              <button onClick={() => setStockDetail(null)} className="text-slate-400 hover:text-white">Dismiss</button>
            </div>
          ) : (
            <div>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button onClick={() => onSelectStock(stockDetail.symbol)} className="text-base font-black text-white hover:text-cyan-300">
                      {stockDetail.symbol}
                    </button>
                    <span className="text-xs text-slate-400">{stockDetail.name}</span>
                    {stockDetail.latest_quarter && (
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono-num text-[10px] text-slate-300">
                        {stockDetail.prev_quarter ? `${stockDetail.prev_quarter} → ` : ''}{stockDetail.latest_quarter}
                      </span>
                    )}
                    <span className="rounded bg-amber-500/15 px-2 py-0.5 font-mono-num text-[10px] font-bold text-amber-200">
                      Total MF {stockDetail.mf_total_pct}% ({fmtPct(stockDetail.mf_qoq_chg)} QoQ)
                    </span>
                    <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono-num text-[10px] font-bold text-emerald-200">
                      Active Equity {stockDetail.active_mf_total_pct}% ({fmtPct(stockDetail.active_mf_qoq_chg)})
                    </span>
                    {stockDetail.fii_quality_grade && (
                      <span className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono-num text-[10px] font-bold ${
                        stockDetail.shell_risk_flag
                          ? 'border border-rose-500/50 bg-rose-500/20 text-rose-200'
                          : stockDetail.fii_quality_grade === 'Marquee'
                            ? 'border border-cyan-400/40 bg-cyan-500/15 text-cyan-200'
                            : 'bg-slate-800 text-slate-300'
                      }`}>
                        {stockDetail.shell_risk_flag ? <ShieldAlert className="h-3 w-3" /> : <ShieldCheck className="h-3 w-3" />}
                        FII Grade: {stockDetail.fii_quality_grade} (Tier-1 {(stockDetail.tier1_fii_pct ?? 0).toFixed(1)}%)
                      </span>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleLookupStock(stockDetail.symbol, true)}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300 hover:border-cyan-500/40"
                  >
                    Refresh Live
                  </button>
                  <button onClick={() => setStockDetail(null)} className="text-xs text-slate-400 hover:text-white">
                    Close
                  </button>
                </div>
              </div>

              {stockDetail.schemes.length === 0 && stockDetail.houses.length === 0 ? (
                <div className="py-4 text-xs text-slate-400">
                  No Domestic Mutual Fund holds &gt;1% stake in {stockDetail.symbol} in the latest SEBI quarterly disclosure (smaller sub-1% monthly scheme holdings are not reported in quarterly filings).
                </div>
              ) : (
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                        <th className="py-1.5 pr-2">Fund House</th>
                        <th className="py-1.5 px-2">Exact SEBI Disclosed Scheme</th>
                        <th className="py-1.5 px-2">Type</th>
                        <th className="py-1.5 px-2 text-right">Prev %</th>
                        <th className="py-1.5 px-2 text-right">Curr %</th>
                        <th className="py-1.5 px-2 text-right">QoQ Δ</th>
                        <th className="py-1.5 pl-2">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60">
                      {(stockDetail.schemes.length > 0 ? stockDetail.schemes : stockDetail.houses.map((h) => ({
                        amc: h.amc,
                        scheme: h.top_scheme,
                        is_passive_or_arb: !h.is_active_equity,
                        prev_pct: h.prev_pct,
                        curr_pct: h.curr_pct,
                        chg: h.chg,
                        is_new: h.is_new,
                        is_exit: h.is_exit,
                      }))).map((sc, idx) => (
                        <tr key={`${sc.amc}-${sc.scheme}-${idx}`}>
                          <td className="py-1.5 pr-2 font-bold text-amber-200">{sc.amc}</td>
                          <td className="py-1.5 px-2 text-slate-200">{sc.scheme}</td>
                          <td className="py-1.5 px-2">
                            <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                              sc.is_passive_or_arb ? 'bg-slate-800 text-slate-400' : 'bg-emerald-500/15 text-emerald-200'
                            }`}>
                              {sc.is_passive_or_arb ? 'Passive / Arb' : 'Active Equity'}
                            </span>
                          </td>
                          <td className="py-1.5 px-2 text-right font-mono-num text-slate-400">{sc.prev_pct.toFixed(2)}%</td>
                          <td className="py-1.5 px-2 text-right font-mono-num font-bold text-white">{sc.curr_pct.toFixed(2)}%</td>
                          <td className={`py-1.5 px-2 text-right font-mono-num font-bold ${sc.chg > 0 ? 'text-emerald-300' : sc.chg < 0 ? 'text-rose-300' : 'text-slate-400'}`}>
                            {fmtPct(sc.chg)}
                          </td>
                          <td className="py-1.5 pl-2">
                            {sc.is_new ? (
                              <span className="rounded border border-emerald-400/50 bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-black text-emerald-200">NEW ENTRY</span>
                            ) : sc.is_exit ? (
                              <span className="rounded border border-rose-400/50 bg-rose-500/20 px-1.5 py-0.5 text-[10px] font-black text-rose-200">FULL EXIT</span>
                            ) : sc.chg >= 0.02 ? (
                              <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-bold text-emerald-300">ADDED</span>
                            ) : sc.chg <= -0.02 ? (
                              <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[10px] font-bold text-rose-300">TRIMMED</span>
                            ) : (
                              <span className="text-[10px] text-slate-500">STEADY</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* Named FII / FPI Quality Breakdown in On-Demand Lookup */}
              {stockDetail.fii_holders && stockDetail.fii_holders.length > 0 && (
                <div className="mt-4 border-t border-slate-800 pt-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs font-extrabold text-cyan-200">
                      <Globe className="h-3.5 w-3.5" />
                      SEBI Disclosed Foreign Institutions (≥ 1%) — Reputable vs Offshore Shell Check
                    </div>
                    <div className="flex flex-wrap gap-1.5 font-mono-num text-[10px]">
                      <span className="rounded bg-cyan-500/15 px-2 py-0.5 text-cyan-200">Tier-1 Active/SWF: {(stockDetail.tier1_fii_pct ?? 0).toFixed(1)}%</span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">Passive: {(stockDetail.passive_fii_pct ?? 0).toFixed(1)}%</span>
                      {(stockDetail.odi_fii_pct ?? 0) > 0 && (
                        <span className="rounded bg-amber-500/15 px-2 py-0.5 text-amber-200">ODI/P-Note: {(stockDetail.odi_fii_pct ?? 0).toFixed(1)}%</span>
                      )}
                      {(stockDetail.unverified_fii_pct ?? 0) > 0 && (
                        <span className="rounded bg-rose-500/15 px-2 py-0.5 text-rose-200">Unverified: {(stockDetail.unverified_fii_pct ?? 0).toFixed(1)}%</span>
                      )}
                    </div>
                  </div>
                  {stockDetail.shell_risk_flag && stockDetail.shell_risk_reason && (
                    <div className="mt-2 rounded-lg border border-rose-500/40 bg-rose-950/30 px-3 py-1.5 text-[11px] font-semibold text-rose-200">
                      Shell-FPI Warning: {stockDetail.shell_risk_reason}
                    </div>
                  )}
                  <div className="mt-2 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                          <th className="py-1.5 pr-2">FII House</th>
                          <th className="py-1.5 px-2">Exact SEBI Entity Name</th>
                          <th className="py-1.5 px-2">Quality Tier</th>
                          <th className="py-1.5 px-2 text-right">Prev %</th>
                          <th className="py-1.5 px-2 text-right">Curr %</th>
                          <th className="py-1.5 pl-2 text-right">QoQ Δ</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {stockDetail.fii_holders.map((fh, idx) => (
                          <tr key={`${fh.name}-${idx}`}>
                            <td className="py-1.5 pr-2 font-bold text-slate-100">{fh.house}</td>
                            <td className="py-1.5 px-2 text-slate-300">{fh.name}</td>
                            <td className="py-1.5 px-2">
                              <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                fh.tier === 'tier1_sovereign'
                                  ? 'bg-emerald-500/20 text-emerald-200'
                                  : fh.tier === 'tier1_active'
                                    ? 'bg-cyan-500/20 text-cyan-200'
                                    : fh.tier === 'passive_index'
                                      ? 'bg-slate-800 text-slate-300'
                                      : fh.tier === 'pnote_odi'
                                        ? 'bg-amber-500/20 text-amber-200'
                                        : 'bg-rose-500/20 text-rose-200'
                              }`}>
                                {fh.tier_label}
                              </span>
                            </td>
                            <td className="py-1.5 px-2 text-right font-mono-num text-slate-400">{fh.prev_pct.toFixed(2)}%</td>
                            <td className="py-1.5 px-2 text-right font-mono-num font-bold text-white">{fh.curr_pct.toFixed(2)}%</td>
                            <td className={`py-1.5 pl-2 text-right font-mono-num font-bold ${fh.chg > 0 ? 'text-emerald-300' : fh.chg < 0 ? 'text-rose-300' : 'text-slate-400'}`}>
                              {fmtPct(fh.chg)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* SUB-TAB NAVIGATION */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex flex-wrap gap-1 rounded-xl border border-slate-800 bg-slate-900/70 p-1 text-xs font-bold">
          {([
            ['fresh', `Fresh Entries (NEW) (${data?.fresh_entry_stocks_count ?? 0})`, Sparkles],
            ['fii', `Reputable FIIs & Shell Guard (${data?.fii_marquee_count ?? 0} Marquee${(data?.fii_shell_risk_count ?? 0) > 0 ? ` · ${data?.fii_shell_risk_count} Shell` : ''})`, Globe],
            ['amc', `By Fund House (${data?.amc_count ?? 0} AMCs)`, Building2],
            ['portfolio', `My Portfolio MFs (${(data?.portfolio_buying.length ?? 0) + (data?.portfolio_selling.length ?? 0)})`, TrendingUp],
            ['flows', 'Top Accumulations, Exits & Monthly News', TrendingDown],
          ] as const).map(([id, label, Icon]) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
                tab === id
                  ? 'border border-amber-400/50 bg-amber-500/20 text-amber-100'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="h-3.5 w-3.5" /> {label}
            </button>
          ))}
        </div>
      </div>

      {/* TAB 1: FRESH MF ENTRIES (NEW POSITIONS) */}
      {tab === 'fresh' && data && (
        <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-extrabold text-white">Stocks Where Mutual Funds Just Made a Brand-New Entry (&gt;1% Stake)</h3>
              <p className="mt-0.5 text-xs text-slate-400">
                Initiating a new &gt;1% position signals fresh institutional conviction. Filter out Arbitrage/ETF flows to focus on Active Equity fund managers.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 font-semibold text-emerald-200">
                <input
                  type="checkbox"
                  checked={activeOnly}
                  onChange={(e) => setActiveOnly(e.target.checked)}
                  className="accent-emerald-500"
                />
                Active Equity Funds Only
              </label>
              <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
                {([
                  ['all', 'All'],
                  ['fresh_ideas', 'Not Owned (Ideas)'],
                  ['owned', 'In My Portfolio'],
                ] as const).map(([k, lbl]) => (
                  <button
                    key={k}
                    onClick={() => setOwnershipFilter(k)}
                    className={`rounded-md px-2.5 py-1 ${ownershipFilter === k ? 'bg-amber-500/20 text-amber-200' : 'text-slate-400 hover:text-slate-200'}`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-2 pr-2">Stock</th>
                  <th className="py-2 px-2">Who Entered NEW (House + Stake)</th>
                  <th className="py-2 px-2 text-right">Total MF %</th>
                  <th className="py-2 px-2 text-right">QoQ Δ</th>
                  <th className="py-2 px-2">Artha Model</th>
                  <th className="py-2 pl-2 text-right">Schemes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {filteredFresh.map((s) => (
                  <tr key={s.symbol} className="hover:bg-slate-900/40">
                    <td className="py-2.5 pr-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button onClick={() => onSelectStock(s.symbol)} className="font-bold text-white hover:text-amber-300">
                          {s.symbol}
                        </button>
                        {s.owned && (
                          <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-200">
                            HELD
                          </span>
                        )}
                      </div>
                      <div className="text-[10px] text-slate-500">
                        {s.sector || 'NSE'} {s.price ? `· ₹${s.price}` : ''} {s.latest_quarter ? `· ${s.latest_quarter}` : ''}
                      </div>
                    </td>
                    <td className="py-2.5 px-2">
                      <div className="flex flex-wrap gap-1.5">
                        {s.new_entrants
                          .filter((e) => !activeOnly || e.is_active)
                          .map((e, i) => (
                            <span
                              key={`${e.amc}-${i}`}
                              title={e.scheme}
                              className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                                e.is_active
                                  ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
                                  : 'border-slate-700 bg-slate-800/80 text-slate-300'
                              }`}
                            >
                              <ArrowUpRight className="h-3 w-3" />
                              {e.amc} <span className="font-mono-num">{e.curr_pct.toFixed(2)}%</span>
                            </span>
                          ))}
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right font-mono-num font-bold text-white">{s.mf_total_pct.toFixed(2)}%</td>
                    <td className={`py-2.5 px-2 text-right font-mono-num font-bold ${s.mf_qoq_chg >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {fmtPct(s.mf_qoq_chg)}
                    </td>
                    <td className="py-2.5 px-2 text-[11px]">
                      {s.verdict ? (
                        <span className="rounded bg-slate-800 px-2 py-0.5 font-semibold text-slate-200">
                          {s.verdict} {s.omni_win_prob_pct ? `· ${s.omni_win_prob_pct}%` : ''}
                        </span>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>
                    <td className="py-2.5 pl-2 text-right">
                      <button
                        onClick={() => handleLookupStock(s.symbol)}
                        className="rounded-md border border-cyan-500/35 bg-cyan-500/10 px-2 py-1 text-[10px] font-bold text-cyan-200 hover:bg-cyan-500/20"
                      >
                        Drilldown
                      </button>
                    </td>
                  </tr>
                ))}
                {filteredFresh.length === 0 && (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-xs text-slate-500">
                      No matching fresh MF entries in current cache — click "Scan Portfolio + NIFTY 500" above to pull fresh SEBI disclosures.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 2: BY MUTUAL FUND HOUSE (REVERSE AMC EXPLORER) */}
      {tab === 'amc' && data && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-4">
            <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Select a Mutual Fund House to see what they bought NEW, increased, and exited
            </div>
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {data.amcs.map((a) => {
                const active = activeAmcObj?.amc === a.amc
                return (
                  <button
                    key={a.amc}
                    onClick={() => setSelectedAmc(a.amc)}
                    className={`rounded-lg border px-2.5 py-1.5 text-xs font-bold transition ${
                      active
                        ? 'border-amber-400 bg-amber-500/20 text-amber-100'
                        : 'border-slate-800 bg-slate-950/70 text-slate-300 hover:border-slate-600'
                    }`}
                  >
                    {a.amc}
                    {a.new_count > 0 && (
                      <span className="ml-1.5 rounded bg-emerald-500/25 px-1 py-0.5 font-mono-num text-[9px] text-emerald-200">
                        +{a.new_count} NEW
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
          </div>

          {activeAmcObj && (
            <div className="rounded-2xl border border-amber-500/30 bg-[#0C1324] p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                <div>
                  <h3 className="text-base font-black text-white">{activeAmcObj.amc}</h3>
                  <div className="mt-0.5 text-xs text-slate-400">
                    Holding &gt;1% in <span className="font-bold text-white">{activeAmcObj.stocks_held}</span> scanned stocks ·{' '}
                    <span className="text-cyan-300">{activeAmcObj.owned_overlap_count} overlap with your portfolio</span>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 font-mono-num text-[11px] font-bold">
                  <span className="rounded-lg bg-emerald-500/15 px-2.5 py-1 text-emerald-200">{activeAmcObj.new_count} New Entries</span>
                  <span className="rounded-lg bg-cyan-500/15 px-2.5 py-1 text-cyan-200">{activeAmcObj.increased_count} Added</span>
                  <span className="rounded-lg bg-amber-500/15 px-2.5 py-1 text-amber-200">{activeAmcObj.decreased_count} Trimmed</span>
                  <span className="rounded-lg bg-rose-500/15 px-2.5 py-1 text-rose-200">{activeAmcObj.exits_count} Full Exits</span>
                </div>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
                {/* Fresh Entries */}
                <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/10 p-3.5">
                  <div className="text-xs font-extrabold uppercase tracking-wider text-emerald-300">
                    Fresh Entries (NEW · {activeAmcObj.new_entries.length})
                  </div>
                  <div className="mt-2.5 space-y-2">
                    {activeAmcObj.new_entries.map((m) => (
                      <div key={m.symbol} className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-1.5">
                            <button onClick={() => onSelectStock(m.symbol)} className="text-xs font-black text-white hover:text-emerald-300">
                              {m.symbol}
                            </button>
                            {m.owned && <span className="rounded bg-indigo-500/20 px-1 py-0.5 text-[9px] font-bold text-indigo-200">HELD</span>}
                            {!m.is_active_equity && <span className="rounded bg-slate-800 px-1 py-0.5 text-[9px] text-slate-400">Arb/ETF</span>}
                          </div>
                          <span className="font-mono-num text-xs font-black text-emerald-300">NEW {m.curr_pct.toFixed(2)}%</span>
                        </div>
                        <div className="mt-0.5 truncate text-[10px] text-slate-400" title={m.top_scheme}>{m.top_scheme}</div>
                        {m.verdict && <div className="mt-1 text-[10px] text-cyan-300">Artha: {m.verdict}</div>}
                      </div>
                    ))}
                    {activeAmcObj.new_entries.length === 0 && (
                      <div className="py-4 text-center text-xs text-slate-500">No new &gt;1% entries in indexed stocks.</div>
                    )}
                  </div>
                </div>

                {/* Increased Stakes */}
                <div className="rounded-xl border border-cyan-500/25 bg-slate-950/50 p-3.5">
                  <div className="text-xs font-extrabold uppercase tracking-wider text-cyan-300">
                    Increased Stakes (+QoQ · {activeAmcObj.increased.length})
                  </div>
                  <div className="mt-2.5 space-y-2">
                    {activeAmcObj.increased.slice(0, 10).map((m) => (
                      <div key={m.symbol} className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-1.5">
                            <button onClick={() => onSelectStock(m.symbol)} className="text-xs font-black text-white hover:text-cyan-300">
                              {m.symbol}
                            </button>
                            {m.owned && <span className="rounded bg-indigo-500/20 px-1 py-0.5 text-[9px] font-bold text-indigo-200">HELD</span>}
                          </div>
                          <span className="font-mono-num text-xs font-bold text-emerald-300">
                            {m.prev_pct.toFixed(2)}% → {m.curr_pct.toFixed(2)}% ({fmtPct(m.chg)})
                          </span>
                        </div>
                        <div className="mt-0.5 text-[10px] text-slate-500">{m.sector || 'NSE'} {m.verdict ? `· ${m.verdict}` : ''}</div>
                      </div>
                    ))}
                    {activeAmcObj.increased.length === 0 && (
                      <div className="py-4 text-center text-xs text-slate-500">No stake hikes logged.</div>
                    )}
                  </div>
                </div>

                {/* Exits & Trims */}
                <div className="rounded-xl border border-rose-500/25 bg-rose-950/10 p-3.5">
                  <div className="text-xs font-extrabold uppercase tracking-wider text-rose-300">
                    Full Exits &amp; Trims ({activeAmcObj.exits.length + activeAmcObj.decreased.length})
                  </div>
                  <div className="mt-2.5 space-y-2">
                    {[...activeAmcObj.exits.map((m) => ({ ...m, _exit: true })), ...activeAmcObj.decreased.slice(0, 8).map((m) => ({ ...m, _exit: false }))].map((m) => (
                      <div key={`${m.symbol}-${m._exit}`} className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-1.5">
                            <button onClick={() => onSelectStock(m.symbol)} className="text-xs font-black text-white hover:text-rose-300">
                              {m.symbol}
                            </button>
                            {m.owned && <span className="rounded bg-rose-500/25 px-1 py-0.5 text-[9px] font-bold text-rose-200">YOU HOLD</span>}
                          </div>
                          <span className="font-mono-num text-xs font-bold text-rose-300">
                            {m._exit ? `EXITED (${m.prev_pct.toFixed(2)}%)` : `${m.prev_pct.toFixed(2)}% → ${m.curr_pct.toFixed(2)}%`}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[10px] text-slate-500">{m.sector || 'NSE'} {m.verdict ? `· ${m.verdict}` : ''}</div>
                      </div>
                    ))}
                    {activeAmcObj.exits.length + activeAmcObj.decreased.length === 0 && (
                      <div className="py-4 text-center text-xs text-slate-500">No exits or trims logged.</div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: MY PORTFOLIO MF PULSE */}
      {tab === 'portfolio' && data && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="rounded-2xl border border-emerald-500/30 bg-[#0C1324] p-5">
            <h3 className="flex items-center gap-2 text-sm font-extrabold text-emerald-200">
              <TrendingUp className="h-4 w-4 text-emerald-400" /> MFs Entering / Adding to Your Holdings ({data.portfolio_buying.length})
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">Institutional tailwinds inside your existing Zerodha portfolio.</p>
            <div className="mt-3 space-y-2.5">
              {data.portfolio_buying.map((s) => (
                <div key={s.symbol} className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <button onClick={() => onSelectStock(s.symbol)} className="text-xs font-black text-white hover:text-emerald-300">{s.symbol}</button>
                      <span className="font-mono-num text-[10px] text-slate-400">MF {s.mf_total_pct.toFixed(2)}%</span>
                      {s.fresh_entry_count > 0 && (
                        <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 text-[9px] font-black text-emerald-200">
                          {s.fresh_entry_count} NEW
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono-num text-xs font-black text-emerald-300">{fmtPct(s.mf_qoq_chg)} QoQ</span>
                      <button onClick={() => handleLookupStock(s.symbol)} className="text-[10px] font-bold text-cyan-300 hover:underline">Schemes</button>
                    </div>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {s.top_buyers.map((b, i) => (
                      <span key={`${b.amc}-${i}`} className="rounded bg-emerald-500/10 px-1.5 py-0.5 font-mono-num text-[10px] text-emerald-200">
                        {b.amc} {b.is_new ? `NEW ${b.curr_pct}%` : fmtPct(b.chg)}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
              {data.portfolio_buying.length === 0 && (
                <div className="py-6 text-center text-xs text-slate-500">Click "Scan Portfolio + NIFTY 500" above to populate all 85 holdings.</div>
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-rose-500/30 bg-[#0C1324] p-5">
            <h3 className="flex items-center gap-2 text-sm font-extrabold text-rose-200">
              <TrendingDown className="h-4 w-4 text-rose-400" /> MFs Trimming / Exiting Your Holdings ({data.portfolio_selling.length})
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">Early warning when Mutual Funds are quietly reducing positions you own.</p>
            <div className="mt-3 space-y-2.5">
              {data.portfolio_selling.map((s) => (
                <div key={s.symbol} className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <button onClick={() => onSelectStock(s.symbol)} className="text-xs font-black text-white hover:text-rose-300">{s.symbol}</button>
                      <span className="font-mono-num text-[10px] text-slate-400">MF {s.mf_total_pct.toFixed(2)}%</span>
                      {s.exit_count > 0 && (
                        <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[9px] font-black text-rose-200">
                          {s.exit_count} EXIT
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono-num text-xs font-black text-rose-300">{fmtPct(s.mf_qoq_chg)} QoQ</span>
                      <button onClick={() => handleLookupStock(s.symbol)} className="text-[10px] font-bold text-cyan-300 hover:underline">Schemes</button>
                    </div>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {s.top_sellers.map((b, i) => (
                      <span key={`${b.amc}-${i}`} className="rounded bg-rose-500/10 px-1.5 py-0.5 font-mono-num text-[10px] text-rose-200">
                        {b.amc} {b.is_exit ? `EXITED (${b.prev_pct}%)` : fmtPct(b.chg)}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
              {data.portfolio_selling.length === 0 && (
                <div className="py-6 text-center text-xs text-slate-500">No net MF selling detected in scanned holdings.</div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: TOP ACCUMULATIONS, EXITS & MONTHLY NEWS */}
      {tab === 'flows' && data && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <div className="rounded-2xl border border-emerald-500/25 bg-[#0C1324] p-5">
              <h3 className="flex items-center gap-2 text-sm font-extrabold text-emerald-200">
                <ArrowUpRight className="h-4 w-4 text-emerald-400" /> Biggest QoQ MF Accumulations
              </h3>
              <div className="mt-3 space-y-2">
                {data.top_accumulations.slice(0, 12).map((s) => (
                  <div key={s.symbol} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs">
                    <div>
                      <button onClick={() => onSelectStock(s.symbol)} className="font-bold text-white hover:text-emerald-300">{s.symbol}</button>
                      {s.owned && <span className="ml-1.5 rounded bg-indigo-500/20 px-1 py-0.5 text-[9px] font-bold text-indigo-200">HELD</span>}
                      <span className="ml-2 text-[10px] text-slate-500">{s.buying_count} buying · {s.selling_count} selling</span>
                    </div>
                    <div className="flex items-center gap-2 font-mono-num">
                      <span className="text-slate-400">{s.mf_total_pct.toFixed(1)}%</span>
                      <span className="font-black text-emerald-300">{fmtPct(s.mf_qoq_chg)}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-rose-500/25 bg-[#0C1324] p-5">
              <h3 className="flex items-center gap-2 text-sm font-extrabold text-rose-200">
                <ArrowDownRight className="h-4 w-4 text-rose-400" /> Biggest QoQ MF Exits &amp; Trimming
              </h3>
              <div className="mt-3 space-y-2">
                {data.top_exits.slice(0, 12).map((s) => (
                  <div key={s.symbol} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs">
                    <div>
                      <button onClick={() => onSelectStock(s.symbol)} className="font-bold text-white hover:text-rose-300">{s.symbol}</button>
                      {s.owned && <span className="ml-1.5 rounded bg-rose-500/20 px-1 py-0.5 text-[9px] font-bold text-rose-200">YOU HOLD</span>}
                      <span className="ml-2 text-[10px] text-slate-500">{s.exit_count} exits · {s.selling_count} selling</span>
                    </div>
                    <div className="flex items-center gap-2 font-mono-num">
                      <span className="text-slate-400">{s.mf_total_pct.toFixed(1)}%</span>
                      <span className="font-black text-rose-300">{fmtPct(s.mf_qoq_chg)}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {data.monthly_news.length > 0 && (
            <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
              <h3 className="text-sm font-extrabold text-white">Latest Monthly Mutual Fund Buying &amp; Selling News</h3>
              <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-2">
                {data.monthly_news.map((n, i) => (
                  <a
                    key={`${n.title}-${i}`}
                    href={n.url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-start justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs text-slate-200 hover:border-amber-500/40 hover:text-amber-100"
                  >
                    <div>
                      <div className="font-semibold">{n.title}</div>
                      <div className="mt-1 text-[10px] text-slate-500">{n.source} · {n.date}</div>
                    </div>
                    <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                  </a>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB: REPUTABLE FIIs & SHELL-FPI DETECTOR */}
      {tab === 'fii' && data && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-cyan-500/30 bg-[#0A1324] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="flex items-center gap-2 text-sm font-extrabold text-white">
                  <ShieldCheck className="h-4 w-4 text-cyan-300" />
                  Reputable FII Tracker &amp; Shell-FPI Detector
                </h3>
                <p className="mt-0.5 text-xs text-slate-400">
                  Filters out opaque Mauritius/Cayman shell FPIs &amp; P-Note/ODI desks — tracks only Sovereign Wealth Funds (GIC, Norges Bank, ADIA, CPPIB) and Tier-1 Global Long-Only FIIs (Capital Group, Fidelity, T. Rowe Price, First Sentier, Amansa, Nalanda).
                </p>
              </div>
              <div className="flex flex-wrap gap-2 font-mono-num text-[11px]">
                <span className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 text-cyan-200">
                  FII Audited: {data.fii_indexed_count ?? 0} stocks
                </span>
                <span className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-emerald-200">
                  Marquee Grade: {data.fii_marquee_count ?? 0}
                </span>
                <span className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-rose-200">
                  Shell-Risk Flagged: {data.fii_shell_risk_count ?? 0}
                </span>
              </div>
            </div>

            {(data.fii_indexed_count ?? 0) === 0 && (
              <div className="mt-3 rounded-xl border border-amber-500/30 bg-amber-950/20 p-3 text-xs text-amber-200">
                Click <strong>Scan All Portfolio + N500</strong> above (or look up any stock symbol in the search box) to populate live SEBI FII entity classifications.
              </div>
            )}
          </div>

          {/* Shell-FPI Red-Flag Warnings */}
          {(data.fii_shell_warnings?.length ?? 0) > 0 && (
            <div className="rounded-2xl border border-rose-500/35 bg-rose-950/15 p-5">
              <h4 className="flex items-center gap-2 text-sm font-extrabold text-rose-200">
                <ShieldAlert className="h-4 w-4 text-rose-400" />
                Shell-FPI / Unverified Offshore Warnings ({data.fii_shell_warnings?.length})
              </h4>
              <p className="mt-0.5 text-[11px] text-rose-200/75">
                High unverified offshore FPI holding with zero/minimal Tier-1 FII &amp; Domestic MF validation — automatically penalized in Unified Signal (AUS).
              </p>
              <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-2">
                {data.fii_shell_warnings?.map((s) => (
                  <div key={s.symbol} className="rounded-xl border border-rose-500/30 bg-slate-950/75 p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <button onClick={() => handleLookupStock(s.symbol)} className="font-black text-white hover:text-rose-300">
                          {s.symbol}
                        </button>
                        {s.owned && <span className="ml-1.5 rounded bg-rose-500/25 px-1.5 py-0.5 text-[9px] font-bold text-rose-200">YOU HOLD</span>}
                        <span className="ml-2 text-[10px] text-slate-400">{s.sector}</span>
                      </div>
                      <span className="font-mono-num text-[11px] font-bold text-rose-300">
                        Unverified {(s.unverified_fii_pct ?? 0).toFixed(1)}% · Tier-1 {(s.tier1_fii_pct ?? 0).toFixed(1)}%
                      </span>
                    </div>
                    <div className="mt-1 text-[11px] text-rose-200/80">{s.shell_risk_reason}</div>
                    {(s.unverified_fiis?.length ?? 0) > 0 && (
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {s.unverified_fiis?.map((u, idx) => (
                          <span key={idx} className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[10px] text-rose-200">
                            {u.house} ({u.curr_pct.toFixed(1)}%)
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Tier-1 Marquee FII Fresh Entries & Top Marquee Holdings */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
              <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
                <Sparkles className="h-4 w-4 text-emerald-400" />
                Tier-1 Marquee FII Fresh Entries ({data.fii_fresh_entries?.length ?? 0})
              </h4>
              <div className="mt-3 space-y-2">
                {(data.fii_fresh_entries?.length ?? 0) === 0 ? (
                  <div className="text-xs text-slate-500">No new Tier-1 FII ≥1% entries indexed yet — run a scan or lookup stocks above.</div>
                ) : (
                  data.fii_fresh_entries?.slice(0, 15).map((s) => (
                    <div key={s.symbol} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <button onClick={() => handleLookupStock(s.symbol)} className="font-black text-white hover:text-cyan-300">
                            {s.symbol}
                          </button>
                          {s.owned && <span className="ml-1.5 rounded bg-cyan-500/20 px-1.5 py-0.5 text-[9px] font-bold text-cyan-200">OWNED</span>}
                          <span className="ml-2 text-[10px] text-slate-400">{s.sector}</span>
                        </div>
                        <span className="font-mono-num text-[11px] font-bold text-emerald-300">
                          Tier-1 {(s.tier1_fii_pct ?? 0).toFixed(1)}% ({fmtPct(s.tier1_fii_qoq)})
                        </span>
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {s.top_tier1_fiis?.map((f, idx) => (
                          <span key={idx} className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                            f.is_new ? 'border border-emerald-400/40 bg-emerald-500/20 text-emerald-200' : 'bg-cyan-500/10 text-cyan-200'
                          }`}>
                            {f.is_new ? 'NEW: ' : ''}{f.house} ({f.curr_pct.toFixed(1)}%)
                          </span>
                        ))}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
              <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
                <ArrowUpRight className="h-4 w-4 text-cyan-400" />
                Top Marquee FII Conviction Stocks ({data.fii_marquee_accum?.length ?? 0})
              </h4>
              <div className="mt-3 space-y-2">
                {(data.fii_marquee_accum?.length ?? 0) === 0 ? (
                  <div className="text-xs text-slate-500">No Marquee FII stocks indexed yet.</div>
                ) : (
                  data.fii_marquee_accum?.slice(0, 15).map((s) => (
                    <div key={s.symbol} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <button onClick={() => handleLookupStock(s.symbol)} className="font-black text-white hover:text-cyan-300">
                            {s.symbol}
                          </button>
                          {s.owned && <span className="ml-1.5 rounded bg-cyan-500/20 px-1.5 py-0.5 text-[9px] font-bold text-cyan-200">OWNED</span>}
                          <span className="ml-2 text-[10px] text-slate-400">Active MF {s.active_mf_total_pct.toFixed(1)}%</span>
                        </div>
                        <span className={`font-mono-num text-[11px] font-bold ${(s.tier1_fii_qoq ?? 0) >= 0 ? 'text-emerald-300' : 'text-amber-300'}`}>
                          Tier-1 {(s.tier1_fii_pct ?? 0).toFixed(1)}% ({fmtPct(s.tier1_fii_qoq)})
                        </span>
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {s.top_tier1_fiis?.slice(0, 4).map((f, idx) => (
                          <span key={idx} className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-200">
                            {f.house} ({f.curr_pct.toFixed(1)}%)
                          </span>
                        ))}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Reverse Marquee FII House Explorer */}
          {(data.fii_houses?.length ?? 0) > 0 && (
            <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
              <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
                <Landmark className="h-4 w-4 text-cyan-300" />
                By Marquee FII / Sovereign Wealth Fund ({data.fii_houses?.length} Houses)
              </h4>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {data.fii_houses?.map((fh) => (
                  <button
                    key={fh.house}
                    onClick={() => setSelectedFiiHouse(fh.house)}
                    className={`rounded-lg border px-2.5 py-1 text-[11px] font-bold transition ${
                      selectedFiiHouse === fh.house
                        ? 'border-cyan-400 bg-cyan-500/20 text-cyan-100'
                        : 'border-slate-800 bg-slate-950/70 text-slate-300 hover:border-slate-600'
                    }`}
                  >
                    {fh.house} <span className="font-mono-num text-slate-400">({fh.stocks_held})</span>
                  </button>
                ))}
              </div>
              {(() => {
                const activeFii = data.fii_houses?.find((h) => h.house === selectedFiiHouse) || data.fii_houses?.[0]
                if (!activeFii) return null
                return (
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                          <th className="py-1.5 pr-2">Stock</th>
                          <th className="py-1.5 px-2">Exact Entity</th>
                          <th className="py-1.5 px-2 text-right">Prev %</th>
                          <th className="py-1.5 px-2 text-right">Curr %</th>
                          <th className="py-1.5 pl-2 text-right">QoQ Δ</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60">
                        {activeFii.holdings.map((m) => (
                          <tr key={`${activeFii.house}-${m.symbol}`}>
                            <td className="py-1.5 pr-2">
                              <button onClick={() => onSelectStock(m.symbol)} className="font-bold text-white hover:text-cyan-300">
                                {m.symbol}
                              </button>
                              {m.owned && <span className="ml-1.5 rounded bg-cyan-500/20 px-1 py-0.5 text-[9px] font-bold text-cyan-200">OWNED</span>}
                            </td>
                            <td className="py-1.5 px-2 text-slate-300">{m.entity_name}</td>
                            <td className="py-1.5 px-2 text-right font-mono-num text-slate-400">{m.prev_pct.toFixed(2)}%</td>
                            <td className="py-1.5 px-2 text-right font-mono-num font-bold text-white">{m.curr_pct.toFixed(2)}%</td>
                            <td className={`py-1.5 pl-2 text-right font-mono-num font-bold ${m.chg > 0 ? 'text-emerald-300' : m.chg < 0 ? 'text-rose-300' : 'text-slate-400'}`}>
                              {m.is_new ? 'NEW ' : ''}{fmtPct(m.chg)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )
              })()}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
