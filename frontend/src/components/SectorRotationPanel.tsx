import { Brain, Compass, Crown, RefreshCw, TrendingUp, TrendingDown } from 'lucide-react'
import type { SectorLeaderGroup, SectorRotationData, SectorRotationItem } from '../types'
import { IndustryRsTrendPanel } from './IndustryRsTrendPanel'

interface SectorRotationPanelProps {
  data: SectorRotationData | null
  loading: boolean
  onRefresh: () => void
  onFilterScannerSector?: (sectorName: string) => void
  onSelectStock?: (symbol: string) => void
  onRunSectorLeadersAi?: () => void
}

function quadrantBadge(q: SectorRotationItem['quadrant'] | SectorLeaderGroup['quadrant']): string {
  switch (q) {
    case 'Leading':
      return 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
    case 'Improving':
      return 'border-sky-500/40 bg-sky-500/15 text-sky-300'
    case 'Weakening':
      return 'border-amber-500/40 bg-amber-500/15 text-amber-300'
    case 'Lagging':
      return 'border-rose-500/40 bg-rose-500/15 text-rose-300'
    default:
      return 'border-slate-700 bg-slate-800 text-slate-300'
  }
}

function cardBorder(q: SectorRotationItem['quadrant']): string {
  switch (q) {
    case 'Leading':
      return 'border-emerald-500/30 bg-emerald-950/12 hover:border-emerald-400/60'
    case 'Improving':
      return 'border-sky-500/30 bg-sky-950/12 hover:border-sky-400/60'
    case 'Weakening':
      return 'border-amber-500/25 bg-amber-950/10 hover:border-amber-400/50'
    default:
      return 'border-slate-800 bg-slate-950/55 hover:border-rose-500/40'
  }
}

