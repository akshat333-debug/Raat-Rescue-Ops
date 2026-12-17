import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, upload } from './api'
import { currentUser, setNewPassword, signIn, signOut } from './auth'
import CaseMap from './CaseMap'

const ROLES = ['spotter', 'crew', 'caretaker', 'coordinator']
// next step a crew can take from each state (rules live in backend/shared/store.py)
const CREW_NEXT = { claimed: ['en_route'], en_route: ['picked_up'] }
const REFUSAL_REASONS = ['afraid of theft', 'fights or safety at shelter', 'wants to stay with belongings', 'shelter was full before', 'other']
const DENIAL_REASONS = ['full', 'no ID / Aadhaar', 'needs hospital, not shelter', 'other']

function useCases() {
  const [cases, setCases] = useState([])
  const [error, setError] = useState('')
  const reload = useCallback(() => {
    api('/cases').then((c) => { setCases(c); setError('') }, (e) => setError(e.message))
  }, [])
  useEffect(() => {
    reload()
    const t = setInterval(reload, 5000) // shortcut: 5 s polling until live updates (tasklist Day 3)
    return () => clearInterval(t)
  }, [reload])
  return { cases, error, setError, reload }
}

const RANK = { urgent: 0, high: 1, normal: 2 }
const byPriority = (a, b) => (RANK[a.priority] ?? 3) - (RANK[b.priority] ?? 3) || a.created_at.localeCompare(b.created_at)

function VoiceNote({ blob, setBlob }) {
  const rec = useRef(null)
  const [recording, setRecording] = useState(false)
  const src = useMemo(() => blob && URL.createObjectURL(blob), [blob])
  useEffect(() => () => src && URL.revokeObjectURL(src), [src])
  async function start() {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    const r = new MediaRecorder(stream)
    const parts = []
    r.ondataavailable = (e) => parts.push(e.data)
    r.onstop = () => {
      stream.getTracks().forEach((t) => t.stop())
      setBlob(new Blob(parts, { type: r.mimeType }))
    }
    r.start()
    rec.current = r
    setRecording(true)
  }
  function stop() {
    rec.current.stop()
    setRecording(false)
  }
  if (!navigator.mediaDevices?.getUserMedia) return null
  return (
    <p>
      {recording ? <button type="button" onClick={stop}>Stop recording</button>
        : <button type="button" onClick={start}>{blob ? 'Record again' : 'Record voice note (Hindi OK)'}</button>}
      {src && !recording && <audio controls src={src} />}
    </p>
  )
}

function Spotter() {
  const [text, setText] = useState('')
  const [pos, setPos] = useState(null)
  const [landmark, setLandmark] = useState('')
  const [photo, setPhoto] = useState(null)
  const [voice, setVoice] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  useEffect(() => {
    navigator.geolocation?.getCurrentPosition(
      (p) => setPos({ lat: p.coords.latitude, lon: p.coords.longitude }),
      () => setPos(false), // denied or unavailable
    )
  }, [])
  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    try {
      const where = landmark.trim() ? { landmark } : pos // a typed landmark wins over GPS
      const media = {}
      if (photo) media.photo_key = await upload('photo', photo)
      if (voice) media.audio_key = await upload('audio', voice)
      const c = await api('/cases', { method: 'POST', body: { ...where, ...media, text, actor: 'spotter' } })
      const placed = c.landmark_match ? ` Placed at: ${c.landmark_match}.` : ''
      setMsg(`Reported. Case ${c.case_id.slice(0, 6)} is on the board.${placed}`)
      setText('')
      setLandmark('')
      setPhoto(null)
      setVoice(null)
    } catch (err) {
      setMsg(err.message)
    }
    setBusy(false)
  }
  return (
    <form onSubmit={submit}>
      <p className="note">If someone is injured or unconscious, call 112 / 102 first.</p>
      <label htmlFor="desc">Who needs help, and where?</label>
      <textarea id="desc" value={text} onChange={(e) => setText(e.target.value)} rows={4}
        placeholder="AIIMS gate 2, budhe baba, kaanp rahe hain" maxLength={1000} />
      <p className="muted">{pos ? `GPS ${pos.lat.toFixed(4)}, ${pos.lon.toFixed(4)}` : pos === false ? 'No GPS.' : 'Getting location…'}</p>
      <label htmlFor="landmark">{pos ? 'Or the nearest landmark (use if GPS is wrong)' : 'Nearest landmark'}</label>
      <input id="landmark" value={landmark} onChange={(e) => setLandmark(e.target.value)} maxLength={200}
        placeholder="AIIMS gate 2, Ansari Nagar" />
      <label htmlFor="photo">Photo (optional; only if the person agrees)</label>
      <input id="photo" type="file" accept="image/jpeg,image/png,image/webp" capture="environment"
        onChange={(e) => setPhoto(e.target.files[0] || null)} />
      <VoiceNote blob={voice} setBlob={setVoice} />
      <button disabled={busy || !(text.trim() || voice) || !(pos || landmark.trim())}>{busy ? 'Sending…' : 'Report'}</button>
      <p role="status">{msg}</p>
    </form>
  )
}

