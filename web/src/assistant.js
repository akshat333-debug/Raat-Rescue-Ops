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
