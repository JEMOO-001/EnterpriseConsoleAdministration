import {
  type RestartIndicators,
  restartIndicatorLabel,
  restartStateText,
} from '../../api/host-restart-indicators'

/** The fixed checks of one result or capture, each with its own state and fixed reason. */
export function RestartIndicatorList({ indicators }: { indicators: RestartIndicators }) {
  return (
    <dl className="settings-list">
      {indicators.indicators.map((item) => (
        <div key={item.indicator}>
          <dt>{restartIndicatorLabel(item.indicator)}</dt>
          <dd>{restartStateText(item)}</dd>
        </div>
      ))}
    </dl>
  )
}

export function RestartIndicatorResults({
  indicators,
  sampledAt,
}: {
  indicators: RestartIndicators | null
  sampledAt: string
}) {
  return (
    <section className="monitoring-evidence" aria-label="Selected restart indicators">
      <h3>Selected restart indicators</h3>
      <p className="monitoring-meta">
        Windows sample: {new Date(sampledAt).toLocaleString()} · Scope: three fixed local registry
        locations on the agent host (64-bit view), checked one after another
      </p>
      {indicators ? (
        <>
          <RestartIndicatorList indicators={indicators} />
          <p>Selected checks: {indicators.completeness}</p>
        </>
      ) : (
        <p>
          Restart indicators: not reported in this result. Reporting them may require enabling the
          optional reader or an updated agent; the reason is not established here.
        </p>
      )}
      <RestartIndicatorNote />
    </section>
  )
}

export function RestartIndicatorNote() {
  return (
    <p>
      Observed means only that a selected key or value existed; value type and contents are not
      examined. It is not proof that a restart is required or beneficial, and not an instruction to
      restart. Not observed applies only to that location at that read, and Unknown is never a
      negative. Flags can be stale or set by other software, other restart requirements are not
      covered, and the checks are not one atomic snapshot. No urgency, health or cause is inferred.
    </p>
  )
}

/** Compact summary of one retained capture; its own fixed checks stay inspectable. */
export function RestartIndicatorCaptureLine({
  indicators,
}: {
  indicators: RestartIndicators | null
}) {
  if (!indicators) return <p>Restart indicators: not reported in this capture.</p>
  const count = (state: string) =>
    indicators.indicators.filter((item) => item.state === state).length
  return (
    <details>
      <summary>
        Restart indicators: {count('observed')} observed, {count('not_observed')} not observed,{' '}
        {count('unknown')} unknown · selected checks {indicators.completeness}
        {' · presence evidence only, not a restart instruction'}
      </summary>
      <RestartIndicatorList indicators={indicators} />
    </details>
  )
}