function CaseList({ cases, actions }) {
  if (!cases.length) return <p className="muted">No open cases.</p>
  return (
    <ul className="cases">
      {[...cases].sort(byPriority).map((c) => (
        <li key={c.case_id} className={c.priority}>
          {c.call_112 && <p role="alert" className="note">Medical: call 112 / 102 now.</p>}
          <strong>{c.priority || 'new'}</strong> · {c.state} · {c.text || c.transcript || '(voice note)'}
          <span className="muted"> · {new Date(c.created_at).toLocaleTimeString()} · #{c.case_id.slice(0, 6)}</span>
          {c.state !== 'reported' && (
            <div className="muted">
              {[c.count && `${c.count} ${c.count === 1 ? 'person' : 'people'}`, c.gender,
                !(c.flags || []).includes(c.age_group) && c.age_group, ...(c.flags || []),
                c.min_temp_c != null && `tonight ${c.min_temp_c}°C`].filter(Boolean).join(' · ')}
              {c.transcript && c.text && <> · heard: {c.transcript}</>}
            </div>
          )}
          {c.denied_shelters?.length > 0 && (
            <div className="muted">Shelters that said no: {c.denied_shelters.map((d) => d.reason).join(', ')}
              {!c.destination && ' · no other suitable shelter: coordinator to decide'}</div>
          )}
          {c.state === 'recheck_scheduled' && <div className="muted">Refused; back in the queue after the 2 h re-check.</div>}
          {c.destination && (
            <div>
              Take to <strong>{c.destination.name}</strong> ({c.destination.road_minutes} min, {c.destination.spare_beds ?? '?'} spare
              {c.destination.night_date ? ` on ${c.destination.night_date}` : ''})
              {c.backup && <span className="muted"> · backup: {c.backup.name} ({c.backup.road_minutes} min)</span>}
            </div>
          )}
          {c.photo_url && <img src={c.photo_url} alt="Spotter photo" className="thumb" />}
          {c.duplicate_of?.length > 0 && (
            <div className="muted">Maybe the same as #{c.duplicate_of.map((d) => d.slice(0, 6)).join(', #')}</div>
          )}
          <div>{actions(c)}</div>
        </li>
      ))}
    </ul>
  )
}

// a button that opens a reason picker (and, for refusals, a blanket checkbox) before sending
function WithReason({ label, reasons, blanket, onSend }) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState(reasons[0])
  const [gave, setGave] = useState(false)
  if (!open) return <button onClick={() => setOpen(true)}>{label}</button>
  return (
    <span className="reason">
      <select aria-label={`${label} reason`} value={reason} onChange={(e) => setReason(e.target.value)}>
        {reasons.map((r) => <option key={r}>{r}</option>)}
      </select>
      {blanket && <label><input type="checkbox" checked={gave} onChange={(e) => setGave(e.target.checked)} /> blanket given</label>}
      <button onClick={() => { setOpen(false); onSend({ reason, ...(blanket && { blanket: gave }) }) }}>Send</button>
      <button onClick={() => setOpen(false)}>Back</button>
    </span>
  )
}

function Hear({ caseId, onError }) {
  const [busy, setBusy] = useState(false)
  function play() {
    setBusy(true)
    api(`/cases/${caseId}/audio`)
      .then((r) => new Audio(`data:audio/mpeg;base64,${r.mp3_base64}`).play(), (e) => onError(e.message))
      .finally(() => setBusy(false))
  }
  return <button onClick={play} disabled={busy}>{busy ? '…' : 'Hear in Hindi'}</button>
}

