import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, LayoutGroup, motion, MotionConfig } from 'motion/react'
import {
  AlertTriangle, BedDouble, Bot, Camera, Check, ChevronRight, Clock, FileText, History as HistoryIcon, House,
  Loader2, LocateFixed, LogOut, MapPin, Megaphone, Mic, Phone, RadioTower, Route, Send, ShieldCheck, Square,
  Thermometer, Truck, Volume2, X,
} from 'lucide-react'
import { api, upload } from './api'
import { currentUser, setNewPassword, signIn, signOut } from './auth'
import { photoTags, stripped } from './photo'

// the map library is most of the bundle: load it only on screens that show a map
const LazyMap = lazy(() => import('./CaseMap'))
const CaseMap = (p) => <Suspense fallback={<div className="map loading" aria-busy="true" />}><LazyMap {...p} /></Suspense>

const ROLES = [
  { id: 'spotter', label: 'Report', icon: Megaphone },
  { id: 'crew', label: 'Van', icon: Truck },
  { id: 'caretaker', label: 'Shelter', icon: House },
  { id: 'coordinator', label: 'Control room', icon: RadioTower },
]
// next step a crew can take from each state (rules live in backend/shared/store.py)
const CREW_NEXT = { claimed: { to: 'en_route', label: 'On the way' }, en_route: { to: 'picked_up', label: 'Picked up' } }
const REFUSAL_REASONS = ['afraid of theft', 'fights or safety at shelter', 'wants to stay with belongings', 'shelter was full before', 'other']
const DENIAL_REASONS = ['full', 'no ID / Aadhaar', 'needs hospital, not shelter', 'other']

// the main path a case walks; side states map onto the step where they happen
const RAIL = ['Reported', 'Van assigned', 'On the way', 'Picked up', 'In shelter']
const RAIL_AT = { reported: 0, triaged: 0, claimed: 1, en_route: 2, refused: 2, recheck_scheduled: 0, picked_up: 3,
  denied_at_shelter: 3, rerouted: 3, delivered: 4 }
const SIDE_NOTE = {
  refused: 'Refused to come',
  recheck_scheduled: 'Refused on a cold night: back in the queue 2 h after',
  denied_at_shelter: 'Shelter said no and no other suitable shelter was found: control room to decide',
  rerouted: 'Shelter said no: sent to the next one',
}

const STATE_LABEL = { triaged: 'triaged', claimed: 'van assigned', en_route: 'van on the way', picked_up: 'picked up',
  refused: 'refused to come', recheck_scheduled: 're-check set', denied_at_shelter: 'shelter said no',
  rerouted: 'sent to the next shelter' }

const still = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches
const rise = { initial: { opacity: 0, y: 12 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0, scale: .97 } }

function useCases() {
  const [cases, setCases] = useState([])
  const [error, setError] = useState('')
  const [toasts, setToasts] = useState([])
  const [loaded, setLoaded] = useState(false)
  const seen = useRef(null) // case_id -> state at the last poll; null before the first load
  const reload = useCallback(() => {
    return api('/cases').then((c) => {
      const before = seen.current
      seen.current = Object.fromEntries(c.map((x) => [x.case_id, x.state]))
      if (before) {
        const news = c.filter((x) => before[x.case_id] !== x.state)
          .map((x) => ({ id: x.case_id + x.state, text: before[x.case_id] ? `${short(x.case_id)} ${STATE_LABEL[x.state] || x.state}`
            : `New report ${short(x.case_id)}`, hot: !before[x.case_id] && x.priority === 'urgent' }))
        // closed cases leave the open list: say where they went
        Object.keys(before).filter((id) => !seen.current[id]).forEach((id) => news.push({ id: id + 'closed', text: `${short(id)} closed` }))
        if (news.length) {
          setToasts((t) => [...t, ...news].slice(-3))
          setTimeout(() => setToasts((t) => t.filter((x) => !news.includes(x))), 4500)
        }
      }
      setCases(c)
      setLoaded(true)
      setError('')
    }, (e) => setError(e.message))
  }, [])
  useEffect(() => {
    reload()
    // shortcut: 5 s polling until live updates (tasklist Day 3); skipped while the tab is hidden, refreshed on return
    const tick = () => document.hidden || reload()
    const t = setInterval(tick, 5000)
    document.addEventListener('visibilitychange', tick)
    return () => { clearInterval(t); document.removeEventListener('visibilitychange', tick) }
  }, [reload])
  return { cases, loaded, error, setError, reload, toasts }
}

function Toasts({ items }) {
  return (
    <ul className="toasts" aria-live="polite">
      <AnimatePresence>
        {items.map((t) => (
          <motion.li key={t.id} className={t.hot ? 'hot' : ''} initial={{ opacity: 0, y: 20, scale: .95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10 }}>{t.text}</motion.li>
        ))}
      </AnimatePresence>
    </ul>
  )
}

// what the reporter sees as their case moves; the public route returns state and shelter name only
const TRACK_STEPS = [
  { title: 'Report received', at: ['reported', 'triaged'], text: 'Van teams can see it now. Waiting for a van.' },
  { title: 'Van assigned', at: ['claimed'], text: 'A van has taken it.' },
  { title: 'Van on the way', at: ['en_route', 'refused', 'recheck_scheduled'], text: 'A van is on the way.' },
  { title: 'Picked up', at: ['picked_up', 'rerouted', 'denied_at_shelter'], text: (s) => `Heading to ${s || 'a shelter'}.` },
  { title: 'Safe in a shelter', at: ['delivered'], text: (s) => `Safe inside ${s || 'a shelter'} tonight. Thank you for reporting.` },
]
const TRACK_SIDE = {
  denied_at_shelter: 'The shelter was full. The control room is finding another one.',
  refused: 'The person chose not to come. The van left a blanket if they wanted one.',
  recheck_scheduled: 'The person chose not to come. A van will check again in 2 hours.',
  duplicate: 'Someone else reported the same people. That report is being handled.',
  cancelled: 'The control room closed this report.',
}

