import { useCallback, useEffect, useState } from 'react'
import { Activity, AlertTriangle, CheckCircle2, Clock, RefreshCw, Repeat, Shield, Target, TrendingUp } from 'lucide-react'
import { fetchWeeklyRotator, runWeeklyRotatorBacktest } from '../api'
import type { WeeklyRotatorBacktest, WeeklyRotatorData } from '../types'

interface WeeklyRotatorCardProps {
  onSelectStock: (symbol: string) => void
}

const CAPITAL_PRESETS = [
  { label: '₹10 L', value: 1_000_000 },
  { label: '₹15 L', value: 1_500_000 },
  { label: '₹20 L', value: 2_000_000 },
  { label: '₹30 L', value: 3_000_000 },
]

function fmtInr(v: number): string {
  if (Math.abs(v) >= 100_000) return `₹${(v / 100_000).toFixed(2)} L`
  return `₹${Math.round(v).toLocaleString('en-IN')}`
}

function EquityChart({ bt }: { bt: WeeklyRotatorBacktest }) {
  const pts = bt.equity_curve || []
  if (pts.length < 3) return null
  const W = 680
  const H = 165
  const padL = 44
  const padR = 14
  const padT = 14
  const padB = 22
  const allVals = pts.flatMap((p) => [p.rotator_pct, p.nifty_pct, 0])
  const minV = Math.min(...allVals) - 2
  const maxV = Math.max(...allVals) + 2
  const span = Math.max(maxV - minV, 5)
  const xOf = (i: number) => padL + (i / (pts.length - 1)) * (W - padL - padR)
  const yOf = (v: number) => padT + ((maxV - v) / span) * (H - padT - padB)

  const pathOf = (key: 'rotator_pct' | 'nifty_pct') =>
    pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${yOf(p[key]).toFixed(1)}`).join(' ')

  const zeroY = yOf(0)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full overflow-visible">
      <line x1={padL} x2={W - padR} y1={zeroY} y2={zeroY} stroke="#334155" strokeDasharray="3 3" />
      <text x={padL - 6} y={zeroY + 3} textAnchor="end" className="fill-slate-500 text-[9px] font-mono-num">0%</text>
      <text x={padL - 6} y={padT + 4} textAnchor="end" className="fill-slate-400 text-[9px] font-mono-num">
        {maxV > 0 ? `+${maxV.toFixed(0)}%` : `${maxV.toFixed(0)}%`}
      </text>
      <text x={padL - 6} y={H - padB} textAnchor="end" className="fill-slate-400 text-[9px] font-mono-num">
        {minV.toFixed(0)}%
      </text>
      <path d={pathOf('nifty_pct')} fill="none" stroke="#64748b" strokeWidth="1.6" strokeDasharray="4 3" />
      <path d={pathOf('rotator_pct')} fill="none" stroke="#34d399" strokeWidth="2.4" />
      <text x={padL} y={H - 4} className="fill-slate-500 text-[9px] font-mono-num">{pts[0].date}</text>
      <text x={W - padR} y={H - 4} textAnchor="end" className="fill-slate-500 text-[9px] font-mono-num">{pts[pts.length - 1].date}</text>
    </svg>
  )
}

export function WeeklyRotatorCard({ onSelectStock }: WeeklyRotatorCardProps) {
  const [capital, setCapital] = useState(1_500_000)
  const [data, setData] = useState<WeeklyRotatorData | null>(null)
  const [loading, setLoading] = useState(false)
  const [btLoading, setBtLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (cap: number, refresh = false) => {
    setLoading(true)
    try {
      setData(await fetchWeeklyRotator(cap, refresh))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Weekly Rotator')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(capital, false)
  }, [capital, load])

  const handleBacktest = async () => {
    setBtLoading(true)
    try {
      const bt = await runWeeklyRotatorBacktest()
      setData((prev) => (prev ? { ...prev, backtest: bt } : prev))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Backtest failed')
    } finally {
      setBtLoading(false)
    }
  }

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-emerald-500/30 bg-[#0C1324] p-10 text-center">
        <Repeat className="mx-auto h-8 w-8 animate-spin text-emerald-400" />
        <div className="mt-3 text-sm font-bold text-white">Computing Weekly 3-Slot Rotation Picks &amp; GTT Levels...</div>
      </div>
    )
  }

  if (error && !data) {
    return <div className="rounded-2xl border border-rose-500/40 bg-rose-950/20 p-5 text-xs text-rose-200">{error}</div>
  }
  if (!data) return null

  const reg = data.regime
  const regBadge =
    reg.mode === 'GREEN'
      ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-100'
      : reg.mode === 'CAUTION'
        ? 'border-amber-400/50 bg-amber-500/20 text-amber-100'
        : 'border-rose-400/50 bg-rose-500/20 text-rose-100'

  return (
    <div className="space-y-5">
      {/* REGIME & CAPITAL BAR */}
      <div className="rounded-2xl border border-emerald-500/35 bg-gradient-to-br from-[#071B1E] via-[#0C1324] to-[#0B1222] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="flex items-center gap-2 text-base font-black text-white">
                <Repeat className="h-4 w-4 text-emerald-400" />
                Weekly 3-Slot Swing Rotator (+7%/+14% Target · 2.2× ATR Stop)
              </h3>
              <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-black uppercase ${regBadge}`}>
                REGIME: {reg.mode} · {reg.active_slots}/{reg.max_slots} SLOTS ACTIVE
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-300">{reg.note}</p>
            <div className="mt-2 flex flex-wrap gap-3 font-mono-num text-[11px] text-slate-400">
              <span>NIFTY: <strong className="text-white">{reg.nifty_close ?? '—'}</strong> (20DMA {reg.nifty_dma20 ?? '—'})</span>
              <span>VIX: <strong className="text-white">{reg.vix_close ?? '—'}</strong></span>
              <span>Deployed: <strong className="text-emerald-300">{fmtInr(data.deployed_inr)}</strong></span>
              <span>LIQUIDBEES Buffer: <strong className="text-sky-300">{fmtInr(data.cash_buffer_inr)}</strong></span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-xl border border-slate-800 bg-slate-950/70 p-1 text-[11px] font-bold">
              {CAPITAL_PRESETS.map((p) => (
                <button
                  key={p.value}
                  onClick={() => setCapital(p.value)}
                  className={`rounded-lg px-2.5 py-1 transition ${
                    capital === p.value ? 'bg-emerald-500/25 text-emerald-100' : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
            <button
              onClick={() => load(capital, true)}
              disabled={loading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-bold text-emerald-100 hover:bg-emerald-500/25 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh Picks
            </button>
          </div>
        </div>

        {/* Mechanical Rule Pills */}
        <div className="mt-3 flex flex-wrap gap-1.5 text-[10px] text-slate-300">
          <span className="rounded bg-slate-900/90 px-2 py-0.5 border border-slate-800">Stop: {data.rules.stop_loss_rule}</span>
          <span className="rounded bg-slate-900/90 px-2 py-0.5 border border-slate-800">T1: +{data.rules.target_1_pct}% (Book 50% → SL to BE)</span>
          <span className="rounded bg-slate-900/90 px-2 py-0.5 border border-slate-800">T2: +{data.rules.target_2_pct}% (Trail 5DMA)</span>
          <span className="rounded bg-slate-900/90 px-2 py-0.5 border border-slate-800">Mon Gap Guard: Cancel if &gt;+{data.rules.gap_guard_pct}%</span>
          <span className="rounded bg-slate-900/90 px-2 py-0.5 border border-slate-800">Time Stop: {data.rules.time_stop_days} trading days</span>
          <span className="rounded bg-slate-900/90 px-2 py-0.5 border border-slate-800">Max 1 Stock / Sector · RSI {data.rules.rsi_band}</span>
        </div>
      </div>

      {/* 3 SLOT CARDS */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {data.slots.length === 0 ? (
          <div className="col-span-3 rounded-2xl border border-slate-800 bg-[#0C1324] p-6 text-center text-xs text-slate-400">
            No stocks passed all 5 strict non-chasing filters today — stay in LIQUIDBEES until clean setups form.
          </div>
        ) : (
          data.slots.map((s) => {
            const active = s.slot_status === 'ACTIVE'
            return (
              <div
                key={s.symbol}
                className={`rounded-2xl border p-4 transition ${
                  active
                    ? 'border-emerald-500/40 bg-[#0B1525]'
                    : 'border-slate-800 bg-slate-950/60 opacity-75'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className={`rounded px-1.5 py-0.5 text-[10px] font-black ${
                        active ? 'bg-emerald-500/20 text-emerald-200' : 'bg-slate-800 text-slate-400'
                      }`}>
                        SLOT #{s.slot} · {s.slot_status}
                      </span>
                      {s.fii_quality_grade === 'Marquee' && (
                        <span className="rounded bg-cyan-500/20 px-1.5 py-0.5 text-[9px] font-bold text-cyan-200">
                          MARQUEE FII
                        </span>
                      )}
                      {s.owned && (
                        <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-200">
                          OWNED
                        </span>
                      )}
                    </div>
                    <button
                      onClick={() => onSelectStock(s.symbol)}
                      className="mt-1.5 text-lg font-black text-white hover:text-emerald-300"
                    >
                      {s.symbol}
                    </button>
                    <div className="text-[11px] text-slate-400">
                      {s.cap_bucket} · {s.sector}{s.industry_rank ? ` · RS #${s.industry_rank}` : ''}
                    </div>
                  </div>
                  <div className="text-right font-mono-num">
                    <div className="text-base font-black text-white">₹{s.price.toFixed(1)}</div>
                    <div className={`text-[11px] font-bold ${s.day_chg_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {s.day_chg_pct >= 0 ? '+' : ''}{s.day_chg_pct.toFixed(2)}%
                    </div>
                  </div>
                </div>

                {/* Scores Row */}
                <div className="mt-3 grid grid-cols-4 gap-1.5 rounded-xl bg-slate-950/80 p-2 text-center font-mono-num text-[10px]">
                  <div>
                    <div className="text-slate-500">AUS</div>
                    <div className="font-black text-emerald-300">{s.aus.toFixed(1)}</div>
                  </div>
                  <div>
                    <div className="text-slate-500">Short</div>
                    <div className="font-bold text-sky-300">{s.short_score.toFixed(0)}</div>
                  </div>
                  <div>
                    <div className="text-slate-500">RSI 14</div>
                    <div className="font-bold text-white">{s.rsi14.toFixed(1)}</div>
                  </div>
                  <div>
                    <div className="text-slate-500">vs 20D</div>
                    <div className="font-bold text-amber-200">{s.vs_dma20_pct >= 0 ? '+' : ''}{s.vs_dma20_pct}%</div>
                  </div>
                </div>

                {/* Zerodha GTT Execution Levels */}
                <div className="mt-3 space-y-1.5 rounded-xl border border-slate-800/90 bg-slate-950/60 p-3 font-mono-num text-[11px]">
                  <div className="flex justify-between">
                    <span className="text-slate-400 flex items-center gap-1"><AlertTriangle className="h-3 w-3 text-amber-400" /> Max Mon Open (Gap Guard)</span>
                    <span className="font-bold text-amber-200">≤ ₹{s.max_chase_price}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400 flex items-center gap-1"><Shield className="h-3 w-3 text-rose-400" /> Hard GTT Stop (-{s.stop_pct}%)</span>
                    <span className="font-bold text-rose-300">₹{s.stop_loss}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400 flex items-center gap-1"><Target className="h-3 w-3 text-emerald-400" /> T1 (+{data.rules.target_1_pct}% · Sell 50% → BE)</span>
                    <span className="font-bold text-emerald-300">₹{s.target_1}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400 flex items-center gap-1"><TrendingUp className="h-3 w-3 text-cyan-400" /> T2 (+{data.rules.target_2_pct}% · Exit / Trail)</span>
                    <span className="font-bold text-cyan-300">₹{s.target_2}</span>
                  </div>
                  <div className="mt-1.5 flex justify-between border-t border-slate-800 pt-1.5 text-[10px]">
                    <span className="text-slate-400">
                      {active ? `Qty: ${s.suggested_qty} (${fmtInr(s.allocated_inr)})` : 'Paused by regime throttle'}
                    </span>
                    <span className="font-bold text-slate-200">
                      R:R {s.blended_rr}:1 · Risk {active ? fmtInr(s.max_risk_inr) : '₹0'}
                    </span>
                  </div>
                </div>

                {s.top_drivers.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-1">
                    {s.top_drivers.map((d, i) => (
                      <span key={i} className="rounded bg-slate-900 px-1.5 py-0.5 text-[9px] text-slate-300">
                        {d}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )
          })
        )}
      </div>

      {/* HONEST 1-YEAR WALK-FORWARD BACKTEST */}
      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="flex items-center gap-2 text-sm font-extrabold text-white">
              <Activity className="h-4 w-4 text-emerald-400" />
              Honest 1-Year Walk-Forward Backtest (Zero Look-Ahead · 0.40% Round-Trip Cost)
            </h4>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Friday close Stage-2 pullback signal → Monday Open fill → Gap Guard (+2.5%) → 2.2× ATR Stop-before-Target OHLC check → T1 +7% (50% book + BE trail) → T2 +14% → 20D Time Stop → Cash when NIFTY &lt; 50DMA.
            </p>
          </div>
          <button
            onClick={handleBacktest}
            disabled={btLoading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-sky-500/40 bg-sky-500/15 px-3.5 py-1.5 text-xs font-bold text-sky-200 hover:bg-sky-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${btLoading ? 'animate-spin' : ''}`} />
            {btLoading ? 'Simulating 1Y Walk-Forward...' : data.backtest ? 'Re-Run 1Y Backtest' : 'Run 1Y Backtest'}
          </button>
        </div>

        {data.backtest ? (
          <div className="mt-4 space-y-4">
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-7 font-mono-num">
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">1Y Net Return</div>
                <div className={`text-base font-black ${data.backtest.total_return_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                  {data.backtest.total_return_pct >= 0 ? '+' : ''}{data.backtest.total_return_pct}%
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">vs NIFTY ({data.backtest.nifty_return_pct >= 0 ? '+' : ''}{data.backtest.nifty_return_pct}%)</div>
                <div className={`text-base font-black ${data.backtest.alpha_pct >= 0 ? 'text-cyan-300' : 'text-rose-300'}`}>
                  {data.backtest.alpha_pct >= 0 ? '+' : ''}{data.backtest.alpha_pct}% α
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">Win Rate ({data.backtest.total_trades} tr)</div>
                <div className="text-base font-black text-white">{data.backtest.win_rate_pct}%</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">Avg Win / Loss</div>
                <div className="text-xs font-bold">
                  <span className="text-emerald-300">+{data.backtest.avg_win_pct}%</span>
                  <span className="mx-1 text-slate-600">/</span>
                  <span className="text-rose-300">{data.backtest.avg_loss_pct}%</span>
                </div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">Profit Factor</div>
                <div className="text-base font-black text-amber-200">{data.backtest.profit_factor}</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">Max Drawdown</div>
                <div className="text-base font-black text-rose-300">{data.backtest.max_drawdown_pct}%</div>
              </div>
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] text-slate-400">Sharpe · Hold</div>
                <div className="text-sm font-black text-white">{data.backtest.sharpe} · {data.backtest.avg_hold_days}d</div>
              </div>
            </div>

            <div className="rounded-xl border border-slate-800/80 bg-slate-950/60 p-3">
              <div className="mb-1 flex items-center justify-between text-[10px] text-slate-400">
                <span>Walk-Forward Equity Curve ({data.backtest.period} · {data.backtest.universe_tested} liquid N500 stocks)</span>
                <span className="flex items-center gap-3">
                  <span className="text-emerald-300">━━ 3-Slot Rotator</span>
                  <span className="text-slate-400">┄┄ NIFTY 50</span>
                </span>
              </div>
              <EquityChart bt={data.backtest} />
            </div>

            {data.backtest.recent_trades.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                      <th className="py-1.5 pr-2">Stock</th>
                      <th className="py-1.5 px-2">Entry → Exit</th>
                      <th className="py-1.5 px-2 text-right">Entry ₹</th>
                      <th className="py-1.5 px-2 text-right">Exit ₹</th>
                      <th className="py-1.5 px-2 text-right">Net %</th>
                      <th className="py-1.5 px-2 text-right">Hold</th>
                      <th className="py-1.5 pl-2">Exit Trigger</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono-num">
                    {data.backtest.recent_trades.slice(0, 10).map((t, idx) => (
                      <tr key={`${t.symbol}-${t.entry_date}-${idx}`}>
                        <td className="py-1.5 pr-2 font-sans font-bold text-white">{t.symbol}</td>
                        <td className="py-1.5 px-2 text-slate-400">{t.entry_date} → {t.exit_date}</td>
                        <td className="py-1.5 px-2 text-right text-slate-300">₹{t.entry_px}</td>
                        <td className="py-1.5 px-2 text-right text-slate-200">₹{t.exit_px}</td>
                        <td className={`py-1.5 px-2 text-right font-bold ${t.ret_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                          {t.ret_pct >= 0 ? '+' : ''}{t.ret_pct}%
                        </td>
                        <td className="py-1.5 px-2 text-right text-slate-400">{t.hold_days}d</td>
                        <td className="py-1.5 pl-2 font-sans text-[11px] text-slate-300">{t.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ) : (
          <div className="mt-3 rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-xs text-slate-400">
            Click <strong>Run 1Y Backtest</strong> to simulate the exact weekly rotation rules across liquid NIFTY 500 stocks after 0.40% round-trip costs.
          </div>
        )}
      </div>

      {/* STANDBY QUEUE + WHY WE DIDN'T CHASE */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-4">
          <h4 className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-emerald-300">
            <CheckCircle2 className="h-3.5 w-3.5" /> Standby Rotation Queue ({data.standby.length})
          </h4>
          <p className="mt-0.5 text-[11px] text-slate-400">Passed all 5 filters — ready if a slot gaps up &gt;2.5% on Monday.</p>
          <div className="mt-2.5 space-y-1.5">
            {data.standby.slice(0, 6).map((s) => (
              <div key={s.symbol} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs">
                <div>
                  <button onClick={() => onSelectStock(s.symbol)} className="font-bold text-white hover:text-emerald-300">{s.symbol}</button>
                  <span className="ml-2 text-[10px] text-slate-400">{s.sector} · {s.standby_note}</span>
                </div>
                <div className="font-mono-num text-[11px] text-slate-200">
                  ₹{s.price} · AUS {s.aus.toFixed(0)} · RSI {s.rsi14.toFixed(0)}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-4">
          <h4 className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-amber-300">
            <Clock className="h-3.5 w-3.5" /> High-AUS Stocks Skipped (Anti-Chase Guard)
          </h4>
          <p className="mt-0.5 text-[11px] text-slate-400">Strong stocks blocked from weekly entry until they cool off.</p>
          <div className="mt-2.5 space-y-1.5">
            {data.filtered_out.slice(0, 6).map((r) => (
              <div key={r.symbol} className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/60 px-3 py-2 text-xs">
                <div>
                  <button onClick={() => onSelectStock(r.symbol)} className="font-bold text-white hover:text-amber-300">{r.symbol}</button>
                  <span className="ml-2 font-mono-num text-[10px] text-slate-400">AUS {r.aus.toFixed(0)} · RSI {r.rsi14.toFixed(0)}</span>
                </div>
                <span className="truncate text-[10px] text-amber-200/90">{r.reasons[0]}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