// coordinator assistant: it can only propose; each proposal runs only when the coordinator clicks Confirm (D-18)
function Assistant({ act }) {
  const [q, setQ] = useState('Which cases need attention right now?')
  const [out, setOut] = useState(null)
  const [busy, setBusy] = useState(false)
  async function ask(e) {
    e.preventDefault()
    setBusy(true)
    setOut(await api('/agent', { method: 'POST', body: { question: q } }).catch((err) => ({ answer: err.message, proposals: [] })))
    setBusy(false)
  }
  const confirm = (p) => act(`/cases/${p.case_id}/transition`, { to: p.to, reason: p.reason, of: p.of })
    .then(() => setOut((o) => ({ ...o, proposals: o.proposals.filter((x) => x !== p) })))
  return (
    <form onSubmit={ask} className="assistant">
      <label htmlFor="q">Ask the assistant (it suggests; you decide)</label>
      <input id="q" value={q} onChange={(e) => setQ(e.target.value)} maxLength={500} />
      <button disabled={busy || !q.trim()}>{busy ? 'Thinking…' : 'Ask'}</button>
      {out && <p className="answer">{out.answer}</p>}
      {out?.proposals.map((p) => (
        <p key={p.case_id + p.to} className="note">
          Suggest: {p.action} #{p.case_id.slice(0, 6)}{p.of && ` (same as #${p.of.slice(0, 6)})`}: {p.reason}{' '}
          <button type="button" onClick={() => confirm(p)}>Confirm</button>
        </p>
      ))}
    </form>
  )
}

function MorningReport() {
  const [r, setR] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { api('/reports/latest').then(setR, () => setR(null)) }, [])
  const make = () => {
    setBusy(true)
    api('/reports', { method: 'POST' }).then(setR, (e) => setR({ narrative: e.message })).finally(() => setBusy(false))
  }
  return (
    <section className="report">
      <h2>Morning report {r?.night_of && <span className="muted">(night of {r.night_of})</span>}</h2>
      {r ? <p>{r.narrative}</p> : <p className="muted">No report yet. It is made at 06:00 IST.</p>}
      {r?.counts && <p className="muted">Counts (from code): {Object.entries(r.counts)
        .map(([k, v]) => `${k.replaceAll('_', ' ')} ${typeof v === 'object' && v ? JSON.stringify(v) : v}`).join(' · ')}</p>}
      <button onClick={make} disabled={busy}>{busy ? 'Making…' : 'Make report now'}</button>
    </section>
  )
}

function Login({ onUser }) {
  const [name, setName] = useState('')
  const [pw, setPw] = useState('')
  const [challenge, setChallenge] = useState(null)
  const [msg, setMsg] = useState('')
  async function submit(e) {
    e.preventDefault()
    try {
      const r = challenge ? await setNewPassword(challenge.challenge, challenge.username, pw) : await signIn(name, pw)
      if (r.challenge) {
        setChallenge(r)
        setPw('')
        setMsg('First sign-in: choose your own password (10+ characters, with a number and a lowercase letter).')
      } else onUser(r)
    } catch (err) {
      setMsg(err.message)
    }
  }
  return (
    <form onSubmit={submit}>
      <p className="muted">Staff sign-in (crew, caretaker, coordinator). Spotters report without an account.</p>
      {!challenge && (<><label htmlFor="user">Username</label>
        <input id="user" value={name} onChange={(e) => setName(e.target.value)} autoComplete="username" /></>)}
      <label htmlFor="pw">{challenge ? 'New password' : 'Password'}</label>
      <input id="pw" type="password" value={pw} onChange={(e) => setPw(e.target.value)}
        autoComplete={challenge ? 'new-password' : 'current-password'} />
      <button disabled={!pw || (!challenge && !name)}>{challenge ? 'Set password' : 'Sign in'}</button>
      <p role="status">{msg}</p>
    </form>
  )
}

// caretaker picks their shelter once (kept on this phone); the list then shows only people heading there
function MyShelter({ value, onChange }) {
  const [shelters, setShelters] = useState([])
  useEffect(() => { api('/shelters').then((l) => setShelters(l.sort((a, b) => a.name.localeCompare(b.name))), () => {}) }, [])
  return (
    <>
      <label htmlFor="myshelter">My shelter</label>
      <select id="myshelter" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">All shelters</option>
        {shelters.map((s) => <option key={s.shelter_id} value={s.shelter_id}>{s.name} ({s.shelter_id})</option>)}
      </select>
    </>
  )
}

