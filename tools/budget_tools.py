"""Budget feasibility tools.

Estimates are ILLUSTRATIVE ONLY - they are not professional quotations and
must never be presented as verified real-world pricing.
"""

from database import get_connection

DISCLAIMER = (
    "This is a PRELIMINARY, ILLUSTRATIVE estimate based on generic cost "
    "assumptions stored in the database. It is NOT a professional quotation "
    "and actual construction costs may differ significantly."
)


def _find_cost_assumption(location: str, house_type: str):
    """Find the closest matching cost assumption row."""
    conn = get_connection()
    try:
        # Exact match first
        row = conn.execute(
            """SELECT * FROM cost_assumptions
               WHERE LOWER(location) = LOWER(?) AND LOWER(house_type) = LOWER(?)""",
            (location or "", house_type or ""),
        ).fetchone()
        if row:
            return dict(row)
        # Fall back to same house type anywhere
        row = conn.execute(
            """SELECT * FROM cost_assumptions
               WHERE LOWER(house_type) = LOWER(?)
               ORDER BY id LIMIT 1""",
            (house_type or "",),
        ).fetchone()
        if row:
            result = dict(row)
            result["match_note"] = (
                f"No exact assumption for location '{location}'; "
                f"used '{result['location']}' rates as a proxy."
            )
            return result
        # No unrelated fallback: an estimate built on a mismatched rate
        # would be misleading, so report insufficient cost data instead.
        return None
    finally:
        conn.close()


def assess_budget_feasibility(project_id: int) -> dict:
    """Estimate construction cost and compare it with the customer budget.

    Returns a dict containing the estimate, budget, difference, a feasibility
    status, and the assumptions used. Never invents the built-up area: if the
    project has no estimated_area_sqm the result flags it as missing.
    """
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT p.id, p.location, p.house_type, p.estimated_area_sqm,
                      p.budget, p.land_owned, c.full_name AS customer_name
               FROM project_requests p
               JOIN customers c ON c.id = p.customer_id
               WHERE p.id = ?""",
            (int(project_id),),
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return {"error": f"Project {project_id} not found."}

    project = dict(row)
    area = project.get("estimated_area_sqm")
    budget = project.get("budget")

    if area is None:
        return {
            "project_id": int(project_id),
            "feasible": None,
            "status": "insufficient_data",
            "reason": (
                "estimated_area_sqm is missing. The built-up area must come "
                "from the customer or be clearly labelled as an illustrative "
                "assumption - it is never invented."
            ),
            "disclaimer": DISCLAIMER,
        }

    assumption = _find_cost_assumption(project.get("location"), project.get("house_type"))
    if assumption is None:
        return {
            "project_id": int(project_id),
            "feasible": None,
            "status": "no_data",
            "reason": (
                "Insufficient cost data: no cost assumption matches this "
                "project's location and house type, and no same-type proxy "
                "exists. No estimate is produced rather than presenting an "
                "unrelated rate as meaningful."
            ),
            "disclaimer": DISCLAIMER,
        }

    rate = float(assumption["cost_per_sqm"])
    estimated_cost = round(float(area) * rate, 2)

    result = {
        "project_id": int(project_id),
        "customer_name": project.get("customer_name"),
        "location": project.get("location"),
        "house_type": project.get("house_type"),
        "estimated_area_sqm": float(area),
        "cost_per_sqm_used": rate,
        "cost_assumption_location": assumption["location"],
        "cost_assumption_house_type": assumption["house_type"],
        "source_note": assumption.get("source_note"),
        "estimated_construction_cost": estimated_cost,
        "customer_budget": float(budget) if budget is not None else None,
        "disclaimer": DISCLAIMER,
    }
    if assumption.get("match_note"):
        result["match_note"] = assumption["match_note"]

    if budget is None:
        result["feasible"] = None
        result["status"] = "budget_missing"
        result["difference"] = None
        result["message"] = (
            f"Estimated construction cost is about ${estimated_cost:,.0f} "
            f"(illustrative). No customer budget was provided to compare against."
        )
        return result

    difference = round(float(budget) - estimated_cost, 2)
    result["difference"] = difference
    if difference >= 0:
        result["feasible"] = True
        result["status"] = "within_budget"
        result["message"] = (
            f"Estimated cost ${estimated_cost:,.0f} is within the "
            f"${float(budget):,.0f} budget (surplus ${difference:,.0f}). "
            "Illustrative estimate only."
        )
    else:
        result["feasible"] = False
        result["status"] = "over_budget"
        result["message"] = (
            f"Estimated cost ${estimated_cost:,.0f} exceeds the "
            f"${float(budget):,.0f} budget by ${abs(difference):,.0f}. "
            "Illustrative estimate only - scope or budget may need revision."
        )
    return result