function Track({ id, onDone }) {
  const [t, setT] = useState(null)
  useEffect(() => {
    const get = () => document.hidden || api(`/track/${id}`).then(setT, () => setT((x) => x || { state: 'reported' }))
    get()
    const i = setInterval(get, 5000)
    return () => clearInterval(i)
  }, [id])
  if (!t) return <section className="tracker" role="status"><p className="muted"><Loader2 className="spin" size={18} /> Checking where your report is…</p></section>
  const state = t.state
  const at = TRACK_STEPS.findIndex((s) => s.at.includes(state))
  const closed = ['delivered', 'cancelled', 'duplicate'].includes(state)
  return (
    <motion.section className={`tracker ${state}`} role="status" {...rise}>
      <header>
        <h2>{state === 'delivered' ? 'Safe tonight' : closed ? 'Report closed' : 'Help is on it'}</h2>
        <span className="id">{short(id)}</span>
      </header>
      {TRACK_SIDE[state] && <p className="side">{TRACK_SIDE[state]}</p>}
      <ol className="steps">
        {TRACK_STEPS.map((s, i) => (
          <li key={s.title} className={i < at ? 'past' : i === at ? 'now' : ''} aria-current={i === at ? 'step' : undefined}>
            <span className="lamp-dot" aria-hidden="true">{i < at && <Check size={12} strokeWidth={3} />}</span>
            <div>
              <strong>{s.title}</strong>
              {i === at && <p>{typeof s.text === 'function' ? s.text(t.shelter) : s.text}</p>}
            </div>
          </li>
        ))}
      </ol>
      {!closed && (
        <>
          <p className="hint live-dot">Live: this page updates by itself.</p>
          <p className="muted small">Stay nearby only if it is safe. If the person is injured or unconscious, call <a href="tel:112">112</a>.</p>
        </>
      )}
      <button className="primary wide" onClick={onDone}>Report someone else</button>
    </motion.section>
  )
}

function Stats({ cases }) {
  const waiting = cases.filter((c) => ['reported', 'triaged'].includes(c.state))
  const oldest = waiting.reduce((m, c) => Math.max(m, Date.now() - new Date(c.updated_at)), 0)
  const tiles = [
    ['Open', cases.length], ['Urgent', cases.filter((c) => c.priority === 'urgent').length],
    ['Waiting', waiting.length], ['In a van', cases.filter((c) => ['claimed', 'en_route', 'picked_up', 'rerouted'].includes(c.state)).length],
    ['Longest wait', waiting.length ? `${Math.round(oldest / 60000)}m` : '–'],
  ]
  return (
    <dl className="stats">
      {tiles.map(([k, v]) => <div key={k} className={k === 'Urgent' && v ? 'hot' : ''}><dt>{k}</dt><dd>{v}</dd></div>)}
    </dl>
  )
}

const RANK = { urgent: 0, high: 1, normal: 2 }
const byPriority = (a, b) => (RANK[a.priority] ?? 3) - (RANK[b.priority] ?? 3) || a.created_at.localeCompare(b.created_at)
const short = (id) => '#' + id.slice(0, 6)
const ago = (iso) => {
  const m = Math.round((Date.now() - new Date(iso)) / 60000)
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : `${Math.floor(m / 60)} h ${m % 60} min ago`
}

function VoiceNote({ blob, setBlob }) {
  const rec = useRef(null)
  const [recording, setRecording] = useState(false)
  const [secs, setSecs] = useState(0)
  useEffect(() => {
    if (!recording) return
    const t = setInterval(() => setSecs((x) => x + 1), 1000)
    return () => clearInterval(t)
  }, [recording])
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
    setSecs(0)
    rec.current = r
    setRecording(true)
  }
  function stop() {
    rec.current.stop()
    setRecording(false)
  }
  if (!navigator.mediaDevices?.getUserMedia) return null
  return (
    <>
      <button type="button" className={recording ? 'tool live' : blob ? 'tool done' : 'tool'} onClick={recording ? stop : start}
        aria-pressed={recording}>
        {recording ? <><Square size={16} fill="currentColor" /> Stop {Math.floor(secs / 60)}:{String(secs % 60).padStart(2, '0')}</>
          : <><Mic size={18} /> {blob ? 'Record again' : 'Speak instead'}</>}
      </button>
      {src && !recording && <audio controls src={src} className="clip" />}
    </>
  )
}

// tonight in Delhi, from the same public sources the backend uses: Open-Meteo (12 h minimum, like enrich)
// and the latest DUSIB bed count per shelter
const METEO = 'https://api.open-meteo.com/v1/forecast?latitude=28.630&longitude=77.210&hourly=temperature_2m&timezone=Asia%2FKolkata&forecast_hours=12'

