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

// The draft in the box no longer is the question that was answered: its actions must not show.
export const edited = (out, draft) => !!out && draft !== undefined && draft.trim() !== (out.asked ?? '').trim()

// Proposal buttons may show only for a settled, fresh answer to the question still in the box:
// none while a new question is pending, none once the draft is edited.
export function shownProposals(out, cases, now, busy, draft) {
  if (busy || !out || edited(out, draft) || !currentSnapshot(out, cases, now)) return []
  return (out.proposals || []).filter((p) => cases.some((c) => c.case_id === p.case_id &&
    (p.action !== 'assign' || ['reported', 'triaged'].includes(c.state))) &&
    (p.action !== 'assign' || !cases.some((c) => c.crew_id === p.crew_id && VAN_BUSY.includes(c.state))))
}

// "#abc123" in an answer links to a case only when exactly one open case starts with it.
export function uniqueCase(cases, ref) {
  const hits = cases.filter((c) => c.case_id.startsWith(ref.replace(/^#/, '')))
  return hits.length === 1 ? hits[0] : null
}

// While a confirm is saving, the board reload it triggers changes the case version, so the old answer
// stops matching: that is the send in flight, not someone else's change.
export function answerStatus(out, fresh, sending) {
  if (!out || fresh) return null
  return sending ? 'sending' : 'stale'
}
