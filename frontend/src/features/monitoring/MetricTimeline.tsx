import { useId } from 'react'
import type { UsageSeries } from '../../api/monitoring'
import { timeline } from './timeline'

export function MetricTimeline({ series, label }: { series: UsageSeries; label: string }) {
  const id = useId()
  const chart = timeline(series.points)
  if (!chart) return <p className="muted">No reported values to plot.</p>
  return (
    <figure className="metric-timeline">
      <p className="metric-scale">
        Scale: 0 to {chart.upper.toLocaleString(undefined, { maximumSignificantDigits: 4 })}{' '}
        {series.unit}
      </p>
      <svg viewBox="0 0 720 210" role="img" aria-labelledby={id}>
        <title id={id}>
          {label} in {series.unit}; available values at source slice endings, with missing data left
          as gaps. The point table follows.
        </title>
        <path className="metric-axis" d="M50 30 V175 H680" />
        {chart.segments.map((segment, i) => (
          <g key={i}>
            <polyline points={segment.map((point) => `${point.x},${point.y}`).join(' ')} />
            {segment.map((point, j) => (
              <circle key={j} cx={point.x} cy={point.y} r="2.5" />
            ))}
          </g>
        ))}
      </svg>
      <figcaption>
        {series.unit} · {new Date(chart.first).toLocaleString()} to{' '}
        {new Date(chart.last).toLocaleString()} · Slice endings; missing values are gaps.
      </figcaption>
    </figure>
  )
}
