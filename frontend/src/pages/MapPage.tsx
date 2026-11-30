import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/context/AuthContext';
import { apiFetch } from '@/lib/api';
import { EmergencyMap, type MapMarkerItem } from '@/components/EmergencyMap';
import { t } from '@/i18n/translations';

export function MapPage() {
  const { language, dataOrigin } = useAuth();
  const [showIncidents, setShowIncidents] = useState(true);
  const [showHospitals, setShowHospitals] = useState(true);
  const [showShelters, setShowShelters] = useState(true);
  const [showDepots, setShowDepots] = useState(true);

  const { data: incidentsData } = useQuery({
    queryKey: ['map-incidents', dataOrigin],
    queryFn: () => apiFetch<{ items: { id: string; incident_code: string; title: string; location_name: string; latitude: number; longitude: number; is_simulated: boolean; verification_status: string }[] }>(`/incidents?data_origin=${dataOrigin}&page_size=100`),
  });
  const { data: hospitals = [] } = useQuery({
    queryKey: ['map-hospitals', dataOrigin],
    queryFn: () => apiFetch<{ id: string; name: string; address: string; latitude: number; longitude: number; available_beds: number | null; is_simulated: boolean }[]>(`/facilities/hospitals?data_origin=${dataOrigin}`),
  });
  const { data: shelters = [] } = useQuery({
    queryKey: ['map-shelters', dataOrigin],
    queryFn: () => apiFetch<{ id: string; name: string; location_name: string; latitude: number; longitude: number; remaining_capacity: number | null; is_simulated: boolean }[]>(`/facilities/shelters?data_origin=${dataOrigin}`),
  });
  const { data: centers = [] } = useQuery({
    queryKey: ['map-centers', dataOrigin],
    queryFn: () => apiFetch<{ id: string; name: string; address: string; latitude: number; longitude: number; is_simulated: boolean }[]>(`/resources/centers?data_origin=${dataOrigin}`),
  });

  const markers: MapMarkerItem[] = [
    ...(showIncidents
      ? (incidentsData?.items || []).map((i) => ({
          id: i.id,
          lat: i.latitude,
          lon: i.longitude,
          title: `${i.incident_code}: ${i.title}`,
          subtitle: `${i.location_name} (${i.verification_status})`,
          kind: 'incident' as const,
          isSimulated: i.is_simulated,
        }))
      : []),
    ...(showHospitals
      ? hospitals.map((h) => ({
          id: h.id,
          lat: h.latitude,
          lon: h.longitude,
          title: h.name,
          subtitle: `Available beds: ${h.available_beds ?? t(language, 'unknown')}`,
          kind: 'hospital' as const,
          isSimulated: h.is_simulated,
        }))
      : []),
    ...(showShelters
      ? shelters.map((s) => ({
          id: s.id,
          lat: s.latitude,
          lon: s.longitude,
          title: s.name,
          subtitle: `Remaining capacity: ${s.remaining_capacity ?? t(language, 'unknown')}`,
          kind: 'shelter' as const,
          isSimulated: s.is_simulated,
        }))
      : []),
    ...(showDepots
      ? centers.map((c) => ({
          id: c.id,
          lat: c.latitude,
          lon: c.longitude,
          title: c.name,
          subtitle: c.address,
          kind: 'depot' as const,
          isSimulated: c.is_simulated,
        }))
      : []),
  ];

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900">{t(language, 'emergencyMap')}</h2>
          <p className="text-xs text-slate-600 mt-1">
            Interactive OpenStreetMap view. Red: Incidents • Blue: Hospitals • Green: Shelters • Amber: Supply Depots
          </p>
        </div>
        <div className="flex flex-wrap gap-3 text-xs font-semibold">
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={showIncidents} onChange={(e) => setShowIncidents(e.target.checked)} />
            <span className="text-red-700">Incidents</span>
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={showHospitals} onChange={(e) => setShowHospitals(e.target.checked)} />
            <span className="text-blue-700">Hospitals</span>
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={showShelters} onChange={(e) => setShowShelters(e.target.checked)} />
            <span className="text-emerald-700">Shelters</span>
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={showDepots} onChange={(e) => setShowDepots(e.target.checked)} />
            <span className="text-amber-700">Supply Depots</span>
          </label>
        </div>
      </div>

      <EmergencyMap markers={markers} heightClass="h-[540px]" />
    </div>
  );
}
