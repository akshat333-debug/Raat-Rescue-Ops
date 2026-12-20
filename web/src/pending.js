// One staff action per case at a time: the card's controls stay locked from the click until the
// request and the board reload have both finished, so a closed reason picker never re-shows live buttons.
export function lockCase(setPending, id, run) {
  setPending((s) => ({ ...s, [id]: true }))
  return Promise.resolve().then(run).finally(() => setPending((s) => {
    const next = { ...s }
    delete next[id]
    return next
  }))
}

// A staff move names the card version it was made from; the server refuses it (409) if the case changed since.
export const moveBody = (c, to, extra) => ({ to, ...extra, expected_update: c.updated_at })
