import { useState } from 'react'
import {
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  KeyRound,
  Link2,
  LogOut,
  RefreshCw,
  ShieldCheck,
  Wallet,
} from 'lucide-react'
import { disconnectZerodha, saveZerodhaConfig, syncZerodhaNow } from '../api'
import type { ZerodhaStatus } from '../types'

interface ZerodhaConnectCardProps {
  status: ZerodhaStatus | null
  onStatusChange: (next: ZerodhaStatus) => void
  onAfterSync: () => void
}

export function ZerodhaConnectCard({ status, onStatusChange, onAfterSync }: ZerodhaConnectCardProps) {
  const [showSetup, setShowSetup] = useState<boolean>(false)
  const [apiKey, setApiKey] = useState<string>('')
  const [apiSecret, setApiSecret] = useState<string>('')
  const [saving, setSaving] = useState<boolean>(false)
  const [syncing, setSyncing] = useState<boolean>(false)
  const [copied, setCopied] = useState<boolean>(false)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const redirectUrl = status?.redirect_url || 'http://127.0.0.1:8000/api/zerodha/callback'

  const handleCopyRedirect = () => {
    navigator.clipboard?.writeText(redirectUrl).catch(() => {})
    setCopied(true)
    window.setTimeout(() => setCopied(false), 2000)
  }

  const handleSaveCreds = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setMessage(null)
    setSaving(true)
    try {
      const next = await saveZerodhaConfig({ api_key: apiKey, api_secret: apiSecret, redirect_url: redirectUrl })
      onStatusChange(next)
      setApiKey('')
      setApiSecret('')
      setShowSetup(false)
      setMessage('API Key & Secret saved locally in SQLite. Click "Login with Zerodha Kite" to connect & sync live!')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save Zerodha API credentials')
    } finally {
      setSaving(false)
    }
  }

  const handleSyncNow = async () => {
    setError(null)
    setMessage(null)
    setSyncing(true)
    try {
      const res = await syncZerodhaNow()
      onStatusChange(res.status)
      const s = res.sync
      setMessage(
        `Synced ${s.total_holdings} live holdings (${s.equities} Equities, ${s.etfs} ETFs, ${s.mutual_funds} Coin MFs)` +
          (s.available_cash_rs !== null ? ` · Cash ₹${s.available_cash_rs.toLocaleString('en-IN')}` : '')
      )
      onAfterSync()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Live sync failed')
    } finally {
      setSyncing(false)
    }
  }

  const handleDisconnect = async () => {
    setError(null)
    setMessage(null)
    try {
      const next = await disconnectZerodha(false)
      onStatusChange(next)
      setMessage('Disconnected today’s Zerodha session (API key kept locally for next login).')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not disconnect')
    }
  }

  return (
    <div className="rounded-xl border border-orange-500/30 bg-gradient-to-r from-[#1A1320] via-[#121626] to-[#0D1322] p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <div className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-orange-400/40 bg-orange-500/15">
            <Link2 className="h-4 w-4 text-orange-300" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-bold text-white">Zerodha Kite Live Sync</h3>
              <span className="rounded-full border border-emerald-500/35 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
                Free Personal API (₹0/mo)
              </span>
              {status?.connected ? (
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/50 bg-emerald-500/20 px-2 py-0.5 text-[10px] font-bold text-emerald-200">
                  <CheckCircle2 className="h-3 w-3" /> Connected{status.user_id ? ` (${status.user_id})` : ''}
                </span>
              ) : status?.configured ? (
                <span className="rounded-full border border-amber-500/35 bg-amber-500/15 px-2 py-0.5 text-[10px] font-bold text-amber-200">
                  Key Saved ({status.api_key_preview}) · Login Needed Today
                </span>
              ) : (
                <span className="rounded-full border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] font-semibold text-slate-300">
                  Not Configured
                </span>
              )}
            </div>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Official Kite OAuth pulls Demat Equities, ETFs, T+1/T0 CNC Positions, Coin Mutual Funds &amp; Available Cash live — zero scraping.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {status?.available_cash_rs !== null && status?.available_cash_rs !== undefined && (
            <div className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-950/30 px-2.5 py-1.5 font-mono-num text-xs">
              <Wallet className="h-3.5 w-3.5 text-emerald-400" />
              <span className="text-slate-400">Kite Cash:</span>
              <strong className="text-emerald-300">
                ₹{status.available_cash_rs.toLocaleString('en-IN', { maximumFractionDigits: 0 })}
              </strong>
            </div>
          )}

          {status?.connected ? (
            <>
              <button
                onClick={handleSyncNow}
                disabled={syncing}
                className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-orange-500 to-amber-500 px-3 py-1.5 text-xs font-bold text-slate-950 transition hover:brightness-110 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
                {syncing ? 'Syncing Kite...' : 'Sync Holdings Now'}
              </button>
              <button
                onClick={handleDisconnect}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-semibold text-slate-300 hover:text-white"
              >
                <LogOut className="h-3.5 w-3.5" /> Disconnect
              </button>
            </>
          ) : status?.configured && status.login_url ? (
            <a
              href={status.login_url}
              className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-orange-500 to-amber-500 px-3.5 py-1.5 text-xs font-bold text-slate-950 transition hover:brightness-110"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Login with Zerodha Kite
            </a>
          ) : null}

          <button
            onClick={() => setShowSetup((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-orange-400/50 hover:text-white"
          >
            <KeyRound className="h-3.5 w-3.5 text-orange-300" />
            {status?.configured ? 'Update API Keys' : 'Setup Kite API'}
          </button>
        </div>
      </div>

      {/* Session / Feedback Banner */}
      {status?.session_note && !status.connected && !message && (
        <div className="mt-2.5 rounded-lg border border-amber-500/25 bg-amber-950/20 px-3 py-1.5 text-[11px] text-amber-200">
          {status.session_note}
        </div>
      )}
      {message && (
        <div className="mt-2.5 rounded-lg border border-emerald-500/35 bg-emerald-950/25 px-3 py-1.5 text-xs font-medium text-emerald-200">
          {message}
        </div>
      )}
      {error && (
        <div className="mt-2.5 rounded-lg border border-rose-500/35 bg-rose-950/25 px-3 py-1.5 text-xs font-medium text-rose-200">
          {error}
        </div>
      )}

      {/* Collapsible One-Time API Key Setup Form */}
      {showSetup && (
        <div className="mt-3.5 rounded-xl border border-slate-800 bg-slate-950/80 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-bold text-white">One-Time Setup (Free Personal App on developers.kite.trade)</span>
            <a
              href="https://developers.kite.trade/"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-semibold text-orange-300 hover:underline"
            >
              Open Kite Developer Console <ExternalLink className="h-3 w-3" />
            </a>
          </div>

          <div className="mt-2.5 flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-2 text-[11px]">
            <span className="text-slate-400">Set Redirect URL in Kite to:</span>
            <code className="font-mono-num font-bold text-sky-300">{redirectUrl}</code>
            <button
              type="button"
              onClick={handleCopyRedirect}
              className="ml-auto inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] font-semibold text-slate-200 hover:text-white"
            >
              {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
              {copied ? 'Copied' : 'Copy'}
            </button>
          </div>

          <form onSubmit={handleSaveCreds} className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-12">
            <input
              type="text"
              required
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Paste Kite API Key"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 font-mono-num text-xs text-white placeholder:text-slate-500 focus:border-orange-400 focus:outline-none sm:col-span-5"
            />
            <input
              type="password"
              required
              value={apiSecret}
              onChange={(e) => setApiSecret(e.target.value)}
              placeholder="Paste Kite API Secret"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 font-mono-num text-xs text-white placeholder:text-slate-500 focus:border-orange-400 focus:outline-none sm:col-span-5"
            />
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-orange-500 px-3 py-2 text-xs font-bold text-slate-950 hover:bg-orange-400 disabled:opacity-50 sm:col-span-2"
            >
              {saving ? 'Saving...' : 'Save Local'}
            </button>
          </form>

          <div className="mt-2 flex items-center gap-1.5 text-[10px] text-slate-500">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
            Stored strictly in your local git-ignored SQLite database (backend/data/cache.db) — never committed to GitHub.
          </div>
        </div>
      )}
    </div>
  )
}
