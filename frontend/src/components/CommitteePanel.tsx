import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Brain, Gavel, RefreshCw, ShieldAlert, SlidersHorizontal, Sparkles, TrendingDown, TrendingUp, Users } from 'lucide-react'
import { fetchCommittee, fetchWhyMoving, generateCommitteeMemo, updateCioPolicy } from '../api'
import type { CioPolicy, CommitteeAiMemo, CommitteeData, CommitteeReview, LiveShockItem } from '../types'

interface CommitteePanelProps {
  onSelectStock: (symbol: string) => void
}

const VERDICT_STYLE: Record<string, string> = {
  'Approve Buy': 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200',
  'Starter Position': 'border-teal-400/45 bg-teal-500/15 text-teal-200',
  Watchlist: 'border-sky-400/40 bg-sky-500/15 text-sky-200',
  Reject: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  'Add More': 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200',
  Hold: 'border-slate-600 bg-slate-800/80 text-slate-200',
  Trim: 'border-amber-500/45 bg-amber-500/15 text-amber-200',
  Exit: 'border-rose-500/50 bg-rose-500/20 text-rose-200',
}

const AGENT_STYLE: Record<string, { color: string; bar: string }> = {
  bull: { color: 'text-emerald-300', bar: 'bg-emerald-400' },
  bear: { color: 'text-rose-300', bar: 'bg-rose-400' },
  cfa: { color: 'text-amber-300', bar: 'bg-amber-400' },
  risk: { color: 'text-sky-300', bar: 'bg-sky-400' },
}

function fmt(v: number | null | undefined, suffix = '%'): string {
  if (v === null || v === undefined) return '—'
  return `${v >= 0 && suffix === '%' ? '+' : ''}${v}${suffix}`
}

