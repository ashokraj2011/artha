import { useEffect, useRef, useState } from 'react'
import { createChart, ColorType, LineStyle, type IChartApi } from 'lightweight-charts'
import type { CandlePoint } from '../types'

interface CandlestickChartProps {
  candles: CandlePoint[]
  target1: number
  stopLoss: number
  currentPrice: number
  avgCost?: number | null
}

export function CandlestickChart({ candles, target1, stopLoss, currentPrice, avgCost }: CandlestickChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const [range, setRange] = useState<'3M' | '6M' | '1Y'>('6M')

  useEffect(() => {
    const el = containerRef.current
    if (!el || candles.length === 0) return

    const sliceCount = range === '3M' ? 66 : range === '6M' ? 132 : 240
    const visible = candles.slice(-sliceCount)

    const chart: IChartApi = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: '#090F1C' },
        textColor: '#94a3b8',
        fontFamily: 'JetBrains Mono, Inter, sans-serif',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: 'rgba(30, 41, 59, 0.5)' },
        horzLines: { color: 'rgba(30, 41, 59, 0.5)' },
      },
      crosshair: {
        vertLine: { color: 'rgba(148, 163, 184, 0.35)', width: 1, style: LineStyle.Dashed },
        horzLine: { color: 'rgba(148, 163, 184, 0.35)', width: 1, style: LineStyle.Dashed },
      },
      rightPriceScale: {
        borderColor: 'rgba(51, 65, 85, 0.7)',
        scaleMargins: { top: 0.12, bottom: 0.24 },
      },
      timeScale: {
        borderColor: 'rgba(51, 65, 85, 0.7)',
        timeVisible: false,
      },
      width: el.clientWidth,
      height: 360,
    })

    const candleSeries = chart.addCandlestickSeries({
      upColor: '#10b981',
      downColor: '#f43f5e',
      borderVisible: false,
      wickUpColor: '#10b981',
      wickDownColor: '#f43f5e',
    })

    candleSeries.setData(
      visible.map((c) => ({
        time: c.time,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      }))
    )

    // Volume histogram
    const volumeSeries = chart.addHistogramSeries({
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    })
    volumeSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
    })
    volumeSeries.setData(
      visible.map((c) => ({
        time: c.time,
        value: c.volume,
        color: c.close >= c.open ? 'rgba(16, 185, 129, 0.28)' : 'rgba(244, 63, 94, 0.25)',
      }))
    )

    // EMA 20 / 50 / 200 overlays
    const ema20Series = chart.addLineSeries({
      color: '#fbbf24',
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    })
    ema20Series.setData(
      visible.filter((c) => c.ema20 !== null).map((c) => ({ time: c.time, value: c.ema20 as number }))
    )

    const ema50Series = chart.addLineSeries({
      color: '#38bdf8',
      lineWidth: 2,
      priceLineVisible: false,
      lastValueVisible: false,
    })
    ema50Series.setData(
      visible.filter((c) => c.ema50 !== null).map((c) => ({ time: c.time, value: c.ema50 as number }))
    )

    const ema200Series = chart.addLineSeries({
      color: '#a78bfa',
      lineWidth: 2,
      priceLineVisible: false,
      lastValueVisible: false,
    })
    ema200Series.setData(
      visible.filter((c) => c.ema200 !== null).map((c) => ({ time: c.time, value: c.ema200 as number }))
    )

    // Price levels: Target 1, Entry, Stop Loss
    candleSeries.createPriceLine({
      price: target1,
      color: '#10b981',
      lineWidth: 2,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: true,
      title: 'TARGET 1',
    })

    candleSeries.createPriceLine({
      price: currentPrice,
      color: '#38bdf8',
      lineWidth: 1,
      lineStyle: LineStyle.Dotted,
      axisLabelVisible: false,
      title: 'ENTRY',
    })

    candleSeries.createPriceLine({
      price: stopLoss,
      color: '#f43f5e',
      lineWidth: 2,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: true,
      title: 'STOP LOSS',
    })

    if (avgCost && avgCost > 0) {
      candleSeries.createPriceLine({
        price: avgCost,
        color: '#f59e0b',
        lineWidth: 2,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: true,
        title: 'YOUR AVG',
      })
    }

    chart.timeScale().fitContent()

    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        chart.applyOptions({ width: entry.contentRect.width })
      }
    })
    ro.observe(el)

    return () => {
      ro.disconnect()
      chart.remove()
    }
  }, [candles, range, target1, stopLoss, currentPrice, avgCost])

  return (
    <div className="rounded-xl border border-slate-800 bg-[#090F1C] p-3">
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-3 text-[11px]">
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2 w-2 rounded-full bg-amber-400" /> EMA 20
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2 w-2 rounded-full bg-sky-400" /> EMA 50
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="h-2 w-2 rounded-full bg-violet-400" /> EMA 200
          </span>
          <span className="inline-flex items-center gap-1.5 text-emerald-400">
            <span className="h-0.5 w-3 border-t-2 border-dashed border-emerald-400" /> Swing Target
          </span>
          <span className="inline-flex items-center gap-1.5 text-rose-400">
            <span className="h-0.5 w-3 border-t-2 border-dashed border-rose-400" /> Stop Loss
          </span>
        </div>

        <div className="flex items-center rounded-lg border border-slate-800 bg-slate-900 p-0.5">
          {(['3M', '6M', '1Y'] as const).map((r) => (
            <button
              key={r}
              onClick={() => setRange(r)}
              className={`rounded-md px-2.5 py-0.5 font-mono-num text-[11px] font-semibold transition ${
                range === r ? 'bg-slate-700 text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {r}
            </button>
          ))}
        </div>
      </div>

      <div ref={containerRef} className="w-full" />
    </div>
  )
}