function Tonight() {
  const [t, setT] = useState(null)
  useEffect(() => {
    Promise.all([
      fetch(METEO).then((r) => r.json()).then((j) => Math.min(...j.hourly.temperature_2m.filter((x) => x != null))).catch(() => null),
      api('/shelters').catch(() => []),
    ]).then(([min, shelters]) => {
      const counted = shelters.filter((s) => s.spare_beds != null)
      const latest = counted.reduce((m, s) => (s.night_date > m ? s.night_date : m), '')
      const night = counted.filter((s) => s.night_date === latest)
      setT({ min, beds: night.reduce((n, s) => n + Math.max(0, s.spare_beds), 0), shelters: night.length, latest })
    })
  }, [])
  if (!t) return <div className="tonight" aria-busy="true"><div className="ghost" /><div className="ghost" /></div>
  return (
    <motion.div className="tonight" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
      {Number.isFinite(t.min) && (
        <div className={t.min < 10 ? 'cold' : ''}>
          <Thermometer size={18} aria-hidden="true" />
          <strong>{Math.round(t.min)}°C</strong>
          <span>lowest in Delhi in the next 12 hours</span>
        </div>
      )}
      {t.shelters > 0 && (
        <div className="beds">
          <BedDouble size={18} aria-hidden="true" />
          <strong>{t.beds.toLocaleString('en-IN')}</strong>
          <span>empty beds in {t.shelters} night shelters</span>
        </div>
      )}
      {t.shelters > 0 && <p className="source">DUSIB count of {t.latest}. Forecast: Open-Meteo.</p>}
    </motion.div>
  )
}

const QUICK = ['elderly', 'child', 'woman', 'shivering', 'no blanket', 'sick', 'injured']
const photoNote = (t) => [t.taken_at ? `Taken ${ago(t.taken_at)}` : 'No time tag', t.lat != null ? 'has a place tag' : 'no place tag',
  'tags removed before upload'].join(', ')

function Spotter() {
  const [text, setText] = useState('')
  const [pos, setPos] = useState(null)
  const [landmark, setLandmark] = useState('')
  const [photo, setPhoto] = useState(null)
  const [tags, setTags] = useState({}) // the photo's own time and place, read before they are stripped
  const [voice, setVoice] = useState(null)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(() => localStorage.getItem('rro-track')) // case id this phone reported last
  const [err, setErr] = useState('')
  const [choices, setChoices] = useState(null) // Delhi places matching the typed landmark; the spotter picks one
  const preview = useMemo(() => photo && URL.createObjectURL(photo), [photo])
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])
  useEffect(() => {
    navigator.geolocation?.getCurrentPosition(
      (p) => setPos({ lat: p.coords.latitude, lon: p.coords.longitude }),
      () => setPos(false), // denied or unavailable
    )
  }, [])
  async function submit(e) {
    e.preventDefault()
    if (!landmark.trim()) return send(pos)
    // a typed landmark wins over GPS, but the spotter confirms which place it is: one name can match several
    setBusy(true)
    setErr('')
    try {
      const found = await api(`/places?q=${encodeURIComponent(landmark.trim())}`)
      if (!found.length) setErr('No place by that name in Delhi. Add the area, e.g. "Jama Masjid, Chandni Chowk".')
      setChoices(found.length ? found : null)
    } catch (e2) {
      setErr(e2.message)
    }
    setBusy(false)
  }
  async function send(where) {
    setBusy(true)
    setErr('')
    try {
      const media = {}
      if (photo) {
        media.photo_key = await upload('photo', await stripped(photo))
        Object.assign(media, { photo_taken_at: tags.taken_at, photo_lat: tags.lat, photo_lon: tags.lon })
      }
      if (voice) media.audio_key = await upload('audio', voice)
      const c = await api('/cases', { method: 'POST', body: { ...where, ...media, text, actor: 'spotter' } })
      localStorage.setItem('rro-track', c.case_id)
      setDone(c.case_id)
      setText('')
      setLandmark('')
      setPhoto(null)
      setTags({})
      setVoice(null)
      setChoices(null)
    } catch (e2) {
      setErr(e2.message)
    }
    setBusy(false)
  }
  if (done) return <Track id={done} onDone={() => { localStorage.removeItem('rro-track'); setDone(null) }} />
  const located = landmark.trim() || pos
  const where = landmark.trim() ? 'Using the landmark you typed'
    : pos ? 'Using your location' : pos === false ? 'Location is off: type a landmark' : 'Finding your location…'
  return (
    <form onSubmit={submit} className="spotter">
      <motion.div className="hero" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
        <h2>Someone out in the cold tonight?</h2>
        <p>Tell us who and where. A rescue van and a shelter bed are found for them, and you can watch it happen.</p>
      </motion.div>
      <Tonight />
      <a className="sos" href="tel:112"><Phone size={18} /> Injured or unconscious? <strong>Call 112 first</strong></a>

      <fieldset className="step">
        <legend><span className="num">1</span> Who needs help</legend>
        <textarea id="desc" aria-label="Who needs help" value={text} onChange={(e) => setText(e.target.value)} rows={3}
          placeholder="Budhe baba, kaanp rahe hain, kambal nahi hai" maxLength={1000} />
        <div className="quick" role="group" aria-label="Tap to add">
          {QUICK.map((w) => {
            const on = text.toLowerCase().split(/,\s*/).includes(w)
            return (
              <button type="button" key={w} aria-pressed={on} onClick={() => setText((t) => on
                ? t.split(/,\s*/).filter((x) => x.toLowerCase() !== w).join(', ')
                : [t.trim(), w].filter(Boolean).join(', '))}>{on && <Check size={14} />}{w}</button>
            )
          })}
        </div>
        <div className="tools">
          <VoiceNote blob={voice} setBlob={setVoice} />
          <label className={photo ? 'tool done' : 'tool'}>
            <Camera size={18} /> {photo ? 'Change photo' : 'Add photo'}
            <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" className="visually-hidden"
              onChange={(e) => { const f = e.target.files[0] || null; setPhoto(f); setTags({}); if (f) photoTags(f).then(setTags) }} />
          </label>
        </div>
        {photo ? (
          <div className="photo-pick">
            <img src={preview} alt="Your photo" />
            <p className="hint">{photoNote(tags)}. Faces are blurred before anyone sees it.</p>
            <button type="button" className="icon" aria-label="Remove photo" onClick={() => { setPhoto(null); setTags({}) }}><X size={18} /></button>
          </div>
        ) : <p className="hint">Photo only if the person agrees. Faces are blurred before anyone sees it.</p>}
      </fieldset>

      <fieldset className="step">
        <legend><span className="num">2</span> Where</legend>
        <p className={located ? 'locate ok' : 'locate'}>
          {located ? <LocateFixed size={18} /> : pos === null ? <Loader2 size={18} className="spin" /> : <MapPin size={18} />} {where}
        </p>
        <input id="landmark" aria-label="Nearest landmark" value={landmark} onChange={(e) => { setLandmark(e.target.value); setChoices(null) }}
          maxLength={200} placeholder="Or type the nearest landmark, e.g. AIIMS gate 2" />
        <AnimatePresence>
          {choices && (
            <motion.div className="choices" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}>
              <p className="label">Which one? Tap it to send</p>
              {choices.map((c) => (
                <button type="button" key={`${c.lat},${c.lon}`} disabled={busy}
                  onClick={() => send({ lat: c.lat, lon: c.lon, landmark: landmark.trim(), landmark_match: c.name })}>
                  <MapPin size={18} />
                  <span><strong>{c.name}</strong>{c.area && <small>{c.area}</small>}</span>
                  <ChevronRight size={18} />
                </button>
              ))}
              <p className="hint">Not listed? Add the area to the landmark above.</p>
            </motion.div>
          )}
        </AnimatePresence>
      </fieldset>

      {!choices && (
        <div className="send-bar">
          <button className="primary wide big" disabled={busy || !(text.trim() || voice) || !located}>
            {busy ? <><Loader2 size={20} className="spin" /> {landmark.trim() ? 'Finding the place…' : 'Sending…'}</>
              : <><Send size={20} /> Send report</>}
          </button>
        </div>
      )}
      {err && <p role="alert" className="error"><AlertTriangle size={16} /> {err}</p>}
    </form>
  )
}

