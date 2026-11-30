import sys
import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings
from app.core.database import prepare_engine_args
from app.main import app

client = TestClient(app)
settings = get_settings()
PREFIX = settings.API_V1_PREFIX


def _cleanup_test_records(email: str, incident_id: str | None) -> None:
    raw_url = settings.MIGRATION_DATABASE_URL or settings.DATABASE_URL
    url, connect_args = prepare_engine_args(raw_url)
    eng = create_engine(url, connect_args=connect_args)
    with eng.begin() as conn:
        if incident_id:
            conn.execute(text("DELETE FROM resource_allocations WHERE incident_id = :iid"), {"iid": incident_id})
            conn.execute(text("DELETE FROM incidents WHERE id = :iid"), {"iid": incident_id})
        conn.execute(text("DELETE FROM profiles WHERE email = :em"), {"em": email})
    eng.dispose()


def test_full_18_step_acceptance_and_rbac_workflow():
    unique_email = f"citizen.{uuid.uuid4().hex[:8]}@example.com"
    inc_id: str | None = None
    try:
        # 1. Health & readiness check against Neon PostgreSQL
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200

        # 2. Citizen registers & logs in
        reg = client.post(
            f"{PREFIX}/auth/register",
            json={
                "email": unique_email,
                "password": "CitizenPass#2026",
                "full_name": "Acceptance Test Citizen",
                "preferred_language": "en",
            },
        )
        assert reg.status_code == 201, reg.text
        citizen_token = reg.json()["access_token"]
        assert reg.json()["user"]["role"] == "citizen"
        citizen_hdr = {"Authorization": f"Bearer {citizen_token}"}

        # 3. Citizen reports a flood -> stored in PostgreSQL + NLP + ML + duplicate check
        report_resp = client.post(
            f"{PREFIX}/incidents",
            headers=citizen_hdr,
            json={
                "category": "flood",
                "title": "Acceptance Test Flood in Pamarru",
                "description": (
                    "Our village is experiencing severe flooding. Around 120 people are trapped, "
                    "two elderly people need medical help, and the main road is blocked."
                ),
                "location_name": "Pamarru, Krishna District",
                "latitude": 16.322,
                "longitude": 80.961,
                "affected_population": 120,
                "injuries_count": 2,
                "needs_medical": True,
                "needs_food_water": True,
                "needs_shelter": True,
                "road_condition": "blocked",
                "data_origin": "live",
            },
        )
        assert report_resp.status_code == 201, report_resp.text
        inc = report_resp.json()
        inc_id = inc["id"]
        assert inc["latest_extraction"]["extracted_entities"]["disaster_category"] == "flood"
        assert inc["latest_prediction"]["predicted_level"] in ("high", "critical")

        # 4. RBAC Enforcement: Citizen cannot verify incidents or access audit logs
        assert (
            client.post(
                f"{PREFIX}/incidents/{inc_id}/verify",
                headers=citizen_hdr,
                json={"verification_status": "verified"},
            ).status_code
            == 403
        )
        assert client.get(f"{PREFIX}/audit-logs", headers=citizen_hdr).status_code == 403

        # 5. Admin logs in using real demo admin account
        admin_login = client.post(
            f"{PREFIX}/auth/login",
            json={"email": settings.DEMO_ADMIN_EMAIL, "password": settings.DEMO_ADMIN_PASSWORD},
        )
        assert admin_login.status_code == 200
        admin_hdr = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

        users = client.get(f"{PREFIX}/auth/users?role=responder", headers=admin_hdr).json()
        responder_id = users[0]["id"]

        # 6. Admin verifies the incident & assigns responder
        ver = client.post(
            f"{PREFIX}/incidents/{inc_id}/verify",
            headers=admin_hdr,
            json={
                "verification_status": "verified",
                "verified_emergency_level": "critical",
                "verification_notes": "Verified for acceptance suite.",
                "assigned_responder_id": responder_id,
            },
        )
        assert ver.status_code == 200
        assert ver.json()["verification_status"] == "verified"
        assert ver.json()["response_status"] == "assigned"

        # 7. Nearby facilities & route check
        nearby = client.get(
            f"{PREFIX}/facilities/nearby?lat=16.322&lon=80.961&radius_km=100",
            headers=admin_hdr,
        )
        assert nearby.status_code == 200
        route = client.post(f"{PREFIX}/facilities/routes/{inc_id}", headers=admin_hdr)
        assert route.status_code == 200
        assert route.json()["distance_km"] > 0

        # 8. Demo optimization comparison & atomic inventory approval
        opt = client.post(
            f"{PREFIX}/intelligence/optimize",
            headers=admin_hdr,
            json={"data_origin": "demo", "save_proposals": True},
        )
        assert opt.status_code == 200
        opt_data = opt.json()
        assert len(opt_data["strategies"]) == 4
        saved_ids = opt_data["saved_allocation_ids"]
        assert len(saved_ids) > 0

        alloc_list = client.get(
            f"{PREFIX}/resources/allocations?status=proposed", headers=admin_hdr
        ).json()
        target_alloc = next(a for a in alloc_list if a["id"] == saved_ids[0])
        res_before = next(
            r
            for r in client.get(f"{PREFIX}/resources?data_origin=demo", headers=admin_hdr).json()
            if r["id"] == target_alloc["resource_id"]
        )

        decision = client.post(
            f"{PREFIX}/resources/allocations/{target_alloc['id']}/decision",
            headers=admin_hdr,
            json={"approve": True, "notes": "Approved in acceptance test"},
        )
        assert decision.status_code == 200
        assert decision.json()["status"] == "approved"

        res_after = next(
            r
            for r in client.get(f"{PREFIX}/resources?data_origin=demo", headers=admin_hdr).json()
            if r["id"] == target_alloc["resource_id"]
        )
        assert (
            res_after["available_quantity"]
            == res_before["available_quantity"] - target_alloc["allocated_quantity"]
        )

        rel = client.post(
            f"{PREFIX}/resources/allocations/{target_alloc['id']}/release", headers=admin_hdr
        )
        assert rel.status_code == 200
        assert rel.json()["status"] == "released"

        # 9. Responder logs in & updates response status
        resp_login = client.post(
            f"{PREFIX}/auth/login",
            json={
                "email": settings.DEMO_RESPONDER_EMAIL,
                "password": settings.DEMO_RESPONDER_PASSWORD,
            },
        )
        assert resp_login.status_code == 200
        resp_hdr = {"Authorization": f"Bearer {resp_login.json()['access_token']}"}

        upd = client.post(
            f"{PREFIX}/incidents/{inc_id}/status",
            headers=resp_hdr,
            json={
                "response_status": "resolved",
                "message": "Evacuation boats reached Pamarru and citizens moved to shelter.",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["response_status"] == "resolved"

        # 10. Audit logs recorded & persistence verified
        audits = client.get(f"{PREFIX}/audit-logs?page_size=20", headers=admin_hdr)
        assert audits.status_code == 200
        actions = {a["action"] for a in audits.json()["items"]}
        assert "incident_created" in actions
        assert "incident_verified" in actions
        assert "allocation_approved" in actions
        assert "incident_status_updated" in actions
    finally:
        _cleanup_test_records(unique_email, inc_id)
