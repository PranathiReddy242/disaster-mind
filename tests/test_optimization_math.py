import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.optimization import (
    _evaluate_strategy,
    _solve_greedy_order,
    _solve_milp_multifactor,
    _solve_population_proportional,
    compute_incident_demand,
)


def test_compute_demand_and_four_strategies_respect_supply():
    now = datetime.now(timezone.utc)
    inc1 = SimpleNamespace(
        affected_population=200,
        injuries_count=10,
        needs_medical=True,
        needs_food_water=True,
        needs_shelter=True,
        category="flood",
    )
    d1 = compute_incident_demand(inc1)
    assert d1["food_packets"] == 400
    assert d1["medical_kits"] > 0
    assert d1["rescue_boats"] > 0

    inc_records = [
        {
            "id_str": "inc-1",
            "incident_code": "DM-1",
            "title": "Low priority drought",
            "location_name": "Zone A",
            "lat": 16.50,
            "lon": 80.65,
            "submitted_at": now - timedelta(hours=2),
            "category": "drought",
            "population": 120,
            "severity_level": "low",
            "severity_weight": 1.0,
            "road_condition": "open",
            "needs_medical": False,
            "vulnerable_groups": [],
            "min_distance_km": 10.0,
            "priority_score": 8.0,
            "priority_rank": 2,
            "demand": {"drinking_water": 200},
        },
        {
            "id_str": "inc-2",
            "incident_code": "DM-2",
            "title": "Critical flood",
            "location_name": "Zone B",
            "lat": 16.25,
            "lon": 80.89,
            "submitted_at": now - timedelta(hours=1),
            "category": "flood",
            "population": 150,
            "severity_level": "critical",
            "severity_weight": 4.5,
            "road_condition": "blocked",
            "needs_medical": True,
            "vulnerable_groups": ["elderly", "infants"],
            "min_distance_km": 12.0,
            "priority_score": 42.0,
            "priority_rank": 1,
            "demand": {"drinking_water": 200},
        },
    ]

    resources_by_cat = {
        "drinking_water": [
            {
                "id_str": "res-1",
                "resource_code": "RES-W1",
                "category": "drinking_water",
                "unit": "liters",
                "available_quantity": 220,  # Scarce supply (total demand = 400)
                "storage_location": "Depot 1",
                "lat": 16.40,
                "lon": 80.70,
            }
        ]
    }

    alloc_a = _solve_greedy_order(sorted(inc_records, key=lambda x: x["submitted_at"]), resources_by_cat, "fcfs")
    alloc_b = _solve_population_proportional(inc_records, resources_by_cat)
    alloc_c = _solve_greedy_order(sorted(inc_records, key=lambda x: x["severity_weight"], reverse=True), resources_by_cat, "severity_only")
    alloc_d, solver = _solve_milp_multifactor(inc_records, resources_by_cat)

    assert solver == "scipy_highs_milp"
    for allocs in (alloc_a, alloc_b, alloc_c, alloc_d):
        assert sum(a["allocated_quantity"] for a in allocs) <= 220
        assert all(isinstance(a["allocated_quantity"], int) and a["allocated_quantity"] >= 0 for a in allocs)

    eval_a = _evaluate_strategy("fcfs", "FCFS", inc_records, resources_by_cat, "fifo", alloc_a)
    eval_d = _evaluate_strategy("multi_factor_optimization", "MILP", inc_records, resources_by_cat, solver, alloc_d)
    # Multi-factor MILP must cover critical Zone B higher than FCFS which gave 200 units to low-priority Zone A
    assert eval_d["critical_area_coverage_pct"] >= eval_a["critical_area_coverage_pct"]
    assert eval_d["critical_area_coverage_pct"] == 100.0
