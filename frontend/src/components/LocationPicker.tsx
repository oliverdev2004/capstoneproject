import { useEffect, useState } from 'react'
import { CircleMarker, MapContainer, TileLayer, useMap, useMapEvents } from 'react-leaflet'

export interface LatLng {
  latitude: number
  longitude: number
}

interface LocationPickerProps {
  value: LatLng | null
  onChange: (value: LatLng) => void
  invalid?: boolean
}

// Where the map opens when no location is chosen yet: Beirut.
const DEFAULT_CENTER: [number, number] = [33.8938, 35.5018]
const DEFAULT_ZOOM = 11
const PICKED_ZOOM = 14

// A map the user clicks to choose a point. Reports latitude and longitude, rounded to
// 5 decimal places (about 1 m), which is far finer than matching needs.
//
// The marker is a CircleMarker drawn by Leaflet itself, so no marker image files are
// needed (Leaflet's default pin images do not load correctly through Vite).
export function LocationPicker({ value, onChange, invalid = false }: LocationPickerProps) {
  const [locating, setLocating] = useState(false)
  const [locateError, setLocateError] = useState<string | null>(null)

  const pick = (latitude: number, longitude: number) =>
    onChange({ latitude: round5(latitude), longitude: round5(longitude) })

  const useMyLocation = () => {
    if (!('geolocation' in navigator)) {
      setLocateError('This browser cannot share its location. Click the map instead.')
      return
    }
    setLocating(true)
    setLocateError(null)
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocating(false)
        pick(position.coords.latitude, position.coords.longitude)
      },
      () => {
        setLocating(false)
        setLocateError('Could not get your location. Click the map instead.')
      },
      { enableHighAccuracy: false, timeout: 10_000 },
    )
  }

  return (
    <div className="space-y-2">
      <div
        className={`h-72 overflow-hidden rounded-md border ${
          invalid ? 'border-brand-600' : 'border-slate-300'
        }`}
      >
        <MapContainer
          center={value ? [value.latitude, value.longitude] : DEFAULT_CENTER}
          zoom={value ? PICKED_ZOOM : DEFAULT_ZOOM}
          className="h-full w-full"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <ClickToPick onPick={pick} />
          <FollowValue value={value} />
          {value && (
            <CircleMarker
              center={[value.latitude, value.longitude]}
              radius={9}
              pathOptions={{ color: '#991b1b', fillColor: '#b91c1c', fillOpacity: 0.8 }}
            />
          )}
        </MapContainer>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="text-slate-500">
          {value
            ? `Chosen: ${value.latitude.toFixed(5)}, ${value.longitude.toFixed(5)}`
            : 'Click the map where you live or work.'}
        </span>
        <button
          type="button"
          onClick={useMyLocation}
          disabled={locating}
          className="rounded-md border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-60"
        >
          {locating ? 'Locating…' : 'Use my current location'}
        </button>
      </div>
      {locateError && <p className="text-sm text-brand-700">{locateError}</p>}
    </div>
  )
}

function ClickToPick({ onPick }: { onPick: (latitude: number, longitude: number) => void }) {
  useMapEvents({ click: (event) => onPick(event.latlng.lat, event.latlng.lng) })
  return null
}

// Moves the map to the chosen point when it is set from outside a click, for example
// by "Use my current location". MapContainer reads `center` only once, at mount.
function FollowValue({ value }: { value: LatLng | null }) {
  const map = useMap()
  useEffect(() => {
    if (!value) return
    const target: [number, number] = [value.latitude, value.longitude]
    if (!map.getBounds().contains(target)) {
      map.setView(target, Math.max(map.getZoom(), PICKED_ZOOM))
    }
  }, [map, value])
  return null
}

function round5(n: number): number {
  return Math.round(n * 1e5) / 1e5
}
