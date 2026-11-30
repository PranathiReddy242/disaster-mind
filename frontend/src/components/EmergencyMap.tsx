import { MapContainer, TileLayer, Marker, Popup, Polyline, useMapEvents } from 'react-leaflet';
import L from 'leaflet';

const createPin = (color: string) =>
  L.divIcon({
    className: 'custom-dm-pin',
    html: `<div style="width:16px;height:16px;border-radius:9999px;background:${color};border:2.5px solid #ffffff;box-shadow:0 2px 6px rgba(0,0,0,0.45);"></div>`,
    iconSize: [16, 16],
    iconAnchor: [8, 8],
  });

const incidentIcon = createPin('#dc2626');
const hospitalIcon = createPin('#2563eb');
const shelterIcon = createPin('#16a34a');
const depotIcon = createPin('#d97706');
const selectedIcon = createPin('#7c3aed');

export interface MapMarkerItem {
  id: string;
  lat: number;
  lon: number;
  title: string;
  subtitle?: string;
  kind: 'incident' | 'hospital' | 'shelter' | 'depot';
  isSimulated?: boolean;
}

export interface RouteLine {
  coordinates: [number, number][]; // [lat, lon]
  color?: string;
  label?: string;
}

function ClickPicker({ onPick }: { onPick?: (lat: number, lon: number) => void }) {
  useMapEvents({
    click(e) {
      if (onPick) {
        onPick(Number(e.latlng.lat.toFixed(5)), Number(e.latlng.lng.toFixed(5)));
      }
    },
  });
  return null;
}

export function EmergencyMap({
  center = [16.38, 80.72],
  zoom = 9,
  markers = [],
  routes = [],
  pickedPoint,
  onPickLocation,
  heightClass = 'h-96',
}: {
  center?: [number, number];
  zoom?: number;
  markers?: MapMarkerItem[];
  routes?: RouteLine[];
  pickedPoint?: [number, number] | null;
  onPickLocation?: (lat: number, lon: number) => void;
  heightClass?: string;
}) {
  const iconFor = (kind: MapMarkerItem['kind']) => {
    if (kind === 'hospital') return hospitalIcon;
    if (kind === 'shelter') return shelterIcon;
    if (kind === 'depot') return depotIcon;
    return incidentIcon;
  };

  return (
    <div className={`${heightClass} w-full rounded-xl overflow-hidden border border-slate-200 relative`}>
      <MapContainer center={center} zoom={zoom} scrollWheelZoom className="h-full w-full">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {onPickLocation && <ClickPicker onPick={onPickLocation} />}
        {pickedPoint && (
          <Marker position={pickedPoint} icon={selectedIcon}>
            <Popup>
              Selected Location: {pickedPoint[0]}, {pickedPoint[1]}
            </Popup>
          </Marker>
        )}
        {markers.map((m) => (
          <Marker key={`${m.kind}-${m.id}`} position={[m.lat, m.lon]} icon={iconFor(m.kind)}>
            <Popup>
              <div className="text-sm space-y-1">
                <div className="font-bold">{m.title}</div>
                {m.subtitle && <div className="text-slate-700 text-xs">{m.subtitle}</div>}
                {m.isSimulated && (
                  <span className="inline-block px-1.5 py-0.5 text-[10px] font-bold bg-amber-200 text-amber-950 rounded">
                    SIMULATED DEMO
                  </span>
                )}
              </div>
            </Popup>
          </Marker>
        ))}
        {routes.map((r, idx) => (
          <Polyline
            key={idx}
            positions={r.coordinates}
            pathOptions={{ color: r.color || '#1d4ed8', weight: 4, dashArray: '6 4' }}
          />
        ))}
      </MapContainer>
    </div>
  );
}
