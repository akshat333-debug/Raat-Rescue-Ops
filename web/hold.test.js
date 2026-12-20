import test from 'node:test'
import assert from 'node:assert/strict'
import { spaceLine } from './src/hold.js'

const now = Date.parse('2026-12-20T05:43:00Z')
const dest = { shelter_id: '254', name: 'Sarai Kale Khan in Parking (Family)' }

test('after a refusal the next shelter is an app suggestion, not a referral or acceptance', () => {
  const s = spaceLine({ state: 'rerouted', destination: dest, hold: null }, now)
  assert.equal(s.stage, 'suggested')
  assert.match(s.text, /App suggestion/)
  assert.match(s.text, /not accepted by the shelter/)
  assert.doesNotMatch(s.text, /sent|referred|accepted at/i)
})

test('an expired hold counts as no hold', () => {
  const s = spaceLine({ state: 'rerouted', destination: dest, hold: { count: 1, until: now / 1000 - 1 } }, now)
  assert.equal(s.stage, 'suggested')
})

test('a new hold says it is held in this app only, with its expiry in IST', () => {
  const s = spaceLine({ state: 'rerouted', destination: dest, hold: { count: 2, until: now / 1000 + 3600 } }, now)
  assert.equal(s.stage, 'held')
  assert.match(s.text, /2 held in this app until 12:13 IST/)
  assert.match(s.text, /not a shelter acceptance/)
})

test('arrival is only reported for a delivered case', () => {
  assert.equal(spaceLine({ state: 'delivered', destination: dest, hold: null }, now).stage, 'arrived')
  assert.match(spaceLine({ state: 'delivered', destination: dest }, now).text, /Arrival confirmed/)
  assert.notEqual(spaceLine({ state: 'picked_up', destination: dest, hold: { count: 1, until: now / 1000 + 60 } }, now).stage, 'arrived')
})

test('reporter tracker never says "heading to" a shelter where no space is held', async () => {
  const { STR } = await import('./src/i18n.js')
  const { trackNote } = await import('./src/hold.js')
  for (const T of [STR.en, STR.hi]) {
    // after a refusal, before the new hold: a note replaces the journey line
    assert.equal(trackNote(T, 'rerouted', false), T.side.reroutedNoHold)
    assert.equal(trackNote(T, 'rerouted', true), undefined)
    assert.equal(trackNote(T, 'picked_up', false), undefined)
  }
  const step = STR.en.stepText[3]
  assert.doesNotMatch(step('DUSIB 741', false), /Heading|Going to/)
  assert.match(step('DUSIB 741', false), /has not held space at DUSIB 741/)
  assert.match(step('DUSIB 741', true), /Going to DUSIB 741\. Space is held in the app; the shelter confirms on arrival/)
  assert.match(step('DUSIB 741', undefined), /has not held space/)  // an older server without `held` reads as no hold
  assert.match(STR.en.side.reroutedNoHold, /not held space there yet/)
  assert.match(STR.hi.stepText[3]('DUSIB 741', false), /जगह नहीं रोकी/)
})

test('a case stays locked until its action and reload finish, and unlocks after a failure', async () => {
  const { lockCase, moveBody } = await import('./src/pending.js')
  let state = {}
  const set = (f) => { state = f(state) }
  let finish
  const run = lockCase(set, 'abc', () => new Promise((r) => { finish = r }))
  assert.deepEqual(state, { abc: true })
  await new Promise((r) => setTimeout(r, 20))
  assert.deepEqual(state, { abc: true }) // still saving: controls stay disabled
  finish('ok')
  assert.equal(await run, 'ok')
  assert.deepEqual(state, {})
  await lockCase(set, 'abc', () => Promise.reject(new Error('409'))).catch(() => {})
  assert.deepEqual(state, {})
  assert.deepEqual(moveBody({ updated_at: 'v1' }, 'delivered', { reason: 'x' }), { to: 'delivered', reason: 'x', expected_update: 'v1' })
  assert.equal(moveBody({ updated_at: 'v1' }, 'cancelled', { expected_update: 'other' }).expected_update, 'v1') // the card's version wins
})
