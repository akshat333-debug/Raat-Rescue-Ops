import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import CaseMap from './CaseMap'

const ROLES = ['spotter', 'crew', 'caretaker', 'coordinator']
// next step a crew can take from each state (rules live in backend/shared/store.py)
const CREW_NEXT = { claimed: ['en_route', 'refused'], en_route: ['picked_up', 'refused'] }

function useCases() {
  const [cases, setCases] = useState([])
  const [error, setError] = useState('')
  const reload = useCallback(() => {
    api('/cases').then(setCases, (e) => setError(e.message))
  }, [])
  useEffect(() => {
    reload()
    const t = setInterval(reload, 5000) // shortcut: 5 s polling until live updates (tasklist Day 3)
    return () => clearInterval(t)
  }, [reload])
  return { cases, error, setError, reload }
}

function Spotter() {
  const [text, setText] = useState('')
  const [pos, setPos] = useState(null)
  const [landmark, setLandmark] = useState('')
  const [msg, setMsg] = useState('')
  useEffect(() => {
    navigator.geolocation?.getCurrentPosition(
      (p) => setPos({ lat: p.coords.latitude, lon: p.coords.longitude }),
      () => setPos(false), // denied or unavailable
    )
  }, [])
  async function submit(e) {
    e.preventDefault()
    try {
      const where = pos ? pos : { landmark }
      const c = await api('/cases', { method: 'POST', body: { ...where, text, actor: 'spotter' } })
      const placed = c.landmark_match ? ` Placed at: ${c.landmark_match}.` : ''
      setMsg(`Reported. Case ${c.case_id.slice(0, 6)} is on the board.${placed}`)
      setText('')
      setLandmark('')
    } catch (err) {
      setMsg(err.message)
    }
  }
  return (
    <form onSubmit={submit}>
      <p className="note">If someone is injured or unconscious, call 112 / 102 first.</p>
      <label htmlFor="desc">Who needs help, and where?</label>
      <textarea id="desc" value={text} onChange={(e) => setText(e.target.value)} rows={4}
        placeholder="AIIMS gate 2, budhe baba, kaanp rahe hain" maxLength={1000} />
      {pos === false ? (
        <>
          <label htmlFor="landmark">No GPS. Nearest landmark?</label>
          <input id="landmark" value={landmark} onChange={(e) => setLandmark(e.target.value)} maxLength={200}
            placeholder="AIIMS gate 2, Ansari Nagar" />
        </>
      ) : (
        <p className="muted">{pos ? `Location ${pos.lat.toFixed(4)}, ${pos.lon.toFixed(4)}` : 'Getting location…'}</p>
      )}
      <button disabled={!text.trim() || !(pos || landmark.trim())}>Report</button>
      <p role="status">{msg}</p>
    </form>
  )
}

function CaseList({ cases, actions }) {
  if (!cases.length) return <p className="muted">No open cases.</p>
  return (
    <ul className="cases">
      {cases.map((c) => (
        <li key={c.case_id}>
          <strong>{c.state}</strong> · {c.text || '(no text)'}
          <span className="muted"> · {new Date(c.created_at).toLocaleTimeString()}</span>
          <div>{actions(c)}</div>
        </li>
      ))}
    </ul>
  )
}

function Board({ role }) {
  const { cases, error, setError, reload } = useCases()
  const [crew, setCrew] = useState('van-7')
  const act = (path, body) => api(path, { method: 'POST', body: { ...body, actor: role === 'crew' ? crew : role } })
    .then(reload, (e) => setError(e.message))
  const actions = (c) => {
    if (role === 'crew') {
      if (['reported', 'triaged'].includes(c.state))
        return <button onClick={() => act(`/cases/${c.case_id}/claim`, { crew_id: crew })}>Claim</button>
      if (c.crew_id !== crew) return null
      return (CREW_NEXT[c.state] || []).map((to) => (
        <button key={to} onClick={() => act(`/cases/${c.case_id}/transition`, { to })}>{to.replace('_', ' ')}</button>
      ))
    }
    if (role === 'caretaker' && c.state === 'picked_up')
      return <button onClick={() => act(`/cases/${c.case_id}/transition`, { to: 'delivered' })}>Confirm arrival</button>
    if (role === 'coordinator' && ['reported', 'triaged'].includes(c.state))
      return <button onClick={() => act(`/cases/${c.case_id}/transition`, { to: 'cancelled' })}>Cancel</button>
    return null
  }
  return (
    <>
      {role === 'crew' && (
        <p><label>Van <input value={crew} onChange={(e) => setCrew(e.target.value)} size={8} /></label></p>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      {['crew', 'coordinator'].includes(role) && <CaseMap cases={cases} />}
      <CaseList cases={cases} actions={actions} />
    </>
  )
}

export default function App() {
  const [role, setRole] = useState('spotter')
  return (
    <main>
      <h1>Raat Rescue Ops</h1>
      <p className="muted">Demo build: all cases are staged by the team.</p>
      <nav aria-label="Role">
        {ROLES.map((r) => (
          <button key={r} aria-pressed={role === r} onClick={() => setRole(r)}>{r}</button>
        ))}
      </nav>
      {role === 'spotter' ? <Spotter /> : <Board key={role} role={role} />}
    </main>
  )
}
