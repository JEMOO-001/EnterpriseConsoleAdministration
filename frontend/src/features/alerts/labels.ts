import type { SavedNotice } from '../../api/notice-archive-contract'

export const probeName = { portal: 'Portal health endpoint', sharing: 'Sharing API' }

export function noticeLabel(record: SavedNotice) {
  return 'job' in record
    ? record.job.kind.replaceAll('_', ' ') + ' · Job ' + record.job.id
    : record.source.evidence.target + ' · ' + record.source.threshold + ' expiry notice'
}
