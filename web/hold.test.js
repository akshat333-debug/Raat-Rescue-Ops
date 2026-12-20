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
