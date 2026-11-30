import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { CheckCircle, Navigation, Package, Truck } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { apiFetch } from '@/lib/api';
import { t } from '@/i18n/translations';
import { EmergencyMap, type RouteLine } from '@/components/EmergencyMap';

interface IncidentItem {
  id: string;
  incident_code: string;
  category: string;
  title: string;
  description: string;
  location_name: string;
  latitude: number;
  longitude: number;
  affected_population: number;
  needs_medical: boolean;
  needs_food_water: boolean;
  needs_shelter: boolean;
  road_condition: string;
  verification_status: string;
  verified_emergency_level: string | null;
  response_status: string;
  assigned_responder_id: string | null;
  is_simulated: boolean;
  latest_prediction?: { predicted_level: string };
}

interface AllocationItem {
  id: string;
  incident_id: string;
  resource_id: string;
  allocated_quantity: number;
  status: string;
  explanation: { recommended_action?: string };
}

interface RouteResp {
  origin_name: string;
  origin_lat: number;
  origin_lon: number;
  dest_lat: number;
  dest_lon: number;
  distance_km: number;
  duration_minutes: number | null;
  accessibility_status: string;
  route_source: string;
  geometry_geojson: { coordinates?: [number, number][] };
  notes: string | null;
}

export function ResponderPortal() {
  const { language, dataOrigin } = useAuth();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [newStatus, setNewStatus] = useState('in_progress');
  const [roadCondition, setRoadCondition] = useState('');
  const [updateMsg, setUpdateMsg] = useState('');
  const [activeRoute, setActiveRoute] = useState<RouteResp | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data: incidentsData, refetch } = useQuery({
    queryKey: ['responder-incidents', dataOrigin],
    queryFn: () =>
      apiFetch<{ items: IncidentItem[] }>(`/incidents?data_origin=${dataOrigin}&page_size=50`),
  });

  const { data: allocations = [], refetch: refetchAllocs } = useQuery({
    queryKey: ['responder-allocations'],
    queryFn: () => apiFetch<AllocationItem[]>('/resources/allocations'),
  });

  const incidents = (incidentsData?.items || []).filter(
    (i) => i.verification_status !== 'rejected' && i.verification_status !== 'merged'
  );
  const selected = incidents.find((i) => i.id === selectedId) || incidents[0] || null;

  const handleCheckRoute = async (incId: string) => {
    setFeedback(null);
    const route = await apiFetch<RouteResp>(`/facilities/routes/${incId}`, { method: 'POST' });
    setActiveRoute(route);
  };

  const handleStatusUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setFeedback(null);
    await apiFetch(`/incidents/${selected.id}/status`, {
      method: 'POST',
      body: JSON.stringify({
        response_status: newStatus,
        message: updateMsg,
        road_condition: roadCondition || undefined,
      }),
    });
    setUpdateMsg('');
    setFeedback(`Response status updated to "${newStatus.replace('_', ' ')}".`);
    void refetch();
  };

  const handleRelease = async (allocId: string) => {
    await apiFetch(`/resources/allocations/${allocId}/release`, { method: 'POST' });
    void refetchAllocs();
  };

  const routeLines: RouteLine[] =
    activeRoute?.geometry_geojson?.coordinates && activeRoute.geometry_geojson.coordinates.length > 0
      ? [
          {
            coordinates: activeRoute.geometry_geojson.coordinates.map(([lon, lat]) => [lat, lon]),
            color: activeRoute.accessibility_status === 'blocked' ? '#dc2626' : '#1d4ed8',
          },
        ]
      : [];

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900">{t(language, 'assignedEmergencies')}</h2>
          <p className="text-sm text-slate-600">
            Review people needing help, check accessible routes, and report field progress.
          </p>
        </div>
      </div>

      {feedback && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm flex items-center gap-2">
          <CheckCircle className="h-4 w-4" />
          <span>{feedback}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="space-y-3">
          {incidents.length === 0 ? (
            <div className="bg-white rounded-xl border p-6 text-sm text-slate-500">
              {t(language, 'noRecords')}
            </div>
          ) : (
            incidents.map((inc) => (
              <button
                key={inc.id}
                type="button"
                onClick={() => {
                  setSelectedId(inc.id);
                  setActiveRoute(null);
                }}
                className={`w-full text-left p-4 rounded-xl border transition ${
                  selected?.id === inc.id
                    ? 'border-blue-600 bg-blue-50 shadow-sm'
                    : 'border-slate-200 bg-white hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="font-mono text-blue-700">{inc.incident_code}</span>
                  <span className="px-2 py-0.5 rounded bg-red-100 text-red-900 uppercase">
                    {inc.verified_emergency_level || inc.latest_prediction?.predicted_level || 'pending'}
                  </span>
                </div>
                <div className="font-bold text-slate-900 text-sm mt-1">{inc.title}</div>
                <div className="text-xs text-slate-600 mt-1">
                  {inc.location_name} • {inc.affected_population} people
                </div>
                <div className="text-[11px] font-semibold text-slate-500 mt-1 uppercase">
                  Status: {inc.response_status.replace('_', ' ')} • Road: {inc.road_condition.replace('_', ' ')}
                </div>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-2 space-y-5">
          {selected && (
            <>
              <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="text-lg font-bold text-slate-900">{selected.title}</h3>
                    <p className="text-sm text-slate-600">{selected.description}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleCheckRoute(selected.id)}
                    className="px-3 py-2 rounded-lg bg-blue-700 hover:bg-blue-800 text-white text-xs font-semibold flex items-center gap-1.5"
                  >
                    <Navigation className="h-4 w-4" />
                    <span>{t(language, 'checkAvailableRoads')}</span>
                  </button>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="p-3 rounded-lg bg-slate-50 border">
                    <div className="text-slate-500">{t(language, 'peopleNeedingHelp')}</div>
                    <div className="text-lg font-bold text-slate-900">{selected.affected_population}</div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 border">
                    <div className="text-slate-500">Medical Help</div>
                    <div className="text-lg font-bold text-slate-900">
                      {selected.needs_medical ? 'Required' : 'No'}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 border">
                    <div className="text-slate-500">Food & Water</div>
                    <div className="text-lg font-bold text-slate-900">
                      {selected.needs_food_water ? 'Required' : 'No'}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 border">
                    <div className="text-slate-500">Road Status</div>
                    <div className="text-sm font-bold text-slate-900 uppercase">
                      {selected.road_condition.replace('_', ' ')}
                    </div>
                  </div>
                </div>

                {activeRoute && (
                  <div className="p-3 rounded-lg bg-blue-50 border border-blue-200 text-xs text-blue-950 space-y-1">
                    <div className="font-bold">
                      Route from {activeRoute.origin_name} ({activeRoute.route_source.toUpperCase()})
                    </div>
                    <div>
                      Distance: <strong>{activeRoute.distance_km} km</strong> • Estimated Time:{' '}
                      <strong>{activeRoute.duration_minutes ?? '?'} min</strong> • Access:{' '}
                      <strong className="uppercase">{activeRoute.accessibility_status}</strong>
                    </div>
                    {activeRoute.notes && <div className="text-slate-700">{activeRoute.notes}</div>}
                  </div>
                )}

                <EmergencyMap
                  center={[selected.latitude, selected.longitude]}
                  zoom={10}
                  markers={[
                    {
                      id: selected.id,
                      lat: selected.latitude,
                      lon: selected.longitude,
                      title: selected.title,
                      subtitle: selected.location_name,
                      kind: 'incident',
                      isSimulated: selected.is_simulated,
                    },
                    ...(activeRoute
                      ? [
                          {
                            id: 'origin',
                            lat: activeRoute.origin_lat,
                            lon: activeRoute.origin_lon,
                            title: activeRoute.origin_name,
                            kind: 'depot' as const,
                          },
                        ]
                      : []),
                  ]}
                  routes={routeLines}
                  heightClass="h-64"
                />
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                <form
                  onSubmit={handleStatusUpdate}
                  className="bg-white rounded-xl border border-slate-200 p-5 space-y-3"
                >
                  <div className="font-bold text-slate-900 flex items-center gap-2">
                    <Truck className="h-4 w-4 text-blue-700" />
                    <span>{t(language, 'responseUpdates')}</span>
                  </div>
                  <select
                    value={newStatus}
                    onChange={(e) => setNewStatus(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
                  >
                    <option value="assigned">Assigned</option>
                    <option value="en_route">En Route</option>
                    <option value="in_progress">In Progress</option>
                    <option value="resolved">Resolved</option>
                  </select>
                  <select
                    value={roadCondition}
                    onChange={(e) => setRoadCondition(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
                  >
                    <option value="">Keep current road status</option>
                    <option value="open">Road Now Open</option>
                    <option value="partially_blocked">Partially Blocked</option>
                    <option value="blocked">Still Blocked</option>
                  </select>
                  <textarea
                    required
                    minLength={3}
                    rows={3}
                    value={updateMsg}
                    onChange={(e) => setUpdateMsg(e.target.value)}
                    placeholder="Report completed actions, rescued count, or field obstacles..."
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
                  />
                  <button
                    type="submit"
                    className="w-full py-2.5 rounded-lg bg-blue-700 hover:bg-blue-800 text-white text-sm font-semibold"
                  >
                    Save Field Update
                  </button>
                </form>

                <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
                  <div className="font-bold text-slate-900 flex items-center gap-2">
                    <Package className="h-4 w-4 text-emerald-700" />
                    <span>Approved Supplies for Incident</span>
                  </div>
                  {allocations.filter((a) => a.incident_id === selected.id).length === 0 ? (
                    <p className="text-xs text-slate-500">No supplies allocated to this incident yet.</p>
                  ) : (
                    allocations
                      .filter((a) => a.incident_id === selected.id)
                      .map((a) => (
                        <div key={a.id} className="p-3 rounded-lg border border-slate-200 text-xs space-y-1.5">
                          <div className="font-semibold text-slate-900">
                            {a.explanation?.recommended_action || `Quantity: ${a.allocated_quantity}`}
                          </div>
                          <div className="flex items-center justify-between">
                            <span className="uppercase font-bold text-slate-600">{a.status}</span>
                            {a.status === 'approved' && (
                              <button
                                type="button"
                                onClick={() => void handleRelease(a.id)}
                                className="px-2 py-1 rounded bg-slate-800 text-white text-[11px]"
                              >
                                Release Unused Stock
                              </button>
                            )}
                          </div>
                        </div>
                      ))
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
