import assert from 'node:assert/strict'
import test from 'node:test'
import { buildPlan, planAsText, planProblems } from '../src/features/jean/move-plan.ts'

const gateway = {
  kind: 'gateway' as const,
  name: 'Main gateway',
  from: 'https://old.example.com/portal',
  to: 'https://new.example.com/portal',
}

test('a complete gateway switch becomes four steps with a way back', () => {
  const plan = buildPlan(gateway)
  assert.deepEqual(plan.problems, [])
  assert.deepEqual(
    plan.steps.map((step) => step.title),
    ['Before you start', 'The switch', 'Check afterwards', 'If it goes wrong'],
  )
  assert.match(plan.steps[3].items[0], /old\.example\.com/)
})

test('a data source move names where it came from and where it goes', () => {
  const plan = buildPlan({
    kind: 'data-store',
    name: 'Parcels',
    from: 'database server db1, database gis',
    to: 'database server db2, database gis',
  })
  assert.equal(plan.problems.length, 0)
  assert.match(plan.steps[1].items[0], /db2/)
  assert.match(plan.steps[3].items[0], /db1/)
})

test('missing answers are listed', () => {
  assert.equal(planProblems({ kind: 'data-store', name: '', from: '', to: '' }).length, 3)
})

test('credentials are refused in every field', () => {
  for (const secret of ['Server=db;Password=abc', 'postgres://user:pw@db/gis', 'token=abc']) {
    const problems = planProblems({ kind: 'data-store', name: 'x', from: 'a', to: secret })
    assert.ok(
      problems.some((line) => /passwords, tokens/.test(line)),
      secret,
    )
  }
})

test('a gateway needs a full https address and a different one', () => {
  assert.ok(planProblems({ ...gateway, to: 'http://new.example.com' }).length > 0)
  assert.ok(planProblems({ ...gateway, to: 'new.example.com' }).length > 0)
  assert.ok(planProblems({ ...gateway, to: gateway.from }).length > 0)
})

test('the plan can be copied as plain text', () => {
  const text = planAsText(gateway, buildPlan(gateway))
  assert.match(text, /^Switch gateway: Main gateway/)
  assert.match(text, /If it goes wrong/)
})
