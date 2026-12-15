import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
  HeartPulse,
  Orbit,
  Pause,
  Play,
  RefreshCw,
  Rows3,
} from 'lucide-react'
import { fetchLivingExchange } from '../api'
import type { LivingExchangeData, LivingOrganDay, LivingOrganMeta } from '../types'

interface LivingExchangePanelProps {
  onSelectStock: (symbol: string) => void
}

type LensMode = 'organism' | 'orbit' | 'ribbon'

const PHASE_COLOR: Record<string, { fill: string; stroke: string; badge: string }> = {
  Thriving: {
    fill: '#10b981',
    stroke: '#34d399',
    badge: 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200',
  },
  Awakening: {
    fill: '#06b6d4',
    stroke: '#22d3ee',
    badge: 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200',
  },
  Fatiguing: {
    fill: '#f59e0b',
    stroke: '#fbbf24',
    badge: 'border-amber-400/50 bg-amber-500/20 text-amber-200',
  },
  Draining: {
    fill: '#f43f5e',
    stroke: '#fb7185',
    badge: 'border-rose-400/50 bg-rose-500/20 text-rose-200',
  },
}

function fmtPct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return `${v >= 0 ? '+' : ''}${v.toFixed(digits)}%`
}

function fmtInr(v: number): string {
  const abs = Math.abs(v)
  if (abs >= 1e7) return `₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `₹${(abs / 1e5).toFixed(2)} L`
  return `₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function vitalityRgb(vit: number): string {
  if (vit >= 72) return '#10b981'
  if (vit >= 58) return '#34d399'
  if (vit >= 48) return '#38bdf8'
  if (vit >= 38) return '#f59e0b'
  return '#f43f5e'
}

export function LivingExchangePanel({ onSelectStock }: LivingExchangePanelProps) {
  const [data, setData] = useState<LivingExchangeData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [frameIdx, setFrameIdx] = useState<number>(0)
  const [playing, setPlaying] = useState<boolean>(false)
  const [speed, setSpeed] = useState<1 | 2 | 4>(2)
  const [lens, setLens] = useState<LensMode>('organism')
  const [showPortfolio, setShowPortfolio] = useState<boolean>(true)
  const [selectedOrganId, setSelectedOrganId] = useState<string>('NIFTYPHARMA')
  const timerRef = useRef<number | null>(null)

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      const res = await fetchLivingExchange(refresh)
      setData(res)
      setFrameIdx(Math.max(0, res.frames.length - 1))
      if (res.frames.length > 0) {
        const lastIn = res.frames[res.frames.length - 1].inflow[0]
        if (lastIn) setSelectedOrganId(lastIn)
      }
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Living Exchange')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  // Playback loop
  useEffect(() => {
    if (timerRef.current) window.clearInterval(timerRef.current)
    if (!playing || !data || data.frames.length < 2) return
    const ms = speed === 4 ? 55 : speed === 2 ? 115 : 220
    timerRef.current = window.setInterval(() => {
      setFrameIdx((prev) => {
        if (prev >= data.frames.length - 1) {
          setPlaying(false)
          return data.frames.length - 1
        }
        return prev + 1
      })
    }, ms)
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current)
    }
  }, [playing, speed, data])

  const handleTogglePlay = () => {
    if (!data) return
    if (!playing && frameIdx >= data.frames.length - 1) {
      setFrameIdx(0)
    }
    setPlaying((p) => !p)
  }

  const organMap = useMemo(() => {
    const m: Record<string, LivingOrganMeta> = {}
    ;(data?.organs ?? []).forEach((o) => {
      m[o.id] = o
    })
    return m
  }, [data])

  const niftySpark = useMemo(() => {
    if (!data || data.frames.length < 2) return ''
    const vals = data.frames.map((f) => f.heart.close)
    const mn = Math.min(...vals)
    const mx = Math.max(...vals)
    const span = Math.max(mx - mn, 1)
    return data.frames
      .map((f, i) => {
        const x = (i / (data.frames.length - 1)) * 1000
        const y = 34 - ((f.heart.close - mn) / span) * 28
        return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`
      })
      .join(' ')
  }, [data])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-emerald-500/30 bg-[#070E1A] p-12 text-center">
        <HeartPulse className="mx-auto h-9 w-9 animate-pulse text-emerald-400" />
        <div className="mt-3 text-sm font-bold text-white">Bringing the NSE Living Organism online...</div>
        <div className="mt-1 text-xs text-slate-400">Loading 1-year timeline across NIFTY 50, India VIX, and all sector organs</div>
      </div>
    )
  }

  if (error && !data) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-6 text-center">
        <AlertTriangle className="mx-auto h-6 w-6 text-rose-400" />
        <div className="mt-2 text-sm font-bold text-rose-200">{error}</div>
      </div>
    )
  }

  if (!data || data.frames.length === 0) return null

  const frame = data.frames[Math.min(frameIdx, data.frames.length - 1)]
  const heart = frame.heart
  const organs = data.organs
  const selectedOrgan = organMap[selectedOrganId] ?? organs[0]
  const selectedDay: LivingOrganDay | undefined = frame.organs[selectedOrgan.id]

  // Heart visual dynamics
  const heartColor =
    heart.regime === 'Stress / Contraction'
      ? '#f43f5e'
      : heart.regime === 'Thriving Expansion'
        ? '#10b981'
        : heart.regime === 'Steady Pulse'
          ? '#38bdf8'
          : '#f59e0b'
  const beatSec = Math.max(0.45, Math.min(1.4, 60 / Math.max(heart.bpm, 45)))

  // Compute polar coordinates for Organism view (W=860, H=500, center=430,250)
  const CX = 430
  const CY = 250
  const organCoords = (idx: number, o: LivingOrganMeta, fIdx: number) => {
    const f = data.frames[fIdx]
    const st = f?.organs[o.id]
    const angle = (idx / organs.length) * Math.PI * 2 - Math.PI / 2
    const vit = st?.vit ?? 50
    // High vitality pulls inward toward heart (145px), low vitality drifts outward (215px)
    const dist = 218 - ((vit - 10) / 88) * 76
    return {
      x: CX + Math.cos(angle) * dist,
      y: CY + Math.sin(angle) * dist,
      angle,
      dist,
      st,
    }
  }

  // Orbit view coordinate mapper (RS-Ratio on X: 90..110, RS-Momentum on Y: 90..110)
  const orbitXY = (rs: number, rm: number) => {
    const x = 60 + ((Math.max(89, Math.min(111, rs)) - 89) / 22) * 740
    const y = 450 - ((Math.max(89, Math.min(111, rm)) - 89) / 22) * 400
    return { x, y }
  }

  return (
    <div className="space-y-5">
      {/* TOP BAR: TITLE, LENS SWITCHER, HEART VITALS */}
      <div className="rounded-2xl border border-emerald-500/30 bg-gradient-to-br from-[#061816] via-[#0A1324] to-[#110C22] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/45 bg-emerald-500/15 px-3 py-0.5 text-[11px] font-extrabold uppercase tracking-wider text-emerald-200">
                <HeartPulse className="h-3.5 w-3.5" /> Living Exchange · Market Organism Timeline
              </span>
              <span className="rounded-full border border-slate-700 bg-slate-900/80 px-2.5 py-0.5 font-mono-num text-[11px] text-slate-300">
                {data.sessions} Sessions ({data.start_date} → {data.end_date})
              </span>
            </div>
            <p className="mt-1.5 max-w-3xl text-xs text-slate-400">
              Watch the entire NSE breathe and rotate over the past year: <strong className="text-white">NIFTY 50 is the Heart</strong>,{' '}
              <strong className="text-amber-300">India VIX is the Heartbeat ({heart.bpm} BPM)</strong>, and{' '}
              <strong className="text-emerald-300">Capital pulses from draining sectors into thriving sectors</strong>. Press{' '}
              <strong className="text-cyan-300">Play</strong> to watch a full year unfold.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950/90 p-1 text-xs font-semibold">
              {([
                ['organism', 'Organism', HeartPulse],
                ['orbit', 'Rotation Trails', Orbit],
                ['ribbon', 'Vitality Ribbon', Rows3],
              ] as const).map(([k, lbl, Icon]) => (
                <button
                  key={k}
                  onClick={() => setLens(k)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${
                    lens === k ? 'bg-emerald-500/20 text-emerald-200 border border-emerald-400/40' : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" /> {lbl}
                </button>
              ))}
            </div>

            <button
              onClick={() => setShowPortfolio((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                showPortfolio ? 'border-amber-400/50 bg-amber-500/15 text-amber-200' : 'border-slate-700 bg-slate-900 text-slate-400'
              }`}
            >
              {showPortfolio ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
              My Portfolio Halo
            </button>

            <button
              onClick={() => load(true)}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-300 hover:border-emerald-400/40 hover:text-emerald-200 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {/* LIVE DATE VITALS STRIP */}
        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-2.5">
            <div className="text-[10px] uppercase text-slate-400">Timeline Date</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-cyan-300">{frame.date}</div>
            <div className="text-[10px] text-slate-500">Day {frameIdx + 1} / {data.frames.length}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-2.5">
            <div className="text-[10px] uppercase text-slate-400">NIFTY 50 Heart</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-white">
              {heart.close.toLocaleString('en-IN')}{' '}
              <span className={`text-xs ${heart.r1 >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{fmtPct(heart.r1)}</span>
            </div>
            <div className="text-[10px] text-slate-500">20D {fmtPct(heart.r20)} · vs 50D {fmtPct(heart.vs50)}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-2.5">
            <div className="text-[10px] uppercase text-slate-400">Heartbeat (India VIX)</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-amber-200">
              {heart.bpm} BPM <span className="text-xs text-slate-400">· VIX {heart.vix}</span>
            </div>
            <div className="text-[10px] text-slate-500">{heart.regime}</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-2.5">
            <div className="text-[10px] uppercase text-slate-400">Organism Health</div>
            <div className="mt-0.5 font-mono-num text-sm font-black text-emerald-300">{heart.health} / 100</div>
            <div className="text-[10px] text-slate-500">{heart.breadth_thriving}/{organs.length} organs thriving</div>
          </div>
          <div className="rounded-xl border border-amber-500/30 bg-amber-950/15 p-2.5">
            <div className="text-[10px] uppercase text-amber-300">Your Portfolio Vitality</div>
            <div className={`mt-0.5 font-mono-num text-sm font-black ${heart.portfolio_vitality >= 55 ? 'text-emerald-300' : heart.portfolio_vitality >= 42 ? 'text-amber-200' : 'text-rose-300'}`}>
              {heart.portfolio_vitality} / 100
            </div>
            <div className="text-[10px] text-slate-400">Flow alignment of your holdings</div>
          </div>
          <div className="rounded-xl border border-slate-800 bg-slate-950/75 p-2.5">
            <div className="text-[10px] uppercase text-slate-400">Capital Flow Today</div>
            <div className="mt-0.5 truncate text-[11px] font-bold text-emerald-300">
              IN: {frame.inflow.map((id) => organMap[id]?.short_name).filter(Boolean).join(', ') || 'Balanced'}
            </div>
            <div className="truncate text-[10px] text-rose-300">
              OUT: {frame.outflow.map((id) => organMap[id]?.short_name).filter(Boolean).join(', ') || 'None'}
            </div>
          </div>
        </div>
      </div>

      {/* MAIN VISUALIZATION + ORGAN BIOPSY SIDEBAR */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* LEFT: LIVING CANVAS (8 cols) */}
        <div className="rounded-2xl border border-slate-800 bg-[#070D19] p-4 xl:col-span-8">
          {/* LENS 1: CIRCULATORY ORGANISM */}
          {lens === 'organism' && (
            <div className="relative">
              <svg viewBox="0 0 860 500" className="h-[440px] w-full select-none sm:h-[490px]">
                <defs>
                  <radialGradient id="heartGlow" cx="50%" cy="50%" r="50%">
                    <stop offset="0%" stopColor={heartColor} stopOpacity="0.45" />
                    <stop offset="60%" stopColor={heartColor} stopOpacity="0.10" />
                    <stop offset="100%" stopColor={heartColor} stopOpacity="0" />
                  </radialGradient>
                  <filter id="softGlow">
                    <feGaussianBlur stdDeviation="3.5" result="blur" />
                    <feMerge>
                      <feMergeNode in="blur" />
                      <feMergeNode in="SourceGraphic" />
                    </feMerge>
                  </filter>
                </defs>

                {/* Subtle orbital vitality rings */}
                <circle cx={CX} cy={CY} r={145} fill="none" stroke="#10b981" strokeOpacity="0.14" strokeDasharray="4 6" />
                <circle cx={CX} cy={CY} r={182} fill="none" stroke="#334155" strokeOpacity="0.28" strokeDasharray="3 5" />
                <circle cx={CX} cy={CY} r={218} fill="none" stroke="#f43f5e" strokeOpacity="0.14" strokeDasharray="4 6" />
                <text x={CX} y={CY - 149} textAnchor="middle" fontSize="9" fill="#34d399" opacity="0.6">INNER RING: THRIVING INFLOW</text>
                <text x={CX} y={CY - 222} textAnchor="middle" fontSize="9" fill="#fb7185" opacity="0.6">OUTER RING: DRAINING OUTFLOW</text>

                {/* Animated Capital Vessels + Flowing Blood-Flow Particles */}
                {organs.map((o, idx) => {
                  const pos = organCoords(idx, o, frameIdx)
                  const fl = pos.st?.fl ?? 0
                  const isInflow = fl > 0.35
                  const isOutflow = fl < -0.35
                  const strength = Math.min(1, Math.abs(fl) / 6.0)
                  // Curved vessel control point slightly offset perpendicular to radius
                  const mx = (CX + pos.x) / 2 + Math.cos(pos.angle + Math.PI / 2) * 24
                  const my = (CY + pos.y) / 2 + Math.sin(pos.angle + Math.PI / 2) * 24
                  const pathInToOrgan = `M ${CX} ${CY} Q ${mx.toFixed(1)} ${my.toFixed(1)} ${pos.x.toFixed(1)} ${pos.y.toFixed(1)}`
                  const pathOutToHeart = `M ${pos.x.toFixed(1)} ${pos.y.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)} ${CX} ${CY}`
                  const vesselColor = isInflow ? '#34d399' : isOutflow ? '#fb7185' : '#334155'
                  const dur = `${Math.max(1.1, 2.8 - strength * 1.4).toFixed(2)}s`

                  return (
                    <g key={`v-${o.id}`}>
                      <path
                        d={pathInToOrgan}
                        fill="none"
                        stroke={vesselColor}
                        strokeOpacity={isInflow || isOutflow ? 0.28 + strength * 0.45 : 0.16}
                        strokeWidth={isInflow || isOutflow ? 1.5 + strength * 3.0 : 1}
                      />
                      {(isInflow || isOutflow) && (
                        <>
                          <circle r={2.5 + strength * 2} fill={vesselColor} filter="url(#softGlow)">
                            <animateMotion dur={dur} repeatCount="indefinite" path={isInflow ? pathInToOrgan : pathOutToHeart} />
                          </circle>
                          {strength > 0.35 && (
                            <circle r={2 + strength * 1.5} fill={vesselColor} opacity="0.75">
                              <animateMotion dur={dur} begin={`${(parseFloat(dur) / 2).toFixed(2)}s`} repeatCount="indefinite" path={isInflow ? pathInToOrgan : pathOutToHeart} />
                            </circle>
                          )}
                        </>
                      )}
                    </g>
                  )
                })}

                {/* 8-Day Ghost Motion Trails */}
                {organs.map((o, idx) => {
                  const pts: string[] = []
                  for (let k = Math.max(0, frameIdx - 8); k <= frameIdx; k++) {
                    const p = organCoords(idx, o, k)
                    pts.push(`${p.x.toFixed(1)},${p.y.toFixed(1)}`)
                  }
                  if (pts.length < 2) return null
                  const st = frame.organs[o.id]
                  const col = PHASE_COLOR[st?.ph ?? 'Draining'].stroke
                  return <polyline key={`tr-${o.id}`} points={pts.join(' ')} fill="none" stroke={col} strokeWidth="2" strokeOpacity="0.35" strokeLinecap="round" />
                })}

                {/* Center Pulsing NIFTY 50 Heart */}
                <g>
                  <circle cx={CX} cy={CY} r={96} fill="url(#heartGlow)" />
                  <circle
                    cx={CX}
                    cy={CY}
                    r={62}
                    fill="none"
                    stroke={heartColor}
                    strokeWidth="2"
                    strokeOpacity="0.45"
                    style={{ transformOrigin: `${CX}px ${CY}px`, animation: `ping ${beatSec * 1.6}s cubic-bezier(0,0,0.2,1) infinite` }}
                  />
                  <circle cx={CX} cy={CY} r={58} fill="#091322" stroke={heartColor} strokeWidth="3" filter="url(#softGlow)" />
                  <text x={CX} y={CY - 16} textAnchor="middle" fontSize="10" fontWeight="800" fill="#94a3b8" letterSpacing="1.5">
                    NIFTY 50
                  </text>
                  <text x={CX} y={CY + 6} textAnchor="middle" fontSize="18" fontWeight="900" fill="#ffffff" className="font-mono-num">
                    {heart.close.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                  </text>
                  <text x={CX} y={CY + 24} textAnchor="middle" fontSize="11" fontWeight="800" fill={heart.r20 >= 0 ? '#34d399' : '#fb7185'} className="font-mono-num">
                    20D {fmtPct(heart.r20)}
                  </text>
                  <text x={CX} y={CY + 39} textAnchor="middle" fontSize="9" fontWeight="700" fill="#fde68a">
                    ♥ {heart.bpm} BPM · VIX {heart.vix}
                  </text>
                </g>

                {/* 10 Orbiting Sector Organs */}
                {organs.map((o, idx) => {
                  const pos = organCoords(idx, o, frameIdx)
                  const st = pos.st
                  if (!st) return null
                  const phCol = PHASE_COLOR[st.ph] ?? PHASE_COLOR.Draining
                  // Radius scales with vitality & volume energy
                  const r = 22 + (st.vit / 100) * 11 + Math.min(5, Math.max(0, (st.en - 1.0) * 5))
                  const isSel = selectedOrgan.id === o.id
                  const pfW = o.portfolio.weight_pct

                  return (
                    <g
                      key={o.id}
                      onClick={() => setSelectedOrganId(o.id)}
                      className="cursor-pointer"
                    >
                      {/* Optional Gold Portfolio Halo */}
                      {showPortfolio && pfW > 0 && (
                        <circle
                          cx={pos.x}
                          cy={pos.y}
                          r={r + 5 + Math.min(8, pfW * 0.25)}
                          fill="none"
                          stroke="#fbbf24"
                          strokeWidth={pfW >= 12 ? 2.5 : 1.5}
                          strokeDasharray="4 3"
                          strokeOpacity="0.85"
                        />
                      )}
                      {isSel && (
                        <circle cx={pos.x} cy={pos.y} r={r + 12} fill="none" stroke="#22d3ee" strokeWidth="2" strokeOpacity="0.9" />
                      )}
                      <circle
                        cx={pos.x}
                        cy={pos.y}
                        r={r}
                        fill="#0B1628"
                        stroke={phCol.stroke}
                        strokeWidth={isSel ? 3 : 2.2}
                      />
                      {/* Vitality inner fill */}
                      <circle cx={pos.x} cy={pos.y} r={r - 3} fill={phCol.fill} fillOpacity={0.14 + (st.vit / 100) * 0.28} />

                      <text x={pos.x} y={pos.y - 4} textAnchor="middle" fontSize="11" fontWeight="800" fill="#ffffff">
                        {o.short_name}
                      </text>
                      <text
                        x={pos.x}
                        y={pos.y + 10}
                        textAnchor="middle"
                        fontSize="10"
                        fontWeight="800"
                        fill={st.a20 >= 0 ? '#6ee7b7' : '#fda4af'}
                        className="font-mono-num"
                      >
                        α {fmtPct(st.a20)}
                      </text>
                      {showPortfolio && pfW > 0 && (
                        <text x={pos.x} y={pos.y + r + 15} textAnchor="middle" fontSize="9" fontWeight="700" fill="#fcd34d" className="font-mono-num">
                          PF {pfW.toFixed(0)}%
                        </text>
                      )}
                    </g>
                  )
                })}
              </svg>

              {/* Legend Strip */}
              <div className="mt-1 flex flex-wrap items-center justify-center gap-4 text-[11px] text-slate-400">
                <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-emerald-400" /> Thriving (Inflow)</span>
                <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-cyan-400" /> Awakening (Rotating In)</span>
                <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-amber-400" /> Fatiguing</span>
                <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-rose-400" /> Draining (Outflow)</span>
                {showPortfolio && <span className="inline-flex items-center gap-1.5 text-amber-200"><span className="h-2.5 w-2.5 rounded-full border border-dashed border-amber-400" /> Gold Ring = Your Portfolio %</span>}
              </div>
            </div>
          )}

          {/* LENS 2: ANIMATED ROTATION ORBIT (4-QUADRANT COMET TRAILS) */}
          {lens === 'orbit' && (
            <svg viewBox="0 0 860 500" className="h-[440px] w-full select-none sm:h-[490px]">
              {/* Quadrant backgrounds */}
              <rect x="60" y="50" width="370" height="200" fill="#06b6d4" fillOpacity="0.06" />
              <rect x="430" y="50" width="370" height="200" fill="#10b981" fillOpacity="0.08" />
              <rect x="430" y="250" width="370" height="200" fill="#f59e0b" fillOpacity="0.06" />
              <rect x="60" y="250" width="370" height="200" fill="#f43f5e" fillOpacity="0.06" />

              {/* Axes at 100, 100 */}
              <line x1="430" y1="50" x2="430" y2="450" stroke="#475569" strokeDasharray="4 4" />
              <line x1="60" y1="250" x2="800" y2="250" stroke="#475569" strokeDasharray="4 4" />
              <rect x="60" y="50" width="740" height="400" fill="none" stroke="#1e293b" />

              <text x="74" y="72" fontSize="11" fontWeight="800" fill="#22d3ee">AWAKENING (Improving →)</text>
              <text x="786" y="72" textAnchor="end" fontSize="11" fontWeight="800" fill="#34d399">THRIVING (Leading ★)</text>
              <text x="786" y="438" textAnchor="end" fontSize="11" fontWeight="800" fill="#fbbf24">FATIGUING (Weakening ↓)</text>
              <text x="74" y="438" fontSize="11" fontWeight="800" fill="#fb7185">DRAINING (Lagging)</text>
              <text x="430" y="476" textAnchor="middle" fontSize="10" fill="#64748b">Relative Strength vs NIFTY 50 (RS-Ratio →)</text>
              <text x="22" y="250" textAnchor="middle" fontSize="10" fill="#64748b" transform="rotate(-90 22 250)">Momentum Acceleration (RS-Mom ↑)</text>

              {/* 15-Day Comet Trails */}
              {organs.map((o) => {
                const trail: Array<{ x: number; y: number }> = []
                for (let k = Math.max(0, frameIdx - 14); k <= frameIdx; k++) {
                  const s = data.frames[k]?.organs[o.id]
                  if (s) trail.push(orbitXY(s.rs, s.rm))
                }
                if (trail.length === 0) return null
                const head = trail[trail.length - 1]
                const isSel = selectedOrgan.id === o.id
                return (
                  <g key={`orb-${o.id}`} onClick={() => setSelectedOrganId(o.id)} className="cursor-pointer">
                    {trail.length >= 2 && (
                      <polyline
                        points={trail.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')}
                        fill="none"
                        stroke={o.color}
                        strokeWidth={isSel ? 3 : 1.8}
                        strokeOpacity={isSel ? 0.95 : 0.55}
                        strokeLinecap="round"
                      />
                    )}
                    {trail.slice(0, -1).map((p, i) => (
                      <circle key={i} cx={p.x} cy={p.y} r={1.8} fill={o.color} opacity={0.18 + (i / trail.length) * 0.5} />
                    ))}
                    {showPortfolio && o.portfolio.weight_pct > 0 && (
                      <circle cx={head.x} cy={head.y} r={11 + Math.min(7, o.portfolio.weight_pct * 0.25)} fill="none" stroke="#fbbf24" strokeDasharray="3 2" strokeWidth="1.5" />
                    )}
                    <circle cx={head.x} cy={head.y} r={isSel ? 9 : 7} fill={o.color} stroke="#070D19" strokeWidth="2" />
                    <text x={head.x + 11} y={head.y + 4} fontSize="11" fontWeight="800" fill={isSel ? '#ffffff' : '#cbd5e1'}>
                      {o.short_name}
                    </text>
                  </g>
                )
              })}
            </svg>
          )}

          {/* LENS 3: SYNCHRONIZED 246-DAY VITALITY RIBBON HEATMAP */}
          {lens === 'ribbon' && (
            <div className="space-y-2 py-2">
              <div className="text-[11px] text-slate-400">
                Click any date column below to snap the playhead to that exact session ({data.start_date} → {data.end_date}).
              </div>
              {/* NIFTY Curve aligned above ribbon */}
              <div className="relative h-20 w-full rounded-lg border border-slate-800 bg-slate-950/80 px-2 pt-2">
                <svg viewBox="0 0 1000 38" preserveAspectRatio="none" className="h-full w-full">
                  <path d={niftySpark} fill="none" stroke="#38bdf8" strokeWidth="2" />
                  <line
                    x1={(frameIdx / Math.max(1, data.frames.length - 1)) * 1000}
                    x2={(frameIdx / Math.max(1, data.frames.length - 1)) * 1000}
                    y1="0"
                    y2="38"
                    stroke="#22d3ee"
                    strokeWidth="2.5"
                  />
                </svg>
                <span className="absolute left-3 top-1.5 text-[10px] font-bold text-sky-300">NIFTY 50 Index Wave</span>
              </div>

              {/* 10 Sector Vitality Ribbons */}
              <div className="space-y-1.5">
                {organs.map((o) => {
                  // Sample up to 120 columns cleanly for crisp clickable bars
                  const step = Math.max(1, Math.floor(data.frames.length / 120))
                  const sampled: number[] = []
                  for (let i = 0; i < data.frames.length; i += step) sampled.push(i)
                  if (sampled[sampled.length - 1] !== data.frames.length - 1) sampled.push(data.frames.length - 1)
                  return (
                    <div key={`rib-${o.id}`} className="flex items-center gap-2">
                      <button
                        onClick={() => setSelectedOrganId(o.id)}
                        className={`w-20 shrink-0 text-left text-[11px] font-bold ${selectedOrgan.id === o.id ? 'text-cyan-300' : 'text-slate-300'}`}
                      >
                        {o.short_name}
                      </button>
                      <div className="relative flex h-6 flex-1 overflow-hidden rounded border border-slate-800">
                        {sampled.map((fi) => {
                          const vit = data.frames[fi].organs[o.id]?.vit ?? 50
                          const active = Math.abs(fi - frameIdx) <= step
                          return (
                            <button
                              key={fi}
                              onClick={() => {
                                setPlaying(false)
                                setFrameIdx(fi)
                                setSelectedOrganId(o.id)
                              }}
                              title={`${data.frames[fi].date} · ${o.short_name}: Vitality ${vit}`}
                              className="h-full flex-1 transition-opacity hover:opacity-80"
                              style={{
                                background: vitalityRgb(vit),
                                opacity: active ? 1 : 0.72,
                                outline: active ? '1.5px solid #ffffff' : undefined,
                              }}
                            />
                          )
                        })}
                      </div>
                      <span className="w-10 shrink-0 text-right font-mono-num text-[10px] font-bold text-slate-300">
                        {frame.organs[o.id]?.vit.toFixed(0)}
                      </span>
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* TIME-MACHINE SCRUBBER + PLAY/PAUSE + CHAPTER JUMPS */}
          <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/90 p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <button
                  onClick={handleTogglePlay}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-400/50 bg-emerald-500/20 px-3.5 py-1.5 text-xs font-extrabold text-emerald-100 hover:bg-emerald-500/30"
                >
                  {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                  {playing ? 'Pause' : 'Play 1Y'}
                </button>
                <button
                  onClick={() => {
                    setPlaying(false)
                    setFrameIdx((i) => Math.max(0, i - 1))
                  }}
                  className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:text-white"
                  title="Previous session"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => {
                    setPlaying(false)
                    setFrameIdx((i) => Math.min(data.frames.length - 1, i + 1))
                  }}
                  className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 hover:text-white"
                  title="Next session"
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
                <div className="ml-1 inline-flex rounded-lg border border-slate-800 bg-slate-900 p-0.5 font-mono-num text-[10px]">
                  {([1, 2, 4] as const).map((sp) => (
                    <button
                      key={sp}
                      onClick={() => setSpeed(sp)}
                      className={`rounded px-2 py-0.5 font-bold ${speed === sp ? 'bg-cyan-500/25 text-cyan-200' : 'text-slate-400'}`}
                    >
                      {sp}×
                    </button>
                  ))}
                </div>
              </div>

              {/* Key Turning Point Chapter Jumps */}
              <div className="flex flex-wrap gap-1.5">
                {data.events.map((ev) => (
                  <button
                    key={`${ev.kind}-${ev.idx}`}
                    onClick={() => {
                      setPlaying(false)
                      setFrameIdx(ev.idx)
                    }}
                    className={`rounded-md border px-2 py-0.5 text-[10px] font-semibold transition ${
                      Math.abs(frameIdx - ev.idx) <= 1
                        ? 'border-cyan-400/60 bg-cyan-500/20 text-cyan-100'
                        : 'border-slate-800 bg-slate-900 text-slate-400 hover:border-slate-600 hover:text-slate-200'
                    }`}
                  >
                    {ev.label}
                  </button>
                ))}
              </div>
            </div>

            {/* NIFTY Sparkline + Range Slider */}
            <div className="relative mt-3 h-10">
              <svg viewBox="0 0 1000 38" preserveAspectRatio="none" className="pointer-events-none h-full w-full opacity-75">
                <path d={niftySpark} fill="none" stroke="#38bdf8" strokeWidth="1.8" />
                <line
                  x1={(frameIdx / Math.max(1, data.frames.length - 1)) * 1000}
                  x2={(frameIdx / Math.max(1, data.frames.length - 1)) * 1000}
                  y1="0"
                  y2="38"
                  stroke="#34d399"
                  strokeWidth="3"
                />
              </svg>
              <input
                type="range"
                min={0}
                max={data.frames.length - 1}
                value={frameIdx}
                onChange={(e) => {
                  setPlaying(false)
                  setFrameIdx(Number(e.target.value))
                }}
                className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
              />
            </div>
            <div className="flex justify-between font-mono-num text-[10px] text-slate-500">
              <span>{data.start_date}</span>
              <span className="font-bold text-cyan-300">{frame.date} · NIFTY {heart.close.toLocaleString('en-IN')}</span>
              <span>{data.end_date}</span>
            </div>
          </div>
        </div>

        {/* RIGHT: ORGAN BIOPSY + SECTOR LEADERBOARD (4 cols) */}
        <div className="space-y-4 xl:col-span-4">
          {selectedDay && (
            <div className="rounded-2xl border border-cyan-500/30 bg-[#0B1325] p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[10px] font-bold uppercase tracking-wider text-cyan-300">Organ Biopsy · {frame.date}</div>
                  <h3 className="mt-0.5 text-base font-black text-white">{selectedOrgan.name}</h3>
                </div>
                <span className={`rounded-md border px-2 py-0.5 text-[10px] font-extrabold ${PHASE_COLOR[selectedDay.ph]?.badge ?? ''}`}>
                  {selectedDay.ph}
                </span>
              </div>

              <div className="mt-3 grid grid-cols-3 gap-2 font-mono-num">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                  <div className="text-[9px] uppercase text-slate-500">Vitality</div>
                  <div className="text-sm font-black text-white">{selectedDay.vit}/100</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                  <div className="text-[9px] uppercase text-slate-500">20D Return</div>
                  <div className={`text-sm font-black ${selectedDay.r20 >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{fmtPct(selectedDay.r20)}</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                  <div className="text-[9px] uppercase text-slate-500">α vs NIFTY</div>
                  <div className={`text-sm font-black ${selectedDay.a20 >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{fmtPct(selectedDay.a20)}</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                  <div className="text-[9px] uppercase text-slate-500">1D / 5D</div>
                  <div className="text-xs font-bold text-slate-200">{fmtPct(selectedDay.r1)} / {fmtPct(selectedDay.r5)}</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                  <div className="text-[9px] uppercase text-slate-500">Capital Flow</div>
                  <div className={`text-xs font-bold ${selectedDay.fl >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                    {selectedDay.fl >= 0 ? `+${selectedDay.fl}` : selectedDay.fl}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2">
                  <div className="text-[9px] uppercase text-slate-500">Energy</div>
                  <div className="text-xs font-bold text-cyan-200">{selectedDay.en}×</div>
                </div>
              </div>

              {/* Your Portfolio Inside This Organ */}
              <div className="mt-3 rounded-xl border border-amber-500/25 bg-amber-950/10 p-3">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-bold text-amber-200">Your Holdings in {selectedOrgan.short_name}</span>
                  <span className="font-mono-num font-bold text-white">
                    {selectedOrgan.portfolio.weight_pct}% ({fmtInr(selectedOrgan.portfolio.value_inr)})
                  </span>
                </div>
                {selectedOrgan.portfolio.stocks.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {selectedOrgan.portfolio.stocks.map((st) => (
                      <button
                        key={st.symbol}
                        onClick={() => onSelectStock(st.symbol)}
                        className="rounded-md border border-slate-700 bg-slate-950/80 px-2 py-0.5 font-mono-num text-[10px] font-bold text-slate-200 hover:border-amber-400/50 hover:text-amber-200"
                      >
                        {st.symbol}{' '}
                        <span className={st.pnl_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>{fmtPct(st.pnl_pct, 0)}</span>
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="mt-1 text-[11px] text-slate-500">0% exposure in your current portfolio.</div>
                )}
              </div>
            </div>
          )}

          {/* LIVE RANKED ORGANS ON SELECTED DATE */}
          <div className="rounded-2xl border border-slate-800 bg-[#0B1325] p-4">
            <div className="flex items-center justify-between">
              <h4 className="flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-slate-300">
                <Activity className="h-3.5 w-3.5 text-emerald-400" /> Sector Vitality Pulse ({frame.date})
              </h4>
              <span className="text-[10px] text-slate-500">Click to inspect</span>
            </div>
            <div className="mt-2.5 space-y-1.5">
              {[...organs]
                .sort((a, b) => (frame.organs[b.id]?.vit ?? 0) - (frame.organs[a.id]?.vit ?? 0))
                .map((o) => {
                  const st = frame.organs[o.id]
                  if (!st) return null
                  const isSel = o.id === selectedOrgan.id
                  return (
                    <button
                      key={o.id}
                      onClick={() => setSelectedOrganId(o.id)}
                      className={`flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-left text-xs transition ${
                        isSel ? 'border-cyan-400/50 bg-cyan-950/25' : 'border-slate-800/80 bg-slate-950/50 hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <span className="h-2.5 w-2.5 rounded-full" style={{ background: PHASE_COLOR[st.ph]?.fill ?? '#94a3b8' }} />
                        <span className="font-bold text-white">{o.short_name}</span>
                        {o.portfolio.weight_pct > 0 && (
                          <span className="font-mono-num text-[9px] text-amber-300">{o.portfolio.weight_pct.toFixed(0)}% PF</span>
                        )}
                      </div>
                      <div className="flex items-center gap-2 font-mono-num text-[11px]">
                        <span className={st.a20 >= 0 ? 'text-emerald-300' : 'text-rose-300'}>α {fmtPct(st.a20)}</span>
                        <span className="w-8 text-right font-black text-white">{st.vit.toFixed(0)}</span>
                      </div>
                    </button>
                  )
                })}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