function Rail({ state }) {
  const at = RAIL_AT[state] ?? 0
  return (
    <ol className="rail" aria-label={`Progress: ${RAIL[at]}`}>
      {RAIL.map((step, i) => (
        <li key={step} className={i < at ? 'past' : i === at ? 'now' : ''} aria-current={i === at ? 'step' : undefined}>
          <span>{step}</span>
        </li>
      ))}
    </ol>
  )
}

function Who({ c }) {
  const bits = [c.count && `${c.count} ${c.count === 1 ? 'person' : 'people'}`, c.gender,
    !(c.flags || []).includes(c.age_group) && c.age_group].filter(Boolean)
  return (
    <ul className="chips" aria-label="About the person">
      {bits.map((b) => <li key={b}>{b}</li>)}
      {(c.flags || []).map((f) => <li key={f} className={['sick', 'injured'].includes(f) ? 'flag hot' : 'flag'}>{f}</li>)}
      {c.min_temp_c != null && <li className="temp"><Thermometer size={13} />{Math.round(c.min_temp_c)}°C tonight</li>}
    </ul>
  )
}

// every state change is logged server-side (D-25); staff can open the trail for a case
function History({ caseId }) {
  const [rows, setRows] = useState(null)
  const [open, setOpen] = useState(false)
  const toggle = () => {
    if (!open) api(`/cases/${caseId}`).then((c) => setRows([{ at: c.created_at, to: 'reported', actor: c.created_by }, ...c.history]),
      (e) => setRows([{ at: '', to: e.message }]))
    setOpen(!open)
  }
  return (
    <>
      <button className="link" onClick={toggle} aria-expanded={open}><HistoryIcon size={15} /> {open ? 'Hide history' : 'History'}</button>
      <AnimatePresence>
        {open && (
          <motion.ol className="history" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}>
            {(rows || []).map((e, i) => (
              <li key={i}>
                <time>{e.at && new Date(e.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time>
                <span>{e.to.replaceAll('_', ' ')}{e.actor && <span className="muted"> by {e.actor.replace('public:', '')}</span>}
                  {e.reason && <span className="muted">: {e.reason}</span>}</span>
              </li>
            ))}
            {!rows && <li className="muted">Loading…</li>}
          </motion.ol>
        )}
      </AnimatePresence>
    </>
  )
}

const checkNote = (c) => {
  const k = c.photo_check || {}
  return [k.age_min != null ? `taken ${k.age_min > 90 ? `${Math.round(k.age_min / 60)} h` : `${k.age_min} min`} before the report` : 'no time tag',
    k.km != null ? `${k.km < 0.1 ? 'at' : `${k.km} km from`} the report point` : 'no place tag',
    c.faces_blurred ? `${c.faces_blurred} face${c.faces_blurred > 1 ? 's' : ''} blurred` : null].filter(Boolean).join(', ')
}
const mins = (m) => (m < 1 ? '<1' : `${Math.round(m)}`)

function CaseCard({ c, actions, onFocus, focused, role }) {
  const place = c.landmark_match || c.landmark || (c.near ? `Near ${c.near}` : 'Reported by GPS')
  return (
    <motion.li layout={!still} {...rise} transition={{ type: 'spring', stiffness: 380, damping: 34 }}
      className={`case ${c.priority || 'new'}${focused ? ' focused' : ''}`} id={`case-${c.case_id}`}>
      {c.call_112 && <a className="medical" href="tel:112"><Phone size={16} /> Medical: call 112 / 102 now</a>}
      <header>
        <span className="prio">{c.priority || 'new'}</span>
        <span className="id">{short(c.case_id)}</span>
        <span className="time"><Clock size={13} /> {ago(c.created_at)}</span>
      </header>
      <h3 className="place"><MapPin size={17} /> {place}</h3>
      <p className="said">{c.text || c.transcript || 'Voice note, being transcribed'}</p>
      {c.transcript && c.text && <p className="heard">Heard: {c.transcript}</p>}
      {c.state !== 'reported' && <Who c={c} />}
      <Rail key={c.state} state={c.state} />
      {SIDE_NOTE[c.state] && <p className="side">{SIDE_NOTE[c.state]}</p>}
      {c.state === 'picked_up' && role !== 'caretaker' && <p className="muted small">The shelter confirms arrival on its screen.</p>}
      {['refused', 'recheck_scheduled'].includes(c.state) && c.recheck_note && (
        <p className="muted small">{c.recheck_note}{c.blanket_given ? '. Blanket given.' : ''}</p>
      )}
      {c.destination && !['refused', 'recheck_scheduled'].includes(c.state) && (
        <div className="ticket">
          <div>
            <small>Going to</small>
            <strong>{c.destination.name}</strong>
            <span className="muted small">DUSIB no. {c.destination.shelter_id}, {c.destination.spare_beds ?? 'unknown'} spare beds
              {c.destination.night_date && ` (count of ${c.destination.night_date})`}</span>
            {c.backup && <span className="muted small">Backup: {c.backup.name} (no. {c.backup.shelter_id}), {mins(c.backup.road_minutes)} min</span>}
          </div>
          <div className="eta" aria-label={`${mins(c.destination.road_minutes)} minutes by road`}>
            <strong>{mins(c.destination.road_minutes)}</strong><small>min by road</small>
          </div>
        </div>
      )}
      {c.denied_shelters?.length > 0 && (
        <p className="muted small">Said no so far: {c.denied_shelters.map((d) => d.name ? `${d.name} (${d.reason})` : d.reason).join(', ')}</p>
      )}
      {c.photo_url && (
        <figure className="photo">
          <img src={c.photo_url} alt="Photo from the spotter" />
          <figcaption className={c.photo_check?.old || c.photo_check?.km > 1 ? 'side' : 'muted'}>
            <ShieldCheck size={14} /> {checkNote(c)}</figcaption>
        </figure>
      )}
      {c.photo_key && !c.photo_url && <p className="muted small"><Loader2 size={14} className="spin" /> Photo being checked for faces</p>}
      {c.duplicate_of?.length > 0 && <p className="side">Maybe the same people as {c.duplicate_of.map(short).join(', ')}</p>}
      <div className="actions">{actions(c)}</div>
      <div className="links">
        <History caseId={c.case_id} />
        {onFocus && <button className="link" onClick={() => onFocus(c)}><MapPin size={15} /> Show on map</button>}
      </div>
    </motion.li>
  )
}

function CaseList({ cases, actions, empty, onFocus, title, focusId, role }) {
  if (!cases.length) return empty ? <p className="empty">{empty}</p> : null
  return (
    <>
      {title && <h2 className="section">{title} <span className="count">{cases.length}</span></h2>}
      <ul className="cases">
        <AnimatePresence initial={false} mode="popLayout">
          {[...cases].sort(byPriority).map((c) => (
            <CaseCard key={c.case_id} c={c} actions={actions} onFocus={onFocus} focused={focusId === c.case_id} role={role} />
          ))}
        </AnimatePresence>
      </ul>
    </>
  )
}

// a button that opens a reason picker (and, for refusals, a blanket checkbox) before sending
function WithReason({ label, reasons, blanket, onSend }) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState(reasons[0])
  const [gave, setGave] = useState(false)
  if (!open) return <button onClick={() => setOpen(true)}>{label}</button>
  return (
    <motion.fieldset className="reason" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}>
      <legend>{label}: why?</legend>
      <div className="reasons" role="radiogroup" aria-label="Reason">
        {reasons.map((r) => (
          <button type="button" key={r} role="radio" aria-checked={reason === r} onClick={() => setReason(r)}>{r}</button>
        ))}
      </div>
      {blanket && <label className="check"><input type="checkbox" checked={gave} onChange={(e) => setGave(e.target.checked)} /> Blanket given</label>}
      <div className="actions">
        <button className="primary" onClick={() => { setOpen(false); onSend({ reason, ...(blanket && { blanket: gave }) }) }}>Save</button>
        <button onClick={() => setOpen(false)}>Back</button>
      </div>
    </motion.fieldset>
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
  return <button onClick={play} disabled={busy}>{busy ? <Loader2 size={16} className="spin" /> : <Volume2 size={16} />} Hear in Hindi</button>
}

