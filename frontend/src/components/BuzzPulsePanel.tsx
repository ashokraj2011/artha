import { useState } from 'react'
import {
  Flame,
  RefreshCw,
  TrendingUp,
  AlertTriangle,
  Briefcase,
  ExternalLink,
  KeyRound,
  X,
  CheckCircle2,
} from 'lucide-react'
import type { BuzzStockItem, MarketBuzzData } from '../types'

interface BuzzPulsePanelProps {
  data: MarketBuzzData | null
  loading: boolean
  onRefresh: () => void
  onSaveXToken: (token: string) => Promise<void>
  onSelectStock: (symbol: string) => void
}

function sentBadge(label: string): string {
  if (label.includes('Bullish')) return 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
  if (label.includes('Bearish')) return 'border-rose-500/40 bg-rose-500/15 text-rose-300'
  return 'border-slate-700 bg-slate-800 text-slate-300'
}

function StockBuzzRow({ item, onClick }: { item: BuzzStockItem; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="flex w-full items-start justify-between gap-2 rounded-lg border border-slate-800/80 bg-slate-950/65 p-2.5 text-left transition hover:border-slate-600"
    >
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-bold text-white">{item.symbol}</span>
          {item.is_owned && (
            <span className="rounded border border-sky-500/35 bg-sky-500/15 px-1 py-0.5 text-[9px] font-semibold text-sky-300">
              Owned
            </span>
          )}
          <span className="font-mono-num text-[10px] text-slate-400">{item.mention_count}x buzz</span>
        </div>
        {item.catalysts.length > 0 && (
          <div className="mt-1 flex flex-wrap gap-1">
            {item.catalysts.slice(0, 2).map((c) => (
              <span
                key={c}
                className="rounded bg-slate-800/90 px-1.5 py-0.5 text-[9px] font-medium text-amber-200"
              >
                {c}
              </span>
            ))}
          </div>
        )}
        {item.headlines[0] && (
          <p className="mt-1 line-clamp-1 text-[10px] text-slate-400">{item.headlines[0].title}</p>
        )}
      </div>

      <div className="shrink-0 text-right font-mono-num">
        <span className={`inline-block rounded-md border px-1.5 py-0.5 text-[11px] font-bold ${sentBadge(item.sentiment_label)}`}>
          {item.sentiment_score.toFixed(0)}
        </span>
      </div>
    </button>
  )
}

