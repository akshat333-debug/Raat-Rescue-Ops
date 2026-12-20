export function currentSnapshot(out, cases, now) {
  const age = now - Date.parse(out?.as_of)
  return age >= -5000 && age <= 20000 && out.versions &&
    Object.keys(out.versions).length === cases.length &&
    cases.every(c => c.updated_at && out.versions[c.case_id] === c.updated_at)
}

export function confirmed(p, result) {
  return result?.case_id === p.case_id && (p.action === 'assign'
    ? result.state === 'claimed' && result.crew_id === p.crew_id
    : result.state === p.to)
}

const VAN_BUSY = ['claimed', 'en_route', 'picked_up', 'rerouted', 'denied_at_shelter']

// Proposal buttons may show only for a settled, fresh answer: none while a new question is pending.
export function shownProposals(out, cases, now, busy) {
  if (busy || !out || !currentSnapshot(out, cases, now)) return []
  return (out.proposals || []).filter((p) => cases.some((c) => c.case_id === p.case_id &&
    (p.action !== 'assign' || ['reported', 'triaged'].includes(c.state))) &&
    (p.action !== 'assign' || !cases.some((c) => c.crew_id === p.crew_id && VAN_BUSY.includes(c.state))))
}
