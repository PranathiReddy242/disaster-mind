import json
import math
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from app.models.incident import Incident, IncidentExtraction

ROOT_DIR = Path(__file__).resolve().parents[3]
MODEL_PATH = ROOT_DIR / "ml" / "artifacts" / "severity_model_v1.joblib"
EVAL_PATH = ROOT_DIR / "ml" / "artifacts" / "severity_eval_v1.json"

_cached_model = None
_cached_eval: dict[str, Any] | None = None


def load_model_and_eval() -> tuple[Any | None, dict[str, Any] | None]:
    global _cached_model, _cached_eval
    if _cached_model is None and MODEL_PATH.exists():
        _cached_model = joblib.load(MODEL_PATH)
    if _cached_eval is None and EVAL_PATH.exists():
        _cached_eval = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    return _cached_model, _cached_eval


def rule_based_fallback(
    *,
    category: str,
    affected_population: int,
    injuries_count: int | None,
    missing_count: int | None,
    needs_medical: bool,
    needs_shelter: bool,
    road_condition: str,
    vulnerable_count: int,
    hazard_indicator_count: int,
) -> dict[str, Any]:
    score = 0.0
    score += min(3.5, math.log1p(affected_population) * 0.65)
    score += min(3.0, math.log1p(injuries_count or 0) * 0.95)
    score += min(2.5, math.log1p(missing_count or 0) * 1.1)
    if needs_medical:
        score += 1.2
    if needs_shelter:
        score += 0.6
    if road_condition == "blocked":
        score += 1.5
    elif road_condition == "partially_blocked":
        score += 0.8
    score += min(1.8, vulnerable_count * 0.5)
    score += min(1.5, hazard_indicator_count * 0.4)
    if category in ("earthquake", "cyclone", "industrial_accident", "flood"):
        score += 0.7

    if score >= 7.0:
        level = "critical"
    elif score >= 4.8:
        level = "high"
    elif score >= 2.6:
        level = "moderate"
    else:
        level = "low"

    return {
        "predicted_level": level,
        "confidence": 0.65,
        "probabilities": {
            "low": 0.1 if level != "low" else 0.65,
            "moderate": 0.15 if level != "moderate" else 0.65,
            "high": 0.15 if level != "high" else 0.65,
            "critical": 0.1 if level != "critical" else 0.65,
        },
        "prediction_method": "transparent_rule_based_fallback",
        "is_synthetic_model": False,
        "uncertainty_note": "Rule-based heuristic fallback used; verify manually with field officer.",
    }


def predict_incident_severity(
    incident: Incident,
    extraction: IncidentExtraction | None = None,
) -> dict[str, Any]:
    indicators = []
    if extraction and isinstance(extraction.extracted_entities, dict):
        indicators = extraction.extracted_entities.get("severity_indicators") or []

    vuln_count = len(incident.vulnerable_groups or [])
    injuries = incident.injuries_count or 0
    missing = incident.missing_count or 0

    factors: list[dict[str, Any]] = [
        {
            "factor": "Affected population",
            "value": incident.affected_population,
            "impact": "high" if incident.affected_population >= 100 else ("medium" if incident.affected_population >= 25 else "low"),
            "reason": f"{incident.affected_population} people reported affected.",
        },
        {
            "factor": "Medical & casualty urgency",
            "value": {"needs_medical": incident.needs_medical, "injuries": injuries, "missing": missing},
            "impact": "high" if (injuries > 0 or missing > 0 or incident.needs_medical) else "low",
            "reason": f"Injuries: {injuries}, Missing: {missing}, Medical help needed: {'Yes' if incident.needs_medical else 'No'}.",
        },
        {
            "factor": "Road accessibility",
            "value": incident.road_condition,
            "impact": "high" if incident.road_condition == "blocked" else ("medium" if incident.road_condition == "partially_blocked" else "low"),
            "reason": f"Road status reported as '{incident.road_condition.replace('_', ' ')}'.",
        },
        {
            "factor": "Vulnerable groups",
            "value": incident.vulnerable_groups or [],
            "impact": "high" if vuln_count >= 2 else ("medium" if vuln_count == 1 else "low"),
            "reason": f"Vulnerable groups identified: {', '.join(incident.vulnerable_groups) if vuln_count else 'None stated'}.",
        },
        {
            "factor": "Disaster type & hazard signals",
            "value": {"category": incident.category, "indicators": indicators},
            "impact": "high" if len(indicators) >= 2 else "medium",
            "reason": f"Category '{incident.category}' with {len(indicators)} NLP severity indicator(s).",
        },
    ]

    model, eval_meta = load_model_and_eval()
    if model is None:
        fb = rule_based_fallback(
            category=incident.category,
            affected_population=incident.affected_population,
            injuries_count=incident.injuries_count,
            missing_count=incident.missing_count,
            needs_medical=incident.needs_medical,
            needs_shelter=incident.needs_shelter,
            road_condition=incident.road_condition,
            vulnerable_count=vuln_count,
            hazard_indicator_count=len(indicators),
        )
        fb["contributing_factors"] = factors
        return fb

    row = pd.DataFrame(
        [
            {
                "category": incident.category,
                "affected_population": incident.affected_population,
                "injuries_count": injuries,
                "missing_count": missing,
                "needs_medical": int(incident.needs_medical),
                "needs_food_water": int(incident.needs_food_water),
                "needs_shelter": int(incident.needs_shelter),
                "road_condition": incident.road_condition,
                "vulnerable_count": vuln_count,
                "hazard_indicator_count": len(indicators),
            }
        ]
    )

    proba_arr = model.predict_proba(row)[0]
    classes = list(model.classes_)
    probs = {cls: round(float(p), 4) for cls, p in zip(classes, proba_arr)}
    predicted_level = max(probs, key=probs.get)
    confidence = round(float(probs[predicted_level]), 4)

    missing_fields = []
    if incident.injuries_count is None:
        missing_fields.append("injuries count")
    if incident.missing_count is None:
        missing_fields.append("missing persons count")
    if incident.road_condition == "unknown":
        missing_fields.append("road status")

    uncertainty_note = (
        f"Estimated by {eval_meta['algorithm'] if eval_meta else 'Scikit-learn'} trained on synthetic data "
        f"(confidence {int(confidence * 100)}%)."
    )
    if missing_fields:
        uncertainty_note += f" Uncertainty increases because {', '.join(missing_fields)} not specified."
    if confidence < 0.55:
        uncertainty_note += " Low class separation; manual verification strongly recommended."

    return {
        "predicted_level": predicted_level,
        "confidence": confidence,
        "probabilities": probs,
        "contributing_factors": factors,
        "prediction_method": f"sklearn_{eval_meta['algorithm'] if eval_meta else 'rf'}",
        "is_synthetic_model": True,
        "uncertainty_note": uncertainty_note,
    }
