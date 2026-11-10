import type { IncidentMember } from '../../api/incidents'

const states = {
  active: 'The current private alert is active.',
  not_current:
    'This is not the current private active alert. Overall health and cause remain unknown.',
  unknown: 'Current private alert state is unknown.',
}
export function IncidentMembers({ members }: { members: IncidentMember[] }) {
  return (
    <ul className="reference-list">
      {members.map((member) => (
        <li key={member.id}>
          <bdi>{member.id}</bdi> ·{' '}
          {member.verified_opening
            ? 'Recorded opening verified in your saved evidence'
            : 'Saved opening evidence is unavailable here'}
          {member.probe && (
            <>
              {' '}
              · {member.probe} · Opened{' '}
              <time dateTime={member.opened_at!}>
                {new Date(member.opened_at!).toLocaleString()}
              </time>
            </>
          )}
          <p className="check-meta">
            {states[member.current_state]} This relationship is an operator grouping.
          </p>
        </li>
      ))}
    </ul>
  )
}
