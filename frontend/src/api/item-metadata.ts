export const metadataFieldLabels = {
  title: 'Title',
  tags: 'Tags',
  summary: 'Summary',
  description: 'Description',
  thumbnail: 'Thumbnail',
  credits: 'Credits',
  terms: 'Terms of use',
} as const

export interface ItemMetadataCheck {
  field: keyof typeof metadataFieldLabels
  state: 'provided' | 'missing' | 'unknown'
}

export function metadataChecks(value: unknown): ItemMetadataCheck[] | null {
  if (value === undefined || value === null) return null
  const refuse = () => {
    throw new Error('The item metadata review could not be verified.')
  }
  if (!Array.isArray(value) || value.length !== 7) return refuse()
  const checks = new Map<ItemMetadataCheck['field'], ItemMetadataCheck>()
  for (const candidate of value) {
    if (
      !candidate ||
      typeof candidate !== 'object' ||
      Array.isArray(candidate) ||
      typeof candidate.field !== 'string' ||
      !Object.hasOwn(metadataFieldLabels, candidate.field) ||
      !['provided', 'missing', 'unknown'].includes(candidate.state)
    )
      return refuse()
    const field = candidate.field as ItemMetadataCheck['field']
    if (checks.has(field)) return refuse()
    checks.set(field, { field, state: candidate.state })
  }
  return Object.keys(metadataFieldLabels).map((field) =>
    checks.get(field as ItemMetadataCheck['field'])!,
  )
}
