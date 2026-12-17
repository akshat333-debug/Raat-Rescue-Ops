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

export default function CaseMap({ cases }) {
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
          'circle-color': ['case', ['==', ['get', 'spare'], null], '#888888', ['>', ['get', 'spare'], 0], '#2ecc71', '#e74c3c'],
        },
      })
      m.addSource('cases', { type: 'geojson', data: points([], () => ({})) })
      m.addLayer({
        id: 'cases', type: 'circle', source: 'cases',
        paint: { 'circle-radius': 8, 'circle-color': '#f39c12', 'circle-stroke-width': 2, 'circle-stroke-color': '#ffffff' },
      })
      for (const layer of ['shelters', 'cases'])
        m.on('click', layer, (e) => new maplibregl.Popup().setLngLat(e.lngLat).setText(e.features[0].properties.label).addTo(m))
      setReady(true)
    })
    return () => m.remove()
  }, [])

  useEffect(() => {
    if (ready) map.current.getSource('cases').setData(points(cases, (c) => ({ label: `${c.state}: ${c.text || c.transcript || 'voice note'}` })))
  }, [ready, cases])

  if (!KEY) return <p className="muted">Map off: set VITE_MAP_KEY in web/.env.local.</p>
  return (
    <>
      <div ref={box} className="map" role="img" aria-label="Map of open cases and shelters" />
      <p className="muted">Orange: open case. Shelters: green has spare beds, red full or over, grey no recent count.</p>
    </>
  )
}
