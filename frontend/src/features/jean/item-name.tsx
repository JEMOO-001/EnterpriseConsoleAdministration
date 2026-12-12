import { TypeBadge } from '../easy/easy-kit'
import { readableName } from './readable-name'

/**
 * An item or a linked service: the readable name, with its type on a small badge
 * underneath. Every list in the Console uses this, so one type keeps one colour and
 * one position (under the name) everywhere.
 */
export function ItemName({
  title,
  type,
  detail,
}: {
  title: string | null | undefined
  type?: string | null
  detail?: string | null
}) {
  const readable = readableName(title, type)
  const extra = detail ?? readable.detail
  return (
    <span className="j-name">
      <span className="j-name-text">
        <bdi>{readable.name}</bdi>
      </span>
      {readable.badgeType ? <TypeBadge type={readable.badgeType} /> : null}
      {extra ? <span className="j-muted j-name-detail">{extra}</span> : null}
    </span>
  )
}
