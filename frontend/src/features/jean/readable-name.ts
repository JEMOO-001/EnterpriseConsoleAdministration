/**
 * A name a person can read. Portal returns raw service URLs for some linked things
 * (https://portal.example.com/server/rest/services/world_administrative_boundaries/MapServer/0);
 * a URL is never shown as a title. The service name becomes the name, the server kind
 * becomes the type badge (same colour as the matching item type), and the layer number
 * is the small line under it.
 */

const SERVER_TYPES: Record<string, string> = {
  featureserver: 'Feature Service',
  mapserver: 'Map Service',
  imageserver: 'Image Service',
  vectortileserver: 'Vector Tile Service',
  sceneserver: 'Scene Service',
  geometryserver: 'Geometry Service',
  gpserver: 'Geoprocessing Service',
  naserver: 'Network Analysis Service',
  streamserver: 'Stream Service',
  tileserver: 'Tile Service',
}

export interface ReadableName {
  name: string
  /** Portal type for the badge under the name; null when there is nothing to say. */
  badgeType: string | null
  /** Small line under the badge, such as "layer 16"; null when there is none. */
  detail: string | null
}

function pretty(segment: string): string {
  let text = segment
  try {
    text = decodeURIComponent(segment)
  } catch {
    /* a malformed escape keeps the raw segment */
  }
  return text.replace(/[_+]+/g, ' ').replace(/\s+/g, ' ').trim()
}

export function readableName(
  title: string | null | undefined,
  itemType?: string | null,
): ReadableName {
  const raw = (title ?? '').trim()
  if (!/^https?:\/\//i.test(raw)) {
    return { name: raw || 'Unnamed link', badgeType: itemType ?? null, detail: null }
  }
  let url: URL
  try {
    url = new URL(raw)
  } catch {
    return { name: raw, badgeType: itemType ?? null, detail: null }
  }
  const segments = url.pathname.split('/').filter(Boolean)
  const server = segments.findIndex((segment) => SERVER_TYPES[segment.toLowerCase()] !== undefined)
  if (server === -1) {
    const last = segments.length ? pretty(segments[segments.length - 1]) : url.hostname
    return { name: last, badgeType: itemType ?? null, detail: url.hostname }
  }
  const kind = SERVER_TYPES[segments[server].toLowerCase()]
  const service = server > 0 ? pretty(segments[server - 1]) : url.hostname
  const layer = segments[server + 1] ? pretty(segments[server + 1]) : null
  return {
    name: service,
    badgeType: itemType ?? kind,
    detail: layer ? `layer ${layer}` : null,
  }
}