function fmtInr(v: number): string {
  const abs = Math.abs(v)
  const sign = v < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

function AiMemoBlock({ memo }: { memo: CommitteeAiMemo }) {
  return (
    <div className="mt-2 rounded-lg border border-violet-500/30 bg-violet-950/15 p-2.5">
      <div className="flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-violet-300">
        <Sparkles className="h-3 w-3" /> AI committee memo
      </div>
      <div className="mt-1 text-xs font-bold text-white">{memo.headline}</div>
      <p className="mt-1 text-[11px] leading-relaxed text-slate-300">{memo.thesis}</p>
      <div className="mt-1.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
        <div>
          <div className="text-[10px] font-semibold uppercase text-emerald-300">Bull case</div>
          <ul className="ml-3 list-disc text-[11px] text-slate-300">
            {memo.bull_case.map((b) => <li key={b}>{b}</li>)}
          </ul>
        </div>
        <div>
          <div className="text-[10px] font-semibold uppercase text-rose-300">Bear case</div>
          <ul className="ml-3 list-disc text-[11px] text-slate-300">
            {memo.bear_case.map((b) => <li key={b}>{b}</li>)}
          </ul>
        </div>
      </div>
      <p className="mt-1.5 text-[11px] text-amber-200"><strong>Key risk:</strong> {memo.key_risk}</p>
      <p className="mt-1 text-[11px] text-sky-200"><strong>What would change our mind:</strong> {memo.what_would_change_our_mind}</p>
      <p className="mt-1 text-[11px] font-semibold text-white"><strong>Action:</strong> {memo.action}</p>
    </div>
  )
}

function ReviewCard({
  r,
  onSelectStock,
  aiEnabled,
  onMemo,
}: {
  r: CommitteeReview
  onSelectStock: (s: string) => void
  aiEnabled: boolean
  onMemo: (symbol: string, memo: CommitteeAiMemo) => void
}) {
  const [open, setOpen] = useState(false)
  const [writing, setWriting] = useState(false)
  const [memoErr, setMemoErr] = useState<string | null>(null)
  const [whyData, setWhyData] = useState<LiveShockItem | null>(null)
  const [whyLoading, setWhyLoading] = useState(false)
  const handleWhy = async () => {
    setWhyLoading(true)
    try {
      setWhyData(await fetchWhyMoving(r.symbol))
    } finally {
      setWhyLoading(false)
    }
  }

  const handleWrite = async () => {
    setWriting(true)
    setMemoErr(null)
    try {
      const m = await generateCommitteeMemo(r.symbol)
      onMemo(r.symbol, m)
    } catch (err) {
      setMemoErr(err instanceof Error ? err.message : 'Memo failed')
    } finally {
      setWriting(false)
    }
  }
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3.5">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button onClick={() => onSelectStock(r.symbol)} className="text-sm font-bold text-white hover:text-amber-300">{r.symbol}</button>
            <span className={`rounded-md border px-2 py-0.5 text-[10px] font-bold ${VERDICT_STYLE[r.verdict] ?? ''}`}>{r.verdict}</span>
            {r.owned && <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 text-[9px] font-bold text-indigo-300">HELD {r.position_weight_pct}%</span>}
            {(r as CommitteeReview & { policy_excluded?: boolean }).policy_excluded && (
              <span className="rounded border border-rose-500/35 bg-rose-950/30 px-1.5 py-0.5 text-[9px] font-bold text-rose-300">IPS EXCLUDED</span>
            )}
            {r.unified && (
              <span
                title={`Unified Signal · short ${r.unified.short_score} / swing ${r.unified.swing_score} · ${r.unified.top.join(', ')}`}
                className={`rounded border px-1.5 py-0.5 font-mono-num text-[9px] font-bold ${
                  r.unified.aus >= 58
                    ? 'border-indigo-400/50 bg-indigo-500/20 text-indigo-100'
                    : r.unified.aus < 45
                      ? 'border-rose-500/40 bg-rose-500/10 text-rose-200'
                      : 'border-slate-600 bg-slate-800 text-slate-300'
                }`}
              >
                AUS {r.unified.aus.toFixed(0)} · {r.unified.action}
              </span>
            )}
          </div>
          <div className="text-[10px] text-slate-500">
            {r.sector} · ₹{r.price} · Omni {r.omni_win_prob_pct}%{r.pnl_pct !== null ? ` · Your P&L ${fmt(r.pnl_pct)}` : ''}
          </div>
          {(() => {
            const v3 = (r as CommitteeReview & {
              volume_3d?: {
                pred_3d_low: number
                pred_3d_mid: number
                pred_3d_high: number
                pred_3d_mid_pct: number
                footprint: string
                rvol_1d: number
              } | null
            }).volume_3d
            if (!v3) return null
            return (
              <div className="mt-1 font-mono-num text-[10px] text-slate-400">
                3D Vol Band:{' '}
                <span className={v3.pred_3d_mid_pct >= 0 ? 'font-semibold text-emerald-300' : 'font-semibold text-rose-300'}>
                  ₹{v3.pred_3d_low}–₹{v3.pred_3d_high} ({v3.pred_3d_mid_pct >= 0 ? '+' : ''}{v3.pred_3d_mid_pct}%)
                </span>{' '}
                · {v3.footprint} ({v3.rvol_1d}×)
              </div>
            )
          })()}
        </div>
        <div className="text-right">
          <div className="font-mono-num text-xl font-black text-white">{r.composite.toFixed(0)}</div>
          <div className="text-[9px] uppercase text-slate-500">composite</div>
        </div>
      </div>

      <div className="mt-2.5 grid grid-cols-4 gap-1.5">
        {r.agents.map((a) => (
          <div key={a.agent}>
            <div className={`text-[9px] font-semibold uppercase ${AGENT_STYLE[a.agent].color}`}>{a.label.split(' ')[0]}</div>
            <div className="mt-0.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
              <div className={`h-full ${AGENT_STYLE[a.agent].bar}`} style={{ width: `${a.score}%` }} />
            </div>
            <div className="font-mono-num text-[10px] text-slate-400">{a.score.toFixed(0)}</div>
          </div>
        ))}
      </div>

      {r.live_shock && (
        <div className="mt-2 rounded-lg border border-rose-500/45 bg-rose-950/30 p-2 text-[10px]">
          <div className="flex flex-wrap items-center justify-between gap-1 font-bold text-rose-200">
            <span className="inline-flex items-center gap-1">
              <ShieldAlert className="h-3 w-3 text-rose-400" />
              LIVE SHOCK {r.live_shock.veto_buy ? 'VETO' : 'ALERT'} ({r.live_shock.day_chg_pct >= 0 ? '+' : ''}{r.live_shock.day_chg_pct}% · {r.live_shock.rvol}× vol)
            </span>
            <span className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[9px] text-rose-100">{r.live_shock.action_tag}</span>
          </div>
          {r.live_shock.headline_reason && <div className="mt-1 text-rose-100/90">{r.live_shock.headline_reason}</div>}
        </div>
      )}

      {whyData && whyData.found !== false && (
        <div className="mt-2 rounded-lg border border-amber-500/40 bg-amber-950/20 p-2 text-[10px]">
          <div className="flex items-center justify-between font-bold text-amber-200">
            <span>
              Live: ₹{whyData.price} ({whyData.day_chg_pct >= 0 ? '+' : ''}{whyData.day_chg_pct}% · {whyData.rvol}× vol · {whyData.scope})
            </span>
            <span>{whyData.action_tag}</span>
          </div>
          <div className="mt-1 text-slate-200">{whyData.headline_reason}</div>
          <div className="mt-0.5 text-cyan-200">{whyData.playbook}</div>
        </div>
      )}

      {r.dissent.length > 0 && (
        <div className="mt-2 rounded-md border border-amber-500/25 bg-amber-950/15 px-2 py-1 text-[10px] text-amber-200">{r.dissent[0]}</div>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-2">
        {r.ai_memo ? (
          <div className="flex items-start gap-1 text-[11px] text-violet-200">
            <Sparkles className="mt-0.5 h-3 w-3 shrink-0 text-violet-400" />
            <span>{r.ai_memo.headline}</span>
          </div>
        ) : (
          aiEnabled && (
            <button
              onClick={handleWrite}
              disabled={writing}
              className="inline-flex items-center gap-1 rounded-md border border-violet-500/35 bg-violet-500/10 px-2 py-1 text-[10px] font-semibold text-violet-200 hover:bg-violet-500/20 disabled:opacity-50"
            >
              <Sparkles className="h-3 w-3" /> {writing ? 'Writing memo...' : 'Write AI memo'}
            </button>
          )
        )}
        <button
          onClick={handleWhy}
          disabled={whyLoading}
          className="inline-flex items-center gap-1 rounded-md border border-amber-500/35 bg-amber-500/10 px-2 py-1 text-[10px] font-semibold text-amber-200 hover:bg-amber-500/20 disabled:opacity-50"
        >
          <ShieldAlert className="h-3 w-3" /> {whyLoading ? 'Checking live news...' : 'Why Moving Today?'}
        </button>
      </div>
      {memoErr && <div className="mt-1 text-[10px] text-rose-300">{memoErr}</div>}

      <button onClick={() => setOpen((v) => !v)} className="mt-2 text-[11px] font-semibold text-slate-400 hover:text-slate-200">
        {open ? 'Hide debate ▲' : 'Read the debate ▼'}
      </button>
      {open && (
        <div className="mt-2 space-y-2 border-t border-slate-800/80 pt-2">
          {r.agents.map((a) => (
            <div key={a.agent}>
              <div className={`text-[11px] font-bold ${AGENT_STYLE[a.agent].color}`}>
                {a.label} · {a.score.toFixed(0)} · {a.stance}
              </div>
              <ul className="ml-3 list-disc text-[11px] text-slate-300">
                {a.points.length ? a.points.map((p) => <li key={p}>{p}</li>) : <li className="text-slate-500">No strong points</li>}
              </ul>
            </div>
          ))}
          <div className="rounded-md border border-slate-800 bg-slate-900/70 p-2 text-[11px] leading-relaxed text-slate-200">{r.memo}</div>
          {r.ai_memo && <AiMemoBlock memo={r.ai_memo} />}
        </div>
      )}
    </div>
  )
}

export function CommitteePanel({ onSelectStock }: CommitteePanelProps) {
  const [data, setData] = useState<CommitteeData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<'new' | 'holdings' | 'scorecard'>('new')
  const [verdictFilter, setVerdictFilter] = useState<string>('ALL')
  const [showPolicy, setShowPolicy] = useState(false)
  const [savingPolicy, setSavingPolicy] = useState(false)

  const load = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      setData(await fetchCommittee(refresh))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Committee review failed')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  const handleMemo = useCallback((symbol: string, memo: CommitteeAiMemo) => {
    setData((prev) => {
      if (!prev) return prev
      const patch = (arr: CommitteeReview[]) => arr.map((x) => (x.symbol === symbol ? { ...x, ai_memo: memo } : x))
      return {
        ...prev,
        new_ideas: patch(prev.new_ideas),
        holdings: patch(prev.holdings),
        ai: prev.ai ? { ...prev.ai, calls_today: prev.ai.calls_today + 1 } : prev.ai,
      }
    })
  }, [])

  const handlePolicyPatch = useCallback(async (patch: Partial<CioPolicy>) => {
    setSavingPolicy(true)
    try {
      const updated = await updateCioPolicy(patch)
      setData(updated)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Policy update failed')
    } finally {
      setSavingPolicy(false)
    }
  }, [])

  const list = useMemo(() => {
    const src = tab === 'holdings' ? data?.holdings ?? [] : data?.new_ideas ?? []
    return src.filter((r) => verdictFilter === 'ALL' || r.verdict === verdictFilter)
  }, [data, tab, verdictFilter])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-amber-500/30 bg-[#0C1324] p-10 text-center">
        <Users className="mx-auto h-8 w-8 animate-pulse text-amber-400" />
        <div className="mt-3 text-sm font-bold text-white">Convening the Investment Committee...</div>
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
  if (!data) return null

  const verdictOptions = tab === 'holdings' ? ['Add More', 'Hold', 'Trim', 'Exit'] : ['Approve Buy', 'Starter Position', 'Watchlist', 'Reject']
  const sc = data.agent_scorecard
  const cio = data.cio

  return (
    <div className="space-y-6">
      {/* ARTHA CENTRAL BRAIN (CIO ACTION PLAN) */}
      {cio && (
        <div className="rounded-2xl border border-cyan-500/35 bg-gradient-to-br from-[#071923] via-[#0C1426] to-[#110D22] p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-cyan-400/40 bg-cyan-500/15">
                <Brain className="h-5 w-5 text-cyan-300" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-extrabold tracking-tight text-white">Artha Central Brain · Today&apos;s CIO Plan</h2>
                  <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                    cio.stance === 'Defensive'
                      ? 'border-rose-400/50 bg-rose-500/20 text-rose-200'
                      : cio.stance.includes('Offense') || cio.stance === 'Offensive'
                        ? 'border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                        : 'border-amber-400/50 bg-amber-500/20 text-amber-200'
                  }`}>
                    {cio.stance}
                  </span>
                  <span className="rounded-full border border-yellow-400/35 bg-yellow-500/10 px-2 py-0.5 font-mono-num text-[10px] font-semibold text-yellow-200">
                    RL Regime: {cio.rl_chair.regime_label}
                  </span>
                </div>
                <p className="mt-1 text-sm font-bold text-cyan-100">{cio.headline}</p>
                <p className="mt-0.5 text-xs text-slate-400">{cio.stance_summary}</p>
              </div>
            </div>
            <button
              onClick={() => setShowPolicy((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/35 bg-cyan-500/10 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/20"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              {showPolicy ? 'Hide IPS Rules' : 'My IPS Rules'}
            </button>
          </div>

          {/* RL-Weighted Chair + Portfolio Health Strip */}
          <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="text-[10px] uppercase text-slate-400">RL-Weighted Chair Formula</div>
              <div className="mt-1 font-mono-num text-xs font-bold text-white">
                Bull {Math.round(cio.rl_chair.weights.bull * 100)}% · CFA {Math.round(cio.rl_chair.weights.cfa * 100)}% · Risk {Math.round(cio.rl_chair.weights.risk * 100)}% · Bear {Math.round(cio.rl_chair.weights.bear_inv * 100)}%
              </div>
              <div className="mt-0.5 text-[10px] text-slate-500">{cio.rl_chair.rationale}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="text-[10px] uppercase text-slate-400">Stock Count Goal</div>
              <div className="mt-1 font-mono-num text-sm font-black text-white">
                {cio.portfolio_snapshot.holdings_count} <span className="text-xs font-normal text-slate-400">→ target {cio.portfolio_snapshot.target_holdings_count}</span>
              </div>
              <div className="mt-0.5 text-[10px] text-cyan-300">Mode: {cio.policy.mode.toUpperCase()} · Cap {cio.policy.max_single_stock_pct}%/stock</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="text-[10px] uppercase text-slate-400">Swap Capital Freed</div>
              <div className="mt-1 font-mono-num text-sm font-black text-emerald-300">{fmtInr(cio.portfolio_snapshot.freed_capital_inr)}</div>
              <div className="mt-0.5 text-[10px] text-slate-500">
                Net stock delta: {cio.portfolio_snapshot.net_stock_count_delta} · Equity {fmtInr(cio.portfolio_snapshot.equity_total_inr)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/65 p-3">
              <div className="text-[10px] uppercase text-slate-400">Top RL-Trusted Engines</div>
              <div className="mt-1 flex flex-wrap gap-1">
                {cio.rl_chair.top_arms.map((a) => (
                  <span key={a.arm} className="rounded border border-yellow-500/30 bg-yellow-500/10 px-1.5 py-0.5 font-mono-num text-[10px] text-yellow-200">
                    {a.label} {a.weight_pct.toFixed(0)}%
                  </span>
                ))}
              </div>
              <div className="mt-0.5 text-[10px] text-slate-500">Excluded: {cio.policy.excluded_sectors.join(', ') || 'None'}</div>
            </div>
          </div>

          {/* Interactive IPS Rules Editor */}
          {showPolicy && (
            <div className="mt-4 rounded-xl border border-cyan-500/25 bg-slate-950/80 p-3.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-bold text-cyan-200">Personal Investment Policy (IPS) — Wired Directly Into the Central Brain</div>
                {savingPolicy && <span className="text-[11px] text-cyan-300">Recomputing Central Brain...</span>}
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-4">
                <div>
                  <div className="text-[10px] uppercase text-slate-400">Portfolio Mode</div>
                  <div className="mt-1 inline-flex rounded-lg border border-slate-800 bg-slate-900 p-0.5">
                    {(['consolidate', 'balanced', 'growth'] as const).map((m) => (
                      <button
                        key={m}
                        disabled={savingPolicy}
                        onClick={() => handlePolicyPatch({ mode: m })}
                        className={`rounded-md px-2.5 py-1 text-[11px] font-semibold capitalize ${cio.policy.mode === m ? 'bg-cyan-500/25 text-cyan-200' : 'text-slate-400 hover:text-slate-200'}`}
                      >
                        {m}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] uppercase text-slate-400">Target Stock Count</div>
                  <div className="mt-1 inline-flex items-center gap-1.5">
                    {[30, 45, 60].map((n) => (
                      <button
                        key={n}
                        disabled={savingPolicy}
                        onClick={() => handlePolicyPatch({ target_holdings_count: n })}
                        className={`rounded-md border px-2 py-1 font-mono-num text-[11px] font-semibold ${cio.policy.target_holdings_count === n ? 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200' : 'border-slate-800 bg-slate-900 text-slate-400'}`}
                      >
                        {n}
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] uppercase text-slate-400">Max Single Stock</div>
                  <div className="mt-1 inline-flex items-center gap-1.5">
                    {[4.0, 5.0, 6.0, 8.0].map((w) => (
                      <button
                        key={w}
                        disabled={savingPolicy}
                        onClick={() => handlePolicyPatch({ max_single_stock_pct: w })}
                        className={`rounded-md border px-2 py-1 font-mono-num text-[11px] font-semibold ${cio.policy.max_single_stock_pct === w ? 'border-cyan-400/50 bg-cyan-500/20 text-cyan-200' : 'border-slate-800 bg-slate-900 text-slate-400'}`}
                      >
                        {w}%
                      </button>
                    ))}
                  </div>
                </div>
              </div>
              <div className="mt-3">
                <div className="text-[10px] uppercase text-slate-400">Excluded Sectors (Click to toggle — Central Brain will never recommend buys here)</div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {cio.available_sectors.map((sec) => {
                    const active = cio.policy.excluded_sectors.includes(sec)
                    return (
                      <button
                        key={sec}
                        disabled={savingPolicy}
                        onClick={() => {
                          const next = active
                            ? cio.policy.excluded_sectors.filter((s) => s !== sec)
                            : [...cio.policy.excluded_sectors, sec]
                          handlePolicyPatch({ excluded_sectors: next })
                        }}
                        className={`rounded-lg border px-2 py-0.5 text-[11px] font-semibold transition ${
                          active
                            ? 'border-rose-400/50 bg-rose-500/20 text-rose-200'
                            : 'border-slate-800 bg-slate-900 text-slate-400 hover:border-slate-700'
                        }`}
                      >
                        {active ? `✕ ${sec}` : sec}
                      </button>
                    )
                  })}
                </div>
              </div>
            </div>
          )}

          {/* TWO-COLUMN EXECUTION PLAN: EXITS -> BUYS */}
          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Step 1: Exits / Trims */}
            <div className="rounded-xl border border-rose-500/25 bg-slate-950/65 p-3.5">
              <div className="flex items-center justify-between">
                <div className="text-xs font-extrabold uppercase tracking-wider text-rose-300">Step 1 · Exit / Trim Queue ({cio.exits.length})</div>
                <span className="font-mono-num text-[11px] text-rose-200">Frees {fmtInr(cio.portfolio_snapshot.freed_capital_inr)}</span>
              </div>
              <div className="mt-2.5 space-y-2">
                {cio.exits.map((e) => (
                  <div key={e.symbol} className="rounded-lg border border-slate-800/90 bg-slate-900/60 p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <button onClick={() => onSelectStock(e.symbol)} className="text-xs font-extrabold text-white hover:text-rose-300">{e.symbol}</button>
                        <span className="rounded border border-rose-500/40 bg-rose-500/15 px-1.5 py-0.5 text-[10px] font-bold text-rose-200">{e.action}</span>
                        <span className="font-mono-num text-[10px] text-slate-400">{e.qty} sh · ₹{e.price}</span>
                      </div>
                      <div className="text-right font-mono-num text-xs font-bold text-rose-200">
                        {fmtInr(e.est_value_inr)}
                        {e.pnl_pct !== null && <span className="ml-1.5 text-[10px] text-slate-400">({fmt(e.pnl_pct)})</span>}
                      </div>
                    </div>
                    <div className="mt-1 text-[11px] text-slate-400">{e.reason}</div>
                  </div>
                ))}
                {cio.exits.length === 0 && (
                  <div className="py-4 text-center text-xs text-slate-500">No urgent exits or trims today.</div>
                )}
              </div>
            </div>

            {/* Step 2: Deploy / Consolidate */}
            <div className="rounded-xl border border-emerald-500/25 bg-slate-950/65 p-3.5">
              <div className="flex items-center justify-between">
                <div className="text-xs font-extrabold uppercase tracking-wider text-emerald-300">Step 2 · Deploy / Consolidate ({cio.buys.length})</div>
                <span className="text-[11px] text-slate-400">Honors IPS + {cio.policy.max_single_stock_pct}% cap</span>
              </div>
              <div className="mt-2.5 space-y-2">
                {cio.buys.map((b) => (
                  <div
                    key={b.symbol}
                    className={`rounded-lg border p-2.5 ${
                      b.live_shock_veto
                        ? 'border-rose-500/50 bg-rose-950/25'
                        : 'border-slate-800/90 bg-slate-900/60'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <button onClick={() => onSelectStock(b.symbol)} className="text-xs font-extrabold text-white hover:text-emerald-300">{b.symbol}</button>
                        <span className={`rounded border px-1.5 py-0.5 text-[10px] font-bold ${
                          b.live_shock_veto
                            ? 'border-rose-400/60 bg-rose-500/25 text-rose-100'
                            : b.action === 'Optional New Idea'
                              ? 'border-sky-500/40 bg-sky-500/15 text-sky-200'
                              : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-200'
                        }`}>
                          {b.live_shock_veto ? 'LIVE SHOCK VETO' : b.action}
                        </span>
                        <span className="font-mono-num text-[10px] text-slate-400">₹{b.price} · Comp {b.composite.toFixed(0)}{b.aus != null ? ` · AUS ${b.aus.toFixed(0)}` : ''}</span>
                      </div>
                      <div className="font-mono-num text-xs font-bold text-emerald-300">{fmtInr(b.suggested_inr)}</div>
                    </div>
                    {b.live_shock_veto && (
                      <div className="mt-1.5 rounded border border-rose-500/35 bg-rose-950/40 px-2 py-1 text-[10px] text-rose-100">
                        <span className="font-bold">{b.live_shock_veto.day_chg_pct >= 0 ? '+' : ''}{b.live_shock_veto.day_chg_pct}% today ({b.live_shock_veto.rvol}× vol · {b.live_shock_veto.category}):</span>{' '}
                        {b.live_shock_veto.headline_reason}
                      </div>
                    )}
                    <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                      <span>{b.reason}</span>
                      <span className={`font-mono-num text-[10px] ${b.live_shock_veto ? 'font-bold text-rose-300' : 'text-cyan-300'}`}>{b.timing_note}</span>
                    </div>
                    {(b.stop_loss || b.target_price) && (
                      <div className="mt-1 font-mono-num text-[10px] text-slate-500">
                        SL <span className="text-rose-300">₹{b.stop_loss ?? '—'}</span> · Target <span className="text-emerald-300">₹{b.target_price ?? '—'}</span>
                        {b.owned && ` · Current weight ${b.position_weight_pct}%`}
                      </div>
                    )}
                  </div>
                ))}
                {cio.buys.length === 0 && (
                  <div className="py-4 text-center text-xs text-slate-500">Sit on cash today — no setups clear regime &amp; IPS filters.</div>
                )}
              </div>
            </div>
          </div>

          {/* Active Guardrails */}
          {cio.guardrails.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {cio.guardrails.map((g) => (
                <span key={g} className="rounded-lg border border-slate-800 bg-slate-950/75 px-2.5 py-1 text-[11px] text-slate-300">
                  {g}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="rounded-2xl border border-amber-500/30 bg-gradient-to-br from-[#1A1408] via-[#0E1325] to-[#090F1D] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-amber-400/40 bg-amber-500/15">
              <Gavel className="h-5 w-5 text-amber-300" />
            </div>
            <div>
              <h2 className="text-lg font-extrabold tracking-tight text-white">Investment Committee</h2>
              <p className="mt-0.5 max-w-3xl text-xs text-slate-400">
                Four analyst agents — Bull, Bear, CFA and Risk — argue every idea and every holding using Artha's live data; the Chair weighs them, applies vetoes and writes a memo.
                Every vote is graded on what the stock actually did next, and the Chair trades as bot #6 in the Paper Trading Arena.
              </p>
            </div>
          </div>
          <button
            onClick={() => load(true)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-amber-500/40 bg-amber-500/15 px-3.5 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Reconvening...' : 'Reconvene'}
          </button>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-8">
          {['Approve Buy', 'Starter Position', 'Watchlist', 'Reject', 'Add More', 'Hold', 'Trim', 'Exit'].map((v) => (
            <div key={v} className={`rounded-xl border p-2.5 ${VERDICT_STYLE[v]}`}>
              <div className="text-[10px] uppercase opacity-80">{v}</div>
              <div className="font-mono-num text-lg font-black">{data.counts[v] ?? 0}</div>
            </div>
          ))}
        </div>
        <p className="mt-2 text-[10px] text-slate-500">Session {data.session_date} · {data.reviewed} stocks reviewed (top Omni-ML, Fluid and Lead–Lag ideas, Young Niche radar and all your holdings).</p>
        <div className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-violet-500/30 bg-violet-950/15 px-2.5 py-1 text-[11px] text-violet-200">
          <Sparkles className="h-3 w-3" />
          {data.ai?.configured
            ? `AI memos on · ${data.ai.provider} ${data.ai.model} · ${data.ai.calls_today}/${data.ai.daily_cap} calls today · written only from the committee's own evidence; verdicts stay rule-based`
            : 'AI memos off — start the backend with OPENAI_API_KEY set to enable'}
        </div>
      </div>

      <div className="rounded-2xl border border-slate-800 bg-[#0C1324] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-[11px] font-semibold">
            {([
              ['new', `New Ideas (${data.new_ideas.length})`, TrendingUp],
              ['holdings', `My Holdings (${data.holdings.length})`, ShieldAlert],
              ['scorecard', 'Agent Track Record', Users],
            ] as const).map(([k, lbl, Icon]) => (
              <button
                key={k}
                onClick={() => {
                  setTab(k)
                  setVerdictFilter('ALL')
                }}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 transition ${tab === k ? 'bg-amber-500/20 text-amber-200' : 'text-slate-400 hover:text-slate-200'}`}
              >
                <Icon className="h-3 w-3" /> {lbl}
              </button>
            ))}
          </div>
          {tab !== 'scorecard' && (
            <div className="flex flex-wrap gap-1.5">
              {['ALL', ...verdictOptions].map((v) => (
                <button
                  key={v}
                  onClick={() => setVerdictFilter(v)}
                  className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold ${verdictFilter === v ? 'border-amber-400/50 bg-amber-500/20 text-amber-200' : 'border-slate-800 bg-slate-950/60 text-slate-400'}`}
                >
                  {v === 'ALL' ? 'All' : `${v} (${data.counts[v] ?? 0})`}
                </button>
              ))}
            </div>
          )}
        </div>

        {tab !== 'scorecard' ? (
          <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {list.map((r) => (
              <ReviewCard key={r.symbol} r={r} onSelectStock={onSelectStock} aiEnabled={!!data.ai?.configured} onMemo={handleMemo} />
            ))}
            {list.length === 0 && <div className="py-6 text-center text-xs text-slate-500">No stocks with this verdict.</div>}
          </div>
        ) : (
          <div className="mt-4 space-y-5">
            <p className="text-xs text-slate-400">
              {sc.total_votes.toLocaleString('en-IN')} votes over {sc.vote_days} session{sc.vote_days === 1 ? '' : 's'}. Returns are measured from the next open after each vote; results fill in after 5 and 10 sessions.
            </p>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-1.5 pr-2">Agent</th>
                  <th className="py-1.5 px-2">Conviction call</th>
                  <th className="py-1.5 px-2">Calls</th>
                  <th className="py-1.5 px-2">+5D avg / hit</th>
                  <th className="py-1.5 pl-2">+10D avg / hit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {sc.agents.map((a) => (
                  <tr key={a.agent}>
                    <td className={`py-1.5 pr-2 font-bold ${AGENT_STYLE[a.agent]?.color ?? 'text-white'}`}>{a.label}</td>
                    <td className="py-1.5 px-2 text-slate-400">{a.call}</td>
                    <td className="py-1.5 px-2 font-mono-num text-slate-300">{a.calls}</td>
                    <td className="py-1.5 px-2 font-mono-num">{a.n_5d ? `${fmt(a.avg_5d)} · ${a.hit_5d}%` : <span className="text-slate-600">pending</span>}</td>
                    <td className="py-1.5 pl-2 font-mono-num">{a.n_10d ? `${fmt(a.avg_10d)} · ${a.hit_10d}%` : <span className="text-slate-600">pending</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="py-1.5 pr-2">Chair verdict</th>
                  <th className="py-1.5 px-2">Calls</th>
                  <th className="py-1.5 px-2">+5D avg / hit</th>
                  <th className="py-1.5 pl-2">+10D avg / hit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {sc.verdicts.map((v) => (
                  <tr key={v.verdict}>
                    <td className="py-1.5 pr-2">
                      <span className={`rounded-md border px-2 py-0.5 text-[10px] font-bold ${VERDICT_STYLE[v.verdict] ?? ''}`}>{v.verdict}</span>
                      {['Reject', 'Exit', 'Trim'].includes(v.verdict) && <TrendingDown className="ml-1 inline h-3 w-3 text-slate-500" />}
                    </td>
                    <td className="py-1.5 px-2 font-mono-num text-slate-300">{v.calls}</td>
                    <td className="py-1.5 px-2 font-mono-num">{v.n_5d ? `${fmt(v.avg_5d)} · ${v.hit_5d}%` : <span className="text-slate-600">pending</span>}</td>
                    <td className="py-1.5 pl-2 font-mono-num">{v.n_10d ? `${fmt(v.avg_10d)} · ${v.hit_10d}%` : <span className="text-slate-600">pending</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="text-[10px] text-slate-500">For Bear, Reject, Trim and Exit calls, a "hit" means the stock fell afterwards.</p>
          </div>
        )}
      </div>
    </div>
  )
}
