import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertCircle,
  CheckCircle2,
  HelpCircle,
  MapPin,
  Phone,
  Sparkles,
  Upload,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { apiFetch } from '@/lib/api';
import { t } from '@/i18n/translations';
import { EmergencyMap } from '@/components/EmergencyMap';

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
  verification_status: string;
  verified_emergency_level: string | null;
  response_status: string;
  road_condition: string;
  is_simulated: boolean;
  submitted_at: string;
  latest_prediction?: {
    predicted_level: string;
    confidence: number;
    uncertainty_note: string;
  };
  reports?: { id: string; message: string; status_snapshot: string; created_at: string }[];
}

interface NLPPreview {
  extracted_entities: Record<string, unknown>;
  ambiguities: string[];
  clarification_questions: string[];
  confidence: number;
}

interface NearbyData {
  hospitals: {
    id: string;
    name: string;
    address: string;
    latitude: number;
    longitude: number;
    available_beds: number | null;
    total_beds: number | null;
    contact_phone: string | null;
    distance_km: number;
    is_simulated: boolean;
  }[];
  shelters: {
    id: string;
    name: string;
    location_name: string;
    latitude: number;
    longitude: number;
    capacity: number | null;
    remaining_capacity: number | null;
    accessibility_notes: string | null;
    verification_status: string;
    distance_km: number;
    is_simulated: boolean;
  }[];
}

