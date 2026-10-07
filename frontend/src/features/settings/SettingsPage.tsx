import { ExternalLink } from 'lucide-react'
import { PageHeading } from '../../components/PageHeading'
import { useHealthOverview } from '../health/useHealthOverview'
export function SettingsPage() {
  const { data, isPending, isError } = useHealthOverview()
  return (
    <>
      <PageHeading
        title="Settings & security"
        description="Connection details and the current operating boundaries of the Console."
      />
      <section className="settings-section">
        <h2>Configured environment</h2>
        {isPending ? <p role="status">Loading connection details…</p> : null}
        {isError ? (
          <p role="alert">Connection details are unavailable. Confirm the backend is running.</p>
        ) : null}
        {data ? (
          <dl className="settings-list">
            <div>
              <dt>Portal URL</dt>
              <dd>
                <a href={data.portal_url} target="_blank" rel="noreferrer">
                  {data.portal_url}
                  <ExternalLink size={14} />
                </a>
              </dd>
            </div>
            <div>
              <dt>Expected ArcGIS version</dt>
              <dd>
                {data.expected_arcgis_version}
                <span className="table-secondary">
                  Configured value; not detected from the deployment.
                </span>
              </dd>
            </div>
            <div>
              <dt>Target operating system</dt>
              <dd>{data.target_os}</dd>
            </div>
            <div>
              <dt>Operating mode</dt>
              <dd>Local, read only</dd>
            </div>
            <div>
              <dt>Check cache</dt>
              <dd>{data.cache_seconds} seconds</dd>
            </div>
            <div>
              <dt>TLS verification</dt>
              <dd>Enabled</dd>
            </div>
          </dl>
        ) : null}
      </section>
      <section className="settings-note">
        <h2>Connection setup</h2>
        <p>
          The Portal address is configured on the backend. No ArcGIS credentials are sent to the
          browser.
        </p>
        <p>
          Content inspection defaults to anonymous access. An optional Portal token can be
          configured on the backend for a permitted identity; it is never sent to the browser.
          Console sign-in, organization settings, and administration controls are planned. This
          setup listens on localhost.
        </p>
      </section>
    </>
  )
}
