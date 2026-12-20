import test from 'node:test'
import assert from 'node:assert/strict'
import { shelterLabel } from './src/shelter.js'

test('same-name shelters stay distinct even when the name is clipped or missing', () => {
  const name = 'Sarai Kale Khan in Parking (Family)'
  for (const shelter_id of ['254', '255', '001'])
    assert.equal(shelterLabel({ name, shelter_id }), `DUSIB ${shelter_id} · ${name}`)
  assert.equal(shelterLabel({ shelter_id: '001' }), 'DUSIB 001')
  assert.equal(shelterLabel({ name }), name)
  assert.equal(shelterLabel(undefined), '')
})
