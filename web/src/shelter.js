export function shelterLabel(s) {
  return [s?.shelter_id && `DUSIB ${s.shelter_id}`, s?.name].filter(Boolean).join(' · ')
}
