import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, LayoutGroup, motion, MotionConfig } from 'motion/react'
import {
  AlertTriangle, BedDouble, Bot, Camera, Check, ChevronRight, Clock, CloudOff, FileText, History as HistoryIcon, House,
  Loader2, LocateFixed, LogOut, MapPin, Megaphone, MessageSquare, Mic, Navigation, Phone, RadioTower, Route, Send, ShieldCheck, Square,
  Thermometer, Truck, UserPlus, Volume2, X,
} from 'lucide-react'
import { shelterLabel } from './shelter'
import { spaceLine, trackNote } from './hold'
import { lockCase, moveBody } from './pending'
import { answerStatus, currentSnapshot, confirmed, shownProposals, edited, uniqueCase } from './assistant'
import { api, upload } from './api'
import { currentUser, setNewPassword, signIn, signOut } from './auth'
import { photoTags, stripped } from './photo'
import { initialLang, Lang, said, STR, useT } from './i18n'
import { drop, keep, offline, waiting } from './outbox'
import { onCase, onPing } from './live'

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
const VAN_BUSY = ['claimed', 'en_route', 'picked_up', 'rerouted', 'denied_at_shelter'] // a van holding one of these is busy with it
const GIVE_BACK_REASONS = ['van is full', 'van broke down', 'too far for us', 'other']
const NOT_THERE_REASONS = ['nobody at the spot', 'someone else helped them', 'other']
const REFUSAL_REASONS = ['afraid of theft', 'fights or safety at shelter', 'wants to stay with belongings', 'shelter was full before', 'other']
const DENIAL_REASONS = ['full', 'no ID / Aadhaar', 'needs hospital, not shelter', 'other']

// the main path a case walks; side states map onto the step where they happen
const RAIL = ['Reported', 'Van assigned', 'On the way', 'Picked up', 'In shelter']
const RAIL_AT = { reported: 0, triaged: 0, claimed: 1, en_route: 2, refused: 2, recheck_scheduled: 0, picked_up: 3,
  denied_at_shelter: 3, rerouted: 3, delivered: 4 }
const SIDE_NOTE = {
  refused: 'Refused to come',
  recheck_scheduled: 'Refused on a cold night: back in the queue 2 h after',
  denied_at_shelter: 'Shelter declined. Retry the search or contact the control room.',
  rerouted: 'Shelter said no. The next shelter below is the app\'s pick; its ticket says whether space is held.',
}

const STATE_LABEL = { triaged: 'triaged', claimed: 'van assigned', en_route: 'van on the way', picked_up: 'picked up',
  refused: 'refused to come', recheck_scheduled: 're-check set', denied_at_shelter: 'shelter said no',
  rerouted: 'new shelter suggested' }

const still = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches
const rise = { initial: { opacity: 0, y: 12 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0, scale: .97 } }

function useCases() {
  const [cases, setCases] = useState([])
  const [error, setError] = useState('')
  const [toasts, setToasts] = useState([])
  const [loaded, setLoaded] = useState(false)
  const [at, setAt] = useState(0) // when the shown list was fetched
  const seen = useRef(null) // case_id -> state at the last poll; null before the first load
  const sent = useRef(0) // polls can overlap when the API is slow: an older answer must not replace a newer one
  const shown = useRef(0)
  const reload = useCallback(() => {
    const n = ++sent.current
    return api('/cases').then((c) => {
      if (n < shown.current) return
      shown.current = n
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
      setAt(Date.now())
      setLoaded(true)
      setError('')
    }, (e) => setError(e.message))
  }, [])
  useEffect(() => {
    reload()
    // AppSync pings refetch at once (D-72); 10 s polling stays as the fallback. Skipped while the tab is hidden.
    const tick = () => document.hidden || reload()
    const t = setInterval(tick, 10000)
    const off = onPing('board', tick)
    document.addEventListener('visibilitychange', tick)
    return () => { clearInterval(t); off(); document.removeEventListener('visibilitychange', tick) }
  }, [reload])
  return { cases, at, loaded, error, setError, reload, toasts }
}

