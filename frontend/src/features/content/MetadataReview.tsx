import { metadataFieldLabels, type ItemMetadataCheck } from '../../api/item-metadata'

const states = { provided: 'Provided', missing: 'Not provided', unknown: 'Not verified' }

export function MetadataReview({ checks }: { checks?: ItemMetadataCheck[] | null }) {
  return (
    <section className="settings-section">
      <h2>Metadata review</h2>
      <p className="muted">Presence checks only; review the content before publishing.</p>
      {checks ? (
        <dl className="settings-list">
          {checks.map((check) => (
            <div key={check.field}>
              <dt>{metadataFieldLabels[check.field]}</dt>
              <dd>{states[check.state]}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p>Metadata checks were not included in this result.</p>
      )}
    </section>
  )
}
