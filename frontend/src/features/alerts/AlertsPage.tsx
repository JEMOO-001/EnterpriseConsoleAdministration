import { useEffect, useState, useSyncExternalStore } from 'react'
import { Link } from 'react-router-dom'
import { useConsoleSession } from '../auth/session-context'
import IncidentsWorkspace from '../incidents/IncidentsWorkspace'
import { CertificateNotices } from './CertificateNotices'
import { CertificateEvidence } from './CertificateEvidence'
import { AlertsController } from './alerts-controller'
import { AlertHistory, EvidenceList } from './AlertHistory'
import { AlertRecords } from './AlertRecords'
import { ArchiveRequests } from './ArchiveRequests'
import { MaintenanceRequests } from './MaintenanceRequests'
import { EvaluationRequests } from './EvaluationRequests'
import { JobNotices } from './JobNotices'
import { NoticeArchives } from './NoticeArchives'
import { AlertPreview } from './AlertPreview'
import { AlertArchivePreview } from './AlertArchivePreview'
import { MaintenanceControls } from './MaintenanceControls'
import { MaintenancePreview } from './MaintenancePreview'
import { UnresolvedEvaluations } from './AlertRecovery'
import { probeName } from './labels'
import { ALERT_EVALUATION_LIMIT, canPreviewRule } from '../../api/alerts'
import '../../styles/operations.css'

function PrivateAlerts({ context }: { context: string }) {
  const [controller] = useState(() => new AlertsController(context))
  useEffect(() => {
    void controller.activate()
    return () => controller.dispose()
  }, [controller])
  return (
    <>
      <AlertsWorkspace controller={controller} />
      <CertificateEvidence key={'certificates:' + context} context={context} />
      <CertificateNotices key={'certificate-notices:' + context} context={context} />
      <AlertRecords key={context} context={context} />
      <EvaluationRequests
        key={'requests:' + context}
        context={context}
        onRestore={controller.restoreRequest}
      />
      <MaintenanceRequests
        key={'maintenance-requests:' + context}
        context={context}
        family="maintenance"
        onRestore={controller.restoreMaintenanceRequest}
      />
      <ArchiveRequests
        key={'archive-requests:' + context}
        context={context}
        onRestore={controller.restoreArchiveRequest}
      />
      <JobNotices key={context} context={context} />
      <NoticeArchives key={'notice-archives:' + context} context={context} />
      <IncidentsWorkspace key={context} context={context} />
    </>
  )
}

