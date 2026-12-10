import { useMemo, useState } from 'react'
import {
  Trophy,
  Sliders,
  ShieldCheck,
  RefreshCw,
  ChevronRight,
  Sparkles,
  Target,
  Shield,
} from 'lucide-react'
import type { MasterRankData, MasterRankItem } from '../types'

interface PillarWeights {
  chart: number
  rr: number
  quality: number
  ml: number
  quant: number
  sector: number
  fit: number
  sentiment: number
}

const PRESETS: { id: string; label: string; desc: string; weights: PillarWeights }[] = [
  {
    id: 'balanced',
    label: 'Balanced Quant',
    desc: '19% Chart · 16% R:R · 16% Quality · 14% ML · 12% Quant · 8% Sector · 8% Fit · 7% Buzz',
    weights: { chart: 19, rr: 16, quality: 16, ml: 14, quant: 12, sector: 8, fit: 8, sentiment: 7 },
  },
  {
    id: 'rr',
    label: 'Max Risk : Reward',
    desc: 'Asymmetric swing upside + Kelly quant edge',
    weights: { chart: 16, rr: 30, quality: 14, ml: 12, quant: 10, sector: 6, fit: 6, sentiment: 6 },
  },
  {
    id: 'momentum',
    label: 'AI + Quant + Sector',
    desc: 'Leading sectors + AI ML + qtmath PSR & Vol Squeeze',
    weights: { chart: 14, rr: 10, quality: 12, ml: 20, quant: 18, sector: 14, fit: 4, sentiment: 8 },
  },
  {
    id: 'quality',
    label: 'Blue-Chip Quality',
    desc: 'Strongest Screener results & reputation',
    weights: { chart: 16, rr: 12, quality: 32, ml: 10, quant: 10, sector: 6, fit: 8, sentiment: 6 },
  },
  {
    id: 'diversify',
    label: 'Portfolio Diversifier',
    desc: 'Prioritize fresh underweight sectors',
    weights: { chart: 16, rr: 12, quality: 16, ml: 10, quant: 10, sector: 8, fit: 22, sentiment: 6 },
  },
]

interface MasterLeaderboardProps {
  data: MasterRankData | null
  loading: boolean
  onRefresh: () => void
  selectedSymbol: string | null
  onSelectStock: (symbol: string) => void
}

function quadChip(q: string): string {
  if (q === 'Leading') return 'text-emerald-300 bg-emerald-500/15 border-emerald-500/35'
  if (q === 'Improving') return 'text-sky-300 bg-sky-500/15 border-sky-500/35'
  if (q === 'Weakening') return 'text-amber-300 bg-amber-500/15 border-amber-500/35'
  if (q === 'Lagging') return 'text-rose-300 bg-rose-500/15 border-rose-500/35'
  return 'text-slate-400 bg-slate-800 border-slate-700'
}

