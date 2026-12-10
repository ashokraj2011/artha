import { ArrowUpRight, Award, Sparkles, Target, Shield, CheckCircle2 } from 'lucide-react'
import type { ScanResultItem } from '../types'

interface TopPicksHeroProps {
  picks: ScanResultItem[]
  ownedSymbols?: Set<string>
  onSelectStock: (symbol: string) => void
}

export function TopPicksHero({ picks, ownedSymbols, onSelectStock }: TopPicksHeroProps) {
  if (picks.length === 0) return null

  return (
    <section>
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-emerald-400" />
          <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200">
            Top &ldquo;Buy Next&rdquo; Swing Picks
          </h2>
          <span className="text-xs text-slate-400">
            Highest combined Chart Position + Quarterly Results &amp; Reputation
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {picks.slice(0, 3).map((stock, idx) => (
          <button
            key={stock.symbol}
            onClick={() => onSelectStock(stock.symbol)}
            className="group relative flex flex-col justify-between overflow-hidden rounded-2xl border border-slate-800/90 bg-gradient-to-b from-[#10182B] to-[#0B101D] p-4 text-left transition hover:border-emerald-500/50 hover:shadow-xl hover:shadow-emerald-950/30"
          >
            {/* Top accent bar */}
            <div
              className={`absolute inset-x-0 top-0 h-1 ${
                idx === 0
                  ? 'bg-gradient-to-r from-emerald-400 via-teal-400 to-sky-400'
                  : idx === 1
                    ? 'bg-gradient-to-r from-sky-400 to-indigo-400'
                    : 'bg-gradient-to-r from-teal-400 to-emerald-500'
              }`}
            />

            <div>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="inline-flex h-5 w-5 items-center justify-center rounded-md bg-emerald-500/20 font-mono-num text-[11px] font-bold text-emerald-300">
                      #{idx + 1}
                    </span>
                    <span className="text-base font-bold text-white group-hover:text-emerald-300 transition">
                      {stock.symbol}
                    </span>
                    <span className="rounded-md border border-slate-700/80 bg-slate-800/80 px-1.5 py-0.5 text-[10px] font-medium text-slate-300">
                      {stock.index_tier}
                    </span>
                    {ownedSymbols?.has(stock.symbol) && (
                      <span className="rounded-md border border-sky-500/35 bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-sky-300">
                        Owned
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 line-clamp-1 text-xs text-slate-400">
                    {stock.company_name} · {stock.sector}
                  </p>
                </div>

                <div className="text-right">
                  <div className="font-mono-num text-base font-bold text-white">
                    ₹{stock.price.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </div>
                  <div
                    className={`font-mono-num text-xs font-semibold ${
                      stock.change_1d_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    {stock.change_1d_pct >= 0 ? '+' : ''}
                    {stock.change_1d_pct.toFixed(2)}%
                  </div>
                </div>
              </div>

              {/* Badges */}
              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/35 bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300">
                  {stock.verdict}
                </span>
                <span className="inline-flex items-center gap-1 rounded-full border border-sky-500/30 bg-sky-500/10 px-2.5 py-0.5 text-[11px] font-medium text-sky-300">
                  {stock.setup_type}
                </span>
                <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                  <Award className="h-3 w-3" />
                  {stock.reputation_tier}
                </span>
              </div>

              {/* Swing Plan Mini-Grid */}
              <div className="mt-3.5 grid grid-cols-3 gap-2 rounded-xl border border-slate-800/80 bg-slate-950/60 p-2.5">
                <div>
                  <div className="flex items-center gap-1 text-[10px] uppercase text-slate-400">
                    <Target className="h-3 w-3 text-emerald-400" />
                    Target
                  </div>
                  <div className="mt-0.5 font-mono-num text-xs font-bold text-emerald-400">
                    +{stock.expected_swing_pct.toFixed(1)}%
                  </div>
                  <div className="font-mono-num text-[10px] text-slate-400">
                    ₹{stock.target_1.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
                  </div>
                </div>

                <div>
                  <div className="flex items-center gap-1 text-[10px] uppercase text-slate-400">
                    <Shield className="h-3 w-3 text-rose-400" />
                    Stop Loss
                  </div>
                  <div className="mt-0.5 font-mono-num text-xs font-bold text-rose-400">
                    -{stock.stop_loss_pct.toFixed(1)}%
                  </div>
                  <div className="font-mono-num text-[10px] text-slate-400">
                    ₹{stock.stop_loss.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
                  </div>
                </div>

                <div>
                  <div className="text-[10px] uppercase text-slate-400">Risk : Reward</div>
                  <div className="mt-0.5 font-mono-num text-xs font-bold text-sky-300">
                    1 : {stock.risk_reward.toFixed(1)}
                  </div>
                  <div className="font-mono-num text-[10px] text-slate-400">
                    Score {stock.composite_score.toFixed(0)}/100
                  </div>
                </div>
              </div>

              {/* Why Buy Reasons */}
              <ul className="mt-3 space-y-1">
                {stock.why_buy.slice(0, 3).map((reason, rIdx) => (
                  <li key={rIdx} className="flex items-start gap-1.5 text-[11px] text-slate-300">
                    <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-emerald-400/90" />
                    <span className="line-clamp-1">{reason}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Footer Scores */}
            <div className="mt-3.5 flex items-center justify-between border-t border-slate-800/70 pt-2.5 text-[11px]">
              <div className="flex items-center gap-3 font-mono-num">
                <span className="text-slate-400">
                  Chart <strong className="text-sky-400">{stock.chart_score.toFixed(0)}</strong>
                </span>
                <span className="text-slate-400">
                  Quality <strong className="text-emerald-400">{stock.fundamental_score.toFixed(0)}</strong>
                </span>
              </div>
              <span className="inline-flex items-center gap-1 font-semibold text-emerald-400 group-hover:translate-x-0.5 transition">
                View Chart <ArrowUpRight className="h-3.5 w-3.5" />
              </span>
            </div>
          </button>
        ))}
      </div>
    </section>
  )
}
