import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ArrowRight,
  Brain,
  Clock,
  Compass,
  ExternalLink,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
  Zap,
} from 'lucide-react'
import { fetchAtlasOverview, fetchLiveShocks, fetchStockXray, fetchWhyMoving } from '../api'
import type { AtlasNode, AtlasOverviewData, LiveShockItem, LiveShockRadarData, StockXrayData } from '../types'

interface ArthaAtlasPanelProps {
  onNavigateTab: (tab: string) => void
  onSelectStock: (symbol: string) => void
}

function fmtInr(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  const abs = Math.abs(v)
  const sign = v < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function fmtPct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`
}

function tone(v: number | null | undefined): string {
  if (v === null || v === undefined) return 'text-slate-400'
  return v >= 0 ? 'text-emerald-300' : 'text-rose-300'
}

const COL_META = [
  { col: 1, title: '1 · Market Senses', sub: 'Raw signals & physics', accent: 'text-sky-300 border-sky-500/30' },
  { col: 2, title: '2 · AI Fusion Brains', sub: 'ML ensembles & debate', accent: 'text-emerald-300 border-emerald-500/30' },
  { col: 3, title: '3 · Self-Learning & RL', sub: 'Trades & evolves daily', accent: 'text-yellow-300 border-yellow-500/30' },
  { col: 4, title: '4 · Your Decisions', sub: 'One daily action plan', accent: 'text-cyan-300 border-cyan-500/30' },
]

export function ArthaAtlasPanel({ onNavigateTab, onSelectStock }: ArthaAtlasPanelProps) {
  const [data, setData] = useState<AtlasOverviewData | null>(null)
  const [loading, setLoading] = useState(false)
  const [selectedNodeId, setSelectedNodeId] = useState<string>('cio_brain')

  // Universal Multi-Engine Stock X-Ray
  const [query, setQuery] = useState('')
  const [xray, setXray] = useState<StockXrayData | null>(null)
  const [loadingXray, setLoadingXray] = useState(false)

  // Live Shock & Catalyst Radar ("Why Is X Moving Today?")
  const [shocks, setShocks] = useState<LiveShockRadarData | null>(null)
  const [scanningShocks, setScanningShocks] = useState(false)
  const [whyQuery, setWhyQuery] = useState('')
  const [whyResult, setWhyResult] = useState<LiveShockItem | null>(null)
  const [loadingWhy, setLoadingWhy] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await fetchAtlasOverview()
      setData(res)
      if (res.live_shocks) setShocks(res.live_shocks)
    } finally {
      setLoading(false)
    }
  }, [])

  const runShockScan = useCallback(async (refresh = true) => {
    setScanningShocks(true)
    try {
      const res = await fetchLiveShocks(refresh)
      setShocks(res)
    } finally {
      setScanningShocks(false)
    }
  }, [])

  const runWhyMoving = useCallback(async (sym: string) => {
    const clean = sym.trim().toUpperCase()
    if (!clean) return
    setWhyQuery(clean)
    setLoadingWhy(true)
    try {
      setWhyResult(await fetchWhyMoving(clean))
    } finally {
      setLoadingWhy(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const runXray = useCallback(async (sym: string) => {
    const clean = sym.trim().toUpperCase()
    if (!clean) return
    setQuery(clean)
    setLoadingXray(true)
    try {
      setXray(await fetchStockXray(clean))
    } finally {
      setLoadingXray(false)
    }
  }, [])

  // Auto-load top holding X-Ray on first open so user sees how it works immediately
  useEffect(() => {
    if (data && !xray && data.quick_xray_symbols.length > 0) {
      runXray(data.quick_xray_symbols[0])
    }
  }, [data, xray, runXray])

  const nodeMap = useMemo(() => {
    const m: Record<string, AtlasNode> = {}
    ;(data?.nodes ?? []).forEach((n) => {
      m[n.id] = n
    })
    return m
  }, [data])

  const selectedNode = nodeMap[selectedNodeId] ?? data?.nodes[0] ?? null

  const connectedIds = useMemo(() => {
    const s = new Set<string>([selectedNodeId])
    ;(data?.edges ?? []).forEach((e) => {
      if (e.from === selectedNodeId) s.add(e.to)
      if (e.to === selectedNodeId) s.add(e.from)
    })
    return s
  }, [data, selectedNodeId])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-cyan-500/30 bg-[#0C1324] p-10 text-center">
        <Compass className="mx-auto h-8 w-8 animate-pulse text-cyan-400" />
        <div className="mt-3 text-sm font-bold text-white">Mapping all 12 Artha engines...</div>
      </div>
    )
  }

  if (!data) return null

  const h = data.hero

  return (
    <div className="space-y-6">
      {/* 1. THE 10-SECOND MORNING COMMAND BRIEFING */}
      <div className="relative overflow-hidden rounded-2xl border border-cyan-500/40 bg-gradient-to-br from-[#061A26] via-[#0B1325] to-[#130D24] p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-4xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/45 bg-cyan-500/15 px-3 py-0.5 text-[11px] font-extrabold uppercase tracking-wider text-cyan-200">
                <Compass className="h-3.5 w-3.5" /> Artha Atlas · One Place For Everything
              </span>
              <span className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-900/80 px-2.5 py-0.5 font-mono-num text-[11px] text-slate-300">
                <Clock className="h-3 w-3 text-cyan-300" /> {data.clock.ist_time} · {data.clock.label}
              </span>
              <span className="rounded-full border border-yellow-400/40 bg-yellow-500/15 px-2.5 py-0.5 font-mono-num text-[11px] font-bold text-yellow-200">
                {h.regime_label} {h.india_vix ? `· VIX ${h.india_vix}` : ''}
              </span>
            </div>

            <h1 className="mt-3 text-xl font-black tracking-tight text-white sm:text-2xl">{h.headline}</h1>
            <p className="mt-1 text-xs leading-relaxed text-slate-300 sm:text-sm">{h.stance_summary}</p>
          </div>

          <button
            onClick={load}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh Atlas
          </button>
        </div>

        {/* 3 Traffic-Light Action Pills */}
        <div className="mt-5 grid grid-cols-1 gap-3 md:grid-cols-3">
          <button
            onClick={() => onNavigateTab('committee')}
            className="group rounded-xl border border-rose-500/35 bg-rose-950/20 p-4 text-left transition hover:border-rose-400/60 hover:bg-rose-950/30"
          >
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-extrabold uppercase tracking-wider text-rose-300">1 · Clean Up &amp; Shrink Stocks</span>
              <ArrowRight className="h-3.5 w-3.5 text-rose-300 transition group-hover:translate-x-0.5" />
            </div>
            <div className="mt-1.5 font-mono-num text-lg font-black text-white">
              {h.exits_count} Exits/Trims <span className="text-xs font-semibold text-rose-200">· Frees {fmtInr(h.freed_capital_inr)}</span>
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {h.exits_preview.length ? h.exits_preview.join(' · ') : 'No urgent exits'} · Holdings {h.holdings_count} → target {h.target_holdings_count}
            </div>
          </button>

          <button
            onClick={() => onNavigateTab('committee')}
            className="group rounded-xl border border-emerald-500/35 bg-emerald-950/20 p-4 text-left transition hover:border-emerald-400/60 hover:bg-emerald-950/30"
          >
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-extrabold uppercase tracking-wider text-emerald-300">2 · Deploy / Consolidate</span>
              <ArrowRight className="h-3.5 w-3.5 text-emerald-300 transition group-hover:translate-x-0.5" />
            </div>
            <div className="mt-1.5 font-mono-num text-lg font-black text-white">
              {h.buys_count} Top Picks <span className="text-xs font-semibold text-emerald-200">· {h.stance}</span>
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              {h.buys_preview.length ? h.buys_preview.join(' · ') : 'Sit on cash today'} · IPS-filtered (no excluded sectors)
            </div>
          </button>

          <button
            onClick={() => onNavigateTab('paper')}
            className="group rounded-xl border border-yellow-500/35 bg-yellow-950/15 p-4 text-left transition hover:border-yellow-400/60 hover:bg-yellow-950/25"
          >
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-extrabold uppercase tracking-wider text-yellow-300">3 · Self-Learning Autopilot</span>
              <ArrowRight className="h-3.5 w-3.5 text-yellow-300 transition group-hover:translate-x-0.5" />
            </div>
            <div className="mt-1.5 font-mono-num text-lg font-black text-white">
              Gen {h.evolution_gen} · {h.evolution_loops} Loops <span className="text-xs font-semibold text-lime-300">· {h.auto_pilot ? 'ON' : 'OFF'}</span>
            </div>
            <div className="mt-1 text-[11px] text-slate-400">
              Next auto-evolve: {h.next_run} · Coach {h.behaviour_score ?? '—'}/100
            </div>
          </button>
        </div>

        {h.guardrails.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {h.guardrails.map((g) => (
              <span key={g} className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/25 bg-slate-950/75 px-2.5 py-1 text-[11px] text-amber-100">
                <ShieldAlert className="h-3 w-3 text-amber-400" /> {g}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* 1B. LIVE SHOCK & CATALYST RADAR (TAPE VS MODELS + "WHY IS IT MOVING?") */}
      <div className="rounded-2xl border border-rose-500/30 bg-gradient-to-br from-[#1C0B12] via-[#0D1324] to-[#0B1222] p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="flex items-center gap-2 text-base font-extrabold text-white">
                <ShieldAlert className="h-4 w-4 text-rose-400" /> Live Shock &amp; Catalyst Radar · Tape vs Models
              </h2>
              {shocks && (
                <>
                  <span className="rounded-full border border-rose-500/40 bg-rose-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-rose-200">
                    {shocks.veto_count} Buy Veto{shocks.veto_count === 1 ? '' : 'es'} · {shocks.down_shock_count} Down Shocks
                  </span>
                  <span className="rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-emerald-200">
                    {shocks.up_surge_count} Up Surges · {shocks.stocks_scanned} scanned
                  </span>
                </>
              )}
            </div>
            <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
              Catches live intraday crashes, volume spikes, and <span className="text-rose-300">Model-vs-Tape blind spots</span> (when models say Buy/Add More but breaking news hits today) — pulls live Indian news + sector peer divergence + AI catalyst verdict.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <form
              onSubmit={(e) => {
                e.preventDefault()
                runWhyMoving(whyQuery)
              }}
              className="flex items-center gap-1.5"
            >
              <input
                value={whyQuery}
                onChange={(e) => setWhyQuery(e.target.value.toUpperCase())}
                placeholder="Why is MAHABANK moving?"
                className="w-48 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-rose-400 focus:outline-none"
              />
              <button
                type="submit"
                disabled={loadingWhy || !whyQuery.trim()}
                className="rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-bold text-amber-200 hover:bg-amber-500/25 disabled:opacity-50"
              >
                {loadingWhy ? 'Checking...' : 'Why Moving?'}
              </button>
            </form>
            <button
              onClick={() => runShockScan(true)}
              disabled={scanningShocks}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-bold text-rose-200 hover:bg-rose-500/25 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${scanningShocks ? 'animate-spin' : ''}`} />
              {scanningShocks ? 'Scanning Tape & News...' : shocks ? 'Rescan Live Tape' : 'Scan Live Tape'}
            </button>
          </div>
        </div>

        {/* On-demand "Why Is X Moving Today?" Result */}
        {whyResult && (
          <div className="mt-3 rounded-xl border border-amber-500/35 bg-slate-950/85 p-4">
            {whyResult.found === false ? (
              <div className="text-xs text-rose-300">{whyResult.error || `No live data found for ${whyResult.symbol}.`}</div>
            ) : (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <button onClick={() => onSelectStock(whyResult.symbol)} className="text-sm font-black text-white hover:text-amber-300">
                      {whyResult.symbol}
                    </button>
                    <span className="text-xs text-slate-400">{whyResult.name}</span>
                    <span className={`font-mono-num text-sm font-black ${tone(whyResult.day_chg_pct)}`}>
                      ₹{whyResult.price} ({fmtPct(whyResult.day_chg_pct, 2)})
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono-num text-[10px] text-slate-200">
                      {whyResult.rvol}× vol · {whyResult.scope} ({fmtPct(whyResult.rel_vs_sector_pct, 1)} vs {whyResult.sector_bench_name})
                    </span>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                      whyResult.veto_buy
                        ? 'border-rose-500/50 bg-rose-500/20 text-rose-200'
                        : whyResult.direction === 'up'
                          ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
                          : 'border-amber-500/40 bg-amber-500/15 text-amber-200'
                    }`}>
                      {whyResult.category} · {whyResult.action_tag}
                    </span>
                  </div>
                  <button onClick={() => setWhyResult(null)} className="text-[11px] text-slate-500 hover:text-slate-300">
                    Dismiss
                  </button>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-200">{whyResult.headline_reason}</p>
                <p className="mt-1 text-[11px] text-cyan-200">
                  <span className="font-bold">Playbook:</span> {whyResult.playbook}
                  {whyResult.ma50 && ` · 50DMA ₹${whyResult.ma50} (${fmtPct(whyResult.vs_50dma_pct, 1)})`}
                  {whyResult.model_verdict && ` · Prior Model: ${whyResult.model_verdict}`}
                </p>
                {whyResult.headlines.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {whyResult.headlines.slice(0, 3).map((hl, i) => (
                      <a
                        key={`${hl.title}-${i}`}
                        href={hl.url || '#'}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-md border border-slate-800 bg-slate-900/80 px-2 py-1 text-[10px] text-slate-300 hover:border-cyan-500/40 hover:text-cyan-200"
                      >
                        <span className="font-bold text-slate-400">[{hl.source}]</span> {hl.title.slice(0, 75)}{hl.title.length > 75 ? '…' : ''}
                        <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                      </a>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Flagged Live Shocks Grid */}
        {shocks && shocks.shocks.length > 0 ? (
          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {shocks.shocks.slice(0, 6).map((s) => (
              <div
                key={s.symbol}
                className={`rounded-xl border p-3.5 ${
                  s.model_conflict || s.severity === 'critical'
                    ? 'border-rose-500/45 bg-rose-950/20'
                    : s.direction === 'up'
                      ? 'border-emerald-500/30 bg-emerald-950/15'
                      : 'border-amber-500/30 bg-slate-950/75'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button onClick={() => onSelectStock(s.symbol)} className="text-sm font-black text-white hover:text-cyan-300">
                        {s.symbol}
                      </button>
                      {s.owned && (
                        <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-200">
                          HELD {s.pnl_pct !== null ? fmtPct(s.pnl_pct, 0) : ''}
                        </span>
                      )}
                      {s.model_conflict && (
                        <span className="rounded border border-rose-400/60 bg-rose-500/25 px-1.5 py-0.5 text-[9px] font-black text-rose-100">
                          VETOES "{s.model_verdict}"
                        </span>
                      )}
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-400">
                      {s.scope} · {fmtPct(s.rel_vs_sector_pct, 1)} vs {s.sector_bench_name} · {s.rvol}× vol
                    </div>
                  </div>
                  <div className="text-right font-mono-num">
                    <div className={`text-sm font-black ${tone(s.day_chg_pct)}`}>{fmtPct(s.day_chg_pct, 2)}</div>
                    <div className="text-[10px] text-slate-400">₹{s.price}</div>
                  </div>
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <span className="rounded bg-slate-900 px-2 py-0.5 text-[10px] font-bold text-slate-200">{s.category}</span>
                  <span className={`rounded px-2 py-0.5 text-[10px] font-extrabold ${
                    s.veto_buy ? 'bg-rose-500/20 text-rose-200' : s.direction === 'up' ? 'bg-emerald-500/20 text-emerald-200' : 'bg-amber-500/20 text-amber-200'
                  }`}>
                    {s.action_tag}
                  </span>
                </div>
                <p className="mt-2 text-[11px] leading-relaxed text-slate-200">{s.headline_reason}</p>
                <p className="mt-1.5 text-[10px] text-cyan-200/90">{s.playbook}</p>
                {s.headlines.length > 0 && (
                  <div className="mt-2 border-t border-slate-800/70 pt-1.5">
                    <a
                      href={s.headlines[0].url || '#'}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[10px] text-slate-400 hover:text-cyan-300"
                    >
                      <span className="font-semibold text-slate-300">[{s.headlines[0].source}]</span>{' '}
                      {s.headlines[0].title.slice(0, 68)}{s.headlines[0].title.length > 68 ? '…' : ''}
                      <ExternalLink className="h-2.5 w-2.5 shrink-0" />
                    </a>
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="mt-3 rounded-xl border border-dashed border-slate-800 bg-slate-950/50 px-4 py-3 text-xs text-slate-400">
            {shocks
              ? `Scanned ${shocks.stocks_scanned} holdings & Buy picks — no abnormal tape shocks (>= 3% drop or model conflicts) right now.`
              : 'Click "Scan Live Tape" to check all your holdings & model Buy picks against live intraday prices, sector peers, and breaking Indian news.'}
          </div>
        )}
      </div>

      {/* 2. INTERACTIVE LIVING BRAIN MAP (4 LAYERS FLOWING LEFT -> RIGHT) */}
      <div className="rounded-2xl border border-slate-800 bg-[#0B1222] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-base font-extrabold text-white">
              <Brain className="h-4 w-4 text-cyan-400" /> Interactive Living Brain Map · How All 12 Artha Engines Connect
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Data flows left → right from raw market physics into AI fusion, daily RL self-learning, and your single Central Brain decision.{' '}
              <span className="text-cyan-300">Click any engine below</span> for a plain-English explanation + live reading.
            </p>
          </div>
          <span className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 text-[11px] text-slate-400">
            Highlighted path shows connected upstream &amp; downstream engines
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-4">
          {COL_META.map((cm) => {
            const colNodes = data.nodes.filter((n) => n.col === cm.col)
            return (
              <div key={cm.col} className="flex flex-col gap-2.5">
                <div className={`rounded-lg border bg-slate-950/80 px-3 py-2 ${cm.accent}`}>
                  <div className="text-xs font-extrabold">{cm.title}</div>
                  <div className="text-[10px] text-slate-400">{cm.sub}</div>
                </div>
                <div className="flex flex-1 flex-col gap-2.5">
                  {colNodes.map((n) => {
                    const isSelected = n.id === selectedNodeId
                    const isConnected = connectedIds.has(n.id)
                    return (
                      <button
                        key={n.id}
                        onClick={() => setSelectedNodeId(n.id)}
                        className={`rounded-xl border p-3 text-left transition ${
                          isSelected
                            ? 'border-cyan-400 bg-cyan-950/35 shadow-[0_0_20px_rgba(34,211,238,0.18)]'
                            : isConnected
                              ? 'border-slate-600/80 bg-slate-900/85 hover:border-slate-500'
                              : 'border-slate-800/70 bg-slate-950/50 opacity-60 hover:opacity-100'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: n.color }} />
                            <span className="text-xs font-bold text-white">{n.title}</span>
                          </div>
                          {n.status === 'hero' && (
                            <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-[9px] font-extrabold uppercase text-cyan-200">HUB</span>
                          )}
                        </div>
                        <div className="mt-1.5 flex items-center justify-between gap-2 font-mono-num text-[10px]">
                          <span className="truncate text-slate-400">{n.badge}</span>
                          <span className="shrink-0 font-bold text-slate-200">{n.metric}</span>
                        </div>
                      </button>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>

        {/* PLAIN-ENGLISH INSPECTOR DRAWER FOR CLICKED NODE */}
        {selectedNode && (
          <div className="mt-4 rounded-xl border border-cyan-500/35 bg-gradient-to-r from-[#091826] via-[#0E162B] to-[#0B1222] p-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="max-w-3xl space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="h-3 w-3 rounded-full" style={{ background: selectedNode.color }} />
                  <h3 className="text-sm font-extrabold text-white">{selectedNode.title}</h3>
                  <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] text-slate-300">
                    Layer: {selectedNode.layer}
                  </span>
                  <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-semibold text-cyan-200">
                    When to check: {selectedNode.when_to_check}
                  </span>
                </div>
                <p className="text-xs leading-relaxed text-slate-200">
                  <strong className="text-cyan-200">In plain English:</strong> {selectedNode.plain_english}
                </p>
                <p className="text-xs text-emerald-200">
                  <strong className="text-emerald-300">Live right now:</strong> {selectedNode.live_summary}
                </p>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
                  <span className="font-semibold text-slate-300">Feeds directly into →</span>
                  {selectedNode.feeds_into.map((t) => (
                    <span key={t} className="rounded-md border border-slate-700 bg-slate-900/90 px-2 py-0.5 text-[10px] text-slate-200">
                      {t}
                    </span>
                  ))}
                </div>
              </div>

              <button
                onClick={() => onNavigateTab(selectedNode.tab)}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-cyan-400/50 bg-cyan-500/20 px-4 py-2 text-xs font-bold text-cyan-100 transition hover:bg-cyan-500/30"
              >
                Open {selectedNode.title} <ExternalLink className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* 3. UNIVERSAL "ASK ALL 12 ENGINES ABOUT ONE STOCK" X-RAY */}
      <div className="rounded-2xl border border-slate-800 bg-[#0B1222] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-extrabold text-white">
              <Zap className="h-4 w-4 text-amber-400" /> Universal Stock X-Ray · Ask Every Engine About One Stock
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Type any ticker (or click a quick pill) to see Committee, Omni-ML, Fluid, SDE Price Equation, Global Echo, and CFA in one strip.
            </p>
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              runXray(query)
            }}
            className="flex items-center gap-2"
          >
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value.toUpperCase())}
                placeholder="e.g. WELCORP, KOTAKBANK"
                className="w-48 rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-2.5 font-mono-num text-xs text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={loadingXray}
              className="rounded-lg border border-amber-400/45 bg-amber-500/20 px-3 py-1.5 text-xs font-bold text-amber-200 hover:bg-amber-500/30 disabled:opacity-50"
            >
              {loadingXray ? 'Scanning...' : 'X-Ray'}
            </button>
          </form>
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {data.quick_xray_symbols.map((sym) => (
            <button
              key={sym}
              onClick={() => runXray(sym)}
              className={`rounded-lg border px-2.5 py-1 font-mono-num text-[11px] font-semibold transition ${
                xray?.symbol === sym
                  ? 'border-amber-400/60 bg-amber-500/20 text-amber-200'
                  : 'border-slate-800 bg-slate-950/70 text-slate-300 hover:border-slate-600'
              }`}
            >
              {sym}
            </button>
          ))}
        </div>

        {xray && (
          <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/75 p-4">
            {!xray.found ? (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-slate-400">{xray.message}</span>
                <button
                  onClick={() => onSelectStock(xray.symbol)}
                  className="rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1 text-xs font-semibold text-cyan-200"
                >
                  Open Live Chart for {xray.symbol} →
                </button>
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-base font-black text-white">{xray.symbol}</span>
                      <span className="text-xs text-slate-400">{xray.name}</span>
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">{xray.sector}</span>
                      {xray.holding?.owned && (
                        <span className="rounded bg-indigo-500/20 px-2 py-0.5 font-mono-num text-[10px] font-bold text-indigo-200">
                          HELD · {fmtInr(xray.holding.cur_val)} ({xray.holding.weight_pct}% · {fmtPct(xray.holding.pnl_pct)})
                        </span>
                      )}
                      {xray.policy_excluded && (
                        <span className="rounded border border-rose-500/40 bg-rose-950/40 px-2 py-0.5 text-[10px] font-bold text-rose-200">
                          IPS EXCLUDED
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono-num text-lg font-black text-white">₹{xray.price ?? '—'}</span>
                    <button
                      onClick={() => runWhyMoving(xray.symbol)}
                      disabled={loadingWhy}
                      className="inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-bold text-amber-200 hover:bg-amber-500/25 disabled:opacity-50"
                    >
                      <ShieldAlert className="h-3 w-3" /> {loadingWhy && whyQuery === xray.symbol ? 'Checking...' : 'Why Moving Today?'}
                    </button>
                    <button
                      onClick={() => onSelectStock(xray.symbol)}
                      className="inline-flex items-center gap-1 rounded-lg border border-cyan-500/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-bold text-cyan-200 hover:bg-cyan-500/25"
                    >
                      Open Full Chart <ExternalLink className="h-3 w-3" />
                    </button>
                  </div>
                </div>

                {xray.engines && (
                  <div className="mt-3 grid grid-cols-2 gap-2.5 md:grid-cols-3 xl:grid-cols-7">
                    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] uppercase text-amber-300">Committee</div>
                      <div className="mt-0.5 text-xs font-black text-white">
                        {xray.engines.committee.verdict}{' '}
                        {xray.engines.committee.composite !== null && <span className="font-mono-num text-amber-200">({xray.engines.committee.composite.toFixed(0)})</span>}
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-400">
                        Bull {xray.engines.committee.bull?.toFixed(0) ?? '—'} · Bear {xray.engines.committee.bear?.toFixed(0) ?? '—'} · CFA {xray.engines.committee.cfa?.toFixed(0) ?? '—'}
                      </div>
                    </div>

                    <div className="rounded-lg border border-rose-500/25 bg-rose-950/15 p-2.5">
                      <div className="text-[10px] uppercase text-rose-300">Volume 3D Band</div>
                      <div className={`mt-0.5 font-mono-num text-xs font-black ${tone(xray.engines.volume_3d?.pred_mid_pct)}`}>
                        {xray.engines.volume_3d?.pred_mid ? `₹${xray.engines.volume_3d.pred_mid} (${fmtPct(xray.engines.volume_3d.pred_mid_pct, 1)})` : '—'}
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-400">
                        {xray.engines.volume_3d?.pred_low ? `₹${xray.engines.volume_3d.pred_low}–₹${xray.engines.volume_3d.pred_high}` : '—'} · {xray.engines.volume_3d?.footprint ?? '—'}
                      </div>
                    </div>

                    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] uppercase text-emerald-300">Omni-ML</div>
                      <div className="mt-0.5 font-mono-num text-xs font-black text-white">
                        {xray.engines.omni_ml.win_prob_pct ?? '—'}% · {xray.engines.omni_ml.verdict ?? '—'}
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-400">
                        SL ₹{xray.engines.omni_ml.stop_loss ?? '—'} · Tgt ₹{xray.engines.omni_ml.target ?? '—'}
                      </div>
                    </div>

                    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] uppercase text-cyan-300">Fluid Flow</div>
                      <div className="mt-0.5 text-xs font-black text-white">{xray.engines.fluid.verdict ?? '—'}</div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-400">
                        Score {xray.engines.fluid.score?.toFixed(0) ?? '—'} · Pe {xray.engines.fluid.peclet?.toFixed(2) ?? '—'}
                      </div>
                    </div>

                    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] uppercase text-purple-300">Price SDE</div>
                      <div className="mt-0.5 font-mono-num text-xs font-black text-white">
                        P(+5%) {xray.engines.sde.p_up_pct ?? '—'}% · EV {fmtPct(xray.engines.sde.ev_pct, 2)}
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-400">
                        Vol {xray.engines.sde.vol_pct ?? '—'}% {xray.engines.sde.jump_risk ? '· Jump Risk' : '· Smooth'}
                      </div>
                    </div>

                    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] uppercase text-sky-300">Global Echo</div>
                      <div className={`mt-0.5 font-mono-num text-xs font-black ${tone(xray.engines.global_echo.pred_gap_pct)}`}>
                        Next Open {fmtPct(xray.engines.global_echo.pred_gap_pct, 2)}
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-400">
                        OOS Hit {xray.engines.global_echo.oos_hit_pct ?? '—'}%
                      </div>
                    </div>

                    <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] uppercase text-yellow-300">CFA Quality</div>
                      <div className="mt-0.5 font-mono-num text-xs font-black text-white">
                        Grade {xray.engines.cfa_fund.grade ?? '—'} · P/E {xray.engines.cfa_fund.pe ? xray.engines.cfa_fund.pe.toFixed(1) : '—'}
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-400">
                        ROE {xray.engines.cfa_fund.roe_pct ? `${xray.engines.cfa_fund.roe_pct.toFixed(0)}%` : '—'} · {xray.engines.lead_lag.active_echo.slice(0, 18)}
                      </div>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </div>

      {/* 4. YOUR 3-STEP DAILY PLAYBOOK (AUTO-HIGHLIGHTED BY LIVE IST TIME) */}
      <div className="rounded-2xl border border-slate-800 bg-[#0B1222] p-5">
        <h2 className="flex items-center gap-2 text-base font-extrabold text-white">
          <Sparkles className="h-4 w-4 text-emerald-400" /> The Only 3 Steps You Actually Need Every Day
        </h2>
        <p className="mt-0.5 text-xs text-slate-400">
          You never need to check all 20 tabs manually — the rest run in the background and feed these 3 moments.
        </p>
        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
          {data.routine.map((r, idx) => {
            const isNow = idx === data.clock.active_step
            return (
              <div
                key={r.step}
                className={`rounded-xl border p-4 ${
                  isNow
                    ? 'border-emerald-400/60 bg-emerald-950/20 shadow-[0_0_20px_rgba(16,185,129,0.12)]'
                    : 'border-slate-800 bg-slate-950/60'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono-num text-[10px] font-bold uppercase text-slate-400">{r.window}</span>
                  {isNow && (
                    <span className="rounded-full bg-emerald-500/25 px-2 py-0.5 text-[10px] font-extrabold text-emerald-200">YOU ARE HERE</span>
                  )}
                </div>
                <div className="mt-1 text-sm font-extrabold text-white">
                  Step {r.step}: {r.title}
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{r.summary}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {r.tabs.map((t) => (
                    <button
                      key={t.tab}
                      onClick={() => onNavigateTab(t.tab)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-slate-200 hover:border-cyan-400/50 hover:text-cyan-200"
                    >
                      {t.label} <ArrowRight className="h-3 w-3" />
                    </button>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
