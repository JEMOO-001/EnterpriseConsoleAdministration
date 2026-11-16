import { memo } from 'react'
import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { PortalItem } from '../../api/content-types'
import { SharingBadge } from './SharingBadge'

// Memoised: the content page re-renders on every session/health poll, and the
// 20 rows need not re-render when the items array is unchanged.
export const ContentTable = memo(({ items }: { items: PortalItem[] }) => {
  if (!items.length)
    return (
      <div className="empty-state">
        <h2>No visible items match</h2>
        <p>
          Clear the filters or review the Console identity. An empty anonymous result does not mean
          the Portal has no content.
        </p>
      </div>
    )
  return (
    <div className="table-scroll">
      <table className="probe-table content-table">
        <caption className="sr-only">Portal-visible content items</caption>
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col">Owner</th>
            <th scope="col">Sharing</th>
            <th scope="col">Modified</th>
            <th scope="col">
              <span className="sr-only">Details</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id}>
              <td>
                <Link to={`/content/${item.id}`} className="item-title">
                  {item.title}
                </Link>
                <span className="table-secondary">{item.item_type}</span>
              </td>
              <td>{item.owner}</td>
              <td>
                <SharingBadge sharing={item.sharing} />
              </td>
              <td className="item-date">
                {item.modified_ms !== null && Math.abs(item.modified_ms) <= 8640000000000000
                  ? new Date(item.modified_ms).toLocaleDateString()
                  : 'Not reported'}
              </td>
              <td>
                <Link
                  className="text-button"
                  to={`/content/${item.id}`}
                  aria-label={`Inspect ${item.title}`}
                >
                  <ArrowRight size={16} />
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
})
