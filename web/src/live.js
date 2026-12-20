// Live pings from AppSync (D-72): the server says "something changed", the screen refetches through the normal API.
// Pings carry no data. Polling stays as the fallback, so a dropped socket only makes updates slower.
const URL = import.meta.env.VITE_LIVE_URL
const HOST = import.meta.env.VITE_LIVE_HOST
const KEY = import.meta.env.VITE_LIVE_KEY
const Q = 'subscription($t:String!){onPing(topic:$t){topic}}'
const subs = new Map() // topic -> Set of callbacks
let ws = null
let ready = false
let retry = 1000

const auth = () => ({ host: HOST, 'x-api-key': KEY })
const start = (t) => ws.send(JSON.stringify({ id: t, type: 'start', payload: {
  data: JSON.stringify({ query: Q, variables: { t } }), extensions: { authorization: auth() } } }))

function connect() {
  ws = new WebSocket(`${URL}?header=${btoa(JSON.stringify(auth()))}&payload=e30=`, ['graphql-ws'])
  ws.onopen = () => ws.send('{"type":"connection_init"}')
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data)
    if (m.type === 'connection_ack') { ready = true; retry = 1000; subs.forEach((_, t) => start(t)) }
    else if (m.type === 'data') subs.get(m.id)?.forEach((f) => f())
  }
  ws.onclose = () => {
    ready = false
    ws = null
    if (subs.size) { setTimeout(() => ws || !subs.size || connect(), retry); retry = Math.min(retry * 2, 30000) }
  }
}

// call fn whenever topic is pinged; returns the unsubscribe function (usable as a useEffect cleanup)
export function onPing(topic, fn) {
  if (!URL || !KEY || !topic) return () => {}
  if (!subs.has(topic)) { subs.set(topic, new Set()); if (ready) start(topic) }
  subs.get(topic).add(fn)
  if (!ws) connect()
  return () => {
    const s = subs.get(topic)
    if (!s) return
    s.delete(fn)
    if (!s.size) { subs.delete(topic); if (ready) ws.send(JSON.stringify({ id: topic, type: 'stop' })) }
  }
}

// a reporter's topic is sha256 of the case id: the id itself is their secret tracking link and is never broadcast
export async function topicOf(id) {
  const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(id))
  return [...new Uint8Array(h)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

// hook-style helper: subscribe to a case's hashed topic
export function onCase(id, fn) {
  let off = () => {}
  let gone = false
  topicOf(id).then((t) => { if (!gone) off = onPing(t, fn) })
  return () => { gone = true; off() }
}
