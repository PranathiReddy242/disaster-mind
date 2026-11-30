import math
from datetime import datetime, timezone
from typing import Any

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from sqlalchemy.orm import Session

from app.models.incident import Incident, IncidentPrediction
from app.models.resource import Resource, ResourceCenter
from app.services.duplicate_detection import haversine_km

SEVERITY_WEIGHTS = {"low": 1.0, "moderate": 2.0, "high": 3.2, "critical": 4.5}
RESOURCE_CATEGORIES = [
    "food_packets",
    "drinking_water",
    "medical_kits",
    "ambulances",
    "rescue_boats",
    "rescue_personnel",
    "temporary_shelters",
    "emergency_vehicles",
]


def compute_incident_demand(incident: Incident) -> dict[str, int]:
    """Derive transparent, reproducible supply demand solely from recorded incident attributes."""
    pop = max(1, incident.affected_population or 0)
    injuries = incident.injuries_count or 0

    demand: dict[str, int] = {
        "food_packets": pop * 2 if incident.needs_food_water else (pop if pop >= 20 else 0),
        "drinking_water": pop * 2 if incident.needs_food_water else (pop if pop >= 20 else 0),
        "medical_kits": max(5, injuries * 2 + math.ceil(pop * 0.1)) if incident.needs_medical else 0,
        "ambulances": max(1, min(6, math.ceil(max(injuries, 2) / 5))) if incident.needs_medical else 0,
        "rescue_boats": max(1, min(8, math.ceil(pop / 40))) if incident.category == "flood" else 0,
        "rescue_personnel": max(2, min(20, math.ceil(pop / 25))),
        "temporary_shelters": max(1, min(20, math.ceil(pop / 15))) if incident.needs_shelter else 0,
        "emergency_vehicles": max(1, min(5, math.ceil(pop / 60))),
    }
    return {k: v for k, v in demand.items() if v > 0}


def _effective_severity(db: Session, incident: Incident) -> tuple[str, float]:
    if incident.verified_emergency_level:
        lvl = incident.verified_emergency_level
        return lvl, SEVERITY_WEIGHTS.get(lvl, 2.0)
    pred = (
        db.query(IncidentPrediction)
        .filter(IncidentPrediction.incident_id == incident.id)
        .order_by(IncidentPrediction.predicted_at.desc())
        .first()
    )
    lvl = pred.predicted_level if pred else "moderate"
    return lvl, SEVERITY_WEIGHTS.get(lvl, 2.0)


def _priority_profile(
    incident: Incident,
    severity_level: str,
    severity_weight: float,
    min_distance_km: float,
) -> dict[str, Any]:
    pop = max(1, incident.affected_population or 0)
    vuln_count = len(incident.vulnerable_groups or [])
    vuln_mult = 1.0 + 0.18 * vuln_count
    med_mult = 1.35 if incident.needs_medical else 1.0
    pop_factor = math.log2(1.0 + pop)
    dist_factor = 1.0 / (1.0 + 0.015 * min_distance_km)

    road_mult = {
        "open": 1.0,
        "unknown": 0.92,
        "partially_blocked": 0.85,
        "blocked": 0.78,
    }.get(incident.road_condition, 0.9)

    score = round(severity_weight * pop_factor * vuln_mult * med_mult * dist_factor * road_mult, 3)
    return {
        "severity_level": severity_level,
        "severity_weight": severity_weight,
        "population": pop,
        "vulnerable_count": vuln_count,
        "medical_urgency": incident.needs_medical,
        "min_distance_km": round(min_distance_km, 2),
        "road_condition": incident.road_condition,
        "priority_score": score,
    }


def _rank_consistency(items: list[dict[str, Any]], priority_map: dict[str, float]) -> float:
    """Compute alignment [0, 1] between true multi-factor priority and achieved demand satisfaction."""
    if not items:
        return 1.0
    weighted_cov = 0.0
    weight_sum = 0.0
    for inc_id, p_score in priority_map.items():
        inc_allocs = [a for a in items if a["incident_id"] == inc_id]
        req = sum(a["requested_quantity"] for a in inc_allocs)
        alloc = sum(a["allocated_quantity"] for a in inc_allocs)
        cov = (alloc / req) if req > 0 else 1.0
        weighted_cov += p_score * cov
        weight_sum += p_score
    return round(weighted_cov / weight_sum, 4) if weight_sum > 0 else 1.0