// is the board live? live pings, else a poll every 10 s; past 20 s without one the board says how old it is
function Freshness({ at }) {
  const [now, setNow] = useState(0)
  useEffect(() => {
    const i = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(i)
  }, [])
  const s = at && now ? Math.max(0, Math.round((now - at) / 1000)) : 0
  const stale = s > 20
  return (
    <p className={stale ? 'fresh stale' : 'fresh'} role="status">
      <span className="lamp-dot" aria-hidden="true" />
      {stale ? `Connection lost: showing the board from ${s < 120 ? `${s} s` : `${Math.round(s / 60)} min`} ago` : `Live · ${new Date(at).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata' })} IST`}
    </p>
  )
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
const TRACK_AT = [['reported', 'triaged'], ['claimed'], ['en_route', 'refused', 'recheck_scheduled'],
  ['picked_up', 'rerouted', 'denied_at_shelter'], ['delivered']]

// reports sent from this phone, newest first: [{id, at, what}]. Only the phone knows these ids (they are the tracking secret).
const loadReports = () => {
  const list = JSON.parse(localStorage.getItem('rro-reports') || '[]')
  const last = localStorage.getItem('rro-track')
  if (last && !list.some((r) => r.id === last)) list.unshift({ id: last, at: new Date().toISOString(), what: '' })
  return list.filter((r) => Date.now() - new Date(r.at) < 48 * 3600000).slice(0, 10) // a night's worth
}
const TRACK_CLOSED = ['delivered', 'cancelled', 'duplicate']
const stageOf = (T, state) => state === 'delivered' ? T.safe : ['cancelled', 'duplicate'].includes(state) ? T.closed
  : T.steps[TRACK_AT.findIndex((s) => s.includes(state))] || T.steps[0]

function Note({ id }) {
  const T = useT()
  const [text, setText] = useState('')
  const [msg, setMsg] = useState('')
  const send = (e) => {
    e.preventDefault()
    api(`/track/${id}/note`, { method: 'POST', body: { text } }).then(() => { setText(''); setMsg(T.noteSent) }, (e2) => setMsg(said(T, e2)))
  }
  return (
    <form className="note" onSubmit={send}>
      <label htmlFor="note">{T.noteLabel}</label>
      <div className="row">
        <input id="note" value={text} onChange={(e) => { setText(e.target.value); setMsg('') }} maxLength={200} placeholder={T.notePh} />
        <button disabled={!text.trim()}><Send size={16} /> {T.noteSend}</button>
      </div>
      {msg && <p className="hint" role="status">{msg}</p>}
    </form>
  )
}

const km = (a, b) => {
  const r = Math.PI / 180, x = (b.lon - a.lon) * r * Math.cos(((a.lat + b.lat) / 2) * r), y = (b.lat - a.lat) * r
  return 6371 * Math.hypot(x, y)
}

// for someone who can walk: the nearest shelters with free beds, straight-line distance
function NearShelters({ pos }) {
  const T = useT()
  const [list, setList] = useState(null)
  useEffect(() => {
    if (pos) api('/shelters').then((l) => setList(l.filter((s) => s.spare_beds > 0).map((s) => ({ ...s, km: km(pos, s) }))
      .filter((s) => s.km < 5).sort((a, b) => a.km - b.km).slice(0, 3)), () => {}) // walkable only
  }, [pos])
  if (!list?.length) return null
  return (
    <details className="near">
      <summary><House size={18} /> {T.walk}</summary>
      <ul>
        {list.map((s) => (
          <li key={s.shelter_id}>
            <span><strong>{shelterLabel(s)}</strong><small>{T.nearLine(s.km.toFixed(1), s.spare_beds, s.purpose)} · {s.night_date}</small></span>
            <a className="button" href={directions(s)} target="_blank" rel="noreferrer"><Navigation size={16} /> {T.go}</a>
          </li>
        ))}
      </ul>
      <p className="hint">{T.nearNote}</p>
    </details>
  )
}

function MyReports({ reports, onOpen }) {
  const T = useT()
  const [states, setStates] = useState({})
  const done = useRef(new Set()) // closed reports never change again: stop asking (the track route is rate-limited for everyone)
  useEffect(() => {
    const get = () => document.hidden || reports.filter((r) => !done.current.has(r.id)).forEach((r) =>
      api(`/track/${r.id}`).then((t) => {
        if (TRACK_CLOSED.includes(t.state)) done.current.add(r.id)
        setStates((m) => ({ ...m, [r.id]: t.state }))
      }, () => {}))
    get()
    const i = setInterval(get, 15000)
    const offs = reports.map((r) => onCase(r.id, get))
    return () => { clearInterval(i); offs.forEach((f) => f()) }
  }, [reports])
  if (!reports.length) return null
  return (
    <section className="my-reports" aria-label={T.mine}>
      <h3>{T.mine}</h3>
      {reports.map((r) => {
        const st = states[r.id]
        return (
          <button type="button" key={r.id} onClick={() => onOpen(r.id)} className={st ? `mine ${st}` : 'mine'}>
            <span className="lamp-dot" aria-hidden="true" />
            <span><strong>{r.what || short(r.id)}</strong>
              <small>{new Date(r.at).toLocaleTimeString(T.locale, { hour: 'numeric', minute: '2-digit' })} · {st ? stageOf(T, st) : '…'}</small></span>
            <ChevronRight size={18} />
          </button>
        )
      })}
    </section>
  )
}

function Track({ id, onDone }) {
  const T = useT()
  const [t, setT] = useState(null)
  const [why, setWhy] = useState(null) // withdraw picker: null closed, else the chosen reason key
  const [err, setErr] = useState('')
  const [lookupError, setLookupError] = useState(null)
  const [checked, setChecked] = useState(0)
  const [now, setNow] = useState(Date.now)
  const [online, setOnline] = useState(navigator.onLine)
  const [retry, setRetry] = useState(0)
  const over = TRACK_CLOSED.includes(t?.state)
  useEffect(() => {
    if (over) return // a closed report never changes again
    let request = 0
    const get = async () => {
      if (document.hidden) return
      const current = ++request
      try {
        const status = await api(`/track/${id}`)
        if (current === request) {
          setChecked(Date.now())
          setT(status)
          setLookupError(null)
        }
      } catch (e) {
        if (current === request) setLookupError(e)
      }
    }
    get()
    const i = setInterval(get, 10000)
    const tick = setInterval(() => setNow(Date.now()), 5000)
    const off = onCase(id, get)
    const connection = () => { setOnline(navigator.onLine); if (navigator.onLine) get() }
    addEventListener('offline', connection)
    addEventListener('online', connection)
    document.addEventListener('visibilitychange', connection)
    return () => {
      request++
      clearInterval(i)
      clearInterval(tick)
      off()
      removeEventListener('offline', connection)
      removeEventListener('online', connection)
      document.removeEventListener('visibilitychange', connection)
    }
  }, [id, over, retry])
  const stamp = (value) => new Date(value).toLocaleString(T.locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' }) + ' IST'
  const stale = !online || lookupError || (checked && now - checked > 20000)
  const refresh = <button onClick={() => setRetry((n) => n + 1)}>{T.retry}</button>
  if (lookupError?.status === 404 || !t) return (
    <section className="tracker" role="status">
      <p>{!online ? T.offline : lookupError?.status === 404 ? T.fail[404] : lookupError ? T.unavailable : T.checking}</p>
      {refresh} <button onClick={onDone}>{T.back}</button>
    </section>
  )
  const state = t.state
  const at = TRACK_AT.findIndex((s) => s.includes(state))
  const closed = over
  const note = trackNote(T, state, t.held)
  const withdraw = () => api(`/track/${id}/withdraw`, { method: 'POST', body: { reason: STR.en.withdrawReasons[why] } })
    .then(() => { setWhy(null); setRetry((n) => n + 1) }, (e) => { setWhy(null); setErr(said(T, e)) })
  return (
    <motion.section className={`tracker ${state}`} role="status" {...rise}>
      <header>
        <h2>{T.status[state] || stageOf(T, state)}</h2>
        <span className="id">{short(id)}</span>
      </header>
      {t.updated_at && <time dateTime={t.updated_at}>{stamp(t.updated_at)}</time>}
      {!closed && <div className={stale ? 'side' : 'hint'}>
        <strong>{!online ? T.offline : stale ? T.stale : T.live}</strong>
        <div>{T.checked} {stamp(checked)}</div>
        {!!stale && refresh}
      </div>}
      {note && <p className="side">{note}</p>}
      {at >= 0 && <ol className="steps">
        {T.steps.map((title, i) => (
          <li key={i} className={i < at ? 'past' : i === at ? 'now' : ''} aria-current={i === at ? 'step' : undefined}>
            <span className="lamp-dot" aria-hidden="true">{i < at && <Check size={12} strokeWidth={3} />}</span>
            <div>
              <strong>{title}{i === at && !closed && !note && ` · ${T.current}`}</strong>
              {i <= at && t.times?.[TRACK_AT[i][0]] && <time dateTime={t.times[TRACK_AT[i][0]]}>{stamp(t.times[TRACK_AT[i][0]])}</time>}
              {i === at && !note && <p>{typeof T.stepText[i] === 'function' ? T.stepText[i](t.shelter, t.held) : T.stepText[i]}</p>}
            </div>
          </li>
        ))}
      </ol>}
      {!closed && (
        <>
          {at === 0 && <p className="muted small">{T.waitTips}</p>}
          <p className="muted small">{T.stayNear} <a href="tel:112">112</a>.</p>
        </>
      )}
      {err && <p className="hint" role="alert">{err}</p>}
      {!closed && at < 3 && <Note id={id} />}
      {at === 0 && !closed && (why === null
        ? <button className="link" onClick={() => setWhy('left')}><X size={15} /> {T.withdraw}</button>
        : (
          <fieldset className="reason">
            <legend>{T.withdrawWhy}</legend>
            <div className="reasons" role="radiogroup">
              {Object.entries(T.withdrawReasons).map(([k, label]) => (
                <button type="button" key={k} role="radio" aria-checked={why === k} onClick={() => setWhy(k)}>{label}</button>
              ))}
            </div>
            <div className="actions">
              <button className="primary" onClick={withdraw}>{T.withdrawDo}</button>
              <button onClick={() => setWhy(null)}>{T.back}</button>
            </div>
          </fieldset>
        ))}
      <button className={closed ? 'primary wide' : 'wide'} onClick={onDone}>{T.another}</button>
    </motion.section>
  )
}

function Stats({ cases, at }) {
  const waiting = cases.filter((c) => ['reported', 'triaged'].includes(c.state))
  const oldest = waiting.reduce((m, c) => Math.max(m, at - new Date(c.created_at)), 0)
  const tiles = [
    ['Open', cases.length], ['Urgent', cases.filter((c) => c.priority === 'urgent').length],
    ['Waiting', waiting.length], ['In a van', cases.filter((c) => VAN_BUSY.includes(c.state)).length],
    ['Max wait', waiting.length ? `${Math.round(oldest / 60000)}m` : '–'],
    ['Stuck', cases.filter(stuck).length],
  ]
  return (
    <dl className="stats">
      {tiles.map(([k, v]) => <div key={k} className={['Urgent', 'Stuck'].includes(k) && v ? 'hot' : ''}><dt>{k}</dt><dd>{v}</dd></div>)}
    </dl>
  )
}

const RANK = { urgent: 0, high: 1, normal: 2 }
const byPriority = (a, b) => (RANK[a.priority] ?? 3) - (RANK[b.priority] ?? 3) || a.created_at.localeCompare(b.created_at)
const short = (id) => '#' + id.slice(0, 6)
// a case a van holds with no change for an hour: someone should ask the van or the shelter
const stuck = (c) => VAN_BUSY.includes(c.state) && Date.now() - new Date(c.updated_at) > 3600000
const directions = (p) => `https://www.google.com/maps/dir/?api=1&destination=${p.lat},${p.lon}`
const ago = (iso) => {
  const m = Math.round((Date.now() - new Date(iso)) / 60000)
  return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : `${Math.floor(m / 60)} h ${m % 60} min ago`
}

function VoiceNote({ blob, setBlob }) {
  const T = useT()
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
        {recording ? <><Square size={16} fill="currentColor" /> {T.stop} {Math.floor(secs / 60)}:{String(secs % 60).padStart(2, '0')}</>
          : <><Mic size={18} /> {blob ? T.again : T.speak}</>}
      </button>
      {src && !recording && <audio controls src={src} className="clip" />}
    </>
  )
}

// tonight in Delhi, from the same public sources the backend uses: Open-Meteo (12 h minimum, like enrich)
// and the latest DUSIB bed count per shelter
const METEO = 'https://api.open-meteo.com/v1/forecast?latitude=28.630&longitude=77.210&hourly=temperature_2m&timezone=Asia%2FKolkata&forecast_hours=12'

function Tonight() {
  const T = useT()
  const [t, setT] = useState(null)
  useEffect(() => {
    Promise.all([
      fetch(METEO).then((r) => r.json()).then((j) => Math.min(...j.hourly.temperature_2m.filter((x) => x != null))).catch(() => null),
      api('/shelters').catch(() => []),
    ]).then(([min, shelters]) => {
      const counted = shelters.filter((s) => s.spare_beds != null)
      // DUSIB's latest daily count, with tonight's figure where a shelter's caretaker has given one
      const latest = counted.filter((s) => s.beds_from !== 'shelter').reduce((m, s) => (s.night_date > m ? s.night_date : m), '')
      const night = counted.filter((s) => s.beds_from === 'shelter' || s.night_date === latest)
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
          <span>{T.coldLow}</span>
        </div>
      )}
      {t.shelters > 0 && (
        <div className="beds">
          <BedDouble size={18} aria-hidden="true" />
          <strong>{t.beds.toLocaleString('en-IN')}</strong>
          <span>{T.beds(t.shelters)}</span>
        </div>
      )}
      {t.shelters > 0 && <p className="source">{T.source(t.latest)}</p>}
    </motion.div>
  )
}

const QUICK = ['elderly', 'child', 'woman', 'shivering', 'no blanket', 'sick', 'injured']

// one report to the API: media first, then the case with the id the phone chose (safe to repeat)
async function deliver(item) {
  const media = {}
  if (item.photo) Object.assign(media, item.tags, { photo_key: await upload('photo', item.photo) })
  if (item.voice) media.audio_key = await upload('audio', item.voice)
  await api('/cases', { method: 'POST', body: { ...item.body, ...media, case_id: item.case_id } })
}

function remember(setReports, item) {
  const next = [{ id: item.case_id, at: item.at, what: item.what }, ...loadReports().filter((r) => r.id !== item.case_id)].slice(0, 10)
  localStorage.setItem('rro-reports', JSON.stringify(next))
  setReports(next)
}

function Spotter() {
  const [lang, setLang] = useState(initialLang)
  const T = STR[lang]
  const [text, setText] = useState('')
  const [pos, setPos] = useState(null)
  const [landmark, setLandmark] = useState('')
  const [photo, setPhoto] = useState(null)
  const [tags, setTags] = useState({}) // the photo's own time and place, read before they are stripped
  const [voice, setVoice] = useState(null)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(() => localStorage.getItem('rro-track')) // the report open in the tracker
  const [reports, setReports] = useState(loadReports)
  const [err, setErr] = useState('')
  const [choices, setChoices] = useState(null) // Delhi places matching the typed landmark; the spotter picks one
  const [draft, setDraft] = useState(null)
  const [queued, setQueued] = useState([]) // reports made with no signal, still on this phone
  useEffect(() => { // send them whenever the phone is back online
    let running = false
    const flush = async () => {
      if (running || !navigator.onLine) return
      running = true
      try {
        const items = await waiting()
        setQueued(items)
        for (const it of items) {
          if (it.review || (it.body.landmark && it.body.lat == null)) continue
          try {
            await deliver(it)
            remember(setReports, it)
          } catch (e) {
            if (offline(e)) break
            if (e.status === 400) {
              await keep({ ...it, review: true })
              setQueued((q) => q.map((x) => x.case_id === it.case_id ? { ...x, review: true } : x))
            }
            setErr(said(T, e))
            continue
          }
          await drop(it.case_id)
          setQueued((q) => q.filter((x) => x.case_id !== it.case_id))
        }
      } finally {
        running = false // a storage error must not lock the queue until reload
      }
    }
    flush()
    addEventListener('online', flush)
    const i = setInterval(flush, 30000)
    return () => { removeEventListener('online', flush); clearInterval(i) }
  }, [T])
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
      if (!found.length) setErr(T.noPlace)
      setChoices(found.length ? found : null)
    } catch (e2) {
      if (offline(e2)) return send({ landmark: landmark.trim() })
      setErr(said(T, e2))
    }
    setBusy(false)
  }
  async function send(where) {
    setBusy(true)
    setErr('')
    try {
      const item = { case_id: draft || crypto.randomUUID().replaceAll('-', ''), at: new Date().toISOString(),
        what: (text.trim() || landmark.trim()).slice(0, 40), body: { ...where, text, actor: 'spotter' }, voice,
        photo: photo && await stripped(photo), tags: photo && { photo_taken_at: tags.taken_at, photo_lat: tags.lat, photo_lon: tags.lon } }
      try {
        if (where.landmark && where.lat == null) item.review = true
        else await deliver(item)
        if (item.review) {
          await keep(item)
        } else {
          if (draft) await drop(draft)
          remember(setReports, item)
          localStorage.setItem('rro-track', item.case_id)
          setDone(item.case_id)
        }
      } catch (e2) {
        if (!offline(e2)) throw e2
        await keep(item) // no signal: the phone keeps it and sends it itself (outbox effect above)
      }
      setQueued(await waiting())
      setDraft(null)
      setText('')
      setLandmark('')
      setPhoto(null)
      setTags({})
      setVoice(null)
      setChoices(null)
    } catch (e2) {
      setErr(said(T, e2))
    }
    setBusy(false)
  }
  const toggle = <button type="button" className="lang" lang={lang === 'en' ? 'hi' : 'en'} onClick={() => { const l = lang === 'en' ? 'hi' : 'en'; localStorage.setItem('rro-lang', l); setLang(l) }}>{T.switchTo}</button>
  if (done) return <Lang.Provider value={T}>{toggle}<p className="side">{T.demo}</p><Track key={done} id={done} onDone={() => { localStorage.removeItem('rro-track'); setDone(null) }} />{reports.length > 1 && <MyReports reports={reports.filter((r) => r.id !== done)} onOpen={(id) => { localStorage.setItem('rro-track', id); setDone(id) }} />}</Lang.Provider>
  const located = landmark.trim() || pos
  const where = landmark.trim() ? T.usingLandmark : pos ? T.usingGps : pos === false ? T.gpsOff : T.finding
  return (
    <Lang.Provider value={T}>
    <form onSubmit={submit} className="spotter" lang={lang}>
      {toggle}
      <motion.div className="hero" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
        <h2>{T.title}</h2>
        <p className="side">{T.demo}</p>
      </motion.div>
      <a className="sos" href="tel:112"><Phone size={18} /> {T.sos} <strong>{T.sosCall}</strong></a>
      {queued.length > 0 && (
        <section className="my-reports outbox" role="status" aria-label={T.queuedTitle}>
          <h3><CloudOff size={16} /> {T.queuedTitle}</h3>
          <p className="hint">{T.queuedNote}</p>
          {queued.map((q) => (
            <div key={q.case_id}>
              <strong>{q.what || '…'}</strong>
              {(q.review || (q.body.landmark && q.body.lat == null)) && (
                <>
                  <p className="hint">{T.editNote}</p>
                  <button type="button" disabled={busy || !!draft || !!text || !!landmark || !!voice || !!photo} onClick={() => {
                    setDraft(q.case_id)
                    setText(q.body.text || '')
                    setLandmark(q.body.landmark || '')
                    setVoice(q.voice)
                    setPhoto(q.photo)
                    setTags({ taken_at: q.tags?.photo_taken_at, lat: q.tags?.photo_lat, lon: q.tags?.photo_lon })
                    document.getElementById('landmark')?.focus()
                  }}>{T.review}</button>
                </>
              )}
            </div>
          ))}
        </section>
      )}
      <MyReports reports={reports} onOpen={(id) => { localStorage.setItem('rro-track', id); setDone(id) }} />
      <fieldset className="step">
        <legend><span className="num">1</span> {T.who}</legend>
        <textarea id="desc" aria-label={T.who} value={text} onChange={(e) => setText(e.target.value)} rows={3}
          placeholder={T.whoPh} maxLength={1000} />
        <div className="quick" role="group" aria-label={T.tapToAdd}>
          {QUICK.map((w) => {
            const on = text.toLowerCase().split(/,\s*/).includes(w)
            return (
              <button type="button" key={w} aria-pressed={on} onClick={() => setText((t) => on
                ? t.split(/,\s*/).filter((x) => x.toLowerCase() !== w).join(', ')
                : [t.trim(), w].filter(Boolean).join(', '))}>{on && <Check size={14} />}{T.quick[w]}</button>
            )
          })}
        </div>
        <div className="tools">
          <VoiceNote blob={voice} setBlob={setVoice} />
          <label className={photo ? 'tool done' : 'tool'}>
            <Camera size={18} /> {photo ? T.changePhoto : T.addPhoto}
            <input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" className="visually-hidden"
              onChange={(e) => { const f = e.target.files[0] || null; setPhoto(f); setTags({}); if (f) photoTags(f).then(setTags) }} />
          </label>
        </div>
        {photo ? (
          <div className="photo-pick">
            <img src={preview} alt="Your photo" />
            <p className="hint">{T.photoNote(tags, tags.taken_at && ago(tags.taken_at))}. {T.blurred}</p>
            <button type="button" className="icon" aria-label={T.removePhoto} onClick={() => { setPhoto(null); setTags({}) }}><X size={18} /></button>
          </div>
        ) : <p className="hint">{T.photoAsk}</p>}
      </fieldset>

      <fieldset className="step">
        <legend><span className="num">2</span> {T.where}</legend>
        <p className={located ? 'locate ok' : 'locate'}>
          {located ? <LocateFixed size={18} /> : pos === null ? <Loader2 size={18} className="spin" /> : <MapPin size={18} />} {where}
        </p>
        <input id="landmark" aria-label={T.landmarkLabel} value={landmark} onChange={(e) => { setLandmark(e.target.value); setChoices(null) }}
          maxLength={200} placeholder={T.landmarkPh} />
        <AnimatePresence>
          {choices && (
            <motion.div className="choices" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}>
              <p className="label">{T.which}</p>
              {choices.map((c) => (
                <button type="button" key={`${c.lat},${c.lon}`} disabled={busy}
                  onClick={() => send({ lat: c.lat, lon: c.lon, landmark: landmark.trim(), landmark_match: c.name })}>
                  <MapPin size={18} />
                  <span><strong>{c.name}</strong>{c.area && <small>{c.area}</small>}</span>
                  <ChevronRight size={18} />
                </button>
              ))}
              <p className="hint">{T.notListed}</p>
            </motion.div>
          )}
        </AnimatePresence>
      </fieldset>

      {!choices && (
        <div className="send-bar">
          <button className="primary wide big" disabled={busy || !(text.trim() || voice) || !located}>
            {busy ? <><Loader2 size={20} className="spin" /> {landmark.trim() ? T.findingPlace : T.sending}</>
              : <><Send size={20} /> {T.send}</>}
          </button>
        </div>
      )}
      {err && <p role="alert" className="error"><AlertTriangle size={16} /> {err}</p>}
      <Tonight />
      <NearShelters pos={pos} />
    </form>
    </Lang.Provider>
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
    <ul className="chips" aria-label="About the case">
      {bits.map((b) => <li key={b}>{b}</li>)}
      {(c.flags || []).map((f) => <li key={f} className={['sick', 'injured'].includes(f) ? 'flag hot' : 'flag'}>{f}</li>)}
      {c.min_temp_c != null && <li className="temp"><Thermometer size={13} />{Math.round(c.min_temp_c)}°C tonight</li>}
      {c.crew_id && VAN_BUSY.includes(c.state) && <li className="temp"><Truck size={13} />{c.crew_id}</li>}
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

function CaseCard({ c, actions, onFocus, focused, role, busy }) {
  const place = c.landmark_match || c.landmark || (c.near ? `Near ${c.near}` : 'Reported by GPS')
  return (
    <motion.li layout={!still} {...rise} transition={{ type: 'spring', stiffness: 380, damping: 34 }}
      className={`case ${c.priority || 'new'}${focused ? ' focused' : ''}`} id={`case-${c.case_id}`}>
      {c.call_112 && <a className="medical" href="tel:112"><Phone size={16} /> Medical: call 112 / 102 now</a>}
      <header>
        <span className="prio">{c.priority || 'new'}</span>
        <span className="id">{short(c.case_id)}</span>
        <span className="time"><Clock size={15} /> {['reported', 'triaged'].includes(c.state) ? 'Waiting · ' : 'Reported '}{ago(c.created_at)}</span>
      </header>
      <h3 className="place"><MapPin size={17} /> {place}</h3>
      <p className="said">{c.text || c.transcript || (c.audio_key && !c.enrich_error && !c.priority ? 'Transcribing voice note…' : 'No description available')}</p>
      {c.intake_pending && (c.intake_retry || c.intake_retried) && <p className="side">Intake delayed. Check details manually.</p>}
      {c.enrich_error && <p className="side">Intake incomplete. Check the report and priority manually.</p>}
      {c.transcript && c.text && <p className="heard">Heard: {c.transcript}</p>}
      {c.state !== 'reported' && <Who c={c} />}
      <Rail key={c.state} state={c.state} />
      {SIDE_NOTE[c.state] && <p className="side">{SIDE_NOTE[c.state]}</p>}
      {c.notes?.length > 0 && (
        <ul className="notes" aria-label="Updates from the reporter">
          {c.notes.map((n) => <li key={n.at}><MessageSquare size={14} /> <span>Reporter: {n.text}</span> <small>{ago(n.at)}</small></li>)}
        </ul>
      )}
      {stuck(c) && <p className="stuck"><AlertTriangle size={15} /> No update for {ago(c.updated_at).replace(' ago', '')}</p>}
      {c.state === 'picked_up' && c.destination && role !== 'caretaker' && <p className="muted small">The shelter confirms arrival on its screen.</p>}
      {['refused', 'recheck_scheduled'].includes(c.state) && c.recheck_note && (
        <p className="muted small">{c.recheck_note}{c.blanket_given ? '. Blanket given.' : ''}</p>
      )}
      {c.destination && !hasHold(c) && c.destination.spare_beds == null && <p className="side">Bed count unknown. Confirm space before travelling.</p>}
      {c.destination && !['refused', 'recheck_scheduled'].includes(c.state) && (
        <div className="ticket">
          <div>
            <small>{spaceLine(c).text}</small>
            <strong>{shelterLabel(c.destination)}</strong>
            <span className="muted small">{c.destination.purpose} · {c.destination.spare_beds ?? 'unknown'} spare at search
              {c.destination.night_date && ` (count of ${c.destination.night_date})`}</span>
            {c.backup && <span className="muted small">Backup: {shelterLabel(c.backup)}, {mins(c.backup.road_minutes)} min</span>}
          </div>
          <div className="eta" aria-label={`${mins(c.destination.road_minutes)} minutes by road`}>
            <strong>{mins(c.destination.road_minutes)}</strong><small>min by road</small>
          </div>
        </div>
      )}
      {c.denied_shelters?.length > 0 && (
        <p className="muted small">Said no so far: {c.denied_shelters.map((d) => [shelterLabel(d), d.reason].filter(Boolean).join(' — ')).join(', ')}</p>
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
      <fieldset className="actions" disabled={busy} aria-busy={busy}>
        {actions(c)}
        {busy && <span className="muted small saving"><Loader2 size={14} className="spin" /> Saving…</span>}
      </fieldset>
      <div className="links">
        <History caseId={c.case_id} />
        {onFocus && <button className="link" onClick={() => onFocus(c)}><MapPin size={15} /> Show on map</button>}
      </div>
    </motion.li>
  )
}

function CaseList({ cases, actions, empty, onFocus, title, focusId, role, pending }) {
  if (!cases.length) return empty ? <p className="empty">{empty}</p> : null
  return (
    <>
      {title && <h2 className="section">{title} <span className="count">{cases.length}</span></h2>}
      <ul className="cases">
        <AnimatePresence initial={false} mode="popLayout">
          {[...cases].sort(byPriority).map((c) => (
            <CaseCard key={c.case_id} c={c} actions={actions} onFocus={onFocus} focused={focusId === c.case_id} role={role} busy={!!pending?.[c.case_id]} />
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

// the control room sends a named van; each van shows how many cases it holds now (from the live board)
function SendVan({ vans, cases, onSend }) {
  const [open, setOpen] = useState(false)
  const load = (v) => cases.filter((c) => c.crew_id === v && VAN_BUSY.includes(c.state)).length
  const free = [...vans].sort((a, b) => load(a) - load(b))
  const [van, setVan] = useState('')
  if (!vans.length) return null
  if (!open) return <button className="primary" onClick={() => { setVan(free[0]); setOpen(true) }}><Truck size={16} /> Send a van</button>
  return (
    <motion.fieldset className="reason" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}>
      <legend>Which van?</legend>
      <div className="reasons" role="radiogroup" aria-label="Van">
        {free.map((v) => (
          <button type="button" key={v} role="radio" aria-checked={van === v} onClick={() => setVan(v)}>
            {v} <small className="muted">{load(v) ? `${load(v)} on board or on the way` : 'free'}</small>
          </button>
        ))}
      </div>
      <div className="actions">
        <button className="primary" onClick={() => { setOpen(false); onSend(van) }}>Send {van}</button>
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

function Assistant({ act, send, cases, onFocus, reload, error }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const tick = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(tick)
  }, [])
  const [sending, setSending] = useState(false)
  const [notice, setNotice] = useState('')
  const [q, setQ] = useState(ASK_EXAMPLES[0])
  const [out, setOut] = useState(null)
  const [busy, setBusy] = useState(false)
  async function ask(e, question = q) {
    e?.preventDefault()
    setBusy(true)
    setOut(null)
    setNotice('')
    try {
      const response = await api('/agent', { method: 'POST', body: { question } })
      await reload()
      setNow(Date.now())
      setOut({ ...response, asked: question })
    } catch {
      setNotice('Fresh board unavailable. Check Cases and retry.')
    }
    setBusy(false)
  }
  // a send runs the same claim-then-find-shelter as the board's Send a van; a proposal leaves the list only if it worked
  const fresh = out && !error && currentSnapshot(out, cases, now)
  async function confirm(p) {
    if (error || busy || edited(out, q) || !currentSnapshot(out, cases, Date.now())) return
    setSending(true)
    const ok = p.action === 'assign' ? await send({ case_id: p.case_id }, p.crew_id)
      : await act(`/cases/${p.case_id}/transition`, { to: p.to, reason: p.reason, of: p.of, expected_update: out.versions[p.case_id] })
    setSending(false)
    if (!confirmed(p, ok)) {
      setOut(null)
      setNotice('Action unconfirmed. Refresh Cases before retrying.')
      return
    }
    setNotice(p.action === 'assign' ? `${p.crew_id} assigned to ${short(p.case_id)}.` : 'Updated. Check the board for current status.')
    setOut(null)
  }
  const proposals = error ? [] : shownProposals(out, cases, now, busy, q)
  const byShort = (s) => uniqueCase(cases, s)
  return (
    <section className="panel">
      <h2><Bot size={20} /> Ask the assistant</h2>
      <p className="muted small">Suggestions only. Send a van to confirm an assignment.</p>
      <form onSubmit={ask} className="ask">
        <input aria-label="Question" value={q} onChange={(e) => setQ(e.target.value)} maxLength={500} />
        <button className="primary" disabled={sending || busy || !q.trim()} aria-label="Ask">{busy ? <Loader2 size={18} className="spin" /> : <Send size={18} />}</button>
      </form>
      <div className="examples">
        {ASK_EXAMPLES.map((x) => <button type="button" key={x} className="chip" disabled={sending || busy} onClick={() => { setQ(x); ask(null, x) }}>{x}</button>)}
      </div>
      {busy && <p className="muted small thinking">Reading the open cases…</p>}
      {answerStatus(out, fresh, sending) === 'sending' && <p className="muted small saving" role="status"><Loader2 size={14} className="spin" /> Saving…</p>}
      {answerStatus(out, fresh, sending) === 'stale' && <p role="alert">Board changed or stale. Ask again for a fresh snapshot.</p>}
      {fresh && <time dateTime={out.as_of}>Snapshot · {new Date(out.as_of).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata' })} IST</time>}
      {fresh && !busy && (
        <motion.p className="answer" style={{ whiteSpace: 'pre-line' }} initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          {out.answer.split(/(#[0-9a-f]{6})/).map((part, i) => {
            const c = i % 2 && byShort(part)
            return c ? <button key={i} className="link inline" onClick={() => onFocus(c)}>{part}</button> : part
          })}
        </motion.p>
      )}
      {fresh && !busy && edited(out, q) && out.proposals?.length > 0 && <p className="muted small">Question changed. Ask again to see actions for it.</p>}
      {notice && <p role="status">{notice}</p>}
      {proposals.length > 0 && <h3 className="side">Pending confirmation</h3>}
      {proposals.map((p) => (
          <motion.div key={p.case_id + p.action} className="proposal" initial={rise.initial} animate={rise.animate}>
            <p><strong>{p.action}</strong> {short(p.case_id)}{p.of && `, same as ${short(p.of)}`}{p.crew_id && ` to ${p.crew_id}`}: {p.reason}</p>
            <button className="primary" type="button" disabled={sending || busy} onClick={() => confirm(p)}>
              <Check size={16} /> {p.action === 'assign' ? `Send ${p.crew_id}` : `Confirm ${p.action}`}
            </button>
          </motion.div>
        ))}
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
  const [busy, setBusy] = useState(false)
  async function submit(e) {
    e.preventDefault()
    // read the fields themselves: Chrome autofill shows saved logins without telling React until the page is touched
    const f = e.currentTarget.elements
    const user = challenge ? challenge.username : f.user.value.trim()
    const pass = f.pw.value
    if (!user || !pass) return setMsg(user ? 'Enter the password.' : 'Enter the username.')
    setBusy(true)
    setMsg('')
    try {
      const r = challenge ? await setNewPassword(challenge.challenge, user, pass) : await signIn(user, pass)
      if (r.challenge) {
        setChallenge(r)
        setPw('')
        setMsg('First sign-in: choose your own password (10+ characters, with a number and a lowercase letter).')
      } else onUser(r)
    } catch (err) {
      setMsg(err instanceof TypeError ? 'No connection. Try again when you have signal.' : err.message)
    }
    setBusy(false)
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
      <button className="primary wide" disabled={busy}>{busy ? <><Loader2 size={16} className="spin" /> Signing in…</> : challenge ? 'Set password' : 'Sign in'}</button>
      <p role="status" className="hint">{msg}</p>
    </motion.form>
  )
}

// a caretaker works for the one shelter the control room assigned them to (checked by the API too);
// the control room picks any shelter here to see its incoming list, and can assign a caretaker to it
// the caretaker's count tonight beats DUSIB's daily one; routing uses it until midnight
function Beds({ sid, onSaved }) {
  const [n, setN] = useState('')
  const [msg, setMsg] = useState('')
  const save = (e) => {
    e.preventDefault()
    api(`/shelters/${sid}/beds`, { method: 'POST', body: { spare_beds: Number(n) } })
      .then((r) => { onSaved(r); setN(''); setMsg(`Saved. ${r.spare_beds} available after holds.`) }, (e2) => setMsg(e2.message))
  }
  return (
    <form className="beds-now" onSubmit={save}>
      <label htmlFor="beds">Free beds before incoming holds</label>
      <input id="beds" type="number" inputMode="numeric" min="0" max="500" value={n} onChange={(e) => setN(e.target.value)} />
      <button className="primary" disabled={n === ''}>Save</button>
      {msg && <p role="status" className="muted small">{msg}</p>}
    </form>
  )
}

// Staff never sign themselves up: the control room adds each van or shelter login and reads out a one-time password.
function AddStaff({ onAdded }) {
  const [name, setName] = useState('')
  const [role, setRole] = useState('crew')
  const [shelter, setShelter] = useState('')
  const [shelters, setShelters] = useState([])
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [made, setMade] = useState(null)
  useEffect(() => {
    if (role === 'caretaker' && !shelters.length)
      api('/shelters').then((l) => setShelters(l.sort((a, b) => a.name.localeCompare(b.name))), () => {})
  }, [role, shelters.length])
  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setMsg('')
    setMade(null)
    try {
      const r = await api('/staff', { method: 'POST', body: { username: name.trim().toLowerCase(), role } })
      let assigned
      if (role === 'caretaker' && shelter)
        assigned = await api(`/staff/${encodeURIComponent(r.username)}/shelter`, { method: 'POST', body: { shelter_id: shelter } })
          .then(() => shelterLabel(shelters.find((x) => x.shelter_id === shelter)), (e2) => setMsg(`Login made, but the shelter was not assigned (${e2.message}). Assign it on the Shelter screen.`))
      setMade({ ...r, shelter: assigned })
      setName('')
      onAdded?.()
    } catch (e2) {
      setMsg(e2.message)
    }
    setBusy(false)
  }
  return (
    <form className="panel" onSubmit={submit}>
      <h2><UserPlus size={20} /> Add staff</h2>
      <p className="muted small">Van crews and shelter caretakers cannot sign themselves up. Add their login here and give them the one-time password; they choose their own when they first sign in.</p>
      <label htmlFor="staff-name">Username</label>
      <input id="staff-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="van-11" autoComplete="off"
        pattern="[a-zA-Z][a-zA-Z0-9-]{2,23}" title="3 to 24 letters, digits or -, starting with a letter" required />
      <label htmlFor="staff-role">Role</label>
      <select id="staff-role" value={role} onChange={(e) => setRole(e.target.value)}>
        <option value="crew">Van crew</option>
        <option value="caretaker">Shelter caretaker</option>
      </select>
      {role === 'caretaker' && (<>
        <label htmlFor="staff-shelter">Their shelter</label>
        <select id="staff-shelter" value={shelter} onChange={(e) => setShelter(e.target.value)}>
          <option value="">Choose later on the Shelter screen</option>
          {shelters.map((x) => <option key={x.shelter_id} value={x.shelter_id}>{shelterLabel(x)}</option>)}
        </select>
      </>)}
      <button className="primary" disabled={busy}>{busy ? <><Loader2 size={16} className="spin" /> Adding…</> : 'Add login'}</button>
      {made && (
        <div className="made" role="status">
          <p><strong>{made.username}</strong> can sign in on the {made.role === 'crew' ? 'Van' : 'Shelter'} screen{made.shelter ? ` for ${made.shelter}` : ''}.</p>
          <p>One-time password: <code>{made.temp_password}</code></p>
          <p className="muted small">Shown only now. Give it to them in person or by phone; they set their own at first sign-in.</p>
        </div>
      )}
      {msg && <p role="status" className="hint">{msg}</p>}
    </form>
  )
}

function MyShelter({ value, onChange, assign, busy = [] }) {
  const [shelters, setShelters] = useState([])
  const [who, setWho] = useState('caretaker-1')
  const [msg, setMsg] = useState('')
  useEffect(() => { api('/shelters').then((l) => setShelters(l.sort((a, b) => a.name.localeCompare(b.name))), () => {}) }, [])
  const s = shelters.find((x) => x.shelter_id === value)
  const saved = (r) => setShelters((l) => l.map((x) => x.shelter_id === value ? { ...x, ...r, beds_from: 'shelter', beds_at: r.at } : x))
  if (!assign)
    return (
      <div className="bar">
        <House size={20} />
        {value ? <span><strong>{shelterLabel(s || { shelter_id: value })}</strong><small className="muted">{s?.spare_beds != null &&
          ` · ${s.spare_beds} free beds (${s.beds_from === 'shelter' ? `you, ${ago(s.beds_at)}` : `DUSIB count of ${s.night_date}`})`}</small></span>
          : <span>No shelter assigned to you yet. Ask the control room to assign one.</span>}
        {value && <Beds sid={value} onSaved={saved} />}
      </div>
    )
  const send = () => api(`/staff/${encodeURIComponent(who)}/shelter`, { method: 'POST', body: { shelter_id: value } })
    .then(() => setMsg(`${who} now works for ${shelterLabel(s || { shelter_id: value })}`), (e) => setMsg(e.message))
  return (
    <div className="panel">
      <label htmlFor="myshelter">Shelter</label>
      <select id="myshelter" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">All shelters</option>
        {busy.length > 0 && (
          <optgroup label="People heading there now">
            {shelters.filter((x) => busy.includes(x.shelter_id)).map((x) => <option key={x.shelter_id} value={x.shelter_id}>{shelterLabel(x)}</option>)}
          </optgroup>
        )}
        <optgroup label="All DUSIB shelters">
          {shelters.map((x) => <option key={x.shelter_id} value={x.shelter_id}>{shelterLabel(x)}</option>)}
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

const hasHold = (c) => c.hold?.until * 1000 > Date.now()

function BedCheck({ c, reload }) {
  const [count, setCount] = useState(c.count || '')
  const [purpose, setPurpose] = useState(c.crew_purpose || c.destination?.purpose || '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const matches = c.destination && purpose === c.destination.purpose
  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api(`/cases/${c.case_id}/${e.nativeEvent.submitter?.value === 'search' ? 'destination' : 'confirm'}`,
        { method: 'POST', body: { count: Number(count), purpose, shelter_id: c.destination?.shelter_id } })
      await reload()
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  return (
    <form className="bed-check" onSubmit={submit}>
      <strong>Check group size and shelter eligibility</strong>
      <label>People<input required type="number" min="1" max="6" value={count} onChange={(e) => setCount(e.target.value)} /></label>
      <label>Shelter type<select required value={purpose} onChange={(e) => setPurpose(e.target.value)}>
        <option value="">Select type</option>
        {['General', 'Women', 'Families', 'Children', 'Drug addicts', 'Recovery Shelter', 'Disabled Person'].map((p) => <option key={p}>{p}</option>)}
      </select></label>
      <div className="actions">
        {matches && <button disabled={busy} className="primary" value="confirm">Confirm &amp; hold for 1 h</button>}
        <button disabled={busy} value="search">Find shelter</button>
      </div>
      <p className="muted small">The hold reserves the reported space inside this app for 1 h. The shelter still decides at arrival.</p>
      {error && <p role="alert" className="side">{error}</p>}
    </form>
  )
}

function Board({ role, user }) {
  const { cases, at, loaded, error, setError, reload, toasts } = useCases()
  const crew = user.name
  const act = (path, body) => api(path, { method: 'POST', body })
    .then(async (result) => { await reload(); return result }, async (e) => { setError(e.message); await reload(); return false })
  const [pending, setPending] = useState({}) // case ids with a staff action in flight
  const locked = (c, run) => lockCase(setPending, c.case_id, run)
  const [route, setRoute] = useState(null)
  const [mapOpen, setMapOpen] = useState(() => matchMedia('(min-width: 960px)').matches)
  const [focus, setFocus] = useState(null)
  const [tab, setTab] = useState('cases')
  const showOnMap = (c) => {
    setMapOpen(true)
    setFocus({ ...c, at: Date.now() })
    setTab('cases')
    if (matchMedia('(max-width: 959px)').matches) return requestAnimationFrame(() => document.querySelector('.stage-map')?.scrollIntoView({ behavior: still ? 'auto' : 'smooth' }))
    setTimeout(() => document.getElementById(`case-${c.case_id}`)?.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'nearest' }), 50)
  }
  const isCoord = user.groups.includes('coordinator')
  const [mine, setMine] = useState(() => (isCoord && localStorage.getItem('rro-shelter')) || '')
  const pickShelter = (id) => { localStorage.setItem('rro-shelter', id); setMine(id) }
  useEffect(() => {
    if (role === 'caretaker' && !isCoord) api('/me').then((m) => setMine(m.shelter_id || ''), (e) => setError(e.message))
  }, [role, isCoord, setError])
  const incoming = cases.filter((c) => c.destination?.shelter_id === mine && ['claimed', 'en_route', 'picked_up', 'rerouted'].includes(c.state))
  const shown = role === 'caretaker' && (mine || !isCoord) ? incoming : cases
  // claim, then let the rules pick a shelter and a backup on real road times
  const findShelter = (c) => api(`/cases/${c.case_id}/destination`, { method: 'POST', body: {} })
  const [vans, setVans] = useState([])
  const loadVans = useCallback(() => api('/vans').then((v) => setVans(v.map((x) => x.van)), (e) => setError(e.message)), [setError])
  useEffect(() => { if (role === 'coordinator') loadVans() }, [role, loadVans])
  // a van takes it for itself; the control room names the van (the API checks it is a real van login)
  const claim = (c, van = crew) => api(`/cases/${c.case_id}/claim`, { method: 'POST', body: { crew_id: van } })
    .then(async (claimed) => {
      if (claimed.state !== 'claimed' || claimed.crew_id !== van || claimed.case_id !== c.case_id) return false
      try { await findShelter(c) }
      catch (e) {
        await reload()
        setError(`${e.message}. Crew can retry with Find shelter.`)
        return claimed
      }
      await reload()
      return claimed
    })
    // the card moves up to "Your cases": follow it
    .then((result) => {
      requestAnimationFrame(() => document.getElementById(`case-${c.case_id}`)?.scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' }))
      return result
    },
      (e) => { setError(e.message); return false })
  function planRoute() {
    if (!navigator.geolocation) return setError('Location unavailable. Check your device settings.')
    const send = (lat, lon) => api(`/crews/${crew}/route`, { method: 'POST', body: { lat, lon, seats: 6 } })
      .then(setRoute, (e) => setError(e.message))
    navigator.geolocation?.getCurrentPosition((p) => send(p.coords.latitude, p.coords.longitude),
      () => setError('Turn on location to plan the route'))
  }
  const move = (c, to, extra) => locked(c, () => act(`/cases/${c.case_id}/transition`, moveBody(c, to, extra)))
  const actions = (c) => {
    if (role === 'crew') {
      const check = <BedCheck key={c.updated_at} c={c} reload={reload} />
      if (['reported', 'triaged'].includes(c.state))
        return user.groups.includes('crew') && <button className="primary" onClick={() => locked(c, () => claim(c))}><Truck size={18} /> Take this case</button>
      if (c.crew_id === crew && ['picked_up', 'rerouted'].includes(c.state) && c.destination && hasHold(c))
        return <a className="button primary" href={directions(c.destination)} target="_blank" rel="noreferrer"><Navigation size={16} /> Directions to {shelterLabel(c.destination)}</a>
      if (c.crew_id === crew && ['picked_up', 'rerouted', 'denied_at_shelter'].includes(c.state))
        return check
      if (c.crew_id !== crew || !CREW_NEXT[c.state]) return null
      const next = CREW_NEXT[c.state]
      return (
        <>
          {!hasHold(c) && check}
          <button className="primary" onClick={() => move(c, next.to)}><ChevronRight size={18} /> {next.label}</button>
          <a className="button" href={directions(c)} target="_blank" rel="noreferrer"><Navigation size={16} /> Directions</a>
          <Hear caseId={c.case_id} onError={setError} />
          <WithReason label="Refused to come" reasons={REFUSAL_REASONS} blanket onSend={(b) => move(c, 'refused', b)} />
          <WithReason label="Not there" reasons={NOT_THERE_REASONS} onSend={(b) => move(c, 'cancelled', b)} />
          <WithReason label="Can't go" reasons={GIVE_BACK_REASONS} onSend={(b) => move(c, 'triaged', b)} />
        </>
      )
    }
    if (role === 'caretaker' && c.destination && ['picked_up', 'rerouted'].includes(c.state))
      return (
        <>
          {c.requires_hold && !hasHold(c) && <p className="side">Waiting for the crew to confirm space.</p>}
          <button className="primary" disabled={c.requires_hold && !hasHold(c)} onClick={() => move(c, 'delivered')}><Check size={18} /> Confirm arrival</button>
          <WithReason label="Can't take" reasons={DENIAL_REASONS} onSend={(b) => move(c, 'denied_at_shelter', b)} />
        </>
      )
    if (role === 'coordinator' && ['claimed', 'en_route'].includes(c.state))
      return <WithReason label="Back to the queue" reasons={['van not answering', 'van needed elsewhere', 'other']} onSend={(b) => move(c, 'triaged', b)} />
    if (role === 'coordinator' && ['picked_up', 'rerouted'].includes(c.state))
      return c.requires_hold && !hasHold(c) ? <p className="side">Waiting for crew to confirm space</p> : <WithReason label="Mark arrived" reasons={['shelter confirmed by phone', 'other']} onSend={(b) => move(c, 'delivered', b)} />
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
          <SendVan vans={vans} cases={cases} onSend={(v) => locked(c, () => claim(c, v))} />
          <WithReason label="Not real: close" reasons={['not a real report', 'test or prank', 'other']} onSend={(b) => move(c, 'cancelled', b)} />
        </>
      )
    return null
  }
  const empty = !loaded ? 'Loading cases…' : role === 'caretaker' && mine ? `Nobody is heading to ${isCoord ? 'this' : 'your'} shelter right now.`
    : role === 'crew' ? 'No open cases. New reports appear here within seconds.' : 'No open cases right now.'
  const mapCases = role === 'caretaker' && mine ? incoming : cases
  const mineNow = cases.filter((c) => c.crew_id === crew && !['reported', 'triaged'].includes(c.state))
  const activeCount = mineNow.filter((c) => VAN_BUSY.includes(c.state)).length
  const waiting = cases.filter((c) => ['reported', 'triaged'].includes(c.state))
  const list = { actions, onFocus: showOnMap, focusId: focus?.case_id, role, pending }
  return (
    <div className={mapOpen ? 'stage' : 'stage queue-only'}>
      {mapOpen && <div className="stage-map"><CaseMap cases={mapCases} focus={focus} /></div>}
      <section className="sheet">
        <span className="grip" aria-hidden="true" />
        <Toasts items={toasts} />
        <div className="board-tools"><strong>Staged demo</strong>{loaded && <Freshness at={at} />}
          <button aria-expanded={mapOpen} onClick={() => setMapOpen(!mapOpen)}>{mapOpen ? 'Hide map' : 'Show map'}</button>
        </div>
        {error && <p role="alert" className="error"><AlertTriangle size={16} /> {error} <button className="icon" aria-label="Dismiss" onClick={() => setError('')}><X size={16} /></button></p>}

        {role === 'crew' && !user.groups.includes('crew') && (
          <div className="bar">
            <Truck size={20} />
            <span>Control room view of the van queue. <small className="muted">To take and drive a case, sign in as a van (van-7 to van-10).</small></span>
          </div>
        )}
        {role === 'crew' && user.groups.includes('crew') && (
          <div className="bar">
            <Truck size={20} />
            <span>Van <strong>{crew}</strong>{activeCount > 0 && <small className="muted"> {activeCount} on board or on the way</small>}</span>
            <button onClick={planRoute}><Route size={16} /> Plan my route</button>
          </div>
        )}
        {role === 'crew' && route && (
          <ol className="route" aria-label={`Pickup order, ${route.minutes} min by road`}>
            {route.order.length ? route.order.map((id) => <li key={id}>{short(id)}</li>) : <li>No pickups on this route</li>}
            {route.order.length > 0 && <li className="total">{Math.round(route.minutes)} min by road</li>}
          </ol>
        )}
        {role === 'crew' && route?.left_for_another_van.length > 0 && (
          <p className="side">Not enough seats. Use Can't go to release these cases for another van: {route.left_for_another_van.map(short).join(', ')}</p>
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
            {loaded && <Stats cases={cases} at={at} />}
            <LayoutGroup>
              <div className="tabs" role="tablist">
                {[['cases', 'Cases'], ['assistant', 'Assistant'], ['report', 'Morning report'], ['staff', 'Staff']].filter(([id]) => id !== 'staff' || user.name !== 'coordinator-1').map(([id, label]) => (
                  <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}>
                    {tab === id && <motion.span layoutId="tab" className="tab-pill" />}
                    <span>{label}</span>
                  </button>
                ))}
              </div>
            </LayoutGroup>
            {tab === 'assistant' && <Assistant reload={reload} error={error} act={act} send={claim} cases={cases} onFocus={showOnMap} />}
            {tab === 'report' && <MorningReport />}
            {tab === 'staff' && <AddStaff onAdded={loadVans} />}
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
              <button key={r.id} aria-label={r.label} aria-pressed={role === r.id} onClick={() => setRole(r.id)}>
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
        <footer className="demo">Demo only. No real dispatch.</footer>
      </div>
    </MotionConfig>
  )
}