export function BuzzPulsePanel({
  data,
  loading,
  onRefresh,
  onSaveXToken,
  onSelectStock,
}: BuzzPulsePanelProps) {
  const [xModal, setXModal] = useState(false)
  const [xTokenInput, setXTokenInput] = useState('')
  const [savingX, setSavingX] = useState(false)

  const handleSaveToken = async () => {
    setSavingX(true)
    try {
      await onSaveXToken(xTokenInput)
      setXTokenInput('')
      setXModal(false)
    } finally {
      setSavingX(false)
    }
  }

  return (
    <section
      id="buzz-pulse-section"
      className="rounded-2xl border border-orange-500/25 bg-gradient-to-b from-[#171220] via-[#0E1320] to-[#0B101D] p-4 sm:p-5 shadow-xl shadow-black/30"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-orange-500/35 bg-orange-500/15">
            <Flame className="h-5 w-5 text-orange-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-base font-extrabold text-white sm:text-lg">
                Live Dalal Street Buzz, Broker Calls &amp; Sentiment Pulse
              </h2>
              {data && (
                <span
                  className={`rounded-full border px-2.5 py-0.5 font-mono-num text-[11px] font-bold ${sentBadge(data.market_mood)}`}
                >
                  Market Mood: {data.market_mood} ({data.market_mood_score}% Bullish)
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              Free live feeds ({data ? data.sources_active.join(' · ') : 'ET Stocks · ET Broker Calls · ET Earnings · LiveMint · Moneycontrol Buzz · Google News'}) — fused as Pillar #7 in Master Rank &amp; AI Sell Shield
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setXModal(true)}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
              data?.x_api_configured
                ? 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300'
                : 'border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800'
            }`}
          >
            <KeyRound className="h-3.5 w-3.5" />
            {data?.x_api_configured ? 'X / Twitter API Linked ✓' : 'Optional: X API Key'}
          </button>

          <button
            onClick={onRefresh}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-orange-500/35 bg-orange-500/15 px-3.5 py-2 text-xs font-bold text-orange-200 transition hover:bg-orange-500/25 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {loading ? 'Scanning Feeds...' : 'Refresh Buzz'}
          </button>
        </div>
      </div>

      {data && (
        <>
          {/* Mood Bar */}
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950/60 px-4 py-2.5 text-xs">
            <div className="flex flex-wrap items-center gap-4 font-mono-num">
              <span className="text-slate-300">
                <strong className="text-white">{data.total_articles}</strong> live articles scanned
              </span>
              <span className="text-slate-300">
                <strong className="text-amber-300">{data.stocks_mentioned}</strong> NSE tickers matched
              </span>
              <span className="text-emerald-400">▲ {data.bullish_articles} Bullish</span>
              <span className="text-rose-400">▼ {data.bearish_articles} Bearish</span>
            </div>
            <div className="h-2 w-44 overflow-hidden rounded-full bg-rose-500/40">
              <div className="h-full bg-emerald-400" style={{ width: `${data.market_mood_score}%` }} />
            </div>
          </div>

          {/* 3-Column Buzz Intelligence */}
          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
            {/* 1. Your Portfolio in the News Today */}
            <div className="rounded-xl border border-sky-500/25 bg-slate-950/40 p-3.5">
              <div className="mb-2.5 flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-sky-300">
                  <Briefcase className="h-3.5 w-3.5" /> Your Portfolio in News
                </span>
                <span className="font-mono-num text-[11px] text-slate-400">{data.portfolio_buzz.length}</span>
              </div>
              <div className="max-h-[260px] space-y-2 overflow-y-auto pr-1">
                {data.portfolio_buzz.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-500">No portfolio stocks in today&apos;s headlines.</p>
                ) : (
                  data.portfolio_buzz.slice(0, 8).map((item) => (
                    <StockBuzzRow key={item.symbol} item={item} onClick={() => onSelectStock(item.symbol)} />
                  ))
                )}
              </div>
            </div>

            {/* 2. Bullish Catalysts & Broker Buy Calls */}
            <div className="rounded-xl border border-emerald-500/25 bg-slate-950/40 p-3.5">
              <div className="mb-2.5 flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-300">
                  <TrendingUp className="h-3.5 w-3.5" /> Bullish Catalysts &amp; Broker Calls
                </span>
                <span className="font-mono-num text-[11px] text-slate-400">{data.bullish_catalysts.length}</span>
              </div>
              <div className="max-h-[260px] space-y-2 overflow-y-auto pr-1">
                {data.bullish_catalysts.slice(0, 8).map((item) => (
                  <StockBuzzRow key={item.symbol} item={item} onClick={() => onSelectStock(item.symbol)} />
                ))}
              </div>
            </div>

            {/* 3. Bearish Risk & Downgrade Alerts */}
            <div className="rounded-xl border border-rose-500/25 bg-slate-950/40 p-3.5">
              <div className="mb-2.5 flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-rose-300">
                  <AlertTriangle className="h-3.5 w-3.5" /> Risk Alerts &amp; Downgrades
                </span>
                <span className="font-mono-num text-[11px] text-slate-400">{data.bearish_alerts.length}</span>
              </div>
              <div className="max-h-[260px] space-y-2 overflow-y-auto pr-1">
                {data.bearish_alerts.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-500">No major bearish risk flags detected.</p>
                ) : (
                  data.bearish_alerts.slice(0, 8).map((item) => (
                    <StockBuzzRow key={item.symbol} item={item} onClick={() => onSelectStock(item.symbol)} />
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Live Headline Wire */}
          {data.top_headlines.length > 0 && (
            <div className="mt-4 rounded-xl border border-slate-800/90 bg-[#0A0F1C] p-3.5">
              <div className="mb-2 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                Live Catalyst &amp; Broker Wire
              </div>
              <div className="max-h-[220px] divide-y divide-slate-800/60 overflow-y-auto pr-1">
                {data.top_headlines.slice(0, 15).map((h, i) => (
                  <div key={i} className="flex flex-wrap items-center justify-between gap-2 py-2 text-xs">
                    <div className="min-w-0 flex-1">
                      <a
                        href={h.url || '#'}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 font-medium text-slate-200 hover:text-orange-300 transition"
                      >
                        <span className="line-clamp-1">{h.title}</span>
                        <ExternalLink className="h-3 w-3 shrink-0 text-slate-500" />
                      </a>
                      <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px]">
                        <span className="text-slate-500">{h.source}</span>
                        {h.symbols.map((sym) => (
                          <button
                            key={sym}
                            onClick={() => onSelectStock(sym)}
                            className="rounded bg-slate-800 px-1.5 py-0.5 font-mono-num font-bold text-sky-300 hover:bg-sky-500/20"
                          >
                            {sym}
                          </button>
                        ))}
                        {h.catalysts.map((c) => (
                          <span key={c} className="rounded bg-amber-500/15 px-1.5 py-0.5 text-amber-200">
                            {c}
                          </span>
                        ))}
                      </div>
                    </div>
                    <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${sentBadge(h.sentiment_label)}`}>
                      {h.sentiment_label}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {/* Optional X / Twitter API Bearer Token Modal */}
      {xModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-[#0D1424] p-5 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-sm font-bold text-white">Optional: Official X / Twitter API Bearer Token</h3>
              <button onClick={() => setXModal(false)} className="rounded-lg p-1 text-slate-400 hover:bg-slate-800">
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-3 text-xs leading-relaxed text-slate-400">
              All 6 Indian news, broker recommendation &amp; buzzing stock feeds already run for free with zero key.
              If you subscribe to the official X API (Basic tier+), paste your Bearer Token here to fuse FinTwit
              cashtag mentions into the exact same sentiment score.
            </p>
            <input
              type="password"
              value={xTokenInput}
              onChange={(e) => setXTokenInput(e.target.value)}
              placeholder="Paste X_BEARER_TOKEN (or leave empty to disconnect)..."
              className="mt-3 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 font-mono-num text-xs text-slate-100 focus:border-orange-500/60 focus:outline-none"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => setXModal(false)}
                className="rounded-xl border border-slate-700 px-3.5 py-1.5 text-xs font-semibold text-slate-300"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveToken}
                disabled={savingX}
                className="inline-flex items-center gap-1.5 rounded-xl bg-orange-500 px-4 py-1.5 text-xs font-bold text-slate-950 hover:bg-orange-400 disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Save &amp; Sync
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