// coordinator assistant: it can only propose; each proposal runs only when the coordinator clicks Confirm (D-18)
const ASK_EXAMPLES = ['Which cases need attention right now?', 'Which cases have waited too long?', 'Any duplicates?']

function Assistant({ act, cases, onFocus }) {
  const [q, setQ] = useState(ASK_EXAMPLES[0])
  const [out, setOut] = useState(null)
  const [busy, setBusy] = useState(false)
  async function ask(e) {
    e?.preventDefault()
    setBusy(true)
    setOut(await api('/agent', { method: 'POST', body: { question: q } }).catch((err) => ({ answer: err.message, proposals: [] })))
    setBusy(false)
  }
  const confirm = (p) => (p.action === 'assign'
    ? act(`/cases/${p.case_id}/claim`, { crew_id: p.crew_id })
    : act(`/cases/${p.case_id}/transition`, { to: p.to, reason: p.reason, of: p.of }))
    .then(() => setOut((o) => ({ ...o, proposals: o.proposals.filter((x) => x !== p) })))
  const byShort = (s) => cases.find((c) => c.case_id.startsWith(s.slice(1)))
  return (
    <section className="panel">
      <h2><Bot size={20} /> Ask the assistant</h2>
      <p className="muted small">It reads the open cases and suggests. Nothing changes until you confirm.</p>
      <form onSubmit={ask} className="ask">
        <input aria-label="Question" value={q} onChange={(e) => setQ(e.target.value)} maxLength={500} />
        <button className="primary" disabled={busy || !q.trim()} aria-label="Ask">{busy ? <Loader2 size={18} className="spin" /> : <Send size={18} />}</button>
      </form>
      <div className="examples">
        {ASK_EXAMPLES.map((x) => <button type="button" key={x} className="chip" onClick={() => setQ(x)}>{x}</button>)}
      </div>
      {busy && <p className="muted small thinking">Reading the open cases…</p>}
      {out && !busy && (
        <motion.p className="answer" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          {out.answer.split(/(#[0-9a-f]{6})/).map((part, i) => {
            const c = i % 2 && byShort(part)
            return c ? <button key={i} className="link inline" onClick={() => onFocus(c)}>{part}</button> : part
          })}
        </motion.p>
      )}
      <AnimatePresence>
        {out?.proposals.map((p) => (
          <motion.div key={p.case_id + p.action} className="proposal" {...rise}>
            <p><strong>{p.action}</strong> {short(p.case_id)}{p.of && `, same as ${short(p.of)}`}{p.crew_id && ` to ${p.crew_id}`}: {p.reason}</p>
            <button className="primary" type="button" onClick={() => confirm(p)}>
              <Check size={16} /> {p.action === 'assign' ? `Send ${p.crew_id}` : `Confirm ${p.action}`}
            </button>
          </motion.div>
        ))}
      </AnimatePresence>
    </section>
  )
}

