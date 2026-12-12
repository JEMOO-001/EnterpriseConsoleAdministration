/**
 * One type → colour map for every item shown in the Console. Each Portal type
 * gets one colour, used everywhere an item appears by name; anything the map
 * does not know keeps its own name on a neutral grey badge, never blank.
 * The label shown is the Portal type name, so the badge and the small type
 * line underneath an item always agree.
 *
 * This lives in a plain `.ts` module (no JSX) so the map is directly testable
 * under `node --test`; the `TypeBadge` component in easy-kit.tsx renders it.
 */
export interface TypeBadgeStyle {
  label: string
  className: string
}

const TYPE_BADGE_STYLES: Record<string, TypeBadgeStyle> = {
  'web map': { label: 'Web Map', className: 'easy-type-web-map' },
  'web mapping application': {
    label: 'Web Mapping Application',
    className: 'easy-type-web-mapping-application',
  },
  // Short form seen in the FigCraft design; same colour as the full name.
  'web mapping app': {
    label: 'Web Mapping App',
    className: 'easy-type-web-mapping-application',
  },
  'feature service': { label: 'Feature Service', className: 'easy-type-feature-service' },
  // Layer form seen in the FigCraft design; same colour as the service.
  'feature layer': { label: 'Feature Layer', className: 'easy-type-feature-service' },
  'map service': { label: 'Map Service', className: 'easy-type-map-service' },
  'image service': { label: 'Image Service', className: 'easy-type-image-service' },
  'vector tile service': {
    label: 'Vector Tile Service',
    className: 'easy-type-vector-tile-service',
  },
  // Short form seen in the FigCraft design; same colour as the vector tiles.
  'tile service': { label: 'Tile Service', className: 'easy-type-vector-tile-service' },
  'scene service': { label: 'Scene Service', className: 'easy-type-scene-service' },
  'web scene': { label: 'Web Scene', className: 'easy-type-web-scene' },
  'web experience': { label: 'Web Experience', className: 'easy-type-web-experience' },
  dashboard: { label: 'Dashboard', className: 'easy-type-dashboard' },
  storymap: { label: 'StoryMap', className: 'easy-type-storymap' },
}

export function typeBadgeStyle(type: string | null | undefined): TypeBadgeStyle {
  const raw = type?.trim() ?? ''
  const known = TYPE_BADGE_STYLES[raw.toLowerCase()]
  if (known) return known
  // Unrecognised type: keep its own name on grey. No name at all means the Console
  // knows it is an item but not what kind — say so rather than leaving a gap.
  return { label: raw || 'Item', className: 'easy-type-unknown' }
}
