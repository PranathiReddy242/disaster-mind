import math
import re
from datetime import datetime
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from app.models.incident import Incident, IncidentRelationship


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 3)


def normalize_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def compute_pair_similarity(a: Incident, b: Incident) -> dict[str, Any]:
    text_a = normalize_text(f"{a.title} {a.description} {a.location_name}")
    text_b = normalize_text(f"{b.title} {b.description} {b.location_name}")

    if not text_a or not text_b:
        text_sim = 0.0
    else:
        vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        try:
            mat = vec.fit_transform([text_a, text_b])
            text_sim = float(cosine_similarity(mat[0:1], mat[1:2])[0][0])
        except ValueError:
            text_sim = 0.0

    dist_km = haversine_km(a.latitude, a.longitude, b.latitude, b.longitude)
    t1 = a.submitted_at if isinstance(a.submitted_at, datetime) else datetime.utcnow()
    t2 = b.submitted_at if isinstance(b.submitted_at, datetime) else datetime.utcnow()
    time_diff_min = round(abs((t1 - t2).total_seconds()) / 60.0, 2)
    cat_match = a.category == b.category

    # Geographic proximity decay (1.0 at 0 km, ~0.5 at 5 km, ~0 beyond 25 km)
    geo_score = max(0.0, 1.0 - (dist_km / 25.0))
    # Temporal proximity decay (1.0 within 0 min, decays over 72 hours)
    time_score = max(0.0, 1.0 - (time_diff_min / (72.0 * 60.0)))
    cat_score = 1.0 if cat_match else 0.0

    overall = round(
        0.45 * text_sim + 0.30 * geo_score + 0.15 * cat_score + 0.10 * time_score,
        4,
    )

    tokens_a = set(text_a.split())
    tokens_b = set(text_b.split())
    shared_terms = sorted((tokens_a & tokens_b) - {"the", "and", "is", "in", "at", "are", "of", "to"})[:10]

    return {
        "text_similarity": round(text_sim, 4),
        "distance_km": dist_km,
        "time_diff_minutes": time_diff_min,
        "category_match": cat_match,
        "overall_score": overall,
        "matching_signals": {
            "shared_terms": shared_terms,
            "same_category": cat_match,
            "within_10km": dist_km <= 10.0,
            "within_24h": time_diff_min <= 1440.0,
        },
    }


def detect_duplicates_for_incident(
    db: Session,
    incident: Incident,
    threshold: float = 0.42,
) -> list[IncidentRelationship]:
    """Compare a newly submitted incident against active incidents of the same data_origin."""
    candidates = (
        db.query(Incident)
        .filter(
            Incident.id != incident.id,
            Incident.data_origin == incident.data_origin,
            Incident.verification_status != "merged",
            Incident.verification_status != "rejected",
        )
        .all()
    )

    created: list[IncidentRelationship] = []
    for other in candidates:
        metrics = compute_pair_similarity(incident, other)
        if metrics["overall_score"] >= threshold or (
            metrics["category_match"] and metrics["distance_km"] <= 3.0 and metrics["time_diff_minutes"] <= 360
        ):
            src_id, tgt_id = (
                (incident.id, other.id)
                if str(incident.id) < str(other.id)
                else (other.id, incident.id)
            )
            existing = (
                db.query(IncidentRelationship)
                .filter(
                    IncidentRelationship.source_incident_id == src_id,
                    IncidentRelationship.target_incident_id == tgt_id,
                )
                .first()
            )
            if existing:
                continue
            rel = IncidentRelationship(
                source_incident_id=src_id,
                target_incident_id=tgt_id,
                text_similarity=metrics["text_similarity"],
                distance_km=metrics["distance_km"],
                time_diff_minutes=metrics["time_diff_minutes"],
                category_match=metrics["category_match"],
                overall_score=metrics["overall_score"],
                matching_signals=metrics["matching_signals"],
                review_status="pending_review",
            )
            db.add(rel)
            db.flush()
            created.append(rel)
    return created