const COUNT_LABELS = { reported: 'Reported', delivered: 'In a shelter', still_open: 'Still open', cancelled: 'Cancelled',
  duplicates: 'Duplicates', medical: 'Sick or injured', rechecks_scheduled: 'Re-checks', median_minutes_to_delivery: 'Median min to shelter' }

function MorningReport() {
  const [r, setR] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { api('/reports/latest').then(setR, () => setR(null)) }, [])
  const make = () => {
    setBusy(true)
    api('/reports', { method: 'POST' }).then(setR, (e) => setR({ narrative: e.message })).finally(() => setBusy(false))
  }
  return (
    <section className="panel">
      <h2><FileText size={20} /> Morning report{r?.night_of && <span className="muted"> for the night of {r.night_of}</span>}</h2>
      {r?.counts && (
        <dl className="counts">
          {Object.entries(COUNT_LABELS).filter(([k]) => r.counts[k] != null).map(([k, label]) => (
            <div key={k}><dt>{label}</dt><dd>{r.counts[k]}</dd></div>
          ))}
        </dl>
      )}
      {[['Refused', r?.counts?.refusals], ['Shelter said no', r?.counts?.shelter_denials]].map(([label, why]) =>
        why && Object.keys(why).length > 0 && (
          <p key={label} className="muted small">{label}: {Object.entries(why).map(([k, n]) => `${k} (${n})`).join(', ')}</p>
        ))}
      {r ? <p className="narrative">{r.narrative}</p> : <p className="muted">Made every day at 06:00 IST.</p>}
      {r?.counts && <p className="hint">Numbers are counted by code; the AI only writes the sentences.</p>}
      <button onClick={make} disabled={busy}>{busy ? <><Loader2 size={16} className="spin" /> Making…</> : 'Make report now'}</button>
    </section>
  )
}

function Login({ onUser, role }) {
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
  const R = ROLES.find((r) => r.id === role)
  return (
    <motion.form onSubmit={submit} className="login" {...rise}>
      <span className="badge" aria-hidden="true"><R.icon size={26} /></span>
      <h2>{R.label} sign-in</h2>
      <p className="muted small">This screen is for staff. Anyone can report without signing in. Demo logins are in the README.</p>
      {!challenge && (<><label htmlFor="user">Username</label>
        <input id="user" value={name} onChange={(e) => setName(e.target.value)} autoComplete="username" /></>)}
      <label htmlFor="pw">{challenge ? 'New password' : 'Password'}</label>
      <input id="pw" type="password" value={pw} onChange={(e) => setPw(e.target.value)}
        autoComplete={challenge ? 'new-password' : 'current-password'} />
      <button className="primary wide" disabled={!pw || (!challenge && !name)}>{challenge ? 'Set password' : 'Sign in'}</button>
      <p role="status" className="hint">{msg}</p>
    </motion.form>
  )
}

