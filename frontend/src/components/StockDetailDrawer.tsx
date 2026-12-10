import { useEffect, useState } from 'react'
import {
  X,
  Loader2,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Target,
  Shield,
  Calculator,
  Award,
  BarChart3,
  Building2,
  ExternalLink,
  ThumbsUp,
  ThumbsDown,
  FileSpreadsheet,
  Users,
  BookmarkPlus,
  CalendarClock,
  Newspaper,
  Scale,
} from 'lucide-react'
import { fetchStockDetail } from '../api'
import type { ChecklistItem, StockDetail } from '../types'
import { CandlestickChart } from './CandlestickChart'

interface StockDetailDrawerProps {
  symbol: string | null
  minSwingPct: number
  onClose: () => void
  onPinToWatchlist?: (payload: {
    symbol: string
    entry_price: number
    target_price: number
    stop_loss: number
    qty: number
    setup_type: string
  }) => Promise<void>
}

type FinTab = 'quarterly' | 'annual' | 'balance' | 'cashflow'

function StatusIcon({ status }: { status: ChecklistItem['status'] }) {
  if (status === 'pass') return <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
  if (status === 'warn') return <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
  return <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
}

function fmtCr(val: number | null | undefined): string {
  if (val === null || val === undefined) return '—'
  return `₹${val.toLocaleString('en-IN', { maximumFractionDigits: 1 })}`
}

function fmtPct(val: number | null | undefined, signed = false): string {
  if (val === null || val === undefined) return '—'
  return `${signed && val > 0 ? '+' : ''}${val.toFixed(1)}%`
}

