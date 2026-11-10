import {
  type HostClockObservation,
  clockDifferenceText,
  clockIntervalText,
  clockReasonText,
  clockTimeText,
  exactMilliseconds,
  nativeSampleText,
} from '../../api/host-clock'

export function HostClockResults({ clock }: { clock: HostClockObservation | null }) {
  return (
    <section className="monitoring-evidence" aria-label="Reported clock comparison">
      <h3>Reported clock comparison</h3>
      <p className="monitoring-meta">
        One agent response stamp, bound to this request, against this Console's UTC clock · not NTP
        verification
      </p>
      {clock === null ? (
        <p>
          Clock comparison: not recorded in this result. Earlier results and retained snapshots have
          none, and it is never filled in later.
        </p>
      ) : clock.outcome === 'unknown' ? (
        <>
          <p>Clock difference: Unknown. {clockReasonText(clock.reason)}</p>
          {clock.native_sample ? <p>{nativeSampleText(clock.native_sample)}</p> : null}
        </>
      ) : (
        <>
          <p>{clockDifferenceText(clock.difference_lower_us, clock.difference_upper_us)}</p>
          <dl className="settings-list">
            <div>
              <dt>Interval (agent minus Console)</dt>
              <dd>{clockIntervalText(clock.difference_lower_us, clock.difference_upper_us)}</dd>
            </div>
            <div>
              <dt>Agent response stamp (agent clock)</dt>
              <dd>{clockTimeText(clock.agent_responded_at)}</dd>
            </div>
            <div>
              <dt>Request sent (Console clock)</dt>
              <dd>{clockTimeText(clock.console_sent_at)}</dd>
            </div>
            <div>
              <dt>Complete response received (Console clock)</dt>
              <dd>{clockTimeText(clock.console_received_at)}</dd>
            </div>
            <div>
              <dt>Elapsed (Console monotonic timer)</dt>
              <dd>{exactMilliseconds(clock.console_elapsed_us)}</dd>
            </div>
          </dl>
          <p>{nativeSampleText(clock.native_sample)}</p>
        </>
      )}
      <p>
        The interval assumes both clocks were stable during this exchange and takes reported times
        at face value. Displayed precision is not clock accuracy; resolution, gradual slew, small or
        compensating steps and the agent's honesty are not verified. Two readings are not
        simultaneous, so comparing them does not establish drift, stability or a clock step. This is
        not a health, token-error or cause verdict.
      </p>
    </section>
  )
}

export function HostClockCaptureLine({ clock }: { clock: HostClockObservation | null }) {
  if (!clock) return <p>Clock comparison: not recorded in this capture.</p>
  if (clock.outcome === 'unknown')
    return (
      <p>
        Clock comparison: Unknown · {clockReasonText(clock.reason)}
        {clock.native_sample === 'outside_freshness_bounds' ? ' · native metrics withheld' : ''}
      </p>
    )
  return (
    <p>
      Clock (agent minus Console):{' '}
      {clockIntervalText(clock.difference_lower_us, clock.difference_upper_us)}
      {clock.difference_lower_us <= 0 && clock.difference_upper_us >= 0 ? ' · includes zero' : ''}
      {clock.native_sample === 'outside_freshness_bounds' ? ' · native metrics withheld' : ''}
      {' · one bracketed exchange, not NTP'}
    </p>
  )
}
