"""
Repeatable, non-destructive demo environment seeder for Disaster Mind.

Creates:
- Demo Admin, Demo Responder, and Demo Citizen accounts (real authenticated profiles)
- Active ML ModelVersion record from ml/artifacts/severity_eval_v1.json
- Clearly marked SIMULATED demonstration dataset (data_origin='demo', is_simulated=True)
- Never overwrites or modifies live user-submitted records (data_origin='live')
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.core.config import get_settings
from app.core.database import SessionLocal, set_rls_context
from app.core.security import hash_password
from app.models.facility import Hospital, Shelter
from app.models.incident import (
    Incident,
    IncidentExtraction,
    IncidentPrediction,
    IncidentReport,
    ModelVersion,
)
from app.models.resource import Resource, ResourceCenter
from app.models.user import Profile
from app.services.duplicate_detection import detect_duplicates_for_incident
from app.services.external_feeds import sync_gdacs_alerts, sync_usgs_earthquakes
from app.services.ml_severity import predict_incident_severity
from app.services.nlp_engine import parse_emergency_text


def upsert_demo_user(db, *, email: str, password: str, full_name: str, role: str, zone: str | None = None) -> Profile:
    user = db.query(Profile).filter(Profile.email == email).first()
    if user:
        user.password_hash = hash_password(password)
        user.role = role
        user.is_demo = True
        user.is_active = True
        if zone:
            user.assigned_zone = zone
        return user
    user = Profile(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        role=role,
        assigned_zone=zone,
        preferred_language="en",
        is_demo=True,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def seed() -> None:
    settings = get_settings()
    db = SessionLocal()
    try:
        set_rls_context(db, None, "system_auth")

        # 1. Demo accounts
        admin = upsert_demo_user(
            db,
            email=settings.DEMO_ADMIN_EMAIL,
            password=settings.DEMO_ADMIN_PASSWORD,
            full_name="Demo Emergency Coordinator",
            role="admin",
        )
        responder = upsert_demo_user(
            db,
            email=settings.DEMO_RESPONDER_EMAIL,
            password=settings.DEMO_RESPONDER_PASSWORD,
            full_name="Demo Field Rescue Lead",
            role="responder",
            zone="Coastal Krishna-Godavari Sector",
        )
        citizen = upsert_demo_user(
            db,
            email=settings.DEMO_CITIZEN_EMAIL,
            password=settings.DEMO_CITIZEN_PASSWORD,
            full_name="Demo Citizen Reporter",
            role="citizen",
        )

        # 2. Register active ML ModelVersion
        eval_path = ROOT_DIR / "ml" / "artifacts" / "severity_eval_v1.json"
        if eval_path.exists():
            ev = json.loads(eval_path.read_text(encoding="utf-8"))
            mv = (
                db.query(ModelVersion)
                .filter(ModelVersion.model_name == ev["model_name"], ModelVersion.version == ev["version"])
                .first()
            )
            if not mv:
                mv = ModelVersion(
                    model_name=ev["model_name"],
                    version=ev["version"],
                    algorithm=ev["algorithm"],
                    is_synthetic=ev["is_synthetic"],
                    training_samples=ev["training_samples"],
                    metrics=ev["metrics"],
                    confusion_matrix=ev["confusion_matrix"],
                    class_labels=ev["class_labels"],
                    limitations=ev["limitations"],
                    artifact_path=ev["artifact_path"],
                    is_active=True,
                )
                db.add(mv)
                db.flush()
        else:
            mv = None

        # 3. Demo Resource Centers & Inventory (only if demo centers don't exist yet)
        if db.query(ResourceCenter).filter(ResourceCenter.data_origin == "demo").count() == 0:
            c1 = ResourceCenter(
                name="[DEMO] Vijayawada Central Relief Depot",
                address="MG Road Logistics Hub, Vijayawada (Simulated)",
                latitude=16.5062,
                longitude=80.6480,
                contact_phone="+91-000-111-2201",
                data_origin="demo",
                is_simulated=True,
            )
            c2 = ResourceCenter(
                name="[DEMO] Guntur Regional Supply Station",
                address="Collectorate Annex, Guntur (Simulated)",
                latitude=16.3067,
                longitude=80.4365,
                contact_phone="+91-000-111-2202",
                data_origin="demo",
                is_simulated=True,
            )
            db.add_all([c1, c2])
            db.flush()

            demo_stock = [
                ("DEMO-FOOD-01", c1.id, "food_packets", "packets", 600, "Vijayawada Central Depot"),
                ("DEMO-WATER-01", c1.id, "drinking_water", "liters/bottles", 750, "Vijayawada Central Depot"),
                ("DEMO-MED-01", c1.id, "medical_kits", "kits", 90, "Vijayawada Central Depot"),
                ("DEMO-AMB-01", c1.id, "ambulances", "vehicles", 8, "Vijayawada Central Depot"),
                ("DEMO-BOAT-01", c1.id, "rescue_boats", "boats", 10, "Vijayawada Riverfront Yard"),
                ("DEMO-TEAM-01", c1.id, "rescue_personnel", "responders", 45, "Vijayawada Central Depot"),
                ("DEMO-SHELT-01", c2.id, "temporary_shelters", "tents", 30, "Guntur Regional Station"),
                ("DEMO-VEH-01", c2.id, "emergency_vehicles", "trucks", 12, "Guntur Regional Station"),
                ("DEMO-FOOD-02", c2.id, "food_packets", "packets", 350, "Guntur Regional Station"),
                ("DEMO-WATER-02", c2.id, "drinking_water", "liters/bottles", 400, "Guntur Regional Station"),
            ]
            for code, cid, cat, unit, qty, loc in demo_stock:
                db.add(
                    Resource(
                        resource_code=code,
                        center_id=cid,
                        category=cat,
                        unit=unit,
                        total_quantity=qty,
                        allocated_quantity=0,
                        storage_location=loc,
                        status="available",
                        data_origin="demo",
                        is_simulated=True,
                    )
                )

        # 4. Demo Hospitals & Shelters (including transparent Unknown fields)
        if db.query(Hospital).filter(Hospital.data_origin == "demo").count() == 0:
            db.add_all(
                [
                    Hospital(
                        name="[DEMO] Vijayawada General Emergency Hospital",
                        address="Hanumanpet, Vijayawada (Simulated)",
                        latitude=16.5125,
                        longitude=80.6305,
                        emergency_services=["Trauma", "ICU", "Oxygen", "Pediatrics"],
                        total_beds=180,
                        available_beds=42,
                        contact_phone="+91-000-222-3301",
                        source="Simulated Demo Dataset",
                        last_verified_at=datetime.now(timezone.utc),
                        data_origin="demo",
                        is_simulated=True,
                    ),
                    Hospital(
                        name="[DEMO] Mangalagiri Community Care Center",
                        address="NH-16 Corridor, Mangalagiri (Simulated)",
                        latitude=16.4307,
                        longitude=80.5525,
                        emergency_services=["First Aid", "Maternity", "General Emergency"],
                        total_beds=None,  # Explicitly Unknown
                        available_beds=None,  # Explicitly Unknown
                        contact_phone="+91-000-222-3302",
                        source="Simulated Demo Dataset (Capacity Unreported)",
                        last_verified_at=None,
                        data_origin="demo",
                        is_simulated=True,
                    ),
                ]
            )

        if db.query(Shelter).filter(Shelter.data_origin == "demo").count() == 0:
            db.add_all(
                [
                    Shelter(
                        name="[DEMO] ZP High School Relief Camp",
                        location_name="Avanigadda Road, Krishna District (Simulated)",
                        latitude=16.2280,
                        longitude=80.9180,
                        capacity=300,
                        occupancy=115,
                        facilities=["Drinking Water", "Backup Power", "Medical Desk", "Wheelchair Ramp"],
                        accessibility_notes="Ground floor accessible; main highway open from south.",
                        verification_status="verified",
                        source="Simulated Demo Dataset",
                        last_verified_at=datetime.now(timezone.utc),
                        data_origin="demo",
                        is_simulated=True,
                    ),
                    Shelter(
                        name="[DEMO] Tenali Municipal Community Hall",
                        location_name="Morrispet, Tenali (Simulated)",
                        latitude=16.2428,
                        longitude=80.6400,
                        capacity=None,
                        occupancy=None,
                        facilities=["Clean Water", "Sanitation"],
                        accessibility_notes="Capacity awaiting field verification.",
                        verification_status="unverified",
                        source="Simulated Demo Dataset",
                        last_verified_at=None,
                        data_origin="demo",
                        is_simulated=True,
                    ),
                ]
            )

        # 5. Demo Incidents (if none exist)
        if db.query(Incident).filter(Incident.data_origin == "demo").count() == 0:
            now = datetime.now(timezone.utc)
            demo_incidents_spec = [
                {
                    "code": "DM-DEMO-1001",
                    "category": "flood",
                    "title": "[DEMO] Severe Flood in Lankapalli Village",
                    "description": "Our village is experiencing severe flooding. Around 180 people are trapped, 6 elderly people and infants need medical help, food and drinking water are running out, and the main road is blocked.",
                    "location_name": "Lankapalli, Krishna Delta (Simulated)",
                    "lat": 16.2560,
                    "lon": 80.8910,
                    "pop": 180,
                    "injuries": 6,
                    "missing": 2,
                    "vuln": ["elderly", "infants"],
                    "med": True,
                    "food": True,
                    "shelter": True,
                    "road": "blocked",
                    "ver_status": "verified",
                    "ver_level": "critical",
                    "resp_status": "assigned",
                    "responder": responder.id,
                    "offset_min": 95,
                },
                {
                    "code": "DM-DEMO-1002",
                    "category": "flood",
                    "title": "[DEMO] Flooding Near Lankapalli Bridge",
                    "description": "Severe flooding near Lankapalli village bridge, about 160 villagers stranded needing drinking water and boats, main road blocked.",
                    "location_name": "Lankapalli Bridge East (Simulated)",
                    "lat": 16.2590,
                    "lon": 80.8945,
                    "pop": 160,
                    "injuries": 4,
                    "missing": None,
                    "vuln": ["elderly"],
                    "med": True,
                    "food": True,
                    "shelter": True,
                    "road": "blocked",
                    "ver_status": "pending",
                    "ver_level": None,
                    "resp_status": "reported",
                    "responder": None,
                    "offset_min": 65,
                },
                {
                    "code": "DM-DEMO-1003",
                    "category": "cyclone",
                    "title": "[DEMO] Roof Damage & Power Outage in Machilipatnam Coast",
                    "description": "High cyclone winds damaged 45 houses near Machilipatnam port. Around 140 residents need temporary shelter and food packets; road is partially blocked by fallen trees.",
                    "location_name": "Machilipatnam Coastal Ward (Simulated)",
                    "lat": 16.1875,
                    "lon": 81.1389,
                    "pop": 140,
                    "injuries": 3,
                    "missing": 0,
                    "vuln": ["children", "elderly"],
                    "med": True,
                    "food": True,
                    "shelter": True,
                    "road": "partially_blocked",
                    "ver_status": "verified",
                    "ver_level": "high",
                    "resp_status": "in_progress",
                    "responder": responder.id,
                    "offset_min": 45,
                },
                {
                    "code": "DM-DEMO-1004",
                    "category": "fire",
                    "title": "[DEMO] Warehouse Fire at Autonagar Industrial Estate",
                    "description": "Chemical packaging warehouse fire with thick smoke. Around 35 workers evacuated, 5 injured need ambulance transport, approach road is open.",
                    "location_name": "Autonagar, Vijayawada (Simulated)",
                    "lat": 16.4982,
                    "lon": 80.6762,
                    "pop": 35,
                    "injuries": 5,
                    "missing": 0,
                    "vuln": [],
                    "med": True,
                    "food": False,
                    "shelter": False,
                    "road": "open",
                    "ver_status": "verified",
                    "ver_level": "moderate",
                    "resp_status": "en_route",
                    "responder": responder.id,
                    "offset_min": 20,
                },
            ]

            created_incidents = []
            for spec in demo_incidents_spec:
                inc = Incident(
                    incident_code=spec["code"],
                    reported_by=citizen.id,
                    verified_by=admin.id if spec["ver_status"] == "verified" else None,
                    assigned_responder_id=spec["responder"],
                    category=spec["category"],
                    title=spec["title"],
                    description=spec["description"],
                    location_name=spec["location_name"],
                    latitude=spec["lat"],
                    longitude=spec["lon"],
                    affected_population=spec["pop"],
                    injuries_count=spec["injuries"],
                    missing_count=spec["missing"],
                    vulnerable_groups=spec["vuln"],
                    needs_medical=spec["med"],
                    needs_food_water=spec["food"],
                    needs_shelter=spec["shelter"],
                    road_condition=spec["road"],
                    verification_status=spec["ver_status"],
                    verified_at=now if spec["ver_status"] == "verified" else None,
                    verified_emergency_level=spec["ver_level"],
                    response_status=spec["resp_status"],
                    data_origin="demo",
                    is_simulated=True,
                    submitted_at=now - timedelta(minutes=spec["offset_min"]),
                )
                db.add(inc)
                db.flush()

                nlp = parse_emergency_text(inc.description)
                ext = IncidentExtraction(
                    incident_id=inc.id,
                    raw_text=inc.description,
                    extracted_entities=nlp["extracted_entities"],
                    ambiguities=nlp["ambiguities"],
                    clarification_questions=nlp["clarification_questions"],
                    confidence=nlp["confidence"],
                    extraction_method=nlp["extraction_method"],
                )
                db.add(ext)
                db.flush()

                pred_res = predict_incident_severity(inc, ext)
                db.add(
                    IncidentPrediction(
                        incident_id=inc.id,
                        model_version_id=mv.id if mv else None,
                        predicted_level=pred_res["predicted_level"],
                        confidence=pred_res["confidence"],
                        uncertainty_note=pred_res["uncertainty_note"],
                        probabilities=pred_res["probabilities"],
                        contributing_factors=pred_res["contributing_factors"],
                        prediction_method=pred_res["prediction_method"],
                        is_synthetic_model=pred_res["is_synthetic_model"],
                    )
                )
                db.add(
                    IncidentReport(
                        incident_id=inc.id,
                        author_id=citizen.id,
                        report_type="citizen_submission",
                        status_snapshot=inc.response_status,
                        message=f"Simulated demo report seeded for {inc.location_name}.",
                    )
                )
                created_incidents.append(inc)

            for inc in created_incidents:
                detect_duplicates_for_incident(db, inc)

        # 6. Sync live USGS & GDACS external feeds cleanly
        sync_usgs_earthquakes(db)
        sync_gdacs_alerts(db)

        db.commit()
        print("Demo environment seeded successfully (non-destructive).")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