// a caretaker works for the one shelter the control room assigned them to (checked by the API too);
// the control room picks any shelter here to see its incoming list, and can assign a caretaker to it
function MyShelter({ value, onChange, assign, busy = [] }) {
  const [shelters, setShelters] = useState([])
  const [who, setWho] = useState('caretaker-1')
  const [msg, setMsg] = useState('')
  useEffect(() => { api('/shelters').then((l) => setShelters(l.sort((a, b) => a.name.localeCompare(b.name))), () => {}) }, [])
  const s = shelters.find((x) => x.shelter_id === value)
  if (!assign)
    return (
      <div className="bar">
        <House size={20} />
        {value ? <span><strong>{s?.name || value}</strong><small className="muted"> DUSIB no. {value}{s?.spare_beds != null && `, ${s.spare_beds} spare beds`}</small></span>
          : <span>No shelter assigned to you yet. Ask the control room to assign one.</span>}
      </div>
    )
  const send = () => api(`/staff/${encodeURIComponent(who)}/shelter`, { method: 'POST', body: { shelter_id: value } })
    .then(() => setMsg(`${who} now works for ${s?.name}`), (e) => setMsg(e.message))
  return (
    <div className="panel">
      <label htmlFor="myshelter">Shelter</label>
      <select id="myshelter" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">All shelters</option>
        {busy.length > 0 && (
          <optgroup label="People heading there now">
            {shelters.filter((x) => busy.includes(x.shelter_id)).map((x) => <option key={x.shelter_id} value={x.shelter_id}>{x.name} ({x.shelter_id})</option>)}
          </optgroup>
        )}
        <optgroup label="All DUSIB shelters">
          {shelters.map((x) => <option key={x.shelter_id} value={x.shelter_id}>{x.name} ({x.shelter_id})</option>)}
        </optgroup>
      </select>
      {value && (
        <div className="assign">
          <input aria-label="Caretaker username" value={who} onChange={(e) => setWho(e.target.value)} />
          <button onClick={send} disabled={!who}>Assign caretaker here</button>
        </div>
      )}
      {msg && <p role="status" className="muted small">{msg}</p>}
    </div>
  )
}

function Board({ role, user }) {
  const { cases, loaded, error, setError, reload, toasts } = useCases()
  const crew = user.name
  const act = (path, body) => api(path, { method: 'POST', body })
    .then(reload, (e) => setError(e.message))
  const [route, setRoute] = useState(null)
  const [focus, setFocus] = useState(null)
  const [tab, setTab] = useState('cases')
  const showOnMap = (c) => {
    setFocus({ ...c, at: Date.now() })
    setTab('cases')
    if (matchMedia('(max-width: 959px)').matches) document.querySelector('.stage-map')?.scrollIntoView({ behavior: still ? 'auto' : 'smooth' })
    setTimeout(() => document.getElementById(`case-${c.case_id}`)?.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'nearest' }), 50)
  }
  const isCoord = user.groups.includes('coordinator')
  const [mine, setMine] = useState(() => (isCoord && localStorage.getItem('rro-shelter')) || '')
  const pickShelter = (id) => { localStorage.setItem('rro-shelter', id); setMine(id) }
  useEffect(() => {
    if (role === 'caretaker' && !isCoord) api('/me').then((m) => setMine(m.shelter_id || ''), (e) => setError(e.message))
  }, [role, isCoord, setError])
  const incoming = cases.filter((c) => c.destination?.shelter_id === mine)
  const shown = role === 'caretaker' && (mine || !isCoord) ? incoming : cases
  // claim, then let the rules pick a shelter and a backup on real road times
  const claim = (c) => api(`/cases/${c.case_id}/claim`, { method: 'POST', body: { crew_id: crew } }) // API ignores it for crews
    .then(() => api(`/cases/${c.case_id}/destination`, { method: 'POST', body: {} }))
    .then(reload)
    // the card moves up to "Your cases": follow it
    .then(() => requestAnimationFrame(() => document.getElementById(`case-${c.case_id}`)?.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' })),
      (e) => setError(e.message))
  function planRoute() {
    const send = (lat, lon) => api(`/crews/${crew}/route`, { method: 'POST', body: { lat, lon, seats: 6 } })
      .then(setRoute, (e) => setError(e.message))
    navigator.geolocation?.getCurrentPosition((p) => send(p.coords.latitude, p.coords.longitude),
      () => setError('Turn on location to plan the route'))
  }
  const move = (c, to, extra) => act(`/cases/${c.case_id}/transition`, { to, ...extra })
  const actions = (c) => {
    if (role === 'crew') {
      if (['reported', 'triaged'].includes(c.state))
        return <button className="primary" onClick={() => claim(c)}><Truck size={18} /> Take this case</button>
      if (c.crew_id !== crew || !CREW_NEXT[c.state]) return null
      const next = CREW_NEXT[c.state]
      return (
        <>
          <button className="primary" onClick={() => move(c, next.to)}><ChevronRight size={18} /> {next.label}</button>
          <Hear caseId={c.case_id} onError={setError} />
          <WithReason label="Refused to come" reasons={REFUSAL_REASONS} blanket onSend={(b) => move(c, 'refused', b)} />
        </>
      )
    }
    if (role === 'caretaker' && ['picked_up', 'rerouted'].includes(c.state))
      return (
        <>
          <button className="primary" onClick={() => move(c, 'delivered')}><Check size={18} /> Confirm arrival</button>
          <WithReason label="Can't take" reasons={DENIAL_REASONS} onSend={(b) => move(c, 'denied_at_shelter', b)} />
        </>
      )
    if (role === 'coordinator' && ['refused', 'recheck_scheduled', 'denied_at_shelter'].includes(c.state))
      return <button onClick={() => move(c, 'cancelled')}>Close case</button>
    if (role === 'coordinator' && ['reported', 'triaged'].includes(c.state))
      return (
        <>
          {c.duplicate_of?.[0] && (
            <button className="primary" onClick={() => move(c, 'duplicate', { of: c.duplicate_of[0] })}>
              Same as {short(c.duplicate_of[0])}
            </button>
          )}
          <button onClick={() => move(c, 'cancelled')}>Not real: close</button>
        </>
      )
    return null
  }
  const empty = !loaded ? 'Loading cases…' : role === 'caretaker' && mine ? `Nobody is heading to ${isCoord ? 'this' : 'your'} shelter right now.`
    : role === 'crew' ? 'No open cases. New reports appear here within seconds.' : 'No open cases right now.'
  const mapCases = role === 'caretaker' && mine ? incoming : cases
  const mineNow = cases.filter((c) => c.crew_id === crew && !['reported', 'triaged'].includes(c.state))
  const waiting = cases.filter((c) => ['reported', 'triaged'].includes(c.state))
  const list = { actions, onFocus: showOnMap, focusId: focus?.case_id, role }
  return (
    <div className="stage">
      <div className="stage-map"><CaseMap cases={mapCases} focus={focus} /></div>
      <section className="sheet">
        <span className="grip" aria-hidden="true" />
        <Toasts items={toasts} />
        {error && <p role="alert" className="error"><AlertTriangle size={16} /> {error} <button className="icon" aria-label="Dismiss" onClick={() => setError('')}><X size={16} /></button></p>}

        {role === 'crew' && (
          <div className="bar">
            <Truck size={20} />
            <span>Van <strong>{crew}</strong>{mineNow.length > 0 && <small className="muted"> {mineNow.length} on board or on the way</small>}</span>
            <button onClick={planRoute}><Route size={16} /> Plan my route</button>
          </div>
        )}
        {role === 'crew' && route && (
          <ol className="route" aria-label={`Pickup order, ${route.minutes} min by road`}>
            {route.order.length ? route.order.map((id) => <li key={id}>{short(id)}</li>) : <li>No cases taken yet</li>}
            {route.order.length > 0 && <li className="total">{Math.round(route.minutes)} min by road</li>}
          </ol>
        )}
        {role === 'crew' && route?.left_for_another_van.length > 0 && (
          <p className="side">Over 6 seats, leave for another van: {route.left_for_another_van.map(short).join(', ')}</p>
        )}

        {role === 'caretaker' && <MyShelter value={mine} onChange={pickShelter} assign={isCoord}
          busy={[...new Set(cases.map((c) => c.destination?.shelter_id).filter(Boolean))]} />}
        {role === 'caretaker' && mine && (
          <dl className="stats two">
            <div><dt>Incoming</dt><dd>{incoming.length}</dd></div>
            <div><dt>Nearest pickup</dt><dd>{incoming.length ? `${mins(Math.min(...incoming.map((c) => c.destination.road_minutes)))}m` : '–'}</dd></div>
          </dl>
        )}

        {role === 'coordinator' && (
          <>
            {loaded && <Stats cases={cases} />}
            <LayoutGroup>
              <div className="tabs" role="tablist">
                {[['cases', 'Cases'], ['assistant', 'Assistant'], ['report', 'Morning report']].map(([id, label]) => (
                  <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}>
                    {tab === id && <motion.span layoutId="tab" className="tab-pill" />}
                    <span>{label}</span>
                  </button>
                ))}
              </div>
            </LayoutGroup>
            {tab === 'assistant' && <Assistant act={act} cases={cases} onFocus={showOnMap} />}
            {tab === 'report' && <MorningReport />}
          </>
        )}

        {role === 'crew' ? (
          <>
            <CaseList cases={mineNow} {...list} title="Your cases" />
            <CaseList cases={waiting} {...list} title="Waiting for a van" empty={mineNow.length ? null : empty} />
          </>
        ) : (role !== 'coordinator' || tab === 'cases') && <CaseList cases={shown} {...list} empty={empty} />}
      </section>
    </div>
  )
}

