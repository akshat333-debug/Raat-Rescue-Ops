import test from 'node:test'
import assert from 'node:assert/strict'
import { currentSnapshot, confirmed } from './src/assistant.js'

test('dispatch requires a matching server receipt', () => {
  const p = { action: 'assign', crew_id: 'van-7', case_id: '4e7b92' }
  assert.ok(confirmed(p, { ...p, state: 'claimed' }))
  for (const result of [false, undefined, p, { ...p, state: 'reported' }, { ...p, state: 'claimed', crew_id: 'van-9' }])
    assert.ok(!confirmed(p, result))
})
test('expired, missing, changed and closed snapshots cannot authorize actions', () => {
  const t = Date.now()
  const snapshot = { as_of: new Date(t).toISOString(), versions: { a: 'v1' } }
  const cases = [{ case_id: 'a', updated_at: 'v1' }]
  assert.ok(currentSnapshot(snapshot, cases, t))
  assert.ok(!currentSnapshot(snapshot, cases, t+21000))
  assert.ok(!currentSnapshot({}, cases, t))
  assert.ok(!currentSnapshot(snapshot, [], t))
  assert.ok(!currentSnapshot(snapshot, [{ case_id: 'a', updated_at: 'v2' }], t))
})
