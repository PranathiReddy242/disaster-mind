from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.system import ExternalDataSource


def sync_usgs_earthquakes(db: Session) -> ExternalDataSource:
    settings = get_settings()
    source = (
        db.query(ExternalDataSource)
        .filter(ExternalDataSource.source_key == "usgs_earthquakes")
        .first()
    )
    if not source:
        source = ExternalDataSource(
            source_key="usgs_earthquakes",
            name="USGS Earthquake Hazards Program (Past 24h GeoJSON)",
            endpoint_url=settings.USGS_EARTHQUAKE_FEED_URL,
            license_attribution="Public Domain — U.S. Geological Survey (USGS)",
            status="healthy",
            cached_payload={},
            record_count=0,
        )
        db.add(source)

    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                settings.USGS_EARTHQUAKE_FEED_URL,
                headers={"User-Agent": settings.NOMINATIM_USER_AGENT},
            )
        resp.raise_for_status()
        data = resp.json()
        features = data.get("features", [])[:25]
        normalized = []
        for f in features:
            props = f.get("properties", {})
            coords = (f.get("geometry") or {}).get("coordinates") or [0, 0, 0]
            normalized.append(
                {
                    "id": f.get("id"),
                    "place": props.get("place"),
                    "magnitude": props.get("mag"),
                    "time_ms": props.get("time"),
                    "alert": props.get("alert"),
                    "url": props.get("url"),
                    "longitude": coords[0],
                    "latitude": coords[1],
                    "depth_km": coords[2],
                }
            )
        source.status = "healthy"
        source.last_fetched_at = datetime.now(timezone.utc)
        source.last_error = None
        source.cached_payload = {"events": normalized}
        source.record_count = len(normalized)
    except Exception as exc:
        source.status = "degraded" if source.cached_payload else "unavailable"
        source.last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
    return source


def sync_gdacs_alerts(db: Session) -> ExternalDataSource:
    settings = get_settings()
    source = (
        db.query(ExternalDataSource)
        .filter(ExternalDataSource.source_key == "gdacs_alerts")
        .first()
    )
    if not source:
        source = ExternalDataSource(
            source_key="gdacs_alerts",
            name="GDACS Global Disaster Alert and Coordination System",
            endpoint_url=settings.GDACS_API_URL,
            license_attribution="European Commission / UN OCHA GDACS Open Feed",
            status="healthy",
            cached_payload={},
            record_count=0,
        )
        db.add(source)

    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                f"{settings.GDACS_API_URL}?eventlist=EQ,FL,TC&limit=10",
                headers={"User-Agent": settings.NOMINATIM_USER_AGENT},
            )
        resp.raise_for_status()
        data = resp.json()
        features = data.get("features", [])[:15]
        normalized: list[dict[str, Any]] = []
        for f in features:
            props = f.get("properties", {})
            coords = (f.get("geometry") or {}).get("coordinates") or [0, 0]
            lon, lat = (coords[0], coords[1]) if isinstance(coords[0], (int, float)) else (0.0, 0.0)
            normalized.append(
                {
                    "eventid": props.get("eventid"),
                    "eventtype": props.get("eventtype"),
                    "name": props.get("name") or props.get("htmldescription"),
                    "country": props.get("country"),
                    "alertlevel": props.get("alertlevel"),
                    "fromdate": props.get("fromdate"),
                    "url": (props.get("url") or {}).get("report") if isinstance(props.get("url"), dict) else props.get("url"),
                    "longitude": lon,
                    "latitude": lat,
                }
            )
        source.status = "healthy"
        source.last_fetched_at = datetime.now(timezone.utc)
        source.last_error = None
        source.cached_payload = {"events": normalized}
        source.record_count = len(normalized)
    except Exception as exc:
        source.status = "degraded" if source.cached_payload else "unavailable"
        source.last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
    return source
