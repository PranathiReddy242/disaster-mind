from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.facility import EmergencyRoute, Hospital, Shelter
from app.models.incident import Incident
from app.models.resource import ResourceCenter
from app.services.duplicate_detection import haversine_km


def find_nearby_facilities(
    db: Session,
    *,
    latitude: float,
    longitude: float,
    radius_km: float = 50.0,
    data_origin: str | None = None,
) -> dict[str, list[dict[str, Any]]]:
    h_query = db.query(Hospital)
    s_query = db.query(Shelter)
    if data_origin:
        h_query = h_query.filter(Hospital.data_origin == data_origin)
        s_query = s_query.filter(Shelter.data_origin == data_origin)

    hospitals = []
    for h in h_query.all():
        d = haversine_km(latitude, longitude, h.latitude, h.longitude)
        if d <= radius_km:
            hospitals.append(
                {
                    "id": h.id,
                    "name": h.name,
                    "address": h.address,
                    "latitude": h.latitude,
                    "longitude": h.longitude,
                    "emergency_services": h.emergency_services,
                    "total_beds": h.total_beds,
                    "available_beds": h.available_beds,
                    "contact_phone": h.contact_phone,
                    "source": h.source,
                    "last_verified_at": h.last_verified_at,
                    "data_origin": h.data_origin,
                    "is_simulated": h.is_simulated,
                    "distance_km": d,
                }
            )
    hospitals.sort(key=lambda x: x["distance_km"])

    shelters = []
    for s in s_query.all():
        d = haversine_km(latitude, longitude, s.latitude, s.longitude)
        if d <= radius_km:
            shelters.append(
                {
                    "id": s.id,
                    "name": s.name,
                    "location_name": s.location_name,
                    "latitude": s.latitude,
                    "longitude": s.longitude,
                    "capacity": s.capacity,
                    "occupancy": s.occupancy,
                    "remaining_capacity": s.remaining_capacity,
                    "facilities": s.facilities,
                    "accessibility_notes": s.accessibility_notes,
                    "verification_status": s.verification_status,
                    "source": s.source,
                    "last_verified_at": s.last_verified_at,
                    "data_origin": s.data_origin,
                    "is_simulated": s.is_simulated,
                    "distance_km": d,
                }
            )
    shelters.sort(key=lambda x: x["distance_km"])

    return {"hospitals": hospitals[:20], "shelters": shelters[:20]}


def calculate_and_store_route(
    db: Session,
    *,
    incident: Incident,
    origin_type: str = "resource_center",
) -> EmergencyRoute:
    settings = get_settings()

    # Select nearest origin matching incident data_origin
    origin_obj: Any = None
    if origin_type == "hospital":
        candidates = db.query(Hospital).filter(Hospital.data_origin == incident.data_origin).all()
        if not candidates:
            candidates = db.query(Hospital).all()
    else:
        candidates = (
            db.query(ResourceCenter)
            .filter(ResourceCenter.data_origin == incident.data_origin)
            .all()
        )
        if not candidates:
            candidates = db.query(ResourceCenter).all()

    if candidates:
        origin_obj = min(
            candidates,
            key=lambda c: haversine_km(c.latitude, c.longitude, incident.latitude, incident.longitude),
        )
        origin_lat, origin_lon = origin_obj.latitude, origin_obj.longitude
        origin_name = origin_obj.name
        origin_id = origin_obj.id
    else:
        # Fallback regional hub if no facility exists yet
        origin_lat, origin_lon = incident.latitude + 0.05, incident.longitude + 0.05
        origin_name = "Regional Dispatch Reference Point"
        origin_id = None

    accessibility = "accessible"
    if incident.road_condition == "blocked":
        accessibility = "blocked"
    elif incident.road_condition == "partially_blocked":
        accessibility = "restricted"
    elif incident.road_condition == "unknown":
        accessibility = "unknown"

    route_source = "haversine_fallback"
    distance_km = round(
        haversine_km(origin_lat, origin_lon, incident.latitude, incident.longitude) * 1.25, 2
    )
    duration_minutes = round((distance_km / 35.0) * 60.0, 1)
    geometry_geojson: dict[str, Any] = {
        "type": "LineString",
        "coordinates": [[origin_lon, origin_lat], [incident.longitude, incident.latitude]],
    }
    notes = "Straight-line road-adjusted estimate (1.25x Haversine)."

    osrm_url = (
        f"{settings.OSRM_BASE_URL}/route/v1/driving/"
        f"{origin_lon},{origin_lat};{incident.longitude},{incident.latitude}"
        "?overview=full&geometries=geojson"
    )
    try:
        with httpx.Client(timeout=6.0) as client:
            resp = client.get(osrm_url, headers={"User-Agent": settings.NOMINATIM_USER_AGENT})
        if resp.status_code == 200:
            data = resp.json()
            if data.get("routes"):
                best = data["routes"][0]
                distance_km = round(best["distance"] / 1000.0, 2)
                duration_minutes = round(best["duration"] / 60.0, 1)
                geometry_geojson = best["geometry"]
                route_source = "osrm"
                notes = (
                    "OSRM OpenStreetMap road route calculated. "
                    + (
                        "WARNING: Incident reports blocked local road access; final mile may require boats/foot team."
                        if accessibility == "blocked"
                        else ""
                    )
                ).strip()
    except Exception as exc:
        notes = f"OSRM routing service unavailable ({type(exc).__name__}); using Haversine fallback estimate."

    route = EmergencyRoute(
        incident_id=incident.id,
        origin_type=origin_type,
        origin_id=origin_id,
        origin_name=origin_name,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        dest_lat=incident.latitude,
        dest_lon=incident.longitude,
        distance_km=distance_km,
        duration_minutes=duration_minutes,
        accessibility_status=accessibility,
        route_source=route_source,
        geometry_geojson=geometry_geojson,
        notes=notes,
        computed_at=datetime.now(timezone.utc),
    )
    db.add(route)
    return route
