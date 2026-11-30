import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.duplicate_detection import compute_pair_similarity, haversine_km
from app.services.ml_severity import predict_incident_severity, rule_based_fallback
from app.services.nlp_engine import parse_emergency_text


def test_nlp_extracts_flood_scenario():
    text = (
        "Our village is experiencing severe flooding. Around 120 people are trapped, "
        "two elderly people need medical help, and the main road is blocked."
    )
    res = parse_emergency_text(text)
    ent = res["extracted_entities"]
    assert ent["disaster_category"] == "flood"
    assert ent["estimated_affected_population"] == 120
    assert "elderly" in ent["vulnerable_groups"]
    assert ent["needs_medical"] is True
    assert ent["road_condition"] == "blocked"
    assert len(ent["severity_indicators"]) >= 2
    assert res["confidence"] > 0.7


def test_nlp_asks_clarification_for_ambiguous_input():
    res = parse_emergency_text("Something bad happened near the market.")
    assert len(res["ambiguities"]) >= 2
    assert len(res["clarification_questions"]) >= 2


def test_ml_severity_and_fallback():
    inc = SimpleNamespace(
        category="flood",
        affected_population=150,
        injuries_count=8,
        missing_count=2,
        needs_medical=True,
        needs_food_water=True,
        needs_shelter=True,
        road_condition="blocked",
        vulnerable_groups=["elderly", "infants"],
    )
    pred = predict_incident_severity(inc)
    assert pred["predicted_level"] in ("high", "critical")
    assert 0.0 <= pred["confidence"] <= 1.0
    assert len(pred["contributing_factors"]) == 5

    fb = rule_based_fallback(
        category="fire",
        affected_population=5,
        injuries_count=0,
        missing_count=0,
        needs_medical=False,
        needs_shelter=False,
        road_condition="open",
        vulnerable_count=0,
        hazard_indicator_count=0,
    )
    assert fb["predicted_level"] in ("low", "moderate")
    assert fb["prediction_method"] == "transparent_rule_based_fallback"


def test_duplicate_similarity_detects_nearby_same_incident():
    now = datetime.now(timezone.utc)
    a = SimpleNamespace(
        category="flood",
        title="Severe flooding in Lankapalli village",
        description="Around 120 people trapped, main road blocked, water needed",
        location_name="Lankapalli",
        latitude=16.256,
        longitude=80.891,
        submitted_at=now,
    )
    b = SimpleNamespace(
        category="flood",
        title="Flood near Lankapalli village bridge",
        description="Villagers trapped by severe flooding, road blocked, drinking water needed",
        location_name="Lankapalli Bridge",
        latitude=16.258,
        longitude=80.893,
        submitted_at=now,
    )
    sim = compute_pair_similarity(a, b)
    assert sim["distance_km"] < 1.0
    assert sim["category_match"] is True
    assert sim["overall_score"] > 0.55
    assert haversine_km(16.5, 80.6, 16.5, 80.6) == 0.0