function AlertsWorkspace({ controller }: { controller: AlertsController }) {
  const state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  return (
    <div>
      <header className="page-heading">
        <div>
          <p className="muted">Saved observations · Private to your account</p>
          <h1>Alerts & incidents</h1>
          <p>
            Evaluate saved public endpoint checks from the Console host. These historical
            observations do not establish whole-environment health or a shared cause.
          </p>
        </div>
      </header>
      <section className="operations-record" aria-labelledby="alert-policy-heading">
        <h2 id="alert-policy-heading">Public endpoint alert policies</h2>
        <p>
          Three distinct, ordered Down observations within 30 minutes open one alert. Two newer
          Healthy observations settle it. Unknown, missing, old or overlapping evidence leaves alert
          state unchanged. Internal retries count as one job.
        </p>
        <p>
          Evaluation uses only your latest completed health jobs and saves a private in-app entry
          when an alert opens or recovers. Collection is managed in{' '}
          <Link to="/jobs">Collector jobs</Link>.
        </p>
        <p>
          Other rule sources, scheduled evaluation and external notification channels are still
          pending. Private operator incident grouping is available below.
        </p>
        <button
          className="button button-secondary"
          disabled={state.busy}
          onClick={() => void controller.load()}
        >
          Load current local status
        </button>
        {state.status && (
          <p className="check-meta">
            Local records read at {new Date(state.status.checked_at).toLocaleString()}.
          </p>
        )}
        {state.status?.rules.map((rule) => (
          <div className="operations-evidence" key={rule.probe}>
            <h3>{probeName[rule.probe]}</h3>
            <p>
              {rule.active_alert ? 'Open alert' : 'No open alert in this private history'}
              {' · '}Revision {rule.revision}
            </p>
            {rule.retained_evaluations !== undefined && rule.archived_evaluations !== undefined && (
              <p>
                Recent evaluations: {rule.retained_evaluations} · Archived evaluations:{' '}
                {rule.archived_evaluations}
              </p>
            )}
            {rule.active_since && <p>Opened {new Date(rule.active_since).toLocaleString()}</p>}
            {rule.active_evidence && <EvidenceList evidence={rule.active_evidence} />}
            <button
              className="button button-secondary"
              disabled={
                state.busy ||
                state.uncertain ||
                !!state.preview ||
                !!state.archive ||
                !!state.maintenance ||
                !state.status?.latest_job_id ||
                !canPreviewRule(rule)
              }
              onClick={() => void controller.preview(rule.probe)}
            >
              {(rule.retained_evaluations ?? rule.revision) === ALERT_EVALUATION_LIMIT
                ? 'Preview recovery from latest saved jobs'
                : 'Preview latest saved jobs'}
            </button>
            <button
              className="button button-secondary"
              disabled={
                state.busy ||
                state.uncertain ||
                !!state.preview ||
                !!state.archive ||
                !!state.maintenance ||
                (rule.retained_evaluations ?? 0) <=
                  (rule.active_alert && rule.active_alert !== rule.last_evaluation?.id ? 2 : 1) ||
                (rule.archived_evaluations ?? 1000) >= 1000
              }
              onClick={() => void controller.previewArchive(rule.probe)}
            >
              Preview older history archive
            </button>
            {rule.maintenance && (
              <MaintenanceControls
                key={rule.revision + ':' + rule.maintenance.revision}
                probe={rule.probe}
                state={rule.maintenance}
                controller={controller}
                disabled={
                  state.busy ||
                  state.uncertain ||
                  !!state.preview ||
                  !!state.archive ||
                  !!state.maintenance
                }
              />
            )}
          </div>
        ))}
        {state.status && !state.status.latest_job_id && (
          <p>No completed health jobs are available here.</p>
        )}
        <p className="check-meta">
          Each endpoint keeps up to 100 recent ordinary evaluations and one slot reserved for
          recovery of its existing active alert. Explicit archive preserves older records and the
          active opening/latest processed evidence; no counter reset or deletion. Archive storage is
          bounded to 1,000 evaluations per endpoint and 10,000 across the Console.
        </p>
      </section>
      {state.busy && <p role="status">Reading or saving local alert records…</p>}
      {state.error && (
        <div className="error-notice" role="alert">
          {state.error}
        </div>
      )}
      <UnresolvedEvaluations references={state.unresolved} />
      {state.preview && (
        <AlertPreview
          key={state.preview.id}
          preview={state.preview}
          busy={state.busy}
          uncertain={state.uncertain}
          recovery={state.recovery}
          unresolvedCount={state.unresolved.length}
          controller={controller}
        />
      )}
      {state.archive && (
        <AlertArchivePreview
          key={state.archive.id}
          preview={state.archive}
          busy={state.busy}
          uncertain={state.uncertain}
          controller={controller}
        />
      )}
      {state.maintenance && (
        <MaintenancePreview
          key={state.maintenance.id}
          preview={state.maintenance}
          busy={state.busy}
          uncertain={state.uncertain}
          controller={controller}
        />
      )}
      <AlertHistory history={state.history} />
      {state.history && (
        <div className="detail-actions">
          <button
            className="button button-secondary"
            disabled={state.busy}
            onClick={() => void controller.page(0, 'recent')}
          >
            Recent history
          </button>
          <button
            className="button button-secondary"
            disabled={state.busy}
            onClick={() => void controller.page(0, 'archived')}
          >
            Archived history
          </button>
          {state.history.next_start !== -1 && (
            <button
              className="button button-secondary"
              disabled={state.busy}
              onClick={() => void controller.page(state.history!.next_start)}
            >
              Older history
            </button>
          )}
        </div>
      )}
    </div>
  )
}

export function AlertsPage() {
  const session = useConsoleSession()
  if (session.pending || session.changing)
    return <p role="status">Checking your Console account…</p>
  if (session.status?.state !== 'authenticated')
    return (
      <section className="empty-state">
        <h1>Sign in to inspect your alerts</h1>
        <p>Saved evidence, alerts and inbox entries belong to your verified Portal account.</p>
        <Link className="button button-primary" to="/signin">
          Sign in to Portal
        </Link>
      </section>
    )
  return <PrivateAlerts key={session.status.context_id} context={session.status.context_id} />
}
