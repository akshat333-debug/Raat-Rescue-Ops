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
test('no proposal buttons while a new answer is pending, or for a stale one', async () => {
  const { shownProposals } = await import('./src/assistant.js')
  const t = Date.now()
  const out = { as_of: new Date(t).toISOString(), versions: { a: 'v1' },
    proposals: [{ action: 'assign', case_id: 'a', crew_id: 'van-7' }] }
  const cases = [{ case_id: 'a', updated_at: 'v1', state: 'triaged' }]
  assert.equal(shownProposals(out, cases, t, false).length, 1)
  assert.deepEqual(shownProposals(out, cases, t, true), [])
  assert.deepEqual(shownProposals(out, cases, t + 21000, false), [])
  assert.deepEqual(shownProposals(null, cases, t, false), [])
})
test('actions belong to the question that was asked, not to an edited draft', async () => {
  const { shownProposals, edited } = await import('./src/assistant.js')
  const t = Date.now()
  const out = { asked: 'Send a van to #2aac78', as_of: new Date(t).toISOString(), versions: { a: 'v1' },
    proposals: [{ action: 'assign', case_id: 'a', crew_id: 'van-7' }] }
  const cases = [{ case_id: 'a', updated_at: 'v1', state: 'triaged' }]
  assert.equal(shownProposals(out, cases, t, false, 'Send a van to #2aac78 ').length, 1)  // trailing space only
  assert.deepEqual(shownProposals(out, cases, t, false, 'Do not send a van to #2aac78.'), [])
  assert.deepEqual(shownProposals(out, cases, t, false, 'Send a van to #2aac7'), [])  // mid-edit
  assert.deepEqual(shownProposals(out, cases, t, true, 'Send a van to #2aac78'), [])   // loading
  assert.ok(edited(out, 'Any duplicates?'))
  assert.ok(!edited(null, 'x'))
})
test('an answer links a short id only when it names exactly one case', async () => {
  const { uniqueCase } = await import('./src/assistant.js')
  const cases = [{ case_id: 'abc123aa' }, { case_id: 'abc123bb' }, { case_id: 'def456' }]
  assert.equal(uniqueCase(cases, '#abc123'), null)
  assert.equal(uniqueCase(cases, '#def456').case_id, 'def456')
  assert.equal(uniqueCase(cases, '#ffffff'), null)
})
test('a confirm in flight is not reported as a stale board', async () => {
  const { answerStatus } = await import('./src/assistant.js')
  const out = { answer: 'x' }
  assert.equal(answerStatus(out, false, true), 'sending')  // own send changed the board
  assert.equal(answerStatus(out, false, false), 'stale')
  assert.equal(answerStatus(out, true, false), null)
  assert.equal(answerStatus(null, false, false), null)
})