function PillarTinyBar({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div>
      <div className="flex justify-between text-[9px] text-slate-400 font-mono-num">
        <span>{label}</span>
        <span className="text-slate-200 font-semibold">{value.toFixed(0)}</span>
      </div>
      <div className="mt-0.5 h-1 w-full overflow-hidden rounded-full bg-slate-800">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.min(100, value)}%` }} />
      </div>
    </div>
  )
}

export function MasterLeaderboard({
  data,
  loading,
  onRefresh,
  selectedSymbol,
  onSelectStock,
}: MasterLeaderboardProps) {
  const [presetId, setPresetId] = useState<string>('balanced')
  const [weights, setWeights] = useState<PillarWeights>(PRESETS[0].weights)
  const [showSliders, setShowSliders] = useState<boolean>(false)

  // Safety Gate Filters
  const [strictGates, setStrictGates] = useState<boolean>(true)
  const [freshOnly, setFreshOnly] = useState<boolean>(true)
  const [skipOverweight, setSkipOverweight] = useState<boolean>(false)
  const [leadingSectorsOnly, setLeadingSectorsOnly] = useState<boolean>(false)

  const applyPreset = (id: string) => {
    const found = PRESETS.find((p) => p.id === id)
    if (found) {
      setPresetId(id)
      setWeights({ ...found.weights })
    }
  }

  const updateWeight = (k: keyof PillarWeights, val: number) => {
    setPresetId('custom')
    setWeights((w) => ({ ...w, [k]: val }))
  }

  const weightSum =
    weights.chart + weights.rr + weights.quality + weights.ml + weights.quant + weights.sector + weights.fit + weights.sentiment || 1

  const ranked = useMemo(() => {
    const raw = data?.items ?? []
    const scored = raw
      .filter((item) => {
        if (strictGates && !item.gates.passes_strict) return false
        if (freshOnly && item.is_owned) return false
        if (skipOverweight && item.is_overweight_sector) return false
        if (leadingSectorsOnly && item.sector_quadrant !== 'Leading' && item.sector_quadrant !== 'Improving') {
          return false
        }
        return true
      })
      .map((item) => {
        const pSent = item.pillars.sentiment ?? 55
        const pQuant = item.pillars.quant ?? 55
        const dynamicScore =
          (weights.chart * item.pillars.chart +
            weights.rr * item.pillars.rr +
            weights.quality * item.pillars.quality +
            weights.ml * item.pillars.ml +
            weights.quant * pQuant +
            weights.sector * item.pillars.sector +
            weights.fit * item.pillars.fit +
            weights.sentiment * pSent) /
          weightSum
        return {
          ...item,
          live_master_score: Math.round(dynamicScore * 10) / 10,
        }
      })

    scored.sort((a, b) => b.live_master_score - a.live_master_score || b.risk_reward - a.risk_reward)
    return scored
  }, [data, strictGates, freshOnly, skipOverweight, leadingSectorsOnly, weights, weightSum])

  const top3 = ranked.slice(0, 3)

  return (
    <section
      id="master-leaderboard-section"
      className="rounded-2xl border border-amber-500/30 bg-gradient-to-b from-[#161526] via-[#0E1322] to-[#0B101D] p-4 sm:p-5 shadow-2xl shadow-black/40"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-amber-400/40 bg-gradient-to-br from-amber-500/25 via-emerald-500/15 to-sky-500/20">
            <Trophy className="h-5 w-5 text-amber-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-extrabold text-white sm:text-lg">
                Master Buy-Next Leaderboard (All 7 Engines Fused)
              </h2>
              <span className="rounded-full border border-amber-500/35 bg-amber-500/15 px-2.5 py-0.5 font-mono-num text-[10px] font-bold text-amber-200">
                {ranked.length} Ranked
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Combines Chart+Weekly MTF · Risk:Reward · Screener Quality · AI ML Edge · Sector Rotation · Portfolio Fit
              · Live News &amp; Broker Buzz
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setShowSliders((s) => !s)}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
              showSliders
                ? 'border-amber-400/50 bg-amber-500/15 text-amber-200'
                : 'border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800'
            }`}
          >
            <Sliders className="h-3.5 w-3.5" />
            Tune Weights
          </button>

          <button
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Sync
          </button>
        </div>
      </div>

      {/* Strategy Presets + Hard Safety Gate Toggles */}
      <div className="mt-4 flex flex-col gap-3 border-t border-slate-800/80 pt-3.5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Preset:</span>
          {PRESETS.map((p) => (
            <button
              key={p.id}
              onClick={() => applyPreset(p.id)}
              title={p.desc}
              className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                presetId === p.id
                  ? 'border border-amber-400/50 bg-amber-500/20 text-amber-200'
                  : 'border border-slate-800 bg-slate-900/70 text-slate-400 hover:text-slate-200'
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs">
          <label className="inline-flex cursor-pointer items-center gap-1.5 font-medium text-emerald-300">
            <input
              type="checkbox"
              checked={strictGates}
              onChange={(e) => setStrictGates(e.target.checked)}
              className="h-3.5 w-3.5 accent-emerald-500"
            />
            <ShieldCheck className="h-3.5 w-3.5" />
            Strict Safety Gates
          </label>
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-slate-200">
            <input
              type="checkbox"
              checked={freshOnly}
              onChange={(e) => setFreshOnly(e.target.checked)}
              className="h-3.5 w-3.5 accent-sky-500"
            />
            Fresh Buys Only
          </label>
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-slate-300">
            <input
              type="checkbox"
              checked={skipOverweight}
              onChange={(e) => setSkipOverweight(e.target.checked)}
              className="h-3.5 w-3.5 accent-amber-500"
            />
            Skip Overweight Sectors
          </label>
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-slate-300">
            <input
              type="checkbox"
              checked={leadingSectorsOnly}
              onChange={(e) => setLeadingSectorsOnly(e.target.checked)}
              className="h-3.5 w-3.5 accent-teal-500"
            />
            Leading/Improving Sectors
          </label>
        </div>
      </div>

      {/* Custom Weight Sliders (Collapsible) */}
      {showSliders && (
        <div className="mt-3 grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 sm:grid-cols-4 lg:grid-cols-8">
          {(
            [
              ['chart', 'Chart + Weekly', 'text-sky-400'],
              ['rr', 'Risk : Reward', 'text-emerald-400'],
              ['quality', 'Results & Rep', 'text-teal-300'],
              ['ml', 'AI ML Edge', 'text-violet-300'],
              ['quant', 'qtmath Quant', 'text-cyan-300'],
              ['sector', 'Sector Rotation', 'text-amber-300'],
              ['fit', 'Portfolio Fit', 'text-indigo-300'],
              ['sentiment', 'News & Buzz', 'text-orange-300'],
            ] as const
          ).map(([k, lbl, clr]) => (
            <label key={k} className="block">
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-300">{lbl}</span>
                <span className={`font-mono-num font-bold ${clr}`}>
                  {Math.round((weights[k] / weightSum) * 100)}%
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={50}
                step={5}
                value={weights[k]}
                onChange={(e) => updateWeight(k, Number(e.target.value))}
                className="mt-1 h-1.5 w-full cursor-pointer accent-amber-400"
              />
            </label>
          ))}
        </div>
      )}

      {/* Top 3 Master Ranked Podium Cards */}
      {top3.length > 0 && (
        <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-3">
          {top3.map((stock, idx) => (
            <button
              key={stock.symbol}
              onClick={() => onSelectStock(stock.symbol)}
              className={`group relative flex flex-col justify-between overflow-hidden rounded-2xl border p-4 text-left transition hover:shadow-xl ${
                idx === 0
                  ? 'border-amber-400/50 bg-gradient-to-b from-amber-500/12 via-[#121728] to-[#0B101D] hover:border-amber-300'
                  : 'border-slate-800 bg-gradient-to-b from-[#11182B] to-[#0B101D] hover:border-emerald-400/50'
              }`}
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`inline-flex h-6 w-7 items-center justify-center rounded-md font-mono-num text-xs font-extrabold ${
                          idx === 0
                            ? 'bg-amber-400 text-slate-950'
                            : idx === 1
                              ? 'bg-slate-300 text-slate-950'
                              : 'bg-amber-700/80 text-amber-100'
                        }`}
                      >
                        #{idx + 1}
                      </span>
                      <span className="text-base font-extrabold text-white group-hover:text-amber-300 transition">
                        {stock.symbol}
                      </span>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                        {stock.index_tier}
                      </span>
                      {stock.is_owned && (
                        <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
                          Owned
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 line-clamp-1 text-xs text-slate-400">
                      {stock.company_name} · {stock.sector}
                    </p>
                  </div>

                  <div className="text-right font-mono-num">
                    <div className="text-2xl font-black text-amber-300 leading-none">
                      {stock.live_master_score.toFixed(1)}
                    </div>
                    <div className="mt-0.5 text-[9px] uppercase tracking-wider text-slate-400">Master Score</div>
                  </div>
                </div>

                {/* Swing Plan Strip */}
                <div className="mt-3 grid grid-cols-3 gap-2 rounded-xl border border-slate-800/80 bg-slate-950/65 p-2.5 font-mono-num">
                  <div>
                    <div className="flex items-center gap-1 text-[10px] text-slate-400">
                      <Target className="h-3 w-3 text-emerald-400" /> Target
                    </div>
                    <div className="text-xs font-bold text-emerald-400">+{stock.expected_swing_pct.toFixed(1)}%</div>
                    <div className="text-[10px] text-slate-400">₹{stock.target_1.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</div>
                  </div>
                  <div>
                    <div className="flex items-center gap-1 text-[10px] text-slate-400">
                      <Shield className="h-3 w-3 text-rose-400" /> Stop Loss
                    </div>
                    <div className="text-xs font-bold text-rose-400">-{stock.stop_loss_pct.toFixed(1)}%</div>
                    <div className="text-[10px] text-slate-400">₹{stock.stop_loss.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-slate-400">Risk : Reward</div>
                    <div className="text-xs font-extrabold text-sky-300">1 : {stock.risk_reward.toFixed(1)}</div>
                    <div className="text-[10px] text-slate-400">CMP ₹{stock.price.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</div>
                  </div>
                </div>

                {/* 8-Pillar Mini Breakdown */}
                <div className="mt-3 grid grid-cols-4 gap-x-2.5 gap-y-2">
                  <PillarTinyBar label="Chart+W" value={stock.pillars.chart} color="bg-sky-400" />
                  <PillarTinyBar label="R:R" value={stock.pillars.rr} color="bg-emerald-400" />
                  <PillarTinyBar label="Quality" value={stock.pillars.quality} color="bg-teal-400" />
                  <PillarTinyBar label="AI ML" value={stock.pillars.ml} color="bg-violet-400" />
                  <PillarTinyBar label="Quant" value={stock.pillars.quant ?? 55} color="bg-cyan-400" />
                  <PillarTinyBar label="Sector" value={stock.pillars.sector} color="bg-amber-400" />
                  <PillarTinyBar label="Port Fit" value={stock.pillars.fit} color="bg-indigo-400" />
                  <PillarTinyBar label="News/Buzz" value={stock.pillars.sentiment ?? 55} color="bg-orange-400" />
                </div>
              </div>

              <div className="mt-3 flex items-center justify-between border-t border-slate-800/70 pt-2 text-[11px]">
                <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${quadChip(stock.sector_quadrant)}`}>
                  {stock.sector_quadrant} Sector · Your Wt {stock.portfolio_sector_wt_pct}%
                </span>
                <span className="font-semibold text-amber-300 group-hover:translate-x-0.5 transition">
                  Inspect &amp; Track →
                </span>
              </div>
            </button>
          ))}
        </div>
      )}

      {/* Full Master Ranked Table */}
      <div className="mt-4 overflow-hidden rounded-xl border border-slate-800/90 bg-[#0A0F1C]">
        {ranked.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-400">
            No candidates match the active gates. Try unchecking &ldquo;Leading/Improving Sectors&rdquo; or &ldquo;Strict Safety Gates&rdquo;.
          </div>
        ) : (
          <div className="max-h-[460px] overflow-auto">
            <table className="w-full border-collapse text-left">
              <thead className="sticky top-0 z-10 border-b border-slate-800 bg-[#0F1729] text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-3 py-2.5">Rank &amp; Stock</th>
                  <th className="px-2.5 py-2.5 text-right">Master</th>
                  <th className="px-2.5 py-2.5 text-right">CMP / Swing</th>
                  <th className="px-2.5 py-2.5 text-right">R : R</th>
                  <th className="px-2.5 py-2.5 text-center">Chart+W</th>
                  <th className="px-2.5 py-2.5 text-center">Quality</th>
                  <th className="px-2.5 py-2.5 text-center">AI ML</th>
                  <th className="px-2.5 py-2.5 text-center">Quant</th>
                  <th className="px-2.5 py-2.5 text-center">Sector</th>
                  <th className="px-2.5 py-2.5 text-center">Buzz</th>
                  <th className="px-2.5 py-2.5 text-center">Port Fit</th>
                  <th className="w-6" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono-num text-xs">
                {ranked.slice(0, 35).map((item: MasterRankItem & { live_master_score: number }, idx) => (
                  <tr
                    key={item.symbol}
                    onClick={() => onSelectStock(item.symbol)}
                    className={`cursor-pointer transition ${
                      selectedSymbol === item.symbol ? 'bg-amber-500/12' : 'hover:bg-slate-800/45'
                    }`}
                  >
                    <td className="px-3 py-2.5 font-sans">
                      <div className="flex items-center gap-2">
                        <span className="font-mono-num w-6 text-xs font-bold text-slate-400">#{idx + 1}</span>
                        <span className="font-bold text-white">{item.symbol}</span>
                        <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-400">
                          {item.index_tier}
                        </span>
                        {item.is_owned && (
                          <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[9px] font-semibold text-sky-300">
                            Owned
                          </span>
                        )}
                      </div>
                      <div className="ml-8 text-[10px] text-slate-400">
                        {item.setup_type} · {item.sector} (your wt {item.portfolio_sector_wt_pct}%)
                      </div>
                    </td>

                    <td className="px-2.5 py-2.5 text-right">
                      <span className="inline-flex items-center gap-1 rounded-lg border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 text-xs font-extrabold text-amber-300">
                        <Sparkles className="h-3 w-3" />
                        {item.live_master_score.toFixed(1)}
                      </span>
                    </td>

                    <td className="whitespace-nowrap px-2.5 py-2.5 text-right text-[11px]">
                      <div className="font-bold text-white">₹{item.price.toLocaleString('en-IN', { maximumFractionDigits: 1 })}</div>
                      <div className="text-[10px] text-emerald-400">
                        +{item.expected_swing_pct.toFixed(1)}% / SL -{item.stop_loss_pct.toFixed(1)}%
                      </div>
                    </td>

                    <td className="whitespace-nowrap px-2.5 py-2.5 text-right">
                      <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-bold text-emerald-300">
                        1:{item.risk_reward.toFixed(1)}
                      </span>
                    </td>

                    <td className="px-2.5 py-2.5 text-center text-sky-300 font-bold">
                      {item.pillars.chart.toFixed(0)}
                    </td>

                    <td className="px-2.5 py-2.5 text-center text-teal-300 font-bold">
                      {item.pillars.quality.toFixed(0)}
                    </td>

                    <td className="px-2.5 py-2.5 text-center">
                      {item.has_ml && item.ml_win_prob_pct !== null ? (
                        <span className="text-violet-300 font-bold">{item.ml_win_prob_pct.toFixed(0)}%</span>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>

                    <td className="px-2.5 py-2.5 text-center">
                      {item.has_quant && item.quant_score != null ? (
                        <div title={`PSR ${item.quant_psr_pct?.toFixed(0) ?? '—'}% · ${item.quant_regime ?? ''} · ${item.quant_vol_regime ?? ''}`}>
                          <span className={`font-bold ${item.quant_score >= 78 ? 'text-cyan-300' : 'text-slate-200'}`}>
                            {item.quant_score.toFixed(0)}
                          </span>
                          {item.quant_vol_regime === 'Vol Squeeze' && (
                            <div className="font-sans text-[9px] font-semibold text-emerald-400">Squeeze</div>
                          )}
                        </div>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>

                    <td className="px-2.5 py-2.5 text-center">
                      <span className={`inline-block rounded-full border px-2 py-0.5 font-sans text-[10px] font-semibold ${quadChip(item.sector_quadrant)}`}>
                        {item.sector_quadrant}
                      </span>
                    </td>

                    <td className="px-2.5 py-2.5 text-center">
                      {item.hype_warning ? (
                        <span className="rounded bg-rose-500/20 px-1.5 py-0.5 font-sans text-[9px] font-bold text-rose-300">
                          Hype!
                        </span>
                      ) : (item.sentiment_mentions ?? 0) > 0 ? (
                        <span
                          title={(item.sentiment_catalysts ?? []).join(', ') || item.sentiment_label}
                          className={`font-bold ${
                            (item.pillars.sentiment ?? 55) >= 62
                              ? 'text-orange-300'
                              : (item.pillars.sentiment ?? 55) <= 40
                                ? 'text-rose-400'
                                : 'text-slate-300'
                          }`}
                        >
                          {(item.pillars.sentiment ?? 55).toFixed(0)}
                        </span>
                      ) : (
                        <span className="text-slate-600">—</span>
                      )}
                    </td>

                    <td className="px-2.5 py-2.5 text-center">
                      <span
                        className={`font-bold ${
                          item.pillars.fit >= 80
                            ? 'text-emerald-300'
                            : item.pillars.fit >= 60
                              ? 'text-sky-300'
                              : 'text-amber-400'
                        }`}
                      >
                        {item.pillars.fit.toFixed(0)}
                      </span>
                    </td>

                    <td className="pr-2.5 text-slate-500">
                      <ChevronRight className="h-4 w-4" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  )
}
