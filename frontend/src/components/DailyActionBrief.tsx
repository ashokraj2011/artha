import { useMemo, useState } from 'react'
import {
  Sparkles,
  TrendingUp,
  ShieldAlert,
  ShieldCheck,
  Flame,
  BookmarkCheck,
  Target,
  Shield,
  ArrowRight,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  Compass,
  Trophy,
  ArrowDownUp,
  Brain,
  Briefcase,
  CircleDot,
  Eye,
  Radar,
  Scale,
} from 'lucide-react'
import type {
  MarketBuzzData,
  MarketPulse,
  MasterRankData,
  SectorRotationData,
  SellPlanData,
  WatchlistData,
} from '../types'

interface DailyActionBriefProps {
  pulse: MarketPulse | null
  sectors: SectorRotationData | null
  masterData: MasterRankData | null
  sellPlan: SellPlanData | null
  buzzData: MarketBuzzData | null
  watchlistData: WatchlistData | null
  refreshing: boolean
  onRefreshAll: () => void
  onSelectStock: (symbol: string) => void
  onNavigateTab: (tab: 'omni' | 'both' | 'master' | 'venn' | 'darkhorses' | 'sell' | 'cfa' | 'quant' | 'timeseries' | 'buzz' | 'sectors' | 'watchlist' | 'predictor' | 'portfolio' | 'scanner') => void
}