export function CitizenPortal({ tab = 'report' }: { tab?: 'report' | 'reports' | 'help' }) {
  const { user, language, dataOrigin } = useAuth();

  // Guided Report Form State
  const [category, setCategory] = useState('flood');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [locationName, setLocationName] = useState('');
  const [lat, setLat] = useState(16.5062);
  const [lon, setLon] = useState(80.648);
  const [affectedPop, setAffectedPop] = useState(25);
  const [injuries, setInjuries] = useState('');
  const [needsMedical, setNeedsMedical] = useState(false);
  const [needsFood, setNeedsFood] = useState(true);
  const [needsShelter, setNeedsShelter] = useState(false);
  const [roadCondition, setRoadCondition] = useState('unknown');
  const [photo, setPhoto] = useState<File | null>(null);
  const [nlpPreview, setNlpPreview] = useState<NLPPreview | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitMsg, setSubmitMsg] = useState<string | null>(null);
  const [submitErr, setSubmitErr] = useState<string | null>(null);

  const { data: myReportsData, refetch: refetchReports } = useQuery({
    queryKey: ['my-reports'],
    queryFn: () => apiFetch<{ items: IncidentItem[] }>('/incidents?mine_only=true&page_size=50'),
    enabled: tab === 'reports' || tab === 'report',
  });

  const { data: nearbyData } = useQuery({
    queryKey: ['nearby-help', lat, lon, dataOrigin],
    queryFn: () =>
      apiFetch<NearbyData>(
        `/facilities/nearby?lat=${lat}&lon=${lon}&radius_km=100&data_origin=${user?.is_demo ? 'demo' : 'live'}`
      ),
    enabled: tab === 'help',
  });

  const handleAnalyzeNlp = async () => {
    if (description.trim().length < 10) return;
    try {
      const res = await apiFetch<NLPPreview>('/incidents/parse-nlp', {
        method: 'POST',
        body: JSON.stringify({ text: description }),
      });
      setNlpPreview(res);
      const ent = res.extracted_entities;
      if (typeof ent.disaster_category === 'string' && ent.disaster_category !== 'unknown') {
        setCategory(ent.disaster_category);
      }
      if (typeof ent.estimated_affected_population === 'number') {
        setAffectedPop(ent.estimated_affected_population);
      }
      if (typeof ent.needs_medical === 'boolean' && ent.needs_medical) setNeedsMedical(true);
      if (typeof ent.needs_food_water === 'boolean' && ent.needs_food_water) setNeedsFood(true);
      if (typeof ent.needs_shelter === 'boolean' && ent.needs_shelter) setNeedsShelter(true);
      if (typeof ent.road_condition === 'string' && ent.road_condition !== 'unknown') {
        setRoadCondition(ent.road_condition);
      }
    } catch {
      // ignore preview errors
    }
  };

  const handleUseMyLocation = () => {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition((pos) => {
      setLat(Number(pos.coords.latitude.toFixed(5)));
      setLon(Number(pos.coords.longitude.toFixed(5)));
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitErr(null);
    setSubmitMsg(null);
    try {
      const created = await apiFetch<IncidentItem>('/incidents', {
        method: 'POST',
        body: JSON.stringify({
          category,
          title,
          description,
          location_name: locationName,
          latitude: lat,
          longitude: lon,
          affected_population: Number(affectedPop) || 0,
          injuries_count: injuries === '' ? null : Number(injuries),
          needs_medical: needsMedical,
          needs_food_water: needsFood,
          needs_shelter: needsShelter,
          road_condition: roadCondition,
          data_origin: user?.is_demo ? 'demo' : 'live',
        }),
      });

      if (photo) {
        const fd = new FormData();
        fd.append('file', photo);
        await apiFetch(`/incidents/${created.id}/attachments`, { method: 'POST', body: fd });
      }

      setSubmitMsg(
        `Report ${created.incident_code} saved. Estimated Emergency Level: ${(
          created.latest_prediction?.predicted_level || 'pending'
        ).toUpperCase()}. An officer will review it shortly.`
      );
      setTitle('');
      setDescription('');
      setLocationName('');
      setInjuries('');
      setPhoto(null);
      setNlpPreview(null);
      void refetchReports();
    } catch (err) {
      setSubmitErr(err instanceof Error ? err.message : 'Failed to submit emergency report.');
    } finally {
      setSubmitting(false);
    }
  };

  if (tab === 'reports') {
    const items = myReportsData?.items || [];
    return (
      <div className="space-y-4">
        <div className="bg-white rounded-xl border border-slate-200 p-5">
          <h2 className="text-xl font-bold text-slate-900">{t(language, 'myReports')}</h2>
          <p className="text-sm text-slate-600 mt-1">
            Track the verification status and responder progress of every report you submitted.
          </p>
        </div>

        {items.length === 0 ? (
          <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-slate-500">
            {t(language, 'noRecords')}
          </div>
        ) : (
          <div className="space-y-4">
            {items.map((item) => (
              <div key={item.id} className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-xs font-mono font-bold text-blue-700 mr-2">
                      {item.incident_code}
                    </span>
                    {item.is_simulated && (
                      <span className="px-2 py-0.5 text-[11px] font-bold bg-amber-100 text-amber-900 rounded">
                        {t(language, 'simulatedBadge')}
                      </span>
                    )}
                    <h3 className="text-lg font-bold text-slate-900 mt-1">{item.title}</h3>
                    <div className="text-xs text-slate-600">
                      {item.location_name} • {new Date(item.submitted_at).toLocaleString()}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs font-semibold">
                    <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-800 uppercase">
                      Verification: {item.verification_status}
                    </span>
                    <span className="px-2.5 py-1 rounded-full bg-blue-100 text-blue-900 uppercase">
                      Response: {item.response_status.replace('_', ' ')}
                    </span>
                    <span className="px-2.5 py-1 rounded-full bg-red-100 text-red-900 uppercase">
                      {t(language, 'emergencyLevel')}:{' '}
                      {item.verified_emergency_level || item.latest_prediction?.predicted_level || 'Pending'}
                    </span>
                  </div>
                </div>
                <p className="text-sm text-slate-700">{item.description}</p>
                {item.reports && item.reports.length > 0 && (
                  <div className="bg-slate-50 rounded-lg p-3 space-y-1.5 border border-slate-200">
                    <div className="text-xs font-semibold text-slate-700">Activity Timeline</div>
                    {item.reports.map((r) => (
                      <div key={r.id} className="text-xs text-slate-600 flex justify-between gap-2">
                        <span>• {r.message}</span>
                        <span className="shrink-0 text-slate-400">
                          {new Date(r.created_at).toLocaleTimeString()}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  if (tab === 'help') {
    const hospitals = nearbyData?.hospitals || [];
    const shelters = nearbyData?.shelters || [];
    const markers = [
      ...hospitals.map((h) => ({
        id: h.id,
        lat: h.latitude,
        lon: h.longitude,
        title: h.name,
        subtitle: `Beds available: ${h.available_beds ?? t(language, 'unknown')} • ${h.distance_km} km away`,
        kind: 'hospital' as const,
        isSimulated: h.is_simulated,
      })),
      ...shelters.map((s) => ({
        id: s.id,
        lat: s.latitude,
        lon: s.longitude,
        title: s.name,
        subtitle: `Remaining space: ${s.remaining_capacity ?? t(language, 'unknown')} • ${s.distance_km} km away`,
        kind: 'shelter' as const,
        isSimulated: s.is_simulated,
      })),
    ];

    return (
      <div className="space-y-5">
        <div className="bg-white rounded-xl border border-slate-200 p-5 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900">{t(language, 'findNearbyHelp')}</h2>
            <p className="text-sm text-slate-600">
              Showing verified hospitals and relief shelters nearest to ({lat}, {lon}). Unknown capacities are marked honestly as Unknown.
            </p>
          </div>
          <button
            type="button"
            onClick={handleUseMyLocation}
            className="px-3 py-2 rounded-lg bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5"
          >
            <MapPin className="h-4 w-4" />
            <span>Use My Current Location</span>
          </button>
        </div>

        <EmergencyMap center={[lat, lon]} zoom={9} markers={markers} heightClass="h-80" />

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
            <h3 className="font-bold text-slate-900">Nearby Hospitals</h3>
            {hospitals.length === 0 ? (
              <p className="text-sm text-slate-500">{t(language, 'noRecords')}</p>
            ) : (
              hospitals.map((h) => (
                <div key={h.id} className="p-3 rounded-lg border border-slate-200 space-y-1">
                  <div className="font-semibold text-sm text-slate-900">{h.name}</div>
                  <div className="text-xs text-slate-600">{h.address}</div>
                  <div className="flex flex-wrap gap-3 text-xs font-medium pt-1">
                    <span className="text-blue-700">{h.distance_km} km away</span>
                    <span>
                      Available Beds:{' '}
                      <strong>{h.available_beds !== null ? h.available_beds : t(language, 'unknown')}</strong>
                    </span>
                    {h.contact_phone && (
                      <span className="flex items-center gap-1">
                        <Phone className="h-3 w-3" /> {h.contact_phone}
                      </span>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
            <h3 className="font-bold text-slate-900">Nearby Relief Shelters</h3>
            {shelters.length === 0 ? (
              <p className="text-sm text-slate-500">{t(language, 'noRecords')}</p>
            ) : (
              shelters.map((s) => (
                <div key={s.id} className="p-3 rounded-lg border border-slate-200 space-y-1">
                  <div className="font-semibold text-sm text-slate-900">{s.name}</div>
                  <div className="text-xs text-slate-600">{s.location_name}</div>
                  <div className="flex flex-wrap gap-3 text-xs font-medium pt-1">
                    <span className="text-emerald-700">{s.distance_km} km away</span>
                    <span>
                      Space Left:{' '}
                      <strong>
                        {s.remaining_capacity !== null ? s.remaining_capacity : t(language, 'unknown')}
                      </strong>
                    </span>
                    <span className="uppercase text-slate-500">{s.verification_status}</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    );
  }

  // Default: Guided Report an Emergency
  return (
    <div className="space-y-6">
      <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs text-blue-950">
        <div>
          <strong className="block text-sm mb-0.5">{t(language, 'whatAmISeeing')}</strong>
          A simple guided emergency reporting form connected directly to responders.
        </div>
        <div>
          <strong className="block text-sm mb-0.5">{t(language, 'whatCanIDo')}</strong>
          Describe what happened in plain words, tap the map location, and click Send.
        </div>
        <div>
          <strong className="block text-sm mb-0.5">{t(language, 'whatHappensNext')}</strong>
          AI extracts key needs, checks nearby duplicates, and alerts the emergency control room.
        </div>
      </div>

      <form onSubmit={handleSubmit} className="bg-white rounded-xl border border-slate-200 p-6 space-y-5 shadow-sm">
        <h2 className="text-xl font-bold text-slate-900">{t(language, 'reportEmergency')}</h2>

        {submitMsg && (
          <div role="status" className="p-4 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-950 text-sm flex items-start gap-2">
            <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-700" />
            <span>{submitMsg}</span>
          </div>
        )}
        {submitErr && (
          <div role="alert" className="p-4 rounded-lg bg-red-50 border border-red-200 text-red-900 text-sm flex items-start gap-2">
            <AlertCircle className="h-5 w-5 shrink-0" />
            <span>{submitErr}</span>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-semibold text-slate-800 mb-1">
              1. Type of Emergency
            </label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm bg-white"
            >
              <option value="flood">Flood (వరద)</option>
              <option value="earthquake">Earthquake (భూకంపం)</option>
              <option value="cyclone">Cyclone / Storm (తుఫాను)</option>
              <option value="landslide">Landslide (కొండచరియలు)</option>
              <option value="fire">Fire (అగ్నిప్రమాదం)</option>
              <option value="drought">Drought / Water Shortage</option>
              <option value="industrial_accident">Industrial / Gas Leak</option>
              <option value="other">Other Emergency</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-semibold text-slate-800 mb-1">
              2. Short Title
            </label>
            <input
              type="text"
              required
              minLength={4}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Water rising rapidly near River Colony"
              className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
            />
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="block text-sm font-semibold text-slate-800">
              3. Describe What Happened (Simple Words)
            </label>
            <button
              type="button"
              onClick={() => void handleAnalyzeNlp()}
              className="text-xs font-semibold text-blue-700 hover:underline flex items-center gap-1"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>{t(language, 'analyzeText')}</span>
            </button>
          </div>
          <textarea
            required
            minLength={10}
            rows={4}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Example: Our village is experiencing severe flooding. Around 120 people are trapped, two elderly people need medical help, and the main road is blocked."
            className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
          />
          {nlpPreview && (
            <div className="mt-2 p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1.5">
              <div className="font-semibold text-slate-800">
                AI Assistant Check (Confidence: {Math.round(nlpPreview.confidence * 100)}%)
              </div>
              {nlpPreview.clarification_questions.length > 0 && (
                <div className="text-amber-900 space-y-1">
                  <div className="font-semibold flex items-center gap-1">
                    <HelpCircle className="h-3.5 w-3.5" /> Clarification helpful if known:
                  </div>
                  {nlpPreview.clarification_questions.map((q, i) => (
                    <div key={i}>• {q}</div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label className="block text-sm font-semibold text-slate-800 mb-1">
              4. Village / Area Name
            </label>
            <input
              type="text"
              required
              value={locationName}
              onChange={(e) => setLocationName(e.target.value)}
              placeholder="e.g., Avanigadda Ward 4"
              className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-semibold text-slate-800 mb-1">
              5. {t(language, 'peopleNeedingHelp')} (Estimate)
            </label>
            <input
              type="number"
              min={0}
              value={affectedPop}
              onChange={(e) => setAffectedPop(Number(e.target.value))}
              className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-semibold text-slate-800 mb-1">
              Injuries (Leave blank if unknown)
            </label>
            <input
              type="number"
              min={0}
              value={injuries}
              onChange={(e) => setInjuries(e.target.value)}
              placeholder="Unknown"
              className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-semibold text-slate-800 mb-2">
              6. Immediate Needs
            </label>
            <div className="flex flex-wrap gap-3 text-sm">
              <label className="flex items-center gap-2 bg-slate-50 px-3 py-2 rounded-lg border">
                <input
                  type="checkbox"
                  checked={needsMedical}
                  onChange={(e) => setNeedsMedical(e.target.checked)}
                />
                <span>Medical Help</span>
              </label>
              <label className="flex items-center gap-2 bg-slate-50 px-3 py-2 rounded-lg border">
                <input
                  type="checkbox"
                  checked={needsFood}
                  onChange={(e) => setNeedsFood(e.target.checked)}
                />
                <span>Food & Water</span>
              </label>
              <label className="flex items-center gap-2 bg-slate-50 px-3 py-2 rounded-lg border">
                <input
                  type="checkbox"
                  checked={needsShelter}
                  onChange={(e) => setNeedsShelter(e.target.checked)}
                />
                <span>Safe Shelter</span>
              </label>
            </div>
          </div>

          <div>
            <label className="block text-sm font-semibold text-slate-800 mb-1">
              7. Road Access Status
            </label>
            <select
              value={roadCondition}
              onChange={(e) => setRoadCondition(e.target.value)}
              className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-sm bg-white"
            >
              <option value="unknown">Not Sure / Unknown</option>
              <option value="open">Road is Open</option>
              <option value="partially_blocked">Partially Blocked</option>
              <option value="blocked">Completely Blocked</option>
            </select>
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="text-sm font-semibold text-slate-800">
              8. Click Map to Pin Location ({lat}, {lon})
            </label>
            <button
              type="button"
              onClick={handleUseMyLocation}
              className="text-xs font-semibold text-blue-700 hover:underline flex items-center gap-1"
            >
              <MapPin className="h-3.5 w-3.5" /> Use GPS Location
            </button>
          </div>
          <EmergencyMap
            center={[lat, lon]}
            zoom={9}
            pickedPoint={[lat, lon]}
            onPickLocation={(newLat, newLon) => {
              setLat(newLat);
              setLon(newLon);
            }}
            heightClass="h-64"
          />
        </div>

        <div>
          <label className="block text-sm font-semibold text-slate-800 mb-1">
            9. Supporting Photo (Optional, JPEG/PNG/WEBP up to 5 MB)
          </label>
          <label className="flex items-center gap-2 px-4 py-2.5 rounded-lg border border-dashed border-slate-300 bg-slate-50 text-sm text-slate-700 cursor-pointer hover:bg-slate-100 w-fit">
            <Upload className="h-4 w-4" />
            <span>{photo ? photo.name : 'Choose a photo'}</span>
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => setPhoto(e.target.files?.[0] || null)}
            />
          </label>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="px-6 py-3 rounded-xl bg-red-600 hover:bg-red-700 text-white font-bold text-sm shadow disabled:opacity-60"
        >
          {submitting ? t(language, 'loading') : t(language, 'submitReport')}
        </button>
      </form>
    </div>
  );
}