def _evaluate_strategy(
    strategy: str,
    label: str,
    inc_records: list[dict[str, Any]],
    resources_by_cat: dict[str, list[dict[str, Any]]],
    solver_used: str,
    allocations: list[dict[str, Any]],
) -> dict[str, Any]:
    total_demand = sum(sum(r["demand"].values()) for r in inc_records)
    total_allocated = sum(a["allocated_quantity"] for a in allocations)

    # Critical-area coverage (% of demand satisfied in high/critical incidents)
    crit_ids = {r["id_str"] for r in inc_records if r["severity_level"] in ("high", "critical")}
    crit_demand = sum(sum(r["demand"].values()) for r in inc_records if r["id_str"] in crit_ids)
    crit_alloc = sum(a["allocated_quantity"] for a in allocations if a["incident_id"] in crit_ids)
    crit_cov = round((crit_alloc / crit_demand) * 100.0, 2) if crit_demand > 0 else 100.0

    # Supply utilization (% of relevant available stock utilized)
    relevant_cats = {cat for r in inc_records for cat in r["demand"].keys()}
    total_avail = sum(
        res["available_quantity"]
        for cat in relevant_cats
        for res in resources_by_cat.get(cat, [])
    )
    util_pct = round((total_allocated / total_avail) * 100.0, 2) if total_avail > 0 else 0.0
    unmet = max(0, total_demand - total_allocated)

    priority_map = {r["id_str"]: r["priority_score"] for r in inc_records}
    consistency = _rank_consistency(allocations, priority_map)

    return {
        "strategy": strategy,
        "label": label,
        "critical_area_coverage_pct": crit_cov,
        "resource_utilization_pct": util_pct,
        "unmet_demand_total": unmet,
        "total_demand": total_demand,
        "total_allocated": total_allocated,
        "allocation_feasible": True,
        "priority_consistency_score": consistency,
        "solver_used": solver_used,
        "allocations": allocations,
    }


def _solve_greedy_order(
    ordered_incidents: list[dict[str, Any]],
    resources_by_cat: dict[str, list[dict[str, Any]]],
    strategy: str,
) -> list[dict[str, Any]]:
    remaining = {
        res["id_str"]: res["available_quantity"]
        for cat_list in resources_by_cat.values()
        for res in cat_list
    }
    allocs: list[dict[str, Any]] = []
    for inc in ordered_incidents:
        for cat, req_qty in inc["demand"].items():
            needed = req_qty
            # Sort resource depots closest to incident
            depots = sorted(
                resources_by_cat.get(cat, []),
                key=lambda r: haversine_km(r["lat"], r["lon"], inc["lat"], inc["lon"]),
            )
            for res in depots:
                avail = remaining.get(res["id_str"], 0)
                if avail <= 0 or needed <= 0:
                    continue
                give = min(avail, needed)
                remaining[res["id_str"]] -= give
                needed -= give
                allocs.append(
                    {
                        "incident_id": inc["id_str"],
                        "incident_code": inc["incident_code"],
                        "incident_title": inc["title"],
                        "location_name": inc["location_name"],
                        "resource_id": res["id_str"],
                        "resource_code": res["resource_code"],
                        "category": cat,
                        "unit": res["unit"],
                        "storage_location": res["storage_location"],
                        "requested_quantity": req_qty,
                        "allocated_quantity": give,
                        "priority_score": inc["priority_score"],
                        "priority_rank": inc["priority_rank"],
                        "strategy": strategy,
                    }
                )
    return allocs


