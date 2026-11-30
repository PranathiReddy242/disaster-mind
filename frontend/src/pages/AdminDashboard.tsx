import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from 'recharts';
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  GitMerge,
  RefreshCw,
  ShieldCheck,
  Sliders,
  XCircle,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { apiFetch } from '@/lib/api';
import { t } from '@/i18n/translations';

export function AdminDashboard({
  section = 'overview',
}: {
  section?:
    | 'overview'
    | 'incidents'
    | 'resources'
    | 'allocation'
    | 'facilities'
    | 'duplicates'
    | 'feeds'
    | 'audit';
}) {
  const { language, dataOrigin } = useAuth();
  const [expandedAiId, setExpandedAiId] = useState<string | null>(null);
  const [verifyLevel, setVerifyLevel] = useState<Record<string, string>>({});
  const [assignResp, setAssignResp] = useState<Record<string, string>>({});
  const [actionFeedback, setActionFeedback] = useState<string | null>(null);
  const [optResult, setOptResult] = useState<{
    strategies: {
      strategy: string;
      label: string;
      critical_area_coverage_pct: number;
      resource_utilization_pct: number;
      unmet_demand_total: number;
      priority_consistency_score: number;
      solver_used: string;
    }[];
    recommendations: {
      incident_id: string;
      incident_code: string;
      title: string;
      location_name: string;
      priority_rank: number;
      priority_score: number;
      severity_level: string;
      why_prioritized: string[];
      recommended_supplies: {
        category: string;
        allocated_quantity: number;
        unit: string;
        storage_location: string;
      }[];
    }[];
    constraints: string[];
    objective_description: string;
    saved_allocation_ids: string[];
  } | null>(null);

  // Add resource state
  const [newResCat, setNewResCat] = useState('drinking_water');
  const [newResUnit, setNewResUnit] = useState('liters/bottles');
  const [newResQty, setNewResQty] = useState(100);
  const [newResLoc, setNewResLoc] = useState('Vijayawada Central Depot');
  const [newResCenterId, setNewResCenterId] = useState('');

  const { data: summary } = useQuery({
    queryKey: ['admin-summary', dataOrigin],
    queryFn: () =>
      apiFetch<{
        data_origin: string;
        is_simulated: boolean;
        incidents: {
          total: number;
          verified: number;
          pending: number;
          resolved: number;
          people_affected: number;
          by_category: Record<string, number>;
        };
        resources: {
          total_units: number;
          allocated_units: number;
          available_units: number;
          pending_proposals: number;
        };
        facilities: { hospitals: number; shelters: number };
      }>(`/analytics/summary?data_origin=${dataOrigin}`),
    enabled: section === 'overview',
  });

  const { data: incidentsData, refetch: refetchIncidents } = useQuery({
    queryKey: ['admin-incidents', dataOrigin],
    queryFn: () =>
      apiFetch<{
        items: {
          id: string;
          incident_code: string;
          category: string;
          title: string;
          description: string;
          location_name: string;
          affected_population: number;
          verification_status: string;
          verified_emergency_level: string | null;
          response_status: string;
          road_condition: string;
          is_simulated: boolean;
          latest_extraction?: {
            extracted_entities: Record<string, unknown>;
            ambiguities: string[];
            confidence: number;
            extraction_method: string;
          };
          latest_prediction?: {
            predicted_level: string;
            confidence: number;
            uncertainty_note: string;
            contributing_factors: { factor: string; reason: string; impact: string }[];
            is_synthetic_model: boolean;
          };
        }[];
      }>(`/incidents?data_origin=${dataOrigin}&page_size=50`),
    enabled: section === 'incidents' || section === 'overview',
  });

  const { data: responders = [] } = useQuery({
    queryKey: ['admin-responders'],
    queryFn: () => apiFetch<{ id: string; full_name: string; assigned_zone: string | null }[]>('/auth/users?role=responder'),
    enabled: section === 'incidents',
  });

  const { data: centers = [] } = useQuery({
    queryKey: ['admin-centers', dataOrigin],
    queryFn: () => apiFetch<{ id: string; name: string }[]>(`/resources/centers?data_origin=${dataOrigin}`),
    enabled: section === 'resources',
  });

  const { data: resources = [], refetch: refetchResources } = useQuery({
    queryKey: ['admin-resources', dataOrigin],
    queryFn: () =>
      apiFetch<
        {
          id: string;
          resource_code: string;
          category: string;
          unit: string;
          total_quantity: number;
          allocated_quantity: number;
          available_quantity: number;
          storage_location: string;
          status: string;
        }[]
      >(`/resources?data_origin=${dataOrigin}`),
    enabled: section === 'resources',
  });

  const { data: shortages } = useQuery({
    queryKey: ['admin-shortages', dataOrigin],
    queryFn: () =>
      apiFetch<{
        items: {
          category: string;
          total_demand: number;
          available_quantity: number;
          shortage_quantity: number;
          is_shortage: boolean;
        }[];
      }>(`/resources/shortages?data_origin=${dataOrigin}`),
    enabled: section === 'resources',
  });

  const { data: allocations = [], refetch: refetchAllocations } = useQuery({
    queryKey: ['admin-allocations'],
    queryFn: () =>
      apiFetch<
        {
          id: string;
          incident_id: string;
          resource_id: string;
          strategy: string;
          requested_quantity: number;
          allocated_quantity: number;
          priority_score: number;
          priority_rank: number | null;
          status: string;
          explanation: { recommended_action?: string; why_prioritized?: string[] };
          created_at: string;
        }[]
      >('/resources/allocations'),
    enabled: section === 'allocation',
  });

  const { data: hospitals = [] } = useQuery({
    queryKey: ['admin-hospitals', dataOrigin],
    queryFn: () =>
      apiFetch<
        {
          id: string;
          name: string;
          address: string;
          available_beds: number | null;
          total_beds: number | null;
          source: string;
          is_simulated: boolean;
        }[]
      >(`/facilities/hospitals?data_origin=${dataOrigin}`),
    enabled: section === 'facilities',
  });

  const { data: shelters = [] } = useQuery({
    queryKey: ['admin-shelters', dataOrigin],
    queryFn: () =>
      apiFetch<
        {
          id: string;
          name: string;
          location_name: string;
          capacity: number | null;
          occupancy: number | null;
          remaining_capacity: number | null;
          verification_status: string;
          is_simulated: boolean;
        }[]
      >(`/facilities/shelters?data_origin=${dataOrigin}`),
    enabled: section === 'facilities',
  });

  const { data: duplicates = [], refetch: refetchDuplicates } = useQuery({
    queryKey: ['admin-duplicates'],
    queryFn: () =>
      apiFetch<
        {
          id: string;
          source_code: string;
          target_code: string;
          source_title: string;
          target_title: string;
          text_similarity: number;
          distance_km: number;
          time_diff_minutes: number;
          overall_score: number;
          review_status: string;
        }[]
      >('/intelligence/duplicates'),
    enabled: section === 'duplicates',
  });

  const { data: feeds = [], refetch: refetchFeeds } = useQuery({
    queryKey: ['admin-feeds'],
    queryFn: () =>
      apiFetch<
        {
          source_key: string;
          name: string;
          status: string;
          last_fetched_at: string | null;
          license_attribution: string;
          record_count: number;
          events: Record<string, unknown>[];
        }[]
      >('/external-feeds'),
    enabled: section === 'feeds',
  });

  const { data: auditData } = useQuery({
    queryKey: ['admin-audit'],
    queryFn: () =>
      apiFetch<{
        items: {
          id: string;
          actor_email: string | null;
          actor_role: string | null;
          action: string;
          entity_type: string;
          entity_id: string;
          created_at: string;
        }[];
      }>('/audit-logs?page_size=40'),
    enabled: section === 'audit',
  });

  const handleVerify = async (incId: string, statusVal: 'verified' | 'rejected', fallbackLvl: string) => {
    setActionFeedback(null);
    await apiFetch(`/incidents/${incId}/verify`, {
      method: 'POST',
      body: JSON.stringify({
        verification_status: statusVal,
        verified_emergency_level: verifyLevel[incId] || fallbackLvl || 'moderate',
        assigned_responder_id: assignResp[incId] || undefined,
      }),
    });
    setActionFeedback(`Incident updated to '${statusVal}'.`);
    void refetchIncidents();
  };

  const handleCreateResource = async (e: React.FormEvent) => {
    e.preventDefault();
    const cid = newResCenterId || centers[0]?.id;
    if (!cid) return;
    await apiFetch('/resources', {
      method: 'POST',
      body: JSON.stringify({
        center_id: cid,
        category: newResCat,
        unit: newResUnit,
        total_quantity: Number(newResQty),
        storage_location: newResLoc,
        data_origin: dataOrigin,
      }),
    });
    setActionFeedback('Inventory item added to PostgreSQL.');
    void refetchResources();
  };

  const handleRunOptimization = async (saveProposals: boolean) => {
    setActionFeedback(null);
    const res = await apiFetch<typeof optResult>('/intelligence/optimize', {
      method: 'POST',
      body: JSON.stringify({ data_origin: dataOrigin, save_proposals: saveProposals }),
    });
    setOptResult(res);
    if (saveProposals) {
      setActionFeedback(
        `Saved ${res?.saved_allocation_ids.length || 0} proposed allocation(s) for human approval.`
      );
      void refetchAllocations();
    }
  };

  const handleAllocationDecision = async (allocId: string, approve: boolean) => {
    setActionFeedback(null);
    try {
      await apiFetch(`/resources/allocations/${allocId}/decision`, {
        method: 'POST',
        body: JSON.stringify({ approve }),
      });
      setActionFeedback(
        approve
          ? 'Allocation approved and PostgreSQL stock updated atomically.'
          : 'Allocation proposal rejected.'
      );
      void refetchAllocations();
    } catch (err) {
      setActionFeedback(err instanceof Error ? err.message : 'Allocation decision failed.');
    }
  };

  const handleMergeDuplicate = async (relId: string) => {
    await apiFetch(`/intelligence/duplicates/${relId}/merge`, { method: 'POST' });
    setActionFeedback('Duplicate incident merged cleanly (audit trail preserved).');
    void refetchDuplicates();
  };

  const handleSyncFeeds = async () => {
    await apiFetch('/external-feeds/sync', { method: 'POST' });
    setActionFeedback('USGS & GDACS feeds synchronized.');
    void refetchFeeds();
  };

  if (section === 'overview') {
    const catChartData = Object.entries(summary?.incidents.by_category || {}).map(([name, count]) => ({
      name: name.replace('_', ' '),
      count,
    }));

    return (
      <div className="space-y-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold text-slate-900">{t(language, 'overview')}</h2>
            <p className="text-xs text-slate-600 mt-0.5">
              Showing exclusively <strong>{dataOrigin.toUpperCase()}</strong> records from PostgreSQL.
            </p>
          </div>
          {summary?.is_simulated && (
            <span className="px-3 py-1 rounded-full bg-amber-100 text-amber-950 text-xs font-bold">
              {t(language, 'simulatedBadge')}
            </span>
          )}
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Total Incidents</div>
            <div className="text-2xl font-bold text-slate-900 mt-1">{summary?.incidents.total ?? 0}</div>
            <div className="text-xs text-amber-700 mt-1">{summary?.incidents.pending ?? 0} awaiting review</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">{t(language, 'peopleNeedingHelp')}</div>
            <div className="text-2xl font-bold text-red-700 mt-1">{summary?.incidents.people_affected ?? 0}</div>
            <div className="text-xs text-slate-500 mt-1">{summary?.incidents.verified ?? 0} verified reports</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Available Supply Units</div>
            <div className="text-2xl font-bold text-emerald-700 mt-1">{summary?.resources.available_units ?? 0}</div>
            <div className="text-xs text-slate-500 mt-1">{summary?.resources.allocated_units ?? 0} allocated</div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Hospitals & Shelters</div>
            <div className="text-2xl font-bold text-blue-700 mt-1">
              {(summary?.facilities.hospitals ?? 0) + (summary?.facilities.shelters ?? 0)}
            </div>
            <div className="text-xs text-slate-500 mt-1">
              {summary?.resources.pending_proposals ?? 0} allocation approvals pending
            </div>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h3 className="font-bold text-slate-900 text-sm mb-4">Incidents by Disaster Category</h3>
          {catChartData.length === 0 ? (
            <div className="text-sm text-slate-500 py-8 text-center">{t(language, 'noRecords')}</div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={catChartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#1d4ed8" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    );
  }

  if (section === 'incidents') {
    const items = incidentsData?.items || [];
    return (
      <div className="space-y-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-xl font-bold text-slate-900">{t(language, 'incidents')}</h2>
          <p className="text-xs text-slate-600">Verify reports, review AI severity estimates, and assign field responders.</p>
        </div>

        {actionFeedback && (
          <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm">
            {actionFeedback}
          </div>
        )}

        {items.map((inc) => {
          const predLvl = inc.latest_prediction?.predicted_level || 'moderate';
          const isExpanded = expandedAiId === inc.id;
          return (
            <div key={inc.id} className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <span className="font-mono text-xs font-bold text-blue-700 mr-2">{inc.incident_code}</span>
                  {inc.is_simulated && (
                    <span className="px-2 py-0.5 text-[11px] font-bold bg-amber-100 text-amber-900 rounded">
                      {t(language, 'simulatedBadge')}
                    </span>
                  )}
                  <h3 className="font-bold text-slate-900 text-base mt-1">{inc.title}</h3>
                  <div className="text-xs text-slate-600">
                    {inc.location_name} • {inc.affected_population} people • Road: {inc.road_condition}
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 text-xs font-semibold">
                  <span className="px-2.5 py-1 rounded bg-slate-100 uppercase">Status: {inc.verification_status}</span>
                  <span className="px-2.5 py-1 rounded bg-red-100 text-red-900 uppercase">
                    AI Estimate: {predLvl} ({Math.round((inc.latest_prediction?.confidence || 0) * 100)}%)
                  </span>
                </div>
              </div>

              <p className="text-sm text-slate-700">{inc.description}</p>

              <button
                type="button"
                onClick={() => setExpandedAiId(isExpanded ? null : inc.id)}
                className="text-xs font-semibold text-blue-700 flex items-center gap-1"
              >
                {isExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                <span>AI Extraction & Severity Explanation (Technical Details)</span>
              </button>

              {isExpanded && (
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-2">
                  <div>
                    <strong>Uncertainty Note:</strong> {inc.latest_prediction?.uncertainty_note}
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                    {inc.latest_prediction?.contributing_factors.map((f, i) => (
                      <div key={i} className="p-2 bg-white rounded border">
                        <strong>{f.factor}:</strong> {f.reason}
                      </div>
                    ))}
                  </div>
                  <div>
                    <strong>NLP Method:</strong> {inc.latest_extraction?.extraction_method} (Confidence{' '}
                    {Math.round((inc.latest_extraction?.confidence || 0) * 100)}%)
                  </div>
                </div>
              )}

              <div className="pt-2 border-t flex flex-wrap items-center gap-3">
                <select
                  value={verifyLevel[inc.id] || inc.verified_emergency_level || predLvl}
                  onChange={(e) => setVerifyLevel({ ...verifyLevel, [inc.id]: e.target.value })}
                  className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs bg-white"
                >
                  <option value="low">Officer Level: Low</option>
                  <option value="moderate">Officer Level: Moderate</option>
                  <option value="high">Officer Level: High</option>
                  <option value="critical">Officer Level: Critical</option>
                </select>
                <select
                  value={assignResp[inc.id] || ''}
                  onChange={(e) => setAssignResp({ ...assignResp, [inc.id]: e.target.value })}
                  className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs bg-white"
                >
                  <option value="">Assign Responder (Optional)</option>
                  {responders.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.full_name} {r.assigned_zone ? `(${r.assigned_zone})` : ''}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => void handleVerify(inc.id, 'verified', predLvl)}
                  className="px-3 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold flex items-center gap-1"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" /> Verify & Save
                </button>
                <button
                  type="button"
                  onClick={() => void handleVerify(inc.id, 'rejected', predLvl)}
                  className="px-3 py-1.5 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-semibold flex items-center gap-1"
                >
                  <XCircle className="h-3.5 w-3.5" /> Reject
                </button>
              </div>
            </div>
          );
        })}
      </div>
    );
  }

  if (section === 'resources') {
    return (
      <div className="space-y-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-xl font-bold text-slate-900">{t(language, 'resourceInventory')}</h2>
          <p className="text-xs text-slate-600">
            Available Quantity = Total Quantity - Allocated Quantity (enforced via PostgreSQL constraints).
          </p>
        </div>

        {actionFeedback && (
          <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm">
            {actionFeedback}
          </div>
        )}

        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
          <h3 className="font-bold text-sm text-slate-900">{t(language, 'suppliesNeeded')} vs Available Stock</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {(shortages?.items || []).map((s) => (
              <div
                key={s.category}
                className={`p-3 rounded-lg border text-xs ${
                  s.is_shortage ? 'bg-red-50 border-red-200' : 'bg-slate-50 border-slate-200'
                }`}
              >
                <div className="font-bold uppercase text-slate-900">{s.category.replace('_', ' ')}</div>
                <div className="mt-1">Demand: {s.total_demand}</div>
                <div>Available: {s.available_quantity}</div>
                {s.is_shortage && (
                  <div className="font-bold text-red-700 mt-1">Shortage: {s.shortage_quantity}</div>
                )}
              </div>
            ))}
          </div>
        </div>

        <form onSubmit={handleCreateResource} className="bg-white rounded-xl border border-slate-200 p-5 grid grid-cols-1 sm:grid-cols-5 gap-3 items-end">
          <div>
            <label className="block text-xs font-semibold mb-1">Category</label>
            <select
              value={newResCat}
              onChange={(e) => setNewResCat(e.target.value)}
              className="w-full px-2.5 py-2 rounded-lg border text-xs bg-white"
            >
              <option value="food_packets">Food Packets</option>
              <option value="drinking_water">Drinking Water</option>
              <option value="medical_kits">Medical Kits</option>
              <option value="ambulances">Ambulances</option>
              <option value="rescue_boats">Rescue Boats</option>
              <option value="rescue_personnel">Rescue Personnel</option>
              <option value="temporary_shelters">Temporary Shelters</option>
              <option value="emergency_vehicles">Emergency Vehicles</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Quantity</label>
            <input
              type="number"
              min={1}
              value={newResQty}
              onChange={(e) => setNewResQty(Number(e.target.value))}
              className="w-full px-2.5 py-2 rounded-lg border text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Unit</label>
            <input
              type="text"
              value={newResUnit}
              onChange={(e) => setNewResUnit(e.target.value)}
              className="w-full px-2.5 py-2 rounded-lg border text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">Storage Location</label>
            <input
              type="text"
              value={newResLoc}
              onChange={(e) => setNewResLoc(e.target.value)}
              className="w-full px-2.5 py-2 rounded-lg border text-xs"
            />
          </div>
          <button
            type="submit"
            onClick={() => {
              if (!newResCenterId && centers[0]) setNewResCenterId(centers[0].id);
            }}
            className="px-4 py-2 rounded-lg bg-blue-700 text-white text-xs font-semibold"
          >
            Add Inventory
          </button>
        </form>

        <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-100 text-slate-700">
              <tr>
                <th className="p-3">Code</th>
                <th className="p-3">Category</th>
                <th className="p-3">Location</th>
                <th className="p-3 text-right">Total</th>
                <th className="p-3 text-right">Allocated</th>
                <th className="p-3 text-right">Available</th>
                <th className="p-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {resources.map((r) => (
                <tr key={r.id}>
                  <td className="p-3 font-mono font-semibold">{r.resource_code}</td>
                  <td className="p-3 capitalize">{r.category.replace('_', ' ')}</td>
                  <td className="p-3">{r.storage_location}</td>
                  <td className="p-3 text-right">{r.total_quantity}</td>
                  <td className="p-3 text-right">{r.allocated_quantity}</td>
                  <td className="p-3 text-right font-bold text-emerald-700">{r.available_quantity}</td>
                  <td className="p-3 uppercase font-semibold">{r.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  if (section === 'allocation') {
    const chartData = (optResult?.strategies || []).map((s) => ({
      name: s.label.split('.')[0],
      'Critical Coverage %': s.critical_area_coverage_pct,
      'Utilization %': s.resource_utilization_pct,
      'Priority Consistency %': Math.round(s.priority_consistency_score * 100),
    }));

    return (
      <div className="space-y-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900">{t(language, 'resourceAllocation')}</h2>
            <p className="text-xs text-slate-600">
              Compare all 4 mathematical strategies on identical database demand & supply constraints. Human approval required before stock changes.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => void handleRunOptimization(false)}
              className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <Sliders className="h-4 w-4" /> Compare 4 Strategies
            </button>
            <button
              type="button"
              onClick={() => void handleRunOptimization(true)}
              className="px-4 py-2 rounded-lg bg-blue-700 hover:bg-blue-800 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <ShieldCheck className="h-4 w-4" /> Generate Proposed Allocations
            </button>
          </div>
        </div>

        {actionFeedback && (
          <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm">
            {actionFeedback}
          </div>
        )}

        {optResult && (
          <>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3 overflow-x-auto">
                <h3 className="font-bold text-sm text-slate-900">Strategy Benchmark Comparison</h3>
                <table className="w-full text-xs">
                  <thead className="bg-slate-100">
                    <tr>
                      <th className="p-2 text-left">Strategy</th>
                      <th className="p-2 text-right">Critical Cov %</th>
                      <th className="p-2 text-right">Util %</th>
                      <th className="p-2 text-right">Unmet</th>
                      <th className="p-2 text-right">Consistency</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {optResult.strategies.map((s) => (
                      <tr key={s.strategy}>
                        <td className="p-2 font-semibold">{s.label}</td>
                        <td className="p-2 text-right">{s.critical_area_coverage_pct}%</td>
                        <td className="p-2 text-right">{s.resource_utilization_pct}%</td>
                        <td className="p-2 text-right">{s.unmet_demand_total}</td>
                        <td className="p-2 text-right font-bold">{s.priority_consistency_score}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="text-[11px] text-slate-600 pt-2">
                  <strong>Objective:</strong> {optResult.objective_description}
                </div>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 p-5">
                <h3 className="font-bold text-sm text-slate-900 mb-3">Visual Strategy Comparison</h3>
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" />
                      <XAxis dataKey="name" />
                      <YAxis domain={[0, 100]} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="Critical Coverage %" fill="#1d4ed8" />
                      <Bar dataKey="Utilization %" fill="#059669" />
                      <Bar dataKey="Priority Consistency %" fill="#d97706" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
              <h3 className="font-bold text-sm text-slate-900">{t(language, 'whyImportant')} — Priority Explanations</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {optResult.recommendations.map((rec) => (
                  <div key={rec.incident_id} className="p-4 rounded-lg border border-slate-200 space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-sm text-slate-900">
                        #{rec.priority_rank} • {rec.location_name}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-blue-100 text-blue-900 font-bold">
                        Score: {rec.priority_score}
                      </span>
                    </div>
                    <ul className="list-disc pl-4 text-slate-700 space-y-0.5">
                      {rec.why_prioritized.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                    <div className="pt-1 font-semibold text-emerald-800">
                      Recommended:{' '}
                      {rec.recommended_supplies
                        .map((s) => `${s.allocated_quantity} ${s.unit} ${s.category.replace('_', ' ')}`)
                        .join(', ') || 'No available stock'}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
          <h3 className="font-bold text-sm text-slate-900">Human Approval Queue (PostgreSQL Transactions)</h3>
          {allocations.length === 0 ? (
            <p className="text-xs text-slate-500">Click "Generate Proposed Allocations" above to populate proposals.</p>
          ) : (
            <div className="space-y-2">
              {allocations.map((a) => (
                <div key={a.id} className="p-3 rounded-lg border border-slate-200 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <div>
                    <div className="font-bold text-slate-900">
                      {a.explanation?.recommended_action || `Allocation ${a.allocated_quantity} units`}
                    </div>
                    <div className="text-slate-600">
                      Priority Rank #{a.priority_rank ?? '-'} • Score {a.priority_score} • Status:{' '}
                      <strong className="uppercase">{a.status}</strong>
                    </div>
                  </div>
                  {a.status === 'proposed' && (
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => void handleAllocationDecision(a.id, true)}
                        className="px-3 py-1.5 rounded-lg bg-emerald-700 text-white font-semibold"
                      >
                        Approve & Allocate
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleAllocationDecision(a.id, false)}
                        className="px-3 py-1.5 rounded-lg bg-red-600 text-white font-semibold"
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  if (section === 'facilities') {
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
          <h2 className="font-bold text-lg text-slate-900">Hospitals ({hospitals.length})</h2>
          {hospitals.map((h) => (
            <div key={h.id} className="p-3 rounded-lg border text-xs space-y-1">
              <div className="font-bold text-sm">{h.name}</div>
              <div className="text-slate-600">{h.address}</div>
              <div>
                Available Beds: <strong>{h.available_beds ?? t(language, 'unknown')}</strong> /{' '}
                {h.total_beds ?? t(language, 'unknown')} • Source: {h.source}
              </div>
            </div>
          ))}
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
          <h2 className="font-bold text-lg text-slate-900">Relief Shelters ({shelters.length})</h2>
          {shelters.map((s) => (
            <div key={s.id} className="p-3 rounded-lg border text-xs space-y-1">
              <div className="font-bold text-sm">{s.name}</div>
              <div className="text-slate-600">{s.location_name}</div>
              <div>
                Remaining Capacity: <strong>{s.remaining_capacity ?? t(language, 'unknown')}</strong> • Status:{' '}
                <strong className="uppercase">{s.verification_status}</strong>
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (section === 'duplicates') {
    return (
      <div className="space-y-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-xl font-bold text-slate-900">{t(language, 'duplicates')}</h2>
          <p className="text-xs text-slate-600">
            TF-IDF + Cosine Similarity + Geospatial Distance + Time Window. Records are never auto-deleted; admin approval is required to merge.
          </p>
        </div>
        {actionFeedback && (
          <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm">
            {actionFeedback}
          </div>
        )}
        {duplicates.length === 0 ? (
          <div className="bg-white rounded-xl border p-6 text-sm text-slate-500">{t(language, 'noRecords')}</div>
        ) : (
          duplicates.map((d) => (
            <div key={d.id} className="bg-white rounded-xl border border-slate-200 p-5 space-y-2 text-xs">
              <div className="flex flex-wrap justify-between gap-2">
                <div className="font-bold text-sm text-slate-900">
                  {d.source_code} ({d.source_title}) ↔ {d.target_code} ({d.target_title})
                </div>
                <span className="px-2.5 py-1 rounded bg-purple-100 text-purple-900 font-bold">
                  Overall Score: {Math.round(d.overall_score * 100)}%
                </span>
              </div>
              <div className="text-slate-700">
                Text Similarity: {(d.text_similarity * 100).toFixed(1)}% • Distance: {d.distance_km} km • Time Gap:{' '}
                {d.time_diff_minutes} min • Status: <strong className="uppercase">{d.review_status}</strong>
              </div>
              {d.review_status === 'pending_review' && (
                <button
                  type="button"
                  onClick={() => void handleMergeDuplicate(d.id)}
                  className="px-3 py-1.5 rounded-lg bg-purple-700 text-white font-semibold flex items-center gap-1.5"
                >
                  <GitMerge className="h-3.5 w-3.5" /> Approve & Merge Duplicate
                </button>
              )}
            </div>
          ))
        )}
      </div>
    );
  }

  if (section === 'feeds') {
    return (
      <div className="space-y-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5 flex items-center justify-between">
          <div>
            <h2 className="text-xl font-bold text-slate-900">{t(language, 'externalFeeds')}</h2>
            <p className="text-xs text-slate-600">Real verified USGS Earthquake & GDACS feeds with source tracking.</p>
          </div>
          <button
            type="button"
            onClick={() => void handleSyncFeeds()}
            className="px-3 py-2 rounded-lg bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Sync Now
          </button>
        </div>
        {actionFeedback && (
          <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm">
            {actionFeedback}
          </div>
        )}
        {feeds.map((f) => (
          <div key={f.source_key} className="bg-white rounded-xl border border-slate-200 p-5 space-y-2 text-xs">
            <div className="flex justify-between font-bold text-sm">
              <span>{f.name}</span>
              <span className="uppercase text-emerald-700">{f.status} ({f.record_count} events)</span>
            </div>
            <div className="text-slate-500">
              Attribution: {f.license_attribution} • Last fetched:{' '}
              {f.last_fetched_at ? new Date(f.last_fetched_at).toLocaleString() : 'Never'}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 pt-2">
              {f.events.slice(0, 6).map((ev, i) => (
                <div key={i} className="p-2 rounded bg-slate-50 border">
                  <strong>{String(ev.place || ev.name || ev.country || 'Event')}</strong>{' '}
                  {ev.magnitude ? `• M${ev.magnitude}` : ''} {ev.alertlevel ? `• Alert: ${ev.alertlevel}` : ''}
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    );
  }

  // Audit Logs
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
      <div>
        <h2 className="text-xl font-bold text-slate-900">{t(language, 'auditLogs')}</h2>
        <p className="text-xs text-slate-600">Append-only database audit trail (UPDATE/DELETE revoked at PostgreSQL role level).</p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="bg-slate-100">
            <tr>
              <th className="p-2.5">Timestamp</th>
              <th className="p-2.5">Actor</th>
              <th className="p-2.5">Role</th>
              <th className="p-2.5">Action</th>
              <th className="p-2.5">Entity</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {(auditData?.items || []).map((a) => (
              <tr key={a.id}>
                <td className="p-2.5">{new Date(a.created_at).toLocaleString()}</td>
                <td className="p-2.5">{a.actor_email || 'system'}</td>
                <td className="p-2.5 uppercase">{a.actor_role || '-'}</td>
                <td className="p-2.5 font-mono font-semibold">{a.action}</td>
                <td className="p-2.5">{a.entity_type}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
