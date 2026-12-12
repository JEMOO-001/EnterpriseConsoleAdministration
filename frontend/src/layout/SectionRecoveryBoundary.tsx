import { Component, type ErrorInfo, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'

interface SectionBoundaryProps {
  children: ReactNode
  resetKey: string
}

interface SectionBoundaryState {
  failed: boolean
  loadFailed: boolean
  resetKey: string
}

/** React's error boundary API requires a class; raw exceptions are never copied into state. */
class SectionErrorBoundary extends Component<SectionBoundaryProps, SectionBoundaryState> {
  override state = { failed: false, loadFailed: false, resetKey: this.props.resetKey }

  static getDerivedStateFromProps(props: SectionBoundaryProps, state: SectionBoundaryState) {
    return props.resetKey === state.resetKey
      ? null
      : { failed: false, loadFailed: false, resetKey: props.resetKey }
  }

  static getDerivedStateFromError(error: unknown) {
    const loadFailed =
      error instanceof Error &&
      /dynamically imported module|loading chunk|importing a module script/i.test(error.message)
    return { failed: true, loadFailed }
  }

  override componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Console section failed to render', error.name, info.componentStack)
  }

  override render() {
    if (!this.state.failed) return this.props.children
    return (
      <section className="empty-state" role="alert" aria-labelledby="section-recovery-heading">
        <h1 id="section-recovery-heading">This section could not be displayed</h1>
        <p>
          {this.state.loadFailed
            ? 'The browser could not load this screen’s code. Reload the Console and try again.'
            : 'A rendering error occurred. Open another section or reload the Console to try again.'}
        </p>
        <p>
          Reloading does not undo a change already requested. Check its saved status before trying
          that action again.
        </p>
        <div className="detail-actions">
          <button
            className="button button-primary"
            type="button"
            onClick={() => window.location.reload()}
          >
            Reload console
          </button>
          <Link className="button button-secondary" to="/">
            Open overview
          </Link>
        </div>
      </section>
    )
  }
}

/** Navigation starts a new section scope. A failed lazy import is retried only by an explicit reload. */
export function SectionRecoveryBoundary({ children }: { children: ReactNode }) {
  const location = useLocation()
  return (
    <SectionErrorBoundary resetKey={`${location.pathname}${location.search}`}>
      {children}
    </SectionErrorBoundary>
  )
}