export function StockDetailDrawer({ symbol, minSwingPct, onClose, onPinToWatchlist }: StockDetailDrawerProps) {
  const [detail, setDetail] = useState<StockDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [finTab, setFinTab] = useState<FinTab>('quarterly')
  const [pinnedMsg, setPinnedMsg] = useState(false)

  // Position sizer inputs
  const [capital, setCapital] = useState(100000)
  const [riskPct, setRiskPct] = useState(1.5)

  useEffect(() => {
    if (!symbol) return
    let cancelled = false
    setLoading(true)
    setError(null)
    setDetail(null)
    setFinTab('quarterly')

    fetchStockDetail(symbol, minSwingPct)
      .then((d) => {
        if (!cancelled) setDetail(d)
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load stock details')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [symbol, minSwingPct])

  if (!symbol) return null

  const tech = detail?.technical
  const fund = detail?.fundamental
  const scr = detail?.screener
  const cfa = detail?.cfa
  const quant = detail?.quant
  const sm = detail?.smart_money

  // Position sizing math
  const riskRupees = (capital * riskPct) / 100
  const riskPerShare = tech ? Math.max(1, tech.price - tech.stop_loss) : 1
  const maxSharesByRisk = Math.floor(riskRupees / riskPerShare)
  const maxSharesByCapital = tech ? Math.floor(capital / tech.price) : 0
  const suggestedQty = Math.max(0, Math.min(maxSharesByRisk, maxSharesByCapital))
  const totalCapitalUsed = tech ? suggestedQty * tech.price : 0
  const expectedProfitT1 = tech ? suggestedQty * (tech.target_1 - tech.price) : 0
  const expectedProfitT2 = tech ? suggestedQty * (tech.target_2 - tech.price) : 0

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/75 backdrop-blur-sm">
      <div className="relative flex h-full w-full max-w-5xl flex-col overflow-y-auto border-l border-slate-800 bg-[#0B101D] shadow-2xl">
        {/* Sticky Drawer Header */}
        <div className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-[#0B101D]/95 px-5 py-4 backdrop-blur-md">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-xl font-bold text-white">{symbol}</h2>
              {fund && (
                <span className="rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] font-semibold text-slate-300">
                  {fund.index_tier}
                </span>
              )}
              {detail && (
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${
                    detail.verdict === 'Buy Next'
                      ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                      : detail.verdict === 'Watchlist'
                        ? 'border-sky-500/40 bg-sky-500/15 text-sky-300'
                        : 'border-slate-700 bg-slate-800 text-slate-300'
                  }`}
                >
                  {detail.verdict} · {detail.composite_score.toFixed(0)}/100
                </span>
              )}
              {tech?.weekly_trend && (
                <span
                  className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                    tech.weekly_aligned
                      ? 'border-teal-500/40 bg-teal-500/15 text-teal-300'
                      : tech.weekly_trend === 'Recovering'
                        ? 'border-amber-500/35 bg-amber-500/10 text-amber-300'
                        : 'border-rose-500/35 bg-rose-500/10 text-rose-300'
                  }`}
                >
                  Weekly: {tech.weekly_trend}
                </span>
              )}
            </div>
            {fund && (
              <p className="mt-0.5 text-xs text-slate-400">
                {fund.company_name} · {fund.sector} · {fund.industry}
              </p>
            )}
          </div>

          <div className="flex items-center gap-2">
            {detail && tech && onPinToWatchlist && (
              <button
                onClick={async () => {
                  await onPinToWatchlist({
                    symbol: detail.symbol,
                    entry_price: tech.price,
                    target_price: tech.target_1,
                    stop_loss: tech.stop_loss,
                    qty: Math.max(1, suggestedQty),
                    setup_type: tech.setup_type,
                  })
                  setPinnedMsg(true)
                  window.setTimeout(() => setPinnedMsg(false), 2500)
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-bold text-amber-200 transition hover:bg-amber-500/25"
              >
                <BookmarkPlus className="h-3.5 w-3.5" />
                {pinnedMsg ? 'Pinned to Watchlist ✓' : 'Track Swing'}
              </button>
            )}
            {scr && (
              <>
                <a
                  href={scr.screener_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg border border-indigo-500/35 bg-indigo-500/10 px-2.5 py-1.5 text-xs font-semibold text-indigo-300 transition hover:bg-indigo-500/20"
                >
                  Screener.in <ExternalLink className="h-3 w-3" />
                </a>
                <a
                  href={scr.nse_url}
                  target="_blank"
                  rel="noreferrer"
                  className="hidden sm:inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800"
                >
                  NSE <ExternalLink className="h-3 w-3" />
                </a>
              </>
            )}
            <button
              onClick={onClose}
              className="rounded-xl border border-slate-800 bg-slate-900 p-2 text-slate-400 transition hover:bg-slate-800 hover:text-white"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-5 p-5">
          {loading && (
            <div className="flex flex-col items-center justify-center py-24 text-slate-400">
              <Loader2 className="h-8 w-8 animate-spin text-emerald-400" />
              <p className="mt-3 text-sm font-medium text-slate-300">
                Loading 1-year candlestick chart, Screener ratios, P&amp;L, Balance Sheet &amp; Cash Flows for {symbol}...
              </p>
            </div>
          )}

          {error && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-950/20 p-4 text-sm text-rose-300">
              {error}
            </div>
          )}

          {detail && tech && fund && (
            <>
              {/* User Holding Banner (if owned in portfolio) */}
              {detail.holding && (
                <div className="rounded-xl border border-sky-500/30 bg-sky-950/20 p-3.5">
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-wider text-sky-300">
                      Your Portfolio Position ({detail.holding.instrument})
                    </span>
                    <span
                      className={`font-mono-num text-xs font-bold ${
                        detail.holding.pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'
                      }`}
                    >
                      {detail.holding.pnl >= 0 ? '+' : '-'}₹
                      {Math.abs(detail.holding.pnl).toLocaleString('en-IN', { maximumFractionDigits: 0 })} (
                      {detail.holding.net_chg_pct >= 0 ? '+' : ''}
                      {detail.holding.net_chg_pct.toFixed(1)}%)
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 font-mono-num text-xs sm:grid-cols-4">
                    <div>
                      <span className="block text-[10px] text-slate-400">Quantity</span>
                      <span className="font-bold text-white">{detail.holding.qty}</span>
                    </div>
                    <div>
                      <span className="block text-[10px] text-slate-400">Avg. Buy Cost</span>
                      <span className="font-bold text-amber-300">
                        ₹{detail.holding.avg_cost.toLocaleString('en-IN', { maximumFractionDigits: 2 })}
                      </span>
                    </div>
                    <div>
                      <span className="block text-[10px] text-slate-400">Invested</span>
                      <span className="font-semibold text-slate-200">
                        ₹{detail.holding.invested.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                      </span>
                    </div>
                    <div>
                      <span className="block text-[10px] text-slate-400">Current Value</span>
                      <span className="font-bold text-white">
                        ₹{detail.holding.cur_val.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                      </span>
                    </div>
                  </div>
                </div>
              )}

              {/* Price + Swing Summary Strip */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                  <div className="text-[11px] text-slate-400">Last Price (NSE)</div>
                  <div className="mt-1 font-mono-num text-lg font-bold text-white">
                    ₹{tech.price.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                  </div>
                  <div
                    className={`font-mono-num text-xs font-semibold ${
                      tech.change_1d_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                    }`}
                  >
                    {tech.change_1d_pct >= 0 ? '+' : ''}
                    {tech.change_1d_pct.toFixed(2)}% today · 1M {tech.ret_1m_pct >= 0 ? '+' : ''}
                    {tech.ret_1m_pct.toFixed(1)}%
                  </div>
                </div>

                <div className="rounded-xl border border-emerald-500/25 bg-emerald-950/15 p-3">
                  <div className="flex items-center gap-1 text-[11px] text-emerald-300">
                    <Target className="h-3.5 w-3.5" /> Swing Target 1
                  </div>
                  <div className="mt-1 font-mono-num text-lg font-bold text-emerald-400">
                    +{tech.expected_swing_pct.toFixed(1)}%
                  </div>
                  <div className="font-mono-num text-xs text-slate-300">
                    ₹{tech.target_1.toLocaleString('en-IN', { maximumFractionDigits: 2 })} (T2: ₹
                    {tech.target_2.toLocaleString('en-IN', { maximumFractionDigits: 0 })})
                  </div>
                </div>

                <div className="rounded-xl border border-rose-500/25 bg-rose-950/15 p-3">
                  <div className="flex items-center gap-1 text-[11px] text-rose-300">
                    <Shield className="h-3.5 w-3.5" /> Structural Stop Loss
                  </div>
                  <div className="mt-1 font-mono-num text-lg font-bold text-rose-400">
                    -{tech.stop_loss_pct.toFixed(1)}%
                  </div>
                  <div className="font-mono-num text-xs text-slate-300">
                    ₹{tech.stop_loss.toLocaleString('en-IN', { maximumFractionDigits: 2 })} · R:R 1:
                    {tech.risk_reward.toFixed(1)}
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                  <div className="flex items-center gap-1 text-[11px] text-slate-400">
                    <Award className="h-3.5 w-3.5 text-amber-400" /> Score Breakdown
                  </div>
                  <div className="mt-1 flex items-baseline gap-2 font-mono-num">
                    <span className="text-lg font-bold text-sky-400">{tech.chart_score.toFixed(0)}</span>
                    <span className="text-[11px] text-slate-500">Chart</span>
                    <span className="text-slate-600">/</span>
                    <span className="text-lg font-bold text-emerald-400">{fund.fundamental_score.toFixed(0)}</span>
                    <span className="text-[11px] text-slate-500">Quality</span>
                  </div>
                  <div className="text-xs text-amber-300/90">{fund.reputation_tier}</div>
                </div>
              </div>

              {/* Interactive TradingView Candlestick Chart */}
              <CandlestickChart
                candles={detail.candles}
                target1={tech.target_1}
                stopLoss={tech.stop_loss}
                currentPrice={tech.price}
                avgCost={detail.holding?.avg_cost ?? null}
              />

              {/* EARNINGS CALENDAR & NEWS CATALYST SHIELD */}
              {(scr?.catalysts || detail.sentiment) && (
                <div className="rounded-xl border border-slate-800 bg-slate-900/55 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <CalendarClock className="h-4 w-4 text-amber-400" />
                      <h3 className="text-sm font-bold text-white">Earnings Calendar &amp; Live News Sentiment</h3>
                      {detail.sentiment && (
                        <span
                          className={`rounded-full border px-2 py-0.5 font-mono-num text-[10px] font-bold ${
                            detail.sentiment.sentiment_score >= 62
                              ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                              : detail.sentiment.sentiment_score <= 38
                                ? 'border-rose-500/40 bg-rose-500/15 text-rose-300'
                                : 'border-slate-700 bg-slate-800 text-slate-300'
                          }`}
                        >
                          {detail.sentiment.sentiment_label} ({detail.sentiment.sentiment_score.toFixed(0)}/100)
                        </span>
                      )}
                      {detail.sentiment?.catalysts.slice(0, 2).map((c) => (
                        <span key={c} className="rounded bg-orange-500/15 px-1.5 py-0.5 text-[10px] font-medium text-orange-200">
                          {c}
                        </span>
                      ))}
                    </div>
                    <div className="flex flex-wrap items-center gap-3 font-mono-num text-[11px]">
                      {scr?.catalysts?.next_earnings_date && (
                        <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-slate-200">
                          Next Results: <strong className="text-amber-300">{scr.catalysts.next_earnings_date}</strong>
                          {scr.catalysts.days_to_earnings !== null && scr.catalysts.days_to_earnings >= 0
                            ? ` (${scr.catalysts.days_to_earnings}d)`
                            : ''}
                        </span>
                      )}
                      {scr?.catalysts?.ex_dividend_date && (
                        <span className="rounded-md border border-slate-700 bg-slate-950 px-2 py-0.5 text-slate-300">
                          Ex-Div: {scr.catalysts.ex_dividend_date}
                        </span>
                      )}
                    </div>
                  </div>

                  {scr?.catalysts?.earnings_warning && (
                    <div className="mt-2.5 flex items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-950/25 px-3 py-2 text-xs font-semibold text-amber-200">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
                      <span>{scr.catalysts.earnings_warning}</span>
                    </div>
                  )}

                  {((detail.sentiment?.headlines?.length ?? 0) > 0 || (scr?.catalysts?.news?.length ?? 0) > 0) && (
                    <div className="mt-3 space-y-1.5">
                      <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        <Newspaper className="h-3 w-3" /> Latest Dalal Street &amp; Google News India Headlines
                      </div>
                      {(detail.sentiment?.headlines?.length ? detail.sentiment.headlines : scr?.catalysts?.news ?? []).slice(0, 6).map((n, idx) => (
                        <a
                          key={idx}
                          href={n.url || '#'}
                          target="_blank"
                          rel="noreferrer"
                          className="flex items-start justify-between gap-3 rounded-lg bg-slate-950/60 px-3 py-2 text-xs text-slate-200 transition hover:bg-slate-800/60"
                        >
                          <span className="line-clamp-1 font-medium">{n.title}</span>
                          <span className="shrink-0 font-mono-num text-[10px] text-slate-400">
                            {'source' in n ? n.source : n.publisher} · {n.published_at}
                          </span>
                        </a>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* SCREENER.IN KEY RATIOS BOX */}
              {scr && (
                <div className="rounded-xl border border-indigo-500/25 bg-gradient-to-b from-[#10172B] to-[#0C1220] p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <FileSpreadsheet className="h-4 w-4 text-indigo-400" />
                      <h3 className="text-sm font-bold text-white">Screener Key Ratios &amp; Valuation</h3>
                    </div>
                    <span className="font-mono-num text-[11px] text-slate-400">
                      52W High / Low: ₹{tech.high_52w.toLocaleString('en-IN')} / ₹{tech.low_52w.toLocaleString('en-IN')}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5 font-mono-num sm:grid-cols-3 lg:grid-cols-4">
                    {[
                      {
                        label: 'Market Cap',
                        val: scr.ratios.market_cap_cr
                          ? `₹${scr.ratios.market_cap_cr.toLocaleString('en-IN')} Cr`
                          : '—',
                      },
                      {
                        label: 'Stock P/E · Fwd P/E',
                        val: `${scr.ratios.stock_pe ?? '—'} · ${scr.ratios.forward_pe ?? '—'}`,
                      },
                      {
                        label: 'Book Value · P/B',
                        val: `${scr.ratios.book_value ? `₹${scr.ratios.book_value}` : '—'} · ${scr.ratios.price_to_book ?? '—'}x`,
                      },
                      {
                        label: 'ROCE · ROE',
                        val: `${fmtPct(scr.ratios.roce_pct)} · ${fmtPct(scr.ratios.roe_pct)}`,
                        accent: true,
                      },
                      {
                        label: 'EPS (TTM / Fwd)',
                        val: `${scr.ratios.eps_ttm ? `₹${scr.ratios.eps_ttm}` : '—'} / ${scr.ratios.forward_eps ? `₹${scr.ratios.forward_eps}` : '—'}`,
                      },
                      {
                        label: 'PEG Ratio · Div Yield',
                        val: `${scr.ratios.peg_ratio ?? '—'} · ${fmtPct(scr.ratios.dividend_yield_pct)}`,
                      },
                      {
                        label: 'Debt / Equity · Debt',
                        val: `${scr.ratios.debt_to_equity !== null ? `${scr.ratios.debt_to_equity}x` : '—'} · ${fmtCr(scr.ratios.total_debt_cr)}`,
                      },
                      {
                        label: 'Cash · CFO / PAT',
                        val: `${fmtCr(scr.ratios.total_cash_cr)} · ${scr.ratios.cfo_to_pat_pct !== null ? `${scr.ratios.cfo_to_pat_pct}%` : '—'}`,
                      },
                    ].map((r) => (
                      <div key={r.label} className="rounded-lg border border-slate-800/80 bg-slate-950/65 p-2.5">
                        <div className="font-sans text-[10px] uppercase tracking-wider text-slate-400">{r.label}</div>
                        <div className={`mt-1 text-xs font-bold ${r.accent ? 'text-emerald-300' : 'text-slate-100'}`}>
                          {r.val}
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Shareholding Pattern Bar */}
                  {(scr.shareholding.promoter_pct !== null || scr.shareholding.institutional_pct !== null) && (
                    <div className="mt-3.5 rounded-lg border border-slate-800/80 bg-slate-950/60 p-3">
                      <div className="mb-1.5 flex items-center justify-between text-[11px]">
                        <span className="inline-flex items-center gap-1.5 font-semibold text-slate-300">
                          <Users className="h-3.5 w-3.5 text-sky-400" />
                          Shareholding Pattern
                        </span>
                        <div className="flex flex-wrap items-center gap-3 font-mono-num text-[11px]">
                          <span className="text-emerald-300">
                            Promoters {fmtPct(scr.shareholding.promoter_pct)}
                          </span>
                          <span className="text-sky-300">
                            Institutions {fmtPct(scr.shareholding.institutional_pct)}
                          </span>
                          <span className="text-slate-400">Public {fmtPct(scr.shareholding.public_pct)}</span>
                        </div>
                      </div>
                      <div className="flex h-2 w-full overflow-hidden rounded-full bg-slate-800">
                        <div
                          className="bg-emerald-500"
                          style={{ width: `${scr.shareholding.promoter_pct ?? 0}%` }}
                        />
                        <div
                          className="bg-sky-400"
                          style={{ width: `${scr.shareholding.institutional_pct ?? 0}%` }}
                        />
                        <div
                          className="bg-slate-600"
                          style={{ width: `${scr.shareholding.public_pct ?? 0}%` }}
                        />
                      </div>
                    </div>
                  )}

                  {/* Mutual Fund Houses Increasing vs Decreasing & Quarterly Smart Money Flows */}
                  {sm && (
                    <div className="mt-3 rounded-lg border border-cyan-500/25 bg-[#091222] p-3">
                      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[11px] font-bold uppercase tracking-wider text-cyan-200">
                          Mutual Fund &amp; Smart Money Flows ({sm.latest_quarter} QoQ)
                        </span>
                        <div className="flex flex-wrap items-center gap-2 font-mono-num text-[11px]">
                          <span className={sm.fii_qoq_chg >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                            FII {sm.fii_qoq_chg >= 0 ? '+' : ''}
                            {sm.fii_qoq_chg.toFixed(2)}%
                          </span>
                          <span className={sm.mf_qoq_chg >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                            MFs {sm.mf_qoq_chg >= 0 ? '+' : ''}
                            {sm.mf_qoq_chg.toFixed(2)}% ({sm.mf_buying_count}↑/{sm.mf_selling_count}↓)
                          </span>
                          <span className={sm.promoter_qoq_chg >= 0 ? 'text-amber-200' : 'text-rose-300'}>
                            Promoter {sm.promoter_qoq_chg >= 0 ? '+' : ''}
                            {sm.promoter_qoq_chg.toFixed(2)}%
                          </span>
                        </div>
                      </div>

                      {(sm.mf_increasing.length > 0 || sm.mf_decreasing.length > 0) && (
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          <div className="rounded-md border border-emerald-500/20 bg-emerald-950/15 p-2">
                            <div className="mb-1 text-[10px] font-bold uppercase text-emerald-300">
                              Mutual Funds Increasing ({sm.mf_increasing.length})
                            </div>
                            {sm.mf_increasing.length === 0 ? (
                              <div className="text-[11px] text-slate-500">None (&gt;1% threshold)</div>
                            ) : (
                              <div className="space-y-1 font-mono-num text-[11px]">
                                {sm.mf_increasing.slice(0, 4).map((m) => (
                                  <div key={m.fund} className="flex items-center justify-between gap-2 text-emerald-100">
                                    <span className="truncate font-sans">{m.fund}</span>
                                    <span className="shrink-0 font-bold text-emerald-400">
                                      +{m.chg.toFixed(2)}% ({m.curr_pct.toFixed(1)}%{m.is_new ? ' NEW' : ''})
                                    </span>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                          <div className="rounded-md border border-rose-500/20 bg-rose-950/15 p-2">
                            <div className="mb-1 text-[10px] font-bold uppercase text-rose-300">
                              Mutual Funds Decreasing ({sm.mf_decreasing.length})
                            </div>
                            {sm.mf_decreasing.length === 0 ? (
                              <div className="text-[11px] text-slate-500">None (&gt;1% threshold)</div>
                            ) : (
                              <div className="space-y-1 font-mono-num text-[11px]">
                                {sm.mf_decreasing.slice(0, 4).map((m) => (
                                  <div key={m.fund} className="flex items-center justify-between gap-2 text-rose-100">
                                    <span className="truncate font-sans">{m.fund}</span>
                                    <span className="shrink-0 font-bold text-rose-400">
                                      {m.chg.toFixed(2)}% ({m.curr_pct.toFixed(1)}%{m.is_exit ? ' EXIT' : ''})
                                    </span>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* CFA INSTITUTIONAL VALUATION & FORENSIC ANALYSIS CARD */}
              {cfa && (
                <div className="rounded-xl border border-cyan-500/30 bg-gradient-to-b from-[#0E1829] via-[#0C1424] to-[#0A101D] p-4">
                  {/* Header with CFA Grade, Bucket Role & Cost of Capital */}
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Scale className="h-4 w-4 text-cyan-400" />
                      <h3 className="text-sm font-bold text-white">CFA Institutional Valuation &amp; Forensics</h3>
                      <span
                        className={`rounded-full border px-2.5 py-0.5 font-mono-num text-[11px] font-extrabold ${
                          cfa.cfa_grade.startsWith('A')
                            ? 'border-emerald-500/45 bg-emerald-500/15 text-emerald-300'
                            : cfa.cfa_grade.startsWith('B')
                              ? 'border-cyan-500/45 bg-cyan-500/15 text-cyan-200'
                              : 'border-amber-500/45 bg-amber-500/15 text-amber-300'
                        }`}
                      >
                        Grade {cfa.cfa_grade} ({cfa.cfa_score.toFixed(0)}/100)
                      </span>
                      <span
                        className={`rounded-md border px-2 py-0.5 text-[10px] font-semibold ${
                          cfa.bucket_role.includes('Core')
                            ? 'border-indigo-400/40 bg-indigo-500/15 text-indigo-200'
                            : 'border-amber-400/35 bg-amber-500/10 text-amber-200'
                        }`}
                      >
                        {cfa.bucket_role}
                      </span>
                    </div>
                    <div className="font-mono-num text-[11px] text-slate-400">
                      β {cfa.cost_of_capital.beta.toFixed(2)} · Ke {cfa.cost_of_capital.cost_of_equity_pct.toFixed(1)}% ·
                      WACC <strong className="text-cyan-300">{cfa.cost_of_capital.wacc_pct.toFixed(1)}%</strong>
                    </div>
                  </div>

                  {/* 4-Tile Valuation & Forensic Strip */}
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                    {/* Intrinsic Value & Margin of Safety */}
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                      <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-400">
                        <span>{cfa.valuation.method}</span>
                        <span
                          className={`rounded px-1.5 py-0.5 font-bold ${
                            cfa.valuation.verdict.includes('Undervalued')
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : cfa.valuation.verdict.includes('Fair')
                                ? 'bg-sky-500/20 text-sky-300'
                                : cfa.valuation.verdict.includes('Rich') || cfa.valuation.verdict.includes('Overvalued')
                                  ? 'bg-rose-500/20 text-rose-300'
                                  : 'bg-slate-800 text-slate-300'
                          }`}
                        >
                          {cfa.valuation.verdict}
                        </span>
                      </div>
                      <div className="mt-1.5 flex items-baseline gap-2 font-mono-num">
                        <span className="text-base font-extrabold text-white">
                          {cfa.valuation.intrinsic_value !== null
                            ? `₹${cfa.valuation.intrinsic_value.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
                            : '—'}
                        </span>
                        {cfa.valuation.margin_of_safety_pct !== null && (
                          <span
                            className={`text-xs font-bold ${
                              cfa.valuation.margin_of_safety_pct >= 10
                                ? 'text-emerald-400'
                                : cfa.valuation.margin_of_safety_pct <= -15
                                  ? 'text-rose-400'
                                  : 'text-amber-300'
                            }`}
                          >
                            MoS {cfa.valuation.margin_of_safety_pct >= 0 ? '+' : ''}
                            {cfa.valuation.margin_of_safety_pct.toFixed(1)}%
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                        {cfa.valuation.intrinsic_upside_pct !== null
                          ? `Implied ${cfa.valuation.intrinsic_upside_pct >= 0 ? '+' : ''}${cfa.valuation.intrinsic_upside_pct.toFixed(1)}%`
                          : 'Insufficient cash-flow history'}
                        {cfa.valuation.assumed_growth_pct !== null ? ` · g=${cfa.valuation.assumed_growth_pct}%` : ''}
                      </div>
                    </div>

                    {/* ROIC vs WACC Spread */}
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                      <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-400">
                        <span>{cfa.is_financial ? 'ROE vs Cost of Equity' : 'ROIC vs WACC'}</span>
                        <span
                          className={`rounded px-1.5 py-0.5 font-bold ${
                            cfa.valuation.value_creation.includes('Creator') || cfa.valuation.value_creation.includes('Compounder')
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : cfa.valuation.value_creation.includes('Destroyer')
                                ? 'bg-rose-500/20 text-rose-300'
                                : 'bg-slate-800 text-slate-300'
                          }`}
                        >
                          {cfa.valuation.value_creation}
                        </span>
                      </div>
                      <div className="mt-1.5 flex items-baseline gap-2 font-mono-num">
                        <span className="text-base font-extrabold text-cyan-300">
                          {cfa.valuation.roic_pct !== null ? `${cfa.valuation.roic_pct.toFixed(1)}%` : '—'}
                        </span>
                        {cfa.valuation.roic_wacc_spread_pct !== null && (
                          <span
                            className={`text-xs font-bold ${
                              cfa.valuation.roic_wacc_spread_pct >= 2
                                ? 'text-emerald-400'
                                : cfa.valuation.roic_wacc_spread_pct < 0
                                  ? 'text-rose-400'
                                  : 'text-amber-300'
                            }`}
                          >
                            {cfa.valuation.roic_wacc_spread_pct >= 0 ? '+' : ''}
                            {cfa.valuation.roic_wacc_spread_pct.toFixed(1)}% spread
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                        Hurdle: {(cfa.is_financial ? cfa.cost_of_capital.cost_of_equity_pct : cfa.cost_of_capital.wacc_pct).toFixed(1)}% (India Rf 7%)
                      </div>
                    </div>

                    {/* EV/EBITDA & FCF Yield */}
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                      <div className="text-[10px] uppercase tracking-wider text-slate-400">
                        EV/EBITDA &amp; FCF Yield
                      </div>
                      <div className="mt-1.5 flex items-baseline gap-2.5 font-mono-num">
                        <span className="text-base font-extrabold text-white">
                          {cfa.valuation.ev_ebitda !== null ? `${cfa.valuation.ev_ebitda.toFixed(1)}x` : 'N/A'}
                        </span>
                        <span className="text-xs font-semibold text-sky-300">
                          FCF {cfa.valuation.fcf_yield_pct !== null ? `${cfa.valuation.fcf_yield_pct.toFixed(1)}%` : '—'}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[10px] text-slate-400">
                        {cfa.is_financial ? 'Bank/NBFC valued on Equity P/B' : 'Enterprise multiple & free cash yield'}
                      </div>
                    </div>

                    {/* Forensic Earnings Quality (Sloan Accrual + Interest Coverage) */}
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                      <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-400">
                        <span>Earnings Forensics</span>
                        <span
                          className={`rounded px-1.5 py-0.5 font-bold ${
                            cfa.forensics.accrual_status.includes('High') || cfa.forensics.accrual_status.includes('Clean')
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : cfa.forensics.accrual_status.includes('Warning') || cfa.forensics.accrual_status.includes('Aggressive')
                                ? 'bg-rose-500/20 text-rose-300'
                                : 'bg-slate-800 text-slate-300'
                          }`}
                        >
                          {cfa.forensics.accrual_status}
                        </span>
                      </div>
                      <div className="mt-1.5 flex items-baseline gap-2.5 font-mono-num">
                        <span className="text-base font-extrabold text-white">
                          {cfa.forensics.sloan_accrual_pct !== null
                            ? `${cfa.forensics.sloan_accrual_pct >= 0 ? '+' : ''}${cfa.forensics.sloan_accrual_pct.toFixed(1)}%`
                            : '—'}
                        </span>
                        <span className="text-[11px] text-slate-400">Sloan Accrual</span>
                      </div>
                      <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                        Interest Coverage:{' '}
                        <strong className="text-slate-200">
                          {cfa.forensics.interest_coverage !== null ? `${cfa.forensics.interest_coverage.toFixed(1)}x` : 'N/A'}
                        </strong>
                      </div>
                    </div>
                  </div>

                  {/* DuPont 3-Factor ROE Decomposition */}
                  {(cfa.dupont.net_margin_pct !== null || cfa.dupont.computed_roe_pct !== null) && (
                    <div className="mt-3 rounded-lg border border-slate-800/90 bg-slate-950/60 p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                          DuPont 3-Factor ROE Decomposition
                        </span>
                        <span className="text-[11px] text-slate-300">{cfa.dupont.driver}</span>
                      </div>
                      <div className="mt-2 flex flex-wrap items-center gap-2 font-mono-num text-xs">
                        <span className="rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1 text-slate-200">
                          Net Margin <strong>{fmtPct(cfa.dupont.net_margin_pct)}</strong>
                        </span>
                        <span className="text-slate-500">×</span>
                        <span className="rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1 text-slate-200">
                          Asset Turn <strong>{cfa.dupont.asset_turnover !== null ? `${cfa.dupont.asset_turnover.toFixed(2)}x` : '—'}</strong>
                        </span>
                        <span className="text-slate-500">×</span>
                        <span className="rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1 text-slate-200">
                          Leverage <strong>{cfa.dupont.equity_multiplier !== null ? `${cfa.dupont.equity_multiplier.toFixed(2)}x` : '—'}</strong>
                        </span>
                        <span className="text-slate-500">=</span>
                        <span className="rounded-md border border-cyan-500/35 bg-cyan-500/15 px-2.5 py-1 font-bold text-cyan-200">
                          ROE {fmtPct(cfa.dupont.computed_roe_pct)}
                        </span>
                      </div>
                    </div>
                  )}

                  {/* Piotroski F-Score (0–9 Forensic Health Audit) */}
                  <div className="mt-3 rounded-lg border border-slate-800/90 bg-slate-950/60 p-3">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="text-[11px] font-bold uppercase tracking-wider text-slate-200">
                          Piotroski F-Score Financial Strength
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 font-mono-num text-[11px] font-extrabold ${
                            cfa.piotroski.score >= 7
                              ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                              : cfa.piotroski.score >= 5
                                ? 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                                : 'border-rose-500/40 bg-rose-500/15 text-rose-300'
                          }`}
                        >
                          {cfa.piotroski.score} / 9 · {cfa.piotroski.label}
                        </span>
                      </div>
                      <span className="font-mono-num text-[10px] text-slate-400">
                        {cfa.piotroski.raw_passed}/{cfa.piotroski.available} forensic signals passed
                      </span>
                    </div>
                    <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 lg:grid-cols-3">
                      {cfa.piotroski.checks.map((chk) => (
                        <div
                          key={chk.name}
                          className={`flex items-start gap-1.5 rounded-md border px-2 py-1.5 text-[11px] ${
                            chk.status === 'pass'
                              ? 'border-emerald-500/20 bg-emerald-950/20 text-emerald-100'
                              : chk.status === 'fail'
                                ? 'border-rose-500/20 bg-rose-950/20 text-rose-200'
                                : 'border-slate-800 bg-slate-900/50 text-slate-400'
                          }`}
                        >
                          {chk.status === 'pass' ? (
                            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                          ) : chk.status === 'fail' ? (
                            <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-400" />
                          ) : (
                            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
                          )}
                          <div className="min-w-0">
                            <div className="truncate font-semibold">{chk.name}</div>
                            <div className="truncate text-[10px] text-slate-400">{chk.detail}</div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* QUANT MATH LAB CARD (qtmath · Levels 1, 4, 5, 6, 8, 9) */}
              {quant && (
                <div className="rounded-xl border border-indigo-500/30 bg-gradient-to-b from-[#11172E] via-[#0D1325] to-[#0A0F1D] p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Calculator className="h-4 w-4 text-indigo-400" />
                      <h3 className="text-sm font-bold text-white">Quant Math Lab (qtmath · Kelly, GARCH &amp; Slippage)</h3>
                      <span
                        className={`rounded-full border px-2 py-0.5 font-mono-num text-[10px] font-bold ${
                          quant.kelly.practical_alloc_pct >= 8
                            ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                            : quant.kelly.practical_alloc_pct > 0
                              ? 'border-indigo-400/40 bg-indigo-500/15 text-indigo-200'
                              : 'border-rose-500/40 bg-rose-500/15 text-rose-300'
                        }`}
                      >
                        Bayesian Win {quant.bayes.prior_win_pct.toFixed(0)}% → {quant.bayes.posterior_win_pct.toFixed(1)}%
                      </span>
                    </div>
                    <span className="font-mono-num text-[11px] text-slate-400">
                      {quant.kelly.verdict}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                    {/* Tile 1: Kelly Sizing & Gambler's Ruin */}
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                      <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-400">
                        <span>L8 · Kelly Sizing</span>
                        <span className="font-mono-num text-indigo-300">R:R 1:{quant.kelly.payoff_rr.toFixed(1)}</span>
                      </div>
                      <div className="mt-1.5 flex items-baseline gap-2 font-mono-num">
                        <span className="text-base font-extrabold text-emerald-300">
                          {quant.kelly.practical_alloc_pct.toFixed(1)}%
                        </span>
                        <span className="text-[11px] text-slate-400">Capped Alloc</span>
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-300">
                        Full {quant.kelly.full_kelly_pct.toFixed(0)}% · Half {quant.kelly.half_kelly_pct.toFixed(1)}% · Qtr{' '}
                        {quant.kelly.quarter_kelly_pct.toFixed(1)}%
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-400">
                        Per ₹1L: <strong className="text-white">₹{quant.kelly.suggested_rs_per_1l.toLocaleString('en-IN')}</strong> (
                        {quant.kelly.suggested_qty_per_1l} sh) · 3R Ruin {quant.kelly.ruin_3r_prob_pct.toFixed(0)}%
                      </div>
                    </div>

                    {/* Tile 2: Time-Series Regime & Half-Life */}
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                      <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-400">
                        <span>L5 · Serial Regime</span>
                        <span className="font-mono-num text-sky-300">
                          {quant.time_series.half_life_days !== null ? `HL ${quant.time_series.half_life_days}d` : 'Non-Stationary'}
                        </span>
                      </div>
                      <div className="mt-1.5 text-sm font-extrabold text-white">{quant.time_series.regime}</div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-300">
                        AC(1) {quant.time_series.autocorr_lag1 >= 0 ? '+' : ''}
                        {quant.time_series.autocorr_lag1.toFixed(3)} · AC(5) {quant.time_series.autocorr_lag5 >= 0 ? '+' : ''}
                        {quant.time_series.autocorr_lag5.toFixed(3)} · ADF {quant.time_series.adf_stat.toFixed(2)}
                      </div>
                      <div className="mt-1 line-clamp-2 text-[10px] text-slate-400">{quant.time_series.hint}</div>
                    </div>

                    {/* Tile 3: GARCH(1,1) Forecast & Volatility Drag */}
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                      <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-400">
                        <span>L5/L6 · GARCH Vol</span>
                        <span
                          className={`rounded px-1.5 py-0.5 font-bold ${
                            quant.volatility.vol_regime.includes('Compressing')
                              ? 'bg-emerald-500/20 text-emerald-300'
                              : quant.volatility.vol_regime.includes('Expanding')
                                ? 'bg-rose-500/20 text-rose-300'
                                : 'bg-slate-800 text-slate-300'
                          }`}
                        >
                          {quant.volatility.vol_regime}
                        </span>
                      </div>
                      <div className="mt-1.5 flex items-baseline gap-2 font-mono-num">
                        <span className="text-base font-extrabold text-white">
                          {quant.volatility.garch_forecast_vol_pct.toFixed(1)}%
                        </span>
                        <span className="text-[11px] text-slate-400">
                          vs {quant.volatility.realized_20d_vol_pct.toFixed(1)}% 20D
                        </span>
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-amber-300">
                        Vol Drag: -{quant.volatility.vol_drag_pct_yr.toFixed(2)}%/yr
                      </div>
                      <div className="mt-0.5 font-mono-num text-[10px] text-slate-400">
                        Arith {quant.volatility.arithmetic_cagr_pct >= 0 ? '+' : ''}
                        {quant.volatility.arithmetic_cagr_pct.toFixed(1)}% → Geo {quant.volatility.geometric_cagr_pct >= 0 ? '+' : ''}
                        {quant.volatility.geometric_cagr_pct.toFixed(1)}%
                      </div>
                    </div>

                    {/* Tile 4: Microstructure Square-Root Market Impact */}
                    <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                      <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-400">
                        <span>L9 · NSE Slippage</span>
                        <span className="font-mono-num text-slate-300">₹{quant.microstructure.avg_daily_turnover_cr.toFixed(0)} Cr/d</span>
                      </div>
                      <div className="mt-1.5 flex items-baseline gap-2 font-mono-num">
                        <span className="text-base font-extrabold text-cyan-300">
                          {quant.microstructure.impact_5l_bps.toFixed(1)} bps
                        </span>
                        <span className="text-[11px] text-slate-400">for ₹5L order</span>
                      </div>
                      <div className="mt-1 font-mono-num text-[10px] text-slate-300">
                        ₹1L: {quant.microstructure.impact_1l_bps.toFixed(1)}bps (₹{quant.microstructure.impact_1l_rs.toFixed(0)}) · ₹25L:{' '}
                        {quant.microstructure.impact_25l_bps.toFixed(1)}bps
                      </div>
                      <div className="mt-0.5 truncate text-[10px] text-slate-400">{quant.microstructure.liquidity_verdict}</div>
                    </div>
                  </div>
                </div>
              )}

              {/* SCREENER.IN PROS & CONS */}
              {scr && (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="rounded-xl border border-emerald-500/25 bg-emerald-950/15 p-4">
                    <div className="mb-2.5 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-300">
                      <ThumbsUp className="h-4 w-4" />
                      Pros (Strengths)
                    </div>
                    <ul className="space-y-1.5 text-xs text-slate-200">
                      {scr.pros.map((p, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" />
                          <span>{p}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div className="rounded-xl border border-rose-500/25 bg-rose-950/15 p-4">
                    <div className="mb-2.5 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-rose-300">
                      <ThumbsDown className="h-4 w-4" />
                      Cons (Watch-Outs)
                    </div>
                    <ul className="space-y-1.5 text-xs text-slate-200">
                      {scr.cons.map((c, idx) => (
                        <li key={idx} className="flex items-start gap-2">
                          <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-rose-400" />
                          <span>{c}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}

              {/* SCREENER.IN FINANCIAL STATEMENTS (TABBED: QUARTERLY / ANNUAL P&L / BALANCE SHEET / CASH FLOW) */}
              {scr && (
                <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {(
                        [
                          ['quarterly', `Quarterly Results (${scr.quarterly.length}Q)`],
                          ['annual', `Profit & Loss (${scr.annual_pl.length}Y)`],
                          ['balance', `Balance Sheet (${scr.balance_sheet.length}Y)`],
                          ['cashflow', `Cash Flows (${scr.cashflow.length}Y)`],
                        ] as const
                      ).map(([tabKey, label]) => (
                        <button
                          key={tabKey}
                          onClick={() => setFinTab(tabKey)}
                          className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                            finTab === tabKey
                              ? 'border border-indigo-500/40 bg-indigo-500/20 text-indigo-200'
                              : 'border border-slate-800 bg-slate-950/60 text-slate-400 hover:text-slate-200'
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>

                    {scr.growth.years && (
                      <div className="flex flex-wrap items-center gap-3 font-mono-num text-[11px]">
                        {scr.growth.sales_cagr_pct !== null && (
                          <span className="text-slate-300">
                            {scr.growth.years}Y Sales CAGR:{' '}
                            <strong className="text-sky-400">{fmtPct(scr.growth.sales_cagr_pct, true)}</strong>
                          </span>
                        )}
                        {scr.growth.profit_cagr_pct !== null && (
                          <span className="text-slate-300">
                            {scr.growth.years}Y Profit CAGR:{' '}
                            <strong className="text-emerald-400">{fmtPct(scr.growth.profit_cagr_pct, true)}</strong>
                          </span>
                        )}
                      </div>
                    )}
                  </div>

                  {/* TAB 1: QUARTERLY RESULTS */}
                  {finTab === 'quarterly' && (
                    <div className="overflow-x-auto">
                      {scr.quarterly.length > 0 ? (
                        <table className="w-full text-left font-mono-num text-xs">
                          <thead>
                            <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                              <th className="py-2 pr-3">Quarter</th>
                              <th className="py-2 px-2.5 text-right">Sales (Cr)</th>
                              <th className="py-2 px-2.5 text-right">YoY %</th>
                              <th className="py-2 px-2.5 text-right">Op. Profit</th>
                              <th className="py-2 px-2.5 text-right">OPM %</th>
                              <th className="py-2 px-2.5 text-right">Net Profit</th>
                              <th className="py-2 px-2.5 text-right">PAT YoY %</th>
                              <th className="py-2 pl-2.5 text-right">EPS (₹)</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800/60">
                            {scr.quarterly.map((q) => (
                              <tr key={q.period} className="hover:bg-slate-800/30">
                                <td className="py-2 pr-3 font-sans font-semibold text-slate-200">{q.period}</td>
                                <td className="py-2 px-2.5 text-right text-slate-200">{fmtCr(q.sales_cr)}</td>
                                <td
                                  className={`py-2 px-2.5 text-right ${
                                    (q.sales_yoy_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                                  }`}
                                >
                                  {fmtPct(q.sales_yoy_pct, true)}
                                </td>
                                <td className="py-2 px-2.5 text-right text-slate-300">{fmtCr(q.op_profit_cr)}</td>
                                <td className="py-2 px-2.5 text-right text-sky-300">{fmtPct(q.opm_pct)}</td>
                                <td
                                  className={`py-2 px-2.5 text-right font-bold ${
                                    (q.net_profit_cr ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                                  }`}
                                >
                                  {fmtCr(q.net_profit_cr)}
                                </td>
                                <td
                                  className={`py-2 px-2.5 text-right font-semibold ${
                                    (q.profit_yoy_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                                  }`}
                                >
                                  {fmtPct(q.profit_yoy_pct, true)}
                                </td>
                                <td className="py-2 pl-2.5 text-right text-slate-200">
                                  {q.eps !== null ? `₹${q.eps.toFixed(2)}` : '—'}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : (
                        <p className="py-4 text-center text-xs text-slate-500">Quarterly statement not reported by feed.</p>
                      )}
                    </div>
                  )}

                  {/* TAB 2: ANNUAL P&L */}
                  {finTab === 'annual' && (
                    <div className="overflow-x-auto">
                      {scr.annual_pl.length > 0 ? (
                        <table className="w-full text-left font-mono-num text-xs">
                          <thead>
                            <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                              <th className="py-2 pr-3">Year</th>
                              <th className="py-2 px-3 text-right">Sales (Cr)</th>
                              <th className="py-2 px-3 text-right">Op. Profit</th>
                              <th className="py-2 px-3 text-right">OPM %</th>
                              <th className="py-2 px-3 text-right">Interest</th>
                              <th className="py-2 px-3 text-right">Net Profit</th>
                              <th className="py-2 px-3 text-right">Net Margin</th>
                              <th className="py-2 pl-3 text-right">EPS (₹)</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800/60">
                            {scr.annual_pl.map((yr) => (
                              <tr key={yr.period} className="hover:bg-slate-800/30">
                                <td className="py-2 pr-3 font-sans font-semibold text-slate-200">{yr.period}</td>
                                <td className="py-2 px-3 text-right text-slate-200">{fmtCr(yr.sales_cr)}</td>
                                <td className="py-2 px-3 text-right text-slate-300">{fmtCr(yr.op_profit_cr)}</td>
                                <td className="py-2 px-3 text-right text-sky-300">{fmtPct(yr.opm_pct)}</td>
                                <td className="py-2 px-3 text-right text-slate-400">{fmtCr(yr.interest_cr)}</td>
                                <td
                                  className={`py-2 px-3 text-right font-bold ${
                                    (yr.net_profit_cr ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                                  }`}
                                >
                                  {fmtCr(yr.net_profit_cr)}
                                </td>
                                <td className="py-2 px-3 text-right text-slate-300">{fmtPct(yr.net_margin_pct)}</td>
                                <td className="py-2 pl-3 text-right text-slate-200">
                                  {yr.eps !== null ? `₹${yr.eps.toFixed(2)}` : '—'}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : (
                        <p className="py-4 text-center text-xs text-slate-500">Annual P&amp;L unavailable.</p>
                      )}
                    </div>
                  )}

                  {/* TAB 3: BALANCE SHEET */}
                  {finTab === 'balance' && (
                    <div className="overflow-x-auto">
                      {scr.balance_sheet.length > 0 ? (
                        <table className="w-full text-left font-mono-num text-xs">
                          <thead>
                            <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                              <th className="py-2 pr-3">Period</th>
                              <th className="py-2 px-3 text-right">Equity / Reserves (Cr)</th>
                              <th className="py-2 px-3 text-right">Borrowings (Cr)</th>
                              <th className="py-2 px-3 text-right">Cash &amp; Equiv (Cr)</th>
                              <th className="py-2 pl-3 text-right">Total Assets (Cr)</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800/60">
                            {scr.balance_sheet.map((b) => (
                              <tr key={b.period} className="hover:bg-slate-800/30">
                                <td className="py-2 pr-3 font-sans font-semibold text-slate-200">{b.period}</td>
                                <td className="py-2 px-3 text-right text-emerald-300">{fmtCr(b.equity_cr)}</td>
                                <td className="py-2 px-3 text-right text-amber-300">{fmtCr(b.borrowings_cr)}</td>
                                <td className="py-2 px-3 text-right text-sky-300">{fmtCr(b.cash_cr)}</td>
                                <td className="py-2 pl-3 text-right text-slate-200">{fmtCr(b.total_assets_cr)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : (
                        <p className="py-4 text-center text-xs text-slate-500">Balance sheet unavailable.</p>
                      )}
                    </div>
                  )}

                  {/* TAB 4: CASH FLOW */}
                  {finTab === 'cashflow' && (
                    <div className="overflow-x-auto">
                      {scr.cashflow.length > 0 ? (
                        <table className="w-full text-left font-mono-num text-xs">
                          <thead>
                            <tr className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
                              <th className="py-2 pr-3">Period</th>
                              <th className="py-2 px-3 text-right">Operating CF (Cr)</th>
                              <th className="py-2 px-3 text-right">Investing CF (Cr)</th>
                              <th className="py-2 px-3 text-right">Financing CF (Cr)</th>
                              <th className="py-2 pl-3 text-right">Free Cash Flow (Cr)</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800/60">
                            {scr.cashflow.map((cf) => (
                              <tr key={cf.period} className="hover:bg-slate-800/30">
                                <td className="py-2 pr-3 font-sans font-semibold text-slate-200">{cf.period}</td>
                                <td
                                  className={`py-2 px-3 text-right font-bold ${
                                    (cf.cfo_cr ?? 0) >= 0 ? 'text-emerald-400' : 'text-rose-400'
                                  }`}
                                >
                                  {fmtCr(cf.cfo_cr)}
                                </td>
                                <td className="py-2 px-3 text-right text-slate-300">{fmtCr(cf.cfi_cr)}</td>
                                <td className="py-2 px-3 text-right text-slate-300">{fmtCr(cf.cff_cr)}</td>
                                <td
                                  className={`py-2 pl-3 text-right font-semibold ${
                                    (cf.fcf_cr ?? 0) >= 0 ? 'text-sky-300' : 'text-rose-400'
                                  }`}
                                >
                                  {fmtCr(cf.fcf_cr)}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : (
                        <p className="py-4 text-center text-xs text-slate-500">Cash flow statement unavailable.</p>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* Swing Trade Plan & Position Size Calculator */}
              <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Calculator className="h-4 w-4 text-emerald-400" />
                    <h3 className="text-sm font-bold text-white">Swing Trade Plan &amp; Position Sizer</h3>
                  </div>
                  <span className="rounded-md bg-sky-500/15 px-2 py-0.5 font-mono-num text-[11px] text-sky-300">
                    Entry Zone: ₹{tech.entry_low.toLocaleString('en-IN')} – ₹{tech.entry_high.toLocaleString('en-IN')}
                  </span>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
                  <label className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                    <span className="block text-[10px] uppercase text-slate-400">Trading Capital (₹)</span>
                    <input
                      type="number"
                      min={10000}
                      step={10000}
                      value={capital}
                      onChange={(e) => setCapital(Math.max(1000, Number(e.target.value)))}
                      className="mt-1 w-full bg-transparent font-mono-num text-sm font-bold text-white focus:outline-none"
                    />
                  </label>

                  <label className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                    <span className="block text-[10px] uppercase text-slate-400">Max Risk / Trade (%)</span>
                    <input
                      type="number"
                      min={0.5}
                      max={5}
                      step={0.25}
                      value={riskPct}
                      onChange={(e) => setRiskPct(Math.max(0.25, Math.min(10, Number(e.target.value))))}
                      className="mt-1 w-full bg-transparent font-mono-num text-sm font-bold text-amber-300 focus:outline-none"
                    />
                  </label>

                  <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                    <span className="block text-[10px] uppercase text-slate-400">Suggested Qty</span>
                    <div className="mt-1 font-mono-num text-sm font-bold text-white">{suggestedQty} shares</div>
                    <div className="font-mono-num text-[10px] text-slate-400">
                      ₹{totalCapitalUsed.toLocaleString('en-IN', { maximumFractionDigits: 0 })} deployed
                    </div>
                  </div>

                  <div className="rounded-lg border border-emerald-500/20 bg-emerald-950/15 p-2.5">
                    <span className="block text-[10px] uppercase text-emerald-300">Est. Profit @ T1</span>
                    <div className="mt-1 font-mono-num text-sm font-bold text-emerald-400">
                      +₹{expectedProfitT1.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                    </div>
                    <div className="font-mono-num text-[10px] text-slate-400">
                      T2: +₹{expectedProfitT2.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                    </div>
                  </div>

                  <div className="rounded-lg border border-rose-500/20 bg-rose-950/15 p-2.5">
                    <span className="block text-[10px] uppercase text-rose-300">Max Risk @ SL</span>
                    <div className="mt-1 font-mono-num text-sm font-bold text-rose-400">
                      -₹{(suggestedQty * riskPerShare).toLocaleString('en-IN', { maximumFractionDigits: 0 })}
                    </div>
                    <div className="font-mono-num text-[10px] text-slate-400">
                      Stop at ₹{tech.stop_loss.toLocaleString('en-IN')}
                    </div>
                  </div>
                </div>
              </div>

              {/* Two-Column Checklist: Chart Position vs Quality & Reputation */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <BarChart3 className="h-4 w-4 text-sky-400" />
                      <h3 className="text-sm font-bold text-white">Chart Position Checklist</h3>
                    </div>
                    <span className="font-mono-num text-xs font-bold text-sky-400">
                      {tech.chart_score.toFixed(0)} / 100
                    </span>
                  </div>
                  <div className="space-y-2">
                    {tech.checklist.map((item, i) => (
                      <div key={i} className="flex items-start gap-2.5 rounded-lg bg-slate-950/60 p-2.5">
                        <StatusIcon status={item.status} />
                        <div>
                          <div className="text-xs font-semibold text-slate-100">{item.label}</div>
                          <div className="text-[11px] text-slate-400">{item.detail}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Building2 className="h-4 w-4 text-emerald-400" />
                      <h3 className="text-sm font-bold text-white">Results &amp; Reputation Checklist</h3>
                    </div>
                    <span className="font-mono-num text-xs font-bold text-emerald-400">
                      {fund.fundamental_score.toFixed(0)} / 100
                    </span>
                  </div>
                  <div className="space-y-2">
                    {fund.checklist.map((item, i) => (
                      <div key={i} className="flex items-start gap-2.5 rounded-lg bg-slate-950/60 p-2.5">
                        <StatusIcon status={item.status} />
                        <div>
                          <div className="text-xs font-semibold text-slate-100">{item.label}</div>
                          <div className="text-[11px] text-slate-400">{item.detail}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {fund.summary && (
                <p className="rounded-xl border border-slate-800/70 bg-slate-950/40 p-3.5 text-xs leading-relaxed text-slate-400">
                  {fund.summary}...
                </p>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