export default function App() {
  const [user, setUser] = useState(currentUser)
  // staff land on their own screen; the public lands on Report
  const [role, setRole] = useState(() => ['coordinator', 'crew', 'caretaker'].find((g) => user?.groups.includes(g)) || 'spotter')
  // the API enforces roles; this only hides screens a login cannot use
  const mayUse = (r) => r === 'spotter' || user?.groups.includes(r) || user?.groups.includes('coordinator')
  const board = role !== 'spotter' && user && mayUse(role)
  return (
    <MotionConfig reducedMotion="user">
      <div className={board ? 'app wide' : 'app'}>
        <div className="fog" aria-hidden="true" />
        <header className="top">
          <h1><span className="lamp" aria-hidden="true" />Raat Rescue Ops</h1>
          {user && (
            <p className="who">{user.name}
              <button className="icon" aria-label="Sign out" title="Sign out" onClick={() => { signOut(); setUser(null); setRole('spotter') }}><LogOut size={18} /></button>
            </p>
          )}
        </header>
        <LayoutGroup>
          <nav aria-label="Screen" className="roles">
            {ROLES.map((r) => (
              <button key={r.id} aria-pressed={role === r.id} onClick={() => setRole(r.id)}>
                {role === r.id && <motion.span layoutId="role" className="role-pill" transition={{ type: 'spring', stiffness: 500, damping: 38 }} />}
                <r.icon size={17} aria-hidden="true" /><span>{r.label}</span>
              </button>
            ))}
          </nav>
        </LayoutGroup>
        <AnimatePresence mode="wait">
          <motion.main key={role + (user ? 1 : 0)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: .18 }}>
            {role === 'spotter' ? <Spotter />
              : !user ? <Login onUser={setUser} role={role} />
                : !mayUse(role) ? <p className="empty">Your login can't open this screen. Ask the control room to add you.</p>
                  : <Board role={role} user={user} />}
          </motion.main>
        </AnimatePresence>
        <footer className="demo">Demo build: every case shown is staged by the team.</footer>
      </div>
    </MotionConfig>
  )
}
