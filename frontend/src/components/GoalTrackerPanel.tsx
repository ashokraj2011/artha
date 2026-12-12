import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Circle, Goal, RefreshCw, Settings2, ShieldCheck } from 'lucide-react'
import { fetchGoalDashboard, saveGoalSettings, setGoalCheck } from '../api'
import type { GoalDashboard, GoalSettings, GoalWeek } from '../types'

function inr(v: number | null | undefined, compact = true): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  const abs = Math.abs(v)
  const sign = v < 0 ? '-' : ''
  if (compact && abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (compact && abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function signed(v: number): string {
  return `${v >= 0 ? '+' : ''}${inr(v)}`
}

function tone(v: number): string {
  return v >= 0 ? 'text-emerald-300' : 'text-rose-300'
}

function WeekBars({ weeks, target }: { weeks: GoalWeek[]; target: number }) {
  const W = 900
  const H = 220
  const pad = { l: 56, r: 10, t: 10, b: 30 }
  if (weeks.length === 0) return null
  const vals = weeks.flatMap((w) => [w.pnl, w.market, w.edge, target])
  const maxAbs = Math.max(...vals.map((v) => Math.abs(v)), 1)
  const y0 = pad.t + (H - pad.t - pad.b) / 2
  const scale = (H - pad.t - pad.b) / 2 / maxAbs
  const slot = (W - pad.l - pad.r) / weeks.length
  const bw = Math.max(6, slot * 0.55)
  const yT = y0 - target * scale
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-[220px] w-full">
      <line x1={pad.l} x2={W - pad.r} y1={y0} y2={y0} stroke="#334155" />
      <line x1={pad.l} x2={W - pad.r} y1={yT} y2={yT} stroke="#a3e635" strokeDasharray="5 4" />
      <text x={W - pad.r} y={yT - 4} textAnchor="end" fontSize="10" fill="#a3e635">target {inr(target)}</text>
      {[maxAbs, -maxAbs].map((v) => (
        <text key={v} x={pad.l - 6} y={y0 - v * scale + 3} textAnchor="end" fontSize="10" fill="#64748b">
          {inr(v)}
        </text>
      ))}
      {weeks.map((w, i) => {
        const x = pad.l + i * slot + (slot - bw) / 2
        const h = Math.abs(w.pnl) * scale
        const yTop = w.pnl >= 0 ? y0 - h : y0
        const mx = x + bw / 2
        return (
          <g key={w.week}>
            <rect x={x} y={yTop} width={bw} height={Math.max(1, h)} rx={2} fill={w.pnl >= 0 ? '#34d399' : '#fb7185'} opacity={w.estimated ? 0.5 : 0.95} />
            <circle cx={mx} cy={y0 - w.market * scale} r={2.6} fill="#94a3b8" />
            {(i % 2 === 0 || weeks.length <= 14) && (
              <text x={mx} y={H - 10} textAnchor="middle" fontSize="9" fill="#64748b">
                {w.week.slice(5)}
              </text>
            )}
          </g>
        )
      })}
    </svg>
  )
}

const SETTING_FIELDS: Array<[keyof GoalSettings, string, string]> = [
  ['annual_target_pct', 'Annual target', '%'],
  ['stretch_target_pct', 'Stretch target', '%'],
  ['max_weekly_loss_rs', 'Max weekly loss', '₹'],
  ['max_drawdown_pct', 'Max drawdown', '%'],
  ['max_risk_per_trade_rs', 'Risk per swing trade', '₹'],
  ['max_total_swing_risk_rs', 'Total open swing risk', '₹'],
  ['target_stock_count', 'Target stock count', '#'],
  ['consolidate_per_week', 'Cut per week', '#'],
]

export function GoalTrackerPanel() {
  const [data, setData] = useState<GoalDashboard | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState<Partial<GoalSettings>>({})

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      const d = await fetchGoalDashboard(refresh)
      setData(d)
      setDraft(d.settings)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Goal Tracker failed')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  const toggle = async (habit: 'alerts' | 'review', done: boolean) => {
    if (!data?.current_week) return
    const week = data.current_week_is_live ? data.current_week.week : data.current_week.week
    setData(await setGoalCheck(week, habit, done))
  }

  const saveSettings = async () => {
    const d = await saveGoalSettings(draft)
    setData(d)
    setEditing(false)
  }

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-lime-500/30 bg-[#0C1324] p-10 text-center">
        <Goal className="mx-auto h-8 w-8 animate-pulse text-lime-400" />
        <div className="mt-3 text-sm font-bold text-white">Building your weekly P&amp;L history...</div>
      </div>
    )
  }
  if (!data) {
    return error ? <div className="rounded-2xl border border-rose-500/30 bg-rose-950/20 p-6 text-sm text-rose-200">{error}</div> : null
  }

  const r = data.rolling_13w
  const cw = data.current_week
  const g = data.guardrails
  const progress = Math.max(0, Math.min(150, r.vs_target_pct ?? 0))
  const modeTone = g.weekly_loss.breach || g.drawdown.breach ? 'border-rose-500/40 bg-rose-950/20 text-rose-200' : g.swing_risk.breach ? 'border-amber-500/40 bg-amber-950/20 text-amber-200' : 'border-emerald-500/35 bg-emerald-950/15 text-emerald-200'

  return (
    <div className="space-y-6">
      {/* HEADER */}
      <div className="rounded-2xl border border-lime-500/30 bg-gradient-to-br from-[#0F1A0C] via-[#0C1426] to-[#090F1D] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-lime-400/40 bg-lime-500/15">
              <Goal className="h-5 w-5 text-lime-300" />
            </div>
            <div>
              <h2 className="text-lg font-extrabold tracking-tight text-white">Goal Tracker</h2>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                Judge the rupee goal on a 13-week rolling average, not single weeks. Each week, focus on the six habits you control and respect the guardrails.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setEditing((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800"
            >
              <Settings2 className="h-3.5 w-3.5" /> Targets &amp; Limits
            </button>
            <button
              onClick={() => load(true)}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-lime-500/40 bg-lime-500/15 px-3 py-2 text-xs font-semibold text-lime-200 hover:bg-lime-500/25 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> Update
            </button>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 lg:grid-cols-12">
          {/* Rolling average vs target */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 lg:col-span-5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">13-week rolling average vs goal</div>
            <div className="mt-1 flex items-baseline gap-2">
              <span className={`font-mono-num text-3xl font-black ${tone(r.avg_pnl)}`}>{signed(r.avg_pnl)}</span>
              <span className="text-xs text-slate-400">/ week vs {inr(data.target.weekly_rs)} target</span>
            </div>
            <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
              <div className={`h-full rounded-full ${r.avg_pnl >= data.target.weekly_rs ? 'bg-emerald-400' : r.avg_pnl >= 0 ? 'bg-lime-400' : 'bg-rose-400'}`} style={{ width: `${(progress / 150) * 100}%` }} />
            </div>
            <div className="mt-1.5 flex flex-wrap justify-between gap-2 font-mono-num text-[10px] text-slate-400">
              <span>{r.vs_target_pct ?? '—'}% of target</span>
              <span>Positive weeks {r.positive_weeks_pct ?? '—'}%</span>
              <span>Stretch {inr(data.target.stretch_weekly_rs)}/wk</span>
            </div>
            <div className="mt-2 text-[11px] text-slate-300">
              Your edge vs market (avg/week): <span className={`font-mono-num font-bold ${tone(r.avg_edge)}`}>{signed(r.avg_edge)}</span>
            </div>
            {r.includes_estimates && (
              <div className="mt-1 text-[10px] text-amber-300/90">Includes back-filled weeks estimated with today's holdings; real tracking started {data.anchor_date}.</div>
            )}
          </div>

          {/* This week */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 lg:col-span-4">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
              {data.current_week_is_live ? 'This week' : 'Last tracked week'} {cw ? `(from ${cw.week})` : ''}
            </div>
            <div className={`mt-1 font-mono-num text-3xl font-black ${tone(cw?.pnl ?? 0)}`}>{signed(cw?.pnl ?? 0)}</div>
            <div className="mt-2 grid grid-cols-2 gap-2 font-mono-num text-[11px]">
              <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2">
                <div className="text-[10px] text-slate-500">Market (β {data.beta_used.toFixed(2)})</div>
                <div className={tone(cw?.market ?? 0)}>{signed(cw?.market ?? 0)}</div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-2">
                <div className="text-[10px] text-slate-500">Your edge</div>
                <div className={tone(cw?.edge ?? 0)}>{signed(cw?.edge ?? 0)}</div>
              </div>
            </div>
            <div className="mt-2 text-[10px] text-slate-500">
              {cw?.sessions ?? 0} sessions · portfolio {inr(data.total_value)} · one normal week swings about ±{inr(data.total_value * 0.0265)}
            </div>
          </div>

          {/* Guardrails */}
          <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 lg:col-span-3">
            <div className="flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              <ShieldCheck className="h-3 w-3" /> Guardrails
            </div>
            <div className={`mt-1.5 rounded-lg border px-2 py-1.5 text-[11px] font-semibold ${modeTone}`}>{g.mode}</div>
            <div className="mt-2 space-y-1 font-mono-num text-[11px]">
              <div className="flex justify-between"><span className="text-slate-400">Week P&amp;L</span><span className={g.weekly_loss.breach ? 'text-rose-300' : 'text-slate-200'}>{signed(g.weekly_loss.value)} / limit {inr(g.weekly_loss.limit)}</span></div>
              <div className="flex justify-between"><span className="text-slate-400">From peak</span><span className={g.drawdown.breach ? 'text-rose-300' : 'text-slate-200'}>{g.drawdown.value}% / {g.drawdown.limit}%</span></div>
              <div className="flex justify-between"><span className="text-slate-400">Open swing risk</span><span className={g.swing_risk.breach ? 'text-amber-300' : 'text-slate-200'}>{inr(g.swing_risk.value)} / {inr(g.swing_risk.limit)}</span></div>
            </div>
          </div>
        </div>

        {editing && (
          <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/70 p-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {SETTING_FIELDS.map(([key, label, unit]) => (
                <label key={key} className="text-[11px] text-slate-400">
                  {label} ({unit})
                  <input
                    type="number"
                    value={draft[key] ?? ''}
                    onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value === '' ? undefined : Number(e.target.value) }))}
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 font-mono-num text-xs text-slate-100 focus:border-lime-500/50 focus:outline-none"
                  />
                </label>
              ))}
            </div>
            <div className="mt-3 flex gap-2">
              <button onClick={saveSettings} className="rounded-lg border border-lime-500/40 bg-lime-500/20 px-3 py-1.5 text-xs font-bold text-lime-200">Save</button>
              <button onClick={() => { setEditing(false); setDraft(data.settings) }} className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300">Cancel</button>
            </div>
          </div>
        )}
      </div>

      {/* WEEKLY BARS */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-extrabold text-white">Weekly P&amp;L vs target</h3>
          <div className="flex items-center gap-3 text-[11px] text-slate-400">
            <span className="inline-flex items-center gap-1"><span className="h-2 w-3 rounded-sm bg-emerald-400" /> Week P&amp;L</span>
            <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-slate-400" /> Market part</span>
            <span className="inline-flex items-center gap-1"><span className="h-0.5 w-3 bg-lime-400" /> Target</span>
            <span>Faded bars = estimated</span>
          </div>
        </div>
        <WeekBars weeks={data.weeks} target={data.target.weekly_rs} />
      </div>

      {/* HABITS */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-extrabold text-white">This week's habits</h3>
          <span className="font-mono-num text-sm font-black text-lime-300">{data.habits_done} / {data.habits.length}</span>
        </div>
        <div className="mt-3 grid grid-cols-1 gap-2.5 md:grid-cols-2">
          {data.habits.map((h) => (
            <div key={h.id} className={`rounded-xl border p-3 ${h.done ? 'border-emerald-500/30 bg-emerald-950/10' : 'border-slate-800 bg-slate-950/60'}`}>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  {h.done ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" /> : h.how === 'auto' ? <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" /> : <Circle className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />}
                  <div>
                    <div className="text-xs font-bold text-white">{h.title}</div>
                    <div className="mt-0.5 text-[11px] text-slate-400">{h.detail}</div>
                  </div>
                </div>
                {h.how === 'manual' ? (
                  <button
                    onClick={() => toggle(h.id as 'alerts' | 'review', !h.done)}
                    className={`shrink-0 rounded-lg border px-2.5 py-1 text-[11px] font-semibold ${h.done ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200' : 'border-slate-700 bg-slate-900 text-slate-300 hover:border-lime-500/40'}`}
                  >
                    {h.done ? 'Done' : 'Mark done'}
                  </button>
                ) : (
                  <span className="shrink-0 rounded bg-slate-800 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-slate-400">auto</span>
                )}
              </div>
            </div>
          ))}
        </div>
        <ul className="mt-4 list-disc space-y-0.5 pl-4 text-[10px] text-slate-500">
          {data.notes.map((n) => <li key={n}>{n}</li>)}
        </ul>
      </div>
    </div>
  )
}
