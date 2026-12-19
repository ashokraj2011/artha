import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { BarChart3, Flame, RefreshCw, Table2, TrendingUp } from 'lucide-react'
import { fetchIndustryRsTrend } from '../api'
import type { IndustryRsItem, IndustryRsTrendData } from '../types'

interface IndustryRsTrendPanelProps {
  onSelectStock?: (symbol: string) => void
}

type TimeRange = '1M' | '3M' | '6M' | '1Y'
type RankBucket = '1-10' | '11-20' | '21-30' | 'ALL'

const RANGE_POINTS: Record<TimeRange, number> = {
  '1M': 9,
  '3M': 24,
  '6M': 45,
  '1Y': 999,
}

function fmtShortDate(iso: string): string {
  const parts = iso.split('-')
  if (parts.length !== 3) return iso
  return `${Number(parts[1])}/${Number(parts[2])}`
}

function buildSmoothPath(pts: Array<{ x: number; y: number }>, minY: number, maxY: number): string {
  if (pts.length === 0) return ''
  if (pts.length === 1) return `M${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`
  const clampY = (val: number) => Math.max(minY, Math.min(maxY, val))
  let d = `M${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)]
    const p1 = pts[i]
    const p2 = pts[i + 1]
    const p3 = pts[Math.min(pts.length - 1, i + 2)]
    const tension = 0.22
    const cp1x = p1.x + (p2.x - p0.x) * tension
    const cp1y = clampY(p1.y + (p2.y - p0.y) * tension)
    const cp2x = p2.x - (p3.x - p1.x) * tension
    const cp2y = clampY(p2.y - (p3.y - p1.y) * tension)
    d += ` C${cp1x.toFixed(1)},${cp1y.toFixed(1)} ${cp2x.toFixed(1)},${cp2y.toFixed(1)} ${p2.x.toFixed(1)},${p2.y.toFixed(1)}`
  }
  return d
}

export function IndustryRsTrendPanel({ onSelectStock }: IndustryRsTrendPanelProps) {
  const [data, setData] = useState<IndustryRsTrendData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [viewMode, setViewMode] = useState<'chart' | 'table'>('chart')
  const [timeRange, setTimeRange] = useState<TimeRange>('6M')
  const [rankBucket, setRankBucket] = useState<RankBucket>('1-10')
  const [hiddenIds, setHiddenIds] = useState<Set<string>>(new Set())
  const [focusedId, setFocusedId] = useState<string | null>(null)
  const [selectedIndustryId, setSelectedIndustryId] = useState<string | null>(null)
  const [hoverIdx, setHoverIdx] = useState<number | null>(null)
  const svgRef = useRef<SVGSVGElement | null>(null)

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      const res = await fetchIndustryRsTrend(refresh)
      setData(res)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Industry RS Trend')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  // Industries belonging to the selected Rank Bucket
  const bucketIndustries = useMemo(() => {
    const all = data?.industries ?? []
    if (rankBucket === '1-10') return all.slice(0, 10)
    if (rankBucket === '11-20') return all.slice(10, 20)
    if (rankBucket === '21-30') return all.slice(20, 30)
    return all
  }, [data, rankBucket])

  const visibleIndustries = useMemo(
    () => bucketIndustries.filter((ind) => !hiddenIds.has(ind.id)),
    [bucketIndustries, hiddenIds]
  )

  // Slice dates & series by selected TimeRange
  const { datesSlice, offsetIdx } = useMemo(() => {
    const allDates = data?.dates ?? []
    const take = RANGE_POINTS[timeRange]
    const start = Math.max(0, allDates.length - take)
    return { datesSlice: allDates.slice(start), offsetIdx: start }
  }, [data?.dates, timeRange])

  const toggleHide = (id: string) => {
    setHiddenIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  // Chart layout & dynamic Y bounds
  const W = 1040
  const H = 370
  const pad = { l: 48, r: 22, t: 18, b: 36 }
  const plotW = W - pad.l - pad.r
  const plotH = H - pad.t - pad.b

  const { yMin, yMax, yTicks } = useMemo(() => {
    const vals: number[] = []
    visibleIndustries.forEach((ind) => {
      const sl = ind.series.slice(offsetIdx)
      sl.forEach((v) => vals.push(v))
    })
    if (vals.length === 0) return { yMin: 0, yMax: 100, yTicks: [0, 25, 50, 75, 100] }
    const rawMin = Math.min(...vals)
    const lo = Math.max(0, Math.floor((rawMin - 4) / 10) * 10)
    const hi = 100
    const step = hi - lo <= 40 ? 10 : 20
    const ticks: number[] = []
    for (let v = lo; v <= hi; v += step) ticks.push(v)
    if (ticks[ticks.length - 1] !== 100) ticks.push(100)
    return { yMin: lo, yMax: hi, yTicks: ticks }
  }, [visibleIndustries, offsetIdx])

  const xPos = useCallback(
    (idx: number) => {
      const denom = Math.max(1, datesSlice.length - 1)
      return pad.l + (idx / denom) * plotW
    },
    [datesSlice.length, plotW]
  )

  const yPos = useCallback(
    (val: number) => pad.t + (1 - (val - yMin) / Math.max(1, yMax - yMin)) * plotH,
    [yMin, yMax, plotH]
  )

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!svgRef.current || datesSlice.length < 2) return
    const rect = svgRef.current.getBoundingClientRect()
    const relX = ((e.clientX - rect.left) / rect.width) * W
    const clamped = Math.max(pad.l, Math.min(W - pad.r, relX))
    const frac = (clamped - pad.l) / plotW
    const idx = Math.round(frac * (datesSlice.length - 1))
    setHoverIdx(Math.max(0, Math.min(datesSlice.length - 1, idx)))
  }

  // Tooltip items sorted descending by RS Percentile on hovered date
  const tooltipRows = useMemo(() => {
    if (hoverIdx === null) return []
    return visibleIndustries
      .map((ind) => ({
        id: ind.id,
        name: ind.name,
        color: ind.color,
        val: ind.series[offsetIdx + hoverIdx] ?? ind.rs_now,
      }))
      .sort((a, b) => b.val - a.val)
  }, [hoverIdx, visibleIndustries, offsetIdx])

  const selectedIndustry: IndustryRsItem | null = useMemo(() => {
    if (!selectedIndustryId || !data) return null
    return data.industries.find((x) => x.id === selectedIndustryId) ?? null
  }, [selectedIndustryId, data])

  const titleLabel =
    rankBucket === '1-10'
      ? 'Top 10 Industries – RS Trend'
      : rankBucket === '11-20'
        ? 'Ranks 11–20 Industries – RS Trend'
        : rankBucket === '21-30'
          ? 'Ranks 21–30 Industries – RS Trend'
          : `All ${data?.industry_count ?? 30} Industries – RS Trend`

  const xLabelIndices = useMemo(() => {
    const n = datesSlice.length
    if (n <= 1) return [0]
    const maxLabels = 14
    const step = Math.max(1, Math.ceil(n / maxLabels))
    const out: number[] = []
    for (let i = 0; i < n; i += step) out.push(i)
    if (out[out.length - 1] !== n - 1) out.push(n - 1)
    return out
  }, [datesSlice.length])

  return (
    <section className="rounded-2xl border border-cyan-500/30 bg-gradient-to-br from-[#0A1324] via-[#0B1222] to-[#0D1020] p-4 sm:p-5 shadow-xl shadow-black/30">
      {/* HEADER + CONTROLS (WealthLab-inspired) */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-extrabold tracking-tight text-white">{titleLabel}</h2>
            {data && (
              <span className="rounded-full border border-cyan-400/40 bg-cyan-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-cyan-200">
                {data.industry_count} NSE Industries · {data.stocks_tracked} Stocks · As of {data.as_of}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs text-slate-400">
            Hover a legend item to focus it · click to show/hide · click any industry in Table or Rising Stars to inspect constituent stocks
          </p>
        </div>

        {/* Chart / Table Toggle + Refresh */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950 p-0.5 text-xs font-bold">
            <button
              onClick={() => setViewMode('chart')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
                viewMode === 'chart' ? 'bg-blue-600 text-white shadow' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <BarChart3 className="h-3.5 w-3.5" /> Chart
            </button>
            <button
              onClick={() => setViewMode('table')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
                viewMode === 'table' ? 'bg-blue-600 text-white shadow' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Table2 className="h-3.5 w-3.5" /> Table
            </button>
          </div>
          <button
            onClick={() => load(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-cyan-400/50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Computing...' : 'Refresh'}
          </button>
        </div>
      </div>

      {/* FILTER BAR: Timeframe (1M/3M/6M/1Y) + Ranks (1-10 / 11-20 / 21-30 / All) */}
      <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3 border-b border-slate-800/80 pb-3">
        {/* Rising Stars Strip */}
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="inline-flex items-center gap-1 font-bold text-amber-300">
            <Flame className="h-3.5 w-3.5" /> 1M RS Climbers:
          </span>
          {(data?.rising_stars ?? []).slice(0, 4).map((rs) => (
            <button
              key={rs.id}
              onClick={() => setSelectedIndustryId(selectedIndustryId === rs.id ? null : rs.id)}
              className={`rounded-full border px-2 py-0.5 font-mono-num text-[10px] font-bold transition ${
                selectedIndustryId === rs.id
                  ? 'border-amber-400 bg-amber-500/25 text-amber-100'
                  : 'border-emerald-500/35 bg-emerald-500/10 text-emerald-200 hover:border-emerald-400'
              }`}
            >
              {rs.name} #{rs.rank} ({rs.delta_1m >= 0 ? '+' : ''}{rs.delta_1m} pts)
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Timeframe selector */}
          <div className="inline-flex items-center rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-bold">
            {(['1M', '3M', '6M', '1Y'] as const).map((tf) => (
              <button
                key={tf}
                onClick={() => {
                  setTimeRange(tf)
                  setHoverIdx(null)
                }}
                className={`rounded-md px-2.5 py-1 transition ${
                  timeRange === tf ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {tf}
              </button>
            ))}
          </div>

          {/* Rank Bucket selector */}
          <div className="flex items-center gap-1.5 text-[11px]">
            <span className="font-semibold text-slate-400">Ranks:</span>
            <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 font-bold">
              {([
                ['1-10', '1–10'],
                ['11-20', '11–20'],
                ['21-30', '21–30'],
                ['ALL', 'All'],
              ] as const).map(([bk, lbl]) => (
                <button
                  key={bk}
                  onClick={() => {
                    setRankBucket(bk)
                    setHiddenIds(new Set())
                    setHoverIdx(null)
                  }}
                  className={`rounded-md px-2.5 py-1 transition ${
                    rankBucket === bk ? 'bg-blue-600 text-white' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* LOADING / ERROR */}
      {loading && !data && (
        <div className="flex h-[340px] flex-col items-center justify-center text-center">
          <TrendingUp className="h-8 w-8 animate-pulse text-cyan-400" />
          <div className="mt-2 text-sm font-bold text-white">Computing 1Y Relative Strength Percentiles across 30 Indian Industries...</div>
          <div className="mt-1 text-xs text-slate-400">Ranking ~220 NSE leaders vs NIFTY 50 across every trading week</div>
        </div>
      )}

      {error && !data && (
        <div className="my-4 rounded-xl border border-rose-500/35 bg-rose-950/20 p-4 text-center text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* CHART VIEW */}
      {data && viewMode === 'chart' && (
        <div className="mt-4">
          <div className="relative select-none rounded-xl border border-slate-800/80 bg-[#080E1B] p-2">
            <svg
              ref={svgRef}
              viewBox={`0 0 ${W} ${H}`}
              className="h-[340px] w-full sm:h-[380px]"
              onMouseMove={handleMouseMove}
              onMouseLeave={() => setHoverIdx(null)}
            >
              {/* Y-Axis Label */}
              <text
                x={14}
                y={pad.t + plotH / 2}
                transform={`rotate(-90, 14, ${pad.t + plotH / 2})`}
                textAnchor="middle"
                fontSize="11"
                fill="#94a3b8"
                fontWeight="600"
              >
                RS Percentile
              </text>

              {/* Horizontal Gridlines & Y Ticks */}
              {yTicks.map((t) => (
                <g key={t}>
                  <line
                    x1={pad.l}
                    x2={W - pad.r}
                    y1={yPos(t)}
                    y2={yPos(t)}
                    stroke={t === 80 ? '#334155' : '#162033'}
                    strokeDasharray={t === 80 ? '5 4' : '2 4'}
                    strokeWidth={t === 80 ? 1.2 : 1}
                  />
                  <text x={pad.l - 8} y={yPos(t) + 3.5} textAnchor="end" fontSize="10" fill="#64748b" fontFamily="monospace">
                    {t}
                  </text>
                </g>
              ))}

              {/* Vertical Hover Crosshair */}
              {hoverIdx !== null && (
                <line
                  x1={xPos(hoverIdx)}
                  x2={xPos(hoverIdx)}
                  y1={pad.t}
                  y2={H - pad.b}
                  stroke="#64748b"
                  strokeWidth="1"
                  strokeDasharray="3 3"
                />
              )}

              {/* Smooth Spline Lines for each visible industry */}
              {visibleIndustries.map((ind) => {
                const sl = ind.series.slice(offsetIdx)
                const pts = sl.map((v, i) => ({ x: xPos(i), y: yPos(v) }))
                const d = buildSmoothPath(pts, pad.t, H - pad.b)
                const isFocused = focusedId === ind.id
                const isDimmed = focusedId !== null && focusedId !== ind.id
                return (
                  <g key={ind.id}>
                    <path
                      d={d}
                      fill="none"
                      stroke={ind.color}
                      strokeWidth={isFocused ? 3.2 : rankBucket === 'ALL' ? 1.4 : 2.1}
                      opacity={isDimmed ? 0.14 : isFocused ? 1 : 0.92}
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      style={{ transition: 'opacity 140ms ease, stroke-width 140ms ease' }}
                    />
                    {hoverIdx !== null && pts[hoverIdx] && !isDimmed && (
                      <circle
                        cx={pts[hoverIdx].x}
                        cy={pts[hoverIdx].y}
                        r={isFocused ? 5.5 : 4}
                        fill={ind.color}
                        stroke="#080E1B"
                        strokeWidth="1.8"
                      />
                    )}
                  </g>
                )
              })}

              {/* X-Axis Dates */}
              {xLabelIndices.map((idx) => (
                <text
                  key={idx}
                  x={xPos(idx)}
                  y={H - 12}
                  textAnchor="middle"
                  fontSize="10"
                  fill="#64748b"
                  fontFamily="monospace"
                >
                  {fmtShortDate(datesSlice[idx] ?? '')}
                </text>
              ))}
            </svg>

            {/* FLOATING DATE TOOLTIP CARD (matches reference screenshot!) */}
            {hoverIdx !== null && tooltipRows.length > 0 && (
              <div
                className="pointer-events-none absolute top-4 z-20 w-64 rounded-xl border border-slate-700/90 bg-[#0E172A]/95 p-3 shadow-2xl shadow-black/60 backdrop-blur"
                style={{
                  left: hoverIdx > datesSlice.length * 0.58 ? '64px' : undefined,
                  right: hoverIdx <= datesSlice.length * 0.58 ? '32px' : undefined,
                }}
              >
                <div className="border-b border-slate-800 pb-1.5 font-mono-num text-xs font-black text-white">
                  {datesSlice[hoverIdx]}
                </div>
                <div className="mt-1.5 max-h-64 space-y-1 overflow-y-auto">
                  {tooltipRows.slice(0, 12).map((row) => (
                    <div key={row.id} className="flex items-center justify-between gap-2 text-[11px]">
                      <div className="flex min-w-0 items-center gap-1.5">
                        <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: row.color }} />
                        <span className="truncate font-semibold text-slate-200">{row.name}</span>
                      </div>
                      <span className="font-mono-num font-black text-white">{row.val.toFixed(1)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* INTERACTIVE LEGEND ROW (Hover to Focus · Click to Hide/Show) */}
          <div className="mt-3 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 px-2">
            {bucketIndustries.map((ind) => {
              const hidden = hiddenIds.has(ind.id)
              const focused = focusedId === ind.id
              return (
                <button
                  key={ind.id}
                  onMouseEnter={() => !hidden && setFocusedId(ind.id)}
                  onMouseLeave={() => setFocusedId(null)}
                  onClick={() => toggleHide(ind.id)}
                  onDoubleClick={() => setSelectedIndustryId(ind.id)}
                  className={`inline-flex items-center gap-1.5 rounded-md px-1.5 py-0.5 text-[11px] font-bold tracking-wide transition ${
                    hidden
                      ? 'text-slate-600 line-through opacity-50'
                      : focused
                        ? 'bg-slate-800/90 text-white ring-1 ring-slate-600'
                        : 'text-slate-300 hover:text-white'
                  }`}
                >
                  <span className="h-0.5 w-3.5 rounded-full" style={{ background: ind.color }} />
                  <span style={{ color: hidden ? undefined : ind.color }}>{ind.name}</span>
                  <span className="font-mono-num text-[10px] text-slate-400">{ind.rs_now.toFixed(0)}</span>
                </button>
              )
            })}
            {hiddenIds.size > 0 && (
              <button
                onClick={() => setHiddenIds(new Set())}
                className="rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 text-[10px] font-semibold text-cyan-300"
              >
                Show All
              </button>
            )}
          </div>
        </div>
      )}

      {/* TABLE VIEW */}
      {data && viewMode === 'table' && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-2">Rank</th>
                <th className="py-2 px-2">Industry</th>
                <th className="py-2 px-2 text-right">RS %ile</th>
                <th className="py-2 px-2 text-right">1M Δ</th>
                <th className="py-2 px-2 text-right">3M Δ</th>
                <th className="py-2 px-2 text-right">3M Ret</th>
                <th className="py-2 px-2 text-right">1Y Ret</th>
                <th className="py-2 px-2">Top Leaders (Click for Chart)</th>
                <th className="py-2 pl-2 text-right">Held</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {bucketIndustries.map((ind) => (
                <tr
                  key={ind.id}
                  onClick={() => setSelectedIndustryId(selectedIndustryId === ind.id ? null : ind.id)}
                  className="cursor-pointer hover:bg-slate-900/50"
                >
                  <td className="py-2 pr-2 font-mono-num font-black text-slate-400">#{ind.rank}</td>
                  <td className="py-2 px-2">
                    <span className="inline-flex items-center gap-2 font-bold text-white">
                      <span className="h-2.5 w-2.5 rounded-full" style={{ background: ind.color }} />
                      {ind.name}
                    </span>
                  </td>
                  <td className="py-2 px-2 text-right font-mono-num font-black text-emerald-300">{ind.rs_now.toFixed(1)}</td>
                  <td className={`py-2 px-2 text-right font-mono-num font-bold ${ind.delta_1m >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                    {ind.delta_1m >= 0 ? '+' : ''}{ind.delta_1m.toFixed(1)}
                  </td>
                  <td className={`py-2 px-2 text-right font-mono-num ${ind.delta_3m >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                    {ind.delta_3m >= 0 ? '+' : ''}{ind.delta_3m.toFixed(1)}
                  </td>
                  <td className={`py-2 px-2 text-right font-mono-num ${ind.ret_3m_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                    {ind.ret_3m_pct >= 0 ? '+' : ''}{ind.ret_3m_pct.toFixed(1)}%
                  </td>
                  <td className={`py-2 px-2 text-right font-mono-num ${ind.ret_1y_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                    {ind.ret_1y_pct >= 0 ? '+' : ''}{ind.ret_1y_pct.toFixed(1)}%
                  </td>
                  <td className="py-2 px-2" onClick={(e) => e.stopPropagation()}>
                    <div className="flex flex-wrap gap-1">
                      {ind.stocks.slice(0, 4).map((st) => (
                        <button
                          key={st.symbol}
                          onClick={() => onSelectStock?.(st.symbol)}
                          className={`rounded border px-1.5 py-0.5 font-mono-num text-[10px] font-semibold transition ${
                            st.owned
                              ? 'border-indigo-400/50 bg-indigo-500/20 text-indigo-100 hover:border-indigo-300'
                              : 'border-slate-700 bg-slate-900 text-slate-300 hover:border-cyan-400 hover:text-white'
                          }`}
                        >
                          {st.symbol} {st.ret_3m_pct >= 0 ? '+' : ''}{st.ret_3m_pct}%
                        </button>
                      ))}
                    </div>
                  </td>
                  <td className="py-2 pl-2 text-right font-mono-num text-indigo-300">
                    {ind.owned_count > 0 ? `${ind.owned_count}/${ind.stock_count}` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* CONSTITUENT STOCKS INSPECTOR TRAY (Opens when clicking any Rising Star or Table Row) */}
      {selectedIndustry && (
        <div className="mt-4 rounded-xl border border-cyan-500/35 bg-slate-950/85 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="h-3 w-3 rounded-full" style={{ background: selectedIndustry.color }} />
              <span className="text-xs font-black text-white">
                #{selectedIndustry.rank} {selectedIndustry.name} · RS Percentile {selectedIndustry.rs_now.toFixed(1)}
              </span>
              <span className="font-mono-num text-[11px] text-slate-400">
                1M Δ {selectedIndustry.delta_1m >= 0 ? '+' : ''}{selectedIndustry.delta_1m} · 3M Ret {selectedIndustry.ret_3m_pct >= 0 ? '+' : ''}{selectedIndustry.ret_3m_pct}%
              </span>
            </div>
            <button onClick={() => setSelectedIndustryId(null)} className="text-[11px] text-slate-400 hover:text-white">
              Close
            </button>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
            {selectedIndustry.stocks.map((st) => (
              <button
                key={st.symbol}
                onClick={() => onSelectStock?.(st.symbol)}
                className={`rounded-lg border p-2.5 text-left transition ${
                  st.owned
                    ? 'border-indigo-500/45 bg-indigo-950/25 hover:border-indigo-400'
                    : 'border-slate-800 bg-slate-900/70 hover:border-cyan-500/50'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-black text-white">{st.symbol}</span>
                  {st.owned && <span className="rounded bg-indigo-500/30 px-1 py-0.5 text-[8px] font-bold text-indigo-200">HELD</span>}
                </div>
                <div className="mt-1 font-mono-num text-[11px] text-slate-300">₹{st.price}</div>
                <div className="mt-0.5 flex items-center justify-between font-mono-num text-[10px]">
                  <span className={st.ret_1m_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                    1M {st.ret_1m_pct >= 0 ? '+' : ''}{st.ret_1m_pct}%
                  </span>
                  <span className={st.ret_3m_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                    3M {st.ret_3m_pct >= 0 ? '+' : ''}{st.ret_3m_pct}%
                  </span>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}