function fmtLakhs(val: number): string {
  const abs = Math.abs(val)
  const sign = val < 0 ? '-' : ''
  if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)} L`
  return `${sign}₹${abs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export function DailyActionBrief({
  pulse,
  sectors,
  masterData,
  sellPlan,
  buzzData,
  watchlistData,
  refreshing,
  onRefreshAll,
  onSelectStock,
  onNavigateTab,
}: DailyActionBriefProps) {
  const [leadingOnlyBuys, setLeadingOnlyBuys] = useState(false)

  // Traffic Light logic
  const isGreen = pulse?.regime === 'Bullish' && (pulse.india_vix === null || pulse.india_vix < 18.5)
  const isRed = pulse?.regime === 'Risk-Off' || (pulse?.india_vix !== null && (pulse?.india_vix ?? 0) >= 22)

  const lightStyles = isGreen
    ? {
        border: 'border-emerald-500/40 bg-gradient-to-r from-emerald-950/35 via-[#0E1626] to-[#0B1120]',
        badge: 'bg-emerald-500 text-slate-950',
        label: 'GREEN LIGHT — NORMAL SWING SIZING',
        advice: 'Favorable uptrend & controlled VIX. Execute top Master Ranked swings with standard 1–1.5% risk per trade.',
      }
    : isRed
      ? {
          border: 'border-rose-500/40 bg-gradient-to-r from-rose-950/35 via-[#141122] to-[#0B1120]',
          badge: 'bg-rose-500 text-white',
          label: 'RED LIGHT — PROTECT CAPITAL',
          advice: 'Elevated volatility or weak index trend. Pause fresh swings and enforce trailing stops tightly.',
        }
      : {
          border: 'border-amber-500/40 bg-gradient-to-r from-amber-950/30 via-[#131524] to-[#0B1120]',
          badge: 'bg-amber-400 text-slate-950',
          label: 'YELLOW LIGHT — SELECTIVE SWINGS ONLY',
          advice: 'Mixed market regime. Stick strictly to Leading-sector pullbacks at half normal position size.',
        }

  // Top 3 Fresh Buys from 7-Pillar Master Rank (Strict Gates + Fresh Only)
  const topFreshBuys = useMemo(() => {
    const items = (masterData?.items ?? []).filter((it) => {
      if (!it.gates.passes_strict) return false
      if (it.is_owned) return false
      if (leadingOnlyBuys && it.sector_quadrant !== 'Leading' && it.sector_quadrant !== 'Improving') return false
      return true
    })
    return items.slice(0, 3)
  }, [masterData, leadingOnlyBuys])

  // Portfolio Actions Today
  const exitNow = useMemo(
    () => (sellPlan?.items ?? []).filter((x) => x.sell_action === 'EXIT / ROTATE').slice(0, 3),
    [sellPlan]
  )
  const bookPartial = useMemo(
    () => (sellPlan?.items ?? []).filter((x) => x.sell_action === 'BOOK PARTIAL').slice(0, 3),
    [sellPlan]
  )

  // Leading Sectors
  const leadingSectors = useMemo(
    () => (sectors?.sectors ?? []).filter((s) => s.quadrant === 'Leading' || s.quadrant === 'Improving').slice(0, 4),
    [sectors]
  )

  // Owned Stocks with News Alerts (Risk first, then top bullish)
  const portfolioNews = useMemo(() => {
    const list = buzzData?.portfolio_buzz ?? []
    const risks = list.filter((x) => x.has_risk_flag || x.sentiment_score <= 42)
    const bullish = list.filter((x) => !x.has_risk_flag && x.sentiment_score >= 62)
    return [...risks.slice(0, 2), ...bullish.slice(0, 3)].slice(0, 4)
  }, [buzzData])

  const activeWatch = useMemo(
    () => (watchlistData?.items ?? []).filter((x) => x.status !== 'closed').slice(0, 4),
    [watchlistData]
  )

  return (
    <div className="space-y-5">
      {/* 1. MARKET WEATHER TRAFFIC-LIGHT HERO BANNER */}
      <section className={`rounded-2xl border p-4 sm:p-5 shadow-2xl shadow-black/35 ${lightStyles.border}`}>
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-black tracking-wider ${lightStyles.badge}`}>
                <Sparkles className="h-3.5 w-3.5" />
                {lightStyles.label}
              </span>
              {sectors && (
                <span className="rounded-full border border-slate-700 bg-slate-900/80 px-2.5 py-0.5 font-mono-num text-[11px] text-slate-200">
                  {sectors.breadth_above_50ema_pct}% Sectors &gt; 50 EMA
                </span>
              )}
              {buzzData && (
                <span className="rounded-full border border-orange-500/35 bg-orange-500/15 px-2.5 py-0.5 font-mono-num text-[11px] font-semibold text-orange-200">
                  News Mood: {buzzData.market_mood} ({buzzData.market_mood_score}%)
                </span>
              )}
            </div>
            <h2 className="text-lg font-extrabold text-white sm:text-xl">
              Today&apos;s 60-Second Action Brief
            </h2>
            <p className="max-w-3xl text-xs text-slate-300">{lightStyles.advice}</p>

            {/* Leading Sectors Inline Pills */}
            {leadingSectors.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 pt-1">
                <span className="text-[11px] font-semibold text-slate-400 mr-1">Leading Sectors:</span>
                {leadingSectors.map((sec) => (
                  <button
                    key={sec.symbol}
                    onClick={() => onNavigateTab('sectors')}
                    className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 font-mono-num text-[11px] font-semibold text-emerald-300 transition hover:bg-emerald-500/20"
                  >
                    {sec.name} ({sec.rs_1m_pct >= 0 ? '+' : ''}
                    {sec.rs_1m_pct.toFixed(1)}% RS)
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              onClick={onRefreshAll}
              disabled={refreshing}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900/90 px-3.5 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
              Sync Live Data
            </button>
            <button
              onClick={() => onNavigateTab('both')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 text-xs font-bold text-emerald-300 transition hover:bg-emerald-500/25"
            >
              Open Full Cockpit <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </section>

      {/* 2. THREE CORE DAILY DECISION COLUMNS */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* COLUMN 1: TOP 3 FRESH "BUY NEXT" SWINGS */}
        <section className="flex flex-col justify-between rounded-2xl border border-amber-500/30 bg-[#0C1220] p-4 shadow-xl lg:col-span-5">
          <div>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Trophy className="h-4 w-4 text-amber-300" />
                <h3 className="text-sm font-extrabold text-white">1. Top Fresh &ldquo;Buy Next&rdquo; Swings</h3>
              </div>
              <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-300">
                <input
                  type="checkbox"
                  checked={leadingOnlyBuys}
                  onChange={(e) => setLeadingOnlyBuys(e.target.checked)}
                  className="h-3.5 w-3.5 accent-emerald-500"
                />
                Leading Sectors Only
              </label>
            </div>

            <div className="space-y-2.5">
              {topFreshBuys.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-6 text-center text-xs text-slate-400">
                  Loading 7-pillar Master Ranked buys...
                </div>
              ) : (
                topFreshBuys.map((stock, idx) => (
                  <button
                    key={stock.symbol}
                    onClick={() => onSelectStock(stock.symbol)}
                    className="group w-full rounded-xl border border-slate-800/90 bg-gradient-to-r from-slate-950/80 to-[#0F172A]/80 p-3 text-left transition hover:border-amber-400/50"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="inline-flex h-5 w-6 items-center justify-center rounded bg-amber-400/20 font-mono-num text-[11px] font-extrabold text-amber-300">
                            #{idx + 1}
                          </span>
                          <span className="text-sm font-extrabold text-white group-hover:text-amber-300 transition">
                            {stock.symbol}
                          </span>
                          <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                            {stock.setup_type}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-slate-400">
                          {stock.sector} ({stock.sector_quadrant}) · Quality {stock.pillars.quality.toFixed(0)} · Chart{' '}
                          {stock.pillars.chart.toFixed(0)}
                        </div>
                      </div>

                      <div className="text-right font-mono-num">
                        <div className="text-lg font-black text-amber-300 leading-none">
                          {stock.master_score.toFixed(1)}
                        </div>
                        <div className="text-[9px] text-slate-400">MASTER</div>
                      </div>
                    </div>

                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/70 pt-2 font-mono-num text-[11px]">
                      <span className="text-white font-bold">
                        CMP ₹{stock.price.toLocaleString('en-IN', { maximumFractionDigits: 1 })}
                      </span>
                      <span className="inline-flex items-center gap-1 text-emerald-400 font-bold">
                        <Target className="h-3 w-3" /> +{stock.expected_swing_pct.toFixed(1)}% (₹
                        {stock.target_1.toLocaleString('en-IN', { maximumFractionDigits: 0 })})
                      </span>
                      <span className="inline-flex items-center gap-1 text-rose-400 font-semibold">
                        <Shield className="h-3 w-3" /> -{stock.stop_loss_pct.toFixed(1)}%
                      </span>
                      <span className="rounded bg-sky-500/15 px-1.5 py-0.5 font-bold text-sky-300">
                        1:{stock.risk_reward.toFixed(1)}
                      </span>
                    </div>
                  </button>
                ))
              )}
            </div>
          </div>

          <button
            onClick={() => onNavigateTab('master')}
            className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-xl border border-amber-500/30 bg-amber-500/10 py-2 text-xs font-bold text-amber-200 transition hover:bg-amber-500/20"
          >
            View All {masterData?.strict_qualified_count ?? 0} Master Ranked Picks <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </section>

        {/* COLUMN 2: YOUR PORTFOLIO ACTIONS TODAY (SELL / TRIM / BOTTOM SHIELD) */}
        <section className="flex flex-col justify-between rounded-2xl border border-rose-500/25 bg-[#0C1220] p-4 shadow-xl lg:col-span-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ArrowDownUp className="h-4 w-4 text-rose-300" />
                <h3 className="text-sm font-extrabold text-white">2. Portfolio Defense Today</h3>
              </div>
              {sellPlan && (
                <span className="font-mono-num text-[11px] font-bold text-emerald-300">
                  {fmtLakhs(sellPlan.summary.total_freed_capital)} rotatable
                </span>
              )}
            </div>

            {/* Exit / Rotate Now */}
            <div className="rounded-xl border border-rose-500/25 bg-rose-950/15 p-3">
              <div className="mb-1.5 flex items-center justify-between text-[11px] font-bold uppercase text-rose-300">
                <span className="inline-flex items-center gap-1">
                  <ShieldAlert className="h-3.5 w-3.5" /> Exit / Rotate Now ({sellPlan?.summary.exit_now_count ?? 0})
                </span>
                <span className="font-mono-num">{fmtLakhs(sellPlan?.summary.exit_now_capital ?? 0)}</span>
              </div>
              {exitNow.length === 0 ? (
                <p className="text-xs text-slate-400">No urgent exits flagged right now.</p>
              ) : (
                <div className="space-y-1.5">
                  {exitNow.map((it) => (
                    <button
                      key={it.symbol}
                      onClick={() => onSelectStock(it.symbol)}
                      className="flex w-full items-center justify-between rounded-lg bg-slate-950/70 px-2.5 py-1.5 text-left text-xs transition hover:bg-slate-900"
                    >
                      <div>
                        <span className="font-bold text-white">{it.symbol}</span>
                        <span className="ml-1.5 font-mono-num text-[10px] text-rose-400">
                          {it.net_chg_pct.toFixed(0)}% · C:{it.chart_score.toFixed(0)} Q:{it.fundamental_score.toFixed(0)}
                        </span>
                      </div>
                      <span className="font-mono-num text-[11px] font-semibold text-slate-200">
                        {fmtLakhs(it.cur_val)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Book Partial Profits */}
            <div className="rounded-xl border border-amber-500/25 bg-amber-950/12 p-3">
              <div className="mb-1.5 flex items-center justify-between text-[11px] font-bold uppercase text-amber-300">
                <span className="inline-flex items-center gap-1">
                  <TrendingUp className="h-3.5 w-3.5" /> Book Partial ({sellPlan?.summary.book_partial_count ?? 0})
                </span>
                <span className="font-mono-num">locks {fmtLakhs(sellPlan?.summary.book_partial_capital ?? 0)}</span>
              </div>
              <div className="space-y-1.5">
                {bookPartial.map((it) => (
                  <button
                    key={it.symbol}
                    onClick={() => onSelectStock(it.symbol)}
                    className="flex w-full items-center justify-between rounded-lg bg-slate-950/70 px-2.5 py-1.5 text-left text-xs transition hover:bg-slate-900"
                  >
                    <div>
                      <span className="font-bold text-white">{it.symbol}</span>
                      <span className="ml-1.5 font-mono-num text-[10px] text-emerald-400">
                        +{it.net_chg_pct.toFixed(0)}%
                      </span>
                      {it.near_bottom && (
                        <span className="ml-1 rounded bg-sky-500/20 px-1 text-[9px] text-sky-300">Bounce Trim</span>
                      )}
                    </div>
                    <span className="font-mono-num text-[11px] font-semibold text-amber-300">
                      Trim {it.suggested_trim_pct}%
                    </span>
                  </button>
                ))}
              </div>
            </div>

            {/* Bottom Shield Summary */}
            <div className="flex items-center justify-between rounded-xl border border-sky-500/25 bg-sky-950/15 px-3 py-2.5 text-xs">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 shrink-0 text-sky-400" />
                <div>
                  <div className="font-bold text-sky-200">
                    Bottom Shield: {sellPlan?.summary.hold_bounce_count ?? 0} stocks protected
                  </div>
                  <div className="text-[10px] text-slate-400">
                    {fmtLakhs(sellPlan?.summary.hold_bounce_capital ?? 0)} oversold/quality — wait for bounce!
                  </div>
                </div>
              </div>
            </div>
          </div>

          <button
            onClick={() => onNavigateTab('sell')}
            className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-xl border border-rose-500/30 bg-rose-500/10 py-2 text-xs font-bold text-rose-200 transition hover:bg-rose-500/20"
          >
            Open Full Sell &amp; Bottom-Shield Plan <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </section>

        {/* COLUMN 3: PORTFOLIO NEWS ALERTS + ACTIVE WATCHLIST */}
        <section className="flex flex-col justify-between rounded-2xl border border-slate-800/90 bg-[#0C1220] p-4 shadow-xl lg:col-span-3">
          <div className="space-y-4">
            {/* Portfolio News Alerts */}
            <div>
              <div className="mb-2 flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  <Flame className="h-4 w-4 text-orange-400" />
                  <h3 className="text-sm font-extrabold text-white">3. Your Stocks in News</h3>
                </div>
                <button
                  onClick={() => onNavigateTab('buzz')}
                  className="text-[11px] font-semibold text-orange-300 hover:underline"
                >
                  All Buzz →
                </button>
              </div>

              <div className="space-y-1.5">
                {portfolioNews.length === 0 ? (
                  <p className="rounded-lg bg-slate-950/60 p-3 text-xs text-slate-500">
                    No urgent news alerts on your holdings right now.
                  </p>
                ) : (
                  portfolioNews.map((item) => {
                    const isRisk = item.has_risk_flag || item.sentiment_score <= 42
                    return (
                      <button
                        key={item.symbol}
                        onClick={() => onSelectStock(item.symbol)}
                        className={`w-full rounded-lg border p-2 text-left transition ${
                          isRisk
                            ? 'border-rose-500/35 bg-rose-950/20 hover:border-rose-400'
                            : 'border-slate-800 bg-slate-950/65 hover:border-emerald-500/40'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-1.5">
                            {isRisk ? (
                              <AlertTriangle className="h-3 w-3 text-rose-400" />
                            ) : (
                              <CheckCircle2 className="h-3 w-3 text-emerald-400" />
                            )}
                            <span className="text-xs font-bold text-white">{item.symbol}</span>
                          </div>
                          <span
                            className={`font-mono-num text-[10px] font-bold ${
                              isRisk ? 'text-rose-300' : 'text-emerald-300'
                            }`}
                          >
                            {item.sentiment_label} ({item.sentiment_score.toFixed(0)})
                          </span>
                        </div>
                        {item.headlines[0] && (
                          <p className="mt-0.5 line-clamp-1 text-[10px] text-slate-400">{item.headlines[0].title}</p>
                        )}
                      </button>
                    )
                  })
                )}
              </div>
            </div>

            {/* Active Watchlist */}
            <div className="border-t border-slate-800/80 pt-3">
              <div className="mb-2 flex items-center justify-between">
                <div className="flex items-center gap-1.5">
                  <BookmarkCheck className="h-4 w-4 text-amber-300" />
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">Active Watchlist</h3>
                </div>
                <button
                  onClick={() => onNavigateTab('watchlist')}
                  className="text-[11px] font-semibold text-amber-300 hover:underline"
                >
                  Manage →
                </button>
              </div>

              {activeWatch.length === 0 ? (
                <p className="rounded-lg border border-dashed border-slate-800 bg-slate-950/50 p-3 text-[11px] text-slate-400">
                  Click any stock above and hit <strong className="text-amber-300">Track Swing</strong> to monitor
                  Entry, Stop Loss &amp; +5% Target triggers here.
                </p>
              ) : (
                <div className="space-y-1.5">
                  {activeWatch.map((w) => (
                    <button
                      key={w.id}
                      onClick={() => onSelectStock(w.symbol)}
                      className="flex w-full items-center justify-between rounded-lg border border-slate-800 bg-slate-950/65 px-2.5 py-1.5 text-left text-xs hover:border-amber-400/40"
                    >
                      <div>
                        <span className="font-bold text-white">{w.symbol}</span>
                        <span className="ml-1.5 text-[10px] uppercase text-slate-400">{w.status}</span>
                      </div>
                      <span className="font-mono-num text-[11px] font-bold text-emerald-400">
                        ₹{w.live_price.toFixed(0)} → ₹{w.target_price.toFixed(0)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </section>
      </div>

      {/* 3. QUICK RESEARCH ENGINE DIRECTORY */}
      <section className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 lg:grid-cols-8">
        {(
          [
            ['master', 'Master Rank', '7-Pillar Fused', Trophy, 'text-amber-300'],
            ['venn', 'Venn & Orders', 'FII/Promoter + ML', CircleDot, 'text-yellow-300'],
            ['darkhorses', 'Dark Horses', 'Stealth NIFTY 500', Eye, 'text-fuchsia-300'],
            ['sell', 'Sell & Rotate', 'AI Bottom Shield', ArrowDownUp, 'text-rose-300'],
            ['cfa', 'CFA Risk', 'Beta, VaR & IPS', Scale, 'text-cyan-300'],
            ['buzz', 'News & Buzz', `${buzzData?.total_articles ?? 0} Live Articles`, Flame, 'text-orange-300'],
            ['sectors', 'Sector Rotation', '10+ NSE Indices', Compass, 'text-teal-300'],
            ['predictor', 'AI Predictor', '5Y Walk-Forward ML', Brain, 'text-violet-300'],
            ['portfolio', 'Full Portfolio', '122 Holdings + Audit', Briefcase, 'text-sky-300'],
          ] as const
        ).map(([tab, title, sub, Icon, clr]) => (
          <button
            key={tab}
            onClick={() => onNavigateTab(tab)}
            className="flex items-center gap-2.5 rounded-xl border border-slate-800/90 bg-[#0C1220] px-3 py-2.5 text-left transition hover:border-slate-600 hover:bg-slate-900/90"
          >
            <Icon className={`h-4 w-4 shrink-0 ${clr}`} />
            <div className="min-w-0">
              <div className="truncate text-xs font-bold text-white">{title}</div>
              <div className="truncate text-[10px] text-slate-400">{sub}</div>
            </div>
          </button>
        ))}
      </section>
    </div>
  )
}
