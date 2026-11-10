import assert from 'node:assert/strict'
import { test } from 'node:test'
import { selectLoggingView } from '../src/features/monitoring/log-debug-selection.ts'

const A = 'a'.repeat(32)

test('saved alias selection is independent of current settings even when the current catalog is empty', () => {
  const params = new URLSearchParams({ loggingAction: A, loggingSource: 'retired-server' })
  assert.deepEqual(selectLoggingView(['Portal', 'hosting'], 'hosting', params), {
    settingsSource: 'hosting',
    source: 'retired-server',
    actionId: A,
    readOnly: true,
    invalid: false,
  })
  assert.deepEqual(selectLoggingView([], 'Portal', params), {
    settingsSource: '',
    source: 'retired-server',
    actionId: A,
    readOnly: true,
    invalid: false,
  })
  assert.deepEqual(
    selectLoggingView(
      ['Portal', 'hosting'],
      'Portal',
      new URLSearchParams({ loggingAction: A, loggingSource: 'hosting' }),
    ),
    {
      settingsSource: 'hosting',
      source: 'hosting',
      actionId: A,
      readOnly: false,
      invalid: false,
    },
  )
})

test('new previews use only current catalog selections and never reuse a retired saved alias', () => {
  const params = new URLSearchParams()
  assert.deepEqual(selectLoggingView(['Portal', 'hosting'], 'hosting', params), {
    settingsSource: 'hosting',
    source: 'hosting',
    actionId: '',
    readOnly: false,
    invalid: false,
  })
  assert.equal(selectLoggingView(['Portal'], 'retired-server', params).source, 'Portal')
  assert.equal(selectLoggingView([], 'retired-server', params).source, '')
})

test('invalid, incomplete or duplicate URL selections block the workflow without reflecting raw values', () => {
  const raw = 'synthetic-private-invalid-selection'
  const selections = [
    `loggingAction=${A}`,
    'loggingSource=hosting',
    `loggingAction=${A}&loggingSource=`,
    `loggingAction=&loggingSource=hosting`,
    `loggingAction=${raw}&loggingSource=hosting`,
    `loggingAction=${A}&loggingSource=https%3A%2F%2Foutside.invalid`,
    `loggingAction=${A}&loggingAction=${A}&loggingSource=hosting`,
    `loggingAction=${A}&loggingSource=hosting&loggingSource=hosting`,
    `loggingAction=${A}&loggingSource=hosting&loggingAction=${raw}`,
    `loggingAction=${A}&loggingSource=hosting&loggingSource=${raw}%20other`,
  ]
  for (const selection of selections) {
    const view = selectLoggingView(['Portal', 'hosting'], 'Portal', new URLSearchParams(selection))
    assert.deepEqual(view, {
      settingsSource: 'Portal',
      source: '',
      actionId: '',
      readOnly: false,
      invalid: true,
    })
    assert.doesNotMatch(JSON.stringify(view), /synthetic-private|outside\.invalid/)
  }
})
