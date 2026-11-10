import { type SystemHandles, handleCountText } from '../../api/host-handles'
import { EvidenceNotes } from './WindowsResults'

export function HandleResults({
  handles,
  sampledAt,
}: {
  handles: SystemHandles | null
  sampledAt: string
}) {
  return (
    <section className="monitoring-evidence" aria-label="System handle count observation">
      <h3>System handle count</h3>
      <p className="monitoring-meta">
        Windows sample: {new Date(sampledAt).toLocaleString()} · Scope: whole agent host
        (system-wide), one point observation
      </p>
      {handles ? (
        <>
          <p>Open handles: {handleCountText(handles.handle_count)}</p>
          <EvidenceNotes evidence={handles} />
        </>
      ) : (
        <p>
          System handle count: not reported in this result. Reporting it may require enabling the
          optional handle reader or an updated agent; the reason is not established here.
        </p>
      )}
      <p>
        The sample time labels the containing agent sample, not the exact native call. One count is
        not a rate, window, capacity limit, per-process leak verdict, health state or cause, and it
        is never totalled across hosts.
      </p>
    </section>
  )
}

export function HandleCaptureLine({ handles }: { handles: SystemHandles | null }) {
  if (!handles) return <p>System handle count: not reported in this capture.</p>
  return (
    <p>
      System handles: {handleCountText(handles.handle_count)} · {handles.completeness}
      {handles.issues.length ? ` · ${handles.issues.map((issue) => issue.message).join(' ')}` : ''}
      {' · system-wide point observation, not health'}
    </p>
  )
}