function Board({ role, user }) {
  const { cases, error, setError, reload } = useCases()
  const crew = user.name
  const act = (path, body) => api(path, { method: 'POST', body })
    .then(reload, (e) => setError(e.message))
  const [route, setRoute] = useState(null)
  const [mine, setMine] = useState(() => localStorage.getItem('rro-shelter') || '')
  const pickShelter = (id) => { localStorage.setItem('rro-shelter', id); setMine(id) }
  const incoming = cases.filter((c) => c.destination?.shelter_id === mine)
  const shown = role === 'caretaker' && mine ? incoming : cases
  // claim, then let the rules pick a shelter and a backup on real road times
  const claim = (c) => api(`/cases/${c.case_id}/claim`, { method: 'POST', body: { crew_id: crew } }) // API ignores it for crews
    .then(() => api(`/cases/${c.case_id}/destination`, { method: 'POST', body: {} }))
    .then(reload, (e) => setError(e.message))
  function planRoute() {
    const send = (lat, lon) => api(`/crews/${crew}/route`, { method: 'POST', body: { lat, lon, seats: 6 } })
      .then(setRoute, (e) => setError(e.message))
    navigator.geolocation?.getCurrentPosition((p) => send(p.coords.latitude, p.coords.longitude),
      () => setError('Location needed to plan the route'))
  }
  const actions = (c) => {
    if (role === 'crew') {
      if (['reported', 'triaged'].includes(c.state))
        return <button onClick={() => claim(c)}>Claim</button>
      if (c.crew_id !== crew || !CREW_NEXT[c.state]) return null
      return (
        <>
          {CREW_NEXT[c.state].map((to) => (
            <button key={to} onClick={() => act(`/cases/${c.case_id}/transition`, { to })}>{to.replace('_', ' ')}</button>
          ))}
          <WithReason label="Refused to come" reasons={REFUSAL_REASONS} blanket
            onSend={(b) => act(`/cases/${c.case_id}/transition`, { to: 'refused', ...b })} />
          <Hear caseId={c.case_id} onError={setError} />
        </>
      )
    }
    if (role === 'caretaker' && ['picked_up', 'rerouted'].includes(c.state))
      return (
        <>
          <button onClick={() => act(`/cases/${c.case_id}/transition`, { to: 'delivered' })}>Confirm arrival</button>
          <WithReason label="Can't take" reasons={DENIAL_REASONS}
            onSend={(b) => act(`/cases/${c.case_id}/transition`, { to: 'denied_at_shelter', ...b })} />
        </>
      )
    if (role === 'coordinator' && ['refused', 'recheck_scheduled', 'denied_at_shelter'].includes(c.state))
      return <button onClick={() => act(`/cases/${c.case_id}/transition`, { to: 'cancelled' })}>Cancel</button>
    if (role === 'coordinator' && ['reported', 'triaged'].includes(c.state))
      return (
        <>
          {c.duplicate_of?.[0] && (
            <button onClick={() => act(`/cases/${c.case_id}/transition`, { to: 'duplicate', of: c.duplicate_of[0] })}>
              Confirm duplicate of #{c.duplicate_of[0].slice(0, 6)}
            </button>
          )}
          <button onClick={() => act(`/cases/${c.case_id}/transition`, { to: 'cancelled' })}>Cancel</button>
        </>
      )
    return null
  }
  return (
    <>
      {role === 'crew' && (
        <p>
          Van <strong>{crew}</strong> <button onClick={planRoute}>Plan my route</button>
        </p>
      )}
      {role === 'crew' && route && (
        <p className="note">
          {route.order.length ? `Pickup order (${route.minutes} min by road): ` +
            route.order.map((id) => '#' + id.slice(0, 6)).join(' → ') : 'No claimed cases.'}
          {route.left_for_another_van.length > 0 && ` · Too many for 6 seats: #${route.left_for_another_van.map((id) => id.slice(0, 6)).join(', #')}`}
        </p>
      )}
      {role === 'caretaker' && <MyShelter value={mine} onChange={pickShelter} />}
      {role === 'caretaker' && mine && (
        <p className="note">
          {incoming.length} incoming
          {incoming.length > 0 && `, closest ${Math.min(...incoming.map((c) => c.destination.road_minutes))} min away by road`}
        </p>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      {role === 'coordinator' && <><Assistant act={act} /><MorningReport /></>}
      {['crew', 'coordinator'].includes(role) && <CaseMap cases={cases} />}
      <CaseList cases={shown} actions={actions} />
    </>
  )
}

export default function App() {
  const [role, setRole] = useState('spotter')
  const [user, setUser] = useState(currentUser)
  // the API enforces roles; this only hides screens a login cannot use
  const mayUse = (r) => r === 'spotter' || user?.groups.includes(r) || user?.groups.includes('coordinator')
  return (
    <main>
      <h1>Raat Rescue Ops</h1>
      <p className="muted">
        Demo build: all cases are staged by the team.
        {user && <> Signed in as {user.name} <button onClick={() => { signOut(); setUser(null); setRole('spotter') }}>Sign out</button></>}
      </p>
      <nav aria-label="Role">
        {ROLES.map((r) => (
          <button key={r} aria-pressed={role === r} onClick={() => setRole(r)}>{r}</button>
        ))}
      </nav>
      {role === 'spotter' ? <Spotter />
        : !user ? <Login onUser={setUser} />
          : !mayUse(role) ? <p className="muted">Your login is not in the {role} group.</p>
            : <Board key={role} role={role} user={user} />}
    </main>
  )
}