export function SectorRotationPanel({
  data,
  loading,
  onRefresh,
  onFilterScannerSector,
  onSelectStock,
  onRunSectorLeadersAi,
}: SectorRotationPanelProps) {
  const leaderGroups = data?.sector_leaders ?? []
  return (
    <div className="space-y-6">
      {/* 30-INDUSTRY RS PERCENTILE TREND (WEALTHLAB-STYLE SMOOTH MULTI-LINE CHART + TABLE) */}
      <IndustryRsTrendPanel onSelectStock={onSelectStock} />

      <section
        id="sector-rotation-section"
        className="rounded-2xl border border-slate-800/90 bg-[#0C1220] p-4 sm:p-5 shadow-xl shadow-black/25"
      >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-teal-500/35 bg-teal-500/15">
            <Compass className="h-5 w-5 text-teal-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-bold text-white">NIFTY Sector Rotation &amp; Breadth Heatmap</h2>
              {data && (
                <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 font-mono-num text-[11px] font-semibold text-slate-200">
                  {data.breadth_above_50ema_pct}% Sectors &gt; 50 EMA
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Relative Strength vs NIFTY 50 across 11 NSE Sector Indices — focus swings in{' '}
              <span className="text-emerald-300 font-medium">Leading</span> &amp;{' '}
              <span className="text-sky-300 font-medium">Improving</span> sectors (click any tile to filter scanner)
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {data && (
            <div className="flex items-center gap-1.5 font-mono-num text-[11px]">
              <span className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 text-emerald-300">
                Leading {data.leading_count}
              </span>
              <span className="rounded-lg border border-sky-500/30 bg-sky-500/10 px-2 py-1 text-sky-300">
                Improving {data.improving_count}
              </span>
              <span className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-2 py-1 text-amber-300">
                Weakening {data.weakening_count}
              </span>
              <span className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-rose-300">
                Lagging {data.lagging_count}
              </span>
            </div>
          )}

          <button
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {!data || data.sectors.length === 0 ? (
        <div className="mt-4 py-8 text-center text-xs text-slate-400">
          {loading ? 'Loading 11 NSE sector indices...' : 'Sector rotation data unavailable.'}
        </div>
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">
          {data.sectors.map((sec) => (
            <button
              key={sec.symbol}
              onClick={() => onFilterScannerSector?.(sec.sector_match)}
              className={`flex flex-col justify-between rounded-xl border p-3 text-left transition ${cardBorder(sec.quadrant)}`}
            >
              <div className="flex items-start justify-between gap-1.5">
                <span className="text-xs font-bold text-white leading-tight">{sec.name}</span>
                <span className={`shrink-0 rounded-full border px-1.5 py-0.5 text-[9px] font-bold ${quadrantBadge(sec.quadrant)}`}>
                  {sec.quadrant}
                </span>
              </div>

              <div className="mt-2.5 flex items-baseline justify-between font-mono-num">
                <span className={`text-sm font-extrabold ${sec.rs_1m_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {sec.rs_1m_pct >= 0 ? '+' : ''}
                  {sec.rs_1m_pct.toFixed(1)}%
                  <span className="ml-1 text-[9px] font-normal text-slate-400">1M RS</span>
                </span>
                <span className={`inline-flex items-center gap-0.5 text-[11px] font-semibold ${sec.change_1d_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {sec.change_1d_pct >= 0 ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
                  {sec.change_1d_pct >= 0 ? '+' : ''}
                  {sec.change_1d_pct.toFixed(1)}%
                </span>
              </div>

              <div className="mt-2 flex items-center justify-between border-t border-slate-800/60 pt-1.5 font-mono-num text-[10px] text-slate-400">
                <span>
                  1W <strong className={sec.ret_1w_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}>{sec.ret_1w_pct >= 0 ? '+' : ''}{sec.ret_1w_pct.toFixed(1)}%</strong>
                </span>
                <span>
                  3M RS <strong className={sec.rs_3m_pct >= 0 ? 'text-sky-300' : 'text-slate-400'}>{sec.rs_3m_pct >= 0 ? '+' : ''}{sec.rs_3m_pct.toFixed(1)}%</strong>
                </span>
                <span>RSI {sec.rsi14.toFixed(0)}</span>
              </div>
            </button>
          ))}
        </div>
      )}

      {/* SECTOR-WISE LEADERS BOARD (TOP 4 PER NSE SECTOR + AI ML INTEGRATION) */}
      {leaderGroups.length > 0 && (
        <div className="mt-6 border-t border-slate-800/80 pt-5">
          <div className="mb-3.5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-start gap-2.5">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-amber-400/35 bg-amber-500/15">
                <Crown className="h-4 w-4 text-amber-300" />
              </div>
              <div>
                <h3 className="text-sm font-extrabold text-white">
                  Sector-Wise Leaders Board (10 NSE Sectors · Ranked by RS, Trend, Quality &amp; AI)
                </h3>
                <p className="text-[11px] text-slate-400">
                  Top 4 relative-strength bellwethers &amp; category leaders per sector — click any leader for Chart + CFA, or run the AI Predictor across all ~94 sector leaders.
                </p>
              </div>
            </div>

            {onRunSectorLeadersAi && (
              <button
                onClick={onRunSectorLeadersAi}
                className="inline-flex items-center gap-1.5 rounded-xl border border-violet-400/45 bg-violet-500/20 px-3.5 py-2 text-xs font-bold text-violet-100 transition hover:bg-violet-500/30"
              >
                <Brain className="h-3.5 w-3.5 text-violet-300" />
                Run AI Predictor on Sector Leaders →
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {leaderGroups.map((grp) => (
              <div
                key={grp.sector}
                className="rounded-xl border border-slate-800/90 bg-slate-950/65 p-3.5"
              >
                <div className="mb-2.5 flex items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-extrabold text-white">{grp.sector}</span>
                      <span className={`rounded-full border px-1.5 py-0.5 text-[9px] font-bold ${quadrantBadge(grp.quadrant)}`}>
                        {grp.quadrant}
                      </span>
                    </div>
                    <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                      {grp.index_name} · 1M RS{' '}
                      <strong className={grp.sector_rs_1m_pct >= 0 ? 'text-emerald-300' : 'text-rose-400'}>
                        {grp.sector_rs_1m_pct >= 0 ? '+' : ''}
                        {grp.sector_rs_1m_pct.toFixed(1)}%
                      </strong>
                    </div>
                  </div>
                  <button
                    onClick={() => onFilterScannerSector?.(grp.sector)}
                    className="text-[10px] font-semibold text-teal-300 hover:underline"
                  >
                    Scan sector →
                  </button>
                </div>

                <div className="space-y-1.5">
                  {grp.leaders.map((st, idx) => (
                    <button
                      key={st.symbol}
                      onClick={() => onSelectStock?.(st.symbol)}
                      className="flex w-full items-center justify-between gap-2 rounded-lg border border-slate-800/80 bg-[#0B1120] px-2.5 py-2 text-left transition hover:border-amber-400/45 hover:bg-slate-900/90"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span
                            className={`inline-flex h-4 w-4 shrink-0 items-center justify-center rounded font-mono-num text-[9px] font-extrabold ${
                              idx === 0
                                ? 'bg-amber-400/25 text-amber-200'
                                : 'bg-slate-800 text-slate-400'
                            }`}
                          >
                            {idx + 1}
                          </span>
                          <span className="text-xs font-bold text-white">{st.symbol}</span>
                          {st.is_owned && (
                            <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1 py-0.2 text-[9px] font-semibold text-sky-300">
                              Owned
                            </span>
                          )}
                          {st.ml_win_prob_pct !== null && (
                            <span className="rounded border border-violet-500/35 bg-violet-500/15 px-1.5 py-0.2 font-mono-num text-[9px] font-bold text-violet-200">
                              AI {st.ml_win_prob_pct.toFixed(0)}%
                            </span>
                          )}
                        </div>
                        <div className="mt-0.5 truncate text-[10px] text-slate-400">
                          {st.setup_type} · Leader {st.leader_score.toFixed(0)}/100
                        </div>
                      </div>

                      <div className="shrink-0 text-right font-mono-num">
                        <div className="text-xs font-bold text-white">
                          ₹{st.price.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                        </div>
                        <div className="text-[10px]">
                          <span className={st.ret_1m_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                            1M {st.ret_1m_pct >= 0 ? '+' : ''}
                            {st.ret_1m_pct.toFixed(1)}%
                          </span>
                          <span className="ml-1.5 text-slate-500">
                            RS {st.rs_1m_pct >= 0 ? '+' : ''}
                            {st.rs_1m_pct.toFixed(1)}%
                          </span>
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      </section>
    </div>
  )
}