def _solve_population_proportional(
    inc_records: list[dict[str, Any]],
    resources_by_cat: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    remaining = {
        res["id_str"]: res["available_quantity"]
        for cat_list in resources_by_cat.values()
        for res in cat_list
    }
    allocs: list[dict[str, Any]] = []
    for cat, depots in resources_by_cat.items():
        cat_incidents = [inc for inc in inc_records if inc["demand"].get(cat, 0) > 0]
        if not cat_incidents:
            continue
        total_pop = sum(inc["population"] for inc in cat_incidents)
        total_cat_avail = sum(remaining[d["id_str"]] for d in depots)
        if total_cat_avail <= 0 or total_pop <= 0:
            continue

        for inc in cat_incidents:
            share = math.floor(total_cat_avail * (inc["population"] / total_pop))
            target = min(inc["demand"][cat], share)
            if target <= 0:
                continue
            needed = target
            for res in sorted(
                depots,
                key=lambda r: haversine_km(r["lat"], r["lon"], inc["lat"], inc["lon"]),
            ):
                avail = remaining[res["id_str"]]
                if avail <= 0 or needed <= 0:
                    continue
                give = min(avail, needed)
                remaining[res["id_str"]] -= give
                needed -= give
                allocs.append(
                    {
                        "incident_id": inc["id_str"],
                        "incident_code": inc["incident_code"],
                        "incident_title": inc["title"],
                        "location_name": inc["location_name"],
                        "resource_id": res["id_str"],
                        "resource_code": res["resource_code"],
                        "category": cat,
                        "unit": res["unit"],
                        "storage_location": res["storage_location"],
                        "requested_quantity": inc["demand"][cat],
                        "allocated_quantity": give,
                        "priority_score": inc["priority_score"],
                        "priority_rank": inc["priority_rank"],
                        "strategy": "population_based",
                    }
                )
    return allocs


def _solve_milp_multifactor(
    inc_records: list[dict[str, Any]],
    resources_by_cat: dict[str, list[dict[str, Any]]],
) -> tuple[list[dict[str, Any]], str]:
    """
    Exact Integer Linear Program (MILP) per category via SciPy HiGHS solver:
      Maximize sum_{i,r} (priority_score_i * proximity_factor_{i,r} * access_factor_{i,c}) * x_{i,r}
      Subject to:
        sum_i x_{i,r} <= available_quantity_r   (for each depot r)
        sum_r x_{i,r} <= demand_{i,c}           (for each incident i)
        x_{i,r} in Z >= 0
    """
    allocs: list[dict[str, Any]] = []
    solver_used = "scipy_highs_milp"

    for cat, depots in resources_by_cat.items():
        cat_incidents = [inc for inc in inc_records if inc["demand"].get(cat, 0) > 0]
        if not cat_incidents or not depots:
            continue
        depots_avail = [d for d in depots if d["available_quantity"] > 0]
        if not depots_avail:
            continue

        n_inc = len(cat_incidents)
        n_dep = len(depots_avail)
        n_vars = n_inc * n_dep

        c_obj = np.zeros(n_vars, dtype=float)
        ub = np.zeros(n_vars, dtype=float)

        for i, inc in enumerate(cat_incidents):
            road_access = 1.0
            if inc["road_condition"] == "blocked" and cat in ("ambulances", "emergency_vehicles"):
                road_access = 0.35
            elif inc["road_condition"] == "blocked" and cat in ("rescue_boats", "rescue_personnel"):
                road_access = 1.25

            for j, res in enumerate(depots_avail):
                idx = i * n_dep + j
                dist = haversine_km(res["lat"], res["lon"], inc["lat"], inc["lon"])
                prox = 1.0 / (1.0 + 0.01 * dist)
                # Normalize objective per unit so high-priority incidents dominate per unit
                unit_utility = inc["priority_score"] * prox * road_access
                c_obj[idx] = -unit_utility  # milp minimizes c^T x
                ub[idx] = float(min(inc["demand"][cat], res["available_quantity"]))

        # Constraints: A @ x <= b_u
        rows = []
        b_u = []

        # 1) Depot supply constraints
        for j, res in enumerate(depots_avail):
            row = np.zeros(n_vars, dtype=float)
            for i in range(n_inc):
                row[i * n_dep + j] = 1.0
            rows.append(row)
            b_u.append(float(res["available_quantity"]))

        # 2) Incident demand constraints
        for i, inc in enumerate(cat_incidents):
            row = np.zeros(n_vars, dtype=float)
            for j in range(n_dep):
                row[i * n_dep + j] = 1.0
            rows.append(row)
            b_u.append(float(inc["demand"][cat]))

        A = np.vstack(rows)
        constraints = LinearConstraint(A, -np.inf, np.array(b_u))
        integrality = np.ones(n_vars, dtype=int)
        bounds = Bounds(lb=np.zeros(n_vars), ub=ub)

        res_opt = milp(c=c_obj, integrality=integrality, bounds=bounds, constraints=constraints)
        if not res_opt.success or res_opt.x is None:
            solver_used = "priority_greedy_fallback"
            fallback_order = sorted(cat_incidents, key=lambda x: x["priority_score"], reverse=True)
            allocs.extend(_solve_greedy_order(fallback_order, {cat: depots_avail}, "multi_factor_optimization"))
            continue

        x_sol = np.rint(res_opt.x).astype(int)
        for i, inc in enumerate(cat_incidents):
            for j, res in enumerate(depots_avail):
                qty = int(x_sol[i * n_dep + j])
                if qty <= 0:
                    continue
                allocs.append(
                    {
                        "incident_id": inc["id_str"],
                        "incident_code": inc["incident_code"],
                        "incident_title": inc["title"],
                        "location_name": inc["location_name"],
                        "resource_id": res["id_str"],
                        "resource_code": res["resource_code"],
                        "category": cat,
                        "unit": res["unit"],
                        "storage_location": res["storage_location"],
                        "requested_quantity": inc["demand"][cat],
                        "allocated_quantity": qty,
                        "priority_score": inc["priority_score"],
                        "priority_rank": inc["priority_rank"],
                        "strategy": "multi_factor_optimization",
                    }
                )

    return allocs, solver_used


def run_optimization_comparison(
    db: Session,
    *,
    data_origin: str = "demo",
    incident_ids: list | None = None,
) -> dict[str, Any]:
    inc_q = db.query(Incident).filter(
        Incident.data_origin == data_origin,
        Incident.verification_status.in_(["verified", "pending"]),
        Incident.response_status.notin_(["resolved", "closed"]),
    )
    if incident_ids:
        inc_q = inc_q.filter(Incident.id.in_(incident_ids))
    incidents = inc_q.order_by(Incident.submitted_at.asc()).all()

    resources = (
        db.query(Resource, ResourceCenter)
        .join(ResourceCenter, Resource.center_id == ResourceCenter.id)
        .filter(Resource.data_origin == data_origin, Resource.status != "maintenance")
        .all()
    )

    resources_by_cat: dict[str, list[dict[str, Any]]] = {c: [] for c in RESOURCE_CATEGORIES}
    supply_summary: dict[str, int] = {}
    all_centers: list[ResourceCenter] = []
    for res, center in resources:
        all_centers.append(center)
        avail = max(0, res.total_quantity - res.allocated_quantity)
        supply_summary[res.category] = supply_summary.get(res.category, 0) + avail
        resources_by_cat.setdefault(res.category, []).append(
            {
                "id_str": str(res.id),
                "resource_code": res.resource_code,
                "category": res.category,
                "unit": res.unit,
                "available_quantity": avail,
                "storage_location": res.storage_location,
                "lat": center.latitude,
                "lon": center.longitude,
            }
        )

    inc_records: list[dict[str, Any]] = []
    demand_summary: dict[str, int] = {}
    for inc in incidents:
        sev_lvl, sev_wt = _effective_severity(db, inc)
        demand = compute_incident_demand(inc)
        for k, v in demand.items():
            demand_summary[k] = demand_summary.get(k, 0) + v
        min_dist = (
            min(haversine_km(c.latitude, c.longitude, inc.latitude, inc.longitude) for c in all_centers)
            if all_centers
            else 15.0
        )
        prof = _priority_profile(inc, sev_lvl, sev_wt, min_dist)
        inc_records.append(
            {
                "id_str": str(inc.id),
                "incident_code": inc.incident_code,
                "title": inc.title,
                "location_name": inc.location_name,
                "lat": inc.latitude,
                "lon": inc.longitude,
                "submitted_at": inc.submitted_at,
                "category": inc.category,
                "population": prof["population"],
                "severity_level": sev_lvl,
                "severity_weight": sev_wt,
                "road_condition": inc.road_condition,
                "needs_medical": inc.needs_medical,
                "vulnerable_groups": inc.vulnerable_groups or [],
                "min_distance_km": prof["min_distance_km"],
                "priority_score": prof["priority_score"],
                "demand": demand,
            }
        )

    # Rank incidents by multi-factor priority score
    ranked = sorted(inc_records, key=lambda x: x["priority_score"], reverse=True)
    for idx, rec in enumerate(ranked, start=1):
        rec["priority_rank"] = idx

    # Strategy A: FCFS
    fcfs_order = sorted(inc_records, key=lambda x: x["submitted_at"])
    alloc_a = _solve_greedy_order(fcfs_order, resources_by_cat, "fcfs")
    strat_a = _evaluate_strategy(
        "fcfs", "A. First-Come-First-Served", inc_records, resources_by_cat, "deterministic_fifo", alloc_a
    )

    # Strategy B: Population-Based Proportional
    alloc_b = _solve_population_proportional(inc_records, resources_by_cat)
    strat_b = _evaluate_strategy(
        "population_based", "B. Population-Based Allocation", inc_records, resources_by_cat, "proportional_allocation", alloc_b
    )

    # Strategy C: Severity-Only
    sev_order = sorted(
        inc_records,
        key=lambda x: (x["severity_weight"], x["submitted_at"]),
        reverse=True,
    )
    alloc_c = _solve_greedy_order(sev_order, resources_by_cat, "severity_only")
    strat_c = _evaluate_strategy(
        "severity_only", "C. Severity-Only Allocation", inc_records, resources_by_cat, "severity_rank_greedy", alloc_c
    )

    # Strategy D: Proposed Multi-Factor MILP Optimization
    alloc_d, solver_used = _solve_milp_multifactor(inc_records, resources_by_cat)
    strat_d = _evaluate_strategy(
        "multi_factor_optimization",
        "D. Proposed Multi-Factor Optimization",
        inc_records,
        resources_by_cat,
        solver_used,
        alloc_d,
    )

    # Build plain-English + technical recommendations per ranked incident for Strategy D
    recommendations = []
    for inc in ranked:
        inc_allocs = [a for a in alloc_d if a["incident_id"] == inc["id_str"]]
        reasons = [
            f"Emergency level is '{inc['severity_level']}' (weight {inc['severity_weight']}).",
            f"{inc['population']} people affected"
            + (f", including vulnerable groups ({', '.join(inc['vulnerable_groups'])})" if inc["vulnerable_groups"] else "")
            + ".",
        ]
        if inc["needs_medical"]:
            reasons.append("Urgent medical support was requested.")
        reasons.append(
            f"Nearest supply center is {inc['min_distance_km']} km away; road status is '{inc['road_condition'].replace('_', ' ')}'."
        )

        recommendations.append(
            {
                "incident_id": inc["id_str"],
                "incident_code": inc["incident_code"],
                "title": inc["title"],
                "location_name": inc["location_name"],
                "priority_rank": inc["priority_rank"],
                "priority_score": inc["priority_score"],
                "severity_level": inc["severity_level"],
                "why_prioritized": reasons,
                "demand": inc["demand"],
                "recommended_supplies": inc_allocs,
            }
        )

    return {
        "generated_at": datetime.now(timezone.utc),
        "data_origin": data_origin,
        "incident_count": len(inc_records),
        "supply_summary": supply_summary,
        "demand_summary": demand_summary,
        "constraints": [
            "Supply constraint: total allocated units from each depot <= available_quantity in PostgreSQL.",
            "Demand constraint: total units assigned per incident & category <= calculated incident demand.",
            "Integrality constraint: all allocated quantities are non-negative integers.",
            "Road accessibility weighting applied for ground vehicles vs rescue boats/personnel.",
            "Human-in-the-loop constraint: recommendations require authorized administrator approval.",
        ],
        "objective_description": (
            "Maximize sum(priority_score * proximity_factor * road_accessibility * allocated_units) "
            "across active incidents using exact Mixed-Integer Linear Programming (SciPy HiGHS)."
        ),
        "strategies": [strat_a, strat_b, strat_c, strat_d],
        "recommendations": recommendations,
        "saved_allocation_ids": [],
    }
