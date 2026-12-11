import { useMemo, useState } from 'react'
import {
  CheckCircle2,
  Cpu,
  Database,
  Layers,
  RefreshCw,
  Search,
  Shield,
  Sparkles,
  Target,
  Zap,
} from 'lucide-react'
import type { OmniMlData, OmniMlItem } from '../types'

interface OmniMlPanelProps {
  data: OmniMlData | null
  loading: boolean
  onRefresh: () => void
  onSelectStock: (symbol: string) => void
}

type ActionFilter = 'all' | 'actionable' | 'strong' | 'pullback' | 'consensus' | 'avoid'
type OwnershipFilter = 'all' | 'owned' | 'new'

function actionBadgeCls(verdict: OmniMlItem['action_verdict']): string {
  if (verdict === 'Strong Buy') return 'border-emerald-400/50 bg-emerald-500/20 text-emerald-300'
  if (verdict === 'Buy on Pullback') return 'border-sky-400/50 bg-sky-500/20 text-sky-200'
  if (verdict === 'Accumulate') return 'border-teal-400/45 bg-teal-500/15 text-teal-200'
  if (verdict === 'Wait for Dip') return 'border-amber-400/45 bg-amber-500/15 text-amber-200'
  if (verdict === 'Avoid / Wait') return 'border-rose-500/40 bg-rose-500/15 text-rose-300'
  return 'border-slate-700 bg-slate-800 text-slate-300'
}

function fmtDelta(v: number): string {
  return `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`
}

