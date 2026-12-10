import { useEffect, useRef } from 'react'
import { createChart, ColorType, LineStyle } from 'lightweight-charts'
import type { MlEquityPoint } from '../types'

interface EquityCurveChartProps {
  points: MlEquityPoint[]
}

export function EquityCurveChart({ points }: EquityCurveChartProps) {
  const ref = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el || points.length === 0) return

    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: '#090F1C' },
        textColor: '#94a3b8',
        fontFamily: 'JetBrains Mono, Inter, sans-serif',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: 'rgba(30, 41, 59, 0.45)' },
        horzLines: { color: 'rgba(30, 41, 59, 0.45)' },
      },
      rightPriceScale: {
        borderColor: 'rgba(51, 65, 85, 0.7)',
      },
      timeScale: {
        borderColor: 'rgba(51, 65, 85, 0.7)',
        timeVisible: false,
      },
      width: el.clientWidth,
      height: 240,
    })

    const stratSeries = chart.addAreaSeries({
      lineColor: '#10b981',
      topColor: 'rgba(16, 185, 129, 0.28)',
      bottomColor: 'rgba(16, 185, 129, 0.02)',
      lineWidth: 2,
      title: 'ML Swing',
    })

    const niftySeries = chart.addLineSeries({
      color: '#64748b',
      lineWidth: 2,
      lineStyle: LineStyle.Dashed,
      title: 'NIFTY 50',
    })

    stratSeries.setData(points.map((p) => ({ time: p.time, value: p.strategy })))
    niftySeries.setData(points.map((p) => ({ time: p.time, value: p.nifty })))
    chart.timeScale().fitContent()

    const ro = new ResizeObserver((entries) => {
      for (const e of entries) {
        chart.applyOptions({ width: e.contentRect.width })
      }
    })
    ro.observe(el)

    return () => {
      ro.disconnect()
      chart.remove()
    }
  }, [points])

  return (
    <div className="rounded-xl border border-slate-800 bg-[#090F1C] p-3">
      <div className="mb-2 flex items-center justify-between text-[11px]">
        <span className="font-semibold text-slate-300">Out-of-Sample Equity Curve (Base = 100)</span>
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5 text-emerald-400">
            <span className="h-2 w-2 rounded-full bg-emerald-400" /> ML Swing Strategy
          </span>
          <span className="inline-flex items-center gap-1.5 text-slate-400">
            <span className="h-0.5 w-3 border-t-2 border-dashed border-slate-400" /> NIFTY 50
          </span>
        </div>
      </div>
      <div ref={ref} className="w-full" />
    </div>
  )
}
