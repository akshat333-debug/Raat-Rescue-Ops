import { useEffect, useRef, useState } from 'react'
import { Box, Maximize2 } from 'lucide-react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import { shelterLabel } from './shelter'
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

const PRIO_COLOR = ['match', ['get', 'priority'], 'urgent', '#ff5c4d', 'high', '#ffb23f', '#eef3fb']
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
  const [tilt, setTilt] = useState(false)
  const fitted = useRef(false)
  const lively = useRef(false) // anything to animate: an urgent case or a van on its way

  useEffect(() => {
    if (!KEY) return
    const m = new maplibregl.Map({ container: box.current, style: STYLE, center: [77.21, 28.63], zoom: 10.5, maxPitch: 70,
      attributionControl: { compact: true } })
    map.current = m
    m.on('pitchend', () => setTilt(m.getPitch() > 0)) // tilt button follows the map, however it was tilted
    m.on('load', async () => {
      try { // winter haze towards the horizon when the map is tilted
        m.setSky({ 'sky-color': '#0e1626', 'horizon-color': '#2c3b60', 'fog-color': '#0e1626', 'sky-horizon-blend': .6,
          'horizon-fog-blend': .4, 'fog-ground-blend': .3 })
      } catch { /* older styles without sky support */ }
      const shelters = await api('/shelters').catch(() => [])
      m.addSource('shelters', {
        type: 'geojson',
        data: points(shelters, (s) => ({
          label: `${shelterLabel(s)}: ${s.spare_beds == null ? 'no recent count' : `${s.spare_beds} spare beds (${s.night_date})`}`,
          spare: s.spare_beds ?? null,
        })),
      })
      m.addLayer({
        id: 'shelters', type: 'circle', source: 'shelters',
        paint: {
          'circle-radius': 4,
          'circle-color': ['case', ['==', ['get', 'spare'], null], '#66738f', ['>', ['get', 'spare'], 0], '#46d39a', '#9b3a44'],
          'circle-opacity': .85,
        },
      })
      m.addSource('routes', { type: 'geojson', data: lines([]) })
      m.addLayer({
        id: 'routes', type: 'line', source: 'routes', layout: { 'line-cap': 'round' },
        paint: { 'line-color': PRIO_COLOR, 'line-width': 3, 'line-opacity': .9, 'line-dasharray': [0, 4, 3] },
      })
      m.addSource('cases', { type: 'geojson', data: points([], () => ({})) })
      m.addLayer({ // a slow glow under urgent cases so the eye lands there first
        id: 'pulse', type: 'circle', source: 'cases', filter: ['==', ['get', 'priority'], 'urgent'],
        paint: { 'circle-radius': 14, 'circle-color': '#ff5c4d', 'circle-opacity': .25, 'circle-blur': .6 },
      })
      m.addLayer({
        id: 'cases', type: 'circle', source: 'cases',
        paint: { 'circle-radius': 7, 'circle-color': PRIO_COLOR, 'circle-stroke-width': 2, 'circle-stroke-color': '#0e1626' },
      })
      if (!still) {
        const t0 = performance.now()
        // dashes that march from the pickup towards the shelter: the van's direction of travel
        const DASH = [[0, 4, 3], [.5, 4, 2.5], [1, 4, 2], [1.5, 4, 1.5], [2, 4, 1], [2.5, 4, .5], [3, 4, 0],
          [0, .5, 3, 3.5], [0, 1, 3, 3], [0, 1.5, 3, 2.5], [0, 2, 3, 2], [0, 2.5, 3, 1.5], [0, 3, 3, 1], [0, 3.5, 3, .5]]
        let step = -1
        // ~10 frames a second, and none while nothing moves or the tab is hidden: crew phones last the night
        const beat = () => {
          if (!map.current) return
          setTimeout(beat, 100)
          if (!lively.current || document.hidden) return
          const t = performance.now()
          const k = (Math.sin((t - t0) / 450) + 1) / 2
          m.setPaintProperty('pulse', 'circle-radius', 10 + 12 * k)
          m.setPaintProperty('pulse', 'circle-opacity', .35 - .25 * k)
          const s = Math.floor((t - t0) / 100) % DASH.length
          if (s !== step) { step = s; m.setPaintProperty('routes', 'line-dasharray', DASH[s]) }
        }
        beat()
      }
      for (const layer of ['shelters', 'cases'])
        m.on('click', layer, (e) => {
          const labels = e.features.map((f) => f.properties.label)
          const text = layer === 'shelters' ? [...new Set(labels)].join('\n\n') : labels[0]
          new maplibregl.Popup().setLngLat(e.lngLat).setText(text).addTo(m)
        })
      setReady(true)
    })
    return () => { map.current = null; m.remove() }
  }, [])

  useEffect(() => {
    if (!ready) return
    map.current.getSource('cases').setData(points(cases, (c) => ({
      priority: c.priority, label: `${c.priority || 'new'}, ${c.state.replaceAll('_', ' ')}: ${c.text || c.transcript || 'voice note'}`,
    })))
    const routes = lines(cases)
    map.current.getSource('routes').setData(routes)
    lively.current = routes.features.length > 0 || cases.some((c) => c.priority === 'urgent')
    const pts = cases.filter((c) => c.lat != null)
    if (!fitted.current && pts.length) { // first load: frame every open case
      fitted.current = true
      fit(pts)
    }
  }, [ready, cases])

  // a case card's "Show on map": fly there and name it
  useEffect(() => {
    if (!ready || !focus) return
    map.current.flyTo({ center: [focus.lon, focus.lat], zoom: 15, pitch: 55, bearing: -18, duration: still ? 0 : 2200, essential: true })
    const pop = new maplibregl.Popup({ closeButton: false }).setLngLat([focus.lon, focus.lat])
      .setText(`${focus.priority === 'urgent' ? 'Urgent' : focus.priority === 'high' ? 'High' : 'Case'} ${'#' + focus.case_id.slice(0, 6)}: ${focus.landmark_match || focus.text || 'voice note'}`.slice(0, 90)).addTo(map.current)
    return () => pop.remove()
  }, [ready, focus])

  function fit(pts) {
    const lons = pts.map((c) => c.lon), lats = pts.map((c) => c.lat)
    map.current.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]],
      { padding: 70, maxZoom: 13.5, duration: still ? 0 : 1200 })
  }
  function toggleTilt() {
    const on = !tilt
    setTilt(on)
    map.current.easeTo({ pitch: on ? 55 : 0, bearing: on ? -18 : 0, duration: still ? 0 : 900 })
  }

  if (!KEY) return <p className="hint">Map off: set VITE_MAP_KEY in web/.env.local.</p>
  return (
    <>
      <div ref={box} className="map" role="img" aria-label="Map of open cases and shelters" />
      <div className="map-tools">
        <button type="button" aria-pressed={tilt} aria-label={tilt ? 'Flat map' : 'Tilt the map'} title={tilt ? 'Flat map' : 'Tilt the map'}
          onClick={toggleTilt} disabled={!ready}><Box size={18} /></button>
        <button type="button" aria-label="Show all cases" title="Show all cases" disabled={!ready || !cases.length}
          onClick={() => fit(cases.filter((c) => c.lat != null))}><Maximize2 size={18} /></button>
      </div>
      {/* folded on phones, where the key would cover a third of the map */}
      <details className="map-key" open={!matchMedia('(max-width: 640px)').matches}>
        <summary>Map key</summary>
        <ul>
        <li style={{ '--c': '#ff5c4d' }}>Urgent</li>
        <li style={{ '--c': '#ffb23f' }}>High</li>
        <li style={{ '--c': '#eef3fb' }}>Normal</li>
        <li className="dash">Van to shelter</li>
        <li style={{ '--c': '#46d39a' }}>Shelter with beds</li>
        <li style={{ '--c': '#9b3a44' }}>Full</li>
        <li style={{ '--c': '#66738f' }}>No count</li>
        </ul>
      </details>
    </>
  )
}
