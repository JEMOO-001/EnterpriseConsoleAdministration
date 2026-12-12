import { useState } from 'react'
import { Link } from 'react-router-dom'
import { validReferenceUrl } from '../../api/reverse-references'
import type { UrlReferenceReport } from '../../api/reverse-reference-types'

/** Explicit comparison over saved source IDs; the address is text, never an outbound link. */
export function ReverseUrlReferences({
  enabled,
  loading,
  report,
  error,
  onCheck,
  onEdit,
}: {
  enabled: boolean
  loading: boolean
  report: UrlReferenceReport | null
  error: { url: string; error: Error; inputInvalid: boolean } | null
  onCheck: (url: string, start: number) => void
  onEdit: () => void
}) {
  const [url, setUrl] = useState('')
  const valid = validReferenceUrl(url)
  // An error belongs to the address it was sent for; editing the input withdraws it.
  const shown = error && error.url === url ? error : null
  const shownError = shown ? shown.error : null
  // Only a refusal of the address itself marks the input invalid; availability failures do not.
  const inputInvalid = shown ? shown.inputInvalid : false
  return (
    <section aria-labelledby="reverse-url-heading">
      <h3 id="reverse-url-heading">Find a service or layer address</h3>
      <p className="muted">
        Checks current item metadata and recognized configuration addresses for ten apps/maps
        already in your private index per click. The address is compared as text and is never
        contacted or saved.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (enabled && valid) onCheck(url, 0)
        }}
      >
        <label htmlFor="reverse-url-input">Absolute service or layer address</label>
        <input
          id="reverse-url-input"
          type="url"
          value={url}
          disabled={!enabled}
          autoComplete="off"
          spellCheck={false}
          aria-invalid={inputInvalid ? true : undefined}
          aria-describedby={shownError ? 'reverse-url-help reverse-url-error' : 'reverse-url-help'}
          onChange={(event) => {
            setUrl(event.target.value)
            onEdit()
          }}
        />
        <p className="muted" id="reverse-url-help">
          Use an HTTP(S) ArcGIS REST service address, or a numeric FeatureServer/MapServer layer.
          Remove credentials, query text (?), fragments (#) and backslashes. The path and any
          trailing slash must match exactly.
        </p>
        {shownError ? (
          <div className="error-notice" role="alert" id="reverse-url-error">
            <div>
              <strong>{inputInvalid ? 'Address not accepted' : 'Address check unavailable'}</strong>
              <p>{shownError.message}</p>
            </div>
          </div>
        ) : null}
        <details>
          <summary>How addresses are compared</summary>
          <ul className="inspection-notes">
            <li>
              The address you enter is used as typed: an empty port (host:), a bare ? or #, a
              backslash, a repaired authority such as https:/// or a trailing dot segment such as
              /0/.. is refused, not corrected. An explicit default port (:443 for HTTPS, :80 for
              HTTP) equals no port.
            </li>
            <li>
              Addresses found in apps and maps are read by the Console's URL parser first, which
              drops tabs, line breaks, leading spaces or control characters, and query/fragment
              text. The parsed path, its encoding and any trailing slash are then compared exactly.
            </li>
            <li>
              Current item metadata url and configuration url, serviceUrl and layerUrl fields are
              read, regardless of letter case. Other custom fields, resources and code are not
              scanned. Unreadable or non-comparable addresses keep the page incomplete, except a
              simple image name in a picture symbol's url. A metadata reference may remain observed
              when its configuration is unavailable. Aliases, other hosts for the same service and
              root/layer relationships are not inferred, and no access, health, unused or deletion
              conclusion is made.
            </li>
          </ul>
        </details>
        <button type="submit" className="button button-secondary" disabled={!enabled || !valid}>
          Check first ten indexed sources
        </button>
      </form>
      {loading ? (
        <p role="status" className="request-loading">
          Checking current source configurations…
        </p>
      ) : null}
      {report && report.target_url === url ? (
        <div aria-live="polite">
          <p>
            Address checked: <bdi>{report.target_url}</bdi>
          </p>
          <p className="check-meta">
            Source page starting at position {report.start + 1}. Page check completed{' '}
            {new Date(report.checked_at).toLocaleString()}.
          </p>
          {report.partial || report.withheld ? (
            <p className="inspection-warning">
              {report.partial ? 'The observation time budget ended. ' : ''}
              Some source evidence is unavailable or incomplete. Positive references below remain
              observations.
            </p>
          ) : null}
          {report.matches.length ? (
            <ul className="dependency-list">
              {report.matches.map((match) => (
                <li className="dependency-node" key={match.source.id}>
                  <strong>
                    <Link to={`/content/${match.source.id}`}>
                      <bdi>{match.source.title}</bdi>
                    </Link>
                  </strong>
                  <p>
                    {match.source.item_type} · <bdi>{match.source.owner}</bdi>
                  </p>
                  <ul className="reference-list">
                    {match.paths.map((path) => (
                      <li key={path}>
                        <code>{path}</code>
                      </li>
                    ))}
                  </ul>
                  {match.paths_truncated ? (
                    <p className="muted">Only the first three observed paths are shown.</p>
                  ) : null}
                  <p className="check-meta">
                    Saved in your index {new Date(match.observed_at).toLocaleString()} · this page
                    check completed {new Date(report.checked_at).toLocaleString()}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <p>
              No matching address was observed on this page. This does not prove unused content or
              safe deletion.
            </p>
          )}
          {report.next_start !== null ? (
            <button
              type="button"
              className="button button-secondary"
              disabled={!enabled}
              onClick={() => onCheck(url, report.next_start as number)}
            >
              Check next ten indexed sources
            </button>
          ) : (
            <p className="muted">End of this saved source catalog.</p>
          )}
          <details>
            <summary>What this address check covers</summary>
            <ul className="inspection-notes">
              {report.limitations.map((note, index) => (
                <li key={`${index}-${note}`}>{note}</li>
              ))}
            </ul>
          </details>
        </div>
      ) : null}
    </section>
  )
}
