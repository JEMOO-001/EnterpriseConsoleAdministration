import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { typeBadgeStyle } from '../src/features/easy/type-badge.ts'

describe('typeBadgeStyle', () => {
  it('colours every type the maintainer asked for, with the Portal name as the label', () => {
    assert.deepEqual(typeBadgeStyle('Web Map'), {
      label: 'Web Map',
      className: 'easy-type-web-map',
    })
    assert.deepEqual(typeBadgeStyle('Web Mapping Application'), {
      label: 'Web Mapping Application',
      className: 'easy-type-web-mapping-application',
    })
    assert.deepEqual(typeBadgeStyle('Feature Service'), {
      label: 'Feature Service',
      className: 'easy-type-feature-service',
    })
    assert.deepEqual(typeBadgeStyle('Map Service'), {
      label: 'Map Service',
      className: 'easy-type-map-service',
    })
    assert.deepEqual(typeBadgeStyle('Image Service'), {
      label: 'Image Service',
      className: 'easy-type-image-service',
    })
    assert.deepEqual(typeBadgeStyle('Vector Tile Service'), {
      label: 'Vector Tile Service',
      className: 'easy-type-vector-tile-service',
    })
    assert.deepEqual(typeBadgeStyle('Scene Service'), {
      label: 'Scene Service',
      className: 'easy-type-scene-service',
    })
    assert.deepEqual(typeBadgeStyle('Web Scene'), {
      label: 'Web Scene',
      className: 'easy-type-web-scene',
    })
    assert.deepEqual(typeBadgeStyle('Web Experience'), {
      label: 'Web Experience',
      className: 'easy-type-web-experience',
    })
    assert.deepEqual(typeBadgeStyle('Dashboard'), {
      label: 'Dashboard',
      className: 'easy-type-dashboard',
    })
    assert.deepEqual(typeBadgeStyle('StoryMap'), {
      label: 'StoryMap',
      className: 'easy-type-storymap',
    })
  })

  it('gives every named type its own colour', () => {
    const types = [
      'Web Map',
      'Web Mapping Application',
      'Feature Service',
      'Map Service',
      'Image Service',
      'Vector Tile Service',
      'Scene Service',
      'Web Scene',
      'Web Experience',
      'Dashboard',
      'StoryMap',
    ]
    const classes = types.map((type) => typeBadgeStyle(type).className)
    assert.equal(new Set(classes).size, types.length)
    assert.ok(classes.every((entry) => entry !== 'easy-type-unknown'))
  })

  it('matches case-insensitively and ignores surrounding space', () => {
    assert.deepEqual(typeBadgeStyle('  WEB MAP '), {
      label: 'Web Map',
      className: 'easy-type-web-map',
    })
    assert.equal(typeBadgeStyle('storymap').className, 'easy-type-storymap')
  })

  it('shares a colour with the short forms the design used', () => {
    assert.equal(
      typeBadgeStyle('Web Mapping App').className,
      typeBadgeStyle('Web Mapping Application').className,
    )
    assert.equal(
      typeBadgeStyle('Feature Layer').className,
      typeBadgeStyle('Feature Service').className,
    )
    assert.equal(
      typeBadgeStyle('Tile Service').className,
      typeBadgeStyle('Vector Tile Service').className,
    )
  })

  it('keeps an unknown type name on a neutral grey badge, never blank', () => {
    assert.deepEqual(typeBadgeStyle('Geoprocessing Service'), {
      label: 'Geoprocessing Service',
      className: 'easy-type-unknown',
    })
    assert.deepEqual(typeBadgeStyle('CSV'), {
      label: 'CSV',
      className: 'easy-type-unknown',
    })
  })

  it('reads "Item" on grey when the Console knows no type at all', () => {
    for (const missing of [null, undefined, '', '   ']) {
      assert.deepEqual(typeBadgeStyle(missing), {
        label: 'Item',
        className: 'easy-type-unknown',
      })
    }
  })
})
