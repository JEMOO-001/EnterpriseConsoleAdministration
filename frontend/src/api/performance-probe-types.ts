export type PerformanceProbeKind = 'portal-information' | 'portal-search'

export type NetworkPhaseCode =
  | 'connection_name_lookup_tcp'
  | 'tls_negotiation'
  | 'http11_request_headers'
  | 'http11_request_body'
  | 'http11_response_headers'
  | 'http11_response_body'
  | 'http11_response_close'

export const networkPhaseLabels: Record<NetworkPhaseCode, string> = {
  connection_name_lookup_tcp: 'Connection (combined name lookup and TCP)',
  tls_negotiation: 'TLS negotiation',
  http11_request_headers: 'HTTP/1.1 request headers',
  http11_request_body: 'HTTP/1.1 request body',
  http11_response_headers: 'HTTP/1.1 response headers wait',
  http11_response_body: 'HTTP/1.1 response body stream',
  http11_response_close: 'HTTP/1.1 response close',
}

export interface NetworkPhase {
  cycle: number
  code: NetworkPhaseCode
  label: string
  status: 'complete' | 'failed' | 'cancelled' | 'incomplete'
  started_at: string | null
  finished_at: string | null
  duration_ms: string | null
  error_class: string | null
  issues: string[]
}

interface PerformanceProbeObservation {
  status: 'completed' | 'failed'
  checked_at: string
  duration_ms: string | null
  http_status: number | null
  arcgis_code: number | null
  error_class: string | null
  network_phases: {
    status: 'complete' | 'partial'
    phases: NetworkPhase[]
    native_event_names: string[]
    unobserved_phase_codes: NetworkPhaseCode[]
    issues: string[]
    error_class: string | null
  }
  limitations: string[]
}

export interface PortalPerformanceProbeResult extends PerformanceProbeObservation {
  kind: PerformanceProbeKind
  label: 'Portal Sharing information' | 'Authenticated Portal search'
  source_key?: null
  service_key?: null
  returned_count?: null
}

export interface ServerInformationProbeResult extends PerformanceProbeObservation {
  kind: 'server-information'
  label: 'Configured Server information'
  source_key: string
  service_key?: null
  returned_count?: null
}

export type ServiceQueryProbeResult = PerformanceProbeObservation & {
  kind: 'service-empty-count'
  label: 'Configured service empty-count query'
  source_key: string
  service_key: string
} & ({ status: 'completed'; returned_count: 0 } | { status: 'failed'; returned_count: null })

export interface ConfiguredServiceProbe {
  key: string
  label: string
  source_key: string
}

export type PerformanceProbeResult =
  PortalPerformanceProbeResult | ServerInformationProbeResult | ServiceQueryProbeResult

export interface PerformanceProbeExecution<
  Result extends PerformanceProbeResult = PerformanceProbeResult,
> {
  traceId: string
  result: Result
}