export function OmniMlPanel({ data, loading, onRefresh, onSelectStock }: OmniMlPanelProps) {
  const [actionFilter, setActionFilter] = useState<ActionFilter>('all')
  const [ownershipFilter, setOwnershipFilter] = useState<OwnershipFilter>('all')
  const [excludeItRealty, setExcludeItRealty] = useState<boolean>(false)
  const [sectorFilter, setSectorFilter] = useState<string>('ALL')
  const [searchQuery, setSearchQuery] = useState<string>('')
  const [showAllRows, setShowAllRows] = useState<boolean>(false)

  const filtered = useMemo(() => {
    const raw = data?.items ?? []
    const q = searchQuery.trim().toLowerCase()
    const list = raw.filter((item) => {
      if (ownershipFilter === 'owned' && !item.is_owned) return false
      if (ownershipFilter === 'new' && item.is_owned) return false
      if (excludeItRealty) {
        const s = item.sector.toLowerCase()
        if (s.includes('tech') || s.includes('software') || s.includes('real')) return false
      }
      if (sectorFilter !== 'ALL' && item.sector !== sectorFilter) return false
      if (actionFilter === 'actionable' && !['Strong Buy', 'Buy on Pullback', 'Accumulate'].includes(item.action_verdict)) {
        return false
      }
      if (actionFilter === 'strong' && item.action_verdict !== 'Strong Buy') return false
      if (actionFilter === 'pullback' && item.action_verdict !== 'Buy on Pullback') return false
      if (actionFilter === 'consensus' && item.engines_agreeing < 4) return false
      if (actionFilter === 'avoid' && item.action_verdict !== 'Avoid / Wait') return false
      if (q && !item.symbol.toLowerCase().includes(q) && !item.company_name.toLowerCase().includes(q) && !item.sector.toLowerCase().includes(q)) {
        return false
      }
      return true
    })
    // When inspecting Avoid / Wait, surface the weakest / riskiest stocks first
    if (actionFilter === 'avoid') {
      list.sort((a, b) => a.omni_win_prob_pct - b.omni_win_prob_pct || a.engines_agreeing - b.engines_agreeing)
    }
    return list
  }, [data, ownershipFilter, excludeItRealty, sectorFilter, actionFilter, searchQuery])

  if (loading && !data) {
    return (
      <div className="rounded-2xl border border-emerald-500/30 bg-[#0B101D] p-10 text-center">
        <Cpu className="mx-auto mb-3 h-8 w-8 animate-pulse text-emerald-400" />
        <h3 className="text-base font-bold text-white">Running 2-Layer Unified Omni-ML Meta-Predictor...</h3>
        <p className="mt-1 text-xs text-slate-400">
          Fusing 50-feature 3-model ensemble with qtmath Quant, Time-Series HMM/Seasonality, CFA Forensics, Smart Money &amp; Buzz...
        </p>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-8 text-center">
        <p className="text-sm text-slate-300">Omni-ML Meta-Predictor not computed yet.</p>
        <button
          onClick={onRefresh}
          className="mt-3 inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Compute Omni-ML
        </button>
      </div>
    )
  }

  const { architecture: arch, summary } = data
  const top3 = filtered.slice(0, 3)

  return (
    <div className="space-y-6">
      {/* ARCHITECTURE & SELF-LEARNING HEADER BANNER */}
      <div className="rounded-2xl border border-emerald-500/35 bg-gradient-to-br from-[#0B1926] via-[#0D1326] to-[#090E1B] p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-emerald-400/45 bg-emerald-500/15">
              <Cpu className="h-5 w-5 text-emerald-300" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold tracking-tight text-white">Unified Omni-ML Meta-Predictor</h2>
                <span className="rounded-full border border-emerald-400/40 bg-emerald-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-emerald-200">
                  All 7 Engines · Zero Look-Ahead 2-Layer Stack
                </span>
                {summary.live_candles_synced !== undefined && summary.live_candles_synced > 0 && (
                  <span className="rounded-full border border-sky-400/40 bg-sky-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-sky-200">
                    Live Candles Synced ({summary.live_candles_synced} stocks
                    {summary.live_candle_as_of ? ` · ${summary.live_candle_as_of}` : ''})
                  </span>
                )}
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                ONE unified win probability per stock fusing our 50-feature causal 3-model ensemble with qtmath Quant, Smart Money FII/MF flows, CFA forensics, Time-Series seasonality/HMM &amp; Anti-Hype Buzz.
              </p>
            </div>
          </div>

          <button
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/45 bg-emerald-500/15 px-3.5 py-2 text-xs font-bold text-emerald-200 transition hover:bg-emerald-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Fusing 7 Engines...' : 'Refresh Omni-ML'}
          </button>
        </div>

        {/* 3-LAYER STACK PROOF CARDS */}
        <div className="mt-4 grid grid-cols-1 gap-3 lg:grid-cols-3">
          <div className="rounded-xl border border-violet-500/25 bg-violet-950/15 p-3.5">
            <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-violet-300">
              <span className="flex items-center gap-1.5">
                <Layers className="h-3.5 w-3.5" /> Layer 1 · Causal Point-in-Time ML
              </span>
              <span className="font-mono-num text-emerald-300">
                AUC {arch.layer1_oos_auc !== null ? arch.layer1_oos_auc.toFixed(3) : '—'}
              </span>
            </div>
            <div className="mt-1 text-xs font-bold text-white">{arch.layer1_name}</div>
            <div className="mt-1 font-mono-num text-[11px] text-slate-400">
              OOS Win <strong className="text-emerald-300">{arch.layer1_oos_win_pct ?? '—'}%</strong> vs {arch.layer1_base_rate_pct}% base · PF{' '}
              <strong className="text-sky-300">{arch.layer1_profit_factor ?? '—'}x</strong> · PSR {arch.layer1_psr_pct ?? '—'}%
            </div>
          </div>

          <div className="rounded-xl border border-emerald-500/25 bg-emerald-950/15 p-3.5">
            <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-emerald-300">
              <span className="flex items-center gap-1.5">
                <Zap className="h-3.5 w-3.5" /> Layer 2 · Log-Odds Meta-Stacker
              </span>
              <span className="font-mono-num text-emerald-200">{summary.total_scored} Stocks Scored</span>
            </div>
            <div className="mt-1 text-xs font-bold text-white">{arch.layer2_name}</div>
            <div className="mt-1 font-mono-num text-[11px] text-slate-400">
              <strong className="text-emerald-300">{summary.strong_buy_count}</strong> Strong Buy ·{' '}
              <strong className="text-sky-300">{summary.pullback_buy_count}</strong> Pullback ·{' '}
              <strong className="text-rose-300">{summary.avoid_count ?? 0}</strong> Avoid ·{' '}
              <strong className="text-amber-300">{summary.owned_count ?? 0}</strong> Portfolio
            </div>
          </div>

          <div className="rounded-xl border border-cyan-500/25 bg-cyan-950/15 p-3.5">
            <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-cyan-300">
              <span className="flex items-center gap-1.5">
                <Database className="h-3.5 w-3.5" /> Layer 3 · Self-Learning Feature Store
              </span>
              <span className="font-mono-num text-cyan-200">
                {arch.layer3_feature_store.days_logged} / {arch.layer3_feature_store.target_days_for_meta_train}d
              </span>
            </div>
            <div className="mt-1 text-xs font-bold text-white">{arch.layer3_feature_store.mode}</div>
            <div className="mt-1 font-mono-num text-[11px] text-slate-400">
              {arch.layer3_feature_store.total_snapshots.toLocaleString('en-IN')} daily snapshots persisted in SQLite ({data.compute_sec}s)
            </div>
          </div>
        </div>
      </div>

      {/* FILTER BAR */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-[#0B101D] p-3.5">
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              ['all', `All (${data.items.length})`, 'emerald'],
              ['actionable', 'Actionable Buys', 'emerald'],
              ['strong', `Strong Buy (${summary.strong_buy_count})`, 'emerald'],
              ['pullback', `Buy Pullback (${summary.pullback_buy_count})`, 'sky'],
              ['consensus', `4+ Engines (${summary.high_consensus_count})`, 'amber'],
              ['avoid', `Avoid / Wait (${summary.avoid_count ?? 0})`, 'rose'],
            ] as const
          ).map(([id, lbl, tone]) => (
            <button
              key={id}
              onClick={() => setActionFilter(id)}
              className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                actionFilter === id
                  ? tone === 'rose'
                    ? 'border border-rose-400/55 bg-rose-500/20 text-rose-200'
                    : tone === 'sky'
                      ? 'border border-sky-400/50 bg-sky-500/20 text-sky-200'
                      : tone === 'amber'
                        ? 'border border-amber-400/50 bg-amber-500/20 text-amber-200'
                        : 'border border-emerald-400/50 bg-emerald-500/20 text-emerald-200'
                  : tone === 'rose'
                    ? 'border border-rose-500/25 bg-rose-950/15 text-rose-300/80 hover:text-rose-200'
                    : 'border border-slate-800 bg-slate-950 text-slate-400 hover:text-white'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          {/* 3-Way Ownership Filter: All / My Portfolio Only / New Ideas Only */}
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5">
            {(
              [
                ['all', 'All'],
                ['owned', `My Portfolio (${summary.owned_count ?? 0})`],
                ['new', 'New Only'],
              ] as const
            ).map(([id, lbl]) => (
              <button
                key={id}
                onClick={() => setOwnershipFilter(id)}
                className={`rounded-md px-2.5 py-1 text-xs font-semibold transition ${
                  ownershipFilter === id
                    ? id === 'owned'
                      ? 'bg-sky-500/25 text-sky-200'
                      : 'bg-emerald-500/20 text-emerald-200'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-slate-200">
            <input
              type="checkbox"
              checked={excludeItRealty}
              onChange={(e) => setExcludeItRealty(e.target.checked)}
              className="accent-emerald-500"
            />
            Excl. IT &amp; Realty
          </label>
          <select
            value={sectorFilter}
            onChange={(e) => setSectorFilter(e.target.value)}
            className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-200 focus:border-emerald-400 focus:outline-none"
          >
            <option value="ALL">All Sectors ({summary.sectors.length})</option>
            {summary.sectors.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search symbol..."
              className="w-36 rounded-lg border border-slate-800 bg-slate-950 py-1.5 pl-8 pr-2.5 text-xs text-white placeholder:text-slate-500 focus:border-emerald-400 focus:outline-none"
            />
          </div>
        </div>
      </div>

      {/* TOP 3 UNIFIED OMNI-ML CONVICTION (OR AVOID ALERT) CARDS */}
      {top3.length > 0 && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {top3.map((item, idx) => {
            const isAvoidMode = actionFilter === 'avoid' || item.action_verdict === 'Avoid / Wait'
            return (
              <button
                key={item.symbol}
                onClick={() => onSelectStock(item.symbol)}
                className={`group flex flex-col justify-between rounded-2xl border p-4 text-left transition hover:shadow-xl ${
                  isAvoidMode
                    ? 'border-rose-500/45 bg-gradient-to-b from-rose-950/25 via-[#171222] to-[#0B101D] hover:border-rose-400'
                    : idx === 0
                      ? 'border-emerald-400/50 bg-gradient-to-b from-emerald-950/25 via-[#101829] to-[#0B101D] hover:border-emerald-300'
                      : 'border-slate-800 bg-gradient-to-b from-[#101729] to-[#0B101D] hover:border-emerald-500/45'
                }`}
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono-num text-[11px] font-black ${
                            isAvoidMode ? 'bg-rose-500 text-white' : 'bg-emerald-400 text-slate-950'
                          }`}
                        >
                          #{idx + 1}
                        </span>
                        <span className="text-base font-extrabold text-white group-hover:text-emerald-300">
                          {item.symbol}
                        </span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                          {item.index_tier}
                        </span>
                        {item.is_owned && (
                          <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[9px] font-bold text-sky-300">
                            Owned
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 truncate text-[11px] text-slate-400">
                        {item.company_name} · {item.sector}
                      </div>
                    </div>

                    <div className="text-right font-mono-num">
                      <div className={`text-2xl font-black leading-none ${isAvoidMode ? 'text-rose-400' : 'text-emerald-300'}`}>
                        {item.omni_win_prob_pct.toFixed(1)}%
                      </div>
                      <div className="mt-0.5 text-[9px] uppercase tracking-wider text-slate-400">
                        Omni Win ({item.omni_edge_pct >= 0 ? '+' : ''}
                        {item.omni_edge_pct.toFixed(1)}%)
                      </div>
                    </div>
                  </div>

                {/* Action + Consensus Strip */}
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                  <span className={`rounded-full border px-2.5 py-0.5 text-[10px] font-bold ${actionBadgeCls(item.action_verdict)}`}>
                    {item.action_verdict}
                  </span>
                  <span className="inline-flex items-center gap-1 font-mono-num text-[11px] font-bold text-amber-300">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                    {item.engines_agreeing}/7 Engines Agree
                  </span>
                </div>

                {/* Transparent Probability Waterfall */}
                <div className="mt-3 rounded-xl border border-slate-800/90 bg-slate-950/70 p-2.5 font-mono-num text-[10px]">
                  <div className="mb-1.5 flex items-center justify-between text-[9px] uppercase tracking-wider text-slate-400">
                    <span>Log-Odds Attribution Waterfall</span>
                    <span className="text-emerald-300">Kelly {item.omni_kelly_pct.toFixed(1)}% (₹{item.suggested_rs_per_1l.toLocaleString('en-IN')}/1L)</span>
                  </div>
                  <div className="grid grid-cols-3 gap-1.5">
                    <div className="rounded bg-slate-900 px-1.5 py-1">
                      <div className="text-[9px] text-slate-400">L1 ML</div>
                      <div className="font-bold text-violet-300">{item.waterfall.layer1_ml_pct.toFixed(1)}%</div>
                    </div>
                    <div className="rounded bg-slate-900 px-1.5 py-1">
                      <div className="text-[9px] text-slate-400">Quant</div>
                      <div className={`font-bold ${item.waterfall.quant_delta_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {fmtDelta(item.waterfall.quant_delta_pct)}
                      </div>
                    </div>
                    <div className="rounded bg-slate-900 px-1.5 py-1">
                      <div className="text-[9px] text-slate-400">Smart $</div>
                      <div className={`font-bold ${item.waterfall.smart_money_delta_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {fmtDelta(item.waterfall.smart_money_delta_pct)}
                      </div>
                    </div>
                    <div className="rounded bg-slate-900 px-1.5 py-1">
                      <div className="text-[9px] text-slate-400">CFA</div>
                      <div className={`font-bold ${item.waterfall.cfa_delta_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {fmtDelta(item.waterfall.cfa_delta_pct)}
                      </div>
                    </div>
                    <div className="rounded bg-slate-900 px-1.5 py-1">
                      <div className="text-[9px] text-slate-400">TS/Sec</div>
                      <div className={`font-bold ${item.waterfall.ts_sector_delta_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {fmtDelta(item.waterfall.ts_sector_delta_pct)}
                      </div>
                    </div>
                    <div className="rounded bg-slate-900 px-1.5 py-1">
                      <div className="text-[9px] text-slate-400">Buzz/RSI</div>
                      <div className={`font-bold ${item.waterfall.buzz_risk_delta_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {fmtDelta(item.waterfall.buzz_risk_delta_pct)}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Key Signals Chips */}
                {item.key_signals.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-1">
                    {item.key_signals.slice(0, 3).map((sig) => (
                      <span
                        key={sig}
                        className="rounded border border-slate-800 bg-slate-900/90 px-1.5 py-0.5 text-[10px] text-slate-300"
                      >
                        {sig}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {/* Execution Footer */}
              <div className="mt-3 flex items-center justify-between border-t border-slate-800/70 pt-2.5 font-mono-num text-[10px]">
                <div className="flex items-center gap-2 text-slate-300">
                  <span className="inline-flex items-center gap-0.5 text-emerald-400">
                    <Target className="h-3 w-3" /> +{item.expected_swing_pct.toFixed(1)}%
                  </span>
                  <span className="inline-flex items-center gap-0.5 text-rose-400">
                    <Shield className="h-3 w-3" /> ₹{item.stop_loss.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                  </span>
                  <span className="text-sky-300">1:{item.risk_reward.toFixed(1)}</span>
                </div>
                <span className="truncate font-sans text-[10px] font-semibold text-emerald-300">
                  {item.entry_style}
                </span>
              </div>
            </button>
            )
          })}
        </div>
      )}

      {/* FULL UNIFIED OMNI-ML LEADERBOARD TABLE */}
      <div className="rounded-2xl border border-slate-800 bg-[#0B101D] p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-bold text-white">
              All {filtered.length} Unified Omni-ML Signals (NIFTY 100 + Dark Horses)
            </h3>
          </div>
          <span className="text-[11px] text-slate-400">
            Click any row to open full Chart, CFA, Smart Money &amp; Quant Drawer
          </span>
        </div>

        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-2">#</th>
                <th className="py-2 pr-3">Stock / Sector</th>
                <th className="py-2 px-2">Action / Entry</th>
                <th className="py-2 px-2 text-right">Omni Win %</th>
                <th className="py-2 px-2 text-center">Consensus</th>
                <th className="py-2 px-2 text-right">L1 ML → Δ</th>
                <th className="py-2 px-2 text-right">EV / Kelly</th>
                <th className="py-2 px-2 text-right">LTP / SL / R:R</th>
                <th className="py-2 pl-2">Top Fused Drivers</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-mono-num">
              {(showAllRows ? filtered : filtered.slice(0, 25)).map((item, idx) => {
                const totalMetaDelta = item.omni_win_prob_pct - item.waterfall.layer1_ml_pct
                return (
                  <tr
                    key={item.symbol}
                    onClick={() => onSelectStock(item.symbol)}
                    className="cursor-pointer transition hover:bg-slate-800/40"
                  >
                    <td className="py-2.5 pr-2 text-slate-500">{idx + 1}</td>
                    <td className="py-2.5 pr-3 font-sans">
                      <div className="flex items-center gap-1.5">
                        <span className="font-bold text-sky-300 hover:underline">{item.symbol}</span>
                        {item.is_dark_horse && (
                          <span className="rounded bg-fuchsia-500/20 px-1.5 py-0.2 text-[9px] font-bold text-fuchsia-300">
                            DH
                          </span>
                        )}
                        {item.is_owned && (
                          <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1 py-0.2 text-[9px] font-bold text-sky-300">
                            Owned
                          </span>
                        )}
                        {item.cfa_grade && (
                          <span className="rounded bg-cyan-500/15 px-1 text-[9px] font-bold text-cyan-300">
                            {item.cfa_grade}
                          </span>
                        )}
                      </div>
                      <div className="max-w-[180px] truncate text-[10px] text-slate-500">{item.sector}</div>
                    </td>
                    <td className="py-2.5 px-2 font-sans">
                      <span className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-bold ${actionBadgeCls(item.action_verdict)}`}>
                        {item.action_verdict}
                      </span>
                      <div className="mt-0.5 text-[10px] text-slate-400">{item.serial_regime}</div>
                    </td>
                    <td className="py-2.5 px-2 text-right">
                      <div
                        className={`text-sm font-extrabold ${
                          item.omni_win_prob_pct >= 60
                            ? 'text-emerald-400'
                            : item.omni_win_prob_pct >= 50
                              ? 'text-sky-300'
                              : 'text-slate-300'
                        }`}
                      >
                        {item.omni_win_prob_pct.toFixed(1)}%
                      </div>
                      <div className={`text-[10px] ${item.omni_edge_pct >= 0 ? 'text-emerald-400/80' : 'text-rose-400/80'}`}>
                        {item.omni_edge_pct >= 0 ? '+' : ''}
                        {item.omni_edge_pct.toFixed(1)}% edge
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-center">
                      <span
                        className={`rounded-md px-2 py-0.5 font-bold ${
                          item.engines_agreeing >= 4
                            ? 'bg-emerald-500/20 text-emerald-300'
                            : item.engines_agreeing >= 3
                              ? 'bg-amber-500/15 text-amber-200'
                              : 'bg-slate-800 text-slate-400'
                        }`}
                      >
                        {item.engines_agreeing}/7
                      </span>
                    </td>
                    <td className="py-2.5 px-2 text-right text-[11px]">
                      <div className="text-violet-300">{item.waterfall.layer1_ml_pct.toFixed(1)}%</div>
                      <div className={`text-[10px] ${totalMetaDelta >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {totalMetaDelta >= 0 ? '+' : ''}
                        {totalMetaDelta.toFixed(1)}% L2
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right">
                      <div className={`font-bold ${item.omni_ev_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {item.omni_ev_pct >= 0 ? '+' : ''}
                        {item.omni_ev_pct.toFixed(2)}%
                      </div>
                      <div className="text-[10px] text-indigo-300">Kelly {item.omni_kelly_pct.toFixed(1)}%</div>
                    </td>
                    <td className="py-2.5 px-2 text-right text-[11px]">
                      <div className="font-bold text-white">₹{item.price.toLocaleString('en-IN', { maximumFractionDigits: 1 })}</div>
                      <div className="text-[10px] text-slate-400">
                        SL ₹{item.stop_loss.toLocaleString('en-IN', { maximumFractionDigits: 0 })} · 1:{item.risk_reward.toFixed(1)}
                      </div>
                    </td>
                    <td className="py-2.5 pl-2 font-sans text-[11px] text-slate-300">
                      <div className="max-w-[240px] truncate">
                        {item.key_signals.length > 0 ? item.key_signals.slice(0, 2).join(' · ') : item.setup_type}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>

        {filtered.length > 25 && (
          <button
            onClick={() => setShowAllRows((v) => !v)}
            className="mt-3 text-xs font-semibold text-emerald-300 hover:text-emerald-200"
          >
            {showAllRows ? 'Show Top 25' : `Show All ${filtered.length} Unified Signals`}
          </button>
        )}
      </div>

      <p className="text-[10px] text-slate-500">
        Unified Omni-ML combines a 50-feature causal 3-model ensemble (Layer 1) with orthogonal Bayesian log-odds updates across Quant, Smart Money, CFA, Time-Series &amp; Buzz (Layer 2), while logging daily snapshots to SQLite (Layer 3). Quantitative research model only — not SEBI-registered investment advice.
      </p>
    </div>
  )
}
