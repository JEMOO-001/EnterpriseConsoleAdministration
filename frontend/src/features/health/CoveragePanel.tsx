import { ArrowRight, Check, Circle } from 'lucide-react'
import { Link } from 'react-router-dom'
const layers = [
  {
    name: 'Infrastructure',
    detail: 'OS, disk, network, and database metrics',
    path: '/datastores',
    connected: false,
  },
  {
    name: 'Gateway',
    detail: 'Web Adaptor, proxy, DNS, and certificates',
    path: '/health',
    connected: false,
  },
  {
    name: 'Platform',
    detail: 'Portal endpoint probes connected',
    path: '/health',
    connected: true,
  },
  {
    name: 'Services',
    detail: 'Federated servers and service health',
    path: '/services',
    connected: false,
  },
  {
    name: 'Content',
    detail: 'On-demand item references and sharing evidence',
    path: '/dependencies',
    connected: true,
  },
]
export function CoveragePanel() {
  return (
    <section className="coverage-panel" aria-labelledby="coverage-title">
      <div className="section-heading">
        <h2 id="coverage-title">Monitoring coverage</h2>
        <span className="muted">2 of 5 layers partially connected</span>
      </div>
      <ul className="coverage-list">
        {layers.map((layer) => (
          <li key={layer.name}>
            {layer.connected ? (
              <Check size={17} className="coverage-connected" aria-label="Partially connected" />
            ) : (
              <Circle size={15} className="coverage-pending" aria-label="Not connected" />
            )}
            <div>
              <strong>{layer.name}</strong>
              <span>{layer.detail}</span>
            </div>
            <Link to={layer.path} aria-label={`Open ${layer.name} section`}>
              <ArrowRight size={17} />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}
