import type { Sharing } from '../../api/content-types'
const labels: Record<Sharing, string> = {
  public: 'Public',
  org: 'Organization',
  shared: 'Groups',
  private: 'Private',
  unknown: 'Unknown',
}
export function SharingBadge({ sharing }: { sharing: Sharing }) {
  return <span className="sharing-label">{labels[sharing]}</span>
}
