import assert from 'node:assert/strict'
import test from 'node:test'
import { describeAction, describeOutcome } from '../src/features/jean/activity-model.ts'

test('known actions read as sentences and unknown ones as plain words', () => {
  assert.equal(describeAction('create_user'), 'Created a person')
  assert.equal(describeAction('people_writes_on'), 'Switched changes to people on')
  assert.equal(describeAction('some_new_action'), 'some new action')
})

test('every outcome has a label and a tone', () => {
  assert.deepEqual(describeOutcome('done'), { label: 'Done', tone: 'ok' })
  assert.deepEqual(describeOutcome('partial'), { label: 'Partly done', tone: 'warn' })
  assert.deepEqual(describeOutcome('failed'), { label: 'Failed', tone: 'bad' })
})
