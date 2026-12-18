import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { api } from './api'

// Amazon Location map tiles; the key only allows tiles and only from our web origins (backend/template.yaml MapKey)
// Vite moves the library, so its relative worker path breaks; point it at the copied worker file
maplibregl.setWorkerUrl(workerUrl)

const KEY = import.meta.env.VITE_MAP_KEY
const STYLE = `https://maps.geo.ap-southeast-2.amazonaws.com/v2/styles/Standard/descriptor?key=${KEY}&color-scheme=Dark`

const points = (rows, props) => ({
  type: 'FeatureCollection',
  features: rows.filter((r) => r.lat != null && r.lon != null)
    .map((r) => ({ type: 'Feature', geometry: { type: 'Point', coordinates: [r.lon, r.lat] }, properties: props(r) })),
})

const PRIO_COLOR = ['match', ['get', 'priority'], 'urgent', '#f0524f', 'high', '#f5a524', '#e6ecf7']
const MOVING = ['claimed', 'en_route', 'picked_up', 'rerouted']
// a line from each case a van holds to the shelter the rules picked for it
const lines = (cases) => ({
  type: 'FeatureCollection',
  features: cases.filter((c) => c.destination?.lat != null && MOVING.includes(c.state)).map((c) => ({
    type: 'Feature', properties: { priority: c.priority },
    geometry: { type: 'LineString', coordinates: [[c.lon, c.lat], [c.destination.lon, c.destination.lat]] },
  })),
})
const still = matchMedia('(prefers-reduced-motion: reduce)').matches

export default function CaseMap({ cases, focus }) {
  const box = useRef(null)
  const map = useRef(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    if (!KEY) return
    const m = new maplibregl.Map({ container: box.current, style: STYLE, center: [77.21, 28.63], zoom: 10.5 })
    map.current = m
    m.on('load', async () => {
      const shelters = await api('/shelters').catch(() => [])
      m.addSource('shelters', {
        type: 'geojson',
        data: points(shelters, (s) => ({
          label: `${s.name}: ${s.spare_beds == null ? 'no recent count' : `${s.spare_beds} spare beds (${s.night_date})`}`,
          spare: s.spare_beds ?? null,
        })),
      })
      m.addLayer({
        id: 'shelters', type: 'circle', source: 'shelters',
        paint: {
          'circle-radius': 4,
          'circle-color': ['case', ['==', ['get', 'spare'], null], '#6f7a96', ['>', ['get', 'spare'], 0], '#5cc98b', '#9b3a44'],
        },
      })
      m.addSource('routes', { type: 'geojson', data: lines([]) })
      m.addLayer({
        id: 'routes', type: 'line', source: 'routes', layout: { 'line-cap': 'round' },
        paint: { 'line-color': PRIO_COLOR, 'line-width': 2, 'line-opacity': .8, 'line-dasharray': [1, 2] },
      })
      m.addSource('cases', { type: 'geojson', data: points([], () => ({})) })
      m.addLayer({ // a slow glow under urgent cases so the eye lands there first
        id: 'pulse', type: 'circle', source: 'cases', filter: ['==', ['get', 'priority'], 'urgent'],
        paint: { 'circle-radius': 14, 'circle-color': '#f0524f', 'circle-opacity': .25, 'circle-blur': .6 },
      })
      m.addLayer({
        id: 'cases', type: 'circle', source: 'cases',
        paint: { 'circle-radius': 7, 'circle-color': PRIO_COLOR, 'circle-stroke-width': 2, 'circle-stroke-color': '#0f1830' },
      })
      if (!still) {
        const t0 = performance.now()
        const beat = (t) => {
          if (!map.current) return
          const k = (Math.sin((t - t0) / 450) + 1) / 2
          m.setPaintProperty('pulse', 'circle-radius', 10 + 12 * k)
          m.setPaintProperty('pulse', 'circle-opacity', .35 - .25 * k)
          requestAnimationFrame(beat)
        }
        requestAnimationFrame(beat)
      }
      for (const layer of ['shelters', 'cases'])
        m.on('click', layer, (e) => new maplibregl.Popup().setLngLat(e.lngLat).setText(e.features[0].properties.label).addTo(m))
      setReady(true)
    })
    return () => { map.current = null; m.remove() }
  }, [])

  useEffect(() => {
    if (!ready) return
    map.current.getSource('cases').setData(points(cases, (c) => ({
      priority: c.priority, label: `${c.priority || 'new'}, ${c.state.replaceAll('_', ' ')}: ${c.text || c.transcript || 'voice note'}`,
    })))
    map.current.getSource('routes').setData(lines(cases))
  }, [ready, cases])

  // a case card's "Show on map": fly there and name it
  useEffect(() => {
    if (!ready || !focus) return
    map.current.flyTo({ center: [focus.lon, focus.lat], zoom: 14.5, duration: still ? 0 : 1600, essential: true })
    const pop = new maplibregl.Popup({ closeButton: false }).setLngLat([focus.lon, focus.lat])
      .setText(`${focus.priority === 'urgent' ? 'Urgent' : focus.priority === 'high' ? 'High' : 'Case'} ${'#' + focus.case_id.slice(0, 6)}: ${focus.landmark_match || focus.text || 'voice note'}`.slice(0, 90)).addTo(map.current)
    return () => pop.remove()
  }, [ready, focus])

  if (!KEY) return <p className="hint">Map off: set VITE_MAP_KEY in web/.env.local.</p>
  return (
    <>
      <div ref={box} className="map" role="img" aria-label="Map of open cases and shelters" />
      <ul className="legend" aria-label="Map key">
        <li style={{ '--c': '#f0524f' }}>Urgent case</li>
        <li style={{ '--c': '#f5a524' }}>High</li>
        <li style={{ '--c': '#e6ecf7' }}>Normal</li>
        <li className="dash">Van taking them to a shelter</li>
        <li style={{ '--c': '#5cc98b' }}>Shelter with beds</li>
        <li style={{ '--c': '#9b3a44' }}>Shelter full</li>
        <li style={{ '--c': '#6f7a96' }}>No count</li>
      </ul>
    </>
  )
}
