// What the shelter ticket may honestly say about space (D-76). A hold is a reservation inside this prototype only:
// it stops two vans counting the same reported bed. It is not the shelter accepting anyone; the shelter decides at arrival.
export function spaceLine(c, now = Date.now()) {
  if (c.state === 'delivered') return { stage: 'arrived', text: 'Arrival confirmed by the shelter desk' }
  if (c.hold?.until * 1000 > now) {
    const until = new Date(c.hold.until * 1000).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit', hour12: false })
    return { stage: 'held', text: `${c.hold.count} held in this app until ${until} IST · not a shelter acceptance` }
  }
  return { stage: 'suggested', text: 'App suggestion · no space held · not accepted by the shelter' }
}

// Reporter tracker: after a refusal the next shelter is only the app's suggestion until the crew holds space.
export function trackNote(T, state, held) {
  return state === 'rerouted' && !held ? T.side.reroutedNoHold : T.side[state]
}
